// The comparison in progress and the last few finished ones, kept outside the page: going to a full backtest and
// back shows the figures again, and leaving the page does not stop the runs. Filed under what was asked for
// (features/backtest/compare.ts `specKey`); a reload or another computer starts from the link, after a click.
import { useSyncExternalStore } from 'react'
import { compareJobs, runJobs, specKey, type Cells, type CompareSpec } from '@/features/backtest/compare'
import { cancelRun, fetchFigures, refusal, startRun } from '@/services/backtest'

export interface CompareEntry {
  status: 'running' | 'done' | 'stopped'
  cells: Cells
}

const KEPT = 6
const entries = new Map<string, CompareEntry>()
const listeners = new Set<() => void>()
let current: { key: string; stop: boolean } | null = null

function put(key: string, entry: CompareEntry) {
  entries.delete(key)
  entries.set(key, entry)
  while (entries.size > KEPT) entries.delete(entries.keys().next().value as string)
  listeners.forEach((listener) => listener())
}

/** Runs a comparison (again); one that is still going is stopped first. */
export function startCompare(spec: CompareSpec): void {
  if (current) current.stop = true
  const mine = { key: specKey(spec), stop: false }
  current = mine
  put(mine.key, { status: 'running', cells: {} })
  void runJobs(
    compareJobs(spec),
    {
      start: async (body) => (await startRun(body)).run_id,
      read: fetchFigures,
      cancel: cancelRun,
      wait: (ms) => new Promise((resolve) => { window.setTimeout(resolve, ms) }),
      refusal,
    },
    (key, state) => {
      const entry = entries.get(mine.key)
      // A newer comparison of the same things has taken this one's place.
      if (entry && !(mine.stop && current?.key === mine.key && current !== mine)) put(mine.key, { ...entry, cells: { ...entry.cells, [key]: state } })
    },
    () => mine.stop,
  ).then(() => {
    const entry = entries.get(mine.key)
    if (entry && !(current?.key === mine.key && current !== mine)) put(mine.key, { ...entry, status: mine.stop ? 'stopped' : 'done' })
    if (current === mine) current = null
  })
}

export function stopCompare(): void {
  if (current) current.stop = true
}

export function useCompare(key: string): CompareEntry | undefined {
  return useSyncExternalStore((listener) => {
    listeners.add(listener)
    return () => listeners.delete(listener)
  }, () => entries.get(key))
}
