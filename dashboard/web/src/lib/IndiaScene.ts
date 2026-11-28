import * as THREE from 'three'
import { LineSegments2 } from 'three/addons/lines/LineSegments2.js'
import { LineSegmentsGeometry } from 'three/addons/lines/LineSegmentsGeometry.js'
import { LineMaterial } from 'three/addons/lines/LineMaterial.js'
import { BBOX, GRID, K, RELIEF, SIZE, toLonLat, toUv, toWorld } from './geo'
import { colorAt, type Ramp } from './ramps'

/** A field on the IMD grid: value texture (R = 0..1 after ramp, G = valid), row 0 = south. */
export type FieldTex = THREE.DataTexture

export interface View { pos: [number, number, number]; look: [number, number, number]; shift: number }

/** Everything the page animates. Change a value, then call scene.touch(). */
export interface SceneState {
  pos: THREE.Vector3; look: THREE.Vector3; shift: number
  season: number; cloud: number; bank: number; white: number
  drape: number; columns: number; mix: number; smoke: number; lines: number; states: number
  /** 0: the field drapes India only; 1: the whole data grid, sea included (the twin's shocks sit over the sea) */
  sea: number
  /** falling-rain layer opacity, 0..1 (setRain / setCityRain choose where it falls) */
  rain: number
  city: number; storm: number
}

/** Rain per cell in mm/day for one particle, and the day's 10 m wind that slants it. */
const MIN_MM = 3, MM_PER_DROP = 2, MAX_DROPS = 40, FALL = 0.07  // FALL in world units (10° = 1): rain stays over its cell

const SMOKE_BOX = [71, 26, 82, 34] as const
const INTERP = THREE.LinearFilter
const coarse = () => matchMedia('(max-width: 800px), (pointer: coarse)').matches

const TERRAIN_VERT = /* glsl */ `
  uniform sampler2D tHeight; uniform float uRelief;
  varying vec2 vUv; varying float vH; varying vec3 vW;
  void main() {
    vUv = uv;
    float s = texture2D(tHeight, uv).r;
    vH = s;
    vec3 p = position; p.y += pow(s, 1.5) * uRelief;
    vec4 w = modelMatrix * vec4(p, 1.0); vW = w.xyz;
    gl_Position = projectionMatrix * viewMatrix * w;
  }`

const TERRAIN_FRAG = /* glsl */ `
  uniform sampler2D tMay, tSep, tNormal, tMask, tCloud, tA, tB, tRamp, tSmoke;
  uniform float uSeason, uCloud, uDrape, uMix, uSmoke, uTime, uDim, uSea;
  uniform vec4 uBox, uGrid, uSmokeBox;
  varying vec2 vUv; varying float vH; varying vec3 vW;
  void main() {
    vec2 lonlat = vec2(mix(uBox.x, uBox.z, vUv.x), mix(uBox.y, uBox.w, vUv.y));
    vec3 col = mix(texture2D(tMay, vUv).rgb, texture2D(tSep, vUv).rgb, uSeason);
    vec2 mask = texture2D(tMask, vUv).rg;
    float india = smoothstep(0.35, 0.65, mask.r), land = smoothstep(0.35, 0.65, mask.g);

    vec3 n = texture2D(tNormal, vUv).rgb * 2.0 - 1.0; n = normalize(vec3(n.x, n.z, n.y));
    vec3 L = normalize(vec3(-0.62, 0.62, -0.48));
    float d = max(dot(n, L), 0.0);
    float flatLit = L.y;
    float lit = 0.42 + 0.589 * d / flatLit;
    float shade = mix(1.0, mix(mix(1.0, lit, 0.28), lit, india), land);

    // measured field, only where the grid has data
    vec2 g = vec2((lonlat.x - uGrid.x) / ${GRID.step.toFixed(2)} + 0.5, (lonlat.y - uGrid.y) / ${GRID.step.toFixed(2)} + 0.5) / uGrid.zw;
    vec2 fa = texture2D(tA, g).rg, fb = texture2D(tB, g).rg;
    vec2 f = mix(fa, fb, uMix);
    float valid = smoothstep(0.25, 0.6, f.g) * step(0.0, g.x) * step(g.x, 1.0) * step(0.0, g.y) * step(g.y, 1.0);
    vec3 fc = texture2D(tRamp, vec2(clamp(f.r / max(f.g, 0.01), 0.0, 1.0), 0.5)).rgb;
    col = mix(col, fc * mix(0.8, 1.0, dot(col, vec3(0.33))), uDrape * valid * mix(india, 1.0, uSea) * 0.94);

    // neighbours recede: pale relief, so the country carries the colour
    float lum = dot(col, vec3(0.3, 0.59, 0.11));
    vec3 pale = mix(vec3(0.80, 0.845, 0.835), vec3(0.95, 0.955, 0.94), lum);
    col = mix(col, pale, land * (1.0 - india) * 0.82 * (1.0 - uSea * uDrape));
    col *= shade;

    // sea: two slow ripples of light, no texture fetch
    float sea = 1.0 - land;
    float rip = sin(vW.x * 52.0 + uTime * 0.35 + sin(vW.z * 31.0 - uTime * 0.22) * 1.6) * sin(vW.z * 47.0 - uTime * 0.28 + sin(vW.x * 23.0) * 1.4);
    col += sea * rip * 0.012;
    vec3 V = normalize(cameraPosition - vW);
    col += sea * vec3(0.9, 0.97, 1.0) * pow(1.0 - max(V.y, 0.0), 4.0) * 0.35;

    // cloud shadow, offset away from the sun
    float cs = texture2D(tCloud, vUv + vec2(-0.012, 0.012)).r;
    col *= 1.0 - cs * uCloud * 0.34;

    // satellite smoke scene draped in its own box
    vec2 su = (lonlat - uSmokeBox.xy) / (uSmokeBox.zw - uSmokeBox.xy);
    vec2 e = smoothstep(0.0, 0.12, su) * smoothstep(0.0, 0.12, 1.0 - su);
    vec3 sm = texture2D(tSmoke, su).rgb;
    col = mix(col, pow(sm, vec3(0.86)) * 1.1 * mix(1.0, shade, 0.35), uSmoke * e.x * e.y);

    // edges dissolve into the page sky
    vec2 q = abs(vUv - 0.5) * 2.0;
    float a = (1.0 - smoothstep(0.66, 0.99, q.x)) * (1.0 - smoothstep(0.7, 0.99, q.y));
    float far = smoothstep(2.6, 7.5, distance(cameraPosition, vW));
    col = mix(col, vec3(0.86, 0.93, 0.945), far * 0.28);
    gl_FragColor = vec4(col, a * uDim);
  }`

const CLOUD_VERT = /* glsl */ `
  uniform sampler2D tCloud; varying vec2 vUv;
  void main() {
    vUv = uv; vec3 p = position;
    p.y += textureLod(tCloud, uv, 4.5).r * 0.07;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
  }`
const CLOUD_FRAG = /* glsl */ `
  uniform sampler2D tCloud; uniform float uCloud; varying vec2 vUv;
  void main() {
    float c = texture2D(tCloud, vUv).r;
    vec2 px = vec2(1.0 / 1000.0);
    float l = c - texture2D(tCloud, vUv + vec2(-px.x, px.y) * 1.6).r;
    float l2 = c - texture2D(tCloud, vUv + vec2(-px.x, px.y) * 6.0).r;
    vec3 col = vec3(0.955, 0.97, 0.98) + l * 0.35 + l2 * 0.16;
    vec2 q = abs(vUv - 0.5) * 2.0;
    float a = c * (1.0 - smoothstep(0.62, 0.95, q.x)) * (1.0 - smoothstep(0.66, 0.95, q.y));
    gl_FragColor = vec4(min(col, 1.0), smoothstep(0.03, 0.75, a) * uCloud);
  }`

const COL_VERT = /* glsl */ `
  uniform sampler2D tA, tB, tRamp; uniform float uMix, uRise, uSx, uSz;
  attribute vec2 cell; attribute vec3 base; varying vec3 vC; varying float vT;
  void main() {
    vec2 fa = texture2D(tA, cell).rg, fb = texture2D(tB, cell).rg;
    float v = mix(fa.r / max(fa.g, 0.01), fb.r / max(fb.g, 0.01), uMix);
    float on = step(0.16, v) * step(0.4, fa.g);
    float h = v * v * 0.62 * uRise * on;
    vec3 p = vec3(position.x * uSx, position.y * h, position.z * uSz) * (on > 0.0 && h > 0.001 ? 1.0 : 0.0) + base;
    vC = texture2D(tRamp, vec2(0.18 + v * 0.82, 0.5)).rgb * (normal.y > 0.5 ? 1.08 : normal.x < -0.5 ? 0.98 : normal.z > 0.5 ? 0.82 : 0.72);
    vT = position.y;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
  }`
const COL_FRAG = /* glsl */ `
  uniform float uRise; varying vec3 vC; varying float vT;
  void main() { gl_FragColor = vec4(vC * mix(0.86, 1.0, vT), 0.94 * smoothstep(0.0, 0.12, uRise)); }`

const CITY_VERT = /* glsl */ `
  uniform sampler2D tHeight; varying vec2 vUv; varying vec3 vP;
  void main() {
    vUv = uv; vec3 p = position;
    if (p.y > -0.001) p.y += texture2D(tHeight, uv).r * 0.12;
    vP = p;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
  }`
const CITY_FRAG = /* glsl */ `
  uniform sampler2D tColor, tA, tB; uniform float uStorm, uDim, uTime; varying vec2 vUv; varying vec3 vP;
  float depthAt(vec2 uv) {
    vec3 a = texture2D(tA, uv).rgb, b = texture2D(tB, uv).rgb;
    float s = clamp(uStorm, 0.0, 5.0);
    float d = mix(0.0, a.r, clamp(s, 0.0, 1.0));
    d = mix(d, a.g, clamp(s - 1.0, 0.0, 1.0)); d = mix(d, a.b, clamp(s - 2.0, 0.0, 1.0));
    d = mix(d, b.r, clamp(s - 3.0, 0.0, 1.0)); return mix(d, b.g, clamp(s - 4.0, 0.0, 1.0));
  }
  void main() {
    vec3 col = texture2D(tColor, vUv).rgb;
    float d = depthAt(vUv);
    vec3 w = mix(vec3(0.12, 0.45, 0.86), vec3(0.04, 0.15, 0.52), smoothstep(0.1, 0.7, d));
    col = mix(col, w, smoothstep(0.02, 0.12, d));
    float lake = texture2D(tB, vUv).b;
    col = mix(col, vec3(0.10, 0.55, 0.60), smoothstep(0.4, 0.6, lake));
    gl_FragColor = vec4(col, uDim);
  }`

// Falling rain: one point sprite per drop, a thin streak that tapers to a bright head, drawn in the fragment shader.
// drop = (x, ground y, z, phase seed); move = (drift x, drift z per fall, falls per second, storm 0..1); amt = rain 0..1
const RAIN_VERT = /* glsl */ `
  uniform float uTime, uRain, uScale, uFall, uSize, uPale; attribute vec4 drop, move; attribute float amt; varying float vA, vStorm, vSlant;
  void main() {
    float ph = fract(drop.w + uTime * move.z);
    vec3 p = vec3(drop.x + move.x * ph, drop.y + uFall * (1.0 - ph), drop.z + move.y * ph);
    vec4 mv = modelViewMatrix * vec4(p, 1.0);
    gl_Position = projectionMatrix * mv;
    // screen slant of the motion: project a point a little further along the fall
    vec4 q = projectionMatrix * modelViewMatrix * vec4(p + vec3(move.x, -uFall, move.y) * 0.05, 1.0);
    vec2 d = q.xy / q.w - gl_Position.xy / gl_Position.w;
    vSlant = clamp(d.x / min(d.y, -1e-4), -1.0, 1.0);
    gl_PointSize = (10.0 + 6.0 * move.w) * uSize * uScale / max(-mv.z, 0.3);
    // appears under the cloud base, fades out just above the ground
    vA = uRain * (0.45 + 0.55 * amt) * smoothstep(0.0, 0.2, ph) * (1.0 - smoothstep(0.8, 1.0, ph));
    vStorm = move.w;
  }`
const RAIN_FRAG = /* glsl */ `
  uniform float uPale; varying float vA, vStorm, vSlant;
  void main() {
    vec2 c = gl_PointCoord - 0.5; c.y = -c.y;
    vec2 dir = normalize(vec2(vSlant, -1.0));
    float across = abs(c.x * dir.y - c.y * dir.x), along = dot(c, dir);
    float w = mix(0.04, 0.055, vStorm);
    // soft across, faint tail (along < 0) to a brighter head (along > 0)
    float a = exp(-pow(across / w, 2.0)) * smoothstep(-0.48, 0.15, along) * (1.0 - smoothstep(0.3, 0.46, along));
    vec3 col = mix(vec3(0.42, 0.58, 0.74), vec3(0.93, 0.97, 1.0), exp(-pow(across / (0.55 * w), 2.0)));
    col = mix(col, col * vec3(0.82, 0.87, 0.95), vStorm);
    col = mix(col, vec3(0.86, 0.92, 0.98), uPale);  // close-up rain: soft pale streaks, no dark edge
    a *= vA;
    if (a < 0.015) discard;
    gl_FragColor = vec4(col, a);
  }`

export class IndiaScene {
  renderer: THREE.WebGLRenderer
  scene = new THREE.Scene()
  camera = new THREE.PerspectiveCamera(30, 1, 0.02, 60)
  s: SceneState = {
    pos: new THREE.Vector3(0.2, 3.6, 4.6), look: new THREE.Vector3(0, 0, -0.1), shift: 0,
    season: 0, cloud: 1, bank: 1, white: 0, drape: 0, columns: 0, mix: 0, smoke: 0, lines: 1, states: 0, sea: 0, rain: 0, city: 0, storm: 0,
  }
  ready: Promise<void>
  private loader = new THREE.TextureLoader()
  private u: Record<string, THREE.IUniform>
  private india = new THREE.Group()
  private terrain!: THREE.Mesh
  private clouds!: THREE.Mesh
  private columns?: THREE.InstancedMesh
  private colMat?: THREE.ShaderMaterial
  private outline?: LineSegments2
  private states?: LineSegments2
  private bank = new THREE.Group()
  private rainPts?: THREE.Points
  private rainMat?: THREE.ShaderMaterial
  private city?: { mesh: THREE.Group; mat: THREE.ShaderMaterial; side: THREE.MeshBasicMaterial; w: number; d: number; hAt: (u: number, v: number) => number }
  private heights?: { d: Uint8ClampedArray; w: number; h: number }
  private dirty = true
  private visible = true
  private raf = 0
  private t0 = performance.now()
  private ro: ResizeObserver
  private slow = 0
  private dpr = Math.min(devicePixelRatio, coarse() ? 1.5 : 1.75)
  private still = matchMedia('(prefers-reduced-motion: reduce)').matches
  private animate: boolean
  /** step back on tall screens; off when the user drives the camera */
  fit = true

  constructor(private canvas: HTMLCanvasElement, opts: { bank?: boolean } = {}) {
    this.animate = !!opts.bank
    this.renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: 'high-performance' })
    this.renderer.setClearColor(0, 0)
    this.renderer.outputColorSpace = THREE.LinearSRGBColorSpace // textures are graded for display already
    const px = new THREE.DataTexture(new Uint8Array([217, 232, 235, 255]), 1, 1); px.needsUpdate = true
    const zero = new THREE.DataTexture(new Uint8Array([0, 0, 0, 255]), 1, 1); zero.needsUpdate = true
    const flat = new THREE.DataTexture(new Uint8Array([128, 128, 255, 255]), 1, 1); flat.needsUpdate = true
    this.u = {
      tHeight: { value: zero }, tMay: { value: px }, tSep: { value: px }, tNormal: { value: flat }, tMask: { value: zero },
      tCloud: { value: zero }, tA: { value: zero }, tB: { value: zero }, tRamp: { value: px }, tSmoke: { value: zero },
      uSeason: { value: 0 }, uCloud: { value: 0 }, uDrape: { value: 0 }, uMix: { value: 0 }, uSmoke: { value: 0 }, uTime: { value: 0 }, uSea: { value: 0 },
      uDim: { value: 1 }, uRelief: { value: RELIEF }, uRise: { value: 0 },
      uBox: { value: new THREE.Vector4(...BBOX) }, uGrid: { value: new THREE.Vector4(GRID.lon0, GRID.lat0, GRID.w, GRID.h) },
      uSmokeBox: { value: new THREE.Vector4(...SMOKE_BOX) },
    }
    this.scene.add(this.india, this.camera)
    this.buildTerrain()
    if (opts.bank) this.buildBank()
    this.ready = this.load()
    this.ro = new ResizeObserver(() => this.resize())
    this.ro.observe(canvas.parentElement!)
    this.resize()
    this.raf = requestAnimationFrame(this.frame)
  }

  private tex(url: string, mip = true): Promise<THREE.Texture> {
    return this.loader.loadAsync(url).then((t) => {
      t.colorSpace = THREE.NoColorSpace
      t.minFilter = mip ? THREE.LinearMipmapLinearFilter : INTERP
      t.generateMipmaps = mip
      t.anisotropy = Math.min(8, this.renderer.capabilities.getMaxAnisotropy())
      return t
    })
  }

  private async load() {
    const set = (k: string, t: THREE.Texture) => { this.u[k].value = t; this.touch() }
    // first picture: 200 KB; fine textures follow
    const [h, m] = await Promise.all([
      this.tex('/geo/height.webp', false), this.tex('/geo/mask.webp'),
      this.tex('/geo/color_may_s.webp').then((t) => { if (!(this.u.tMay.value as any).userData?.full) set('tMay', t) }),
      this.tex('/geo/color_sep_s.webp').then((t) => { if (!(this.u.tSep.value as any).userData?.full) set('tSep', t) }),
    ])
    set('tHeight', h); set('tMask', m)
    this.readHeights(h.image as HTMLImageElement)
    await this.buildLines()
    const full = (k: string, u: string) => this.tex(u).then((t) => { t.userData.full = true; set(k, t) })
    await Promise.all([full('tNormal', '/geo/normal.webp'), full('tMay', '/geo/color_may.webp'), full('tCloud', '/geo/clouds.webp')])
    const idle = (window as any).requestIdleCallback ?? ((f: () => void) => setTimeout(f, 600))
    idle(() => full('tSep', '/geo/color_sep.webp'))
  }

  private buildTerrain() {
    const n = coarse() ? 240 : 420
    const g = new THREE.PlaneGeometry(SIZE.w, SIZE.h, n, n); g.rotateX(-Math.PI / 2)
    const mat = new THREE.ShaderMaterial({ uniforms: this.u, vertexShader: TERRAIN_VERT, fragmentShader: TERRAIN_FRAG, transparent: true })
    this.terrain = new THREE.Mesh(g, mat); this.terrain.frustumCulled = false
    this.india.add(this.terrain)
    const cg = new THREE.PlaneGeometry(SIZE.w, SIZE.h, 160, 160); cg.rotateX(-Math.PI / 2)
    this.clouds = new THREE.Mesh(cg, new THREE.ShaderMaterial({ uniforms: this.u, vertexShader: CLOUD_VERT, fragmentShader: CLOUD_FRAG, transparent: true, depthWrite: false }))
    this.clouds.position.y = 0.3; this.clouds.renderOrder = 5; this.clouds.frustumCulled = false
    this.india.add(this.clouds)
  }

  private readHeights(img: HTMLImageElement) {
    const c = document.createElement('canvas'); c.width = 512; c.height = 512
    const x = c.getContext('2d', { willReadFrequently: true })!
    x.drawImage(img, 0, 0, 512, 512)
    this.heights = { d: x.getImageData(0, 0, 512, 512).data, w: 512, h: 512 }
  }

  /** Surface height in world units. */
  heightAt(lon: number, lat: number) {
    const H = this.heights; if (!H) return 0
    const [u, v] = toUv(lon, lat)
    const x = Math.min(H.w - 1, Math.max(0, Math.round(u * H.w))), y = Math.min(H.h - 1, Math.max(0, Math.round(v * H.h)))
    return Math.pow(H.d[(y * H.w + x) * 4] / 255, 1.5) * RELIEF
  }
  elevation(lon: number, lat: number) {
    return Math.pow(Math.pow(this.heightAt(lon, lat) / RELIEF, 1 / 1.5), 2) * 8000
  }

  private async buildLines() {
    const j = await fetch('/geo/india.json').then((r) => r.json())
    const seg = (paths: number[][][], lift: number) => {
      const out: number[] = []
      for (const p of paths) for (let i = 1; i < p.length; i++) for (const q of [p[i - 1], p[i]]) {
        const [x, z] = toWorld(q[0], q[1]); out.push(x, this.heightAt(q[0], q[1]) + lift, z)
      }
      return new LineSegmentsGeometry().setPositions(out)
    }
    const mk = (g: LineSegmentsGeometry, color: number, width: number) => {
      const l = new LineSegments2(g, new LineMaterial({ color, linewidth: width, transparent: true, opacity: 0, depthWrite: false }))
      l.renderOrder = 3; l.frustumCulled = false; this.india.add(l); return l
    }
    this.states = mk(seg(j.states, 0.004), 0xffffff, 1)
    this.outline = mk(seg(j.outline, 0.005), 0xffffff, 2)
    this.resize()
  }

  /** Rain columns, one per IMD land cell. Cells with no data in the current field stay flat. */
  ensureColumns() {
    if (this.columns || !this.heights) return
    const cells: [number, number][] = []
    const mask = (this.u.tMask.value as THREE.Texture).image as HTMLImageElement
    const c = document.createElement('canvas'); c.width = 512; c.height = 512
    const x = c.getContext('2d')!; x.drawImage(mask, 0, 0, 512, 512)
    const d = x.getImageData(0, 0, 512, 512).data
    for (let j = 0; j < GRID.h; j++) for (let i = 0; i < GRID.w; i++) {
      const lon = GRID.lon0 + i * GRID.step, lat = GRID.lat0 + j * GRID.step
      const [u, v] = toUv(lon, lat)
      if (d[(Math.round(v * 511) * 512 + Math.round(u * 511)) * 4] > 110) cells.push([i, j])
    }
    const box = new THREE.BoxGeometry(1, 1, 1); box.translate(0, 0.5, 0)
    const cell = new Float32Array(cells.length * 2), base = new Float32Array(cells.length * 3)
    cells.forEach(([i, j], k) => {
      const lon = GRID.lon0 + i * GRID.step, lat = GRID.lat0 + j * GRID.step, [wx, wz] = toWorld(lon, lat)
      cell.set([(i + 0.5) / GRID.w, (j + 0.5) / GRID.h], k * 2)
      base.set([wx, this.heightAt(lon, lat) - 0.002, wz], k * 3)
    })
    const g = new THREE.InstancedBufferGeometry()
    g.index = box.index; g.setAttribute('position', box.attributes.position); g.setAttribute('normal', box.attributes.normal)
    g.setAttribute('cell', new THREE.InstancedBufferAttribute(cell, 2)); g.setAttribute('base', new THREE.InstancedBufferAttribute(base, 3))
    g.instanceCount = cells.length
    this.colMat = new THREE.ShaderMaterial({
      uniforms: { ...this.u, uSx: { value: 0.025 * K * 0.56 }, uSz: { value: 0.025 * 0.56 } }, vertexShader: COL_VERT, fragmentShader: COL_FRAG, transparent: true,
    })
    const m = new THREE.Mesh(g, this.colMat); m.frustumCulled = false; m.renderOrder = 4
    this.columns = m as unknown as THREE.InstancedMesh
    this.india.add(m); this.touch()
  }

  private rainLayer(parent: THREE.Object3D, drop: Float32Array, move: Float32Array, amt: Float32Array, fall: number, size = 1, pale = 0) {
    if (!this.rainMat) this.rainMat = new THREE.ShaderMaterial({
      uniforms: { uTime: this.u.uTime, uRain: { value: 0 }, uScale: { value: 1 }, uFall: { value: FALL }, uSize: { value: 1 }, uPale: { value: 0 } },
      vertexShader: RAIN_VERT, fragmentShader: RAIN_FRAG, transparent: true, depthWrite: false,
    })
    this.rainMat.uniforms.uFall.value = fall; this.rainMat.uniforms.uSize.value = size; this.rainMat.uniforms.uPale.value = pale  // one rain layer at a time, so the shared material can carry them
    const g = new THREE.BufferGeometry()
    g.setAttribute('drop', new THREE.BufferAttribute(drop, 4)); g.setAttribute('move', new THREE.BufferAttribute(move, 4))
    g.setAttribute('amt', new THREE.BufferAttribute(amt, 1))
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(drop.length / 4 * 3), 3))
    if (this.rainPts) { this.rainPts.removeFromParent(); this.rainPts.geometry.dispose() }
    const p = new THREE.Points(g, this.rainMat); p.frustumCulled = false; p.renderOrder = 6
    parent.add(p); this.rainPts = p; this.touch()
  }

  /**
   * Falling rain on the 1° grid: drops per cell grow with rain (mm/day, south row first, as the fields), and the
   * day's 10 m wind (m/s) slants and speeds them. Heavy rain under strong wind draws as a storm. null clears it.
   */
  setRain(rain: ArrayLike<number> | null, u?: ArrayLike<number>, v?: ArrayLike<number>) {
    if (!rain) { if (this.rainPts) { this.rainPts.removeFromParent(); this.rainPts.geometry.dispose(); this.rainPts = undefined }; this.touch(); return }
    const drop: number[] = [], move: number[] = [], amt: number[] = []
    let seed = 1
    const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647 }
    for (let j = 0; j < GRID.h; j++) for (let i = 0; i < GRID.w; i++) {
      const k = j * GRID.w + i, mm = rain[k]
      if (!(mm >= MIN_MM)) continue
      const wu = u?.[k] ?? 0, wv = v?.[k] ?? 0, speed = Math.hypot(wu, wv) || 0
      const storm = Math.min(1, Math.max(0, (mm - 25) / 45)) * Math.min(1, Math.max(0, (speed - 6) / 8))
      const n = Math.min(MAX_DROPS, Math.max(1, Math.round(mm / MM_PER_DROP))), a = Math.min(1, mm / 40)
      for (let q = 0; q < n; q++) {
        const lon = GRID.lon0 + i * GRID.step + (rnd() - 0.5) * GRID.step, lat = GRID.lat0 + j * GRID.step + (rnd() - 0.5) * GRID.step
        const [x, z] = toWorld(lon, lat)
        // drift per fall in world units (10° = 1): east = +x, north = -z
        drop.push(x, this.heightAt(lon, lat), z, rnd())
        move.push(wu * 0.0025, -wv * 0.0025, 1.3 + 0.5 * rnd() + speed * 0.04, storm)
        amt.push(a)
      }
    }
    this.rainLayer(this.india, new Float32Array(drop), new Float32Array(move), new Float32Array(amt), FALL)
  }

  /** Rain over the Bengaluru block of the landing page: `mm` in 24 hours sets how dense and fast it falls. */
  setCityRain(mm: number) {
    if (!this.city) return
    const { w, d, hAt } = this.city
    const n = Math.round(Math.min(1, mm / 250) * 6000), drop = new Float32Array(n * 4), move = new Float32Array(n * 4)
    let seed = 7
    const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647 }
    const storm = Math.min(1, Math.max(0, (mm - 100) / 120)), dx = 0.015 + 0.035 * storm
    for (let q = 0; q < n; q++) {
      // each drop lands on the block's own ground; it starts upwind by its drift, so none fall beside the block
      const u = rnd(), v = rnd()
      drop.set([(u - 0.5) * w - dx, hAt(u, v) + 0.004, (v - 0.5) * d, rnd()], q * 4)
      move.set([dx, 0, 1.6 + 0.5 * rnd() + 0.6 * storm, storm], q * 4)
    }
    this.rainLayer(this.city.mesh, drop, move, new Float32Array(n).fill(0.55 + 0.45 * Math.min(1, mm / 250)), 0.13, 0.6, 1)
  }

  /** Real cloud cut-outs attached to the camera; `bank` 1 = closed, 0 = parted. */
  private async buildBank() {
    this.camera.add(this.bank)
    const texs = await Promise.all([4, 5, 6, 2, 3].map((i) => this.tex(`/photos/cloud${i}.webp`)))
    const rnd = (n: number) => { const v = Math.sin(n * 91.7 + 13.3) * 43758.5453; return v - Math.floor(v) }
    // a ring around the country: the gap sits where the map is, the weight sits under the title
    const N = coarse() ? 18 : 30
    for (let i = 0; i < N; i++) {
      const a = (i / N) * Math.PI * 2 + rnd(i) * 0.3
      const r = 0.6 + rnd(i + 50) * 0.42
      const m = new THREE.Mesh(new THREE.PlaneGeometry(1, 0.7), new THREE.MeshBasicMaterial({
        map: texs[i % texs.length], transparent: true, depthTest: false, depthWrite: false, opacity: 0, toneMapped: false,
      }))
      m.userData = { x: 0.2 + Math.cos(a) * r * 1.2, y: -0.02 + Math.sin(a) * r * 0.8, z: -1.15 - rnd(i + 9) * 0.9, s: 0.5 + rnd(i + 31) * 0.5, p: rnd(i + 4) * 6.28, f: 0.5 + rnd(i + 77) * 0.6 }
      m.renderOrder = 20 + i; m.frustumCulled = false
      if (rnd(i + 3) > 0.5) m.scale.x = -1
      this.bank.add(m)
    }
    this.touch()
  }

  async ensureCity() {
    if (this.city) return
    const [h, c, a, b] = await Promise.all(['blr_height', 'blr_color', 'blr_flood_a', 'blr_flood_b'].map((n) => this.tex(`/geo/${n}.webp`, !n.includes('height'))))
    if (this.city) return
    const w = 2.0, d = w * ((13.25 - 12.7) / ((77.9 - 77.3) * Math.cos((13 * Math.PI) / 180)))
    const n = coarse() ? 180 : 320
    const g = new THREE.PlaneGeometry(w, d, n, n); g.rotateX(-Math.PI / 2)
    const mat = new THREE.ShaderMaterial({
      uniforms: { tHeight: { value: h }, tColor: { value: c }, tA: { value: a }, tB: { value: b }, uStorm: { value: 0 }, uDim: { value: 0 }, uTime: this.u.uTime },
      vertexShader: CITY_VERT, fragmentShader: CITY_FRAG, transparent: true,
    })
    const group = new THREE.Group(); group.add(new THREE.Mesh(g, mat))
    // cut sides of the block, following the real edge heights
    const img = h.image as HTMLImageElement, cv = document.createElement('canvas'); cv.width = cv.height = 256
    const x = cv.getContext('2d')!; x.drawImage(img, 0, 0, 256, 256); const px = x.getImageData(0, 0, 256, 256).data
    const hAt = (u: number, v: number) => (px[(Math.round(v * 255) * 256 + Math.round(u * 255)) * 4] / 255) * 0.12
    const pos: number[] = [], col: number[] = []
    const top = new THREE.Color('#c9946a'), bot = new THREE.Color('#9a6a4c')
    const edge = (f: (t: number) => [number, number]) => {
      for (let i = 0; i < 200; i++) {
        const [u0, v0] = f(i / 200), [u1, v1] = f((i + 1) / 200)
        const P = (u: number, v: number, y: number) => [(u - 0.5) * w, y, (v - 0.5) * d]
        const A = P(u0, v0, hAt(u0, v0)), B = P(u1, v1, hAt(u1, v1)), C = P(u0, v0, -0.12), D = P(u1, v1, -0.12)
        pos.push(...A, ...C, ...B, ...B, ...C, ...D)
        for (const q of [top, bot, top, top, bot, bot]) col.push(q.r, q.g, q.b)
      }
    }
    edge((t) => [t, 1]); edge((t) => [t, 0]); edge((t) => [0, t]); edge((t) => [1, t])
    const sg = new THREE.BufferGeometry()
    sg.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); sg.setAttribute('color', new THREE.Float32BufferAttribute(col, 3))
    const side = new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide, transparent: true })
    group.add(new THREE.Mesh(sg, side))
    group.visible = false
    this.scene.add(group)
    this.city = { mesh: group, mat, side, w, d, hAt }
    this.touch()
  }

  // ------------------------------------------------------------------ fields
  static field(values: ArrayLike<number>, ramp: Ramp, northFirst = false): FieldTex {
    const { w, h } = GRID, d = new Uint8Array(w * h * 4)
    for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) {
      const v = values[(northFirst ? h - 1 - j : j) * w + i]
      const k = (j * w + i) * 4
      const ok = Number.isFinite(v)
      const t = ok ? Math.pow(Math.min(1, Math.max(0, (v - ramp.lo) / (ramp.hi - ramp.lo))), ramp.gamma) : 0
      d[k] = Math.round(t * 255); d[k + 1] = ok ? 255 : 0; d[k + 3] = 255
    }
    const t = new THREE.DataTexture(d, w, h)
    t.magFilter = t.minFilter = INTERP; t.needsUpdate = true
    return t
  }

  setFields(a: FieldTex, b: FieldTex = a) { this.u.tA.value = a; this.u.tB.value = b; this.touch() }

  setRamp(r: Ramp) {
    const d = new Uint8Array(256 * 4)
    for (let i = 0; i < 256; i++) d.set([...colorAt(r.stops, i / 255), 255], i * 4)
    const t = new THREE.DataTexture(d, 256, 1); t.magFilter = t.minFilter = INTERP; t.needsUpdate = true
    this.u.tRamp.value = t; this.touch()
  }

  /** lon/lat under a pointer (on the ground plane), or null. */
  pick(clientX: number, clientY: number): [number, number] | null {
    const r = this.canvas.getBoundingClientRect()
    const p = new THREE.Vector2(((clientX - r.left) / r.width) * 2 - 1, -((clientY - r.top) / r.height) * 2 + 1)
    const ray = new THREE.Raycaster(); ray.setFromCamera(p, this.camera)
    const hit = ray.ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 1, 0), -0.02), new THREE.Vector3())
    return hit ? toLonLat(hit.x, hit.z) : null
  }

  /** CSS pixel position of a place, for HTML labels. */
  project(lon: number, lat: number): { x: number; y: number; ok: boolean } {
    const [x, z] = toWorld(lon, lat), v = new THREE.Vector3(x, this.heightAt(lon, lat) + 0.01, z).project(this.camera)
    const r = this.canvas.getBoundingClientRect()
    return { x: (v.x * 0.5 + 0.5) * r.width, y: (-v.y * 0.5 + 0.5) * r.height, ok: v.z < 1 && Math.abs(v.x) < 1.1 && Math.abs(v.y) < 1.1 }
  }

  touch() { this.dirty = true }
  setVisible(v: boolean) { this.visible = v; if (v) this.touch() }

  private resize() {
    const el = this.canvas.parentElement!, w = el.clientWidth || 1, h = el.clientHeight || 1
    this.renderer.setPixelRatio(this.dpr); this.renderer.setSize(w, h, false)
    this.camera.aspect = w / h
    for (const l of [this.outline, this.states]) l?.material.resolution.set(w, h)
    this.touch()
  }

  onframe?: () => void
  private last = 0
  private frame = (now: number) => {
    this.raf = requestAnimationFrame(this.frame)
    // ambient motion (cloud drift, sea) at 30 fps is enough; scroll and drag render every frame
    const raining = !!this.rainPts && this.s.rain > 0.01
    const ambient = (this.animate || raining) && !this.still && now - this.last > 32
    if (!this.visible || document.hidden || !(this.dirty || ambient)) return
    const dt = now - this.last
    this.last = now
    if (this.dirty && dt > 28 && dt < 200) { if (++this.slow > 40 && this.dpr > 1) { this.dpr = Math.max(1, this.dpr - 0.25); this.slow = 0; this.resize() } } else this.slow = Math.max(0, this.slow - 1)
    this.dirty = false
    this.draw((now - this.t0) / 1000)
    this.onframe?.()
  }

  private draw(t: number) {
    const s = this.s, u = this.u
    u.uTime.value = this.still ? 0 : t
    u.uSeason.value = s.season; u.uCloud.value = s.cloud; u.uDrape.value = s.drape; u.uMix.value = s.mix
    u.uSmoke.value = s.smoke; u.uSea.value = s.sea; u.uRise.value = s.columns; u.uDim.value = 1 - s.city
    this.india.visible = s.city < 0.99
    this.clouds.visible = s.cloud > 0.01
    if (this.columns) this.columns.visible = s.columns > 0.005
    if (this.rainPts && this.rainMat) {
      this.rainPts.visible = s.rain > 0.01
      this.rainMat.uniforms.uRain.value = s.rain
      this.rainMat.uniforms.uScale.value = (this.canvas.clientHeight || 600) * this.dpr * 0.006
    }
    if (this.outline) { this.outline.material.opacity = s.lines * 0.95 * (1 - s.city); this.outline.visible = s.lines > 0.01 }
    if (this.states) { this.states.material.opacity = s.states * 0.5 * (1 - s.city); this.states.visible = s.states > 0.01 }
    if (this.city) {
      this.city.mesh.visible = s.city > 0.01
      this.city.mat.uniforms.uStorm.value = s.storm; this.city.mat.uniforms.uDim.value = s.city; this.city.side.opacity = s.city
    }
    const cam = this.camera
    cam.position.copy(s.pos); cam.lookAt(s.look)
    const w = this.canvas.clientWidth || 1, h = this.canvas.clientHeight || 1
    // narrow screens: step back so the whole country still fits
    const fit = Math.max(1, 1.25 / cam.aspect)
    if (fit > 1 && this.fit) cam.position.sub(s.look).multiplyScalar(Math.min(fit, 2.1)).add(s.look)
    if (s.shift && w > 900) cam.setViewOffset(w, h, -s.shift * w, 0, w, h); else cam.clearViewOffset()
    cam.updateProjectionMatrix()
    const open = 1 - s.bank, halfH = Math.tan((cam.fov * Math.PI) / 360)
    this.bank.visible = s.bank > 0.004
    if (this.bank.visible) for (const m of this.bank.children as THREE.Mesh[]) {
      const q = m.userData, z = -q.z, sx = halfH * 2 * z * Math.max(1, cam.aspect * 0.62), sy = halfH * 2 * z
      const go = 0.55 + open * 2.6 * q.f
      m.position.set((q.x * go + Math.sin(t * 0.05 * q.f + q.p) * 0.03) * sx, (q.y * go + Math.cos(t * 0.04 * q.f + q.p) * 0.012) * sy, q.z)
      const k = q.s * sy * (1 + open * 0.9)
      m.scale.set(Math.sign(m.scale.x) * k * 1.35, k * 1.35, 1)
      ;(m.material as THREE.MeshBasicMaterial).opacity = Math.pow(Math.max(0, s.bank), 0.7) * 0.96
    }
    this.renderer.render(this.scene, cam)
  }

  destroy() {
    cancelAnimationFrame(this.raf); this.ro.disconnect()
    this.scene.traverse((o: any) => { o.geometry?.dispose(); if (o.material) (Array.isArray(o.material) ? o.material : [o.material]).forEach((m: any) => m.dispose()) })
    for (const k in this.u) (this.u[k].value as any)?.dispose?.()
    this.renderer.dispose()
  }
}
