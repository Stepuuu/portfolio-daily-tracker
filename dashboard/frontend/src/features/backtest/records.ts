// 记录 and 对比, worked out in the page: which records are asked for (the filter is the address, so Back and a reload find the same list),
// which rows are drawn of a list of thousands, how several runs are put on one scale, what may be compared at all, and two texts
// line by line. Every figure shown is the service's. Pure TypeScript (no `@/` imports, no JSX) so node tests can load it.
import type { CoreRow, HistoryRow3, Overlay, SourceBody } from './contract.ts'
import type { HistoryQuery, HistorySort } from '../../services/backtest.ts'
import { PRICE_WORDS, withNumber } from './form3.ts'
import { t, tc } from '../../lib/i18n.ts'

// -------------------------------------------------------------------------------------------------
// The filter

export interface RecordFilter {
  q: string
  ticker: string
  strategy: string
  starred: boolean
  /** Only records of the old method. */
  legacy: boolean
  sort: HistorySort
}

export const NO_FILTER: RecordFilter = { q: '', ticker: '', strategy: '', starred: false, legacy: false, sort: '-created' }

/** Each column in the one order that is of use: the newest, the best, the shallowest fall first. */
export const SORTS: { id: HistorySort; label: string }[] = [
  { id: '-created', label: t('最近的在前') }, { id: '-return', label: t('收益高的在前') }, { id: '-excess', label: t('比持有多的在前') },
  { id: 'drawdown', label: t('回撤浅的在前') }, { id: '-sharpe', label: t('夏普高的在前') },
]

export function filterOf(params: URLSearchParams): RecordFilter {
  const text = (key: string) => (params.get(key) ?? '').trim()
  return {
    q: text('q'), ticker: text('ticker'), strategy: text('strategy'), starred: params.get('starred') === '1', legacy: params.get('era') === 'legacy',
    sort: SORTS.find(({ id }) => id === params.get('sort'))?.id ?? NO_FILTER.sort,
  }
}

/** The address of a filter; what is not chosen is left out of it. */
export function filterParams({ q, ticker, strategy, starred, legacy, sort }: RecordFilter): URLSearchParams {
  const params = new URLSearchParams()
  if (q) params.set('q', q)
  if (ticker) params.set('ticker', ticker)
  if (strategy) params.set('strategy', strategy)
  if (starred) params.set('starred', '1')
  if (legacy) params.set('era', 'legacy')
  if (sort !== NO_FILTER.sort) params.set('sort', sort)
  return params
}

/** Something is left out of the list. The order leaves nothing out. */
export const isFiltered = ({ q, ticker, strategy, starred, legacy }: RecordFilter): boolean => Boolean(q || ticker || strategy || starred || legacy)

/** Records asked for at a time. */
export const PAGE = 100

export function queryOf({ q, ticker, strategy, starred, legacy, sort }: RecordFilter, page: number): HistoryQuery {
  return {
    ...(q && { q }), ...(ticker && { ticker }), ...(strategy && { strategy }), ...(starred && { starred: 1 as const }), ...(legacy && { era: 'legacy' as const }),
    sort, limit: PAGE, offset: page * PAGE,
  }
}

// -------------------------------------------------------------------------------------------------
// The rows in view

/** A row that is not one line high: more pixels for the figures of a re-run under it, fewer (its own height) for a deleted one. */
export interface Extra { index: number; more: number }
export interface RowWindow {
  /** The rows to draw, `last` not among them. */
  first: number
  last: number
  /** Pixels of the rows before and after them. */
  before: number
  after: number
}

/** Pixels above a row. `extras` rise by index. */
export const topOf = (index: number, height: number, extras: Extra[]): number =>
  index * height + extras.reduce((sum, extra) => (extra.index < index ? sum + extra.more : sum), 0)

/** The first row that ends below `top` pixels. */
function rowAt(top: number, count: number, height: number, extras: Extra[]): number {
  let low = 0
  let high = count
  while (low < high) {
    const middle = (low + high) >> 1
    if (topOf(middle + 1, height, extras) <= top) low = middle + 1
    else high = middle
  }
  return low
}

/** Rows drawn beyond the edges, so that a quick turn of the wheel shows no gap. */
const SPARE = 12

/** The rows between `top` and `top + room` pixels of the list, with some to spare. */
export function windowOf(top: number, room: number, count: number, height: number, extras: Extra[] = []): RowWindow {
  const first = Math.max(0, rowAt(Math.max(0, top), count, height, extras) - SPARE)
  const last = Math.min(count, rowAt(Math.max(0, top + room), count, height, extras) + 1 + SPARE)
  const whole = topOf(count, height, extras)
  return { first, last, before: topOf(first, height, extras), after: Math.max(0, whole - topOf(last, height, extras)) }
}

/** The pages those rows stand on. */
export function pagesOf({ first, last }: Pick<RowWindow, 'first' | 'last'>): number[] {
  if (last <= first) return []
  const from = (first - (first % PAGE)) / PAGE
  const to = (last - 1 - ((last - 1) % PAGE)) / PAGE
  return Array.from({ length: to - from + 1 }, (_, index) => from + index)
}

// -------------------------------------------------------------------------------------------------
// The words of a row

/**
 * The stock and the method of a record: the service's own fields, else the two halves of its title ("贵州茅台 · 双均线 10/30"). The numbers
 * stand beside the method in words, so the short form of them in a title is left out.
 */
export function namesOf(row: HistoryRow3): { stock: string; code: string; method: string } {
  const ticker = row.ticker ?? row.symbol ?? ''
  const code = ticker.split(':')[1] ?? ticker
  const cut = row.title.indexOf(' · ')
  const stock = row.name ?? (cut > 0 ? row.title.slice(0, cut) : '')
  const half = cut > 0 ? row.title.slice(cut + 3) : row.title
  const method = row.method ?? (row.strategy_name && (cut < 0 || half.startsWith(row.strategy_name)) ? row.strategy_name : half)
  return { stock: stock && stock !== ticker ? stock : code, code: stock && stock !== ticker && stock !== code ? code : '', method }
}

/** The room a text takes, in Chinese characters. */
export const roomOf = (text: string): number => [...text].reduce((sum, sign) => sum + (sign.charCodeAt(0) > 0x2000 ? 1 : 0.55), 0)

/** What stands before a number of a rule: which of its conditions the number belongs to. */
const CONDITION = /^(买入|卖出|Buy|Sell)(?:条件| condition) \d+$/ // zh-ok: the service's own label

/** "买入条件 1 · 均线天数 15 日 · 买入条件 1 · 均线天数 60 日 · 止损 8%" as "买入 15/60 日 · 止损 8%": a rule names its condition before each number. */
function foldRule(text: string): string {
  const parts = text.split(' · ')
  const out: string[] = []
  const sides = new Map<string, { at: number; values: string[] }>()
  for (let at = 0; at < parts.length; at += 1) {
    const side = CONDITION.exec(parts[at])?.[1]
    const value = side && /[-\d.,]+(?: ?[^\s\d]+)?$/.exec(parts[at + 1] ?? '')?.[0]
    if (!side || !value) { if (!side) out.push(parts[at]); continue }
    at += 1
    const own = sides.get(side) ?? { at: out.push(side) - 1, values: [] }
    own.values.push(value)
    sides.set(side, own)
  }
  for (const [side, { at, values }] of sides) {
    const [number, unit] = [(value: string) => value.replace(/ ?[^\d.,-]+$/, ''), (value: string) => value.slice(value.replace(/ ?[^\d.,-]+$/, '').length)]
    const one = values.every((value) => unit(value) === unit(values[0]))
    out[at] = `${side} ${one ? values.map(number).join('/') + unit(values[0]) : values.join('/')}`
  }
  return out.join(' · ')
}

/** The numbers of a run in words, without the remarks in brackets ("亏损多少止损（0 表示不用） 8%"): the field of a number says those. */
export const numbersText = (row: Pick<HistoryRow3, 'params_text'>): string => foldRule((row.params_text ?? '').replace(/（[^）]*）| \([^)]*\)/g, ''))
  .split(' · ').map(inPlace).join(' · ')

/** "RSI 低于多少时买入 30 点" of the service is "RSI 低于 30 时买入" (withNumber). */
function inPlace(part: string): string {
  const [, label, text] = part.match(/^(.*?(?:多少|几日)\S*) (-?[\d.,]+\S*(?: \S+)?)$/) ?? [] // zh-ok: the service's words
  return label === undefined ? part : withNumber(label, text)
}

/** A title without a row of bare numbers at its end: "止损止盈 8/20/10" does not say what they are. One number, or a pair, stays (双均线 10/30). */
export const plainTitle = (title: string): string => title.replace(/ -?[\d.]+%?(?:\/-?[\d.]+%?){2,}$/, '')

/**
 * The numbers of a method: in words ("快线 10 日 · 慢线 30 日") where there is room for them, else the short form its title has
 * ("10/60"), because words cut off at the end hide just what tells two runs of one method apart.
 */
export function numbersOf(row: HistoryRow3, room: number): string {
  const words = numbersText(row)
  const { method } = namesOf(row)
  const at = row.title.lastIndexOf(`${method} `)
  const short = at < 0 ? '' : plainTitle(` ${row.title.slice(at + method.length + 1).trim()}`).trim()
  return roomOf(words) > room && /^\d/.test(short) ? short : words
}

/** Two short numbers, "10/120": they stay whole beside any name. */
const PAIR = 4

/** The numbers for a line that has `room` for them and the name of the method, and whether they stay whole: longer ones are cut, never the name.
 *  The service ends them with the prices of the run (前复权) when those are not the real ones: a mark beside them says that, once is enough. */
export function numbersBeside(row: HistoryRow3, room: number): { numbers: string; whole: boolean } {
  const left = room - roomOf(namesOf(row).method) - 0.6
  const marked = marksOf(row).map(({ text }) => text)
  const numbers = numbersOf({ ...row, params_text: (row.params_text ?? '').split(' · ').filter((part) => !marked.includes(part)).join(' · ') }, left)
  return { numbers, whole: roomOf(numbers) <= Math.max(left, PAIR) }
}

/** What one has to know before setting a record beside others: it was not made at the prices of the days, the stored days have changed since, or the
 *  method was tried so often that one good result may be chance. That is no doubt about the figures, and has no sign of one. */
export function marksOf({ era, adjust, data_changed, many_tries }: Pick<HistoryRow3, 'era' | 'adjust' | 'data_changed' | 'many_tries'>): { text: string; says: string; warn: boolean }[] {
  if (era === 'legacy') return []
  const mode = adjust === '' ? 'none' : adjust === 'qfq' || adjust === 'hfq' || adjust === 'none' ? adjust : null
  return [
    ...(mode ? [{ text: PRICE_WORDS[mode], says: t('这次不是按当时的真实价格成交的，和别的记录不能直接比。'), warn: false }] : []),
    ...(data_changed ? [{ text: t('行情变过'), says: t('存着的行情后来变过，再跑一次数字会不一样。'), warn: true }] : []),
    ...(many_tries ? [{ text: t('试过很多次'), says: t('试得多了，总会碰巧有一次好看。数字本身没有疑问。'), warn: false }] : []),
  ]
}

/** The runs that others can be set against: those of the same stock first, else in the order they came in. */
export function othersFor(rows: HistoryRow3[], ids: string[], stock?: string | null): HistoryRow3[] {
  const own = stock ?? rows.find(({ run_id }) => run_id === ids[0])?.ticker
  const rest = rows.filter(({ run_id }) => !ids.includes(run_id))
  return [...rest.filter(({ ticker }) => ticker === own), ...rest.filter(({ ticker }) => ticker !== own)]
}

/** "贵州茅台 · 双均线", for messages and for a screen reader. */
export function nameOf(row: HistoryRow3): string {
  const { stock, method } = namesOf(row)
  return [stock, method].filter(Boolean).join(' · ')
}

/** The days a run covered, by month for the list and in full for the pointer. */
export function spanOf(row: Pick<HistoryRow3, 'first_date' | 'last_date' | 'start_date' | 'end_date'>): { text: string; full: string } | null {
  const first = row.first_date ?? row.start_date
  const last = row.last_date ?? row.end_date
  if (!first || !last) return null
  return { text: t('{first} 至 {last}', { first: first.slice(0, 7), last: last.slice(0, 7) }), full: t('{first} 至 {last}', { first: first.slice(0, 10), last: last.slice(0, 10) }) }
}

/** The day before a day, "2026-12-25" for "2026-12-26". */
const dayBefore = (day: string): string => new Date(Date.parse(`${day}T00:00:00Z`) - 86_400_000).toISOString().slice(0, 10)

/** When a run was made, as short as it can be read: the time today, 昨天, the day this year, else the whole date. */
export function whenOf(moment: string | null | undefined, today: string): { text: string; full: string } | null {
  if (!moment) return null
  const day = moment.slice(0, 10)
  const time = moment.slice(11, 16)
  const full = [day, time].filter(Boolean).join(' ')
  if (day === today) return { text: time || day, full }
  if (day === dayBefore(today)) return { text: t('昨天 {time}', { time }), full }
  return { text: day.slice(0, 4) === today.slice(0, 4) ? day.slice(5) : day, full }
}

/** A record from before the run manifest: nothing says what it was made with. */
export const canRerun = (row: Pick<HistoryRow3, 'engine_version'>): boolean => row.engine_version !== null

/** At most `most` points of a line, its first and its last among them. */
export function thinned(values: (number | null)[], most = 40): number[] {
  const known = values.filter((value): value is number => value !== null)
  if (known.length <= most) return known
  return Array.from({ length: most }, (_, index) => known[Math.round((index * (known.length - 1)) / (most - 1))]) // exact-ok: which point, not its value
}

// -------------------------------------------------------------------------------------------------
// Several runs beside each other

/** Runs at once: more lines cannot be told apart. */
export const MOST = 5

type OverlayRun = Overlay['runs'][number]

export interface Lines {
  dates: string[]
  /** Per run and day: net value over what the line starts from, and how far it is under the highest of the days shown so far. */
  net: (number | null)[][]
  fall: (number | null)[][]
  /** The days all runs have; null when there are none. */
  common: { from: string; to: string } | null
}

/** The first and the last day that every run has. */
export function commonDays(runs: Pick<OverlayRun, 'dates'>[]): Lines['common'] {
  if (!runs.length || runs.some(({ dates }) => !dates.length)) return null
  const from = runs.map(({ dates }) => dates[0]).reduce((a, b) => (a > b ? a : b))
  const to = runs.map(({ dates }) => dates[dates.length - 1]).reduce((a, b) => (a < b ? a : b))
  return from < to ? { from, to } : null
}

/**
 * Every run on one row of days. `common`: only the days all of them have, each line and its falls starting there from the same height,
 * which is the only way two lines of different length say anything about each other. Otherwise each from the money it began with (`net` is
 * over that already). A day a run's exchange was closed keeps the value of the day before; before its first day and after its last there
 * is nothing.
 */
export function overlayLines(runs: Pick<OverlayRun, 'dates' | 'net'>[], common: boolean): Lines {
  const span = commonDays(runs)
  const cut = common ? span : null
  const days = [...new Set(runs.flatMap(({ dates }) => dates))].sort().filter((day) => !cut || (day >= cut.from && day <= cut.to))
  const net: Lines['net'] = []
  const fall: Lines['fall'] = []
  for (const run of runs) {
    let at = 0
    let value: number | null = null
    let peak = 0
    let start: number | null = cut ? null : 1
    const last = run.dates[run.dates.length - 1] ?? ''
    const line: (number | null)[] = []
    const down: (number | null)[] = []
    for (const day of days) {
      while (at < run.dates.length && run.dates[at] <= day) {
        value = run.net[at] ?? value
        if (value !== null && (!cut || run.dates[at] >= cut.from)) peak = Math.max(peak, value)
        at += 1
      }
      if (value === null || day > last) {
        line.push(null)
        down.push(null)
        continue
      }
      start ??= value
      peak = Math.max(peak, start)
      line.push(value / start)
      down.push(value / peak - 1)
    }
    net.push(line)
    fall.push(down)
  }
  return { dates: days, net, fall, common: span }
}

const DAY = 86_400_000
const apart = (a: string, b: string): number => Math.abs(Date.parse(a) - Date.parse(b)) / DAY
/** Days two runs of "the same" period may begin or end apart: a holiday of one exchange, a run made a week later. */
const NEAR = 10

/** They do not cover the same time, so their returns are not the return of the same thing. */
export function periodsDiffer(runs: Pick<OverlayRun, 'dates'>[]): boolean {
  const [first, ...rest] = runs.filter(({ dates }) => dates.length)
  if (!first) return false
  const ends = ({ dates }: Pick<OverlayRun, 'dates'>) => [dates[0], dates[dates.length - 1]] as const
  return rest.some((run) => ends(run).some((day, index) => apart(day, ends(first)[index]) > NEAR))
}

/**
 * Why these runs may not simply be put side by side: what the service says, else what the page sees itself. Empty: they may. Whether two
 * runs of one stock read the same prices only the service can say: `data_sha256` covers the days read before the start too, so it is
 * another one for every method.
 */
export function doubts({ runs, warnings }: Pick<Overlay, 'runs' | 'warnings'>): string[] {
  if (warnings.length) return warnings
  const said: string[] = []
  if (runs.some(({ era }) => era === 'legacy')) said.push(t('其中有旧算法的记录，收益不可靠。'))
  if (periodsDiffer(runs)) said.push(t('它们的区间不同，收益不能直接比。'))
  if (new Set(runs.map(({ currency }) => currency)).size > 1) said.push(t('它们的货币不同，这里没有算汇率涨跌。'))
  return said
}

/** What decides when two runs are held against each other. Others (trades, exposure, fees) are neither good nor bad by themselves. */
export type Judged = 'total_return' | 'excess' | 'annualized_return' | 'max_drawdown' | 'volatility' | 'sharpe'
const HIGH: Partial<Record<Judged, true>> = { total_return: true, excess: true, annualized_return: true, max_drawdown: true, sharpe: true }

/** The value of a figure as it is judged and shown: in hundredths of a percent, so that two equal texts are not called different. */
const judgedValue = (run: OverlayRun, key: Judged): number | null => (key === 'excess' ? run.excess ?? null : run.core[key])

/**
 * The run with the better value of a figure; null when nobody can say: a value is missing or two are the same, the runs may not be
 * compared (`doubts`), or, for the Sharpe ratio, the range of the best reaches down to another one's value.
 */
export function betterRun(runs: OverlayRun[], key: Judged): number | null {
  const values = runs.map((run) => judgedValue(run, key))
  if (values.length < 2 || values.some((value) => value === null)) return null
  const sign = HIGH[key] ? 1 : -1
  const order = values.map((value, index) => ({ index, value: sign * value! })).sort((a, b) => b.value - a.value)
  const [best, second] = order
  // Two places are shown.
  if (best.value - second.value < (key === 'sharpe' ? 0.005 : 0.00005)) return null
  if (runs[best.index].trust === 'bad') return null
  if (key === 'sharpe') {
    const low = runs[best.index].core.sharpe_low
    if (low === null || order.slice(1).some(({ value }) => value >= low)) return null
  }
  return best.index
}

/** The word beside the better value: it says in what it is better, not that the run is. */
export function betterWord(key: Judged, count: number): string {
  const two = count === 2
  if (key === 'max_drawdown') return two ? t('更浅') : t('最浅')
  if (key === 'volatility') return two ? t('更小') : t('最小')
  return two ? t('更高') : tc('records', '最高')
}

/**
 * A short name for each run that tells them apart: what differs of stock, method with its numbers, and period. The same in all of
 * them says nothing and is left out.
 */
export function shortNames(runs: Pick<OverlayRun, 'title' | 'ticker' | 'name' | 'dates' | 'era'>[]): string[] {
  const parts: ((run: (typeof runs)[number]) => string)[] = [
    ({ ticker, name }) => name ?? ticker.split(':')[1] ?? ticker,
    ({ title }) => title,
    ({ era }) => (era === 'legacy' ? t('旧算法') : ''),
    ({ dates }) => (dates.length ? t('{first} 至 {last}', { first: dates[0].slice(0, 7), last: dates[dates.length - 1].slice(0, 7) }) : ''),
  ]
  let names = runs.map(() => '')
  for (const part of parts) {
    if (new Set(names).size === runs.length && names[0]) break
    const words = runs.map(part)
    if (new Set(words).size > 1) names = names.map((name, index) => [name, words[index]].filter(Boolean).join(' '))
  }
  return names.map((name, index) => (name && names.indexOf(name) === names.lastIndexOf(name) ? name : [name || runs[index].title, t('（第 {no} 个）', { no: index + 1 })].join('')))
}


type Difference = Overlay['differences'][number]
/**
 * What differs because somebody chose it, and what only follows from the stock or the method: its value is the usual one in every run that
 * has it (the lot of an exchange, the days read before the start). A number of the strategy that two runs have and that is not the same was
 * chosen in any case: the numbers of a rule are the usual ones of that rule, and still what the comparison is about. The mark of a strategy's text says nothing to a person: the two texts
 * themselves stand below, line by line.
 */
export function splitDifferences({ runs, differences }: { runs: Pick<OverlayRun, 'settings'>[]; differences: Difference[] }): { chosen: Difference[]; follows: Difference[] } {
  const told = differences.filter(({ key }) => key !== 'source')
  const follows = told.filter(({ key }) => {
    const found = runs.flatMap(({ settings }) => settings.filter((setting) => setting.key === key))
    const varied = found.some(({ group, text }) => group === 'strategy' && text !== found[0].text)
    return found.length > 0 && !varied && found.every((setting) => setting.default)
  })
  return { chosen: told.filter((difference) => !follows.includes(difference)), follows }
}

/** Runs whose net value is the same on every day: their lines lie on each other, and a person would look for the missing one. */
export function alikeLines(net: (number | null)[][]): number[][] {
  const groups = new Map<string, number[]>()
  net.forEach((line, index) => {
    const key = line.join()
    groups.set(key, [...(groups.get(key) ?? []), index])
  })
  return [...groups.values()].filter((group) => group.length > 1)
}

/** The settings that are the same in all runs, for the line under what differs. */
export function sharedSettings(runs: Pick<OverlayRun, 'settings'>[]): { key: string; label: string; text: string }[] {
  const [first, ...rest] = runs
  if (!first) return []
  return first.settings.filter(({ key, text }) => rest.every(({ settings }) => settings.some((other) => other.key === key && other.text === text)))
    .map(({ key, label, text }) => ({ key, label, text }))
}

// -------------------------------------------------------------------------------------------------
// Two texts, line by line

export interface DiffLine {
  /** gone: only in the first text. new: only in the second. */
  kind: 'same' | 'gone' | 'new'
  /** Line numbers, from 1. */
  left: number | null
  right: number | null
  text: string
  /** The parts that changed, when the line is another form of one of the other text. */
  marks?: [number, number][]
}

/** Lines of a text; a last line break ends the last line and begins none. */
const linesOf = (text: string): string[] => {
  const lines = text.replace(/\r\n?/g, '\n').split('\n')
  if (lines.length > 1 && lines[lines.length - 1] === '') lines.pop()
  return lines
}

/** The longest common run of lines, as pairs of indexes; both texts are strategies of at most some thousand lines. */
function common(a: string[], b: string[]): [number, number][] {
  const width = b.length + 1
  const table = new Uint16Array((a.length + 1) * width)
  for (let i = a.length - 1; i >= 0; i -= 1) {
    for (let j = b.length - 1; j >= 0; j -= 1) {
      table[i * width + j] = a[i] === b[j] ? table[(i + 1) * width + j + 1] + 1 : Math.max(table[(i + 1) * width + j], table[i * width + j + 1])
    }
  }
  const pairs: [number, number][] = []
  let [i, j] = [0, 0]
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) pairs.push([i++, j++])
    else if (table[(i + 1) * width + j] >= table[i * width + j + 1]) i += 1
    else j += 1
  }
  return pairs
}

/** Words, numbers and single signs, with the spaces between them. */
const wordsOf = (line: string): string[] => line.match(/\s+|[\p{L}_][\p{L}\p{N}_]*|\p{N}+(?:\.\p{N}+)?|./gu) ?? []

/** Which words of a line are not in the other, as stretches of characters; `kept` are the indexes of those that are. */
function stretchesOf(words: string[], kept: Set<number>): [number, number][] {
  const out: [number, number][] = []
  let at = 0
  words.forEach((word, index) => {
    const last = out[out.length - 1]
    if (!kept.has(index)) {
      if (last && last[1] === at) last[1] = at + word.length
      else out.push([at, at + word.length])
    }
    at += word.length
  })
  return out
}

/** Where two forms of one line differ, word by word. Null when hardly anything is the same: then the whole line is another one. */
export function changedParts(a: string, b: string): { left: [number, number][]; right: [number, number][] } | null {
  const [left, right] = [wordsOf(a), wordsOf(b)]
  const pairs = common(left, right)
  const kept = pairs.reduce((sum, [index]) => sum + left[index].trim().length, 0)
  if (kept * 2 < Math.max(a.replace(/\s/g, '').length, b.replace(/\s/g, '').length)) return null
  return { left: stretchesOf(left, new Set(pairs.map(([index]) => index))), right: stretchesOf(right, new Set(pairs.map(([, index]) => index))) }
}

/** Both texts in one column: what is gone stands over what came in its place. */
export function diffLines(before: string, after: string): DiffLine[] {
  const [a, b] = [linesOf(before), linesOf(after)]
  // Most of a strategy stays: only the middle is compared.
  let head = 0
  while (head < a.length && head < b.length && a[head] === b[head]) head += 1
  let tail = 0
  while (tail < a.length - head && tail < b.length - head && a[a.length - 1 - tail] === b[b.length - 1 - tail]) tail += 1
  const pairs = common(a.slice(head, a.length - tail), b.slice(head, b.length - tail)).map(([i, j]) => [i + head, j + head] as const)
  const same = [...Array.from({ length: head }, (_, i) => [i, i] as const), ...pairs, ...Array.from({ length: tail }, (_, i) => [a.length - tail + i, b.length - tail + i] as const)]
  const out: DiffLine[] = []
  let [i, j] = [0, 0]
  const changed = (toLeft: number, toRight: number) => {
    const gone: DiffLine[] = a.slice(i, toLeft).map((text, at) => ({ kind: 'gone', left: i + at + 1, right: null, text }))
    const added: DiffLine[] = b.slice(j, toRight).map((text, at) => ({ kind: 'new', left: null, right: j + at + 1, text }))
    for (let at = 0; at < Math.min(gone.length, added.length); at += 1) {
      const part = changedParts(gone[at].text, added[at].text)
      if (!part) continue
      gone[at].marks = part.left
      added[at].marks = part.right
    }
    out.push(...gone, ...added)
  }
  for (const [left, right] of same) {
    changed(left, right)
    out.push({ kind: 'same', left: left + 1, right: right + 1, text: a[left] })
    i = left + 1
    j = right + 1
  }
  changed(a.length, b.length)
  return out
}

export type DiffPart = { lines: DiffLine[]; folded: boolean }

/** Long stretches that are the same are folded, but for a few lines around every change. */
export function foldedDiff(lines: DiffLine[], around = 3): DiffPart[] {
  const near = new Set<number>()
  lines.forEach(({ kind }, index) => {
    if (kind !== 'same') for (let at = index - around; at <= index + around; at += 1) near.add(at)
  })
  const parts: DiffPart[] = []
  lines.forEach((line, index) => {
    const folded = !near.has(index)
    const last = parts[parts.length - 1]
    if (last && last.folded === folded) last.lines.push(line)
    else parts.push({ lines: [line], folded })
  })
  // To fold a line or two saves nothing.
  return parts.reduce<DiffPart[]>((out, part) => {
    const next = part.folded && part.lines.length < 4 ? { ...part, folded: false } : part
    const last = out[out.length - 1]
    if (last && !last.folded && !next.folded) last.lines.push(...next.lines)
    else out.push({ ...next, lines: [...next.lines] })
    return out
  }, [])
}

/** The runs whose strategy can be read, one per text: two runs of the same text need no comparison. */
export function textsOf(runs: Pick<OverlayRun, 'source' | 'source_sha256'>[]): { index: number; source: SourceBody }[] {
  const seen = new Set<string>()
  return runs.flatMap(({ source, source_sha256 }, index) => {
    if (!source) return []
    const id = source_sha256 ?? JSON.stringify(source)
    if (seen.has(id)) return []
    seen.add(id)
    return [{ index, source }]
  })
}

/** The figures of a record as a CoreRow has them, for a re-run held against the record it came from. */
export type Compared = Pick<CoreRow, 'total_return' | 'max_drawdown' | 'sharpe' | 'closed_trades'> & { excess: number | null }
export const comparedOf = (run: OverlayRun): Compared => ({
  total_return: run.core.total_return, max_drawdown: run.core.max_drawdown, sharpe: run.core.sharpe, closed_trades: run.core.closed_trades, excess: run.excess ?? null,
})
