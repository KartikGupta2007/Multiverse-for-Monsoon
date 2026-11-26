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

/** Lakes and drains from the twin's own city layers. */
export function addCityLines(map: MLMap, v: { lakes: any; drains: any }) {
  setGeo(map, 'lakes', v.lakes); setGeo(map, 'drains', v.drains)
  const before = firstSymbol(map)
  if (!map.getLayer('lakes')) map.addLayer({ id: 'lakes', type: 'fill', source: 'lakes', paint: { 'fill-color': '#5cbcc0', 'fill-opacity': 0.55 } }, before)
  if (!map.getLayer('drains')) map.addLayer({ id: 'drains', type: 'line', source: 'drains', paint: { 'line-color': '#1f8aa0', 'line-width': ['interpolate', ['linear'], ['zoom'], 10, 0.6, 15, 2.5], 'line-opacity': 0.7 } }, before)
}
