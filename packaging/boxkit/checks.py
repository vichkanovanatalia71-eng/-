"""Перевірки складеного стану: перетини панелей (тіла з товщиною T), влучання язичків у прорізи, посадка виробу.

Перетини рахує булева операція manifold3d (через trimesh) — об'єм спільної частини двох панелей. Сусідні панелі
(батько—дитина) на бігу перекриваються «кутиком» T/2 × T/2 за моделлю середньої площини — їх не порівнюємо."""
import itertools
import warnings

import numpy as np
import trimesh


def _aabb_overlap(a, b, pad=0.0):
    return np.all(a.bounds[0] - pad <= b.bounds[1]) and np.all(b.bounds[0] - pad <= a.bounds[1])


def inter_volume(a, b):
    if not _aabb_overlap(a, b):
        return 0.0
    try:
        with warnings.catch_warnings(), np.errstate(divide="ignore", invalid="ignore"):
            warnings.simplefilter("ignore", RuntimeWarning)
            r = trimesh.boolean.intersection([a, b], engine="manifold")
            return float(r.volume) if r is not None and len(r.faces) else 0.0
    except Exception:
        return float("nan")


def collisions(d, meshes, tol=1.0):
    """[(панель, панель, мм³)] для несусідніх пар із перетином > tol мм³."""
    adj = {frozenset((p.name, p.parent)) for p in d.panels.values() if p.parent}
    adj |= {frozenset(c) for c in d.notes.get("contacts", [])}   # кути без бігу, що змикаються (клейовий шов)
    out = []
    for a, b in itertools.combinations(meshes, 2):
        if frozenset((a, b)) in adj:
            continue
        v = inter_volume(meshes[a], meshes[b])
        if not v <= tol:                      # також ловить nan
            out.append((a, b, round(v, 2)))
    return out


def clearance(product, meshes, n=20000, seed=1):
    """Найменша відстань від поверхні виробу до панелей (мм) і об'єм перетину виробу з панелями (мм³)."""
    box = trimesh.util.concatenate(list(meshes.values()))
    pts, _ = trimesh.sample.sample_surface_even(product, n, seed=seed)
    pts = np.vstack([pts, product.vertices[:: max(1, len(product.vertices) // 20000)]])
    _, dist, tri = trimesh.proximity.closest_point(box, pts)
    vol = sum(v for v in (inter_volume(product, m) for m in meshes.values()) if v == v)
    i = int(np.argmin(dist))
    return dict(min_mm=round(float(dist.min()), 2), p5_mm=round(float(np.percentile(dist, 5)), 2),
                at=np.round(pts[i], 1).tolist(), overlap_mm3=round(vol, 2))
