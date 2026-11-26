import { RAMPS, type Ramp } from './ramps'

// The twin's 6 channels, in the API's order. Arrays stay physical (K, Pa); `show` turns them into display units.
export interface Channel { key: string; name: string; short: string; unit: string; scale: number; offset: number; ramp: Ramp }

const div = (m: number, unit: string): Ramp => ({ ...RAMPS.delta, lo: -m, hi: m, unit, ticks: [-m, 0, m] })

export const CHANNELS: Channel[] = [
  { key: 't2m', name: 'Air temperature', short: 'Temperature', unit: '°C', scale: 1, offset: -273.15,
    ramp: { ...RAMPS.tmax, lo: -10, hi: 45, ticks: [-10, 0, 15, 30, 45] } },
  { key: 'tp', name: 'Rain', short: 'Rain', unit: 'mm/day', scale: 1, offset: 0, ramp: RAMPS.rain },
  { key: 'u10', name: 'Wind, east–west', short: 'Wind E–W', unit: 'm/s', scale: 1, offset: 0, ramp: div(15, 'm/s') },
  { key: 'v10', name: 'Wind, north–south', short: 'Wind N–S', unit: 'm/s', scale: 1, offset: 0, ramp: div(15, 'm/s') },
  { key: 'msl', name: 'Sea-level pressure', short: 'Pressure', unit: 'hPa', scale: 0.01, offset: 0,
    ramp: { lo: 994, hi: 1030, gamma: 1, unit: 'hPa', ticks: [994, 1006, 1018, 1030],
      stops: [[0, '#33247d'], [0.3, '#2b6fa5'], [0.55, '#7fc6c4'], [0.8, '#e9e6c8'], [1, '#f6f2ea']] } },
  { key: 'tcwv', name: 'Water vapour', short: 'Moisture', unit: 'kg/m²', scale: 1, offset: 0,
    ramp: { lo: 0, hi: 70, gamma: 0.8, unit: 'kg/m²', ticks: [0, 20, 40, 70],
      stops: [[0, '#f3ecd9'], [0.3, '#cfe3b9'], [0.55, '#6fbfa6'], [0.8, '#1f8a9a'], [1, '#0d4f6e']] } },
]
export const N = 32 * 36

/** One channel of one day from a flat float32 [days, 6, 32, 36] array, in display units. */
export function slice(all: Float32Array, day: number, k: number, diffFrom?: Float32Array): Float32Array {
  const c = CHANNELS[k], o = (day * 6 + k) * N, out = new Float32Array(N)
  for (let i = 0; i < N; i++) out[i] = diffFrom ? (all[o + i] - diffFrom[o + i]) * c.scale : all[o + i] * c.scale + c.offset
  return out
}

/** A centred ramp for differences, sized to the largest change over all days. */
export function diffRamp(a: Float32Array, b: Float32Array, k: number): Ramp {
  let m = 0
  for (let d = 0; d * 6 * N < a.length; d++) for (let i = 0; i < N; i++) {
    const o = (d * 6 + k) * N + i
    m = Math.max(m, Math.abs(a[o] - b[o]))
  }
  m = Math.max(m * CHANNELS[k].scale, 1e-3)
  const r = m >= 10 ? Math.ceil(m) : m >= 1 ? Math.ceil(m * 2) / 2 : +m.toPrecision(1)
  return div(r, CHANNELS[k].unit)
}

/** Body of every twin request: one start day, one shock, shared by all pages. */
export interface RunBody { date: string; steps: number; shock: any; text?: string }
