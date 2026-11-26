<script lang="ts">
  import Spinner from './Spinner.svelte'
  import { api, fmt } from '../lib/api'
  import { body, run } from '../lib/run.svelte'
  // Feed the city tools from the twin: the wettest forecast day in Bengaluru's 1° cell, Multiverse timeline.
  let { onuse }: { onuse: (mm: number) => void } = $props()
  let got = $state<{ mm: number; day: number } | null>(null), err = $state(''), busy = $state(false)
  async function use() {
    if (!run.date) { err = 'Pick a start day on the Twin page first.'; return }
    busy = true; err = ''
    try {
      const r = await api('city/rain', body())
      const f = r.multi.slice(3)
      const day = f.indexOf(Math.max(...f))
      got = { mm: Math.max(10, Math.round(f[day] / 10) * 10), day: day + 1 }
      onuse(got.mm)
    } catch (e) { err = (e as Error).message }
    busy = false
  }
</script>

<div class="tr">
  <button class="btn line small" onclick={use} disabled={busy}>{#if busy}<Spinner label="Reading the twin…" />{:else}Use the twin's Bengaluru rain{/if}</button>
  {#if got}<p class="hint">Multiverse, wettest forecast day (+{got.day}): {fmt(got.mm)} mm in the 1° cell. A city storm is usually heavier; scale it with the slider.</p>{/if}
  {#if err}<p class="hint">{err}</p>{/if}
</div>

<style>
  .tr { display: grid; gap: 6px; }
  .tr .btn { justify-self: start; }
</style>
