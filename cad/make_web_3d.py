"""Веб-3D для сайту: STICKBOX 01 як GLB (glTF 2.0) з іменованими деталями і анімацією «story» для скролу.

Деталі — окремі вузли з власними опорними точками (метри, Y угору, фронт дивиться в +Z). Анімація «story» (22 с) —
обертання, стік в отвір, наповнення резервуара, девайс у тримачі, NFC-мітка, схована кришка (висипання стіків),
розбирання і збирання; камера «story_camera» анімована в тому самому кліпі. Ефекти, яких немає в glTF (рентген корпусу,
світіння NFC), описано в story.json — їх вмикає сторінка.

    cd cad && /opt/cadenv/bin/python make_web_3d.py
Результат: web3d/stickbox_web.glb, web3d/story.json, web3d/stickbox_web.glb.b64.txt (для артефакту)."""
import base64
import json
import math
import os
import struct
import sys

import numpy as np
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
from stickbox import parts as P, params as p  # noqa: E402
from stickbox.params import v  # noqa: E402
from make_print_file import REV  # noqa: E402

OUT = os.path.join(ROOT, "web3d")
MM = 0.001
C = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)     # виріб (Z угору, фронт −Y) → glTF (Y угору, фронт +Z)


def yup(pts_mm):
    return (np.asarray(pts_mm, float) @ C.T) * MM


def srgb(h, a=1.0):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return [round(x, 5) for x in lin] + [a]


MATERIALS = {   # PBR metal/roughness; кольори — з рендерів і брендбука 1.1
    "concrete_sand": dict(c="#d7c8b4", m=0.0, r=0.86),
    "concrete_sand_lid": dict(c="#d7c8b4", m=0.0, r=0.86),     # окремо від корпусу: «рентген» корпусу не робить кришку прозорою
    "paint_graphite": dict(c="#4B4D4B", m=0.0, r=0.9),
    "paint_tiffany": dict(c="#24B6C2", m=0.0, r=0.9),
    "silicone_cord": dict(c="#1f9a83", m=0.0, r=0.55),
    "felt": dict(c="#3b3a38", m=0.0, r=1.0),
    "nfc_sticker": dict(c="#eceae4", m=0.0, r=0.45),
    "device_metal": dict(c="#9a7050", m=0.85, r=0.32),
    "device_led": dict(c="#e8eef0", m=0.0, r=0.35, e="#cfe6ff", ei=0.35),
    "device_button": dict(c="#2b2d30", m=0.0, r=0.5),
    "stick": dict(c="#f1eee6", m=0.0, r=0.65),
}


def tess(shape, tol, ang):
    vs, tris = shape.tessellate(tol, ang)
    m = trimesh.Trimesh(np.array([(q.x, q.y, q.z) for q in vs]), np.array(tris), process=True)
    m.fix_normals()
    return m


def stick_mesh(seg=20):
    """Стік Ø STICK_D × STICK_L уздовж локальної осі Z, центр у 0 (мм)."""
    r, L = v(p.STICK_D) / 2, v(p.STICK_L)
    return trimesh.creation.cylinder(radius=r, height=L, sections=seg)


# ---------------------------------------------------------------- деталі
def build_parts():
    led, btn = P.device_controls()
    parts = {
        "body": (P.body(), 0.06, 0.2, "concrete_sand"),
        "logo_graphite": (P.logo_fill("GREY"), 0.04, 0.15, "paint_graphite"),
        "logo_tiffany": (P.logo_fill("TEAL"), 0.04, 0.15, "paint_tiffany"),
        "lid": (P.lid(), 0.08, 0.2, "concrete_sand_lid"),
        "seal_cord": (P.oring(), 0.1, 0.3, "silicone_cord"),
        "felt_pad": (P.felt_pad(), 0.1, 0.3, "felt"),
        "nfc_tag": (P.nfc_tag(), 0.1, 0.3, "nfc_sticker"),
        "device": (P.device(), 0.08, 0.25, "device_metal"),
        "device_led": (led, 0.05, 0.2, "device_led"),
        "device_button": (btn, 0.05, 0.2, "device_button"),
    }
    out = {}
    for name, (sh, tol, ang, mat) in parts.items():
        m = tess(sh, tol, ang)
        out[name] = dict(mesh_mm=m, mat=mat)
        print(f"{name}: {len(m.faces)} tris")
    return out


# ---------------------------------------------------------------- glTF writer
class GLB:
    def __init__(self):
        self.bin = bytearray()
        self.j = dict(asset=dict(version="2.0", generator=f"STICKBOX make_web_3d.py ({REV})"), scene=0, scenes=[dict(nodes=[])],
                      nodes=[], meshes=[], materials=[], accessors=[], bufferViews=[], buffers=[], animations=[], cameras=[])
        self.mat_index = {}

    def _view(self, data, target=None):
        while len(self.bin) % 4:
            self.bin += b"\0"
        off = len(self.bin)
        self.bin += data
        bv = dict(buffer=0, byteOffset=off, byteLength=len(data))
        if target:
            bv["target"] = target
        self.j["bufferViews"].append(bv)
        return len(self.j["bufferViews"]) - 1

    def accessor(self, arr, ctype, atype, target=None, minmax=False):
        arr = np.ascontiguousarray(arr)
        bv = self._view(arr.tobytes(), target)
        acc = dict(bufferView=bv, componentType=ctype, count=int(arr.shape[0]), type=atype)
        if minmax:
            a2 = arr.reshape(arr.shape[0], -1)
            acc["min"] = [float(x) for x in a2.min(0)]
            acc["max"] = [float(x) for x in a2.max(0)]
        self.j["accessors"].append(acc)
        return len(self.j["accessors"]) - 1

    def material(self, name):
        if name not in self.mat_index:
            d = MATERIALS[name]
            m = dict(name=name, pbrMetallicRoughness=dict(baseColorFactor=srgb(d["c"]), metallicFactor=d["m"], roughnessFactor=d["r"]))
            if "e" in d:
                m["emissiveFactor"] = [x * d["ei"] for x in srgb(d["e"])[:3]]
            self.j["materials"].append(m)
            self.mat_index[name] = len(self.j["materials"]) - 1
        return self.mat_index[name]

    def mesh(self, name, verts_m, normals, faces, mat):
        pos = self.accessor(verts_m.astype(np.float32), 5126, "VEC3", 34962, minmax=True)
        nor = self.accessor(normals.astype(np.float32), 5126, "VEC3", 34962)
        idx_t = (np.uint16, 5123) if len(verts_m) < 65536 else (np.uint32, 5125)
        ind = self.accessor(faces.astype(idx_t[0]).ravel(), idx_t[1], "SCALAR", 34963)
        self.j["meshes"].append(dict(name=name, primitives=[dict(attributes=dict(POSITION=pos, NORMAL=nor), indices=ind,
                                                                  material=self.material(mat), mode=4)]))
        return len(self.j["meshes"]) - 1

    def node(self, name, **kw):
        n = dict(name=name)
        n.update({k: (val.tolist() if isinstance(val, np.ndarray) else val) for k, val in kw.items() if val is not None})
        self.j["nodes"].append(n)
        return len(self.j["nodes"]) - 1

    def write(self, path):
        self.j["buffers"] = [dict(byteLength=len(self.bin))]
        for k in ("animations", "cameras"):
            if not self.j[k]:
                del self.j[k]
        js = json.dumps(self.j, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        js += b" " * ((4 - len(js) % 4) % 4)
        bn = bytes(self.bin) + b"\0" * ((4 - len(self.bin) % 4) % 4)
        total = 12 + 8 + len(js) + 8 + len(bn)
        with open(path, "wb") as f:
            f.write(struct.pack("<4sII", b"glTF", 2, total))
            f.write(struct.pack("<I4s", len(js), b"JSON")); f.write(js)
            f.write(struct.pack("<I4s", len(bn), b"BIN\0")); f.write(bn)
        return total


def shade(m_mm):
    """Y угору, метри; вершини розділено на гострих кромках (> 30°), щоб криві були гладкими, а кромки — чіткими."""
    q = m_mm.copy()
    q.vertices = yup(q.vertices)
    q.fix_normals()
    s = trimesh.graph.smooth_shade(q, angle=math.radians(30), facet_minarea=None)
    return np.asarray(s.vertices), np.asarray(s.vertex_normals), np.asarray(s.faces)


# ---------------------------------------------------------------- кватерніони
def q_axis(axis, deg):
    a = math.radians(deg) / 2
    x, y, z = np.asarray(axis, float) / np.linalg.norm(axis)
    return np.array([x * math.sin(a), y * math.sin(a), z * math.sin(a), math.cos(a)])


def q_mul(a, b):
    ax, ay, az, aw = a; bx, by, bz, bw = b
    return np.array([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz])


def q_from_mat(R):
    return np.array(trimesh.transformations.quaternion_from_matrix(np.r_[np.c_[R, [0, 0, 0]], [[0, 0, 0, 1]]]))[[1, 2, 3, 0]]


def q_yaw_pitch(yaw, pitch):
    return q_mul(q_axis([1, 0, 0], pitch), q_axis([0, 1, 0], yaw))   # спершу поворот навколо вертикалі, потім нахил до камери


def q_look(eye, target):
    f = np.asarray(target, float) - eye; f /= np.linalg.norm(f)
    r = np.cross(f, [0, 1, 0]); r /= np.linalg.norm(r)
    u = np.cross(r, f)
    R = np.c_[r, u, -f]                     # камера дивиться вздовж −Z
    return q_from_mat(R)


# ---------------------------------------------------------------- сюжет (секунди; скрол 0…1 → 0…DUR)
DUR = 22.0
CHAPTERS = [
    dict(id="hero", t=[0.0, 2.0], title="STICKBOX 01 Monolith",
         text="Контейнер для використаних стіків TEREA і HEETS з тримачем для IQOS ILUMA ONE. Монолітний виріб із декоративного бетону.",
         facts=["120 × 90 × 95 мм", "декоративний бетон", "≈0.77 кг"]),
    dict(id="drop", t=[2.0, 5.0], title="Стік — в отвір",
         text="Використаний стік опускається в отвір Ø8 мм на верхній грані й падає в резервуар.",
         facts=["отвір Ø8 мм", "стік Ø7.2 × 45 мм"]),
    dict(id="reservoir", t=[5.0, 8.0], title="Г-подібний резервуар",
         text="Усередині — резервуар ≈512 мл. За комп'ютерною симуляцією вміщує близько 74–80 стіків.",
         facts=["≈512 мл", "≈74–80 стіків"]),
    dict(id="device", t=[8.0, 10.5], title="Тримач для девайса",
         text="Девайс стоїть у кишені праворуч на повстяній підкладці. Світлова смужка й кнопка — над корпусом, проріз-вітрина на фронті.",
         facts=["кишеня 75.5 мм", "проріз 8 мм"]),
    dict(id="nfc", t=[10.5, 12.5], title="NFC-мітка",
         text="Під знаком NFC на верхній грані — мітка. У неї можна записати посилання: магазин, інструкцію або сторінку бренду.",
         facts=["мітка Ø25 мм", "6 мм бетону над нею"]),
    dict(id="lid", t=[12.5, 16.5], title="Схована кришка",
         text="Кришка схована в дні, язичок — у виїмці на задній грані. Потягніть — кришка виходить, і стіки висипаються. Шнур Ø4 тримає її щільно.",
         facts=["шнур Ø4 мм", "виїмка 15 × 5 мм"]),
    dict(id="explode", t=[16.5, 19.5], title="З чого складається",
         text="Корпус і кришка з декоративного бетону, ущільнювальний шнур, повстяна підкладка, NFC-мітка. Логотип пофарбовано в кольори бренду.",
         facts=["корпус", "кришка", "шнур", "повсть", "NFC-мітка"]),
    dict(id="assemble", t=[19.5, 22.0], title="Зібрано",
         text="Усе на місці: кришка в дні, девайс у тримачі, логотип — основна версія брендбука STICKBOX.",
         facts=["120 × 90 × 95 мм", "≈0.77 кг без девайса"]),
]
ROOT_ORIENT = [(0.0, -30, 8), (2.0, -20, 8), (3.0, 0, 32), (4.6, 0, 32), (5.2, -10, 22), (7.8, -40, 12), (8.6, 20, 6),
               (10.4, 20, 6), (11.0, -10, 36), (12.4, -10, 36), (13.4, 160, -24), (16.2, 160, -24), (17.0, -25, 12),
               (19.4, 25, 12), (20.6, -30, 8), (22.0, -30, 8)]
CAM = [(0.0, 0.40, 0.060), (8.0, 0.40, 0.060), (8.7, 0.47, 0.088), (10.1, 0.47, 0.088), (10.8, 0.40, 0.060), (16.2, 0.40, 0.060),
       (17.0, 0.68, 0.112), (19.4, 0.68, 0.112), (20.6, 0.40, 0.060), (22.0, 0.40, 0.060)]   # (час, відстань м, висота цілі м)
EXPLODE = dict(body=45, lid=-35, seal_cord=-18, felt_pad=125, device=140, nfc_tag=-60)   # мм по вертикалі виробу
EFFECTS = [
    dict(type="xray", nodes=["body", "logo_graphite", "logo_tiffany"], opacity=0.16,
         ramps=[[4.8, 5.3, 7.7, 8.2], [10.7, 11.1, 12.3, 12.7], [13.0, 13.5, 15.9, 16.3]],
         note="тим вузлам — прозорий матеріал (opacity, depthWrite=false); ramps: [початок наростання, повне, початок спаду, кінець]"),
    dict(type="glow", nodes=["nfc_tag"], color="#24B6C2", ramps=[[10.9, 11.2, 12.2, 12.5]],
         note="пульсація emissive мітки й кола-хвилі над знаком NFC"),
]


def build():
    os.makedirs(OUT, exist_ok=True)
    parts = build_parts()
    d = P.d
    g = GLB()
    # опорні точки — центри габаритів (Y угору, м); корінь — центр корпусу
    piv = {n: yup((pp["mesh_mm"].bounds[0] + pp["mesh_mm"].bounds[1]) / 2) for n, pp in parts.items()}
    root_piv = yup([0.0, 0.0, v(p.H) / 2])
    children = {"body": ["logo_graphite", "logo_tiffany"], "device": ["device_led", "device_button"]}
    parent = {c: pnt for pnt, cs in children.items() for c in cs}
    idx = {}

    def make(name):
        pp = parts[name]
        V, N, F = shade(pp["mesh_mm"])
        mi = g.mesh(name, V - piv[name], N, F, pp["mat"])
        base = piv[parent[name]] if name in parent else root_piv
        kids = [make(c) for c in children.get(name, [])]
        idx[name] = g.node(name, mesh=mi, translation=piv[name] - base, children=kids or None)
        return idx[name]

    top = [make(n) for n in ("body", "lid", "seal_cord", "felt_pad", "nfc_tag", "device")]

    # стіки: один меш, багато вузлів (позиції — симуляція місткості, cad/render/glb/sim_poses.json)
    sm = stick_mesh()
    V, N, F = shade(sm)
    smi = g.mesh("stick", V, N, F, "stick")
    sim = json.load(open(os.path.join(HERE, "render", "glb", "sim_poses.json")))
    xc = d["cav_xc"]
    grp_piv = yup([xc, 0.0, 0.0])
    st_nodes, st_z = [], []
    for k, ps in enumerate(sim["poses"]):
        w, x, y, z = ps["quat"]                                  # MuJoCo: (w, x, y, z)
        R = trimesh.transformations.quaternion_matrix([w, x, y, z])[:3, :3]
        c = np.array(ps["pos"], float); c[0] += xc
        Ry = C @ R @ C.T
        st_nodes.append(g.node(f"stick_{k:02d}", mesh=smi, translation=yup(c) - grp_piv, rotation=q_from_mat(Ry), scale=[0, 0, 0]))
        st_z.append(c[2])
    idx["sticks_inside"] = g.node("sticks_inside", translation=grp_piv - root_piv, children=st_nodes)
    hole_top = yup([xc, 0.0, v(p.H) + 18 + v(p.STICK_L) / 2]) - root_piv
    hole_in = yup([xc, 0.0, v(p.H) - v(p.STICK_L) / 2 - 8]) - root_piv
    idx["stick_demo"] = g.node("stick_demo", mesh=smi, translation=hole_top, rotation=q_from_mat(C @ np.eye(3) @ C.T), scale=[0, 0, 0])
    root = g.node("STICKBOX_01", translation=root_piv, rotation=q_yaw_pitch(*ROOT_ORIENT[0][1:]),
                  children=top + [idx["sticks_inside"], idx["stick_demo"]])
    # камера
    g.j["cameras"].append(dict(name="story_camera", type="perspective", perspective=dict(yfov=math.radians(30), znear=0.01, zfar=10.0)))

    def cam_pose(dist, h):
        eye = np.array([0.0, h + 0.18 * dist, dist])
        return eye, q_look(eye, [0.0, h, 0.0])
    e0, q0 = cam_pose(CAM[0][1], CAM[0][2])
    cam = g.node("story_camera", camera=0, translation=e0, rotation=q0)
    g.j["scenes"][0]["nodes"] = [root, cam]

    # ---------------- анімація «story»: CUBICSPLINE з нульовими дотичними (плавний старт і зупинка на кожному ключі)
    tracks = {}

    def key(node, path, t, val):
        tracks.setdefault((node, path), {})[round(t, 4)] = np.asarray(val, float)

    for t, yaw, pitch in ROOT_ORIENT:
        key(root, "rotation", t, q_yaw_pitch(yaw, pitch))
    for t, dist, h in CAM:
        e, q = cam_pose(dist, h)
        key(cam, "translation", t, e); key(cam, "rotation", t, q)
    rest = {n: np.array(g.j["nodes"][idx[n]]["translation"]) for n in ("body", "lid", "seal_cord", "felt_pad", "nfc_tag", "device")}
    up = lambda mm: yup([0, 0, mm])
    # кришка (і шнур у її канавці): висунути й повернути в розділі «Схована кришка»
    for n in ("lid", "seal_cord"):
        for t, dz in ((0.0, 0), (13.6, 0), (14.3, -30), (15.5, -30), (16.2, 0)):
            key(idx[n], "translation", t, rest[n] + up(dz))
    # девайс: вийняти й поставити в розділі «Тримач»
    for t, dz in ((0.0, 0), (8.4, 0), (9.0, 70), (9.5, 70), (10.1, 0)):
        key(idx["device"], "translation", t, rest["device"] + up(dz))
    # NFC-мітка: пульс
    for t, s in ((0.0, 1), (11.0, 1), (11.35, 1.35), (11.7, 1), (12.05, 1.35), (12.4, 1)):
        key(idx["nfc_tag"], "scale", t, [s, s, s])
    # розбирання / збирання
    for n, dz in EXPLODE.items():
        for t, k_ in ((16.4, 0), (17.6, 1), (19.5, 1), (20.6, 0), (DUR, 0)):
            key(idx[n], "translation", t, rest[n] + up(dz * k_))
    # стік в отвір
    key(idx["stick_demo"], "scale", 0.0, [0, 0, 0]); key(idx["stick_demo"], "scale", 3.0, [0, 0, 0])
    key(idx["stick_demo"], "scale", 3.25, [1, 1, 1]); key(idx["stick_demo"], "scale", 4.4, [1, 1, 1])
    key(idx["stick_demo"], "scale", 4.6, [0, 0, 0]); key(idx["stick_demo"], "scale", DUR, [0, 0, 0])
    key(idx["stick_demo"], "translation", 0.0, hole_top); key(idx["stick_demo"], "translation", 3.4, hole_top)
    key(idx["stick_demo"], "translation", 4.4, hole_in); key(idx["stick_demo"], "translation", DUR, hole_in)
    # наповнення: стіки з'являються знизу вгору 5.3…7.5; висипаються з відкритого низу 14.3…15.4
    order = np.argsort(st_z)
    for rank, k in enumerate(order):
        t1 = 5.3 + 2.2 * rank / max(1, len(order) - 1)
        for t, s in ((0.0, 0), (t1, 0), (t1 + 0.18, 1), (DUR, 1)):
            key(st_nodes[k], "scale", t, [s, s, s])
    g0 = np.array(g.j["nodes"][idx["sticks_inside"]]["translation"])
    for t, dz, s in ((0.0, 0, 1), (14.3, 0, 1), (15.2, -170, 1), (15.45, -170, 0), (19.0, 0, 0), (DUR, 0, 0)):
        key(idx["sticks_inside"], "translation", t, g0 + up(dz))
        key(idx["sticks_inside"], "scale", t, [s, s, s])

    samplers, channels = [], []
    for (node, path), kv in tracks.items():
        ts = sorted(kv)
        if ts[0] > 0:
            kv[0.0] = kv[ts[0]]; ts = [0.0] + ts
        if ts[-1] < DUR:
            kv[DUR] = kv[ts[-1]]; ts.append(DUR)
        vals = [kv[t] for t in ts]
        if path == "rotation":                                    # той самий півпростір — без «перекидання» на 360°
            for i in range(1, len(vals)):
                if np.dot(vals[i], vals[i - 1]) < 0:
                    vals[i] = -vals[i]
        zero = np.zeros_like(vals[0])
        out = np.array([x for val in vals for x in (zero, val, zero)], np.float32)
        tin = g.accessor(np.array(ts, np.float32), 5126, "SCALAR", minmax=True)
        tout = g.accessor(out, 5126, "VEC4" if path == "rotation" else "VEC3")
        samplers.append(dict(input=tin, output=tout, interpolation="CUBICSPLINE"))
        channels.append(dict(sampler=len(samplers) - 1, target=dict(node=node, path=path)))
    g.j["animations"].append(dict(name="story", samplers=samplers, channels=channels))

    glb_path = os.path.join(OUT, "stickbox_web.glb")
    size = g.write(glb_path)
    open(os.path.join(OUT, "stickbox_web.glb.b64.txt"), "w").write(base64.b64encode(open(glb_path, "rb").read()).decode())
    ntri = sum(len(pp["mesh_mm"].faces) for pp in parts.values()) + len(sm.faces) * (len(st_nodes) + 1)
    nfc_pos = yup([v(p.NFC_X), v(p.NFC_Y), v(p.H)]) - root_piv
    story = dict(
        model="stickbox_web.glb", revision=REV, units="метри", up="+Y", front="+Z",
        animation=dict(name="story", duration_s=DUR, interpolation="CUBICSPLINE (нульові дотичні — плавно)"),
        camera=dict(node="story_camera", yfov_deg=30, note="анімована в кліпі story; на вузьких екранах збільшити fov (див. index.html)"),
        scroll="прогрес скролу 0…1 → час анімації 0…duration_s (mixer.setTime)",
        chapters=CHAPTERS, effects=EFFECTS,
        nfc_symbol_pos_m=[round(float(x), 4) for x in nfc_pos],
        nodes=dict(root="STICKBOX_01", parts=["body", "logo_graphite", "logo_tiffany", "lid", "seal_cord", "felt_pad", "nfc_tag",
                                               "device", "device_led", "device_button"],
                   sticks=dict(group="sticks_inside", count=len(st_nodes), demo="stick_demo")),
        materials={k: dict(color=vv["c"], metallic=vv["m"], roughness=vv["r"]) for k, vv in MATERIALS.items()},
        cmf_presets={"Sand Speckle": "#d7c8b4", "Graphite": "#5b5d5c", "Bone White": "#ece6da", "Terracotta": "#b8714f"},
        stats=dict(triangles=int(ntri), glb_mb=round(size / 1e6, 2)))
    json.dump(story, open(os.path.join(OUT, "story.json"), "w"), ensure_ascii=False, indent=1)
    print(f"glb {size / 1e6:.2f} MB, {ntri} tris, {len(g.j['nodes'])} nodes, {len(channels)} channels")


if __name__ == "__main__":
    build()
