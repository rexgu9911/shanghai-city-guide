"""上海环球金融中心（492 米）。原点 = 塔心落地点。
外形：58 米见方的方柱，被两道大弧面从一对对角削薄，到顶收成一条沿另一条对角线的棱；顶部开一个上宽下窄的梯形洞。
方位依据 OSM 轮廓（方形转了约 4.8°，顶棱走东北—西南）。"""
import math
import numpy as np
from .common import MB, pbr, facade

NAME = "上海环球金融中心"
A = 29.0; ROT = math.radians(4.8); S = A * math.sqrt(2); H = 492.0; FL = 4.2
Z_HOLE0, Z_HOLE1 = 430.0, 470.0; H0, H1 = 17.5, 25.0        # 梯形洞：下沿/上沿标高，下沿/上沿的半宽
RARC = (35.0 ** 2 + 470.0 ** 2) / (2 * 35.0)
D1 = np.array([math.cos(ROT + math.pi / 4), math.sin(ROT + math.pi / 4)]); D2 = np.array([-D1[1], D1[0]])

def w(z):
    return S - (RARC - math.sqrt(RARC ** 2 - z ** 2)) if z <= 470 else 6.0 + (1.2 - 6.0) * (z - 470) / (H - 470)

def st(pts, z):
    p = np.asarray(pts, float); xy = p[:, :1] * D1 + p[:, 1:2] * D2; return np.column_stack([xy, np.full(len(p), z)])

def hexring(z, sub=12):
    ww = w(z); c = [(S, 0), (S - ww, ww), (-(S - ww), ww), (-S, 0), (-(S - ww), -ww), (S - ww, -ww)]; pts = []
    for i in range(6):
        a = np.array(c[i]); b = np.array(c[(i + 1) % 6])
        for t in np.arange(sub) / sub: pts.append(a + (b - a) * t)
    return st(pts, z)

def build(col):
    glass = facade("环球_幕墙", glass=(0.20, 0.29, 0.36), frame=(0.66, 0.70, 0.74), du=1.6, dv=FL, fu=0.035, fv=0.20, lit=(0.92, 0.95, 1.0), lit2=(1.0, 0.88, 0.66), lit_frac=0.16, lit_strength=1.3, g_rough=0.07, vary=0.22, bump=0.35)
    mech = pbr("环球_设备层", (0.13, 0.16, 0.19), 0.25, 0.9)
    stone = facade("环球_基座石材", glass=(0.08, 0.10, 0.12), frame=(0.50, 0.50, 0.49), du=4.2, dv=7.0, fu=0.35, fv=0.25, f_metal=0.0, f_rough=0.7, lit_frac=0.5, lit_strength=1.2, dusk_lit=0.6)
    deck = facade("环球_观光厅", glass=(0.14, 0.20, 0.25), frame=(0.7, 0.72, 0.75), du=1.6, dv=FL, fu=0.05, fv=0.12, lit=(0.9, 0.95, 1.0), lit_frac=0.7, lit_strength=1.4, glow=0.25, glow_col=(0.7, 0.85, 1.0), dusk_lit=0.7)
    led = pbr("环球_洞口灯", (0.85, 0.9, 0.95), 0.3, 0.3, emit=(0.75, 0.88, 1.0), e_night=3.0)
    metal = pbr("环球_金属板", (0.62, 0.64, 0.66), 0.35, 0.9)
    mats = [glass, mech, stone, deck, led, metal]; G, MECH, STONE, DECK, LED, METAL = range(6)
    objs = []; mb = MB()
    zs = list(np.arange(0, Z_HOLE0 - 2, FL)) + [Z_HOLE0]; kinds = []
    for i in range(len(zs) - 1):
        kinds.append(STONE if i < 5 else (MECH if (i - 6) % 12 == 0 and i > 6 else (DECK if zs[i] > 418 else G)))
    i = 0
    while i < len(kinds):
        e = i
        while e < len(kinds) and kinds[e] == kinds[i]: e += 1
        mb.grid(np.stack([hexring(z) for z in zs[i:e + 1]]), kinds[i], smooth=False); i = e
    mb.cap(hexring(Z_HOLE0), METAL)
    # 洞两侧的两根立柱
    for sgn in (1, -1):
        R = []
        for z in np.arange(Z_HOLE0, Z_HOLE1 + 0.1, 4.0):
            ww = w(z); h = H0 + (H1 - H0) * (z - Z_HOLE0) / (Z_HOLE1 - Z_HOLE0)
            R.append(st(np.array([(h, -ww), (S - ww, -ww), (S, 0), (S - ww, ww), (h, ww)]) * sgn, z))
        mb.grid(np.stack(R), G, smooth=False)
    # 洞上面的横梁（100 层观光天阁）和屋脊
    zb = [Z_HOLE1, 474.5, 479.0, 484.0, 488.5, H]
    mb.grid(np.stack([hexring(z, 4) for z in zb[:3]]), DECK, smooth=False); mb.grid(np.stack([hexring(z, 4) for z in zb[2:]]), G, smooth=False)
    mb.cap(hexring(Z_HOLE1, 4), METAL, flip=True); mb.cap(hexring(H, 4), METAL)
    objs.append(mb.to_obj(f"{NAME}_塔身", mats, col))
    # 洞口四条边的灯
    mb = MB()
    for sgn in (1, -1):
        w0, w1 = w(Z_HOLE0) + 0.25, w(Z_HOLE1) + 0.25
        a0, a1 = st([(-H0, sgn * w0)], Z_HOLE0)[0], st([(H0, sgn * w0)], Z_HOLE0)[0]; b0, b1 = st([(-H1, sgn * w1)], Z_HOLE1)[0], st([(H1, sgn * w1)], Z_HOLE1)[0]
        for p, q in ((a0, a1), (b0, b1), (a0, b0), (a1, b1)): mb.cyl(p, q, 0.45, n=8, mat=LED)
    objs.append(mb.to_obj(f"{NAME}_洞口灯", mats, col))
    return objs

CLEAR = []
