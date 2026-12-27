// How a person looks at bars: which step, how long, which prices, which lines with which numbers. Remembered in this browser, for every
// stock alike, so that going down the list compares like with like.
import { create } from 'zustand'
import { USUAL_LINES, readLines, type LineId, type LineSettings, type PriceView, type SpanId, type Step } from '@/features/backtest/bars3'

const STORAGE_KEY = 'pdt.backtest.bars'

export interface ChartSettings {
  step: Step
  /** The span each step was last looked at with. */
  spans: Record<Step, SpanId>
  view: PriceView
  log: boolean
  lines: LineSettings
}

const USUAL: ChartSettings = { step: 'day', spans: { day: '1y', week: '5y', month: 'all' }, view: 'qfq', log: false, lines: USUAL_LINES }
const SPAN_IDS: SpanId[] = ['3m', '6m', '1y', '3y', '5y', '10y', 'all']

function read(): ChartSettings {
  try {
    const kept = JSON.parse(globalThis.localStorage?.getItem(STORAGE_KEY) ?? 'null') as Partial<ChartSettings> | null
    if (!kept || typeof kept !== 'object') return USUAL
    const span = (step: Step) => SPAN_IDS.find((id) => id === kept.spans?.[step]) ?? USUAL.spans[step]
    return {
      step: kept.step === 'week' || kept.step === 'month' ? kept.step : 'day', spans: { day: span('day'), week: span('week'), month: span('month') },
      view: kept.view === 'traded' ? 'traded' : 'qfq', log: kept.log === true, lines: readLines(JSON.stringify(kept.lines ?? null)),
    }
  } catch {
    return USUAL
  }
}

interface Store extends ChartSettings {
  set: (changes: Partial<ChartSettings>) => void
  setLine: (id: LineId, changes: Partial<LineSettings[LineId]>) => void
}

export const useChartSettings = create<Store>((set, get) => {
  const keep = () => {
    const { step, spans, view, log, lines } = get()
    try {
      globalThis.localStorage?.setItem(STORAGE_KEY, JSON.stringify({ step, spans, view, log, lines }))
    } catch {
      // Full or blocked storage only loses the convenience.
    }
  }
  return {
    ...read(),
    set: (changes) => { set(changes); keep() },
    setLine: (id, changes) => { set({ lines: { ...get().lines, [id]: { ...get().lines[id], ...changes } } }); keep() },
  }
})
