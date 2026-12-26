"""CAD-пакет STICKBOX 01: STEP виробу (збірка + деталі), STEP оснащення форм, креслення A3 і параметричне джерело.

Запуск: python make_cad_package.py   (після build_all.py і make_drawings.py)
Результат: exports/cad/STICKBOX_01_<rev>_CAD.zip і exports/cad/README.md (те саме, що README в архіві)
Кожен STEP перед пакуванням відкривається знову: перевірка коректності тіл, об'єм, габарит.
"""
import datetime
import os
import re
import zipfile

import cadquery as cq

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REV = "v3.8"
OUT = os.path.join(ROOT, "exports", "cad")
ZIP = os.path.join(OUT, f"STICKBOX_01_{REV}_CAD.zip")

PRODUCT = [   # файл, що це, матеріал
    ("00_STICKBOX_01_Monolith_assembly", "Збірка виробу: усі деталі на місцях, з назвами й кольорами", "—"),
    ("01_body_concrete", "Корпус (моноліт)", "декоративний бетон"),
    ("02_lid_concrete", "Кришка (схована в дні, з язичком)", "декоративний бетон"),
    ("03_seal_silicone_sponge_cord_D4_installed", "Ущільнювач у канавці кришки (встановлений, стиснутий)", "шнур-губка силікон Ø4, покупний"),
    ("03b_seal_sponge_cord_D4_free_loop", "Ущільнювач — відріз 338 мм у вільному стані (петля)", "шнур-губка силікон Ø4, покупний"),
    ("04_felt_pad_device_pocket", "Повстяна підкладка на дно кишені девайса", "повсть 2 мм на клеї, покупна"),
    ("07_paint_mask_GRAPHITE_4B4D4B_STICK_and_mark_i", "Фарба в заглибленнях: «STICK» і знак «i» — стік і «крапка» (Brand Graphite #4B4D4B)", "фарба (тіло заливки)"),
    ("08_paint_mask_TIFFANY_24B6C2_BOX_swoosh_NFC", "Фарба в заглибленнях: «BOX», хвиля знака і знак NFC на верху (Brand Tiffany #24B6C2)", "фарба (тіло заливки)"),
    ("90_ref_IQOS_ILUMA_ONE_envelope", "Довідково: габарит девайса IQOS ILUMA ONE (для посадки)", "—"),
    ("91_ref_NFC_tag_D25_purchased", "Довідково: NFC-мітка Ø25 (покупна, клеїться в кишеню стелі)", "—"),
]
TOOLING = [
    ("T01_body_master", "Майстер-модель зовнішньої форми корпусу", "смола"),
    ("T02a_body_frame_front", "Каркас форми корпусу, передня половина", "PETG"),
    ("T02b_body_frame_back", "Каркас форми корпусу, задня половина", "PETG"),
    ("T03_body_base_plate", "Плита заливки силікону (корпус)", "PETG"),
    ("T04_finger_stiffener", "Ребро «пальця» кишені (лишається в силіконі)", "PETG"),
    ("T05_core_spine_bridge", "Хребет сердечника з мостом", "PETG"),
    ("T06a_core_mold_left", "Форма силіконової чашки сердечника, ліва половина (шпунт)", "смола"),
    ("T06b_core_mold_right", "Форма силіконової чашки сердечника, права половина (паз)", "смола"),
    ("T08_lid_master", "Майстер-модель кришки", "смола"),
    ("T09a_lid_frame_front", "Каркас форми кришки, передня половина", "PETG"),
    ("T09b_lid_frame_back", "Каркас форми кришки, задня половина", "PETG"),
    ("T10_lid_base_plate", "Плита заливки силікону (кришка)", "PETG"),
    ("T13_gauge_hole_go_7p90", "Прохідний калібр отвору Ø7.90", "смола"),
    ("T14_gauge_stick_heets", "Імітатор стіка HEETS Ø7.42 × 45", "смола"),
    ("T17_stiffener_holder", "Тримач ребра T04 на час заливки силікону", "PETG"),
]
TOOLING_REF = [
    ("T07_ref_cast_part_core_silicone", "Довідково: силіконова чашка сердечника (відливається у T06a + T06b)", "силікон"),
    ("T15_ref_outer_silicone_mold_body", "Довідково: силіконовий блок форми корпусу (відливається в T02 навколо T01)", "силікон"),
    ("T16_ref_silicone_mold_lid", "Довідково: силіконовий блок форми кришки (відливається в T09 навколо T08)", "силікон"),
]
SOURCE_FILES = ["build_all.py", "make_drawings.py", "make_reports.py", "cost.py", "render_prep.py", "make_viewer_glb.py",
                "make_print_file.py", "make_tooling_plates.py", "make_handoff.py", "make_cad_package.py", "run_tests.py",
                "fill_capacity.py"]


def inspect(path):
    """Відкрити STEP заново: кількість тіл, коректність, об'єм (мл), габарит (мм)."""
    shp = cq.importers.importStep(path)
    sols = [s for v_ in shp.vals() for s in v_.Solids()]
    comp = cq.Compound.makeCompound(sols)
    bb = comp.BoundingBox()
    return dict(solids=len(sols), valid=all(s.isValid() for s in sols), volume_ml=sum(s.Volume() for s in sols) / 1000,
                bbox=(bb.xlen, bb.ylen, bb.zlen))


def table(rows, folder, src_dir):
    out, info = [], []
    for name, what, mat in rows:
        p = os.path.join(src_dir, name + ".step")
        r = inspect(p)
        info.append((name, r))
        bx = " × ".join(f"{q:.1f}" for q in r["bbox"])
        out.append(f"| `{folder}/{name}.step` | {what} | {mat} | {r['volume_ml']:.1f} | {bx} | {'так' if r['valid'] else '**НІ**'} |")
    return out, info


def readme(prod_rows, tool_rows, ref_rows, names):
    today = datetime.date.today().isoformat()
    L = [f"# STICKBOX 01 Monolith — CAD-модель ({REV})", "",
         f"Дата збірки пакета: {today}. Розміри — **міліметри**. Формат — **STEP AP214** (точна B-Rep геометрія: "
         "Fusion 360, SolidWorks, Onshape, FreeCAD, КОМПАС-3D, Inventor, Rhino, CATIA). Кожен файл перед пакуванням "
         "відкрито заново й перевірено: тіла коректні, об'єм і габарит — у таблицях нижче.", "",
         "## Що в архіві", "",
         "| Тека | Вміст |", "|---|---|",
         "| `01_product_STEP/` | Виріб: **збірка** (`00_…assembly.step`, деталі з назвами й кольорами) і кожна деталь окремо |",
         "| `02_tooling_STEP/` | Оснащення для силіконових форм і лиття: майстри, розбірні каркаси, плити, сердечник, калібри; "
         "`reference/` — тіла силіконових форм (як мають вийти) |",
         "| `03_drawings/` | Креслення A3 (7 аркушів, PDF): корпус, розрізи, кришка, збірка й специфікація, схема лиття, артворк логотипа (знак над написом) |",
         "| `04_parametric_source/` | Параметрична модель (Python, CadQuery/OpenCASCADE): усі розміри — у `cad/stickbox/params.py` |", "",
         "## Система координат", "",
         "* Виріб: **Z — угору**, початок координат — центр опорної площини (низ корпусу й кришки на z = 0).",
         "* Фронт (логотип STICKBOX) — сторона **−Y**; задня грань із виїмкою язичка — **+Y**; тримач девайса — справа (**+X**).",
         "* Оснащення (`02_tooling_STEP`) — у координатах збірки форм і **вже збільшене на 1.002** (компенсація усадки бетону й "
         "силікону). Не масштабувати повторно.", "",
         "## Виріб", "",
         "| Файл | Що це | Матеріал | Об'єм, мл | Габарит X × Y × Z, мм | Тіла коректні |", "|---|---|---|---|---|---|"]
    L += prod_rows
    L += ["", f"Деталі збірки: {', '.join('`' + n + '`' for n in names)}.", "",
          "## Оснащення", "",
          "| Файл | Що це | Друк / матеріал | Об'єм, мл | Габарит X × Y × Z, мм | Тіла коректні |", "|---|---|---|---|---|---|"]
    L += tool_rows + ref_rows
    L += ["", "Столи для друку оснащення (3MF, 256 × 256) — `tooling/print/` у репозиторії; ТЗ і повний пакет для виробника "
          "силіконових форм — `handoff/`.", "",
          "## Як відкрити", "",
          "* **Fusion 360:** Файл → Відкрити → Відкрити з мого комп'ютера → `.step` (або Upload у Data Panel).",
          "* **SolidWorks:** Файл → Відкрити → тип STEP AP203/214 → збірка відкриється як збірка з деталями.",
          "* **Onshape:** Import → вибрати файл; FreeCAD: Файл → Імпорт; КОМПАС-3D: Файл → Відкрити (STEP).",
          "* STEP не містить дерева побудови: це точна геометрія. Щоб змінити розміри й перебудувати все (деталі, оснащення, "
          "креслення, перевірки), змінюють `params.py` у параметричній моделі.", "",
          "## Параметрична модель (04_parametric_source)", "",
          "Python 3.13, CadQuery 2.8 (OpenCASCADE 7.9), numpy, scipy, shapely, trimesh, matplotlib; для симуляції місткості — "
          "MuJoCo. Шрифт напису — Montserrat ExtraBold (SIL OFL 1.1, ліцензія поруч у `fonts/`).", "",
          "```", "cd cad",
          "python build_all.py        # STEP/STL/3MF виробу й оснащення + аналіз",
          "python make_drawings.py    # креслення (SVG)",
          "python run_tests.py        # віртуальне лиття і всі перевірки (PASS/WARN/FAIL)",
          "python make_cad_package.py # цей архів", "```", "",
          "Кожен параметр у `params.py` має статус (CLIENT — рішення замовника, DESIGN — інженерне, ASSUME — припущення, яке "
          "підтверджують випробування прототипу).", ""]
    return "\n".join(L)


def main():
    os.makedirs(OUT, exist_ok=True)
    pstep, tstep = os.path.join(ROOT, "exports", "step"), os.path.join(ROOT, "tooling", "step")
    prod_rows, prod_info = table(PRODUCT, "01_product_STEP", pstep)
    tool_rows, tool_info = table(TOOLING, "02_tooling_STEP", tstep)
    ref_rows, ref_info = table(TOOLING_REF, "02_tooling_STEP/reference", tstep)
    asm = open(os.path.join(pstep, "00_STICKBOX_01_Monolith_assembly.step"), encoding="latin-1").read()
    names = [n for n in re.findall(r"PRODUCT\('([^']*)'", asm) if n != "STICKBOX_01_Monolith"]
    bad = [n for n, r in prod_info + tool_info + ref_info if not r["valid"]]
    assert not bad, f"некоректні тіла: {bad}"
    text = readme(prod_rows, tool_rows, ref_rows, names)
    open(os.path.join(OUT, "README.md"), "w", encoding="utf-8").write(text)
    with zipfile.ZipFile(ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.writestr("README.md", text)
        for n, _, _ in PRODUCT:
            z.write(os.path.join(pstep, n + ".step"), f"01_product_STEP/{n}.step")
        for n, _, _ in TOOLING:
            z.write(os.path.join(tstep, n + ".step"), f"02_tooling_STEP/{n}.step")
        for n, _, _ in TOOLING_REF:
            z.write(os.path.join(tstep, n + ".step"), f"02_tooling_STEP/reference/{n}.step")
        z.write(os.path.join(ROOT, "drawings", "STICKBOX_01_Monolith_drawings_A3.pdf"), "03_drawings/STICKBOX_01_Monolith_drawings_A3.pdf")
        cad = os.path.join(ROOT, "cad")
        for fn in SOURCE_FILES:
            z.write(os.path.join(cad, fn), f"04_parametric_source/cad/{fn}")
        for fn in sorted(os.listdir(os.path.join(cad, "stickbox"))):
            if fn.endswith(".py"):
                z.write(os.path.join(cad, "stickbox", fn), f"04_parametric_source/cad/stickbox/{fn}")
        for fn in sorted(os.listdir(os.path.join(cad, "fonts"))):
            z.write(os.path.join(cad, "fonts", fn), f"04_parametric_source/cad/fonts/{fn}")
        z.write(os.path.join(ROOT, "reports", "parameters.json"), "04_parametric_source/parameters.json")
    with zipfile.ZipFile(ZIP) as z:
        n, size = len(z.infolist()), sum(i.file_size for i in z.infolist())
    print(f"ok {os.path.relpath(ZIP, ROOT)}: {n} файлів, {size / 1e6:.1f} МБ → {os.path.getsize(ZIP) / 1e6:.1f} МБ; "
          f"деталі збірки: {len(names)}")
    for n, r in prod_info:
        print(f"  {n}: тіл {r['solids']}, {r['volume_ml']:.1f} мл, {' × '.join(f'{q:.1f}' for q in r['bbox'])}, valid={r['valid']}")


if __name__ == "__main__":
    main()
