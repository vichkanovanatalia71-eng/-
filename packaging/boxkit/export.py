"""Експорт розгортки: креслення SVG/PDF (лінії різу, бігу, клею, виліт під обріз), DXF із шарами для штанцформи,
GLB складеного стану (для рендера). Кольори ліній — домовленість цього проєкту; у картонажника — його специфікація."""
import numpy as np
import trimesh
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MPoly
from shapely.geometry import Polygon

LINES = {   # тип лінії: (колір, стиль, товщина пт, шар DXF, колір ACI)
    "cut": ("#d40000", "-", 0.9, "CUT", 1),
    "crease": ("#0057b8", (0, (6, 3)), 0.9, "CREASE", 5),
    "perf": ("#1a8a3a", (0, (2, 2)), 0.9, "PERF", 3),
    "glue": ("#b08a00", "-", 0.5, "GLUE", 2),
    "bleed": ("#9a9a9a", (0, (1, 2)), 0.5, "BLEED", 8),
}


def draw(d, path_svg, path_pdf=None, bleed=3.0, title=None):
    w, h = d.size()
    fig_w = 11.69
    fig, ax = plt.subplots(figsize=(fig_w, fig_w * 0.707))
    for g in d.glue:
        ax.add_patch(MPoly(g, closed=True, facecolor="#f2d675", edgecolor=LINES["glue"][0], hatch="////", lw=0.5, alpha=0.6))
    b = d.blank().buffer(bleed, join_style=2)
    for ring in ([b.exterior] if b.geom_type == "Polygon" else [g.exterior for g in b.geoms]):
        x, y = ring.xy; ax.plot(x, y, color=LINES["bleed"][0], ls=LINES["bleed"][1], lw=LINES["bleed"][2])
    for s in d.cut_lines():
        a = np.array(s); ax.plot(a[:, 0], a[:, 1], color=LINES["cut"][0], ls=LINES["cut"][1], lw=LINES["cut"][2], solid_capstyle="round")
    for c in d.creases():
        a = np.array(c); ax.plot(a[:, 0], a[:, 1], color=LINES["crease"][0], ls=LINES["crease"][1], lw=LINES["crease"][2])
    for p in d.perfs:
        a = np.array(p); ax.plot(a[:, 0], a[:, 1], color=LINES["perf"][0], ls=LINES["perf"][1], lw=LINES["perf"][2])
    for n, p in d.panels.items():
        c = Polygon(p.poly).representative_point()
        ax.text(c.x, c.y, n.replace("_", " "), fontsize=6.5, ha="center", va="center", color="#555")
    x0, y0, x1, y1 = d.blank().bounds
    ax.set_xlim(x0 - 25, x1 + 25); ax.set_ylim(y0 - 25, y1 + 25); ax.set_aspect("equal"); ax.axis("off")
    from matplotlib.lines import Line2D
    leg = [Line2D([0], [0], color=LINES[k][0], ls=LINES[k][1], lw=1.2, label=lab) for k, lab in
           (("cut", "різ"), ("crease", "біг (згин)"), ("bleed", f"виліт під обріз {bleed:g} мм"))]
    leg.append(plt.Rectangle((0, 0), 1, 1, facecolor="#f2d675", edgecolor=LINES["glue"][0], hatch="////", label="клей"))
    ax.legend(handles=leg, loc="lower right", fontsize=7, frameon=False)
    ax.set_title(title or f"{d.name}: заготовка {w:.1f} × {h:.1f} мм, картон {d.T:g} мм (вид із друкованого боку)", fontsize=9)
    fig.tight_layout()
    fig.savefig(path_svg)
    if path_pdf:
        fig.savefig(path_pdf)
    plt.close(fig)


def dxf(d, path):
    import ezdxf
    doc = ezdxf.new("R2010", setup=True)
    msp = doc.modelspace()
    for k, (col, ls, lw, layer, aci) in LINES.items():
        doc.layers.add(layer, color=aci, linetype="DASHED" if k == "crease" else ("DOT" if k in ("perf", "bleed") else "CONTINUOUS"))
    for s in d.cut_lines():
        msp.add_lwpolyline(s, dxfattribs={"layer": "CUT"})
    for c in d.creases():
        msp.add_line(c[0], c[1], dxfattribs={"layer": "CREASE"})
    for p in d.perfs:
        msp.add_lwpolyline(p, dxfattribs={"layer": "PERF"})
    for g in d.glue:
        msp.add_lwpolyline(list(g) + [g[0]], dxfattribs={"layer": "GLUE"})
    doc.units = ezdxf.units.MM
    doc.saveas(path)


C = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)   # Z угору (мм) → Y угору (мм) для рендерера


def glb(meshes_mm, path):
    sc = trimesh.Scene()
    for n, m in meshes_mm.items():
        q = m.copy()
        q.vertices = q.vertices @ C.T
        q.fix_normals()
        sc.add_geometry(trimesh.graph.smooth_shade(q, angle=np.radians(30), facet_minarea=None), node_name=n, geom_name=n)
    sc.export(path)
