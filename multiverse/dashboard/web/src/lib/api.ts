import { busy } from './busy.svelte'
// Missing data is an expected state: the API answers 424 with the file and the command that produces it.
export class Missing extends Error {}

export async function api<T = any>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  busy.n++
  try {
    return await call<T>(path, body, signal)
  } finally {
    busy.n--
  }
}

async function call<T>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  let r: Response
  try {
    r = await fetch('/api/' + path, {
      signal,
      ...(body === undefined ? {} : { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) }),
    })
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e
    throw new Missing('The dashboard API is not running. Start it from multiverse/: .venv/bin/uvicorn dashboard.server:app --port 8600')
  }
  const j = await r.json().catch(() => null)
  if (r.ok && j !== null) return j
  if (r.status === 424) throw new Missing(j?.missing ?? 'Data missing')
  if (r.status >= 500 && !j) throw new Missing('The dashboard API is not running. Start it from multiverse/: .venv/bin/uvicorn dashboard.server:app --port 8600')
  const d = j?.detail
  throw new Error(typeof d === 'string' ? d : d ? d.map((x: any) => `${x.loc?.at(-1)}: ${x.msg}`).join('; ') : `Request failed (${r.status})`)
}

function bytes(s: string) {
  const b = atob(s), a = new Uint8Array(b.length)
  for (let i = 0; i < b.length; i++) a[i] = b.charCodeAt(i)
  return a.buffer
}
export const f32 = (s: string) => new Float32Array(bytes(s))
export const u16 = (s: string) => new Uint16Array(bytes(s))

export const fmt = (v: number | null | undefined, d = 0) =>
  v == null || !isFinite(v) ? 'no data' : v.toLocaleString('en-IN', { minimumFractionDigits: d, maximumFractionDigits: d })

export const longDate = (iso: string) =>
  new Date(iso + 'T00:00').toLocaleDateString('en-IN', { day: 'numeric', month: 'long', year: 'numeric' })
