// The stored bars of one stock with the lines that are switched on. More lines than one request takes are asked for in several; until the
// answer to a change is there, what was drawn before stays.
import { useMemo, useRef } from 'react'
import { useQueries, useQueryClient } from '@tanstack/react-query'
import { lineRequests, type LineSettings } from '@/features/backtest/bars3'
import type { DataSeries } from '@/features/backtest/contract'
import { fetchSeries, refusal, seriesKey, type ApiRefusal } from '@/services/backtest'
import { useDebounced } from '../hooks'

/** Before any stored bar: everything there is, as far as the service answers. */
const EARLIEST = '1990-01-01'

const query = (ticker: string, whole: boolean, lines: string) => ({
  queryKey: seriesKey(ticker, whole ? EARLIEST : undefined, undefined, lines),
  queryFn: ({ signal }: { signal: AbortSignal }) => fetchSeries(ticker, whole ? EARLIEST : undefined, undefined, signal, lines),
  staleTime: 60_000, retry: false,
})

export interface StockBars {
  series: DataSeries | null
  /** A change is on its way; what is shown is from before it. */
  loading: boolean
  error: ApiRefusal | null
  retry: () => void
}

export function useStockBars(ticker: string, settings: LineSettings, whole: boolean): StockBars {
  const typed = useMemo(() => lineRequests(settings), [settings])
  const requests = useDebounced(typed, 350)
  const answers = useQueries({ queries: requests.map((lines) => query(ticker, whole, lines)) })
  const kept = useRef<{ ticker: string; series: DataSeries } | null>(null)
  const ready = answers.every(({ data }) => data)
  const stamp = answers.map(({ dataUpdatedAt }) => dataUpdatedAt).join()
  const series = useMemo(() => {
    if (!ready) return kept.current?.ticker === ticker ? kept.current.series : answers[0]?.data ?? null
    const [first, ...more] = answers.map(({ data }) => data!)
    const merged = { ...first, indicators: [first, ...more.filter((item) => item.dates.length === first.dates.length)].flatMap(({ indicators }) => indicators ?? []) }
    kept.current = { ticker, series: merged }
    return merged
  }, [ticker, ready, stamp, requests])
  // Lines that cannot be worked out must not take the bars away: only the first request failing without anything to show is an error.
  const failed = answers.find(({ isError }) => isError)
  return {
    series, loading: answers.some(({ isFetching }) => isFetching) || typed !== requests,
    error: failed ? refusal(failed.error) : null, retry: () => answers.forEach((answer) => void answer.refetch()),
  }
}

/** Reads the neighbours in the list ahead, so that the next stock is there at once. */
export function useReadAhead(): (ticker: string | null, settings: LineSettings) => void {
  const client = useQueryClient()
  return (ticker, settings) => {
    if (ticker) for (const lines of lineRequests(settings)) void client.prefetchQuery(query(ticker, false, lines))
  }
}
