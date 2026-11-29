"""Знімки прямо з STL-файлу для друку (exports/print/STICKBOX_01_<rev>_body_lid.stl) — те, що бачить слайсер або переглядач.

STL → 2 оболонки (корпус, кришка) → GLB (Y угору; вершини розділено на гострих кромках) + переріз корпусу (manifold) →
кадри через render.js (нейтральний сірий матеріал, косе світло для заглиблень 1 мм) → renders/stl/*.png і оглядовий аркуш.

    cd cad/render && /opt/cadenv/bin/python stl_snapshots.py
"""
import json
import os
import subprocess
import sys
import tempfile

import numpy as np
import trimesh
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "cad"))
from stickbox import params as p, brand as B  # noqa: E402
from stickbox.params import v  # noqa: E402
from make_print_file import REV  # noqa: E402

STL = os.path.join(ROOT, "exports", "print", f"STICKBOX_01_{REV}_body_lid.stl")
OUT = os.path.join(ROOT, "renders", "stl")
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def to_yup(mesh):
    q = mesh.copy()
    q.vertices = np.c_[q.vertices[:, 0], q.vertices[:, 2], -q.vertices[:, 1]]   # Z угору → Y угору (фронт −Y → +Z)
    q.fix_normals()
    return trimesh.graph.smooth_shade(q, angle=np.radians(30), facet_minarea=None)   # криві гладкі, кромки чіткі


def glb(path, nodes):
    sc = trimesh.Scene()
    for nn, mesh in nodes.items():
        sc.add_geometry(to_yup(mesh), node_name=nn, geom_name=nn)
    sc.export(path)


def prepare(tmp):
    m = trimesh.load(STL, force="mesh")
    shells = sorted(m.split(only_watertight=False), key=lambda s: -s.volume)
    body, lid = shells[0], shells[1]
    c = (body.bounds[0] + body.bounds[1]) / 2
    for s in (body, lid):            # корпус — у координати виробу (центр X/Y = 0), кришка — поруч, як у файлі
        s.apply_translation([-c[0], -c[1], 0.0])
    # орієнтація: промінь у літеру S має влучити в дно заглиблення логотипа
    pr = B.wordmark_layout()["letters"][0][1].representative_point()
    hit = body.ray.intersects_location(np.array([[pr.x, -v(p.D) / 2 - 5, v(p.LOGO_Z) + pr.y]]), np.array([[0, 1, 0]]),
                                       multiple_hits=False)[0][0][1]
    assert abs(hit - (-v(p.D) / 2 + v(p.LOGO_DEPTH))) < 0.05, hit
    d = p.derived()
    y_cut = d["pocket_cy"]           # переріз через кишеню девайса й резервуар; лишається задня частина
    box = trimesh.creation.box(extents=[200, 200, 200])
    box.apply_translation([0, y_cut + 100, 50])
    sec = trimesh.boolean.intersection([body, box], engine="manifold")
    cap = (sec.face_normals[:, 1] < -0.999) & (np.abs(sec.triangles_center[:, 1] - y_cut) < 0.02)
    glb(os.path.join(tmp, "stl_layout.glb"), {"stl_body": body, "stl_lid": lid})
    glb(os.path.join(tmp, "stl_body.glb"), {"stl_body": body})
    glb(os.path.join(tmp, "stl_section.glb"), {"stl_section": sec.submesh([~cap], append=True), "stl_cut": sec.submesh([cap], append=True)})
    lc = (lid.bounds[0] + lid.bounds[1]) / 2
    info = dict(file=os.path.basename(STL), triangles=int(len(m.faces)), shells=len(shells), watertight=bool(m.is_watertight),
                volume_ml=round(m.volume / 1000, 1), bbox_mm=[round(x, 1) for x in (m.bounds[1] - m.bounds[0])],
                body=dict(triangles=int(len(body.faces)), volume_ml=round(body.volume / 1000, 1),
                          bbox_mm=[round(x, 1) for x in (body.bounds[1] - body.bounds[0])], watertight=bool(body.is_watertight)),
                lid=dict(triangles=int(len(lid.faces)), volume_ml=round(lid.volume / 1000, 1),
                         bbox_mm=[round(x, 1) for x in (lid.bounds[1] - lid.bounds[0])], watertight=bool(lid.is_watertight)),
                section_y=round(float(y_cut), 2))
    return info, float(lc[0]), float(y_cut)


def shots(lidx, y_cut):
    LB = B.logo_block()
    lxc, lzc = sum(LB["x"]) / 2, sum(LB["z"]) / 2
    base = dict(w=1600, h=1200, exposure=0.8, envIntensity=0.38, bg="#e4e1dc", keyIntensity=2.3, fillIntensity=0.45,
                shadowOpacity=0.18, stlColor="#aab0b6",
                nodes={"stl_body": {"material": "stl"}, "stl_lid": {"material": "stl"}, "stl_section": {"material": "stl"},
                       "stl_cut": {"material": "stl_cut"}})
    rake = [-560, 300, 150]          # косе світло зліва-згори: тіні в заглибленнях 1 мм
    t1 = [lidx / 2, 25, 0]
    return [
        ("01_stl_file_as_laid_out.png", "Файл як є: корпус і кришка поруч на столі",
         dict(base, glb="stl_layout.glb", w=1800, h=1100, cam=dict(pos=[t1[0] - 80, 215, 330], target=t1, fov=30), keyPos=[-300, 420, 320])),
        ("02_stl_body_front_left.png", "Корпус: фронт і лівий бік",
         dict(base, glb="stl_body.glb", cam=dict(pos=[-175, 165, 255], target=[0, 44, 0], fov=28), keyPos=[-360, 380, 300])),
        ("03_stl_body_front_ortho.png", "Фронт (ортогонально): логотип — заглиблення 1.0 мм",
         dict(base, glb="stl_body.glb", h=1270, cam=dict(type="ortho", height=104, pos=[0, 47.5, 600], target=[0, 47.5, 0]),
              keyPos=rake, keyIntensity=3.2, ground=False)),
        ("04_stl_logo_relief_closeup.png", "Логотип зблизька (косе світло)",
         dict(base, glb="stl_body.glb", cam=dict(pos=[lxc - 38, lzc + 18, 150], target=[lxc, lzc, 45], fov=30), keyPos=rake, keyIntensity=3.2)),
        ("05_stl_body_top_ortho.png", "Верх: отвір Ø8, знак NFC, кишеня девайса",
         dict(base, glb="stl_body.glb", cam=dict(type="ortho", height=100, pos=[0, 600, 0.001], target=[0, 0, 0], up=[0, 0, -1]),
              keyPos=[-600, 140, 250], keyIntensity=3.2, ground=False)),
        ("06_stl_body_back_right.png", "Зад і правий бік: виїмка 15 × 5 для язичка кришки",
         dict(base, glb="stl_body.glb", cam=dict(pos=[205, 150, -250], target=[0, 40, 0], fov=28), keyPos=[380, 400, -300])),
        ("07_stl_body_from_below.png", "Знизу: гніздо кришки й резервуар",
         dict(base, glb="stl_body.glb", ground=False, cam=dict(pos=[-160, -210, 215], target=[0, 30, 0], fov=28),
              keyPos=[-260, -320, 300], fillIntensity=0.8)),
        ("08_stl_lid.png", "Кришка-лоток: канавка шнура і язичок",
         dict(base, glb="stl_layout.glb", nodes=dict(base["nodes"], stl_body={"visible": False}),
              cam=dict(pos=[lidx - 95, 150, 165], target=[lidx, 4, 0], fov=30), keyPos=[lidx - 300, 420, 250])),
        ("09_stl_body_section.png", f"Переріз корпусу (y = {y_cut:.1f}): Г-резервуар і кишеня девайса",
         dict(base, glb="stl_section.glb", cam=dict(pos=[-95, 105, 265], target=[0, 44, -y_cut], fov=28), keyPos=[-360, 380, 300])),
    ]


def overview(items, info):
    cw, chh, pad, top = 600, 450, 34, 150
    W = cw * 3
    H = top + 3 * (chh + pad) + 10
    sheet = Image.new("RGB", (W, H), "white")
    dr = ImageDraw.Draw(sheet)
    f1, f2, f3 = ImageFont.truetype(FONT, 30), ImageFont.truetype(FONT, 19), ImageFont.truetype(FONT, 17)
    dr.text((20, 16), f"STICKBOX 01 Monolith {REV} — знімки з STL-файлу", fill="#111", font=f1)
    bd, ld = info["body"], info["lid"]
    ntri = f"{info['triangles']:,}".replace(",", " ")
    dr.text((20, 62), f"{info['file']}: {ntri} трикутників, {info['shells']} оболонки, "
                      f"{'закриті (watertight)' if info['watertight'] else 'НЕ закриті'}, {info['volume_ml']} мл, "
                      f"габарит {info['bbox_mm'][0]} × {info['bbox_mm'][1]} × {info['bbox_mm'][2]} мм", fill="#333", font=f2)
    dr.text((20, 92), f"корпус {bd['bbox_mm'][0]} × {bd['bbox_mm'][1]} × {bd['bbox_mm'][2]} мм, {bd['volume_ml']} мл; "
                      f"кришка {ld['bbox_mm'][0]} × {ld['bbox_mm'][1]} × {ld['bbox_mm'][2]} мм, {ld['volume_ml']} мл. "
                      "Мм, Z угору; номінальні розміри виробу (без ×1.002 для форм).", fill="#333", font=f2)
    for i, (fn, cap, _) in enumerate(items):
        im = Image.open(os.path.join(OUT, fn)).convert("RGB")
        im.thumbnail((cw - 10, chh - 10))
        x0, y0 = (i % 3) * cw, top + (i // 3) * (chh + pad)
        sheet.paste(im, (x0 + (cw - im.width) // 2, y0 + (chh - im.height) // 2))
        dr.text((x0 + 12, y0 + chh + 4), f"{fn[:2]}. {cap}", fill="#222", font=f3)
    sheet.save(os.path.join(OUT, "00_stl_snapshots_overview.png"))


def main():
    os.makedirs(OUT, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        info, lidx, y_cut = prepare(tmp)
        items = shots(lidx, y_cut)
        json.dump([dict(s, out=fn) for fn, _, s in items], open(os.path.join(tmp, "shots.json"), "w"), ensure_ascii=False)
        subprocess.run(["node", os.path.join(HERE, "render.js"), os.path.join(tmp, "shots.json"), OUT], check=True, cwd=HERE)
    json.dump(info, open(os.path.join(OUT, "stl_info.json"), "w"), ensure_ascii=False, indent=1)
    overview(items, info)
    print(json.dumps(info, ensure_ascii=False))


if __name__ == "__main__":
    main()
