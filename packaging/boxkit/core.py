"""Розгортка коробки як дерево панелей зі згинами: геометрія заготовки, 3D-згинання, перевірки.

Заготовку видно з друкованого (зовнішнього) боку, вона лежить у площині XY, друк дивиться в +Z. Кожна панель —
многокутник у координатах заготовки (мм) і шарнір із батьківською панеллю (лінія бігу). Кут згину додатний, коли
панель іде від друкованого боку (−Z) — так згинаються стінки, щоб друк лишився зовні. Згинання — композиція
поворотів навколо ліній бігу від кореня: T(дитина) = T(батько) · R(шарнір, кут · прогрес).

Товщина картону T: панелі — середня площина листа; правило середньої лінії: від бігу до бігу = внутрішній розмір + T.
Точні припуски залежать від картонажника — їх треба взяти з його таблиці перед виробництвом."""
from dataclasses import dataclass, field
import math

import numpy as np
import trimesh
from shapely.geometry import Polygon, LineString, Point
from shapely.ops import unary_union


@dataclass
class Panel:
    name: str
    poly: list                       # [(x, y)] у координатах заготовки, мм
    parent: str = None
    hinge: tuple = None              # ((x0, y0), (x1, y1)) — спільне ребро з батьком
    angle: float = 0.0               # кут згину в кінцевому стані, град; + = від друкованого боку
    step: int = 0                    # крок складання (0 — нерухома)
    kind: str = "panel"              # panel | flap | glue | ear | tuck | lock
    lift: float = 0.0                # зсув шару вздовж нормалі в кінці згину, мм (+ = до друкованого боку); для клапанів,
                                     # що лягають один на одного (дно, пилові клапани, клейовий шов) — шар іде на T


@dataclass
class Dieline:
    name: str
    T: float                         # товщина картону, мм
    panels: dict = field(default_factory=dict)
    cuts: list = field(default_factory=list)      # додаткові лінії різу (прорізи, щілини): [((x0,y0),(x1,y1)), ...]
    holes: list = field(default_factory=list)     # отвори: [[(x,y), ...], ...]
    perfs: list = field(default_factory=list)     # перфорація
    glue: list = field(default_factory=list)      # клейові зони: [[(x,y), ...], ...]
    notes: dict = field(default_factory=dict)

    def add(self, name, poly, parent=None, hinge=None, angle=0.0, step=0, kind="panel", lift=0.0):
        snap = lambda q: tuple(round(float(c), 6) + 0.0 for c in q)      # прибрати шум ~1e-14 (спільні ребра — точно)
        self.panels[name] = Panel(name, [snap(q) for q in poly], parent, tuple(map(snap, hinge)) if hinge else None,
                                  angle, step, kind, lift)
        return self.panels[name]

    # ------------------------------------------------ 2D: контур різу, біги
    def blank(self):
        # панелі, що лише торкаються по бігу (з точністю до 1e-4), зливаються в одну заготовку
        u = unary_union([Polygon(p.poly).buffer(1e-4, join_style=2) for p in self.panels.values()]).buffer(-1e-4, join_style=2)
        for h in self.holes:
            u = u.difference(Polygon(h))
        return u

    def creases(self):
        """Лінії бігу = спільне ребро дитини й батька (не весь заданий шарнір: решта ребра — різ)."""
        out = []
        for p in self.panels.values():
            if not p.parent:
                continue
            sh = Polygon(p.poly).boundary.intersection(Polygon(self.panels[p.parent].poly).boundary.buffer(1e-4))
            parts = [g for g in getattr(sh, "geoms", [sh]) if g.geom_type == "LineString" and g.length > 0.1]
            if not parts:
                raise ValueError(f"{p.name}: немає спільного ребра з {p.parent}")
            pts = np.array([c for g in parts for c in g.coords])
            a = np.array(p.hinge[1]) - np.array(p.hinge[0]); a /= np.linalg.norm(a)
            t = (pts - np.array(p.hinge[0])) @ a
            off = np.abs((pts - np.array(p.hinge[0])) @ np.array([-a[1], a[0]])).max()
            if off > 0.05:
                raise ValueError(f"{p.name}: шарнір не лежить на спільному ребрі ({off:.2f} мм)")
            h0 = np.array(p.hinge[0])
            out.append((tuple(h0 + a * t.min()), tuple(h0 + a * t.max())))
        return out

    def cut_lines(self):
        """Контур заготовки мінус лінії бігу (біг лежить на межі двох панелей і не ріжеться) + прорізи й отвори."""
        b = self.blank()
        rings = [b.exterior] + list(b.interiors) if b.geom_type == "Polygon" else \
            [r for g in b.geoms for r in [g.exterior] + list(g.interiors)]
        cr = unary_union([LineString(h).buffer(0.01) for h in self.creases()])
        segs = []
        for r in rings:
            c = list(r.coords)
            for a, b_ in zip(c, c[1:]):
                ls = LineString([a, b_]).difference(cr)
                for g in (ls.geoms if hasattr(ls, "geoms") else [ls]):
                    if g.length > 0.05:
                        segs.append(list(g.coords))
        segs += [list(s) for s in self.cuts]
        return segs

    def size(self):
        x0, y0, x1, y1 = self.blank().bounds
        return x1 - x0, y1 - y0

    # ------------------------------------------------ 3D: згинання
    def _axis(self, p):
        (x0, y0), (x1, y1) = p.hinge
        a = np.array([x1 - x0, y1 - y0, 0.0]); a /= np.linalg.norm(a)
        c = np.array(Polygon(p.poly).centroid.coords[0] + (0.0,))
        d = c - np.array([x0, y0, 0.0]); n = d - a * d.dot(a)
        if np.cross(a, n)[2] > 0:            # додатний кут — дитина йде в −Z
            a = -a
        return np.array([x0, y0, 0.0]), a

    def transforms(self, u=None, angles=None):
        """u — «час» складання в кроках (None — повністю складено). angles — {панель: кут} замість кута за кроком
        (для кінематики, як-от розкриття склеєної трубки; зсув шару тоді — повний). Повертає {панель: матриця 4×4}."""
        T = {}

        def ease(x):
            x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)

        def tf(name):
            if name in T:
                return T[name]
            p = self.panels[name]
            if p.parent is None:
                T[name] = np.eye(4); return T[name]
            par = tf(p.parent)
            prog = 1.0 if u is None else ease(u - (p.step - 1))
            ang = p.angle * prog
            if angles and name in angles:
                ang, prog = angles[name], 1.0
            o, a = self._axis(p)
            R = trimesh.transformations.rotation_matrix(math.radians(ang), a, o)
            L = trimesh.transformations.translation_matrix([0, 0, p.lift * prog])
            T[name] = par @ R @ L
            return T[name]
        for n in self.panels:
            tf(n)
        return T

    def meshes(self, u=None, angles=None):
        """Панелі як тонкі пластини товщини T (±T/2 від середньої площини) у складеному стані."""
        out = {}
        T = self.transforms(u, angles)
        holes = [Polygon(h) for h in self.holes]
        for n, p in self.panels.items():
            pg = Polygon(p.poly).buffer(0)
            for h in holes:
                if pg.intersects(h):
                    pg = pg.difference(h)
            m = trimesh.creation.extrude_polygon(pg, self.T)
            m.apply_translation([0, 0, -self.T / 2])
            m.apply_transform(T[n])
            out[n] = m
        return out

    def point(self, name, xy, u=None, angles=None):
        """Положення точки заготовки (на панелі name) у 3D."""
        T = self.transforms(u, angles)[name]
        return (T @ np.array([xy[0], xy[1], 0.0, 1.0]))[:3]
