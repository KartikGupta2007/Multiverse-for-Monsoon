<script lang="ts">
  let { items }: { items: { label: string; value: string; note?: string; tone?: 'bad' | 'good' }[] } = $props()
</script>

<dl class="kpis">
  {#each items as k}
    <div class={k.tone}><dt>{k.label}</dt><dd>{k.value}</dd>{#if k.note}<p>{k.note}</p>{/if}</div>
  {/each}
</dl>

<style>
  .kpis { display: grid; grid-template-columns: 1fr 1fr; gap: 1px; background: var(--line); border: 1px solid var(--line); }
  div { background: #fff; padding: 12px 14px; }
  dt { font-size: .95rem; color: var(--ink-2); line-height: 1.25; }
  dd { font-size: 1.6rem; font-weight: 640; letter-spacing: -0.015em; line-height: 1.2; margin-top: 2px; }
  p { font-size: .9rem; color: var(--ink-2); line-height: 1.3; }
  .bad dd { color: var(--vermilion); }
  .good dd { color: var(--leaf); }
</style>
