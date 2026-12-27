// The bars of one stock: candles by day, week or month, volume, and the lines that are switched on; dividends and splits with what was
// paid, and the days the checks have doubts about. One crosshair reads every pane; a stretch can be measured.
import { forwardRef, useCallback, useEffect, useImperativeHandle, useMemo, useRef, useState } from 'react'
import { MoreHorizontal, Ruler } from 'lucide-react'
import { Button, Checkbox, IconButton, Popover, SegmentedControl, cx, dayLabel, numeric } from '@/components/ui'
import type { DataQuality, DataSeries } from '@/features/backtest/contract'
import {
  GUIDES, around, barOf, barsOf, doubtDays, drawnScales, eventShort, isColumns, linePanes, onBars, sameDays, spanOf, spanViews, timesBy,
  type Bars, type Indicator, type PriceView, type SpanId, type Step, type View,
} from '@/features/backtest/bars3'
import { currencySymbol, fmtNumber, type InstrumentKind } from '@/lib/format'
import { t, tc } from '@/lib/i18n'
import { dayChange, drawnApart, lastSeen, measure } from '../shared/chartData'
import { DATES, labelStrip, methodLine, type LineLook } from '../shared/chartTheme'
import { changeText, chartWords, digitsOf, plainText, priceText, volumeText } from '../shared/chartWords'
import { MeasureLayer } from '../shared/MeasureLayer'
import { useSpace, useTall } from '../shared/space'
import { BarLine, PaneFigures, type DrawnIndicator } from './BarsReadout'
import { IndicatorMenu } from './IndicatorMenu'
import { TimeChart, type TimeChartHandle } from './TimeChart'
import type { DayMark } from './dayMarks'
import type { DrawnLine, DrawnPane, TimeScene } from './timeEngine'
import { useChartSettings } from './chartSettings'

export interface BarsChartHandle {
  /** Shows a day by day, whatever step was drawn before, and puts the crosshair on it. */
  goDay: (day: string) => void
  focus: () => void
}

export interface BarsChartProps {
  series: DataSeries
  /** "贵州茅台 600519", for a screen reader. */
  name: string
  kind?: InstrumentKind
  quality?: Pick<DataQuality, 'checks'> | null
  /** Older days are stored than were read: 全部 asks for them. */
  onWhole?: () => void
  /** ↑ and ↓: the stock before and after this one in the list. */
  onStock?: (step: 1 | -1) => void
  /** What was drawn is from before a change. */
  loading?: boolean
}

const STEPS: { value: Step; label: string }[] = [{ value: 'day', label: tc('chart', '日') }, { value: 'week', label: tc('chart', '周') }, { value: 'month', label: tc('chart', '月') }]
const PRICES: { value: PriceView; label: string }[] = [{ value: 'qfq', label: t('前复权') }, { value: 'traded', label: t('真实价格') }]
/** A phone has room for five. */
const PHONE_SPANS: SpanId[] = ['3m', '1y', '3y', '10y', 'all']
/** A button that is switched on. */
export const PRESSED = 'bg-surface-3 text-fg ring-1 ring-inset ring-line-input hover:bg-surface-3'
const HEIGHTS = { desk: { price: 300, volume: 52, own: 76 }, phone: { price: 208, volume: 46, own: 62 } }

/** Averages in the colours of the method lines; a band and a channel stay in the background, however many lines they have. */
const MORE_LOOKS: LineLook[] = [
  { token: 'chart-2', width: 1, style: 'dashed' }, { token: 'chart-3', width: 1, style: 'solid' }, { token: 'text', width: 1, style: 'dotted' }, { token: 'chart-2', width: 1, style: 'dotted' },
]
const lookOf = (at: number): LineLook => (at < 3 ? methodLine(at) : MORE_LOOKS[(at - 3) % MORE_LOOKS.length])
const BEHIND: Record<string, LineLook> = { boll: { token: 'text-3', width: 1, style: 'solid' }, channel: { token: 'text-3', width: 1, style: 'dashed' } }
/** The lines of one band share a look: they belong together. */
const family = ({ key }: Indicator): string => (key.startsWith('boll_') ? 'boll' : /^(highest|lowest)/.test(key) ? 'channel' : key)

/** Lines on the bars of the step, each with its look. */
function looked(lines: Indicator[], bars: Bars, own = false): DrawnIndicator[] {
  const seen = new Map<string, number>()
  return lines.map((line) => {
    const name = family(line)
    if (!(name in BEHIND) && !seen.has(name)) seen.set(name, seen.size)
    const at = seen.get(name) ?? 0
    return { ...line, values: onBars(line.values, bars), look: BEHIND[name] ?? (own && at === 2 ? BEHIND.boll : lookOf(at)) }
  })
}

export const BarsChart = forwardRef<BarsChartHandle, BarsChartProps>(function BarsChart({ series, name, kind, quality = null, onWhole, onStock, loading = false }, ref) {
  const { step, spans: lastSpans, view, log, set } = useChartSettings()
  const space = useSpace()
  const phone = space === 'phone'
  const chart = useRef<TimeChartHandle>(null)
  const [measuring, setMeasuring] = useState(false)
  const [at, setAt] = useState<number | null>(null)
  const [shown, setShown] = useState<View | null>(null)
  const { dates, currency } = series
  const digits = digitsOf(currency, kind)
  // Without a dividend or a split the two kinds of prices are one: an index, a new listing.
  const tall = useTall()
  const adjusted = useMemo(() => series.factor.some((value) => value !== series.factor[0]), [series.factor])
  const prices: PriceView = adjusted ? view : 'traded'

  const bars = useMemo(() => barsOf(series, step), [series, step])
  const drawnBy = useMemo(() => drawnScales(bars, prices), [bars, prices])
  const last = bars.dates.length - 1
  const doubts = useMemo(() => doubtDays(quality), [quality])

  // What happened, by the bar it falls in.
  const happened = useMemo(() => {
    const events = new Map<number, DataSeries['events']>()
    const asked = new Map<number, string[]>()
    for (const event of series.events) if (event.date >= dates[0] && event.date <= dates[dates.length - 1]) events.set(barOf(bars, event.date), [...events.get(barOf(bars, event.date)) ?? [], event])
    for (const [day, names] of doubts) if (day >= dates[0] && day <= dates[dates.length - 1]) asked.set(barOf(bars, day), [...new Set([...asked.get(barOf(bars, day)) ?? [], ...names])])
    return { events, asked }
  }, [series.events, doubts, bars, dates])

  const lines = useMemo(() => {
    const { price, volume, own } = linePanes(series.indicators ?? [])
    return { price: looked(price, bars), volume: looked(volume, bars, true), own: own.map(({ id, lines: mine }) => ({ id, lines: looked(mine, bars, true) })) }
  }, [series.indicators, bars])

  const scene = useMemo<TimeScene>(() => {
    const size = HEIGHTS[phone ? 'phone' : 'desk']
    // An indicator of its own takes a little of what the window has to give.
    const price = size.price + Math.max(0, tall - lines.own.length * 20)
    const words = chartWords(() => bars.dates, currency, kind)
    const drawn = (line: DrawnIndicator, by?: number[]): DrawnLine => ({ key: line.key, look: line.look, columns: isColumns(line), values: by ? timesBy(line.values, by) : line.values })
    // An indicator in money (a line on the candles, MACD, ATR) is in the prices of its day and is drawn on their scale.
    const scaled = (line: DrawnIndicator) => drawn(line, line.scale === 'price' ? drawnBy.price : undefined)
    const panes: DrawnPane[] = [
      {
        id: 'price', height: price, log, value: (value) => fmtNumber(value, { digits }), mark: words.priceMark, margins: { top: 0.13, bottom: 0.09 }, lines: lines.price.map(scaled), // exact-ok: a label of the axis
        candles: { open: timesBy(bars.open, drawnBy.price), high: timesBy(bars.high, drawnBy.price), low: timesBy(bars.low, drawnBy.price), close: timesBy(bars.close, drawnBy.price) },
      },
      { id: 'volume', height: size.volume, value: words.volume, mark: () => '', margins: { top: labelStrip(size.volume), bottom: 0 }, volume: timesBy(bars.volume, drawnBy.shares), lines: lines.volume.map((line) => drawn(line, drawnBy.shares)) },
      ...lines.own.map(({ id, lines: mine }): DrawnPane => ({
        id, height: size.own, value: plainText, mark: words.mark, margins: { top: labelStrip(size.own), bottom: 0.08 }, guides: GUIDES[id],
        // Columns first, so that the lines lie on them.
        lines: [...mine.filter(isColumns), ...mine.filter((line) => !isColumns(line))].map(scaled),
      })),
    ]
    const symbol = currencySymbol(currency)
    const marks: DayMark[] = [
      ...[...happened.events].map(([index, events]): DayMark => ({ index, kind: 'event', text: events.length > 2 ? '' : events.map((event) => eventShort(event, symbol)).join(' ') })),
      ...[...happened.asked.keys()].map((index): DayMark => ({ index, kind: 'doubt', text: '' })),
    ].sort((a, b) => a.index - b.index)
    return { dates: bars.dates, panes, marks, bands: [], day: words.day, tick: words.tick }
  }, [bars, drawnBy, lines, happened, phone, tall, log, currency, kind, digits])

  // What to have in view: the span this step was last looked at with; after moving, the same days on other bars.
  const spans = useMemo(() => spanViews(bars, series.stored?.first ?? dates[0], dates[0]), [bars, series.stored, dates])
  const active = spanOf(spans, shown)
  const seen = useRef<{ bars: Bars; view: View; span: SpanId | null } | null>(null)
  const scope = `${series.ticker}|${step}|${dates[0]}|${dates.length}`
  const start = useMemo((): View => {
    const before = seen.current
    const usual = spans.find(({ id }) => id === lastSpans[step])?.view ?? spans.find(({ id }) => id === '1y')?.view ?? { from: 0, to: last }
    return before && before.span === null ? sameDays(before.view, before.bars, bars) : usual
  }, [scope])

  const pickSpan = (id: SpanId) => {
    const found = spans.find((item) => item.id === id)
    set({ spans: { ...lastSpans, [step]: id } })
    if (found?.view) chart.current?.show(found.view)
    else {
      seen.current = null
      onWhole?.()
    }
  }

  // A day to show once the bars of days are drawn.
  const wanted = useRef<string | null>(null)
  const goDay = useCallback((day: string) => {
    if (useChartSettings.getState().step !== 'day') {
      wanted.current = day
      set({ step: 'day' })
      return
    }
    const index = barOf(bars, day)
    chart.current?.go(index, around(index, bars.dates.length))
  }, [bars, set])
  useEffect(() => {
    if (!wanted.current || step !== 'day') return
    const day = wanted.current
    wanted.current = null
    // After the chart has drawn the new bars.
    const timer = window.setTimeout(() => goDay(day), 0)
    return () => window.clearTimeout(timer)
  }, [step, goDay])
  useImperativeHandle(ref, () => ({ goDay, focus: () => chart.current?.focus() }), [goDay])

  const events = (index: number) => (happened.events.get(index) ?? []).map((event) => (step === 'day' ? event.text : `${event.date.slice(5)} ${event.text}`))
  const line = (index: number) => ({ bars, days: dates, step, index, digits, lines: lines.price, events: events(index), doubts: happened.asked.get(index) ?? [], apart: prices === 'qfq' && drawnApart(bars.factor, index), phone })
  const read = Math.min(at ?? (shown ? lastSeen(shown) : last), last)

  const segments = (
    <SegmentedControl<Step> size="sm" ariaLabel={t('一根代表')} value={step} onChange={(next) => set({ step: next })} options={STEPS} />
  )
  const pick = (
    <SegmentedControl<SpanId> size="sm" ariaLabel={t('图上的区间')} value={(active ?? '') as SpanId} onChange={pickSpan} options={spans.filter(({ id }) => !phone || PHONE_SPANS.includes(id) || id === active).map(({ id, label }) => ({ value: id, label }))} />
  )
  const price = adjusted && <SegmentedControl<PriceView> size="sm" ariaLabel={t('价格画成')} value={prices} onChange={(next) => set({ view: next })} options={PRICES} />
  const toggle = (on: boolean) => cx(on && PRESSED)
  const narrow = phone || space === 'slim'
  return (
    <section aria-label={t('{name}的走势图', { name })} className={cx('flex min-w-0 flex-col')} aria-busy={loading || undefined}>
      <div role="toolbar" aria-label={t('图的工具')} className={cx('flex min-w-0 items-center gap-2', phone ? 'h-10' : 'h-8')}>
        {!phone && segments}
        <div className="min-w-0 overflow-x-auto [scrollbar-width:none]">{pick}</div>
        {!narrow && price}
        {!narrow && <Button size="sm" variant="ghost" aria-pressed={log} title={t('同样的涨幅画成同样的高度')} onClick={() => set({ log: !log })} className={toggle(log)}>{tc('chart', '对数')}</Button>}
        {!phone && <Button size="sm" variant="ghost" icon={Ruler} aria-pressed={measuring} title={t('在图上拖一段，看这段时间涨跌多少（也可以按住 Shift 拖）')} onClick={() => setMeasuring(!measuring)} className={toggle(measuring)}>{t('测量')}</Button>}
        <span className="flex-1" />
        <IndicatorMenu compact={phone} />
        {narrow && (
          <Popover align="end" label={t('图的显示')} trigger={<IconButton icon={MoreHorizontal} label={t('图的显示')} size="sm" tipAlign="end" />}>
            <div className="flex flex-col items-start gap-3">
              {phone && segments}
              {price}
              <Checkbox label={t('对数坐标')} checked={log} onChange={(event) => set({ log: event.target.checked })} />
            </div>
          </Popover>
        )}
      </div>
      {phone && <BarLine {...line(read)} />}
      <TimeChart
        ref={chart} className="mt-0.5" phone={phone} scene={scene} start={start} scope={scope} measuring={measuring} onMeasuring={setMeasuring} onRead={setAt}
        label={t('{name}，{from} 至 {to}，{count} 根', { name, from: dates[0], to: dates[dates.length - 1], count: bars.dates.length })}
        onView={(view) => {
          seen.current = { bars, view, span: spanOf(spans, view) }
          setShown((old) => (old && old.from === view.from && old.to === view.to ? old : view))
        }}
        onKey={(event) => {
          if (!onStock || (event.key !== 'ArrowUp' && event.key !== 'ArrowDown')) return false
          onStock(event.key === 'ArrowDown' ? 1 : -1)
          return true
        }}
        keysHint={onStock ? t('← → 移动，Shift 一次十格，↑ ↓ 换一只股票，+ − 缩放，M 开始测量，Esc 结束') : undefined}
        spoken={(index) => [
          step === 'day' ? dayLabel(bars.dates[index]) : bars.dates[index],
          bars.close[index] === null ? t('停牌') : t('收盘 {close}，{change}', { close: priceText(bars.close[index], digits), change: changeText(dayChange(bars, index)) }),
          ...events(index), ...(happened.asked.get(index) ?? []).map((what) => t('有疑问：{names}', { names: what })),
        ].join(t('，'))}
        measured={({ from, to, left, right, width, height, close }) => (
          <MeasureLayer from={left} to={right} plotWidth={width} height={height} measured={measure(series, bars.to[from], bars.to[to])} labels={{ price: kind === 'index' ? t('指数的涨跌') : series.events_known === false ? t('价格（不含分红）') : undefined }} onClose={close}
 />
        )}
        foot={series.provisional_last ? <p className={cx('truncate', numeric)}>{t('最后一天还没收盘，数字还会变。')}</p> : undefined}
      >
        {({ index, tops, width }) => (
          <>
            {!phone && <div className="absolute left-1 top-1" style={{ width: width - 8 }}><BarLine {...line(index)} /></div>}
            {scene.panes.slice(1).map(({ id }, place) => (
              <div key={id} className="absolute left-1" style={{ top: tops[place + 1] + 3, maxWidth: width - 8 }}>
                {id === 'volume' ? <PaneFigures name={t('成交量')} volume={bars.volume} lines={lines.volume} index={index} value={volumeText} />
                  : <PaneFigures lines={lines.own.find((pane) => pane.id === id)?.lines ?? []} index={index} />}
              </div>
            ))}
          </>
        )}
      </TimeChart>
    </section>
  )
})

/** The height a chart takes with only its candles and volume, so that nothing jumps when it comes. */
export const chartHeight = (phone: boolean, tall: number): number => {
  const size = HEIGHTS[phone ? 'phone' : 'desk']
  return size.price + tall + size.volume + DATES + 3
}
