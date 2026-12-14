"""Blender 后台脚本：读 city.npz，按阶段搭场景并渲染。

用法: Blender --background --python-exit-code 1 --python scripts/build_scene.py -- \
        --stage <outline|flat|gray|sat|day|night> [--cam hero] [--res 1920 1080] [--samples 48]
        [--engine cycles|eevee] [--anim <运镜名> --frames 1 120 --fps 30] [--save]

阶段（同一个机位，一层一层加）:
  outline 只有地面、江、路        flat 所有楼一样高（鞋盒）     gray 推算高度后的灰盒子
  sat     铺底图、种树           day  加地标、窗户、天空        night 天黑亮灯
"""
import bpy, sys, json, math, time, os
if not bpy.app.background:
    raise RuntimeError("Use city.py from a terminal. This script resets the scene.")
import numpy as np
from pathlib import Path
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(name, default, n=1):
    if name in argv:
        i = argv.index(name); return argv[i + 1] if n == 1 else argv[i + 1:i + 1 + n]
    return default
STAGE = arg("--stage", "gray"); CAM = arg("--cam", "hero"); ENGINE = arg("--engine", "cycles")
RES = [int(x) for x in arg("--res", ["1920", "1080"], 2)]; SAMPLES = int(arg("--samples", "48"))
ANIM = arg("--anim", None); FRAMES = [int(x) for x in arg("--frames", ["1", "120"], 2)]; FPS = int(arg("--fps", "30"))
NIGHT = STAGE == "night"; DUSK = STAGE == "dusk"; TEXTURED = STAGE in ("sat", "day", "night", "dusk"); FULL = STAGE in ("day", "night", "dusk")
GH = "--gold-dusk" in argv
SUN = [float(x) for x in arg("--sun", ["8", "-115"], 2)]      # 黄昏太阳：仰角、方位（光往哪边照）
HL = arg("--hl", None)                                        # 白模阶段：把某一类高度来源的楼标成绿色（0 地图标注 1 楼高栅格）
STATS = json.loads((ROOT/"data/processed/stats.json").read_text(encoding="utf-8")); LM = STATS["landmarks"]

CAMS = {  # 位置(米), 看向(米), 焦距
    "hero": ((-3300, -2700, 1500), (-150, -80, 130), 35),
    "wide": ((-4200, -3600, 2300), (600, 200, 60), 32),
    "top": ((0, 0, 16000), (0, 0, 0), 50),
    "bund": ((-1750, -520, 150), (-100, -60, 210), 30),
    "street": ((-330, -120, 9), (160, -380, 150), 22),
    "core": ((-950, -1250, 420), (120, -250, 150), 35),
}
t0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
d = np.load(ROOT/"data/processed/city.npz")
minx, miny, maxx, maxy = d["bounds"]

# ---------------------------------------------------------------- 工具
def new_mat(name):
    m = bpy.data.materials.new(name); m.use_nodes = True
    return m, m.node_tree, m.node_tree.nodes.get("Principled BSDF")

def flat_mat(name, color, rough=0.8, emit=None, strength=0.0, metallic=0.0):
    m, nt, b = new_mat(name)
    b.inputs["Base Color"].default_value = (*color, 1); b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metallic
    if emit: b.inputs["Emission Color"].default_value = (*emit, 1); b.inputs["Emission Strength"].default_value = strength
    return m

def mesh_obj(name, V, F, material, uv=None, uv2=None, colors=None, smooth=False):
    me = bpy.data.meshes.new(name); F = np.ascontiguousarray(F, dtype=np.int32)
    me.vertices.add(len(V)); me.vertices.foreach_set("co", np.ascontiguousarray(V, dtype=np.float32).ravel())
    me.loops.add(len(F) * 3); me.loops.foreach_set("vertex_index", F.ravel())
    me.polygons.add(len(F)); me.polygons.foreach_set("loop_start", np.arange(0, len(F) * 3, 3, dtype=np.int32)); me.polygons.foreach_set("loop_total", np.full(len(F), 3, dtype=np.int32))
    me.polygons.foreach_set("use_smooth", np.full(len(F), bool(smooth)))
    me.update(calc_edges=True)
    for nm, data in (("UVMap", uv), ("rnd", uv2)):
        if data is not None:
            layer = me.uv_layers.new(name=nm); layer.data.foreach_set("uv", np.ascontiguousarray(data, dtype=np.float32).ravel())
    if colors is not None:
        ca = me.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="POINT"); ca.data.foreach_set("color", np.ascontiguousarray(colors, dtype=np.float32).ravel())
    ob = bpy.data.objects.new(name, me); sc.collection.objects.link(ob); me.materials.append(material); return ob

def N(nt, kind, loc=(0, 0), **props):
    n = nt.nodes.new(kind); n.location = loc
    for k, v in props.items(): setattr(n, k, v)
    return n

def math_node(nt, op, a, b=None, c=None):
    n = N(nt, "ShaderNodeMath", operation=op)
    for i, v in enumerate((a, b, c)):
        if v is None: continue
        if isinstance(v, (int, float)): n.inputs[i].default_value = v
        else: nt.links.new(v, n.inputs[i])
    return n.outputs[0]

def sat_image(name):
    img = bpy.data.images.load(str(ROOT/f"data/processed/sat_{name}.jpg")); return img

# ---------------------------------------------------------------- 地面
pad = 9000
gV = np.array([[minx - pad, miny - pad, -0.5], [maxx + pad, miny - pad, -0.5], [maxx + pad, maxy + pad, -0.5], [minx - pad, maxy + pad, -0.5]], dtype=np.float32)
base_col = (0.15, 0.14, 0.125) if not TEXTURED else ((0.012, 0.013, 0.016) if NIGHT else (0.20, 0.22, 0.20))
if not TEXTURED: mesh_obj("远处地面", gV, np.array([[0, 1, 2], [0, 2, 3]]), flat_mat("远处地面", base_col, 0.9))

def ground_mat(name, img):
    m, nt, b = new_mat(name)
    tex = N(nt, "ShaderNodeTexImage", (-600, 0), image=img); tex.extension = "EXTEND"
    if NIGHT:   # 夜里地面只留一点点底图的影子
        mix = N(nt, "ShaderNodeMix", (-300, 0), data_type="RGBA", blend_type="MULTIPLY"); mix.inputs[0].default_value = 1.0
        nt.links.new(tex.outputs["Color"], mix.inputs[6]); mix.inputs[7].default_value = (0.035, 0.04, 0.055, 1)
        nt.links.new(mix.outputs[2], b.inputs["Base Color"])
    else:
        hs = N(nt, "ShaderNodeHueSaturation", (-300, 0)); hs.inputs["Saturation"].default_value = 1.25 if not DUSK else 1.05; hs.inputs["Value"].default_value = 0.95 if not DUSK else 0.62
        nt.links.new(tex.outputs["Color"], hs.inputs["Color"])
        if FULL and "--no-detail" not in argv and "--legacy-landmarks" not in argv and "中心" in name:   # 核心区：底图里楼的影子是死黑的，从上往下看像一个个黑洞——把最暗的地方垫到铺装的灰
            lt = N(nt, "ShaderNodeMix", (-150, 0), data_type="RGBA", blend_type="LIGHTEN"); lt.inputs[0].default_value = 1.0
            nt.links.new(hs.outputs[0], lt.inputs[6]); lt.inputs[7].default_value = (0.115, 0.115, 0.12, 1) if DUSK else (0.17, 0.17, 0.175, 1)
            # 楼与楼之间：不是绿地的地方铺成广场砖（3 米一格的缝、深浅不匀、偶尔一块偏暖的石材），绿地保持底图
            sp = N(nt, "ShaderNodeSeparateColor", (-450, -250)); nt.links.new(tex.outputs["Color"], sp.inputs[0])
            veg = math_node(nt, "GREATER_THAN", sp.outputs[1], math_node(nt, "MULTIPLY", math_node(nt, "MAXIMUM", sp.outputs[0], sp.outputs[2]), 1.05))
            gp = N(nt, "ShaderNodeNewGeometry", (-900, -500)); gs = N(nt, "ShaderNodeSeparateXYZ", (-750, -500)); nt.links.new(gp.outputs["Position"], gs.inputs[0])
            def _fr(sock, d_): return math_node(nt, "FRACT", math_node(nt, "DIVIDE", sock, d_))
            joint = math_node(nt, "MAXIMUM", math_node(nt, "LESS_THAN", _fr(gs.outputs["X"], 3.0), 0.03), math_node(nt, "LESS_THAN", _fr(gs.outputs["Y"], 3.0), 0.03))
            band = math_node(nt, "LESS_THAN", _fr(math_node(nt, "ADD", gs.outputs["X"], gs.outputs["Y"]), 24.0), 0.06)                       # 每隔一段一条深色铺装带
            pn = N(nt, "ShaderNodeTexNoise", (-600, -500)); pn.inputs["Scale"].default_value = 0.035; pn.inputs["Detail"].default_value = 5.0; nt.links.new(gp.outputs["Position"], pn.inputs["Vector"])
            pr = N(nt, "ShaderNodeValToRGB", (-400, -500)); pe = pr.color_ramp.elements; kv = 0.62 if DUSK else 1.0
            pe[0].position = 0.30; pe[0].color = (0.20 * kv, 0.20 * kv, 0.20 * kv, 1); pe[1].position = 0.70; pe[1].color = (0.34 * kv, 0.33 * kv, 0.31 * kv, 1); nt.links.new(pn.outputs[0], pr.inputs[0])
            pv = N(nt, "ShaderNodeMix", (-200, -500), data_type="RGBA", blend_type="MULTIPLY"); nt.links.new(math_node(nt, "MAXIMUM", math_node(nt, "MULTIPLY", joint, 0.35), math_node(nt, "MULTIPLY", band, 0.25)), pv.inputs[0]); nt.links.new(pr.outputs[0], pv.inputs[6]); pv.inputs[7].default_value = (0.3, 0.3, 0.3, 1)
            pm = N(nt, "ShaderNodeMix", (-50, -300), data_type="RGBA"); pm.inputs[0].default_value = 0.90; nt.links.new(lt.outputs[2], pm.inputs[6]); nt.links.new(pv.outputs[2], pm.inputs[7])
            fin = N(nt, "ShaderNodeMix", (100, -150), data_type="RGBA"); nt.links.new(veg, fin.inputs[0]); nt.links.new(pm.outputs[2], fin.inputs[6]); nt.links.new(lt.outputs[2], fin.inputs[7]); nt.links.new(fin.outputs[2], b.inputs["Base Color"])
        else: nt.links.new(hs.outputs[0], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.9
    return m

# 有街道层资产时，二圈里的旧路面（一整张平板）不要了，换成街道层里带车道线的路
def _road_faces():
    mf = ROOT/"assets3d/manifest.json"
    if not FULL or "--no-detail" in argv or "--legacy-landmarks" in argv or not mf.exists() or not any(a_.get("hide_trees") for a_ in json.loads(mf.read_text(encoding="utf-8"))["assets"].values()): return d["rF"]
    r2 = json.loads((ROOT/"shots/rings.json").read_text(encoding="utf-8"))["ring2"]; c = d["rV"][d["rF"]].mean(axis=1)
    return d["rF"][~((c[:, 0] > r2[0]) & (c[:, 0] < r2[1]) & (c[:, 1] > r2[2]) & (c[:, 1] < r2[3]))]
RF = _road_faces()
if TEXTURED:
    img_city = sat_image("city"); img_center = sat_image("center")
    mesh_obj("地面_远景", d["hV"], d["hF"], ground_mat("底图_远景", sat_image("horizon")), uv=d["hUV"][d["hF"].ravel()])
    mesh_obj("地面_全城", d["cV"], d["cF"], ground_mat("底图_全城", img_city), uv=d["cUV"][d["cF"].ravel()])
    mesh_obj("地面_中心", d["nV"], d["nF"], ground_mat("底图_中心", img_center), uv=d["nUV"][d["nF"].ravel()])
else:
    c = np.array([[minx, miny, 0], [maxx, miny, 0], [maxx, maxy, 0], [minx, maxy, 0]], dtype=np.float32)
    mesh_obj("地面", c, np.array([[0, 1, 2], [0, 2, 3]]), flat_mat("地面", (0.15, 0.14, 0.125), 0.95))
    if STAGE == "outline":      # 空地上的公里网格：每 500 米一条细线，每 1 公里一条粗线
        gv, gf = [], []
        def bar(x0, y0, x1, y1):
            n = len(gv); gv.extend([(x0, y0, 0.4), (x1, y0, 0.4), (x1, y1, 0.4), (x0, y1, 0.4)]); gf.extend([(n, n + 1, n + 2), (n, n + 2, n + 3)])
        for k in range(-14, 15):
            w = 7.0 if k % 2 == 0 else 3.0; c = k * 500.0
            if minx < c < maxx: bar(c - w, miny, c + w, maxy)
            if miny < c < maxy: bar(minx, c - w, maxx, c + w)
        mesh_obj("网格", np.array(gv, dtype=np.float32), np.array(gf), flat_mat("网格", (0.36, 0.38, 0.42)))
        cf = ROOT/"data/processed/contours.npz"
        if cf.exists():           # 等高线：越高越亮
            cz = np.load(cf); lv = (cz["L"] - 2.0) / 20.0; ccol = np.column_stack([0.55 + 0.45 * lv, 0.50 + 0.30 * lv, 0.34 + 0.05 * lv, np.ones(len(lv))]).astype(np.float32)
            cm, _nt, cb = new_mat("等高线"); ca = N(cm.node_tree, "ShaderNodeVertexColor", (-300, 0)); ca.layer_name = "Col"
            cm.node_tree.links.new(ca.outputs["Color"], cb.inputs["Base Color"]); cm.node_tree.links.new(ca.outputs["Color"], cb.inputs["Emission Color"]); cb.inputs["Emission Strength"].default_value = 0.6
            mesh_obj("等高线", cz["V"], cz["F"], cm, colors=ccol)
    mesh_obj("绿地", d["gV"], d["gF"], flat_mat("绿地", (0.13, 0.17, 0.10), 0.95))
    mesh_obj("道路", d["rV"], RF, flat_mat("道路", (0.085, 0.08, 0.075), 0.9))

# 江：白天是浑黄的江水，夜里是能反光的黑水
if NIGHT: water = flat_mat("江水", (0.01, 0.012, 0.016), 0.12)
elif DUSK:       # 黄昏：深色的水，带一点细波纹，反天光
    water, _wnt, _wb = new_mat("江水"); _wb.inputs["Base Color"].default_value = (0.020, 0.032, 0.045, 1); _wb.inputs["Roughness"].default_value = 0.07
    _nz = N(_wnt, "ShaderNodeTexNoise", (-600, -200)); _nz.inputs["Scale"].default_value = 0.035; _nz.inputs["Detail"].default_value = 3.0
    _bp = N(_wnt, "ShaderNodeBump", (-300, -200)); _bp.inputs["Strength"].default_value = 0.10; _wnt.links.new(_nz.outputs[0], _bp.inputs["Height"]); _wnt.links.new(_bp.outputs[0], _wb.inputs["Normal"])
    if GH and not ("--legacy-landmarks" in argv or "--no-detail" in argv):   # 浑黄的江水：底色是泥沙的黄褐，大小两层波纹，反光没那么像镜子
        _wb.inputs["Base Color"].default_value = (0.105, 0.095, 0.068, 1); _wb.inputs["Roughness"].default_value = 0.11; _bp.inputs["Strength"].default_value = 0.38; _nz.inputs["Scale"].default_value = 0.11; _nz.inputs["Detail"].default_value = 5.0
        _nz2 = N(_wnt, "ShaderNodeTexNoise", (-600, -500)); _nz2.inputs["Scale"].default_value = 0.004; _nz2.inputs["Detail"].default_value = 4.0
        _cm = N(_wnt, "ShaderNodeMix", (-300, -500), data_type="RGBA"); _wnt.links.new(_nz2.outputs[0], _cm.inputs[0]); _cm.inputs[6].default_value = (0.085, 0.080, 0.062, 1); _cm.inputs[7].default_value = (0.135, 0.118, 0.080, 1); _wnt.links.new(_cm.outputs[2], _wb.inputs["Base Color"])
elif TEXTURED:    # 白天：黄浦江偏黄绿的水，带细波纹，能映出天和楼
    water, _wnt, _wb = new_mat("江水"); _wb.inputs["Base Color"].default_value = (0.105, 0.115, 0.085, 1); _wb.inputs["Roughness"].default_value = 0.10
    _nz = N(_wnt, "ShaderNodeTexNoise", (-600, -200)); _nz.inputs["Scale"].default_value = 0.05; _nz.inputs["Detail"].default_value = 4.0
    _bp = N(_wnt, "ShaderNodeBump", (-300, -200)); _bp.inputs["Strength"].default_value = 0.16; _wnt.links.new(_nz.outputs[0], _bp.inputs["Height"]); _wnt.links.new(_bp.outputs[0], _wb.inputs["Normal"])
else: water = flat_mat("江水", (0.035, 0.06, 0.085), 0.2)
# 19-05 用米作单位，避免整条江只有一个噪点。两组不同方向的水波。
if FULL and "--no-detail" not in argv:
    nt=water.node_tree
    bs=nt.nodes.get("Principled BSDF")
    pos=N(nt,"ShaderNodeNewGeometry").outputs["Position"]
    normal=None
    for freq,dist in [((.044,.105,.035),.53),((.36,.17,.19),.185),((.48,1.24,.38),.046)]:
        scale=N(nt,"ShaderNodeVectorMath",operation="MULTIPLY")
        nt.links.new(pos,scale.inputs[0])
        scale.inputs[1].default_value=freq
        tex=N(nt,"ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value=1
        tex.inputs["Detail"].default_value=2
        nt.links.new(scale.outputs[0],tex.inputs["Vector"])
        bump=N(nt,"ShaderNodeBump")
        bump.inputs["Strength"].default_value=.62
        bump.inputs["Distance"].default_value=dist
        nt.links.new(tex.outputs[0],bump.inputs["Height"])
        if normal is not None: nt.links.new(normal,bump.inputs["Normal"])
        normal=bump.outputs[0]
    nt.links.new(normal,bs.inputs["Normal"])
    bs.inputs["Roughness"].default_value=.155 if not NIGHT else .135
    if (ROOT/'assets3d/bank_distance19.png').exists() and '--water19-old' not in argv:
        # 原始水域三角网烘成一米分辨率的岸距衰减图，只用于混合水面
        im19=bpy.data.images.load(str(ROOT/'assets3d/bank_distance19.png'))
        im19.colorspace_settings.name='Non-Color'
        tex19=N(nt,'ShaderNodeTexImage',image=im19,extension='CLIP')
        offset=N(nt,'ShaderNodeVectorMath',operation='ADD')
        nt.links.new(pos,offset.inputs[0]);offset.inputs[1].default_value=(1792.5,1535.5,0)
        uv19=N(nt,'ShaderNodeVectorMath',operation='SCALE')
        nt.links.new(offset.outputs[0],uv19.inputs[0]);uv19.inputs['Scale'].default_value=1/3072
        nt.links.new(uv19.outputs[0],tex19.inputs[0])
        shore=tex19.outputs[0]
        def river_noise(scale, detail):
            v=N(nt,'ShaderNodeVectorMath',operation='MULTIPLY')
            nt.links.new(pos,v.inputs[0]);v.inputs[1].default_value=scale
            n=N(nt,'ShaderNodeTexNoise')
            nt.links.new(v.outputs[0],n.inputs[0])
            n.inputs['Scale'].default_value=1.;n.inputs['Detail'].default_value=detail
            return n.outputs[0]
        def add19(a,b):return math_node(nt,'ADD',a,b)
        def mul19(a,b):return math_node(nt,'MULTIPLY',a,b)
        current=river_noise((.018,.006,.01),3)
        wave=river_noise((.17,.58,.1),2)
        gust=river_noise((.038,.09,.04),2)
        edge=mul19(shore,add19(.48,gust))
        fine=N(nt,'ShaderNodeBump')
        nt.links.new(wave,fine.inputs['Height'])
        nt.links.new(normal,fine.inputs['Normal'])
        fine.inputs['Distance'].default_value=.135
        nt.links.new(add19(mul19(.68,edge),mul19(.87,gust)),fine.inputs['Strength'])
        nt.links.new(fine.outputs['Normal'],bs.inputs['Normal'])
        r=add19(.085 if NIGHT else .101,add19(mul19(.133,current),mul19(.145,edge)))
        nt.links.new(r,bs.inputs['Roughness'])
        col=N(nt,'ShaderNodeMixRGB')
        nt.links.new(current,col.inputs[0])
        c0,c1=((.007,.012,.018),(.021,.023,.025)) if NIGHT else (((.017,.028,.039),(.048,.049,.046)) if DUSK else ((.057,.09,.081),(.182,.136,.081)))
        col.inputs[1].default_value=(*c0,1);col.inputs[2].default_value=(*c1,1)
        shaded=N(nt,'ShaderNodeMixRGB',blend_type='MULTIPLY')
        nt.links.new(edge,shaded.inputs[0]);nt.links.new(col.outputs[0],shaded.inputs[1])
        shaded.inputs[2].default_value=(.4,.51,.46,1)
        nt.links.new(shaded.outputs[0],bs.inputs['Base Color'])
        if not NIGHT and not DUSK:
            nt.links.new(shaded.outputs[0],bs.inputs['Emission Color'])
            bs.inputs['Emission Strength'].default_value=.125
mesh_obj("水面", d["wV"], d["wF"], water)
if FULL and "--no-detail" not in argv and "--no-bank" not in argv and (ROOT/"assets3d/riverbank19.npz").exists():
    bank19=np.load(ROOT/"assets3d/riverbank19.npz")
    for key,col,rgh in [('wet',(.042,.058,.048),.42),('stone',(.28,.26,.225),.81),('deck',(.37,.34,.31),.8),('cap',(.51,.49,.44),.67),('rail',(.16,.19,.2),.35),('joint',(.076,.068,.061),.87),('lamp',(.73,.61,.49),.4)]:
        bm=flat_mat("江岸_"+key,col,rgh,emit=(1.,.59,.28) if key=="lamp" else None,strength=4.8 if NIGHT else (1.6 if DUSK else 0))
        mesh_obj("滨江_"+key,bank19[key+'V'],bank19[key+'F'],bm)
    if NIGHT and "--no-streetlights" not in argv:
        # 单独照亮步道，不改天空、雾或全局亮度
        points=bank19['lampV'].reshape(-1,8,3).mean(1)
        poles=points[points[:,2]>5]
        bl=bpy.data.lights.new("滨江步道暖光","POINT")
        bl.energy=640; bl.color=(1.,.69,.41); bl.shadow_soft_size=.55
        bl.use_shadow=False; bl.use_custom_distance=True; bl.cutoff_distance=14.
        for j,loc in enumerate(poles):
            ob=bpy.data.objects.new("滨江灯%02d"%j,bl)
            sc.collection.objects.link(ob); ob.location=tuple(loc)
        print("[滨江灯]",len(poles))
    bank19.close()
if DUSK: mesh_obj("道路", d["rV"] + np.array([0, 0, 0.3], dtype=np.float32), RF, flat_mat("路灯", (0.03, 0.03, 0.03), 0.6, emit=(1.0, 0.50, 0.18), strength=0.10))
if NIGHT:      # 路灯：整张路网发一点暖光
    mesh_obj("道路", d["rV"], RF, flat_mat("路灯", (0.02, 0.02, 0.02), 0.6, emit=(1.0, 0.55, 0.22), strength=0.10))

# ---------------------------------------------------------------- 楼
def building_mat():
    """白天：屋顶取底图的颜色，墙是浅灰带深色窗格。夜里：窗格随机亮灯。"""
    m, nt, b = new_mat("楼")
    geo = N(nt, "ShaderNodeNewGeometry", (-1800, 300)); sep_n = N(nt, "ShaderNodeSeparateXYZ", (-1600, 300)); nt.links.new(geo.outputs["Normal"], sep_n.inputs[0])
    is_wall = math_node(nt, "LESS_THAN", math_node(nt, "ABSOLUTE", sep_n.outputs["Z"]), 0.5)
    uv = N(nt, "ShaderNodeUVMap", (-1800, 0), uv_map="UVMap"); suv = N(nt, "ShaderNodeSeparateXYZ", (-1600, 0)); nt.links.new(uv.outputs["UV"], suv.inputs[0])
    rnd = N(nt, "ShaderNodeUVMap", (-1800, -300), uv_map="rnd"); srnd = N(nt, "ShaderNodeSeparateXYZ", (-1600, -300)); nt.links.new(rnd.outputs["UV"], srnd.inputs[0])
    cx = math_node(nt, "DIVIDE", suv.outputs["X"], 3.4); cy = math_node(nt, "DIVIDE", suv.outputs["Y"], 3.3)
    fx = math_node(nt, "FRACT", cx); fy = math_node(nt, "FRACT", cy)
    win = math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY", math_node(nt, "GREATER_THAN", fx, 0.16), math_node(nt, "LESS_THAN", fx, 0.84)),
                    math_node(nt, "MULTIPLY", math_node(nt, "GREATER_THAN", fy, 0.28), math_node(nt, "LESS_THAN", fy, 0.86)))
    win = math_node(nt, "MULTIPLY", win, is_wall)
    # 屋顶颜色：用世界坐标查底图（全城那张）
    pos = N(nt, "ShaderNodeSeparateXYZ", (-1600, 600)); nt.links.new(geo.outputs["Position"], pos.inputs[0])
    A = np.column_stack([d["cV"][:, 0], d["cV"][:, 1], np.ones(len(d["cV"]))]); ku, *_ = np.linalg.lstsq(A, d["cUV"][:, 0], rcond=None); kv, *_ = np.linalg.lstsq(A, d["cUV"][:, 1], rcond=None)
    def affine(k): return math_node(nt, "ADD", math_node(nt, "ADD", math_node(nt, "MULTIPLY", pos.outputs["X"], float(k[0])), math_node(nt, "MULTIPLY", pos.outputs["Y"], float(k[1]))), float(k[2]))
    comb = N(nt, "ShaderNodeCombineXYZ", (-900, 600)); nt.links.new(affine(ku), comb.inputs[0]); nt.links.new(affine(kv), comb.inputs[1])
    tex = N(nt, "ShaderNodeTexImage", (-700, 600), image=bpy.data.images.get("sat_city.jpg") or sat_image("city")); tex.extension = "EXTEND"; nt.links.new(comb.outputs[0], tex.inputs["Vector"])
    # 墙的底色：每栋楼深浅略有不同
    wall = N(nt, "ShaderNodeMix", (-500, 300), data_type="RGBA"); nt.links.new(srnd.outputs["Y"], wall.inputs[0])
    wall.inputs[6].default_value = (0.46, 0.44, 0.41, 1); wall.inputs[7].default_value = (0.30, 0.34, 0.39, 1)
    if DUSK:        # 黄昏：米色、暖灰、砖红、浅灰几种墙面
        wr = N(nt, "ShaderNodeValToRGB", (-700, 300)); wr.color_ramp.interpolation = "CONSTANT"; we = wr.color_ramp.elements
        pal = [(0.0, (0.60, 0.52, 0.42)), (0.22, (0.44, 0.38, 0.33)), (0.42, (0.66, 0.61, 0.54)), (0.60, (0.36, 0.34, 0.34)), (0.76, (0.50, 0.30, 0.22)), (0.88, (0.56, 0.50, 0.46))]
        we[0].position = 0.0; we[0].color = (*pal[0][1], 1); we[1].position = pal[1][0]; we[1].color = (*pal[1][1], 1)
        for pp, cc in pal[2:]: e_ = wr.color_ramp.elements.new(pp); e_.color = (*cc, 1)
        nt.links.new(srnd.outputs["X"], wr.inputs[0]); nt.links.new(wr.outputs[0], wall.inputs[6]); nt.links.new(wr.outputs[0], wall.inputs[7])
    bund = math_node(nt, "GREATER_THAN", srnd.outputs["Y"], 1.5); glassy = math_node(nt, "LESS_THAN", srnd.outputs["Y"], -0.5)
    stone = N(nt, "ShaderNodeMix", (-400, 300), data_type="RGBA"); nt.links.new(bund, stone.inputs[0]); nt.links.new(wall.outputs[2], stone.inputs[6]); stone.inputs[7].default_value = (0.56, 0.46, 0.33, 1)
    roofwall = N(nt, "ShaderNodeMix", (-300, 400), data_type="RGBA"); nt.links.new(is_wall, roofwall.inputs[0]); nt.links.new(tex.outputs["Color"], roofwall.inputs[6])
    curtain = N(nt, "ShaderNodeMix", (-350, 200), data_type="RGBA"); nt.links.new(glassy, curtain.inputs[0]); nt.links.new(stone.outputs[2], curtain.inputs[6]); curtain.inputs[7].default_value = (0.20, 0.31, 0.42, 1) if not DUSK else (0.10, 0.15, 0.21, 1); nt.links.new(curtain.outputs[2], roofwall.inputs[7])
    nt.links.new(math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY", glassy, is_wall), 0.75 if not DUSK else 0.92), b.inputs["Metallic"])
    glass = N(nt, "ShaderNodeMix", (-100, 400), data_type="RGBA"); nt.links.new(win, glass.inputs[0]); nt.links.new(roofwall.outputs[2], glass.inputs[6]); glass.inputs[7].default_value = (0.05, 0.07, 0.10, 1) if NIGHT else ((0.07, 0.09, 0.12, 1) if DUSK else (0.17, 0.21, 0.26, 1))
    if NIGHT or DUSK:
        dark = N(nt, "ShaderNodeMix", (100, 400), data_type="RGBA", blend_type="MULTIPLY"); dark.inputs[0].default_value = 1.0
        nt.links.new(glass.outputs[2], dark.inputs[6]); dark.inputs[7].default_value = (0.06, 0.065, 0.085, 1) if NIGHT else (1, 1, 1, 1); nt.links.new(dark.outputs[2], b.inputs["Base Color"])
        cell = N(nt, "ShaderNodeCombineXYZ", (-900, -200)); nt.links.new(math_node(nt, "FLOOR", cx), cell.inputs[0]); nt.links.new(math_node(nt, "FLOOR", cy), cell.inputs[1])
        nt.links.new(math_node(nt, "MULTIPLY", srnd.outputs["X"], 977.0), cell.inputs[2])
        noise = N(nt, "ShaderNodeTexWhiteNoise", (-700, -200), noise_dimensions="3D"); nt.links.new(cell.outputs[0], noise.inputs["Vector"])
        frac = math_node(nt, "ADD", math_node(nt, "MULTIPLY", srnd.outputs["X"], 0.30 if NIGHT else 0.22), 0.05 if NIGHT else 0.03)        # 每栋楼亮 5%–35% 的窗
        lit = math_node(nt, "MULTIPLY", math_node(nt, "LESS_THAN", noise.outputs["Value"], frac), win)
        tint = N(nt, "ShaderNodeMix", (-300, -300), data_type="RGBA"); nt.links.new(math_node(nt, "GREATER_THAN", srnd.outputs["Y"], 0.72), tint.inputs[0])
        tint.inputs[6].default_value = (1.0, 0.62, 0.30, 1); tint.inputs[7].default_value = (0.65, 0.82, 1.0, 1) if NIGHT else (1.0, 0.80, 0.55, 1)
        gold = N(nt, "ShaderNodeMix", (-100, -300), data_type="RGBA"); nt.links.new(bund, gold.inputs[0]); nt.links.new(tint.outputs[2], gold.inputs[6]); gold.inputs[7].default_value = (1.0, 0.55, 0.18, 1)
        nt.links.new(gold.outputs[2], b.inputs["Emission Color"])
        bright = N(nt, "ShaderNodeSeparateColor", (-500, -450)); nt.links.new(noise.outputs["Color"], bright.inputs[0])
        windows = math_node(nt, "MULTIPLY", lit, math_node(nt, "ADD", math_node(nt, "MULTIPLY", bright.outputs[1], 3.0 if NIGHT else 2.2), 0.8 if NIGHT else 0.5))
        flood = math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY", bund, is_wall), math_node(nt, "ADD", math_node(nt, "MULTIPLY", fy, 0.15), 0.28 if NIGHT else 0.22))   # 外滩整面墙的泛光
        nt.links.new(math_node(nt, "ADD", windows, flood), b.inputs["Emission Strength"])
    else:
        nt.links.new(glass.outputs[2], b.inputs["Base Color"])
    rough = N(nt, "ShaderNodeMix", (100, 100), data_type="FLOAT"); nt.links.new(win, rough.inputs[0]); rough.inputs[2].default_value = 0.8; rough.inputs[3].default_value = 0.35
    nt.links.new(math_node(nt, "MULTIPLY", rough.outputs[0], math_node(nt, "SUBTRACT", 1.0, math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY", glassy, is_wall), 0.72))), b.inputs["Roughness"])
    return m

bV = d["bV"].copy()
# ---- 资产库（assets3d/）：地标和精修建筑是存好的 .blend，这里只负责摆放；它们占的地方，普通楼让位
ASSETS = {} if ("--legacy-landmarks" in argv or "--no-detail" in argv or not (ROOT/"assets3d/manifest.json").exists()) else json.loads((ROOT/"assets3d/manifest.json").read_text(encoding="utf-8"))["assets"]
def _inside(pts, poly):
    poly = np.asarray(poly, dtype=float); x, y = pts[:, 0], pts[:, 1]; inside = np.zeros(len(pts), dtype=bool); j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]; xj, yj = poly[j]
        if yi != yj: inside ^= ((yi > y) != (yj > y)) & (x < (xj - xi) * (y - yi) / (yj - yi) + xi)
        j = i
    return inside
if ASSETS and FULL:
    gone = np.zeros(len(d["cen"]), dtype=bool)
    for a_ in ASSETS.values():
        for poly in a_.get("clear", []): gone |= _inside(d["cen"], np.asarray(poly, dtype=float) + [a_["x"], a_["y"]])
    for a_ in ASSETS.values():      # 被细化模型替换掉的普通楼（编号存在 npz 里）
        if a_.get("sink_ids"): gone[np.load(ROOT/"assets3d"/a_["sink_ids"])["replaced"]] = True
    if gone.any():
        _vb0 = np.zeros(len(bV), dtype=np.int64); _vb0[d["bF"].ravel()] = np.repeat(d["bFB"], 3); bV[gone[_vb0], 2] = -40.0
        d = dict(d); d["height"] = np.where(gone, 0.0, d["height"])      # 让位的楼不再长楼顶设备
        print(f"[资产] 给资产让位的普通楼 {int(gone.sum())} 栋")
def load_assets():
    """把 assets3d/manifest.json 里登记的每个 .blend 的集合追加进场景，摆到位置上，并按时段设置灯光强度。"""
    lvl = 1.0 if NIGHT else (0.35 if DUSK else 0.0); placed = {}
    for key, a_ in ASSETS.items():
        with bpy.data.libraries.load(str(ROOT/"assets3d"/a_["file"]), link=False) as (src, dst): dst.collections = [c for c in src.collections if c == a_["collection"]]
        for c in dst.collections:
            sc.collection.children.link(c)
            for o in c.objects: o.location.x += a_["x"]; o.location.y += a_["y"]; o.rotation_euler.z += math.radians(a_.get("rot_deg", 0))
            placed[key] = sorted(c.objects, key=lambda o: min((o.matrix_world @ Vector(b)).z for b in o.bound_box))
    for m in bpy.data.materials:
        n = m.node_tree.nodes.get("SH_NIGHT") if m.use_nodes and m.node_tree else None
        if n: n.outputs[0].default_value = lvl
    print(f"[资产] 摆放 {len(placed)} 个: {', '.join(a_['name'] for a_ in ASSETS.values())}")
    return placed
if STAGE == "flat": bV[:, 2] = np.where(bV[:, 2] > 0, 15.0, 0.0)
if STAGE != "outline":
    if TEXTURED:
        bUV = d["bUV"].reshape(-1, 2); brand = d["brand"].copy()
        DETAIL = FULL and "--no-detail" not in argv; CORE_R = 2000.0
        core = np.hypot(d["cen"][:, 0], d["cen"][:, 1]) < CORE_R
        if DETAIL:      # 核心区里 60 米以上的楼换成玻璃幕墙（第二个随机数写成 -1 当标记）
            glassy = ((core & (d["height"] > 60)) | (d["height"] > 90)) & (brand[:, 1] < 1.5); brand[glassy, 1] = -1.0
            print(f"[细节] 核心区 {int(core.sum()):,} 栋，其中玻璃幕墙 {int(glassy.sum()):,} 栋")
        rnd = np.repeat(brand[d["bFB"]], 3, axis=0)
        mat_b = building_mat()      # 底图阶段起，屋顶就取底图的颜色
        mesh_obj("楼栋", bV, d["bF"], mat_b, uv=bUV, uv2=rnd)
        if DETAIL:      # 楼顶结构：女儿墙围一圈做不了（没有存轮廓），改成在屋顶最大的三角形里放机房和水箱
            Fa = d["bF"]; fb = d["bFB"]; order = np.argsort(fb, kind="stable"); starts = np.searchsorted(fb[order], np.arange(len(d["height"]) + 1))
            rng = np.random.default_rng(7); RV, RF = [], []
            def box(cx, cy, z, sx, sy, h, ang):
                c, s_ = math.cos(ang), math.sin(ang); n = len(RV)
                for dz in (0, h):
                    for ax, ay in ((-1, -1), (1, -1), (1, 1), (-1, 1)): RV.append((cx + ax * sx * c - ay * sy * s_, cy + ax * sx * s_ + ay * sy * c, z + dz))
                for a_, b_, c_, d_ in ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)): RF.extend([(n + a_, n + b_, n + c_), (n + a_, n + c_, n + d_)])
            nb = 0
            for bi in np.nonzero(core & (d["height"] > 9) & (d["area"] > 250))[0]:
                fs = Fa[order[starts[bi]:starts[bi + 1]]]; tri = bV[fs]; top = tri[:, :, 2].min(axis=1) > d["height"][bi] - 0.2
                if not top.any(): continue
                T = tri[top][:, :, :2]; e1, e2 = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]; ar = np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]) * 0.5
                for k in np.argsort(ar)[::-1][:(3 if d["height"][bi] > 60 else 2)]:
                    if ar[k] < 60: break
                    a_, b_, c_ = T[k]; la, lb, lc = np.linalg.norm(b_ - c_), np.linalg.norm(a_ - c_), np.linalg.norm(a_ - b_); per = la + lb + lc
                    inc = (la * a_ + lb * b_ + lc * c_) / per; rad = 2 * ar[k] / per           # 内切圆：保证盒子落在屋顶里
                    if rad < 3: continue
                    sz = min(rad * 0.62, 14.0); long = b_ - a_ if lc >= max(la, lb) else (c_ - b_ if la >= lb else c_ - a_)
                    box(inc[0], inc[1], d["height"][bi], sz, sz * rng.uniform(0.45, 0.8), rng.uniform(2.5, 6.0) + (4 if d["height"][bi] > 100 else 0), math.atan2(long[1], long[0])); nb += 1
            if RV: mesh_obj("楼顶结构", np.array(RV, dtype=np.float32), np.array(RF), flat_mat("楼顶结构", (0.50, 0.50, 0.49) if not NIGHT else (0.03, 0.03, 0.035), 0.7))
            print(f"[细节] 楼顶结构 {nb:,} 个")
    else:
        _vb = np.zeros(len(bV), dtype=np.int64); _vb[d["bF"].ravel()] = np.repeat(d["bFB"], 3)
        _col = np.tile(np.array([0.83, 0.82, 0.78, 1.0], dtype=np.float32), (len(bV), 1))
        if HL is not None:
            _m = np.isin(d["how"][_vb], [int(x) for x in HL.split(",")]); _col[_m] = (0.03, 0.72, 0.30, 1.0)
            print(f"[标色] 高度来源 {HL}: {int(np.isin(d['how'], [int(x) for x in HL.split(',')]).sum()):,} 栋")
        _m2, _nt2, _b2 = new_mat("楼_白模"); _a2 = N(_nt2, "ShaderNodeAttribute", (-400, 0), attribute_name="Col"); _nt2.links.new(_a2.outputs["Color"], _b2.inputs["Base Color"]); _b2.inputs["Roughness"].default_value = 0.8
        mesh_obj("楼栋", bV, d["bF"], _m2, colors=_col)

# ---------------------------------------------------------------- 树
def ico():
    t = (1 + 5 ** 0.5) / 2
    v = np.array([[-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0], [0, -1, t], [0, 1, t], [0, -1, -t], [0, 1, -t], [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1]], dtype=np.float32)
    f = np.array([[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8], [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]], dtype=np.int32)
    return v / np.linalg.norm(v[0]), f
if TEXTURED:
    iv, iF = ico(); xy = d["tXY"]; r = d["tR"]; tC_ = d["tC"]
    if FULL and any(a_.get("hide_trees") for a_ in ASSETS.values()):      # 二圈里的树由街道层资产负责，这里不再种
        _r2 = json.loads((ROOT/"shots/rings.json").read_text(encoding="utf-8"))["ring2"]; _k = ~((xy[:, 0] > _r2[0]) & (xy[:, 0] < _r2[1]) & (xy[:, 1] > _r2[2]) & (xy[:, 1] < _r2[3]))
        xy = xy[_k]; r = r[_k]; tC_ = tC_[_k]
    n = len(xy)
    rs = np.random.default_rng(7); squash = rs.uniform(0.75, 1.15, n).astype(np.float32)
    TV = iv[None, :, :] * r[:, None, None]; TV[:, :, 2] *= squash[:, None]; TV[:, :, 0] += xy[:, 0:1]; TV[:, :, 1] += xy[:, 1:2]; TV[:, :, 2] += (r * 1.25)[:, None]
    TF = iF[None, :, :] + (np.arange(n, dtype=np.int32) * 12)[:, None, None]
    col = np.clip(tC_ * (np.array([0.55, 0.75, 0.5]) if not DUSK else np.array([0.40, 0.52, 0.30])) * rs.uniform(0.7, 1.1, (n, 1)), 0, 1); col = np.repeat(np.column_stack([col, np.ones(n)]), 12, axis=0)
    m, nt, b = new_mat("树"); at = N(nt, "ShaderNodeAttribute", (-400, 0), attribute_name="Col")
    if NIGHT:
        mx = N(nt, "ShaderNodeMix", (-200, 0), data_type="RGBA", blend_type="MULTIPLY"); mx.inputs[0].default_value = 1; nt.links.new(at.outputs["Color"], mx.inputs[6]); mx.inputs[7].default_value = (0.05, 0.06, 0.07, 1); nt.links.new(mx.outputs[2], b.inputs["Base Color"])
    else: nt.links.new(at.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.9
    mesh_obj("树", TV.reshape(-1, 3), TF.reshape(-1, 3), m, colors=col, smooth=True)
    print(f"[树] {n:,} 棵")

# ---------------------------------------------------------------- 地标（用代码建）
def join_as(name, objs, material):
    for o in objs:
        o.data.materials.clear(); o.data.materials.append(material)
    return objs

def prim(kind, loc, **kw):
    getattr(bpy.ops.mesh, kind)(location=loc, **kw); o = bpy.context.active_object
    if kind != "primitive_cube_add":
        for p in o.data.polygons: p.use_smooth = True
    return o

def loft(name, sections, material, cap=True):
    """sections: [(z, [[x,y],...])]，每层点数相同。连成一个带盖的壳。"""
    k = len(sections[0][1]); V = np.vstack([np.column_stack([np.asarray(p), np.full(k, z)]) for z, p in sections]); F = []
    for s in range(len(sections) - 1):
        a = s * k + np.arange(k); b2 = s * k + (np.arange(k) + 1) % k
        F.append(np.column_stack([a, b2, b2 + k])); F.append(np.column_stack([a, b2 + k, a + k]))
    if cap:
        top = (len(sections) - 1) * k; F.append(np.column_stack([np.full(k - 2, top), top + np.arange(1, k - 1), top + np.arange(2, k)]))
        F.append(np.column_stack([np.zeros(k - 2, dtype=int), np.arange(2, k), np.arange(1, k - 1)]))
    return mesh_obj(name, V, np.vstack(F), material)

def curtain_mat(name, color, emit, lit_frac=0.6):
    if DUSK: lit_frac *= 0.22
    """玻璃幕墙：按世界坐标切出楼层带，夜里一格一格随机亮。不需要贴图坐标。"""
    m, nt, b = new_mat(name); geo = N(nt, "ShaderNodeNewGeometry", (-1400, 0)); pos = N(nt, "ShaderNodeSeparateXYZ", (-1200, 0)); nt.links.new(geo.outputs["Position"], pos.inputs[0])
    cz = math_node(nt, "DIVIDE", pos.outputs["Z"], 4.2); band = math_node(nt, "GREATER_THAN", math_node(nt, "FRACT", cz), 0.14)
    along = math_node(nt, "DIVIDE", math_node(nt, "ADD", pos.outputs["X"], math_node(nt, "MULTIPLY", pos.outputs["Y"], 0.62)), 3.0)
    mull = math_node(nt, "GREATER_THAN", math_node(nt, "FRACT", along), 0.10); pane = math_node(nt, "MULTIPLY", band, mull)
    base = N(nt, "ShaderNodeMix", (-400, 200), data_type="RGBA"); nt.links.new(pane, base.inputs[0]); base.inputs[6].default_value = (color[0] * 0.45, color[1] * 0.45, color[2] * 0.45, 1); base.inputs[7].default_value = (*color, 1)
    b.inputs["Metallic"].default_value = 0.75; b.inputs["Roughness"].default_value = 0.16
    if NIGHT or DUSK:
        dk = N(nt, "ShaderNodeMix", (-200, 200), data_type="RGBA", blend_type="MULTIPLY"); dk.inputs[0].default_value = 1; nt.links.new(base.outputs[2], dk.inputs[6]); dk.inputs[7].default_value = (0.12, 0.13, 0.16, 1) if NIGHT else (0.55, 0.6, 0.7, 1); nt.links.new(dk.outputs[2], b.inputs["Base Color"])
        cell = N(nt, "ShaderNodeCombineXYZ", (-800, -200)); nt.links.new(math_node(nt, "FLOOR", along), cell.inputs[0]); nt.links.new(math_node(nt, "FLOOR", cz), cell.inputs[1])
        noise = N(nt, "ShaderNodeTexWhiteNoise", (-600, -200), noise_dimensions="3D"); nt.links.new(cell.outputs[0], noise.inputs["Vector"])
        on = math_node(nt, "MULTIPLY", math_node(nt, "LESS_THAN", noise.outputs["Value"], lit_frac), pane)
        br = N(nt, "ShaderNodeSeparateColor", (-400, -300)); nt.links.new(noise.outputs["Color"], br.inputs[0])
        b.inputs["Emission Color"].default_value = (*emit, 1)
        nt.links.new(math_node(nt, "ADD", math_node(nt, "MULTIPLY", on, math_node(nt, "ADD", math_node(nt, "MULTIPLY", br.outputs[1], 2.2), 0.5)), 0.03), b.inputs["Emission Strength"])
    else: nt.links.new(base.outputs[2], b.inputs["Base Color"])
    return m

PEARL_PARTS = []
def build_landmarks():
    night = NIGHT or DUSK
    concrete = flat_mat("混凝土", (0.62, 0.60, 0.58), 0.7, emit=(1.0, 0.75, 0.55) if night else None, strength=(0.3 if NIGHT else 0.08) if night else 0)
    glow = (1.0, 0.15, 0.45)
    ball = flat_mat("明珠球", (0.42, 0.07, 0.20), 0.22, metallic=0.3, emit=glow if night else None, strength=(3.0 if NIGHT else 0.35) if night else 0)
    glassA = curtain_mat("幕墙_蓝", (0.20, 0.30, 0.42), (0.55, 0.78, 1.0), 0.62)
    glassB = curtain_mat("幕墙_银", (0.42, 0.42, 0.40), (1.0, 0.80, 0.50), 0.70)
    glassC = curtain_mat("幕墙_青", (0.16, 0.26, 0.34), (0.70, 0.90, 1.0), 0.50)
    crown = flat_mat("塔冠灯", (0.8, 0.8, 0.8), 0.3, emit=(0.9, 0.95, 1.0) if night else None, strength=6.0 if night else 0)
    # 东方明珠 468 米：三根立柱、三根斜撑、两个大球、五个小球、太空舱、天线
    x, y = LM["pearl"]["x"], LM["pearl"]["y"]; parts = []
    for i in range(3):
        a = math.radians(90 + 120 * i); cx, cy = x + 8.5 * math.cos(a), y + 8.5 * math.sin(a)
        parts.append((prim("primitive_cylinder_add", (cx, cy, 143), radius=4.5, depth=286, vertices=24), concrete))
        fx, fy = x + 62 * math.cos(a + math.pi / 3), y + 62 * math.sin(a + math.pi / 3); top = Vector((x, y, 86)); foot = Vector((fx, fy, 0)); mid = (top + foot) / 2
        st = prim("primitive_cylinder_add", mid, radius=3.5, depth=(top - foot).length, vertices=16); st.rotation_euler = (top - foot).to_track_quat("Z", "Y").to_euler(); parts.append((st, concrete))
    parts.append((prim("primitive_cylinder_add", (x, y, 6), radius=58, depth=12, vertices=64), concrete))
    parts.append((prim("primitive_uv_sphere_add", (x, y, 93), radius=25, segments=48, ring_count=24), ball))
    for z in (140, 162, 184, 206, 228): parts.append((prim("primitive_uv_sphere_add", (x, y, z), radius=6, segments=24, ring_count=12), ball))
    parts.append((prim("primitive_uv_sphere_add", (x, y, 272), radius=22.5, segments=48, ring_count=24), ball))
    parts.append((prim("primitive_cylinder_add", (x, y, 315), radius=4, depth=60, vertices=24), concrete))
    parts.append((prim("primitive_uv_sphere_add", (x, y, 342), radius=8, segments=24, ring_count=12), ball))
    parts.append((prim("primitive_cone_add", (x, y, 409), radius1=3, radius2=0.4, depth=118, vertices=16), crown))
    for o, m in parts: o.data.materials.append(m)
    global PEARL_PARTS; PEARL_PARTS = [parts[i][0] for i in (6, 0, 2, 4, 1, 3, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16)][:len(parts)] if len(parts) >= 17 else [o for o, _ in parts]
    # 上海中心 632 米：圆角三角形截面，一边上升一边收窄、扭转 120 度
    x, y = LM["shtower"]["x"], LM["shtower"]["y"]; secs = []; ang = np.linspace(0, 2 * np.pi, 72, endpoint=False)
    for s in np.linspace(0, 1, 90):
        rad = (41 - 17 * s) * (1 + 0.16 * np.cos(3 * (ang - math.radians(120) * s))); secs.append((632 * s * 0.985, np.column_stack([x + rad * np.cos(ang), y + rad * np.sin(ang)])))
    loft("上海中心", secs, glassA)
    # 金茂 420.5 米：层层内收的方塔加塔尖
    x, y = LM["jinmao"]["x"], LM["jinmao"]["y"]; z = 0; half = 27.0; steps = [64, 52, 44, 38, 32, 28, 24, 20, 16, 14, 12, 10, 8]; rot = math.radians(22)
    def square(h2):
        c = np.array([[-h2, -h2], [h2, -h2], [h2, h2], [-h2, h2]]); R = np.array([[math.cos(rot), -math.sin(rot)], [math.sin(rot), math.cos(rot)]]); return c @ R.T + [x, y]
    secs = []
    for i, st in enumerate(steps):
        secs.append((z, square(half))); z += st; secs.append((z, square(half))); half -= 1.25 if i < 9 else 2.6
    loft("金茂大厦", secs, glassB)
    o = prim("primitive_cone_add", (x, y, z + 28), radius1=4, radius2=0.3, depth=56, vertices=8); o.data.materials.append(crown)
    # 环球金融中心 492 米：方形底，向上收成一条对角线上的刀刃
    x, y = LM["swfc"]["x"], LM["swfc"]["y"]; secs = []; rot2 = math.radians(40); R2 = np.array([[math.cos(rot2), -math.sin(rot2)], [math.sin(rot2), math.cos(rot2)]])
    for s in np.linspace(0, 1, 30):
        w = 29 * (1 - 0.86 * s ** 1.3); L = 29 * (1 + 0.38 * s)
        c = np.array([[-L, -w], [L, -w], [L, w], [-L, w]]) @ R2.T + [x, y]; secs.append((492 * s, c))
    sw = loft("环球金融中心", secs, glassC)
    try:
        cut = prim("primitive_cube_add", (x, y, 452), size=1); cut.scale = (46, 60, 40); cut.rotation_euler = (0, 0, rot2)
        for v in cut.data.vertices:            # 上宽下窄
            if v.co.z < 0: v.co.x *= 0.72
        md = sw.modifiers.new("开口", "BOOLEAN"); md.operation = "DIFFERENCE"; md.object = cut
        bpy.context.view_layer.objects.active = sw; sw.select_set(True); bpy.ops.object.modifier_apply(modifier=md.name)
        bpy.data.objects.remove(cut, do_unlink=True)
    except Exception as ex: print("[警告] 环球开口没挖成:", ex)
    print("[地标] 东方明珠、上海中心、金茂、环球金融中心")

if STAGE != "outline":
    if FULL:
        before = set(o.name for o in sc.objects)
        if ASSETS and "--export-landmarks" not in argv:
            _pl = load_assets(); PEARL_PARTS = _pl.get("pearl", [])
        else: build_landmarks()
        if "--export-landmarks" in argv:      # 把地标原样导出给浏览器查看器
            KEY = {"混凝土": "concrete", "明珠球": "ball", "幕墙_蓝": "glassA", "幕墙_银": "glassB", "幕墙_青": "glassC", "塔冠灯": "crown"}
            bpy.context.view_layer.update(); blob = bytearray(); objs = []
            for o in sc.objects:
                if o.name in before or o.type != "MESH": continue
                me = o.data; me.calc_loop_triangles(); nv = len(me.vertices); co = np.zeros(nv * 3, dtype=np.float32); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
                Mw = np.array(o.matrix_world); w = co @ Mw[:3, :3].T + Mw[:3, 3]; web = np.column_stack([w[:, 0], w[:, 2], -w[:, 1]]).astype(np.float32)
                tri = np.zeros(len(me.loop_triangles) * 3, dtype=np.int32); me.loop_triangles.foreach_get("vertices", tri)
                objs.append(dict(name=o.name, mat=KEY.get(me.materials[0].name.split(".")[0], "concrete"), nv=nv, ni=int(len(tri)), pos=len(blob))); blob += web.tobytes(); objs[-1]["idx"] = len(blob); blob += tri.astype(np.uint32).tobytes()
            (ROOT/"web/data/landmarks.bin").write_bytes(blob); (ROOT/"web/data/landmarks.json").write_text(json.dumps({"objects": objs}, ensure_ascii=False))
            print(f"[导出] 地标 {len(objs)} 个部件  {len(blob)/1e6:.2f} MB"); sys.exit(0)
    else:    # 之前的阶段，地标先用方块占位
        grey = flat_mat("地标_灰", (0.83, 0.82, 0.78), 0.8) if not TEXTURED else flat_mat("地标_素", (0.70, 0.69, 0.66), 0.8)
        for k, (hh, half) in {"pearl": (468, 12), "shtower": (632, 35), "jinmao": (420.5, 27), "swfc": (492, 29)}.items():
            h = 15.0 if STAGE == "flat" else hh
            o = prim("primitive_cube_add", (LM[k]["x"], LM[k]["y"], h / 2), size=1); o.scale = (half * 2, half * 2, h); o.data.materials.append(grey)

# ---------------------------------------------------------------- 光和天
w = bpy.data.worlds.new("天"); w.use_nodes = True; sc.world = w; wn = w.node_tree; bg = wn.nodes["Background"]
if DUSK:       # 黄昏：贴近地平线的太阳，天空从橙到深蓝
    el, az = math.radians(SUN[0]), math.radians(SUN[1])
    sun = bpy.data.lights.new("太阳", "SUN"); sun.angle = math.radians(3.0 if ASSETS else 1.5); sun.energy = float(arg("--sun-energy", "8.2" if GH else "7.0")); sun.color = ((1.0, 0.72, 0.45) if GH else (1.0, 0.64, 0.40)) if ASSETS else (1.0, 0.60, 0.36)
    if ASSETS and "--no-fill" not in argv:   # 天光补光：从头顶偏背光一侧打一盏不投影的冷色灯，背光面和楼缝里不再死黑
        _fl = bpy.data.lights.new("天光补光", "SUN"); _fl.energy = 0.70 if GH else 0.55; _fl.color = (0.50, 0.66, 1.0) if GH else (0.66, 0.72, 1.0); _fl.use_shadow = False
        _fo = bpy.data.objects.new("天光补光", _fl); sc.collection.objects.link(_fo); _fo.rotation_euler = (math.radians(28), 0, az + math.pi)
    so = bpy.data.objects.new("太阳", sun); sc.collection.objects.link(so); so.rotation_euler = (math.pi / 2 - el, 0, az)
    # 太阳所在的方向（光照方向的反向），天空在这个方向最亮最橙
    coord = N(wn, "ShaderNodeTexCoord", (-1400, 0)); sepw = N(wn, "ShaderNodeSeparateXYZ", (-1200, 0)); wn.links.new(coord.outputs["Generated"], sepw.inputs[0])
    # 光的前进方向 = Rz(az)·(0, sin θ, -cos θ)，θ = 90°-el；太阳在它的反方向
    th = math.pi / 2 - el; fx, fy = -math.sin(az) * math.sin(th), math.cos(az) * math.sin(th); sx, sy, sz = -fx, -fy, math.cos(th)
    dot = N(wn, "ShaderNodeVectorMath", (-1000, -200), operation="DOT_PRODUCT"); nrm = N(wn, "ShaderNodeVectorMath", (-1200, -200), operation="NORMALIZE"); wn.links.new(coord.outputs["Generated"], nrm.inputs[0])
    wn.links.new(nrm.outputs[0], dot.inputs[0]); dot.inputs[1].default_value = (sx, sy, sz)
    up = math_node(wn, "MAXIMUM", sepw.outputs["Z"], 0.0)
    ramp = N(wn, "ShaderNodeValToRGB", (-600, 0)); e = ramp.color_ramp.elements       # 按仰角：地平线暖，往上变蓝
    e[0].position = 0.0; e[0].color = (1.0, 0.42, 0.16, 1); e[1].position = 0.55; e[1].color = (0.035, 0.07, 0.20, 1)
    for pp, cc in ((0.05, (0.95, 0.50, 0.30)), (0.14, (0.55, 0.42, 0.50)), (0.28, (0.16, 0.22, 0.42))): e_ = ramp.color_ramp.elements.new(pp); e_.color = (*cc, 1)
    if GH and ASSETS:
        for _el, _c in zip(sorted(ramp.color_ramp.elements, key=lambda q: q.position), ((1.0, 0.56, 0.27), (0.98, 0.68, 0.44), (0.66, 0.68, 0.78), (0.20, 0.36, 0.68), (0.05, 0.14, 0.40))): _el.color = (*_c, 1)
    wn.links.new(up, ramp.inputs[0])
    glowk = math_node(wn, "POWER", math_node(wn, "MAXIMUM", dot.outputs["Value"], 0.0), 6.0)      # 太阳周围一大片亮
    core = math_node(wn, "POWER", math_node(wn, "MAXIMUM", dot.outputs["Value"], 0.0), 900.0)     # 日轮
    gl = N(wn, "ShaderNodeMix", (-300, 0), data_type="RGBA", blend_type="ADD"); wn.links.new(math_node(wn, "MULTIPLY", glowk, 1.0), gl.inputs[0]); wn.links.new(ramp.outputs[0], gl.inputs[6]); gl.inputs[7].default_value = (1.6, 0.62, 0.20, 1)
    gl2 = N(wn, "ShaderNodeMix", (-100, 0), data_type="RGBA", blend_type="ADD"); wn.links.new(core, gl2.inputs[0]); wn.links.new(gl.outputs[2], gl2.inputs[6]); gl2.inputs[7].default_value = (30.0, 18.0, 8.0, 1)
    # 太阳对面的天暗一些、偏蓝紫
    away = math_node(wn, "MULTIPLY", math_node(wn, "ADD", math_node(wn, "MULTIPLY", dot.outputs["Value"], 0.5), 0.5), 1.0)
    dim = N(wn, "ShaderNodeMix", (100, 0), data_type="RGBA", blend_type="MULTIPLY"); dim.inputs[0].default_value = 1.0; wn.links.new(gl2.outputs[2], dim.inputs[6])
    dr = N(wn, "ShaderNodeValToRGB", (-100, -300)); dr.color_ramp.elements[0].color = (0.62, 0.70, 0.88, 1) if (GH and ASSETS) else (0.42, 0.46, 0.66, 1); dr.color_ramp.elements[1].color = (1, 1, 1, 1); wn.links.new(away, dr.inputs[0]); wn.links.new(dr.outputs[0], dim.inputs[7])
    wn.links.new(dim.outputs[2], bg.inputs[0]); bg.inputs[1].default_value = 1.35 if ASSETS else 1.15
elif NIGHT:
    grad = N(wn, "ShaderNodeTexGradient", (-600, 0)); coord = N(wn, "ShaderNodeTexCoord", (-1000, 0)); mp = N(wn, "ShaderNodeMapping", (-800, 0))
    mp.inputs["Rotation"].default_value = (0, math.radians(90), 0); wn.links.new(coord.outputs["Generated"], mp.inputs[0]); wn.links.new(mp.outputs[0], grad.inputs[0])
    ramp = N(wn, "ShaderNodeValToRGB", (-400, 0)); e = ramp.color_ramp.elements; e[0].position = 0.0; e[0].color = (0.050, 0.045, 0.075, 1); e[1].position = 0.35; e[1].color = (0.003, 0.005, 0.016, 1)
    if ASSETS: e[0].color = (0.085, 0.066, 0.058, 1); e[1].position = 0.42; e[1].color = (0.0045, 0.006, 0.014, 1); _e = ramp.color_ramp.elements.new(0.14); _e.color = (0.030, 0.027, 0.036, 1)
    wn.links.new(grad.outputs[0], ramp.inputs[0]); wn.links.new(ramp.outputs[0], bg.inputs[0]); bg.inputs[1].default_value = 1.0
    moon = bpy.data.lights.new("月光", "SUN"); moon.energy = 0.05; moon.color = (0.6, 0.7, 1.0)
    mo = bpy.data.objects.new("月光", moon); sc.collection.objects.link(mo); mo.rotation_euler = (math.radians(50), 0, math.radians(120))
else:
    sun = bpy.data.lights.new("太阳", "SUN"); sun.angle = math.radians(1.2 if FULL else 2.0)
    so = bpy.data.objects.new("太阳", sun); sc.collection.objects.link(so); so.rotation_euler = (math.radians(66), 0, math.radians(-69)) if TEXTURED else (math.radians(62), 0, math.radians(-128))
    grad = N(wn, "ShaderNodeTexGradient", (-600, 0)); coord = N(wn, "ShaderNodeTexCoord", (-1000, 0)); mp = N(wn, "ShaderNodeMapping", (-800, 0))
    mp.inputs["Rotation"].default_value = (0, math.radians(90), 0); wn.links.new(coord.outputs["Generated"], mp.inputs[0]); wn.links.new(mp.outputs[0], grad.inputs[0])
    ramp = N(wn, "ShaderNodeValToRGB", (-400, 0)); e = ramp.color_ramp.elements
    if TEXTURED: e[0].position = 0.0; e[0].color = (1.0, 0.70, 0.46, 1); e[1].position = 0.5; e[1].color = (0.14, 0.30, 0.68, 1); mid = ramp.color_ramp.elements.new(0.14); mid.color = (0.62, 0.66, 0.80, 1); sun.energy = 4.2; sun.color = (1.0, 0.78, 0.56)
    if TEXTURED and ASSETS and "--no-fill" not in argv:   # 白天：太阳更亮更白、影子软一点、天更蓝，加一盏不投影的天光，画面不再发灰
        sun.energy = 5.0; sun.color = (1.0, 0.88, 0.72); sun.angle = math.radians(2.2); e[1].color = (0.10, 0.25, 0.66, 1); mid.color = (0.56, 0.64, 0.80, 1)
        _fl = bpy.data.lights.new("天光补光", "SUN"); _fl.energy = 0.30; _fl.color = (0.82, 0.90, 1.0); _fl.use_shadow = False
        _fo = bpy.data.objects.new("天光补光", _fl); sc.collection.objects.link(_fo); _fo.rotation_euler = (math.radians(25), 0, math.radians(-69 + 180))
    else: e[0].position = 0.0; e[0].color = (0.78, 0.74, 0.66, 1); e[1].position = 0.6; e[1].color = (0.30, 0.44, 0.72, 1); mid = ramp.color_ramp.elements.new(0.10); mid.color = (0.62, 0.66, 0.74, 1); sun.energy = 5.5; sun.color = (1.0, 0.90, 0.76)
    wn.links.new(grad.outputs[0], ramp.inputs[0]); wn.links.new(ramp.outputs[0], bg.inputs[0]); bg.inputs[1].default_value = 1.0 if TEXTURED else 0.55

# ---------------------------------------------------------------- 雾气：越远越淡，藏住地平线
# ---- 云：有资产库的新城市才加（旧画面保持原样）。按视线方向投到一张「天花板」上取噪声，地平线附近淡出
if ASSETS and FULL and "--no-clouds" not in argv:
    _src = bg.inputs[0].links[0].from_socket if bg.inputs[0].links else None
    _tc = N(wn, "ShaderNodeTexCoord", (-1400, 900)); _nr = N(wn, "ShaderNodeVectorMath", (-1200, 900), operation="NORMALIZE"); wn.links.new(_tc.outputs["Generated"], _nr.inputs[0])
    _sp = N(wn, "ShaderNodeSeparateXYZ", (-1000, 900)); wn.links.new(_nr.outputs[0], _sp.inputs[0]); _z = math_node(wn, "MAXIMUM", _sp.outputs["Z"], 0.05)
    _cb = N(wn, "ShaderNodeCombineXYZ", (-800, 900)); wn.links.new(math_node(wn, "MULTIPLY", math_node(wn, "DIVIDE", _sp.outputs["X"], _z), 0.55), _cb.inputs[0]); wn.links.new(math_node(wn, "DIVIDE", _sp.outputs["Y"], _z), _cb.inputs[1])
    _n1 = N(wn, "ShaderNodeTexNoise", (-600, 900)); _n1.inputs["Scale"].default_value = 0.55; _n1.inputs["Detail"].default_value = 7.0; _n1.inputs["Roughness"].default_value = 0.62; wn.links.new(_cb.outputs[0], _n1.inputs["Vector"])
    _n2 = N(wn, "ShaderNodeTexNoise", (-600, 700)); _n2.inputs["Scale"].default_value = 1.7; _n2.inputs["Detail"].default_value = 4.0; wn.links.new(_cb.outputs[0], _n2.inputs["Vector"])
    _mr = N(wn, "ShaderNodeMapRange", (-400, 900)); _mr.inputs[1].default_value = 0.50; _mr.inputs[2].default_value = 0.74; wn.links.new(_n1.outputs[0], _mr.inputs[0])
    _fd = N(wn, "ShaderNodeMapRange", (-400, 700)); _fd.inputs[1].default_value = 0.03; _fd.inputs[2].default_value = 0.22; wn.links.new(_sp.outputs["Z"], _fd.inputs[0])
    _fac = math_node(wn, "MULTIPLY", math_node(wn, "MULTIPLY", _mr.outputs[0], _fd.outputs[0]), 0.55 if NIGHT else (0.80 if DUSK else 0.85))
    _dk, _br = (((0.010, 0.010, 0.020), (0.075, 0.055, 0.065)) if NIGHT else ((((0.34, 0.33, 0.44), (1.5, 1.0, 0.68)) if GH else ((0.15, 0.12, 0.22), (1.55, 0.66, 0.36))) if DUSK else ((0.60, 0.64, 0.70), (1.30, 1.30, 1.30))))
    _cc = N(wn, "ShaderNodeMix", (-200, 800), data_type="RGBA"); wn.links.new(_n2.outputs[0], _cc.inputs[0]); _cc.inputs[6].default_value = (*_dk, 1); _cc.inputs[7].default_value = (*_br, 1)
    _mx = N(wn, "ShaderNodeMix", (0, 800), data_type="RGBA"); wn.links.new(_fac, _mx.inputs[0]); wn.links.new(_cc.outputs[2], _mx.inputs[7])
    if _src is not None: wn.links.new(_src, _mx.inputs[6])
    else: _mx.inputs[6].default_value = tuple(bg.inputs[0].default_value)
    wn.links.new(_mx.outputs[2], bg.inputs[0])
polish22 = STAGE=="day" and "--day-polish22" in argv
if polish22:
    sun.energy=6.3
    sun.angle=math.radians(1.6)
    sun.color=(1.,.895,.78)
    so.rotation_euler=(math.radians(58),0,math.radians(-47))
    bg.inputs[1].default_value=.83
    e[0].color=(.61,.73,.89,1)
    mid.color=(.37,.57,.84,1)
    if "天光补光" in bpy.data.lights:bpy.data.lights["天光补光"].energy=.21
def add_fog(m, color, k):
    nt = m.node_tree; out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
    if not out or not out.inputs[0].links: return
    src = out.inputs[0].links[0].from_socket
    cam = N(nt, "ShaderNodeCameraData", (300, -300)); f = math_node(nt, "SUBTRACT", 1.0, math_node(nt, "POWER", 2.718, math_node(nt, "DIVIDE", cam.outputs["View Distance"], -k)))
    if polish22:
        # Keep near contrast; soften the abrupt edge beyond the modeled centre.
        beyond=math_node(nt,"MAXIMUM",0.,math_node(nt,"SUBTRACT",cam.outputs["View Distance"],7600.))
        haze=math_node(nt,"DIVIDE",beyond,math_node(nt,"ADD",beyond,12400.))
        f=math_node(nt,"MAXIMUM",f,haze)
    em = N(nt, "ShaderNodeEmission", (300, -500)); em.inputs[0].default_value = (*color, 1); em.inputs[1].default_value = 1.0
    mix = N(nt, "ShaderNodeMixShader", (600, 0)); nt.links.new(f, mix.inputs[0]); nt.links.new(src, mix.inputs[1]); nt.links.new(em.outputs[0], mix.inputs[2]); nt.links.new(mix.outputs[0], out.inputs[0])
for m in bpy.data.materials:
    if not m.use_nodes: continue
    if m.name.startswith("字"): continue
    if m.name=="远郊20" and DUSK: add_fog(m,(.217,.172,.225),14500.)
    elif DUSK: add_fog(m, (0.68, 0.60, 0.58) if (GH and ASSETS) else (0.36, 0.29, 0.40), float(arg("--fog", "21000" if (GH and ASSETS) else "30000")))
    elif NIGHT: add_fog(m, (0.012, 0.013, 0.022), 40000.0)
    elif polish22: add_fog(m,(.49,.61,.75),65000.)
    elif TEXTURED: add_fog(m, (0.80, 0.72, 0.68), 60000.0)
    else: add_fog(m, (0.60, 0.60, 0.62), 42000.0)

# 分层出图：--hide 水面,道路,绿地 去掉这些层；--tag 给输出文件名加后缀
TAG = arg("--tag", "")
for nm in [x for x in arg("--hide", "").split(",") if x]:
    for o in [o for o in sc.objects if o.name.split(".")[0] == nm]: bpy.data.objects.remove(o, do_unlink=True)
# ---------------------------------------------------------------- 机位和运镜
for name, (pos, look, lens) in CAMS.items():
    cd = bpy.data.cameras.new(name); cd.lens = lens; cd.clip_start = 5; cd.clip_end = 90000; cd.sensor_width = 36
    if name == "top": cd.type = "ORTHO"; cd.ortho_scale = (maxx - minx) * 1.02
    co = bpy.data.objects.new("cam_" + name, cd); sc.collection.objects.link(co); co.location = pos
    co.rotation_euler = (Vector(look) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
for item in arg("--camdef", "").split(";"):      # 临时机位: 名:x,y,z:lx,ly,lz:焦距
    if item.count(":") == 3:
        nm, a_, b_, ln = item.split(":"); cd = bpy.data.cameras.new(nm); cd.lens = float(ln); cd.clip_start = 2; cd.clip_end = 90000; cd.sensor_width = 36
        co = bpy.data.objects.new("cam_" + nm, cd); sc.collection.objects.link(co); co.location = [float(v) for v in a_.split(",")]
        co.rotation_euler = (Vector([float(v) for v in b_.split(",")]) - Vector(co.location)).to_track_quat("-Z", "Y").to_euler()
if arg("--cams", None):      # 机位清单文件：{"cams":[{name,pos,look,lens}]}，--cam all 表示全渲
    _cl = json.loads(Path(arg("--cams", "")).read_text(encoding="utf-8"))["cams"]
    for c_ in _cl:
        cd = bpy.data.cameras.new(c_["name"]); cd.lens = c_["lens"]; cd.clip_start = 1; cd.clip_end = 90000; cd.sensor_width = 36
        co = bpy.data.objects.new("cam_" + c_["name"], cd); sc.collection.objects.link(co); co.location = c_["pos"]
        co.rotation_euler = (Vector(c_["look"]) - Vector(c_["pos"])).to_track_quat("-Z", "Y").to_euler()
    if CAM == "all": CAM = ",".join(c_["name"] for c_ in _cl)
sc.camera = bpy.data.objects["cam_" + CAM.split(",")[0]]

MOVES = {   # 运镜：关键帧 (进度 0–1, 位置, 看向, 焦距)
    "reveal": [(0.0, (-5200, -4300, 380), (-900, -700, 300), 24), (0.55, (-3600, -2900, 1300), (-200, -100, 160), 30), (1.0, (-3300, -2700, 1500), (-150, -80, 130), 35)],
    "orbit": [(0.0, (-2300, -1400, 620), (0, -150, 230), 35), (0.5, (-300, -2700, 560), (0, -150, 230), 35), (1.0, (2000, -1900, 620), (0, -150, 230), 35)],
    "dive": [(0.0, (-2600, 1700, 1900), (-432, 243, 250), 28), (0.6, (-1400, 800, 620), (-432, 243, 270), 32), (1.0, (-900, 420, 330), (-432, 243, 290), 40)],
    "descend": [(0.0, (-4300, -3700, 2400), (300, 0, 60), 32), (0.5, (-2500, -2100, 950), (150, -200, 150), 30), (1.0, (-1000, -560, 60), (140, -380, 250), 24)],
    "hold": [(0.0, (-3300, -2700, 1500), (-150, -80, 130), 35), (1.0, (-3200, -2620, 1440), (-150, -80, 130), 35)],
    "low": [(0.0, (-3300, -2700, 1500), (-150, -80, 130), 35), (1.0, (-2300, -1900, 120), (-100, -150, 60), 30)],
    "tilt": [(0.0, (-150, -260, 15000), (-150, -80, 0), 35), (0.45, (-1500, -1300, 8000), (-150, -80, 40), 35), (1.0, (-3300, -2700, 1500), (-150, -80, 130), 35)],
    "river": [(0.0, (-1500, -3200, 90), (-900, -1200, 120), 24), (0.5, (-1100, -1500, 110), (-300, -200, 200), 26), (1.0, (-1050, -350, 140), (150, -330, 330), 28)],
}
STEP = int(arg("--step", "1"))
SHOTS = json.loads(Path(arg("--shots", "")).read_text(encoding="utf-8")) if arg("--shots", None) else None
if SHOTS and arg("--only", None): SHOTS = [x for x in SHOTS if x["name"] in arg("--only", "").split(",")]     # [{name, keys, frames:[a,b], track:"..."}]
if arg("--keys", None): MOVES[ANIM] = [tuple(k) for k in json.loads(arg("--keys", "[]"))]
RISE = arg("--rise", None); _rise_state = {}
def setup_move(name, keys, f0, f1):
    cam = bpy.data.objects.get("cam_运镜"); tgt = bpy.data.objects.get("看向")
    if cam is None:
        cd = bpy.data.cameras.new("运镜"); cd.clip_start = 2; cd.clip_end = 90000; cam = bpy.data.objects.new("cam_运镜", cd); sc.collection.objects.link(cam)
        tgt = bpy.data.objects.new("看向", None); sc.collection.objects.link(tgt)
        con = cam.constraints.new("TRACK_TO"); con.target = tgt; con.track_axis = "TRACK_NEGATIVE_Z"; con.up_axis = "UP_Y"
    cd = cam.data
    for idb in (cam, tgt, cd): idb.animation_data_clear()
    for p_, pos, look, lens in keys:
        f = round(f0 + p_ * (f1 - f0)); cam.location = pos; tgt.location = look; cd.lens = lens
        cam.keyframe_insert("location", frame=f); tgt.keyframe_insert("location", frame=f); cd.keyframe_insert("lens", frame=f)
    sc.camera = cam; sc.frame_start, sc.frame_end = f0, f1; sc.frame_step = STEP; sc.render.fps = FPS
    _rise_state["f"] = (f0, f1)
if ANIM or SHOTS:
    f0, f1 = FRAMES
    if ANIM: setup_move(ANIM, MOVES[ANIM], f0, f1)
    # --rise zero|flat  楼从地面（或从统一的 15 米）长到这个阶段的高度；--wave near|center 决定从哪儿开始
    if RISE and "楼栋" in bpy.data.objects:
        me_b = bpy.data.objects["楼栋"].data; Vt = bV.copy(); vb = np.zeros(len(Vt), dtype=np.int64); vb[d["bF"].ravel()] = np.repeat(d["bFB"], 3)
        org = np.array([-3300.0, -2700.0]) if arg("--wave", "near") == "near" else np.array([0.0, -100.0])
        dist = np.hypot(d["cen"][vb, 0] - org[0], d["cen"][vb, 1] - org[1]); dmax = float(dist.max()); band = 1400.0
        z_to = Vt[:, 2].copy(); z_from = np.zeros_like(z_to) if RISE == "zero" else np.where(z_to > 0, 15.0, 0.0)
        RISE_SPAN = float(arg("--rise-span", "0.86"))
        def rise(scene, *_):
            a_, b_ = _rise_state["f"]; u = (scene.frame_current - a_) / max(1, (b_ - a_) * RISE_SPAN); u = u if _rise_state.get("on", True) else 9.0; k = np.clip((u * (dmax + band) - dist) / band, 0, 1); k = k * k * (3 - 2 * k)
            Vn = Vt.copy(); Vn[:, 2] = z_from + (z_to - z_from) * k; me_b.vertices.foreach_set("co", Vn.ravel()); me_b.update()
        bpy.app.handlers.frame_change_pre.append(rise)

if (ANIM or SHOTS) and "--assemble" in argv and FULL:      # 东方明珠的部件按搭建顺序一件一件出现
    f0, f1 = FRAMES; span = (f1 - f0) * float(arg("--assemble-span", "0.7")); n_p = len(PEARL_PARTS)
    for i, o in enumerate(PEARL_PARTS):
        fa = f0 + span * i / n_p; base_s = tuple(o.scale)
        o.scale = (0, 0, 0); o.keyframe_insert("scale", frame=f0); o.keyframe_insert("scale", frame=round(fa))
        o.scale = tuple(v * 1.12 for v in base_s); o.keyframe_insert("scale", frame=round(fa) + 4)
        o.scale = base_s; o.keyframe_insert("scale", frame=round(fa) + 8)
    print(f"[拼装] 东方明珠 {n_p} 个部件")
def write_track(outdir, spec, fa, fb):
    from bpy_extras.object_utils import world_to_camera_view
    pts = {k: (LM[k]["x"], LM[k]["y"], h) for k, h in (("pearl", 468.0), ("shtower", 632.0), ("jinmao", 420.5), ("swfc", 492.0))}
    for item in (spec or "").split(";"):
        if ":" in item: nm, xyz = item.split(":"); pts[nm] = tuple(float(v) for v in xyz.split(","))
    tr = {k: [] for k in pts}
    for f in range(fa, fb + 1):
        sc.frame_set(f)
        for k, pnt in pts.items():
            v = world_to_camera_view(sc, sc.camera, Vector(pnt)); tr[k].append([round(v.x, 4), round(1 - v.y, 4), round(v.z, 1)])
    outdir.mkdir(parents=True, exist_ok=True); (outdir/"track.json").write_text(json.dumps(tr))
    print(f"[跟踪] {len(pts)} 个点 × {fb-fa+1} 帧")
# ---------------------------------------------------------------- 渲染
if ENGINE == "eevee":
    sc.render.engine = "BLENDER_EEVEE"
    for prop, val in (("taa_render_samples", SAMPLES), ("use_shadows", True), ("use_raytracing", DUSK or NIGHT or bool(ASSETS)), ("use_fast_gi", True), ("fast_gi_distance", 60.0), ("shadow_ray_count", 2), ("shadow_step_count", 8), ("fast_gi_ray_count", 3), ("fast_gi_step_count", 12)):
        try: setattr(sc.eevee, prop, val)
        except Exception: pass
else:
    sc.render.engine = "CYCLES"; sc.cycles.samples = SAMPLES; sc.cycles.use_denoising = True; sc.render.use_persistent_data = True
    try:
        if sys.platform != "darwin" or "--cpu" in argv: raise RuntimeError("使用 CPU")
        prefs = bpy.context.preferences.addons["cycles"].preferences; prefs.compute_device_type = "METAL"; prefs.get_devices()
        for dv in prefs.devices: dv.use = True
        sc.cycles.device = "GPU"
    except Exception as ex: print("[警告] GPU 未启用:", ex)
if ASSETS and (DUSK or NIGHT) and (ROOT/"assets3d/streets.npz").exists() and "--no-streetlights" not in argv:
    # 镜头经过的街上，路灯是真的灯：把人、车、路面照亮（魔都 City 里也是只点亮最近的几盏）
    _L = np.load(ROOT/"assets3d/streets.npz"); _L = _L["lights"] if "lights" in _L.files else np.zeros((0, 3)); _lc = bpy.data.collections.new("路灯光"); sc.collection.children.link(_lc)
    _ld = bpy.data.lights.new("路灯", "POINT"); _ld.energy = 2000.0 if NIGHT else 1500.0; _ld.color = (1.0, 0.80, 0.56); _ld.shadow_soft_size = 0.35; _ld.use_shadow = "--lamp-shadows" in argv
    try: _ld.use_custom_distance = True; _ld.cutoff_distance = 42.0
    except Exception: pass
    for _i, (_x, _y, _z) in enumerate(_L): _o = bpy.data.objects.new(f"路灯光{_i}", _ld); _o.location = (float(_x), float(_y), float(_z)); _lc.objects.link(_o)
    print(f"[灯光] 真实路灯 {len(_L)} 盏")
if ASSETS and FULL and "--no-glow" not in argv:
    # 光晕：霓虹招牌、路灯、亮窗周围一圈柔光
    try:
        _t = bpy.data.node_groups.new("后期", "CompositorNodeTree"); sc.compositing_node_group = _t
        _t.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        _rl = _t.nodes.new("CompositorNodeRLayers"); _gl = _t.nodes.new("CompositorNodeGlare"); _go = _t.nodes.new("NodeGroupOutput")
        for _k, _v in (("Type", "Bloom"), ("Quality", "High"), ("Threshold", 1.4 if NIGHT else (3.0 if DUSK else 1.6)), ("Strength", 0.28 if NIGHT else (0.16 if DUSK else 0.2)), ("Size", 0.45), ("Saturation", 1.0)):
            try: _gl.inputs[_k].default_value = _v
            except Exception as _e: print("[光晕] 参数", _k, _e)
        _t.links.new(_rl.outputs["Image"], _gl.inputs["Image"]); _t.links.new(_gl.outputs["Image"], _go.inputs[0]); sc.render.use_compositing = True
    except Exception as ex: print("[警告] 光晕没加上:", ex)
sc.render.resolution_x, sc.render.resolution_y = RES; sc.render.resolution_percentage = 100
try:
    sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast" if not (NIGHT or DUSK) else ("AgX - Punchy" if (DUSK and GH and ASSETS) else "AgX - High Contrast")
    sc.view_settings.exposure = float(arg("--exposure", "0.0" if NIGHT else (("-0.30" if (GH and ASSETS) else "-0.35") if DUSK else ("-0.15" if not TEXTURED else "-0.25"))))
    if polish22: sc.view_settings.look="AgX - High Contrast"
    if "--mblur" in argv: sc.render.use_motion_blur = True; sc.render.motion_blur_shutter = 0.5
except Exception as ex: print("[警告] 色彩设置:", ex)
tris = sum(len(o.data.polygons) for o in sc.objects if o.type == "MESH")
print(f"[场景] 阶段 {STAGE}  共 {tris:,} 个面  搭建用时 {time.time()-t0:.1f}s")
if "--save" in argv: bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/"data/processed"/f"shanghai_{STAGE}.blend"))
if arg("--save-as", None):       # 正式工程：贴图打包进去，换台电脑也能打开
    try: bpy.ops.file.pack_all()
    except Exception as e: print("[保存] 打包贴图失败", e)
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/arg("--save-as", None)), compress=True); print("[保存]", arg("--save-as", None), f"{(ROOT/arg('--save-as', None)).stat().st_size/1e6:.0f} MB")
if "--save-only" in argv: sys.exit(0)
t1 = time.time()
def render_move(name, fa, fb, track):
    t1 = time.time(); out = Path(os.environ.get("SH3D_WORK", str(ROOT/"renders")))/"anim"/name; out.mkdir(parents=True, exist_ok=True)
    if track is not None: write_track(out, track, fa, fb)
    sc.render.filepath = str(out/"f_"); sc.render.image_settings.file_format = "JPEG"; sc.render.image_settings.quality = 93
    bpy.ops.render.render(animation=True); n = len(range(fa, fb + 1, STEP))
    print(f"[渲染] 运镜 {name}: {n} 帧  {time.time()-t1:.1f}s  ({(time.time()-t1)/n:.2f}s/帧)")
if "--clay" in argv:      # 白模版：同一座城市、同样的机位，全部刷成灰白，去掉车、人、树、路灯和窗灯（片头「白模擦成成片」用）
    _cm = bpy.data.materials.new("白模"); _cm.use_nodes = True; _b = _cm.node_tree.nodes["Principled BSDF"]; _b.inputs["Base Color"].default_value = (0.74, 0.74, 0.72, 1); _b.inputs["Roughness"].default_value = 0.92
    _gm = bpy.data.materials.new("白模_地"); _gm.use_nodes = True; _b = _gm.node_tree.nodes["Principled BSDF"]; _b.inputs["Base Color"].default_value = (0.42, 0.42, 0.41, 1); _b.inputs["Roughness"].default_value = 0.95
    _wm = bpy.data.materials.new("白模_水"); _wm.use_nodes = True; _b = _wm.node_tree.nodes["Principled BSDF"]; _b.inputs["Base Color"].default_value = (0.30, 0.31, 0.33, 1); _b.inputs["Roughness"].default_value = 0.6
    for o_ in list(bpy.data.objects):
        if o_.type == "LIGHT" and o_.data.type != "SUN": bpy.data.objects.remove(o_, do_unlink=True); continue
        if o_.type == "LIGHT": o_.data.color = (1.0, 0.97, 0.92); o_.data.energy = 4.6 if o_.data.use_shadow else 0.4; continue
        if o_.type != "MESH": continue
        if o_.name in ("街道层_路灯车树船", "树", "道路") or o_.name.startswith("大字"): bpy.data.objects.remove(o_, do_unlink=True); continue
        m_ = _wm if o_.name == "水面" else (_gm if o_.name.startswith("地面") or o_.name == "街道层_路面" else _cm)
        for i_ in range(len(o_.data.materials)): o_.data.materials[i_] = m_
    for n_ in list(wn.nodes):
        if n_.type not in ("BACKGROUND", "OUTPUT_WORLD"): wn.nodes.remove(n_)
    bg.inputs[0].default_value = (0.80, 0.84, 0.90, 1); bg.inputs[1].default_value = 0.9
    sc.view_settings.look = "AgX - Base Contrast" if "AgX - Base Contrast" in [l_.identifier for l_ in type(sc.view_settings).bl_rna.properties["look"].enum_items] else sc.view_settings.look; sc.view_settings.exposure = -0.6
if "--list-objects" in argv:
    for o_ in bpy.data.objects: print("[物体]", o_.type, o_.name, len(o_.data.polygons) if o_.type == "MESH" else "", [m_.name for m_ in o_.data.materials][:6] if o_.type == "MESH" else "")
if SHOTS:
    for sh in SHOTS:
        fa, fb = sh.get("frames", FRAMES); setup_move(sh["name"], sh["keys"], fa, fb); _rise_state["on"] = sh.get("rise", True); render_move(f"{STAGE}_{sh['name']}{TAG}", fa, min(fb, fa + int(arg("--max-frames", "100000")) - 1), sh.get("track"))
elif ANIM:
    render_move(f"{STAGE}_{ANIM}{TAG}", FRAMES[0], FRAMES[1], arg("--track", None))
else:
    for cname in CAM.split(","):
        t1 = time.time(); sc.camera = bpy.data.objects["cam_" + cname]
        out = (Path(arg("--out", "")) if arg("--out", None) else ROOT/"renders")/f"{STAGE}_{cname}{TAG}.png"; out.parent.mkdir(parents=True, exist_ok=True); sc.render.filepath = str(out); sc.render.image_settings.file_format = "PNG"
        bpy.ops.render.render(write_still=True)
        print(f"[渲染] {out.name}  {RES[0]}x{RES[1]}  {SAMPLES} 采样  {time.time()-t1:.1f}s")
