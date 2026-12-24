// The net assets over time in Today's hero: the saved days as a line with the money put in as a dashed one,
// and where they stand now as a separate marked point. Read only (`GET /api/tracker/performance`).
import { useEffect, useMemo, useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { ChartFrame, TimeSeries, cx, focusRing } from '@/components/ui'
import { axisAmount, fmtAmount } from '@/lib/format'
import { keepOf, lastOf } from '@/features/today/firstScreen'
import { CURVE_RANGES, MIN_DAYS, chartPosition, curveOf, recordLine, type CurveRange, type RecordLine } from '@/features/today/history'
import { readPerformance, performanceKey } from '@/services/performance'
import { getApiErrorMessage } from '@/services/api'
import { t, tc } from '@/lib/i18n'

/** Saved once a day after the close: no need to ask often. */
const FRESH = 300_000

export interface HistoryState {
  /** ready: there is a line to draw; loading: not answered yet; none: nothing saved, or it cannot be read. */
  state: 'ready' | 'loading' | 'none'
  /** Why it could not be read; null otherwise. */
  error: string | null
  line: RecordLine | null
  retry: () => void
  /** While loading: this browser saw a curve last time, so its space is held. A new portfolio has none for days. */
  expected: boolean
  /** This browser never saw the page: nothing says yet how high its first screen will be. */
  first: boolean
}

/** The whole history, once: whether there is a curve, and the figures that never follow its range. */
export function useHistory(today: string | null, enabled: boolean): HistoryState {
  const all = useQuery({
    queryKey: performanceKey({ range: 'all' }), queryFn: ({ signal }) => readPerformance({ range: 'all' }, signal),
    enabled, staleTime: FRESH,
  })
  const enough = (all.data?.points.length ?? 0) >= MIN_DAYS
  const [had] = useState(() => lastOf('curve', 1))
  const read = all.data !== undefined
  useEffect(() => {
    if (read) keepOf('curve', enough ? 1 : 0)
  }, [read, enough])
  return {
    state: enough ? 'ready' : enabled && all.isPending ? 'loading' : 'none',
    error: all.isError && !all.data ? getApiErrorMessage(all.error) : null,
    line: useMemo(() => recordLine(all.data, today), [all.data, today]),
    retry: () => void all.refetch(),
    expected: had === 1,
    first: had === null,
  }
}

export interface HistoryCurveProps {
  /** The net assets on screen now; null when they are not known. */
  now: string | null
  /** A market held is trading: the point is 盘中, otherwise 现在. */
  moving: boolean
  /** The whole history is still on its way. */
  loading: boolean
  className?: string
}

export function HistoryCurve({ now, moving, loading, className }: HistoryCurveProps) {
  const [range, setRange] = useState<CurveRange>('3m')
  const query = useQuery({
    queryKey: performanceKey({ range }), queryFn: ({ signal }) => readPerformance({ range }, signal),
    enabled: !loading, staleTime: FRESH, placeholderData: keepPreviousData,
  })
  const curve = useMemo(() => curveOf(query.data?.points ?? []), [query.data])
  const enough = curve.dates.length >= MIN_DAYS
  const live = useMemo(
    () => (now === null ? undefined : { value: chartPosition(now), display: fmtAmount(now, 'CNY').text, label: moving ? t('盘中') : t('现在') }),
    [now, moving],
  )
  return (
    <ChartFrame
      bare
      className={cx('[&_h2]:text-table [&_h2]:font-medium [&_h2]:text-fg-2', className)}
      title={t('总资产走势')}
      ranges={CURVE_RANGES}
      range={range}
      onRangeChange={(value) => setRange(value as CurveRange)}
      legend={[{ id: 'value', label: t('每日收盘后'), tone: 'own' }, { id: 'contributed', label: tc('curve', '累计净投入'), tone: 'basis' }]}
      height={180}
      readoutFigures={2}
      state={loading || query.isPending ? 'loading' : query.isError && !query.data ? 'error' : enough ? 'ready' : 'empty'}
      message={query.isError && !query.data ? t('这段时间的记录暂时读不到：{getApiErrorMessage}', { getApiErrorMessage: getApiErrorMessage(query.error) }) : t('这段时间的记录还不够画线，换一个更长的范围。')}
      onRetry={() => void query.refetch()}
      busy={query.isPlaceholderData}
      caption={<Link to="/tracker" className={cx('rounded-sm text-table text-accent underline-offset-4 hover:underline', focusRing)}>{t('看收益与回撤')}</Link>}
    >
      <TimeSeries
        label={t('总资产走势')}
        dates={curve.dates}
        lines={[
          { id: 'value', label: t('总资产'), tone: 'own', values: curve.values, display: curve.valueText },
          { id: 'contributed', label: tc('curve', '累计净投入'), tone: 'basis', values: curve.contributed, display: curve.contributedText },
        ]}
        live={live}
        formatAxis={axisAmount}
      />
    </ChartFrame>
  )
}
