"""Рисунки розбірної форми сердечника T06a + T06b (v3.8.1): розкрита форма, стик у розрізі, порядок розкриття.

Запуск: cd cad && /opt/cadenv/bin/python make_core_mold_figs.py [--prep | --parts]
  --prep — лише GLB і список кадрів; --parts — окремі зображення T05, T06b, T06a (renders/43–45)
Результат: renders/40_core_mold_split_open.png, 41_core_mold_split_joint.png, 42_core_mold_split_steps.png"""
import json
import math
import os
import subprocess
import sys

import cadquery as cq
from cadquery import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stickbox import molds as M, export as X  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
GLB = os.path.join(HERE, "render", "glb")
TMP = os.path.join(GLB, "core_mold")             # кадри (проміжні, не в git)
REN = os.path.join(HERE, "..", "renders")
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
COL = dict(a="#c9ced3", b="#aeb6bd", accent="#24b6c2")


def flip(s):
    """Положення заливки силікону: відкритою стороною догори."""
    return s.rotate(Vector(0, 0, 0), Vector(1, 0, 0), 180)


def groove_skin():
    """Тонка плівка на стінках паза — щоб у рендері його було видно кольором."""
    sp = M.core_mold_spec()
    w, h, e = M.CM_TG_B / 2 + M.CM_TG_CLEAR * math.sqrt(2), M.CM_TG_H + M.CM_TG_TIP, 0.5
    g = M._cm_band(sp, w + e, w - h, sp["xs"] - e, sp["xs"] + h)
    t = 0.12
    inner = M._cm_band(sp, w + e - t, w - h - t, sp["xs"] - e, sp["xs"] + h - t)
    return g.cut(inner).intersect(M.box(sp["xs"], 300, -300, 300, sp["zr"], 300))


def bolts(dx=0.0):
    """6 болтів M4 × 20 з шайбами й гайками, положення складеної форми (dx — зсув уздовж осі болта)."""
    sp = M.core_mold_spec()
    T = M.CM_FL_T
    out = None
    for y in sp["bolts_y"]:
        for z in sp["bolts_z"]:
            c = lambda r, L, x: cq.Solid.makeCylinder(r, L, Vector(sp["xs"] + x + dx, y, z), Vector(1, 0, 0))
            hexa = (cq.Workplane("YZ", origin=(sp["xs"] - T - 0.8 - 3.2 + dx, y, z)).polygon(6, 7.0 / math.cos(math.radians(30)))
                    .extrude(3.2).val())
            parts = [c(4.5, 0.8, T), c(3.5, 4.0, T + 0.8), c(2.0, 20.0, T + 0.8 - 20.0), c(4.5, 0.8, -T - 0.8), hexa]
            for q in parts:
                out = q if out is None else out.fuse(q)
    return out


def dowels(up=0.0):
    """2 болти M4 × 16 — знімні штифти мосту T05 (крізь отвори Ø4.3 вушок у гнізда Ø4.2)."""
    sp = M.core_mold_spec()
    zb0 = sp["zr"] - M.BRIDGE_T - up
    out = None
    for (x, y) in sp["pins"]:
        for q in (M.cyl(2.0, zb0, zb0 + 16.0, x, y), M.cyl(3.5, zb0 - 4.0, zb0, x, y)):
            out = q if out is None else out.fuse(q)
    return out


def shift(s, x=0.0, y=0.0, z=0.0):
    return s.translate(Vector(x, y, z))


def scenes():
    a, b = M.core_mold_halves()
    sp = M.core_mold_spec()
    core = M.core_silicone()
    t05 = M.core_spine_and_bridge()
    tongue = M.core_mold_tongue().intersect(M.box(sp["xs"], 300, -300, 300, -300, 300))
    a_body = a.cut(tongue)
    skin = groove_skin()
    # 1) «розкрита книжка»: обидві площини роз'єму повернуто до глядача
    hx, hy = sp["xs"], sp["fl"][0][0]
    rot = lambda s, ang, dx: s.rotate(Vector(hx, hy, 0), Vector(hx, hy, 1), ang).translate(Vector(dx, 0, 0))
    ang = 52.0
    open_ = [("half_a", flip(rot(a_body, ang, -14)), "mold"), ("tongue", flip(rot(tongue, ang, -14)), "oring"),
             ("half_b", flip(rot(b, -ang, 14)), "mold"), ("groove", flip(rot(skin, -ang, 14)), "oring")]
    # 2) складена з болтами і мостом T05
    z_up = lambda s: flip(s)
    st1 = [("half_a", z_up(a), "mold"), ("half_b", z_up(b), "mold"), ("core", z_up(core), "silicone"), ("bridge", z_up(t05), "print"),
           ("bolts", z_up(bolts()), "steel"), ("dowels", z_up(dowels()), "steel")]
    d1 = 34.0
    st2 = [("half_a", z_up(a), "mold"), ("half_b", z_up(shift(b, d1)), "mold"), ("groove", z_up(shift(skin, d1)), "oring"),
           ("core", z_up(core), "silicone"), ("bridge", z_up(t05), "print")]
    L = -M.CM_LIFT
    st3 = [("half_a", z_up(a_body), "mold"), ("tongue", z_up(tongue), "oring"), ("core", z_up(shift(core, 0, 0, L)), "silicone"),
           ("bridge", z_up(shift(t05, 0, 0, L)), "print")]
    st4 = [("half_a", z_up(a_body), "mold"), ("tongue", z_up(tongue), "oring"), ("core", z_up(shift(core, 78, 0, L)), "silicone"),
           ("bridge", z_up(shift(t05, 78, 0, L)), "print")]
    return dict(open=open_, step1=st1, step2=st2, step3=st3, step4=st4)


MATS = {"half_a": "stl", "half_b": "stl", "tongue": "oring", "groove": "oring", "core": "silicone_pink",
        "bridge": "print", "bolts": "print_grey", "dowels": "print_grey"}


def framed(glb, view, aspect, k=1.0, fov=30.0):
    """Камера, що вміщує модель: ціль — центр габариту, відстань — за кулею габариту."""
    import numpy as np
    import trimesh
    lo, hi = trimesh.load(os.path.join(TMP, glb)).bounds
    c, r = (lo + hi) / 2, float(np.linalg.norm(hi - lo)) / 2
    n = np.array(view) / np.linalg.norm(view)
    dist = k * r / math.sin(math.radians(fov / 2)) * (1.0 if aspect >= 1 else 1 / aspect)
    return dict(pos=np.round(c + n * dist, 1).tolist(), target=np.round(c, 1).tolist(), fov=fov)


def prep():
    os.makedirs(TMP, exist_ok=True)
    sc = scenes()
    for k, items in sc.items():
        X.export_glb(items, os.path.join(TMP, f"{k}.glb"), tol=0.05, ang=0.12)
    base = dict(defaultMaterial=MATS, oringColor="#12a3b0", stlColor="#9aa3ab", bg="#f1eee9", exposure=0.85, envIntensity=0.75,
                shadowOpacity=0.16, groundY=-M.core_mold_spec()["zf"] - 0.2)
    shots = [dict(base, glb="open.glb", out="open.png", w=1800, h=1150, keyPos=[-260, 520, 420],
                  cam=framed("open.glb", (0.0, 0.62, 0.78), 1800 / 1150, k=0.80))]
    for i in range(1, 5):                                 # однаковий масштаб у всіх кадрах: ціль — за першим
        cam = framed("step1.glb", (0.50, 0.52, 0.70), 1.25, k=0.86)
        tx = 34.0 if i == 4 else 12.0 if i == 2 else 0.0
        cam = dict(cam, pos=[cam["pos"][0] + tx, *cam["pos"][1:]], target=[cam["target"][0] + tx, *cam["target"][1:]])
        shots.append(dict(base, glb=f"step{i}.glb", out=f"step{i}.png", w=1000, h=800, keyPos=[-240, 460, 300], cam=cam))
    with open(os.path.join(TMP, "shots.json"), "w") as f:
        json.dump(shots, f, indent=1)
    return shots


def joint_figure(path):
    """Стик у розрізі з реальних тіл: горизонтально через задню стінку (рівень болта) і вертикально через дно (y = 0)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.path import Path
    from matplotlib.patches import PathPatch
    from stickbox.core_mold_check import _ordered
    sp = M.core_mold_spec()
    a, b = M.core_mold_halves()
    zb = sp["bolts_z"][1]

    def polys(s, axis, at, u, w):
        bx = M.box(-300, 300, -300, 300, at, at + 0.01) if axis == "z" else M.box(-300, 300, at, at + 0.01, -300, 300)
        out = []
        for f in s.intersect(bx).Faces():
            n = f.normalAt()
            nn = n.z if axis == "z" else n.y
            c = f.Center().z if axis == "z" else f.Center().y
            if abs(nn) > 0.99 and abs(c - at) < 1e-6:
                rings = []
                for wr in [f.outerWire()] + f.innerWires():
                    rings.append([(getattr(p, u), getattr(p, w)) for e in _ordered(wr) for p in e])
                out.append(rings)
        return out

    def draw(ax, rings_list, fc, hatch):
        for rings in rings_list:
            verts, codes = [], []
            for r in rings:
                verts += r + [r[0]]
                codes += [Path.MOVETO] + [Path.LINETO] * (len(r) - 1) + [Path.CLOSEPOLY]
            ax.add_patch(PathPatch(Path(verts, codes), facecolor=fc, edgecolor="#2b2f33", lw=1.1, hatch=hatch))

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(13, 6.3))
    A, B = "#c9ced3", "#e9ecee"
    # горизонтальний розріз по осі середнього болта: x — поперек роз'єму, y — назовні (до фланця)
    draw(a1, polys(a, "z", zb, "x", "y"), A, "")
    draw(a1, polys(b, "z", zb, "x", "y"), B, "")
    yb = sp["yb"]
    a1.set_xlim(-17, 17)
    a1.set_ylim(36.5, 67)
    a1.set_title("Задня стінка, розріз на рівні болта (вигляд згори)", fontsize=11)
    a1.text(-12.5, 45, "T06a", fontsize=11, ha="center")
    a1.text(12.5, 45, "T06b", fontsize=11, ha="center")
    a1.text(0, 38.0, "порожнина (силікон)", fontsize=9, ha="center", color="#b0544b")
    a1.text(0, sp["bolts_y"][1], "отвір Ø4.5 під болт M4 × 20", fontsize=9, ha="center", va="center", color="#444")
    d1 = dict(arrowstyle="<->", lw=0.8, color="#1c7f88", shrinkA=0, shrinkB=0)
    for xa in (-M.CM_FL_T, 0.0):                          # товщина фланців
        a1.annotate("", xy=(xa, 65.0), xytext=(xa + M.CM_FL_T, 65.0), arrowprops=d1)
        a1.text(xa + M.CM_FL_T / 2, 65.25, f"{M.CM_FL_T:g}", ha="center", va="bottom", fontsize=10, color="#1c7f88")
    a1.annotate("шпунт", xy=(0.9, yb), xytext=(-12.5, 53.6), fontsize=9, arrowprops=dict(arrowstyle="-", lw=0.7))
    a1.annotate("паз", xy=(M.CM_TG_H + 0.2, yb), xytext=(10.5, 53.6), fontsize=9, arrowprops=dict(arrowstyle="-", lw=0.7))
    # вертикальний розріз через дно по осі y = 0: x — поперек роз'єму, z — донизу
    draw(a2, [[[(x, -z) for x, z in r] for r in rr] for rr in polys(a, "y", 0.0, "x", "z")], A, "")
    draw(a2, [[[(x, -z) for x, z in r] for r in rr] for rr in polys(b, "y", 0.0, "x", "z")], B, "")
    zc = -sp["zc"]
    h, hb = M.CM_TG_H, M.CM_TG_B / 2
    a2.set_xlim(-8.5, 8.5)
    a2.set_ylim(-sp["zf"] - 2.2, -sp["zf"] + 12.0)
    a2.set_title("Дно, розріз посередині — шпунт у пазу", fontsize=11)
    a2.text(-6.2, zc - 4.2, "T06a", fontsize=11, ha="center")
    a2.text(6.4, zc - 4.2, "T06b", fontsize=11, ha="center")
    a2.text(0, -sp["zf"] + 11.2, "порожнина (силікон)", fontsize=9, ha="center", color="#b0544b")
    dim = dict(arrowstyle="<->", lw=0.8, color="#1c7f88", shrinkA=0, shrinkB=0)
    a2.annotate("", xy=(-2.4, zc - hb), xytext=(-2.4, zc + hb), arrowprops=dim)
    a2.text(-2.7, zc, f"{M.CM_TG_B:g}", ha="right", va="center", fontsize=10, color="#1c7f88")
    a2.annotate("", xy=(0, zc + hb + 1.1), xytext=(h, zc + hb + 1.1), arrowprops=dim)
    a2.text(h / 2, zc + hb + 1.35, f"{h:g}", ha="center", va="bottom", fontsize=10, color="#1c7f88")
    a2.annotate(f"зазор {M.CM_TG_CLEAR:g} по боках", xy=(1.1, zc + hb - 1.05), xytext=(3.1, zc + 3.4), fontsize=9,
                arrowprops=dict(arrowstyle="-", lw=0.7))
    a2.annotate(f"зазор {M.CM_TG_TIP:g} під вершиною", xy=(h + 0.18, zc), xytext=(3.6, zc + 0.9), fontsize=9,
                arrowprops=dict(arrowstyle="-", lw=0.7))
    a2.annotate("боки 45°", xy=(1.0, zc - hb + 1.0), xytext=(3.1, zc - 2.6), fontsize=9, arrowprops=dict(arrowstyle="-", lw=0.7))
    for ax in (a1, a2):
        ax.set_aspect("equal")
        ax.axis("off")
    fig.suptitle("T06a + T06b: шпунт і паз по всьому периметру роз'єму (стінка → дно → стінка), розміри в мм", fontsize=12.5, x=0.5)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(path, dpi=160)
    plt.close(fig)


def sheet(items, cols, path, title, tile):
    from PIL import Image, ImageDraw, ImageFont
    F, Fb = ImageFont.truetype(FONT, 24), ImageFont.truetype(FONT.replace("Sans.ttf", "Sans-Bold.ttf"), 32)
    w, h = tile
    rows = (len(items) + cols - 1) // cols
    cap = 74
    out = Image.new("RGB", (cols * w, 66 + rows * (h + cap)), "white")
    d = ImageDraw.Draw(out)
    d.text((20, 14), title, font=Fb, fill="#222")
    for i, (png, text) in enumerate(items):
        x, y = (i % cols) * w, 66 + (i // cols) * (h + cap)
        for j, line in enumerate(text.split("\n")):
            d.text((x + 16, y + 8 + 30 * j), line, font=F, fill="#222")
        out.paste(Image.open(png).convert("RGB").resize((w, h)), (x, y + cap))
    out.save(path)


# окремі зображення трьох деталей (як вони стоять у складеній формі): файл STL, ракурс у системі STL, колір
PARTS = [("43_part_T05_core_spine_bridge.png", "T05_core_spine_bridge", True, (0.62, 0.30, -0.80), "#a06a36"),
         ("44_part_T06b_core_mold_right.png", "T06b_core_mold_right", False, (-0.80, 0.62, -0.62), "#a9b2ba"),
         ("45_part_T06a_core_mold_left.png", "T06a_core_mold_left", False, (0.80, 0.62, -0.62), "#98a3ac")]


def fit_view(V, view, aspect, fov=26.0, fill=0.86):
    """Камера з напряму view, у якій контур деталі стоїть рівно по центру й займає fill кадру. Повертає (cam, «праворуч»)."""
    import numpy as np
    n = np.array(view, float) / np.linalg.norm(view)
    right = np.cross([0.0, 1.0, 0.0], n)
    right /= np.linalg.norm(right)
    up = np.cross(n, right)
    t, dist = (V.min(0) + V.max(0)) / 2, 600.0
    th = math.tan(math.radians(fov / 2))
    for _ in range(12):
        d = V - (t + n * dist)
        z = -(d @ n)
        x, y = (d @ right) / (z * th * aspect), (d @ up) / (z * th)
        cx, cy = (x.min() + x.max()) / 2, (y.min() + y.max()) / 2
        t = t + right * cx * dist * th * aspect + up * cy * dist * th
        dist *= max(x.max() - x.min(), y.max() - y.min()) / 2 / fill
    return dict(pos=np.round(t + n * dist, 2).tolist(), target=np.round(t, 2).tolist(), fov=fov), right


def parts():
    """Кожна деталь — окремим кадром, прямо з файлів для друку (T05 перевернуто мостом догори, як на формі)."""
    import numpy as np
    import trimesh
    os.makedirs(TMP, exist_ok=True)
    shots = []
    for out, stem, over, view, color in PARTS:
        m = trimesh.load(os.path.join(HERE, "..", "tooling", "stl", stem + ".stl"), force="mesh")
        V = m.vertices * ((1, -1, -1) if over else (1, 1, 1))           # поворот на 180° навколо X — без дзеркала
        V = V - [(V[:, 0].min() + V[:, 0].max()) / 2, (V[:, 1].min() + V[:, 1].max()) / 2, V[:, 2].min()]
        q = trimesh.Trimesh(np.c_[V[:, 0], V[:, 2], -V[:, 1]], m.faces, process=False)      # Z угору → Y угору
        q.merge_vertices()
        sc = trimesh.Scene()
        sc.add_geometry(trimesh.graph.smooth_shade(q, angle=np.radians(30), facet_minarea=None), node_name="part", geom_name="part")
        glb = stem + ".glb"
        sc.export(os.path.join(TMP, glb))
        cam, right = fit_view(q.vertices, view, 4 / 3, fill=0.78 if over else 0.86)
        env, key = (0.42, 1.9) if over else (0.80, 1.35)      # плита T05 майже горизонтальна — менше відблиску оточення
        shots.append(dict(glb=glb, out=out, w=2000, h=1500, nodes={"part": {"material": "stl"}}, stlColor=color, bg="#f3f1ed",
                          exposure=0.80, envIntensity=env, keyIntensity=key, fillIntensity=0.35, shadowOpacity=0.12, groundY=-0.2,
                          cam=cam, keyPos=np.round(np.array(cam["pos"]) * 0.8 - right * 190 + [0, 210, 0], 1).tolist()))
    with open(os.path.join(TMP, "parts.json"), "w") as f:
        json.dump(shots, f, indent=1)
    subprocess.run(["node", os.path.join(HERE, "render", "render.js"), os.path.join(TMP, "parts.json"), REN], check=True)


STEPS = ["1. Форма складена: 6 болтів M4 × 20, міст T05\nна обідку, 2 болти M4 × 16 — знімні штифти",
         "2. Силікон застиг: вийняти 2 штифти й 6 болтів,\nзняти праву половину T06b вбік",
         f"3. Підняти сердечник за міст T05 на {M.CM_LIFT:g} мм —\nвін сходить зі шпильки отвору й кишені NFC",
         "4. Відвести вправо й вийняти.\nРозрізати нічого не треба"]


def main():
    if "--parts" in sys.argv:
        return parts()
    shots = prep()
    if "--prep" in sys.argv:
        return
    subprocess.run(["node", os.path.join(HERE, "render", "render.js"), os.path.join(TMP, "shots.json"), TMP], check=True)
    from PIL import Image
    Image.open(os.path.join(TMP, "open.png")).convert("RGB").save(os.path.join(REN, "40_core_mold_split_open.png"))
    joint_figure(os.path.join(REN, "41_core_mold_split_joint.png"))
    sheet([(os.path.join(TMP, f"step{i}.png"), STEPS[i - 1]) for i in range(1, 5)], 2,
          os.path.join(REN, "42_core_mold_split_steps.png"), "Розбірна форма сердечника T06a + T06b: як її відкривати", (1000, 800))
    print("ok", len(shots), "кадрів")


if __name__ == "__main__":
    main()
