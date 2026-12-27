// The chart of the backtest: price with the method's own lines and its trades, volume, net value beside holding and the index, drawdown
// and position, one under the other on one time axis with one crosshair. The same drawing shows the stored bars of a stock.
//
// Mouse: move to read a day, drag to move, ⌘ or Ctrl with the wheel to zoom, Shift and drag to measure, click a mark for its trade.
// Keyboard: the chart is one tab stop; ← → a day, Shift ten days, Home and End, + and − to zoom, [ ] the previous and next trade,
// M starts a measurement at the day being read, Esc ends it. The library is loaded when the first chart is shown.
import { useCallback, useEffect, useId, useMemo, useRef, useState, type CSSProperties, type KeyboardEvent, type ReactNode } from 'react'
import { Table2, X } from 'lucide-react'
import { Button, IconButton, cx, focusRing, numeric, useTokens } from '@/components/ui'
import { useLatest } from '@/components/ui/hooks'
import { t } from '@/lib/i18n'
import { dayLabel } from '@/components/ui'
import type { RunEvent, Series, Trade } from '@/features/backtest/contract'
import type { Unfilled } from '@/features/backtest/types'
import {
  dayChange, indexOn, lastSeen, measure, ownGroups, periodOf, periodViews, stepTrade, tradeAt, viewOfTrade,
  type ChartInput, type Level, type PeriodId, type PriceView, type View,
} from './chartData'
import type { ChartEngine, ChartEvents } from './chartEngine'
import { DATES, paneSizes, paneTops, plotHeight, type ChartLayout, type PaneSize } from './chartTheme'
import { changeText, chartWords, digitsOf, priceText, shareText } from './chartWords'
import { ChartTable } from './ChartTable'
import { ChartToolbar } from './ChartToolbar'
import { DayLine, PaneLine, tradeLine, type ChartLabels } from './ChartReadout'
import { MeasureLayer } from './MeasureLayer'
import { useSpace, useTall } from './space'

/** A stretch of days with what is said about it on the chart. */
export interface Stretch { from: string; to: string; label: string }

export interface LinkedChartProps {
  input: ChartInput
  layout?: ChartLayout
  /** "贵州茅台 600519": what the chart is of, for a screen reader. */
  name: string
  currency: string
  kind?: string | null
  labels?: ChartLabels
  trades?: Trade[]
  events?: Pick<RunEvent, 'date' | 'text'>[]
  unfilled?: Unfilled[]
  /** The numbers the method compares its own indicators with, as thin lines in their pane. */
  levels?: Level[]
  /** The run before this one: its line is laid over the net value. */
  previous?: { title: string; series: Pick<Series, 'dates' | 'equity' | 'capital'> } | null
  /** The trade that is marked (its number). A new one from outside moves the chart to it; one chosen on the chart does not. */
  selected?: number | null
  onSelect?: (no: number | null) => void
  /** Days to bring into view and to shade when no trade is marked: a fall, a month, the day of a dividend. A new object moves the chart. */
  stretch?: Stretch | null
  /** Its label on the chart was closed. */
  onStretchEnd?: () => void
  /** Added on the right of the controls. */
  tools?: ReactNode
  /** A sentence about the lines, under the chart. */
  note?: string | null
  className?: string
}

/** The name its licence asks to be shown with (NOTICE, 设置 › 关于). */
const CHART_LIBRARY = 'TradingView Lightweight Charts\u2122'

/**
 * Where the name and values of a pane stand: over its top left; under the drawdown, which hangs from its top; and for the position,
 * whose axis has no marks, in the place of the axis.
 */
function paneLinePlace({ id, height }: PaneSize, top: number, plotWidth: number): CSSProperties {
  if (id === 'position') return { left: plotWidth + 2, top: top + height / 2 - 8 }
  return { left: 4, maxWidth: plotWidth - 4, top: id === 'drawdown' ? top + height - 18 : top + 3 }
}

/** Pixels of the plot under which names are short and the index is left out. */
const TIGHT = 460

const NO_TRADES: Trade[] = []
const NO_EVENTS: Pick<RunEvent, 'date' | 'text'>[] = []
const NO_ORDERS: Unfilled[] = []
const NO_LEVELS: Level[] = []

/** The previous run's line on the days of this one, as money of this one's capital. */
function onDaysOf(input: ChartInput, previous: LinkedChartProps['previous']): (number | null)[] | null {
  if (!previous || !input.capital) return null
  const { dates, equity, capital } = previous.series
  const by = new Map(dates.map((day, index) => [day, equity[index]]))
  return input.dates.map((day) => {
    const value = by.get(day)
    return value === null || value === undefined ? null : (value / capital) * input.capital!
  })
}

export function LinkedChart({
  input: whole, layout = 'result', name, currency, kind, labels = {}, trades = NO_TRADES, events = NO_EVENTS, unfilled = NO_ORDERS, levels = NO_LEVELS, previous = null,
  selected: given, onSelect, stretch = null, onStretchEnd, tools, note = null, className,
}: LinkedChartProps) {
  const space = useSpace()
  const phone = space === 'phone'
  const roomy = space === 'wide' || space === 'mid'

  const [range, setRange] = useState<{ view: View; width: number } | null>(null)
  /** Beside an editor, or on a phone: no room for the name of a third line, and a line without a name says nothing. */
  const tight = phone || (!roomy && range !== null && range.width < TIGHT)
  const input = useMemo(() => (tight && whole.index ? { ...whole, index: null } : whole), [whole, tight])
  const tokens = useTokens()
  const hintId = useId()
  const digits = digitsOf(currency, kind)
  const [view, setView] = useState<PriceView>('qfq')
  const [log, setLog] = useState(false)
  const groups = useMemo(() => ownGroups(input), [input])
  const [chosenGroup, setGroup] = useState<string | null>(null)
  const own = groups.some(({ id }) => id === chosenGroup) ? chosenGroup : groups[0]?.id ?? null
  const tall = useTall()
  const panes = useMemo(() => paneSizes(layout, phone, own !== null, tall), [layout, phone, own, tall])
  const tops = paneTops(panes)
  const height = plotHeight(panes)
  const periods = useMemo(() => periodViews(input), [input])
  const older = useMemo(() => onDaysOf(input, previous), [input, previous])

  const host = useRef<HTMLDivElement>(null)
  const frame = useRef<HTMLDivElement>(null)
  const engine = useRef<ChartEngine | null>(null)
  const [state, setState] = useState<'loading' | 'ready' | 'failed'>('loading')
  const [cursor, setCursor] = useState<number | null>(null)
  const [keyed, setKeyed] = useState(false)
  const [measuring, setMeasuring] = useState(false)
  const [span, setSpan] = useState<[number, number] | null>(null)
  const [table, setTable] = useState(false)
  const [spoken, setSpoken] = useState('')
  const [mine, setMine] = useState<number | null>(null)
  const selected = given === undefined ? mine : given
  const ownPick = useRef<number | null>(null)
  const last = input.dates.length - 1
  const trade = trades.find(({ no }) => no === selected) ?? null
  // Without a pointer the figures are those of what one is looking at: the end of the marked trade or stretch, else the last day in view.
  const until = trade ? trade.sell_date : stretch?.to ?? null
  const rest = until !== null ? indexOn(input.dates, until) : trade || !range ? last : lastSeen(range.view)
  const read = Math.max(0, Math.min(cursor ?? rest, last))

  const pick = useCallback((no: number | null) => {
    ownPick.current = no
    setMine(no)
    onSelect?.(no)
  }, [onSelect])

  const latest = useLatest({ input, trades, measuring, selected, pick, events, cursor })
  const handlers = useRef<ChartEvents>({
    onCursor: (index) => setCursor(index),
    onView: (next, width) => setRange((old) => (old && old.width === width && old.view.from === next.from && old.view.to === next.to ? old : { view: next, width })),
    onPick: (index, reach) => {
      const now = latest.current
      // A tap has no crosshair before it, as a click has: it shows the day it is on.
      if (index !== now.cursor) {
        setCursor(index)
        engine.current?.cursor(index)
      }
      const found = tradeAt(now.trades, now.input.dates, index, reach)
      if (found || now.selected !== null) now.pick(found?.no ?? null)
    },
  })

  /** The days of the chart that is there now: a new chart, or other days, begin with all of them. */
  const drawn = useRef<string[] | null>(null)
  // The library is asked for once; the drawing follows what it is given.
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let on = true
    setState('loading')
    import('./chartEngine').then(({ createEngine }) => {
      if (!on || !host.current) return
      engine.current = createEngine(host.current, tokens, chartWords(() => latest.current.input.dates, currency, kind), handlers.current)
      drawn.current = null
      setState('ready')
    }, () => on && setState('failed'))
    return () => {
      on = false
      engine.current?.destroy()
      engine.current = null
    }
    // The theme has an effect of its own; another currency is another chart.
  }, [currency, kind, attempt])

  useEffect(() => {
    if (state !== 'ready' || !engine.current || !input.dates.length) return
    engine.current.draw({ input, panes, own, levels, view, log, trades, events, unfilled, previous: older })
    if (drawn.current?.[0] !== input.dates[0] || drawn.current.length !== input.dates.length) {
      drawn.current = input.dates
      const all = periods[periods.length - 1]
      if (all) engine.current.show(all.view)
      setCursor(null)
      setSpan(null)
    }
  }, [state, input, panes, own, levels, view, log, trades, events, unfilled, older, periods])

  useEffect(() => { engine.current?.theme(tokens) }, [tokens, state])

  // The marked trade, else the stretch: shaded, and brought into view when it was chosen elsewhere (a row of a table).
  const shownStretch = useRef<Stretch | null>(null)
  useEffect(() => {
    if (state !== 'ready' || !engine.current) return
    const { dates } = input
    const days = trade ? { buy_date: trade.buy_date, sell_date: trade.sell_date } : stretch && { buy_date: stretch.from, sell_date: stretch.to }
    const end = dates.length - 1
    engine.current.select(trade, days && { from: Math.min(end, indexOn(dates, days.buy_date)), to: days.sell_date ? Math.min(end, indexOn(dates, days.sell_date)) : end })
    if (days && (trade ? ownPick.current !== trade.no : shownStretch.current !== stretch)) engine.current.show(viewOfTrade(days, dates))
    ownPick.current = null
    shownStretch.current = trade ? null : stretch
  }, [state, trade, stretch, input, panes, own, levels, view, log, older])

  useEffect(() => { engine.current?.hold(measuring) }, [measuring, state])

  // Measuring: a drag while the button is on, or with Shift. The chart itself never sees that press.
  useEffect(() => {
    const element = host.current
    if (!element || phone) return
    const day = (event: MouseEvent) => engine.current?.dayAt(event.clientX - element.getBoundingClientRect().left) ?? 0
    const onDown = (event: MouseEvent) => {
      if (event.button !== 0 || !engine.current || !(latest.current.measuring || event.shiftKey)) return
      if (event.clientX - element.getBoundingClientRect().left > engine.current.plotWidth()) return
      event.preventDefault()
      event.stopPropagation()
      const start = day(event)
      setSpan([start, start])
      const onMove = (move: MouseEvent) => {
        setSpan([start, day(move)])
        engine.current?.cursor(day(move))
        setCursor(day(move))
      }
      const onUp = (up: MouseEvent) => {
        document.removeEventListener('mousemove', onMove)
        document.removeEventListener('mouseup', onUp)
        if (day(up) === start) setSpan(null)
      }
      document.addEventListener('mousemove', onMove)
      document.addEventListener('mouseup', onUp)
    }
    element.addEventListener('mousedown', onDown, true)
    return () => element.removeEventListener('mousedown', onDown, true)
  }, [phone, latest])

  const move = (index: number) => {
    const next = Math.max(0, Math.min(last, index))
    setCursor(next)
    engine.current?.cursor(next)
    if (span && keyed) setSpan([span[0], next])
  }

  const showTrade = (step: 1 | -1) => {
    const next = stepTrade(trades, trade && cursor === null ? trade.buy_date : input.dates[cursor ?? last], step)
    if (!next) return
    const at = indexOn(input.dates, next.buy_date)
    pick(next.no)
    setCursor(at)
    engine.current?.cursor(at)
  }

  const onKey = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.target !== event.currentTarget || event.ctrlKey || event.metaKey || event.altKey) return
    const step = event.shiftKey ? 10 : 1
    const acts: Record<string, () => void> = {
      ArrowLeft: () => move(read - step), ArrowRight: () => move(read + step),
      Home: () => move(Math.ceil(range?.view.from ?? 0)), End: () => move(Math.floor(range?.view.to ?? last)), // exact-ok: days' numbers
      '[': () => showTrade(-1), ']': () => showTrade(1),
      '+': () => engine.current?.zoom(1.5, read), '=': () => engine.current?.zoom(1.5, read), '-': () => engine.current?.zoom(1 / 1.5, read),
      m: () => { setKeyed(true); setSpan([read, read]) }, M: () => { setKeyed(true); setSpan([read, read]) },
      Escape: () => { if (span) setSpan(null); else if (selected !== null) pick(null); else if (stretch && onStretchEnd) onStretchEnd(); else { setCursor(null); engine.current?.cursor(null) } },
    }
    const act = acts[event.key]
    if (!act || (event.key === 'Escape' && !span && selected === null && !stretch && cursor === null)) return
    event.preventDefault()
    event.stopPropagation()
    setKeyed(true)
    act()
  }

  // Read out what the keyboard moved to, once it rests.
  useEffect(() => {
    if (!keyed || cursor === null) return
    const timer = window.setTimeout(() => setSpoken(daySpoken(latest.current.input, read, digits, latest.current.events)), 300)
    return () => window.clearTimeout(timer)
  }, [keyed, cursor, read, digits, latest])

  const measured = useMemo(() => (span ? measure(input, span[0], span[1]) : null), [input, span])
  const [left, right] = span && engine.current ? [engine.current.xOf(Math.min(...span)), engine.current.xOf(Math.max(...span))] : [null, null]
  const readout = { input, index: read, digits, currency, labels, events, previous: older && previous ? { title: previous.title, values: older } : null }
  const width = range?.width ?? 0

  return (
    <section aria-label={t('{name}的走势图', { name })} className={cx('flex min-w-0 flex-col', className)}>
      <ChartToolbar
        periods={periods} period={range ? periodOf(input, range.view) : 'all'} phone={phone} tight={tight}
        onPeriod={(id: PeriodId) => { const found = periods.find((item) => item.id === id); if (found) engine.current?.show(found.view) }}
        view={view} onView={setView} log={log} onLog={setLog} measuring={measuring}
        onMeasure={(on) => { setMeasuring(on); if (!on) setSpan(null) }} groups={groups} group={own} onGroup={setGroup}
      >
        {tools}
      </ChartToolbar>
      {phone && input.dates.length > 0 && <DayLine {...readout} view={view} phone />}
      <div
        ref={frame} tabIndex={0} role="group" aria-label={t('{name}，{from} 至 {to}，{count} 个交易日', { name, from: input.dates[0], to: input.dates[last], count: input.dates.length })}
        aria-describedby={hintId} data-linked-chart={state} onKeyDown={onKey} onBlur={() => setKeyed(false)}
        className={cx('relative min-w-0 rounded-lg border border-line bg-surface', phone ? 'rounded-md' : 'mt-0.5', focusRing)}
        style={{ height: height + 2 }}
      >
        <div ref={host} aria-hidden className={cx('absolute inset-0 overflow-hidden rounded-[7px]', measuring && 'cursor-crosshair [&_*]:!cursor-crosshair')} />
        {state === 'ready' && width > 0 && (
          <div className="pointer-events-none absolute inset-0 z-[3]" aria-hidden>
            {!phone && <div className="absolute left-1 top-1" style={{ maxWidth: width - 4 }}><DayLine {...readout} view={view} phone={false} tight={tight} /></div>}
            {panes.map((pane, at) => (pane.id === 'price' ? null : (
              <div key={pane.id} className="absolute" style={paneLinePlace(pane, tops[at], width)}><PaneLine {...readout} pane={pane.id} own={own} tight={tight} /></div>
            )))}
          </div>
        )}
        {(trade || stretch) && state === 'ready' && (
          <div className="absolute left-2 top-6 z-[4] flex max-w-[calc(100%-88px)] items-center gap-1 rounded-md border border-line bg-surface-3 py-0.5 pl-2 pr-0.5 text-caption shadow-overlay">
            <span className={cx('text-fg', phone ? 'line-clamp-3' : 'truncate', numeric)}>{trade ? tradeLine(trade, digits, currency) : stretch!.label}</span>
            <IconButton icon={X} label={trade ? t('不再标出这一笔') : t('不再标出这一段')} size="sm" tipSide="bottom" onClick={() => (trade ? pick(null) : onStretchEnd?.())} className="h-6 w-6" />
          </div>
        )}
        {span && measured && left !== null && right !== null && (
          <MeasureLayer from={left} to={right} plotWidth={width} height={height - DATES} measured={measured} labels={labels} onClose={() => { setSpan(null); setMeasuring(false) }} />
        )}
        {state === 'loading' && <p className="absolute inset-0 grid animate-delayed-in place-items-center text-table text-fg-3">{t('正在画图…')}</p>}
        {state === 'failed' && (
          <div role="alert" className="absolute inset-0 grid place-items-center text-table text-fg-2">
            <span className="flex items-center gap-3">{t('图没有画出来。')}<Button size="sm" onClick={() => setAttempt((count) => count + 1)}>{t('重试')}</Button></span>
          </div>
        )}
      </div>

      <div className="relative flex min-h-5 flex-wrap items-center justify-between gap-x-3 text-caption text-fg-3">
        <a href="https://www.tradingview.com/" target="_blank" rel="noopener noreferrer" className={cx('shrink-0 rounded-sm hover:text-fg-2 hover:underline', focusRing)}>
          {t('图表由 {library} 绘制', { library: CHART_LIBRARY })}
        </a>
        {/* The keys while the arrows are in use, else what the end of the lines means, where one line has room for it. */}
        <p id={hintId} className={cx('min-w-0 truncate', keyed ? 'flex-1' : 'sr-only')}>{t('← → 移动一天，Shift 十天，[ ] 上一笔和下一笔交易，+ − 缩放，M 开始测量，Esc 结束')}</p>
        {note && roomy && !keyed && <p className="min-w-0 flex-1 truncate" title={note}>{note}</p>}
        <button type="button" onClick={() => setTable(true)} className={cx('inline-flex shrink-0 items-center gap-1 rounded-sm hover:text-fg-2 hover:underline', focusRing)}>
          <Table2 size={12} aria-hidden />
          {t('看表格')}
        </button>
      </div>
      {note && !roomy && <p className="text-caption text-fg-3">{note}</p>}
      <p aria-live="polite" className="sr-only">{spoken}</p>
      {input.dates.length > 0 && (
        <ChartTable open={table} onClose={() => setTable(false)} input={input} view={range?.view ?? { from: 0, to: last }} digits={digits} currency={currency} trades={trades} events={events} held={labels.money} />
      )}
    </section>
  )
}

/** A day in one sentence for a screen reader: date, close, change, the net value's change since the start, the share invested. */
function daySpoken(input: ChartInput, index: number, digits: number, events: Pick<RunEvent, 'date' | 'text'>[]): string {
  const day = input.dates[index]
  const close = input.close[index]
  const equity = input.equity?.[index]
  const share = input.position?.[index]
  return [
    dayLabel(day),
    close === null ? t('停牌') : t('收盘 {close}，{change}', { close: priceText(close, digits), change: changeText(dayChange(input, index)) }),
    ...(equity === null || equity === undefined || !input.capital ? [] : [t('策略累计 {gain}', { gain: changeText(equity / input.capital - 1) })]),
    ...(share === null || share === undefined ? [] : [t('持仓 {share}', { share: shareText(share) })]),
    ...events.filter(({ date }) => date === day).map(({ text }) => text),
  ].join(t('，'))
}
