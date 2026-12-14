"""东方明珠广播电视塔（468 米）。原点 = 塔的中轴落地点，X 东 Y 北。
尺寸依据：OSM 上的分段 3D 标注（立柱、斜撑、球体的标高和直径，ODbL）+ 公开资料。"""
import math
import numpy as np
from .common import MB, pbr, facade, lattice, concrete, circle

NAME = "东方明珠"
A0 = math.radians(11.0)            # 三根立柱的方位：11°、131°、251°；斜撑在它们之间：71°、191°、311°
COL_R, COL_D = 4.5, 9.2            # 立柱半径、柱心到中轴的距离
LOW_C, LOW_R = 93.0, 25.0          # 下球体：球心标高、半径
UP_C, UP_R = 272.5, 22.5           # 上球体
SMALL_Z = (140.0, 162.0, 184.0, 206.0, 228.0); SMALL_R = 6.0     # 五个小球
CAP_Z = 342.0                      # 太空舱中心

def build(col):
    conc = concrete("明珠_混凝土", (0.70, 0.69, 0.67), joint=4.5, emit=(1.0, 0.72, 0.86), e_night=0.10)
    ball = lattice("明珠_球面", glass=(0.50, 0.09, 0.20), w=0.06, vspan=14.0, led_strength=1.1)
    ball_s = lattice("明珠_小球", glass=(0.52, 0.10, 0.22), w=0.09, led_strength=1.3, vspan=6.0)
    band = facade("明珠_观光窗", glass=(0.06, 0.08, 0.11), frame=(0.74, 0.74, 0.76), du=1.0, dv=1.0, fu=0.10, fv=0.08, lit=(1.0, 0.86, 0.62), lit_frac=0.9, lit_strength=1.6, dusk_lit=0.8, vary=0.2)
    steel = pbr("明珠_钢", (0.72, 0.73, 0.75), 0.35, 0.9, emit=(0.85, 0.9, 1.0), e_night=0.5)
    white = pbr("明珠_塔冠灯", (0.9, 0.9, 0.92), 0.3, 0.2, emit=(0.95, 0.97, 1.0), e_night=2.0, e_day=0.0)
    red = pbr("明珠_航标灯", (0.6, 0.05, 0.05), 0.4, 0.0, emit=(1.0, 0.1, 0.05), e_night=14.0, e_day=0.6)
    base_glass = facade("明珠_塔座玻璃", glass=(0.10, 0.17, 0.22), frame=(0.78, 0.78, 0.78), du=2.4, dv=3.6, fu=0.07, fv=0.10, lit_frac=0.6, lit_strength=1.2, dusk_lit=0.6)
    roof = pbr("明珠_塔座屋面", (0.58, 0.60, 0.60), 0.55, 0.3)
    stone = pbr("明珠_广场石材", (0.55, 0.53, 0.50), 0.85)
    green = pbr("明珠_绿化", (0.10, 0.19, 0.07), 0.95)
    ring = pbr("明珠_光环", (0.8, 0.8, 0.85), 0.3, 0.5, emit=(1.0, 0.55, 0.85), e_night=2.5, e_day=0.0)
    mats = [conc, ball, ball_s, band, steel, white, red, base_glass, roof, stone, green, ring]
    C, BALL, BALLS, BAND, STEEL, WHITE, RED, BGLASS, ROOF, STONE, GREEN, RING = range(12)
    objs = []
    def done(mb, name): objs.append(mb.to_obj(f"{NAME}_{name}", mats, col))

    # --- 广场和塔座：外圈台阶、玻璃环廊、斜屋面、内鼓
    mb = MB()
    mb.revolve([(70, 0.0), (70, 0.5), (66, 0.5), (66, 1.0), (62, 1.0), (62, 1.5), (58.5, 1.5)], 96, mat=STONE, smooth=False)
    mb.revolve([(58.5, 1.5), (58.5, 8.5)], 96, mat=BGLASS, smooth=False)                       # 外环玻璃
    mb.revolve([(59.6, 8.5), (59.6, 9.6), (58.0, 9.6)], 96, mat=STEEL, smooth=False)             # 挑檐
    mb.revolve([(58.0, 9.6), (44.0, 12.0)], 96, mat=GREEN, smooth=False)                        # 屋顶绿化坡
    mb.revolve([(44.0, 12.0), (44.0, 12.8), (30.0, 15.6)], 96, mat=ROOF, smooth=False)
    mb.revolve([(30.0, 15.6), (30.0, 21.0)], 72, mat=BGLASS, smooth=False)                      # 内鼓（大堂）
    mb.revolve([(31.2, 21.0), (31.2, 22.0), (0.01, 24.5)], 72, mat=ROOF, smooth=False)
    for k in range(36):                                                                         # 屋面放射状的肋
        a = k * 2 * np.pi / 36; d = np.array([math.cos(a), math.sin(a), 0]); mb.cyl(d * 58.2 + [0, 0, 9.9], d * 44.2 + [0, 0, 12.3], 0.28, n=6, mat=STEEL)
    done(mb, "塔座")

    # --- 三根立柱 + 三根斜撑
    mb = MB()
    for i in range(3):
        a = A0 + i * 2 * np.pi / 3; cx, cy = COL_D * math.cos(a), COL_D * math.sin(a)
        mb.cyl((cx, cy, 0), (cx, cy, UP_C - 8), COL_R, n=40, mat=C)
        b = a + math.pi / 3; d = np.array([math.cos(b), math.sin(b), 0.0])
        mb.cyl(d * 57.0, d * 5.0 + [0, 0, 92.0], 3.5, n=32, mat=C)
        mb.cyl(d * 57.0 + [0, 0, -1], d * 53.4 + [0, 0, 5.4], 5.2, 4.2, n=32, mat=C)              # 斜撑根部加粗的基座
    for z in np.arange(30.0, 72.0, 20.0):                                                       # 下球体以下，柱间的环梁
        mb.revolve([(COL_D + 1.0, z), (COL_D + 1.0, z + 2.2)], 36, mat=C)
    done(mb, "立柱斜撑")

    # --- 下球体：上下两片球面 + 中间一圈观光窗，外加上下的环形平台
    def big_ball(mb, c, r, nu, half_band):
        lat_b = math.degrees(math.asin(half_band / r)); mcap = 22
        mb.sphere((0, 0, c), r, 96, mcap, mat=BALL, lat0=-90, lat1=-lat_b, ucells=nu, vmode="len", vcells=mcap * 0.5)
        mb.sphere((0, 0, c), r, 96, mcap, mat=BALL, lat0=lat_b, lat1=90, ucells=nu, vmode="len", vcells=mcap * 0.5)
        rb = r * math.cos(math.radians(lat_b))
        mb.revolve([(rb, -half_band), (rb + 0.5, -half_band * 0.5), (rb + 0.6, 0), (rb + 0.5, half_band * 0.5), (rb, half_band)], 96, (0, 0, c), mat=BAND, ucells=96, vmode="len", vcells=4)
        for s in (-1, 1): mb.revolve([(rb + 0.2, s * half_band - 0.35), (rb + 1.0, s * half_band - 0.35), (rb + 1.0, s * half_band + 0.35), (rb + 0.2, s * half_band + 0.35)], 96, (0, 0, c), mat=RING, smooth=False)
    mb = MB(); big_ball(mb, LOW_C, LOW_R, 36, 6.5)
    mb.revolve([(12.5, LOW_C + LOW_R - 4), (14.0, LOW_C + LOW_R - 2.5), (14.0, LOW_C + LOW_R + 5.5), (12.0, LOW_C + LOW_R + 6.5)], 48, mat=STEEL, smooth=False)       # 球顶的过渡平台
    done(mb, "下球体")

    # --- 五个小球（卡在三根柱子中间）
    mb = MB()
    for z in SMALL_Z:
        mb.sphere((0, 0, z), SMALL_R + 4.2, 48, 16, mat=BALLS, ucells=14, vmode="len", vcells=7)
        mb.revolve([(COL_D + COL_R + 0.3, z - 0.5), (COL_D + COL_R + 0.3, z + 0.5)], 36, mat=RING, smooth=False)
    for k in range(3):                                                                          # 塔座上的三个装饰小球（位置按照片估的，资料里没有标高）
        a_ = A0 + math.radians(60 + 120 * k); mb.sphere((math.cos(a_) * 49.0, math.sin(a_) * 49.0, 15.2), 4.2, 32, 12, mat=BALLS, ucells=10, vmode="len", vcells=5)
        mb.cyl((math.cos(a_) * 49.0, math.sin(a_) * 49.0, 10.2), (math.cos(a_) * 49.0, math.sin(a_) * 49.0, 11.6), 2.2, 1.6, n=16, mat=STEEL)
    done(mb, "小球")

    # --- 上球体
    mb = MB(); big_ball(mb, UP_C, UP_R, 32, 5.5)
    mb.revolve([(13.5, UP_C - UP_R - 6), (13.5, UP_C - UP_R + 3)], 48, mat=STEEL)                # 球底的收口
    done(mb, "上球体")

    # --- 球顶以上：单筒、太空舱、天线
    mb = MB(); top = UP_C + UP_R
    mb.revolve([(9.0, top - 3), (9.0, top + 1.5), (5.0, top + 4), (4.5, top + 6), (4.5, CAP_Z - 7)], 40, mat=C)
    for z in np.arange(top + 12, CAP_Z - 10, 9.0): mb.revolve([(4.5, z), (5.1, z), (5.1, z + 0.8), (4.5, z + 0.8)], 40, mat=STEEL, smooth=False)
    done(mb, "上筒")
    mb = MB()
    prof = [(3.0, -7.5), (5.5, -6.2), (7.4, -3.5), (8.0, -1.2)]
    mb.revolve(prof, 48, (0, 0, CAP_Z), mat=BALLS, ucells=16, vmode="len", vcells=3)
    mb.revolve([(8.0, -1.2), (8.2, 0.0), (8.0, 1.2)], 48, (0, 0, CAP_Z), mat=BAND, ucells=48, vmode="len", vcells=2)
    mb.revolve([(8.0, 1.2), (7.4, 3.5), (5.5, 6.2), (3.0, 7.5), (2.6, 9.0)], 48, (0, 0, CAP_Z), mat=BALLS, ucells=16, vmode="len", vcells=3)
    done(mb, "太空舱")
    mb = MB(); z0 = CAP_Z + 8.5
    segs = [(z0, 2.6, 2.6, 385.0), (385.0, 2.1, 2.1, 406.0), (406.0, 1.5, 1.5, 428.0), (428.0, 1.0, 1.0, 446.0), (446.0, 0.6, 0.35, 466.5)]
    for za, ra, rb_, zb in segs:
        mb.cyl((0, 0, za), (0, 0, zb), ra, rb_, n=16, mat=WHITE)
        mb.revolve([(ra, za), (ra + 1.1, za), (ra + 1.1, za + 0.5), (ra, za + 0.5)], 24, mat=STEEL, smooth=False)       # 每段之间的检修平台
    for z in (385.0, 428.0): mb.sphere((0, 0, z + 1.4), 0.7, 12, 6, mat=RED)
    mb.sphere((0, 0, 467.3), 0.7, 12, 6, mat=RED)
    done(mb, "天线")
    return objs

# 底座范围内的普通楼要让位（局部坐标的多边形）
CLEAR = [circle(72, 24)[:, :2].tolist()]
