// 买卖当时, the drawing: which days are shown, on which side of the chosen trade every publication stands, and where each mark, step and
// label goes. The side comes from the days the service gives, never from pixels; the pixels then follow it: what was known stands left of
// the line, what came later right of it, and what is open lies on it. No mark ever changes sides with another trade. Pure TypeScript
// (node tests); everything here is pixels, the figures themselves are printed by words.ts.
import { dateTicks, evenLabels, labelWidth, linePath, placedTicks, valueAxis, type PlacedTick, type Point } from '../../lib/chart.ts'
import { axisNumber } from '../../lib/format.ts'
import { t } from '../../lib/i18n.ts'
import { compare } from '../market/decimal.ts'
import type { At, FactEvent, Figure, Timeline, Trade } from './types.ts'
import { proven, reportWord } from './words.ts'

export type Side = 'known' | 'same_day' | 'later'

/** The two comparisons of the service (core/facts/place.py): on strings, without a calendar. */
export function sideOf({ at }: { at: At }, { first_day: first, last_day: last }: Pick<Trade, 'first_day' | 'last_day'>): Side {
  if (first !== null && (at.session < first || (at.session === first && at.part === 'before'))) return 'known'
  return at.session > last ? 'later' : 'same_day'
}

// ---------------------------------------------------------------------------------------------
// Days

/** So many sessions are there at most: three years. */
export const REACH = 732
const YEAR = 243
/** A trade older than that has this many sessions before it and after it. */
const BEFORE = 180
const AFTER = 63
/** Calendar days a trade may lie before the bar it is drawn on (a weekend, a holiday), and after the last bar there is. */
const APART = 4
const AHEAD = 10

const daysApart = (from: string, to: string) => (Date.parse(to) - Date.parse(from)) / 864e5

/** The first bar of this day or after it; the number of bars when there is none yet, -1 before the first. */
export function slotOf(day: string, days: string[]): number {
  if (!days.length || day < days[0]) return -1
  const at = days.findIndex((bar) => bar >= day)
  return at < 0 ? days.length : at
}

/** The bar of a trade; 'early' before the first, 'bare' when that day has no price. */
export function tradeSlot(day: string, days: string[]): number | 'early' | 'bare' {
  const slot = slotOf(day, days)
  if (slot < 0) return days.length ? 'early' : 'bare'
  if (slot === days.length) return daysApart(days[slot - 1], day) <= AHEAD ? slot : 'bare'
  return daysApart(day, days[slot]) <= APART ? slot : 'bare'
}

/** The sessions on screen, [from, to): the last year; for an older trade the year around it; or everything. */
export function windowOf(count: number, slot: number | null, long: boolean): [number, number] {
  if (long || slot === null || count - slot <= YEAR) return [long ? 0 : Math.max(0, count - YEAR), count]
  return [Math.max(0, slot - BEFORE), Math.min(count, slot + AFTER + 1)]
}

/** More than nine months back there is a trade: one year of bars would not reach it. */
export const wantsYears = ({ trades, to }: Pick<Timeline, 'trades' | 'to'>) => trades.length > 0 && daysApart(trades[0].day, to) > 270

export interface Prices { days: string[]; closes: Point[] }

/** The bars the picture can use. */
export function pricesOf(bars: { date: string; close: number | null }[]): Prices {
  const kept = bars.slice(-REACH)
  return { days: kept.map((bar) => bar.date), closes: kept.map((bar) => bar.close) }
}

/** The trades that have a place on the prices, and how many have none. */
export function reachable(trades: Trade[], { days }: Prices): { trades: Trade[]; early: number; bare: number } {
  const slots = trades.map((trade) => tradeSlot(trade.day, days))
  const count = (what: string) => slots.filter((slot) => slot === what).length
  return { trades: trades.filter((_, at) => typeof slots[at] === 'number'), early: count('early'), bare: count('bare') }
}

// ---------------------------------------------------------------------------------------------
// The picture

const NARROW = 560
/** Names of the lanes on the left, values of the axis on the right. */
const LEFT = 120
const RIGHT = { desk: 56, phone: 48 }
const PRICE = { desk: 190, phone: 150 }
const GROWTH = 70
const EVENTS = { desk: 34, phone: 22 }
const DATES = 20

export interface TradeMark { x: number; y: number; first: number; trades: Trade[]; chosen: boolean }
export interface EventMark { x: number; y: number; r: number; side: Side; /** `x`: where its day is, `at`: where it is drawn. */ items: { event: FactEvent; slot: number; x: number; at: number }[] }
export interface Step { path: string; dot: { x: number; y: number } | null; proven: boolean }
/** `front`: over the veil that fades what came later. */
export interface Value { x: number; y: number; text: string; width: number; proven: boolean; front: boolean }
export interface Lane { id: 'growth' | 'events'; name: { x: number; y: number }; small: { x: number; y: number } }

export interface Picture {
  narrow: boolean
  width: number
  height: number
  /** The plot itself. */
  left: number
  plot: number
  /** The days shown; one place more than these when something falls on a session still to come. */
  days: string[]
  slots: number
  x: (slot: number) => number
  /** The chosen trade's day; null when there is none in the picture. */
  line: number | null
  /** Where the line ends, and the veil begins. */
  floor: number
  veil: number | null
  price: { path: string; axis: { y: number; label: string }[]; floor: number; closes: Point[] }
  trades: TradeMark[]
  /** Every trade shown, with its day. */
  placed: { trade: Trade; at: number }[]
  steps: Step[]
  values: Value[]
  events: EventMark[]
  /** The band of the events, for the hand; null without the lane. */
  band: [number, number] | null
  /** Where the words stand when the lane has nothing in this year. */
  quiet: { x: number; y: number } | null
  lanes: Lane[]
  rules: number[]
  ticks: (PlacedTick & { y: number })[]
}

interface Report { figure: Figure; also: Figure | null; at: At }

/** The reports in the order they came out: two of one session are one step, the newer one gives the value. One that came after a newer report was never in force. */
function reportsOf(figures: Figure[]): Report[] {
  const order = [...figures].sort((a, b) => a.at.session.localeCompare(b.at.session) || a.at.part.localeCompare(b.at.part) || a.period_end.localeCompare(b.period_end))
  const steps: Report[] = []
  for (const figure of order) {
    const last = steps[steps.length - 1]
    if (last && figure.period_end < last.figure.period_end) continue
    if (last && last.at.session === figure.at.session && last.at.part === figure.at.part) Object.assign(last, { also: last.figure, figure })
    else steps.push({ figure, also: null, at: figure.at })
  }
  return steps
}

/** The words of a step, the longest first. */
function valueTexts({ figure, also }: Report): string[] {
  const own = proven(figure.revenue)
  if (own === null) return [t('没有核对到')]
  if (figure.revenue.words === 'no_base') return [t('没有可比的数')]
  const other = also && proven(also.revenue)
  if (!also || !other) return [own]
  return [`${reportWord(figure)} ${own} · ${reportWord(also)} ${other}`, `${own} · ${reportWord(also)} ${other}`, own]
}

/** The heights of the steps. A figure without a percentage stands where the one before it does, one over 1000 % at the top. */
function levels(reports: Report[]): { values: number[]; min: number; max: number } {
  const rate = ({ figure: { revenue } }: Report) => (revenue.grade === 'later' || revenue.words || revenue.growth === null ? null : Number(revenue.growth)) // exact-ok: pixels
  const rates = reports.map(rate)
  const numbers = rates.filter((value) => value !== null)
  const [min, max] = [Math.min(...numbers), Math.max(...numbers)]
  if (!numbers.length) return { values: rates.map(() => 0), min: 0, max: 0 }
  let last = (min + max) / 2
  return { values: rates.map((value, at) => (last = value ?? (reports[at].figure.revenue.grade !== 'later' && reports[at].figure.revenue.words === 'over_ten' ? max : last))), min, max }
}

export interface PictureInput {
  prices: Prices
  facts: Timeline
  trade: Trade | null
  width: number
  /** Three years instead of one. */
  long?: boolean
}

/** Every position of the picture; null without two closes to draw a line between. */
export function pictureOf({ prices, facts, trade, width, long = false }: PictureInput): Picture | null {
  const all = prices.days
  const own = trade && tradeSlot(trade.day, all)
  const chosen = typeof own === 'number' ? trade : null
  const [from, to] = windowOf(all.length, typeof own === 'number' ? own : null, long)
  const days = all.slice(from, to)
  const closes = prices.closes.slice(from, to)
  const axis = valueAxis(closes, { label: axisNumber })
  if (!axis || closes.filter((close) => close !== null).length < 2) return null

  const narrow = width < NARROW
  const size = narrow ? 'phone' : 'desk'
  const left = narrow ? 0 : LEFT
  const plot = Math.max(1, width - left - RIGHT[size])
  /** Its place among the days shown; null outside of them. The one after the last bar belongs to the window that ends there. */
  const shown = (slot: number) => (slot >= from && (slot < to || (slot === all.length && to === all.length)) ? slot - from : null)

  const trades = facts.trades.flatMap((item) => {
    const slot = tradeSlot(item.day, all)
    const at = typeof slot === 'number' ? shown(slot) : null
    return at === null ? [] : [{ trade: item, at }]
  })
  const events = facts.lanes.events.items.flatMap((event) => {
    const at = shown(slotOf(event.at.session, all))
    return at === null ? [] : [{ event, at }]
  })
  const reports = reportsOf(facts.lanes.company.figures).flatMap((report) => {
    const slot = slotOf(report.at.session, all)
    const at = slot < from ? -1 : shown(slot)
    return at === null ? [] : [{ ...report, slot: at }]
  })
  const slots = days.length + (Math.max(0, ...[...trades, ...events].map((item) => item.at), ...reports.map((item) => item.slot)) === days.length ? 1 : 0)
  const x = (slot: number) => left + (plot * (slot + 0.5)) / slots
  const right = left + plot
  const line = chosen ? x((own as number) - from) : null

  /** Clearly on its side of the line, never past the middle to the next trade; where that leaves less than `least`, it stays and only its form tells the side. */
  const next = (before: boolean) => Math.min(Infinity, ...trades.map((item) => x(item.at)).filter((at) => (before ? at < line! : at > line!)).map((at) => Math.abs(line! - at)))
  const beside = (at: number, side: Side, wanted: number, least: number): number => {
    if (line === null) return at
    if (side === 'same_day') return line
    const room = Math.min(wanted, next(side === 'known') / 2)
    if (room < least) return at
    return side === 'known' ? Math.min(at, line - room) : Math.max(at, line + room)
  }
  const side = (item: { at: At }): Side => (chosen ? sideOf(item, chosen) : 'known')

  // The price.
  const tall = PRICE[size]
  const y = (value: number) => 14 + (tall - 34) * (1 - (value - axis.min) / (axis.max - axis.min))
  const labels = evenLabels(axis.ticks.map(axisNumber))
  const closeAt = (slot: number): number => {
    for (let at = Math.min(slot, closes.length - 1); at >= 0; at -= 1) if (closes[at] !== null) return closes[at]!
    return closes.find((close) => close !== null)!
  }

  // Trade marks: nearer than 11 px they are one with a number; the chosen one always stands alone.
  const groups: { first: number; items: typeof trades }[] = []
  for (const item of trades) {
    const at = x(item.at)
    const last = groups[groups.length - 1]
    if (last && item.trade !== chosen && last.items[last.items.length - 1].trade !== chosen && at - last.first < 11) last.items.push(item)
    else groups.push({ first: at, items: [item] })
  }
  const tradeMarks = groups.map(({ first, items }): TradeMark => ({
    first, trades: items.map((item) => item.trade), chosen: items[0].trade === chosen, y: y(closeAt(items[0].at)), x: items.reduce((sum, item) => sum + x(item.at), 0) / items.length,
  }))

  let top = tall + 4
  const rules = [tall - 5]
  const lanes: Lane[] = []
  /** Opens a lane; its top. */
  const lane = (id: Lane['id'], height: number): number => {
    const nameX = 0
    lanes.push(narrow ? { id, name: { x: nameX, y: top + 13 }, small: { x: nameX, y: top + 13 } } : { id, name: { x: nameX, y: top + 15 }, small: { x: nameX, y: top + 31 } })
    if (narrow) top += 18
    const start = top
    top += height
    rules.push(top + 4)
    top += narrow ? 9 : 11
    return start
  }

  // The growth of revenue, in steps.
  const steps: Step[] = []
  const values: Value[] = []
  if (reports.length) {
    const start = lane('growth', GROWTH)
    const { values: rates, min, max } = levels(reports)
    const height = (value: number) => start + 18 + (GROWTH - 36) * (1 - (value - min) / (max - min || 1))
    const starts = reports.map((report) => (report.slot < 0 ? left : beside(x(report.slot) - plot / slots / 2, side(report), 6, 3)))
    reports.forEach((report, at) => {
      const end = at + 1 < reports.length ? starts[at + 1] : right
      if (end <= left) return
      const good = proven(report.figure.revenue) !== null
      const begin = Math.max(starts[at], left)
      steps.push({
        path: `M${begin} ${height(rates[at])}H${end}${at + 1 < reports.length ? `V${height(rates[at + 1])}` : ''}`,
        dot: !good && starts[at] > left ? { x: begin, y: height(rates[at]) } : null, proven: good,
      })
    })
    const force = chosen ? reports.map(side).lastIndexOf('known') : reports.length - 1
    const order = [force, ...reports.map((_, at) => at).reverse().filter((at) => at !== force)].filter((at) => at >= 0)
    const edge = right + RIGHT[size]
    for (const at of order) {
      const end = at + 1 < reports.length ? starts[at + 1] : edge
      if (end <= left) continue
      const known = line !== null && side(reports[at]) === 'known'
      for (const text of valueTexts(reports[at])) {
        const wide = labelWidth(text)
        let begin = Math.min(Math.max(starts[at], left) + 3, edge - wide)
        if (known) {
          // Left of the line; the one in force may begin before its step.
          if (at === force) begin = Math.min(begin, line - wide - 4)
          if (begin < left || begin + wide + 4 > line) continue
        } else if (line !== null && begin < line + 3) continue
        if (values.some((other) => begin < other.x + other.width + 4 && begin + wide + 4 > other.x) || (at !== force && begin + wide > end + 20)) continue
        values.push({
          x: begin, y: height(rates[at]) + (at > 0 && rates[at] < rates[at - 1] ? 16 : -5), text, width: wide, proven: proven(reports[at].figure.revenue) !== null, front: known && at === force,
        })
        break
      }
    }
  }

  // What the company announced: marks of one side that would touch are one with a number, never across a trade.
  const marks: EventMark[] = []
  let band: Picture['band'] = null
  let quiet: Picture['quiet'] = null
  if (facts.lanes.events.items.length) {
    const height = EVENTS[size]
    const start = lane('events', height)
    const middle = start + height / 2
    band = [start - 4, start + height + 4]
    if (!events.length) quiet = { x: left + 3, y: middle + 4 }
    // Between two trade marks; what lies under one that stands for several is a place of its own.
    const spans = groups.map(({ first, items }) => [first, x(items[items.length - 1].at)])
    const zone = (at: number) => spans.reduce((count, [first, last]) => count + (first <= at ? 1 : 0) + (last < at ? 1 : 0), 0)
    const near = narrow ? 17 : 15
    for (const which of ['known', 'later', 'same_day'] as const) {
      const list = events.filter(({ event }) => side(event) === which)
        .map(({ event, at }) => ({ event, slot: at, x: x(at), at: beside(x(at), which, 13, 6) })).sort((a, b) => a.at - b.at || a.x - b.x)
      let last: EventMark | null = null
      for (const item of list) {
        const beforeIt: EventMark['items'][number] | undefined = last?.items[last.items.length - 1]
        if (last && beforeIt && (which === 'same_day' || (item.at - beforeIt.at < near && zone(item.x) === zone(beforeIt.x)))) last.items.push(item)
        else marks.push(last = { side: which, items: [item], x: 0, y: middle, r: 5 })
      }
    }
    for (const mark of marks) {
      mark.x = mark.items.reduce((sum, item) => sum + item.at, 0) / mark.items.length
      if (mark.items.length > 1) mark.r = 8
    }
  }

  const wide = plot + RIGHT[size]
  const ticks = placedTicks(dateTicks(days, Math.floor(plot / 74)), (at) => x(at) - left, wide).map((tick) => ({ ...tick, x: tick.x + left, y: top + 12 })) // exact-ok: how many labels fit
  return {
    narrow, width, height: top + DATES, left, plot, days, slots, x, line, floor: top, veil: line === null ? null : line + plot / slots / 2,
    price: { path: linePath(closes, x, y), axis: axis.ticks.map((value, at) => ({ y: y(value), label: labels[at] })), floor: tall, closes },
    trades: tradeMarks, placed: trades, steps, values, events: marks, band, quiet, lanes, rules, ticks,
  }
}

// ---------------------------------------------------------------------------------------------
// The hand

/** What a finger can hit. */
export const NEAR = 22

export function tradeNear({ trades }: Pick<Picture, 'trades'>, x: number, within = NEAR): TradeMark | null {
  const [first] = [...trades].sort((a, b) => Math.abs(a.x - x) - Math.abs(b.x - x) || Number(a.chosen) - Number(b.chosen)) // exact-ok: a flag
  return first && Math.abs(first.x - x) <= within ? first : null
}

/** Everything near a point of the lane, newest first: two marks that overlap are both named. */
export function eventsNear({ events }: Pick<Picture, 'events'>, x: number, within = NEAR): FactEvent[] {
  return events.filter((mark) => Math.abs(mark.x - x) <= within).flatMap((mark) => mark.items.map((item) => item.event))
    .sort((a, b) => b.published.localeCompare(a.published) || b.id.localeCompare(a.id))
}

/** What stands in the picture on this day. */
export function onDay({ events, placed }: Pick<Picture, 'events' | 'placed'>, slot: number): { events: FactEvent[]; trades: Trade[] } {
  return {
    events: events.flatMap((mark) => mark.items).filter((item) => item.slot === slot).map((item) => item.event).sort((a, b) => a.published.localeCompare(b.published)),
    trades: placed.filter((item) => item.at === slot).map((item) => item.trade),
  }
}

/** Whether his price lies outside the lowest and highest of that day: the line is adjusted, his price is as it was. */
export function outside(trade: Trade, bar: { low: number | null; high: number | null } | undefined): boolean {
  if (!bar || bar.low === null || bar.high === null) return false
  return compare(trade.price, String(bar.low)) === -1 || compare(trade.price, String(bar.high)) === 1
}
