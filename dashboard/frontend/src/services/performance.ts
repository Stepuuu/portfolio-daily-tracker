// 收益与回撤 (backend/api/performance.py): the owner's own daily rows and snapshots as returns, the index
// next to them, and which holdings the result came from. Read only. The three load separately, so one that
// fails leaves the others on the page.
import api from './api'
import type { BenchmarkPayload, BenchmarkTicker, ContributionPayload, PerformancePayload, PerformanceQuery } from '@/features/performance/types'
import { t } from '@/lib/i18n'

export type * from '@/features/performance/types'

/** Root key: invalidating it refreshes all three. */
export const PERFORMANCE_KEY = ['performance'] as const

/** The query as request parameters: `from` / `to` win over `range`, and what is not given is left out. */
export function performanceParams({ range, from, to, account }: PerformanceQuery): Record<string, string> {
  const days = from || to ? { from, to } : { range }
  return Object.fromEntries(Object.entries({ ...days, account }).filter((entry): entry is [string, string] => Boolean(entry[1])))
}

export const performanceKey = (query: PerformanceQuery) => [...PERFORMANCE_KEY, 'summary', performanceParams(query)] as const
export const benchmarkKey = (ticker: BenchmarkTicker, query: PerformanceQuery) => [...PERFORMANCE_KEY, 'benchmark', ticker, performanceParams(query)] as const
export const contributionKey = (query: PerformanceQuery) => [...PERFORMANCE_KEY, 'contribution', performanceParams(query)] as const

/** Reads every daily snapshot the first time; give it longer than a quote. */
const SLOW = { timeout: 30_000 }

export async function fetchPerformance(query: PerformanceQuery, signal?: AbortSignal): Promise<PerformancePayload> {
  return (await api.get<PerformancePayload>('/tracker/performance', { params: performanceParams(query), signal, ...SLOW })).data
}

/** `fetchPerformance` for the pages: an answer without what they draw is "could not be read", never a broken page. */
export async function readPerformance(query: PerformanceQuery, signal?: AbortSignal): Promise<PerformancePayload> {
  const data: Partial<PerformancePayload> | null = await fetchPerformance(query, signal)
  if (!Array.isArray(data?.points) || !Array.isArray(data.months) || !Array.isArray(data.years) || !data.current_drawdown) {
    throw new Error(t('返回的收益记录不完整，后端可能是旧版本或正在更新，请稍后重试'))
  }
  return data as PerformancePayload
}

/** The first request of a day waits for the data source. When it fails the answer has a `reason`, not an error status. */
export async function fetchBenchmark(ticker: BenchmarkTicker, query: PerformanceQuery, signal?: AbortSignal): Promise<BenchmarkPayload> {
  return (await api.get<BenchmarkPayload>('/tracker/benchmark', { params: { ticker, ...performanceParams(query) }, signal, timeout: 40_000 })).data
}

/** One day's result per holding is the same request with `from` = `to` = that day's `source_date`. */
export async function fetchContribution(query: PerformanceQuery, signal?: AbortSignal): Promise<ContributionPayload> {
  return (await api.get<ContributionPayload>('/tracker/contribution', { params: performanceParams(query), signal, ...SLOW })).data
}
