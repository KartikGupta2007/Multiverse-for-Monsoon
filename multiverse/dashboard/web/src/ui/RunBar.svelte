<script lang="ts">
  import { longDate } from '../lib/api'
  import { run } from '../lib/run.svelte'
  // The run every twin page shares: where it comes from, and where to change it.
  let { describe = '' }: { describe?: string } = $props()
  const SHOCKS: Record<string, string> = { warm_bay: 'Warm Bay of Bengal', weak_arabian_wind: 'Weaker Arabian Sea wind', zero: 'Zero shock', custom: 'Custom shock' }
</script>

<div class="runbar">
  <span class="k">Run</span>
  <span>{run.date ? longDate(run.date) : 'no start day yet'}, {run.steps} days</span>
  <span class="k">Shock</span>
  <span>{describe || (run.text ? `“${run.text}”` : (run.shock?.name ? SHOCKS[run.shock.name] ?? run.shock.name.replace(/_/g, ' ') : 'none'))}</span>
  <a href="#/twin">Change on the Twin page</a>
</div>

<style>
  .runbar { display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px 14px; padding: 12px 16px; background: #eaf3f3; border-left: 4px solid var(--sea); }
  .k { font-size: .85rem; font-weight: 620; letter-spacing: .04em; text-transform: uppercase; color: var(--ink-2); }
  a { margin-left: auto; font-weight: 560; }
</style>
