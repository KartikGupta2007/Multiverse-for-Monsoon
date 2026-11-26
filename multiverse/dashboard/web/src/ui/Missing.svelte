<script lang="ts">
  import { Missing } from '../lib/api'
  let { error, what }: { error: unknown; what: string } = $props()
  const msg = $derived(error instanceof Error ? error.message : String(error))
  const gone = $derived(error instanceof Missing)
  // the engines name the command after "Run:" / "Build it:" / "Start it:"; show it on its own line so it can be copied
  const cut = $derived(msg.match(/^(.*?)(?:Run:|Run `|Build it: `?|Start it:|Train it:)\s*(.*?)`?\.?$/s))
</script>

{#if gone}
  <div class="missing">
    <p><strong>{what} needs data that is not on this machine.</strong></p>
    <p>{cut ? cut[1] : msg}</p>
    {#if cut}<code>{cut[2]}</code>{/if}
  </div>
{:else}
  <p class="err" role="alert">{msg}</p>
{/if}

<style>
  .missing { background: #eaf3f3; padding: 16px 18px; display: grid; gap: 8px; line-height: 1.42; }
  .missing p + p { color: var(--ink-2); overflow-wrap: anywhere; }
  code { font: 500 .88rem/1.4 ui-monospace, 'Cascadia Mono', monospace; background: #fff; padding: 8px 10px; overflow-wrap: anywhere; user-select: all; }
</style>
