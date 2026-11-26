// The one run every twin page shares: a start day and a shock. Set on the Twin page, read everywhere else, kept
// across reloads so the Impact, City, Smoke and Checks pages always talk about the same two timelines.
import type { RunBody } from './channels'

const KEY = 'twin-run'
function load(): RunBody {
  try { const v = JSON.parse(localStorage.getItem(KEY) || ''); if (v?.date) return v } catch {}
  return { date: '', steps: 10, shock: { name: 'warm_bay', dK: 3 }, text: '' }
}

export const run = $state<RunBody>(load())

export function save() {
  try { localStorage.setItem(KEY, JSON.stringify(run)) } catch {}
}

export const body = (): RunBody => ({ date: run.date, steps: run.steps, shock: run.shock, text: run.text || undefined })
