<script lang="ts">
  import { onMount } from 'svelte'
  import * as maplibregl from 'maplibre-gl'
  import 'maplibre-gl/dist/maplibre-gl.css'
  // MapLibre 6 loads its worker from a separate file; let Vite emit it, or the built site gets a 404 and no map
  import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
  maplibregl.setWorkerUrl(workerUrl)

  let { onready, center = [77.6, 12.97], zoom = 10.6, pitch = 45, bounds }: {
    onready: (m: maplibregl.Map) => void; center?: [number, number]; zoom?: number; pitch?: number; bounds?: [number, number, number, number]
  } = $props()
  let el: HTMLDivElement
  let offline = $state(false)

  // Light basemap without the provider's boundary lines; our own data carries the meaning.
  const STYLE = 'https://tiles.openfreemap.org/styles/positron'
  const BLANK: maplibregl.StyleSpecification = { version: 8, sources: {}, layers: [{ id: 'bg', type: 'background', paint: { 'background-color': '#eef3f1' } }], glyphs: 'https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf' }

  onMount(() => {
    let map: maplibregl.Map
    const make = (style: string | maplibregl.StyleSpecification) => {
      map = new maplibregl.Map({ container: el, style, center, zoom, pitch, maxPitch: 70, attributionControl: { compact: true }, ...(bounds ? { maxBounds: [[bounds[0] - 1, bounds[1] - 1], [bounds[2] + 1, bounds[3] + 1]] } : {}) })
      map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), 'bottom-right')
      map.addControl(new maplibregl.ScaleControl({}), 'bottom-left')
      map.once('load', () => {
        if (typeof style === 'string') {
          for (const l of map.getStyle().layers) if (/boundary|admin/.test(l.id)) map.setLayoutProperty(l.id, 'visibility', 'none')
          if (map.getSource('openmaptiles') && !map.getLayer('b3d')) map.addLayer({
            id: 'b3d', type: 'fill-extrusion', source: 'openmaptiles', 'source-layer': 'building', minzoom: 13,
            paint: { 'fill-extrusion-color': '#e4e1da', 'fill-extrusion-height': ['coalesce', ['get', 'render_height'], 6], 'fill-extrusion-base': ['coalesce', ['get', 'render_min_height'], 0], 'fill-extrusion-opacity': 0.85 },
          })
        }
        onready(map)
      })
    }
    // a venue without internet still gets the engine layers on a plain ground
    fetch(STYLE, { signal: AbortSignal.timeout(4000) }).then((r) => { if (!r.ok) throw 0; make(STYLE) }).catch(() => { offline = true; make(BLANK) })
    return () => map?.remove()
  })
</script>

<div class="map" bind:this={el}></div>
{#if offline}<p class="off">Street map offline. Engine layers still draw.</p>{/if}

<style>
  .map { position: absolute; inset: 0; }
  .off { position: absolute; top: 12px; left: 12px; z-index: 2; background: #fff; padding: 6px 10px; font-size: .95rem; }
  :global(.maplibregl-ctrl-group) { border-radius: 0 !important; box-shadow: none !important; border: 1px solid var(--line); }
  :global(.maplibregl-ctrl-group button) { width: 36px !important; height: 36px !important; }
  :global(.maplibregl-popup-content) { border-radius: 0 !important; padding: 12px 14px !important; font: 400 1rem/1.4 var(--font); box-shadow: 0 6px 22px rgba(7, 48, 58, .18) !important; }
  :global(.maplibregl-ctrl-attrib) { font: .78rem var(--font); }
  :global(.maplibregl-ctrl-scale) { border-radius: 0; font: .8rem var(--font); }
</style>
