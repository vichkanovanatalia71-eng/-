"""Трикутна коробка під STICKBOX 01 — аналіз геометрії й навчальні моделі (етап 0, трикутна форма).

Вимога замовника: коробка трикутна, схили лягають на верхні ребра стікбокса й фіксують його — трикутник описаний
навколо виробу й сходиться там, де його верхні ребра. Скрипт:
  1. перебирає кут схилу α = 50…70° для двох орієнтацій (Ф2 — схили на передньому й задньому верхніх ребрах, вісь
     призми вздовж 120 мм; Ф1 — на лівому й правому, вісь уздовж 90 мм): габарит, заповнення об'єму, заготовки А і Б,
     лінія затиску, відступ від логотипа й знака NFC, повітря над виробом, стійкість, нахил на ручках, довжина стрічки;
  2. креслить переріз: силует виробу, внутрішній / серединний / зовнішній трикутники, точки дотику;
  3. будує 4 моделі при α = 60° (Ф2-А, Ф2-Б, Ф1-А, Ф1-Б): розгортки SVG/PDF/PNG/DXF; перевірки складеного стану й
     кожного півкроку складання (перетини панелей між собою і з виробом); посадку виробу (схили торкаються ребер);
     відступи до логотипа й верху; чи лежать язики й клейовий клапан шаром на своїх панелях;
  4. готує сцени для рендера: послідовність складання, готова коробка зі стрічками, пломбою й логотипом, розріз.

Запуск: /opt/cadenv/bin/python packaging/study_tri_run.py [--no-render]"""
import json
import math
import os
import subprocess
import sys

import numpy as np
import trimesh
from shapely import affinity
from shapely.geometry import Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "cad"))
from boxkit import export, checks, triangle as tr  # noqa: E402

OUT = os.path.join(HERE, "study_tri")
BUILD = os.path.join(OUT, "_build")                      # GLB-кадри для рендера (не в git)
STL = os.path.join(ROOT, "exports", "stl")
T = 1.5                       # навчальна товщина картону (мікрогофра E), як в етапі 0
ALPHAS = (50, 55, 60, 65, 70)
ALPHA = 60                    # кут моделей (рівносторонній трикутник серединних площин)
HANDLE_H = 110.0              # висота петлі-ручки над гребенем — модель; підбирається на зразку
RIB_W, RIB_T = 25.0, 0.4      # стрічка: ширина — приклад; товщина — лише для моделі
SEAL_W, SEAL_L, SEAL_T = 26.0, 40.0, 0.15   # пломба: ширина; довжина на кожен бік лінії відкривання; товщина моделі
ORI = {"x": dict(code="f2", name="Ф2", belt=42.0, host="slope_F",
                 desc="схили на передньому й задньому верхніх ребрах, вісь призми вздовж 120 мм"),
       "y": dict(code="f1", name="Ф1", belt=28.0, host="end_L",
                 desc="схили на лівому й правому верхніх ребрах, вісь призми вздовж 90 мм")}
STY = {"A": dict(name="А", desc="склеєна трубка: розкрити, закрити торці"),
       "B": dict(name="Б", desc="одна заготовка без клею: обгортає виріб")}

body = trimesh.load(os.path.join(STL, "01_body_concrete.stl"))
lid = trimesh.load(os.path.join(STL, "02_lid_concrete.stl"))
paint = {"logo_stick": trimesh.load(os.path.join(STL, "07_paint_mask_GRAPHITE_4B4D4B_STICK_and_mark_i.stl")),
         "logo_box": trimesh.load(os.path.join(STL, "08_paint_mask_TIFFANY_24B6C2_BOX_swoosh_NFC.stl"))}
HULL = body.convex_hull                                  # перетини під час складання — консервативно, швидко
V_PROD = body.volume + lid.volume
CG = (body.center_mass * body.volume + lid.center_mass * lid.volume) / V_PROD   # однорідна густина
PV = np.vstack([m.vertices for m in paint.values()])
LOGO_PTS = PV[PV[:, 1] < -43.0]                          # фарба логотипа на фронті
NFC_PTS = PV[PV[:, 2] > 94.0]                            # знак NFC на верхній грані
TOP_Z = float(body.bounds[1][2])


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def to3(f, a, q):
    """Точка перерізу q = (j, z) на осьовій координаті a (0 — середина виробу) → координати виробу."""
    p = np.zeros(3)
    p[f["k"]] = f["ck"] + a
    p[f["j"]] = q[0]
    p[2] = q[1]
    return p


def vec3(f, q):
    v = np.zeros(3)
    v[f["j"]] = q[0]
    v[2] = q[1]
    return v


def tri_pts(f, which):
    return [np.asarray(q, float) for q in f[which]]


def L_out(f, style):
    """Зовнішня довжина призми: А — виріб + 2 зазори + пилові клапани + торці; Б — виріб + 2 зазори + торці."""
    return f["L_in"] + (4 if style == "A" else 2) * T


def build(f, style):
    return tr.tri_tube(f, body) if style == "A" else tr.tri_wrap(f, body)


def tri_area(P):
    a, b, c = P
    return 0.5 * abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))


def blank_stats(d):
    w, h = d.size()
    cut = sum(np.linalg.norm(np.diff(np.array(s), axis=0), axis=1).sum() for s in d.cut_lines())
    crease = sum(np.linalg.norm(np.subtract(*c)) for c in d.creases())
    return dict(blank_mm=[round(w, 1), round(h, 1)], blank_area_cm2=round(d.blank().area / 100, 1),
                cut_m=round(cut / 1000, 3), crease_m=round(crease / 1000, 3), panels=len(d.panels))


# ---------------------------------------------------------------- стрічка, пломба, друк
def sweep(P, W, width, thick, closed):
    """Стрічка перерізом width × thick уздовж шляху P (N×3); W — напрям ширини в кожній точці."""
    P, W = np.asarray(P, float), np.asarray(W, float)
    N = len(P)
    tang = (np.roll(P, -1, 0) - np.roll(P, 1, 0)) if closed else np.gradient(P, axis=0)
    tang /= np.linalg.norm(tang, axis=1)[:, None]
    W = W - (W * tang).sum(1)[:, None] * tang
    W /= np.linalg.norm(W, axis=1)[:, None]
    Nn = np.cross(tang, W)
    cs = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    V = np.array([P[i] + W[i] * width / 2 * a + Nn[i] * thick / 2 * b for i in range(N) for a, b in cs])
    F = []
    for i in range(N if closed else N - 1):
        i2 = (i + 1) % N
        for c in range(4):
            c2 = (c + 1) % 4
            F += [[4 * i + c, 4 * i + c2, 4 * i2 + c2], [4 * i + c, 4 * i2 + c2, 4 * i2 + c]]
    if not closed:
        e = 4 * (N - 1)
        F += [[0, 2, 1], [0, 3, 2], [e, e + 1, e + 2], [e, e + 2, e + 3]]
    m = trimesh.Trimesh(V, np.array(F), process=True)
    m.fix_normals()
    return m


def ring_section(f, hh=HANDLE_H, aw=21.0, off=0.3 + RIB_T / 2, n_loop=36):
    """Шлях стрічки в площині перерізу (j, z): навколо зовнішнього трикутника (зсув off назовні) і петля-ручка над
    гребенем. Перша точка — гребінь, далі передній схил униз, дно, задній схил угору, петля. Повертає (точки, частка
    нахилу петлі: 0 на коробці → 1 угорі, гребінь)."""
    Fo, Ao, Bo = tri_pts(f, "outer")
    poly = orient(Polygon([Fo, Bo, Ao]).buffer(off, join_style=1, quad_segs=8), 1.0)
    P = np.array(poly.exterior.coords)[:-1]
    P = np.roll(P, -int(np.argmax(P[:, 1])), axis=0)
    apex = P[0].copy()
    t = np.linspace(0.0, 1.0, n_loop)[:, None]
    b0, b1, b2, b3 = np.zeros(2), np.array([0.9 * aw, 0.25 * hh]), np.array([1.3 * aw, hh]), np.array([0.0, hh])
    right = (1 - t) ** 3 * b0 + 3 * (1 - t) ** 2 * t * b1 + 3 * (1 - t) * t ** 2 * b2 + t ** 3 * b3
    loop = np.vstack([right[1:], (right[::-1] * np.array([-1.0, 1.0]))[1:-1]])
    return np.vstack([P, apex + loop]), np.r_[np.zeros(len(P)), loop[:, 1] / hh], apex


def ring_length(f):
    pts, _, _ = ring_section(f)
    return float(np.linalg.norm(np.diff(np.vstack([pts, pts[:1]]), axis=0), axis=1).sum())


def loop_lean(belt, gap=3.0, beta_max=14.0):
    """Нахил петлі до середини коробки (дві ручки зведені в одній руці), але не більше, ніж дозволяє зазор gap між
    стрічками вгорі: belt − H·sinβ − (W/2)·cosβ ≥ gap/2. Ф2 (пояси ±42) — 14°, Ф1 (±28) — менше."""
    g = lambda b: belt - HANDLE_H * math.sin(math.radians(b)) - RIB_W / 2 * math.cos(math.radians(b)) - gap / 2
    if g(beta_max) >= 0:
        return beta_max
    lo, hi = 0.0, beta_max
    for _ in range(60):
        lo, hi = ((lo + hi) / 2, hi) if g((lo + hi) / 2) >= 0 else (lo, (lo + hi) / 2)
    return lo


def ribbon_mesh(f, a, beta=None):
    """Кільце зі стрічки на осьовій позиції a: охоплює переріз (під дном, по схилах), над гребенем — петля-ручка,
    нахилена до середини коробки на beta (як коли дві ручки зводять в одній руці; за замовчуванням — loop_lean)."""
    beta = loop_lean(abs(a)) if beta is None else beta
    pts, tilt, apex = ring_section(f)
    j, k = f["j"], f["k"]
    ej, ek, ez = np.eye(3)[j], np.eye(3)[k], np.eye(3)[2]
    sg = -np.sign(a)
    A3 = to3(f, a, apex)
    P, W = [], []
    for (pj, pz), tf_ in zip(pts, tilt):
        ph = math.radians(beta) * tf_
        up = math.cos(ph) * ez + math.sin(ph) * sg * ek
        P.append(A3 + (pj - apex[0]) * ej + (pz - apex[1]) * up if tf_ > 0 else to3(f, a, (pj, pz)))
        W.append(np.cross(ej, up))
    return sweep(P, W, RIB_W, RIB_T, closed=True)


def seal_meshes(f, style, L):
    """Пломба із самоклеючого паперу через лінію відкривання: Б — через гребінь (край переднього схилу на задній),
    посередині між стрічками; А — на кожному торці через вільне ребро торця на задній схил."""
    Fo, Ao, Bo = tri_pts(f, "outer")
    nF, nB = np.asarray(f["nF"]), np.asarray(f["nB"])
    off = 0.25 + SEAL_T / 2
    if style == "B":
        q = [Ao + unit(Fo - Ao) * SEAL_L + nF * off, Ao + np.array([0.0, off / math.cos(math.radians(f["alpha"]))]),
             Ao + unit(Bo - Ao) * SEAL_L + nB * off]
        P = [to3(f, 0.0, p) for p in q]
        return {"seal_ridge": sweep(P, [np.eye(3)[f["k"]]] * 3, SEAL_W, SEAL_T, closed=False)}
    eB = unit(Ao - Bo)
    s = Bo + 0.35 * (Ao - Bo)
    out = {}
    for sg, nm in ((-1, "L"), (1, "R")):
        e = L / 2
        P = [to3(f, sg * (e - SEAL_L), s + nB * off), to3(f, sg * (e + off), s + nB * off),
             to3(f, sg * (e + off), s - nB * SEAL_L)]
        out[f"seal_end_{nm}"] = sweep(P, [vec3(f, eB)] * 3, SEAL_W, SEAL_T, closed=False)
    return out


def logo_polys():
    """Основна версія логотипа (брендбук 1.1): знак над написом, як на фронті виробу. Центр блока — (0, 0).
    [(колір, полігон)]: на графітовому картоні графітові елементи (STICK, стік і «крапка» знака) — білі,
    бірюзові (BOX, хвиля) — бірюзові. Це пропозиція для обговорення, не затверджений макет."""
    from stickbox import brand, params as bp
    LX, LZ = bp.v(bp.LOGO_X), bp.v(bp.LOGO_Z)
    out = [("white" if i < 5 else "tiffany", affinity.translate(g, -LX, 0)) for i, (_, g) in
           enumerate(brand.wordmark_layout()["letters"])]
    dx, dz = bp.v(bp.MARK_X) - LX, bp.v(bp.MARK_Z) - LZ
    out += [("tiffany" if n == "swoosh" else "white", affinity.translate(g, dx, dz))
            for n, g in brand.mark_polygons().items()]
    b = unary_union([g for _, g in out]).bounds
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    return [(c, affinity.translate(g, -cx, -cy)) for c, g in out], (b[2] - b[0], b[3] - b[1])


def logo_meshes(f, L, host):
    """Друк логотипа на зовнішній грані: Ф2 — передній схил між стрічками; Ф1 — передній торець (бік фронту виробу).
    host — панель, на якій надруковано (друк рухається з нею в кадрах складання). Повертає ({вузол: меш}, host,
    розмір блока мм)."""
    Fo, Ao, Bo = tri_pts(f, "outer")
    if f["axis"] == "x":
        origin = to3(f, 0.0, Fo + 0.42 * (Ao - Fo))
        e_up, n_out = unit(vec3(f, Ao - Fo)), vec3(f, f["nF"])
        width = min(54.0, 2 * (ORI["x"]["belt"] - RIB_W / 2) - 8.0)
    else:
        origin = to3(f, -L / 2, (Fo + Ao + Bo) / 3)
        e_up, n_out = np.eye(3)[2], -np.eye(3)[f["k"]]
        width = 74.0
    e_text = np.cross(e_up, n_out)
    polys, (w, h) = logo_polys()
    s = width / w
    M4 = np.eye(4)
    M4[:3, 0], M4[:3, 1], M4[:3, 2], M4[:3, 3] = e_text * s, e_up * s, n_out, origin + n_out * 0.04
    out = {}
    for i, (c, g) in enumerate(polys):
        for jj, pg in enumerate(getattr(g, "geoms", [g])):
            m = trimesh.creation.extrude_polygon(pg, 0.06)
            m.apply_transform(M4)
            out[f"print_{c}_{i}_{jj}"] = m
    return out, host, [round(w * s, 1), round(h * s, 1)]


# ---------------------------------------------------------------- 1. перебір кута
def geometry(f):
    """Числа однієї орієнтації й кута (без розгорток)."""
    Fo, Ao, Bo = tri_pts(f, "outer")
    Fi, Ai, Bi = tri_pts(f, "inner")
    j, k = f["j"], f["k"]
    cg_j, cg_k, cg_z = CG[j], CG[k] - f["ck"], CG[2]
    if f["axis"] == "x":
        q = LOGO_PTS[:, [1, 2]]
        logo = float((f["dF"] - q @ f["nF"]).min())         # фронт дивиться на передній схил
    else:
        logo = f["end_gap"]                                  # фронт дивиться на торець
    q = NFC_PTS[:, [j, 2]]
    nfc = float(np.minimum(f["dF"] - q @ f["nF"], f["dB"] - q @ f["nB"]).min())
    h_cg = cg_z + T                                          # висота центра мас над столом
    belt = ORI[f["axis"]]["belt"]
    hand = math.sqrt(HANDLE_H ** 2 - belt ** 2)               # обидві петлі зведені в одній руці
    r = dict(alpha=f["alpha"], outer_base_mm=round(Bo[0] - Fo[0], 1), outer_h_mm=round(Ao[1] - Fo[1], 1),
             slope_outer_mm=round(float(np.linalg.norm(Ao - Fo)), 1), L_in_mm=round(f["L_in"], 1),
             contact_len_mm=f["contact"]["F"]["length_mm"], contact_z_mm=f["contact"]["F"]["z"],
             fill_pct=round(100 * HULL.volume / (tri_area(f["inner"]) * f["L_in"]), 1),   # оболонка виробу / вільний об'єм
             air_above_mm=round(Ai[1] - TOP_Z, 1), logo_clear_mm=round(logo, 1), nfc_clear_mm=round(nfc, 1),
             tip_side_deg=round(math.degrees(math.atan(min(cg_j - Fo[0], Bo[0] - cg_j) / h_cg)), 1),
             hang_cross_deg=round(math.degrees(math.atan(abs(cg_j - Ao[0]) / (Ao[1] - cg_z))), 2),
             hang_axial_deg=round(math.degrees(math.atan(abs(cg_k) / (Ao[1] - cg_z + hand))), 2),
             ribbon_ring_mm=round(ring_length(f)))
    for s in ("A", "B"):
        L = L_out(f, s)
        d = build(f, s)
        bs = blank_stats(d)
        r[s] = dict(outer_mm=[round(L, 1), r["outer_base_mm"], r["outer_h_mm"]], blank_mm=bs["blank_mm"],
                    blank_area_cm2=bs["blank_area_cm2"], outer_volume_l=round(tri_area(f["outer"]) * L / 1e6, 2),
                    tip_end_deg=round(math.degrees(math.atan((L / 2 - abs(cg_k)) / h_cg)), 1))
    return r


def section_figure(path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from scipy.spatial import ConvexHull
    ink, ink2, grid = "#191919", "#666666", "#e6e6e6"
    fig, axs = plt.subplots(1, 2, figsize=(13.5, 6.6))
    for ax, axis in zip(axs, ("x", "y")):
        f = tr.fit(body, axis, ALPHA, T)
        j = f["j"]
        P = body.vertices[:, [j, 2]]
        H = P[ConvexHull(P).vertices]
        ax.fill(H[:, 0], H[:, 1], color="#d7c8b4", ec="#8a7f72", lw=0.8, zorder=2)
        for al, ls in ((50, (0, (2, 2))), (70, (0, (2, 2)))):
            g = tr.fit(body, axis, al, T)
            Fo, Ao, Bo = tri_pts(g, "outer")
            ax.plot(*np.array([Fo, Ao, Bo, Fo]).T, color="#a8a8a8", lw=0.8, ls=ls, zorder=1)
            if al == 70:
                ax.text(Ao[0] + 5, Ao[1] - 4, f"α = {al}°", color=ink2, fontsize=8, va="center")
            else:                                            # на правому схилі, зовні від трикутника 60°
                q = Bo + 0.25 * (Ao - Bo) + np.asarray(g["nB"]) * 6
                ax.text(q[0], q[1], f"α = {al}°", color=ink2, fontsize=8, ha="left", va="center")
        for which, lw, ls in (("inner", 0.8, (0, (4, 2))), ("mid", 0.6, ":"), ("outer", 1.6, "-")):
            Fq, Aq, Bq = tri_pts(f, which)
            ax.plot(*np.array([Fq, Aq, Bq, Fq]).T, color=ink, lw=lw, ls=ls, zorder=3)
        Fo, Ao, Bo = tri_pts(f, "outer")
        for n, dd in ((f["nF"], f["dF"]), (f["nB"], f["dB"])):
            c = H[np.argmax(H @ n)]
            ax.plot(*c, "o", ms=8, color="#ec4647", mec="white", mew=1.5, zorder=5)
        cz = f["contact"]["F"]["z"]
        ax.annotate(f"дотик: верхнє ребро R6,\nz ≈ {np.mean(cz):.0f} мм; лінія затиску\n{f['contact']['F']['length_mm']:.0f} мм на кожному боці",
                    xy=H[np.argmax(H @ f["nB"])], xytext=(Ao[0] + 0.42 * (Bo[0] - Ao[0]) + 22, Ao[1] * 0.9),
                    fontsize=8.5, color=ink, va="top", arrowprops=dict(arrowstyle="-", color=ink2, lw=0.7))
        ax.annotate("", xy=(Fo[0], Fo[1] - 12), xytext=(Bo[0], Bo[1] - 12),
                    arrowprops=dict(arrowstyle="<->", color=ink2, lw=0.8))
        ax.text((Fo[0] + Bo[0]) / 2, Fo[1] - 20, f"{Bo[0] - Fo[0]:.1f}", ha="center", va="top", fontsize=9, color=ink)
        ax.annotate("", xy=(Fo[0] - 14, Fo[1]), xytext=(Fo[0] - 14, Ao[1]),
                    arrowprops=dict(arrowstyle="<->", color=ink2, lw=0.8))
        ax.text(Fo[0] - 18, Ao[1] / 2, f"{Ao[1] - Fo[1]:.1f}", rotation=90, va="center", ha="right", fontsize=9,
                color=ink)
        o = ORI[axis]
        lab = "Y (фронт ←)" if axis == "x" else "X"
        ax.set_title(f"{o['name']}: {o['desc']}\nпереріз {'YZ' if axis == 'x' else 'XZ'}, α = {ALPHA}°, картон {T:g} мм",
                     fontsize=10, color=ink)
        ax.set_xlabel(f"{lab}, мм", fontsize=9, color=ink2)
        ax.set_ylabel("Z, мм", fontsize=9, color=ink2)
        ax.set_aspect("equal")
        ax.grid(color=grid, lw=0.6)
        ax.tick_params(colors=ink2, labelsize=8)
        for s in ax.spines.values():
            s.set_color("#cccccc")
        ax.set_ylim(-45, 280)
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    leg = [Patch(fc="#d7c8b4", ec="#8a7f72", label="силует виробу (опукла оболонка проєкції)"),
           Line2D([0], [0], color=ink, lw=1.6, label="зовнішня поверхня коробки, α = 60°"),
           Line2D([0], [0], color=ink, lw=0.6, ls=":", label="середня площина картону"),
           Line2D([0], [0], color=ink, lw=0.8, ls=(0, (4, 2)), label="внутрішня поверхня (дотик до виробу)"),
           Line2D([0], [0], color="#a8a8a8", lw=0.8, ls=(0, (2, 2)), label="зовнішній контур при α = 50° і 70°"),
           Line2D([0], [0], marker="o", ls="", color="#ec4647", mec="white", ms=8, label="точки дотику схилів")]
    fig.legend(handles=leg, loc="lower center", ncol=3, fontsize=8.5, frameon=False)
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    fig.savefig(path, dpi=150)
    plt.close(fig)


def sweep_figure(rows, path):
    """Малі множини: 4 показники проти кута схилу. Колір — орієнтація (Ф2 синій, Ф1 помаранчевий), штрих — конструкція."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ink, ink2, grid = "#191919", "#666666", "#e6e6e6"
    col = {"x": "#257de0", "y": "#f47230"}
    fig, axs = plt.subplots(2, 2, figsize=(12, 8.2))
    panels = [("outer_h_mm", "Висота коробки (зовні), мм", None), ("outer_base_mm", "Ширина основи (зовні), мм", None),
              ("blank_area_cm2", "Площа заготовки, см²", ("A", "B")), ("outer_volume_l", "Зовнішній об'єм коробки, л", ("A", "B"))]
    for ax, (key, title, styles) in zip(axs.flat, panels):
        for axis in ("x", "y"):
            R = rows[axis]
            al = [r["alpha"] for r in R]
            for s in (styles or (None,)):
                y = [r[s][key] if s else r[key] for r in R]
                ls = "-" if s in (None, "A") else (0, (5, 3))
                ax.plot(al, y, color=col[axis], lw=2, ls=ls, marker="o", ms=5, mec="white", mew=1)
                lab = ORI[axis]["name"] + ("-" + STY[s]["name"] if s else "")
                ax.text(al[-1] + 0.7, y[-1], lab, color=ink, fontsize=8.5, va="center")
        ax.axvline(ALPHA, color="#bbbbbb", lw=0.8, ls=":")
        ax.set_title(title, fontsize=10, color=ink, loc="left")
        ax.set_xlim(48, 74)
        ax.set_xticks(ALPHAS)
        ax.set_xlabel("кут схилу α, °", fontsize=9, color=ink2)
        ax.grid(color=grid, lw=0.6)
        ax.tick_params(colors=ink2, labelsize=8)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        for sp in ("left", "bottom"):
            ax.spines[sp].set_color("#cccccc")
    from matplotlib.lines import Line2D
    leg = [Line2D([0], [0], color=col["x"], lw=2, label="Ф2 — схили на передньому й задньому ребрах"),
           Line2D([0], [0], color=col["y"], lw=2, label="Ф1 — схили на лівому й правому ребрах"),
           Line2D([0], [0], color=ink2, lw=2, label="А — склеєна трубка"),
           Line2D([0], [0], color=ink2, lw=2, ls=(0, (5, 3)), label="Б — заготовка без клею"),
           Line2D([0], [0], color="#bbbbbb", lw=0.8, ls=":", label=f"α = {ALPHA}° — кут моделей")]
    fig.legend(handles=leg, loc="lower center", ncol=3, fontsize=8.5, frameon=False)
    fig.suptitle("Трикутна коробка, схили на верхніх ребрах виробу: як кут схилу змінює коробку (картон 1.5 мм)",
                 fontsize=11, color=ink, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0.07, 1, 0.96))
    fig.savefig(path, dpi=150)
    plt.close(fig)


# ---------------------------------------------------------------- 3. моделі
def node(n, kind):
    return ("bxl_" if kind in ("lock", "tuck") else "bxf_" if kind in ("flap", "ear", "glue") else "bx_") + n


def product_parts(shift_k, f):
    sh = np.zeros(3)
    if shift_k:
        sh[f["k"]] = shift_k
    parts = {"body_product": body, "body_lid": lid, "logo_stick_paint": paint["logo_stick"],
             "logo_box_paint": paint["logo_box"]}
    return {n: m.copy().apply_translation(sh) for n, m in parts.items()}


def layer_check(d, Tf, child, other):
    """Чи лежить панель child шаром на панелі other: відстань серединних площин у центроїді child (очікується T) і
    чи проєкція центроїда потрапляє на other."""
    c = Polygon(d.panels[child].poly).centroid
    pc = Tf[child] @ np.array([c.x, c.y, 0.0, 1.0])
    To = Tf[other]
    q = np.linalg.inv(To) @ pc
    return dict(gap_mm=round(abs(float(q[2])), 2), on_panel=bool(Polygon(d.panels[other].poly).contains(Point(q[0], q[1]))))


def framed(scene):
    lo, hi = trimesh.util.concatenate(list(scene.values())).bounds
    sh = np.array([-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]])
    return {n: m.copy().apply_translation(sh) for n, m in scene.items()}, hi - lo


def camera(ext, view=(-0.55, 0.62, 0.66), k=1.3, fov=30.0, aspect=900 / 700, ty=0.5):
    """Камера (Y угору, як у рендері): ціль — центр габариту, відстань — щоб куля габариту влізла в кадр."""
    c = np.array([0.0, ext[2] * ty, 0.0])
    r = 0.5 * float(np.linalg.norm(ext))
    dist = r / np.sin(np.radians(fov / 2)) * (1.0 if aspect >= 1 else 1 / aspect) * k
    v = np.array(view) / np.linalg.norm(view)
    return dict(pos=np.round(c + v * dist, 1).tolist(), target=np.round(c, 1).tolist(), fov=fov)


def variant(axis, style, shots):
    o, sty = ORI[axis], STY[style]
    key = f"{o['code']}_{style}"
    f = tr.fit(body, axis, ALPHA, T)
    d = build(f, style)
    L = L_out(f, style)
    # 2D
    os.makedirs(os.path.join(OUT, "dielines"), exist_ok=True)
    base = os.path.join(OUT, "dielines", key)
    w, h = d.size()
    title = (f"{o['name']}-{sty['name']} — {d.name}: заготовка {w:.1f} × {h:.1f} мм, α = {ALPHA}°, картон {T:g} мм "
             f"(вид із друкованого боку)")
    export.draw(d, base + ".svg", base + ".pdf", title=title)
    export.draw(d, base + ".png", title=title)
    export.dxf(d, base + ".dxf")
    r = dict(name=f"{o['name']}-{sty['name']}", orientation=o["desc"], construction=sty["desc"], **blank_stats(d))
    # 3D: розміщення в системі виробу
    M, err = tr.placement(d, f)
    s_ax = d.notes["axial_sign"]          # +1: торець L на −k (фронт для Ф1), −1: на +k
    r["placement_err_mm"] = round(err, 4)
    r["axial_sign"] = s_ax

    def place(u=None, angles=None):
        out = {}
        for n, m in d.meshes(u, angles).items():
            out[n] = m.apply_transform(M)
        return out

    fin = place()
    boxm = trimesh.util.concatenate(list(fin.values()))
    ext = boxm.extents
    exp = np.zeros(3)
    Fo, Ao, Bo = tri_pts(f, "outer")
    exp[f["k"]], exp[f["j"]], exp[2] = L, Bo[0] - Fo[0], Ao[1] - Fo[1]
    r["outer_mm"] = [round(v, 1) for v in ext]
    r["outer_expected_mm"] = [round(v, 1) for v in exp]
    r["collisions_final"] = checks.collisions(d, fin)
    r["product_fit"] = checks.clearance(body, fin)
    r["contact"] = {s: dict(z_mm=f["contact"][s]["z"], axial_mm=f["contact"][s]["axial"],
                            length_mm=f["contact"][s]["length_mm"]) for s in ("F", "B")}
    # затиск у моделі: відстань від вершин виробу на лінії дотику до панелі схилу (0 — схил лежить на ребрі)
    for s, n_, d_, pan in (("F", f["nF"], f["dF"], "slope_F"), ("B", f["nB"], f["dB"], "slope_B")):
        q = body.vertices[(d_ - body.vertices[:, [f["j"], 2]] @ n_) < 0.25]
        _, dist, _ = trimesh.proximity.closest_point(fin[pan], q)
        r["contact"][s]["model_gap_mm"] = [round(float(dist.min()), 3), round(float(dist.max()), 3)]
    _, dist, _ = trimesh.proximity.closest_point(boxm, LOGO_PTS[:: max(1, len(LOGO_PTS) // 4000)])
    r["logo_clear_mm"] = round(float(dist.min()), 2)
    _, dist, _ = trimesh.proximity.closest_point(boxm, NFC_PTS)
    r["nfc_clear_mm"] = round(float(dist.min()), 2)
    Tf = d.transforms()
    pairs = ([("glue", "slope_B")] + [(n, "slope_B") for n in d.panels if "_tuck" in n] +
             [(n, f"end_{n.split('_')[1]}") for n in d.panels if n.startswith("dust_")]) if style == "A" else \
        ([(n, "slope_F") for n in d.panels if "_tuckF" in n] + [(n, "slope_B") for n in d.panels if "_tuckB" in n] +
         [("ridge_tuck", "slope_F")])
    r["layers"] = {f"{a}→{b}": layer_check(d, Tf, a, b) for a, b in pairs}
    # перетини під час складання: панелі між собою і з виробом (опукла оболонка — консервативно)
    def hits(Mu, P):
        out = []
        for n, m in Mu.items():
            v = checks.inter_volume(P, m)
            if not v <= 1.0:
                out.append((n, round(v, 2)))
        return out

    mids, prod_hits = {}, {}
    Lp = f["Lp"]
    if style == "A":
        for psi in (178, 150, 120, 90, 60, 30, 0):
            c = checks.collisions(d, place(1.0, tr.popup_angles(d, psi)))
            if c:
                mids[f"psi{psi}"] = c
        for u in (1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 5.5, 6.0):
            Mu = place(u)
            c = checks.collisions(d, Mu)
            if c:
                mids[f"u{u:.1f}"] = c
            if u >= 4.5:
                hh = hits(Mu, HULL)
                if hh:
                    prod_hits[f"u{u:.1f}"] = hh
        Mu = place(4.0)
        for fr in (1.0, 0.75, 0.5, 0.25):
            P = HULL.copy()
            sh = np.zeros(3)
            sh[f["k"]] = fr * f["L_in"] * s_ax                 # крізь відкритий торець R
            hh = hits(Mu, P.apply_translation(sh))
            if hh:
                prod_hits[f"insert_{fr:.2f}"] = hh
        r["steps"] = 6
    else:
        for u in np.arange(0.5, 4.01, 0.5):
            Mu = place(float(u))
            c = checks.collisions(d, Mu)
            if c:
                mids[f"u{u:.1f}"] = c
            hh = hits(Mu, HULL)
            if hh:
                prod_hits[f"u{u:.1f}"] = hh
        r["steps"] = 4
    r["collisions_during_fold"] = mids
    r["product_hits_during_fold"] = prod_hits
    if style == "A":
        flat = trimesh.util.concatenate(list(place(1.0, tr.popup_angles(d, 179.0)).values()))
        e = np.sort(flat.extents)[::-1]
        r["flat_tube_mm"] = [round(e[0], 1), round(e[1], 1)]          # пласка склеєна трубка (4 шари картону)
    # стрічки, пломба, друк
    belt = o["belt"]
    ribbons = {f"ribbon_{i}": ribbon_mesh(f, s * belt) for i, s in enumerate((-1, 1))}
    seals = seal_meshes(f, style, L)
    host = o["host"] if axis == "x" else ("end_L" if s_ax > 0 else "end_R")     # Ф1: торець на −Y (бік фронту)
    logo, host, logo_size = logo_meshes(f, L, host)
    r["ribbon"] = dict(stations_mm=[-belt, belt], width_mm=RIB_W, ring_len_mm=round(ring_length(f)),
                       handle_h_mm=HANDLE_H, total_mm=round(2 * ring_length(f)),
                       loop_lean_deg=round(loop_lean(belt), 1),
                       loop_gap_top_mm=round(2 * (belt - HANDLE_H * math.sin(math.radians(loop_lean(belt)))
                                                  - RIB_W / 2 * math.cos(math.radians(loop_lean(belt)))), 1))
    r["seal"] = dict(count=len(seals), size_mm=[SEAL_W, 2 * SEAL_L])
    r["print"] = dict(host=host, logo_block_mm=logo_size)
    host_local = np.linalg.inv(M @ Tf[host])

    def logo_at(u=None, angles=None):
        Th = M @ d.transforms(u, angles)[host] @ host_local
        return {n: m.copy().apply_transform(Th) for n, m in logo.items()}

    # кадри складання
    if style == "A":
        spec = [("0", dict(u=1.0, angles=tr.popup_angles(d, 178.0)), None, "0 склеєна трубка, лежить пласко"),
                ("0h", dict(u=1.0, angles=tr.popup_angles(d, 90.0)), None, "1 розкрити трубку (один рух)"),
                ("1", dict(u=1.0), None, "1 трубка розкрита"),
                ("2", dict(u=2.0), None, "2 пилові клапани, язик першого торця"),
                ("3", dict(u=3.0), None, "3 перший торець закрито"),
                ("4", dict(u=4.0), 0.55 * Lp * s_ax, "4 виріб заходить із другого торця"),
                ("5", dict(u=5.0), 0.0, "5 пилові клапани другого торця"),
                ("6", dict(u=6.0), 0.0, "6 другий торець закрито"),
                ("7", dict(), 0.0, "7 стрічки-ручки й пломби")]
    else:
        spec = [("0", dict(u=0.0), 0.0, "0 заготовка, виріб стоїть на дні"),
                ("1", dict(u=1.0), 0.0, "1 торцеві трикутники вгору"),
                ("2", dict(u=2.0), 0.0, "2 язики торців усередину"),
                ("3", dict(u=3.0), 0.0, "3 задній схил, язик гребеня всередину"),
                ("4", dict(u=4.0), 0.0, "4 передній схил закрито"),
                ("5", dict(), 0.0, "5 стрічки-ручки й пломба")]
    frames = []
    for lab, kw, prod_shift, text in spec:
        Mu = place(kw.get("u"), kw.get("angles"))
        sc = {node(n, d.panels[n].kind): m for n, m in Mu.items()}
        sc.update(logo_at(kw.get("u"), kw.get("angles")))
        if prod_shift is not None:
            sc.update(product_parts(prod_shift, f))
        if lab == spec[-1][0]:
            sc.update(ribbons)
            sc.update(seals)
        sc, ext_ = framed(sc)
        g = f"{key}_u{lab}.glb"
        export.glb(sc, os.path.join(BUILD, g))
        view = (-0.55, 0.62, 0.66)
        if prod_shift:                           # виріб заходить у відкритий торець: дивимось з боку, де його не
            view = (0.6, 0.55, -0.6) if axis == "x" else (0.6, 0.55, 0.6)   # закриває розгорнутий торцевий клапан
        shots.append(dict(glb=g, out=f"{key}_u{lab}.png", w=900, h=700, cam=camera(ext_, view=view), bg="#efeae2",
                          exposure=0.95, envIntensity=0.8, shadowOpacity=0.18))
        frames.append(dict(label=lab, text=text, png=f"renders/{key}_u{lab}.png"))
        if lab == spec[-1][0]:
            hero_ext = ext_
            shots.append(dict(glb=g, out=f"{key}_hero.png", w=1400, h=1050,
                              cam=camera(ext_, view=(-0.58, 0.28, 0.80), k=0.98, aspect=1400 / 1050, ty=0.47),
                              bg="#ebe6de", exposure=0.88, envIntensity=0.7, shadowOpacity=0.28,
                              keyPos=[-260, 380, 320],
                              boardColor="#4b4d4b", flapColor="#4b4d4b", lockColor="#4b4d4b",
                              ribbonColor="#24b6c2", sealColor="#f6f5f0"))
    r["frames"] = frames
    r["hero_extent_mm"] = [round(v, 1) for v in hero_ext]
    # розріз (лише Б: переріз однаковий для А і Б): коробка й виріб розрізані посередині, ближня половина знята
    if style == "B":
        ek = np.eye(3)[f["k"]]
        org = ek * f["ck"]
        sc = {}
        for n, m in fin.items():                                 # тонкі пластини — без «кришки» зрізу
            q = trimesh.intersections.slice_mesh_plane(m, ek, org, cap=False)
            if len(q.faces):
                sc[node(n, d.panels[n].kind)] = q
        for n, m in product_parts(0.0, f).items():
            q = trimesh.intersections.slice_mesh_plane(m, ek, org, cap=True)
            if len(q.faces):
                sc[n] = q
        sc, ext_ = framed(sc)
        g = f"{o['code']}_section.glb"
        export.glb(sc, os.path.join(BUILD, g))
        view = (-1.0, 0.36, 0.26) if axis == "x" else (-0.26, 0.36, 1.0)
        shots.append(dict(glb=g, out=f"{o['code']}_section.png", w=1400, h=1050,
                          cam=camera(ext_, view=view, k=1.0, aspect=1400 / 1050), bg="#ebe6de", exposure=1.0,
                          envIntensity=0.85, shadowOpacity=0.2, concrete="#c9b79f",
                          keyPos=[-420, 360, 40] if axis == "x" else [-40, 360, 420],   # тінь — за коробку
                          boardColor="#4b4d4b", flapColor="#6a6d6b", lockColor="#24b6c2"))
    return key, r


def sheets(res):
    from PIL import Image, ImageDraw, ImageFont
    font = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    F = ImageFont.truetype(font, 22)
    Fb = ImageFont.truetype(font.replace("Sans.ttf", "Sans-Bold.ttf"), 28)
    for key, r in res["variants"].items():
        ims = [Image.open(os.path.join(OUT, fr["png"])).convert("RGB") for fr in r["frames"]]
        cols = 3
        rows = (len(ims) + cols - 1) // cols
        w, h = ims[0].size
        sheet = Image.new("RGB", (cols * w, rows * (h + 46) + 60), "#ffffff")
        dr = ImageDraw.Draw(sheet)
        dr.text((20, 14), f"{r['name']}: {r['construction']} — послідовність складання (boxkit, навчальна модель)",
                font=Fb, fill="#222")
        for i, (im, fr) in enumerate(zip(ims, r["frames"])):
            x, y = (i % cols) * w, 60 + (i // cols) * (h + 46)
            sheet.paste(im, (x, y + 46))
            dr.text((x + 12, y + 10), fr["text"], font=F, fill="#333")
        sheet.save(os.path.join(OUT, f"{key}_sequence.png"))
    keys = ["f2_A", "f2_B", "f1_A", "f1_B"]
    ims = [Image.open(os.path.join(OUT, "renders", f"{k}_hero.png")).convert("RGB").resize((700, 525)) for k in keys]
    top = 96
    sheet = Image.new("RGB", (1400, 2 * (525 + 44) + top), "#ffffff")
    dr = ImageDraw.Draw(sheet)
    dr.text((20, 14), "Трикутна коробка: чотири варіанти, α = 60°", font=Fb, fill="#222")
    dr.text((20, 54), "графітовий картон 1.5 мм, атласні стрічки-ручки, паперова пломба; габарит X × Y × Z, мм",
            font=F, fill="#555")
    for i, (im, k) in enumerate(zip(ims, keys)):
        r = res["variants"][k]
        x, y = (i % 2) * 700, top + (i // 2) * (525 + 44)
        sheet.paste(im, (x, y + 44))
        e = r["outer_expected_mm"]
        dr.text((x + 12, y + 10), f"{r['name']}: {e[0]:.0f} × {e[1]:.0f} × {e[2]:.0f} мм, заготовка {r['blank_area_cm2']:.0f} см²",
                font=F, fill="#333")
    sheet.save(os.path.join(OUT, "variants_hero.png"))


def run(render=True):
    os.makedirs(BUILD, exist_ok=True)
    res = dict(product=dict(stl="exports/stl/01_body_concrete.stl (+02 кришка)", extents_mm=[round(v, 2) for v in body.extents],
                            volume_cm3=round(V_PROD / 1000, 1), cg_mm=np.round(CG, 2).tolist()),
               T_mm=T, alpha_models=ALPHA, handle_h_mm=HANDLE_H, ribbon_w_mm=RIB_W, sweep={}, variants={})
    for axis in ("x", "y"):
        res["sweep"][axis] = [geometry(tr.fit(body, axis, al, T)) for al in ALPHAS]
    section_figure(os.path.join(OUT, "section.png"))
    sweep_figure(res["sweep"], os.path.join(OUT, "sweep.png"))
    shots = []
    for axis in ("x", "y"):
        for style in ("A", "B"):
            k, r = variant(axis, style, shots)
            res["variants"][k] = r
            print(k, "blank", r["blank_mm"], r["blank_area_cm2"], "coll", r["collisions_final"], "fold",
                  r["collisions_during_fold"], "prod", r["product_hits_during_fold"], "fit", r["product_fit"],
                  "logo", r["logo_clear_mm"], "err", r["placement_err_mm"], flush=True)
    with open(os.path.join(BUILD, "shots.json"), "w") as fh:
        json.dump(shots, fh, indent=1)
    with open(os.path.join(OUT, "results.json"), "w") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    if render:
        subprocess.run(["node", os.path.join(ROOT, "cad/render/render.js"), os.path.join(BUILD, "shots.json"),
                        os.path.join(OUT, "renders")], check=True)
        sheets(res)
    return res


if __name__ == "__main__":
    run(render="--no-render" not in sys.argv)
