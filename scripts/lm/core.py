"""一圈、二圈的普通楼（细化版）。网格由 scripts/gen_core.py 生成在 assets3d/core_buildings.npz，这里只负责配材质、存成物体。
每栋楼的色调和随机种子存在顶点色 Tint 里，所以十几种材质就能出上千种样子。"""
from pathlib import Path
import numpy as np
from .common import pbr, facade, lattice, concrete, obj_from_arrays

NAME = "核心区建筑"; SINK = "core_buildings.npz"

def materials():
    W = (1.0, 0.80, 0.52); C = (0.80, 0.90, 1.0)
    return [
        facade("楼_玻璃幕墙", wobble=0.05, g_metal=0.74, g_rough=0.08, glass=(0.20, 0.34, 0.46), frame=(0.55, 0.58, 0.62), du=1.5, dv=4.0, fu=0.07, fv=0.14, lit=W, lit2=C, lit_frac=0.24, lit_strength=1.4, tint="glass"),
        facade("楼_写字楼", fvar=0.30, wobble=0.03, glass=(0.08, 0.11, 0.14), frame=(0.74, 0.73, 0.71), du=3.0, dv=3.8, fu=0.26, fv=0.34, f_metal=0.1, f_rough=0.6, lit=C, lit2=W, lit_frac=0.22, lit_strength=1.5, tint="frame", bump=0.5),
        facade("楼_住宅", fvar=0.35, mullion=0.035, curtain=0.45, g_metal=0.55, g_rough=0.18, glass=(0.10, 0.13, 0.17), frame=(0.80, 0.78, 0.74), du=3.3, dv=3.0, fu=0.46, fv=0.45, f_metal=0.0, f_rough=0.8, lit=W, lit2=(1.0, 0.92, 0.80), lit_frac=0.30, lit_strength=1.5, tint="frame", bump=0.5, dusk_lit=0.45),
        facade("楼_老房子", fvar=0.40, mullion=0.04, curtain=0.40, g_metal=0.5, g_rough=0.2, glass=(0.10, 0.12, 0.15), frame=(0.78, 0.76, 0.72), du=2.6, dv=3.2, fu=0.52, fv=0.50, f_metal=0.0, f_rough=0.9, lit=W, lit_frac=0.28, lit_strength=1.3, tint="frame", bump=0.5, dusk_lit=0.45),
        facade("楼_外滩石材", glass=(0.05, 0.06, 0.07), frame=(0.74, 0.70, 0.64), du=2.4, dv=4.4, fu=0.50, fv=0.34, f_metal=0.0, f_rough=0.75, lit=W, lit_frac=0.35, lit_strength=1.2, glow=0.42, glow_col=(1.0, 0.70, 0.36), tint="frame", bump=0.7, dusk_lit=0.5),
        facade("楼_底商", tint="frame", dark_floors=0.08, glass=(0.10, 0.11, 0.12), frame=(0.30, 0.30, 0.31), du=4.2, dv=5.0, fu=0.055, fv=0.08, g_metal=0.5, g_rough=0.2, f_metal=0.3, lit=(1.0, 0.86, 0.62), lit2=(1.0, 0.95, 0.88), lit_frac=0.50, lit_strength=0.43, dusk_lit=0.75),
        roof_mat("楼_屋面"),
        pbr("楼_混凝土", (0.80, 0.80, 0.78), 0.8, tint=True),
        pbr("楼_瓦", (1.0, 1.0, 1.0), 0.75, tint=True),
        pbr("楼_金属", (0.52, 0.54, 0.56), 0.4, 0.8),
        facade("楼_百叶", glass=(0.10, 0.11, 0.12), frame=(0.50, 0.52, 0.54), du=4.0, dv=0.45, fu=0.04, fv=0.45, g_metal=0.6, g_rough=0.4, lit_frac=0.0),
        pbr("楼_轮廓灯", (0.3, 0.3, 0.3), 0.4, 0.5, emit=(1.0, 1.0, 1.0), e_night=5.0, tint=True),
        facade("楼_外滩基座", glass=(0.04, 0.05, 0.06), frame=(0.52, 0.49, 0.45), du=3.6, dv=6.5, fu=0.55, fv=0.30, f_metal=0.0, f_rough=0.9, lit=W, lit_frac=0.5, lit_strength=1.4, glow=0.36, glow_col=(1.0, 0.70, 0.36), tint="frame", bump=0.8, dusk_lit=0.6),
        facade("楼_玻璃幕墙_横条", wobble=0.05, g_metal=0.74, g_rough=0.08, glass=(0.19, 0.32, 0.42), frame=(0.72, 0.74, 0.76), du=6.0, dv=4.0, fu=0.02, fv=0.38, spandrel=0.0, lit=C, lit2=W, lit_frac=0.20, lit_strength=1.4, tint="glass", bump=0.4),
        pbr("楼_铜绿屋顶", (1.0, 1.0, 1.0), 0.55, 0.3, tint=True),
        pbr("楼_钟面", (0.92, 0.90, 0.84), 0.5, 0.0, emit=(1.0, 0.92, 0.75), e_night=1.65, e_day=0.0),
        led_wall("楼_灯光幕墙"),
        lattice("楼_玻璃球", glass=(0.20, 0.36, 0.52), frame=(0.80, 0.82, 0.85), w=0.05, led=(0.45, 0.75, 1.0), led2=(0.25, 0.45, 1.0), led_strength=0.9, vspan=14.0),
        pbr("楼_钢桁架", (0.50, 0.52, 0.54), 0.45, 0.8, emit=(1.0, 0.80, 0.50), e_night=1.2),
        sign_mat("楼_店招"), sign_mat("楼_店招备用"),
        pbr("楼_航空灯", (0.5, 0.02, 0.02), 0.4, emit=(1.0, 0.12, 0.06), e_night=12.0, e_day=0.0),
        pbr("楼_素石材", (0.74, 0.70, 0.64), 0.78, tint=True, emit=(1.0, 0.70, 0.36), e_night=0.15, e_day=0.0),
        facade("楼_幕墙_竖条", wobble=0.05, g_metal=0.74, g_rough=0.08, glass=(0.16, 0.28, 0.38), frame=(0.66, 0.68, 0.70), du=1.2, dv=4.0, fu=0.24, fv=0.04, spandrel=0.16, spandrel_col=(0.10, 0.13, 0.16), lit=W, lit2=C, lit_frac=0.24, lit_strength=1.4, tint="glass", bump=0.6),
        facade("楼_幕墙_单元", wobble=0.05, g_metal=0.74, g_rough=0.08, glass=(0.17, 0.31, 0.43), frame=(0.40, 0.42, 0.45), du=1.5, dv=4.0, fu=0.035, fv=0.04, spandrel=0.24, spandrel_col=(0.30, 0.36, 0.40), lit=W, lit2=C, lit_frac=0.26, lit_strength=1.4, tint="glass", bump=0.2),
        facade("楼_石材竖窗", fvar=0.30, wobble=0.03, glass=(0.07, 0.10, 0.13), frame=(0.76, 0.74, 0.70), du=1.9, dv=3.8, fu=0.44, fv=0.20, f_metal=0.0, f_rough=0.7, lit=C, lit2=W, lit_frac=0.22, lit_strength=1.5, tint="frame", bump=0.7),
        facade("楼_横带窗", fvar=0.25, wobble=0.03, glass=(0.08, 0.12, 0.16), frame=(0.78, 0.77, 0.74), du=7.5, dv=3.8, fu=0.03, fv=0.50, f_metal=0.0, f_rough=0.6, lit=C, lit2=W, lit_frac=0.24, lit_strength=1.5, tint="frame", bump=0.6),
        facade("楼_外滩石材_窄窗", glass=(0.05, 0.06, 0.07), frame=(0.70, 0.69, 0.67), du=1.7, dv=4.4, fu=0.46, fv=0.22, f_metal=0.0, f_rough=0.75, lit=W, lit_frac=0.35, lit_strength=1.2, glow=0.42, glow_col=(1.0, 0.70, 0.36), tint="frame", bump=0.7, dusk_lit=0.5),
        facade("楼_外滩石材_大窗", glass=(0.07, 0.09, 0.11), frame=(0.72, 0.64, 0.58), du=3.6, dv=4.4, fu=0.34, fv=0.44, f_metal=0.0, f_rough=0.75, lit=W, lit_frac=0.35, lit_strength=1.2, glow=0.42, glow_col=(1.0, 0.70, 0.36), tint="frame", bump=0.7, dusk_lit=0.5),
        facade("楼_窗玻璃", curtain=0.30, wobble=0.03, glass=(0.07, 0.10, 0.13), frame=(0.20, 0.20, 0.21), du=3.0, dv=3.6, fu=0.02, fv=0.03, g_metal=0.6, g_rough=0.12, f_metal=0.3, lit=W, lit2=C, lit_frac=0.30, lit_strength=1.6, tint="frame", bump=0.1, dusk_lit=0.40, weather=0.0),
        pbr("楼_风口内衬", (.012,.019,.029), .86, .05),
        pbr("楼_铝百叶", (.16,.19,.22), .53, .45),
        facade("楼_分格银灰", glass=(0.19, 0.28, 0.35), frame=(0.39, 0.43, 0.48), du=1.0, dv=1.0, fu=0.035, fv=0.045, spandrel=0.21, spandrel_col=(0.265, 0.292, 0.326), g_metal=0.67, g_rough=.18, f_metal=.25, f_rough=.48, lit=W, lit2=C, lit_frac=.21, lit_strength=1.25, tint="glass", curtain=0, vary=.24, wobble=.015, bump=.16),
        facade("楼_分格青绿", glass=(0.19, 0.275, 0.28), frame=(0.13, 0.22, 0.23), du=1.0, dv=1.0, fu=0.035, fv=0.045, spandrel=0.13, spandrel_col=(0.088, 0.15, 0.156), g_metal=0.71, g_rough=.18, f_metal=.25, f_rough=.48, lit=W, lit2=C, lit_frac=.21, lit_strength=1.25, tint="glass", curtain=0, vary=.24, wobble=.015, bump=.16),
        facade("楼_分格烟蓝", glass=(0.12, 0.19, 0.25), frame=(0.28, 0.29, 0.3), du=1.0, dv=1.0, fu=0.035, fv=0.045, spandrel=0.2, spandrel_col=(0.19, 0.197, 0.204), g_metal=0.61, g_rough=.18, f_metal=.25, f_rough=.48, lit=W, lit2=C, lit_frac=.21, lit_strength=1.25, tint="glass", curtain=0, vary=.24, wobble=.015, bump=.16),
        facade("楼_分格金铜", glass=(0.66, 0.39, 0.095), frame=(0.48, 0.31, 0.09), du=1.0, dv=1.0, fu=0.035, fv=0.045, spandrel=0.055, spandrel_col=(0.326, 0.211, 0.061), g_metal=0.78, g_rough=.18, f_metal=.25, f_rough=.48, lit=W, lit2=C, lit_frac=.21, lit_strength=1.25, tint="glass", curtain=0, vary=.24, wobble=.015, bump=.16),
        facade("楼_分格冷灰", glass=(0.16, 0.23, 0.28), frame=(0.1, 0.13, 0.16), du=1.0, dv=1.0, fu=0.035, fv=0.045, spandrel=0.1, spandrel_col=(0.068, 0.088, 0.109), g_metal=0.68, g_rough=.18, f_metal=.25, f_rough=.48, lit=W, lit2=C, lit_frac=.21, lit_strength=1.25, tint="glass", curtain=0, vary=.24, wobble=.015, bump=.16),
        facade("楼_分格暖铜", glass=(0.235, 0.24, 0.235), frame=(0.36, 0.26, 0.18), du=1.0, dv=1.0, fu=0.035, fv=0.045, spandrel=0.23, spandrel_col=(0.245, 0.177, 0.122), g_metal=0.6, g_rough=.18, f_metal=.25, f_rough=.48, lit=W, lit2=C, lit_frac=.21, lit_strength=1.25, tint="glass", curtain=0, vary=.24, wobble=.015, bump=.16),
        facade("楼_分格石肋", glass=(0.09, 0.14, 0.17), frame=(0.65, 0.59, 0.51), du=1.0, dv=1.0, fu=0.035, fv=0.045, spandrel=0.19, spandrel_col=(0.442, 0.401, 0.347), g_metal=0.46, g_rough=.18, f_metal=.25, f_rough=.48, lit=W, lit2=C, lit_frac=.21, lit_strength=1.25, tint="glass", curtain=0, vary=.24, wobble=.015, bump=.16),
    ]

def sign_mat(name):
    """店招灯箱：底色是每块招牌自己的颜色，上面是一排「假字」（小方块拼的，不是任何真实品牌）。黄昏起就亮。"""
    from .common import _new, _N, _m, _mix, _tint
    m, nt, b, night = _new(name); tcol, tseed = _tint(nt); geo = _N(nt, "ShaderNodeNewGeometry"); s = _N(nt, "ShaderNodeSeparateXYZ"); nt.links.new(geo.outputs["Position"], s.inputs[0])
    u = _m(nt, "ADD", _m(nt, "ADD", _m(nt, "MULTIPLY", s.outputs["X"], 0.83), _m(nt, "MULTIPLY", s.outputs["Y"], 1.21)), _m(nt, "MULTIPLY", tseed, 37.0)); z = s.outputs["Z"]
    cell = _N(nt, "ShaderNodeCombineXYZ"); nt.links.new(_m(nt, "FLOOR", _m(nt, "DIVIDE", u, 0.13)), cell.inputs[0]); nt.links.new(_m(nt, "FLOOR", _m(nt, "DIVIDE", z, 0.13)), cell.inputs[1]); nt.links.new(_m(nt, "MULTIPLY", tseed, 91.0), cell.inputs[2])
    nz = _N(nt, "ShaderNodeTexWhiteNoise", noise_dimensions="3D"); nt.links.new(cell.outputs[0], nz.inputs["Vector"])
    fu = _m(nt, "FRACT", _m(nt, "DIVIDE", u, 0.85)); gl = _m(nt, "MULTIPLY", _m(nt, "GREATER_THAN", fu, 0.18), _m(nt, "LESS_THAN", fu, 0.86))
    fz = _m(nt, "FRACT", _m(nt, "DIVIDE", z, 0.9)); gz = _m(nt, "MULTIPLY", _m(nt, "GREATER_THAN", fz, 0.2), _m(nt, "LESS_THAN", fz, 0.8))
    glyph = _m(nt, "MULTIPLY", _m(nt, "MULTIPLY", gl, gz), _m(nt, "GREATER_THAN", nz.outputs["Value"], 0.42))
    ink = _mix(nt, _m(nt, "GREATER_THAN", tseed, 0.5), (1.0, 1.0, 0.95), (0.04, 0.04, 0.05))
    col = _mix(nt, glyph, _mix(nt, _m(nt, "GREATER_THAN", tseed, 0.5), tcol, _mix(nt, 0.75, tcol, (1, 1, 1))), _mix(nt, _m(nt, "GREATER_THAN", tseed, 0.5), ink, tcol))
    nt.links.new(col, b.inputs["Base Color"]); nt.links.new(col, b.inputs["Emission Color"]); b.inputs["Roughness"].default_value = 0.4
    nt.links.new(_m(nt, "ADD", 0.05, _m(nt, "MULTIPLY", _m(nt, "POWER", night, 0.45), 2.6)), b.inputs["Emission Strength"])
    return m

def roof_mat(name):
    """屋面：每栋楼一种底色（灰、深灰、浅水泥、红褐防水层、少量绿屋顶），叠上 2 米一道的卷材接缝、积灰和水渍。从天上往下看不再是一块纯色平板。"""
    from .common import _new, _N, _m, _mix, _tint
    m, nt, b, night = _new(name); tcol, tseed = _tint(nt); geo = _N(nt, "ShaderNodeNewGeometry")
    ramp = _N(nt, "ShaderNodeValToRGB"); ramp.color_ramp.interpolation = "CONSTANT"; e = ramp.color_ramp.elements
    e[0].position = 0.0; e[0].color = (0.40, 0.41, 0.42, 1); e[1].position = 0.30; e[1].color = (0.27, 0.28, 0.30, 1)
    for pos, col in ((0.52, (0.52, 0.51, 0.48)), (0.72, (0.36, 0.25, 0.21)), (0.86, (0.33, 0.35, 0.37)), (0.95, (0.20, 0.30, 0.16))): el = ramp.color_ramp.elements.new(pos); el.color = (*col, 1)
    nt.links.new(tseed, ramp.inputs[0])
    n1 = _N(nt, "ShaderNodeTexNoise"); n1.inputs["Scale"].default_value = 0.16; n1.inputs["Detail"].default_value = 6.0; n1.inputs["Roughness"].default_value = 0.65; nt.links.new(geo.outputs["Position"], n1.inputs["Vector"])
    n2 = _N(nt, "ShaderNodeTexNoise"); n2.inputs["Scale"].default_value = 1.7; n2.inputs["Detail"].default_value = 3.0; nt.links.new(geo.outputs["Position"], n2.inputs["Vector"])
    sp = _N(nt, "ShaderNodeSeparateXYZ"); nt.links.new(geo.outputs["Position"], sp.inputs[0])
    seam = _m(nt, "MAXIMUM", _m(nt, "LESS_THAN", _m(nt, "FRACT", _m(nt, "DIVIDE", sp.outputs["X"], 2.0)), 0.03), _m(nt, "LESS_THAN", _m(nt, "FRACT", _m(nt, "DIVIDE", sp.outputs["Y"], 8.0)), 0.008))
    col = _mix(nt, 1.0, ramp.outputs[0], _mix(nt, n1.outputs[0], (0.62, 0.60, 0.58), (1.25, 1.25, 1.24)), blend="MULTIPLY")
    col = _mix(nt, 1.0, col, _mix(nt, n2.outputs[0], (0.86, 0.86, 0.86), (1.10, 1.10, 1.10)), blend="MULTIPLY"); col = _mix(nt, _m(nt, "MULTIPLY", seam, 0.45), col, (0.12, 0.12, 0.13))
    nt.links.new(col, b.inputs["Base Color"]); b.inputs["Roughness"].default_value = 0.88
    return m

def led_wall(name):
    """整面的灯光幕墙：白天是深色玻璃，夜里是竖向流动的彩色光带。"""
    from .common import _new, _N, _m, _mix
    m, nt, b, night = _new(name); uv = _N(nt, "ShaderNodeUVMap", uv_map="UVMap"); s = _N(nt, "ShaderNodeSeparateXYZ"); nt.links.new(uv.outputs["UV"], s.inputs[0])
    b.inputs["Base Color"].default_value = (0.20, 0.27, 0.36, 1); b.inputs["Metallic"].default_value = 0.85; b.inputs["Roughness"].default_value = 0.22
    wave = _N(nt, "ShaderNodeTexWave"); wave.inputs["Scale"].default_value = 0.035; wave.inputs["Distortion"].default_value = 6.0; wave.inputs["Detail"].default_value = 2.0
    nt.links.new(uv.outputs["UV"], wave.inputs["Vector"]); ramp = _N(nt, "ShaderNodeValToRGB"); e = ramp.color_ramp.elements
    e[0].position = 0.0; e[0].color = (0.9, 0.15, 0.5, 1); e[1].position = 1.0; e[1].color = (0.15, 0.5, 1.0, 1); mid = ramp.color_ramp.elements.new(0.5); mid.color = (1.0, 0.75, 0.25, 1)
    nt.links.new(wave.outputs["Color"], ramp.inputs[0]); tc = _N(nt, "ShaderNodeAttribute", attribute_name="Tint")
    nt.links.new(_mix(nt, 0.72, ramp.outputs[0], tc.outputs["Color"]), b.inputs["Emission Color"])
    px = _m(nt, "MULTIPLY", _m(nt, "GREATER_THAN", _m(nt, "FRACT", _m(nt, "DIVIDE", s.outputs["X"], 0.9)), 0.25), _m(nt, "GREATER_THAN", _m(nt, "FRACT", _m(nt, "DIVIDE", s.outputs["Y"], 0.9)), 0.25))
    nt.links.new(_m(nt, "MULTIPLY", _m(nt, "MULTIPLY", px, 0.8), _m(nt, "POWER", night, 2.6)), b.inputs["Emission Strength"])
    gx = _m(nt, "MULTIPLY", _m(nt, "GREATER_THAN", _m(nt, "FRACT", _m(nt, "DIVIDE", s.outputs["X"], 1.8)), 0.06), _m(nt, "GREATER_THAN", _m(nt, "FRACT", _m(nt, "DIVIDE", s.outputs["Y"], 4.0)), 0.10))   # 白天看得见的幕墙分格
    nt.links.new(_mix(nt, gx, (0.42, 0.45, 0.48), (0.16, 0.23, 0.31)), b.inputs["Base Color"]); nt.links.new(_mix(nt, gx, 0.6, 0.45, kind="FLOAT"), b.inputs["Roughness"]); b.inputs["Metallic"].default_value = 0.0; b.inputs["Specular IOR Level"].default_value = 0.25   # 不做成镜子：黄昏时整面反白
    return m


def build(col):
    A = np.load(Path(__file__).resolve().parent.parent.parent/"assets3d"/SINK); mats = materials(); objs = []
    for key, nm in (("r2", "一圈"), ("r1", "二圈")):
        objs.append(obj_from_arrays(f"{NAME}_{nm}", {k: A[f"{key}_{k}"] for k in ("V", "loops", "tot", "mat", "smooth", "uv", "col")}, mats, col, tint=True))
    return objs
