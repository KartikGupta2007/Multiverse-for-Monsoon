<script lang="ts">
  interface Props { label: string; value: number; min: number; max: number; step?: number; unit?: string; ticks?: number[]; format?: (v: number) => string; tickFormat?: (v: number) => string; hint?: string; onchange?: (v: number) => void }
  // tickFormat: for sliders whose value is an index (e.g. a frame number), so the axis shows what the label shows
  let { label, value = $bindable(), min, max, step = 1, unit = '', ticks, format, tickFormat, hint, onchange }: Props = $props()
  const id = $props.id()
  const at = (v: number) => ((v - min) / (max - min)) * 100
  const zero = $derived(min < 0 ? at(0) : 0)
  const marks = $derived(ticks ?? [min, max])
  const show = $derived(format ? format(value) : `${value.toLocaleString('en-IN', { maximumFractionDigits: 2 })}${unit ? ' ' + unit : ''}`)
</script>

<div class="slider">
  <div class="top"><label for={id}>{label}</label><output for={id}>{show}</output></div>
  <input {id} type="range" {min} {max} {step} bind:value aria-valuetext={show} onchange={() => onchange?.(value)}
    style="--a:{Math.min(zero, at(value))}%;--b:{Math.max(zero, at(value))}%" />
  <div class="ticks" aria-hidden="true">{#each marks as m}<span style="left:{at(m)}%">{tickFormat ? tickFormat(m) : m.toLocaleString('en-IN')}</span>{/each}</div>
  {#if hint}<p class="hint">{hint}</p>{/if}
</div>

<style>
  .top { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; }
  output { font-weight: 620; white-space: nowrap; }
  input { appearance: none; width: 100%; height: 34px; margin: 2px 0 0; background: none; cursor: grab; display: block; }
  input:active { cursor: grabbing; }
  input::-webkit-slider-runnable-track { height: 6px; background: linear-gradient(90deg, #cfdfe1 var(--a), var(--sea) var(--a), var(--sea) var(--b), #cfdfe1 var(--b)); }
  input::-moz-range-track { height: 6px; background: linear-gradient(90deg, #cfdfe1 var(--a), var(--sea) var(--a), var(--sea) var(--b), #cfdfe1 var(--b)); }
  input::-webkit-slider-thumb { appearance: none; width: 14px; height: 28px; margin-top: -11px; background: var(--ink); border: 0; transition: background-color .15s; }
  input::-moz-range-thumb { width: 14px; height: 28px; background: var(--ink); border: 0; border-radius: 0; transition: background-color .15s; }
  input:hover::-webkit-slider-thumb, input:active::-webkit-slider-thumb { background: var(--marigold); }
  input:hover::-moz-range-thumb, input:active::-moz-range-thumb { background: var(--marigold); }
  .ticks { position: relative; height: 18px; margin: 0 7px; font-size: .84rem; color: var(--ink-2); }
  .ticks span { position: absolute; transform: translateX(-50%); white-space: nowrap; line-height: 1; }
  .ticks span:first-child { transform: translateX(-7px); }
  .ticks span:last-child:not(:first-child) { transform: translateX(calc(-100% + 7px)); }
  .hint { margin-top: 6px; }
</style>
