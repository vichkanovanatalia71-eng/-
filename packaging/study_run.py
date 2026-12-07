"""Навчальний прогін boxkit на двох еталонних самозбірних конструкціях під STICKBOX 01.

Що робить: будує розгортки FEFCO 0427 і «кришка-клапан + автодно» під вільний простір = габарит виробу + 4 мм на бік,
експортує креслення (SVG, PDF, DXF), згинає заготовку покроково, перевіряє складений стан (перетини панелей, язички в
прорізах, язик кришки за передньою стінкою, клейовий шов, посадка виробу за STL), рендерить послідовність складання
й готовий стан із виробом, складає аркуші й results.json.

Запуск: /opt/cadenv/bin/python packaging/study_run.py [--no-render]"""
import json
import os
import subprocess
import sys

import numpy as np
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from boxkit import styles, export, checks  # noqa: E402

OUT = os.path.join(HERE, "study")
BUILD = os.path.join(OUT, "_build")                      # GLB-кадри для рендера (не в git)
PRODUCT_STL = os.path.join(ROOT, "exports/stl/01_body_concrete.stl")
MARGIN = 4.0                                             # мм на бік — місце під вкладку (навчальне значення)
T = 1.5                                                  # навчальна товщина: мікрогофра E (типово 1.1–1.6 мм)

prod = trimesh.load(PRODUCT_STL)
PL, PW, PH = prod.extents                                # 120 × 90 × 95
CLEAR = (PL + 2 * MARGIN, PW + 2 * MARGIN, PH + 2 * MARGIN)

RY180 = trimesh.transformations.rotation_matrix(np.pi, [0, 1, 0])      # дно FEFCO вниз, передня стінка до −Y
RX90 = trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0])   # трубка: висота → +Z, передня стінка до −Y

STYLES = [
    dict(key="fefco0427", build=lambda: styles.fefco_0427(*CLEAR, T=T), W=RY180, last=8, open_u=7,
         steps=["заготовка", "1 передня й задня стінки", "2 вушка всередину", "3 ліва бічна стінка",
                "4 лівий валик, язички в дно", "5 права бічна стінка", "6 правий валик, язички в дно",
                "7 язик кришки", "8 кришка закрита"]),
    dict(key="autobottom", build=lambda: styles.tuck_top_auto_bottom(*CLEAR, T=T), W=RX90, W_flat=RY180, last=3, open_u=2,
         steps=["заготовка", "1 трубка + автодно (на фабриці склеєно; у клієнта — одним рухом)",
                "2 пилові клапани, язик кришки", "3 кришка закрита"]),
]


def world(S, u):
    """Світовий поворот кореня: для трубки — від заготовки, що лежить друком униз, до вертикальної трубки (крок 1)."""
    W0, W1 = S.get("W_flat", S["W"]), S["W"]
    if u is None or W0 is W1:
        return W1
    k = min(1.0, max(0.0, u)); k = k * k * (3 - 2 * k)
    tt = trimesh.transformations
    q = tt.quaternion_slerp(tt.quaternion_from_matrix(W0), tt.quaternion_from_matrix(W1), k)
    return tt.quaternion_matrix(q)


def placed(d, W, u=None, shift=None):
    M = d.meshes(u)
    out = {}
    for n, m in M.items():
        q = m.copy(); q.apply_transform(W)
        if shift is not None:
            q.apply_translation(shift)
        out[n] = q
    return out


def framed(d, S, u):
    """Кадр для рендера: власний світовий поворот, низ на z = 0, центр по XY; камера охоплює габарит."""
    M = placed(d, world(S, u), u)
    lo, hi = trimesh.util.concatenate(list(M.values())).bounds
    sh = np.array([-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]])
    for m in M.values():
        m.apply_translation(sh)
    return M, (hi - lo)


def camera(ext, fov=30.0, aspect=900 / 700, view=(-0.55, 0.62, 0.66)):
    """Камера (Y угору, як у рендері): ціль — центр габариту, відстань — щоб куля габариту влізла в кадр."""
    c = np.array([0.0, ext[2] / 2, 0.0])
    r = 0.5 * float(np.linalg.norm(ext))
    dist = r / np.sin(np.radians(fov / 2)) * (1.0 if aspect >= 1 else 1 / aspect) * 1.3
    v = np.array(view) / np.linalg.norm(view)
    return dict(pos=np.round(c + v * dist, 1).tolist(), target=np.round(c, 1).tolist(), fov=fov)


def node(n, kind):
    return ("bxl_" if kind in ("lock", "tuck") else "bxf_" if kind in ("flap", "ear", "glue") else "bx_") + n


def run(render=True):
    os.makedirs(BUILD, exist_ok=True)
    os.makedirs(os.path.join(OUT, "dielines"), exist_ok=True)
    res = dict(product=dict(stl=os.path.relpath(PRODUCT_STL, ROOT), extents_mm=[round(v, 2) for v in (PL, PW, PH)]),
               clear_space_mm=[round(v, 2) for v in CLEAR], margin_mm=MARGIN, T_mm=T, styles={})
    shots = []
    for S in STYLES:
        d = S["build"]()
        k = S["key"]
        # 2D
        base = os.path.join(OUT, "dielines", f"{k}")
        export.draw(d, base + ".svg", base + ".pdf")
        export.draw(d, base + ".png")
        export.dxf(d, base + ".dxf")
        bw, bh = d.size()
        blank = d.blank()
        cut_len = sum(np.linalg.norm(np.diff(np.array(s), axis=0), axis=1).sum() for s in d.cut_lines())
        crease_len = sum(np.linalg.norm(np.subtract(*c)) for c in d.creases())
        # 3D: світове положення — складений стан по центру, низ на z = 0
        fin = placed(d, S["W"])
        allm = trimesh.util.concatenate(list(fin.values()))
        lo, hi = allm.bounds
        shift = np.array([-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]])
        fin = {n: m.apply_translation(shift) for n, m in fin.items()}
        outer = trimesh.util.concatenate(list(fin.values())).extents
        coll = checks.collisions(d, fin)
        # виріб: центр габариту — у центр вільного простору
        c_loc, dims = d.notes["interior"]
        c_w = (S["W"] @ np.array([*c_loc, 1.0]))[:3] + shift
        P = prod.copy(); P.apply_translation(c_w - (prod.bounds[0] + prod.bounds[1]) / 2)
        fit = checks.clearance(P, fin)
        r = dict(name=d.name, blank_mm=[round(bw, 1), round(bh, 1)], blank_area_cm2=round(blank.area / 100, 1),
                 cut_m=round(cut_len / 1000, 3), crease_m=round(crease_len / 1000, 3), panels=len(d.panels),
                 steps=len(S["steps"]) - 1, outer_mm=[round(v, 1) for v in outer],
                 outer_expected_mm=[round(v, 1) for v in d.notes["outer"]],
                 collisions_final=coll, product_fit=fit,
                 notes={kk: (round(vv, 2) if isinstance(vv, float) else vv) for kk, vv in d.notes.items()
                        if kk not in ("checks", "interior")})
        ch = d.notes.get("checks", {})
        tw = lambda nm, xy: (S["W"] @ np.array([*d.point(nm, xy), 1.0]))[:3] + shift
        if "tabs" in ch:
            r["tabs_to_slots_mm"] = [round(float(np.linalg.norm(tw(nm, tip) - tw("base", slot))), 2)
                                     for nm, tip, slot in ch["tabs"]]
        if "tuck" in ch:
            nm, xy = ch["tuck"]
            p = tw(nm, xy)
            r["tuck_point_mm"] = np.round(p, 2).tolist()
            # зазор між зовнішньою гранню язика й внутрішньою гранню передньої стінки (0 — щільний контакт)
            r["tuck_gap_to_front_mm"] = round(float((p[1] - d.T / 2) - (fin["front"].bounds[0][1] + d.T)), 2)
        if "seam" in ch:
            a, pa, b, pb = ch["seam"]
            r["seam_flap_to_wall_mm"] = round(float(np.linalg.norm(tw(a, pa) - tw(b, pb))), 2)
        # перетини на проміжних кадрах (контроль, що складання не вимагає проходити панель крізь панель)
        mids = {}
        for u in np.arange(0.5, S["last"] + 0.01, 0.5):
            Mu = placed(d, S["W"], float(u), shift)
            cu = checks.collisions(d, Mu)
            if cu:
                mids[f"{u:.1f}"] = cu
        r["collisions_during_fold"] = mids
        res["styles"][k] = r
        # GLB-кадри
        frames = [0.0] + [float(i) for i in range(1, S["last"] + 1)]
        cams = {}
        for u in frames:
            Mu, ext = framed(d, S, u)
            cams[u] = camera(ext)
            export.glb({node(n, d.panels[n].kind): m for n, m in Mu.items()}, os.path.join(BUILD, f"{k}_u{u:.1f}.glb"))
        Mo = placed(d, S["W"], float(S["open_u"]), shift)
        sc = {node(n, d.panels[n].kind): m for n, m in Mo.items()}
        sc["body_product"] = P
        export.glb(sc, os.path.join(BUILD, f"{k}_open_product.glb"))
        H = max(outer)
        for u in frames:
            shots.append(dict(glb=f"{k}_u{u:.1f}.glb", out=f"{k}_u{u:.0f}.png", w=900, h=700, cam=cams[u],
                              bg="#efeae2", exposure=0.95, envIntensity=0.8, shadowOpacity=0.18))
        shots.append(dict(glb=f"{k}_open_product.glb", out=f"{k}_open_product.png", w=1400, h=1050,
                          cam=dict(pos=[-1.5 * H, 2.1 * H, 2.3 * H], target=[0, 45, 0], fov=30),
                          concrete="#c2ad92", bg="#efeae2", exposure=0.95, envIntensity=0.8, shadowOpacity=0.18))
    with open(os.path.join(BUILD, "shots.json"), "w") as f:
        json.dump(shots, f, indent=1)
    with open(os.path.join(OUT, "results.json"), "w") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    if render:
        env = dict(os.environ)
        subprocess.run(["node", os.path.join(ROOT, "cad/render/render.js"), os.path.join(BUILD, "shots.json"),
                        os.path.join(OUT, "renders")], check=True, env=env)
        sheets()
    return res


def sheets():
    from PIL import Image, ImageDraw, ImageFont
    font = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    F = ImageFont.truetype(font, 22); Fb = ImageFont.truetype(font.replace("Sans.ttf", "Sans-Bold.ttf"), 28)
    for S in STYLES:
        k = S["key"]
        ims = [Image.open(os.path.join(OUT, "renders", f"{k}_u{i}.png")).convert("RGB") for i in range(S["last"] + 1)]
        cols = 4
        rows = (len(ims) + cols - 1) // cols
        w, h = ims[0].size
        sheet = Image.new("RGB", (cols * w, rows * (h + 46) + 60), "#ffffff")
        dr = ImageDraw.Draw(sheet)
        dr.text((20, 14), f"{k}: послідовність складання (boxkit, навчальна модель)", font=Fb, fill="#222")
        for i, im in enumerate(ims):
            x, y = (i % cols) * w, 60 + (i // cols) * (h + 46)
            sheet.paste(im, (x, y + 46))
            t = S["steps"][i]
            while dr.textlength(t, font=F) > w - 20:
                t = t[:-2] + "…" if not t.endswith("…") else t[:-3] + "…"
            dr.text((x + 12, y + 10), t, font=F, fill="#333")
        sheet.save(os.path.join(OUT, f"{k}_sequence.png"))


if __name__ == "__main__":
    r = run(render="--no-render" not in sys.argv)
    print(json.dumps(r, ensure_ascii=False, indent=1)[:6000])
