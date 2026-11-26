import * as THREE from 'three'
import * as maplibregl from 'maplibre-gl'
import type { CustomLayerInterface, Map as MLMap } from 'maplibre-gl'

/** What the Decision lab places on the city, drawn as simple 3D models on the map. */
export type Kind = 'residential' | 'factory' | 'trees'
export interface Placed { id: number; kind: Kind; ring: [number, number][] }

const rnd = (n: number) => { const v = Math.sin(n * 127.1 + 311.7) * 43758.5453; return v - Math.floor(v) }

function inside(p: [number, number], ring: [number, number][]) {
  let c = false
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j]
    if (yi > p[1] !== yj > p[1] && p[0] < ((xj - xi) * (p[1] - yi)) / (yj - yi) + xi) c = !c
  }
  return c
}

/** Grid points inside a polygon, spaced `m` metres apart. */
function lots(ring: [number, number][], m: number, max = 1400) {
  const lat = ring[0][1], dLat = m / 110574, dLon = m / (111320 * Math.cos((lat * Math.PI) / 180))
  const xs = ring.map((p) => p[0]), ys = ring.map((p) => p[1])
  const out: [number, number][] = []
  let step = 1
  const n = ((Math.max(...xs) - Math.min(...xs)) / dLon) * ((Math.max(...ys) - Math.min(...ys)) / dLat)
  if (n > max) step = Math.sqrt(n / max)
  for (let y = Math.min(...ys) + dLat / 2; y < Math.max(...ys); y += dLat * step)
    for (let x = Math.min(...xs) + dLon / 2; x < Math.max(...xs); x += dLon * step)
      if (inside([x, y], ring)) out.push([x, y])
  return { pts: out, scale: step }
}

// Bengaluru houses: pale plaster walls, flat roof, a black water tank on many of them
const WALLS = ['#efe6d8', '#f2dcc4', '#e7eef0', '#f3e7b9', '#e9d3c8', '#dfe8dc', '#f6f1ea']

export class City3D implements CustomLayerInterface {
  id = 'city3d'
  type = 'custom' as const
  renderingMode = '3d' as const
  private map!: MLMap
  private renderer!: THREE.WebGLRenderer
  private scene = new THREE.Scene()
  private camera = new THREE.Camera()
  private root = new THREE.Group()
  private origin: maplibregl.MercatorCoordinate
  private m: number
  private groups = new Map<number, THREE.Group>()
  private growing: { g: THREE.Group; t0: number }[] = []

  constructor(center: [number, number]) {
    this.origin = maplibregl.MercatorCoordinate.fromLngLat(center, 0)
    this.m = this.origin.meterInMercatorCoordinateUnits()
    this.scene.add(this.root)
    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x8a9a8c, 2.1))
    const sun = new THREE.DirectionalLight(0xfff4e0, 2.2); sun.position.set(-60, 120, 80); this.scene.add(sun)
  }

  onAdd(map: MLMap, gl: WebGLRenderingContext | WebGL2RenderingContext) {
    this.map = map
    this.renderer = new THREE.WebGLRenderer({ canvas: map.getCanvas(), context: gl as WebGL2RenderingContext, antialias: true })
    this.renderer.autoClear = false
  }

  /** local metres east/north of the origin */
  private xy(p: [number, number]): [number, number] {
    const c = maplibregl.MercatorCoordinate.fromLngLat(p, 0)
    return [(c.x - this.origin.x) / this.m, -(c.y - this.origin.y) / this.m]
  }

  add(p: Placed) {
    const g = new THREE.Group()
    if (p.kind === 'residential') this.houses(p, g)
    else if (p.kind === 'factory') this.factory(p, g)
    else this.trees(p, g)
    this.groups.set(p.id, g); this.root.add(g)
    g.scale.y = 0.001
    this.growing.push({ g, t0: performance.now() })
    this.map?.triggerRepaint()
  }

  remove(id: number) {
    const g = this.groups.get(id); if (!g) return
    this.root.remove(g); g.traverse((o: any) => { o.geometry?.dispose(); o.material?.dispose?.() })
    this.groups.delete(id); this.map?.triggerRepaint()
  }

  clear() { for (const id of [...this.groups.keys()]) this.remove(id) }

  private inst(geo: THREE.BufferGeometry, mat: THREE.Material, n: number, g: THREE.Group) {
    const m = new THREE.InstancedMesh(geo, mat, n); m.frustumCulled = false; g.add(m); return m
  }

  private houses(p: Placed, g: THREE.Group) {
    const { pts, scale } = lots(p.ring, 18)
    const body = new THREE.BoxGeometry(1, 1, 1); body.translate(0, 0.5, 0)
    const tank = new THREE.CylinderGeometry(0.6, 0.6, 1.3, 10); tank.translate(0, 0.65, 0)
    const walls = this.inst(body, new THREE.MeshLambertMaterial(), pts.length, g)
    const parapet = this.inst(body, new THREE.MeshLambertMaterial({ color: '#cbbfae' }), pts.length, g)
    const tanks = this.inst(tank, new THREE.MeshLambertMaterial({ color: '#2b2f33' }), pts.length, g)
    const o = new THREE.Object3D(), c = new THREE.Color()
    pts.forEach((q, i) => {
      const [x, z] = this.xy(q), r = rnd(i + p.id * 977), w = (10 + r * 5) * scale, d = (11 + rnd(i + 5) * 5) * scale
      const floors = 1 + Math.floor(rnd(i + 17) * 3.4), h = floors * 3.2
      const rot = (Math.round(rnd(i + 3) * 4) * Math.PI) / 2 + (rnd(i + 8) - 0.5) * 0.06
      o.position.set(x, 0, -z); o.rotation.set(0, rot, 0); o.scale.set(w, h, d); o.updateMatrix(); walls.setMatrixAt(i, o.matrix)
      walls.setColorAt(i, c.set(WALLS[Math.floor(rnd(i + 29) * WALLS.length)]))
      o.position.y = h; o.scale.set(w * 1.02, 0.9, d * 1.02); o.updateMatrix(); parapet.setMatrixAt(i, o.matrix)
      const t = rnd(i + 41) < 0.7 ? 1 : 0
      o.position.set(x + (rnd(i + 2) - 0.5) * w * 0.5, h, -z + (rnd(i + 6) - 0.5) * d * 0.5); o.scale.setScalar(t * scale); o.updateMatrix(); tanks.setMatrixAt(i, o.matrix)
    })
  }

  private factory(p: Placed, g: THREE.Group) {
    const { pts, scale } = lots(p.ring, 46, 300)
    const shed = new THREE.BoxGeometry(1, 1, 1); shed.translate(0, 0.5, 0)
    // sawtooth roof: a triangular prism per bay
    const tooth = new THREE.BufferGeometry()
    tooth.setAttribute('position', new THREE.Float32BufferAttribute([-.5, 0, -.5, .5, 0, -.5, -.5, 1, -.5, .5, 0, -.5, .5, 1, -.5, -.5, 1, -.5,
      -.5, 0, .5, -.5, 1, -.5, .5, 1, -.5, -.5, 0, .5, .5, 1, -.5, .5, 0, .5, -.5, 0, -.5, -.5, 1, -.5, -.5, 0, .5, .5, 0, -.5, .5, 0, .5, .5, 1, -.5], 3))
    tooth.computeVertexNormals()
    const stack = new THREE.CylinderGeometry(0.9, 1.2, 1, 10); stack.translate(0, 0.5, 0)
    const sheds = this.inst(shed, new THREE.MeshLambertMaterial({ color: '#c9ced2' }), pts.length, g)
    const teeth = this.inst(tooth, new THREE.MeshLambertMaterial({ color: '#8fa3ad', side: THREE.DoubleSide }), pts.length * 4, g)
    const stacks = this.inst(stack, new THREE.MeshLambertMaterial({ color: '#a7533a' }), pts.length, g)
    const o = new THREE.Object3D()
    pts.forEach((q, i) => {
      const [x, z] = this.xy(q), w = 36 * scale, d = 30 * scale, h = 8
      o.position.set(x, 0, -z); o.rotation.set(0, 0, 0); o.scale.set(w, h, d); o.updateMatrix(); sheds.setMatrixAt(i, o.matrix)
      for (let k = 0; k < 4; k++) { o.position.set(x, h, -z - d / 2 + (d / 4) * (k + 0.5)); o.scale.set(w, 3.5, d / 4); o.updateMatrix(); teeth.setMatrixAt(i * 4 + k, o.matrix) }
      const on = rnd(i + p.id) < 0.5 ? 1 : 0
      o.position.set(x + w * 0.38, 0, -z + d * 0.3); o.scale.set(on * scale, on * 34, on * scale); o.updateMatrix(); stacks.setMatrixAt(i, o.matrix)
    })
  }

  private trees(p: Placed, g: THREE.Group) {
    const { pts, scale } = lots(p.ring, 9, 2500)
    const crown = new THREE.IcosahedronGeometry(1, 1); crown.translate(0, 1, 0)
    const trunk = new THREE.CylinderGeometry(0.25, 0.35, 1, 6); trunk.translate(0, 0.5, 0)
    const crowns = this.inst(crown, new THREE.MeshLambertMaterial({ flatShading: true }), pts.length, g)
    const trunks = this.inst(trunk, new THREE.MeshLambertMaterial({ color: '#6b4b33' }), pts.length, g)
    const o = new THREE.Object3D(), c = new THREE.Color()
    pts.forEach((q, i) => {
      const [x, z] = this.xy(q), s = (3 + rnd(i + 1) * 3.5) * Math.sqrt(scale)
      const jx = (rnd(i + 7) - 0.5) * 7 * scale, jz = (rnd(i + 9) - 0.5) * 7 * scale
      o.position.set(x + jx, 2.5 * s * 0.5, -z + jz); o.rotation.set(0, rnd(i) * 6, 0); o.scale.set(s, s * 1.15, s); o.updateMatrix(); crowns.setMatrixAt(i, o.matrix)
      crowns.setColorAt(i, c.setHSL(0.27 + rnd(i + 4) * 0.08, 0.42, 0.3 + rnd(i + 11) * 0.12))
      o.position.set(x + jx, 0, -z + jz); o.scale.set(s * 0.5, s * 1.3, s * 0.5); o.updateMatrix(); trunks.setMatrixAt(i, o.matrix)
    })
  }

  render(_gl: WebGLRenderingContext, args: any) {
    const now = performance.now()
    this.growing = this.growing.filter(({ g, t0 }) => {
      const t = Math.min(1, (now - t0) / 900); g.scale.y = 1 - Math.pow(1 - t, 3); return t < 1
    })
    const mat = new THREE.Matrix4().fromArray(args.defaultProjectionData?.mainMatrix ?? args)
    const l = new THREE.Matrix4().makeTranslation(this.origin.x, this.origin.y, 0)
      .scale(new THREE.Vector3(this.m, -this.m, this.m)).multiply(new THREE.Matrix4().makeRotationX(Math.PI / 2))
    this.camera.projectionMatrix = mat.multiply(l)
    this.renderer.resetState()
    this.renderer.render(this.scene, this.camera)
    if (this.growing.length) this.map.triggerRepaint()
  }
}
