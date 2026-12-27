// What the linked chart draws, worked out from the arrays of the service: every array has one entry per session, so a day is its index
// everywhere, on the axis, in the readout, in a measurement and in the table. Nothing here is a figure of the result: prices are
// put on one scale for the eye, lines are given as the capital = 100, and the days between two marks are compared.
// Pure TypeScript (no `@/` imports, no JSX) so node tests can load it.
import type { DataSeries, RunEvent, Series, Trade } from '../../../features/backtest/contract.ts'
import type { Unfilled } from '../../../features/backtest/types.ts'
import { t } from '../../../lib/i18n.ts'

/** The stored bars of a stock, or the whole series of a run. */
export type ChartInput = Pick<DataSeries, 'dates' | 'open' | 'high' | 'low' | 'close' | 'volume' | 'factor'> & Partial<Omit<Series, Exclude<keyof DataSeries, 'indicators'>>>
type Line = (number | null)[]

/** 前复权: prices of the past on today's scale. 真实价格: as they were traded. Only the drawing changes. */
export type PriceView = 'qfq' | 'traded'

/** What a price of day i is multiplied by to be drawn. */
export function viewScale(factor: number[], view: PriceView): number[] {
  const last = factor[factor.length - 1] || 1
  return factor.map((value) => (view === 'qfq' ? value / last : 1))
}

/** Whether a day is drawn at another price than it was traded at: there was a dividend or a split after it. */
export function drawnApart(factor: number[], index: number): boolean {
  const last = factor[factor.length - 1] || 1
  return Math.abs((factor[index] ?? last) / last - 1) > 1e-6
}

/** The days as seconds of UTC, which the chart library reads fastest. */
export const dayTimes = (dates: string[]): number[] => dates.map((day) => Date.parse(`${day}T00:00:00Z`) / 1000)

export interface Point { time: number; value?: number }
export interface Candle { time: number; open?: number; high?: number; low?: number; close?: number }

/** A line with its gaps: a day without a value is a day without a point, never a zero. */
export const linePoints = (times: number[], values: Line, scale?: number[]): Point[] =>
  times.map((time, index) => {
    const value = values[index]
    return value === null || value === undefined ? { time } : { time, value: scale ? value * scale[index] : value }
  })

export function candlePoints(times: number[], input: ChartInput, scale: number[]): Candle[] {
  return times.map((time, index) => {
    const [open, high, low, close] = [input.open[index], input.high[index], input.low[index], input.close[index]]
    if (open === null || high === null || low === null || close === null) return { time }
    const by = scale[index]
    return { time, open: open * by, high: high * by, low: low * by, close: close * by }
  })
}

/** Money as an index: the capital is 100, so 118.23 is +18.23 %. */
export const asIndex = (values: Line, capital: number): Line => values.map((value) => (value === null ? null : (value / capital) * 100))
export const asPercent = (values: Line): Line => values.map((value) => (value === null ? null : value * 100))

/** The day every line starts from (the close before the first possible fill); 0 for bars without a run. */
export const baseDay = (input: ChartInput): number => Math.max(0, (input.window ?? 0) - 1)

// -------------------------------------------------------------------------------------------------
// Days in view

export interface View { from: number; to: number }
/** The last day that stands whole in the picture. */
export const lastSeen = (view: View): number => Math.max(0, Math.floor(view.to + 0.25)) // exact-ok: a day's number
export type PeriodId = '3m' | '1y' | '3y' | '5y' | 'all'
const MONTHS: [PeriodId, string, number][] = [['3m', t('3月'), 3], ['1y', t('1年'), 12], ['3y', t('3年'), 36], ['5y', t('5年'), 60]]

/** `day` minus whole months, held inside the month: 31 May minus 3 is 28 February. */
function monthsBefore(day: string, months: number): string {
  const [year, month, date] = day.split('-').map((part) => parseInt(part, 10))
  const first = new Date(Date.UTC(year, month - 1 - months, 1))
  const last = new Date(Date.UTC(first.getUTCFullYear(), first.getUTCMonth() + 1, 0)).getUTCDate()
  first.setUTCDate(Math.min(date, last))
  return first.toISOString().slice(0, 10)
}

/** The first day on or after `day`; the number of days when there is none. */
export function indexOn(dates: string[], day: string): number {
  let [low, high] = [0, dates.length]
  while (low < high) {
    const middle = (low + high) >> 1
    if (dates[middle] < day) low = middle + 1
    else high = middle
  }
  return low
}

/** The buttons above the chart: 全部 from the base day on, and the shorter periods that show clearly less than that. */
export function periodViews(input: ChartInput): { id: PeriodId; label: string; view: View }[] {
  const { dates } = input
  if (!dates.length) return []
  const [first, last] = [baseDay(input), dates.length - 1]
  const all = last - first
  // A little of the days before the start, so that a mark on the first day is whole.
  const start = Math.max(0, first - Math.max(1, all * 0.008))
  const shorter = MONTHS.map(([id, label, months]) => ({ id, label, view: { from: Math.max(first, indexOn(dates, monthsBefore(dates[last], months)) - 1), to: last } }))
    .filter(({ view }) => view.to - view.from < all * 0.9)
  return [...shorter, { id: 'all', label: t('全部'), view: { from: start, to: last } }]
}

/** The period button that matches what is in view, give or take a day; null after panning or zooming. */
export const periodOf = (input: ChartInput, view: View): PeriodId | null =>
  periodViews(input).find((item) => Math.abs(item.view.from - view.from) <= 1 && Math.abs(item.view.to - view.to) <= 1)?.id ?? null

/** Under this many pixels a day, red and green candles run into each other: the closes are drawn as a line. */
export const CANDLE_FROM = 2
export const drawsCandles = (pixelsPerDay: number): boolean => pixelsPerDay >= CANDLE_FROM

/** Days that share one column of the volume, so that a column is at least 3 px wide. */
export const volumeBucket = (pixelsPerDay: number): number => (pixelsPerDay >= CANDLE_FROM ? 1 : Math.ceil(3 / Math.max(pixelsPerDay, 0.02))) // exact-ok: pixels

/** The volume as drawn when days share a column: each column is their mean. The readout and the table keep the day's own. */
export function bucketed(values: Line, size: number): Line {
  if (size <= 1) return values
  const out: Line = []
  for (let from = 0; from < values.length; from += size) {
    const part = values.slice(from, from + size)
    const known = part.filter((value): value is number => value !== null)
    const mean = known.length ? known.reduce((sum, value) => sum + value, 0) / known.length : null
    for (let at = 0; at < part.length; at += 1) out.push(mean)
  }
  return out
}

// -------------------------------------------------------------------------------------------------
// Marks

export interface Mark {
  kind: 'buy' | 'sell' | 'missed' | 'event'
  index: number
  /** Drawn at this price (on the chart's scale); null: on the lower edge. */
  price: number | null
  side: 'above' | 'below' | 'edge'
  /** The trade it belongs to. */
  trade: number | null
}

const lastKnown = (values: Line, index: number): number | null => {
  for (let at = Math.min(index, values.length - 1); at >= 0; at -= 1) if (values[at] !== null) return values[at]
  return null
}

const isBuy = (item: Unfilled): boolean => /buy|买/i.test(item.direction ?? '') // zh-ok: the direction of an older record

/** Orders that came to nothing. One that was filled in part, or later, has its fill: a hollow mark beside that would say the opposite. */
const cameToNothing = ({ outcome }: Unfilled): boolean => outcome !== 'partial' && outcome !== 'filled_late'

/** Purchases below the low, sales above the high, orders that were not filled where they would have been, events on the lower edge. */
export function marksOf(input: ChartInput, scale: number[], trades: Trade[] = [], events: Pick<RunEvent, 'date'>[] = [], unfilled: Unfilled[] = []): Mark[] {
  const at = new Map(input.dates.map((day, index) => [day, index]))
  const place = (day: string | null | undefined, kind: Mark['kind'], side: Mark['side'], trade: number | null): Mark[] => {
    const index = day ? at.get(day) : undefined
    if (index === undefined) return []
    const price = lastKnown(side === 'above' ? input.high : input.low, index)
    return [{ kind, index, side, trade, price: side === 'edge' || price === null ? null : price * scale[index] }]
  }
  return [
    ...events.flatMap(({ date }) => place(date, 'event', 'edge', null)),
    ...unfilled.filter(cameToNothing).flatMap((item) => place(item.date ?? item.signal_date, 'missed', isBuy(item) ? 'below' : 'above', null)),
    ...trades.flatMap((trade) => [...place(trade.buy_date, 'buy', 'below', trade.no), ...place(trade.sell_date, 'sell', 'above', trade.no)]),
  ]
}

export const isChosen = (mark: Pick<Mark, 'trade'>, selected: number | null): boolean => mark.trade !== null && mark.trade === selected
/** The order of drawing: the marks of the selected trade last. With none selected nothing moves, so a trade stays over an order that was not filled. */
export const inOrder = <T extends Pick<Mark, 'trade'>>(marks: T[], selected: number | null): T[] => [...marks.filter((mark) => !isChosen(mark, selected)), ...marks.filter((mark) => isChosen(mark, selected))]

/** More than one mark for every 14 px in view: they are drawn at half their size. */
export function crowded(marks: Mark[], view: View, width: number): boolean {
  const shown = marks.filter(({ kind, index }) => kind !== 'event' && index >= view.from && index <= view.to).length
  return width > 0 && shown * 14 > width
}

/** How far two triangles of one side stand apart at least, in pixels: nearer ones run into a band that hides the price. `many`: where all of them are crowded. */
export const APART = { few: 11, many: 26 }

/**
 * The marks there is no room for a triangle for; each of them is still drawn, as a short thin line at its place. A trade has its triangles
 * at both ends or at none, in the order of the trades, and an order that was not filled takes what room they leave. The days in view do
 * not matter, so that nothing changes under a hand that moves them: only zooming in brings the triangles, in the end all of them.
 */
export function withoutRoom(marks: Mark[], pixelsPerDay: number, apart = APART.few): Set<Mark> {
  const taken: Record<'above' | 'below', number[]> = { above: [], below: [] }
  const out = new Set<Mark>()
  /** Where a day stands among those that have a triangle, and whether both neighbours are far enough. */
  const place = (side: 'above' | 'below', index: number): { at: number; free: boolean } => {
    const days = taken[side]
    let [low, high] = [0, days.length]
    while (low < high) {
      const middle = (low + high) >> 1
      if (days[middle] < index) low = middle + 1
      else high = middle
    }
    const far = (day: number | undefined) => day === undefined || Math.abs(day - index) * pixelsPerDay >= apart
    return { at: low, free: far(days[low]) && far(days[low - 1]) }
  }
  const settle = (group: Mark[]) => {
    const wanted = group.flatMap((mark) => (mark.side === 'edge' ? [] : [{ mark, side: mark.side }]))
    if (!wanted.every(({ mark, side }) => place(side, mark.index).free)) return wanted.forEach(({ mark }) => out.add(mark))
    for (const { mark, side } of wanted) taken[side].splice(place(side, mark.index).at, 0, mark.index)
  }
  const trades = new Map<number, Mark[]>()
  for (const mark of marks) if (mark.trade !== null) trades.set(mark.trade, [...(trades.get(mark.trade) ?? []), mark])
  trades.forEach(settle)
  for (const mark of marks) if (mark.trade === null) settle([mark])
  return out
}

/** The trade before or after a day: the one bought last before it, or first after it. */
export function stepTrade(trades: Trade[], day: string, step: 1 | -1): Trade | null {
  const sorted = [...trades].sort((a, b) => a.buy_date.localeCompare(b.buy_date))
  return (step > 0 ? sorted.find((trade) => trade.buy_date > day) : sorted.reverse().find((trade) => trade.buy_date < day)) ?? null
}

/** The trade held on a day, or the one whose mark stands within `reach` days of it. */
export function tradeAt(trades: Trade[], dates: string[], index: number, reach: number): Trade | null {
  let best: { trade: Trade; far: number } | null = null
  for (const trade of trades) {
    for (const day of [trade.buy_date, trade.sell_date]) {
      if (!day) continue
      const far = Math.abs(indexOn(dates, day) - index)
      if (far <= reach && (!best || far < best.far)) best = { trade, far }
    }
  }
  return best?.trade ?? null
}

/** The days that show a trade with room on both sides: a third of its length, and at least 20 days. */
export function viewOfTrade(trade: Pick<Trade, 'buy_date' | 'sell_date'>, dates: string[]): View {
  const from = indexOn(dates, trade.buy_date)
  const to = trade.sell_date ? indexOn(dates, trade.sell_date) : dates.length - 1
  const room = Math.max(20, (to - from) / 3)
  return { from: Math.max(0, from - room), to: Math.min(dates.length - 1, to + room) }
}

// -------------------------------------------------------------------------------------------------
// One day, and the days between two

/** The day's change of the stock with its dividends and splits: what a holder saw. */
export function dayChange(input: ChartInput, index: number): number | null {
  const close = input.close[index]
  const before = index > 0 ? lastKnown(input.close, index - 1) : null
  if (close === null || before === null) return null
  // The close before stands under its own factor, however many halted days ago it was.
  let at = index - 1
  while (at > 0 && input.close[at] === null) at -= 1
  return (close * input.factor[index]) / (before * input.factor[at]) - 1
}

export interface Measured {
  from: string
  to: string
  sessions: number
  /** With dividends and splits, in either price view. */
  stock: number | null
  strategy: number | null
  hold: number | null
  index: number | null
}

/** The change of the stock and of each line from one day's close to another's. null: a line that had not started. */
export function measure(input: ChartInput, a: number, b: number): Measured {
  const [from, to] = a <= b ? [a, b] : [b, a]
  const change = (line: Line | null | undefined, factor?: number[]): number | null => {
    if (!line) return null
    const grown = factor ? line.map((value, at) => (value === null ? null : value * factor[at])) : line
    const [start, end] = [lastKnown(grown, from), lastKnown(grown, to)]
    return start === null || end === null ? null : end / start - 1
  }
  return {
    from: input.dates[from], to: input.dates[to], sessions: to - from, stock: change(input.close, input.factor),
    strategy: change(input.equity), hold: change(input.hold), index: change(input.index),
  }
}

/** A number that a method compares an indicator with, for the pane of that indicator. */
export interface Level { group: string; value: number }

/** The own panes of a method (RSI, MACD …), one group at a time. */
export function ownGroups(input: ChartInput): { id: string; label: string }[] {
  const groups = new Map<string, string>()
  for (const line of input.indicators ?? []) if (line.pane === 'own' && !groups.has(line.group)) groups.set(line.group, line.label)
  return [...groups].map(([id, label]) => ({ id, label }))
}
