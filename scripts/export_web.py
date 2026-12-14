"""把 city.npz 导出成浏览器查看器用的数据（web/data/）。
- buildings.bin：按 1 公里一块切开，块内的楼按「高度 × 占地面积的平方根」从大到小排，远处只画前面一部分（简化版）。
  位置压成 16 位整数，约 2 厘米精度。
- 地面三张底图缩到 4096 像素以内；水面、路网、树、碰撞遮罩。
坐标换成网页里的习惯：X 向东，Y 向上，Z 向南。"""
import json, math, time
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
Image.MAX_IMAGE_PIXELS = None
ROOT = Path(__file__).resolve().parent.parent; OUT = ROOT/"web/data"; OUT.mkdir(parents=True, exist_ok=True)
d = np.load(ROOT/"data/processed/city.npz"); stats = json.loads((ROOT/"data/processed/stats.json").read_text(encoding="utf-8"))
minx, miny, maxx, maxy = [float(v) for v in d["bounds"]]; t0 = time.time()
TILE = 1000.0

# ---------- 楼 ----------
bV, bF, bFB = d["bV"], d["bF"], d["bFB"]; cen, area, height, brand = d["cen"], d["area"], d["height"], d["brand"]
fstart = np.flatnonzero(np.r_[True, bFB[1:] != bFB[:-1]]); fend = np.r_[fstart[1:], len(bFB)]; bid = bFB[fstart]
vmin = np.minimum.reduceat(bF.min(axis=1), fstart); vmax = np.maximum.reduceat(bF.max(axis=1), fstart)
imp = height[bid] * np.sqrt(area[bid])
tx = np.floor((cen[bid, 0] - minx) / TILE).astype(int); ty = np.floor((cen[bid, 1] - miny) / TILE).astype(int)
blob = bytearray(); tiles = []
def pad4():
    while len(blob) % 4: blob.append(0)
for key in sorted(set(zip(tx.tolist(), ty.tolist()))):
    sel = np.flatnonzero((tx == key[0]) & (ty == key[1])); sel = sel[np.argsort(-imp[sel])]
    P, I, R = [], [], []; vo = 0
    for k in sel:
        v0, v1 = vmin[k], vmax[k] + 1
        P.append(bV[v0:v1]); I.append(bF[fstart[k]:fend[k]] - v0 + vo); nv = v1 - v0
        r = brand[bid[k]]; R.append(np.tile([int(r[0] * 254), 255 if r[1] > 1.5 else int(r[1] * 254)], (nv, 1)))
        vo += nv
    P = np.vstack(P); I = np.vstack(I).astype(np.uint32); R = np.vstack(R).astype(np.uint8)
    counts = np.cumsum([len(bF[fstart[k]:fend[k]]) * 3 for k in sel])
    web = np.column_stack([P[:, 0], P[:, 2], -P[:, 1]])
    lo = web.min(axis=0); span = np.maximum(web.max(axis=0) - lo, 1e-3); q = np.round((web - lo) / span * 65535).astype(np.uint16)
    idx16 = len(P) < 65536
    pad4(); op = len(blob); blob += q.tobytes(); pad4(); oi = len(blob); blob += (I.astype(np.uint16) if idx16 else I).tobytes(); pad4(); orr = len(blob); blob += R.tobytes()
    n = len(sel)
    tiles.append(dict(cx=round(minx + (key[0] + 0.5) * TILE, 1), cz=round(-(miny + (key[1] + 0.5) * TILE), 1), lo=[round(float(x), 3) for x in lo], span=[round(float(x), 3) for x in span],
                      nv=int(len(P)), ni=int(I.size), idx16=bool(idx16), pos=op, idx=oi, rnd=orr, n=n,
                      mid=int(counts[max(0, int(n * 0.40) - 1)]), far=int(counts[max(0, int(n * 0.12) - 1)])))
(OUT/"buildings.bin").write_bytes(blob)
print(f"[楼] {len(bid):,} 栋  {len(tiles)} 块  {len(blob)/1e6:.1f} MB")

# ---------- 平面网格：水、路 ----------
def flat(name, V, F):
    web = np.column_stack([V[:, 0], V[:, 2], -V[:, 1]]).astype(np.float32); b = web.tobytes() + F.astype(np.uint32).tobytes()
    (OUT/f"{name}.bin").write_bytes(b); print(f"[{name}] {len(F):,} 面  {len(b)/1e6:.1f} MB"); return dict(nv=int(len(V)), ni=int(F.size))
water = flat("water", d["wV"], d["wF"]); roads = flat("roads", d["rV"], d["rF"])

# ---------- 树 ----------
tXY, tR, tC = d["tXY"], d["tR"], d["tC"]
order = np.lexsort((np.floor((tXY[:, 1] - miny) / TILE), np.floor((tXY[:, 0] - minx) / TILE)))
tXY, tR, tC = tXY[order], tR[order], tC[order]
tkey = (np.floor((tXY[:, 0] - minx) / TILE) * 100 + np.floor((tXY[:, 1] - miny) / TILE)).astype(int)
ts = np.flatnonzero(np.r_[True, tkey[1:] != tkey[:-1]]); te = np.r_[ts[1:], len(tkey)]
if not len(tkey): ts=te=[]
tree_tiles = [dict(start=int(a), count=int(b - a), cx=round(float(tXY[a:b, 0].mean()), 1), cz=round(float(-tXY[a:b, 1].mean()), 1)) for a, b in zip(ts, te)]
(OUT/"trees.bin").write_bytes(np.column_stack([tXY[:, 0], -tXY[:, 1], tR]).astype(np.float32).tobytes() + np.clip(tC * 255, 0, 255).astype(np.uint8).tobytes())
print(f"[树] {len(tXY):,} 棵  {len(tree_tiles)} 块")

# ---------- 底图 ----------
ground = {}
for name, V, UV, size, z in (("horizon", d["hV"], d["hUV"], 2048, -0.6), ("city", d["cV"], d["cUV"], 4096, 0.0), ("center", d["nV"], d["nUV"], 4096, 0.15)):
    im = Image.open(ROOT/f"data/processed/sat_{name}.jpg"); im.thumbnail((size, size), Image.LANCZOS); im.save(OUT/f"sat_{name}.jpg", quality=86)
    A = np.column_stack([V[:, 0], V[:, 1], np.ones(len(V))]); ku = np.linalg.lstsq(A, UV[:, 0], rcond=None)[0]; kv = np.linalg.lstsq(A, UV[:, 1], rcond=None)[0]
    err = max(np.abs(A @ ku - UV[:, 0]).max(), np.abs(A @ kv - UV[:, 1]).max()) * (V[:, 0].max() - V[:, 0].min())
    ground[name] = dict(x0=float(V[:, 0].min()), x1=float(V[:, 0].max()), y0=float(V[:, 1].min()), y1=float(V[:, 1].max()), z=z, ku=[float(x) for x in ku], kv=[float(x) for x in kv])
    print(f"[底图] {name}: {im.size[0]}×{im.size[1]}  {(OUT/f'sat_{name}.jpg').stat().st_size/1e6:.1f} MB  贴图对位误差 ≤ {err:.1f} m")

# 远景那张范围太大，直线换算会偏，所以把网格和贴图坐标原样导出
hV, hF, hUV = d["hV"], d["hF"], d["hUV"]
(OUT/"horizon.bin").write_bytes(np.column_stack([hV[:, 0], hV[:, 2], -hV[:, 1]]).astype(np.float32).tobytes() + hUV.astype(np.float32).tobytes() + hF.astype(np.uint32).tobytes())
ground["horizon"]["nv"] = int(len(hV)); ground["horizon"]["ni"] = int(hF.size)

# ---------- 碰撞遮罩：4 米一格，白 = 有楼 ----------
RES = 4.0; W = int((maxx - minx) / RES); H = int((maxy - miny) / RES); m = Image.new("L", (W, H), 0); dr = ImageDraw.Draw(m)
tri = bV[bF][:, :, :2]; roof = bV[bF][:, :, 2].min(axis=1) > 0.5
for t in tri[roof]: dr.polygon([((x - minx) / RES, (maxy - y) / RES) for x, y in t], fill=255)
m.save(OUT/"collide.png", optimize=True); print(f"[碰撞] {W}×{H}  {(OUT/'collide.png').stat().st_size/1e3:.0f} KB")

manifest = dict(bounds=[minx, miny, maxx, maxy], tile=TILE, tiles=tiles, water=water, roads=roads, trees=dict(n=int(len(tXY)), tiles=tree_tiles), ground=ground,
                collide=dict(res=RES, w=W, h=H), landmarks=stats["landmarks"], stats=dict(buildings=stats["buildings"], trees=stats["trees"], triangles=int(len(bF))))
(OUT/"manifest.json").write_text(json.dumps(manifest, ensure_ascii=False))
print(f"完成，用时 {time.time()-t0:.1f}s")
