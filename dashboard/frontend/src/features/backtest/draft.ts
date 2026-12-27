// What the backtest pages share while somebody works: the form of the bar, the run on screen and the one before it. It is kept outside
// the pages because every address has a page component of its own: going to 看数据 and back finds the form as it was left. The form's
// stock, method, period and capital are also remembered in this browser, so the next visit starts where the last one ended.
import { create } from 'zustand'
import { EMPTY_FORM3, PERIODS3, sameStock, type Form3 } from './form3.ts'
import { nameFor } from './names3.ts'
import { isDraft, type OwnText } from './own3.ts'

export interface RunMark {
  id: string
  ticker: string
  /** "贵州茅台 · 双均线 10/30". */
  title: string
  total_return: number | null
}

export interface DraftState {
  form: Form3
  /** The run the form belongs to: started from it, or read into it. Opening another run fills the form with that one's settings. */
  formOf: string | null
  /** The text of the run the form was read from, for when no stored strategy says the same. */
  own: OwnText | null
  /** The run on screen, or the one that was there last. */
  last: RunMark | null
  /** The finished runs of this visit, the last one first: 上一次 is found among them. */
  recent: RunMark[]
  /** The line of the run before is laid over the chart. */
  overlay: boolean
  /** What was asked and refused (run3.ts, askedKey), until somebody goes to the data to change something: no remedy that is offered leads back to it. */
  refused: string[]
  change: (changes: Partial<Form3>) => void
  replace: (form: Form3, formOf?: string, own?: OwnText | null) => void
  /** A run was started from the form as it is. */
  began: (id: string) => void
  /** A finished run is on screen. */
  shown: (mark: RunMark) => void
  setOverlay: (overlay: boolean) => void
  refuse: (key: string | null) => void
}

/** Enough to find the last run of the same stock again. */
const REMEMBERED = 20

/** 上一次: the run of the same stock that was on screen before this one. Another stock is no comparison: nothing could be called better. */
export const previousOf = (recent: RunMark[], id: string | null, ticker: string | undefined): RunMark | null =>
  (ticker === undefined ? null : recent.find((mark) => mark.id !== id && sameStock(mark.ticker, ticker)) ?? null)

const STORAGE_KEY = 'pdt.backtest.form'
type Kept = Pick<Form3, 'ticker' | 'name' | 'method' | 'params' | 'period' | 'start' | 'end' | 'capital'>

interface Store { getItem(key: string): string | null; setItem(key: string, value: string): void }

function browserStore(): Store | null {
  try {
    return globalThis.localStorage ?? null
  } catch {
    return null
  }
}

const text = (value: unknown): string => (typeof value === 'string' ? value : '')

/** The form of the last visit; what cannot be read is left empty. */
export function keptForm(store: Store | null = browserStore()): Form3 {
  try {
    const kept = JSON.parse(store?.getItem(STORAGE_KEY) ?? 'null') as Partial<Kept> | null
    if (!kept || typeof kept !== 'object') return EMPTY_FORM3
    const { method, params, period } = kept
    return {
      ...EMPTY_FORM3, ticker: text(kept.ticker), name: nameFor(text(kept.ticker), text(kept.name)), start: text(kept.start), end: text(kept.end), capital: text(kept.capital),
      method: method && (method.kind === 'preset' || method.kind === 'strategy') && typeof method.id === 'string' && !isDraft(method.id) ? { kind: method.kind, id: method.id } : null,
      params: params && typeof params === 'object' ? Object.fromEntries(Object.entries(params).filter(([, value]) => typeof value === 'string')) : {},
      period: PERIODS3.find(({ value }) => value === period)?.value ?? EMPTY_FORM3.period,
    }
  } catch {
    return EMPTY_FORM3
  }
}

function keep({ ticker, name, method, params, period, start, end, capital }: Form3, store: Store | null = browserStore()) {
  try {
    store?.setItem(STORAGE_KEY, JSON.stringify({ ticker, name, method, params, period, start, end, capital } satisfies Kept))
  } catch {
    // Full or blocked storage only loses the convenience.
  }
}

export const useDraft = create<DraftState>((set, get) => ({
  form: keptForm(),
  formOf: null,
  own: null,
  last: null,
  recent: [],
  overlay: false,
  refused: [],
  change: (changes) => get().replace({ ...get().form, ...changes }),
  replace: (form, formOf, own) => {
    keep(form)
    set({ form, ...(formOf !== undefined && { formOf }), ...(own !== undefined && { own }) })
  },
  began: (formOf) => set({ formOf }),
  // Going back to the one before is a comparison too: the two change places.
  shown: (mark) => set(({ last, recent, overlay }) => ({
    last: mark, recent: [mark, ...recent.filter(({ id }) => id !== mark.id)].slice(0, REMEMBERED), overlay: overlay && last !== null && sameStock(last.ticker, mark.ticker),
  })),
  setOverlay: (overlay) => set({ overlay }),
  refuse: (key) => set(({ refused }) => (key === null ? { refused: [] } : refused.includes(key) ? {} : { refused: [key, ...refused].slice(0, REMEMBERED) })),
}))
