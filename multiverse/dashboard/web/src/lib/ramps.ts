export type Stop = [number, string]
export interface Ramp { lo: number; hi: number; gamma: number; unit: string; stops: Stop[]; ticks: number[] }

// One ramp per meaning, used on the map, in legends and in charts.
export const RAMPS: Record<string, Ramp> = {
  rain: {
    lo: 0, hi: 120, gamma: 0.5, unit: 'mm/day', ticks: [0, 5, 20, 50, 120],
    stops: [[0, '#eef4ef'], [0.14, '#cfe9dc'], [0.32, '#7fcfc4'], [0.52, '#2b9fb5'], [0.74, '#1b62a5'], [1, '#33247d']],
  },
  tmax: {
    lo: 10, hi: 50, gamma: 1, unit: '°C', ticks: [10, 20, 30, 40, 50],
    stops: [[0, '#2f7f8f'], [0.3, '#9ecb9a'], [0.5, '#f6dc7a'], [0.7, '#f3a12b'], [0.85, '#dd5a24'], [1, '#8f1d2c']],
  },
  tmin: {
    lo: -5, hi: 30, gamma: 1, unit: '°C', ticks: [-5, 5, 15, 25, 30],
    stops: [[0, '#39407f'], [0.25, '#3f86ac'], [0.5, '#92cdbf'], [0.75, '#f2dd8b'], [1, '#e58a2f']],
  },
  spread: {
    lo: 0, hi: 12, gamma: 0.6, unit: '', ticks: [0, 3, 6, 12],
    stops: [[0, '#f2f5ee'], [0.5, '#f3c45c'], [1, '#b5361f']],
  },
  delta: {
    lo: -10, hi: 10, gamma: 1, unit: '', ticks: [-10, 0, 10],
    stops: [[0, '#0d5f86'], [0.25, '#7fc0cf'], [0.5, '#f4f6f2'], [0.75, '#f0a35c'], [1, '#b5361f']],
  },
}

const rgb = (h: string) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16))

export function norm(r: Ramp, v: number) {
  return Math.pow(Math.min(1, Math.max(0, (v - r.lo) / (r.hi - r.lo))), r.gamma)
}

export function colorAt(stops: Stop[], t: number): [number, number, number] {
  let i = 1
  while (i < stops.length - 1 && t > stops[i][0]) i++
  const [a, ca] = stops[i - 1], [b, cb] = stops[i]
  const f = Math.min(1, Math.max(0, (t - a) / (b - a)))
  const x = rgb(ca), y = rgb(cb)
  return [0, 1, 2].map((k) => Math.round(x[k] + (y[k] - x[k]) * f)) as [number, number, number]
}

export const css = (r: Ramp, v: number) => `rgb(${colorAt(r.stops, norm(r, v)).join(' ')})`
export const gradient = (stops: Stop[]) => `linear-gradient(90deg, ${stops.map(([t, c]) => `${c} ${t * 100}%`).join(', ')})`

// CPCB PM2.5 bands (24 h, µg/m³): upper bound, label, official colour
export const PM_BANDS: [number, string, string][] = [
  [30, 'Good', '#00b050'], [60, 'Satisfactory', '#92d050'], [90, 'Moderate', '#f5dc00'],
  [120, 'Poor', '#ff9900'], [250, 'Very poor', '#ee2211'], [380, 'Severe', '#b00020'],
]
export const pmBand = (v: number) => PM_BANDS.find(([hi]) => v <= hi) ?? PM_BANDS[PM_BANDS.length - 1]
