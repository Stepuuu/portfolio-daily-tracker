// The daily candle chart (`GET /api/market/bars`): the periods, averages, weeks when days do not fit, where the
// owner's trades and price levels go, and the paths of the drawing. Pixels and positions are plain numbers; every
// printed price comes from lib/format.ts and every percentage from exact decimal arithmetic on the closes as the API
// wrote them. Pure TypeScript so node tests can load it.
import { linePath, valueAxis, xScale, yScale, type Point, type ValueAxis } from '../../lib/chart.ts'
import { percentChange } from './decimal.ts'
import { language, t } from '../../lib/i18n.ts'

export interface Bar {
  date: string
  open: number | null
  high: number | null
  low: number | null
  close: number | null
  volume: number | null
}

export interface BarsPayload {
  ticker: string
  currency: string
  /** What to cite: "akshare.stock_zh_a_hist（东方财富）", "虚构日线". */
  source: string
  provider: string
  adjust: string
  adjust_label: string
  adjust_note: string
  fetched_at: string
  data_date: string
  last_bar_provisional: boolean
  calendar: string
  coverage: {
    rows: number
    complete: boolean
    first: string | null
    last: string | null
    /** The latest session whose bar should be there by now; absent from an older backend. */
    latest_expected?: string | null
  }
  /** Served from the backend's memory. */
  cached?: boolean
  /** These are the bars read earlier (`fetched_at`, `data_date`): every provider failed just now, or one is still answering. */
  stale?: boolean
  /** The backend's own remarks on the answer. */
  notes?: string[]
  /** What one unit of volume is: 股, 份; null for an index. */
  volume_label?: string | null
  bars: Bar[]
}

// ---------------------------------------------------------------------------------------------
// Periods

export type RangeKey = '3m' | '6m' | '1y' | '3y'

/** `days` are trading days on screen. */
export const CANDLE_RANGES: { value: RangeKey; label: string; days: number }[] = [
  { value: '3m', label: t('3月'), days: 66 },
  { value: '6m', label: t('6月'), days: 126 },
  { value: '1y', label: t('1年'), days: 244 },
  { value: '3y', label: t('3年'), days: 732 },
]

export const AVERAGES = [5, 20, 60] as const
export type Average = (typeof AVERAGES)[number]

/** The averages worth a line: over weekly candles the one of five days is the closes again. */
export const averagesOf = (view: { weekly: boolean }): readonly Average[] => (view.weekly ? [20, 60] : AVERAGES)

export const rangeDays = (range: RangeKey) => CANDLE_RANGES.find((item) => item.value === range)!.days

/** Bars to ask for: the period and the 60 days before it, which MA60 needs and nobody sees. */
export const barsToFetch = (range: RangeKey) => rangeDays(range) + 60

// ---------------------------------------------------------------------------------------------
// Candles

export interface Candle {
  /** The day, or the last day of a week. */
  date: string
  /** The first day in it; the same as `date` for a day. */
  from: string
  /** Trading days in it. */
  days: number
  open: number
  high: number
  low: number
  close: number
  volume: number | null
  /** Its last day is still trading. */
  provisional: boolean
  /** The close before it, for the change; null for the first one there is. */
  before: number | null
}

export interface CandleView {
  candles: Candle[]
  weekly: boolean
  /** One value per candle, at its last day; null while there are too few days before it. */
  averages: Record<Average, Point[]>
  /** Every trading day in view → its candle. */
  dayIndex: Map<string, number>
}

type FullBar = Bar & { open: number; high: number; low: number; close: number }
const finite = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value)
const isFull = (bar: Bar): bar is FullBar => finite(bar.open) && finite(bar.high) && finite(bar.low) && finite(bar.close)

/** Under this many pixels a day, the candles of single days run into each other: weeks are drawn instead. */
export const NARROWEST_DAY = 1.9

/** Whether a period of `days` is drawn as weeks in a plot this wide. */
export const drawnWeekly = (days: number, plotWidth: number) => plotWidth > 0 && plotWidth / days < NARROWEST_DAY

/** The simple moving average of the last `length` closes, day by day. An average for a line, rounded where printed. */
export function movingAverage(closes: number[], length: number): Point[] {
  let sum = 0
  return closes.map((close, index) => {
    sum += close
    if (index >= length) sum -= closes[index - length]
    return index >= length - 1 ? sum / length : null
  })
}

/** The Monday of a date's week, as days since 1970. */
function weekOf(date: string): number {
  const day = Date.parse(`${date}T00:00:00Z`) / 86_400_000
  return day - ((day + 3) % 7)
}

/**
 * The last `days` bars as candles, one a day or one a week. A week is Monday to Sunday and the first week in view is
 * whole. Bars without all four prices are left out.
 */
export function candleView(bars: Bar[], days: number, options: { weekly?: boolean; provisional?: boolean } = {}): CandleView {
  const all = bars.filter(isFull)
  const closes = all.map((bar) => bar.close)
  const lines = AVERAGES.map((length) => movingAverage(closes, length))
  let start = Math.max(0, all.length - days)
  const weekly = Boolean(options.weekly)
  if (weekly) while (start > 0 && weekOf(all[start - 1].date) === weekOf(all[start].date)) start -= 1
  const candles: Candle[] = []
  const averages: Record<Average, Point[]> = { 5: [], 20: [], 60: [] }
  const dayIndex = new Map<string, number>()
  for (let at = start; at < all.length; at += 1) {
    const bar = all[at]
    const open = candles[candles.length - 1]
    const provisional = Boolean(options.provisional) && at === all.length - 1
    if (weekly && open && weekOf(open.date) === weekOf(bar.date)) {
      open.date = bar.date
      open.days += 1
      open.high = Math.max(open.high, bar.high)
      open.low = Math.min(open.low, bar.low)
      open.close = bar.close
      open.volume = open.volume === null || bar.volume === null ? null : open.volume + bar.volume
      open.provisional = provisional
    } else {
      candles.push({
        date: bar.date, from: bar.date, days: 1, open: bar.open, high: bar.high, low: bar.low, close: bar.close,
        volume: finite(bar.volume) ? bar.volume : null, provisional, before: at > 0 ? all[at - 1].close : null,
      })
    }
    const index = candles.length - 1
    dayIndex.set(bar.date, index)
    AVERAGES.forEach((length, line) => { averages[length][index] = lines[line][at] })
  }
  return { candles, weekly, averages, dayIndex }
}

/** (close − the close before) in percent of the close before, two places, exact; null for the first bar there is. */
export function candleChange(candle: Pick<Candle, 'close' | 'before'>): string | null {
  // The API's closes are JSON numbers; String() gives the shortest decimal that reads back as the same number.
  return candle.before === null ? null : percentChange(String(candle.before), String(candle.close), 2)
}

export interface ViewSummary {
  first: Candle
  last: Candle
  /** Positions of the highest high and the lowest low. */
  high: number
  low: number
  /** From the close before the first candle (its own open when there is none) to the last close, in percent. */
  change: string | null
}

export function viewSummary(view: CandleView): ViewSummary | null {
  const { candles } = view
  if (!candles.length) return null
  let high = 0
  let low = 0
  candles.forEach((candle, index) => {
    if (candle.high > candles[high].high) high = index
    if (candle.low < candles[low].low) low = index
  })
  const first = candles[0]
  const last = candles[candles.length - 1]
  return { first, last, high, low, change: percentChange(String(first.before ?? first.open), String(last.close), 2) }
}

/** Fraction digits a price has as the API wrote it. */
const placesOf = (value: number) => (String(value).split('.')[1] ?? '').length

/**
 * Fraction digits for the chart's prices: the market's own, or more when the bars have them (a fund at 1.327). Prices
 * adjusted by a factor have digits that no exchange ever quoted (229.6031): those do not count.
 */
export function chartDigits(bars: Bar[], marketDigits: number): number {
  const closes = bars.slice(-60).flatMap((bar) => (finite(bar.close) ? [bar.close] : []))
  const most = Math.max(0, ...closes.map(placesOf))
  if (most <= 3) return Math.max(marketDigits, most)
  return closes.length > 0 && Math.max(...closes) < 1 ? 4 : marketDigits
}

/** The latest session's bar should be there by now and is not. */
const lacksLatest = ({ coverage, data_date: day }: Pick<BarsPayload, 'coverage' | 'data_date'>) => {
  const last = coverage.last ?? day
  return Boolean(coverage.latest_expected && last && last < coverage.latest_expected)
}

/** What the backend writes when a source is slower than it lets a reader wait (`_answer` in core/market/bars.py). */
const ON_ITS_WAY = t('还没有返回')

/** Old bars because the source is still answering: the new ones are ready a few seconds later. */
export const isUpdating = (payload: Pick<BarsPayload, 'stale' | 'notes'>) =>
  Boolean(payload.stale && payload.notes?.some((note) => note.includes(ON_ITS_WAY)))

/**
 * What the chart says about its own data: newer bars are on their way, the bars are old because the source failed, or
 * the latest session is not there yet. Null when the newest bar is the one to expect.
 */
export function coverageNote(payload: Pick<BarsPayload, 'coverage' | 'stale' | 'data_date' | 'notes'>, fetched: string): string | null {
  const last = payload.coverage.last ?? payload.data_date
  if (isUpdating(payload)) return t('正在更新，先显示 {fetched} 取得的日线，截至 {last}', { fetched, last })
  if (payload.stale) return t('数据源暂时取不到，显示的是 {fetched} 取得的日线，截至 {last}', { fetched, last })
  return lacksLatest(payload) ? t('日线截至 {last}，最近交易日（{latest_expected}）的数据还没有', { last, latest_expected: payload.coverage.latest_expected }) : null
}

/** How long an answer is good enough for the next reader: an old one is asked for again at once. */
export const barsStaleMs = (payload: Pick<BarsPayload, 'stale'> | undefined) => (payload?.stale ? 0 : 5 * 60_000)

/**
 * When to ask again while the bars are on screen: in ten seconds when newer ones are on their way, every minute while
 * the source fails or the last bar still moves, else every ten minutes (the backend answers from memory until a new
 * session has something to show).
 */
export function barsRefreshMs(payload: Pick<BarsPayload, 'stale' | 'notes' | 'last_bar_provisional'> | undefined): number {
  if (!payload) return 10 * 60_000
  if (isUpdating(payload)) return 10_000
  return payload.stale || payload.last_bar_provisional ? 60_000 : 10 * 60_000
}

/** "akshare.stock_zh_a_hist（东方财富）" → "东方财富"; other labels stay as they are. */
export function shortSource(source: string): string {
  return /（([^（）]+)）\s*$/.exec(source)?.[1] ?? (language() === 'en' ? / \(([^()]+)\)$/.exec(source)?.[1] : undefined) ?? source
}

// ---------------------------------------------------------------------------------------------
// The owner's trades on the chart

export interface ChartTrade {
  id: string
  /** The exchange's day of the trade. */
  date: string
  side: 'buy' | 'sell'
  account: string
  quantity: string
  price: string
  /** Read from the difference between two daily snapshots, not from the ledger. */
  estimated: boolean
}

export interface ChartEvent {
  id: string
  date: string
  kind: 'dividend' | 'split'
  /** "分红 ¥1,200.00 · 长持账户". */
  text: string
  /** A split: new shares per old share. */
  ratio?: string
}

export interface TradeMark {
  /** The candle. */
  index: number
  side: 'buy' | 'sell'
  trades: ChartTrade[]
  /** All of them are estimates. */
  estimated: boolean
}

/** Where a date stands: on a candle, between or after the bars without one, or before the period. */
type Place = { index: number } | 'missing' | 'before'

function placeOf(date: string, view: CandleView): Place {
  const index = view.dayIndex.get(date)
  if (index !== undefined) return { index }
  return view.candles.length > 0 && date < view.candles[0].from ? 'before' : 'missing'
}

export interface PlacedTrades {
  /** One mark per candle and side, buys first. */
  marks: TradeMark[]
  /** Trades of the period on a day without a bar: they are counted under the chart. */
  missing: ChartTrade[]
}

export function placeTrades(trades: ChartTrade[], view: CandleView): PlacedTrades {
  const marks = new Map<string, TradeMark>()
  const missing: ChartTrade[] = []
  for (const trade of [...trades].sort((a, b) => a.date.localeCompare(b.date))) {
    const place = placeOf(trade.date, view)
    if (place === 'missing') missing.push(trade)
    if (typeof place === 'string') continue
    const key = `${trade.side}:${place.index}`
    const mark = marks.get(key)
    if (mark) {
      mark.trades.push(trade)
      mark.estimated = mark.estimated && trade.estimated
    } else {
      marks.set(key, { index: place.index, side: trade.side, trades: [trade], estimated: trade.estimated })
    }
  }
  return { marks: [...marks.values()].sort((a, b) => a.index - b.index || a.side.localeCompare(b.side)), missing }
}

/** Dividends and splits in view, with the candle of their day (the next one when that day has no bar). */
export function placeEvents(events: ChartEvent[], view: CandleView): { index: number; events: ChartEvent[] }[] {
  const { candles } = view
  const at = new Map<number, ChartEvent[]>()
  for (const event of events) {
    if (!candles.length || event.date < candles[0].from) continue
    const next = candles.findIndex((candle) => candle.date >= event.date)
    const index = next < 0 ? candles.length - 1 : next
    at.set(index, [...(at.get(index) ?? []), event])
  }
  return [...at.entries()].sort((a, b) => a[0] - b[0]).map(([index, list]) => ({ index, events: list }))
}

// ---------------------------------------------------------------------------------------------
// Price levels: the average cost, a plan's prices, alerts

export type LevelGroup = 'cost' | 'plan' | 'alert'

export interface PriceLevel {
  id: string
  group: LevelGroup
  /** "成本", "止损", "提醒 ≤". */
  name: string
  /** The figure as the page shows it. */
  text: string
  /** The level's height in the plot. */
  price: number
  /** An entry band: the level is its upper edge. */
  low?: number
}

export interface PriceScale {
  axis: ValueAxis
  /** Levels drawn as lines, and those so far off that a line would flatten the candles. */
  drawn: PriceLevel[]
  above: PriceLevel[]
  below: PriceLevel[]
}

/** A level may stretch the scale by this part of the candles' own range, on either side. */
const REACH = 0.3

/** The value axis of the candles, the averages shown, and the levels that are near enough. */
export function priceScale(view: CandleView, options: {
  averages?: boolean; levels?: PriceLevel[]; label?: (value: number) => string
} = {}): PriceScale | null {
  const values: number[] = []
  for (const candle of view.candles) values.push(candle.high, candle.low)
  if (options.averages) for (const length of averagesOf(view)) for (const value of view.averages[length]) if (value !== null) values.push(value)
  if (!values.length) return null
  const min = Math.min(...values)
  const max = Math.max(...values)
  const reach = Math.max((max - min) * REACH, Math.abs(max) * 0.02)
  const drawn: PriceLevel[] = []
  const above: PriceLevel[] = []
  const below: PriceLevel[] = []
  for (const level of options.levels ?? []) {
    const low = level.low ?? level.price
    if (low > max + reach) above.push(level)
    else if (level.price < min - reach) below.push(level)
    else drawn.push(level)
  }
  const near = (value: number) => Math.max(min - reach, Math.min(max + reach, value))
  const include = drawn.flatMap((level) => [near(level.price), ...(level.low === undefined ? [] : [near(level.low)])])
  const axis = valueAxis([min, max], { include, pad: 0.04, label: options.label })
  return axis && { axis, drawn, above, below }
}

/**
 * Moves labels apart: the given heights, at least `gap` from each other and inside [min, max], in the order of the
 * heights and as near to them as that allows.
 */
export function spreadLabels(heights: number[], gap: number, min: number, max: number): number[] {
  const order = heights.map((height, index) => ({ height, index })).sort((a, b) => a.height - b.height || a.index - b.index)
  const placed = order.map(({ height }) => Math.max(min, Math.min(max, height)))
  for (let i = 1; i < placed.length; i += 1) placed[i] = Math.max(placed[i], placed[i - 1] + gap)
  if (placed.length && placed[placed.length - 1] > max) {
    placed[placed.length - 1] = max
    for (let i = placed.length - 2; i >= 0; i -= 1) placed[i] = Math.min(placed[i], placed[i + 1] - gap)
  }
  const out: number[] = []
  order.forEach(({ index }, i) => { out[index] = placed[i] })
  return out
}

/**
 * The middles of the names on the price axis, `size` high each: beside their line where there is room, else moved up or
 * down, clear of each other and of the tag of the last price (`tag`), which keeps its place. A name stays on its side of
 * the tag unless that side is full.
 */
export function axisNames(heights: number[], size: number, tag: { at: number; size: number }, min: number, max: number): number[] {
  const near = (tag.size + size) / 2
  const [top, bottom] = [tag.at - near, tag.at + near]
  const room = (from: number, to: number) => (to < from ? 0 : Math.floor((to - from) / size) + 1) // exact-ok: how many names fit
  const order = heights.map((_, index) => index).sort((a, b) => heights[a] - heights[b] || a - b)
  let above = order.filter((index) => heights[index] < tag.at).length
  while (above > room(min, top) && order.length - above < room(bottom, max)) above -= 1
  while (order.length - above > room(bottom, max) && above < room(min, top)) above += 1
  const out: number[] = []
  const place = (list: number[], from: number, to: number) => {
    spreadLabels(list.map((index) => heights[index]), size, from, to).forEach((at, i) => { out[list[i]] = at })
  }
  place(order.slice(0, above), min, Math.max(min, top))
  place(order.slice(above), Math.min(max, bottom), max)
  return out
}

// ---------------------------------------------------------------------------------------------
// The drawing

export type Tone = 'up' | 'down' | 'flat'

/** Red for a close over the open, green under it; the close before decides when both are equal. */
export function candleTone(candle: Pick<Candle, 'open' | 'close' | 'before'>): Tone {
  const from = candle.close !== candle.open ? candle.open : candle.before ?? candle.open
  return candle.close > from ? 'up' : candle.close < from ? 'down' : 'flat'
}

export interface CandlePaths {
  /** Filled shapes, one path a tone: the wicks and bodies, and the volume columns. */
  candles: Record<Tone, string>
  volume: Record<Tone, string>
  /** The candle that is still trading, drawn hollow: its wick, and the outlines of its body and its column. */
  open: { tone: Tone; wick: string; body: string; column: string } | null
  /** The width of a body in pixels. */
  bodyWidth: number
  /** The largest volume in view; null without any. */
  peak: number | null
}

export interface CandleBox {
  width: number
  /** Pixels from the top for a price. */
  y: (price: number) => number
  /** The strip of the volume: its top and height. */
  stripTop: number
  stripHeight: number
  /** Device pixels per CSS pixel: the edges land on whole ones, so a candle is sharp on any screen. */
  ratio?: number
}

/**
 * The candles and the volume as a few filled paths. Every edge is on a device pixel: a wick is one CSS pixel wide,
 * a body leaves a gap to the next one, and a day that closes where it opened keeps a line of one pixel.
 */
export function candlePaths(view: CandleView, box: CandleBox): CandlePaths {
  const { candles } = view
  const ratio = Math.max(1, box.ratio ?? 1)
  const snap = (value: number) => Math.round(value * ratio) // exact-ok: device pixels
  const css = (value: number) => String(Math.round((value / ratio) * 1000) / 1000) // exact-ok: pixels
  const slot = (box.width / Math.max(1, candles.length)) * ratio
  const wick = Math.max(1, Math.floor(ratio)) // exact-ok: device pixels
  let body = Math.max(wick, Math.min(Math.floor(15 * ratio), Math.round(slot * 0.7))) // exact-ok: device pixels
  // The same parity as the wick, which then stands in the middle.
  if ((body - wick) % 2) body = body + 1 <= slot - 0.5 * ratio ? body + 1 : Math.max(wick, body - 1)
  const rect = (x: number, top: number, w: number, h: number) => `M${css(x)} ${css(top)}h${css(w)}v${css(h)}h${css(-w)}z`
  const x = xScale(candles.length, box.width, { band: true })
  const volumes = candles.flatMap((candle) => (candle.volume === null ? [] : [candle.volume]))
  const peak = volumes.length ? Math.max(...volumes) : null
  const floor = snap(box.stripTop + box.stripHeight)
  const shapes: Record<Tone, string> = { up: '', down: '', flat: '' }
  const columns: Record<Tone, string> = { up: '', down: '', flat: '' }
  let open: CandlePaths['open'] = null
  candles.forEach((candle, index) => {
    const tone = candleTone(candle)
    const middle = Math.round(x(index) * ratio - wick / 2) // exact-ok: device pixels
    const left = middle - (body - wick) / 2
    const top = snap(box.y(Math.max(candle.open, candle.close)))
    const height = Math.max(wick, snap(box.y(Math.min(candle.open, candle.close))) - top)
    const high = Math.min(top, snap(box.y(candle.high)))
    const low = Math.max(top + height, snap(box.y(candle.low)))
    const tall = candle.volume === null || !peak ? 0 : Math.max(wick, Math.round((candle.volume / peak) * box.stripHeight * ratio)) // exact-ok: device pixels
    if (candle.provisional) {
      // Outlines are drawn inside their shape, so they keep its size.
      const half = wick / 2
      const outline = (t: number, h: number) => (body > 2 * wick && h > 2 * wick ? rect(left + half, t + half, body - wick, h - wick) : rect(left, t, body, h))
      open = {
        tone,
        wick: `${high < top ? rect(middle, high, wick, top - high) : ''}${low > top + height ? rect(middle, top + height, wick, low - top - height) : ''}`,
        body: outline(top, height),
        column: tall ? outline(floor - tall, tall) : '',
      }
      return
    }
    if (body > wick) {
      shapes[tone] += rect(left, top, body, height)
      if (high < top) shapes[tone] += rect(middle, high, wick, top - high)
      if (low > top + height) shapes[tone] += rect(middle, top + height, wick, low - top - height)
    } else {
      shapes[tone] += rect(middle, high, wick, low - high)
    }
    if (tall) columns[tone] += rect(left, floor - tall, body, tall)
  })
  return { candles: shapes, volume: columns, open, bodyWidth: body / ratio, peak }
}

/** The averages as lines over the candles. */
export function averagePaths(view: CandleView, width: number, y: (price: number) => number): Record<Average, string> {
  const x = xScale(view.candles.length, width, { band: true })
  return Object.fromEntries(AVERAGES.map((length) => [length, linePath(view.averages[length], x, y)])) as Record<Average, string>
}

/** The price at a height of the plot (the inverse of `yScale`). */
export function priceAt(axis: Pick<ValueAxis, 'min' | 'max'>, height: number, y: number): number {
  return axis.max - (y / height) * (axis.max - axis.min)
}

export { xScale, yScale }
