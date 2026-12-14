"""上海中心大厦（632 米）。原点 = 塔心落地点。
外形：圆角三角形外幕墙，一个角上有一道 V 形凹槽；从下到上顺时针转 120°，同时按指数收到底部的约 55%。
每层玻璃是直上直下的，层与层之间错一个小台阶（真实的阶梯式幕墙）；每个分区之间有一圈深色设备层。
朝向和分段依据 OSM 的分区轮廓（ODbL）。"""
import math
import numpy as np
from .common import MB, pbr, facade

NAME = "上海中心大厦"
H = 632.0; FL = 4.5; ROOF = 580.5; N = 240
NU_TOP, TWIST = 112.0, 120.0                      # 凹槽在塔顶朝哪（度，东为 0 逆时针），全高一共转多少
A3, A6, DN, WN = 0.15, 0.02, 0.20, math.radians(13.5)
ZB = (37, 99, 173, 240, 314, 393, 465, 540, 580)  # 各分区之间设备层的大致标高
TH = np.arange(N) * 2 * np.pi / N; DNOTCH = np.minimum(TH, 2 * np.pi - TH)

def ztop():
    deg = np.degrees(TH); t = ((deg - 35.0) % 360.0) / 325.0; z = H - 47.0 * np.clip(t, 0, 1)
    ramp = (deg > 20) & (deg < 35); z[ramp] = 584.0 + (H - 584.0) * (deg[ramp] - 20) / 15.0
    z[np.degrees(DNOTCH) <= 20.0] = 584.0; return z
ZTOP = ztop()

def ring(z, zs=None, inset=0.0):
    zs = z if zs is None else zs
    r = 51.0 * math.exp(-0.6 * zs / H) * (1 + A3 * np.cos(3 * TH) + A6 * np.cos(6 * TH)) / (1 + A3 + A6)
    r = r * (1 - DN * np.clip(1 - DNOTCH / WN, 0, 1)) - inset
    a = TH + math.radians(NU_TOP + TWIST * (1 - zs / H)); zz = np.minimum(z, ZTOP) if z > ROOF else np.full(N, z)
    return np.column_stack([r * np.cos(a), r * np.sin(a), zz])

def ccw(poly):
    p = np.asarray(poly, float); x, y = p[:, 0], p[:, 1]
    return p if (x * np.roll(y, -1) - np.roll(x, -1) * y).sum() > 0 else p[::-1]

POD_A = [(-59, -14), (-64, -12), (-67, -8), (-68, -4), (-79, -2), (-108, 2), (-106, 45), (-103, 50), (-82, 56), (-70, 56), (-47, 56), (-15, 53), (-10, 52), (-3, 51), (-8, 48), (-21, 37), (-39, 16), (-45, 6), (-52, -6)]
POD_B = [(-99, -14), (-101, -22), (-102, -30), (-101, -41), (-97, -51), (-91, -60), (-84, -67), (-79, -69), (-75, -60), (-82, -55), (-87, -48), (-90, -40), (-91, -31), (-90, -23), (-88, -16)]
POD_C = [(12, 51), (19, 42), (29, 30), (37, 15), (44, 16), (49, 18), (52, 24), (50, 32), (47, 39), (41, 43), (34, 47), (20, 49)]
CLEAR = [POD_A, POD_B, POD_C]

def build(col):
    glass = facade("上海中心_幕墙", glass=(0.17, 0.27, 0.36), frame=(0.58, 0.64, 0.70), du=2.2, dv=FL, fu=0.045, fv=0.11, lit=(0.86, 0.93, 1.0), lit2=(1.0, 0.86, 0.62), lit_frac=0.16, lit_strength=1.3, g_rough=0.08, vary=0.25)
    atrium = facade("上海中心_空中大堂", glass=(0.20, 0.30, 0.38), frame=(0.58, 0.64, 0.70), du=2.2, dv=FL, fu=0.045, fv=0.11, lit=(0.9, 0.95, 1.0), lit_frac=0.5, lit_strength=1.2, glow=0.30, glow_col=(0.55, 0.75, 1.0), g_rough=0.08, dusk_lit=0.6)
    belt = pbr("上海中心_设备层", (0.10, 0.12, 0.14), 0.35, 0.8, emit=(0.6, 0.8, 1.0), e_night=0.5)
    inner = facade("上海中心_塔冠内侧", glass=(0.30, 0.33, 0.36), frame=(0.62, 0.64, 0.66), du=3.0, dv=FL, fu=0.10, fv=0.12, g_metal=0.6, g_rough=0.35, lit_frac=0.0, glow=0.5, glow_col=(0.8, 0.9, 1.0))
    led = pbr("上海中心_灯带", (0.25, 0.30, 0.35), 0.2, 0.9, emit=(0.82, 0.92, 1.0), e_night=3.0, e_day=0.0)
    steel = pbr("上海中心_钢", (0.42, 0.44, 0.47), 0.4, 0.85, emit=(0.8, 0.9, 1.0), e_night=0.6)
    pod = facade("上海中心_裙楼", glass=(0.10, 0.16, 0.20), frame=(0.66, 0.64, 0.60), du=3.0, dv=6.4, fu=0.16, fv=0.18, f_metal=0.0, f_rough=0.7, lit_frac=0.5, lit_strength=1.2, dusk_lit=0.6)
    roof = pbr("上海中心_裙楼屋面", (0.30, 0.33, 0.30), 0.8)
    mats = [glass, atrium, belt, inner, led, steel, pod, roof]; G, AT, BELT, INNER, LED, STEEL, POD, PROOF = range(8)
    objs = []
    K = int(math.ceil(H / FL)); kind = []
    for k in range(K):
        zc = k * FL + FL / 2; db = min(zc - zb for zb in ZB if zc - zb > -FL) if any(zc - zb > -FL for zb in ZB) else 99
        kind.append(BELT if abs(db) < FL * 0.5 else (AT if FL <= db < FL * 4 else G))
    mb = MB(); k = 0
    while k < K:
        e = k
        while e < K and kind[e] == kind[k]: e += 1
        ins = 1.0 if kind[k] == BELT else 0.0; R = []
        for f in range(k, e): R += [ring(f * FL, inset=ins), ring((f + 1) * FL, f * FL, inset=ins)]
        if e < K: R.append(ring(e * FL, inset=1.0 if kind[e] == BELT else 0.0))
        mb.grid(np.stack(R), kind[k], smooth=False); k = e
    objs.append(mb.to_obj(f"{NAME}_外幕墙", mats, col))

    # 塔冠：内侧一层、顶沿一圈灯、屋面和中间的机房筒
    mb = MB(); zs = [ROOF] + [z for z in np.arange(math.ceil(ROOF / FL) * FL, H + FL, FL)]
    mb.grid(np.stack([ring(z, inset=1.6) for z in zs]), INNER, flip=True)
    top_o = ring(H + 5); top_i = ring(H + 5, inset=1.6); mb.grid(np.stack([top_o, top_i]), LED)
    mb.cap(ring(ROOF, inset=1.6), STEEL)
    mb.revolve([(17, ROOF), (17, ROOF + 9), (11, ROOF + 12), (11, ROOF + 22), (0.01, ROOF + 26)], 48, mat=STEEL, smooth=False)
    objs.append(mb.to_obj(f"{NAME}_塔冠", mats, col))

    # 凹槽两侧的竖向灯带
    mb = MB(); j0 = int(round(math.degrees(WN) / 1.5))
    for s in (1, -1):
        P = []
        for f in range(K + 1):
            r = ring(min(f * FL, 583.0), inset=-0.35); P.append(np.stack([r[(s * j0) % N], r[(s * (j0 + 1)) % N]]))
        mb.grid(np.stack(P), LED, closed=False)
    objs.append(mb.to_obj(f"{NAME}_灯带", mats, col))

    # 裙楼
    mb = MB()
    for poly, h in ((POD_A, 32.0), (POD_B, 14.0), (POD_C, 22.0)):
        p = ccw(poly); mb.prism(p, 0, h, POD, mat_top=PROOF)
        c = p.mean(0); mb.prism((p - c) * 1.012 + c, h, h + 1.4, STEEL, mat_top=PROOF)
    objs.append(mb.to_obj(f"{NAME}_裙楼", mats, col))
    return objs
