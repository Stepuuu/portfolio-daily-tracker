// The drawing of the candle chart: candles, averages and volume as a few SVG paths; the owner's trades, dividends and
// splits; the average cost, a plan's prices and alerts; and the crosshair. The day being read stands in a line above
// the plot (the last day when none is). StockChart.tsx reads the data and puts the frame around it.
import { memo, useMemo, useState, type PointerEvent, type ReactNode } from 'react'
import { ChartTip, ChartTipRow, cx, dayLabel, numeric, useCrosshair, useMediaQuery, useWidth } from '@/components/ui'
import { crisp, dateTicks, evenLabels, labelWidth, xScale, yScale } from '@/lib/chart'
import { UNAVAILABLE, axisNumber, fmtCompact, fmtNumber, fmtPct, fmtQty, toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import {
  averagePaths, averagesOf, axisNames, candleChange, candlePaths, placeEvents, placeTrades, priceAt, priceScale, viewSummary,
  type Average, type Candle, type CandleView, type ChartEvent, type ChartTrade, type PriceLevel, type Tone, type TradeMark,
} from '@/features/market/candles'
import { subtract } from '@/features/market/decimal'
import { language, t } from '@/lib/i18n'

/** Pixels: the plot, the strip of the volume and its distance, the dates, and the readout above. */
export interface ChartSizes { plot: number; gap: number; strip: number }
export const SIZES: Record<'phone' | 'desk', ChartSizes> = {
  phone: { plot: 260, gap: 20, strip: 44 },
  desk: { plot: 340, gap: 24, strip: 64 },
}
const DATES = 24
/** Room for the marks above the highest and below the lowest candle. */
const EDGE = 20
/** The readout above the plot is a small table under the first width, and one line from the second on. */
const TABLE_UNDER = 720
const LINE_FROM = 1100
const TONES: Tone[] = ['up', 'down', 'flat']
/** The tag of the last price and of the price under the mouse, and a line of a level's name, on the axis. */
const TAG = 18
const NAME_LINE = 14
/** What is the owner's own (trades, cost, plan, alerts) has the accent; the market's lines are neutral. */
export const GROUP_DASH = { cost: '6 3', plan: '10 4', alert: '2 3' } as const

export interface AverageStyle { line: string; width: number; dash?: string }
/** The three averages differ in shade, weight and dash, not in hue. */
export const AVERAGE_STYLE: Record<Average, AverageStyle> = {
  5: { line: 'stroke-fg-3', width: 1.25 },
  20: { line: 'stroke-fg', width: 1.5 },
  60: { line: 'stroke-fg-2', width: 1.5, dash: '5 3' },
}

export function AverageKey({ length }: { length: Average }) {
  const style = AVERAGE_STYLE[length]
  return (
    <svg aria-hidden width={16} height={8} className="shrink-0">
      <line x1={0} x2={16} y1={4} y2={4} strokeWidth={style.width} strokeDasharray={style.dash} className={style.line} />
    </svg>
  )
}

const triangle = (x: number, y: number, side: 'buy' | 'sell') =>
  (side === 'buy' ? `M${x} ${y}l4.5 8h-9z` : `M${x} ${y}l4.5 -8h-9z`)
const diamond = (x: number, y: number, r: number) => `M${x} ${y - r}L${x + r} ${y}L${x} ${y + r}L${x - r} ${y}Z`

/** ▲ a purchase, ▼ a sale (hollow: estimated from snapshots), ◆ a dividend or a split. */
export function MarkKey({ kind, estimated = false }: { kind: 'buy' | 'sell' | 'event'; estimated?: boolean }) {
  return (
    <svg aria-hidden width={12} height={10} className="shrink-0">
      {kind === 'event'
        ? <path d={diamond(6, 5, 4)} className="fill-fg-2" />
        : <path d={triangle(6, kind === 'buy' ? 1 : 9, kind)} strokeWidth={1.25} strokeLinejoin="round" className={cx('stroke-accent', estimated ? 'fill-surface' : 'fill-accent')} />}
    </svg>
  )
}

export interface PriceCandlesProps {
  /** What it shows, for screen readers: "示例白酒 日线". */
  label: string
  view: CandleView
  /** Fraction digits of a price. */
  digits: number
  /** 股 or 份; null leaves the unit out. */
  volumeUnit: string | null
  averages: boolean
  trades: ChartTrade[]
  events: ChartEvent[]
  levels: PriceLevel[]
}

/** How a trade reads: "买入 1,200 股 @ 36.20 · 长持账户". Recorded figures keep their digits; a snapshot's price has the chart's. */
export const tradeLine = (trade: ChartTrade, unit: string | null, digits: number): string =>
  `${trade.side === 'buy' ? t('买入') : t('卖出')} ${fmtQty(trade.quantity)} ${unit ?? t('股')} @ ${trade.estimated ? fmtNumber(trade.price, { digits }) : fmtNumber(trade.price, { exact: true })}`

const spanLabel = (candle: Candle) => (candle.from === candle.date ? dayLabel(candle.date) : t('{from} 至 {date} 周线', { from: candle.from, date: candle.date.slice(5) }))

interface Layer { view: CandleView; width: number; sizes: ChartSizes; phone: boolean; averages: boolean; levels: PriceLevel[]; trades: ChartTrade[]; events: ChartEvent[]; digits: number }

/** Every position of the drawing; null when there is nothing to draw. */
function useGeometry({ view, width, sizes, phone, averages, levels, trades, events, digits }: Layer) {
  return useMemo(() => {
    const scale = priceScale(view, { averages, levels, label: axisNumber })
    if (!scale) return null
    const tickLabels = evenLabels(scale.axis.ticks.map(axisNumber))
    const last = view.candles[view.candles.length - 1]
    const lastLabel = fmtNumber(last.close, { digits })
    // The names of the levels stand on the axis, where no candle is; on a phone over their price, to leave the plot its width.
    const names = [...scale.above.map((level) => ({ level, far: '↑ ' })), ...scale.drawn.map((level) => ({ level, far: '' })), ...scale.below.map((level) => ({ level, far: '↓ ' }))]
      .map(({ level, far }) => ({ level, far, lines: phone ? [`${far}${level.name}`, level.text] : [`${far}${level.name} ${level.text}`] }))
    const gutter = Math.max(36, ...[...tickLabels, lastLabel, ...names.flatMap(({ lines }) => lines)].map(labelWidth)) + 14
    const plotWidth = Math.max(0, width - gutter)
    const inner = yScale(scale.axis, sizes.plot - 2 * EDGE)
    const y = (price: number) => EDGE + inner(price)
    const x = xScale(view.candles.length, plotWidth, { band: true })
    const size = NAME_LINE * (phone ? 2 : 1) + 2
    const places = axisNames(
      names.map(({ level, far }) => (far ? (far === '↑ ' ? 0 : sizes.plot) : y(level.price))), size, { at: y(last.close), size: TAG }, size / 2, sizes.plot + sizes.gap - 4 - size / 2,
    )
    return {
      ...scale, tickLabels, plotWidth, x, y, placed: placeTrades(trades, view), corporate: placeEvents(events, view), last, lastLabel, summary: viewSummary(view)!,
      names: names.map((name, index) => ({ ...name, at: places[index] })), nameSize: size,
    }
  }, [view, width, sizes, phone, averages, levels, trades, events, digits])
}
type Geometry = NonNullable<ReturnType<typeof useGeometry>>

/** The drawing without the crosshair: it stays as it is while a day is being read. */
const Drawing = memo(function Drawing({ geometry, view, sizes, width, digits, averages, volumeUnit, summary }: {
  geometry: Geometry; view: CandleView; sizes: ChartSizes; width: number; digits: number; averages: boolean; volumeUnit: string | null; summary: string
}) {
  const { axis, tickLabels, plotWidth, x, y, drawn, names, nameSize, placed, corporate } = geometry
  const { candles } = view
  const stripTop = sizes.plot + sizes.gap
  const floor = stripTop + sizes.strip
  const ratio = typeof devicePixelRatio === 'number' ? devicePixelRatio : 1
  const paths = useMemo(
    () => candlePaths(view, { width: plotWidth, y, stripTop, stripHeight: sizes.strip, ratio }),
    [view, plotWidth, y, stripTop, sizes.strip, ratio],
  )
  const lines = useMemo(() => averagePaths(view, plotWidth, y), [view, plotWidth, y])
  const ticks = useMemo(() => dateTicks(candles.map((candle) => candle.date), Math.max(2, Math.floor(plotWidth / 76))), [candles, plotWidth]) // exact-ok: how many labels fit
  const price = (value: number) => fmtNumber(value, { digits })

  const lastY = y(geometry.last.close)
  const lastTone = toneOf(candleChange(geometry.last))

  /** The highest and the lowest price of the period: clear of the candles beside it, on the side with room. */
  const extreme = (index: number, value: number, top: boolean) => {
    const at = crisp(x(index))
    const right = at < plotWidth / 2
    const height = crisp(y(value) + (top ? -9 : 9))
    return (
      <g className="fill-fg-2">
        <path d={`M${at} ${y(value) + (top ? -2 : 2)}V${height}H${at + (right ? 8 : -8)}`} fill="none" strokeWidth={1} className="stroke-fg-3" />
        <text x={at + (right ? 11 : -11)} y={height} dy="0.35em" textAnchor={right ? 'start' : 'end'} strokeWidth={3} paintOrder="stroke" className={cx('stroke-surface text-caption', numeric)}>
          {price(value)}
        </text>
      </g>
    )
  }

  /** Where a mark's tip goes: under the low of its candle, or over the high. */
  const tip = (mark: TradeMark) => (mark.side === 'buy' ? y(candles[mark.index].low) + 4 : y(candles[mark.index].high) - 4)

  return (
    <svg width={width} height={floor + DATES} role="img" aria-label={summary} className="block overflow-visible">
      {axis.ticks.map((tick, index) => {
        const at = crisp(y(tick))
        return (
          <g key={tick}>
            <line x1={0} x2={plotWidth} y1={at} y2={at} strokeWidth={1} className="stroke-line" />
            {/* The tag of the last price and the names of the levels take the place of a mark they would touch. */}
            {Math.abs(at - lastY) > 14 && names.every((name) => Math.abs(at - name.at) > nameSize / 2 + 5) && (
              <text x={plotWidth + 8} y={at} dy="0.35em" className={cx('fill-fg-3 text-caption', numeric)}>{tickLabels[index]}</text>
            )}
          </g>
        )
      })}
      <line x1={0} x2={plotWidth} y1={crisp(floor)} y2={crisp(floor)} strokeWidth={1} className="stroke-line" />

      {drawn.map((level) => level.low !== undefined && (
        <rect key={level.id} x={0} width={plotWidth} y={y(level.price)} height={Math.max(1, y(level.low) - y(level.price))} fillOpacity={0.08} className="fill-accent" />
      ))}

      {TONES.map((tone) => (
        <g key={tone} className={pnlTextClass(tone)}>
          {paths.candles[tone] && <path d={paths.candles[tone]} fill="currentColor" />}
          {paths.volume[tone] && <path d={paths.volume[tone]} fill="currentColor" fillOpacity={0.5} />}
        </g>
      ))}
      {paths.open && (
        <g data-provisional="" className={pnlTextClass(paths.open.tone)}>
          {paths.open.wick && <path d={paths.open.wick} fill="currentColor" />}
          <path d={paths.open.body} stroke="currentColor" strokeWidth={1} className="fill-surface" />
          {paths.open.column && <path d={paths.open.column} stroke="currentColor" strokeWidth={1} className="fill-surface" />}
        </g>
      )}

      {averages && averagesOf(view).map((length) => (
        <path key={length} d={lines[length]} fill="none" strokeWidth={AVERAGE_STYLE[length].width} strokeDasharray={AVERAGE_STYLE[length].dash} strokeLinejoin="round" className={AVERAGE_STYLE[length].line} />
      ))}

      {/* The height of the last price; its figure stands on the axis. */}
      <line x1={0} x2={plotWidth} y1={crisp(lastY)} y2={crisp(lastY)} strokeWidth={1} strokeDasharray="1 3" stroke="currentColor" className={lastTone === 'flat' ? 'text-fg-2' : pnlTextClass(lastTone)} />

      {names.map(({ level, far, lines, at }) => {
        const line = crisp(y(level.price))
        return (
          <g key={level.id} data-level={level.group}>
            {!far && (
              <>
                <line x1={0} x2={plotWidth} y1={line} y2={line} strokeWidth={1} strokeDasharray={GROUP_DASH[level.group]} className="stroke-accent" />
                {level.low !== undefined && <line x1={0} x2={plotWidth} y1={crisp(y(level.low))} y2={crisp(y(level.low))} strokeWidth={1} strokeDasharray={GROUP_DASH[level.group]} className="stroke-accent" />}
                {/* From the line's end to its name, which may stand a little higher or lower. */}
                <path d={`M${plotWidth} ${line}L${plotWidth + 5} ${at}`} fill="none" strokeWidth={1} className="stroke-accent" />
              </>
            )}
            <text x={plotWidth + 8} textAnchor="start" className={cx('fill-accent text-caption font-medium', numeric)}>
              {lines.map((text, index) => (
                <tspan key={index} x={plotWidth + 8} y={at + (index - (lines.length - 1) / 2) * NAME_LINE} dy="0.35em">{text}</tspan>
              ))}
            </text>
          </g>
        )
      })}

      {candles.length > 1 && extreme(geometry.summary.high, candles[geometry.summary.high].high, true)}
      {candles.length > 1 && extreme(geometry.summary.low, candles[geometry.summary.low].low, false)}

      {placed.marks.map((mark) => (
        <g key={`${mark.side}${mark.index}`} data-mark={mark.side}>
          <path
            d={triangle(x(mark.index), tip(mark), mark.side)}
            strokeWidth={mark.estimated ? 1.25 : 1.5} strokeLinejoin="round" paintOrder="stroke"
            className={mark.estimated ? 'fill-surface stroke-accent' : 'fill-accent stroke-surface'}
          />
          {mark.trades.length > 1 && (
            <text x={x(mark.index) + 7} y={tip(mark) + (mark.side === 'buy' ? 5 : -5)} dy="0.35em" strokeWidth={3} paintOrder="stroke" className={cx('fill-accent stroke-surface text-caption font-medium', numeric)}>
              {mark.trades.length}
            </text>
          )}
        </g>
      ))}
      {corporate.map(({ index }) => (
        <path key={index} data-mark="event" d={diamond(x(index), sizes.plot + 4, 4)} strokeWidth={1.5} paintOrder="stroke" className="fill-fg-2 stroke-surface" />
      ))}

      {paths.peak !== null && (
        <text x={plotWidth + 8} y={stripTop + 4} dy="0.35em" className={cx('fill-fg-3 text-caption', numeric)}>{fmtCompact(paths.peak).replace(/\.\d+/, '')}</text>
      )}
      {paths.peak !== null && <text x={plotWidth + 8} y={floor - 4} className="fill-fg-3 text-caption">{volumeUnit ?? t('量')}</text>}

      <g className={lastTone === 'flat' ? 'text-fg-2' : pnlTextClass(lastTone)}>
        <rect x={plotWidth + 2} y={lastY - TAG / 2} width={labelWidth(geometry.lastLabel) + 12} height={TAG} rx={2} fill="currentColor" />
        <text x={plotWidth + 8} y={lastY} dy="0.35em" className={cx('fill-surface text-caption font-medium', numeric)}>{geometry.lastLabel}</text>
      </g>

      {ticks.map((tick, index) => {
        const half = labelWidth(tick.label) / 2
        const at = x(tick.index)
        const anchor = at < half ? 'start' : at + half > width ? 'end' : 'middle'
        return (
          <text key={index} x={anchor === 'start' ? 0 : anchor === 'end' ? width : at} y={floor + DATES - 7} textAnchor={anchor} className={cx('fill-fg-3 text-caption', numeric)}>
            {tick.label}
          </text>
        )
      })}
    </svg>
  )
})

function Cell({ label, mark, children, stacked }: { label: string; mark?: ReactNode; children: ReactNode; stacked: boolean }) {
  return (
    <div className={cx('flex min-w-0 whitespace-nowrap', stacked ? 'flex-col' : 'items-baseline gap-1.5')}>
      <dt className="flex items-center gap-1.5 text-fg-3">{mark}{label}</dt>
      <dd className="font-medium text-fg">{children}</dd>
    </div>
  )
}

export function PriceCandles({ label, view, digits, volumeUnit, averages, trades, events, levels }: PriceCandlesProps) {
  const [box, width] = useWidth()
  const phone = useMediaQuery('(max-width: 639px)')
  const sizes = phone ? SIZES.phone : SIZES.desk
  const { candles } = view
  const geometry = useGeometry({ view, width, sizes, phone, averages, levels, trades, events, digits })
  const { index: at, bind } = useCrosshair({ count: candles.length, width: geometry?.plotWidth ?? 0, band: true })
  /** The height of the mouse, for the price under it; a finger and the keyboard read the close. */
  const [hover, setHover] = useState<number | null>(null)
  const total = sizes.plot + sizes.gap + sizes.strip + DATES

  const price = (value: number) => fmtNumber(value, { digits })
  const volume = (candle: Candle) => (candle.volume === null ? UNAVAILABLE : [fmtCompact(candle.volume), volumeUnit].filter(Boolean).join(language() === 'en' ? ' ' : ''))
  const averageText = (length: Average, index: number) => {
    const value = view.averages[length][index]
    return value === null || value === undefined ? '—' : price(value)
  }
  const marksOn = (index: number) => geometry?.placed.marks.filter((mark) => mark.index === index).flatMap((mark) => mark.trades) ?? []
  const eventsOn = (index: number) => geometry?.corporate.find((item) => item.index === index)?.events ?? []

  const summary = useMemo(() => {
    const found = viewSummary(view)
    if (!found) return t('{label}：没有数据', { label })
    const { first, last, high, low, change } = found
    return t('{label}，{from} 至 {date}{weeklyPart}：收盘 {price}，区间涨跌 {changePart}；最高 {price2}（{date2}），最低 {price3}（{date3}）。', { label, from: first.from, date: last.date, weeklyPart: view.weekly ? t('，每根为一周') : '', price: price(last.close), changePart: change === null ? UNAVAILABLE : fmtPct(change, { signed: true }), price2: price(candles[high].high), date2: candles[high].date, price3: price(candles[low].low), date3: candles[low].date })
  }, [view, label, digits]) // eslint-disable-line react-hooks/exhaustive-deps

  const now = Math.min(at ?? candles.length - 1, candles.length - 1)
  const candle = candles[now]
  if (!candle) return null
  const change = candleChange(candle)
  const move = candle.before === null ? null : subtract(String(candle.close), String(candle.before))
  const tone = change === null ? 'text-fg-3' : pnlTextClass(toneOf(change))
  const dayTrades = marksOn(now)
  const dayEvents = eventsOn(now)

  const spoken = [
    spanLabel(candle), t('开 {price}', { price: price(candle.open) }), t('高 {price}', { price: price(candle.high) }), t('低 {price}', { price: price(candle.low) }), t('收 {price}', { price: price(candle.close) }),
    t('涨跌幅 {changePart}', { changePart: change === null ? UNAVAILABLE : fmtPct(change, { signed: true }) }), t('成交量 {volume}', { volume: volume(candle) }),
    ...(averages ? averagesOf(view).map((length) => `MA${length} ${averageText(length, now)}`) : []),
    ...dayTrades.map((trade) => `${tradeLine(trade, volumeUnit, digits)} ${trade.account}${trade.estimated ? t('（估算）') : ''}`), ...dayEvents.map((event) => event.text),
    ...(candle.provisional ? [t('盘中，收盘前还会变化')] : []),
  ].join(t('，'))

  const track = (event: PointerEvent<Element>) => {
    const top = event.clientY - event.currentTarget.getBoundingClientRect().top
    setHover(event.pointerType === 'mouse' && top >= 0 && top <= sizes.plot ? top : null)
  }

  // ------------------------------------------------------------------ the day in a line above the plot
  // Its form follows the width alone, so the plot never moves while the days go by: a small table when narrow, then
  // the averages on a line of their own, then one line.
  const stacked = width < TABLE_UNDER
  const averageCells = averages && averagesOf(view).map((length) => (
    <Cell key={length} stacked={stacked} label={`MA${length}`} mark={<AverageKey length={length} />}>{averageText(length, now)}</Cell>
  ))
  const readout = (
    <div data-chart-readout="" className={cx('mb-1 text-caption', numeric)}>
      {stacked ? (
        <dl className="grid grid-cols-4 gap-x-2 gap-y-1">
          <div className="col-span-4 flex items-baseline gap-2 whitespace-nowrap">
            <dt className="sr-only">{t('日期')}</dt>
            <dd className="text-fg-2">{spanLabel(candle)}</dd>
            {candle.provisional && <dd className="text-warn">{t('盘中')}</dd>}
            <dd className={cx('ml-auto text-table font-medium', tone)}>{price(candle.close)} {change === null ? '' : fmtPct(change, { signed: true })}</dd>
          </div>
          <Cell stacked label={t('开')}>{price(candle.open)}</Cell>
          <Cell stacked label={t('高')}>{price(candle.high)}</Cell>
          <Cell stacked label={t('低')}>{price(candle.low)}</Cell>
          <Cell stacked label={t('量')}>{volume(candle)}</Cell>
          {averageCells}
        </dl>
      ) : (
        <div className={cx('flex gap-x-4 gap-y-1', width < LINE_FROM && 'flex-col')}>
          <dl className="flex items-baseline gap-x-4 whitespace-nowrap">
            <div className="flex items-baseline gap-2">
              <dt className="sr-only">{t('日期')}</dt>
              <dd className="text-fg-2">{spanLabel(candle)}</dd>
              {candle.provisional && <dd className="text-warn">{t('盘中')}</dd>}
            </div>
            <Cell stacked={false} label={t('开')}>{price(candle.open)}</Cell>
            <Cell stacked={false} label={t('高')}>{price(candle.high)}</Cell>
            <Cell stacked={false} label={t('低')}>{price(candle.low)}</Cell>
            <Cell stacked={false} label={t('收')}><span className={tone}>{price(candle.close)}</span></Cell>
            <Cell stacked={false} label={t('涨跌')}>
              <span className={tone}>{move === null ? UNAVAILABLE : t('{move}（{change}）', { move: fmtNumber(move, { digits, signed: true }), change: fmtPct(change, { signed: true }) })}</span>
            </Cell>
            <Cell stacked={false} label={t('量')}>{volume(candle)}</Cell>
          </dl>
          {averageCells && <dl className="flex items-baseline gap-x-4">{averageCells}</dl>}
        </div>
      )}
    </div>
  )

  const touchLine = phone && (
    // One line is kept for the day's own trades, so the plot does not move while a finger reads it.
    <p className={cx('mb-1 h-4 truncate text-caption', at === null ? 'text-fg-3' : 'text-accent', numeric)}>
      {at === null
        ? t('点图或左右拖动，看某一天')
        : [...dayTrades.map((trade) => `${tradeLine(trade, volumeUnit, digits)} · ${trade.account}`), ...dayEvents.map((event) => event.text)].join(t('；'))}
    </p>
  )

  return (
    <div className="min-w-0 select-none">
      {readout}
      {touchLine}
      <div ref={box} className="relative min-w-0" style={{ height: total }}>
        {geometry && geometry.plotWidth > 0 && (
          <>
            <Drawing geometry={geometry} view={view} sizes={sizes} width={width} digits={digits} averages={averages} volumeUnit={volumeUnit} summary={summary} />
            {at !== null && (() => {
              const x = crisp(geometry.x(now))
              const level = hover ?? geometry.y(candle.close)
              const shown = hover === null ? price(candle.close) : price(priceAt(geometry.axis, sizes.plot - 2 * EDGE, hover - EDGE))
              const dateText = candle.date
              const dateWidth = labelWidth(dateText) + 10
              const dateX = Math.max(0, Math.min(width - dateWidth, x - dateWidth / 2))
              return (
                <svg aria-hidden width={width} height={total} className="pointer-events-none absolute inset-0 block">
                  <line x1={x} x2={x} y1={0} y2={sizes.plot + sizes.gap + sizes.strip} strokeWidth={1} strokeDasharray="3 3" className="stroke-line-input" />
                  <line x1={0} x2={geometry.plotWidth} y1={crisp(level)} y2={crisp(level)} strokeWidth={1} strokeDasharray="3 3" className="stroke-line-input" />
                  <rect x={geometry.plotWidth + 2} y={level - TAG / 2} width={labelWidth(shown) + 12} height={TAG} rx={2} className="fill-fg" />
                  <text x={geometry.plotWidth + 8} y={level} dy="0.35em" className={cx('fill-bg text-caption font-medium', numeric)}>{shown}</text>
                  <rect x={dateX} y={total - DATES + 3} width={dateWidth} height={18} rx={2} strokeWidth={6} paintOrder="stroke" className="fill-fg stroke-surface" />
                  <text x={dateX + dateWidth / 2} y={total - DATES + 12} dy="0.35em" textAnchor="middle" className={cx('fill-bg text-caption font-medium', numeric)}>{dateText}</text>
                </svg>
              )
            })()}
            <div
              {...bind}
              aria-label={t('{label}，左右方向键逐{weeklyPart}查看', { label, weeklyPart: view.weekly ? t('周') : t('日') })}
              aria-valuetext={spoken}
              className={cx(bind.className, 'cursor-crosshair')}
              onPointerDown={(event) => { bind.onPointerDown(event); track(event) }}
              onPointerMove={(event) => { bind.onPointerMove(event); track(event) }}
              onPointerLeave={(event) => { bind.onPointerLeave(event); setHover(null) }}
            />
            {!phone && at !== null && dayTrades.length + dayEvents.length > 0 && (
              <ChartTip x={geometry.x(now)} plotWidth={geometry.plotWidth} width={width} date={candle.from === candle.date ? candle.date : spanLabel(candle)}>
                {dayTrades.map((trade) => (
                  <ChartTipRow
                    key={trade.id}
                    mark={<MarkKey kind={trade.side} estimated={trade.estimated} />}
                    label={`${view.weekly ? `${trade.date.slice(5)} ` : ''}${trade.account}${trade.estimated ? t(' · 估算') : ''}`}
                    value={tradeLine(trade, volumeUnit, digits)}
                  />
                ))}
                {dayEvents.map((event) => <ChartTipRow key={event.id} mark={<MarkKey kind="event" />} label={event.date.slice(5)} value={event.text} />)}
              </ChartTip>
            )}
          </>
        )}
      </div>
    </div>
  )
}
