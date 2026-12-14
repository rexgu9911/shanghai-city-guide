"""拉高程数据：AWS 开放数据上的 Terrain Tiles（Terrarium 编码，多源高程）。
原始瓦片存 data/raw/dem/，拼好裁好的高程存 data/processed/dem.npy + dem.json。"""
import json, math, io, sys, time
from pathlib import Path
import numpy as np, requests
from PIL import Image
ROOT = Path(__file__).resolve().parent.parent; cfg = json.loads((ROOT/"config.json").read_text(encoding="utf-8")); b = cfg["bbox"]
S, W, N, E = (b[k] for k in ("south", "west", "north", "east")) if isinstance(b, dict) else b
Z = 12
def tile(lat, lon): n = 2 ** Z; return (lon + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
x0f, y0f = tile(N, W); x1f, y1f = tile(S, E); x0, y0, x1, y1 = int(x0f), int(y0f), int(x1f), int(y1f)
raw = ROOT/"data/raw/dem"; raw.mkdir(parents=True, exist_ok=True); rows = []
for y in range(y0, y1 + 1):
    row = []
    for x in range(x0, x1 + 1):
        f = raw/f"{Z}_{x}_{y}.png"
        if not f.exists():
            url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{Z}/{x}/{y}.png"; r = requests.get(url, timeout=60); r.raise_for_status(); f.write_bytes(r.content); print(f"[抓取] {url}  {len(r.content)/1e3:.0f} KB")
        a = np.asarray(Image.open(f).convert("RGB"), dtype=np.float64); row.append(a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768)
    rows.append(np.hstack(row))
dem = np.vstack(rows); px0, py0 = int((x0f - x0) * 256), int((y0f - y0) * 256); px1, py1 = int((x1f - x0) * 256) + 1, int((y1f - y0) * 256) + 1
crop = dem[py0:py1, px0:px1].astype(np.float32)
np.save(ROOT/"data/processed/dem.npy", crop); (ROOT/"data/processed/dem.json").write_text(json.dumps(dict(z=Z, south=S, west=W, north=N, east=E, shape=crop.shape)))
q = np.percentile(crop, [1, 50, 99])
print(f"[完成] 高程 {crop.shape[1]}×{crop.shape[0]} 格，约 {40075000*math.cos(math.radians((S+N)/2))/2**Z/256:.0f} 米一格")
print(f"       最低 {crop.min():.1f} m  中位 {q[1]:.1f} m  最高 {crop.max():.1f} m   1%–99% 区间 {q[0]:.1f} – {q[2]:.1f} m")
