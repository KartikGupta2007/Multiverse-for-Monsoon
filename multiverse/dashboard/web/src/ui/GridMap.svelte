<script lang="ts" module>
  // India outline and state lines, baked once (dashboard/bake/map.py), shared by every flat map on the page
  let outline: Promise<{ outline: number[][][]; states: number[][][] } | null> | undefined
  const getOutline = () => (outline ??= fetch('geo/india.json').then((r) => (r.ok ? r.json() : null)).catch(() => null))
</script>

<script lang="ts">
  import { onMount } from 'svelte'
  import { GRID, K } from '../lib/geo'
  import { css, type Ramp } from '../lib/ramps'
  import { fmt } from '../lib/api'

  // A flat map of one 32 x 36 field (south row first), in the same colours as the 3D map.
  interface Props {
    values: Float32Array | null; ramp: Ramp; title?: string
    u?: Float32Array | null; v?: Float32Array | null   // wind arrows, m/s
    area?: Float32Array | null                          // 1 inside an outlined area (the shocked box, the target region)
    mark?: [number, number] | null                      // [lat, lon] cross, e.g. the custom shock centre
    radius?: number                                     // degrees, circle around `mark`
    onpick?: (lat: number, lon: number) => void
  }
  let { values, ramp, title = '', u = null, v = null, area = null, mark = null, radius = 0, onpick }: Props = $props()
  let canvas: HTMLCanvasElement
  let w = $state(320)
  let lines: { outline: number[][][]; states: number[][][] } | null = null
  let hover = $state<{ x: number; y: number; text: string } | null>(null)
  const pad = 8
  const h = $derived(Math.round(((w - 2 * pad) * GRID.h) / (GRID.w * K)) + 2 * pad)
  const lon0 = GRID.lon0 - GRID.step / 2, lat1 = GRID.lat0 + (GRID.h - 0.5) * GRID.step
  const X = (lon: number) => pad + ((lon - lon0) / (GRID.w * GRID.step)) * (w - 2 * pad)
  const Y = (lat: number) => pad + ((lat1 - lat) / (GRID.h * GRID.step)) * (h - 2 * pad)

  function draw() {
    const c = canvas?.getContext('2d')
    if (!c) return
    const dpr = Math.min(devicePixelRatio, 2)
    canvas.width = w * dpr; canvas.height = h * dpr
    c.setTransform(dpr, 0, 0, dpr, 0, 0)
    c.fillStyle = '#eef4f3'; c.fillRect(0, 0, w, h)
    const cw = (w - 2 * pad) / GRID.w, ch = (h - 2 * pad) / GRID.h
    if (values) for (let j = 0; j < GRID.h; j++) for (let i = 0; i < GRID.w; i++) {
      const val = values[j * GRID.w + i]
      if (!isFinite(val)) continue
      c.fillStyle = css(ramp, val)
      c.fillRect(pad + i * cw, pad + (GRID.h - 1 - j) * ch, cw + 0.6, ch + 0.6)
    }
    if (area) {  // outline the cells of the area: edges where inside meets outside
      c.strokeStyle = '#07303a'; c.lineWidth = 1.6; c.beginPath()
      const at = (i: number, j: number) => i >= 0 && j >= 0 && i < GRID.w && j < GRID.h && area![j * GRID.w + i] > 0.5
      for (let j = 0; j < GRID.h; j++) for (let i = 0; i < GRID.w; i++) {
        if (!at(i, j)) continue
        const x = pad + i * cw, y = pad + (GRID.h - 1 - j) * ch
        if (!at(i - 1, j)) { c.moveTo(x, y); c.lineTo(x, y + ch) }
        if (!at(i + 1, j)) { c.moveTo(x + cw, y); c.lineTo(x + cw, y + ch) }
        if (!at(i, j + 1)) { c.moveTo(x, y); c.lineTo(x + cw, y) }
        if (!at(i, j - 1)) { c.moveTo(x, y + ch); c.lineTo(x + cw, y + ch) }
      }
      c.stroke()
    }
    if (lines) {
      c.lineJoin = 'round'
      c.strokeStyle = 'rgba(7,48,58,.35)'; c.lineWidth = 0.7
      for (const l of lines.states) { c.beginPath(); l.forEach(([lo, la], n) => (n ? c.lineTo(X(lo), Y(la)) : c.moveTo(X(lo), Y(la)))); c.stroke() }
      c.strokeStyle = '#07303a'; c.lineWidth = 1.2
      for (const r of lines.outline) { c.beginPath(); r.forEach(([lo, la], n) => (n ? c.lineTo(X(lo), Y(la)) : c.moveTo(X(lo), Y(la)))); c.closePath(); c.stroke() }
    }
    if (u && v) {  // one arrow per 2 cells, longest = 2 cells
      let m = 1e-6
      for (let n = 0; n < u.length; n++) m = Math.max(m, Math.hypot(u[n], v[n]))
      c.strokeStyle = 'rgba(7,48,58,.8)'; c.lineWidth = 1
      for (let j = 0; j < GRID.h; j += 2) for (let i = 0; i < GRID.w; i += 2) {
        const n = j * GRID.w + i, s = (1.9 * cw) / m
        const x0 = pad + (i + 0.5) * cw, y0 = pad + (GRID.h - 0.5 - j) * ch, dx = u[n] * s, dy = -v[n] * s
        if (Math.hypot(dx, dy) < 1.2) continue
        c.beginPath(); c.moveTo(x0, y0); c.lineTo(x0 + dx, y0 + dy)
        for (const a of [2.6, -2.6]) { c.moveTo(x0 + dx, y0 + dy); c.lineTo(x0 + dx + 0.3 * (dx * Math.cos(a) - dy * Math.sin(a)), y0 + dy + 0.3 * (dx * Math.sin(a) + dy * Math.cos(a))) }
        c.stroke()
      }
    }
    if (mark) {
      c.strokeStyle = '#c73a1d'; c.lineWidth = 2
      const [x, y] = [X(mark[1]), Y(mark[0])]
      c.beginPath(); c.moveTo(x - 7, y); c.lineTo(x + 7, y); c.moveTo(x, y - 7); c.lineTo(x, y + 7); c.stroke()
      if (radius > 0) { c.beginPath(); c.ellipse(x, y, radius * cw, radius * ch, 0, 0, 2 * Math.PI); c.stroke() }
    }
  }

  function cell(e: PointerEvent) {
    const r = canvas.getBoundingClientRect()
    const i = Math.floor(((e.clientX - r.left - pad) / (w - 2 * pad)) * GRID.w)
    const j = GRID.h - 1 - Math.floor(((e.clientY - r.top - pad) / (h - 2 * pad)) * GRID.h)
    return i >= 0 && j >= 0 && i < GRID.w && j < GRID.h ? { i, j, x: e.clientX - r.left, y: e.clientY - r.top } : null
  }
  function move(e: PointerEvent) {
    const q = cell(e)
    if (!q || !values) { hover = null; return }
    const lat = GRID.lat0 + q.j * GRID.step, lon = GRID.lon0 + q.i * GRID.step
    hover = { x: q.x, y: q.y, text: `${fmt(values[q.j * GRID.w + q.i], Math.abs(ramp.hi - ramp.lo) < 5 ? 2 : 1)} ${ramp.unit} · ${lat}°N ${lon}°E` }
  }
  function click(e: PointerEvent) {
    const q = cell(e)
    if (q && onpick) onpick(GRID.lat0 + q.j * GRID.step, GRID.lon0 + q.i * GRID.step)
  }

  onMount(() => { getOutline().then((l) => { lines = l; draw() }) })
  $effect(() => { values; ramp; u; v; area; mark; radius; w; h; draw() })
</script>

<figure class="gm" bind:clientWidth={w}>
  {#if title}<figcaption>{title}</figcaption>{/if}
  <div class="wrap">
    <canvas bind:this={canvas} style="width:{w}px;height:{h}px" class:pick={!!onpick} onpointermove={move}
      onpointerleave={() => (hover = null)} onpointerup={click} aria-label={title || 'Map of India'}></canvas>
    {#if hover}<div class="tip" style="left:{hover.x}px;top:{hover.y}px">{hover.text}</div>{/if}
  </div>
</figure>

<style>
  .gm { min-width: 0; }
  figcaption { font-size: .95rem; font-weight: 560; margin-bottom: 6px; }
  .wrap { position: relative; }
  canvas { display: block; touch-action: none; }
  canvas.pick { cursor: crosshair; }
  .tip { position: absolute; z-index: 4; pointer-events: none; transform: translate(12px, -50%); background: var(--ink); color: #fff; padding: 4px 8px; font-size: .9rem; font-weight: 560; white-space: nowrap; }
</style>
