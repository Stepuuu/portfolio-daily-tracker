// The holdings of one day: the day's snapshot next to that day's result per holding (/contribution with from = to).
// A holding without a result of its own says so; it never shows its total profit instead. Pure TypeScript.
import { identityKey, stockName } from '../../lib/instrument.ts'
import { NO_ESTIMATES, dayEstimates, type DayEstimates } from './estimates.ts'
import type { ContributionPayload, ContributionRow } from './types.ts'

/** What this page reads of `/tracker/snapshot`; its numbers are shown as they come. */
export interface SnapshotDay {
  date: string
  generated_at?: string
  /** No snapshot was saved: only the day's totals are real. */
  synthetic?: boolean
  fx_rates?: Record<string, number>
  market_data?: {
    cached_prices?: { ticker: string; snapshot_date: string }[]
    fx_fallbacks?: { currency: string; source: string }[]
  }
  groups: Record<string, {
    positions: {
      ticker: string
      name: string
      quantity: number
      current_price: number | null
      currency: string
      market_value_cny: number | null

      estimated_reason?: string
    }[]
    fund?: number
    cash?: number
    cash_balances?: Record<string, number>
    positions_value?: number
  }>
  summary: { estimated?: boolean; estimated_reasons?: string[] }
}

export interface DayHolding {
  key: string
  account: string
  ticker: string
  name: string
  currency: string
  /** null for a stock sold out that day: the snapshot after it no longer has one. */
  quantity: number | null
  price: number | null
  value: number | null
  /** Its part of the account's holdings and fund together, as a ratio: the measure 账户对比 uses too. */
  weight: number | null
  /** CNY, currency moves included; null when the day has no result per holding. */
  pnl: string | null
  estimated: string | null
}

const listing = (account: string, ticker: string) => `${account}|${identityKey(ticker) ?? ticker}`
/** The full reason: it says which of the two days it is about. */
const whole = (row: ContributionRow) => row.estimated_detail ?? row.estimated_reason

/**
 * The day's holdings by account, largest first, then what was sold out that day. `results` is the day's contribution;
 * without it, or when no snapshot of the day before exists (`uncovered`), no holding has a result.
 */
export function dayHoldings(snapshot: SnapshotDay, results: ContributionPayload | undefined, account: string | null): DayHolding[] {
  const known = results && !results.uncovered && results.reason === null ? results.rows : []
  const found = new Map(known.map((row) => [listing(row.account, row.ticker), row]))
  const out: DayHolding[] = []
  for (const [name, group] of Object.entries(snapshot.groups)) {
    if (account && name !== account) continue
    const held = [...group.positions].sort((a, b) => (b.market_value_cny ?? 0) - (a.market_value_cny ?? 0))
    // The snapshot's own weights have another base (net assets) and one decimal place.
    const invested = group.positions_value === undefined ? 0 : group.positions_value + (group.fund ?? 0)
    for (const position of held) {
      const key = listing(name, position.ticker)
      const row = found.get(key)
      found.delete(key)
      out.push({
        key, account: name, ticker: position.ticker, name: position.name, currency: position.currency, quantity: position.quantity,
        price: position.current_price, value: position.market_value_cny,
        weight: invested > 0 && position.market_value_cny !== null ? position.market_value_cny / invested : null,
        pnl: row?.pnl ?? null, estimated: position.estimated_reason ?? (row ? whole(row) : null),
      })
    }
    for (const [key, row] of found) {
      if (row.account !== name) continue
      out.push({
        key, account: name, ticker: row.ticker, name: row.name, currency: row.currency, quantity: null, price: null, value: null, weight: null,
        pnl: row.pnl, estimated: whole(row),
      })
    }
  }
  return out
}

const NONE: DayEstimates = { ...NO_ESTIMATES, marks: new Map() }

/** What the day's prices rest on, as one calm line, the reasons behind it, and marks for the rows that differ from the rest. */
export function holdingEstimates(snapshot: SnapshotDay, rows: DayHolding[]): DayEstimates {
  const { summary, market_data: old } = snapshot
  // Older snapshots name a price they took over beside the figures, not in the row.
  const carried = new Map((old?.cached_prices ?? []).map((item) => [identityKey(item.ticker) ?? item.ticker, `沿用 ${item.snapshot_date} 的价格`]))
  const marked = rows.map((row) => ({
    key: row.key, ticker: row.ticker, name: stockName(row.name, row.ticker),
    estimated: row.estimated ?? (row.quantity === null ? null : carried.get(identityKey(row.ticker) ?? row.ticker) ?? null),
  }))
  // "SHA:600519：…" is about a row, which says it itself; what is left is about the whole day.
  const general = [
    ...(summary.estimated_reasons ?? []).filter((reason) => !/^[A-Z]+:[^：]+：/.test(reason)),
    ...(old?.fx_fallbacks ?? []).map((item) => `汇率 ${item.currency}/CNY：来自 ${item.source}`),
  ]
  if (!summary.estimated && !general.length && marked.every((row) => row.estimated === null)) return NONE
  const found = dayEstimates(marked, general, tradingDay(snapshot.date))
  return found.lines.length ? found : { ...found, lines: ['这一天的快照含估算，没有写明是哪一项'] }
}

/** Why the day has no result per holding; null when it has. */
export function noResultReason(results: ContributionPayload | undefined): string | null {
  if (!results) return null
  return results.uncovered ? '前一个记录日没有持仓快照，没有可比的数量和价格' : results.reason
}

/** The trading day a record belongs to: the Friday for a weekend record, else the day itself. */
export function tradingDay(day: string): string {
  const date = new Date(`${day}T00:00:00Z`)
  const past = (date.getUTCDay() + 1) % 7 // days since Saturday: 0 on Saturday, 1 on Sunday
  if (past > 1) return day
  date.setUTCDate(date.getUTCDate() - past - 1)
  return date.toISOString().slice(0, 10)
}

/**
 * The recorded days, newest first, without a Friday whose record a weekend one replaced: the daily records have one row for
 * the two (core/portfolio_days.py), and a day here is a row.
 */
export function recordDays(dates: string[]): string[] {
  const taken = new Set<string>()
  return dates.filter((day) => {
    const axis = tradingDay(day)
    if (taken.has(axis)) return false
    taken.add(axis)
    return true
  })
}

/** The record `date` belongs to: the day itself, or the weekend record that replaced that Friday. */
export const recordOf = (days: string[], date: string): string =>
  (days.includes(date) ? date : days.find((day) => tradingDay(day) === date) ?? date)

/** The day before and after `date` among the recorded days (newest first), and the day itself or the one before it. */
export function neighbours(dates: string[], date: string | null): { at: string | null; earlier: string | null; later: string | null } {
  if (!dates.length || !date) return { at: null, earlier: null, later: null }
  const index = dates.findIndex((day) => day <= date)
  if (index < 0) return { at: null, earlier: null, later: dates[dates.length - 1] }
  const exact = dates[index] === date
  return { at: exact ? date : null, earlier: dates[exact ? index + 1 : index] ?? null, later: dates[index - 1] ?? null }
}
