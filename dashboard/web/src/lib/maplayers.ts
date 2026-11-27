import type { Map as MLMap, GeoJSONSource, ImageSource } from 'maplibre-gl'

export interface Raster { url: string; coordinates: [number, number][]; lo: number; hi: number; colors: string[] }

/** Add or replace an engine raster (PNG data URL) under the labels. */
export function setImage(map: MLMap, id: string, r: Raster | null, opacity = 0.9) {
  const src = map.getSource(id) as ImageSource | undefined
  if (!r) { if (map.getLayer(id)) map.setLayoutProperty(id, 'visibility', 'none'); return }
  const coords = r.coordinates as [[number, number], [number, number], [number, number], [number, number]]
  if (src) src.updateImage({ url: r.url, coordinates: coords })
  else map.addSource(id, { type: 'image', url: r.url, coordinates: coords })
  if (!map.getLayer(id)) map.addLayer({ id, type: 'raster', source: id, paint: { 'raster-opacity': opacity, 'raster-fade-duration': 0, 'raster-resampling': 'linear' } }, id === 'pm' ? undefined : firstSymbol(map))
  map.setLayoutProperty(id, 'visibility', 'visible')
}

export function setGeo(map: MLMap, id: string, data: GeoJSON.GeoJSON) {
  const s = map.getSource(id) as GeoJSONSource | undefined
  if (s) s.setData(data as any); else map.addSource(id, { type: 'geojson', data: data as any })
}

export function firstSymbol(map: MLMap) {
  return map.getStyle().layers.find((l) => l.type === 'symbol')?.id
}

// Drain width on screen grows gently with the mapped channel width (1-12 m: factor 1.0-1.74), so narrow drains read
// as narrow while every drain stays visible on a tilted map; a white casing lifts them off any basemap or flood raster.
const DRAIN_W: any = ['+', 0.7, ['*', 0.3, ['sqrt', ['min', ['max', ['coalesce', ['to-number', ['get', 'width_m']], 2], 1], 12]]]]
const byZoom = (a: number, b: number, c: number): any =>
  ['interpolate', ['linear'], ['zoom'], 10, ['*', a, DRAIN_W], 13, ['*', b, DRAIN_W], 16, ['*', c, DRAIN_W]]
// drains are grey context lines: blue is kept for flood water, so a dry run never looks flooded
export const WATER = { lake: '#2c9db3', lakeEdge: '#0b5c6b', drain: '#8796a0' }

/** Lakes and drains from the twin's own city layers, drawn to read at a glance over the flood rasters. */
export function addCityLines(map: MLMap, v: { lakes: any; drains: any }) {
  setGeo(map, 'lakes', v.lakes); setGeo(map, 'drains', v.drains)
  const before = firstSymbol(map)
  const add = (l: any) => { if (!map.getLayer(l.id)) map.addLayer(l, before) }
  add({ id: 'lakes', type: 'fill', source: 'lakes', paint: { 'fill-color': WATER.lake, 'fill-opacity': 0.62 } })
  add({ id: 'lakes-line', type: 'line', source: 'lakes', paint: { 'line-color': WATER.lakeEdge, 'line-width': ['interpolate', ['linear'], ['zoom'], 10, 0.6, 14, 1.6] } })
  add({ id: 'drains-casing', type: 'line', source: 'drains', layout: { 'line-cap': 'round', 'line-join': 'round' },
    paint: { 'line-color': '#ffffff', 'line-width': byZoom(2.2, 3.4, 6), 'line-opacity': 0.8 } })
  add({ id: 'drains', type: 'line', source: 'drains', layout: { 'line-cap': 'round', 'line-join': 'round' },
    paint: { 'line-color': WATER.drain, 'line-width': byZoom(1.0, 1.8, 3.6) } })
}
