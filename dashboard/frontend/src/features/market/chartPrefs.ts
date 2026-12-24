// What the candle chart shows, kept for every stock and the next visit: the period and which overlays are on. A
// browser that stores nothing (private mode) keeps it until the page is closed.
import { create } from 'zustand'
import { CANDLE_RANGES, type RangeKey } from './candles.ts'

export type Overlay = 'averages' | 'trades' | 'cost' | 'plan' | 'alert'
export const OVERLAYS: Overlay[] = ['averages', 'trades', 'cost', 'plan', 'alert']

export interface ChartPrefs {
  /** Null until one is chosen: the page then picks one for the screen. */
  range: RangeKey | null
  hidden: Overlay[]
}

const KEY = 'pdt.candles'

/** The stored text as preferences; anything unknown in it is dropped. */
export function parsePrefs(text: string | null | undefined): ChartPrefs {
  try {
    const value = JSON.parse(text ?? 'null') as { range?: unknown; hidden?: unknown } | null
    return {
      range: CANDLE_RANGES.find((item) => item.value === value?.range)?.value ?? null,
      hidden: Array.isArray(value?.hidden) ? OVERLAYS.filter((item) => (value!.hidden as unknown[]).includes(item)) : [],
    }
  } catch {
    return { range: null, hidden: [] }
  }
}

function read(): ChartPrefs {
  try {
    return parsePrefs(globalThis.localStorage?.getItem(KEY))
  } catch {
    return parsePrefs(null)
  }
}

function write(prefs: ChartPrefs) {
  try {
    globalThis.localStorage?.setItem(KEY, JSON.stringify(prefs))
  } catch {
    // Not kept: the choice still holds on this page.
  }
}

interface PrefsState extends ChartPrefs {
  setRange: (range: RangeKey) => void
  toggle: (overlay: Overlay) => void
}

export const useChartPrefs = create<PrefsState>((set, get) => ({
  ...read(),
  setRange: (range) => {
    set({ range })
    write({ range, hidden: get().hidden })
  },
  toggle: (overlay) => {
    const hidden = get().hidden.includes(overlay) ? get().hidden.filter((item) => item !== overlay) : [...get().hidden, overlay]
    set({ hidden })
    write({ range: get().range, hidden })
  },
}))
