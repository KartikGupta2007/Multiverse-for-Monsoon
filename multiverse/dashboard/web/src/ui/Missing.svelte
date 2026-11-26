<script lang="ts">
  import { Missing } from '../lib/api'
  let { error, what }: { error: unknown; what: string } = $props()
  const msg = $derived(error instanceof Error ? error.message : String(error))
  const gone = $derived(error instanceof Missing)
</script>

{#if gone}
  <div class="missing">
    <p><strong>{what} is not available right now.</strong></p>
    <p>{msg}</p>
  </div>
{:else}
  <p class="err" role="alert">{msg}</p>
{/if}

<style>
  .missing { background: #eaf3f3; padding: 16px 18px; display: grid; gap: 8px; line-height: 1.42; }
  .missing p + p { color: var(--ink-2); overflow-wrap: anywhere; }
</style>
