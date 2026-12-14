"""地标建模的公共工具（在 Blender 里跑）。

- MB：攒网格的小工具（放样、旋转体、柱、盒、棱柱），自动带 UV（单位是米，方便材质按真实尺寸画窗格）。
- 材质：facade() 幕墙/窗格，pbr() 普通材质，lattice() 球面斜格。
  每个材质里都有一个叫 SH_NIGHT 的数值节点：0 = 白天，约 0.35 = 黄昏，1 = 夜里。
  build_scene.py 摆进场景后统一改这个值，灯就跟着亮，不用为每个时段各存一份资产。
"""
import math
import numpy as np
try: import bpy
except ImportError: bpy = None        # 生成脚本在普通 Python 里也要用 MB


# ------------------------------------------------------------------ 网格
class MB:
    def __init__(self):
        self.V = []; self.nv = 0; self.loops = []; self.tot = []; self.mat = []; self.smooth = []; self.uv = []; self.col = []
        self.cur = (1.0, 1.0, 1.0, 0.0); self.uvs = (1.0, 1.0)      # 当前这栋楼的色调+随机种子、窗格缩放

    def add(self, V, faces, mat=0, smooth=False, uv=None):
        V = np.asarray(V, dtype=np.float32).reshape(-1, 3)
        if isinstance(faces, np.ndarray):
            k, m = faces.shape; idx = faces.ravel() + self.nv; tot = np.full(k, m, dtype=np.int32)
        else:
            idx = np.concatenate([np.asarray(f) for f in faces]) + self.nv; tot = np.array([len(f) for f in faces], dtype=np.int32); k = len(faces)
        self.V.append(V); self.nv += len(V); self.loops.append(idx.astype(np.int32)); self.tot.append(tot)
        self.mat.append(np.full(k, mat, dtype=np.int32)); self.smooth.append(np.full(k, smooth, dtype=bool))
        self.uv.append(np.zeros((len(idx), 2), np.float32) if uv is None else np.asarray(uv, np.float32).reshape(-1, 2) * np.asarray(self.uvs, np.float32))
        self.col.append(np.tile(np.asarray(self.cur, np.float32), (len(idx), 1)))

    def grid(self, P, mat=0, smooth=False, closed=True, flip=False, vmode="z", ucells=None, vcells=None, u0=0.0, v0=0.0):
        """P: (环数, 每环点数, 3)。相邻两环之间连四边形。环按逆时针、从下往上排，法线朝外。
        UV：u 是沿环的累计长度（米）；ucells 给了就把一整圈均分成这么多格。v 默认用高度 z。"""
        P = np.asarray(P, np.float32); nr, nu, _ = P.shape; nuq = nu if closed else nu - 1
        j = np.arange(nuq); j2 = (j + 1) % nu; i = np.arange(nr - 1)
        a = i[:, None] * nu + j[None, :]; b = i[:, None] * nu + j2[None, :]; c = (i[:, None] + 1) * nu + j2[None, :]; d = (i[:, None] + 1) * nu + j[None, :]
        Q = np.stack([a, b, c, d], -1).reshape(-1, 4)
        seg = np.linalg.norm(np.roll(P, -1, axis=1) - P, axis=2); U = np.concatenate([np.zeros((nr, 1)), np.cumsum(seg, axis=1)], axis=1)
        if ucells is not None: U = U / np.maximum(U[:, nuq:nuq + 1], 1e-6) * ucells
        U = U + u0
        if vmode == "z": Vv = P[:, :, 2].mean(axis=1)
        else:
            dv = np.linalg.norm(P[1:] - P[:-1], axis=2).mean(axis=1); Vv = np.concatenate([[0], np.cumsum(dv)])
        if vcells is not None: Vv = (Vv - Vv[0]) / max(Vv[-1] - Vv[0], 1e-6) * vcells
        Vv = Vv + v0
        ua = U[i[:, None], j[None, :]]; ub = U[i[:, None], j[None, :] + 1]; uc = U[i[:, None] + 1, j[None, :] + 1]; ud = U[i[:, None] + 1, j[None, :]]
        va = np.broadcast_to(Vv[i][:, None], ua.shape); vd = np.broadcast_to(Vv[i + 1][:, None], ua.shape)
        uv = np.stack([np.stack([ua, va], -1), np.stack([ub, va], -1), np.stack([uc, vd], -1), np.stack([ud, vd], -1)], -2).reshape(-1, 4, 2)
        if flip: Q = Q[:, ::-1]; uv = uv[:, ::-1]
        self.add(P.reshape(-1, 3), Q, mat, smooth, uv)

    def cap(self, ring, mat=0, flip=False, uvscale=1.0):
        ring = np.asarray(ring, np.float32); n = len(ring); f = list(range(n)); uv = ring[:, :2] * uvscale
        if flip: f = f[::-1]; uv = uv[::-1]
        self.add(ring, [f], mat, False, uv)

    def loft(self, rings, mat=0, smooth=False, cap0=None, cap1=None, **kw):
        self.grid(rings, mat, smooth, **kw)
        if cap0 is not None: self.cap(rings[0], cap0, flip=True)
        if cap1 is not None: self.cap(rings[-1], cap1)

    def prism(self, poly, z0, z1, mat=0, mat_top=None, mat_bot=None, **kw):
        poly = np.asarray(poly, np.float32); n = len(poly)
        R = np.stack([np.column_stack([poly, np.full(n, z)]) for z in (z0, z1)])
        self.loft(R, mat, cap0=mat_bot, cap1=mat if mat_top is None else mat_top, **kw)

    def revolve(self, prof, n=48, c=(0, 0, 0), mat=0, smooth=True, a0=0.0, **kw):
        """prof: [(半径, 高度), ...] 从下往上（外表面）。绕竖轴转一圈。"""
        prof = np.asarray(prof, np.float32); ang = a0 + np.arange(n) * 2 * np.pi / n
        P = np.stack([np.column_stack([c[0] + r * np.cos(ang), c[1] + r * np.sin(ang), np.full(n, c[2] + z)]) for r, z in prof])
        self.grid(P, mat, smooth, **kw)

    def sphere(self, c, r, n=64, m=32, mat=0, lat0=-90.0, lat1=90.0, **kw):
        lat = np.radians(np.linspace(lat0, lat1, m + 1)); prof = np.column_stack([np.maximum(r * np.cos(lat), 1e-4), r * np.sin(lat)])
        self.revolve(prof, n, c, mat, True, **kw)

    def cyl(self, p0, p1, r0, r1=None, n=24, mat=0, smooth=True, caps=True, **kw):
        p0 = np.asarray(p0, np.float32); p1 = np.asarray(p1, np.float32); r1 = r0 if r1 is None else r1
        ax = p1 - p0; L = np.linalg.norm(ax); ax = ax / L
        ref = np.array([0, 0, 1], np.float32) if abs(ax[2]) < 0.99 else np.array([1, 0, 0], np.float32)
        e1 = np.cross(ref, ax); e1 /= np.linalg.norm(e1); e2 = np.cross(ax, e1); ang = np.arange(n) * 2 * np.pi / n
        circ = np.cos(ang)[:, None] * e1 + np.sin(ang)[:, None] * e2
        P = np.stack([p0 + circ * r0, p1 + circ * r1]); kw.setdefault("vmode", "len"); self.grid(P, mat, smooth, **kw)
        if caps: self.cap(P[0], mat, flip=True); self.cap(P[1], mat)

    def box(self, c, half, rotz=0.0, mat=0):
        hx, hy, hz = half; cs, sn = math.cos(rotz), math.sin(rotz)
        poly = [(c[0] + x * cs - y * sn, c[1] + x * sn + y * cs) for x, y in ((-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy))]
        self.prism(poly, c[2] - hz, c[2] + hz, mat, mat_bot=mat)

    def stamp(self, T, pos, yaw=0.0, scale=1.0, cur=None):
        """把一个做好的小模板（MB.arrays() 的结果）复制到某个位置，用来大量摆树、车、路灯。"""
        c, s_ = math.cos(yaw), math.sin(yaw); V = T["V"] * np.asarray(scale, np.float32); W = np.empty_like(V)
        W[:, 0] = V[:, 0] * c - V[:, 1] * s_ + pos[0]; W[:, 1] = V[:, 0] * s_ + V[:, 1] * c + pos[1]; W[:, 2] = V[:, 2] + pos[2]
        self.V.append(W); self.loops.append(T["loops"] + self.nv); self.nv += len(W); self.tot.append(T["tot"]); self.mat.append(T["mat"]); self.smooth.append(T["smooth"]); self.uv.append(T["uv"])
        self.col.append(T["col"] if cur is None else np.tile(np.asarray(cur, np.float32), (len(T["loops"]), 1)))

    def tris(self):
        return int(sum((t - 2).sum() for t in self.tot))

    def arrays(self):
        return dict(V=np.concatenate(self.V), loops=np.concatenate(self.loops), tot=np.concatenate(self.tot), mat=np.concatenate(self.mat),
                    smooth=np.concatenate(self.smooth), uv=np.concatenate(self.uv), col=np.concatenate(self.col))

    def to_obj(self, name, mats, col, tint=False):
        return obj_from_arrays(name, self.arrays(), mats, col, tint)


def obj_from_arrays(name, A, mats, col, tint=False):
    V = A["V"]; loops = A["loops"]; tot = A["tot"]
    me = bpy.data.meshes.new(name); me.vertices.add(len(V)); me.vertices.foreach_set("co", V.ravel())
    me.loops.add(len(loops)); me.loops.foreach_set("vertex_index", loops)
    me.polygons.add(len(tot)); start = np.concatenate([[0], np.cumsum(tot)[:-1]]).astype(np.int32)
    me.polygons.foreach_set("loop_start", start); me.polygons.foreach_set("loop_total", tot)
    me.polygons.foreach_set("material_index", A["mat"]); me.polygons.foreach_set("use_smooth", A["smooth"])
    me.update(calc_edges=True)
    uvl = me.uv_layers.new(name="UVMap"); uvl.data.foreach_set("uv", A["uv"].ravel())
    if tint:
        ca = me.color_attributes.new(name="Tint", type="FLOAT_COLOR", domain="CORNER"); ca.data.foreach_set("color", np.ascontiguousarray(A["col"], np.float32).ravel())
    for m in mats: me.materials.append(m)
    ob = bpy.data.objects.new(name, me); col.objects.link(ob); return ob


def circle(r, n, c=(0, 0), z=0.0, a0=0.0):
    a = a0 + np.arange(n) * 2 * np.pi / n
    return np.column_stack([c[0] + r * np.cos(a), c[1] + r * np.sin(a), np.full(n, z)]).astype(np.float32)


def scale_poly(poly, k, c=(0, 0)):
    p = np.asarray(poly, np.float32); c = np.asarray(c, np.float32); return (p - c) * k + c


# ------------------------------------------------------------------ 材质
def _N(nt, kind, **props):
    n = nt.nodes.new(kind)
    for k, v in props.items(): setattr(n, k, v)
    return n


def _m(nt, op, a, b=None, c=None):
    n = _N(nt, "ShaderNodeMath", operation=op)
    for i, v in enumerate((a, b, c)):
        if v is None: continue
        if isinstance(v, (int, float)): n.inputs[i].default_value = v
        else: nt.links.new(v, n.inputs[i])
    return n.outputs[0]


def _mix(nt, fac, a, b, kind="RGBA", blend="MIX"):
    n = _N(nt, "ShaderNodeMix", data_type=kind); ia, ib = (6, 7) if kind == "RGBA" else (2, 3)
    if kind == "RGBA": n.blend_type = blend
    for sock, v in ((n.inputs[0], fac), (n.inputs[ia], a), (n.inputs[ib], b)):
        if isinstance(v, (int, float)): sock.default_value = v
        elif isinstance(v, (tuple, list)): sock.default_value = (*v[:3], 1.0)
        else: nt.links.new(v, sock)
    return n.outputs[2] if kind == "RGBA" else n.outputs[0]


def _new(name):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; b = nt.nodes.get("Principled BSDF")
    nv = _N(nt, "ShaderNodeValue"); nv.name = "SH_NIGHT"; nv.label = "夜景强度(0白天 1夜)"; nv.outputs[0].default_value = 0.0
    return m, nt, b, nv.outputs[0]


def _tint(nt):
    a = _N(nt, "ShaderNodeAttribute", attribute_name="Tint"); return a.outputs["Color"], a.outputs["Alpha"]


def pbr(name, col, rough=0.5, metal=0.0, emit=None, e_night=0.0, e_day=0.0, tint=False):
    m, nt, b, night = _new(name)
    b.inputs["Base Color"].default_value = (*col, 1)
    if tint: nt.links.new(_mix(nt, 1.0, col, _tint(nt)[0], blend="MULTIPLY"), b.inputs["Base Color"])
    if tint and emit: nt.links.new(_mix(nt, 1.0, emit, _tint(nt)[0], blend="MULTIPLY"), b.inputs["Emission Color"])
    b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        nt.links.new(_m(nt, "ADD", _m(nt, "MULTIPLY", night, e_night), e_day), b.inputs["Emission Strength"])
    return m


def facade(name, glass=(0.10, 0.16, 0.22), frame=(0.50, 0.52, 0.55), du=1.5, dv=4.0, fu=0.08, fv=0.12,
           spandrel=0.0, spandrel_col=None, lit=(1.0, 0.80, 0.52), lit2=(0.80, 0.90, 1.0), lit_frac=0.22, lit_strength=1.6,
           glow=0.0, glow_col=None, g_rough=0.10, g_metal=0.92, f_rough=0.38, f_metal=0.85, vary=0.35, bump=0.25, dusk_lit=0.30, tint=None, street_glow=0.16, weather=0.85, dark_floors=0.32, fvar=0.0, mullion=0.0, curtain=0.0, wobble=0.0):
    """按 UV（米）画一格一格的窗：竖框占每格的 fu，横框占 fv，横框上方 spandrel 这一段是不透明的层间板。
    夜里：每层楼有自己的「开灯比例」，格子随机亮；glow 是整面的泛光。"""
    m, nt, b, night = _new(name)
    uv = _N(nt, "ShaderNodeUVMap", uv_map="UVMap"); s = _N(nt, "ShaderNodeSeparateXYZ"); nt.links.new(uv.outputs["UV"], s.inputs[0])
    cu = _m(nt, "DIVIDE", s.outputs["X"], du); cv = _m(nt, "DIVIDE", s.outputs["Y"], dv); fx = _m(nt, "FRACT", cu); fy = _m(nt, "FRACT", cv)
    fu_s, fv_s = fu, fv
    if tint and fvar:                                                     # 每栋楼自己的窗宽窗高：同一种墙也不再是同一种格子
        _hs = []
        for _k in (71.3, 133.7, 201.1):
            _h = _N(nt, "ShaderNodeTexWhiteNoise", noise_dimensions="1D"); nt.links.new(_m(nt, "MULTIPLY", _tint(nt)[1], _k), _h.inputs["W"]); _hs.append(_h.outputs["Value"])
        fu_s = _m(nt, "MULTIPLY", _m(nt, "ADD", 1.0 - fvar, _m(nt, "MULTIPLY", _hs[0], 2.0 * fvar)), fu); fv_s = _m(nt, "MULTIPLY", _m(nt, "ADD", 1.0 - fvar, _m(nt, "MULTIPLY", _hs[1], 2.0 * fvar)), fv)
    in_u = _m(nt, "GREATER_THAN", fx, fu_s); in_v = _m(nt, "GREATER_THAN", fy, _m(nt, "ADD", fv_s, spandrel)); win = _m(nt, "MULTIPLY", in_u, in_v)
    if mullion:                                                           # 窗中间一根竖梃（六成的楼有），上面三分之一处一根横档
        _c = _m(nt, "MULTIPLY", _m(nt, "ADD", fu_s, 1.0), 0.5); _mu = _m(nt, "GREATER_THAN", _m(nt, "ABSOLUTE", _m(nt, "SUBTRACT", fx, _c)), mullion)
        if tint and fvar: _mu = _m(nt, "MAXIMUM", _mu, _m(nt, "GREATER_THAN", _hs[2], 0.6))
        win = _m(nt, "MULTIPLY", win, _mu)
    cell = _N(nt, "ShaderNodeCombineXYZ"); nt.links.new(_m(nt, "FLOOR", cu), cell.inputs[0]); nt.links.new(_m(nt, "FLOOR", cv), cell.inputs[1])
    if tint:
        tcol, tseed = _tint(nt); nt.links.new(_m(nt, "MULTIPLY", tseed, 977.0), cell.inputs[2])
        if tint == "glass": glass = _mix(nt, 1.0, glass, tcol, blend="MULTIPLY")
        else: frame = _mix(nt, 1.0, frame, tcol, blend="MULTIPLY")
    noise = _N(nt, "ShaderNodeTexWhiteNoise", noise_dimensions="3D"); nt.links.new(cell.outputs[0], noise.inputs["Vector"])
    nc = _N(nt, "ShaderNodeSeparateColor"); nt.links.new(noise.outputs["Color"], nc.inputs[0])
    frow = _N(nt, "ShaderNodeTexWhiteNoise", noise_dimensions="1D"); nt.links.new(_m(nt, "ADD", _m(nt, "FLOOR", cv), _m(nt, "MULTIPLY", _tint(nt)[1], 313.0)) if tint else _m(nt, "FLOOR", cv), frow.inputs["W"])
    # 颜色：玻璃每格深浅略不同（窗帘、室内），框和层间板是金属/石材
    gcol = _mix(nt, 1.0, glass, _mix(nt, nc.outputs[2], (1 - vary, 1 - vary, 1 - vary), (1 + vary * 0.4, 1 + vary * 0.4, 1 + vary * 0.4)), blend="MULTIPLY")
    if curtain:                                                           # 一部分窗拉着窗帘：米白、浅灰、淡蓝淡黄，不再是一排黑洞
        _cc = _mix(nt, nc.outputs[1], (0.62, 0.58, 0.50), (0.50, 0.56, 0.62)); gcol = _mix(nt, _m(nt, "MULTIPLY", _m(nt, "GREATER_THAN", nc.outputs[0], 1.0 - curtain), 0.85), gcol, _cc)
    fcol = frame
    if spandrel > 0:
        is_sp = _m(nt, "MULTIPLY", _m(nt, "MULTIPLY", in_u, _m(nt, "GREATER_THAN", fy, fv_s)), _m(nt, "SUBTRACT", 1.0, in_v))
        fcol = _mix(nt, is_sp, frame, spandrel_col or (0.06, 0.08, 0.10))
    # 墙面做旧：大片的深浅不匀 + 顺着墙往下淌的雨痕（只作用在墙和窗框上，玻璃不动）
    _gp = _N(nt, "ShaderNodeNewGeometry"); _n1 = _N(nt, "ShaderNodeTexNoise"); _n1.inputs["Scale"].default_value = 0.11; _n1.inputs["Detail"].default_value = 5.0; nt.links.new(_gp.outputs["Position"], _n1.inputs["Vector"])
    _mp = _N(nt, "ShaderNodeMapping"); _mp.inputs["Scale"].default_value = (1.3, 1.3, 0.035); nt.links.new(_gp.outputs["Position"], _mp.inputs["Vector"])
    _n2 = _N(nt, "ShaderNodeTexNoise"); _n2.inputs["Scale"].default_value = 1.0; _n2.inputs["Detail"].default_value = 3.0; nt.links.new(_mp.outputs[0], _n2.inputs["Vector"])
    _w = _mix(nt, _n1.outputs[0], (0.74, 0.72, 0.69), (1.10, 1.10, 1.09)); _w = _mix(nt, 1.0, _w, _mix(nt, _n2.outputs[0], (0.66, 0.64, 0.60), (1.12, 1.12, 1.12)), blend="MULTIPLY")
    fcol = _mix(nt, weather, fcol, _mix(nt, 1.0, fcol, _w, blend="MULTIPLY"))
    nt.links.new(_mix(nt, win, fcol, gcol), b.inputs["Base Color"])
    nt.links.new(_mix(nt, win, f_metal, g_metal, kind="FLOAT"), b.inputs["Metallic"])
    nt.links.new(_mix(nt, win, f_rough, g_rough, kind="FLOAT"), b.inputs["Roughness"])
    _nrm = None
    if wobble:                                                            # 每块玻璃朝向差一点点：反射一格一格错开，不再是一整面镜子
        _g0 = _N(nt, "ShaderNodeNewGeometry"); _d = _N(nt, "ShaderNodeVectorMath", operation="SUBTRACT"); nt.links.new(noise.outputs["Color"], _d.inputs[0]); _d.inputs[1].default_value = (0.5, 0.5, 0.5)
        _sc = _N(nt, "ShaderNodeVectorMath", operation="SCALE"); nt.links.new(_d.outputs[0], _sc.inputs[0]); nt.links.new(_m(nt, "MULTIPLY", win, wobble), _sc.inputs["Scale"])
        _ad = _N(nt, "ShaderNodeVectorMath", operation="ADD"); nt.links.new(_g0.outputs["Normal"], _ad.inputs[0]); nt.links.new(_sc.outputs[0], _ad.inputs[1])
        _nz = _N(nt, "ShaderNodeVectorMath", operation="NORMALIZE"); nt.links.new(_ad.outputs[0], _nz.inputs[0]); _nrm = _nz.outputs[0]
    if bump:
        bp = _N(nt, "ShaderNodeBump"); bp.inputs["Strength"].default_value = bump; bp.inputs["Distance"].default_value = 0.2
        nt.links.new(_m(nt, "SUBTRACT", 1.0, win), bp.inputs["Height"]); nt.links.new(bp.outputs[0], b.inputs["Normal"])
        if _nrm is not None: nt.links.new(_nrm, bp.inputs["Normal"])
    elif _nrm is not None: nt.links.new(_nrm, b.inputs["Normal"])
    # 夜里亮灯
    amount = _m(nt, "ADD", dusk_lit, _m(nt, "MULTIPLY", night, 1.0 - dusk_lit))
    frac = _m(nt, "MULTIPLY", _m(nt, "MULTIPLY", _m(nt, "ADD", 0.30, _m(nt, "MULTIPLY", _m(nt, "POWER", frow.outputs["Value"], 2.0), 1.5)), lit_frac), amount)
    fr2 = _N(nt, "ShaderNodeTexWhiteNoise", noise_dimensions="1D"); nt.links.new(_m(nt, "ADD", frow.inputs["W"].links[0].from_socket, 53.7), fr2.inputs["W"])
    frac = _m(nt, "MULTIPLY", frac, _mix(nt, _m(nt, "LESS_THAN", fr2.outputs["Value"], dark_floors), 1.0, 0.12, kind="FLOAT"))                       # 约三成楼层基本全黑
    frac = _m(nt, "MAXIMUM", frac, _m(nt, "MULTIPLY", _m(nt, "MULTIPLY", _m(nt, "GREATER_THAN", fr2.outputs["Value"], 0.90), 0.85), amount))   # 一成楼层整层亮（加班）
    on = _m(nt, "MULTIPLY", _m(nt, "LESS_THAN", noise.outputs["Value"], frac), win)
    bright = _m(nt, "ADD", 0.25, _m(nt, "MULTIPLY", _m(nt, "POWER", nc.outputs[1], 2.0), 1.5))
    e_win = _m(nt, "MULTIPLY", _m(nt, "MULTIPLY", on, bright), lit_strength)
    fr3 = _N(nt, "ShaderNodeTexWhiteNoise", noise_dimensions="1D"); nt.links.new(_m(nt, "ADD", frow.inputs["W"].links[0].from_socket, 211.3), fr3.inputs["W"])
    ecol = _mix(nt, _m(nt, "GREATER_THAN", fr3.outputs["Value"], 0.72), lit, lit2)        # 每层一个灯色
    if glow > 0:
        # 泛光：从下往上打的洗墙灯——石材亮、窗洞暗，每层靠下的地方更亮，每栋楼亮度不一样
        wash = _m(nt, "MULTIPLY", _m(nt, "SUBTRACT", 1.0, _m(nt, "MULTIPLY", win, 0.85)), _m(nt, "ADD", 0.35, _m(nt, "MULTIPLY", _m(nt, "SUBTRACT", 1.0, fy), 0.65)))
        if tint: wash = _m(nt, "MULTIPLY", wash, _m(nt, "ADD", 0.45, _m(nt, "MULTIPLY", _tint(nt)[1], 0.9)))
        ecol = _mix(nt, on, glow_col or lit, ecol); e_win = _m(nt, "ADD", e_win, _m(nt, "MULTIPLY", wash, glow))
    # 贴近地面的墙被路灯和店铺照亮：越靠下越亮的一层暖光（只在夜里），没亮灯的地方才用路灯的颜色
    geo = _N(nt, "ShaderNodeNewGeometry"); gz = _N(nt, "ShaderNodeSeparateXYZ"); nt.links.new(geo.outputs["Position"], gz.inputs[0])
    low = _m(nt, "POWER", _m(nt, "MAXIMUM", _m(nt, "SUBTRACT", 1.0, _m(nt, "DIVIDE", gz.outputs["Z"], 14.0)), 0.0), 2.0)
    street = _m(nt, "MULTIPLY", _m(nt, "MULTIPLY", low, street_glow), _m(nt, "SUBTRACT", 1.0, _m(nt, "MULTIPLY", win, 0.6)))
    ecol = _mix(nt, _m(nt, "GREATER_THAN", e_win, 0.02), (1.0, 0.62, 0.34), ecol)
    nt.links.new(ecol, b.inputs["Emission Color"]); nt.links.new(_m(nt, "MULTIPLY", _m(nt, "ADD", e_win, street), _m(nt, "POWER", night, 0.6)), b.inputs["Emission Strength"])
    return m


def lattice(name, glass=(0.55, 0.10, 0.22), frame=(0.72, 0.72, 0.74), w=0.07, g_rough=0.16, g_metal=0.85,
            led=(1.0, 0.18, 0.62), led2=(0.45, 0.25, 1.0), led_strength=2.2, vspan=16.0):
    """球面用：UV 的单位是「格」。斜向交叉的框 + 横向的圈，夜里格子里是成片的彩色灯点。"""
    m, nt, b, night = _new(name)
    uv = _N(nt, "ShaderNodeUVMap", uv_map="UVMap"); s = _N(nt, "ShaderNodeSeparateXYZ"); nt.links.new(uv.outputs["UV"], s.inputs[0])
    d1 = _m(nt, "FRACT", _m(nt, "ADD", s.outputs["X"], s.outputs["Y"])); d2 = _m(nt, "FRACT", _m(nt, "SUBTRACT", s.outputs["X"], s.outputs["Y"])); h = _m(nt, "FRACT", s.outputs["Y"])
    def line(f, ww): return _m(nt, "LESS_THAN", _m(nt, "ABSOLUTE", _m(nt, "SUBTRACT", f, 0.5)), ww)
    fr = _m(nt, "MAXIMUM", _m(nt, "MAXIMUM", line(d1, w), line(d2, w)), line(h, w * 0.6))
    cell = _N(nt, "ShaderNodeCombineXYZ"); nt.links.new(_m(nt, "FLOOR", _m(nt, "ADD", s.outputs["X"], s.outputs["Y"])), cell.inputs[0]); nt.links.new(_m(nt, "FLOOR", _m(nt, "SUBTRACT", s.outputs["X"], s.outputs["Y"])), cell.inputs[1])
    noise = _N(nt, "ShaderNodeTexWhiteNoise", noise_dimensions="3D"); nt.links.new(cell.outputs[0], noise.inputs["Vector"])
    gcol = _mix(nt, 1.0, glass, _mix(nt, noise.outputs["Value"], (0.75, 0.75, 0.75), (1.15, 1.15, 1.15)), blend="MULTIPLY")
    nt.links.new(_mix(nt, fr, gcol, frame), b.inputs["Base Color"])
    nt.links.new(_mix(nt, fr, g_metal, 0.9, kind="FLOAT"), b.inputs["Metallic"]); nt.links.new(_mix(nt, fr, g_rough, 0.35, kind="FLOAT"), b.inputs["Roughness"])
    bp = _N(nt, "ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.35; bp.inputs["Distance"].default_value = 0.3
    nt.links.new(fr, bp.inputs["Height"]); nt.links.new(bp.outputs[0], b.inputs["Normal"])
    grad = _m(nt, "DIVIDE", s.outputs["Y"], vspan); ecol = _mix(nt, _m(nt, "MINIMUM", _m(nt, "MAXIMUM", grad, 0.0), 1.0), led2, led)
    nt.links.new(ecol, b.inputs["Emission Color"])
    dots = _m(nt, "MULTIPLY", _m(nt, "SUBTRACT", 1.0, fr), _m(nt, "ADD", 0.55, _m(nt, "MULTIPLY", noise.outputs["Value"], 0.9)))
    nt.links.new(_m(nt, "MULTIPLY", _m(nt, "MULTIPLY", dots, led_strength), night), b.inputs["Emission Strength"])
    return m


def concrete(name, col=(0.66, 0.65, 0.63), joint=3.0, rough=0.75, emit=None, e_night=0.0):
    """混凝土筒：每隔 joint 米一道浅浅的施工缝，带一点脏。"""
    m, nt, b, night = _new(name)
    geo = _N(nt, "ShaderNodeNewGeometry"); s = _N(nt, "ShaderNodeSeparateXYZ"); nt.links.new(geo.outputs["Position"], s.inputs[0])
    ln = _m(nt, "LESS_THAN", _m(nt, "FRACT", _m(nt, "DIVIDE", s.outputs["Z"], joint)), 0.04)
    nz = _N(nt, "ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 0.08; nz.inputs["Detail"].default_value = 4.0
    dirt = _mix(nt, nz.outputs[0], (0.82, 0.82, 0.82), (1.08, 1.08, 1.08))
    base = _mix(nt, 1.0, _mix(nt, ln, col, tuple(c * 0.72 for c in col)), dirt, blend="MULTIPLY")
    nt.links.new(base, b.inputs["Base Color"]); b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1); nt.links.new(_m(nt, "MULTIPLY", night, e_night), b.inputs["Emission Strength"])
    return m
