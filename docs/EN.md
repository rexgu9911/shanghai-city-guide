# Build a walkable Shanghai with AI, Blender and Three.js

[Chinese guide](GUIDE.md) · [Public data and credits](DATA.md) · [Web viewer](WEB.md) · [Source ZIP](https://github.com/rexgu9911/shanghai-city-guide/archive/refs/heads/main.zip)

Start with a synthetic riverfront. After you have a working render and viewer, swap in public Shanghai building footprints, waterways, roads and parks. The command line works without an AI subscription.

## Test Blender first

Open a new scene, switch to **Scripting**, open [first_block.py](../scripts/first_block.py) and run it. Hover over the viewport and press Home. Change 42 to 60 in the height list and rerun. You should still have three towers. Other scripts create fresh scenes in background Blender.

## Build the sample

Use Python 3.12 and Blender 5.2. Unzip the project and open a terminal next to city.py. On macOS or Linux run the following commands.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python city.py demo
python city.py demo serve
```

On Windows use `py -3.12 -m venv .venv`, then use `.\.venv\Scripts\python.exe` in place of python for the last three commands. Set BLENDER to your Blender executable if detection fails.

Visit [the viewer](http://127.0.0.1:8791/). Drag to look, use WASD to move, Q/E for altitude, F to walk, N for night and 1–5 to change views. Stop the server with Ctrl+C. Open work/demo/renders/day_bund.blend. Save personal edits elsewhere. To reproduce the cover, run `python city.py demo towers` followed by `python city.py demo render --stage dusk --cam bund --width 1440 --samples 40`.

## Rebuild from public data

```bash
python -m pip install -r requirements-map.txt
python city.py shanghai fetch
python city.py shanghai prepare
python city.py shanghai render --stage day --cam bund
python city.py shanghai web
python city.py shanghai check
python city.py shanghai serve
```

We use [Overture Buildings](https://docs.overturemaps.org/attribution/) for footprints, [OSM](https://www.openstreetmap.org/copyright) for roads, parks and water, and [GHSL](https://human-settlement.emergency.copernicus.eu/ghs_buH2023.php) to estimate missing heights. The preset is a local projection centered at 121.4998 E, 31.2397 N. The ground is flat, vegetation is estimated and textures are procedural. The optional dem command downloads a separate elevation grid. Other cities require new landmark rules, cameras and bounds.

Compare flat, gray and day renders from the same camera. The optional `python city.py shanghai detail` builds heavy facade and street assets. Render again to see them. Three.js uses a lighter shared mesh and separate landmark geometry. The viewer maps Blender coordinates to (x, z, −y), loads building tiles and reduces the visible index ranges with distance.

## Prompts to try one at a time

> Read city.py. Give me the exact commands for my platform and run the offline demo. Verify the files, show the first render and explain the first error if anything fails.

> Audit the coordinate order and source metadata before downloading Shanghai. Compare known and estimated building heights. Show one footprint with an interior courtyard and explain its triangulation.

> Compare the same view at noon and dusk. Keep the camera fixed, inspect the silhouettes of all four landmarks and save a new file for each render.

> Add a sixth camera to web/app.js. Compare triangles and draw calls from that view at two different detail settings. Explain why drawing fewer triangles does not reduce initial downloads.

The original code and documentation use the [MIT license](../LICENSE). Three.js carries [its own license](../web/vendor/LICENSE). Check attribution, ODbL and local mapping requirements separately before distributing data or exports.
