"""下载欧盟 GHSL 全球楼高栅格（100 米一格的平均楼高）里覆盖本城的那一块，裁出本城范围存成 npy。"""
import json, math, urllib.request, zipfile, io, time
from pathlib import Path
import numpy as np, rasterio
from rasterio.windows import from_bounds
from pyproj import Transformer
ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT/"config.json").read_text(encoding="utf-8")); A = CFG["anchor"]; B = CFG["bbox"]
T = Transformer.from_crs("EPSG:4326", "ESRI:54009", always_xy=True)
x, y = T.transform(A["lon"], A["lat"])
c = math.floor((x + 18041000) / 1e6) + 1; r = math.floor((9000000 - y) / 1e6) + 1
name = f"GHS_BUILT_H_ANBH_E2018_GLOBE_R2023A_54009_100_V1_0_R{r}_C{c}"
url = f"https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_BUILT_H_GLOBE_R2023A/GHS_BUILT_H_ANBH_E2018_GLOBE_R2023A_54009_100/V1-0/tiles/{name}.zip"
raw = ROOT/"data/raw"/f"{name}.zip"
if not raw.exists():
    print(f"[抓取] 楼高栅格 R{r} C{c}  ←  jeodpp.jrc.ec.europa.eu"); t0 = time.time()
    with urllib.request.urlopen(url, timeout=120) as resp, open(raw.with_suffix(".part"), "wb") as f:
        tot = int(resp.headers.get("Content-Length",0)); got = 0
        while chunk := resp.read(1 << 20):
            f.write(chunk); got += len(chunk); print(f"\r  {got/1e6:5.1f} / {tot/1e6:.1f} MB", end="", flush=True)
    raw.with_suffix(".part").replace(raw)
    print(f"\n[完成] {time.time()-t0:.1f}s")
else: print("[跳过] 已下载", raw.name)
tif = ROOT/"data/raw"/f"{name}.tif"
if not tif.exists():
    with zipfile.ZipFile(raw) as z: z.extract(f"{name}.tif", ROOT/"data/raw")
xs, ys = T.transform([B["west"], B["east"], B["west"], B["east"]], [B["south"], B["south"], B["north"], B["north"]])
with rasterio.open(tif) as ds:
    w = from_bounds(min(xs) - 500, min(ys) - 500, max(xs) + 500, max(ys) + 500, ds.transform).round_offsets().round_lengths()
    arr = ds.read(1, window=w).astype(np.float32); tr = ds.window_transform(w)
arr[arr > 1000] = 0
np.save(ROOT/"data/processed/ghsl_height.npy", arr)
(ROOT/"data/processed/ghsl_height.json").write_text(json.dumps({"transform": list(tr)[:6], "crs": "ESRI:54009", "shape": arr.shape}))
print(f"[裁剪] {arr.shape[1]}×{arr.shape[0]} 格  平均楼高: 中位 {np.median(arr[arr>0]):.1f} m  最高格 {arr.max():.1f} m  有楼的格子 {100*(arr>0).mean():.0f}%")
