// The day's result and the net assets taken apart by listing: 今日主要涨跌, 今日贡献 and 仓位. The backend
// sends every figure per account; one listing held in two accounts is one line here, added up in exact
// decimals (features/ledger/decimal.ts). What the lines do not explain is a line of its own, and a line with
// an unknown part is 不可用, never 0. Pure TypeScript.
import { identityKey, stockName } from '../../lib/instrument.ts'
import { decAdd, decCmp, decDiv, decMul, decNeg, decSign, decSub, decSum } from '../ledger/decimal.ts'
import type { TodayPayload, TodayRow } from './types.ts'
import { t } from '../../lib/i18n.ts'

type Payload = Pick<TodayPayload, 'accounts' | 'totals'>

export interface DayPart {
  key: string
  ticker: string
  name: string
  /** The accounts it is in, in the page's order. */
  accounts: string[]
  /** Today's result in CNY; null when it is not known in one of the accounts. */
  pnl: string | null
  changePct: string | null
  /** Why `pnl` is null. */
  reason: string | null
  /** Sold out today in every account that held it. */
  closed: boolean
}

export interface DayParts {
  parts: DayPart[]
  /** `totals.day_pnl_cny`. */
  total: string | null
  /** The total minus the known parts, when it is not zero; null when they agree or something is unknown. */
  unattributed: string | null
}

const listing = (row: Pick<TodayRow, 'ticker' | 'identity'>) => row.identity || identityKey(row.ticker) || row.ticker

/** Exact sum of two amounts of which either may be unknown. */
const plus = (a: string | null, b: string | null | undefined) => (a === null || b === null || b === undefined ? null : decAdd(a, b))

/** Highest first; unknown values last. */
function descending(a: string | null, b: string | null): number {
  if (a === null || b === null) return a === b ? 0 : a === null ? 1 : -1
  return decCmp(b, a) ?? 0
}

/** Today's result per listing (positions and what was sold out today), the largest gain first. */
export function dayParts(payload: Payload | undefined): DayParts {
  const byListing = new Map<string, DayPart>()
  for (const account of payload?.accounts ?? []) {
    for (const [rows, closed] of [[account.positions, false], [account.closed_today ?? [], true]] as const) {
      for (const row of rows) {
        const key = listing(row)
        const known = byListing.get(key)
        const reason = row.day_pnl_cny === null ? row.quote?.reason ?? t('没有可用行情') : null
        if (!known) {
          byListing.set(key, {
            key, ticker: row.ticker, name: stockName(row.name, row.ticker), accounts: [account.name], pnl: row.day_pnl_cny,
            changePct: row.change_pct, reason, closed,
          })
          continue
        }
        known.pnl = plus(known.pnl, row.day_pnl_cny)
        known.changePct ??= row.change_pct
        known.reason ??= reason
        known.closed &&= closed
        if (!known.accounts.includes(account.name)) known.accounts.push(account.name)
      }
    }
  }
  const parts = [...byListing.values()].sort((a, b) => descending(a.pnl, b.pnl))
  const total = payload?.totals.day_pnl_cny ?? null
  const known = decSum(parts.map((part) => part.pnl))
  const difference = total === null || known === null ? null : decSub(total, known)
  return { parts, total, unattributed: decSign(difference) === 0 ? null : difference }
}

export interface Movers {
  gains: DayPart[]
  /** The largest loss first. */
  losses: DayPart[]
  /** Every other known listing. */
  rest: { count: number; pnl: string | null }
  /** Listings whose result is not known. */
  missing: DayPart[]
}

/** The largest gains and losses of the day, and one line for the rest. */
export function movers(parts: DayPart[], count = 3): Movers {
  const known = parts.filter((part) => part.pnl !== null)
  const gains = known.filter((part) => decSign(part.pnl) === 1).slice(0, count)
  const losses = known.filter((part) => decSign(part.pnl) === -1).slice(-count).reverse()
  const named = new Set([...gains, ...losses])
  const others = known.filter((part) => !named.has(part))
  return {
    gains, losses,
    rest: { count: others.length, pnl: decSum(others.map((part) => part.pnl)) },
    missing: parts.filter((part) => part.pnl === null),
  }
}

/** The items with the largest sizes either way, in the order given; one of unknown size is never among the rest. */
export function largest<T extends { size: string | null }>(items: T[], count: number): { shown: T[]; rest: T[] } {
  const magnitude = (value: string | null) => (decSign(value) === -1 ? decNeg(value) : value)
  const known = items.filter((item) => item.size !== null)
  const rest = new Set(known.sort((a, b) => descending(magnitude(a.size), magnitude(b.size))).slice(count))
  return { shown: items.filter((item) => !rest.has(item)), rest: items.filter((item) => rest.has(item)) }
}

/** The length of a bar for a decimal string; null when it is not known. */
export const barSize = (value: string | null) => (value === null ? null : Number(value)) // exact-ok: geometry only, the text comes from the string

// ------------------------------------------------------------------------------------------------
// Cash and debt

export interface CashSplit {
  /** Positive balances per currency, added up over the accounts, CNY first (always listed). */
  cash: [string, string][]
  /** What is borrowed per currency, as positive amounts. */
  debt: [string, string][]
}

const CURRENCY_ORDER = ['CNY', 'HKD', 'USD']
const rank = (unit: string) => (CURRENCY_ORDER.includes(unit) ? CURRENCY_ORDER.indexOf(unit) : CURRENCY_ORDER.length)
export const byCurrency = (a: string, b: string) => rank(a) - rank(b) || a.localeCompare(b)

/**
 * Cash and borrowed cash apart: a balance below zero is a debt of its account, also when another account has
 * cash in that currency. An unknown balance is left out (the total it belongs to is 不可用 then).
 */
export function cashSplit(accounts: { cash: Record<string, string | null> }[] | undefined): CashSplit {
  const cash = new Map<string, string>()
  const debt = new Map<string, string>()
  for (const account of accounts ?? []) {
    for (const [unit, amount] of Object.entries(account.cash ?? {})) {
      const sign = decSign(amount)
      if (sign === null) continue
      if (sign === -1) debt.set(unit, decAdd(debt.get(unit) ?? '0', decNeg(amount)) ?? '0')
      else if (sign === 1 || unit === 'CNY') cash.set(unit, decAdd(cash.get(unit) ?? '0', amount) ?? '0')
    }
  }
  const sorted = (amounts: Map<string, string>) => [...amounts].sort((a, b) => byCurrency(a[0], b[0]))
  return { cash: sorted(cash), debt: sorted(debt) }
}

// ------------------------------------------------------------------------------------------------
// Weights

export interface Share {
  key: string
  kind: 'position' | 'cash' | 'fund' | 'debt'
  ticker: string | null
  name: string
  accounts: string[]
  /** Percent of the net assets ("7.846…"); a debt is negative. Null when it is not known. */
  pct: string | null
  /** CNY; a debt is negative. */
  amount: string | null
  /** A debt that cannot be converted: what is owed per currency, as positive amounts. */
  owed?: [string, string][]
}

/** What an account owes in CNY: the backend's figure, else worked out where no rate is needed; null when it is not known. */
export function accountDebt(account: { cash: Record<string, string | null>; margin_debt_cny?: string | null }): string | null {
  if (typeof account.margin_debt_cny === 'string') return account.margin_debt_cny
  const owed = cashSplit([account]).debt
  if (!owed.length) return '0'
  return owed.length === 1 && owed[0][0] === 'CNY' ? owed[0][1] : null
}

/** Digits kept of a weight worked out here; the page shows two. */
const PLACES = 6

/**
 * What the net assets are made of: every listing, the fund and the cash, the largest first, and the borrowed
 * cash as a negative part. Together they are 100% of `total_cny`.
 */
export function allocation(payload: Payload | undefined): Share[] {
  if (!payload) return []
  const total = payload.totals.total_cny
  const share = (amount: string | null) =>
    (amount === null || total === null || decSign(total) !== 1 ? null : decDiv(decMul(amount, '100'), total, PLACES))
  const positions = new Map<string, Share>()
  for (const account of payload.accounts) {
    for (const row of account.positions) {
      const key = listing(row)
      const pct = row.weight_pct_exact ?? row.weight_pct
      const known = positions.get(key)
      if (known) {
        known.pct = plus(known.pct, pct)
        known.amount = plus(known.amount, row.market_value_cny)
        if (!known.accounts.includes(account.name)) known.accounts.push(account.name)
      } else {
        positions.set(key, { key, kind: 'position', ticker: row.ticker, name: stockName(row.name, row.ticker), accounts: [account.name], pct, amount: row.market_value_cny })
      }
    }
  }
  const shares = [...positions.values()]
  const add = (kind: Share['kind'], name: string, amount: string | null, holders: string[]) => {
    if (holders.length && decSign(amount) !== 0) shares.push({ key: kind, kind, ticker: null, name, accounts: holders, pct: share(amount), amount })
  }
  // An account's cash_cny is net of what it borrowed: the two are taken apart, so that each is seen. A debt whose
  // rate is missing is still there, as 不可用 with the amounts owed; the cash next to it is not known then either.
  const debts = payload.accounts.map(accountDebt)
  const cash = decSum(payload.accounts.map((account, index) => decAdd(account.cash_cny, debts[index])))
  const names = payload.accounts.map((account) => account.name)
  add('cash', t('现金'), cash, names)
  add('fund', t('基金'), decSum(payload.accounts.map((account) => account.fund_cny)), names)
  const owing = payload.accounts.filter((_, index) => debts[index] === null || decSign(debts[index]) === 1).map((account) => account.name)
  const owed = decSum(debts)
  add('debt', t('融资负债'), owed === null ? null : decNeg(owed), owing)
  if (owed === null && owing.length) shares[shares.length - 1].owed = cashSplit(payload.accounts).debt
  return shares.sort((a, b) => descending(a.pct, b.pct))
}
