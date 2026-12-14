import os
#!/usr/bin/env python3
"""给一圈、二圈里的普通楼生成「每栋不一样」的细节模型（解决「楼都长一样」）。用项目的 .venv 跑：

    .venv/bin/python scripts/gen_core.py

读 data/processed/city.npz（楼的三角网，从屋顶三角形反推出每栋的轮廓）、shots/rings.json、assets3d/manifest.json，
按高度、占地、位置把每栋楼分成几类（玻璃幕墙塔楼、写字楼、高层住宅、多层住宅、里弄小楼、商场、外滩老楼），
每类一套生成规则 + 每栋自己的随机数：裙楼、退台、塔冠、女儿墙、屋顶机房水箱、阳台/层间挑板、壁柱、檐口、坡屋顶、底层商铺。
输出 assets3d/core_buildings.npz（网格数组）和被替换掉的普通楼编号；再由 build_assets.py --only core 存成 .blend。
"""
import json, math, sys, time
from pathlib import Path
import numpy as np
from shapely.geometry import Polygon, Point, box as sbox
from shapely.ops import unary_union
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT/"scripts"))
from lm.common import MB

t0 = time.time(); d = np.load(ROOT/"data/processed/city.npz"); R = json.loads((ROOT/"shots/rings.json").read_text(encoding="utf-8")); R1, R2 = R["ring1"], R["ring2"]
man = json.loads((ROOT/"assets3d/manifest.json").read_text(encoding="utf-8"))["assets"]
OV = {}
cen = d["cen"]; H = d["height"]; AR = d["area"]; bV = d["bV"]; bF = d["bF"]; fb = d["bFB"]
def inr(x, y, r): return r[0] < x < r[1] and r[2] < y < r[3]
# 检查镜头走过的低空位置：离这些点近的楼是「近景楼」，窗做成真的凹进去
CAMP = []
for _f in sorted((ROOT/"shots").glob("*.json")):
    _j = json.loads(_f.read_text(encoding="utf-8"))
    for _it in (_j.get("cams", []) if isinstance(_j, dict) else _j):
        if "pos" in _it: CAMP.append(_it["pos"])
        _ks = _it.get("keys", [])
        for _k0, _k1 in zip(_ks[:-1], _ks[1:]):
            for _t in np.linspace(0, 1, 30): CAMP.append((np.array(_k0[1]) * (1 - _t) + np.array(_k1[1]) * _t).tolist())
CAMP = np.array([c for c in CAMP if c[2] < 130.0] or [[1e9, 1e9, 0]])[:, :2]
def near_cam(x, y, r): return bool((np.hypot(CAMP[:, 0] - x, CAMP[:, 1] - y) < r).any())

sel = np.nonzero((cen[:, 0] > R2[0]) & (cen[:, 0] < R2[1]) & (cen[:, 1] > R2[2]) & (cen[:, 1] < R2[3]) & (AR > 45) & (H > 5.5))[0]
order = np.argsort(fb, kind="stable"); starts = np.searchsorted(fb[order], np.arange(len(H) + 1))
clear = []
for a in man.values():
    for poly in a.get("clear", []): clear.append(Polygon(np.asarray(poly, float) + [a["x"], a["y"]]))
clear = unary_union(clear) if clear else None

# 材质编号（和 lm/core.py 里的顺序一致）
GLASS, OFFICE, RESI, OLD, BUND, SHOP, ROOF, CONC, TILE, METAL, LOUVER, ACCENT, BUNDBASE, GLASS2, COPPER, CLOCK, LED, GLOBE, STEEL, SIGN, SIGNTEX, AVI, STONE, GLASS3, GLASS4, OFFICE2, OFFICE3, BUND2, BUND3, WIN, VENT_BACK, VENT_FIN = range(32)
GLASS_TINTS = [(0.55, 0.80, 1.0), (0.45, 0.70, 0.85), (0.75, 0.95, 0.95), (0.60, 0.85, 0.75), (0.85, 0.85, 0.95), (0.40, 0.55, 0.75), (0.95, 0.85, 0.70), (0.70, 0.75, 0.80), (0.50, 0.75, 0.70), (1.0, 1.0, 1.0)]
OFFICE_TINTS = [(0.95, 0.93, 0.88), (0.75, 0.76, 0.78), (0.88, 0.80, 0.70), (0.62, 0.64, 0.68), (0.90, 0.88, 0.86), (0.70, 0.62, 0.55), (0.82, 0.86, 0.90), (0.55, 0.50, 0.48)]
RESI_TINTS_OLD = [(0.95, 0.90, 0.80), (0.90, 0.80, 0.68), (0.85, 0.72, 0.62), (0.80, 0.82, 0.84), (0.92, 0.86, 0.74), (0.75, 0.60, 0.52), (0.96, 0.94, 0.90), (0.70, 0.74, 0.70), (0.88, 0.78, 0.72)]
OLD_TINTS_OLD = [(0.80, 0.74, 0.66), (0.70, 0.52, 0.42), (0.62, 0.60, 0.58), (0.86, 0.82, 0.74), (0.58, 0.46, 0.40), (0.76, 0.70, 0.60), (0.66, 0.66, 0.70)]
RESI_TINTS = RESI_TINTS_OLD + [(0.98, 0.97, 0.94), (0.72, 0.74, 0.77), (0.93, 0.84, 0.60), (0.62, 0.40, 0.33), (0.80, 0.86, 0.82), (0.86, 0.88, 0.93), (0.58, 0.56, 0.54), (0.97, 0.90, 0.84), (0.68, 0.72, 0.80)]   # 白瓷砖、灰水泥、米黄、砖红、淡绿、淡蓝、深灰……
OLD_TINTS = OLD_TINTS_OLD + [(0.52, 0.30, 0.24), (0.42, 0.44, 0.47), (0.50, 0.56, 0.52), (0.70, 0.60, 0.40), (0.40, 0.34, 0.30), (0.56, 0.60, 0.68), (0.95, 0.94, 0.90), (0.55, 0.56, 0.58), (0.90, 0.80, 0.58), (0.60, 0.36, 0.30), (0.74, 0.80, 0.76), (0.84, 0.78, 0.70), (0.48, 0.44, 0.42), (0.92, 0.86, 0.80), (0.66, 0.58, 0.48)]
NEON_SIGNS = False
SIGNS = False
CROWN_COLS = [(1.0, 1.0, 1.0), (1.0, 0.72, 0.36), (0.15, 0.65, 1.0), (0.12, 0.30, 1.0), (1.0, 0.12, 0.70), (1.0, 0.10, 0.14), (0.10, 1.0, 0.55), (1.0, 0.80, 0.10), (0.55, 0.20, 1.0), (0.0, 0.9, 0.9)]   # 楼顶轮廓灯常见的 8 种颜色
SIGN_COLS = [(0.95, 0.10, 0.08), (1.0, 0.78, 0.10), (0.98, 0.98, 0.95), (0.10, 0.55, 0.95), (0.10, 0.75, 0.35), (1.0, 0.40, 0.05), (0.95, 0.20, 0.55), (0.55, 0.25, 0.95), (0.05, 0.80, 0.80), (0.90, 0.05, 0.05)]
BUND_TINTS = [(1.0, 0.97, 0.90), (0.90, 0.86, 0.78), (0.74, 0.73, 0.72), (1.04, 0.90, 0.74), (0.66, 0.63, 0.58), (0.98, 0.82, 0.70), (0.82, 0.83, 0.86), (0.78, 0.52, 0.42)]
TILE_TINTS = [(0.50, 0.22, 0.16), (0.38, 0.20, 0.15), (0.26, 0.27, 0.29), (0.44, 0.27, 0.20), (0.20, 0.22, 0.24)]   # 瓦：压暗一档，黄昏里不再一片粉

def _neon_streets():
    """步行街（南京东路等）的中线：两边 45 米内的楼挂满霓虹招牌。"""
    from shapely.geometry import MultiLineString
    from pyproj import Transformer
    T_ = Transformer.from_crs("EPSG:4326", "+proj=tmerc +lat_0=31.2397 +lon_0=121.4998 +k=1 +x_0=0 +y_0=0 +ellps=WGS84", always_xy=True); L = []
    for e in json.loads((ROOT/"data/raw/osm_roads.json").read_text(encoding="utf-8"))["elements"]:
        if e.get("tags", {}).get("highway") == "pedestrian" and "geometry" in e and e["tags"].get("area") != "yes" and len(e["geometry"]) >= 2:
            g = e["geometry"]; xs, ys = T_.transform([q["lon"] for q in g], [q["lat"] for q in g]); L.append(list(zip(xs, ys)))
    return MultiLineString(L)
NEON_ST = _neon_streets()
def is_neon(x, y): return NEON_SIGNS and x < -1480 and NEON_ST.distance(Point(x, y)) < 45

def footprint(i):
    fs = bF[order[starts[i]:starts[i + 1]]]; tri = bV[fs]; top = tri[:, :, 2].min(axis=1) > H[i] - 0.2
    if not top.any(): return None
    try: u = unary_union([Polygon(t[:, :2]) for t in tri[top]]).buffer(0.05).buffer(-0.05)
    except Exception: return None
    if u.geom_type == "MultiPolygon": u = max(u.geoms, key=lambda g: g.area)
    if u.geom_type != "Polygon" or u.area < 30: return None
    u = Polygon(u.exterior).simplify(0.6)
    return u if u.is_valid and u.area > 30 else None

def ring_of(p):
    c = np.asarray(p.exterior.coords)[:-1]
    if Polygon(c).exterior.is_ccw is False: c = c[::-1]
    return c

def inset(p, dist, min_area=60.0):
    q = p.buffer(-dist, join_style=2)
    if q.is_empty: return None
    if q.geom_type == "MultiPolygon": q = max(q.geoms, key=lambda g: g.area)
    return q if q.area > min_area else None

def outset(p, dist): return p.buffer(dist, join_style=2)

def long_axis(p):
    c = np.asarray(p.minimum_rotated_rectangle.exterior.coords); e1 = c[1] - c[0]; e2 = c[2] - c[1]
    e = e1 if np.hypot(*e1) > np.hypot(*e2) else e2; return math.atan2(e[1], e[0])

def pts_in(p, n, rng, margin=2.5):
    q = inset(p, margin, 12.0); out = []
    if q is None: return out
    x0, y0, x1, y1 = q.bounds
    for _ in range(n * 12):
        x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
        if q.contains(Point(x, y)): out.append((x, y))
        if len(out) >= n: break
    return out

DEEP = {OFFICE: (3.0, 0.8, 1.3), OFFICE2: (1.9, 0.85, 0.8), OFFICE3: (7.5, 0.5, 1.9)}       # 石材类墙面做凹窗时的：开间、窗间墙宽、窗下墙高
class B:
    """一栋楼的搭建小工具：都往同一个 MB 里加。"""
    def __init__(self, mb, rng, lod): self.mb = mb; self.rng = rng; self.lod = lod; self.hero = False
    def walls(self, p, z0, z1, mat, v0=None):
        r = ring_of(p); n = len(r)
        if mat==SHOP and self.hero and z1-z0>=3:
            self.shopfront(r,z0,z1)
            return
        self.mb.grid(np.stack([np.column_stack([r, np.full(n, z)]) for z in (z0, z1)]), mat)
    def shopfront(self,r,lo,hi):
        mb=self.mb
        keep=mb.uvs
        mb.uvs=(1,1)
        for a,end in zip(r,np.roll(r,-1,axis=0)):
            L=np.linalg.norm(end-a)
            if L<1e-6: continue
            u=(end-a)/L
            n=np.array([u[1],-u[0]])
            ang=math.atan2(u[1],u[0])
            bays=max(1,round(L/3.45))
            pitch=L/bays
            top=min(hi-.28,lo+3.25)
            mb.add([(*a,lo),(*end,lo),(*end,hi),(*a,hi)],[[0,1,2,3]],SHOP,
                   uv=[(0,0),(4.2*bays,0),(4.2*bays,5),(0,5)])
            if L<2: continue
            def boxat(x,y,z,w,dep,h,material):
                mb.box((*(a+x*u+y*n),z),(w/2,dep/2,h/2),ang,material)
            boxat(L/2,.22,top,L,.48,.19,VENT_FIN)
            boxat(L/2,.16,hi-.1,L,.35,.19,METAL)
            for j in range(bays):
                x=(j+.5)*pitch
                boxat(j*pitch,.20,(lo+hi)/2,.18,.44,hi-lo,VENT_FIN)
                boxat(x,.14,(top+lo)/2,.066,.26,top-lo,VENT_FIN)
                if j==bays//2 and bays>=3:
                    for side in (-1,1):
                        boxat(x+side*.91,.2,(top+lo)/2,.105,.43,top-lo,METAL)
                        boxat(x+side*.12,.31,lo+1.24,.042,.1,.81,COPPER)
                    boxat(x,.63,top+.17,min(3.1,pitch),1.32,.13,METAL)
                else:
                    boxat(x,.18,lo+.19,pitch,.40,.38,VENT_FIN)
                    boxat(x,.13,lo+.64,pitch*.76,.24,.14,METAL)
                    if j%3!=1:
                        for side in (-1,1):
                            boxat(x+side*pitch*.21,.083,lo+.91,.34,.14,.41 if side<0 else .3,COPPER)
        mb.uvs=keep

    def tower_walls(self, p, z0, z1, mat, fl, step=None):
        """高楼的一段楼身：每隔十几层插一层避难/设备层（百叶带，上下各一道金属线脚），不再从底到顶一个样。"""
        if self.hero and mat in DEEP:
            w0 = self.walls; self.walls = lambda p_, a_, b_, m_, v0=None: (self.deep_walls(p_, a_, b_, fl, *DEEP[m_], CONC) if m_ in DEEP else w0(p_, a_, b_, m_))
            try: self._tower_walls(p, z0, z1, mat, fl, step)
            finally: self.walls = w0
            return
        self._tower_walls(p, z0, z1, mat, fl, step)
    def _tower_walls(self, p, z0, z1, mat, fl, step=None):
        if self.lod < 2 or z1 - z0 < 45 or not step: self.walls(p, z0, z1, mat); return
        z = z0; q = outset(p, 0.25)
        while z1 - z > step + fl * 4:
            zb = z + step; self.walls(p, z, zb, mat); self.walls(p, zb, zb + fl, LOUVER)
            for zz in (zb - 0.25, zb + fl - 0.1): self.slab(q, zz, zz + 0.35, METAL)
            z = zb + fl
        self.walls(p, z, z1, mat)
    def deep_walls(self, p, z0, z1, fl, bay, pier, sp, pmat, depth=0.38, balcony=0.0, door=False):
        """真的凹窗：玻璃面在后，窗间墙（竖）和窗下墙（横）是凸出来的实体，有厚度有影子。
        bay 开间宽，pier 窗间墙宽，sp 窗下墙高，balcony>0 时隔一个开间挑一串阳台（挑出多少米），door=True 在最长边正中开一个大门洞。"""
        mb = self.mb; rng = self.rng; keep = mb.uvs; r = ring_of(p); n = len(r); nf = max(1, int(round((z1 - z0) / fl))); fl = (z1 - z0) / nf
        mb.uvs = (3.0 / min(bay, 3.2), 3.6 / fl); self.walls(p, z0, z1, WIN); mb.uvs = keep
        Ls = [float(np.hypot(*(r[(i + 1) % n] - r[i]))) for i in range(n)]; imax = int(np.argmax(Ls)); zm = (z0 + z1) / 2; hz = (z1 - z0) / 2
        for i in range(n):
            a = r[i]; L = Ls[i]
            if L < 0.6: continue
            d = (r[(i + 1) % n] - a) / L; nr = np.array([d[1], -d[0]]); ang = math.atan2(d[1], d[0]); mid = a + d * L / 2
            if L < bay * 0.9: mb.box((*(mid + nr * depth / 2), zm), (L / 2, depth / 2, hz), ang, pmat); continue        # 太短的边：整面实墙
            k = max(1, int(round(L / bay))); bw = L / k; dj = k // 2 if (door and (i == imax or (nr[0]>.52 and L>12)) and k >= 3) else -1
            for j in range(k + 1):                                                                                      # 窗间墙
                c = a + d * (bw * j); w_ = pier if 0 < j < k else pier * 0.8 + 0.3
                mb.box((*(c + nr * depth / 2), zm), (w_ / 2, depth / 2, hz), ang, pmat)
            for f in range(nf):                                                                                         # 窗下墙（每层一条，比窗间墙略薄，露出一点层次）
                zt = z0 + fl * (f + 1)
                if dj >= 0 and f == 0 and nf == 1:
                    for (t0, t1) in ((0, dj), (dj + 1, k)):
                        if t1 > t0: cc = a + d * bw * (t0 + t1) / 2; mb.box((*(cc + nr * depth * 0.4), zt - sp / 2), (bw * (t1 - t0) / 2, depth * 0.4, sp / 2), ang, pmat)
                else: mb.box((*(mid + nr * depth * 0.4), zt - sp / 2), (L / 2, depth * 0.4, sp / 2), ang, pmat)
            # Finite depth reveals and transoms on the camera-facing inner city blocks.
            street21 = pmat==CONC and bw>pier+.53 and L>5 and self.hero and (
                (abs(mid[0]-790)<180 and abs(mid[1]+405)<210) or
                (abs(mid[0]+960)<210 and abs(mid[1]+900)<180) or
                (-2390<mid[0]<-1330 and abs(mid[1])<245))
            if street21:
                for jj in range(k):
                    c21=a+d*bw*(jj+.5)
                    mb.box((*(c21+nr*.105),zm),(.041,.09,hz),ang,VENT_FIN)
                for ff in range(nf):
                    zz=z0+fl*ff
                    mb.box((*(mid+nr*(depth+.04)),zz+.08),(L/2,.146,.081),ang,METAL)
                    for jj in range(k):
                        c21=a+d*bw*(jj+.5)
                        mb.box((*(c21+nr*.08),zz+(fl-sp)*.73),((bw-pier)*.5,.055,.043),ang,VENT_FIN)
                if k>=4:
                    for jj in range(0,k+1,3):
                        c21=a+d*bw*jj
                        mb.box((*(c21+nr*(depth+.055)),zm),(.13,.088,hz),ang,METAL)
            if pmat==STONE and L>=5 and nr[0]>.12 and bw>pier+.46:
                # River fronts. Warm cut stone around reveals, stepped cornice and base joints.
                keep21=mb.cur
                mb.cur=(.54,.423,.305,keep21[3]) if bw>2.8 else (.64,.613,.54,keep21[3])
                for j21 in range(k+1):
                    pt=a+d*bw*j21
                    mb.box((*(pt+nr*(depth+.046)),zm),(.105,.077,hz),ang,STONE)
                    for top in (.27,z1-z0-.31):
                        mb.box((*(pt+nr*(depth+.12)),z0+top),(.245,.16,.116),ang,STONE)
                    if door:
                        for zz in np.arange(z0+.65,z1-.3,.68):
                            mb.box((*(pt+nr*(depth+.018)),zz),(pier*.48,.035,.023),ang,VENT_BACK)
                for floor in range(nf):
                    zz=z0+(floor+1)*fl-sp
                    for j21 in range(k):
                        if door and j21==dj:continue
                        pt=a+d*bw*(j21+.5)
                        mb.box((*(pt+nr*(depth+.081)),zz+.078),((bw-pier)*.54+.14,.173,.092),ang,STONE)
                        if bw>2.23:
                            mb.box((*(pt+nr*(depth+.145)),zz+.16),(.135,.153,.203),ang,STONE)
                mb.cur=keep21
            if door and pmat==STONE and bw>pier+.5:
                for slot in range(k):
                    if slot==dj: continue
                    cc=a+d*bw*(slot+.5)+nr*.09
                    mb.box((*cc,zm),(.052,.084,hz),ang,VENT_FIN)
                    for zrail in (.6, min(3.35,fl*.67)):
                        mb.box((*cc,z0+zrail),((bw-pier)/2,.095,.07),ang,VENT_FIN)
            if pmat == STONE and not door and L > 2 and bw-pier>.65:
                for floor in range(nf):
                    sill=z0+floor*fl
                    mb.box((*(mid+nr*(depth+.02)),sill+.08),(L*.5,.14,.08),ang,STONE)
                    for jj in range(k):
                        center=a+d*bw*(jj+.5)+nr*.075
                        mb.box((*center,sill+(fl-sp)/2),(.045,.067,(fl-sp)/2),ang,VENT_FIN)
                        mb.box((*center,sill+(fl-sp)*.72),((bw-pier)/2,.064,.055),ang,VENT_FIN)
            if dj >= 0:                                                                                                 # 大门：门套 + 两级台阶
                c = a + d * bw * (dj + 0.5); hd = min(z1 - z0 - 0.5, 4.6)
                for s_ in (-1, 1): mb.box((*(c + d * s_ * (bw / 2 - pier / 2 - 0.1) + nr * (depth + 0.25) / 2), z0 + hd / 2), (0.28, (depth + 0.25) / 2, hd / 2), ang, pmat)
                mb.box((*(c + nr * (depth + 0.35) / 2), z0 + hd + 0.25), (bw / 2 - pier / 2 + 0.2, (depth + 0.35) / 2, 0.3), ang, pmat)
                if pmat == STONE:
                    leaf=(bw-pier-.34)/2
                    if leaf>.22:
                        for side in (-1,1):
                            o=c+d*side*leaf*.5
                            mb.box((*(o+nr*.085),z0+hd*.5),(leaf*.49,.07,hd*.5),ang,VENT_BACK)
                            mb.box((*(o+nr*.17),z0+hd*.62),(leaf*.39,.022,hd*.28),ang,VENT_FIN)
                            mb.box((*(o+nr*.17),z0+hd*.19),(leaf*.39,.028,hd*.09),ang,COPPER)
                            mb.box((*(c+d*side*.092+nr*.24),z0+1.6),(.026,.05,.39),ang,COPPER)
                        mb.box((*(c+nr*.18),z0+hd*.92),(leaf,.1,.085),ang,COPPER)
                for st in range(2): mb.box((*(c + nr * (depth + 0.5 + 0.35 * (1 - st))), z0 + 0.09 + 0.18 * st), (bw / 2 - pier / 2, 0.35 * (2 - st) / 1.0, 0.09), ang, pmat)
            if balcony and L > bay * 2.5 and self.lod > 1:                                                              # 阳台：挑板 + 实心栏板
                for j in range(k):
                    if (j + i) % 2: continue
                    c = a + d * bw * (j + 0.5); bwid = bw / 2 - pier / 2 + 0.25
                    for f in range(1, nf):
                        zf = z0 + fl * f
                        mb.box((*(c + nr * (depth + balcony / 2)), zf + 0.06), (bwid, balcony / 2, 0.07), ang, pmat)
                        # Street-facing balconies on the Nanjing Rd sample block.
                        if -1682<c[0]<-1633 and abs(c[1]-53.8-(c[0]+1632.7)*.335)<1.3 and nr[1]>.7:
                            front=c+nr*(depth+balcony-.045)
                            mb.box((*front,zf+.225),(bwid,.055,.108),ang,pmat)
                            for zz in (.37,1.14):
                                mb.box((*front,zf+zz),(bwid,.034,.029),ang,METAL)
                            for dx in np.linspace(-bwid+.03,bwid-.03,15):
                                mb.box((*(front+d*dx),zf+.754),(.014,.018,.37),ang,METAL)
                            for sign in (-1,1):
                                side=c+d*sign*(bwid-.03)+nr*(depth+balcony*.5)
                                mb.box((*side,zf+1.14),(.03,balcony*.5,.029),ang,METAL)
                                for dy in np.linspace(-.46,.35,7):
                                    mb.box((*(side+nr*balcony*dy),zf+.63),(.015,.014,.49),ang,METAL)
                            if (f*11+j*7)%5 in (0,2):
                                plant=c+nr*(depth+balcony-.25)+d*(bwid-.43)
                                keep20=mb.cur
                                mb.cur=(.26,.115,.075,keep20[3])
                                mb.box((*plant,zf+.295),(.32,.15,.155),ang,CONC)
                                mb.cur=(.038,.128,.054,keep20[3])
                                for delta in (-.19,.0,.19):
                                    mb.sphere((*(plant+d*delta),zf+.48+delta*.42),.177,n=7,m=4,mat=CONC)
                                mb.cur=keep20
                            continue
                        mb.box((*(c + nr * (depth + balcony - 0.04)), zf + 0.58), (bwid, 0.045, 0.5), ang, pmat)
                        for s_ in (-1, 1): mb.box((*(c + d * s_ * (bwid - 0.04) + nr * (depth + balcony / 2)), zf + 0.58), (0.045, balcony / 2, 0.5), ang, pmat)
    def strips(self, p, z0, z1, mat, frac=0.22, depth=0.55, min_edge=16.0, both=False):
        """长边正中凸出一条通高的竖带（电梯厅/核心筒那种），用另一种墙面材质。"""
        r = ring_of(p); n = len(r)
        for i in range(n):
            a, b_ = r[i], r[(i + 1) % n]; L = float(np.hypot(*(b_ - a)))
            if L < min_edge: continue
            d = (b_ - a) / L; nrm = np.array([d[1], -d[0]]); w = L * frac / 2
            for t in ((0.5,) if not both else (0.2, 0.8)):
                c = a + (b_ - a) * t; ww = w if not both else w * 0.5
                q = Polygon([c - d * ww - nrm * 0.2, c + d * ww - nrm * 0.2, c + d * ww + nrm * depth, c - d * ww + nrm * depth])
                self.walls(q, z0, z1, mat); rr = ring_of(q); self.mb.cap(np.column_stack([rr, np.full(len(rr), z1)]), METAL)
    def canopy(self, p, z=4.4):
        """最长那条边正中的入口雨棚：一块挑板 + 两根细柱。"""
        r = ring_of(p); n = len(r); Ls = [float(np.hypot(*(r[(i + 1) % n] - r[i]))) for i in range(n)]; i = int(np.argmax(Ls)); L = Ls[i]
        if L < 14: return
        a = r[i]; d = (r[(i + 1) % n] - a) / L; nrm = np.array([d[1], -d[0]]); c = a + d * L / 2; ang = math.atan2(d[1], d[0]); w = min(L * 0.3, 9.0)
        self.mb.box((c[0] + nrm[0] * 1.9, c[1] + nrm[1] * 1.9, z), (w, 2.1, 0.16), ang, METAL)
        for s_ in (-1, 1): e = c + d * (w - 0.5) * s_ + nrm * 3.6; self.mb.cyl((e[0], e[1], 0), (e[0], e[1], z), 0.14, n=8, mat=METAL)
    def slab(self, p, z0, z1, mat):
        if mat == BUND: mat = STONE                                       # 檐口、腰线用素石材，不要窗格
        r = ring_of(p); self.mb.prism(r, z0, z1, mat, mat_top=mat, mat_bot=mat)
    def roof(self, p, z, mat=ROOF, parapet=1.1, pmat=CONC):
        r = ring_of(p); n = len(r); self.mb.cap(np.column_stack([r, np.full(n, z)]), mat)
        if parapet:
            q = inset(p, 0.3, 4.0)
            self.mb.grid(np.stack([np.column_stack([r, np.full(n, zz)]) for zz in (z, z + parapet)]), pmat)
            if q is not None and self.lod > 1:
                ri = ring_of(q); m = len(ri); self.mb.grid(np.stack([np.column_stack([ri, np.full(m, zz)]) for zz in (z, z + parapet)]), pmat, flip=True)
    def roof_stuff(self, p, z, n, big=False):
        if p is None or p.is_empty or p.area < 4.0: return
        rng = self.rng; ang = long_axis(p); mb = self.mb
        if self.lod < 2: n = max(n, min(6, int(p.area / 260.0)))            # 二圈：屋顶大的多放几件
        kx = rng.random(); keep = mb.cur
        if kx < 0.14 and 180 < p.area < 2200:                                     # 屋顶绿化
            q = inset(p, rng.uniform(1.5, 3.0), 25.0)
            if q is not None: rr = ring_of(q); mb.cur = (rng.uniform(0.07, 0.11), rng.uniform(0.15, 0.22), rng.uniform(0.05, 0.08), 0.0); mb.cap(np.column_stack([rr, np.full(len(rr), z + 0.2)]), COPPER); mb.cur = keep
        elif kx < 0.34 and p.area > 150:                                   # 太阳能板：几排深蓝色的板
            ca, sa = math.cos(ang), math.sin(ang); c0 = np.asarray(p.centroid.coords[0]); rows = int(rng.integers(2, 5)); L_ = min(math.sqrt(p.area) * 0.3, 9.0)
            for j in range(rows): o = (j - (rows - 1) / 2) * 2.6; mb.box((c0[0] - sa * o, c0[1] + ca * o, z + 0.5), (L_, 0.9, 0.06), ang, GLASS4)
        elif kx < 0.46 and p.area > 250 and self.lod < 2:                   # 二圈：顶上再收进一层小屋
            q = inset(p, rng.uniform(2.0, 4.5), 30.0)
            if q is not None: hh = rng.uniform(2.8, 3.6); self.walls(q, z, z + hh, RESI); rr = ring_of(q); mb.cap(np.column_stack([rr, np.full(len(rr), z + hh)]), ROOF); z = z; p = p
        if self.lod > 1:                                                  # 一圈里：屋顶越大设备越多，另加成排的空调外机、天窗、女儿墙内的设备围挡
            n = max(n, min(18, int(p.area / 200.0))); ca, sa = math.cos(ang), math.sin(ang)
            for x, y in pts_in(p, max(1, n // 3), rng, 4.0):
                k = rng.random()
                if k < 0.5:                                               # 一排空调外机
                    m_ = int(rng.integers(3, 7))
                    for j in range(m_): o = (j - (m_ - 1) / 2) * 1.5; mb.box((x + ca * o, y + sa * o, z + 0.55), (0.55, 0.45, 0.55), ang, METAL)
                    mb.box((x, y, z + 0.08), (m_ * 0.8, 0.7, 0.08), ang, CONC)
                elif k < 0.8: mb.box((x, y, z + 0.35), (rng.uniform(1.5, 3.5), rng.uniform(1.0, 1.8), 0.35), ang, GLASS4)          # 天窗
                else:                                                     # 设备围挡（百叶）
                    w_, d_ = rng.uniform(3, 6), rng.uniform(2, 4); mb.box((x, y, z + 1.1), (w_, d_, 1.1), ang, LOUVER); mb.box((x, y, z + 2.25), (w_ + 0.1, d_ + 0.1, 0.06), ang, METAL)
            if big and p.area > 900 and rng.random() < 0.6:                 # 超高层：直升机停机坪
                cx, cy = p.centroid.coords[0]; mb.cyl((cx, cy, z), (cx, cy, z + 0.25), min(9.0, math.sqrt(p.area) * 0.22), n=24, mat=CONC)
        for x, y in pts_in(p, n, rng, 3.0 if not big else 5.0):
            k = rng.random(); s = rng.uniform(1.8, 4.5) * (1.6 if big else 1.0)
            if k < 0.25: self.mb.cyl((x, y, z), (x, y, z + rng.uniform(2.0, 3.5)), s * 0.5, n=10, mat=METAL)                  # 水箱
            elif k < 0.5: self.mb.box((x, y, z + 1.6), (s * 0.9, s * 0.6, 1.6), ang, CONC)                                    # 楼梯间
            else: self.mb.box((x, y, z + s * 0.35), (s, s * rng.uniform(0.5, 0.9), s * 0.35), ang, METAL)                      # 设备
    def ledges(self, p, z0, z1, step, out=0.8, th=0.22, mat=CONC):
        q = outset(p, out); z = z0
        while z < z1 - 0.5: self.slab(q, z, z + th, mat); z += step
    def pilasters(self, p, z0, z1, spacing, w=0.9, depth=0.7, mat=CONC, min_edge=9.0):
        r = ring_of(p); n = len(r)
        for i in range(n):
            a, b = r[i], r[(i + 1) % n]; L = float(np.hypot(*(b - a)))
            if L < min_edge: continue
            k = max(1, int(L // spacing)); ang = math.atan2(b[1] - a[1], b[0] - a[0]); nx, ny = math.sin(ang), -math.cos(ang)
            for t in (np.arange(k + 1) / k):
                c = a + (b - a) * t; self.mb.box((c[0] + nx * depth * 0.5, c[1] + ny * depth * 0.5, (z0 + z1) / 2), (w / 2, depth / 2, (z1 - z0) / 2), ang, mat)
    def _panel(self, c, d, n, w, hh, vertical, blade=False):
        """一块贴了图集的招牌。c 中心，d 沿墙方向，n 墙的外法线。blade=True 时垂直于墙挑出来，两面都有字。"""
        mb = self.mb; rng = self.rng; k = int(rng.integers(0, 64)); keep_uv = mb.uvs; mb.uvs = (1.0, 1.0)
        if vertical: u0, v0, du, dv = (k % 32) / 32.0, 0.25 - 0.25 * (k // 32), 1 / 32.0, 0.25
        else: u0, v0, du, dv = (k % 8) / 8.0, 1.0 - 0.0625 * (k // 8 + 1), 0.125, 0.0625
        uv = np.array([[[u0, v0], [u0 + du, v0], [u0 + du, v0 + dv], [u0, v0 + dv]]], np.float32); z = np.array([0, 0, 1.0]); d3 = np.array([d[0], d[1], 0.0]); n3 = np.array([n[0], n[1], 0.0]); c = np.asarray(c, float)
        ang = math.atan2(d[1], d[0])
        if not blade:
            mb.box((c[0] + n[0] * 0.10, c[1] + n[1] * 0.10, c[2]), (w / 2 + 0.06, 0.10, hh / 2 + 0.06), ang, METAL); o = c + n3 * 0.22
            V = np.array([o - d3 * w / 2 - z * hh / 2, o + d3 * w / 2 - z * hh / 2, o + d3 * w / 2 + z * hh / 2, o - d3 * w / 2 + z * hh / 2]); mb.add(V, np.array([[0, 1, 2, 3]], np.int32), SIGNTEX, False, uv)
        else:
            o = c + n3 * (0.35 + w / 2); mb.box((o[0], o[1], o[2]), (0.09, w / 2 + 0.05, hh / 2 + 0.05), ang, METAL)
            for sgn in (1, -1):
                q = o + d3 * sgn * 0.10; r_ = -n3 * sgn                      # 从 sgn·d 一侧看过去，左→右是 -sgn·n
                V = np.array([q - r_ * w / 2 - z * hh / 2, q + r_ * w / 2 - z * hh / 2, q + r_ * w / 2 + z * hh / 2, q - r_ * w / 2 + z * hh / 2]); mb.add(V, np.array([[0, 1, 2, 3]], np.int32), SIGNTEX, False, uv)
        mb.uvs = keep_uv
    def signs(self, p, h, neon=False):
        """沿街店招：一楼门头上方的横招牌 + 竖着挑出来的霓虹招牌（图集里是虚构店名）。neon=True 是南京路那种密集挂法。"""
        if not SIGNS and not (neon and NEON_SIGNS): return
        rng = self.rng; mb = self.mb; r = ring_of(p); n = len(r); made = 0; keep = mb.cur; mb.cur = (1, 1, 1, rng.random()); cap = 60 if neon else (14 if self.lod > 1 else 4)
        for i in range(n):
            a, b_ = r[i], r[(i + 1) % n]; L = float(np.hypot(*(b_ - a)))
            if L < 6.0 or made >= cap: continue
            d = (b_ - a) / L; nrm = np.array([d[1], -d[0]]); t = rng.uniform(0.5, 2.0)
            while t < L - 3.0 and made < cap:                                 # 横招牌
                w = min(rng.uniform(3.6, 6.4), L - t - 0.5)
                if w < 3.0: break
                if rng.random() < (0.9 if neon else (0.75 if self.lod > 1 else 0.45)):
                    hh = w / 4.0 * rng.uniform(0.85, 1.0); c = a + d * (t + w / 2); self._panel((c[0], c[1], 3.1 + hh / 2), d, nrm, w, hh, False); made += 1
                t += w + rng.uniform(0.3, 2.5)
            if h > 9:                                                         # 竖招牌
                step = rng.uniform(4.5, 7.5) if neon else rng.uniform(14, 30); t = rng.uniform(2.0, step)
                while t < L - 1.5 and made < cap:
                    if neon or rng.random() < (0.55 if self.lod > 1 else 0.25):
                        w = rng.uniform(1.2, 1.9); hh = min(w * 4.0, h - 5.5); z0 = rng.uniform(4.6, 6.1)
                        if hh > 3.0:
                            c = a + d * t; self._panel((c[0], c[1], z0 + hh / 2), d, nrm, hh / 4.0, hh, True, blade=True); made += 1
                            if neon and h > z0 + hh + 9 and rng.random() < 0.5: self._panel((c[0], c[1], z0 + hh + 0.8 + hh / 2), d, nrm, hh / 4.0, hh, True, blade=True); made += 1
                    t += step * rng.uniform(0.8, 1.25)
        mb.cur = keep
    def led_panel(self, p, z0, z1, seed):
        """最长那面墙上挂一块 LED 大屏（流动的彩色光，没有字和商标）。"""
        mb = self.mb; rng = self.rng; r = ring_of(p); n = len(r); Ls = [float(np.hypot(*(r[(i + 1) % n] - r[i]))) for i in range(n)]; i = int(np.argmax(Ls)); L = Ls[i]
        if L < 14 or z1 - z0 < 5: return
        a = r[i]; d = (r[(i + 1) % n] - a) / L; nr = np.array([d[1], -d[0]]); w = L * rng.uniform(0.35, 0.7); c = a + d * L * rng.uniform(0.4, 0.6) + nr * 0.35; hh = min(z1 - z0, w * rng.uniform(0.45, 0.8))
        keep = mb.cur; mb.cur = (*CROWN_COLS[rng.integers(0, len(CROWN_COLS))], seed)
        mb.box((c[0], c[1], z1 - hh / 2), (w / 2 + 0.25, 0.22, hh / 2 + 0.25), math.atan2(d[1], d[0]), METAL); mb.box((c[0] + nr[0] * 0.2, c[1] + nr[1] * 0.2, z1 - hh / 2), (w / 2, 0.1, hh / 2), math.atan2(d[1], d[0]), LED); mb.cur = keep
    def crown_lights(self, body, z0, h, seed):
        """楼顶一圈彩色轮廓灯，偶尔四角有竖向灯带；高楼顶上一盏红色航空灯。"""
        rng = self.rng; mb = self.mb; keep = mb.cur
        if rng.random() < 0.62:
            col = CROWN_COLS[rng.integers(0, len(CROWN_COLS))]; mb.cur = (*col, seed); self.slab(outset(body, 0.3), h - 0.7, h + 0.15, ACCENT)
            if rng.random() < 0.45:
                for cx, cy in np.asarray(body.minimum_rotated_rectangle.exterior.coords)[:4]: mb.box((cx, cy, (z0 + h) / 2), (0.3, 0.3, (h - z0) / 2), long_axis(body), ACCENT)
        if h > 70 and rng.random() < 0.22:                                  # 两成的高楼：靠近楼顶的几道横向灯带
            col = CROWN_COLS[rng.integers(0, len(CROWN_COLS))]; mb.cur = (*col, seed); q = outset(body, 0.2); st = rng.uniform(3.8, 8.0)
            for j in range(int(rng.integers(3, 7))): self.slab(q, h - 4.0 - j * st, h - 3.75 - j * st, ACCENT)
        if h > 120:
            c = body.centroid; mb.cur = (1, 1, 1, seed); mb.box((c.x, c.y, h + 3.0), (0.7, 0.7, 0.7), 0.0, AVI)
        mb.cur = keep
    def hip(self, p, z, rise, mat=TILE, over=0.5):
        r = ring_of(outset(p, over)) if over else ring_of(p); c = np.asarray(p.centroid.coords[0]); n = len(r)
        ax = long_axis(p); u = np.array([math.cos(ax), math.sin(ax)]); v = np.array([-u[1], u[0]]); rel = r - c
        top = c + np.outer(rel @ u, u) * 0.55 + np.outer(rel @ v, v) * 0.04
        self.mb.grid(np.stack([np.column_stack([r, np.full(n, z)]), np.column_stack([top, np.full(n, z + rise)])]), mat, vmode="len")

def split_poly(p, rng):
    """把一栋楼的轮廓沿短方向一刀切成两块（用来做一高一低的体块）。切不出两块像样的就返回 None。"""
    from shapely.geometry import LineString
    from shapely.ops import split as _split
    ax = long_axis(p); u = np.array([math.cos(ax), math.sin(ax)]); v = np.array([-u[1], u[0]]); c = np.asarray(p.centroid.coords[0]); r = ring_of(p); t = (r - c) @ u
    c = c + u * rng.uniform(-0.22, 0.22) * (t.max() - t.min())
    try: parts = [g for g in _split(p, LineString([c - v * 500, c + v * 500])).geoms if g.geom_type == "Polygon" and g.area > 160]
    except Exception: return None
    return parts if len(parts) == 2 else None
def build_one(mb, i, p, h, lod, rng, ov=None, _sub=False):
    x, y = cen[i]; a = p.area; ov = ov or {}
    if not _sub and not ov and 14 < h < 75 and a > 600 and not (-1510 < x < -1150 and -700 < y < 900) and rng.random() < 0.42:   # 四成的中等楼：一高一低两块体块
        parts = split_poly(p, rng)
        if parts:
            k_ = int(rng.integers(0, 2)); fac = rng.uniform(0.5, 0.82); T_ = None
            for j_, q_ in enumerate(parts): T_ = build_one(mb, i, q_, max(9.0, h * (1.0 if j_ == k_ else fac)), lod, rng, None, True)
            return T_
    b = B(mb, rng, lod)
    b.hero = lod > 1 and near_cam(x, y, 260.0)
    in_lj = -820 < x < 1400 and -900 < y < 950; in_bund = -1510 < x < -1150 and -700 < y < 900
    if ov.get("type"): T = ov["type"]
    elif in_bund and h < 75: T = "bund"
    elif h >= 100: T = "glass" if (in_lj or rng.random() < 0.6) else "office"
    elif h >= 45: T = ("glass" if rng.random() < 0.45 else "office") if (in_lj or a > 1600) else "restower"
    elif h >= 17: T = "mall" if a > 3800 else ("office" if (in_lj and rng.random() < 0.5) else "slab")
    else: T = "lilong" if a < 420 else "low"
    seed = rng.random(); fl = {"glass": 4.0, "office": 3.8, "restower": 3.0, "slab": 3.0, "mall": 5.2, "lilong": 3.2, "low": 3.6, "bund": 4.4}[T]

    if T in ("glass", "office"):
        tint = ov.get("tint") or (GLASS_TINTS if T == "glass" else OFFICE_TINTS)[rng.integers(0, 10 if T == "glass" else 8)]
        mat = (GLASS if rng.random() < 0.7 else GLASS2) if T == "glass" else OFFICE
        WALLS = {"glass": GLASS, "band": GLASS2, "fin": GLASS3, "unit": GLASS4, "stone": OFFICE, "punch": OFFICE2, "ribbon": OFFICE3}
        if lod > 1:                                                       # 一圈里的楼：七种墙面里挑一种（参数表可用 wall 指定），窗宽、层高也各不相同
            mat = [GLASS, GLASS2, GLASS3, GLASS4, GLASS4, GLASS3][rng.integers(0, 6)] if T == "glass" else [OFFICE, OFFICE2, OFFICE3, OFFICE2][rng.integers(0, 4)]
        if ov.get("wall"): mat = WALLS[ov["wall"]]
        mb.cur = (*tint, seed); mb.uvs = (rng.uniform(0.75, 1.3), rng.uniform(0.92, 1.12) if lod > 1 else 1.0)
        rstep = (fl * int(rng.integers(12, 17))) if (h > 90 and rng.random() < 0.8) else None       # 避难层间隔
        alt = {GLASS: GLASS3, GLASS2: GLASS4, GLASS3: GLASS4, GLASS4: GLASS2, OFFICE: GLASS4, OFFICE2: GLASS2, OFFICE3: GLASS3}.get(mat, GLASS2)
        body = p; z = 0.0
        hp = rng.uniform(12, 24) if h > 60 else rng.uniform(5, 9)
        tower = inset(p, rng.uniform(2.0, 6.0) if a > 1400 else rng.uniform(0.8, 2.0), 180.0) if (a > 700 and h > 40 and rng.random() < 0.85) else None
        def _plan(q):                                                     # 参数表里指定的平面形状：圆角 / 椭圆 / 切角
            if q is None: return q
            pl = ov.get("plan")
            if pl == "round":
                R_ = math.sqrt(q.area) * 0.22; r_ = q.buffer(-R_).buffer(R_, 6).simplify(0.4); return r_ if (not r_.is_empty and r_.geom_type == "Polygon") else q
            if pl == "ellipse":
                c_ = np.asarray(q.minimum_rotated_rectangle.exterior.coords); e1 = c_[1] - c_[0]; e2 = c_[2] - c_[1]; cc = c_[:4].mean(0); t_ = np.linspace(0, 2 * np.pi, 28, endpoint=False)
                return Polygon(cc + np.outer(np.cos(t_), e1 / 2) + np.outer(np.sin(t_), e2 / 2))
            if pl == "chamfer":
                r_ = q.buffer(-math.sqrt(q.area) * 0.16, join_style=2).buffer(math.sqrt(q.area) * 0.16, join_style=3); return r_ if (not r_.is_empty and r_.geom_type == "Polygon") else q
            return q
        if ov.get("plan"):
            if tower is None: p = _plan(p)
            else: tower = _plan(tower)
        if h > 110 and a > 3200:                                         # 轮廓其实是整个裙楼：塔楼只占中间约 2400 平米
            tower = inset(p, (math.sqrt(a) - math.sqrt(2400.0)) / 2.0, 400.0) or tower; hp = rng.uniform(22, 34)
        if tower is not None:                                             # 裙楼 + 塔楼
            mb.cur = (*OFFICE_TINTS[rng.integers(0, 8)], seed); b.walls(p, 0, 5.0, SHOP); b.walls(p, 5.0, hp, [OFFICE, OFFICE2, OFFICE3, GLASS2, GLASS4][rng.integers(0, 5)] if lod > 1 else OFFICE); b.slab(outset(p, 0.9), 4.6, 5.0, CONC); b.roof(p, hp)
            if lod > 1: b.canopy(p, 5.2); b.slab(outset(p, 0.35), hp - 0.6, hp, METAL)
            if lod > 1 and hp > 14 and rng.random() < 0.3: b.led_panel(p, 6.5, hp - 1.2, seed)
            if lod > 1: b.roof_stuff(p.difference(outset(tower, 2.0)) if p.difference(outset(tower, 2.0)).geom_type == "Polygon" else p, hp, 3)
            mb.cur = (*tint, seed); body = tower; z = hp
        else:
            zl = 9.0 if (lod > 1 and h > 80) else 5.0; b.walls(p, 0, zl, SHOP); z = zl                    # 高楼的大堂有两层高
            if lod > 1: b.canopy(p, 4.6); b.slab(outset(p, 0.4), zl - 0.4, zl, METAL)
        # 塔身：0–2 次退台
        cuts = ov["cuts"] if "cuts" in ov else (sorted(rng.uniform(0.55, 0.92, size=rng.integers(0, 3))) if h > 70 else [])
        def framed_wall(q, lo, hi):
            cfg = ov.get("facade19")
            if not cfg and T == "glass" and h >= 38:
                cfg = dict(style=("silver","jade","smoke","slate","bronze")[i%5],
                           pitch=1.4+.08*(i%6),accent=3+i%4)
            if not cfg:
                b.tower_walls(q,lo,hi,mat,fl,rstep)
                return
            style=cfg["style"]
            skin=32+("silver","jade","smoke","amber","slate","bronze","pier").index(style)
            old=mb.uvs
            mb.uvs=(1,1)
            levels=max(1,round((hi-lo)/fl))
            ring=ring_of(q)
            for start,end in zip(ring,np.roll(ring,-1,axis=0)):
                length=np.linalg.norm(end-start)
                if length < 1e-6: continue
                bays=max(1,round(length/cfg["pitch"]))
                mb.add([(*start,lo),(*end,lo),(*end,hi),(*start,hi)],[[0,1,2,3]],skin,
                       uv=[(.0175,0),(bays+.0175,0),(bays+.0175,levels),(.0175,levels)])
                if length<.6 or lod<2: continue
                u=(end-start)/length
                n=np.array([u[1],-u[0]])
                ang=math.atan2(u[1],u[0])
                def bar(x,y,z,width,depth,height,material):
                    pt=start+x*u+y*n
                    mb.box((*pt,z),(width/2,depth/2,height/2),ang,material)
                step=cfg["accent"]
                stone=style=="pier"
                for j in range(bays):
                    key=j==0 or (step and j%step==0)
                    if not key and not (b.hero or ov): continue
                    w,depth=(.46,.46) if stone and key else ((.16,.29) if key else (.066,.105))
                    bar(length*j/bays,depth*.46,(lo+hi)/2,w,depth,hi-lo,
                        STONE if stone and key else (VENT_FIN if style in ("jade","slate","bronze") else METAL))
                if style in ("smoke","jade","pier") and length>2:
                    for k in range(1,levels,2 if style=="smoke" else 1):
                        bar(length/2,.09,lo+k*(hi-lo)/levels,length,.23,.12,VENT_FIN if not stone else STONE)
                # Mechanical belt and corner returns, broken into sections at setbacks.
                if length>7 and hi-lo>24 and (ov or b.hero):
                    for end_x in (.16,length-.16):
                        bar(end_x,.15,(lo+hi)/2,.265,.35,hi-lo,METAL)
                    spacing=7+(i%5)
                    for lev in range(spacing,levels-1,spacing):
                        z21=lo+(hi-lo)*lev/levels
                        bar(length/2,.115,z21,length,.24,1.24,VENT_BACK)
                        for delta in (-.57,-.27,0,.27,.57):
                            bar(length/2,.29,z21+delta,length,.225,.081,METAL)
                    if style in ("jade","pier","bronze") and levels>5:
                        for lev in range(2,levels,3):
                            bar(length/2,.275,lo+(hi-lo)*lev/levels,length,.61,.142,METAL)
                vents=ov.get("curtain",{}).get("vents",[])
                if bays < 8: continue
                width = length*(bays-2)/bays
                for level in vents:
                    if level < lo or level+6 > hi: continue
                    bar(length/2,.05,level+3,width,.13,6,VENT_BACK)
                    for dz in np.linspace(.1,5.9,11):
                        bar(length/2,.19,level+dz,width,.21,.085,VENT_FIN)
            mb.uvs=old
        for c in cuts:
            zc = h * c; nxt = inset(body, ov.get("cut_in") or rng.uniform(1.2, 3.5), 150.0)
            if nxt is None or zc - z < 12: continue
            framed_wall(body, z, zc); b.roof(body, zc, parapet=1.2, pmat=METAL); body = nxt; z = zc
        framed_wall(body, z, h)
        if lod > 1 and h > 50 and not ov.get("plan") and rng.random() < 0.55:                        # 一半多的楼：立面正中一条不同材质的竖带，或两侧各一条
            b.strips(body, z, h - rng.uniform(0, 6), alt if rng.random() < 0.7 else METAL, frac=rng.uniform(0.16, 0.3), both=rng.random() < 0.35)
        if ov.get("fins"): b.pilasters(body, z, h, ov["fins"], w=0.45, depth=0.6, mat=METAL, min_edge=6.0)
        if lod > 1 and T == "office": b.pilasters(body, z, h, rng.uniform(7, 12), w=rng.uniform(0.6, 1.2), depth=0.5, mat=CONC)
        if lod > 1 and rng.random() < 0.6:                                 # 每隔若干层一道横向线脚
            b.ledges(body, z + fl * rng.integers(3, 8), h - 2, fl * rng.integers(4, 12), out=0.45, th=0.5, mat=METAL)
        # 塔冠
        k = {"flat": 0.1, "screen": 0.4, "slope": 0.7, "antenna": 0.95, "chisel": 2.0, "step": 3.0, "lantern": 4.0}.get(ov.get("crown"), rng.random()); crown = inset(body, rng.uniform(1.5, 4.0), 60.0)
        if k == 2.0:                                                       # 斜切的塔冠：一边高一边低
            hc = ov.get("hc") or h * 0.10; r0 = ring_of(body); dv_ = np.array([math.cos(long_axis(body) + ov.get("turn", 0.0)), math.sin(long_axis(body) + ov.get("turn", 0.0))]); t_ = r0 @ dv_; t_ = (t_ - t_.min()) / max(1e-6, t_.max() - t_.min()); n = len(r0)
            top = np.column_stack([r0, h + 1.5 + hc * t_]); mb.grid(np.stack([np.column_stack([r0, np.full(n, h)]), top]), mat, vmode="len"); _k = mb.cur; mb.cur = (0.16, 0.165, 0.175, _k[3]); mb.cap(top, CONC); mb.cur = _k   # 斜面用深灰的哑光面，不再整块反白
        elif k == 3.0:                                                     # 层层收进的塔冠
            b.roof(body, h, parapet=1.0, pmat=METAL); q = body; zz = h; hc = (ov.get("hc") or h * 0.12) / 3
            for _ in range(3):
                q = inset(q, math.sqrt(q.area) * 0.13, 30.0)
                if q is None: break
                b.walls(q, zz, zz + hc, mat); b.roof(q, zz + hc, parapet=0.8, pmat=METAL); zz += hc
            if q is not None and ov.get("mast", True): cx, cy = q.centroid.coords[0]; mb.cyl((cx, cy, zz), (cx, cy, zz + h * 0.08), 0.5, 0.12, n=8, mat=METAL)
        elif k == 4.0:                                                     # 发光的灯笼顶
            b.roof(body, h, parapet=1.0, pmat=METAL); q = crown or body; hc = ov.get("hc") or 9.0
            keep_ = mb.cur; mb.cur = (*(ov.get("lamp") or (1.0, 0.85, 0.55)), seed); b.walls(q, h, h + hc, ACCENT); mb.cur = keep_; b.roof(q, h + hc, parapet=0.6, pmat=METAL)
        elif crown is None or k < 0.25: b.roof(body, h, parapet=rng.uniform(1.2, 3.5), pmat=METAL); b.roof_stuff(body, h, 3 if h < 120 else 5, big=h > 120)
        elif k < 0.6:
            b.roof(body, h, parapet=1.2, pmat=METAL); hc = rng.uniform(4, 10); b.walls(crown, h, h + hc, LOUVER); b.roof(crown, h + hc, parapet=0.6, pmat=METAL); b.roof_stuff(crown, h + hc, 2)
        elif k < 0.85:
            b.roof(body, h, parapet=0, pmat=METAL); hc = ov.get("hc") or rng.uniform(6, 16); r0 = ring_of(body); c0 = np.asarray(body.centroid.coords[0]); n = len(r0)   # 斜顶/尖顶
            mb.grid(np.stack([np.column_stack([r0, np.full(n, h)]), np.column_stack([c0 + (r0 - c0) * rng.uniform(0.15, 0.6), np.full(n, h + hc)])]), mat, vmode="len")
            mb.cap(np.column_stack([c0 + (r0 - c0) * 0.3, np.full(n, h + hc)]), METAL)
        else:
            b.roof(body, h, parapet=1.2, pmat=METAL); hc = rng.uniform(5, 9); b.walls(crown, h, h + hc, mat); b.roof(crown, h + hc, parapet=1.0, pmat=METAL)
            cx, cy = crown.centroid.coords[0]; mb.cyl((cx, cy, h + hc), (cx, cy, h + hc + rng.uniform(12, 35)), 0.6, 0.15, n=8, mat=METAL)
        if h > 55: b.crown_lights(body, z, h, seed)
    elif T in ("restower", "slab"):
        tint = tuple(np.array(RESI_TINTS[rng.integers(0, len(RESI_TINTS))]) * rng.uniform(0.86, 1.08)); mb.cur = (*tint, seed); mb.uvs = (rng.uniform(0.65, 1.45), rng.uniform(0.9, 1.15))
        shop = rng.random() < 0.65
        b.walls(p, 0, 4.2 if shop else 1.0, SHOP if shop else CONC); z = 4.2 if shop else 1.0
        if shop: b.slab(outset(p, 1.1), 3.9, 4.2, CONC)
        if b.hero: b.deep_walls(p, z, h, fl, rng.uniform(3.0, 3.8), rng.uniform(1.1, 1.7), rng.uniform(0.9, 1.3), CONC, depth=0.3, balcony=rng.uniform(1.0, 1.5) if rng.random() < 0.8 else 0.0)   # 近景：凹窗 + 阳台
        else: b.walls(p, z, h, RESI if rng.random() < 0.72 else (OLD if h < 30 else OFFICE2))
        if lod > 1 and not b.hero: b.ledges(p, z + fl, h - 1, fl, out=rng.uniform(0.5, 1.2), th=0.18)              # 每层的阳台/空调挑板
        if lod > 1 and h > 30 and rng.random() < 0.7: b.strips(p, z, h + rng.uniform(0, 2.5), CONC, frac=rng.uniform(0.10, 0.18), depth=rng.uniform(0.9, 1.6), min_edge=14.0, both=rng.random() < 0.4)   # 楼梯间/电梯井的实墙竖带
        elif rng.random() < 0.5: b.ledges(p, z + fl * 3, h - 1, fl * 3, out=0.7, th=0.25)
        if T == "slab" and rng.random() < 0.45 and a < 1500:
            b.roof(p, h, parapet=0.4); mb.cur = (*TILE_TINTS[rng.integers(0, 5)], seed); b.hip(p, h + 0.4, rng.uniform(2.0, 3.6))
        else:
            b.roof(p, h, parapet=1.1); b.roof_stuff(p, h, 2 if T == "slab" else 3)
            if T == "restower" and rng.random() < 0.5:
                top = inset(p, rng.uniform(2, 4), 40.0)
                if top is not None: hc = rng.uniform(3, 7); b.walls(top, h, h + hc, RESI); b.roof(top, h + hc, parapet=0.6)
    elif T == "mall":
        mb.cur = (*OFFICE_TINTS[rng.integers(0, 8)], seed); mb.uvs = (rng.uniform(0.9, 1.4), 1.0)
        b.walls(p, 0, 5.5, SHOP); b.slab(outset(p, 1.2), 5.1, 5.5, CONC); b.walls(p, 5.5, h, OFFICE if rng.random() < 0.6 else GLASS2)
        b.roof(p, h, parapet=1.4); b.roof_stuff(p, h, 6, big=True)
        if rng.random() < 0.5: b.led_panel(p, 7.0, h - 1.0, seed)
    elif T == "bund":
        tint = ov.get("tint") or BUND_TINTS[rng.integers(0, 8)]; mb.cur = (*tint, seed); mb.uvs = tuple(ov["uv"]) if ov.get("uv") else (rng.uniform(0.8, 1.25), rng.uniform(0.9, 1.15))
        zb = min(6.5, h * 0.3); zc = h - min(4.0, h * 0.18)
        deep = lod > 1
        if deep: b.deep_walls(p, 0, zb, zb, 3.6 * rng.uniform(0.9, 1.2), 1.7, 1.3, STONE, depth=0.5, door=True)
        else: b.walls(p, 0, zb, BUNDBASE)
        b.slab(outset(p, 0.6 if not deep else 0.9), zb - 0.5, zb, BUND)                       # 粗石基座 + 腰线
        bw = {"narrow": BUND2, "wide": BUND3, "std": BUND}.get(ov.get("wall")) or ([BUND, BUND2, BUND3, BUND2][int(seed * 4) % 4] if lod > 1 else BUND)   # 三种外滩墙面
        if deep: bb, pw, sph = {BUND: (2.4, 1.15, 1.4), BUND2: (1.7, 0.75, 0.95), BUND3: (3.6, 1.2, 1.8)}[bw]; nfl = max(1, round((zc - zb) / (fl * mb.uvs[1]))); b.deep_walls(p, zb, zc, (zc - zb) / nfl, bb * mb.uvs[0], pw, sph, STONE, depth=0.42)
        else: b.walls(p, zb, zc, bw)
        b.slab(outset(p, 1.0), zc - 0.4, zc + 0.5, BUND); b.slab(outset(p, 0.5), zc - 1.1, zc - 0.4, BUND)   # 主体 + 大檐口
        if lod > 1 and not ov.get("f"):                                    # 普通的外滩老楼：壁柱 / 每层腰线 / 两者都有 / 中间一道大腰线，四种里挑
            kk = rng.random()
            if kk < 0.55: b.pilasters(p, zb, zc - 1.1, rng.uniform(4.5, 7.0), w=rng.uniform(0.7, 1.2), depth=rng.uniform(0.4, 0.8), mat=STONE, min_edge=12.0)
            if kk > 0.35: b.ledges(p, zb + fl, zc - 2.0, fl * (1 if kk > 0.6 else 2), out=rng.uniform(0.2, 0.4), th=0.3, mat=STONE)
            if 0.2 < kk < 0.5 and h > 22: zm = zb + (zc - zb) * 0.62; b.slab(outset(p, 0.7), zm, zm + 0.6, STONE)
        elif lod > 1: b.pilasters(p, zb, zc - 1.1, rng.uniform(4.5, 7.0), w=1.0, depth=0.6, mat=BUND, min_edge=12.0)
        attic = inset(p, 1.2, 40.0) or p
        b.walls(attic, zc + 0.5, h, bw if h - zc > 5.0 else STONE); b.slab(outset(attic, 0.4), h - 0.3, h + 0.3, BUND); b.roof(attic, h + 0.3, parapet=0.9, pmat=STONE)
        if lod > 1:                                                        # 外滩夜景：檐口和基座顶各一圈金色轮廓灯，屋顶旗杆
            keep_ = mb.cur; mb.cur = (1.0, 0.72, 0.34, seed)
            for (pp, zz) in ((outset(p, 1.05), zc + 0.5), (outset(p, 0.95), zb), (outset(attic, 0.45), h + 0.3)):
                r_ = ring_of(pp); n_ = len(r_)
                for i_ in range(n_):
                    a_, b_ = r_[i_], r_[(i_ + 1) % n_]; L_ = float(np.hypot(*(b_ - a_)))
                    if L_ > 1.5: mb.box(((a_[0] + b_[0]) / 2, (a_[1] + b_[1]) / 2, zz + 0.06), (L_ / 2, 0.05, 0.05), math.atan2(b_[1] - a_[1], b_[0] - a_[0]), ACCENT)
            mb.cur = keep_
            if a > 350 and x > -1440:                                      # 临江那一排：屋顶一根旗杆 + 红旗
                ee = _east_edges(p) if "_east_edges" in globals() else []; cx_, cy_ = attic.centroid.coords[0]; hp_ = rng.uniform(7, 11)
                mb.cyl((cx_, cy_, h + 0.3), (cx_, cy_, h + 0.3 + hp_), 0.09, 0.05, n=6, mat=METAL)
                mb.cur = (0.85, 0.08, 0.06, seed); mb.box((cx_ + 0.02, cy_ - 1.1, h + 0.3 + hp_ - 0.8), (0.02, 1.05, 0.7), 0.0, CONC); mb.cur = keep_
        if ov.get("f"): bund_features(b, mb, p, zb, zc, h, ov["f"], tint, seed)
        k = rng.random() if not ov.get("f") else 1.0
        if k < 0.35 and a > 500:                                           # 屋顶小塔楼
            tw = inset(attic, max(3.0, math.sqrt(a) * 0.28), 20.0)
            if tw is not None:
                ht = rng.uniform(5, 11); b.walls(tw, h, h + ht, BUND); b.slab(outset(tw, 0.5), h + ht - 0.4, h + ht + 0.2, BUND)
                mb.cur = (*TILE_TINTS[rng.integers(0, 5)], seed); b.hip(tw, h + ht + 0.2, rng.uniform(3, 7), over=0.3)
        else: b.roof_stuff(attic, h + 0.3, 2)
    else:                                                                  # 里弄、低层
        tint = tuple(np.array(OLD_TINTS[rng.integers(0, len(OLD_TINTS))]) * rng.uniform(0.84, 1.08)); mb.cur = (*tint, seed); mb.uvs = (rng.uniform(0.6, 1.5), rng.uniform(0.85, 1.2))
        shop = rng.random() < 0.6; zs = 3.6 if (shop and h > 6.5) else 0.0
        if zs:
            b.walls(p, 0, zs, SHOP)
            if lod > 1: b.slab(outset(p, 0.8), zs - 0.3, zs, CONC)
        wm = OLD if rng.random() < 0.7 else RESI
        if b.hero and h - zs > 5.5 and near_cam(x, y, 170.0): b.deep_walls(p, zs, h, fl, rng.uniform(2.6, 3.6), rng.uniform(0.9, 1.5), rng.uniform(0.9, 1.2), CONC, depth=0.25, balcony=rng.uniform(0.8, 1.2) if rng.random() < 0.5 else 0.0)   # 近景：凹窗，一半带阳台
        else: b.walls(p, zs, h, wm)
        if lod > 1 and not b.hero and h - zs > 6 and rng.random() < 0.6: b.ledges(p, zs + fl, h - 0.5, fl, out=rng.uniform(0.3, 0.9), th=0.15)       # 每层的挑板/晾衣架
        if T == "lilong" or rng.random() < 0.35:
            mb.cur = (*TILE_TINTS[rng.integers(0, 5)], seed); b.hip(p, h, rng.uniform(1.6, 3.6))
        else:
            b.roof(p, h, parapet=rng.uniform(0.5, 1.2)); b.roof_stuff(p, h, 2)
            if lod > 1 and a > 160 and rng.random() < 0.4:                      # 屋顶加盖的一层：颜色和楼身不一样
                top = inset(p, rng.uniform(1.2, 3.0), 40.0)
                if top is not None: hc = rng.uniform(2.6, 3.4); mb.cur = (*OLD_TINTS[rng.integers(0, len(OLD_TINTS))], seed); b.walls(top, h, h + hc, OLD); b.roof(top, h + hc, parapet=0.3)
    if T in ("slab", "lilong", "low", "mall", "office", "restower") and not ov.get("special") and (lod > 1 or rng.random() < 0.55 or is_neon(x, y)): b.signs(p, h, neon=is_neon(x, y))
    elif T in ("bund", "glass") and not ov.get("special") and is_neon(x, y) and h < 80: b.signs(p, h, neon=True)
    if ov.get("special"): SPECIALS[ov["special"]](b, mb, p, h, rng, ov.get("tint") or (1, 1, 1), seed)
    mb.cur = (1, 1, 1, 0); mb.uvs = (1, 1)
    return T

# ---------------------------------------------------------------- 有名有姓的楼的特殊部件
def _east_end(p, depth):
    x0, y0, x1, y1 = p.bounds; q = p.intersection(sbox(x1 - depth, y0, x1, y1)); c = q.centroid if not q.is_empty else p.centroid; return c.x, c.y
def _sq(cx, cy, half, ang):
    c, s_ = math.cos(ang), math.sin(ang); return Polygon([(cx + x * c - y * s_, cy + x * s_ + y * c) for x, y in ((-half, -half), (half, -half), (half, half), (-half, half))])
def sp_customs(b, mb, p, h, rng, tint, seed):          # 海关大楼：临江一端的钟楼，四面钟
    cx, cy = _east_end(p, 22); ang = long_axis(p); mb.cur = (*tint, seed); z = h
    for half, dz in ((8.0, 17.0), (7.0, 12.0), (5.2, 7.0), (3.6, 5.0)):
        q = _sq(cx, cy, half, ang); b.walls(q, z, z + dz, BUND); b.slab(outset(q, 0.5), z + dz - 0.5, z + dz + 0.2, BUND)
        if half == 7.0:
            for k in range(4):
                a = ang + k * math.pi / 2; d = np.array([math.cos(a), math.sin(a)]); c0 = np.array([cx, cy]) + d * (half + 0.05)
                mb.cur = (1, 1, 1, seed); mb.cyl((c0[0], c0[1], z + 6.5), (c0[0] + d[0] * 0.3, c0[1] + d[1] * 0.3, z + 6.5), 3.6, n=28, mat=CLOCK); mb.cur = (*tint, seed)
                tangent=np.array([-d[1],d[0]])
                def clockpt(t,r,off=.38):
                    return (*(c0+d*off+tangent*r*math.sin(t)),z+6.5+r*math.cos(t))
                for tick in range(60):
                    t=math.tau*tick/60
                    mb.cyl(clockpt(t,3.53),clockpt(t+math.tau/60,3.53),.145,n=6,mat=VENT_BACK)
                    mb.cyl(clockpt(t,2.65 if tick%5==0 else 3.12),clockpt(t,3.44),.105 if tick%5==0 else .045,n=5,mat=VENT_BACK)
                for t,r,w in [(math.tau*10.17/12,1.94,.16),(math.tau/6,2.84,.11)]:
                    mb.cyl(clockpt(t,-.45,.57),clockpt(t,r,.57),w,n=8,mat=VENT_BACK)
        z += dz + 0.2
    mb.cyl((cx, cy, z), (cx, cy, z + 9), 0.25, 0.08, n=6, mat=METAL)
def sp_hsbc(b, mb, p, h, rng, tint, seed):             # 汇丰银行：正中的大穹顶
    c = p.centroid; cx, cy = c.x + 6, c.y; mb.cur = (*tint, seed); z = h + 0.3
    mb.revolve([(10.5, 0), (10.5, 5.5), (11.2, 5.5), (11.2, 6.3), (9.6, 6.3)], 40, (cx, cy, z), mat=BUND, smooth=False)
    mb.cur = (0.80, 0.80, 0.78, seed); mb.sphere((cx, cy, z + 6.3), 9.6, 40, 12, mat=CONC, lat0=0, lat1=90)
    mb.revolve([(1.8, 15.5), (1.8, 19.0), (0.05, 21.5)], 12, (cx, cy, z), mat=CONC, smooth=False)
def sp_peace(b, mb, p, h, rng, tint, seed):            # 和平饭店：临江一端的塔楼和绿色四坡尖顶
    cx, cy = _east_end(p, 20); ang = long_axis(p); mb.cur = (*tint, seed); q = _sq(cx, cy, 8.5, ang)
    b.walls(q, h, h + 10, BUND); b.slab(outset(q, 0.5), h + 9.6, h + 10.3, BUND); r = ring_of(q); c0 = np.array([cx, cy])
    mb.cur = (0.30, 0.62, 0.48, seed); mb.grid(np.stack([np.column_stack([r, np.full(4, h + 10.3)]), np.column_stack([c0 + (r - c0) * 0.03, np.full(4, h + 29.0)])]), COPPER, vmode="len")
    mb.cyl((cx, cy, h + 29), (cx, cy, h + 34), 0.2, 0.05, n=6, mat=METAL)
def sp_boc(b, mb, p, h, rng, tint, seed):              # 中国银行：平缓的中式四角攒尖顶
    q = inset(p, 2.0, 40.0) or p; mb.cur = (0.32, 0.55, 0.45, seed); b.hip(q, h + 0.3, 7.0, mat=COPPER, over=1.2)
def sp_ziggurat(b, mb, p, h, rng, tint, seed):         # 上海大厦：层层收进的褐色砖楼
    mb.cur = (*tint, seed); q = p
    for k, f in enumerate((1.04, 1.10, 1.16)):
        q = inset(q, 3.5, 60.0)
        if q is None: break
        b.walls(q, h, h * f, BUND); b.slab(outset(q, 0.4), h * f - 0.4, h * f + 0.2, BUND); b.roof(q, h * f + 0.2, parapet=0.8, pmat=STONE); h = h * f
def sp_dome(b, mb, p, h, rng, tint, seed):             # 平安金融大厦：顶上的穹顶
    c = p.centroid; mb.cur = (*tint, seed); mb.revolve([(11, 0), (11, 8)], 32, (c.x, c.y, h), mat=BUND, smooth=False)
    mb.cur = (0.85, 0.84, 0.80, seed); mb.sphere((c.x, c.y, h + 8), 11, 32, 10, mat=CONC, lat0=0, lat1=90); mb.cyl((c.x, c.y, h + 19), (c.x, c.y, h + 33), 0.5, 0.1, n=6, mat=METAL)
def sp_globes(b, mb, p, h, rng, tint, seed):           # 国际会议中心：两头各一个玻璃球
    ang = long_axis(p); u = np.array([math.cos(ang), math.sin(ang)]); c = np.asarray(p.centroid.coords[0]); r = ring_of(p); L = (r - c) @ u
    mb.cur = (1, 1, 1, seed)
    for s_, rad in ((L.max() - 12, 25.5), (L.min() + 10, 19.0)):
        cc = c + u * s_; mb.sphere((cc[0], cc[1], rad * 0.95), rad, 64, 32, mat=GLOBE, ucells=28, vmode="len", vcells=14)
def sp_led(b, mb, p, h, rng, tint, seed):              # 震旦、花旗：朝江一面的整幅灯光幕墙
    r = ring_of(p); n = len(r); best = None; d = np.array([-0.96, 0.28])
    for i in range(n):
        a, c = r[i], r[(i + 1) % n]; e = c - a; L = np.hypot(*e)
        if L < 12: continue
        nrm = np.array([e[1], -e[0]]) / L; sc = float(nrm @ d) * L
        if best is None or sc > best[0]: best = (sc, a, c, nrm)
    if best is None: return
    _, a, c, nrm = best; a = a + nrm * 0.8; c = c + nrm * 0.8; z0, z1 = h * 0.22, h * 0.96
    mb.cur = (*tint, seed); mb.uvs = (1, 1); L = float(np.hypot(*(c - a)))
    mb.add(np.array([[a[0], a[1], z0], [c[0], c[1], z0], [c[0], c[1], z1], [a[0], a[1], z1]]), np.array([[0, 1, 2, 3]]), LED, False, np.array([[0, 0], [L, 0], [L, z1 - z0], [0, z1 - z0]]))
# ---------------------------------------------------------------- 外滩逐栋的立面特征（柱廊、拱窗、山花、塔亭、红砖腰线）
def _east_edges(p, min_len=7.0):
    r = ring_of(p); n = len(r); out = []
    for i in range(n):
        a, c = r[i], r[(i + 1) % n]; e = c - a; L = float(np.hypot(*e))
        if L < min_len: continue
        d = e / L; nrm = np.array([d[1], -d[0]])
        if nrm[0] > 0.5: out.append((a, d, nrm, L))
    return sorted(out, key=lambda t: -t[3])
def _vfan(mb, a, d, nrm, pts, off, mat):
    """贴在墙外的一块竖直多边形。pts: [(沿墙距离, 高度)]，凸的，从外面看逆时针。"""
    V = np.array([[a[0] + d[0] * u + nrm[0] * off, a[1] + d[1] * u + nrm[1] * off, z] for u, z in pts]); k = len(pts)
    mb.add(V, np.array([[0, i, i + 1] for i in range(1, k - 1)], np.int32), mat, False)
def _turret(b, mb, cx, cy, z, ang, style, r, ht, tint, seed):
    q = _sq(cx, cy, r, ang); mb.cur = (*tint, seed)
    if style in ("dome", "black"):
        mb.revolve([(r, 0), (r, ht * 0.55), (r * 1.08, ht * 0.55), (r * 1.08, ht * 0.62)], 20, (cx, cy, z), mat=STONE, smooth=False)
        mb.cur = (*((0.10, 0.10, 0.11) if style == "black" else (0.42, 0.47, 0.44)), seed)
        mb.sphere((cx, cy, z + ht * 0.62), r * 0.98, 20, 8, mat=CONC, lat0=0, lat1=90); mb.cyl((cx, cy, z + ht * 0.62 + r * 0.95), (cx, cy, z + ht * 0.62 + r * 0.95 + 2.5), 0.18, 0.04, n=6, mat=METAL)
    elif style == "cupola":                                          # 方亭 + 四根角柱 + 小圆顶（巴洛克塔亭）
        b.slab(outset(q, 0.3), z, z + 0.5, STONE)
        for k in range(4):
            a_ = ang + math.pi / 4 + k * math.pi / 2; mb.cyl((cx + math.cos(a_) * r * 1.2, cy + math.sin(a_) * r * 1.2, z + 0.5), (cx + math.cos(a_) * r * 1.2, cy + math.sin(a_) * r * 1.2, z + ht * 0.6), 0.32, n=8, mat=STONE)
        b.walls(_sq(cx, cy, r * 0.62, ang), z + 0.5, z + ht * 0.6, STONE); b.slab(outset(q, 0.45), z + ht * 0.6, z + ht * 0.6 + 0.6, STONE)
        mb.cur = (0.30, 0.33, 0.34, seed); mb.sphere((cx, cy, z + ht * 0.6 + 0.6), r * 0.85, 16, 8, mat=CONC, lat0=0, lat1=90); mb.cyl((cx, cy, z + ht * 0.6 + r * 0.8), (cx, cy, z + ht * 0.6 + r * 0.8 + 3.0), 0.2, 0.04, n=6, mat=METAL)
    elif style == "pavilion":                                        # 方台 + 四坡尖顶
        b.walls(q, z, z + ht * 0.55, STONE); b.slab(outset(q, 0.4), z + ht * 0.55 - 0.3, z + ht * 0.55 + 0.3, STONE)
        mb.cur = (0.36, 0.20, 0.16, seed); mb.revolve([(r * 1.5, ht * 0.55 + 0.3), (0.05, ht * 1.25)], 4, (cx, cy, z), mat=TILE, smooth=False, a0=ang + math.pi / 4)
    else:                                                            # spire：八角塔 + 尖锥
        mb.revolve([(r, 0), (r, ht * 0.5), (r * 1.1, ht * 0.5), (r * 1.1, ht * 0.56)], 8, (cx, cy, z), mat=STONE, smooth=False, a0=ang)
        mb.cur = (0.28, 0.30, 0.30, seed); mb.revolve([(r * 1.05, ht * 0.56), (0.05, ht * 1.5)], 8, (cx, cy, z), mat=CONC, smooth=False, a0=ang)
def bund_features(b, mb, p, zb, zc, h, f, tint, seed):
    E = _east_edges(p)
    if not E: return
    a, d, nrm, L = E[0]; ang = math.atan2(d[1], d[0]); dark = (0.07, 0.08, 0.10); mid = a + d * L / 2
    def cols(spec):                                                  # 一排巨柱 + 柱顶横梁（+ 山花）
        frac = spec.get("frac", 0.6); n = spec.get("n") or max(2, int(L * frac / 4.2) + 1); z0 = spec.get("z0", zb); z1 = spec.get("z1", zc - 1.3); r_ = spec.get("r", 0.55); span = L * frac; off = 1.15
        mb.cur = (*spec.get("tint", tint), seed)
        for k in range(n):
            u = L / 2 - span / 2 + span * k / (n - 1); c = a + d * u + nrm * off
            mb.cyl((c[0], c[1], z0), (c[0], c[1], z1), r_, r_ * 0.86, n=12, mat=STONE, caps=False); mb.box((c[0], c[1], z0 + 0.25), (r_ * 1.35, r_ * 1.35, 0.25), ang, STONE); mb.box((c[0], c[1], z1 - 0.3), (r_ * 1.3, r_ * 1.3, 0.3), ang, STONE)
        c = mid + nrm * off * 0.6; mb.box((c[0], c[1], z1 + 0.55), (span / 2 + 1.0, off * 0.6 + r_ + 0.2, 0.55), ang, STONE); mb.box((c[0], c[1], z0 - 0.2), (span / 2 + 1.0, off * 0.6 + r_ + 0.3, 0.2), ang, STONE)
        if spec.get("pediment"):
            w = span / 2 + 1.0; hp_ = w * 0.42; u0, u1 = L / 2 - w, L / 2 + w; zt = z1 + 1.1; o2 = off + r_ + 0.2
            _vfan(mb, a, d, nrm, [(u0, zt), (u1, zt), (L / 2, zt + hp_)], o2, STONE)
            for ua, ub in ((u0, L / 2), (L / 2, u1)):                # 山花的两片斜屋面
                za, zb_ = (zt, zt + hp_) if ua == u0 else (zt + hp_, zt); P = [a + d * ua + nrm * o2, a + d * ub + nrm * o2, a + d * ub, a + d * ua]
                mb.add(np.array([[P[0][0], P[0][1], za], [P[1][0], P[1][1], zb_], [P[2][0], P[2][1], zb_], [P[3][0], P[3][1], za]]), np.array([[0, 1, 2, 3]], np.int32), STONE, False)
    def arches(z0, zs, w, step, edges):                              # 一排拱窗/拱门
        mb.cur = (*dark, seed)
        for a_, d_, n_, L_ in edges:
            nb = max(1, int((L_ - 1.5) / step))
            for k in range(nb):
                uc = L_ / 2 + (k - (nb - 1) / 2) * step; r_ = w / 2
                pts = [(uc - r_, z0), (uc + r_, z0), (uc + r_, zs)] + [(uc + r_ * math.cos(t), zs + r_ * math.sin(t)) for t in np.linspace(0, math.pi, 9)[1:]]
                _vfan(mb, a_, d_, n_, pts, 0.07, GLASS2)
        mb.cur = (*tint, seed)
    for key, spec in f.items():
        if key == "cols": cols(spec)
        elif key == "portico": cols({"z0": 0.9, "z1": spec.get("z1", zb + (zc - zb) * 0.45), "frac": spec.get("frac", 0.36), "n": spec.get("n", 6), "r": 0.7, "pediment": spec.get("pediment", False)})
        elif key == "arches": arches(0.5, zb * spec.get("k", 0.55), spec.get("w", 2.8), spec.get("step", 4.6), E if spec.get("all") else E[:1])
        elif key == "arches2": arches(zb + 0.8, zb + 0.8 + spec.get("h", 3.0), spec.get("w", 2.4), spec.get("step", 4.6), E if spec.get("all") else E[:1])
        elif key == "turrets":
            pts_ = [(e[0], e) for e in E] + [(e[0] + e[1] * e[3], e) for e in E]; ys = [q[0][1] for q in pts_]; S = pts_[int(np.argmin(ys))]; N = pts_[int(np.argmax(ys))]; r_ = spec.get("r", 3.2); c0 = np.asarray(p.centroid.coords[0])
            where = {"ends": [S, N], "n": [N], "s": [S], "center": [(mid, E[0])]}.get(spec.get("at", "ends"), [])
            for pt, e in where:
                c = pt - e[2] * (r_ + 1.6); c = c + (c0 - c) / max(1e-6, np.hypot(*(c0 - c))) * (r_ + 0.5) if spec.get("at") != "center" else pt - e[2] * (r_ + 2.5)
                _turret(b, mb, c[0], c[1], h + 0.3, ang, spec.get("style", "cupola"), r_, spec.get("h", 7.0), tint, seed)
            if spec.get("at") == "roof": _turret(b, mb, c0[0], c0[1], h + 0.3, ang, spec.get("style", "dome"), r_, spec.get("h", 7.0), tint, seed)
        elif key == "bands":                                         # 每层一道异色腰线（红砖 / 白石）
            mb.cur = (*spec.get("tint", (0.55, 0.20, 0.16)), seed); z = zb + spec.get("step", 4.0)
            while z < zc - 1.5: b.slab(outset(p, 0.12), z - spec.get("th", 0.35), z + spec.get("th", 0.35), STONE); z += spec.get("step", 4.0)
            mb.cur = (*tint, seed)
        elif key == "fins": mb.cur = (*tint, seed); b.pilasters(p, zb, h + spec.get("up", 1.2), spec.get("step", 3.2), w=0.55, depth=0.55, mat=STONE, min_edge=8.0)
        elif key == "block":                                         # 正中高出一截的体块（装饰艺术式的收顶）
            q = inset(p, math.sqrt(p.area) * spec.get("k", 0.24), 30.0)
            if q is not None: mb.cur = (*tint, seed); b.walls(q, h, h + spec.get("h", 6.0), STONE); b.slab(outset(q, 0.4), h + spec.get("h", 6.0) - 0.3, h + spec.get("h", 6.0) + 0.3, STONE); b.roof(q, h + spec.get("h", 6.0) + 0.3, parapet=0.8, pmat=STONE)
        elif key == "gables":                                        # 一排尖顶山墙（哥特式）
            mb.cur = (*tint, seed); w = spec.get("w", 6.0)
            for a_, d_, n_, L_ in E:
                nb = max(1, int(L_ / (w + 1.5)))
                for k in range(nb):
                    uc = L_ / 2 + (k - (nb - 1) / 2) * (w + 1.5); _vfan(mb, a_, d_, n_, [(uc - w / 2, zc), (uc + w / 2, zc), (uc + w / 2, h), (uc, h + w * 0.8), (uc - w / 2, h)], 0.25, STONE)
            mb.cur = (*spec.get("roof", (0.25, 0.26, 0.28)), seed); b.hip(inset(p, 0.8, 20.0) or p, h + 0.3, spec.get("rise", 6.5), mat=TILE, over=0.2)
        elif key == "mansard": mb.cur = (*spec.get("tint", (0.22, 0.23, 0.25)), seed); b.hip(inset(p, 0.6, 20.0) or p, h + 0.3, spec.get("rise", 4.5), mat=TILE, over=0.2)
        elif key == "balconies":
            mb.cur = (*dark, seed)
            for k_ in spec.get("at", (0.3, 0.8)): z = zb + (zc - zb) * k_; b.slab(outset(p, 0.9), z - 0.12, z + 0.12, METAL)
    mb.cur = (*tint, seed)
def sp_signal(b, mb, p, h, rng, tint, seed):            # 外滩气象信号台：矮房子上一座圆塔，红褐色横条，顶上桅杆
    c = p.centroid; mb.cur = (*tint, seed); mb.revolve([(3.4, 0), (3.4, 2.0), (3.0, 2.0), (2.7, 27.0), (3.5, 27.0), (3.5, 28.0), (2.2, 28.0), (2.2, 31.5), (2.6, 31.5), (0.3, 34.5)], 20, (c.x, c.y, h), mat=BUND, smooth=False)
    mb.cur = (0.50, 0.24, 0.18, seed)
    for z in range(5, 26, 4): mb.revolve([(3.06 - z * 0.011, z), (3.06 - z * 0.011, z + 0.9)], 20, (c.x, c.y, h), mat=BUND, smooth=False)
    mb.cur = (0.2, 0.2, 0.2, seed); mb.cyl((c.x, c.y, h + 34), (c.x, c.y, h + 49), 0.22, 0.06, n=6, mat=METAL); mb.cyl((c.x - 3, c.y, h + 42), (c.x + 3, c.y, h + 42), 0.08, n=4, mat=METAL)
def extras(mb):
    """陈毅广场的陈毅像（像高 5.6 米）。桥、纪念塔、环形天桥在 standalone() 里。"""
    # 陈毅广场的陈毅像：石座 + 5.6 米高的青铜立像（只做体块，不做面部）
    sx, sy = -1338.0, 128.0; mb.cur = (0.55, 0.30, 0.24, 0.1); mb.box((sx, sy, 2.0), (1.7, 1.7, 2.0), 0.0, BUND); mb.cur = (0.16, 0.15, 0.13, 0.1)
    mb.cyl((sx, sy, 4.0), (sx, sy, 7.4), 0.75, 0.55, n=10, mat=METAL); mb.cyl((sx, sy, 7.4), (sx, sy, 8.9), 0.62, 0.42, n=10, mat=METAL); mb.sphere((sx, sy, 9.25), 0.38, 12, 8, mat=METAL)
    mb.cur = (1, 1, 1, 0)
SPECIALS = {"customs": sp_customs, "hsbc": sp_hsbc, "peace": sp_peace, "boc": sp_boc, "ziggurat": sp_ziggurat, "dome": sp_dome, "globes": sp_globes, "led": sp_led, "signal": sp_signal}

def standalone(mb):
    """不依附某栋楼的东西：外白渡桥、人民英雄纪念塔、陆家嘴环形天桥。"""
    mb.cur = (1, 1, 1, 0.5); mb.uvs = (1, 1)
    A = np.array([-1354.0, 570.0]); Bp = np.array([-1325.0, 675.0]); u = (Bp - A) / np.hypot(*(Bp - A)); v = np.array([-u[1], u[0]]); L = float(np.hypot(*(Bp - A))); zd = 6.5
    P3 = lambda s_, t, z: (A[0] + u[0] * s_ + v[0] * t, A[1] + u[1] * s_ + v[1] * t, z)
    deck = [tuple(A - v * 9.5 - u * 8), tuple(A + v * 9.5 - u * 8), tuple(Bp + v * 9.5 + u * 8), tuple(Bp - v * 9.5 + u * 8)]
    mb.prism(deck if Polygon(deck).exterior.is_ccw else deck[::-1], zd - 1.2, zd, CONC, mat_bot=CONC)
    for s_ in (0.0, L / 2, L): mb.box((*(A + u * s_), zd / 2 - 0.6), (2.2, 10.5, zd / 2 - 0.6), math.atan2(u[1], u[0]), CONC)
    for span in range(2):
        s0 = span * L / 2 + 1.0; SL = L / 2 - 2.0; K = 10
        for t in (-8.0, 8.0):
            top = [P3(s0 + SL * k / K, t, zd + 1.2 + 9.5 * math.sin(math.pi * k / K) ** 0.8) for k in range(K + 1)]; bot = [P3(s0 + SL * k / K, t, zd + 0.4) for k in range(K + 1)]
            for k in range(K):
                mb.cyl(top[k], top[k + 1], 0.42, n=6, mat=STEEL); mb.cyl(bot[k], bot[k + 1], 0.38, n=6, mat=STEEL)
                if 0 < k: mb.cyl(bot[k], top[k], 0.26, n=6, mat=STEEL)
                mb.cyl(bot[k], top[k + 1], 0.2, n=6, mat=STEEL) if k < K / 2 else mb.cyl(top[k], bot[k + 1], 0.2, n=6, mat=STEEL)
        for k in range(3, K - 2):                                           # 顶上的横撑
            z = zd + 1.2 + 9.5 * math.sin(math.pi * k / K) ** 0.8; mb.cyl(P3(s0 + SL * k / K, -8, z), P3(s0 + SL * k / K, 8, z), 0.22, n=6, mat=STEEL)
    # 人民英雄纪念塔：三片向上收的石碑
    cx, cy = -1288.0, 528.0; mb.cur = (0.86, 0.84, 0.80, 0.3)
    mb.revolve([(13, 0), (13, 1.2), (10, 1.2), (10, 2.4)], 32, (cx, cy, 0), mat=CONC, smooth=False); mb.cap(np.column_stack([cx + 10 * np.cos(np.arange(32) * np.pi / 16), cy + 10 * np.sin(np.arange(32) * np.pi / 16), np.full(32, 2.4)]), CONC)
    for k in range(3):
        a = k * 2 * math.pi / 3 + 0.4; mb.cyl((cx + 3.4 * math.cos(a), cy + 3.4 * math.sin(a), 2.4), (cx + 1.0 * math.cos(a), cy + 1.0 * math.sin(a), 60.0), 2.4, 0.7, n=4, mat=CONC, smooth=False)
    # 陆家嘴环形天桥（明珠环）
    cx, cy, R_ = -350.0, 63.0, 53.0; mb.cur = (0.9, 0.9, 0.9, 0.2)
    mb.revolve([(R_ + 4.2, 5.6), (R_ + 4.2, 6.4), (R_ - 4.2, 6.4), (R_ - 4.2, 5.6), (R_ + 4.2, 5.6)], 96, (cx, cy, 0), mat=CONC, smooth=False)
    for rr in (R_ + 4.1, R_ - 4.1): mb.revolve([(rr, 6.4), (rr, 7.6)], 96, (cx, cy, 0), mat=GLASS2, smooth=False)
    mb.cur = (0.6, 0.85, 1.0, 0.2); mb.revolve([(R_ + 4.3, 5.9), (R_ + 4.3, 6.2)], 96, (cx, cy, 0), mat=ACCENT, smooth=False); mb.cur = (0.9, 0.9, 0.9, 0.2)
    for k in range(16):
        a = k * math.pi / 8 + 0.2; mb.cyl((cx + R_ * math.cos(a), cy + R_ * math.sin(a), 0), (cx + R_ * math.cos(a), cy + R_ * math.sin(a), 5.6), 0.7, n=10, mat=CONC)

mbs = {1: MB(), 2: MB()}; replaced = []; count = {}; rng0 = np.random.default_rng(20261211)
OVMAP = {}; DROP = set()
for o in OV.get("buildings", []):
    near = np.nonzero(np.hypot(cen[:, 0] - o["x"], cen[:, 1] - o["y"]) < o.get("r", 32.0))[0]
    if len(near):
        main = int(near[np.argmax(AR[near])]) if o["h"] >= 100 else int(near[np.argmin(np.hypot(cen[near, 0] - o["x"], cen[near, 1] - o["y"]))]); OVMAP[main] = o   # 高楼取最大的一块，矮楼取最近的一栋
        if o["h"] >= 100: DROP.update(int(k) for k in near if k != main and AR[k] < 0.5 * AR[main])       # 同一栋塔楼的零碎小块去掉
print(f"[细化] 参数表对上 {len(OVMAP)} / {len(OV.get('buildings', []))} 栋")
FOOT_P = []; FOOT_N = []
for i in sel:
    x, y = cen[i]
    if clear is not None and clear.contains(Point(x, y)): continue
    if int(i) in DROP: replaced.append(i); continue
    p = footprint(i)
    if p is None: continue
    if R1[0] - 150 < x < R1[1] + 150 and R1[2] - 150 < y < R1[3] + 150: _fr = ring_of(p); FOOT_P.append(_fr); FOOT_N.append(len(_fr))
    lod = 2 if (inr(x, y, R1) or near_cam(x, y, 380.0)) else 1; rng = np.random.default_rng(int(rng0.integers(1 << 31)) + int(i))
    ov = OVMAP.get(int(i))
    h = float(ov["h"]) if ov and ov.get("h") else float(H[i])
    T = None
    for _try in range(10):                                                 # 个别轮廓太碎会失败：换个随机数再试几次（先在临时网格里搭，成功了才并进去）
        try:
            _tmp = MB(); T = build_one(_tmp, i, p, h, lod, np.random.default_rng(int(i) * 7 + _try) if _try else rng, ov); A_ = _tmp.arrays(); break
        except Exception as ex:
            _err = ex
            if os.environ.get('DBG') and _try == 0: import traceback; traceback.print_exc()
    if T is not None: mbs[lod].stamp(A_, (0.0, 0.0, 0.0))
    try:
        if T is None: raise _err
    except Exception as ex:
        print("跳过", i, (ov or {}).get("name"), round(float(h)), ex); continue
    replaced.append(i); count[T] = count.get(T, 0) + 1
standalone(mbs[2]); extras(mbs[2])
out = {}
for lod, mb in mbs.items():
    for k, v in mb.arrays().items(): out[f"r{lod}_{k}"] = v
np.savez_compressed(ROOT/"assets3d/core_foot.npz", pts=np.concatenate(FOOT_P).astype(np.float32), n=np.array(FOOT_N, np.int32))   # 一圈楼的轮廓：街道层摆花坛、停车时要避开
np.savez_compressed(ROOT/"assets3d/core_buildings.npz", replaced=np.array(replaced, dtype=np.int32), **out)
names = {"glass": "玻璃幕墙塔楼", "office": "写字楼", "restower": "高层住宅", "slab": "多层住宅", "mall": "商场", "bund": "外滩老楼", "lilong": "里弄小楼", "low": "低层"}
print(f"[细化] {len(replaced):,} 栋  一圈 {mbs[2].tris():,} 面  二圈 {mbs[1].tris():,} 面  {time.time()-t0:.1f}s")
print("[细化] 分类: " + "  ".join(f"{names[k]} {v}" for k, v in sorted(count.items(), key=lambda kv: -kv[1])))
(ROOT/"assets3d/core_buildings.json").write_text(json.dumps({"buildings": len(replaced), "by_type": {names[k]: v for k, v in count.items()}, "tris_ring1": mbs[2].tris(), "tris_ring2": mbs[1].tris()}, ensure_ascii=False, indent=1))
