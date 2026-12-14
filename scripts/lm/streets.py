"""街道层的材质和物体。网格由 scripts/gen_streets.py 生成（assets3d/streets.npz）。"""
from pathlib import Path
import numpy as np
from .common import pbr, facade, obj_from_arrays, _new, _N, _m, _mix

NAME = "街道层"; HIDE_TREES = "ring2"

def road_mat():
    """路面：u = 离中线的距离（米），v = 里程（米）。Tint: R=半宽/20, G=车道数/10, B=是否主干路。"""
    m, nt, b, night = _new("街_路面"); uv = _N(nt, "ShaderNodeUVMap", uv_map="UVMap"); s = _N(nt, "ShaderNodeSeparateXYZ"); nt.links.new(uv.outputs["UV"], s.inputs[0])
    tc = _N(nt, "ShaderNodeAttribute", attribute_name="Tint"); ts = _N(nt, "ShaderNodeSeparateColor"); nt.links.new(tc.outputs["Color"], ts.inputs[0])
    hw = _m(nt, "MULTIPLY", ts.outputs[0], 20.0); major = _m(nt, "GREATER_THAN", ts.outputs[2], 0.5); au = _m(nt, "ABSOLUTE", s.outputs["X"]); v = s.outputs["Y"]
    def band(x, a, c): return _m(nt, "MULTIPLY", _m(nt, "GREATER_THAN", x, a), _m(nt, "LESS_THAN", x, c))
    edge = band(_m(nt, "SUBTRACT", hw, au), 0.30, 0.45)
    center = _m(nt, "MULTIPLY", _m(nt, "LESS_THAN", au, 0.22), _m(nt, "GREATER_THAN", au, 0.08))
    lane = _m(nt, "MULTIPLY", _m(nt, "MULTIPLY", _m(nt, "LESS_THAN", _m(nt, "ABSOLUTE", _m(nt, "SUBTRACT", _m(nt, "FRACT", _m(nt, "DIVIDE", au, 3.4)), 0.5)), 0.02), _m(nt, "LESS_THAN", _m(nt, "FRACT", _m(nt, "DIVIDE", v, 9.0)), 0.42)),
              _m(nt, "LESS_THAN", au, _m(nt, "SUBTRACT", hw, 1.5)))
    white = _m(nt, "MULTIPLY", _m(nt, "MAXIMUM", edge, lane), major); yellow = _m(nt, "MULTIPLY", center, major)
    nz = _N(nt, "ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 0.6; nz.inputs["Detail"].default_value = 5.0; nt.links.new(uv.outputs["UV"], nz.inputs["Vector"])
    asphalt = _mix(nt, nz.outputs[0], (0.028, 0.029, 0.031), (0.060, 0.060, 0.062))
    col = _mix(nt, yellow, _mix(nt, white, asphalt, (0.72, 0.72, 0.70)), (0.80, 0.58, 0.08))
    nt.links.new(col, b.inputs["Base Color"]); nt.links.new(_mix(nt, _m(nt, "MULTIPLY", _m(nt, "MAXIMUM", _m(nt, "SUBTRACT", night, 0.45), 0.0), 1.35), _mix(nt, nz.outputs[0], 0.38, 0.62, kind="FLOAT"), _mix(nt, nz.outputs[0], 0.10, 0.32, kind="FLOAT"), kind="FLOAT"), b.inputs["Roughness"])   # 夜里路面像刚下过雨
    pool = _m(nt, "POWER", _m(nt, "ADD", 0.5, _m(nt, "MULTIPLY", _m(nt, "COSINE", _m(nt, "MULTIPLY", v, 6.2832 / 34.0)), 0.5)), 3.0)      # 路灯下的光斑
    b.inputs["Emission Color"].default_value = (1.0, 0.62, 0.30, 1)
    nt.links.new(_m(nt, "MULTIPLY", _m(nt, "ADD", _m(nt, "ADD", 0.010, _m(nt, "MULTIPLY", pool, 0.15)), _m(nt, "MULTIPLY", _m(nt, "MULTIPLY", _m(nt, "MAXIMUM", white, yellow), 0.25), major)), _m(nt, "POWER", night, 0.7)), b.inputs["Emission Strength"])
    return m

def walk_mat():
    m, nt, b, night = _new("街_人行道"); uv = _N(nt, "ShaderNodeUVMap", uv_map="UVMap"); s = _N(nt, "ShaderNodeSeparateXYZ"); nt.links.new(uv.outputs["UV"], s.inputs[0])
    g = _m(nt, "MAXIMUM", _m(nt, "LESS_THAN", _m(nt, "FRACT", _m(nt, "DIVIDE", s.outputs["X"], 0.9)), 0.05), _m(nt, "LESS_THAN", _m(nt, "FRACT", _m(nt, "DIVIDE", s.outputs["Y"], 0.9)), 0.05))
    nz = _N(nt, "ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 0.25; nt.links.new(uv.outputs["UV"], nz.inputs["Vector"])
    nt.links.new(_mix(nt, g, _mix(nt, nz.outputs[0], (0.20, 0.19, 0.18), (0.30, 0.29, 0.27)), (0.12, 0.12, 0.12)), b.inputs["Base Color"]); b.inputs["Roughness"].default_value = 0.8
    pool = _m(nt, "POWER", _m(nt, "ADD", 0.5, _m(nt, "MULTIPLY", _m(nt, "COSINE", _m(nt, "MULTIPLY", s.outputs["Y"], 6.2832 / 34.0)), 0.5)), 2.0)
    b.inputs["Emission Color"].default_value = (1.0, 0.62, 0.30, 1); nt.links.new(_m(nt, "MULTIPLY", _m(nt, "ADD", 0.02, _m(nt, "MULTIPLY", pool, 0.18)), _m(nt, "POWER", night, 0.7)), b.inputs["Emission Strength"])
    return m

def materials():
    return [road_mat(), walk_mat(),
            pbr("街_车漆", (1, 1, 1), 0.28, 0.6, tint=True), pbr("街_车窗", (0.03, 0.04, 0.05), 0.1, 0.9),
            pbr("街_车头灯", (0.9, 0.9, 0.85), 0.3, 0.0, emit=(1.0, 0.96, 0.85), e_night=30.0, e_day=1.0), pbr("街_车尾灯", (0.4, 0.02, 0.02), 0.3, 0.0, emit=(1.0, 0.05, 0.03), e_night=18.0, e_day=0.6),
            pbr("街_灯杆", (0.22, 0.23, 0.24), 0.5, 0.8), pbr("街_灯头", (0.9, 0.9, 0.85), 0.4, 0.0, emit=(1.0, 0.72, 0.40), e_night=40.0, e_day=0.0),
            pbr("街_树干", (0.16, 0.11, 0.07), 0.9), leaf_mat(),
            pbr("街_船身", (0.86, 0.86, 0.84), 0.5, 0.1),
            facade("街_船舱", glass=(0.08, 0.10, 0.12), frame=(0.85, 0.85, 0.83), du=1.6, dv=2.4, fu=0.2, fv=0.3, f_metal=0.1, lit=(1.0, 0.85, 0.6), lit_frac=0.9, lit_strength=2.4, dusk_lit=0.8),
            pbr("街_船灯带", (0.3, 0.3, 0.3), 0.4, 0.3, emit=(1, 1, 1), e_night=7.0, tint=True),
            pbr("街_桥墩", (0.46, 0.46, 0.45), 0.85), pbr("街_轮胎", (0.02, 0.02, 0.02), 0.9),
            zebra_mat(), pbr("街_红灯", (0.5, 0.02, 0.02), 0.3, emit=(1.0, 0.06, 0.03), e_night=25.0, e_day=6.0), pbr("街_绿灯", (0.02, 0.5, 0.15), 0.3, emit=(0.1, 1.0, 0.45), e_night=25.0, e_day=6.0),
            pbr("街_衣服", (1, 1, 1), 0.8, tint=True, emit=(0.5, 0.35, 0.22), e_night=0.10), pbr("街_皮肤", (0.78, 0.60, 0.48), 0.6), leaf_mat("街_树叶_远", False), pbr("街_浪花",(.37,.4,.36),.58)]

def zebra_mat():
    m, nt, b, night = _new("街_斑马线"); uv = _N(nt, "ShaderNodeUVMap", uv_map="UVMap"); s = _N(nt, "ShaderNodeSeparateXYZ"); nt.links.new(uv.outputs["UV"], s.inputs[0])
    tc = _N(nt, "ShaderNodeAttribute", attribute_name="Tint"); ts = _N(nt, "ShaderNodeSeparateColor"); nt.links.new(tc.outputs["Color"], ts.inputs[0])
    stripe = _m(nt, "MAXIMUM", _m(nt, "LESS_THAN", _m(nt, "FRACT", _m(nt, "DIVIDE", s.outputs["X"], 1.0)), 0.5), _m(nt, "LESS_THAN", ts.outputs[0], 0.5))
    nt.links.new(_mix(nt, stripe, (0.045, 0.045, 0.048), (0.74, 0.74, 0.72)), b.inputs["Base Color"]); b.inputs["Roughness"].default_value = 0.55
    b.inputs["Emission Color"].default_value = (1.0, 0.85, 0.65, 1); nt.links.new(_m(nt, "MULTIPLY", _m(nt, "MULTIPLY", stripe, 0.22), _m(nt, "POWER", night, 0.7)), b.inputs["Emission Strength"])
    return m

def build(col):
    A = np.load(Path(__file__).resolve().parent.parent.parent/"assets3d/streets.npz"); mats = materials(); objs = []
    for key, nm in (("road", "路面"), ("prop", "路灯车树船")):
        objs.append(obj_from_arrays(f"{NAME}_{nm}", {k: A[f"{key}_{k}"] for k in ("V", "loops", "tot", "mat", "smooth", "uv", "col")}, mats, col, tint=True))
    return objs


def leaf_mat(name="街_树叶", holes=True):
    """树叶：每棵树自己的绿，再叠一层细碎的深浅和凹凸，看起来不是一整块塑料。"""
    from .common import _tint
    m, nt, b, night = _new(name); tcol, tseed = _tint(nt); geo = _N(nt, "ShaderNodeNewGeometry")
    nz = _N(nt, "ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 2.2; nz.inputs["Detail"].default_value = 6.0; nz.inputs["Roughness"].default_value = 0.7; nt.links.new(geo.outputs["Position"], nz.inputs["Vector"])
    vor = _N(nt, "ShaderNodeTexVoronoi"); vor.inputs["Scale"].default_value = 3.5; nt.links.new(geo.outputs["Position"], vor.inputs["Vector"])
    shade = _m(nt, "ADD", 0.45, _m(nt, "MULTIPLY", _m(nt, "MULTIPLY", nz.outputs[0], vor.outputs["Distance"]), 2.4))
    nt.links.new(_mix(nt, 1.0, tcol, _mix(nt, shade, (0.35, 0.42, 0.30), (1.25, 1.2, 0.95)), blend="MULTIPLY"), b.inputs["Base Color"]); b.inputs["Roughness"].default_value = 0.8
    nt.links.new(b.inputs["Base Color"].links[0].from_socket, b.inputs["Emission Color"]); nt.links.new(_m(nt, "SUBTRACT", 0.10, _m(nt, "MULTIPLY", night, 0.085)), b.inputs["Emission Strength"])   # 叶子透光：背光面不至于死黑（夜里收掉）
    v2 = _N(nt, "ShaderNodeTexVoronoi"); v2.inputs["Scale"].default_value = 2.6; nt.links.new(geo.outputs["Position"], v2.inputs["Vector"])                      # 叶团镂空：一片片叶子之间能透出后面
    if holes: nt.links.new(_m(nt, "LESS_THAN", v2.outputs["Distance"], 0.50), b.inputs["Alpha"])
    for _k, _v in (("use_transparent_shadow", False), ("use_raytrace_refraction", False), ("use_transparency_overlap", False)):
        if hasattr(m, _k): setattr(m, _k, _v)
    bp = _N(nt, "ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.9; bp.inputs["Distance"].default_value = 0.35; nt.links.new(vor.outputs["Distance"], bp.inputs["Height"]); nt.links.new(bp.outputs[0], b.inputs["Normal"])
    return m
