// Map frame shared with scripts/bake_web_map.py (BBOX). World units: x east, y up, z south, 10 degrees = 1 unit.
export const BBOX = [64, 4, 102, 40] as const
export const K = Math.cos((22 * Math.PI) / 180)
export const SIZE = { w: ((BBOX[2] - BBOX[0]) * K) / 10, h: (BBOX[3] - BBOX[1]) / 10 }
export const RELIEF = 0.17

export const toWorld = (lon: number, lat: number): [number, number] => [((lon - 83) * K) / 10, (22 - lat) / 10]
export const toLonLat = (x: number, z: number): [number, number] => [83 + (x * 10) / K, 22 - z * 10]
export const toUv = (lon: number, lat: number): [number, number] => [
  (lon - BBOX[0]) / (BBOX[2] - BBOX[0]),
  (BBOX[3] - lat) / (BBOX[3] - BBOX[1]),
]

// The kit's 1 degree grid (team/CONTRACT.md D10), cell centres, south row first: the twin and the observed fields share it
export const GRID = { w: 36, h: 32, lon0: 65.5, lat0: 6.5, step: 1 }
