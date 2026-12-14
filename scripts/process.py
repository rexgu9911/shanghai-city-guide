"""把原始数据处理成 Blender 能直接读的网格数组。
输入 data/raw/*、data/processed/ghsl_height.npy、sat_*.jpg   输出 data/processed/city.npz + stats.json
坐标：以锚点为原点的本地米制，X 向东，Y 向北，Z 向上，1 单位 = 1 米。"""
import json, math, random, time
from pathlib import Path
import numpy as np
from pyproj import Transformer
from shapely.geometry import shape, Polygon, MultiPolygon, LineString, Point
from shapely.ops import unary_union, polygonize
from shapely import make_valid
from scipy.spatial import cKDTree
import mapbox_earcut as earcut
from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT/"config.json").read_text(encoding="utf-8")); A = CFG["anchor"]; B = CFG["bbox"]
LOCAL = f"+proj=tmerc +lat_0={A['lat']} +lon_0={A['lon']} +k=1 +x_0=0 +y_0=0 +ellps=WGS84"
T = Transformer.from_crs("EPSG:4326", LOCAL, always_xy=True); TI = Transformer.from_crs(LOCAL, "EPSG:4326", always_xy=True)
TM = Transformer.from_crs(LOCAL, "ESRI:54009", always_xy=True)
rng = random.Random(20261209); nrng = np.random.default_rng(20261209)
t0 = time.time()
LANDMARKS = {"东方明珠电视塔": "pearl", "上海中心大厦": "shtower", "金茂大厦": "jinmao", "上海环球金融中心": "swfc"}

def proj(coords):
    c = np.asarray(coords, dtype=float)[:, :2]
    x, y = T.transform(c[:, 0], c[:, 1]); return np.column_stack([x, y])
def to_float(v):
    try: return float(str(v).replace("m", "").strip().split(";")[0])
    except Exception: return None

# ---------- 楼栋 ----------
gj = json.loads((ROOT/"data/raw/overture_buildings.geojson").read_text(encoding="utf-8"))
polys, known_h, src, landmarks = [], [], [], {}
for ft in gj["features"]:
    p = ft["properties"]
    if p.get("is_underground"): continue
    g = shape(ft["geometry"])
    nm = (p.get("names") or {}).get("primary") or ""
    if nm in LANDMARKS:
        c = proj([(g.centroid.x, g.centroid.y)])[0]
        landmarks[LANDMARKS[nm]] = {"name": nm, "x": round(float(c[0]), 1), "y": round(float(c[1]), 1), "height": to_float(p.get("height"))}
        continue
    parts = list(g.geoms) if isinstance(g, MultiPolygon) else [g]
    h = to_float(p.get("height")); fl = to_float(p.get("num_floors"))
    if h is None and fl: h = fl * 3.3 + 1.0
    ds = "osm" if (p.get("sources") or [{}])[0].get("dataset") == "OpenStreetMap" else "ml"
    for part in parts:
        try: pg = Polygon(proj(part.exterior.coords), [proj(r.coords) for r in part.interiors])
        except Exception: continue
        if not pg.is_valid: pg = make_valid(pg)
        for q in (list(pg.geoms) if hasattr(pg, "geoms") else [pg]):
            if isinstance(q, Polygon) and q.area > 12:
                polys.append(q); known_h.append(h if h and 2 < h < 700 else None); src.append(ds)
# 地标占地范围内的零碎楼块去掉（地标用代码单独建）
# These four local offsets are schematic fallbacks for this Shanghai preset only.
for key,xy in {"pearl":(-432,243),"shtower":(140,-460),"jinmao":(153,-272),"swfc":(309,-346)}.items():
    if key not in landmarks:
        print("Using approximate anchor for", key)
        landmarks[key]=dict(x=xy[0],y=xy[1],name=key,height=None)
lm_pts = [Point(v["x"], v["y"]).buffer(75 if k == "pearl" else 45) for k, v in landmarks.items()]
keep = [i for i, q in enumerate(polys) if not any(b.contains(q.centroid) for b in lm_pts)]
polys = [polys[i] for i in keep]; known_h = [known_h[i] for i in keep]; src = [src[i] for i in keep]
n = len(polys)
if not n: raise ValueError("No building polygons in input")
area = np.array([q.area for q in polys]); cen = np.array([[q.centroid.x, q.centroid.y] for q in polys])
kh = np.array([h if h else np.nan for h in known_h]); has = ~np.isnan(kh)
print(f"楼栋 {n:,}   地图上写了高度的 {has.sum():,} ({100*has.mean():.1f}%)   OSM {src.count('osm'):,}  其他来源 {src.count('ml'):,}")
print("地标:", {k: (v["x"], v["y"]) for k, v in landmarks.items()})

# 推算高度：1) 地图上有就用  2) 查楼高栅格（100 米一格的平均楼高） 3) 看邻居  4) 全城中位
gh = np.load(ROOT/"data/processed/ghsl_height.npy"); gm = json.loads((ROOT/"data/processed/ghsl_height.json").read_text(encoding="utf-8"))["transform"]
mx, my = TM.transform(cen[:, 0], cen[:, 1])
col = np.clip(((mx - gm[2]) / gm[0]).astype(int), 0, gh.shape[1] - 1); row = np.clip(((my - gm[5]) / gm[4]).astype(int), 0, gh.shape[0] - 1)
cell_h = gh[row, col]
tree = cKDTree(cen[has]); kh_k = kh[has]; city_med = float(np.median(kh_k)) if has.any() else 18.0
height = kh.copy(); how = np.zeros(n, dtype=np.int8)   # 0 地图 1 栅格 2 邻居 3 全城 4 小屋
nb = tree.query_ball_point(cen, r=400)
for i in np.where(~has)[0]:
    a = area[i]
    if a < 60: height[i] = rng.uniform(4, 8); how[i] = 4; continue
    if cell_h[i] > 3:
        base = float(cell_h[i]); how[i] = 1
        if a < 150: base *= 0.6
        elif a > 4000: base *= 0.8          # 整块小区的轮廓，压低一点
    elif len(nb[i]) >= 8: base = float(np.median(kh_k[nb[i]])); how[i] = 2
    else: base = city_med; how[i] = 3
    height[i] = max(4.0, min(base * rng.uniform(0.8, 1.25), 220.0))
names = ["地图标注", "楼高栅格", "看邻居", "全城中位", "小屋估算"]
print("高度来源: " + " | ".join(f"{names[k]} {int((how==k).sum()):,}" for k in range(5)))
print(f"高度: 中位 {np.median(height):.1f} m   超过 100 m 的 {int((height>100).sum()):,} 栋   最高 {height.max():.0f} m")

def extrude(pg, h, vo):
    rings = [np.asarray(pg.exterior.coords)[:-1]] + [np.asarray(r.coords)[:-1] for r in pg.interiors]
    rings = [r for r in rings if len(r) >= 3]
    if not rings: return None
    pts = np.vstack(rings); ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
    tri = earcut.triangulate_float64(pts, ends).reshape(-1, 3)
    if len(tri) == 0: return None
    m = len(pts)
    v = np.vstack([np.column_stack([pts, np.zeros(m)]), np.column_stack([pts, np.full(m, h)])])
    faces = [tri + m]; uvs = [np.zeros((len(tri), 3, 2))]; s = 0
    for e in ends:
        k = np.arange(s, e); k2 = np.roll(k, -1)
        seg = np.linalg.norm(pts[k2] - pts[k], axis=1); d0 = np.concatenate([[0], np.cumsum(seg)[:-1]]); d1 = d0 + seg
        z0 = np.zeros(len(k)); z1 = np.full(len(k), h)
        faces.append(np.column_stack([k, k2, k2 + m])); uvs.append(np.stack([np.column_stack([d0, z0]), np.column_stack([d1, z0]), np.column_stack([d1, z1])], axis=1))
        faces.append(np.column_stack([k, k2 + m, k + m])); uvs.append(np.stack([np.column_stack([d0, z0]), np.column_stack([d1, z1]), np.column_stack([d0, z1])], axis=1))
        s = e
    return v, np.vstack(faces) + vo, np.vstack(uvs)

V, F, UV, FB = [], [], [], []; vo = 0
for i, (pg, h) in enumerate(zip(polys, height)):
    r = extrude(pg, float(h), vo)
    if r is None: continue
    V.append(r[0]); F.append(r[1]); UV.append(r[2]); FB.append(np.full(len(r[1]), i, dtype=np.int32)); vo += len(r[0])
bV = np.vstack(V).astype(np.float32); bF = np.vstack(F).astype(np.int32); bUV = np.vstack(UV).astype(np.float32); bFB = np.concatenate(FB)
brand = nrng.random((n, 2)).astype(np.float32)   # 每栋楼两个随机数：亮灯比例、灯光冷暖
bx0, by0 = proj([(121.4832, 31.2330)])[0]; bx1, by1 = proj([(121.4872, 31.2445)])[0]
bund = (cen[:, 0] > bx0) & (cen[:, 0] < bx1) & (cen[:, 1] > by0) & (cen[:, 1] < by1)
brand[bund, 1] = 2.5                              # 第二个数大于 1.5 表示外滩老建筑，材质里单独处理
print(f"外滩老建筑: {int(bund.sum())} 栋")
print(f"楼栋网格: {len(bV):,} 顶点  {len(bF):,} 三角面")

# ---------- 水、绿地、路 ----------
def flat_mesh(geoms, z):
    V, F, vo = [], [], 0
    for g in geoms:
        for pg in (list(g.geoms) if hasattr(g, "geoms") else [g]):
            if not isinstance(pg, Polygon) or pg.area < 30: continue
            rings = [np.asarray(pg.exterior.coords)[:-1]] + [np.asarray(r.coords)[:-1] for r in pg.interiors]
            pts = np.vstack(rings); ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
            tri = earcut.triangulate_float64(pts, ends).reshape(-1, 3)
            V.append(np.column_stack([pts, np.full(len(pts), z)])); F.append(tri + vo); vo += len(pts)
    if not V: return np.zeros((0, 3), np.float32), np.zeros((0, 3), np.int32)
    return np.vstack(V).astype(np.float32), np.vstack(F).astype(np.int32)

def osm_polys(name, pred=lambda t: True):
    out = []
    for e in json.loads((ROOT/f"data/raw/osm_{name}.json").read_text(encoding="utf-8"))["elements"]:
        if not pred(e.get("tags", {})): continue
        if e["type"] == "way" and "geometry" in e:
            ring = [(p["lon"], p["lat"]) for p in e["geometry"]]
            if ring[0] != ring[-1] or len(ring) < 4: continue
            try: out.append(make_valid(Polygon(proj(ring))))
            except Exception: pass
        elif e["type"] == "relation":
            def lines(role): return [LineString(proj([(p["lon"], p["lat"]) for p in m["geometry"]])) for m in e.get("members", []) if m.get("role") == role and m.get("geometry") and len(m["geometry"]) > 1]
            outers, inners = lines("outer"), lines("inner")
            o = unary_union(list(polygonize(unary_union(outers)))) if outers else None
            if o is None or o.is_empty: continue
            if inners:
                ii = list(polygonize(unary_union(inners)))
                if ii: o = o.difference(unary_union(ii))
            out.append(o)
    return out

clip = Polygon(proj([(B["west"], B["south"]), (B["east"], B["south"]), (B["east"], B["north"]), (B["west"], B["north"])]))
minx, miny, maxx, maxy = clip.bounds
water = unary_union(osm_polys("water", lambda t: t.get("natural") == "water" or t.get("waterway") == "riverbank")).intersection(clip)
green = unary_union(osm_polys("green")).intersection(clip).difference(water)
WIDTH = {"motorway": 22, "trunk": 20, "primary": 18, "secondary": 14, "tertiary": 11, "residential": 7, "unclassified": 7, "living_street": 5, "motorway_link": 9, "trunk_link": 9, "primary_link": 8, "secondary_link": 7, "pedestrian": 8}
lines = {}; elev = []
for e in json.loads((ROOT/"data/raw/osm_roads.json").read_text(encoding="utf-8"))["elements"]:
    t = e.get("tags", {}); hw = t.get("highway")
    if hw not in WIDTH or "geometry" not in e or t.get("tunnel") == "yes": continue
    ls = LineString(proj([(p["lon"], p["lat"]) for p in e["geometry"]]))
    lines.setdefault(WIDTH[hw], []).append(ls)
road = unary_union([unary_union(ls).buffer(w / 2, cap_style=2, join_style=2, resolution=2) for w, ls in lines.items()]).intersection(clip).simplify(0.5)
wV, wF = flat_mesh([water], 0.6); gV, gF = flat_mesh([green], 0.3); rV, rF = flat_mesh([road], 0.45)
print(f"水面 {water.area/1e6:.1f} km²   绿地 {green.area/1e6:.1f} km²   道路 {road.area/1e6:.1f} km²")

# ---------- 地面网格 + 底图贴图坐标 ----------
def sat_uv(name, xy):
    m = json.loads((ROOT/f"data/processed/sat_{name}.json").read_text(encoding="utf-8")); lon, lat = TI.transform(xy[:, 0], xy[:, 1]); nn = 2 ** m["z"]
    px = ((lon + 180) / 360 * nn - m["x0"]) * 256; py = ((1 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) / 2 * nn - m["y0"]) * 256
    return px, py, m
def grid(x0, y0, x1, y1, step, z, name):
    xs = np.linspace(x0, x1, int((x1 - x0) / step) + 1); ys = np.linspace(y0, y1, int((y1 - y0) / step) + 1)
    X, Y = np.meshgrid(xs, ys); xy = np.column_stack([X.ravel(), Y.ravel()]); px, py, m = sat_uv(name, xy)
    uv = np.column_stack([px / m["w"], 1 - py / m["h"]]); nx, ny = len(xs), len(ys)
    i = (np.arange(ny - 1)[:, None] * nx + np.arange(nx - 1)[None, :]).ravel()
    F = np.vstack([np.column_stack([i, i + 1, i + nx + 1]), np.column_stack([i, i + nx + 1, i + nx])])
    return np.column_stack([xy, np.full(len(xy), z)]).astype(np.float32), F.astype(np.int32), uv.astype(np.float32)
cV, cF, cUV = grid(minx, miny, maxx, maxy, 100, 0.0, "city")
nV, nF, nUV = grid(-1750, -1750, 1750, 1750, 50, 0.15, "center")
hV, hF, hUV = grid(-44000, -44000, 44000, 44000, 2000, -0.6, "horizon")

# ---------- 树：读底图，哪里是树冠就在哪里种 ----------
RES = 2.0; W = int((maxx - minx) / RES); H = int((maxy - miny) / RES)
def raster(geoms):
    """把多边形画成 2 米一格的遮罩，洞也要挖掉"""
    m = Image.new("L", (W, H), 0); d = ImageDraw.Draw(m)
    for geom in geoms:
        for pg in (list(geom.geoms) if hasattr(geom, "geoms") else [geom]):
            if not isinstance(pg, Polygon): continue
            hole = Image.new("L", (1, 1)) if not pg.interiors else None
            d.polygon([((x - minx) / RES, (maxy - y) / RES) for x, y in pg.exterior.coords], fill=255)
            for r in pg.interiors: d.polygon([((x - minx) / RES, (maxy - y) / RES) for x, y in r.coords], fill=0)
    return np.asarray(m) > 0
blocked = raster([road]) | raster([water]) | raster(polys)
def detect(name, x0, y0, x1, y1, step):
    im = np.asarray(Image.open(ROOT/f"data/processed/sat_{name}.jpg")).astype(np.int16)
    xs = np.arange(x0, x1, step); ys = np.arange(y0, y1, step); X, Y = np.meshgrid(xs, ys)
    xy = np.column_stack([X.ravel(), Y.ravel()]) + nrng.uniform(-step * 0.4, step * 0.4, (X.size, 2))
    px, py, m = sat_uv(name, xy); px = np.clip(px.astype(int), 2, m["w"] - 3); py = np.clip(py.astype(int), 2, m["h"] - 3)
    rgb = np.mean([im[py + dy, px + dx] for dx in (-2, 0, 2) for dy in (-2, 0, 2)], axis=0)
    r, g, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    veg = (2 * g - r - b > 34) & (g > r + 8) & (g > b + 8) & (g < 170)
    bx = np.clip(((xy[:, 0] - minx) / RES).astype(int), 0, W - 1); by = np.clip(((maxy - xy[:, 1]) / RES).astype(int), 0, H - 1)
    ok = veg & ~blocked[by, bx] & (xy[:,0]>=minx) & (xy[:,0]<maxx) & (xy[:,1]>=miny) & (xy[:,1]<maxy)
    return xy[ok], rgb[ok] / 255.0
t_in, c_in = detect("center", -1750, -1750, 1750, 1750, 7.5)
t_out, c_out = detect("city", minx, miny, maxx, maxy, 15)
far = (np.abs(t_out[:, 0]) > 1750) | (np.abs(t_out[:, 1]) > 1750)
tXY = np.vstack([t_in, t_out[far]]); tC = np.vstack([c_in, c_out[far]])
tR = np.concatenate([nrng.uniform(3.0, 5.0, len(t_in)), nrng.uniform(5.0, 8.0, int(far.sum()))]).astype(np.float32)
print(f"树: 中心区 {len(t_in):,} 棵  外围 {int(far.sum()):,} 棵  共 {len(tXY):,} 棵（颜色候选，非实测）")

np.savez_compressed(ROOT/"data/processed/city.npz", bV=bV, bF=bF, bUV=bUV, bFB=bFB, brand=brand, height=height.astype(np.float32), how=how,
                    cen=cen.astype(np.float32), area=area.astype(np.float32), wV=wV, wF=wF, gV=gV, gF=gF, rV=rV, rF=rF,
                    cV=cV, cF=cF, cUV=cUV, hV=hV, hF=hF, hUV=hUV, nV=nV, nF=nF, nUV=nUV, tXY=tXY.astype(np.float32), tC=tC.astype(np.float32), tR=tR, bounds=np.array([minx, miny, maxx, maxy]))
stats = dict(buildings=n, tagged_height=int(has.sum()), from_osm=src.count("osm"), from_other=src.count("ml"),
             height_source={names[k]: int((how == k).sum()) for k in range(5)}, triangles=int(len(bF)), over_100m=int((height > 100).sum()),
             trees=int(len(tXY)), water_km2=round(water.area / 1e6, 2), green_km2=round(green.area / 1e6, 2), extent_m=[round(maxx - minx), round(maxy - miny)], landmarks=landmarks, seconds=round(time.time() - t0, 1))
(ROOT/"data/processed/stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1))
print(f"完成，用时 {time.time()-t0:.1f}s")
