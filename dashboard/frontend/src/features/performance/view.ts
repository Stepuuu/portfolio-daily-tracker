// What 收益与回撤 shows, as it stands in the address: the period, the account, the index and the day. A reload, a
// bookmark and the back button bring back the same page. What is not in the address has its default value, and a
// value that means nothing is read as the default. Pure TypeScript, so node tests can load it.
import type { BenchmarkTicker, PerformancePayload, PerformanceQuery, RangeKey } from './types.ts'

export const RANGES: { value: RangeKey; label: string }[] = [
  { value: '1m', label: '1月' },
  { value: '3m', label: '3月' },
  { value: '6m', label: '6月' },
  { value: 'ytd', label: '今年' },
  { value: '1y', label: '1年' },
  { value: 'all', label: '全部' },
]

export type Bench = BenchmarkTicker | 'none'

export const BENCHES: { value: Bench; label: string }[] = [
  { value: 'IDX:000300', label: '沪深300' },
  { value: 'IDX:HSI', label: '恒生指数' },
  { value: 'IDX:SPX', label: '标普500' },
  { value: 'none', label: '不比较' },
]

export type ChartView = 'return' | 'assets'

export interface View {
  /** One of the server's ranges, or a calendar month ("2026-11"). */
  range: string
  /** null: all accounts together. */
  account: string | null
  bench: Bench
  /** A `source_date`; null: the last day. */
  date: string | null
  chart: ChartView
}

export const DEFAULT_VIEW: View = { range: 'ytd', account: null, bench: 'IDX:000300', date: null, chart: 'return' }

const MONTH = /^\d{4}-(?:0[1-9]|1[0-2])$/
const DAY = /^\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])$/

export const isMonth = (range: string): boolean => MONTH.test(range)

const isRange = (value: string): boolean => isMonth(value) || RANGES.some((range) => range.value === value)
/** In the address without "IDX:": `bench=HSI`. */
const benchParam = (bench: Bench) => bench.replace('IDX:', '')

export function readView(params: URLSearchParams): View {
  const range = params.get('range')
  const bench = params.get('bench')
  const date = params.get('date')
  return {
    range: range && isRange(range) ? range : DEFAULT_VIEW.range,
    account: params.get('account') || null,
    bench: BENCHES.find((item) => benchParam(item.value) === bench)?.value ?? DEFAULT_VIEW.bench,
    date: date && DAY.test(date) ? date : null,
    chart: params.get('chart') === 'assets' ? 'assets' : 'return',
  }
}

/** The address with these changes: default values are left out, other parameters stay. */
export function writeView(params: URLSearchParams, change: Partial<View>): URLSearchParams {
  const view = { ...readView(params), ...change }
  const next = new URLSearchParams(params)
  const entries: [string, string | null][] = [
    ['range', view.range === DEFAULT_VIEW.range ? null : view.range],
    ['account', view.account],
    ['bench', view.bench === DEFAULT_VIEW.bench ? null : benchParam(view.bench)],
    ['date', view.date],
    ['chart', view.chart === DEFAULT_VIEW.chart ? null : view.chart],
  ]
  for (const [key, value] of entries) {
    if (value === null) next.delete(key)
    else next.set(key, value)
  }
  return next
}

/** The last day of a month ("2026-11" → "2026-11-30"). */
export function monthEnd(month: string): string {
  const [year, number] = month.split('-').map((part) => parseInt(part, 10))
  return `${month}-${new Date(Date.UTC(year, number, 0)).getUTCDate()}`
}

export const monthKey = (year: number, month: number): string => `${year}-${`${month}`.padStart(2, '0')}`

export const monthText = (month: string): string => `${month.slice(0, 4)} 年 ${parseInt(month.slice(5), 10)} 月`

/** The period and the account as the three routes take them. */
export function queryOf({ range, account }: Pick<View, 'range' | 'account'>): PerformanceQuery {
  const who = account ? { account } : {}
  return isMonth(range) ? { from: `${range}-01`, to: monthEnd(range), ...who } : { range: range as RangeKey, ...who }
}

const WORDS: Record<RangeKey, string> = {
  '1m': '近 1 个月', '3m': '近 3 个月', '6m': '近 6 个月', ytd: '今年', '1y': '近 1 年', all: '有记录以来',
}

/** The period at the start of a sentence: "今年", "近 3 个月", "2026 年 11 月". */
export const rangeWords = (range: string): string => (isMonth(range) ? monthText(range) : WORDS[range as RangeKey])

/**
 * The first record, when it lies inside the period that was asked for: there is nothing before it, so the figures are
 * about less than the period's name says. Null when the records cover the period.
 */
export function startsLate(range: PerformancePayload['range'] | undefined): string | null {
  // The base is the last record before the period, or else the very first one, inside the period.
  return range?.base_date && range.from && range.base_date >= range.from ? range.base_date : null
}

/** `rangeWords`, naming the first record instead when the records begin inside the period. */
export function periodWords(asked: string, range: PerformancePayload['range'] | undefined): string {
  const first = asked === 'all' ? null : startsLate(range)
  if (first === null) return rangeWords(asked)
  return isMonth(asked) ? `${rangeWords(asked)}（${first} 起才有记录）` : `从 ${first} 有记录以来`
}
