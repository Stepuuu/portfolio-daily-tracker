// Everything the stock page knows about one listing, from the queries the rest of the app already keeps: the quote,
// the holdings, the ledger's events, open plans, alert rules, the watchlist entry and research notes. The daily bars
// belong to the chart (StockChart.tsx).
import { useMemo } from 'react'
import { useQuery } from '@tanstack/react-query'
import { fmtDate } from '@/lib/format'
import { identityKey, identityOf } from '@/lib/instrument'
import { DISPLAY_ZONE } from '@/features/today/session'
import { totalsEstimateReason } from '@/features/today/rows'
import { isEnded, plansOfListing } from '@/features/plans/view'
import {
  chartEvents, eventsOf, holdingsOf, isIndex, ledgerTrades, priceLevels, reversedCount, snapshotTrades, splitsOf,
} from '@/features/market/stock'
import { barsRefreshMs, barsStaleMs } from '@/features/market/candles'
import { useLedgerEvents } from '@/components/ledger/useLedger'
import { useAppMode } from '@/components/shell/useAppMode'
import { useTodayFeed } from '@/components/shell/useTodayFeed'
import { lastClose } from '@/features/market/indices'
import { hasPrice } from '@/features/market/watchlist'
import { barsKey, fetchBars } from '@/services/market'
import { PLAN_LIST_KEY, fetchPlans } from '@/services/plans'
import { fetchTradeReview, tradeReviewKey } from '@/services/trades'
import { nameOf, useAlertRules, useNames, useQuote, useWatchlist } from './hooks'

export function useStock(ticker: string) {
  const { mode, lab } = useAppMode()
  const index = isIndex(ticker)
  /** The desk's own records: not in research-only mode, and an index has none. */
  const desk = mode !== undefined && !lab
  const booked = desk && !index
  const key = identityKey(ticker)

  const quote = useQuote(ticker)
  // Without a quote the newest daily bar stands in for the price (an index in the demo, a source that is down).
  const closes = useQuery({
    queryKey: barsKey(ticker, 5), queryFn: ({ signal }) => fetchBars(ticker, 5, signal),
    enabled: !quote.isPending && !hasPrice(quote.data?.quote), retry: false,
    staleTime: (current) => barsStaleMs(current.state.data), refetchInterval: (current) => barsRefreshMs(current.state.data),
  })
  const today = useTodayFeed()
  const watch = useWatchlist(false)
  const rules = useAlertRules(true)
  const events = useLedgerEvents(booked)
  const plans = useQuery({ queryKey: PLAN_LIST_KEY, queryFn: () => fetchPlans('all'), enabled: booked, refetchInterval: 30_000 })
  // The same request as the trade review further down the page: one answer serves both.
  const review = useQuery({
    queryKey: tradeReviewKey(ticker), queryFn: ({ signal }) => fetchTradeReview(ticker, undefined, signal), enabled: booked, staleTime: 5 * 60_000, retry: false,
  })
  const names = useNames([ticker])

  const held = useMemo(() => holdingsOf(today.data?.accounts, ticker), [today.data, ticker])
  const ownEvents = useMemo(() => eventsOf(events.data, ticker), [events.data, ticker])
  const openings = useMemo(() => (events.data ?? []).filter((event) => event.kind === 'opening'), [events.data])
  const ownRules = useMemo(() => (rules.data?.items ?? []).filter((rule) => identityOf(rule) === key), [rules.data, key])
  const openPlans = useMemo(() => plansOfListing(plans.data?.items ?? [], ticker).filter((plan) => !isEnded(plan.status)), [plans.data, ticker])
  const trades = useMemo(() => [...snapshotTrades(review.data?.trades), ...ledgerTrades(ownEvents)], [review.data, ownEvents])
  const corporate = useMemo(() => chartEvents(ownEvents), [ownEvents])
  const splits = useMemo(() => splitsOf(corporate), [corporate])
  const levels = useLevels(ticker, held, openPlans, ownRules)
  const watched = watch.data?.items.find((item) => identityOf(item) === key) ?? null
  const object = quote.data?.quote ?? null
  const bookedName = ownEvents.find((event) => event.name)?.name
    ?? openings.flatMap((event) => event.positions ?? []).find((item) => identityKey(item.ticker) === key)?.name
  const name = nameOf(names, ticker) ?? object?.name ?? held[0]?.row.name ?? watched?.name ?? bookedName ?? null

  return {
    key, index, desk, booked, name, quote, object, today,
    /** The newest daily bar when there is no quote. */
    close: hasPrice(object) ? null : lastClose(closes.data, splits),
    closePending: closes.isFetching && !closes.data, held, watch, watched, rules, ownRules, events, ownEvents, openings,
    reversed: useMemo(() => reversedCount(events.data, ticker), [events.data, ticker]),
    plans, openPlans, review, trades, corporate, splits, levels,
    /** The page's Beijing date, from the backend's clock. */
    date: today.data ? fmtDate(today.data.as_of, { timeZone: DISPLAY_ZONE }) : null,
    qualityReason: totalsEstimateReason(today.data),
  }
}

export type StockData = ReturnType<typeof useStock>

/** The levels keep their identity while nothing in them changes: a poll of the quotes must not redraw the chart. */
function useLevels(...[ticker, held, plans, rules]: Parameters<typeof priceLevels>) {
  const levels = priceLevels(ticker, held, plans, rules)
  const stamp = JSON.stringify(levels)
  return useMemo(() => levels, [stamp]) // eslint-disable-line react-hooks/exhaustive-deps
}
