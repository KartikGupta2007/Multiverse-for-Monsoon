<script lang="ts">
  import Nav from './ui/Nav.svelte'
  import Spinner from './ui/Spinner.svelte'
  import { busy } from './lib/busy.svelte'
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
    validation: () => import('./pages/Validation.svelte'),
  }
  const read = () => { const k = location.hash.replace(/^#\/?/, '').split('?')[0]; return k in pages ? k : '' }
  let route = $state(read())
  const titles: Record<string, string> = { twin: 'Twin', observed: 'Observed', impact: 'Impact', city: 'City zoom', checks: 'Science checks',
    flood: 'Flood', lab: 'Decision lab', smoke: 'Smoke', risk: 'Risk', past: 'Past', validation: 'Validation' }
  $effect(() => { document.title = route ? `${titles[route]} | Multiverse of Monsoon` : 'Multiverse of Monsoon' })
</script>

<svelte:window onhashchange={() => { const r = read(); if (r !== route) { route = r; scrollTo(0, 0) } }} />

<Nav {route} />
{#if busy.n > 0}
  <!-- global activity: any live call to the model or an engine -->
  <div class="topbar" aria-hidden="true"></div>
  <div class="working"><Spinner label="Working…" /></div>
{/if}
{#key route}
  {#await pages[route]()}
    <p class="loading"><Spinner label="Loading the page…" size={20} /></p>
  {:then page}
    <page.default />
  {:catch e}
    {console.error(e), ""}
    <p style="padding:120px 24px">This page did not load. Check the connection and reload.</p>
  {/await}
{/key}

<style>
  .topbar { position: fixed; top: 0; left: 0; right: 0; height: 3px; z-index: 1000; overflow: hidden; background: #f6d58a55; }
  .topbar::after { content: ''; position: absolute; inset: 0 auto 0 0; width: 35%; background: var(--marigold, #f2a516);
    animation: slide 1.1s ease-in-out infinite; }
  @keyframes slide { from { transform: translateX(-100%); } to { transform: translateX(300%); } }
  .working { position: fixed; right: 18px; bottom: 18px; z-index: 1000; padding: 10px 16px; background: #0b2e37; color: #fff;
    font-weight: 560; box-shadow: 0 4px 18px #0003; }
  .loading { padding: 140px 24px; display: flex; justify-content: center; color: var(--ink-2, #3d5a61); }
  @media (prefers-reduced-motion: reduce) { .topbar::after { animation-duration: 3s; } }
</style>
