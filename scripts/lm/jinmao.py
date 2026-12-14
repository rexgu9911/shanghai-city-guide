"""金茂大厦（420.5 米，88 层）。原点 = 塔心落地点，正南正北摆放（OSM 轮廓）。
外形：方形平面四面各凸出一道中间开间；塔身按 16、14、12、10、8、7、6、5、4、3、2、1 层分成 12 段，一段比一段短、一段比一段收，
每段顶上有一圈向外挑的金属檐，像密檐塔；88 层以上是层层叠叠的塔冠和塔尖。"""
import math
import numpy as np
from .common import MB, pbr, facade, scale_poly

NAME = "金茂大厦"
W0 = 27.0; FL = 3.865
SEGS = (16, 14, 12, 10, 8, 7, 6, 5, 4, 3, 2, 1)
SCALE = (1.0, 0.985, 0.965, 0.94, 0.91, 0.875, 0.835, 0.79, 0.735, 0.67, 0.60, 0.52)
PODIUM = [(-86, -58), (-90, 71), (-87, 81), (-74, 82), (-60, 75), (-46, 66), (-43, 9), (-43, -9), (-41, -63)]
CLEAR = [PODIUM]

def plan(w, c, p=None):
    b = w / 3.0; p = 0.15 * w if p is None else p; q = w - c
    return np.array([(w, -b), (w + p, -b), (w + p, b), (w, b), (w, q), (q, q), (q, w), (b, w), (b, w + p), (-b, w + p), (-b, w), (-q, w), (-q, q), (-w, q),
                     (-w, b), (-w - p, b), (-w - p, -b), (-w, -b), (-w, -q), (-q, -q), (-q, -w), (-b, -w), (-b, -w - p), (b, -w - p), (b, -w), (q, -w), (q, -q), (w, -q)], float)

def ring(poly, z): return np.column_stack([poly, np.full(len(poly), z)])

def build(col):
    fac = facade("金茂_幕墙", glass=(0.07, 0.09, 0.11), frame=(0.66, 0.67, 0.66), du=0.8, dv=FL, fu=0.34, fv=0.20, lit=(1.0, 0.80, 0.50), lit2=(1.0, 0.90, 0.72), lit_frac=0.22, lit_strength=1.4,
                 glow=0.05, glow_col=(1.0, 0.75, 0.42), f_rough=0.30, f_metal=0.95, bump=0.45, vary=0.3)
    eave = facade("金茂_挑檐", glass=(0.30, 0.31, 0.31), frame=(0.80, 0.80, 0.78), du=0.5, dv=1.2, fu=0.45, fv=0.3, lit_frac=0.0, glow=0.55, glow_col=(1.0, 0.74, 0.40), g_metal=0.9, g_rough=0.3, f_rough=0.25, f_metal=1.0)
    crown = facade("金茂_塔冠", glass=(0.20, 0.20, 0.19), frame=(0.82, 0.82, 0.80), du=0.6, dv=1.6, fu=0.4, fv=0.25, lit_frac=0.0, glow=0.9, glow_col=(1.0, 0.82, 0.55), g_metal=0.9, f_metal=1.0, f_rough=0.25)
    steel = pbr("金茂_不锈钢", (0.78, 0.78, 0.77), 0.25, 1.0, emit=(1.0, 0.9, 0.7), e_night=1.0)
    ledge = pbr("金茂_台面", (0.36, 0.37, 0.37), 0.5, 0.6)
    pod = facade("金茂_裙楼", glass=(0.09, 0.12, 0.14), frame=(0.58, 0.57, 0.55), du=3.0, dv=5.5, fu=0.22, fv=0.24, f_metal=0.2, f_rough=0.55, lit_frac=0.45, lit_strength=1.2, dusk_lit=0.6)
    roof = pbr("金茂_裙楼屋面", (0.17, 0.175, 0.18), 0.88, 0.0)   # 深色哑光屋面：原来的浅色金属面在黄昏整块反白
    mats = [fac, eave, crown, steel, ledge, pod, roof]; FAC, EAVE, CROWN, STEEL, LEDGE, POD, ROOF = range(7)
    objs = []; mb = MB(); z = 0.0
    def tier(w, c, z0, z1, body, top, eh=2.4, fl=1.0, p=None):
        poly = plan(w, c, p); out = scale_poly(poly, (w + fl) / w)
        mb.grid(np.stack([ring(poly, z0), ring(poly, z1 - eh)]), body); mb.grid(np.stack([ring(poly, z1 - eh), ring(out, z1), ring(out, z1 + 0.5)]), top); mb.cap(ring(out, z1 + 0.5), LEDGE)
    for n, s in zip(SEGS, SCALE):
        w = W0 * s; h = n * FL; tier(w, 0.9 + (1 - s) * 9.0, z, z + h, FAC, EAVE, eh=min(2.8, h * 0.5), fl=1.1 + (1 - s) * 1.2); z += h
    objs.append(mb.to_obj(f"{NAME}_塔身", mats, col)); roof_z = z
    # 塔冠：越来越小的几层，平面收成十字
    mb = MB(); ws = (0.46, 0.40, 0.34, 0.285, 0.235, 0.19, 0.15, 0.115); hs = (6.5, 6.0, 5.5, 5.0, 4.8, 4.5, 4.2, 4.0)
    for s, h in zip(ws, hs):
        w = W0 * s; tier(w, w * 0.38, z, z + h, CROWN, CROWN, eh=h * 0.45, fl=w * 0.16, p=w * 0.10); z += h
    mb.revolve([(2.4, z), (1.5, z + 12), (0.9, z + 24)], 8, mat=STEEL, smooth=False); mb.sphere((0, 0, z + 25.2), 1.5, 16, 8, mat=STEEL)
    mb.cyl((0, 0, z + 26), (0, 0, 420.5), 0.45, 0.12, n=8, mat=STEEL)
    objs.append(mb.to_obj(f"{NAME}_塔冠", mats, col))
    # 裙楼（西侧）和另外三面的入口雨棚
    mb = MB(); p = np.array(PODIUM, float)
    mb.prism(p, 0, 31.0, POD, mat_top=ROOF); c = p.mean(0); mb.prism((p - c) * 1.015 + c, 31.0, 33.0, ROOF, mat_top=ROOF)
    _r = np.random.default_rng(5); _lo, _hi = p.min(0), p.max(0)                                  # 裙楼屋顶上的设备、天窗
    for _ in range(26):
        q = c + (np.array([_r.uniform(_lo[0], _hi[0]), _r.uniform(_lo[1], _hi[1])]) - c) * 0.72
        if _r.random() < 0.3: mb.box((q[0], q[1], 33.25), (_r.uniform(3, 6), _r.uniform(1.5, 3), 0.25), 0, FAC)
        else: mb.box((q[0], q[1], 33.0 + 0.9), (_r.uniform(1.2, 3.2), _r.uniform(1.0, 2.2), 0.9), 0, LEDGE)
    for a in (0, 1, 3):
        ca, sa = math.cos(a * math.pi / 2), math.sin(a * math.pi / 2); cx, cy = 39.0 * ca, 39.0 * sa
        mb.box((cx, cy, 4.5), (8.5, 9.0, 4.5), a * math.pi / 2, POD)
        mb.cyl((cx - 8.5 * ca, cy - 8.5 * sa, 9.0), (cx + 8.5 * ca, cy + 8.5 * sa, 9.0), 9.0, n=24, mat=ROOF)
    objs.append(mb.to_obj(f"{NAME}_裙楼", mats, col))
    return objs
