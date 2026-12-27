// The last price, its change and the year behind it for every stock of the list, in one answer of the service. A stock whose bars cannot be read
// stays without.
import { useMemo } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import type { StockItem } from '@/features/backtest/bars3'
import type { DataQuote } from '@/features/backtest/contract'
import { QUOTES_KEY, fetchQuotes } from '@/services/backtest'

export type Quotes = ReadonlyMap<string, DataQuote>

export function useQuotes(items: Pick<StockItem, 'ticker' | 'last' | 'fetched_at'>[]): Quotes {
  // Another last day, or bars downloaded again, are other prices.
  const stored = items.map(({ ticker, last, fetched_at }) => `${ticker} ${last} ${fetched_at ?? ''}`).sort().join('\n')
  const { data } = useQuery({ queryKey: [...QUOTES_KEY, stored], queryFn: ({ signal }) => fetchQuotes(signal), enabled: items.length > 0, staleTime: Infinity, retry: 1, placeholderData: keepPreviousData })
  return useMemo(() => new Map(Object.entries(data ?? {}).flatMap(([ticker, quote]) => (quote ? [[ticker, quote] as const] : []))), [data])
}
