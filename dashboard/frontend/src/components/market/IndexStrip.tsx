// The main indexes at the top of 行情: one strip of six, each leading to its own page with the candle chart. The price
// is polled like Today; the small line is the last three months of daily closes. A missing price says 不可用, or shows
// the last daily close when there is one.
import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import { useQueries, useQuery, type Query } from '@tanstack/react-query'
import { InlineAlert, Button, Skeleton, cx, focusRing, numeric } from '@/components/ui'
import { linePath, xScale, yScale } from '@/lib/chart'
import { UNAVAILABLE, fmtDate, fmtNumber, fmtPct, fmtTime, toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { INDEX_STRIP, closeItem, stripItems, type StripItem } from '@/features/market/indices'
import { barsRefreshMs, barsStaleMs, type BarsPayload } from '@/features/market/candles'
import { requestQueue } from '@/features/market/queue'
import { watchPollMs } from '@/features/market/watchlist'
import { DISPLAY_ZONE, sourceLabel } from '@/features/today/session'
import { useAppMode } from '@/components/shell/useAppMode'
import { stockHref } from '@/components/stock'
import { httpStatus } from '@/services/api'
import { QUOTES_KEY, barsKey, fetchBars, fetchQuotes } from '@/services/market'
import { errorText, useSession } from './hooks'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

const TICKERS = INDEX_STRIP.map((item) => item.ticker)
/** Trading days in the small line. */
const LINE_DAYS = 66
const LINE = { width: 56, height: 24 }
/** The lines are an extra: two at a time, and none waits long, so that they never hold up another page's requests. */
const inTurn = requestQueue(2)
const LINE_TIMEOUT = 8_000

type LineQuery = Query<BarsPayload>

/** The last months as a line, for its shape only: the figures are beside it and on the index's page. */
function Sparkline({ bars }: { bars: BarsPayload | undefined }) {
  const path = useMemo(() => {
    const closes = (bars?.bars ?? []).slice(-LINE_DAYS).flatMap((bar) => (bar.close === null ? [] : [bar.close]))
    if (closes.length < 10) return null
    const min = Math.min(...closes)
    const max = Math.max(...closes)
    const y = yScale({ min, max: max > min ? max : min + 1 }, LINE.height - 2)
    return linePath(closes, xScale(closes.length, LINE.width), (value) => 1 + y(value))
  }, [bars])
  if (!path) return null
  return (
    <svg aria-hidden width={LINE.width} height={LINE.height} className="shrink-0 overflow-visible">
      <path d={path} fill="none" strokeWidth={1.25} strokeLinejoin="round" className="stroke-fg-3" />
    </svg>
  )
}

function Card({ item, loading, bars }: { item: StripItem; loading: boolean; bars: BarsPayload | undefined }) {
  return (
    <Link
      to={stockHref(item.ticker)}
      // This index's own source and exchange time, then the reason it is not live.
      title={[item.label, item.meta, item.title].filter(Boolean).join(' · ')}
      className={cx('flex h-full min-w-0 flex-col gap-0.5 px-4 py-3 transition-colors duration-[120ms] hover:bg-surface-2', numeric, focusRing, 'focus-visible:-outline-offset-2')}
    >
      <span className="flex items-baseline justify-between gap-2 text-table">
        <span className="truncate text-fg-2">{item.label}</span>
        {!loading && item.changePct !== null && (
          <span className={cx('shrink-0', pnlTextClass(toneOf(item.changePct)))}>{fmtPct(item.changePct, { signed: true, exact: true })}</span>
        )}
      </span>
      <span className="flex h-7 items-center justify-between gap-2">
        {loading ? <Skeleton w={84} h={16} /> : item.price === null
          ? <span className="text-body text-fg-3">{UNAVAILABLE}</span>
          : <span className="text-title text-fg">{fmtNumber(item.price)}</span>}
        <Sparkline bars={bars} />
      </span>
      <span className={cx('truncate text-caption', item.warn && item.price !== null ? 'text-warn' : 'text-fg-3')}>
        {loading ? ' ' : item.price === null ? t('没有取得行情') : item.state ?? item.meta ?? ' '}
      </span>
    </Link>
  )
}

export function IndexStrip() {
  const { demo } = useAppMode()
  const session = useSession()
  const query = useQuery({
    queryKey: [...QUOTES_KEY, 'indices'],
    queryFn: ({ signal }) => fetchQuotes(TICKERS, signal),
    refetchInterval: () => watchPollMs(TICKERS, session),
  })
  // Asked for once the prices are there: the lines are an extra, and a source that fails leaves its card without one.
  const lines = useQueries({
    queries: TICKERS.map((ticker) => ({
      queryKey: barsKey(ticker, LINE_DAYS),
      queryFn: ({ signal }: { signal: AbortSignal }) => inTurn(() => fetchBars(ticker, LINE_DAYS, signal, LINE_TIMEOUT), signal),
      enabled: !query.isPending, retry: false,
      staleTime: (current: LineQuery) => (barsStaleMs(current.state.data) ? 30 * 60_000 : 0),
      // The backend goes on after the browser gave up: a minute later the answer is there. A refusal stays one.
      refetchInterval: (current: LineQuery) => (current.state.error && !current.state.data
        ? httpStatus(current.state.error) === undefined && 60_000
        : Math.max(60_000, barsRefreshMs(current.state.data))),
    })),
  })
  const data = query.data
  const today = data ? fmtDate(data.as_of, { timeZone: DISPLAY_ZONE }) : null
  if (query.isError && !data) {
    return (
      <InlineAlert tone="warn" title={t('指数行情暂时无法读取')} action={<Button size="sm" onClick={() => void query.refetch()}>{t('重试')}</Button>}>
        {errorText(query.error)}
      </InlineAlert>
    )
  }
  const all = stripItems(data?.quotes, today, session).map((item, index) => ({ item: closeItem(item, lines[index].data), line: lines[index] }))
  // The demo has invented prices for some indexes only: the others are named under the cards, not shown empty.
  const absent = (entry: typeof all[number]) => demo && Boolean(data) && entry.item.price === null && entry.line.isError
  const shown = all.filter((entry) => !absent(entry))
  return (
    <section aria-label={t('指数')} className="flex min-w-0 flex-col gap-1.5">
      <div className="overflow-clip rounded-lg border border-line bg-surface">
        {/* Six in a row where each has 160 px, else three and three. */}
        <ul aria-label={t('主要指数')} className="-mb-px -mr-px grid grid-cols-2 md:grid-cols-[repeat(auto-fit,minmax(clamp(16%,(60rem_-_100%)*999,33%),1fr))]">
          {shown.map(({ item, line }) => (
            <li key={item.ticker} className="min-w-0 border-b border-r border-line max-md:last:odd:col-span-2">
              <Card item={item} loading={!data || (item.price === null && line.isPending)} bars={line.data} />
            </li>
          ))}
        </ul>
      </div>
      {data && (
        <p className={cx('text-caption text-fg-3', numeric)} title={t('指数行情的来源和取得时间（北京时间）')}>
          {tx('{sourceLabel} {as_of} 取得，点开看日线{count}', { sourceLabel: sourceLabel(data.source), as_of: fmtTime(data.as_of, { timeZone: DISPLAY_ZONE }), count: shown.length < all.length && t('；演示数据里没有{list}', { list: all.filter(absent).map(({ item }) => item.label).join(t('、')) }) })}
        </p>
      )}
    </section>
  )
}
