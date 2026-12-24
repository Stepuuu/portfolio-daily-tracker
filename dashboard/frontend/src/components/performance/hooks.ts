import { useCallback, useMemo } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useSearchParams } from 'react-router-dom'
import type { QueryLike } from '@/components/ui'
import { t, tc } from '@/lib/i18n'
import { httpStatus } from '@/services/api'
import { readView, writeView, type Bench, type View } from '@/features/performance/view'
import {
  benchmarkKey, contributionKey, fetchBenchmark, fetchContribution, readPerformance, performanceKey,
  type BenchmarkTicker, type PerformanceQuery,
} from '@/services/performance'
import { trackerService } from '@/services/tracker'

/** What the page shows, from its address, and how to change it. `replace` leaves no step for the back button. */
export function useView(): [View, (change: Partial<View>, options?: { replace?: boolean }) => void] {
  const [params, setParams] = useSearchParams()
  const view = useMemo(() => readView(params), [params])
  const change = useCallback((next: Partial<View>, { replace = false } = {}) => {
    setParams((current) => writeView(current, next), { replace })
  }, [setParams])
  return [view, change]
}

/** A wrong question (an account that no longer exists) gets the same answer again; a failed read is tried once more. */
const retry = (count: number, error: unknown) => {
  const status = httpStatus(error)
  return count < 1 && (status === undefined || status >= 500)
}

// The answer to the question before stays on the page, dimmed, while the next one is on its way.
export const usePerformance = (query: PerformanceQuery, enabled = true) => useQuery({
  queryKey: performanceKey(query),
  queryFn: ({ signal }) => readPerformance(query, signal),
  placeholderData: keepPreviousData,
  enabled,
  retry,
})

export const useContribution = (query: PerformanceQuery, enabled = true) => useQuery({
  queryKey: contributionKey(query),
  queryFn: ({ signal }) => fetchContribution(query, signal),
  placeholderData: keepPreviousData,
  enabled,
  retry,
})

export const useBenchmark = (bench: Bench, query: PerformanceQuery) => useQuery({
  queryKey: benchmarkKey(bench as BenchmarkTicker, query),
  queryFn: ({ signal }) => fetchBenchmark(bench as BenchmarkTicker, query, signal),
  placeholderData: keepPreviousData,
  enabled: bench !== 'none',
  retry,
})

/** Every day with a record, newest first. */
export const useRecordedDays = () => useQuery({ queryKey: ['tracker-dates'], queryFn: trackerService.getDates, retry })

export const useSnapshotDay = (date: string | null) => useQuery({
  queryKey: ['tracker-snapshot', date],
  queryFn: () => trackerService.getSnapshot(date!),
  placeholderData: keepPreviousData,
  enabled: date !== null,
  retry,
})

/**
 * The query for QueryState without its "an older answer is shown" mark, for a part that dims itself: QueryState would put
 * the content in another box for that time, and what the reader had sorted or opened in it would be lost.
 */
export const steady = ({ isPending, isError, fetchStatus, error, refetch, data }: QueryLike): QueryLike => ({ isPending, isError, fetchStatus, error, refetch, data })

/** Brings a part of the page to the top of the scroll box and hands it the keyboard. */
export function goTo(id: string): void {
  const target = document.getElementById(id)
  const main = document.getElementById('main')
  if (!target || !main) return
  const top = target.getBoundingClientRect().top - main.getBoundingClientRect().top + main.scrollTop - 16
  main.scrollTo({ top, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
  target.focus({ preventScroll: true })
}

export const CHART_ID = 'performance-chart'
export const DAY_ID = 'performance-day'
export const RISK_ID = 'performance-risk'
export const RECORDS_ID = 'performance-records'

/** The parts of the page a phone can jump to, in their order. */
export const PARTS = [
  { id: 'performance-sources', label: tc('part', '来源'), name: t('盈亏来源') }, { id: 'performance-accounts', label: tc('part', '账户'), name: t('账户对比') },
  { id: 'performance-months', label: t('每月'), name: t('每月收益率') }, { id: RISK_ID, label: t('风险'), name: t('风险与口径') },
  { id: DAY_ID, label: t('当日'), name: t('当日持仓') }, { id: RECORDS_ID, label: tc('part', '每日'), name: t('每日记录') },
] as const
