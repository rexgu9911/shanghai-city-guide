"""生成地标资产库：每个地标一个 .blend，存进 assets3d/，并登记到 assets3d/manifest.json。

用法: Blender --background --python scripts/build_assets.py -- [--only pearl,jinmao] [--force] [--preview 目录]

- 地标的形状写在 scripts/lm/<名字>.py 里，原点是建筑中心落地点，朝向已经按真实方位摆好。
- manifest.json 里某一项写了 "locked": true，说明这个 .blend 被手工精修过，这里不会再覆盖它（除非加 --force，会先留一份 .bak）。
- build_scene.py 只管读 manifest，把各个 .blend 里的集合摆到坐标上。
"""
import bpy, sys, json, math, time, importlib, shutil
if not bpy.app.background:
    raise RuntimeError("Use city.py from a terminal. This script resets the scene.")
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT/"scripts"))
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(n, d=None): return argv[argv.index(n) + 1] if n in argv else d
ALL = ["pearl", "shtower", "swfc", "jinmao"]; only = arg("--only"); keys = only.split(",") if only else ALL
OUT = ROOT/"assets3d"; OUT.mkdir(exist_ok=True); MF = OUT/"manifest.json"
man = json.loads(MF.read_text(encoding="utf-8")) if MF.exists() else {"说明": "地标资产清单。x,y 是摆放位置（米，和 build_scene.py 同一坐标系）；locked=true 表示手工改过，生成脚本不再覆盖；clear 是要让位的普通楼范围（局部坐标多边形）。", "assets": {}}
STATS = json.loads((ROOT/"data/processed/stats.json").read_text(encoding="utf-8"))["landmarks"]
PV = arg("--preview")

def preview(key, objs, outdir):
    sc = bpy.context.scene; sc.render.engine = "BLENDER_EEVEE"; sc.eevee.taa_render_samples = 24
    try: sc.eevee.use_raytracing = True
    except Exception: pass
    V = [o.matrix_world @ v.co for o in objs for v in list(o.data.vertices)[::max(1, len(o.data.vertices) // 400)]]
    zmax = max(v.z for v in V); rad = max(math.hypot(v.x, v.y) for v in V)
    w = bpy.data.worlds.new("w"); w.use_nodes = True; sc.world = w; nt = w.node_tree; bg = nt.nodes["Background"]
    sky = nt.nodes.new("ShaderNodeTexSky")
    try: sky.sky_type = "HOSEK_WILKIE"
    except Exception: pass
    try: sky.sun_direction = (-0.6, -0.5, 0.35)
    except Exception: pass
    nt.links.new(sky.outputs[0], bg.inputs[0]); bg.inputs[1].default_value = 0.6
    sun = bpy.data.lights.new("s", "SUN"); sun.energy = 4.0; sun.color = (1.0, 0.86, 0.72); so = bpy.data.objects.new("s", sun); sc.collection.objects.link(so); so.rotation_euler = (math.radians(62), 0, math.radians(-50))
    bpy.ops.mesh.primitive_plane_add(size=4000, location=(0, 0, -0.05)); g = bpy.context.active_object; gm = bpy.data.materials.new("g"); gm.diffuse_color = (0.18, 0.19, 0.2, 1); g.data.materials.append(gm)
    sc.render.resolution_x, sc.render.resolution_y = 900, 1200
    try: sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"
    except Exception: pass
    from mathutils import Vector
    views = {"全身": ((-zmax * 1.25, -zmax * 0.9, zmax * 0.30), (0, 0, zmax * 0.48), 35), "上半": ((-zmax * 0.55, -zmax * 0.35, zmax * 0.62), (0, 0, zmax * 0.78), 50),
             "底部": ((-rad * 2.4 - 60, -rad * 1.6 - 40, 28), (0, 0, min(zmax * 0.22, 90)), 28), "仰视": ((-rad * 1.5 - 25, -rad * 0.8 - 15, 3), (0, 0, zmax * 0.55), 18)}
    for nm, (pos, look, lens) in views.items():
        for night in (0.0, 1.0) if nm in ("全身",) else (0.0,):
            for m in bpy.data.materials:
                n = m.node_tree.nodes.get("SH_NIGHT") if m.use_nodes else None
                if n: n.outputs[0].default_value = night
            sun.energy = 4.0 if night == 0 else 0.02; bg.inputs[1].default_value = 0.6 if night == 0 else 0.01
            cd = bpy.data.cameras.new(nm); cd.lens = lens; cd.clip_end = 20000; co = bpy.data.objects.new(nm, cd); sc.collection.objects.link(co); co.location = pos
            co.rotation_euler = (Vector(look) - Vector(pos)).to_track_quat("-Z", "Y").to_euler(); sc.camera = co
            sc.render.filepath = str(Path(outdir)/f"{key}_{nm}{'_夜' if night else ''}.jpg"); sc.render.image_settings.file_format = "JPEG"; bpy.ops.render.render(write_still=True)

for key in keys:
    t0 = time.time(); ent = man["assets"].get(key, {}); f = OUT/f"{key}.blend"
    if ent.get("locked") and "--force" not in argv and not PV:
        print(f"[资产] {key} 已锁定（手工改过），跳过。要重新生成请加 --force"); continue
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mod = importlib.import_module(f"lm.{key}"); col = bpy.data.collections.new(f"LM_{key}"); bpy.context.scene.collection.children.link(col)
    objs = mod.build(col); tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objs)
    if PV:
        preview(key, objs, PV); print(f"[预览] {key} {tris:,} 个三角面  {time.time()-t0:.1f}s"); continue
    if f.exists() and ent.get("locked"): shutil.copy(f, f.with_suffix(".blend.bak"))
    bpy.ops.wm.save_as_mainfile(filepath=str(f), compress=True)
    lm = STATS.get(key, {"x": 0.0, "y": 0.0})
    man["assets"][key] = {"name": mod.NAME, "file": f.name, "collection": col.name, "x": lm["x"], "y": lm["y"], "rot_deg": 0, "locked": False,
                          "source": f"scripts/lm/{key}.py 生成", "objects": len(objs), "triangles": tris, "clear": getattr(mod, "CLEAR", [])}
    if hasattr(mod, "SINK"): man["assets"][key]["sink_ids"] = mod.SINK
    if hasattr(mod, "HIDE_TREES"): man["assets"][key]["hide_trees"] = mod.HIDE_TREES
    print(f"[资产] {mod.NAME}: {len(objs)} 个部件  {tris:,} 个三角面  {f.stat().st_size/1e6:.1f} MB  {time.time()-t0:.1f}s")
if not PV: MF.write_text(json.dumps(man, ensure_ascii=False, indent=1))
