"""Трикутна призма під STICKBOX: схили лягають на верхні ребра виробу й фіксують його.

* fit(...) — вписує трикутник за STL виробу: дно під усією основою, кожен схил — дотична до опуклої оболонки
  перерізу (торкається заокруглення R6 верхнього ребра). Дає внутрішній, серединний і зовнішній трикутники,
  довжину призми, лінії контакту.
* tuck_depth(...) — допустима глибина язика, що лежить під схилом: язик не заходить на лінію затиску (там схил
  торкається ребра виробу), тому його форму задає геометрія виробу.
* tri_tube(...) — конструкція А: трубка з боковим клейовим швом (склеєна, лежить пласко; щоб скластися пласко,
  має біг посередині дна), торці — трикутник на передньому схилі з язиком у задній схил і пилові клапани дна.
* tri_wrap(...) — конструкція Б: одна заготовка без клею складається навколо виробу: дно, два торцеві трикутники
  з язиками під обидва схили, два схили; задній схил язиком заходить під передній на гребені.
* popup_angles(...) — кінематика розкриття склеєної трубки А (шарнірний чотириланковик у перерізі).

Переріз (u, v): u — поперек призми від переднього нижнього ребра (C1) до заднього (C3), v — угору від середньої
площини дна. Орієнтація 'x' (Ф2): вісь призми — X виробу, схили на передньому й задньому верхніх ребрах;
'y' (Ф1): вісь призми — Y виробу, схили на лівому й правому верхніх ребрах."""
import numpy as np
import trimesh
from scipy.spatial import ConvexHull

from .core import Dieline


def _unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def _line_x(n, d, z):
    """Точка лінії n·p = d на висоті z (p = (u, z))."""
    return np.array([(d - n[1] * z) / n[0], z])


def fit(mesh, axis, alpha, T, gap=0.0, end_gap=1.0, base_gap=0.0):
    """Трикутник, схили якого торкаються виробу. gap — зазор внутрішня грань схилу ↔ виріб (0 — дотик, < 0 —
    натяг), end_gap — від торця виробу до внутрішньої грані торцевої стінки, base_gap — під виробом (вкладиш)."""
    a = np.radians(alpha)
    j, k = (1, 0) if axis == "x" else (0, 1)        # поперечна координата перерізу; вісь призми
    V = mesh.vertices
    P = V[:, [j, 2]]
    H = P[ConvexHull(P).vertices]
    nF = np.array([-np.sin(a), np.cos(a)])          # зовнішні нормалі переднього (до −u) і заднього схилів
    nB = np.array([np.sin(a), np.cos(a)])
    dF = float((H @ nF).max()) + gap
    dB = float((H @ nB).max()) + gap
    zin = float(H[:, 1].min()) - base_gap

    def tri(off):
        zb = zin - off
        F = _line_x(nF, dF + off, zb); B = _line_x(nB, dB + off, zb)
        A = np.linalg.solve(np.array([nF, nB]), np.array([dF + off, dB + off]))
        return F, A, B

    inner, mid, outer = tri(0.0), tri(T / 2), tri(T)
    Fm, Am, Bm_ = mid
    contact = {}
    for side, n, d in (("F", nF, dF - gap), ("B", nB, dB - gap)):
        s = d - V[:, [j, 2]] @ n
        q = V[s < 0.25]
        contact[side] = dict(n=int(len(q)), axial=[round(float(q[:, k].min()), 1), round(float(q[:, k].max()), 1)],
                             z=[round(float(q[:, 2].min()), 2), round(float(q[:, 2].max()), 2)],
                             length_mm=round(float(np.ptp(q[:, k])), 1))
    ck = float((V[:, k].min() + V[:, k].max()) / 2)
    Lp = float(np.ptp(V[:, k]))
    return dict(axis=axis, alpha=alpha, T=T, gap=gap, end_gap=end_gap, j=j, k=k, nF=nF, nB=nB, dF=dF, dB=dB,
                zin=zin, inner=inner, mid=mid, outer=outer, Fm=Fm, Am=Am, Bm_pt=Bm_,
                Bm=float(Bm_[0] - Fm[0]), hm=float(Am[1] - Fm[1]), Sm=float(np.linalg.norm(Am - Fm)),
                Sb=float(np.linalg.norm(Am - Bm_)), ck=ck, Lp=Lp, L_in=Lp + 2 * end_gap, contact=contact)


def to_product(f, axial, u, v):
    """Точка перерізу (u, v) на осьовій координаті axial (0 — середина виробу) → координати виробу."""
    p = np.zeros(3)
    p[f["k"]] = axial + f["ck"]
    p[f["j"]] = f["Fm"][0] + u
    p[2] = f["Fm"][1] + v
    return p


def section_uv(f, pts):
    """Точки виробу → (axial, u, v) у системі перерізу."""
    pts = np.asarray(pts)
    return pts[:, f["k"]] - f["ck"], pts[:, f["j"]] - f["Fm"][0], pts[:, 2] - f["Fm"][1]


def _tri_pts(f):
    return np.zeros(2), np.array([f["Bm"], 0.0]), np.array([f["Am"][0] - f["Fm"][0], f["hm"]])


_SAMPLES = {}


def _samples(mesh, seed=3):
    key = id(mesh)
    if key not in _SAMPLES:
        _SAMPLES[key] = np.vstack([mesh.vertices, trimesh.sample.sample_surface_even(mesh, 60000, seed=seed)[0]])
    return _SAMPLES[key]


def tuck_depth(f, mesh, side, inset, x_wall, thick, n_bins=90, margin=1.5, f_max=40.0):
    """Допустима глибина язика під схилом side ('F'/'B') як функція координати s уздовж схилу (від нижнього ребра,
    по середній площині). Язик — шар товщини thick із серединою на inset усередину від середньої площини схилу;
    x_wall — осьова координата шарніра язика (площина торцевої стінки). Повертає (s, depth)."""
    ax, u, v = section_uv(f, _samples(mesh))
    C1, C3, A = _tri_pts(f)
    o = C1 if side == "F" else C3
    e = _unit(A - o)
    nin = np.array([-e[1], e[0]])
    if (np.array([f["Bm"] / 2, f["hm"] / 3]) - o) @ nin < 0:
        nin = -nin                                   # нормаль усередину трикутника
    rel = np.c_[u, v] - o
    s, t = rel @ e, rel @ nin
    inb = (t > inset - thick / 2 - margin) & (t < inset + thick / 2 + margin)
    L = np.linalg.norm(A - o)
    edges = np.linspace(0, L, n_bins + 1)
    depth = np.full(n_bins, f_max)
    reach, sb = np.abs(ax[inb]), s[inb]
    for i in range(n_bins):
        m = (sb >= edges[i] - margin) & (sb < edges[i + 1] + margin)
        if m.any():
            depth[i] = float(np.clip(abs(x_wall) - reach[m].max() - margin, 0.0, f_max))
    return (edges[:-1] + edges[1:]) / 2, depth


def _profile_lobes(h0, h1, s, depth, out, min_depth=5.0, end_gap=2.0):
    """Язик(и) уздовж шарніра h0→h1 (координати заготовки): глибина depth(s) у напрямку out, s — від h0.
    Профіль згладжено (зміна глибини не крутіша за 45°); ділянки, де глибина < min_depth, розділяють язик на
    окремі пелюстки. Повертає список многокутників."""
    h0, h1 = np.asarray(h0, float), np.asarray(h1, float)
    e, Lh = _unit(h1 - h0), float(np.linalg.norm(h1 - h0))
    keep = (s > end_gap) & (s < Lh - end_gap)
    ss = np.r_[end_gap, s[keep], Lh - end_gap]
    dd = np.r_[0.0, depth[keep], 0.0]
    for _ in range(3):
        for i in range(1, len(dd)):
            dd[i] = min(dd[i], dd[i - 1] + (ss[i] - ss[i - 1]))
        for i in range(len(dd) - 2, -1, -1):
            dd[i] = min(dd[i], dd[i + 1] + (ss[i + 1] - ss[i]))
    ok = dd >= min_depth
    lobes, i = [], 0
    while i < len(dd):
        if not ok[i]:
            i += 1; continue
        j = i
        while j + 1 < len(dd) and ok[j + 1]:
            j += 1
        a, b = max(i - 1, 0), min(j + 1, len(dd) - 1)       # опорні точки на шарнірі (глибина → 0 по скосу)
        sa, sb = ss[a], ss[b]
        pts = [h0 + e * sa] + [h0 + e * ss[q] + out * dd[q] for q in range(i, j + 1)] + [h0 + e * sb]
        P = [pts[0]]
        for q in range(1, len(pts) - 1):                    # прибрати колінеарні
            u1, u2 = pts[q] - P[-1], pts[q + 1] - pts[q]
            if abs(u1[0] * u2[1] - u1[1] * u2[0]) > 1e-6:
                P.append(pts[q])
        P.append(pts[-1])
        if np.linalg.norm(P[-1] - P[0]) > 3.0:
            lobes.append([tuple(map(float, q)) for q in P])
        i = j + 1
    return lobes


def _offset_line(p, q, dist, toward):
    """Лінія pq, зсунута на dist у бік точки toward. Повертає (точка, напрям)."""
    p, q, toward = (np.asarray(x, float) for x in (p, q, toward))
    e = _unit(q - p)
    n = np.array([-e[1], e[0]])
    if (toward - p) @ n < 0:
        n = -n
    return p + n * dist, e


def _intersect(l1, l2):
    (p1, e1), (p2, e2) = l1, l2
    t = np.linalg.solve(np.array([e1, -e2]).T, p2 - p1)
    return p1 + e1 * t[0]


def _add_tucks(d, f, mesh, name, parent, h0, h1, poly, side, inset, x_wall, step, to_blank, end):
    """Язик(и) на кромці h0→h1 торцевої панелі parent (переріз → заготовка через to_blank)."""
    C1, C3, A = _tri_pts(f)
    o = C1 if side == "F" else C3
    es = _unit(A - o)
    s_p, dep = tuck_depth(f, mesh, side, inset, x_wall, d.T)
    s0 = float((h0 - o) @ es)                              # координата шарніра від нижнього ребра схилу
    h0b, h1b = np.array(to_blank(h0, end)), np.array(to_blank(h1, end))
    ee = _unit(h1b - h0b)
    out = np.array([-ee[1], ee[0]])
    cen = np.mean([np.array(p) for p in poly], axis=0)
    if (cen - h0b) @ out > 0:
        out = -out
    lobes = _profile_lobes(h0b, h1b, s_p - s0, dep, out)
    for i, lb in enumerate(lobes):
        a, b = np.array(lb[0]), np.array(lb[-1])
        d.add(f"{name}{i}", lb, parent, (tuple(a), tuple(b)), 90, step, "tuck")
    return lobes


# ---------------------------------------------------------------- конструкція А: склеєна трубка
def tri_tube(f, mesh, gw=14.0, dust_h=30.0):
    """Трубка «дно (2 половини) + передній схил + задній схил + клейовий клапан»; торці — трикутник на передньому
    схилі з язиком у задній схил і пилові клапани дна. Склеєна трубка лежить пласко: біги на гребені й посередині дна."""
    T, Bm, Sm, Sb, hm = f["T"], f["Bm"], f["Sm"], f["Sb"], f["hm"]
    Le = f["L_in"] + 3 * T                 # між серединними площинами торців: виріб + 2·end_gap + пилові клапани
    d = Dieline("Трикутна трубка, склеєна (конструкція А)", T)
    C1, C3, A = _tri_pts(f)
    xb0, xb1 = T, Le - T                   # дно й задній схил коротші на T з кожного торця: торець лягає зверху
    d.add("base_R", [(xb0, Bm / 2), (xb1, Bm / 2), (xb1, Bm), (xb0, Bm)])
    d.add("base_L", [(xb0, 0), (xb1, 0), (xb1, Bm / 2), (xb0, Bm / 2)], "base_R", ((xb1, Bm / 2), (xb0, Bm / 2)), 0.0, 1)
    d.add("slope_F", [(0, Bm), (Le, Bm), (Le, Bm + Sm), (0, Bm + Sm)], "base_R", ((xb0, Bm), (xb1, Bm)),
          180 - f["alpha"], 1)
    d.add("slope_B", [(xb0, Bm + Sm), (xb1, Bm + Sm), (xb1, Bm + Sm + Sb), (xb0, Bm + Sm + Sb)], "slope_F",
          ((xb0, Bm + Sm), (xb1, Bm + Sm)), 2 * f["alpha"], 1)
    g0, g1 = xb0 + 3.0, xb1 - 3.0
    seam = [(g0, 0), (g1, 0), (g1 - 4, -gw), (g0 + 4, -gw)]
    d.add("glue", seam, "base_L", ((g1, 0), (g0, 0)), 180 - f["alpha"], 1, "glue", lift=-T)
    d.glue.append(seam)
    # кут клейового шва: стінки змикаються без бігу; пилові клапани по обидва боки бігу посередині дна згинаються
    # разом із дном, коли трубку сплющують (кутик T/2 × T/2 біля бігу і шари одне на одному — артефакт моделі
    # серединної площини на згині 180°, як для сусідніх панелей)
    d.notes["contacts"] = [("base_L", "slope_B"), ("dust_L_R", "dust_L_L"), ("dust_R_R", "dust_R_L")]
    # торець E: шарнір — торцеве ребро переднього схилу (C1 → гребінь)
    eh = _unit(A - C1)
    en = np.array([eh[1], -eh[0]])
    if (C3 - C1) @ en < 0:
        en = -en
    bot = (np.array([0.0, -T / 2]), np.array([1.0, 0.0]))     # низ E урівень із низом дна
    back = _offset_line(C3, A, T, C1)                          # шарнір язика: задній схил −T
    hin = (C1, eh)
    p0, p1, pa = _intersect(hin, bot), _intersect(bot, back), _intersect(back, hin)
    pE = [p0, p1, pa + _unit(p1 - pa) * 2.0, pa + _unit(p0 - pa) * 2.0]     # гребінь E підрізано на 2 мм
    eB = _unit(A - C3)
    th0 = _intersect(back, (C3 + eB * (gw + 3.0), np.array([eB[1], -eB[0]])))  # язик — вище клейового клапана
    th1 = pa + _unit(p1 - pa) * 6.0

    def to_blank(P, end):
        t, n = (P - C1) @ eh, (P - C1) @ en
        return (-n, Bm + t) if end == "L" else (Le + n, Bm + t)

    for end, st in (("L", 3), ("R", 6)):
        poly = [to_blank(P, end) for P in pE]
        h = ((0, Bm), (0, Bm + Sm)) if end == "L" else ((Le, Bm), (Le, Bm + Sm))
        d.add(f"end_{end}", poly, "slope_F", h, 90, st, "panel")
        _add_tucks(d, f, mesh, f"end_{end}_tuck", f"end_{end}", th0, th1, poly, "B", T, Le / 2, st - 1, to_blank, end)
        # пилові клапани дна (по половині на кожну половину дна), стають усередину E
        x0, sg = (xb0, -1) if end == "L" else (xb1, 1)
        lineF = _offset_line(C1, A, T / 2 + 0.4, C3)              # не доходять до внутрішньої грані схилу
        lineB = _offset_line(C3, A, 1.5 * T + 0.4, C1)            # і до язика E під заднім схилом
        top, lo = (np.array([0.0, dust_h]), np.array([1.0, 0.0])), (np.array([0.0, 0.0]), np.array([1.0, 0.0]))
        qF0, qF1, qB0, qB1 = _intersect(lo, lineF), _intersect(top, lineF), _intersect(lo, lineB), _intersect(top, lineB)
        um = Bm / 2
        halves = {"base_R": [qF0, np.array([um - 0.5, 0.0]), np.array([um - 0.5, dust_h]), qF1],
                  "base_L": [np.array([um + 0.5, 0.0]), qB0, qB1, np.array([um + 0.5, dust_h])]}
        for par, Q in halves.items():
            poly = [(x0 + sg * q[1], Bm - q[0]) for q in Q]
            yy = [p[1] for p in poly]
            d.add(f"dust_{end}_{par[-1]}", poly, par, ((x0, min(yy)), (x0, max(yy))), 90, st - 1, "flap")
    d.notes.update(Le=Le, Bm=Bm, Sm=Sm, Sb=Sb, hm=hm, style="A",
                   anchors=[("slope_F", (0.0, Bm), (-Le / 2, 0.0, 0.0)), ("slope_F", (Le, Bm), (Le / 2, 0.0, 0.0)),
                            ("slope_F", (0.0, Bm + Sm), (-Le / 2, *A)), ("base_L", (xb0, 0.0), (-Le / 2 + T, *C3))])
    return d


def popup_angles(d, psi):
    """Кути панелей трубки А при куті psi (град) на бігу посередині дна: 180 — пласка, 0 — розкрита. Чотириланковик
    base_R—slope_F—slope_B—base_L у перерізі розв'язано точно; клейовий клапан лежить на задньому схилі.
    Кут згину додатний, коли дитина повертається від друкованого боку батька (як у Dieline)."""
    b2, S1, S2 = d.notes["Bm"] / 2, d.notes["Sm"], d.notes["Sb"]
    p = np.radians(psi)
    M, C1 = np.zeros(2), np.array([b2, 0.0])
    C3 = M + b2 * np.array([-np.cos(p), -np.sin(p)])        # (y, z) у площині перерізу заготовки; трубка — у −z
    c = C3 - C1
    L = float(np.linalg.norm(c))
    if L < 1e-6:
        A = C1 + np.array([S1, 0.0])
    else:
        x = (S1 ** 2 - S2 ** 2 + L ** 2) / (2 * L)
        hgt = np.sqrt(max(S1 ** 2 - x ** 2, 0.0))
        ec = c / L
        cand = [C1 + ec * x + np.array([ec[1], -ec[0]]) * hgt, C1 + ec * x - np.array([ec[1], -ec[0]]) * hgt]
        # гілка, неперервна з розкритим станом: вершина з того боку від C1C3, де лежить −z для розкритої трубки
        A = max(cand, key=lambda q: c[0] * (q - C1)[1] - c[1] * (q - C1)[0])
    cross = lambda a_, b_: a_[0] * b_[1] - a_[1] * b_[0]
    rot_ccw = lambda v: np.array([-v[1], v[0]])
    rot_cw = lambda v: np.array([v[1], -v[0]])

    def fold(d0, d1, n):                                    # d0 — напрям до згину, d1 — після, n — друкована нормаль батька
        th = np.degrees(np.arctan2(cross(d0, d1), d0 @ d1))
        return th * np.sign(cross(d0, -n))
    dR, nR = np.array([1.0, 0.0]), np.array([0.0, 1.0])
    dL = _unit(C3 - M); dF = _unit(A - C1); dB = _unit(C3 - A); dG = _unit(A - C3)
    nL = rot_cw(dL); nF = rot_ccw(dF)
    return {"base_L": fold(-dR, dL, nR), "slope_F": fold(dR, dF, nR), "slope_B": fold(dF, dB, nF),
            "glue": fold(dL, dG, nL)}


# ---------------------------------------------------------------- конструкція Б: заготовка навколо виробу
def tri_wrap(f, mesh, ridge_tuck=26.0, ridge_margin=24.0):
    """Без клею: дно; торцеві трикутники на дні з язиками під обидва схили; передній схил до гребеня; задній схил
    коротший, його язик заходить під передній на гребені. Складається навколо виробу, що стоїть на дні."""
    T, Bm, Sm, hm = f["T"], f["Bm"], f["Sm"], f["hm"]
    Lb = f["L_in"] + T                     # між серединними площинами торцевих трикутників
    d = Dieline("Трикутна обгортка без клею (конструкція Б)", T)
    C1, C3, A = _tri_pts(f)
    d.add("base", [(0, 0), (Lb, 0), (Lb, Bm), (0, Bm)])
    d.add("slope_F", [(-T / 2, Bm), (Lb + T / 2, Bm), (Lb + T / 2, Bm + Sm), (-T / 2, Bm + Sm)], "base",
          ((0, Bm), (Lb, Bm)), 180 - f["alpha"], 4)          # крок 4: закриває все (язики торців і гребеня під ним)
    lF_in = _offset_line(C1, A, T, C3)                     # середня площина язиків під переднім схилом
    lB_in = _offset_line(C3, A, T, C1)
    eF, eB = _unit(A - C1), _unit(A - C3)
    H2 = _intersect(lF_in, (C3, eB))                       # задній схил закінчується на лінії язика гребеня
    Sb2 = float(np.linalg.norm(H2 - C3))
    d.add("slope_B", [(-T / 2, 0), (Lb + T / 2, 0), (Lb + T / 2, -Sb2), (-T / 2, -Sb2)], "base",
          ((Lb, 0), (0, 0)), 180 - f["alpha"], 3)            # крок 3: разом із язиком гребеня
    base_l = (np.zeros(2), np.array([1.0, 0.0]))
    q0, q1, qa = _intersect(base_l, lF_in), _intersect(base_l, lB_in), _intersect(lF_in, lB_in)
    tri = [q0, q1, qa + _unit(q1 - qa) * 3.0, qa + _unit(q0 - qa) * 3.0]

    def to_blank(P, end):
        return (-P[1], Bm - P[0]) if end == "L" else (Lb + P[1], Bm - P[0])

    for end in ("L", "R"):
        poly = [to_blank(P, end) for P in tri]
        h = ((0, Bm), (0, 0)) if end == "L" else ((Lb, 0), (Lb, Bm))
        d.add(f"end_{end}", poly, "base", h, 90, 1, "panel")        # крок 1: торці вгору, крок 2: їхні язики всередину
        _add_tucks(d, f, mesh, f"end_{end}_tuckF", f"end_{end}", q0 + eF * 3.0, tri[3] - eF * 2.0, poly, "F", T,
                   Lb / 2, 2, to_blank, end)
        _add_tucks(d, f, mesh, f"end_{end}_tuckB", f"end_{end}", q1 + eB * 3.0, tri[2] - eB * 2.0, poly, "B", T,
                   Lb / 2, 2, to_blank, end)
    gam = 2 * f["alpha"]                                   # язик гребеня: від заднього схилу під передній
    x0, x1 = ridge_margin, Lb - ridge_margin               # не доходить до язиків торцевих трикутників
    d.add("ridge_tuck", [(x1, -Sb2), (x0, -Sb2), (x0 + 4, -Sb2 - ridge_tuck), (x1 - 4, -Sb2 - ridge_tuck)], "slope_B",
          ((x1, -Sb2), (x0, -Sb2)), gam, 3, "tuck")
    d.notes.update(Lb=Lb, Bm=Bm, Sm=Sm, Sb2=Sb2, hm=hm, style="B",
                   anchors=[("base", (0.0, Bm), (-Lb / 2, 0.0, 0.0)), ("base", (Lb, Bm), (Lb / 2, 0.0, 0.0)),
                            ("base", (0.0, 0.0), (-Lb / 2, *C3)), ("slope_F", (0.0, Bm + Sm), (-Lb / 2, *A))])
    return d


def kabsch(P, Q):
    """Жорстке перетворення (4×4), що переводить точки P у Q (найменші квадрати); повертає також похибку."""
    P, Q = np.asarray(P, float), np.asarray(Q, float)
    cp, cq = P.mean(0), Q.mean(0)
    U, S, Vt = np.linalg.svd((P - cp).T @ (Q - cq))
    D = np.eye(3); D[2, 2] = np.sign(np.linalg.det(Vt.T @ U.T))
    R = Vt.T @ D @ U.T
    M = np.eye(4); M[:3, :3] = R; M[:3, 3] = cq - R @ cp
    return M, float(np.sqrt((((P @ R.T + M[:3, 3]) - Q) ** 2).sum(1)).max())


def placement(d, f, u=None, angles=None):
    """Світова матриця коробки в системі виробу: опорні точки заготовки → їхні розрахункові місця (Kabsch).
    Складена заготовка — тверде тіло без дзеркала: система «вісь призми, поперек, угору» для Ф2 (X, Y, Z) права, для
    Ф1 (Y, X, Z) — ліва, тому для Ф1 вісь призми розвернуто (торець L іде до +k замість −k). Знак записано в
    d.notes["axial_sign"]: +1 — торець L на −k, −1 — на +k."""
    P = [d.point(n, xy, u, angles) for n, xy, _ in d.notes["anchors"]]
    best = None
    for sg in (1.0, -1.0):
        Q = [to_product(f, sg * a, uu, vv) for _, _, (a, uu, vv) in d.notes["anchors"]]
        M, err = kabsch(P, Q)
        if best is None or err < best[1]:
            best = (M, err, sg)
    d.notes["axial_sign"] = best[2]
    return best[0], best[1]
