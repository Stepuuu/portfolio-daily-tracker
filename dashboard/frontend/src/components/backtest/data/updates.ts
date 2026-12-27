// Downloading prices: one job at a time, started from the list or from a stock. It is kept outside the page, so that leaving 看数据 and
// coming back (or loading the page again) finds it where it is, and every place that shows the job shows the same one.
import { useEffect, useRef } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { create } from 'zustand'
import { sameStock } from '@/features/backtest/bars3'
import type { UpdateJob } from '@/features/backtest/contract'
import { BACKTEST_KEY, CATALOG_KEY, LATEST_UPDATE_KEY, cancelUpdate, fetchLatestUpdate, fetchUpdate, refusal, startUpdate, updateKey, type UpdateHow, type UpdateWhat } from '@/services/backtest'

const STORAGE_KEY = 'pdt.backtest.update'

function kept(): string | null {
  try {
    return globalThis.sessionStorage?.getItem(STORAGE_KEY) ?? null
  } catch {
    return null
  }
}

function keep(id: string | null) {
  try {
    if (id) globalThis.sessionStorage?.setItem(STORAGE_KEY, id)
    else globalThis.sessionStorage?.removeItem(STORAGE_KEY)
  } catch {
    // Without storage a job is only forgotten when the page is loaded again.
  }
}

interface Updates {
  id: string | null
  /** The answer that started it, until the first read. */
  first: UpdateJob | null
  /** What was asked for, until the service has answered. */
  starting: UpdateWhat | null
  problem: string | null
  /** 停止 was pressed: what is being read is finished, the rest is left. */
  stopping: boolean
  start: (tickers: UpdateWhat, how?: UpdateHow) => Promise<void>
  stop: () => Promise<void>
  /** An update that somebody else began: another tab, or this one before it was closed. */
  adopt: (job: UpdateJob) => void
  /** One that began with something else the person did: it takes the place of the last report. */
  follow: (job: UpdateJob) => void
  /** The report was read. */
  dismiss: () => void
}

export const useUpdates = create<Updates>((set, get) => ({
  id: kept(), first: null, starting: null, problem: null, stopping: false,
  start: async (tickers, how) => {
    if (get().starting) return
    set({ starting: tickers, problem: null, stopping: false })
    try {
      const job = await startUpdate(tickers, how)
      keep(job.id)
      set({ id: job.id, first: job, starting: null })
    } catch (exc) {
      set({ starting: null, problem: refusal(exc).message })
    }
  },
  stop: async () => {
    const { id, stopping } = get()
    if (!id || stopping) return
    set({ stopping: true })
    try {
      await cancelUpdate(id)
    } catch (exc) {
      set({ stopping: false, problem: refusal(exc).message })
    }
  },
  adopt: (job) => {
    if (get().id || get().starting) return
    keep(job.id)
    set({ id: job.id, first: job })
  },
  follow: (job) => {
    keep(job.id)
    set({ id: job.id, first: job, problem: null, stopping: false })
  },
  dismiss: () => {
    keep(null)
    set({ id: null, first: null, problem: null, stopping: false })
  },
}))

/** Follows the job; for the page, once. A stock is read again as soon as its turn is over, also when it was refused: what is stored of it, and what the
 * checks say, can be something else by then. */
export function useUpdateJob(): UpdateJob | null {
  const client = useQueryClient()
  const { id, first, starting, dismiss, adopt } = useUpdates()
  const query = useQuery({
    queryKey: updateKey(id ?? ''), queryFn: ({ signal }) => fetchUpdate(id!, signal), enabled: Boolean(id), retry: 2, staleTime: 0,
    refetchInterval: ({ state: { data } }) => (data && data.status !== 'running' ? false : 600), refetchIntervalInBackground: true,
  })
  // The page has forgotten it (a new tab, a closed browser), the service has not: an update that still runs is shown again.
  const latest = useQuery({ queryKey: LATEST_UPDATE_KEY, queryFn: ({ signal }) => fetchLatestUpdate(signal), enabled: !id && !starting, staleTime: 10_000, refetchOnMount: true, retry: false })
  useEffect(() => { if (!id && !starting && latest.data?.status === 'running') adopt(latest.data) }, [id, starting, latest.data])
  const job = query.data ?? (first?.id === id ? first : null)
  // What is known of it here is the newest word: a report that was read must not come back as one that runs.
  useEffect(() => { if (query.data) client.setQueryData(LATEST_UPDATE_KEY, query.data) }, [query.data])
  const done = useRef<{ id: string; tickers: Set<string> } | null>(null)
  useEffect(() => {
    if (!job) return
    const before = done.current?.id === job.id ? done.current.tickers : new Set<string>()
    const now = new Set(job.items.filter(({ status }) => status === 'done' || status === 'failed').map(({ ticker }) => ticker))
    done.current = { id: job.id, tickers: now }
    const fresh = [...now].filter((ticker) => !before.has(ticker))
    if (!fresh.length && job.status === 'running') return
    void client.invalidateQueries({ queryKey: CATALOG_KEY })
    // The page may hold the stock under the code that was typed.
    void client.invalidateQueries({ predicate: ({ queryKey: [group, what, ticker] }) => group === BACKTEST_KEY[0] && (what === 'compare' ? fresh.length > 0 : ['series', 'stats', 'quality'].includes(String(what)) && fresh.some((item) => sameStock(item, String(ticker)))) })
  }, [job?.id, job?.status, job?.items.filter(({ status }) => status === 'done' || status === 'failed').length])
  // A job from before a restart of the service: nobody knows it any more.
  useEffect(() => { if (query.isError && refusal(query.error).status === 404) dismiss() }, [query.isError])
  return id ? job : null
}

/** Those that will not be updated any more because the update was stopped. The service says so beside each, also while another one is still being read. */
export const leftOut = (job: UpdateJob): string[] => job.items.filter(({ status, message }) => status === 'waiting' && message !== null).map(({ ticker }) => ticker)

export const itemOf = (job: UpdateJob | null, ticker: string): UpdateJob['items'][number] | null => job?.items.find((item) => sameStock(item.ticker, ticker)) ?? null
