"""Етап 1 — проєкт трикутної коробки Ф2-Б під STICKBOX 01 (α = 60°, ручки Р-Т1).

Рішення замовника 2026-12-07: схили лягають на передній і задній верхні ребра виробу (Ф2), одна заготовка без клею
(Б), дві стрічкові ручки-«вісімки»: кільце під дном і петля над гребенем (Р-Т1), рівносторонній переріз (α = 60°).
Скрипт:
  1. будує заготовку для серії зразків затиску (зазор схил ↔ ребро 0 / −0.5 / −1.0 мм; від'ємний — натяг) і
     перевіряє кожну: посадка, перетини, перекриття з виробом; номінал — ще й по кроках складання;
  2. експортує розгортки 1:1 (PDF і DXF із шарами CUT / CREASE) і креслення з розмірами;
  3. розміщує друк на зовнішньому боці: графітова заливка з вилітом, білі елементи — вивороткою (без фарби, білий
     шар картону), бірюзові — фарбою; орієнтацію кожного елемента рахує зі складеної 3D-моделі, тож він читається
     прямо на своїй грані; перевіряє відступи від бігів і від смуг стрічки;
  4. макет пломби 26 × 80 мм і креслення ручки-«вісімки» (довжини зі шляху стрічки в моделі);
  5. рендер із тим самим друком: коробка спереду, ззаду, збоку, розріз; пакування й розпакування по кроках; аркуші.

Запуск: /opt/cadenv/bin/python packaging/design_f2b.py [--no-render]"""
import json
import math
import os
import subprocess
import sys

import numpy as np
import trimesh
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import PathPatch  # noqa: E402
from matplotlib.path import Path as MPath  # noqa: E402
from shapely import affinity  # noqa: E402
from shapely.geometry import Polygon, box as sbox  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "cad"))
import study_tri_run as S  # noqa: E402  (спільне з етапом 0б: стрічка, пломба, логотип, камера, виріб)
from boxkit import export, checks, triangle as tr  # noqa: E402
from stickbox import brand  # noqa: E402

OUT = os.path.join(HERE, "design_f2b")
BUILD = os.path.join(OUT, "_build")                    # GLB для рендера (не в git)
AXIS, ALPHA, T = "x", 60, S.T                          # Ф2, α = 60°, картон 1.5 мм (мікрогофра E — припущення)
GAPS = (0.0, -0.5, -1.0)                               # серія зразків затиску, мм
BELT = S.ORI["x"]["belt"]                              # пояси стрічок ±42 мм від середини
RIB_W = S.RIB_W                                        # ширина стрічки 25 мм — приклад
BLEED = 3.0                                            # виліт друку за лінію різу
INK = dict(graphite="#4B4D4B", tiffany="#24B6C2")      # кольори бренду (брендбук); білий — без фарби
W_FRONT = min(54.0, 2 * (BELT - RIB_W / 2) - 8.0)      # логотип на передньому схилі між стрічками: 51 мм
W_BACK = 44.0                                          # напис на задньому схилі
H_END = 40.0                                           # знак на торцях (висота)
SEAL_W, SEAL_LEN, SEAL_BLEED, SEAL_R = S.SEAL_W, 2 * S.SEAL_L, 2.0, 2.0   # пломба 26 × 80, виліт 2, кути R2
LIFT = 0.3                                             # друк і внутрішній шар у рендері — на 0.3 мм від картону (інакше
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"  # точності карти тіней бракує й на друці «зерно»)
FONT_B = FONT.replace("Sans.ttf", "Sans-Bold.ttf")


def gtag(g):
    return "0" if g == 0 else f"m{abs(g):.1f}".replace(".", "")


def make(gap):
    f = tr.fit(S.body, AXIS, ALPHA, T, gap=gap)
    d = tr.tri_wrap(f, S.body)
    M, err = tr.placement(d, f)
    return f, d, M, err


def uk(n):
    if n == "base":
        return "дно"
    if n == "slope_F":
        return "передній схил (лицьовий)"
    if n == "slope_B":
        return "задній схил"
    if n == "ridge_tuck":
        return "язик гребеня"
    if n in ("end_L", "end_R"):
        return "лівий торець" if n == "end_L" else "правий торець"
    if "_tuck" in n:
        return "язик"
    return n


# ---------------------------------------------------------------- геометрія друку
def panel_frame(d, M, name, u=None, angles=None):
    """Матриця панелі (заготовка → система виробу) і напрями «праворуч» / «угору» для глядача, що дивиться на
    зовнішній (друкований, +Z) бік панелі у складеній коробці, — у координатах заготовки."""
    A = M @ d.transforms(u, angles)[name]
    R = A[:3, :3]
    n = R[:, 2]
    up = np.array([0.0, 0.0, 1.0]) - n[2] * n
    up /= np.linalg.norm(up)
    right = np.cross(up, n)
    return A, (R.T @ right)[:2], (R.T @ up)[:2], n


def to_blank(A, p):
    q = np.linalg.inv(A) @ np.r_[p, 1.0]
    return q[:2], float(q[2])


def centred(items):
    b = unary_union([g for _, g in items]).bounds
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    return [(c, affinity.translate(g, -cx, -cy)) for c, g in items], (b[2] - b[0], b[3] - b[1])


def wordmark():
    return centred([("white" if i < 5 else "tiffany", g) for i, (_, g) in enumerate(brand.wordmark_layout()["letters"])])


def mark():
    return centred([("tiffany" if n == "swoosh" else "white", g) for n, g in brand.mark_polygons().items()])


def put(items, scale, c, right_b, up_b):
    """Елементи (x — праворуч, y — угору, центр у 0) → координати заготовки: центр c, осі right_b / up_b."""
    A = [scale * right_b[0], scale * up_b[0], scale * right_b[1], scale * up_b[1], c[0], c[1]]
    return [(ink, affinity.affine_transform(g, A)) for ink, g in items]


def belt_zones(d, f, M):
    """Смуги стрічок на заготовці (дно й обидва схили): [(панель, полігон)]."""
    A, _, _, _ = panel_frame(d, M, "base")
    xc = to_blank(A, S.to3(f, 0.0, np.array([0.0, 0.0])))[0][0]     # середина виробу на осі призми
    out = []
    for p in ("slope_F", "base", "slope_B"):
        pg = Polygon(d.panels[p].poly)
        y0, y1 = pg.bounds[1], pg.bounds[3]
        for s in (-1, 1):
            z = sbox(xc + s * BELT - RIB_W / 2, y0, xc + s * BELT + RIB_W / 2, y1).intersection(pg)
            if not z.is_empty:
                out.append((p, z))
    return out, xc


def artwork(d, f, M):
    """Друк зовнішнього боку. Повертає (елементи [{panel, ink, geom, role}], заливка-графіт, бірюза, білий, звіт)."""
    Fo, Ao, Bo = S.tri_pts(f, "outer")
    els, rep = [], {}
    # передній схил: основна версія логотипа між стрічками, на 42 % висоти схилу (як у рендері етапу 0б)
    A, rb, ub, n = panel_frame(d, M, "slope_F")
    assert n[1] < 0 < n[2], "передній схил: друкований бік має дивитися вперед-угору"
    c, _ = to_blank(A, S.to3(f, 0.0, Fo + 0.42 * (Ao - Fo)))
    items, (w, h) = S.logo_polys()
    els += [dict(panel="slope_F", ink=k, geom=g, role="front_logo") for k, g in put(items, W_FRONT / w, c, rb, ub)]
    rep["front_logo_mm"] = [round(W_FRONT, 1), round(h * W_FRONT / w, 1)]
    # задній схил: напис STICKBOX
    A, rb, ub, n = panel_frame(d, M, "slope_B")
    assert n[1] > 0 < n[2], "задній схил: друкований бік має дивитися назад-угору"
    c, _ = to_blank(A, S.to3(f, 0.0, Bo + 0.42 * (Ao - Bo)))
    items, (w, h) = wordmark()
    els += [dict(panel="slope_B", ink=k, geom=g, role="back_wordmark") for k, g in put(items, W_BACK / w, c, rb, ub)]
    rep["back_wordmark_mm"] = [round(W_BACK, 1), round(h * W_BACK / w, 1)]
    # торці: знак у центрі трикутника
    items, (w, h) = mark()
    for nm in ("end_L", "end_R"):
        A, rb, ub, n = panel_frame(d, M, nm)
        cen = Polygon(d.panels[nm].poly).centroid
        els += [dict(panel=nm, ink=k, geom=g, role="end_mark") for k, g in put(items, H_END / h, (cen.x, cen.y), rb, ub)]
    rep["end_mark_mm"] = [round(w * H_END / h, 1), round(H_END, 1)]
    # заливка й перевірки
    flood = d.blank().buffer(BLEED, join_style=2, mitre_limit=10.0)
    ink = unary_union([e["geom"] for e in els])
    graphite = flood.difference(ink)
    tiffany = unary_union([e["geom"] for e in els if e["ink"] == "tiffany"])
    white = unary_union([e["geom"] for e in els if e["ink"] == "white"])
    zones, xc = belt_zones(d, f, M)
    margin = {}
    for e in els:
        pg = Polygon(d.panels[e["panel"]].poly)
        margin[e["role"]] = min(margin.get(e["role"], 1e9), float(pg.exterior.distance(e["geom"])) if pg.contains(e["geom"]) else -1.0)
    rep["margin_to_panel_edge_mm"] = {k: round(v, 1) for k, v in margin.items()}
    belt_u = unary_union([z for _, z in zones])
    rep["clear_of_ribbons_mm"] = {r: round(float(belt_u.distance(unary_union([e["geom"] for e in els if e["role"] == r]))), 1)
                                  for r in ("front_logo", "back_wordmark")}
    rep["ink_area_cm2"] = dict(graphite=round(graphite.area / 100, 1), tiffany=round(tiffany.area / 100, 2),
                               white_knockout=round(white.area / 100, 2))
    return els, graphite, tiffany, white, zones, rep


# ---------------------------------------------------------------- 2D: креслення 1:1 і з розмірами
def geom_path(g):
    verts, codes = [], []
    for p in getattr(g, "geoms", [g]):
        if p.is_empty:
            continue
        for ring in [p.exterior] + list(p.interiors):
            xy = np.asarray(ring.coords)
            verts += xy.tolist()
            codes += [MPath.MOVETO] + [MPath.LINETO] * (len(xy) - 2) + [MPath.CLOSEPOLY]
    return MPath(verts, codes)


def add_geom(ax, g, color, **kw):
    if g is None or g.is_empty:
        return
    ax.add_patch(PathPatch(geom_path(g), facecolor=color, edgecolor="none", lw=0, **kw))


def page(bnds):
    x0, y0, x1, y1 = bnds
    W, H = x1 - x0, y1 - y0
    fig = plt.figure(figsize=(W / 25.4, H / 25.4))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.axis("off")
    return fig, ax


def draw_lines(ax, d, scale_pt=1.0, bleed=True):
    L = export.LINES
    if bleed:
        b = d.blank().buffer(BLEED, join_style=2, mitre_limit=10.0)
        x, y = b.exterior.xy
        ax.plot(x, y, color=L["bleed"][0], ls=L["bleed"][1], lw=0.4 * scale_pt)
    for s in d.cut_lines():
        a = np.array(s)
        ax.plot(a[:, 0], a[:, 1], color=L["cut"][0], lw=0.6 * scale_pt, solid_capstyle="round")
    for c in d.creases():
        a = np.array(c)
        ax.plot(a[:, 0], a[:, 1], color=L["crease"][0], ls=L["crease"][1], lw=0.6 * scale_pt)


def dieline_1to1(d, bnds, path_pdf):
    fig, ax = page(bnds)
    draw_lines(ax, d)
    fig.savefig(path_pdf)
    plt.close(fig)


def artwork_1to1(bnds, graphite, tiffany, path_pdf, path_svg):
    fig, ax = page(bnds)
    add_geom(ax, graphite, INK["graphite"])
    add_geom(ax, tiffany, INK["tiffany"])
    fig.savefig(path_pdf)
    fig.savefig(path_svg)
    plt.close(fig)


def dim_h(ax, x0, x1, y, text, ext_from=None, fs=7):
    ax.annotate("", xy=(x0, y), xytext=(x1, y), arrowprops=dict(arrowstyle="<->", lw=0.6, color="#333", shrinkA=0, shrinkB=0))
    ax.text((x0 + x1) / 2, y + 3, text, ha="center", va="bottom", fontsize=fs, color="#222")
    if ext_from is not None:
        for x in (x0, x1):
            ax.plot([x, x], [ext_from, y + (2 if y > ext_from else -2)], color="#999", lw=0.4)


def dim_v(ax, y0, y1, x, text, ext_from=None, fs=7):
    ax.annotate("", xy=(x, y0), xytext=(x, y1), arrowprops=dict(arrowstyle="<->", lw=0.6, color="#333", shrinkA=0, shrinkB=0))
    ax.text(x - 3, (y0 + y1) / 2, text, ha="right", va="center", fontsize=fs, color="#222", rotation=90)
    if ext_from is not None:
        for y in (y0, y1):
            ax.plot([ext_from, x + (2 if x > ext_from else -2)], [y, y], color="#999", lw=0.4)


def dieline_drawing(d, f, zones, path_png, path_pdf, title, art=None):
    """Креслення заготовки з розмірами (не в масштабі 1:1): різ, біг, виліт, назви панелей, смуги стрічок; з art —
    поверх друку (макет)."""
    x0, y0, x1, y1 = d.blank().bounds
    Lb, Bm, Sm, Sb2 = d.notes["Lb"], d.notes["Bm"], d.notes["Sm"], d.notes["Sb2"]
    fig, ax = plt.subplots(figsize=(11.69, 11.69 * (y1 - y0 + 90) / (x1 - x0 + 120)))
    if art is not None:
        add_geom(ax, art[0], INK["graphite"])
        add_geom(ax, art[1], INK["tiffany"])
    draw_lines(ax, d, scale_pt=1.5)
    for p, z in zones:
        x, y = z.exterior.xy
        ax.plot(x, y, color="#24B6C2" if art is None else "#f2f2f2", lw=0.8, ls=(0, (5, 2, 1, 2)))
    for n, p in d.panels.items():
        c = Polygon(p.poly).representative_point()
        if art is None or n in ("base", "ridge_tuck") or "_tuck" in n:
            ax.text(c.x, c.y, uk(n), fontsize=7, ha="center", va="center", color="#555" if art is None else "#ddd")
    # розміри між бігами (середня площина) і габарит
    dim_h(ax, x0, x1, y1 + 22, f"{x1 - x0:.1f}", ext_from=y1)
    dim_v(ax, y0, y1, x0 - 22, f"{y1 - y0:.1f}", ext_from=x0)
    dim_h(ax, 0, Lb, Bm + Sm + 8, f"{Lb:.1f}", ext_from=Bm + Sm)
    dim_v(ax, 0, Bm, x1 + 30, f"дно {Bm:.1f}", ext_from=x1 + 2)
    dim_v(ax, Bm, Bm + Sm, x1 + 30, f"передній схил {Sm:.1f}", ext_from=x1 + 2)
    dim_v(ax, -Sb2, 0, x1 + 30, f"задній схил {Sb2:.1f}", ext_from=x1 + 2)
    ax.set_xlim(x0 - 45, x1 + 55)
    ax.set_ylim(y0 - 25, y1 + 45)
    ax.set_aspect("equal")
    ax.axis("off")
    from matplotlib.lines import Line2D
    L = export.LINES
    leg = [Line2D([0], [0], color=L["cut"][0], lw=1.2, label="різ"),
           Line2D([0], [0], color=L["crease"][0], ls=L["crease"][1], lw=1.2, label="біг (згин)"),
           Line2D([0], [0], color=L["bleed"][0], ls=L["bleed"][1], lw=1.0, label=f"виліт друку {BLEED:g} мм"),
           Line2D([0], [0], color="#24B6C2", ls=(0, (5, 2, 1, 2)), lw=1.0, label=f"смуга стрічки {RIB_W:g} мм (±{BELT:g})")]
    ax.legend(handles=leg, loc="lower right", fontsize=7, frameon=False)
    ax.set_title(title, fontsize=9)
    fig.tight_layout()
    fig.savefig(path_png, dpi=200)
    if path_pdf:
        fig.savefig(path_pdf)
    plt.close(fig)


# ---------------------------------------------------------------- пломба й ручка
def seal_art():
    """Пломба 26 × 80 мм: x — поперек (0…26), y — уздовж (0…80); y < 40 лягає на передній схил, 40 — гребінь.
    На білому папері: STICK і знак «i» — графіт, BOX і хвиля — бірюза (кольори бренду на світлому тлі)."""
    wm, (w, h) = wordmark()
    wm = [("graphite" if k == "white" else "tiffany", g) for k, g in wm]
    front = put(wm, 30.0 / w, (SEAL_W / 2, 20.0), (0.0, 1.0), (-1.0, 0.0))         # читається знизу вгору
    mk, (mw, mh) = mark()
    mk = [("graphite" if k == "white" else "tiffany", g) for k, g in mk]
    back = put(mk, 14.0 / mh, (SEAL_W / 2, 60.0), (-1.0, 0.0), (0.0, -1.0))       # прямо для глядача ззаду
    ridge = [("tiffany", sbox(-SEAL_BLEED, SEAL_LEN / 2 - 0.4, SEAL_W + SEAL_BLEED, SEAL_LEN / 2 + 0.4))]
    return front + back + ridge


def seal_outputs(path_pdf, path_svg, path_png, path_cut_pdf, path_cut_dxf):
    els = seal_art()
    bnds = (-SEAL_BLEED, -SEAL_BLEED, SEAL_W + SEAL_BLEED, SEAL_LEN + SEAL_BLEED)
    fig, ax = page(bnds)
    for k, g in els:
        add_geom(ax, g, INK[k])
    fig.savefig(path_pdf)
    fig.savefig(path_svg)
    plt.close(fig)
    # лінія висічки з кутами R2: окремий PDF того ж формату сторінки й DXF (мм, шар CUT)
    cut = sbox(SEAL_R, SEAL_R, SEAL_W - SEAL_R, SEAL_LEN - SEAL_R).buffer(SEAL_R, quad_segs=8)
    fig, ax = page(bnds)
    x, y = cut.exterior.xy
    ax.plot(x, y, color=export.LINES["cut"][0], lw=0.6)
    fig.savefig(path_cut_pdf)
    plt.close(fig)
    import ezdxf
    doc = ezdxf.new("R2010")
    doc.units = 4
    doc.layers.add("CUT", color=1)
    doc.modelspace().add_lwpolyline(list(cut.exterior.coords)[:-1], close=True, dxfattribs={"layer": "CUT"})
    doc.saveas(path_cut_dxf)
    # проба: висічка, гребінь, розміри
    fig, ax = plt.subplots(figsize=(4.2, 7.6))
    ax.add_patch(plt.Rectangle((-SEAL_BLEED, -SEAL_BLEED), SEAL_W + 2 * SEAL_BLEED, SEAL_LEN + 2 * SEAL_BLEED,
                               facecolor="#ffffff", edgecolor="#bbbbbb", lw=0.5, ls=":"))
    for k, g in els:
        add_geom(ax, g, INK[k])
    x, y = cut.exterior.xy
    ax.plot(x, y, color="#d40000", lw=0.9)
    ax.text(SEAL_W + 4, SEAL_LEN / 2, "гребінь", va="center", fontsize=7, color="#24B6C2")
    ax.text(SEAL_W + 4, 20, "передній\nсхил", va="center", fontsize=7, color="#555")
    ax.text(SEAL_W + 4, 60, "задній\nсхил", va="center", fontsize=7, color="#555")
    dim_h(ax, 0, SEAL_W, -9, f"{SEAL_W:g}")
    dim_v(ax, 0, SEAL_LEN, -8, f"{SEAL_LEN:g}")
    ax.set_xlim(-16, SEAL_W + 22)
    ax.set_ylim(-16, SEAL_LEN + 6)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title("Пломба 26 × 80 мм, кути R2 (макет)", fontsize=8)
    fig.tight_layout()
    fig.savefig(path_png, dpi=220)
    plt.close(fig)


def ribbon_lengths(f):
    """Ручка-«вісімка»: кільце навколо перерізу (пояс) і петля над гребенем; довжини по середині товщини стрічки."""
    pts, tilt, apex = S.ring_section(f)
    n_tri = int((tilt == 0).sum())
    P = pts[:n_tri]
    belt = float(np.linalg.norm(np.diff(np.vstack([P, P[:1]]), axis=0), axis=1).sum())
    lp = np.vstack([apex, pts[n_tri:], apex])
    loop = float(np.linalg.norm(np.diff(lp, axis=0), axis=1).sum())
    return dict(belt_mm=round(belt, 1), loop_mm=round(loop, 1), total_mm=round(belt + loop, 1),
                loop_h_mm=S.HANDLE_H, lean_deg=round(S.loop_lean(BELT), 1))


def ribbon_drawing(f, rib, path_png, path_pdf):
    pts, tilt, apex = S.ring_section(f)
    n_tri = int((tilt == 0).sum())
    Fo, Ao, Bo = S.tri_pts(f, "outer")
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11.0, 6.8), gridspec_kw=dict(width_ratios=[1.15, 1.0]))
    # переріз
    tri = np.array([Fo, Ao, Bo, Fo])
    a1.fill(tri[:, 0], tri[:, 1], color="#4B4D4B", alpha=0.9, lw=0)
    P = np.vstack([pts[:n_tri], pts[:1]])
    a1.plot(P[:, 0], P[:, 1], color="#24B6C2", lw=2.4, label="пояс (кільце навколо коробки)")
    lp = np.vstack([apex, pts[n_tri:], apex])
    a1.plot(lp[:, 0], lp[:, 1], color="#178c96", lw=2.4, label="петля-ручка")
    a1.plot(*apex, marker="s", ms=7, color="#d40000", ls="none", label="закріпка на перехресті (шов)")
    a1.annotate(f"пояс {rib['belt_mm']:.0f} мм", xy=(Bo[0] * 0.55, Bo[1] * 0.5 + Ao[1] * 0.5), xytext=(Bo[0] + 10, 120),
                fontsize=8, arrowprops=dict(arrowstyle="-", lw=0.5, color="#555"))
    a1.annotate(f"петля {rib['loop_mm']:.0f} мм,\nвисота {S.HANDLE_H:.0f} мм над гребенем", xy=(apex[0] + 25, apex[1] + 70),
                xytext=(apex[0] + 50, apex[1] + 95), fontsize=8, arrowprops=dict(arrowstyle="-", lw=0.5, color="#555"))
    a1.set_aspect("equal")
    a1.set_xlim(Fo[0] - 30, Bo[0] + 95)
    a1.set_ylim(-25, Ao[1] + S.HANDLE_H + 30)
    a1.set_title("Переріз (вигляд з торця): шлях стрічки", fontsize=9)
    a1.text(Fo[0] - 22, -20, "← фронт", fontsize=7, color="#555", va="bottom")
    a1.tick_params(labelsize=7)
    a1.legend(loc="upper left", fontsize=7, frameon=False)
    for s in ("top", "right"):
        a1.spines[s].set_visible(False)
    # вигляд згори: слід коробки, пояси, логотип, пломба
    L = f["L_in"] + 2 * T
    B = Bo[0] - Fo[0]
    a2.add_patch(plt.Rectangle((-L / 2, Fo[0]), L, B, facecolor="#4B4D4B", edgecolor="none"))
    a2.plot([-L / 2, L / 2], [Ao[0], Ao[0]], color="#888", lw=0.8, ls="--")
    for s in (-1, 1):
        a2.add_patch(plt.Rectangle((s * BELT - RIB_W / 2, Fo[0]), RIB_W, B, facecolor="#24B6C2", edgecolor="none", alpha=0.95))
    a2.add_patch(plt.Rectangle((-SEAL_W / 2, Ao[0] - SEAL_LEN / 2 * math.cos(math.radians(ALPHA))), SEAL_W,
                               SEAL_LEN * math.cos(math.radians(ALPHA)), facecolor="#f6f5f0", edgecolor="#bbb", lw=0.5))
    a2.text(0, Fo[0] + 0.25 * B, f"логотип\n{W_FRONT:.0f} мм", ha="center", va="center", fontsize=7, color="#f6f5f0")
    a2.text(0, Ao[0] + 12, "пломба", ha="center", va="bottom", fontsize=7, color="#222")
    dim_h(a2, -BELT, BELT, Bo[0] + 14, f"пояси ±{BELT:.0f}")
    dim_h(a2, -L / 2, L / 2, Fo[0] - 26, f"{L:.0f}")
    a2.text(L / 2 + 6, Ao[0], "гребінь", va="center", fontsize=7, color="#555")
    a2.text(L / 2 + 6, Fo[0] + 6, "фронт", va="bottom", fontsize=7, color="#555")
    a2.set_aspect("equal")
    a2.set_xlim(-L / 2 - 20, L / 2 + 40)
    a2.set_ylim(Fo[0] - 40, Bo[0] + 30)
    a2.axis("off")
    a2.set_title("Вигляд згори: пояси, логотип, пломба", fontsize=9)
    fig.suptitle(f"Ручка-«вісімка» з атласної стрічки {RIB_W:g} мм: пояс {rib['belt_mm']:.0f} + петля "
                 f"{rib['loop_mm']:.0f} = {rib['total_mm']:.0f} мм на ручку (без припуску на шов), 2 ручки на коробку",
                 fontsize=10)
    fig.tight_layout(rect=(0, 0.03, 1, 0.96))
    fig.savefig(path_png, dpi=200)
    fig.savefig(path_pdf)
    plt.close(fig)


# ---------------------------------------------------------------- 3D
def panel_meshes(d, M, u=None, angles=None):
    """Пластини панелей у системі виробу, ключі — назви панелей (для перевірок: сусідні пари за назвами)."""
    return {n: m.apply_transform(M) for n, m in d.meshes(u, angles).items()}


def board_meshes(d, M, u=None, angles=None):
    """Те саме з назвами вузлів для рендера (bx_ / bxf_ / bxl_)."""
    return {S.node(n, d.panels[n].kind): m for n, m in panel_meshes(d, M, u, angles).items()}


def inside_meshes(d, M, u=None, angles=None):
    Tf = d.transforms(u, angles)
    out = {}
    for n, p in d.panels.items():
        pg = Polygon(p.poly).buffer(-0.25, join_style=2)
        for j, q in enumerate(getattr(pg, "geoms", [pg])):
            if q.is_empty:
                continue
            m = trimesh.creation.extrude_polygon(q, 0.02)
            m.apply_translation([0, 0, -T / 2 - LIFT - 0.02])
            m.apply_transform(M @ Tf[n])
            out[f"inside_{n}_{j}"] = m
    return out


def print_meshes(d, M, els, u=None, angles=None):
    Tf = d.transforms(u, angles)
    out = {}
    for i, e in enumerate(els):
        A = M @ Tf[e["panel"]]
        for j, pg in enumerate(getattr(e["geom"], "geoms", [e["geom"]])):
            m = trimesh.creation.extrude_polygon(pg, 0.06)
            m.apply_translation([0, 0, T / 2 + LIFT])
            m.apply_transform(A)
            out[f"print_{e['ink']}_{i}_{j}"] = m
    return out


def seal_parts(f, which="full"):
    Fo, Ao, Bo = S.tri_pts(f, "outer")
    nF, nB = np.asarray(f["nF"]), np.asarray(f["nB"])
    off = 0.25 + S.SEAL_T / 2
    q = [Ao + S.unit(Fo - Ao) * S.SEAL_L + nF * off, Ao + np.array([0.0, off / math.cos(math.radians(f["alpha"]))]),
         Ao + S.unit(Bo - Ao) * S.SEAL_L + nB * off]
    if which == "back":
        q = q[1:]
    P = [S.to3(f, 0.0, p) for p in q]
    return {f"seal_{which}": S.sweep(P, [np.eye(3)[f["k"]]] * len(P), SEAL_W, S.SEAL_T, closed=False)}


def product(shift=(0.0, 0.0, 0.0)):
    return {n: m.apply_translation(shift) for n, m in S.product_parts(0.0, F0).items()}


def scene(u=None, angles=None, ribbons=False, seal=None, prod=(0.0, 0.0, 0.0)):
    sc = board_meshes(D0, M0, u, angles)
    sc.update(inside_meshes(D0, M0, u, angles))
    sc.update(print_meshes(D0, M0, ART0, u, angles))
    if prod is not None:
        sc.update(product(prod))
    if ribbons:
        sc.update({f"ribbon_{i}": S.ribbon_mesh(F0, s * BELT) for i, s in enumerate((-1, 1))})
    if seal:
        sc.update(seal_parts(F0, seal))
    return sc


def scene_hits(sc):
    """Перетини виробу з картоном у кадрі (мм³) — для кадрів розпакування."""
    prod_m = [m for n, m in sc.items() if n.startswith("body")]
    out = []
    for n, m in sc.items():
        if n.startswith("bx"):
            v = sum(checks.inter_volume(p, m) for p in prod_m)
            if not v <= 1.0:
                out.append((n, round(v, 1)))
    return out


GRAPHITE_RENDER = dict(boardColor="#4b4d4b", flapColor="#4b4d4b", lockColor="#4b4d4b", ribbonColor="#24b6c2",
                       sealColor="#f6f5f0", insideColor="#ebe6dc", boardEnv=0.4, ribbonEnv=0.6)   # матовий картон:
# слабше дзеркальне відбиття середовища, інакше графітовий схил, повернутий до світла, виходить світло-сірим
KEY_FRONT, KEY_BACK = [-380, 360, 120], [380, 360, -120]   # ключове світло збоку-спереду; для видів ззаду — дзеркально


def shot(shots, sc, name, view, w=900, h=700, k=1.3, ty=0.5, **kw):
    sc, ext = S.framed(sc)
    g = f"{name}.glb"
    export.glb(sc, os.path.join(BUILD, g))
    s = dict(glb=g, out=f"{name}.png", w=w, h=h, cam=S.camera(ext, view=view, k=k, aspect=w / h, ty=ty), bg="#ebe6de",
             exposure=0.9, envIntensity=0.75, shadowOpacity=0.24, keyPos=KEY_BACK if view[2] < 0 else KEY_FRONT,
             keyIntensity=1.8, **GRAPHITE_RENDER)
    s.update(kw)
    shots.append(s)
    return f"renders/{name}.png"


def sheet(items, cols, path, title, sub=None, tile=(900, 700)):
    from PIL import Image, ImageDraw, ImageFont
    F, Fs, Fb = ImageFont.truetype(FONT, 22), ImageFont.truetype(FONT, 20), ImageFont.truetype(FONT_B, 28)
    w, h = tile
    rows = (len(items) + cols - 1) // cols
    top = 96 if sub else 60
    out = Image.new("RGB", (cols * w, rows * (h + 46) + top), "#ffffff")
    dr = ImageDraw.Draw(out)
    dr.text((20, 14), title, font=Fb, fill="#222")
    if sub:
        dr.text((20, 54), sub, font=Fs, fill="#555")
    for i, (png, text) in enumerate(items):
        im = Image.open(os.path.join(OUT, png)).convert("RGB").resize((w, h))
        x, y = (i % cols) * w, top + (i // cols) * (h + 46)
        out.paste(im, (x, y + 46))
        dr.text((x + 12, y + 10), text, font=F, fill="#333")
    out.save(path)
    return out


# ---------------------------------------------------------------- прогін
F0 = D0 = M0 = ART0 = None


def run(render=True):
    global F0, D0, M0, ART0
    os.makedirs(os.path.join(OUT, "dielines"), exist_ok=True)
    os.makedirs(os.path.join(OUT, "print"), exist_ok=True)
    os.makedirs(BUILD, exist_ok=True)
    res = dict(variant="Ф2-Б, α = 60°, ручки Р-Т1", T_mm=T, belt_mm=BELT, ribbon_w_mm=RIB_W, bleed_mm=BLEED, gaps={})
    for gap in GAPS:
        f, d, M, err = make(gap)
        tag = gtag(gap)
        fin = panel_meshes(d, M)
        Fo, Ao, Bo = S.tri_pts(f, "outer")
        L = f["L_in"] + 2 * T
        w, h = d.size()
        r = dict(gap_mm=gap, **S.blank_stats(d), placement_err_mm=round(err, 4),
                 outer_mm=[round(L, 1), round(Bo[0] - Fo[0], 1), round(Ao[1] - Fo[1], 1)],
                 creases_mm=dict(base_depth=round(d.notes["Bm"], 2), slope_front=round(d.notes["Sm"], 2),
                                 slope_back=round(d.notes["Sb2"], 2), length=round(d.notes["Lb"], 2)),
                 collisions_final=checks.collisions(d, fin), product_fit=checks.clearance(S.body, fin),
                 ribbon=ribbon_lengths(f))
        zones, _ = belt_zones(d, f, M)
        base = os.path.join(OUT, "dielines", f"f2b_gap{tag}")
        bnds = tuple(np.add(d.blank().bounds, (-10, -10, 10, 10)))
        dieline_1to1(d, bnds, base + "_1to1.pdf")
        export.dxf(d, base + ".dxf")
        title = (f"Ф2-Б, затиск {gap:+.1f} мм: заготовка {w:.1f} × {h:.1f} мм, α = {ALPHA}°, картон {T:g} мм "
                 f"(вид із друкованого боку; розміри між бігами — по середній площині)")
        dieline_drawing(d, f, zones, base + "_drawing.png", base + "_drawing.pdf", title)
        # друк 1:1 для кожного затиску: положення елементів рахуються з 3D цієї ж моделі, сторінка — як у розгортки
        els, graphite, tiffany, white, zones, rep = artwork(d, f, M)
        pr = os.path.join(OUT, "print", f"f2b_outside_gap{tag}")
        artwork_1to1(bnds, graphite, tiffany, pr + "_1to1.pdf", pr + "_1to1.svg")
        r["print"] = rep
        r["files"] = [os.path.relpath(p, HERE) for p in (base + "_1to1.pdf", base + ".dxf", base + "_drawing.pdf",
                                                          pr + "_1to1.pdf", pr + "_1to1.svg")]
        if gap == 0.0:
            F0, D0, M0 = f, d, M
            ART0 = els
            dieline_drawing(d, f, zones, os.path.join(OUT, "print", "f2b_outside_proof.png"), None,
                            "Ф2-Б: макет друку зовні (графіт; біле — без фарби, білий шар картону; бірюза) поверх "
                            "розгортки", art=(graphite, tiffany))
            res["print"] = rep
            # перетини під час складання (номінал): панелі між собою і з виробом
            mids, hits = {}, {}
            for u in np.arange(0.5, 4.01, 0.5):
                Mu = panel_meshes(d, M, float(u))
                c = checks.collisions(d, Mu)
                if c:
                    mids[f"u{u:.1f}"] = c
                hh = [(n, round(v, 2)) for n, m in Mu.items() if not (v := checks.inter_volume(S.HULL, m)) <= 1.0]
                if hh:
                    hits[f"u{u:.1f}"] = hh
            r["collisions_during_fold"], r["product_hits_during_fold"] = mids, hits
        res["gaps"][tag] = r
        print(tag, r["blank_mm"], r["blank_area_cm2"], "outer", r["outer_mm"], "coll", r["collisions_final"],
              "fit", r["product_fit"], "rib", r["ribbon"], flush=True)
    sp = os.path.join(OUT, "print", "seal_26x80")
    seal_outputs(sp + ".pdf", sp + ".svg", sp + "_proof.png", sp + "_cut.pdf", sp + "_cut.dxf")
    ribbon_drawing(F0, res["gaps"]["0"]["ribbon"], os.path.join(OUT, "ribbon_handle.png"),
                   os.path.join(OUT, "ribbon_handle.pdf"))
    # ---- 3D і рендер
    shots, sheets = [], {}
    views = [(scene(ribbons=True, seal="full"), "hero_front", (-0.58, 0.28, 0.80), "спереду"),
             (scene(ribbons=True, seal="full"), "hero_back", (0.62, 0.30, -0.76), "ззаду"),
             (scene(ribbons=True, seal="full"), "side_left", (-0.96, 0.30, 0.22), "збоку (лівий торець)")]
    pv = []
    for sc, name, view, text in views:
        pv.append((shot(shots, sc, name, view, w=1400, h=1050, k=0.98, ty=0.47), text))
    # розріз посередині: ближня половина знята
    ek = np.eye(3)[F0["k"]]
    org = ek * F0["ck"]
    sc = {}
    for n, m in scene(seal="full").items():
        cap = n.startswith("body") or n.startswith("logo")
        q = trimesh.intersections.slice_mesh_plane(m, ek, org, cap=cap)
        if len(q.faces):
            sc[n] = q
    pv.append((shot(shots, sc, "section", (-1.0, 0.36, 0.26), w=1400, h=1050, k=1.0, concrete="#c9b79f",
                    keyPos=[-420, 360, 40]), "розріз: схили лежать на верхніх ребрах"))
    sheets["views"] = (pv, 2, "Ф2-Б: коробка для STICKBOX 01", "графітовий картон, біле — без фарби, бірюза; "
                       "дві ручки-«вісімки» з атласної стрічки; пломба через гребінь", (1400, 1050))
    pack = [(scene(u=0.0), "pack_0", "1 заготовка друком донизу, виріб на дно"),
            (scene(u=1.0), "pack_1", "2 торцеві трикутники вгору"),
            (scene(u=2.0), "pack_2", "3 язики торців усередину"),
            (scene(u=3.0), "pack_3", "4 задній схил, язик гребеня всередину"),
            (scene(u=4.0), "pack_4", "5 передній схил закрити"),
            (scene(seal="full"), "pack_5", "6 пломба через гребінь, посередині"),
            (scene(ribbons=True, seal="full"), "pack_6", "7 ручки насунути з торців на пояси ±42"),
            (scene(ribbons=True, seal="full"), "pack_7", "готово")]
    pk = []
    for i, (sc, name, text) in enumerate(pack):
        view = (0.62, 0.40, -0.68) if i == len(pack) - 1 else (-0.55, 0.62, 0.66)
        pk.append((shot(shots, sc, name, view, k=1.05), text))
    sheets["packing_sequence"] = (pk, 4, "Ф2-Б: пакування — 7 кроків", "виріб стоїть на дні; схили закриваються на "
                                  "верхні ребра й фіксують його; клею немає", (900, 700))
    opened = {"slope_F": 25.0}
    flipped = dict(opened, **{n: 0.0 for n in D0.panels if n.startswith("end_") and "_tuckF" in n})
    unbox = [(scene(ribbons=True, seal="full"), "unbox_0", "1 готова коробка"),
             (scene(seal="back", angles=opened), "unbox_1", "2 ручки зсунути, пломбу розірвати, схил відкрити"),
             (scene(seal="back", angles=flipped), "unbox_2", "3 відігнути язики торців"),
             (scene(seal="back", angles=flipped, prod=(0.0, -60.0, 30.0)), "unbox_3", "4 виріб — уперед і вгору")]
    ub, unbox_hits = [], {}
    for sc, name, text in unbox:
        hh = scene_hits(sc)
        if hh:
            unbox_hits[name] = hh
        ub.append((shot(shots, sc, name, (-0.62, 0.42, 0.66), k=1.05), text))
    res["unboxing_product_hits"] = unbox_hits
    # те саме зміщення виробу, але язики торців лишилися під відкритим схилом: виріб чіпляє їх (тому крок 3)
    res["unboxing_tucks_left_in_hits"] = scene_hits(scene(seal="back", angles=opened, prod=(0.0, -60.0, 30.0)))
    sheets["unboxing_sequence"] = (ub, 4, "Ф2-Б: розпакування", None, (900, 700))
    with open(os.path.join(BUILD, "shots.json"), "w") as fh:
        json.dump(shots, fh, indent=1)
    res["renders"] = [s["out"] for s in shots]
    with open(os.path.join(OUT, "results.json"), "w") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    if render:
        subprocess.run(["node", os.path.join(ROOT, "cad/render/render.js"), os.path.join(BUILD, "shots.json"),
                        os.path.join(OUT, "renders")], check=True)
        for key, (items, cols, title, sub, tile) in sheets.items():
            sheet(items, cols, os.path.join(OUT, f"{key}.png"), title, sub, tile=(tile[0] // 2, tile[1] // 2)
                  if tile[0] > 1000 else tile)
    return res


if __name__ == "__main__":
    out = run(render="--no-render" not in sys.argv)
    print(json.dumps({k: v for k, v in out.items() if k != "gaps"}, ensure_ascii=False)[:1500])
