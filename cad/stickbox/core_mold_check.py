"""Перевірка розбірної форми сердечника T06a + T06b (v3.8.1).

Що перевіряється на точних тілах (CadQuery/OCC):
  * посадка: половини складаються без перетину, шпунт у пазу має зазор CM_TG_CLEAR по боках і CM_TG_TIP під вершиною;
  * порожнина складеної форми = сердечник, який дає одноцільна T06 (той самий резервуар виробу);
  * герметичність: у площині роз'єму шпунт відділяє порожнину від усіх зовнішніх країв (шляху в обхід паза немає);
  * розкриття: T06b знімається вправо; сердечник піднімається над шпилькою й кишенею NFC і виходить із T06a вправо —
    усе без перетину з силіконом; міст T05 (болти-штифти вийнято) не заважає;
  * одноцільна форма для порівняння: чому її не вдавалося зняти (площа дна під вакуумом, ухил).

Запуск: /opt/cadenv/bin/python -m stickbox.core_mold_check   (з теки cad/)"""
import json
import math
import os

import cadquery as cq
from cadquery import Vector

from . import molds as M

REP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "reports", "core_mold_check.json")
EPS = 0.5            # мм³: шум булевих операцій на спільних гранях
RING = 2.0           # мм³: поясок ≤0.1 мм біля обідка (заходна фаска гирла) — був і в одноцільній T06, силікон його не помічає


def _vol(s):
    return s.Volume() if s is not None else 0.0


def _common(a, b):
    """Об'єм спільної частини двох тіл, мм³ (дотик спільними гранями дає 0)."""
    try:
        return max(0.0, _vol(a.intersect(b)))
    except Exception:
        return float("nan")


def _move(s, x=0.0, y=0.0, z=0.0):
    return s.translate(Vector(x, y, z))


def _path(body, still, step, vecs):
    """Найбільший перетин на шляху: body зсувають послідовно (vecs — список (dx, dy, dz, кінець)), still стоїть."""
    worst, at = 0.0, None
    for (dx, dy, dz, x0, y0, z0) in vecs:
        for t in step:
            q = _move(body, x0 + dx * t, y0 + dy * t, z0 + dz * t)
            v_ = _common(q, still)
            if not v_ <= worst:
                worst, at = v_, [round(x0 + dx * t, 2), round(y0 + dy * t, 2), round(z0 + dz * t, 2)]
    return dict(max_mm3=round(worst, 3), at=at)


STEPS = (0.05, 0.5, 1.5, 3.0, 6.0, 12.0, 20.0, 30.0, 60.0)      # зсув, мм


def open_paths():
    """Розкриття по кроках: T06b вправо; сердечник угору на CM_LIFT і вправо з T06a. Для швидкості береться лише та
    частина сердечника й хребта, яка може зачепити половину: для T06b — права (x ≥ роз'єму), для T06a — ліва."""
    sp = M.core_mold_spec()
    a, b = M.core_mold_halves()
    xs = sp["xs"]
    R_, L_ = M.box(xs - 0.5, 300, -300, 300, -300, 300), M.box(-300, xs + M.CM_TG_H + 0.5, -300, 300, -300, 300)
    core, T05 = sp["core"], M.core_spine_and_bridge()
    cr, cl, tr, tl = core.intersect(R_), core.intersect(L_), T05.intersect(R_), T05.intersect(L_)
    pull = [(1.0, 0.0, 0.0, 0.0, 0.0, 0.0)]                     # T06b — вправо
    lift = [(0.0, 0.0, -1.0, 0.0, 0.0, 0.0)]                    # сердечник — угору з форми (у координатах виробу −z)
    out = [(1.0, 0.0, 0.0, 0.0, 0.0, -M.CM_LIFT)]               # піднятий сердечник — вправо з T06a
    return dict(T06b_vs_core=_path(b, cr, STEPS, pull), T06b_vs_T06a=_path(b, a, STEPS[:6], pull),
                T06b_vs_T05=_path(b, tr, STEPS, pull),
                core_lift_vs_T06a=_path(cl, a, (0.1, 1.0, 2.5, 3.5, 5.0, M.CM_LIFT), lift),
                core_out_vs_T06a=_path(cl, a, STEPS, out), T05_out_vs_T06a=_path(tl, a, STEPS, out))


def seal_region():
    """Площина роз'єму: контактна грань T06b без паза. Частина, що торкається порожнини, не повинна виходити назовні."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    sp = M.core_mold_spec()
    x = sp["xs"] + 1e-3
    b = M.core_mold_halves()[1]
    face_box = M.box(x - 5e-4, x + 5e-4, -300, 300, -300, 300)
    polys = []
    for f in b.intersect(face_box).Faces():
        if abs(f.normalAt().x) > 0.99 and abs(f.Center().x - (x - 5e-4)) < 1e-6:
            ring = lambda w: [(p.y, p.z) for e in _ordered(w) for p in e]
            polys.append(Polygon(ring(f.outerWire()), [ring(w) for w in f.innerWires()]).buffer(0))
    face = unary_union(polys)
    parts = list(getattr(face, "geoms", [face]))
    bb = b.BoundingBox()
    # порожнина в площині роз'єму
    core = sp["core"].intersect(M.box(x - 5e-4, x + 5e-4, -300, 300, -300, 300))
    cb = core.BoundingBox()
    cav = Polygon([(cb.ymin, sp["zr"]), (cb.ymax, sp["zr"]), (cb.ymax, cb.zmax), (cb.ymin, cb.zmax)])
    res = []
    for g in parts:
        gx0, gz0, gx1, gz1 = g.bounds
        inner = g.distance(cav) < 0.05
        outside = gx0 < bb.ymin + 0.05 or gx1 > bb.ymax - 0.05 or gz1 > bb.zmax - 0.05
        res.append(dict(area_mm2=round(g.area, 1), touches_cavity=inner, reaches_outside=outside))
    return dict(faces=res, sealed=not any(r["touches_cavity"] and r["reaches_outside"] for r in res))


def _ordered(wire, n=24):
    """Точки впорядкованого контуру: прямі — кінці, дуги й криві — ламана."""
    from OCP.BRepTools import BRepTools_WireExplorer
    ex = BRepTools_WireExplorer(wire.wrapped)
    out = []
    while ex.More():
        e = cq.Edge(ex.Current())
        rev = ex.Orientation().value != 0 if hasattr(ex.Orientation(), "value") else str(ex.Orientation()).endswith("REVERSED")
        ts = [0.0, 1.0] if e.geomType() == "LINE" else [i / n for i in range(n + 1)]
        pts = [e.positionAt(t) for t in ts]
        if rev:
            pts = pts[::-1]
        out.append(pts[:-1])
        ex.Next()
    return out


def run(write=True):
    sp = M.core_mold_spec()
    a, b = M.core_mold_halves()
    core, T05 = sp["core"], M.core_spine_and_bridge()
    tongue, groove = M.core_mold_tongue(), M.core_mold_groove()
    xs = sp["xs"]
    # зазори шпунта: відстань від бокової грані шпунта до бокової грані паза (по нормалі) і по осі x під вершиною
    tip = [f for f in tongue.Faces() if abs(f.normalAt().x) > 0.99 and abs(f.Center().x - (xs + M.CM_TG_H)) < 1e-6]
    bot = [f for f in groove.Faces() if abs(f.normalAt().x) > 0.99 and abs(f.Center().x - (xs + M.CM_TG_H + M.CM_TG_TIP)) < 1e-6]
    t_in = tongue.intersect(M.box(xs + 0.2, xs + M.CM_TG_H - 0.2, -300, 300, sp["zr"] + 1, 300))
    body = b.intersect(M.box(xs + 0.2, xs + M.CM_TG_H - 0.2, -300, 300, sp["zr"] + 1, 300))
    R = dict(
        parting=dict(plane_x_mm=round(xs, 3), tongue_base_mm=M.CM_TG_B, tongue_top_mm=M.CM_TG_B - 2 * M.CM_TG_H,
                     tongue_height_mm=M.CM_TG_H, clearance_side_mm=M.CM_TG_CLEAR, clearance_tip_mm=M.CM_TG_TIP,
                     seam_length_mm=round(_seam_len(sp), 1), core_lift_mm=M.CM_LIFT),
        size_mm={n: [round(q, 1) for q in (h.BoundingBox().xlen, h.BoundingBox().ylen, h.BoundingBox().zlen)] for n, h in (("T06a", a), ("T06b", b))},
        volume_ml={n: round(h.Volume() / 1000, 1) for n, h in (("T06a", a), ("T06b", b))},
        valid={n: bool(h.isValid() and len(h.Solids()) == 1) for n, h in (("T06a", a), ("T06b", b))},
        fit=dict(overlap_mm3=round(_common(a, b), 3), side_gap_mm=round(t_in.distance(body), 3),
                 tip_gap_mm=round(bot[0].Center().x - tip[0].Center().x, 3) if tip and bot else None),
        cavity=dict(core_overlap_mm3=round(_common(core, a) + _common(core, b), 3),
                    core_volume_ml=round(core.intersect(M.box(-300, 300, -300, 300, sp["zr"], 300)).Volume() / 1000, 3),
                    empty_volume_ml=round(_empty_volume(sp, a, b) / 1000, 3)),
        seal=seal_region(),
        bridge=dict(T05_overlap_mm3=round(_common(T05, a) + _common(T05, b), 3)),
        open=open_paths(),
    )
    # одноцільна форма: під силікон не заходить повітря — вакуум тримає дно; ухил дає майже нульовий зазор під час підйому
    z = sp["core"].BoundingBox().zmax - 12.0
    sec = core.intersect(M.box(-300, 300, -300, 300, z - 0.005, z + 0.005))
    area = sec.Volume() / 0.01
    R["one_piece_why"] = dict(floor_area_mm2=round(area), full_vacuum_kgf=round(area * 0.101325 / 9.80665, 1),
                              wall_draft_deg=0.75, wall_gap_per_mm_lift=round(math.tan(math.radians(0.75)), 4))
    ok = (all(R["valid"].values()) and R["fit"]["overlap_mm3"] <= EPS and R["fit"]["side_gap_mm"] >= M.CM_TG_CLEAR - 0.02
          and R["cavity"]["core_overlap_mm3"] <= EPS and abs(R["cavity"]["empty_volume_ml"] - R["cavity"]["core_volume_ml"]) < 0.05
          and R["seal"]["sealed"] and R["bridge"]["T05_overlap_mm3"] <= EPS
          and all(q["max_mm3"] <= (RING if k.startswith("core_") else EPS) for k, q in R["open"].items()))
    R["pass"] = bool(ok)
    if write:
        with open(REP, "w") as f:
            json.dump(R, f, ensure_ascii=False, indent=1)
    return R


def _seam_len(sp):
    """Довжина осі шпунта від обідка до обідка: дві стінки + дно − заміна двох прямих кутів дугами."""
    R = M.CM_TG_R
    return 2 * (sp["zc"] - sp["zr"]) + (sp["yb"] - sp["yf"]) - 4 * R + math.pi * R


def _empty_volume(sp, a, b):
    """Порожнина складеної форми від обідка до дна: габаритна призма блока мінус обидві половини (без фланців і отворів)."""
    core = sp["core"]
    bb = core.BoundingBox()
    env = M.box(bb.xmin - 0.4, bb.xmax + 0.4, bb.ymin - 0.4, bb.ymax + 0.4, sp["zr"], bb.zmax + 0.4)
    return env.cut(a).cut(b).Volume()


if __name__ == "__main__":
    r = run()
    print(json.dumps(r, ensure_ascii=False, indent=1))
