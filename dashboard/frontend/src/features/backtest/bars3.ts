// What 看数据 works out from the stored days: weeks and months, the lines that are switched on and the words the service knows them by,
// the days in question, which bars are in view, and what was read in a CSV file. A stored price is never changed here:
// inside a week or a month, and in the view 前复权, prices are put on one scale with the factor the service sent beside them.
// Pure TypeScript (no `@/` imports, no JSX) so node tests can load it.
import { t } from '../../lib/i18n.ts'
import type { Catalog, CsvLook, DataQuality, DataSeries, Series } from './contract.ts'

type Line = (number | null)[]
export type StockItem = Catalog['items'][number]
export type DataEvent = DataSeries['events'][number]
export type Indicator = Series['indicators'][number]

// -------------------------------------------------------------------------------------------------
// Days, weeks and months

export type Step = 'day' | 'week' | 'month'
export type Days = Pick<DataSeries, 'dates' | 'open' | 'high' | 'low' | 'close' | 'volume' | 'factor'> & { share_factor?: number[] }

export interface Bars extends Days {
  share_factor: number[]
  /** The first and the last of the days that make up a bar, by their index. */
  from: number[]
  to: number[]
}

const DAY = 86_400_000
/** Monday of the week a day is in, as a number of weeks: 1970-01-01 was a Thursday. */
const weekOf = (day: string): string => String(Math.floor((Date.parse(`${day}T00:00:00Z`) / DAY + 3) / 7)) // exact-ok: a week's number
const KEY: Record<Step, (day: string) => string> = { day: (day) => day, week: weekOf, month: (day) => day.slice(0, 7) }

/**
 * The bars of a step. A week opens at the open of its first traded day and closes at the close of its last; when a dividend or a split
 * falls inside it, the prices before are put on the scale of its last day (and its volume in the shares of that day), or a ten-for-one
 * split would draw one candle ten times as high. A bar whose days were all without a trade is empty.
 */
export function barsOf(days: Days, step: Step): Bars {
  const { dates, factor } = days
  const shares = days.share_factor ?? dates.map(() => 1)
  if (step === 'day') return { ...days, share_factor: shares, from: dates.map((_, at) => at), to: dates.map((_, at) => at) }
  const out: Bars = { dates: [], open: [], high: [], low: [], close: [], volume: [], factor: [], share_factor: [], from: [], to: [] }
  for (let first = 0; first < dates.length;) {
    const key = KEY[step](dates[first])
    let last = first
    while (last + 1 < dates.length && KEY[step](dates[last + 1]) === key) last += 1
    let [open, high, low, close, volume]: (number | null)[] = [null, null, null, null, null]
    for (let at = first; at <= last; at += 1) {
      const by = factor[at] / factor[last]
      const [o, h, l, c, v] = [days.open[at], days.high[at], days.low[at], days.close[at], days.volume[at]]
      if (o !== null && open === null) open = o * by
      if (h !== null) high = Math.max(high ?? -Infinity, h * by)
      if (l !== null) low = Math.min(low ?? Infinity, l * by)
      if (c !== null) close = c * by
      if (v !== null) volume = (volume ?? 0) + (v * shares[last]) / shares[at]
    }
    out.dates.push(dates[last])
    out.open.push(open); out.high.push(high); out.low.push(low); out.close.push(close); out.volume.push(volume)
    out.factor.push(factor[last]); out.share_factor.push(shares[last])
    out.from.push(first); out.to.push(last)
    first = last + 1
  }
  return out
}

/** A line of the days on the bars of a step: its value on the last day of each. */
export const onBars = (values: Line, bars: Pick<Bars, 'to'>): Line => bars.to.map((at) => values[at] ?? null)

/** The bar a day belongs to; the next one for a day without a bar, the last one after the end. */
export function barOf(bars: Pick<Bars, 'dates'>, day: string): number {
  let [low, high] = [0, bars.dates.length - 1]
  while (low < high) {
    const middle = (low + high) >> 1
    if (bars.dates[middle] < day) low = middle + 1
    else high = middle
  }
  return Math.max(0, low)
}

export type PriceView = 'qfq' | 'traded'

/** What the prices, and what the volumes, of each bar are multiplied by to be drawn. 前复权: today's prices, today's shares. */
export function drawnScales(bars: Pick<Bars, 'factor' | 'share_factor'>, view: PriceView): { price: number[]; shares: number[] } {
  const last = (values: number[]) => values[values.length - 1] || 1
  if (view === 'traded') return { price: bars.factor.map(() => 1), shares: bars.factor.map(() => 1) }
  return { price: bars.factor.map((value) => value / last(bars.factor)), shares: bars.share_factor.map((value) => last(bars.share_factor) / (value || 1)) }
}

export const timesBy = (values: Line, by: number[]): Line => values.map((value, at) => (value === null || value === undefined ? null : value * by[at]))

// -------------------------------------------------------------------------------------------------
// Which bars are in view

export interface View { from: number; to: number }
export type SpanId = '3m' | '6m' | '1y' | '3y' | '5y' | '10y' | 'all'
const SPANS: [SpanId, string, number][] = [
  ['3m', t('3月'), 3], ['6m', t('6月'), 6], ['1y', t('1年'), 12], ['3y', t('3年'), 36], ['5y', t('5年'), 60], ['10y', t('10年'), 120],
]

/** `day` minus whole months, held inside the month: 31 May minus 3 is 28 February. */
export function monthsBefore(day: string, months: number): string {
  const [year, month, date] = day.split('-').map((part) => parseInt(part, 10))
  const first = new Date(Date.UTC(year, month - 1 - months, 1))
  const last = new Date(Date.UTC(first.getUTCFullYear(), first.getUTCMonth() + 1, 0)).getUTCDate()
  first.setUTCDate(Math.min(date, last))
  return first.toISOString().slice(0, 10)
}

/**
 * The buttons over the chart: each span the stored days cover in full, and 全部. `earliest` is the first stored day, which can lie before
 * the first one that was read: then 全部 has no view yet (null) and has to be read. A week is named by its last day, so
 * `read`, the first day that was read, is told apart from the first bar.
 */
export function spanViews(bars: Pick<Bars, 'dates'>, earliest: string, read = bars.dates[0]): { id: SpanId; label: string; view: View | null }[] {
  const { dates } = bars
  if (!dates.length) return []
  const last = dates.length - 1
  const spans = SPANS.flatMap(([id, label, months]) => {
    const start = monthsBefore(dates[last], months)
    // A little short of it still counts: ten years were asked for, and the first of those days may have been a Sunday.
    return monthsBefore(start, -1) < earliest ? [] : [{ id, label, view: { from: barOf(bars, start), to: last } }]
  })
  return [...spans, { id: 'all', label: t('全部'), view: earliest < read ? null : { from: 0, to: last } }]
}

/** The button that matches what is in view, give or take a bar; null after moving or zooming. */
export const spanOf = (spans: ReturnType<typeof spanViews>, view: View | null): SpanId | null =>
  (view && [...spans].reverse().find((item) => item.view && Math.abs(item.view.from - view.from) <= 1 && Math.abs(item.view.to - view.to) <= 1)?.id) ?? null

/** The same days on other bars: what stays in view when weeks take the place of days. */
export function sameDays(view: View, before: Pick<Bars, 'dates'>, after: Pick<Bars, 'dates'>): View {
  const day = (at: number) => before.dates[Math.max(0, Math.min(before.dates.length - 1, Math.round(at)))] // exact-ok: a day's number
  const [from, to] = [barOf(after, day(view.from)), barOf(after, day(view.to))]
  // Fewer than a dozen bars say little: a month on weekly bars gets some room before it.
  return { from: Math.max(0, Math.min(from, to - 24)), to }
}

/** Days around one in question, enough to see what was usual before and after. */
export function around(at: number, count: number, room = 45): View {
  const to = Math.min(count - 1, at + room)
  return { from: Math.max(0, Math.min(at - room, to - 2 * room)), to }
}

// -------------------------------------------------------------------------------------------------
// Lines on the chart

export type LineId = 'sma' | 'ema' | 'boll' | 'channel' | 'volume_sma' | 'macd' | 'rsi' | 'kdj' | 'atr'

export interface LineKind {
  id: LineId
  name: string
  /** One sentence: what it shows. */
  says: string
  /** The numbers of one line, with their names; `many`: a list of periods, a line for each. */
  numbers: { label: string; usual: number; min: number; max: number; whole?: boolean }[]
  many?: boolean
}

const days = (label: string, usual: number, min = 2) => ({ label, usual, min, max: 1000, whole: true })

export const LINE_KINDS: LineKind[] = [
  { id: 'sma', name: t('均线'), says: t('最近几天收盘价的平均。可以填几个天数，每个画一条。'), numbers: [days(t('天数'), 20)], many: true },
  { id: 'ema', name: t('指数均线'), says: t('越近的日子分量越重的平均。'), numbers: [days(t('天数'), 20)], many: true },
  { id: 'boll', name: t('布林带'), says: t('均线上下各几个标准差，宽窄就是起伏的大小。'), numbers: [days(t('天数'), 20), { label: t('倍数'), usual: 2, min: 0.1, max: 10 }] },
  { id: 'channel', name: t('最高和最低'), says: t('之前这些天里的最高价和最低价，不算当天。'), numbers: [days(t('天数'), 20)] },
  { id: 'volume_sma', name: t('成交量均线'), says: t('最近几天成交量的平均。'), numbers: [days(t('天数'), 20)] },
  { id: 'macd', name: 'MACD', says: t('快慢两条均线的差，和这个差自己的平均。柱子是两者相减，没有乘 2。'), numbers: [days(t('快'), 12), days(t('慢'), 26), days(t('平均'), 9)] },
  { id: 'rsi', name: 'RSI', says: t('最近涨的力气占多少，0 到 100。'), numbers: [days(t('天数'), 14)] },
  { id: 'kdj', name: 'KDJ', says: t('收盘价在最近高低之间的位置，再平均两次。J 是 3K 减 2D。'), numbers: [days(t('天数'), 9), days(t('K 平均'), 3, 1), days(t('D 平均'), 3, 1)] },
  { id: 'atr', name: 'ATR', says: t('每天平均波动多少钱，跳空也算。'), numbers: [days(t('天数'), 14)] },
]
const KIND = new Map(LINE_KINDS.map((kind) => [kind.id, kind]))
/** Lines of one kind with a list of periods. */
export const MOST_PERIODS = 4

export type LineSettings = Record<LineId, { on: boolean; numbers: number[] }>

const usual = (kind: LineKind): number[] => (kind.id === 'sma' ? [20, 60] : kind.numbers.map((number) => number.usual))
export const USUAL_LINES = Object.fromEntries(LINE_KINDS.map((kind) => [kind.id, { on: kind.id === 'sma', numbers: usual(kind) }])) as LineSettings

/** What is wrong with the numbers of a line; null when nothing is. */
export function lineProblem(id: LineId, numbers: number[]): string | null {
  const kind = KIND.get(id)!
  if (kind.many) {
    const { min, max } = kind.numbers[0]
    if (!numbers.length) return t('填一个天数，例如 20')
    if (numbers.length > MOST_PERIODS) return t('最多 {count} 个天数', { count: MOST_PERIODS })
    return numbers.every((value) => Number.isInteger(value) && value >= min && value <= max) ? null : t('天数是 {min} 到 {max} 的整数', { min, max })
  }
  const wrong = kind.numbers.find(({ min, max, whole }, at) => !(numbers[at] >= min && numbers[at] <= max) || (whole && !Number.isInteger(numbers[at])))
  if (wrong) return wrong.whole ? t('{label}是 {min} 到 {max} 的整数', { label: wrong.label, min: wrong.min, max: wrong.max }) : t('{label}在 {min} 到 {max} 之间', { label: wrong.label, min: wrong.min, max: wrong.max })
  return id === 'macd' && numbers[0] >= numbers[1] ? t('快的天数要比慢的少') : null
}

/** Settings read back from this browser: what cannot be read is as usual. */
export function readLines(text: string | null): LineSettings {
  try {
    const kept = JSON.parse(text ?? 'null') as Partial<LineSettings> | null
    return Object.fromEntries(LINE_KINDS.map((kind) => {
      const { on, numbers } = kept?.[kind.id] ?? {}
      const good = Array.isArray(numbers) && numbers.every((value) => typeof value === 'number') && lineProblem(kind.id, numbers) === null
      return [kind.id, { on: typeof on === 'boolean' ? on : USUAL_LINES[kind.id].on, numbers: good ? numbers : USUAL_LINES[kind.id].numbers }]
    })) as LineSettings
  } catch {
    return USUAL_LINES
  }
}

const SPEC: Record<LineId, (numbers: number[]) => string[]> = {
  sma: (list) => list.map((value) => `sma:${value}`), ema: (list) => list.map((value) => `ema:${value}`),
  boll: (list) => [`boll:${list.join(':')}`], channel: ([period]) => [`highest:${period}`, `lowest:${period}`], volume_sma: ([period]) => [`volume_sma:${period}`],
  macd: (list) => [`macd:${list.join(':')}`], rsi: ([period]) => [`rsi:${period}`], kdj: (list) => [`kdj:${list.join(':')}`], atr: ([period]) => [`atr:${period}`],
}
/** The service draws at most this many a request. */
export const A_REQUEST = 5

/** What to ask the service for, split into requests: [['sma:20', 'sma:60'], …]; [''] when no line is on. */
export function lineRequests(settings: LineSettings): string[] {
  const specs = LINE_KINDS.flatMap(({ id }) => (settings[id].on && lineProblem(id, settings[id].numbers) === null ? SPEC[id](settings[id].numbers) : []))
  const out: string[] = []
  for (let at = 0; at < specs.length; at += A_REQUEST) out.push(specs.slice(at, at + A_REQUEST).join(','))
  return out.length ? out : ['']
}

/** How many lines are switched on, by kind: the number on the button. */
export const linesOn = (settings: LineSettings): number => LINE_KINDS.filter(({ id }) => settings[id].on).length

/** The service's lines by the pane they stand in: with the candles, with the volume, and one pane for each other group. */
export function linePanes(indicators: Indicator[]): { price: Indicator[]; volume: Indicator[]; own: { id: string; lines: Indicator[] }[] } {
  const own = new Map<string, Indicator[]>()
  for (const line of indicators) if (line.pane === 'own' && line.group !== 'volume') own.set(line.group, [...own.get(line.group) ?? [], line])
  return {
    price: indicators.filter(({ pane }) => pane === 'price'), volume: indicators.filter(({ pane, group }) => pane === 'own' && group === 'volume'),
    own: [...own].map(([id, lines]) => ({ id, lines: id === 'kdj' ? withJ(lines) : lines })),
  }
}

/** The J of KDJ, which most programs draw as well: 3K - 2D, from the two lines of the service. */
function withJ(lines: Indicator[]): Indicator[] {
  if (lines.length !== 2) return lines
  const [k, d] = lines
  return [k, d, { ...d, key: 'kdj_j', label: 'J', values: k.values.map((value, at) => (value === null || d.values[at] === null ? null : 3 * value - 2 * d.values[at]!)) }]
}

/** Marks of a pane that people read it by; empty for one without. */
export const GUIDES: Record<string, number[]> = { rsi: [30, 70], kdj: [20, 80], macd: [0] }
/** Lines drawn as columns from zero. */
export const isColumns = (line: Pick<Indicator, 'key'>): boolean => line.key.startsWith('macd_hist')

// -------------------------------------------------------------------------------------------------
// Dividends, splits and days in question

const trim = (value: number, places: number): string => String(Number(value.toFixed(places))) // exact-ok: a word on the chart; the table keeps every digit

/** Money for one share: two places, and more only for amounts so small that two would say little: ¥28.02, ¥0.088, $0.4231. */
export function perShare(value: number, symbol: string): string {
  const places = value >= 1 || value === 0 ? 2 : Math.max(2, Math.min(4, (String(+value.toFixed(4)).split('.')[1] ?? '').length)) // exact-ok: a word for reading; the event says every digit
  return `${symbol}${value.toFixed(places)}`
}

/** What was paid, as short as it fits beside a mark: "¥28", "10送8", "1拆10", "10并1". */
export function eventShort(event: Pick<DataEvent, 'kind' | 'cash_per_share' | 'share_ratio'>, symbol: string): string {
  const { kind, cash_per_share: cash, share_ratio: ratio } = event
  // New shares that were paid for are no gift, whatever ratio they came in.
  if (kind === 'rights') return t('配股')
  if (ratio < 0) return t('{old}并1', { old: trim(1 / (1 + ratio), 2) })
  if (ratio > 0) return kind === 'split' ? t('1拆{new}', { new: trim(1 + ratio, 3) }) : t('10送{new}', { new: trim(ratio * 10, 2) })
  return cash > 0 ? `${symbol}${trim(cash, cash >= 1 ? 2 : 4)}` : t('除权')
}

/** Paid in shares or goods, not in money: counted at their value by a run, but no dividend. */
export const inKind = ({ kind }: { kind: string }): boolean => kind === 'spin_off' || kind === 'in_kind'

/** What an ex-day took off the price. A company that was handed out counts with its part of both together, at prices of one moment: the figure the
 *  returns and the check are made with. The close before is of another moment, on which the whole may have been worth more or less. */
export function partOfPrice(event: Pick<DataEvent, 'kind' | 'cash_per_share' | 'price_factor'>, before: number | null): number | null {
  if (event.kind === 'spin_off') return 1 - event.price_factor
  return event.cash_per_share > 0 && before ? event.cash_per_share / before : null
}

/** Cash paid per share in each year, newest first, in the shares of today: a split does not look like a cut. What was handed out in shares
 *  (a spin-off worth a fifth of the price) would hide every dividend beside it and is left out. */
export function cashByYear(events: DataEvent[]): { year: string; cash: number; times: number }[] {
  const years = new Map<string, { cash: number; times: number }>()
  // Every later split makes one old share more than one share of today.
  let grown = 1
  for (const event of [...events].sort((a, b) => b.date.localeCompare(a.date))) {
    if (event.cash_per_share > 0 && !inKind(event)) {
      const year = event.date.slice(0, 4)
      const before = years.get(year) ?? { cash: 0, times: 0 }
      // Cash and new shares of one day are both per old share.
      years.set(year, { cash: before.cash + event.cash_per_share / (grown * (event.kind === 'rights' ? 1 : 1 + event.share_ratio)), times: before.times + 1 })
    }
    if (event.kind !== 'rights') grown *= 1 + event.share_ratio
  }
  return [...years].map(([year, value]) => ({ year, ...value })).sort((a, b) => b.year.localeCompare(a.year))
}

/** The days the checks have doubts about, each with the names of those checks, and the days on which the second source says otherwise. */
export function doubtDays(quality: Pick<DataQuality, 'checks'> | null | undefined): Map<string, string[]> {
  const out = new Map<string, string[]>()
  for (const { status, title, dates } of quality?.checks ?? []) {
    if (status !== 'warn' && status !== 'bad') continue
    for (const day of dates) out.set(day, [...out.get(day) ?? [], title])
  }
  return out
}

/** The sentence every US stock without a doubt gets about the table of spin-offs, however many there are: it is no finding of this stock. */
const TABLE_NOTE = /\s(公司分拆按公司公告整理的表.*|Spin-offs come from a table .*)$/ // zh-ok: read, never shown

/** What the check of the events found, and apart from it the general sentence about the table of spin-offs ('' without one). */
export function withoutTableNote(text: string): { found: string; general: string } {
  const note = TABLE_NOTE.exec(text)
  return note ? { found: text.slice(0, note.index), general: note[1] } : { found: text, general: '' }
}

/**
 * A sentence of the service that sends the reader to 看数据, for that page itself. `stock`: the page of the one stock it speaks of, where there is
 * nothing to open either.
 */
export function heardHere(text: string, stock = false): string {
  const said = text
    .replace(/在“看数据”里(这只股票下面)?/g, (_all, below?: string) => (below ? '在下面' : '')) // zh-ok: the service's sentence
    .replace(/ under this stock on the data page/g, ' below').replace(/ under Data\b/g, '')
  if (!stock) return said
  return said.replace(/打开这只股票，/g, '') // zh-ok: as above
    .replace(/(^|[.,:] )(open the stock and )(\w)/gi, (_all, before: string, _open: string, first: string) => before + (before.startsWith(',') ? first : first.toUpperCase()))
}
/** Every sentence of an answer. */
export const allHeardHere = <T>(answer: T, stock = false): T =>
  JSON.parse(JSON.stringify(answer), (_key, value: unknown) => (typeof value === 'string' ? heardHere(value, stock) : value)) as T

export interface DatedNotes { lead: string; notes: { day: string; text: string }[]; tail: string }
/**
 * A text of the service that goes through several days ("3 处要留意。2019-02-26：… 2023-01-04：…") as a sentence and a list. A last sentence that
 * every day repeats is said once, after the list. Null for a text without two of them.
 */
export function datedNotes(text: string): DatedNotes | null {
  const [lead, ...rest] = text.split(/\s*(?=\d{4}-\d{2}-\d{2}(?:：|: ))/)
  if (rest.length < 2) return null
  const notes = rest.map((part) => ({ day: part.slice(0, 10), text: part.slice(10).replace(/^[：:]\s*/, '').trim() }))
  const sentences = notes.map((note) => note.text.split(/(?<=。)|(?<=\.)\s+(?=[A-Z])/))
  const last = sentences[0][sentences[0].length - 1]
  if (!sentences.every((parts) => parts.length > 1 && parts[parts.length - 1] === last)) return { lead, notes, tail: '' }
  return { lead, notes: notes.map((note, at) => ({ day: note.day, text: sentences[at].slice(0, -1).join(' ').trim() })), tail: last }
}

/** Days in question one after another are one stretch: from 07-01 to 07-18, not fourteen days. A weekend or a week of holidays does not end it. */
export function dayRuns(days: string[]): { from: string; to: string; count: number }[] {
  const out: { from: string; to: string; count: number }[] = []
  for (const day of [...days].sort()) {
    const run = out[out.length - 1]
    if (run && Date.parse(day) - Date.parse(run.to) <= 4 * DAY) Object.assign(run, { to: day, count: run.count + 1 })
    else out.push({ from: day, to: day, count: 1 })
  }
  return out.flatMap((run) => (run.count > 2 ? [run] : days.filter((day) => day >= run.from && day <= run.to).map((day) => ({ from: day, to: day, count: 1 }))))
}

const GRAVE: Record<string, number> = { bad: 0, warn: 1, running: 2, unknown: 3, skipped: 4, ok: 5 }
/** The checks that found something first. */
export const byGravity = <T extends { status: string }>(items: T[]): T[] => [...items].sort((a, b) => GRAVE[a.status] - GRAVE[b.status])

// -------------------------------------------------------------------------------------------------
// The list of stocks

/** The word beside a neutral mark when the list has none: nothing was checked at all, the other source has too few of the days, or there is no other. */
export function neutralWord(quality: Pick<DataQuality, 'checks' | 'second_source'>): string {
  if (!quality.checks.length) return t('没有核对过')
  return quality.second_source ? t('只核对了一部分') : t('价格只有一处来源')
}

export const codeOf = (ticker: string): string => ticker.split(':')[1] ?? ticker
export const nameOf = (item: { ticker: string; name: string | null }): string => item.name ?? codeOf(item.ticker)
/** One stock under any of its codes: the service keeps American ones as US:AAPL, a holding says NASDAQ:AAPL. */
export const stockKey = (ticker: string): string => ticker.toUpperCase().replace(/^(NASDAQ|NYSE|AMEX):/, 'US:')
/** Whether two codes mean one stock; a code typed without its market is the one with it. */
export const sameStock = (a: string, b: string): boolean => stockKey(a) === stockKey(b) || ((!a.includes(':') || !b.includes(':')) && codeOf(a).toUpperCase() === codeOf(b).toUpperCase())
export const isIndex = (item: Pick<StockItem, 'kind'>): boolean => item.kind === 'index'
/** A code in the middle of a Chinese sentence stands apart from it; a Chinese name does not. */
export const spaced = (name: string): string => `${/^[\w.]/.test(name) ? ' ' : ''}${name}${/[\w.]$/.test(name) ? ' ' : ''}`

/** What needs a look comes first, an index last: the service keeps those only to compare with. */
export const listOrder = (items: StockItem[]): StockItem[] => {
  const doubtful = ({ status }: StockItem) => status === 'warn' || status === 'bad'
  const stocks = items.filter((item) => !isIndex(item))
  return [...byGravity(stocks.filter(doubtful)), ...stocks.filter((item) => !doubtful(item)), ...items.filter(isIndex)]
}

export type StockFilter = 'all' | 'doubt' | 'old'
export const FILTERS: Record<StockFilter, (item: StockItem) => boolean> = {
  all: () => true, doubt: ({ status }) => status === 'warn' || status === 'bad', old: (item) => item.up_to_date === false && !isIndex(item),
}

const time = (day: string): number => Date.parse(`${day}T00:00:00Z`)

/** One scale for every coverage bar of the list: from the first of January of the earliest year to the last day there is. */
export function coverageScale(items: Pick<StockItem, 'first' | 'last'>[]): { place: (day: string) => number; years: string[] } | null {
  if (!items.length) return null
  const [first, last] = [items.map((item) => item.first).sort()[0], items.map((item) => item.last).sort().reverse()[0]]
  const begin = parseInt(first.slice(0, 4), 10)
  const [start, end] = [time(`${begin}-01-01`), Math.max(time(last), time(`${begin}-12-31`))]
  const place = (day: string) => Math.max(0, Math.min(1, (time(day) - start) / (end - start)))
  const count = parseInt(last.slice(0, 4), 10) - begin + 1
  return { place, years: Array.from({ length: count }, (_, at) => String(begin + at)) }
}

/** The years to write under the scale, so many that they do not touch: every one, every second, every fifth … */
export function yearMarks(years: string[], room: number): string[] {
  const step = [1, 2, 5, 10, 20].find((size) => years.length / size <= room) ?? 20
  return years.filter((year) => parseInt(year, 10) % step === 0)
}

// -------------------------------------------------------------------------------------------------
// A CSV file, before it is stored

/** What was read in the file, by its own names for the columns, a sentence each: which were known, lots made into shares, what was left out. */
export function columnsRead(look: CsvLook): string[] {
  const order = ['date', 'open', 'high', 'low', 'close', 'volume', 'amount', 'turnover']
  const names = order.map((name) => look.columns[name]).filter(Boolean)
  const said = [t('认出的列：{names}。', { names: names.join(t('、')) })]
  if (look.lots) said.push(t('“{name}”是按手写的，已经换成股。', { name: look.columns.volume }))
  if (look.sorted) said.push(t('日期不是从早到晚，会先排好。'))
  if (look.ignored.length) said.push(t('没有用到的列：{names}。', { names: look.ignored.join(t('、')) }))
  return said
}

/** The rows of the preview with the volume in shares: a file in lots that does not say so is told by the person. */
export const inShares = (sample: CsvLook['sample'], lots: boolean): CsvLook['sample'] => (lots ? sample.map((row) => [...row.slice(0, 5), +row[5] * 100]) : sample)

/** A code in the name of a file: "SHA_600519.csv", "600519-2016.csv" → "SHA:600519", "600519"; '' when there is none. */
export function codeInName(name: string): string {
  const market = /(SHA|SHE|HKG|NASDAQ|NYSE)[_:.\- ]([A-Z0-9.]+?)(?=[_\- ]|\.csv$|$)/i.exec(name)
  if (market) return `${market[1]}:${market[2]}`.toUpperCase()
  return /(?<!\d)(\d{6}|\d{5})(?!\d)/.exec(name)?.[1] ?? ''
}
