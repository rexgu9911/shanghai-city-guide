#!/usr/bin/env python3
"""从 OpenStreetMap（Overpass）按范围分层抓数据，原始 JSON 存到 data/raw/osm_<层>.json。

用法: python3 scripts/fetch_osm.py [层名 ...]   默认抓道路、水体和绿地。
已经抓过的层会跳过（加 --force 重抓）。只用标准库。
"""
import json, sys, time, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
B = CFG["bbox"]
BB = f'{B["south"]},{B["west"]},{B["north"]},{B["east"]}'
ENDPOINTS = ["https://overpass-api.de/api/interpreter",
             "https://overpass.kumi.systems/api/interpreter"]

LAYERS = {
    "buildings": f'(way[building]({BB});relation[building]({BB});way["building:part"]({BB});relation["building:part"]({BB}););',
    "roads": f'way[highway]({BB});',
    "water": f'(way[natural=water]({BB});relation[natural=water]({BB});way[waterway]({BB});relation[waterway=riverbank]({BB}););',
    "green": f'(way[leisure~"park|garden|pitch"]({BB});relation[leisure=park]({BB});way[landuse~"grass|forest|recreation_ground"]({BB});way[natural~"wood|scrub"]({BB}););',
    "trees": f'(node[natural=tree]({BB});way[natural=tree_row]({BB}););',
    "rail": f'way[railway~"rail|subway|light_rail"]({BB});',
}


def fetch(name, body):
    out = ROOT / "data" / "raw" / f"osm_{name}.json"
    if out.exists() and "--force" not in sys.argv:
        print(f"[跳过] {name}: 已有 {out.stat().st_size/1e6:.1f} MB")
        return
    q = f"[out:json][timeout:300];{body}out body geom;"
    data = urllib.parse.urlencode({"data": q}).encode()
    for attempt in range(3):
        url = ENDPOINTS[attempt % len(ENDPOINTS)]
        print(f"[抓取] {name}  ←  {url}")
        t0 = time.time()
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": "city-build/1.0"})
            with urllib.request.urlopen(req, timeout=400) as r:
                raw = r.read()
            j = json.loads(raw)
            if j.get("remark"): raise ValueError(j["remark"])
            els = j["elements"]
            out.write_bytes(raw)
            kinds = {}
            for e in els:
                kinds[e["type"]] = kinds.get(e["type"], 0) + 1
            print(f"[完成] {name}: {len(els):,} 个要素 {kinds}  {len(raw)/1e6:.1f} MB  {time.time()-t0:.1f}s")
            return
        except Exception as e:
            print(f"[重试] {name}: {type(e).__name__} {str(e)[:100]}  等 {10*(attempt+1)}s")
            time.sleep(10 * (attempt + 1))
    print(f"[失败] {name}")
    sys.exit(1)


if __name__ == "__main__":
    want = [a for a in sys.argv[1:] if not a.startswith("--")] or ["roads", "water", "green"]
    print(f"城市: {CFG['name']}   锚点: {CFG['anchor']['name']} ({CFG['anchor']['lat']}, {CFG['anchor']['lon']})")
    print(f"范围: 南 {B['south']}  西 {B['west']}  北 {B['north']}  东 {B['east']}")
    for n in want:
        fetch(n, LAYERS[n])
        time.sleep(2)
