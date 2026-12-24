// The company reports of the optional reports extension. Call these only when
// `useFeature('research_reports')` is 'present': without the extension the routes do not exist.
import { queryOptions } from '@tanstack/react-query'
import api, { httpStatus } from './api'
import { cleanDetail, cleanReports } from '@/features/reports/clean'
import type { ReportDetail, ReportItem } from '@/features/reports/types'
import { t } from '@/lib/i18n'

export type * from '@/features/reports/types'

/** Root key: everything read from the extension. */
export const REPORTS_KEY = ['reports'] as const
export const reportListKey = (limit: number) => [...REPORTS_KEY, 'list', limit] as const
export const reportKey = (id: string) => [...REPORTS_KEY, 'item', id] as const

/** The first request, answered quickly; then the whole list. */
export const FIRST_REPORTS = 20
/** The most the route gives. A list this long may be missing older reports. */
export const MAX_REPORTS = 500

/** The list carries every report in full, so a long one is slow; `limit` (1 to 500) is its only parameter. */
export async function fetchReports(limit: number, signal?: AbortSignal): Promise<ReportItem[]> {
  return cleanReports((await api.get<{ items?: unknown }>('/research/reports', { params: { limit }, signal, timeout: 60_000 })).data?.items)
}

export async function fetchReport(id: string, signal?: AbortSignal): Promise<ReportDetail> {
  return cleanDetail((await api.get<{ item?: unknown }>(`/research/reports/${encodeURIComponent(id)}`, { signal, timeout: 60_000 })).data?.item, id)
}

// Reports are written once and never change; a new one a day is the most there is.
const KEPT = { staleTime: 30 * 60_000, gcTime: 60 * 60_000 }

/** One of the two list requests. Leaving the page does not stop it: the report pages use what it brings. */
export const reportListQuery = (limit: number) =>
  queryOptions({ queryKey: reportListKey(limit), queryFn: () => fetchReports(limit), ...KEPT })

export const reportQuery = (id: string) =>
  queryOptions({
    queryKey: reportKey(id),
    queryFn: ({ signal }) => fetchReport(id, signal),
    // A report that is not there will not be there a second later.
    retry: (count, error) => count < 1 && httpStatus(error) !== 404,
    ...KEPT,
  })

/** Why the reports could not be read, in this app's own words: the extension's texts are not shown. */
export function reportErrorText(error: unknown): string {
  const status = httpStatus(error)
  if (status === 404) return t('没有找到这份研报。')
  if (status !== undefined) return t('研报服务暂时没有给出结果，请稍后重试。')
  return (error as { code?: string } | undefined)?.code === 'ECONNABORTED' ? t('读取超时，请稍后重试。') : t('没有连上研报服务，请稍后重试。')
}
