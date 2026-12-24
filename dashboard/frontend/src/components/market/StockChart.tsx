// The daily chart of a stock or an index: the frame, the periods, what is drawn on top (averages, the owner's trades,
// the average cost, a plan, alerts), the same figures as a table, and the words that keep it honest: the source and
// its time, the adjustment, a last bar that still moves, bars that are missing or old, and trades that no candle
// can carry. The drawing itself is PriceCandles.tsx.
import { useMemo, useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { LineChart, Table2 } from 'lucide-react'
import { Badge, Button, ChartFrame, DataTable, MethodNote, cx, focusRing, numeric, useMediaQuery, useWidth, type Column } from '@/components/ui'
import { UNAVAILABLE, fmtCompact, fmtNumber, fmtPct, fmtQty, fmtTime, toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import {
  CANDLE_RANGES, barsRefreshMs, barsStaleMs, barsToFetch, candleChange, candleView, chartDigits, coverageNote, drawnWeekly, placeEvents, placeTrades, rangeDays, shortSource,
  viewSummary, type Candle, type ChartTrade, type RangeKey,
} from '@/features/market/candles'
import { useChartPrefs, type Overlay } from '@/features/market/chartPrefs'
import { currencyOf, tickerPriceDigits } from '@/features/market/format'
import { isUnadjusted, splitAdjusted } from '@/features/market/splits'
import { DISPLAY_ZONE } from '@/features/today/session'
import { barsKey, fetchBars } from '@/services/market'
import { AverageKey, GROUP_DASH, MarkKey, PriceCandles, SIZES, tradeLine } from './PriceCandles'
import { errorText } from './hooks'
import type { StockData } from './useStock'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

const DATES = 24
/** The readout above the plot, for the space kept while loading: one line under the switches, on a phone a small table. */
const READOUT = { desk: 56, phone: 156 }

const RANGES = CANDLE_RANGES.map(({ value, label }) => ({ value, label }))

function Toggle({ on, onClick, children }: { on: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={onClick}
      className={cx(
        'inline-flex h-6 items-center gap-1.5 whitespace-nowrap rounded-md px-2 text-caption transition-colors duration-[120ms] coarse:h-9 coarse:px-2.5',
        on ? 'bg-fg/[.08] text-fg' : 'text-fg-3 hover:text-fg [&>svg]:opacity-40',
        numeric, focusRing,
      )}
    >
      {children}
    </button>
  )
}

const Dash = ({ pattern }: { pattern: string }) => (
  <svg aria-hidden width={16} height={8} className="shrink-0"><line x1={0} x2={16} y1={4} y2={4} strokeWidth={1.25} strokeDasharray={pattern} className="stroke-accent" /></svg>
)

/** The candles as rows, newest first. */
function CandleTable({ rows, digits, unit, trades, weekly, height }: {
  rows: Candle[]; digits: number; unit: string | null; trades: Map<string, ChartTrade[]>; weekly: boolean; height: number
}) {
  const phone = useMediaQuery('(max-width: 639px)')
  const price = (value: number) => fmtNumber(value, { digits })
  const prices: Column<Candle>[] = [
    { key: 'open', header: t('开'), numeric: true, render: (row) => price(row.open) },
    { key: 'high', header: t('高'), numeric: true, render: (row) => price(row.high) },
    { key: 'low', header: t('低'), numeric: true, render: (row) => price(row.low) },
  ]
  const result: Column<Candle>[] = [
    { key: 'close', header: t('收'), numeric: true, render: (row) => <span className="font-medium">{price(row.close)}</span> },
    { key: 'change', header: t('涨跌幅'), numeric: true, render: (row) => {
      const change = candleChange(row)
      return change === null ? <span className="text-fg-3">—</span> : <span className={pnlTextClass(toneOf(change))}>{fmtPct(change, { signed: true })}</span>
    } },
  ]
  const columns: Column<Candle>[] = [
    { key: 'date', header: weekly ? t('一周') : t('日期'), render: (row) => (
      <span className={numeric}>{row.from === row.date ? row.date : t('{from} 至 {date}', { from: row.from, date: row.date.slice(5) })}{row.provisional && <span className="ml-2 text-caption text-warn">{t('盘中')}</span>}</span>
    ) },
    // The close and the change are in sight on a phone; the rest is a swipe away.
    ...(phone ? [...result, ...prices] : [...prices, ...result]),
    { key: 'volume', header: unit ? t('成交量（{unit}）', { unit }) : t('成交量'), numeric: true, hideBelow: 'sm', render: (row) => (row.volume === null ? <span className="text-fg-3">{UNAVAILABLE}</span> : fmtCompact(row.volume)) },
    ...(trades.size ? [{ key: 'trades', header: t('我的成交'), render: (row: Candle) => (
      <span className={cx('text-fg-2', numeric)}>{(trades.get(row.date) ?? []).map((trade) => `${tradeLine(trade, unit, digits)}${trade.estimated ? t('（估算）') : ''}`).join(t('；'))}</span>
    ) }] : []),
  ]
  return (
    <div className="-mx-4 border-y border-line">
      <DataTable caption={weekly ? t('周线') : t('日线')} columns={columns} rows={rows} rowKey={(row) => row.date} density="compact" maxHeight={height} />
    </div>
  )
}

export function StockChart({ ticker, name, stock }: { ticker: string; name: string; stock: StockData }) {
  const phone = useMediaQuery('(max-width: 639px)')
  const prefs = useChartPrefs()
  const [asTable, setAsTable] = useState(false)
  /** The width of the plot decides whether a long period is drawn by day or by week. */
  const [measure, width] = useWidth()
  const range: RangeKey = prefs.range ?? (phone ? '3m' : '6m')
  const days = barsToFetch(range)
  const query = useQuery({
    queryKey: barsKey(ticker, days),
    queryFn: ({ signal }) => fetchBars(ticker, days, signal),
    // Old bars are asked for again soon: the newer ones are often a few seconds away.
    staleTime: (current) => barsStaleMs(current.state.data),
    refetchInterval: (current) => barsRefreshMs(current.state.data),
    // Another period of the same stock: what is there stays, dimmed, until the new bars come.
    placeholderData: (previous) => previous,
    retry: false,
  })
  const data = query.data
  const weekly = drawnWeekly(rangeDays(range), Math.max(0, width - 56))
  const raw = Boolean(data && !stock.index && isUnadjusted(data))
  const { bars, applied } = useMemo(
    () => (raw ? splitAdjusted(data!.bars, stock.splits) : { bars: data?.bars ?? [], applied: [] }),
    [raw, data, stock.splits],
  )
  const view = useMemo(
    () => (data ? candleView(bars, rangeDays(range), { weekly, provisional: data.last_bar_provisional }) : null),
    [data, bars, range, weekly],
  )
  const summary = view && viewSummary(view)
  const digits = useMemo(() => chartDigits(data?.bars ?? [], tickerPriceDigits(ticker, data?.currency ?? currencyOf(ticker))), [data, ticker])
  const unit = data?.volume_label === undefined ? (stock.index ? null : t('股')) : data.volume_label
  const shows = (overlay: Overlay) => !prefs.hidden.includes(overlay)
  const has = { cost: false, plan: false, alert: false }
  for (const level of stock.levels) has[level.group] = true
  const levels = useMemo(() => stock.levels.filter((level) => !prefs.hidden.includes(level.group)), [stock.levels, prefs.hidden])
  const showTrades = !prefs.hidden.includes('trades')
  const trades = useMemo(() => (showTrades ? stock.trades : []), [showTrades, stock.trades])
  const events = useMemo(() => (showTrades ? stock.corporate : []), [showTrades, stock.corporate])
  const placed = useMemo(() => (view ? placeTrades(stock.trades, view) : null), [view, stock.trades])
  const corporate = useMemo(() => (view ? placeEvents(stock.corporate, view).flatMap((item) => item.events) : []), [view, stock.corporate])
  const marked = placed?.marks.reduce((count, mark) => count + mark.trades.length, 0) ?? 0
  const estimated = placed?.marks.some((mark) => mark.trades.some((trade) => trade.estimated)) ?? false
  const byDay = useMemo(() => {
    const map = new Map<string, ChartTrade[]>()
    for (const mark of placed?.marks ?? []) {
      const { date } = view!.candles[mark.index]
      map.set(date, [...(map.get(date) ?? []), ...mark.trades])
    }
    return map
  }, [placed, view])

  const sizes = phone ? SIZES.phone : SIZES.desk
  const drawing = sizes.plot + sizes.gap + sizes.strip + DATES
  const state = query.isPending ? 'loading' : query.isError && !data ? 'error' : view && view.candles.length > 1 ? 'ready' : 'empty'
  // The frame adds 32 px of its own to the height it is given, and on a phone the 60 px of a one-figure readout.
  // A failure needs no more room than its words.
  const height = state === 'ready' ? undefined : state === 'loading' ? drawing + (phone ? READOUT.phone - 60 : READOUT.desk) - 32 : 200
  const fetched = data ? fmtTime(data.fetched_at, { timeZone: DISPLAY_ZONE }) : ''
  const note = data ? coverageNote(data, `${data.fetched_at.slice(0, 10)} ${fetched}`) : null
  const label = `${name} ${weekly ? t('周线') : t('日线')}`
  const price = (value: number) => fmtNumber(value, { digits })
  /** Splits whose earlier prices are on this chart, or in its averages. */
  const divided = applied.map((split) => t('{date} 之前的价格已除以 {ratio}', { date: split.date, ratio: fmtQty(split.ratio) })).join(t('，'))

  // The levels are named on the plot itself: a phone's switches leave their line out and stay on one row.
  const key = (pattern: string) => !phone && <Dash pattern={pattern} />
  const toggles = (
    <div role="group" aria-label={t('图上显示')} className="-ml-2 flex min-w-0 flex-wrap items-center gap-1">
      <Toggle on={shows('averages')} onClick={() => prefs.toggle('averages')}><AverageKey length={20} />{t('均线')}</Toggle>
      {marked + corporate.length > 0 && (
        <Toggle on={shows('trades')} onClick={() => prefs.toggle('trades')}><MarkKey kind="buy" /><span className="-ml-1"><MarkKey kind="sell" /></span>{tx('成交 {marked}', { marked })}</Toggle>
      )}
      {has.cost && <Toggle on={shows('cost')} onClick={() => prefs.toggle('cost')}>{tx('{key}成本', { key: key(GROUP_DASH.cost) })}</Toggle>}
      {has.plan && <Toggle on={shows('plan')} onClick={() => prefs.toggle('plan')}>{tx('{key}计划', { key: key(GROUP_DASH.plan) })}</Toggle>}
      {has.alert && <Toggle on={shows('alert')} onClick={() => prefs.toggle('alert')}>{tx('{key}提醒', { key: key(GROUP_DASH.alert) })}</Toggle>}
    </div>
  )

  const marks = !asTable && showTrades && marked + corporate.length > 0 && (
    <ul aria-label={t('标记')} className="flex flex-wrap gap-x-4 gap-y-1 text-caption text-fg-3">
      <li className="inline-flex items-center gap-1.5"><MarkKey kind="buy" />{t('买入')}</li>
      <li className="inline-flex items-center gap-1.5"><MarkKey kind="sell" />{t('卖出')}</li>
      {estimated && <li className="inline-flex items-center gap-1.5"><MarkKey kind="buy" estimated />{t('由快照推算')}</li>}
      {corporate.length > 0 && <li className="inline-flex items-center gap-1.5"><MarkKey kind="event" />{t('分红、拆股')}</li>}
    </ul>
  )

  const caption = data && summary && (
    <div className={cx('flex flex-col gap-1.5', numeric)}>
      <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span className="text-fg-2">{tx('{from} 至 {date}', { from: summary.first.from, date: summary.last.date })}</span>
        <span>{t('区间涨跌')}{' '}<span className={summary.change === null ? undefined : cx('font-medium', pnlTextClass(toneOf(summary.change)))}>{summary.change === null ? UNAVAILABLE : fmtPct(summary.change, { signed: true })}</span></span>
        <span>{t('最高')}{' '}<span className="text-fg-2">{price(view!.candles[summary.high].high)}</span></span>
        <span>{t('最低')}{' '}<span className="text-fg-2">{price(view!.candles[summary.low].low)}</span></span>
        {weekly && <span>{t('每根为一周')}</span>}
      </p>
      <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span title={data.adjust_note || undefined}>{applied.length ? t('拆股已折算，分红不复权') : data.adjust_label}</span>
        <span aria-hidden>·</span>
        <span title={data.source}>{shortSource(data.source)}</span>
        <span aria-hidden>·</span>
        <span>{tx('{fetched} 取得', { fetched })}</span>
        {data.last_bar_provisional && <Badge tone="warn" title={t('最后一根是今天尚未收盘的数据，画成空心，收盘前还会变化')}>{t('最后一根为盘中数据')}</Badge>}
        {!data.coverage.complete && !note && <Badge tone="warn" title={t('返回的交易日少于请求（例如上市不久），或最新一根不够新')}>{t('数据不完整')}</Badge>}
        <MethodNote>
          <p>{t('MA5、MA20、MA60 是最近 5、20、60 个交易日收盘价的平均（周线上也按日算，不画 MA5），不够天数时不画。')}</p>
          {data.adjust_note && <p>{data.adjust_note}</p>}
          {divided && <p>{tx('数据源给的是不复权的价格。按账本里的拆股，{divided}：K 线、均线、区间涨跌、最高和最低都按现在的股数算。成交量仍是当时的股数。', { divided })}</p>}
          {!stock.index && <p>{t('蓝色的是你自己的：成交、成本、计划和提醒。▲ 买入在当天最低价下面，▼ 卖出在最高价上面，空心的由每日快照推算。成交写的是真实价格；日线复权之后，早先的成交价可能不在那天的高低之间。')}</p>}
          <p>{t('成本、计划和提醒的名字和价格写在右边的价格轴上。离现价太远的不画线，只在轴上写出价格，箭头表示在上面还是下面。')}</p>
        </MethodNote>
      </p>
      {note && <p className="text-warn">{note}</p>}
      {corporate.length > 0 && (
        <p>
          {tx('这段时间有 {list}。{rawPart}', { list: corporate.map((event) => `${event.date} ${event.text}`).join(t('；')), rawPart: !raw ? t('日线已复权，成交标记是当时的真实价格。')
            : divided ? t('为了前后可比，{divided}；成交标记仍是当时的真实价格。', { divided })
              : t('日线没有复权，除权除息日的跳空不全是涨跌。') })}
        </p>
      )}
      {corporate.length === 0 && divided && <p>{tx('{divided}（账本记有拆股）。', { divided })}</p>}
      {placed && placed.missing.length > 0 && (
        <p>{tx('另有 {count} 笔成交，当天没有日线，图上没有标记：{list}{countPart}。', { count: placed.missing.length, list: placed.missing.slice(0, 3).map((trade) => `${trade.date} ${tradeLine(trade, unit, digits)}`).join(t('；')), countPart: placed.missing.length > 3 ? t(' 等') : '' })}</p>
      )}
      {stock.events.isError && !stock.events.data && <p className="text-warn">{tx('账本暂时读不到，图上没有你的成交：{errorText}', { errorText: errorText(stock.events.error) })}</p>}
      {stock.review.isError && !stock.review.data && <p>{t('账本开始之前的成交没有读到，图上只有账本里的成交。')}</p>}
    </div>
  )

  return (
    <ChartFrame
      title={weekly ? t('周线') : t('日线')}
      ranges={RANGES}
      range={range}
      onRangeChange={(value) => prefs.setRange(value as RangeKey)}
      state={state}
      message={query.isError ? errorText(query.error) : t('日线不足两天，画不出走势。')}
      onRetry={() => void query.refetch()}
      height={height}
      busy={query.isPlaceholderData}
      caption={caption}
      actions={(
        <Button size="sm" variant="ghost" icon={asTable ? LineChart : Table2} aria-pressed={asTable} disabled={state !== 'ready'} onClick={() => setAsTable((on) => !on)}>
          {asTable ? t('看图') : t('查看表格')}
        </Button>
      )}
    >
      {view && (
        <div ref={measure} className="flex min-w-0 flex-col gap-2">
          {!asTable && (
            <div className="flex min-w-0 flex-wrap items-center justify-between gap-x-6 gap-y-1">
              {toggles}
              {!phone && marks}
            </div>
          )}
          {asTable ? (
            <CandleTable rows={[...view.candles].reverse()} digits={digits} unit={unit} trades={byDay} weekly={weekly} height={drawing} />
          ) : (
            <PriceCandles label={label} view={view} digits={digits} volumeUnit={unit} averages={shows('averages')} trades={trades} events={events} levels={levels} />
          )}
          {phone && marks}
        </div>
      )}
    </ChartFrame>
  )
}
