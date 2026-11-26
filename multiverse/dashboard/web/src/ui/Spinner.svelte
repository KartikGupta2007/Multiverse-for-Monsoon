<script lang="ts">
  // Small spinning ring with an optional label: shown wherever the dashboard waits for the model or an engine.
  let { label = '', size = 16 }: { label?: string; size?: number } = $props()
</script>

<span class="sp" role="status" aria-live="polite">
  <span class="ring" style="width:{size}px;height:{size}px" aria-hidden="true"></span>
  {#if label}<span>{label}</span>{/if}
</span>

<style>
  .sp { display: inline-flex; align-items: center; gap: 10px; }
  .ring { flex: none; border: 2.5px solid currentColor; border-right-color: transparent; border-radius: 50%;
    opacity: .85; animation: spin .75s linear infinite; }
  @keyframes spin { to { transform: rotate(360deg); } }
  @media (prefers-reduced-motion: reduce) { .ring { animation-duration: 2.5s; } }
</style>
