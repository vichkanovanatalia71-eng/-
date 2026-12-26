"""Повний набір STL оснащення — усе, що показано в анімації виготовлення (viewer/process.html).

Друк FDM і смолою (tooling/stl), столи для слайсера (tooling/print/*.3mf), довідкові тіла, які не друкуються
(силіконові форми T15/T16, чашка сердечника T07, виріб), дошка-основа. До кожної деталі — знімок прямо з її STL
(renders/tooling_stl/), оглядовий аркуш і README; усе разом — tooling/print/STICKBOX_01_<rev>_tooling_STL_all.zip.

    cd cad && /opt/cadenv/bin/python make_tooling_stl_pack.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

import cadquery as cq
import numpy as np
import trimesh
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
from stickbox import molds as MO, export as X  # noqa: E402
from make_print_file import REV  # noqa: E402

TOOL = os.path.join(ROOT, "tooling")
PREV = os.path.join(ROOT, "renders", "tooling_stl")
ZIP = os.path.join(TOOL, "print", f"STICKBOX_01_{REV}_tooling_STL_all.zip")
RENDER = os.path.join(HERE, "render")
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

# кроки анімації (viewer/process.html → CH), де деталь з'являється
STEP = {1: "1. Плита T03 і майстер T01", 2: "2. Розбірний каркас T02a + T02b", 3: "3. Ребро «пальця» T04 і тримач T17",
        4: "4. Заливка силікону", 6: "6. Форма сердечника T06a + T06b", 7: "7. Сердечник: силіконова чашка T07",
        10: "10. Сердечник — у форму", 14: "14. Корпус", 15: "15. Форма кришки — окремо", 16: "16. Силікон форми кришки",
        18: "18. Розпалублення кришки"}

FDM, RESIN, REF = "FDM (PETG)", "смола (SLA / MSLA)", "не друкувати — довідкове"
COL = {FDM: "#e8a04a", RESIN: "#aab0b6", REF: "#4fb3a1", "board": "#c9a978", "product": "#d7c8b4"}

# (файл у tooling/stl або шлях, код, назва, група, к-сть, крок анімації, примітка)
PARTS = [
    ("T02a_body_frame_front.stl", "T02a", "Каркас форми корпусу — передня половина", FDM, 1, 2,
     "друк стоячи, нескошеним обручем на столі; ключі всередині"),
    ("T02b_body_frame_back.stl", "T02b", "Каркас форми корпусу — задня половина", FDM, 1, 2, "так само; стягується з T02a 6 болтами M4 × 20"),
    ("T03_body_base_plate.stl", "T03", "Плита заливки силікону форми корпусу", FDM, 1, 1, "бортик навколо каркаса, штифти у вушка + 3 штифти майстра"),
    ("T04_finger_stiffener.stl", "T04", "Ребро «пальця» кишені девайса", FDM, 1, 3, "лишається в силіконі; отвори Ø5 — силікон проходить крізь них"),
    ("T17_stiffener_holder.stl", "T17", "Тримач ребра T04 на час заливки силікону", FDM, 1, 3, "штифти — у праві вушка каркаса й у фланець ребра"),
    ("T05_core_spine_bridge.stl", "T05", "Хребет сердечника з мостом", FDM, 1, 7, "силікон чашки T07 відливають на ньому; міст лягає на вушки каркаса"),
    ("T09a_lid_frame_front.stl", "T09a", "Каркас форми кришки — передня половина", FDM, 1, 15, "2 болти M4 × 20 на дві половини"),
    ("T09b_lid_frame_back.stl", "T09b", "Каркас форми кришки — задня половина", FDM, 1, 15, ""),
    ("T10_lid_base_plate.stl", "T10", "Плита заливки силікону форми кришки", FDM, 1, 15, "бортик, штифти у вушка й 2 штифти майстра"),
    ("T01_body_master.stl", "T01", "Майстер-модель корпусу (зовнішня форма)", RESIN, 1, 1,
     "точна копія корпусу ×1.002 + 0.5 на шліфування низу; поверхню довести до гладкості"),
    ("T06a_core_mold_left.stl", "T06a", "Форма чашки сердечника — ліва половина (шпунт)", RESIN, 1, 6,
     "формує резервуар виробу — внутрішню поверхню довести до гладкості; шпунт не шліфувати"),
    ("T06b_core_mold_right.stl", "T06b", "Форма чашки сердечника — права половина (паз)", RESIN, 1, 6,
     "так само; стягується з T06a 6 болтами M4 × 20, паз змастити вазеліном"),
    ("T08_lid_master.stl", "T08", "Майстер-модель кришки (з язичком)", RESIN, 1, 15, "кладеться на плиту T10 низом кришки донизу"),
    ("T13_gauge_hole_go_7p90.stl", "T13", "Калібр отвору Ø7.90 (прохідний)", RESIN, 1, 14, "контроль отвору для стіків на виливку"),
    ("T14_gauge_stick_heets.stl", "T14", "Калібр-стік (габарит використаного стіка)", RESIN, 1, 14, "перевірка проходу стіка крізь отвір"),
    ("T15_ref_outer_silicone_mold_body.stl", "T15", "Силіконовий блок форми корпусу", REF, 1, 4, "відливається в T02a/b на T03 навколо T01, ≈0.92 л"),
    ("T07_ref_cast_part_core_silicone.stl", "T07", "Силіконова чашка сердечника", REF, 1, 7, "відливається в T06a + T06b на хребті T05, ≈0.33 л"),
    ("T16_ref_silicone_mold_lid.stl", "T16", "Силіконова форма кришки", REF, 1, 16, "відливається в T09a/b на T10 навколо T08, ≈0.33 л"),
    ("B01_base_board_plywood_12mm.stl", "B01", "Дошка-основа (фанера 12 мм)", "board", 1, 10,
     "4 отвори Ø6 під шпильки M5; можна вирізати з фанери або надрукувати"),
    (os.path.join(ROOT, "exports", "stl", "01_body_concrete.stl"), "01", "Виріб: корпус (результат лиття)", "product", 1, 14, "довідково"),
    (os.path.join(ROOT, "exports", "stl", "02_lid_concrete.stl"), "02", "Виріб: кришка (результат лиття)", "product", 1, 18, "довідково"),
]


def on_bed(mesh):
    mesh.apply_translation([-(mesh.bounds[0][0] + mesh.bounds[1][0]) / 2, -(mesh.bounds[0][1] + mesh.bounds[1][1]) / 2, -mesh.bounds[0][2]])
    return mesh


def export_refs(write=True):
    """Довідкові STL, яких немає в tooling/stl: силіконові форми T15/T16 (із STEP) і дошка-основа."""
    for stem in () if not write else ("T15_ref_outer_silicone_mold_body", "T16_ref_silicone_mold_lid"):
        sh = cq.importers.importStep(os.path.join(TOOL, "step", stem + ".step")).val()
        bb = sh.BoundingBox()
        out = os.path.join(TOOL, "stl", stem + ".stl")
        X.export_stl(sh.translate(cq.Vector(0, 0, -bb.zmin)), out, tol=0.05, ang=0.15)
        m = trimesh.load(out, force="mesh")       # тріангуляція крихітних граней STEP дає одиночні трикутники-скалки — прибрати
        keep = [c for c in m.split(only_watertight=False) if len(c.faces) >= 4]
        trimesh.util.concatenate(keep).export(out)
    sp = MO.frame_spec("body")
    b = MO.box(sp["cx"] - 115, sp["cx"] + 115, sp["cy"] - 92, sp["cy"] + 92, 0.0, 12.0)
    holes = []
    for (x, y) in MO.lug_positions():
        b = b.cut(MO.cyl(3.0, -1.0, 13.0, x, y))
        holes.append((round(x - sp["cx"], 1), round(y - sp["cy"], 1)))
    if write:
        X.export_stl(b, os.path.join(TOOL, "stl", "B01_base_board_plywood_12mm.stl"))
    return dict(size=(230.0, 184.0, 12.0), holes=holes)


def path_of(fn):
    return fn if os.path.isabs(fn) else os.path.join(TOOL, "stl", fn)


def measure():
    info = {}
    for fn, code, *_ in PARTS:
        m = trimesh.load(path_of(fn), force="mesh")
        info[code] = dict(file=os.path.basename(fn), triangles=int(len(m.faces)), watertight=bool(m.is_watertight),
                          volume_ml=round(float(m.volume) / 1000, 1),
                          bbox=[round(float(x), 1) for x in (m.bounds[1] - m.bounds[0])],
                          size_mb=round(os.path.getsize(path_of(fn)) / 1e6, 2))
    return info


def to_yup(mesh):
    q = mesh.copy()
    q.vertices = np.c_[q.vertices[:, 0], q.vertices[:, 2], -q.vertices[:, 1]]
    q.fix_normals()
    return trimesh.graph.smooth_shade(q, angle=np.radians(30), facet_minarea=None)


def previews(tmp, only=None):
    shots = []
    for fn, code, name, grp, *_ in PARTS:
        if only and code not in only:
            continue
        m = on_bed(trimesh.load(path_of(fn), force="mesh"))
        sc = trimesh.Scene()
        sc.add_geometry(to_yup(m), node_name="part", geom_name="part")
        sc.export(os.path.join(tmp, f"{code}.glb"))
        ext = m.bounds[1] - m.bounds[0]                                 # Z угору → у рендері Y угору
        c = np.array([0.0, ext[2] / 2, 0.0])
        rad = 0.5 * float(np.linalg.norm(ext))
        dirv = np.array([-0.85, 0.78, 1.1]); dirv /= np.linalg.norm(dirv)
        dist = rad / np.tan(np.radians(14)) * 1.08
        shots.append(dict(glb=f"{code}.glb", out=f"{code}.png", w=1200, h=900, exposure=0.82, envIntensity=0.4, bg="#e6e3de",
                          keyIntensity=2.3, fillIntensity=0.5, shadowOpacity=0.18, stlColor=COL[grp],
                          nodes={"part": {"material": "stl"}},
                          cam=dict(pos=(c + dirv * dist).round(1).tolist(), target=c.round(1).tolist(), fov=28),
                          keyPos=(c + np.array([-450, 520, 330])).round(1).tolist()))
    json.dump(shots, open(os.path.join(tmp, "shots.json"), "w"))
    os.makedirs(PREV, exist_ok=True)
    subprocess.run(["node", os.path.join(RENDER, "render.js"), os.path.join(tmp, "shots.json"), PREV], check=True, cwd=RENDER)


def overview(info):
    groups = [(FDM, "Друк FDM (PETG)"), (RESIN, "Друк смолою (SLA / MSLA)"), (REF, "Не друкувати — відливається з силікону"),
              ("board", "Дошка-основа (фанера або друк)"), ("product", "Виріб — результат")]
    cw, ch, cap = 450, 338, 54
    cols = 5
    f1, f2, f3, f4 = (ImageFont.truetype(FONT_B, 30), ImageFont.truetype(FONT_B, 22), ImageFont.truetype(FONT, 15),
                      ImageFont.truetype(FONT, 18))
    rows = []
    for g, title in groups:
        items = [pp for pp in PARTS if pp[3] == g]
        if not items:
            continue
        if rows and rows[-1][0] in ("board",) and g == "product":   # дошку й виріб — в одному ряду
            rows[-1][2].extend(items); rows[-1][1] += " · " + title
            continue
        rows.append([g, title, items])
    H = 110 + sum(44 + ((len(it) + cols - 1) // cols) * (ch + cap) for _, _, it in rows) + 20
    sheet = Image.new("RGB", (cw * cols, H), "white")
    dr = ImageDraw.Draw(sheet)
    dr.text((20, 18), f"STICKBOX 01 Monolith {REV} — оснащення для виготовлення: усі STL (як в анімації)", fill="#111", font=f1)
    dr.text((20, 62), "Мм; масштаб ×1.002 уже закладено в майстри T01, T08 і форму T06a/T06b — не масштабувати. Кожна деталь лежить "
                      "на столі в положенні для друку.", fill="#333", font=f4)
    y = 110
    for g, title, items in rows:
        dr.text((20, y + 8), title, fill="#111", font=f2)
        y += 44
        for i, (fn, code, name, grp, qty, step, note) in enumerate(items):
            x0, y0 = (i % cols) * cw, y + (i // cols) * (ch + cap)
            im = Image.open(os.path.join(PREV, f"{code}.png")).convert("RGB")
            im.thumbnail((cw - 8, ch - 8))
            sheet.paste(im, (x0 + (cw - im.width) // 2, y0))
            bb = info[code]["bbox"]
            t = f"{code} — {name}"
            while dr.textlength(t, font=f3) > cw - 16:
                t = t[:-2].rstrip() + "…"
            dr.text((x0 + 10, y0 + ch + 2), t, fill="#111", font=f3)
            dr.text((x0 + 10, y0 + ch + 22), f"{bb[0]} × {bb[1]} × {bb[2]} мм · крок {step}", fill="#555", font=f3)
        y += ((len(items) + cols - 1) // cols) * (ch + cap)
    sheet.save(os.path.join(PREV, "00_tooling_overview.png"))


def readme(info, board):
    L = [f"# STICKBOX 01 Monolith {REV} — оснащення для виготовлення: усі STL", "",
         "Усе, що показано в анімації виготовлення (`viewer/process.html`, відео `renders/video/`): майстер-моделі, розбірні "
         "каркаси й плити для заливки силікону, сердечник, калібри, а також довідкові тіла — силіконові форми, які "
         "відливаються в цьому оснащенні, дошка-основа й сам виріб.", "",
         "* **Одиниці — мм. Масштаб ×1.002 (усадка бетону й силікону) уже закладено** в майстри T01, T08 і форму сердечника T06a/T06b "
         "та в усе, що від них залежить. **Не масштабувати.**",
         "* Кожна деталь уже лежить на столі (z = 0) у положенні для FDM-друку. Для смоли орієнтацію й підтримки задає слайсер смоли.",
         "* Готові столи для слайсера (Bambu / Orca / Prusa, стіл 256 × 256) — у теці `3_slicer_plates_3MF/` (докладно — "
         "`3_slicer_plates_3MF/README.md`).", "",
         "| Тека | Що в ній |", "|---|---|",
         "| `1_FDM_PETG/` | Каркаси, плити, ребро, тримач, хребет сердечника — друк PETG |",
         "| `2_resin_SLA/` | Майстри корпусу й кришки, форма сердечника, калібри — друк смолою, поверхні формують виріб |",
         "| `3_slicer_plates_3MF/` | Ті самі деталі, розкладені по столах (3MF) |",
         "| `4_reference_NOT_printed/` | Силіконові форми T15, T16 і чашка T07 (відливаються, не друкуються), виріб, дошка-основа |",
         "| `previews/` | Знімок кожної деталі прямо з її STL і оглядовий аркуш `00_tooling_overview.png` |", ""]

    def table(grp, title):
        L.append(f"## {title}\n")
        L.append("| Файл | Деталь | К-сть | Габарит, мм | Трикутн. | Крок анімації | Примітка |")
        L.append("|---|---|---|---|---|---|---|")
        for fn, code, name, g, qty, step, note in PARTS:
            if g != grp:
                continue
            i = info[code]
            ntri = f"{i['triangles']:,}".replace(",", " ")
            L.append(f"| `{i['file']}` | **{code}** {name} | {qty} | {i['bbox'][0]} × {i['bbox'][1]} × {i['bbox'][2]} | "
                     f"{ntri} | {STEP.get(step, step)} | {note} |")
        L.append("")
    table(FDM, "1. Друк FDM (PETG)")
    L.append("Налаштування (`docs/14` §4): 4–5 периметрів, заповнення 30–40 %; вушка, фланці й обручі — суцільні. Половини "
             "каркасів друкуються стоячи без підтримок (обручі знизу скошені під 45°). Внутрішню поверхню каркасів із ключами "
             "зашліфувати P240 і покрити лаком — менше слідів шарів на силіконі.\n")
    table(RESIN, "2. Друк смолою (SLA / MSLA)")
    L.append("Майстри T01, T08 і форма T06a/T06b формують поверхні виробу: після друку — шліфування до гладкості, контроль розмірів "
             "за `docs/13` (розділ «Контроль»). Логотип і знак NFC на майстрі — заглиблення 1.0 мм: не заповнювати при шліфуванні.\n")
    table(REF, "3. Не друкувати — відливається з силікону (довідкові тіла)")
    L.append("Платиновий силікон Shore A 25–30, вакуумований. Ці тіла — для перевірки й розрахунку об'єму; їх отримують "
             "заливкою в оснащення з розділів 1–2.\n")
    L.append("## 4. Дошка-основа і покупне\n")
    L.append("| Що | К-сть | Примітка |\n|---|---|---|")
    L.append(f"| `B01_base_board_plywood_12mm.stl` — дошка-основа | 1 | {board['size'][0]:.0f} × {board['size'][1]:.0f} × "
             f"{board['size'][2]:.0f} мм, 4 отвори Ø6 (від центру: " + ", ".join(f"({x:+.1f}; {y:+.1f})" for x, y in board['holes'])
             + "); фанера 12 мм або друк |")
    L.append("| Болт M4 × 20 + гайка + 2 шайби | 14 | 6 — каркас корпусу, 6 — форма сердечника T06a + T06b, 2 — каркас кришки |")
    L.append("| Болт M4 × 16 | 2 | знімні штифти: центрують міст T05 на обідку T06, перед розкриттям їх виймають |")
    L.append("| Шпилька M5 × 150 + 2 гайки-баранці + 2 шайби | 4 | лиття корпусу: дошка → вушка каркаса → міст сердечника |")
    L.append("| Платиновий силікон Shore A 25–30 | ≈1.6 л | форма корпусу ≈0.92 + чашка сердечника ≈0.33 + форма кришки ≈0.33 |")
    L.append("| Розділовий засіб для силікону по PETG / смолі | — | на майстри й внутрішню поверхню каркасів |\n")
    L.append("## 5. Виріб — результат (довідково)\n")
    L.append("| Файл | Що | Габарит, мм |\n|---|---|---|")
    for fn, code, name, g, *_ in PARTS:
        if g == "product":
            i = info[code]
            L.append(f"| `{i['file']}` | {name} | {i['bbox'][0]} × {i['bbox'][1]} × {i['bbox'][2]} |")
    L.append("")
    L.append("## 6. Порядок (як в анімації)\n")
    L += ["1. Плита T03 на рівному столі, майстер T01 — на 3 штифти.",
          "2. Половини каркаса T02a + T02b — шпунтом у паз, 6 болтів M4; каркас — на плиту (штифти у вушка).",
          "3. Ребро T04 — у кишеню майстра, зверху тримач T17.",
          "4. Розділовий засіб, заливка силікону (≈0.92 л, 15 мм над майстром) → блок T15. Каркас не розкривати.",
          "5. Форма T06a + T06b — шпунтом у паз (паз змастити вазеліном), 6 болтів M4; хребет T05 — у форму, 2 болти-штифти; "
          "силікон ≈0.33 л → чашка сердечника T07. Відкрити: вийняти штифти й болти, зняти T06b вбік, сердечник підняти на 6 мм і відвести.",
          "6. Каркас із блоком — отвором догори на дошку B01; сердечник, міст на вушка, 4 шпильки M5 з баранцями; бетон — за "
          "техкартою `docs/05`.",
          "7. Форма кришки: плита T10, майстер T08, каркас T09a + T09b (2 болти M4), силікон ≈0.33 л → форма T16.",
          "8. Розпалублення: баранці й міст → чашка → болти → половини каркаса → блок із виробом.", "",
          "Докладно: `docs/04_mold_making.md`, `docs/13_mold_maker_brief.md`, `docs/14_mold_frame.md`; перевірка оснащення "
          "віртуальним литтям — `docs/15_virtual_casting_tests.md`.", "",
          f"Згенеровано: `cd cad && python make_tooling_stl_pack.py` (ревізія {REV})."]
    return "\n".join(L) + "\n"


ORDER_ZIP = os.path.join(TOOL, "print", f"STICKBOX_01_{REV}_print_order.zip")


def order_pack(info):
    """Пакет для виконавця друку: лише деталі, які друкують (FDM + смола), текст замовлення й картинка — без довідкових тіл."""
    prt = [pp for pp in PARTS if pp[3] in (FDM, RESIN)]
    # картинка: лише деталі для друку
    cw, ch, cap, cols = 450, 338, 54, 5
    f1, f2, f3 = ImageFont.truetype(FONT_B, 28), ImageFont.truetype(FONT_B, 22), ImageFont.truetype(FONT, 15)
    rows = [(FDM, "FDM, PETG — 9 деталей"), (RESIN, "Смола (SLA / MSLA) — 6 деталей")]
    H = 90 + sum(44 + ((sum(1 for pp in prt if pp[3] == g) + cols - 1) // cols) * (ch + cap) for g, _ in rows) + 10
    sheet = Image.new("RGB", (cw * cols, H), "white")
    dr = ImageDraw.Draw(sheet)
    dr.text((20, 16), f"STICKBOX 01 {REV} — деталі для 3D-друку (по 1 шт.; найбільша 188 × 158 мм — вміщується в 250 × 250 × 250)",
            fill="#111", font=f1)
    y = 70
    for g, title in rows:
        dr.text((20, y + 8), title, fill="#111", font=f2)
        y += 44
        items = [pp for pp in prt if pp[3] == g]
        for i, (fn, code, name, grp, qty, step, note) in enumerate(items):
            x0, y0 = (i % cols) * cw, y + (i // cols) * (ch + cap)
            im = Image.open(os.path.join(PREV, f"{code}.png")).convert("RGB")
            im.thumbnail((cw - 8, ch - 8))
            sheet.paste(im, (x0 + (cw - im.width) // 2, y0))
            t = f"{info[code]['file']}"
            while dr.textlength(t, font=f3) > cw - 16:
                t = t[:-2].rstrip() + "…"
            dr.text((x0 + 10, y0 + ch + 2), t, fill="#111", font=f3)
            bb = info[code]["bbox"]
            dr.text((x0 + 10, y0 + ch + 22), f"{bb[0]} × {bb[1]} × {bb[2]} мм · {info[code]['volume_ml']} см³", fill="#555", font=f3)
        y += ((len(items) + cols - 1) // cols) * (ch + cap)
    png = os.path.join(PREV, "00_print_order_parts.png")
    sheet.save(png)

    def block(g):
        out, tot = [], 0.0
        for fn, code, name, grp, qty, step, note in prt:
            if grp != g:
                continue
            i = info[code]
            tot += i["volume_ml"]
            out.append(f"  {i['file']}\n      {code} — {name}; {qty} шт.; габарит {i['bbox'][0]} × {i['bbox'][1]} × {i['bbox'][2]} мм; "
                       f"об'єм суцільного тіла {i['volume_ml']} см³")
        return out, tot
    a, ta = block(FDM)
    b, tb = block(RESIN)
    big = max(max(info[pp[1]]["bbox"]) for pp in prt)
    T = [f"STICKBOX 01 Monolith ({REV}) — замовлення на 3D-друк оснащення для силіконових форм", "",
         f"15 деталей, усі — по 1 шт. Розміри в міліметрах; масштаб у файлах уже правильний — НЕ масштабувати.",
         "Кожна деталь у файлі вже повернута так, як її друкувати (лежить на столі, Z угору).",
         f"Найбільший розмір серед усіх деталей — {big} мм: усе вміщується в 250 × 250 × 250 мм.",
         "Що є що — на картинці 00_print_order_parts.png.", "",
         "А. FDM, PETG — папка FDM_PETG (9 деталей):", *a,
         f"  Сума об'ємів суцільних тіл: {ta:.0f} см³. Реальна вага менша — залежить від заповнення; її покаже слайсер.",
         "  Налаштування: 4–5 периметрів, заповнення 30–40 %; вушка, фланці й обручі — суцільні.",
         "  Половини каркасів (T02a/T02b, T09a/T09b) друкуються стоячи, без підтримок: обручі знизу скошені під 45°.",
         "  Внутрішню поверхню каркасів (з ключами) після друку бажано зашліфувати P240 і покрити лаком.", "",
         "Б. Смола (SLA / MSLA) — папка SMOLA_resin (6 деталей):", *b,
         f"  Сума об'ємів суцільних тіл: {tb:.0f} см³ (майстри можна друкувати порожнистими — див. нижче).",
         "  Поверхні, з яких знімається силікон, переходять на готовий виріб, тому вони мають бути гладкими, без слідів підтримок:",
         "    T01 і T08 — усі зовнішні поверхні, крім нижньої грані (вона лежить на плиті й силікону не торкається);",
         "    T06a, T06b — внутрішні поверхні (у форму заливають силікон); шпунт і паз на площині роз'єму не шліфувати.",
         "  Логотип на передній грані T01 і знак NFC на верхній — заглиблення 1.0 мм: не заповнювати під час шліфування.",
         "  Якщо друкувати порожнистими: зливні отвори — лише на нижній грані T01/T08, оминаючи отвори під штифти плити",
         "  (3 у T01, 2 у T08);",
         "  у T06a, T06b — лише на зовнішніх гранях, не на площині роз'єму. Цю форму можна друкувати й PETG (FDM): підтримки не потрібні.",
         "  Якщо смолою не друкуєте — напишіть: тоді обговоримо FDM для майстрів (тонкий шар і шліфування до гладкості).", "",
         "НЕ друкувати: силіконові форми, виріб і дошку-основу (вона з фанери 12 мм) — їх у цьому архіві немає.", "",
         "Повна документація до форм — у пакеті для формувальника (STICKBOX_01_v3.8_molds_handoff.zip)."]
    text = "\n".join(T) + "\n"
    txt = os.path.join(PREV, "ЗАМОВЛЕННЯ_НА_ДРУК.txt")
    open(txt, "w", encoding="utf-8").write(text)
    if os.path.exists(ORDER_ZIP):
        os.remove(ORDER_ZIP)
    top = f"STICKBOX_01_{REV}_druk"
    sub = {FDM: "FDM_PETG", RESIN: "SMOLA_resin"}
    with zipfile.ZipFile(ORDER_ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.write(txt, f"{top}/ЗАМОВЛЕННЯ_НА_ДРУК.txt")
        z.write(png, f"{top}/00_print_order_parts.png")
        for fn, code, name, grp, *_ in prt:
            z.write(path_of(fn), f"{top}/{sub[grp]}/{os.path.basename(fn)}")
    print("order zip", ORDER_ZIP, round(os.path.getsize(ORDER_ZIP) / 1e6, 1), "MB; FDM solid", round(ta), "cm3; resin solid", round(tb), "cm3; max", big)


def main():
    # --only T06a,T06b — знімки лише змінених деталей, решта знімків і довідкові STL лишаються як є
    only = sys.argv[sys.argv.index("--only") + 1].split(",") if "--only" in sys.argv else None
    board = export_refs(write=only is None)
    info = measure()
    if "--no-render" not in sys.argv:      # знімки з STL (≈3 хв); з прапорцем — лише аркуш, README і архів
        with tempfile.TemporaryDirectory() as tmp:
            previews(tmp, only)
    overview(info)
    text = readme(info, board)
    folder = {FDM: "1_FDM_PETG", RESIN: "2_resin_SLA", REF: "4_reference_NOT_printed", "board": "4_reference_NOT_printed",
              "product": "4_reference_NOT_printed"}
    if os.path.exists(ZIP):
        os.remove(ZIP)
    top = f"STICKBOX_01_{REV}_tooling_STL"
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.writestr(f"{top}/README.md", text)
        for fn, code, name, grp, *_ in PARTS:
            z.write(path_of(fn), f"{top}/{folder[grp]}/{os.path.basename(fn)}")
        for f in sorted(os.listdir(os.path.join(TOOL, "print"))):
            if f.startswith(f"STICKBOX_01_{REV}_") and f.endswith(".3mf"):
                z.write(os.path.join(TOOL, "print", f), f"{top}/3_slicer_plates_3MF/{f}")
        z.write(os.path.join(TOOL, "print", "README.md"), f"{top}/3_slicer_plates_3MF/README.md")
        for f in sorted(os.listdir(PREV)):
            if f.endswith(".png"):
                z.write(os.path.join(PREV, f), f"{top}/previews/{f}")
    open(os.path.join(PREV, "README.md"), "w").write(text)
    json.dump(info, open(os.path.join(PREV, "tooling_stl_info.json"), "w"), ensure_ascii=False, indent=1)
    order_pack(info)
    bad = [c for c, i in info.items() if not i["watertight"]]
    print("parts", len(info), "not watertight:", bad or "none", "zip", ZIP, round(os.path.getsize(ZIP) / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
