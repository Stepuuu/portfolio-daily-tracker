// The chosen stock before a run: what holding it over the chosen period was like, which is what a method has to beat, and its stored prices
// with the lines the chosen method looks at. Without stored prices the same frame says so and offers to fetch them.
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { cx, focusRing, numeric, toast } from '@/components/ui'
import { toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import type { UpdateJob } from '@/features/backtest/contract'
import { useDraft } from '@/features/backtest/draft'
import { periodText, sameStock } from '@/features/backtest/form3'
import { levelsFor, linesFor, periodStart, spanOf } from '@/features/backtest/result3'
import { stockTitle } from '@/features/backtest/run3'
import { BACKTEST_KEY, CATALOG_KEY, fetchCatalog, fetchSeries, fetchStats, fetchUpdate, refusal, seriesKey, startUpdate, statsKey, updateKey } from '@/services/backtest'
import { t, tc } from '@/lib/i18n'
import { useDebounced, useToday } from '../hooks'
import { dayChange } from '../shared/chartData'
import { changeText, digitsOf, priceText, shareText } from '../shared/chartWords'
import { LinkedChart } from '../shared/LinkedChart'
import { ChartPlace, NoBars, Unreachable } from '../shared/PageStates'
import { useSpace } from '../shared/space'
import type { RunControl } from '../shared/useRunControl'
import { Figures, Gain } from './parts'

/** Fetches the prices of one stock and says when they are there. */
function useDownload(ticker: string) {
  const client = useQueryClient()
  const [job, setJob] = useState<UpdateJob | null>(null)
  const open = job?.status === 'running'
  const query = useQuery({ queryKey: updateKey(job?.id ?? ''), queryFn: ({ signal }) => fetchUpdate(job!.id, signal), enabled: open, refetchInterval: 700 })
  useEffect(() => { if (query.data && query.data.id === job?.id) setJob(query.data) }, [query.data])
  useEffect(() => { if (job?.status === 'done') void client.invalidateQueries({ queryKey: [...BACKTEST_KEY] }) }, [job?.status])
  const mine = job?.items.some((item) => sameStock(item.ticker, ticker)) ? job : null
  const start = async () => {
    try {
      setJob(await startUpdate([ticker]))
    } catch (exc) {
      toast.warn(t('没有开始下载：{message}', { message: refusal(exc).message }))
    }
  }
  return { job: mine, start: () => void start() }
}

export function StockChart({ control, readOnlyReason }: { control: RunControl; readOnlyReason?: string }) {
  const { form, method } = control
  const ticker = form.ticker.trim()
  const today = useToday()
  const phone = useSpace() === 'phone'
  const { start, end } = periodStart(form, today)
  const lines = useDebounced(linesFor(method, form.params), 300)
  const levels = useMemo(() => levelsFor(method, form.params), [method, form.params])
  const series = useQuery({
    queryKey: seriesKey(ticker, start, end, lines), queryFn: ({ signal }) => fetchSeries(ticker, start, end, signal, lines), staleTime: 60_000, retry: 1,
    // Another period or another number of days keeps the picture until the new one is there; another stock does not.
    placeholderData: (before) => (before?.ticker === ticker ? before : undefined),
  })
  const stats = useQuery({ queryKey: statsKey(ticker), queryFn: ({ signal }) => fetchStats(ticker, signal), staleTime: 60_000, retry: false })
  const { job, start: download } = useDownload(ticker)
  const data = series.data
  const bars = data && data.dates.length > 0 ? data : null
  // A code typed or given by a link gets its name from the service.
  useEffect(() => {
    const now = useDraft.getState().form
    if (data?.name && now.ticker.trim() === ticker && !now.name) useDraft.getState().change({ name: data.name })
  }, [data?.name, ticker])
  const name = stockTitle({ ticker, name: form.name ?? data?.name })
  const events = useMemo(() => bars?.events ?? [], [bars])
  const last = bars ? bars.dates.length - 1 : 0
  const gain = bars ? changeText(dayChange(bars, last)) : null
  const span = stats.data?.spans.find(({ key }) => key === spanOf(form.period))
  // The name the row of a result has. Dividends that nobody asked for yet are not in it, and it says so.
  const plainName = span?.dividends === false ? t('价格（不含分红）') : t('价格（含分红）')
  const priceName = span?.dividends === false ? t('{period}价格（不含分红）', { period: periodText(form) }) : t('{period}价格（含分红）', { period: periodText(form) })
  const catalog = useQuery({ queryKey: CATALOG_KEY
, queryFn: ({ signal }) => fetchCatalog(signal), staleTime: 60_000, retry: 1 })
  const kind = catalog.data?.items.find((item) => sameStock(item.ticker, ticker))?.kind
  const digits = digitsOf(data?.currency ?? control.currency, kind)

  return (
    <section aria-label={name} className="flex min-w-0 flex-col gap-2">
      <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-2">
        <div className="min-w-0">
          <h2 className="flex flex-wrap items-baseline gap-x-2.5 text-title font-medium text-fg">
            {name}
            {bars && <span className={cx('text-title font-normal', numeric)}>{priceText(bars.close[last], digits)} <span className={cx('text-body', pnlTextClass(toneOf(gain!)))}>{gain}</span></span>}
          </h2>
          <p className={cx('text-caption text-fg-3', numeric)}>
            {bars ? <>{t('行情到 {day}', { day: bars.dates[last] })}{bars.provisional_last && t('（当天还没有收盘）')} · <Link to={`/backtest/data?ticker=${encodeURIComponent(ticker)}`} className={cx('rounded-sm hover:text-fg hover:underline', focusRing)}>{t('看数据')}</Link></> : ' '}
          </p>
        </div>
        {span && (
          <div className="min-w-0" title={span.problem ?? undefined}>
          <Figures
            label={priceName}
            items={[
              { name: phone ? plainName : priceName, says: span.problem ?? t('从 {day} 的收盘价算起，没有扣费用。方法要跑赢的就是它。', { day: span.start }), value: <Gain value={span.total_return} />, more: phone ? undefined : t('{day} 起', { day: span.start }) },
              ...(phone ? [] : [{ name: t('平均每年'), value: <Gain value={span.annualized_return} /> }]),
              { name: t('最大回撤'), value: changeText(span.max_drawdown) },
              ...(phone ? [] : [{ name: tc('core', '波动'), says: t('每天涨跌的大小，折成一年。越大越颠簸。'), value: shareText(span.volatility) }]),
              ...(stats.data?.dividend_yield ? [{ name: t('近一年分红'), value: changeText(stats.data.dividend_yield).replace('+', '') }] : []),
            ]}
          />
          {phone && <p className={cx('mt-1 text-caption text-fg-3', numeric)}>{t('{period}，从 {day} 的收盘价算起', { period: periodText(form), day: span.start })}</p>}
          </div>
        )}
      </div>
      {bars ? <LinkedChart input={bars} layout="start" name={name} currency={bars.currency} kind={kind} events={events} levels={levels} />
        : series.isError && !data ? <Unreachable error={refusal(series.error)} what={t('读不到这只股票的行情')} onRetry={() => void series.refetch()} />
          : data || job ? <NoBars name={form.name ?? data?.name ?? ticker.split(':').pop()!} onRun={() => control.run()} onDownload={download} job={job} note={data?.note} readOnlyReason={readOnlyReason} />
            : <ChartPlace><p role="status" className="animate-delayed-in text-table text-fg-3">{t('正在读取…')}</p></ChartPlace>}
    </section>
  )
}
