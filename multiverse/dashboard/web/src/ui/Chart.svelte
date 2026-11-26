<script lang="ts">
  // Small SVG chart: bars and/or lines over a shared x, one hover read-out. No library needed for this size.
  interface Series { name: string; values: (number | null)[]; color: string; kind?: 'line' | 'bar'; dash?: boolean }
  let { x, series, unit = '', height = 220, xfmt = (v: any) => String(v) }: { x: any[]; series: Series[]; unit?: string; height?: number; xfmt?: (v: any) => string } = $props()
  let w = $state(360)
  let hover = $state<number | null>(null)
  const pad = { l: 40, r: 10, t: 12, b: 26 }
  const vals = $derived(series.flatMap((s) => s.values.filter((v): v is number => v != null && isFinite(v))))
  const hi = $derived(nice(Math.max(1e-9, ...vals)))
  const lo = $derived(Math.min(...vals, 0) < 0 ? -nice(-Math.min(...vals)) : 0)  // negative values get their own range
  const n = $derived(x.length)
  const bw = $derived((w - pad.l - pad.r) / Math.max(n, 1))
  const X = (i: number) => pad.l + bw * (i + 0.5)
  const Y = (v: number) => height - pad.b - ((v - lo) / (hi - lo)) * (height - pad.t - pad.b)
  function nice(v: number) { const p = Math.pow(10, Math.floor(Math.log10(v))); return [1, 1.5, 2, 2.5, 3, 5, 7.5, 10].map((k) => k * p).find((k) => k >= v)! }
  const ticks = $derived(lo < 0 ? [lo, 0, hi] : [0, hi / 2, hi])
  const path = (s: Series) => s.values.map((v, i) => (v == null ? '' : `${i && s.values[i - 1] != null ? 'L' : 'M'}${X(i)},${Y(v)}`)).join('')
  const every = $derived(Math.max(1, Math.ceil(n / Math.max(2, Math.floor((w - pad.l) / 70)))))
  function move(e: PointerEvent) {
    const r = (e.currentTarget as SVGElement).getBoundingClientRect()
    const i = Math.floor((e.clientX - r.left - pad.l) / bw); hover = i >= 0 && i < n ? i : null
  }
</script>

<div class="chart" bind:clientWidth={w}>
  {#if unit}<p class="unit">{unit}</p>{/if}
  <svg width={w} {height} role="img" aria-label={series.map((s) => s.name).join(', ')} onpointermove={move} onpointerleave={() => (hover = null)}>
    {#each ticks as t}
      <line x1={pad.l} x2={w - pad.r} y1={Y(t)} y2={Y(t)} stroke="#d7e4e6" />
      <text x={pad.l - 6} y={Y(t) + 4} text-anchor="end">{+t.toFixed(1)}</text>
    {/each}
    {#each x as v, i}{#if i % every === 0}<text x={X(i)} y={height - 6} text-anchor="middle">{xfmt(v)}</text>{/if}{/each}
    {#if hover != null}<rect x={pad.l + bw * hover} y={pad.t} width={bw} height={height - pad.t - pad.b} fill="#eaf3f3" />{/if}
    {#each series.filter((s) => s.kind === 'bar') as s}
      {#each s.values as v, i}{#if v != null}<rect x={X(i) - bw * 0.36} y={Math.min(Y(v), Y(0))} width={bw * 0.72} height={Math.abs(Y(0) - Y(v))} fill={s.color} />{/if}{/each}
    {/each}
    {#each series.filter((s) => s.kind !== 'bar') as s}
      <path d={path(s)} fill="none" stroke={s.color} stroke-width="2.25" stroke-dasharray={s.dash ? '5 4' : undefined} />
    {/each}
  </svg>
  <div class="read">
    {#if hover != null}<b>{xfmt(x[hover])}</b>{/if}
    {#each series as s}<span><i style="background:{s.color}"></i>{s.name}{#if hover != null}: <b>{s.values[hover] == null ? 'no data' : `${s.values[hover]} ${unit}`}</b>{/if}</span>{/each}
  </div>
</div>

<style>
  .chart { width: 100%; }
  .unit { margin: 0 0 2px; font-size: .85rem; color: #557178; }
  svg { display: block; touch-action: pan-y; }
  text { font: 12px var(--font); fill: #557178; }
  .read { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: .95rem; margin-top: 6px; min-height: 1.5em; }
  i { display: inline-block; width: 12px; height: 3px; margin-right: 6px; vertical-align: middle; }
</style>
