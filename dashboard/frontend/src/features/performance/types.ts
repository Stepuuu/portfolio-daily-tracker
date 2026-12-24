// The performance contract: `GET /api/tracker/performance`, `/api/tracker/benchmark` and
// `/api/tracker/contribution` (backend/api/performance.py). One fictional answer of each is in
// tests/fixtures/performance.json; the backend's tests compare their keys with it.
//
// Every figure is a decimal string: money in CNY, ratios not percent ("0.1142" is 11.42%). null means the
// figure could not be worked out, never zero. The page formats them (lib/format.ts `fmtAmount`, `fmtRatio`)
// and turns them into numbers only to place marks on a chart.
import type { Market } from '@/features/today/types'

export type { Market }

/** The ranges the server knows; `from` / `to` give any other one. */
export type RangeKey = '1m' | '3m' | '6m' | 'ytd' | '1y' | 'all'

/** What the three routes accept. `from` and `to` are inclusive days and win over `range`. */
export interface PerformanceQuery {
  range?: RangeKey
  from?: string
  to?: string
  /** One account; all accounts together when left out. */
  account?: string
}

/** A figure that may be unavailable: `reason` says why whenever `value` is null. */
export interface Metric {
  value: string | null
  reason: string | null
}

export interface PerformancePoint {
  /** The day on the axis and in the month groups only: a weekend row counts as that week's Friday. */
  date: string
  /** The real day of the row: the key for snapshots, the benchmark and `?date=`. */
  source_date: string
  /** Net assets; borrowed cash counts as negative. */
  value: string
  /** Money put in minus money taken out, up to this day. */
  contributed: string
  /** The change of `contributed` since the row before; null on the base row. */
  flow: string | null
  pnl: string | null
  return: string | null
  /** 1 on the base row, then linked day by day; null after a day whose return is unknown. */
  index: string | null
  /** At or below 0, against the highest index so far in the range. */
  drawdown: string | null
  /** Whether the day's snapshot rests on an estimate; null when there is no snapshot (not known). */
  estimated: boolean | null
  /** Trading sessions this row covers; more than 1 after a missing day. */
  sessions: number
}

export interface PeriodResult {
  pnl: string | null
  return: string | null
  /** Holds the first row, or is the month or year still running. */
  partial: boolean
}

export interface MonthResult extends PeriodResult {
  year: number
  /** 1 to 12. */
  month: number
}

export interface YearResult extends PeriodResult {
  year: number
}

export interface PerformanceSummary {
  pnl: Metric
  /** Time-weighted: money moving in and out does not change it. */
  twr: Metric
  annualized: Metric
  /** (net assets - contributed) / contributed: the 总盈亏% that 今日 shows. */
  simple_return: Metric
  money_weighted: Metric
  max_drawdown: Metric
  volatility: Metric
  sharpe: Metric
  win_rate: Metric
  avg_gain: Metric
  avg_loss: Metric
  payoff: Metric
}

export interface DayResult {
  date: string
  source_date: string
  return: string
  pnl: string
}

/** What is invested and borrowed; weights are shares of `gross`. */
export interface Exposure {
  /** null for all accounts together. */
  account: string | null
  net: string | null
  contributed: string | null
  pnl: string | null
  return: string | null
  /** Positions plus fund. */
  gross: string | null
  cash: string | null
  /** Positive, or "0" without a loan. */
  margin_debt: string | null
  /** gross / net; null when net assets are zero or below. */
  leverage: string | null
  largest: { ticker: string; name: string; weight: string } | null
  top3_weight: string | null
  /** Why a figure of this row is null. */
  reason: string | null
}

export interface PerformanceQuality {
  /** snapshots: one account's rows, or a history without a usable history.csv, which then starts later. */
  source: 'history.csv' | 'snapshots'
  /** Mainland trading days without a row. */
  missing_sessions: string[]
  /** Days whose stored flow was wrong and is recomputed here. */
  recomputed_flow_days: string[]
  estimated_days: string[]
  /** Weekend rows shown on that week's Friday. */
  moved_rows: { from: string; to: string }[]
  /** Ready sentences about single days: accounts that joined or left, returns on next to nothing. */
  notes?: string[]
}

export interface PerformancePayload {
  /** The last row's day in the range. */
  as_of: string | null
  generated_at: string | null
  /** The first row of the whole history. */
  first_date: string | null
  /** Rows in the range, the base row included. */
  observations: number
  account: string | null
  accounts: string[]
  /** The first day with figures per account; null for all accounts together. */
  account_history_from: string | null
  range: { key: RangeKey | 'custom'; from: string | null; to: string | null; base_date: string | null }
  quality: PerformanceQuality
  /** Oldest first; the first one is the base row. */
  points: PerformancePoint[]
  /** The whole history, whatever the range. */
  months: MonthResult[]
  /** The whole history, whatever the range. */
  years: YearResult[]
  /** The range. */
  summary: PerformanceSummary
  /** Where the range's largest drawdown began, ended and was made up (null: not yet). */
  drawdown: { peak_date: string | null; trough_date: string | null; recovered_date: string | null }
  /** Against the highest point of the whole history: the same for every range. */
  current_drawdown: Metric & { peak_date: string | null; days_since_peak: number | null }
  /** Days with a gain, of `return_days` days with a known return. */
  win_days: number
  return_days: number
  best_days: DayResult[]
  worst_days: DayResult[]
  /** From the last snapshot in the range; `as_of` is null without one. */
  exposure: { as_of: string | null; total: Exposure; accounts: Exposure[] }
}

export type BenchmarkTicker = 'IDX:000300' | 'IDX:HSI' | 'IDX:SPX'

export interface BenchmarkPoint {
  date: string
  source_date: string
  /** The session whose close is used. */
  session: string
  /** 1 on the range's base row. */
  index: string
}

/** A provider that does not answer is not an HTTP error: `points` is empty and `reason` says why. */
export interface BenchmarkPayload {
  ticker: string
  name: string
  currency: string
  source: string | null
  /** An invented series (demo mode). */
  demo: boolean
  fetched_at: string | null
  /** False when the index ends before the range does. */
  complete: boolean
  points: BenchmarkPoint[]
  return: string | null
  /** The portfolio over the same days. */
  portfolio_return: string | null
  /** portfolio_return - return. */
  excess: string | null
  reason: string | null
}

export interface ContributionRow {
  /** Unique per account and instrument. */
  key: string
  ticker: string
  name: string
  account: string
  market: Market
  currency: string
  /** CNY, with `dividend` and currency moves in it. */
  pnl: string
  dividend: string
  still_held: boolean
  estimated: boolean
  /** A fixed text for each cause, joined by "；", without times. */
  estimated_reason: string | null
  /** The Chinese text, in an answer in English. */
  estimated_reason_original?: string
  /** The same with the days, the times of the quotes and the quantities. Optional: an older server leaves it out. */
  estimated_detail?: string | null
  estimated_detail_original?: string
}

/**
 * Where the range's result came from. To the cent:
 * sum(rows.pnl) + fund.pnl + other.total + uncovered.amount = total.
 */
export interface ContributionPayload {
  from: string | null
  to: string | null
  total: string | null
  /** The first day with a holdings snapshot in the range. */
  covered_from: string | null
  /** The part of the result before that day; null when snapshots cover the whole range. */
  uncovered: { amount: string; until: string; reason: string; reason_original?: string } | null
  rows: ContributionRow[]
  fund: { pnl: string; estimated: boolean }
  /** total = cash_fx + dividends_fees + unexplained. */
  other: { total: string; cash_fx: string; dividends_fees: string; unexplained: string }
  /** `rows` added up per account and per market (without fund and other). */
  by_account: { account: string; pnl: string }[]
  by_market: { market: Market; pnl: string }[]
  /** The figures include exchange-rate moves; 今日盈亏 on 今日 does not. */
  includes_fx: true
  /** Why there is nothing to show; null otherwise. */
  reason: string | null
}
