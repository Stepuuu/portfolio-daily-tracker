import { useMemo } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useFeature } from '@/components/shell/useFeature'
import { useAppMode } from '@/components/shell/useAppMode'
import { useTodayFeed } from '@/components/shell/useTodayFeed'
import { libraryState } from '@/features/reports/library'
import { fmtDate } from '@/lib/format'
import { FIRST_REPORTS, MAX_REPORTS, reportListKey, reportListQuery, type ReportItem } from '@/services/reports'

/**
 * The library's two requests: the latest 20, shown at once, then the whole list, which takes longer. A list
 * read in the last half hour is used again, and then the short request is not made.
 */
export function useReportLibrary() {
  const present = useFeature('research_reports') === 'present'
  const client = useQueryClient()
  const cached = client.getQueryData(reportListKey(MAX_REPORTS)) !== undefined
  const first = useQuery({ ...reportListQuery(FIRST_REPORTS), enabled: present && !cached })
  const more = (first.data?.length ?? 0) >= FIRST_REPORTS
  const full = useQuery({ ...reportListQuery(MAX_REPORTS), enabled: present && (cached || more) })
  return {
    /** What decides loading, failed or offline for the page: the whole list when there is one, else the first page. */
    query: full.data ? full : first,
    state: libraryState(first, full, { first: FIRST_REPORTS, max: MAX_REPORTS }),
    retryRest: () => void full.refetch(),
  }
}

export interface CachedReports {
  /** What this session has read, without asking for anything; undefined for nothing. */
  items: ReportItem[] | undefined
  /** `items` is the whole list. */
  complete: boolean
}

/** The list as far as it has been read. Never makes a request. */
export function useCachedReports(): CachedReports {
  const full = useQuery({ ...reportListQuery(MAX_REPORTS), enabled: false }).data
  const first = useQuery({ ...reportListQuery(FIRST_REPORTS), enabled: false }).data
  return { items: full ?? first, complete: full !== undefined || (first !== undefined && first.length < FIRST_REPORTS) }
}

export interface HeldTickers {
  /** There are holdings to filter by in this mode. */
  offered: boolean
  /** The tickers held; null until they have been read. */
  tickers: string[] | null
  failed: boolean
}

/** The holdings, from the answer the shell already polls for. */
export function useHeldTickers(): HeldTickers {
  const { lab } = useAppMode()
  const { data, isError } = useTodayFeed()
  const tickers = useMemo(
    () => data?.accounts.flatMap((account) => account.positions.flatMap((row) => (row.ticker ? [row.ticker] : []))) ?? null,
    [data],
  )
  return { offered: !lab, tickers, failed: isError && !data }
}

/** Today in Beijing: report days are Beijing days. */
export const beijingToday = () => fmtDate(new Date(), { timeZone: 'Asia/Shanghai' })
