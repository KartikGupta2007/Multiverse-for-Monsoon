<script lang="ts">
  // How full Bengaluru's lakes already are before the storm: a small tank whose water level is the fill.
  let { value, label }: { value: number | null | undefined; label: string } = $props()
  const pct = $derived(value == null || !isFinite(value) ? null : Math.round(Math.min(1, Math.max(0, value)) * 100))
</script>

<div class="g" role="meter" aria-valuemin="0" aria-valuemax="100" aria-valuenow={pct ?? 0} aria-label="{label}: {pct ?? 'no data'} percent full">
  <div class="tank" aria-hidden="true"><i style="height:{pct ?? 0}%"></i></div>
  <div class="t">
    <span>{label}</span>
    <b>{pct == null ? 'no data' : `${pct} % full`}</b>
  </div>
</div>

<style>
  .g { display: flex; align-items: center; gap: 12px; }
  .tank { position: relative; width: 30px; height: 40px; border: 2px solid var(--sea-deep); border-top-width: 0; background: #fff; overflow: hidden; flex: none; }
  .tank i { position: absolute; left: 0; right: 0; bottom: 0; background: linear-gradient(180deg, #4fb4c6, #0d58a6); transition: height .6s cubic-bezier(.2, .8, .2, 1); }
  .tank i::before { content: ''; position: absolute; left: 0; right: 0; top: 0; height: 2px; background: #bfe9f0; }
  .t { display: grid; line-height: 1.2; }
  .t span { color: var(--ink-2); font-size: .95rem; }
  .t b { font-size: 1.25rem; font-weight: 640; }
</style>
