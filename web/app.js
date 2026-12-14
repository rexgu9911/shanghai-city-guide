// 上海 3D 城市查看器。坐标：X 向东，Y 向上，Z 向南，单位米，原点在配置里的锚点。
import * as THREE from 'three';

const $ = (id) => document.getElementById(id);
const setLoad = (text, p) => { $('loadtext').textContent = text; $('loadfill').style.width = `${Math.round(p * 100)}%`; };

// ---------------------------------------------------------------- 基础
const CAP = false;
const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance', preserveDrawingBuffer: CAP });
const MAX_RATIO = Math.min(window.devicePixelRatio || 1, 2);
let ratio = MAX_RATIO;
renderer.setPixelRatio(ratio);
renderer.setSize(window.innerWidth, window.innerHeight);
document.body.appendChild(renderer.domElement);
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(55, window.innerWidth / window.innerHeight, 2, 120000);
window.addEventListener('resize', () => { camera.aspect = window.innerWidth / window.innerHeight; camera.updateProjectionMatrix(); renderer.setSize(window.innerWidth, window.innerHeight); });

// 所有材质共用的一组参数
const SUN = new THREE.Vector3(-0.853, 0.407, 0.327).normalize();
const U = {
  uNight: { value: 0 }, uSun: { value: SUN }, uSunCol: { value: new THREE.Color(1.25, 0.98, 0.72) }, uAmb: { value: new THREE.Color(0.42, 0.46, 0.56) },
  uFogDay: { value: new THREE.Color(0.80, 0.72, 0.68) }, uFogNight: { value: new THREE.Color(0.012, 0.013, 0.022) }, uFogK: { value: 42000 },
};
const FOG = /* glsl */`
  uniform float uNight; uniform vec3 uFogDay, uFogNight; uniform float uFogK;
  vec3 applyFog(vec3 c, vec3 wp) { float f = 1.0 - exp(-distance(wp, cameraPosition) / uFogK); return mix(c, mix(uFogDay, uFogNight, uNight), f); }
`;
const VERT_W = /* glsl */`varying vec3 vW; void main() { vec4 wp = modelMatrix * vec4(position, 1.0); vW = wp.xyz; gl_Position = projectionMatrix * viewMatrix * wp; }`;

// ---------------------------------------------------------------- 天空
const sky = new THREE.Mesh(new THREE.SphereGeometry(100000, 32, 16), new THREE.ShaderMaterial({
  side: THREE.BackSide, depthWrite: false, depthTest: false, uniforms: U,
  vertexShader: /* glsl */`varying vec3 vD; void main() { vD = position; gl_Position = projectionMatrix * viewMatrix * vec4(position + cameraPosition, 1.0); }`,
  fragmentShader: /* glsl */`
    uniform float uNight; varying vec3 vD;
    void main() {
      float h = clamp(normalize(vD).y, 0.0, 1.0);
      vec3 day = mix(vec3(1.0, 0.70, 0.46), vec3(0.62, 0.66, 0.80), smoothstep(0.0, 0.14, h)); day = mix(day, vec3(0.14, 0.30, 0.68), smoothstep(0.14, 0.5, h));
      vec3 night = mix(vec3(0.050, 0.045, 0.075), vec3(0.003, 0.005, 0.016), smoothstep(0.0, 0.35, h));
      gl_FragColor = vec4(mix(day, night, uNight), 1.0);
      #include <colorspace_fragment>
    }`,
}));
sky.renderOrder = -100; sky.frustumCulled = false; scene.add(sky);

// ---------------------------------------------------------------- 加载
async function getJSON(u) { const r=await fetch(u); if (!r.ok) throw Error(u+" "+r.status); return r.json(); }
async function getBin(u, onp) {
  const r = await fetch(u); const total = +r.headers.get('Content-Length') || 0;
  if (!r.body || !total || !onp) return r.arrayBuffer();
  const reader = r.body.getReader(); const chunks = []; let got = 0;
  for (;;) { const { done, value } = await reader.read(); if (done) break; chunks.push(value); got += value.length; onp(got / total); }
  const out = new Uint8Array(got); let o = 0; for (const c of chunks) { out.set(c, o); o += c.length; } return out.buffer;
}
const texLoader = new THREE.TextureLoader();
function loadTex(u) { return new Promise((res) => texLoader.load(u, (t) => { t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = renderer.capabilities.getMaxAnisotropy(); t.wrapS = t.wrapT = THREE.ClampToEdgeWrapping; res(t); })); }

setLoad('读取清单…', 0.02);
const M = await getJSON('./data/manifest.json');
const [texH, texC, texN] = await Promise.all([loadTex('./data/sat_horizon.jpg'), loadTex('./data/sat_city.jpg'), loadTex('./data/sat_center.jpg')]);
setLoad('程序底图已加载，正在下载楼栋…', 0.15);

// ---------------------------------------------------------------- 地面（三层程序底图，由远到近叠）
const groundFrag = /* glsl */`
  uniform sampler2D uTex; uniform vec3 uSun, uSunCol, uAmb; varying vec2 vUv; varying vec3 vW; ${FOG}
  void main() {
    vec3 t = texture2D(uTex, vUv).rgb; float g = dot(t, vec3(0.3, 0.6, 0.1)); t = mix(vec3(g), t, 1.25);
    vec3 day = t * (uAmb + uSunCol * max(uSun.y, 0.0)); vec3 night = t * vec3(0.030, 0.034, 0.048);
    gl_FragColor = vec4(applyFog(mix(day, night, uNight), vW), 1.0);
    #include <colorspace_fragment>
  }`;
function groundMat(tex) {
  return new THREE.ShaderMaterial({ uniforms: { ...U, uTex: { value: tex } }, depthWrite: false, depthTest: false,
    vertexShader: /* glsl */`varying vec2 vUv; varying vec3 vW; void main() { vUv = uv; vec4 wp = modelMatrix * vec4(position, 1.0); vW = wp.xyz; gl_Position = projectionMatrix * viewMatrix * wp; }`, fragmentShader: groundFrag });
}
function groundPlane(g, tex, order) {
  const seg = 24, pos = [], uv = [], idx = [];
  for (let j = 0; j <= seg; j++) for (let i = 0; i <= seg; i++) {
    const x = g.x0 + (g.x1 - g.x0) * i / seg, y = g.y0 + (g.y1 - g.y0) * j / seg;
    pos.push(x, g.z, -y); uv.push(g.ku[0] * x + g.ku[1] * y + g.ku[2], g.kv[0] * x + g.kv[1] * y + g.kv[2]);
  }
  for (let j = 0; j < seg; j++) for (let i = 0; i < seg; i++) { const a = j * (seg + 1) + i, b = a + 1, c = a + seg + 1, d2 = c + 1; idx.push(a, b, d2, a, d2, c); }
  const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); geo.setIndex(idx);
  const m = new THREE.Mesh(geo, groundMat(tex)); m.renderOrder = order; m.frustumCulled = false; scene.add(m); return m;
}
{
  const g = M.ground.horizon, buf = await getBin('./data/horizon.bin');
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(buf, 0, g.nv * 3), 3));
  geo.setAttribute('uv', new THREE.BufferAttribute(new Float32Array(buf, g.nv * 12, g.nv * 2), 2));
  geo.setIndex(new THREE.BufferAttribute(new Uint32Array(buf, g.nv * 20, g.ni), 1));
  const m = new THREE.Mesh(geo, groundMat(texH)); m.renderOrder = -50; m.frustumCulled = false; scene.add(m);
}
groundPlane(M.ground.city, texC, -49); groundPlane(M.ground.center, texN, -48);

// ---------------------------------------------------------------- 水和路
async function flatMesh(name, info, mat, order) {
  const buf = await getBin(`./data/${name}.bin`); const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(buf, 0, info.nv * 3), 3));
  geo.setIndex(new THREE.BufferAttribute(new Uint32Array(buf, info.nv * 12, info.ni), 1));
  const m = new THREE.Mesh(geo, mat); m.renderOrder = order; m.frustumCulled = false; scene.add(m); return m;
}
const waterMat = new THREE.ShaderMaterial({ uniforms: U, depthWrite: false, depthTest: false, side: THREE.DoubleSide, vertexShader: VERT_W, fragmentShader: /* glsl */`
  uniform vec3 uSun, uSunCol, uAmb; varying vec3 vW; ${FOG}
  void main() {
    vec3 v = normalize(cameraPosition - vW); float fres = pow(1.0 - max(v.y, 0.0), 4.0);
    vec3 r = reflect(-v, vec3(0.0, 1.0, 0.0)); float glint = pow(max(dot(r, uSun), 0.0), 220.0);
    vec3 day = mix(vec3(0.23, 0.21, 0.16) * (uAmb + uSunCol * 0.6), vec3(0.95, 0.74, 0.56), fres * 0.7) + uSunCol * glint * 1.5;
    vec3 night = mix(vec3(0.004, 0.006, 0.012), vec3(0.06, 0.05, 0.07), fres);
    gl_FragColor = vec4(applyFog(mix(day, night, uNight), vW), 1.0);
    #include <colorspace_fragment>
  }` });
await flatMesh('water', M.water, waterMat, -47);
const roadMat = new THREE.ShaderMaterial({ uniforms: U, depthWrite: false, depthTest: false, side: THREE.DoubleSide, vertexShader: VERT_W, fragmentShader: /* glsl */`
  varying vec3 vW; ${FOG}
  void main() { gl_FragColor = vec4(applyFog(vec3(1.0, 0.52, 0.20) * 0.22, vW), 1.0);
    #include <colorspace_fragment>
  }` });
const roads = await flatMesh('roads', M.roads, roadMat, -46); roads.visible = false;   // 只在夜里当路灯用

// ---------------------------------------------------------------- 楼
const cityKu = new THREE.Vector3(...M.ground.city.ku), cityKv = new THREE.Vector3(...M.ground.city.kv);
const buildingMat = new THREE.ShaderMaterial({
  side: THREE.DoubleSide, uniforms: { ...U, uSat: { value: texC }, uKu: { value: cityKu }, uKv: { value: cityKv }, uDbg: { value: 0 }, uLod: { value: 0 } },
  vertexShader: /* glsl */`attribute vec2 rnd; varying vec3 vW; varying vec2 vRnd;
    void main() { vec4 wp = modelMatrix * vec4(position, 1.0); vW = wp.xyz; vRnd = rnd; gl_Position = projectionMatrix * viewMatrix * wp; }`,
  fragmentShader: /* glsl */`
    uniform sampler2D uSat; uniform vec3 uKu, uKv, uSun, uSunCol, uAmb; uniform float uDbg, uLod; varying vec3 vW; varying vec2 vRnd; ${FOG}
    float hash(vec3 p) { p = fract(p * 0.3183099 + vec3(0.1, 0.2, 0.3)); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
    void main() {
      vec3 n = normalize(cross(dFdx(vW), dFdy(vW))); if (dot(n, cameraPosition - vW) < 0.0) n = -n;
      float wall = step(abs(n.y), 0.5);
      vec2 tg = normalize(vec2(n.z, -n.x) + 1e-5);
      float cx = dot(vW.xz, tg) / 3.4, cy = vW.y / 3.3; vec2 f = fract(vec2(cx, cy));
      float win = step(0.16, f.x) * step(f.x, 0.84) * step(0.28, f.y) * step(f.y, 0.86) * wall;
      float near = clamp(1.6 - max(fwidth(cx), fwidth(cy)) * 2.4, 0.0, 1.0);        // 近处画出每扇窗，远处只取平均
      float bund = step(0.99, vRnd.y); float ry = mix(vRnd.y, 0.3, bund);
      vec3 wallCol = mix(mix(vec3(0.46, 0.44, 0.41), vec3(0.30, 0.34, 0.39), ry), vec3(0.56, 0.46, 0.33), bund);
      vec3 p3 = vec3(vW.x, -vW.z, 1.0); vec3 roof = texture2D(uSat, vec2(dot(uKu, p3), dot(uKv, p3))).rgb;
      float cover = 0.39;
      vec3 base = mix(mix(roof, wallCol, wall), vec3(0.17, 0.21, 0.26), mix(cover * wall, win, near));
      vec3 day = base * (uAmb + uSunCol * max(dot(n, uSun), 0.0));
      float frac = vRnd.x * 0.30 + 0.05; vec3 cell = vec3(floor(cx), floor(cy), floor(vRnd.x * 977.0));
      float lit = step(hash(cell), frac) * win * (0.8 + 3.0 * hash(cell + 7.3));
      float e = mix(frac * cover * wall * 2.3, lit, near) + bund * wall * 0.35;
      vec3 tint = mix(mix(vec3(1.0, 0.62, 0.30), vec3(0.65, 0.82, 1.0), step(0.72, ry)), vec3(1.0, 0.55, 0.18), bund);
      vec3 night = base * vec3(0.02, 0.022, 0.03) + tint * e;
      vec3 outc = applyFog(mix(day, night, uNight), vW);
      // 调试颜色：近处完整模型是绿，中间是黄，远处只画大楼的是红
      vec3 lodCol = uLod < 0.5 ? vec3(0.20, 0.85, 0.45) : (uLod < 1.5 ? vec3(1.0, 0.80, 0.20) : vec3(1.0, 0.32, 0.25));
      outc = mix(outc, lodCol * (0.35 + 0.65 * max(dot(n, uSun), 0.0) + 0.25), uDbg * 0.78);
      gl_FragColor = vec4(outc, 1.0);
      #include <colorspace_fragment>
    }`,
});
const bbuf = await getBin('./data/buildings.bin', (p) => setLoad(`正在下载楼栋… ${Math.round(p * 100)}%`, 0.15 + p * 0.6));
const tiles = [];
for (const t of M.tiles) {
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(new Uint16Array(bbuf, t.pos, t.nv * 3), 3, true));
  geo.setAttribute('rnd', new THREE.BufferAttribute(new Uint8Array(bbuf, t.rnd, t.nv * 2), 2, true));
  geo.setIndex(new THREE.BufferAttribute(t.idx16 ? new Uint16Array(bbuf, t.idx, t.ni) : new Uint32Array(bbuf, t.idx, t.ni), 1));
  const c = new THREE.Vector3(t.lo[0] + t.span[0] / 2, t.lo[1] + t.span[1] / 2, t.lo[2] + t.span[2] / 2);
  geo.boundingSphere = new THREE.Sphere(new THREE.Vector3(0.5, 0.5, 0.5), 0.9); geo.boundingBox = new THREE.Box3(new THREE.Vector3(0, 0, 0), new THREE.Vector3(1, 1, 1));
  const m = new THREE.Mesh(geo, buildingMat); m.position.set(...t.lo); m.scale.set(...t.span); m.updateMatrixWorld();
  const o = { mesh: m, geo, t, c, lod: 0 }; m.onBeforeRender = () => { buildingMat.uniforms.uLod.value = o.lod; buildingMat.uniformsNeedUpdate = true; };
  scene.add(m); tiles.push(o);
}

// ---------------------------------------------------------------- 树（一块一批，近处才画）
setLoad('种树…', 0.8);
const treeMat = new THREE.ShaderMaterial({ uniforms: U,
  vertexShader: /* glsl */`attribute vec3 offs; attribute vec3 tcol; varying vec3 vW; varying vec3 vN; varying vec3 vC;
    void main() { vec3 p = position * offs.z; p.y = p.y * 0.95 + offs.z * 1.25; p.xz += offs.xy; vW = p; vN = normalize(position); vC = tcol; gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.0); }`,
  fragmentShader: /* glsl */`uniform vec3 uSun, uSunCol, uAmb; varying vec3 vW; varying vec3 vN; varying vec3 vC; ${FOG}
    void main() { vec3 base = vC * vec3(0.55, 0.75, 0.5); vec3 day = base * (uAmb + uSunCol * (0.25 + 0.75 * max(dot(vN, uSun), 0.0)));
      gl_FragColor = vec4(applyFog(mix(day, base * 0.03, uNight), vW), 1.0);
      #include <colorspace_fragment>
    }` });
const treeTiles = [];
{
  const tb = await getBin('./data/trees.bin'); const n = M.trees.n; const offs = new Float32Array(tb, 0, n * 3), cols = new Uint8Array(tb, n * 12, n * 3);
  const blob = new THREE.IcosahedronGeometry(1, 0);
  for (const tt of M.trees.tiles) {
    const g = new THREE.InstancedBufferGeometry(); g.index = blob.index; g.setAttribute('position', blob.getAttribute('position'));
    g.setAttribute('offs', new THREE.InstancedBufferAttribute(offs.subarray(tt.start * 3, (tt.start + tt.count) * 3), 3));
    g.setAttribute('tcol', new THREE.InstancedBufferAttribute(cols.subarray(tt.start * 3, (tt.start + tt.count) * 3), 3, true));
    g.instanceCount = tt.count; g.boundingSphere = new THREE.Sphere(new THREE.Vector3(tt.cx, 10, tt.cz), 900);
    const m = new THREE.Mesh(g, treeMat); scene.add(m); treeTiles.push({ mesh: m, tt });
  }
}

// ---------------------------------------------------------------- 地标（Blender 里用代码建的，原样导出）
const solidFrag = /* glsl */`
  uniform vec3 uColor, uEmit, uSun, uSunCol, uAmb; uniform float uEmitK, uCurtain; varying vec3 vW; varying vec3 vN; ${FOG}
  float hash(vec3 p) { p = fract(p * 0.3183099 + vec3(0.1, 0.2, 0.3)); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
  void main() {
    vec3 n = normalize(vN); if (dot(n, cameraPosition - vW) < 0.0) n = -n;
    vec3 v = normalize(cameraPosition - vW); float fres = pow(1.0 - max(dot(n, v), 0.0), 3.0);
    float cz = vW.y / 4.2, al = (vW.x - vW.z * 0.62) / 3.0;
    float pane = step(0.14, fract(cz)) * step(0.10, fract(al)); float near = clamp(1.6 - max(fwidth(cz), fwidth(al)) * 2.4, 0.0, 1.0);
    vec3 base = mix(uColor, uColor * mix(0.9, mix(0.45, 1.0, pane), near), uCurtain);
    vec3 day = base * (uAmb + uSunCol * max(dot(n, uSun), 0.0)) + mix(vec3(0.0), vec3(0.9, 0.75, 0.6) * fres * 0.5, uCurtain);
    vec3 cell = vec3(floor(al), floor(cz), 3.0); float on = step(hash(cell), 0.6) * pane * (0.5 + 2.2 * hash(cell + 7.3));
    float e = mix(uEmitK, mix(0.6, on, near) + 0.03, uCurtain);
    vec3 night = base * 0.03 + uEmit * e;
    gl_FragColor = vec4(applyFog(mix(day, night, uNight), vW), 1.0);
    #include <colorspace_fragment>
  }`;
const LM_MATS = {
  concrete: { c: [0.62, 0.60, 0.58], e: [1.0, 0.75, 0.55], k: 0.35, curtain: 0 }, ball: { c: [0.62, 0.13, 0.27], e: [1.0, 0.2, 0.5], k: 2.2, curtain: 0 },
  crown: { c: [0.8, 0.8, 0.8], e: [0.9, 0.95, 1.0], k: 3.0, curtain: 0 }, glassA: { c: [0.20, 0.30, 0.42], e: [0.55, 0.78, 1.0], k: 0, curtain: 1 },
  glassB: { c: [0.42, 0.42, 0.40], e: [1.0, 0.80, 0.50], k: 0, curtain: 1 }, glassC: { c: [0.16, 0.26, 0.34], e: [0.70, 0.90, 1.0], k: 0, curtain: 1 },
};
try {
  const L = await getJSON('./data/landmarks.json'); const lb = await getBin('./data/landmarks.bin');
  for (const o of L.objects) {
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(lb, o.pos, o.nv * 3), 3)); geo.setIndex(new THREE.BufferAttribute(new Uint32Array(lb, o.idx, o.ni), 1));
    geo.computeVertexNormals(); const s = LM_MATS[o.mat] || LM_MATS.concrete;
    const mat = new THREE.ShaderMaterial({ side: THREE.DoubleSide, uniforms: { ...U, uColor: { value: new THREE.Color(...s.c) }, uEmit: { value: new THREE.Color(...s.e) }, uEmitK: { value: s.k }, uCurtain: { value: s.curtain } },
      vertexShader: /* glsl */`varying vec3 vW; varying vec3 vN; void main() { vW = position; vN = normal; gl_Position = projectionMatrix * viewMatrix * vec4(position, 1.0); }`, fragmentShader: solidFrag });
    scene.add(new THREE.Mesh(geo, mat));
  }
} catch (err) { console.warn('地标没有加载：', err); }

// ---------------------------------------------------------------- 碰撞遮罩（步行时不能穿楼）
setLoad('准备步行碰撞…', 0.92);
let collide = null;
{
  const img = new Image(); img.src = './data/collide.png'; await img.decode();
  const cv = document.createElement('canvas'); cv.width = img.width; cv.height = img.height; const cx = cv.getContext('2d', { willReadFrequently: true }); cx.drawImage(img, 0, 0);
  const d = cx.getImageData(0, 0, img.width, img.height).data; collide = new Uint8Array(img.width * img.height); for (let i = 0; i < collide.length; i++) collide[i] = d[i * 4] > 127 ? 1 : 0;
}
const [minx, , , maxy] = M.bounds;
function blocked(x, z) { const i = Math.floor((x - minx) / M.collide.res), j = Math.floor((maxy + z) / M.collide.res); if (i < 0 || j < 0 || i >= M.collide.w || j >= M.collide.h) return false; return collide[j * M.collide.w + i] === 1; }

// ---------------------------------------------------------------- 操作
const LM = M.landmarks; const pearl = new THREE.Vector3(LM.pearl.x, 0, -LM.pearl.y);
const VIEWS = {   // 位置和看向，直接沿用 Blender 里的机位（这里已换成网页坐标）
  1: [[-3300, 1500, 2700], [-150, 130, 80]], 2: [[-1750, 150, 520], [-100, 210, 60]], 3: [[pearl.x - 520, 260, pearl.z + 420], [pearl.x, 250, pearl.z]],
  4: [[-1932, 1.7, 244], [-900, 80, 60]], 5: [[900, 520, 1500], [150, 250, 300]],
};
let yaw = 0, pitch = 0, walk = false, orbit = false, speed = 180, night = false, orbitT = 0;
function lookAt(pos, tgt) { camera.position.set(...pos); const d = new THREE.Vector3(...tgt).sub(camera.position).normalize(); yaw = Math.atan2(-d.x, -d.z); pitch = Math.asin(d.y); }
function freeSpot(x, z) {   // 落脚点如果在楼里，就近找一块空地
  if (!blocked(x, z)) return [x, z];
  for (let r = 4; r < 400; r += 4) for (let a = 0; a < 16; a++) { const px = x + Math.cos(a * Math.PI / 8) * r, pz = z + Math.sin(a * Math.PI / 8) * r; if (!blocked(px, pz)) return [px, pz]; }
  return [x, z];
}
function goView(k) { const v = VIEWS[k]; if (!v) return; setOrbit(false); const w = k === '4' || k === 4; setWalk(w); let pos = v[0]; if (w) { const [fx, fz] = freeSpot(pos[0], pos[2]); pos = [fx, 1.7, fz]; } lookAt(pos, v[1]); }
function setNight(v) { night = v; $('b-night').classList.toggle('on', v); $('b-night').textContent = v ? '回到白天' : '夜景'; roads.visible = v; }
function setWalk(v) { walk = v; $('b-walk').classList.toggle('on', v); $('b-walk').textContent = v ? '飞起来' : '下去走走'; $('h-mode').textContent = v ? '步行' : '飞行'; $('cross').classList.toggle('hidden', !v);
  if (v) { camera.position.y = 1.7; pitch = Math.max(pitch, -0.2); } else if (document.pointerLockElement) document.exitPointerLock(); }
function setOrbit(v) { orbit = v; $('b-orbit').classList.toggle('on', v); if (v) { setWalk(false); orbitT = Math.atan2(camera.position.x - 150, camera.position.z - 300); } }
$('b-night').onclick = () => setNight(!night); $('b-walk').onclick = () => { setOrbit(false); if (!walk) { const p = camera.position; const [fx, fz] = freeSpot(p.x, p.z); lookAt([fx, 1.7, fz], [fx - Math.sin(yaw) * 10, 1.7, fz - Math.cos(yaw) * 10]); } else camera.position.y = 120; setWalk(!walk); };
$('b-orbit').onclick = () => setOrbit(!orbit);
let forced = 0;                       // 0 自动；否则是手动指定的分辨率比例
const FORCE = [0, 0.5, 0.25];
function setForced(i) { forced = i; ratio = FORCE[i] ? MAX_RATIO * FORCE[i] : MAX_RATIO; renderer.setPixelRatio(ratio); $('h-res').textContent = Math.round(ratio / MAX_RATIO * 100) + '%' + (FORCE[i] ? '（手动）' : ''); }
function setDebug(v) { buildingMat.uniforms.uDbg.value = v ? 1 : 0; }
// 三段拉近：全城 → 陆家嘴上空 → 楼群之间 → 落到街上
let cine = null;
function startCine() {
  setOrbit(false); setWalk(false); const [sx, sz] = freeSpot(-330, 120);
  cine = { t: 0, keys: [[[150, 11000, 700], [150, 0, 300]], [[-250, 2600, 1100], [150, 80, 300]], [[-620, 520, 520], [120, 170, 320]], [[sx, 1.7, sz], [160, 150, 380]]] };
}
function stepCine(dt) {
  const HOLD = 0.55, MOVE = 0.85, SEG = HOLD + MOVE; cine.t += dt; const n = cine.keys.length - 1; const i = Math.min(n - 1, Math.floor(cine.t / SEG)); const u = Math.max(0, Math.min(1, (cine.t - i * SEG - HOLD) / MOVE));
  const e = u < 0.5 ? 16 * u * u * u * u * u : 1 - Math.pow(-2 * u + 2, 5) / 2; const a = cine.keys[i], b = cine.keys[i + 1]; const L = (p, q) => p.map((v, k) => v + (q[k] - v) * e);
  lookAt(L(a[0], b[0]), L(a[1], b[1]));
  if (cine.t >= n * SEG) { cine = null; setWalk(true); }
}
const keys = new Set();
window.addEventListener('keydown', (e) => {
  if (e.repeat) return; const k = e.key.toLowerCase(); keys.add(k);
  if (k === 'n') setNight(!night); else if (k === 'f') $('b-walk').onclick(); else if (k === 'o') setOrbit(!orbit);
  else if (k === 'l') setDebug(!buildingMat.uniforms.uDbg.value); else if (k === 'r') setForced((forced + 1) % FORCE.length); else if (k === 'g') startCine();
  else if (k === 'h') document.querySelectorAll('.ui').forEach((el) => el.classList.toggle('hidden')); else if (VIEWS[k]) goView(k);
});
window.addEventListener('keyup', (e) => keys.delete(e.key.toLowerCase())); window.addEventListener('blur', () => keys.clear());
let dragging = false;
renderer.domElement.addEventListener('pointerdown', () => { dragging = true; if (walk) { try { const r = renderer.domElement.requestPointerLock?.(); if (r && r.catch) r.catch(() => {}); } catch (e) { /* 有些内嵌窗口不允许锁鼠标，拖动照样能转头 */ } } });
window.addEventListener('pointerup', () => { dragging = false; });
window.addEventListener('pointermove', (e) => { if (!dragging && !document.pointerLockElement) return; setOrbit(false); yaw -= e.movementX * 0.0026; pitch = Math.max(-1.5, Math.min(1.5, pitch - e.movementY * 0.0026)); });
window.addEventListener('wheel', (e) => { speed = Math.max(10, Math.min(3000, speed * (e.deltaY < 0 ? 1.15 : 0.87))); }, { passive: true });

// ---------------------------------------------------------------- 每一帧
const fwd = new THREE.Vector3(), right = new THREE.Vector3(), mv = new THREE.Vector3();
let last = performance.now(), acc = 0, frames = 0, fps = 60, nightK = 0, lodTick = 0;
function updateLOD() {
  const p = camera.position;
  for (const o of tiles) { const d = Math.hypot(o.c.x - p.x, o.c.z - p.z, p.y * 0.5); o.lod = d < 2600 ? 0 : d < 6000 ? 1 : 2; o.geo.setDrawRange(0, o.lod === 0 ? o.t.ni : o.lod === 1 ? o.t.mid : o.t.far); }
  for (const o of treeTiles) o.mesh.visible = Math.hypot(o.tt.cx - p.x, o.tt.cz - p.z, p.y) < 3200;
}
function frame(now) {
  const dt = Math.min(0.1, (now - last) / 1000); last = now;
  if (cine) stepCine(dt);
  else if (orbit) { orbitT += dt * 0.12; const r = 2300, c = [150, 250, 300]; lookAt([c[0] + Math.sin(orbitT) * r, 620 + Math.sin(orbitT * 0.7) * 160, c[2] + Math.cos(orbitT) * r], c); }
  else {
    fwd.set(-Math.sin(yaw) * Math.cos(pitch), walk ? 0 : Math.sin(pitch), -Math.cos(yaw) * Math.cos(pitch)); if (walk) fwd.normalize(); right.set(Math.cos(yaw), 0, -Math.sin(yaw)); mv.set(0, 0, 0);
    if (keys.has('w') || keys.has('arrowup')) mv.add(fwd); if (keys.has('s') || keys.has('arrowdown')) mv.sub(fwd); if (keys.has('d') || keys.has('arrowright')) mv.add(right); if (keys.has('a') || keys.has('arrowleft')) mv.sub(right);
    if (!walk) { if (keys.has('e') || keys.has(' ')) mv.y += 1; if (keys.has('q')) mv.y -= 1; }
    if (mv.lengthSq() > 0) {
      const sp = walk ? (keys.has('shift') ? 22 : 6) : speed * (keys.has('shift') ? 4 : 1) * Math.max(0.25, Math.min(1, camera.position.y / 300));
      mv.normalize().multiplyScalar(sp * dt); const p = camera.position;
      if (walk) { const here = blocked(p.x, p.z); if (here || !blocked(p.x + mv.x, p.z)) p.x += mv.x; if (here || !blocked(p.x, p.z + mv.z)) p.z += mv.z; p.y = 1.7; }
      else { p.add(mv); p.y = Math.max(1.5, Math.min(20000, p.y)); }
    }
  }
  camera.rotation.set(pitch, yaw, 0, 'YXZ'); camera.near = Math.max(0.4, camera.position.y * 0.02); camera.updateProjectionMatrix();
  nightK += ((night ? 1 : 0) - nightK) * Math.min(1, dt * 2.2); U.uNight.value = nightK;
  if (lodTick++ % 6 === 0) updateLOD();
  renderer.render(scene, camera);
  acc += dt; frames++;
  if (acc >= 0.5) {
    fps = frames / acc; acc = 0; frames = 0;
    // 电脑吃力时自动降分辨率，缓过来再升回去
    if (forced) { /* 手动指定时不自动调 */ } else if (fps < 40 && ratio > 0.5) { ratio = Math.max(0.5, ratio - 0.15); renderer.setPixelRatio(ratio); } else if (fps > 57 && ratio < MAX_RATIO) { ratio = Math.min(MAX_RATIO, ratio + 0.1); renderer.setPixelRatio(ratio); }
    $('h-fps').textContent = fps.toFixed(0); $('h-tris').textContent = (renderer.info.render.triangles / 1e6).toFixed(2) + ' 百万'; $('h-res').textContent = Math.round(ratio / MAX_RATIO * 100) + '%' + (forced ? '（手动）' : ''); $('h-alt').textContent = camera.position.y.toFixed(0) + ' 米';
  }
  requestAnimationFrame(frame);
}
goView(2); updateLOD();
window.__city = { camera, renderer, scene, goView, setNight, setWalk, setOrbit, setDebug, setForced, startCine, tiles, stats: () => ({ fps, ratio, tris: renderer.info.render.triangles, calls: renderer.info.render.calls }) };
setLoad('好了', 1); $('loading').classList.add('hidden');
requestAnimationFrame(frame);
