#!/usr/bin/env python3
"""街道层：一圈、二圈里的路面（车道线、人行道）、高架、路灯、车、行道树、江上的船。用 .venv 跑：

    .venv/bin/python scripts/gen_streets.py

读 data/raw/osm_roads.json（道路等级、车道数、桥/隧道/层）、city.npz（树的位置和颜色、水面），输出 assets3d/streets.npz。
路面的车道线、路缘、夜里的路灯光斑都画在材质里（UV：u = 离路中线的距离，v = 沿路的里程，单位米）。"""
import json, math, sys, time
from pathlib import Path
import numpy as np
from pyproj import Transformer
from PIL import Image, ImageDraw
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT/"scripts"))
from lm.common import MB
t0 = time.time(); rng = np.random.default_rng(20261212)
T = Transformer.from_crs("EPSG:4326", "+proj=tmerc +lat_0=31.2397 +lon_0=121.4998 +k=1 +x_0=0 +y_0=0 +ellps=WGS84", always_xy=True)
R = json.loads((ROOT/"shots/rings.json").read_text(encoding="utf-8")); R1, R2 = R["ring1"], R["ring2"]; d = np.load(ROOT/"data/processed/city.npz")
def inr(p, r, m=0.0): return (p[:, 0] > r[0] - m) & (p[:, 0] < r[1] + m) & (p[:, 1] > r[2] - m) & (p[:, 1] < r[3] + m)
ROAD, WALK, PAINT, CGLASS, HEAD, TAIL, POLE, LAMP, TRUNK, LEAF, HULL, CABIN, BLED, PILLAR, TYRE, ZEBRA, SIG_R, SIG_G, CLOTH, SKIN = range(20); PAINT_W = CABIN; LEAF_FAR = 20
CLS = {"trunk": (4, 0.40), "trunk_link": (2, 0.38), "primary": (4, 0.36), "primary_link": (2, 0.34), "secondary": (3, 0.32), "secondary_link": (2, 0.30), "tertiary": (2, 0.28), "tertiary_link": (1, 0.27),
       "pedestrian": (4, 0.23), "unclassified": (2, 0.25), "residential": (2, 0.24), "living_street": (1, 0.22), "service": (1, 0.20)}
MAJOR = {"trunk", "primary", "secondary", "tertiary"}

# ---------------------------------------------------------------- 水面栅格（船、以及不让路灯和车落在江里）
WS = 4.0; wx0, wy1 = R2[0] - 200, R2[3] + 200; WW = int((R2[1] - R2[0] + 400) / WS); WH = int((R2[3] - R2[2] + 400) / WS)
im = Image.new("L", (WW, WH), 0); dr = ImageDraw.Draw(im); wV = d["wV"][:, :2]
for f in d["wF"]: dr.polygon([((wV[i, 0] - wx0) / WS, (wy1 - wV[i, 1]) / WS) for i in f], fill=255)
WATER = np.array(im) > 0
def in_water(x, y):
    c = int((x - wx0) / WS); r = int((wy1 - y) / WS); return 0 <= r < WH and 0 <= c < WW and WATER[r, c]

# ---------------------------------------------------------------- 镜头走过的地方：贴着镜头的树、车、路灯要让开，不然会糊在镜头上
CAMP = []
for f in sorted((ROOT/"shots").glob("*.json")):
    j = json.loads(f.read_text(encoding="utf-8")); items = j.get("cams", []) if isinstance(j, dict) else j
    for it in items:
        if "pos" in it: CAMP.append(it["pos"])
        ks = it.get("keys", [])
        for k0, k1 in zip(ks[:-1], ks[1:]):
            for t in np.linspace(0, 1, 60): CAMP.append((np.array(k0[1]) * (1 - t) + np.array(k1[1]) * t).tolist())
CAMF = []                                                                 # 贴地镜头正前方 60 米：车不能停在这儿挡镜头
for f in sorted((ROOT/"shots").glob("*.json")):
    j = json.loads(f.read_text(encoding="utf-8")); items = j.get("cams", []) if isinstance(j, dict) else j
    for it in items:
        for k in it.get("keys", []):
            if k[1][2] < 40.0:
                d_ = np.array(k[2][:2], float) - np.array(k[1][:2], float); d_ /= max(np.hypot(*d_), 1e-6)
                for t in np.arange(8.0, 61.0, 4.0): CAMF.append((np.array(k[1][:2]) + d_ * t).tolist())
CAMF = np.array(CAMF or [[1e9, 1e9]])
def front_cam(x, y, r=7.0): return bool((np.hypot(CAMF[:, 0] - x, CAMF[:, 1] - y) < r).any())
CAMP = np.array([c for c in CAMP if c[2] < 40.0] or [[1e9, 1e9, 0]])[:, :2]
def near_cam(x, y, r): return bool((np.hypot(CAMP[:, 0] - x, CAMP[:, 1] - y) < r).any())

# ---------------------------------------------------------------- 路
ways = []; node_use = {}; node_deg = {}
for e in json.loads((ROOT/"data/raw/osm_roads.json").read_text(encoding="utf-8"))["elements"]:
    t = e.get("tags", {}); hw = t.get("highway")
    if hw not in CLS or "geometry" not in e or t.get("tunnel") in ("yes", "building_passage") or t.get("area") == "yes": continue
    g = e["geometry"]; xy = np.column_stack(T.transform([p["lon"] for p in g], [p["lat"] for p in g]))
    if not inr(xy, R2, 60).any() or len(xy) < 2: continue
    try: lanes = int(float(str(t.get("lanes", "")).split(";")[0]))
    except Exception: lanes = CLS[hw][0] if t.get("oneway") != "yes" else max(1, CLS[hw][0] // 2 + (1 if hw in ("trunk", "primary") else 0))
    try: layer = int(t.get("layer", 0))
    except Exception: layer = 0
    elev = t.get("bridge") in ("yes", "viaduct") and layer >= 1 and hw in ("trunk", "trunk_link", "primary", "primary_link")
    if hw in MAJOR and not elev and e.get("nodes"):
        for k_, n_ in enumerate(e["nodes"]): node_deg[n_] = node_deg.get(n_, 0) + (1 if k_ in (0, len(e["nodes"]) - 1) else 2)
    ways.append(dict(xy=xy, hw=hw, lanes=min(lanes, 8), oneway=t.get("oneway") == "yes", elev=elev, layer=layer, nodes=e.get("nodes", [])))
    if elev:
        for n in (e["nodes"][0], e["nodes"][-1]): node_use[n] = node_use.get(n, 0) + 1

# 路面栅格（1 米一格）：行人、路灯、红绿灯不能落在车道上
RS = 1.0; RW = int((R2[1] - R2[0] + 400) / RS); RH = int((R2[3] - R2[2] + 400) / RS); _rim = Image.new("L", (RW, RH), 0); _rd = ImageDraw.Draw(_rim)
for w in ways:
    if w["elev"] or w["hw"] == "pedestrian": continue
    hw_ = w["lanes"] * 3.4 / 2 + 0.3; _rd.line([((x - wx0) / RS, (wy1 - y) / RS) for x, y in w["xy"]], fill=255, width=max(1, int(2 * hw_ / RS)))
ROADM = np.array(_rim) > 0
def on_road(x, y):
    c = int((x - wx0) / RS); r = int((wy1 - y) / RS); return 0 <= r < RH and 0 <= c < RW and ROADM[r, c]

def ribbon(mb, xy, z, hw, mat, cur, side_walls=0.0):
    seg = xy[1:] - xy[:-1]; L = np.hypot(seg[:, 0], seg[:, 1]); keep = np.concatenate([[True], L > 0.3]); xy = xy[keep]; z = z[keep] if hasattr(z, "__len__") else z
    if len(xy) < 2: return 0.0
    seg = xy[1:] - xy[:-1]; L = np.hypot(seg[:, 0], seg[:, 1]); tdir = seg / L[:, None]
    tv = np.vstack([tdir[:1], tdir[:-1] + tdir[1:], tdir[-1:]]); tv /= np.maximum(np.linalg.norm(tv, axis=1), 1e-6)[:, None]; nv = np.column_stack([-tv[:, 1], tv[:, 0]])
    cosh = np.clip(np.einsum("ij,ij->i", tv, np.vstack([tdir[:1], tdir])), 0.5, 1.0); w = hw / cosh
    zz = np.full(len(xy), z) if not hasattr(z, "__len__") else z; s = np.concatenate([[0], np.cumsum(L)])
    Lp = np.column_stack([xy + nv * w[:, None], zz]); Rp = np.column_stack([xy - nv * w[:, None], zz]); n = len(xy)
    V = np.vstack([Rp, Lp]); i = np.arange(n - 1); Q = np.column_stack([i, i + 1, n + i + 1, n + i])
    uv = np.stack([np.column_stack([np.full(n - 1, -hw), s[:-1]]), np.column_stack([np.full(n - 1, -hw), s[1:]]), np.column_stack([np.full(n - 1, hw), s[1:]]), np.column_stack([np.full(n - 1, hw), s[:-1]])], 1)
    mb.cur = cur; mb.add(V, Q, mat, False, uv)
    if side_walls:
        for P in (Lp, Rp):
            W = np.vstack([P, P + [0, 0, side_walls]]); mb.add(W, Q, PILLAR, False, uv * 0); B_ = np.vstack([P, P - [0, 0, 1.6]]); mb.add(B_, Q, PILLAR, False, uv * 0)
    return float(s[-1])

mb = MB(); lamp_pts = []; car_lanes = []; nroad = 0; total_len = 0.0; pillars = []; xings = []; ped_pts = []
for w in ways:
    lanes, zc = w["lanes"], CLS[w["hw"]][1]; hw = lanes * 3.4 / 2 + (0.6 if w["hw"] != "service" else 0.2); xy = w["xy"]
    if w["elev"]:                                             # 高架：两端没有别的高架接着的地方做坡道
        seg = np.hypot(*(xy[1:] - xy[:-1]).T); s = np.concatenate([[0], np.cumsum(seg)]); zt = 8.5 * min(w["layer"], 2) + 0.5; z = np.full(len(xy), zt)
        if node_use.get(w["nodes"][0], 0) < 2: z = np.minimum(z, zt * np.clip(s / 90.0, 0, 1) ** 1.5 + 0.4)
        if node_use.get(w["nodes"][-1], 0) < 2: z = np.minimum(z, zt * np.clip((s[-1] - s) / 90.0, 0, 1) ** 1.5 + 0.4)
        L = ribbon(mb, xy, z, hw, ROAD, (hw / 20.0, lanes / 10.0, 1.0, rng.random()), side_walls=1.1)
        for sp in np.arange(15.0, s[-1], 32.0):
            k = min(np.searchsorted(s, sp) - 1, len(xy) - 2); f = (sp - s[k]) / max(seg[k], 1e-6); p = xy[k] + (xy[k + 1] - xy[k]) * f; zz = z[k] + (z[k + 1] - z[k]) * f
            if zz > 3: pillars.append((p[0], p[1], zz))
    else:
        L = ribbon(mb, xy, zc, hw, WALK if w["hw"] == "pedestrian" else ROAD, (hw / 20.0, lanes / 10.0, 1.0 if w["hw"] in MAJOR else 0.0, rng.random()))
        if w["hw"] in MAJOR or w["hw"] in ("unclassified", "residential"): ribbon(mb, xy, 0.17, hw + (3.2 if w["hw"] in MAJOR else 1.8), WALK, (1, 1, 1, rng.random()))
    nroad += 1; total_len += L
    # 沿路采样：路灯、车
    seg = xy[1:] - xy[:-1]; sl = np.hypot(seg[:, 0], seg[:, 1]); ok = sl > 0.3
    if not ok.any(): continue
    s = np.concatenate([[0], np.cumsum(sl)]); zbase = (8.5 * min(w["layer"], 2) + 0.5) if w["elev"] else zc
    def at(sp):
        k = min(max(np.searchsorted(s, sp) - 1, 0), len(xy) - 2); f = (sp - s[k]) / max(sl[k], 1e-6); p = xy[k] + seg[k] * f; return p, math.atan2(seg[k][1], seg[k][0])
    if w["hw"] in MAJOR and not w["elev"] and len(w["nodes"]) == len(xy) and s[-1] > 40:       # 路口前的斑马线、停止线、红绿灯
        full = w["xy"]; fs = np.concatenate([[0], np.cumsum(np.hypot(*(full[1:] - full[:-1]).T))])
        for k_, n_ in enumerate(w["nodes"]):
            if node_deg.get(n_, 0) < 3: continue
            for sgn in (-1, 1):
                sp = fs[k_] + sgn * (11.0 + hw * 0.35)
                if 4 < sp < fs[-1] - 4: xings.append((w, sp, sgn, hw, zc))
    if not w["elev"] and w["hw"] != "service":                                                  # 人行道上的行人
        sp = rng.uniform(0, 20); mean = 13.0 if w["hw"] in MAJOR else 34.0; off = hw + (2.0 if w["hw"] in MAJOR else 1.0)
        while sp < s[-1]:
            p, a = at(sp); side = 1 if rng.random() < 0.5 else -1; q = p + np.array([-math.sin(a), math.cos(a)]) * side * (off + rng.uniform(-0.7, 0.7))
            o_ = np.array([-math.sin(a), math.cos(a)]) * side
            if inr(q[None, :], R1, 250)[0] and not on_road(*(q + o_ * 5.0)) and not on_road(*(q + o_ * 10.0)) and not on_road(*(q + o_ * 16.0)): ped_pts.append((q[0], q[1], a + (0 if rng.random() < 0.5 else math.pi) + rng.normal(0, 0.25)))
            sp += rng.exponential(mean) + 1.0
    if w["hw"] in MAJOR and not w["elev"]:
        for j, sp in enumerate(np.arange(rng.uniform(5, 30), s[-1], 34.0)):
            p, a = at(sp); side = 1 if j % 2 == 0 else -1; q = p + np.array([-math.sin(a), math.cos(a)]) * side * (hw + 0.9)
            if not in_water(q[0], q[1]): lamp_pts.append((q[0], q[1], a - side * math.pi / 2))
    if w["hw"] == "pedestrian":                                   # 步行街：人多，两边有灯
        sp = rng.uniform(0, 5)
        while sp < s[-1]:
            p, a = at(sp); q = p + np.array([-math.sin(a), math.cos(a)]) * rng.uniform(-hw + 0.8, hw - 0.8)
            if inr(q[None, :], R1, 400)[0]: ped_pts.append((q[0], q[1], a + (0 if rng.random() < 0.5 else math.pi) + rng.normal(0, 0.5)))
            sp += rng.exponential(2.2) + 0.3
        for j, sp in enumerate(np.arange(8.0, s[-1], 22.0)):
            p, a = at(sp); side = 1 if j % 2 == 0 else -1; q = p + np.array([-math.sin(a), math.cos(a)]) * side * (hw - 0.6); lamp_pts.append((q[0], q[1], a - side * math.pi / 2, True))
    elif w["hw"] in ("unclassified", "residential") and not w["elev"]:   # 小路也有路灯，稀一些
        for j, sp in enumerate(np.arange(rng.uniform(5, 30), s[-1], 40.0)):
            p, a = at(sp); side = 1 if j % 2 == 0 else -1; q = p + np.array([-math.sin(a), math.cos(a)]) * side * (hw + 0.7)
            if not in_water(q[0], q[1]) and inr(q[None, :], R1, 700)[0]: lamp_pts.append((q[0], q[1], a - side * math.pi / 2))
    if w["hw"] not in ("service", "living_street", "pedestrian"):
        for ln in range(lanes):
            off = (ln - (lanes - 1) / 2) * 3.4; fwd = w["oneway"] or off < 0 or lanes == 1
            sp = rng.uniform(0, 60)
            while sp < s[-1]:
                p, a = at(sp); q = p + np.array([-math.sin(a), math.cos(a)]) * (-off)
                if inr(q[None, :], R2)[0]: car_lanes.append((q[0], q[1], zbase if not w["elev"] else None, a if fwd else a + math.pi, w["hw"] in MAJOR, w, sp))
                sp += rng.exponential(55.0 if w["hw"] in MAJOR else 140.0) + 7.0

for x, y, z in pillars:
    mb.cur = (1, 1, 1, 0); mb.cyl((x, y, 0), (x, y, z - 1.5), 1.1, n=8, mat=PILLAR); mb.box((x, y, z - 1.1), (1.6, 5.0, 0.5), 0.0, PILLAR)

# ---------------------------------------------------------------- 模板：路灯、车、树、船
def tpl(fn):
    m = MB(); fn(m); return m.arrays()
def lamp(m):
    m.cyl((0,0,.02),(0,0,.56),.225,.17,n=8,mat=POLE,caps=False)
    m.box((2.28,0,9.47),(.59,.248,.06),0,POLE)
    m.cyl((0, 0, 0), (0, 0, 9.0), 0.14, 0.09, n=5, mat=POLE, caps=False); m.cyl((0, 0, 8.8), (2.2, 0, 9.4), 0.07, n=4, mat=POLE, caps=False); m.box((2.3, 0, 9.35), (0.55, 0.22, 0.08), 0, LAMP)
def extrude_y(m, prof, W, mat):
    """把侧面轮廓（x, z 的多边形）沿车宽方向拉出厚度。"""
    P = np.asarray(prof, float); n = len(P); V = np.vstack([np.column_stack([P[:, 0], np.full(n, -W / 2), P[:, 1]]), np.column_stack([P[:, 0], np.full(n, W / 2), P[:, 1]])])
    i = np.arange(n); j = (i + 1) % n; m.add(V, np.column_stack([i, j, j + n, i + n]).astype(np.int32), mat, False)
    c = P.mean(axis=0)
    for y, off in ((-W / 2, 0), (W / 2, n)):
        Vc = np.vstack([V, [[c[0], y, c[1]]]]); m.add(Vc, np.column_stack([np.full(n, 2 * n), i + off, j + off]).astype(np.int32), mat, False)
def car2(m, kind="sedan"):
    """有引擎盖、斜挡风、后备箱的车。kind: sedan / suv / taxi"""
    W = 1.82 if kind != "suv" else 1.92; k = 1.0 if kind != "suv" else 1.18
    body = [(-2.3, 0.26), (2.3, 0.26), (2.32, 0.60), (2.15, 0.76 * k), (0.95, 0.86 * k), (-1.55, 0.90 * k), (-2.3, 0.84 * k)] if kind != "suv" else [(-2.3, 0.3), (2.3, 0.3), (2.32, 0.7), (2.1, 0.95), (1.0, 1.02), (-2.25, 1.05)]
    extrude_y(m, body, W, PAINT)
    gh = [(-1.50, 0.90), (0.90, 0.86), (0.30, 1.36), (-1.05, 1.40)] if kind != "suv" else [(-2.2, 1.05), (0.95, 1.02), (0.45, 1.62), (-2.05, 1.66)]
    extrude_y(m, gh, W * 0.86, CGLASS); top = gh[2][1]; m.box(((gh[2][0] + gh[3][0]) / 2, 0, top + 0.015), ((gh[2][0] - gh[3][0]) / 2 + 0.03, W * 0.42, 0.03), 0, PAINT)
    for xx in (gh[2][0] * 0.4 + gh[3][0] * 0.6,): m.box((xx, 0, (top + gh[0][1]) / 2), (0.05, W * 0.435, (top - gh[0][1]) / 2), 0, PAINT)          # B 柱
    if kind == "taxi": m.box((-0.35, 0, top + 0.12), (0.16, 0.28, 0.07), 0, HEAD)
    zf = 0.66 * (k if kind != "suv" else 1.25)
    for sx in (-1, 1):                                                    # 保险杠、车牌、轮拱、后视镜、门缝
        m.box((sx * 2.33, 0, 0.36), (0.05, W * 0.48, 0.10), 0, TYRE); m.box((sx * 2.385, 0, 0.50), (0.008, 0.22, 0.07), 0, CABIN)
        for sy in (-1,1):
            arc=np.linspace(-.16,math.pi+.16,13)
            sections=np.array([np.column_stack((sx*1.42+radius*np.cos(arc),
                np.full(len(arc),sy*(W/2+.009)),.33+radius*np.sin(arc))) for radius in (.325,.386)])
            m.grid(sections, TYRE, closed=False, flip=sy<0)

    for sy in (-1, 1):
        m.box((0.78, sy * (W / 2 + 0.09), gh[0][1] + 0.08), (0.07, 0.07, 0.05), 0, PAINT); m.box((-0.3, sy * (W / 2 + 0.004), 0.62), (0.012, 0.004, 0.26), 0, TYRE)
        m.box((-0.3, sy * (W / 2 + 0.006), 0.42), (1.75, 0.006, 0.025), 0, TYRE)
    for sy in (-1, 1):
        m.box((2.31, sy * W * 0.33, zf), (0.03, 0.22, 0.07), 0, HEAD); m.box((-2.31, sy * W * 0.33, zf + 0.12), (0.03, 0.24, 0.06), 0, TAIL)
        for sx in (-1, 1): m.cyl((sx * 1.42, sy * (W / 2 - 0.2), 0.33), (sx * 1.42, sy * (W / 2 + 0.02), 0.33), 0.33, n=16, mat=TYRE)
        for sx in (-1,1):
            m.cyl((sx*1.42,sy*(W/2+.017),.33),(sx*1.42,sy*(W/2+.035),.33),.198,n=12,mat=POLE,caps=False)
            m.cyl((sx*1.42,sy*(W/2+.034),.33),(sx*1.42,sy*(W/2+.039),.33),.184,n=10,mat=POLE)
            m.box((sx*.58-.28,sy*(W/2+.015),.78*k),(.084,.02,.019),0,POLE)
def person(pose,detailed=False):
    """自己做的行人：圆柱的胳膊腿（有膝盖、手肘）、椭圆的身子、头和头发。面朝 +X。pose: 0/1 走路的两个瞬间，2 站着。"""
    def fn(m):
        if pose==1:
            m.box((-.155,0,1.254),(.087,.155,.196),0,TRUNK)
            for side in (-1,1):
                m.cyl((-.16,.122*side,1.4),(.08,.135*side,1.42),.022,n=5,mat=TYRE)
        sw = (0.30, -0.30, 0.0)[pose]                                   # 左腿往前摆的角度（弧度），右腿、胳膊反着来
        for side, a in ((1, sw), (-1, -sw)):
            y = 0.095 * side; hip = np.array([0, y, 0.90]); knee = hip + np.array([math.sin(a) * 0.44, 0, -math.cos(a) * 0.44])
            bend = max(0.0, -a) * 0.9 + 0.08 * (pose < 2); foot = knee + np.array([math.sin(a - bend) * 0.42, 0, -math.cos(a - bend) * 0.42])
            m.cyl(hip, knee, 0.085, 0.065, n=7, mat=TYRE, caps=False); m.cyl(knee, foot, 0.065, 0.048, n=7, mat=TYRE, caps=False)
            m.box((foot[0] + 0.06, y, max(0.035, foot[2])), (0.12, 0.05, 0.035), 0, TYRE)                                  # 鞋
            b = -a * 0.8; sh = np.array([0, 0.215 * side, 1.40]); el = sh + np.array([math.sin(b) * 0.29, 0.02 * side, -math.cos(b) * 0.29])
            hd = el + np.array([math.sin(b + 0.35 * (pose < 2)) * 0.27, 0, -math.cos(b + 0.35 * (pose < 2)) * 0.27])
            m.cyl(sh, el, 0.055, 0.045, n=6, mat=CLOTH, caps=False); m.cyl(el, hd, 0.042, 0.035, n=6, mat=CLOTH, caps=False)
            v, f = ico(0); m.add(v * 0.045 + hd, f.astype(np.int32), SKIN, True)                                           # 手
        ang = np.arange(10) * 2 * np.pi / 10
        R = np.stack([np.column_stack([np.cos(ang) * rx, np.sin(ang) * ry, np.full(10, z)]) for rx, ry, z in ((0.105, 0.165, 0.84), (0.10, 0.155, 1.05), (0.115, 0.185, 1.30), (0.10, 0.20, 1.43), (0.05, 0.07, 1.47))])
        m.loft(R, CLOTH, smooth=True)                                                                                     # 身子
        m.cyl((0, 0, 1.45), (0.01, 0, 1.54), 0.045, n=6, mat=SKIN, caps=False)                                             # 脖子
        v, f = ico(1); m.add(v * [0.098, 0.088, 0.115] + [0.012, 0, 1.63], f.astype(np.int32), SKIN, True)                 # 头
        keep = v[f].mean(1)[:, 2] - v[f].mean(1)[:, 0] * 0.8 > 0.05; m.add(v * [0.106, 0.096, 0.122] + [0.0, 0, 1.635], f[keep].astype(np.int32), TYRE, True)   # 头发：后上半个壳
        if detailed:
            for s in (-1,1):
                m.sphere((.095,s*.033,1.644),.007,n=7,m=4,mat=TYRE)
                m.sphere((.011,s*.085,1.625),.018,n=7,m=5,mat=SKIN)
                m.box((.087,s*.033,1.666),(.005,.02,.004),0,TYRE)
            m.sphere((.106,0,1.623),.015,n=7,m=5,mat=SKIN)
            m.cyl((.094,-.018,1.588),(.094,.018,1.588),.0027,n=5,mat=TYRE)
            if pose==2: m.sphere((-.088,0,1.65),.066,n=10,m=6,mat=TYRE)
            m.cyl((0,0,1.443),(0,0,1.49),.085,.066,n=12,mat=CLOTH)
    return fn
def signal(green):
    def fn(m):
        m.cyl((0, 0, 0), (0, 0, 6.2), 0.11, 0.09, n=6, mat=POLE, caps=False); m.cyl((0, 0, 6.0), (4.6, 0, 6.2), 0.07, n=5, mat=POLE, caps=False)
        for x in (2.6, 4.4):
            m.box((x, 0.02, 5.75), (0.55, 0.16, 0.20), 0, POLE)
            for kx, mat in ((-0.34, SIG_R), (0.34, SIG_G)):
                if (mat == SIG_G) == green: m.box((x + kx, -0.16, 5.75), (0.12, 0.03, 0.12), 0, mat)
    return fn
def car(m, L=4.4, W=1.8, Hh=1.45, bus=False, lo=False):
    if bus: L, W, Hh = 11.0, 2.5, 3.1
    m.box((0, 0, 0.32 + (Hh * 0.5 if bus else 0.36)), (L / 2, W / 2, Hh * 0.5 if bus else 0.36), 0, PAINT)
    if not bus: m.box((-0.25, 0, 1.04 + 0.26), (L * 0.27, W * 0.44, 0.26), 0, CGLASS)
    else: m.box((0, 0, 2.1), (L / 2 + 0.02, W / 2 + 0.02, 0.55), 0, CGLASS)
    for sy in (-1, 1):
        m.box((L / 2 + 0.01, sy * W * 0.33, 0.72), (0.03, 0.2, 0.09), 0, HEAD); m.box((-L / 2 - 0.01, sy * W * 0.33, 0.78), (0.03, 0.22, 0.08), 0, TAIL)
        for sx in ((-1, 1) if not lo else ()): m.cyl((sx * L * 0.31, sy * (W / 2 - 0.1), 0.32), (sx * L * 0.31, sy * (W / 2 + 0.02), 0.32), 0.32, n=6, mat=TYRE)
def ico(sub):
    t = (1 + 5 ** 0.5) / 2
    v = np.array([[-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0], [0, -1, t], [0, 1, t], [0, -1, -t], [0, 1, -t], [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1]], float); v /= np.linalg.norm(v[0])
    f = [[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8], [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]]
    for _ in range(sub):
        v = list(map(tuple, v)); idx = {}; nf = []
        def mid(a, b):
            k = (min(a, b), max(a, b))
            if k not in idx: p = (np.array(v[a]) + np.array(v[b])) / 2; v.append(tuple(p / np.linalg.norm(p))); idx[k] = len(v) - 1
            return idx[k]
        for a, b, c in f: ab, bc, ca = mid(a, b), mid(b, c), mid(c, a); nf += [[a, ab, ca], [b, bc, ab], [c, ca, bc], [ab, bc, ca]]
        f = nf; v = np.array(v)
    return np.array(v), np.array(f)
def tree(sub, blobs, seed):
    def fn(m):
        r_ = np.random.default_rng(seed); m.cyl((0, 0, 0), (0, 0, 0.55), 0.025, 0.015, n=5, mat=TRUNK, caps=False)
        for k in range(blobs):
            v, f = ico(sub); v = v * (1 + r_.normal(0, 0.10, (len(v), 1))); s = np.array([r_.uniform(0.30, 0.42), r_.uniform(0.30, 0.42), r_.uniform(0.26, 0.38)]) * (1.0 if blobs == 1 else 0.8)
            c = np.array([0, 0, 0.72]) if k == 0 else np.array([r_.uniform(-0.2, 0.2), r_.uniform(-0.2, 0.2), r_.uniform(0.5, 0.85)])
            m.add(v * s + c, f.astype(np.int32), LEAF_FAR, True)
    return fn
def tree2(kind, sub, seed, LEAF=LEAF):
    """有树形的树（单位高度 1，摆的时候再放大）。kind: plane 梧桐（树干分叉 + 一簇小树冠）/ conifer 松柏（几层圆锥）/ column 细高（银杏、水杉）"""
    def fn(m):
        r_ = np.random.default_rng(seed)
        def blob(c, sx, sy, sz, noise=0.14):
            v, f = ico(sub); v = v * (1 + r_.normal(0, noise, (len(v), 1))); m.add(v * [sx, sy, sz] + c, f.astype(np.int32), LEAF, True)
        if kind == "plane":
            m.cyl((0, 0, 0), (0, 0, 0.36), 0.025, 0.016, n=6, mat=TRUNK, caps=False); nb = 3 if sub < 2 else 4
            for k in range(nb):
                a = k * 2 * math.pi / nb + r_.uniform(-0.4, 0.4); tip = np.array([math.cos(a) * r_.uniform(0.16, 0.26), math.sin(a) * r_.uniform(0.16, 0.26), r_.uniform(0.58, 0.70)])
                m.cyl((0, 0, r_.uniform(.22,.355)), tip, 0.014, 0.005, n=5, mat=TRUNK, caps=False)
                blob(tip + [0, 0, 0.06], r_.uniform(0.20, 0.27), r_.uniform(0.20, 0.27), r_.uniform(0.13, 0.19))
                if sub >= 1: blob(tip + [r_.uniform(-0.14, 0.14), r_.uniform(-0.14, 0.14), r_.uniform(0.10, 0.2)], r_.uniform(0.13, 0.19), r_.uniform(0.13, 0.19), r_.uniform(0.10, 0.14))
            blob(np.array([0, 0, 0.82]), 0.24, 0.24, 0.17)
        elif kind == "plane_hd":                                          # 近景梧桐：粗树干 → 4 根主枝 → 每根 2 根小枝 → 枝头一簇簇小叶团，中间留缝能看见天
            m.cyl((0, 0, 0), (0, 0, 0.34), 0.024, 0.016, n=8, mat=TRUNK, caps=False)
            for k in range(4):
                a = k * math.pi / 2 + r_.uniform(-0.5, 0.5); mid = np.array([math.cos(a) * r_.uniform(0.10, 0.16), math.sin(a) * r_.uniform(0.10, 0.16), r_.uniform(0.50, 0.58)])
                m.cyl((0, 0, r_.uniform(.21,.335)), mid, 0.013, 0.008, n=6, mat=TRUNK, caps=False)
                for q in range(2):
                    a2 = a + r_.uniform(-0.9, 0.9); tip = mid + np.array([math.cos(a2) * r_.uniform(0.12, 0.22), math.sin(a2) * r_.uniform(0.12, 0.22), r_.uniform(0.12, 0.26)])
                    m.cyl(mid, tip, 0.008, 0.003, n=5, mat=TRUNK, caps=False)
                    for _ in range(6):
                        c = tip + np.array([r_.uniform(-0.17, 0.17), r_.uniform(-0.17, 0.17), r_.uniform(-0.07, 0.12)]); rr = r_.uniform(0.071, 0.11)
                        v, f = ico(1); v = v * (1 + r_.normal(0, 0.16, (len(v), 1))); m.add(v * [rr, rr, rr * 0.72] + c, f.astype(np.int32), LEAF, True)
        elif kind == "conifer":
            m.cyl((0, 0, 0), (0, 0, 0.3), 0.022, 0.015, n=5, mat=TRUNK, caps=False)
            for k in range(4): z = 0.18 + k * 0.19; rr = 0.25 - k * 0.05; m.cyl((0, 0, z), (0, 0, z + 0.30), rr, 0.02, n=9, mat=LEAF, caps=False)
        else:
            m.cyl((0, 0, 0), (0, 0, 0.3), 0.021, 0.013, n=5, mat=TRUNK, caps=False)
            for k in range(3): blob(np.array([r_.uniform(-0.03, 0.03), r_.uniform(-0.03, 0.03), 0.42 + k * 0.2]), 0.16 - k * 0.025, 0.16 - k * 0.025, 0.17, 0.10)
    return fn
def truck(m, van=False):
    """厢式货车 / 面包车：驾驶室 + 货厢 + 车轮 + 车灯"""
    L = 5.2 if van else 7.4; W = 1.95 if van else 2.3; Hc = 1.9 if van else 2.9
    if van:
        extrude_y(m, [(-L / 2, 0.32), (L / 2, 0.32), (L / 2 + 0.02, 0.85), (L / 2 - 0.55, 1.15), (L / 2 - 1.25, Hc), (-L / 2, Hc)], W, PAINT); extrude_y(m, [(L / 2 - 0.60, 1.18), (L / 2 - 1.22, Hc - 0.08), (-0.2, Hc - 0.08), (-0.2, 1.18)], W + 0.02, CGLASS)
    else:
        extrude_y(m, [(L / 2 - 1.9, 0.45), (L / 2, 0.45), (L / 2, 1.5), (L / 2 - 0.35, 2.25), (L / 2 - 1.9, 2.25)], W * 0.94, PAINT); extrude_y(m, [(L / 2 - 0.02, 1.45), (L / 2 - 0.36, 2.15), (L / 2 - 1.1, 2.15), (L / 2 - 1.1, 1.45)], W * 0.95, CGLASS)
        m.box((-0.95, 0, 0.55 + (Hc - 0.55) / 2 + 0.2), ((L - 1.9) / 2 - 0.05, W / 2, (Hc - 0.55) / 2), 0, CABIN); m.box((0, 0, 0.55), (L / 2 - 0.1, W * 0.4, 0.12), 0, TYRE)
    for sy in (-1, 1):
        m.box((L / 2 + 0.01, sy * W * 0.34, 0.75), (0.03, 0.2, 0.09), 0, HEAD); m.box((-L / 2 - 0.01, sy * W * 0.36, 0.85), (0.03, 0.16, 0.10), 0, TAIL)
        for sx in (L / 2 - 1.0, -L / 2 + 1.2): m.cyl((sx, sy * (W / 2 - 0.25), 0.40 if not van else 0.34), (sx, sy * (W / 2 + 0.02), 0.40 if not van else 0.34), 0.40 if not van else 0.34, n=10, mat=TYRE)
def bus2(m):
    """公交车：车身 + 一圈车窗 + 前挡风 + 车门 + 车轮"""
    L, W, Hh = 11.5, 2.5, 3.05
    extrude_y(m, [(-L / 2, 0.35), (L / 2, 0.35), (L / 2 + 0.05, 1.2), (L / 2 - 0.15, Hh), (-L / 2, Hh)], W, PAINT)
    m.box((-0.3, 0, 2.05), (L / 2 - 0.55, W / 2 + 0.015, 0.50), 0, CGLASS); extrude_y(m, [(L / 2 + 0.06, 1.25), (L / 2 - 0.13, Hh - 0.25), (L / 2 - 0.5, Hh - 0.25), (L / 2 - 0.5, 1.25)], W * 0.94, CGLASS)
    for xx in np.arange(-L / 2 + 1.2, L / 2 - 1.0, 1.55): m.box((xx, 0, 2.05), (0.05, W / 2 + 0.03, 0.52), 0, PAINT)                # 窗柱
    for xx in (L / 2 - 1.6, -0.6): m.box((xx, -W / 2 - 0.015, 1.35), (0.55, 0.012, 1.0), 0, CGLASS)                                   # 右侧车门
    m.box((0, 0, Hh + 0.12), (L * 0.3, W * 0.36, 0.12), 0, CABIN)                                                                    # 车顶空调
    for sy in (-1, 1):
        m.box((L / 2 + 0.03, sy * W * 0.36, 0.8), (0.03, 0.22, 0.10), 0, HEAD); m.box((-L / 2 - 0.01, sy * W * 0.38, 1.0), (0.03, 0.14, 0.22), 0, TAIL)
        for sx in (L / 2 - 2.4, -L / 2 + 2.9): m.cyl((sx, sy * (W / 2 - 0.3), 0.48), (sx, sy * (W / 2 + 0.02), 0.48), 0.48, n=12, mat=TYRE)
def bus_stop(m):
    """公交站：几根柱子、挑檐顶棚、背后的玻璃挡板、一条长凳（不带站名和广告）"""
    for xx in (-3.6, 0, 3.6): m.cyl((xx, 0.75, 0), (xx, 0.75, 2.6), 0.06, n=6, mat=POLE, caps=False)
    m.box((0, 0.1, 2.66), (4.2, 1.1, 0.06), 0, POLE); m.box((0, 0.78, 1.35), (3.55, 0.02, 0.85), 0, CGLASS); m.box((0, 0.45, 0.45), (1.6, 0.2, 0.04), 0, POLE)
    for xx in (-1.4, 1.4): m.box((xx, 0.45, 0.22), (0.04, 0.16, 0.22), 0, POLE)
def rail(m):
    """一节 3 米长的道路护栏（白色）"""
    for z in (0.35, 0.85): m.box((0, 0, z), (1.5, 0.025, 0.03), 0, PAINT_W)
    for xx in np.linspace(-1.5, 1.5, 9): m.box((xx, 0, 0.45), (0.018, 0.018, 0.45), 0, PAINT_W)
def boat(kind):
    def fn(m):
        if kind == "cruise":
            hull = [(-17, -3.6), (9, -3.6), (15, -2.2), (19, 0), (15, 2.2), (9, 3.6), (-17, 3.6)]; m.prism(hull, -0.4, 1.6, HULL, mat_bot=HULL)
            m.box((-3, 0, 2.9), (11.5, 3.1, 1.3), 0, CABIN); m.box((-4, 0, 5.2), (8.5, 2.7, 1.0), 0, CABIN); m.box((-5, 0, 6.5), (6.5, 2.9, 0.12), 0, HULL)
            for z in (1.7, 4.25, 6.3): m.box((-3, 0, z), (12.0, 3.3, 0.09), 0, BLED)
        elif kind == "ferry":
            hull = [(-11, -3.2), (8, -3.2), (12, 0), (8, 3.2), (-11, 3.2)]; m.prism(hull, -0.3, 1.2, HULL, mat_bot=HULL); m.box((-1.5, 0, 2.4), (8.0, 2.8, 1.2), 0, CABIN); m.box((2, 0, 4.2), (2.0, 2.0, 0.6), 0, CABIN); m.box((-1.5, 0, 3.7), (8.2, 3.0, 0.08), 0, BLED)
        else:
            hull = [(-30, -5.5), (22, -5.5), (30, 0), (22, 5.5), (-30, 5.5)]; m.prism(hull, -0.4, 1.0, PILLAR, mat_bot=PILLAR); m.box((-4, 0, 1.5), (22, 4.6, 0.5), 0, TRUNK); m.box((-25, 0, 3.0), (3.5, 4.0, 2.0), 0, CABIN)
            for side in (-1,1):
                m.box((-3,side*5.14,1.53),(24,.22,.57),0,PILLAR)
                for x in range(-19,20,5):
                    m.cyl((x,side*5.23,1.04),(x,side*5.23,2.18),.105,n=6,mat=POLE)
            for x in range(-19,18,4):
                m.box((x,0,2.09),(1.94,4.45,.11),0,PILLAR)
            m.box((-25,0,5.4),(3.86,4.4,.3),0,HULL)
            m.cyl((-25,0,5.6),(-25,0,9.9),.14,n=8,mat=POLE)
            m.box((-25,0,9.5),(.14,1.9,.12),0,HULL)
    return fn
T_SEDAN = tpl(lambda m: car2(m, "sedan")); T_SUV = tpl(lambda m: car2(m, "suv")); T_TAXI = tpl(lambda m: car2(m, "taxi")); T_PERSON = [tpl(person(0)), tpl(person(1)), tpl(person(2))]; T_SIG = [tpl(signal(False)), tpl(signal(True))]
T_HERO = {k: [tpl(tree2(k, 2, 70 + i)) for i in range(3)] for k in ("plane", "conifer", "column")}; T_HERO["plane"] = [tpl(tree2("plane_hd", 1, 90 + i)) for i in range(4)]; T_MID = {k: [tpl(tree2(k, 1, 80 + i, LEAF_FAR)) for i in range(3)] for k in ("plane", "conifer", "column")}
T_VAN = tpl(lambda m: truck(m, True)); T_TRUCK = tpl(truck); T_BUS2 = tpl(bus2); T_STOP = tpl(bus_stop); T_RAIL = tpl(rail)
T_LAMP = tpl(lamp); T_CAR = tpl(car); T_CAR_LO = tpl(lambda m: car(m, lo=True)); T_BUS = tpl(lambda m: car(m, bus=True))
T_TREE1 = [tpl(tree(1, 3, k)) for k in range(5)]; T_TREE2 = [tpl(tree(0, 2, k)) for k in range(4)]; T_TREE15 = [tpl(tree(1, 1, k)) for k in range(4)]; T_TREE0 = [tpl(tree(2, 4, 40 + k)) for k in range(4)]
T_BOAT = {k: tpl(boat(k)) for k in ("cruise", "ferry", "barge")}

mbp = MB()        # 路灯、车、树、船放另一个物体
lights = []; nlamp_ = 0; nstop = 0
for x, y, a, *force in lamp_pts:
    if near_cam(x, y, 6.0) or (on_road(x, y) and not force): continue
    mbp.stamp(T_LAMP, (x, y, 0.2), a, 1.0, (1, 1, 1, 0))
    nlamp_ += 1
    if not force and R1[0] - 200 < x < R1[1] + 200 and R1[2] - 200 < y < R1[3] + 200:
        tx, ty = -math.sin(a), math.cos(a)                                # 沿街方向
        if nlamp_ % 9 == 4 and not near_cam(x, y, 9.0): mbp.stamp(T_STOP, (x - 2.2 * math.cos(a) + tx * 6, y - 2.2 * math.sin(a) + ty * 6, 0.2), a + math.pi / 2, 1.0, (1, 1, 1, 0)); nstop += 1
        elif nlamp_ % 3 == 0:
            for k_ in (-2, -1, 1, 2): mbp.stamp(T_RAIL, (x + 0.9 * math.cos(a) + tx * 3.0 * k_ * 1.0 + tx * (1.5 if k_ > 0 else -1.5), y + 0.9 * math.sin(a) + ty * 3.0 * k_ + ty * (1.5 if k_ > 0 else -1.5), 0.2), a + math.pi / 2, 1.0, (1, 1, 1, 0))
    if near_cam(x, y, 150.0) or force: lights.append((x + 1.6 * math.cos(a), y + 1.6 * math.sin(a), 7.6))     # 镜头会经过的街：这些路灯在场景里是真的灯
CAR_COL = [(0.85, 0.85, 0.86), (0.05, 0.05, 0.06), (0.55, 0.56, 0.58), (0.92, 0.92, 0.90), (0.45, 0.06, 0.06), (0.08, 0.14, 0.32), (0.25, 0.26, 0.28), (0.75, 0.62, 0.20), (0.10, 0.30, 0.20)]
TAXI_COL = [(0.02, 0.50, 0.52), (0.90, 0.62, 0.05), (0.88, 0.88, 0.86), (0.05, 0.22, 0.50), (0.55, 0.05, 0.08)]      # 上海出租车常见的几种颜色
ncar = 0
for x, y, z, a, major, w, sp in car_lanes:
    if (in_water(x, y) and z is not None) or near_cam(x, y, 16.0) or front_cam(x, y): continue
    if z is None:                                              # 高架上的车：重新算一下这点的桥面高度
        xy = w["xy"]; seg = np.hypot(*(xy[1:] - xy[:-1]).T); s = np.concatenate([[0], np.cumsum(seg)]); zt = 8.5 * min(w["layer"], 2) + 0.5; z = zt
        if node_use.get(w["nodes"][0], 0) < 2: z = min(z, zt * min(sp / 90.0, 1) ** 1.5 + 0.4)
        if node_use.get(w["nodes"][-1], 0) < 2: z = min(z, zt * min((s[-1] - sp) / 90.0, 1) ** 1.5 + 0.4)
    bus = major and rng.random() < 0.06; col = CAR_COL[rng.integers(0, 9)] if not bus else ((0.15, 0.45, 0.75) if rng.random() < 0.5 else (0.85, 0.3, 0.15))
    if R1[0] - 300 < x < R1[1] + 300 and R1[2] - 300 < y < R1[3] + 300:
        if bus: mbp.stamp(T_BUS2, (x, y, z + 0.02), a, 1.0, (*col, rng.random())); ncar += 1; continue
        k_ = rng.random(); taxi = k_ < 0.14
        if k_ > 0.93: mbp.stamp(T_TRUCK if (major and k_ > 0.97) else T_VAN, (x, y, z + 0.02), a, 1.0, (*((0.90, 0.90, 0.88) if rng.random() < 0.6 else col), rng.random())); ncar += 1; continue
        if taxi: col = TAXI_COL[rng.integers(0, len(TAXI_COL))]
        mbp.stamp(T_TAXI if taxi else (T_SUV if k_ < 0.45 else T_SEDAN), (x, y, z + 0.02), a, (rng.uniform(0.94, 1.06), 1.0, rng.uniform(0.96, 1.05)), (*col, rng.random())); ncar += 1; continue
    mbp.stamp(T_BUS if bus else (T_CAR if (R1[0] < x < R1[1] and R1[2] < y < R1[3]) else T_CAR_LO), (x, y, z + 0.02), a, 1.0 if bus else (rng.uniform(0.92, 1.1), 1.0, rng.uniform(0.92, 1.12)), (*col, rng.random())); ncar += 1
nx_ = 0
for w, sp, sgn, hw, zc in xings:
    xy = w["xy"]; seg = xy[1:] - xy[:-1]; sl = np.hypot(seg[:, 0], seg[:, 1]); s_ = np.concatenate([[0], np.cumsum(sl)])
    def at2(q):
        k = min(max(np.searchsorted(s_, q) - 1, 0), len(xy) - 2); f = (q - s_[k]) / max(sl[k], 1e-6); return xy[k] + seg[k] * f, seg[k] / max(sl[k], 1e-6)
    p0, t = at2(sp - 2.0); p1, _ = at2(sp + 2.0)
    if in_water(p0[0], p0[1]): continue
    ribbon(mb, np.array([p0, p1]), zc + 0.035, hw - 0.5, ZEBRA, (1, 1, 1, 0)); nx_ += 1
    ps, _ = at2(sp + sgn * 3.6); pe, _ = at2(sp + sgn * 4.0); ribbon(mb, np.array([ps, pe]) if sgn > 0 else np.array([pe, ps]), zc + 0.035, hw - 0.5, ZEBRA, (0, 0, 0, 0))     # 停止线（Tint R=0 表示实线）
    n_ = np.array([-t[1], t[0]]); a = math.atan2(t[1], t[0]); q = p0 + n_ * (-sgn) * (hw + 0.9) + t * sgn * 5.0
    if not near_cam(q[0], q[1], 6.0) and not on_road(q[0], q[1]): mbp.stamp(T_SIG[int(rng.random() < 0.5)], (q[0], q[1], 0.2), a + (math.pi / 2 if sgn > 0 else -math.pi / 2), 1.0, (1, 1, 1, 0))
CLOTH_COL = [(0.85, 0.85, 0.85), (0.08, 0.08, 0.10), (0.15, 0.25, 0.5), (0.6, 0.1, 0.12), (0.75, 0.65, 0.45), (0.2, 0.4, 0.3), (0.9, 0.75, 0.2), (0.45, 0.45, 0.5), (0.85, 0.45, 0.55), (0.25, 0.2, 0.18)]
nped = 0
close20=[tpl(person(j,True)) for j in range(3)]
occupied20=[]
for x, y, a in ped_pts:
    if in_water(x, y) or near_cam(x, y, 3.0) or on_road(x, y): continue
    # Keep old RNG order elsewhere. Constrain passersby to clear walking lanes.
    u20,v20=np.array([[-56.9,-18],[18,-56.9]])@np.array([x+1637.5,y-62])/math.hypot(56.9,18)
    if 0<u20<59 and abs(v20)<8.3:
        if u20<9: u20,v20=14.1,-1.59
        v20=np.clip(v20,-2.86,3.55)
        for k20 in range(30):
            if all(math.hypot(u20-X,v20-Y)>.86 for X,Y in occupied20): break
            v20+=.94
            if v20>3.55: v20=-2.78
        x,y=np.array([-1637.5,62])+np.array([[-56.9,18],[-18,-56.9]])@np.array([u20,v20])/math.hypot(56.9,18)
        occupied20.append((u20,v20))
    hgt = rng.uniform(0.90, 1.08); nped += 1; k_ = 2 if rng.random() < 0.25 else int(rng.integers(0, 2))
    mbp.stamp((close20 if 0<u20<60 and abs(v20)<8.3 else T_PERSON)[k_], (x, y, .23 if 0<u20<60 and abs(v20)<8.3 else .2), a + (math.pi if rng.random() < 0.5 else 0.0), (hgt, hgt * rng.uniform(0.9, 1.1), hgt), (*CLOTH_COL[rng.integers(0, 10)], rng.random()))
# Pairs and trios; leave centre free for the established camera path.
r20=np.random.default_rng(201)
for u20,v20 in [(17,-2.1),(25,2.7),(31,-2.4),(41,1.95),(49,-1.9),(56,2.2)]:
    for k20 in range(3):
        du=u20+r20.uniform(-.49,.49);dv=v20+(k20-1)*.79
        if any(math.hypot(du-x,dv-y)<.65 for x,y in occupied20): continue
        x,y=np.array([-1637.5,62])+np.array([[-56.9,18],[-18,-56.9]])@np.array([du,dv])/math.hypot(56.9,18)
        occupied20.append((du,dv))
        h20=r20.uniform(.87,1.06)
        mbp.stamp(close20[r20.integers(3)],(x,y,.23),.31+(math.pi if v20<0 else 0)+r20.uniform(-.36,.36),(h20,h20,h20),(*CLOTH_COL[r20.integers(10)],r20.random()))
        nped+=1
# 树：二圈里的树换成有树干、树冠不规则的；一圈里的更细
txy = d["tXY"]; tr = d["tR"]; tc = d["tC"]; m2 = inr(txy, R2); m1 = inr(txy, R1, 60); m15 = inr(txy, R1, 500); ntree = 0
for i in np.nonzero(m2)[0]:
    x, y = txy[i]
    if near_cam(x, y, 11.0): continue
    h = float(tr[i]) * 2.6 * rng.uniform(0.85, 1.25); col = np.clip(tc[i] * np.array([0.50, 0.72, 0.42]) * rng.uniform(0.75, 1.15), 0, 1)
    if m1[i] or near_cam(x, y, 60.0):                                      # 一圈和镜头附近：三种树形，大小、胖瘦、颜色都随机
        k_ = rng.random(); kind = "plane" if k_ < 0.68 else ("conifer" if k_ < 0.80 else "column"); hh = h * (1.0 if kind == "plane" else rng.uniform(1.05, 1.4)); wd = h * rng.uniform(0.85, 1.25) * (1.0 if kind == "plane" else 0.8)
        cc = np.clip(np.asarray(col) * rng.uniform(0.8, 1.2) + (np.array([0.10, 0.06, -0.02]) * rng.random() if kind == "column" else 0), 0, 1)
        mbp.stamp((lambda L_: L_[rng.integers(0, len(L_))])((T_HERO if near_cam(x, y, 90.0) else T_MID)[kind]), (x, y, 0.1), rng.uniform(0, 6.28), (wd, wd, hh), (*cc, rng.random())); ntree += 1; continue
    mbp.stamp(T_TREE0[rng.integers(0, 4)] if near_cam(x, y, 60.0) else T_TREE1[rng.integers(0, 5)] if m1[i] else (T_TREE15 if m15[i] else T_TREE2)[rng.integers(0, 4)], (x, y, 0.1), rng.uniform(0, 6.28), (h, h, h * rng.uniform(0.9, 1.3)), (*col, rng.random())); ntree += 1
# 船：在够宽的水面上随机放，朝向取「往前往后都最通畅」的方向
from scipy.ndimage import distance_transform_edt
DT = distance_transform_edt(WATER) * WS; cand = np.argwhere(DT > 70); boats = []
rng.shuffle(cand)
for r, c in cand:
    x, y = wx0 + c * WS, wy1 - r * WS
    if not (R2[0] < x < R2[1] and R2[2] < y < R2[3]) or any(math.hypot(x - bx, y - by) < 170 for bx, by, _, _ in boats): continue
    best = (0, 0)
    for a in np.arange(0, math.pi, math.pi / 16):
        n = 0
        for sgn in (1, -1):
            k = 1
            while k < 200 and in_water(x + sgn * k * 8 * math.cos(a), y + sgn * k * 8 * math.sin(a)): k += 1
            n += k
        if n > best[0]: best = (n, a)
    kind = ("cruise", "ferry", "barge")[rng.choice(3, p=[0.4, 0.3, 0.3])]; boats.append((x, y, best[1] + (math.pi if rng.random() < 0.5 else 0), kind))
    if len(boats) >= 26: break
for x, y, a, kind in boats:
    mbp.stamp(T_BOAT[kind], (x, y, 0.0), a, (1.42,1.25,1.18) if kind=="barge" else 1.0, (*((1.0, 0.55, 0.2) if rng.random() < 0.5 else (0.3, 0.7, 1.0)), rng.random()))
    wake=np.random.default_rng(int(abs(x*233+y*97)))
    aft,beam={"barge":(42,6.2),"cruise":(17,3.2),"ferry":(11,2.7)}[kind]
    axis=np.array([math.cos(a),math.sin(a)])
    perp=np.array([-axis[1],axis[0]])
    for side in [-1,0,1]:
        for k in range(54):
            t=k/54
            if wake.random()<t*.74: continue
            pt=np.array([x,y])-axis*(aft+k*1.45)+perp*(side*(beam+t*15)+wake.normal(0,.42+1.5*t))
            if not in_water(*pt): break
            size=(1-t)*(.62 if side else 1.2)*wake.uniform(.35,1.2)
            mbp.box((*pt,.638+.006*side),(wake.uniform(.45,1.85),size,.006),a-side*.21+wake.uniform(-.22,.22),21)

out = {f"road_{k}": v for k, v in mb.arrays().items()}; out.update({f"prop_{k}": v for k, v in mbp.arrays().items()})
out["lights"] = np.asarray(lights, np.float32).reshape(-1, 3)
# ---------------------------------------------------------------- 楼与楼之间的空地：花坛、停车、广场灯、长凳、小树（只在一圈里）
def planter(m):
    m.box((0, 0, 0.25), (1.6, 0.6, 0.25), 0, PILLAR)
    for xx in (-0.8, 0.1, 0.9): v, f = ico(1); v = v * (1 + np.random.default_rng(int(xx * 10) + 27).normal(0, 0.12, (len(v), 1))); m.add(v * [0.55, 0.5, 0.4] + [xx, 0, 0.75], f.astype(np.int32), LEAF_FAR, True)
def plaza_lamp(m):
    m.cyl((0, 0, 0), (0, 0, 3.6), 0.06, 0.05, n=6, mat=POLE, caps=False); v, f = ico(1); m.add(v * 0.22 + [0, 0, 3.75], f.astype(np.int32), LAMP, True)
def bench(m):
    m.box((0, 0, 0.42), (0.9, 0.22, 0.04), 0, TRUNK); m.box((0, 0.2, 0.7), (0.9, 0.03, 0.18), 0, TRUNK)
    for xx in (-0.7, 0.7): m.box((xx, 0, 0.2), (0.04, 0.2, 0.2), 0, POLE)
def bollard(m):
    for xx in (-3, -1.5, 0, 1.5, 3): m.cyl((xx, 0, 0), (xx, 0, 0.8), 0.09, n=6, mat=POLE)
T_PLANT = tpl(planter); T_PLAMP = tpl(plaza_lamp); T_BENCH = tpl(bench); T_BOLL = tpl(bollard)
nyard = dict(planter=0, lamp=0, bench=0, parked=0, tree=0, bollard=0)
_fp = ROOT/"assets3d/core_foot.npz"
if _fp.exists():
    from scipy import ndimage as _ndi
    _F = np.load(_fp); _im = Image.new("L", (RW, RH), 0); _dr = ImageDraw.Draw(_im); _o = 0
    for _n in _F["n"]: _dr.polygon([((float(x_) - wx0) / RS, (wy1 - float(y_)) / RS) for x_, y_ in _F["pts"][_o:_o + _n]], fill=255); _o += int(_n)
    BLD = np.array(_im) > 0; dB = _ndi.distance_transform_edt(~BLD) * RS; dR = _ndi.distance_transform_edt(~ROADM) * RS
    _tim = Image.new("L", (RW, RH), 0); _td = ImageDraw.Draw(_tim)
    for (tx_, ty_) in txy[m15]: _td.ellipse([((tx_ - wx0) / RS - 3), ((wy1 - ty_) / RS - 3), ((tx_ - wx0) / RS + 3), ((wy1 - ty_) / RS + 3)], fill=255)
    TREEM = np.array(_tim) > 0; rg = np.random.default_rng(77)
    def _free(x, y, need_b=2.5, need_r=6.0):
        c = int((x - wx0) / RS); r = int((wy1 - y) / RS)
        return 0 <= r < RH and 0 <= c < RW and dB[r, c] > need_b and dR[r, c] > need_r and not TREEM[r, c] and not in_water(x, y)
    for gx in np.arange(R1[0] - 60, R1[1] + 60, 9.0):
        for gy in np.arange(R1[2] - 60, R1[3] + 60, 9.0):
            x = gx + rg.uniform(-3, 3); y = gy + rg.uniform(-3, 3)
            if not _free(x, y) or near_cam(x, y, 5.0): continue
            c = int((x - wx0) / RS); r = int((wy1 - y) / RS); db = dB[r, c]; k = rg.random(); a = rg.uniform(0, math.pi)
            if db > 60: continue                                          # 离楼太远的大片空地多半是绿地、江滩，不摆
            if k < 0.20: mbp.stamp(T_PLANT, (x, y, 0.05), a, rg.uniform(0.8, 1.5), (*np.clip(np.array([0.16, 0.30, 0.12]) * rg.uniform(0.7, 1.2), 0, 1), rg.random())); nyard["planter"] += 1
            elif k < 0.32: mbp.stamp(T_PLAMP, (x, y, 0.05), 0, 1.0, (1, 1, 1, 0)); nyard["lamp"] += 1
            elif k < 0.40: mbp.stamp(T_BENCH, (x, y, 0.05), a, 1.0, (1, 1, 1, 0)); nyard["bench"] += 1
            elif k < 0.50: h_ = rg.uniform(4.5, 8.0); mbp.stamp(T_MID["plane"][rg.integers(0, 3)], (x, y, 0.05), a, (h_, h_, h_ * rg.uniform(0.9, 1.2)), (*np.clip(np.array([0.20, 0.36, 0.14]) * rg.uniform(0.75, 1.15), 0, 1), rg.random())); nyard["tree"] += 1
            elif k < 0.54 and db < 9: mbp.stamp(T_BOLL, (x, y, 0.05), a, 1.0, (1, 1, 1, 0)); nyard["bollard"] += 1
            elif k < 0.62 and db > 7:                                     # 一排停着的车
                m_ = int(rg.integers(3, 8)); ca, sa = math.cos(a), math.sin(a)
                for j in range(m_):
                    px, py = x + ca * 2.7 * (j - m_ / 2), y + sa * 2.7 * (j - m_ / 2)
                    if not _free(px, py, 3.0, 5.0) or rg.random() < 0.25: continue
                    kk = rg.random(); mbp.stamp(T_SUV if kk < 0.35 else (T_VAN if kk > 0.92 else T_SEDAN), (px, py, 0.03), a + math.pi / 2 + (math.pi if rg.random() < 0.3 else 0), (rg.uniform(0.95, 1.05), 1.0, rg.uniform(0.97, 1.04)), (*CAR_COL[rg.integers(0, 9)], rg.random())); nyard["parked"] += 1
    out.update({f"prop_{k}": v for k, v in mbp.arrays().items()})
print("[空地]", nyard)
np.savez_compressed(ROOT/"assets3d/streets.npz", **out)
st = dict(crosswalks=nx_, people=nped, real_lights=len(lights), bus_stops=nstop, roads=nroad, road_km=round(total_len / 1000, 1), lamps=len(lamp_pts), cars=ncar, trees=ntree, boats=len(boats), pillars=len(pillars), tris_road=mb.tris(), tris_props=mbp.tris())
(ROOT/"assets3d/streets.json").write_text(json.dumps(st, ensure_ascii=False, indent=1)); print("[街道]", st, f"{time.time()-t0:.1f}s")
