<script lang="ts">
  import { INDIA_PATH } from '../lib/logo'
  let { route }: { route: string } = $props()
  const links = [['twin', 'Twin'], ['observed', 'Observed'], ['impact', 'Impact'], ['city', 'City zoom'], ['checks', 'Checks'], ['validation', 'Validation']]
  const tools = [['flood', 'Flood'], ['lab', 'Decision lab'], ['smoke', 'Smoke'], ['risk', 'Risk'], ['past', 'Past']]
  let open = $state(false)
  let more = $state(false)
  const inTools = $derived(tools.some(([k]) => k === route))
  let scrolled = $state(false)
</script>

<svelte:window onscroll={() => (scrolled = scrollY > 80)} onkeydown={(e) => e.key === 'Escape' && (open = more = false)}
  onclick={(e) => { if (more && !(e.target as HTMLElement).closest('.more')) more = false }} />

<header class:solid={route !== '' || scrolled || open}>
  <a class="brand" href="#/" onclick={() => { open = false; if (route === '') scrollTo({ top: 0 }) }}>
    <svg viewBox="6 2 54 62" width="26" height="30" aria-hidden="true"><path d={INDIA_PATH} fill="currentColor" /></svg>
    Multiverse of Monsoon
  </a>
  <button class="menu" aria-expanded={open} aria-controls="links" onclick={() => (open = !open)}>{open ? 'Close' : 'Menu'}</button>
  <nav id="links" class:open aria-label="Tools">
    {#each links as [k, t]}
      <a href="#/{k}" aria-current={route === k ? 'page' : undefined} onclick={() => (open = false)}>{t}</a>
    {/each}
    <div class="more" class:on={inTools}>
      <button aria-expanded={more} aria-controls="tools" onclick={() => (more = !more)}>Tools</button>
      <div id="tools" class:show={more}>
        {#each tools as [k, t]}
          <a href="#/{k}" aria-current={route === k ? 'page' : undefined} onclick={() => { open = false; more = false }}>{t}</a>
        {/each}
      </div>
    </div>
  </nav>
</header>

<style>
  header { position: fixed; inset: 0 0 auto; z-index: 50; height: var(--nav); display: flex; align-items: center; justify-content: space-between; padding: 0 var(--gut); transition: background-color .25s; }
  header.solid { background: #fff; }
  .brand { display: flex; align-items: center; gap: 12px; font-weight: 640; font-size: 1.15rem; text-decoration: none; letter-spacing: -0.01em; min-height: 44px; }
  .brand svg { color: var(--sea); }
  nav { display: flex; height: 100%; }
  nav a { display: flex; align-items: center; padding: 0 16px; font-weight: 520; text-decoration: none; position: relative; }
  nav a::after { content: ''; position: absolute; left: 16px; right: 16px; bottom: 0; height: 4px; background: var(--marigold); transform: scaleX(0); transform-origin: left; transition: transform .25s cubic-bezier(.2, .8, .2, 1); }
  nav a:hover::after, nav a[aria-current]::after { transform: scaleX(1); }
  .more { position: relative; display: flex; }
  .more > button { display: flex; align-items: center; gap: 6px; padding: 0 16px; border: 0; background: none; font-weight: 520; cursor: pointer; position: relative; }
  .more > button::before { content: ''; order: 2; width: 6px; height: 6px; border-right: 1.5px solid; border-bottom: 1.5px solid; transform: rotate(45deg) translateY(-2px); }
  .more.on > button::after { content: ''; position: absolute; left: 16px; right: 16px; bottom: 0; height: 4px; background: var(--marigold); }
  .more > div { position: absolute; top: 100%; right: 0; min-width: 200px; background: #fff; border: 1px solid var(--line); display: none; flex-direction: column; }
  .more > div.show { display: flex; }
  .more > div a { min-height: 46px; padding: 0 18px; border-bottom: 1px solid var(--line); }
  .more > div a::after { left: 0; right: auto; top: 0; bottom: 0; width: 4px; height: auto; transform: scaleY(0); }
  .more > div a:hover::after, .more > div a[aria-current]::after { transform: scaleY(1); }
  .menu { display: none; min-height: 44px; padding: 0 12px; border: 0; background: none; font-weight: 600; cursor: pointer; }
  @media (max-width: 900px) {
    .menu { display: block; }
    nav { position: fixed; inset: var(--nav) 0 0; height: auto; background: #fff; flex-direction: column; padding: 16px var(--gut); display: none; }
    nav.open { display: flex; }
    nav a { min-height: 56px; padding: 0; font-size: 1.4rem; border-bottom: 1px solid var(--line); }
    nav a::after { left: 0; }
    .more { flex-direction: column; }
    .more > button { display: none; }
    .more > div { position: static; display: flex; border: 0; min-width: 0; }
    .more > div a { min-height: 56px; padding: 0; }
  }
</style>
