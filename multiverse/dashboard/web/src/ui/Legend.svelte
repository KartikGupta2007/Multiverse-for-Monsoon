<script lang="ts">
  import { gradient, norm, type Ramp } from '../lib/ramps'
  let { ramp, title }: { ramp: Ramp; title: string } = $props()
</script>

<div class="legend">
  <p class="label">{title}{ramp.unit ? `, ${ramp.unit}` : ''}</p>
  <div class="bar" style="background:{gradient(ramp.stops)}"></div>
  <div class="t">{#each ramp.ticks as v}<span style="left:{norm(ramp, v) * 100}%">{v}</span>{/each}</div>
</div>

<style>
  .legend { width: min(300px, 70vw); }
  .bar { height: 12px; margin-top: 6px; }
  .t { position: relative; height: 18px; font-size: .88rem; margin-top: 4px; }
  .t span { position: absolute; transform: translateX(-50%); line-height: 1.1; }
  .t span:first-child { transform: none; }
  .t span:last-child { transform: translateX(-100%); }
</style>
