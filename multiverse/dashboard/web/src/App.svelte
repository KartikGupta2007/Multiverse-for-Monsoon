<script lang="ts">
  import Nav from './ui/Nav.svelte'
  import type { Component } from 'svelte'

  const pages: Record<string, () => Promise<{ default: Component }>> = {
    '': () => import('./pages/Landing.svelte'),
    twin: () => import('./pages/Twin.svelte'),
    observed: () => import('./pages/National.svelte'),
    impact: () => import('./pages/Impact.svelte'),
    city: () => import('./pages/City.svelte'),
    checks: () => import('./pages/Checks.svelte'),
    flood: () => import('./pages/Flood.svelte'),
    lab: () => import('./pages/Lab.svelte'),
    smoke: () => import('./pages/Smoke.svelte'),
    risk: () => import('./pages/Risk.svelte'),
    past: () => import('./pages/Past.svelte'),
  }
  const read = () => { const k = location.hash.replace(/^#\/?/, '').split('?')[0]; return k in pages ? k : '' }
  let route = $state(read())
  const titles: Record<string, string> = { twin: 'Twin', observed: 'Observed', impact: 'Impact', city: 'City zoom', checks: 'Science checks',
    flood: 'Flood', lab: 'Decision lab', smoke: 'Smoke', risk: 'Risk', past: 'Past' }
  $effect(() => { document.title = route ? `${titles[route]} | Multiverse of Monsoon` : 'Multiverse of Monsoon' })
</script>

<svelte:window onhashchange={() => { const r = read(); if (r !== route) { route = r; scrollTo(0, 0) } }} />

<Nav {route} />
{#key route}
  {#await pages[route]() then page}
    <page.default />
  {:catch e}
    {console.error(e), ""}
    <p style="padding:120px 24px">This page did not load. Check the connection and reload.</p>
  {/await}
{/key}
