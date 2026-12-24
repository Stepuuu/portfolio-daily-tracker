// How high the first screen of 今日 was on the last visit, kept in this browser: while the figures load the same space
// is held, so what follows does not move when they arrive. A few heights and counts; they say nothing about what is held.

const KEY = 'pdt.today.first-screen'

type Store = Pick<Storage, 'getItem' | 'setItem'>

function browser(): Store | null {
  try {
    return globalThis.localStorage ?? null
  } catch {
    return null
  }
}

function read(store: Store | null): Record<string, unknown> {
  try {
    const kept: unknown = JSON.parse(store?.getItem(KEY) ?? '{}')
    return kept !== null && typeof kept === 'object' ? kept as Record<string, unknown> : {}
  } catch {
    return {}
  }
}

/** What was kept under `name`: a whole number from 0 to `most`, else null (never kept, or not to be trusted). */
export function lastOf(name: string, most: number, store: Store | null = browser()): number | null {
  const value = read(store)[name]
  return typeof value === 'number' && Number.isInteger(value) && value >= 0 && value <= most ? value : null
}

export function keepOf(name: string, value: number, store: Store | null = browser()): void {
  try {
    const kept = read(store)
    if (kept[name] !== value) store?.setItem(KEY, JSON.stringify({ ...kept, [name]: value }))
  } catch {
    // Not kept: the next visit starts with the usual heights.
  }
}
