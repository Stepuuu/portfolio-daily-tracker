// The search as it was left: what was typed, and the one that runs or was read last. Kept outside the page and, but for the figures, in this
// browser: nothing typed is lost by going elsewhere or loading the page again. Finished searches are kept by the service.
import { create } from 'zustand'
import { USUAL_PACE, EMPTY_SEARCH, type SearchForm, type SearchResult } from '@/features/backtest/search3'

interface Kept { form: SearchForm; pace: number }
const STORAGE_KEY = 'pdt.backtest.search'

function kept(): Kept {
  try {
    const { form, pace } = JSON.parse(globalThis.localStorage?.getItem(STORAGE_KEY) ?? '{}') as Partial<Kept>
    return {
      form: form && Array.isArray(form.tickers) && typeof form.values === 'object' ? { ...EMPTY_SEARCH, ...form } : EMPTY_SEARCH,
      pace: typeof pace === 'number' && pace > 0 ? pace : USUAL_PACE,
    }
  } catch {
    return { form: EMPTY_SEARCH, pace: USUAL_PACE }
  }
}

interface SearchState extends Kept {
  /** The search on screen: running, or the last one. */
  id: string | null
  /** What the running one was asked with, and since when: for its progress and for the next guess. */
  asked: { id: string; runs: number; /** What the service counts: a list of stocks has one run each. */ unit: 'runs' | 'stocks'; work: number; since: number } | null
  /** The last figures that were read: they stay on screen until the new ones are there. */
  result: SearchResult | null
  change: (changes: Partial<SearchForm>) => void
  begin: (asked: NonNullable<SearchState['asked']>) => void
  open: (id: string | null) => void
  finish: (result: SearchResult) => void
}

export const useSearch = create<SearchState>((set, get) => ({
  ...kept(), id: null, asked: null, result: null,
  change: (changes) => set({ form: { ...get().form, ...changes } }),
  begin: (asked) => set({ asked, id: asked.id }),
  open: (id) => set({ id }),
  finish: (result) => {
    const { asked, pace } = get()
    const seconds = asked?.id === result.sweep_id ? (Date.now() - asked.since) / 1000 : null
    set({ result, asked: null, pace: seconds !== null && asked!.work ? seconds / asked!.work : pace })
  },
}))

useSearch.subscribe(({ form, pace }, before) => {
  if (form === before.form && pace === before.pace) return
  try {
    globalThis.localStorage?.setItem(STORAGE_KEY, JSON.stringify({ form, pace } satisfies Kept))
  } catch {
    // Full or blocked storage only loses the convenience.
  }
})
