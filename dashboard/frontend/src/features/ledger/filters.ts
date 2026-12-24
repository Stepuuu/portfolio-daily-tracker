// Which events 流水 lists: the filters, how they are written in the address (`account`, `kind`, `q`, `from`, `to`,
// `order`; whatever else is there, such as `?proposal`, is left alone), what matches, the lines a run of fund
// valuations folds into, and what the listed events add up to. Pure TypeScript.
import { decAdd, decMul } from './decimal.ts'
import { noteText, sourceLabel } from './events.ts'
import { LEDGER_KINDS } from './kinds.ts'
import type { LedgerEvent } from './types.ts'

export type Order = 'desc' | 'asc'

export interface EventFilter {
  account: string
  kind: string
  /** Text in the ticker, the name, the note or the source. */
  query: string
  /** Inclusive days (YYYY-MM-DD); '' leaves that side open. */
  from: string
  to: string
}

export const ALL = ''
export const NO_FILTER: EventFilter = { account: ALL, kind: ALL, query: '', from: '', to: '' }

// ------------------------------------------------------------------------------------------------
// Days

export type DateRange = 'week' | 'month' | 'year' | 'all'

/** The first day of the range that ends `today` (YYYY-MM-DD); null for 全部. */
export function rangeStart(range: DateRange, today: string): string | null {
  if (range === 'all') return null
  if (range === 'year') return `${today.slice(0, 4)}-01-01`
  if (range === 'month') return `${today.slice(0, 7)}-01`
  const [y, m, d] = today.split('-').map(Number)
  const date = new Date(Date.UTC(y, m - 1, d))
  const monday = (date.getUTCDay() + 6) % 7
  date.setUTCDate(date.getUTCDate() - monday)
  return date.toISOString().slice(0, 10)
}

/** The days a preset (本周, 本月, 今年) stands for, up to and including `today` (the backend's, in Beijing time). */
export function rangeDays(range: DateRange, today: string): Pick<EventFilter, 'from' | 'to'> {
  const start = rangeStart(range, today)
  return start ? { from: start, to: today } : { from: '', to: '' }
}

/** The preset the chosen days are, 'all' for none chosen, null for any other choice. */
export function rangeOf(filter: Pick<EventFilter, 'from' | 'to'>, today: string | null): DateRange | null {
  if (!filter.from && !filter.to) return 'all'
  if (!today) return null
  return (['week', 'month', 'year'] as const).find((range) => {
    const days = rangeDays(range, today)
    return days.from === filter.from && days.to === filter.to
  }) ?? null
}

// ------------------------------------------------------------------------------------------------
// The address

const KEYS = { account: 'account', kind: 'kind', query: 'q', from: 'from', to: 'to' } as const
const FIELDS = Object.keys(KEYS) as (keyof EventFilter)[]
const ORDER = 'order'
const DAY = /^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$/

/** The filters in the address; a day or a kind that is none is left out. */
export function readFilter(params: URLSearchParams): EventFilter & { order: Order } {
  const day = (key: string) => (DAY.test(params.get(key) ?? '') ? params.get(key)! : '')
  const kind = params.get(KEYS.kind) ?? ''
  return {
    account: params.get(KEYS.account) ?? ALL,
    kind: (LEDGER_KINDS as readonly string[]).includes(kind) ? kind : ALL,
    query: params.get(KEYS.query) ?? '',
    from: day(KEYS.from),
    to: day(KEYS.to),
    order: params.get(ORDER) === 'asc' ? 'asc' : 'desc',
  }
}

/** The address with these filters; what is at its default is not written. */
export function writeFilter(params: URLSearchParams, next: EventFilter & { order: Order }): URLSearchParams {
  const copy = new URLSearchParams(params)
  for (const field of FIELDS) {
    if (next[field]) copy.set(KEYS[field], next[field])
    else copy.delete(KEYS[field])
  }
  if (next.order === 'asc') copy.set(ORDER, 'asc')
  else copy.delete(ORDER)
  return copy
}

/** The filters' own part of the address, to remember; '' without any. */
export function filterPart(params: URLSearchParams): string {
  return writeFilter(new URLSearchParams(), readFilter(params)).toString()
}

/** How many filters are set (the days count as one). */
export function filterCount(filter: EventFilter): number {
  return [filter.account, filter.kind, filter.query.trim(), filter.from || filter.to].filter(Boolean).length
}

// ------------------------------------------------------------------------------------------------
// What matches

/** The events that match. A reversal matches an account, a ticker or a name through the event it undoes. */
export function filterEvents(events: LedgerEvent[], filter: EventFilter, names: Record<string, string> = {}): LedgerEvent[] {
  const query = filter.query.trim().toUpperCase()
  const byId = new Map(events.map((event) => [event.id, event]))
  return events.filter((event) => {
    const target = (event.kind === 'reverse' && event.target_id ? byId.get(event.target_id) : undefined) ?? event
    if (filter.account && ![event, target].some((item) => item.account === filter.account || item.to_account === filter.account)) return false
    if (filter.kind && event.kind !== filter.kind) return false
    if ((filter.from && event.date < filter.from) || (filter.to && event.date > filter.to)) return false
    if (!query) return true
    const name = target.name ?? (target.ticker ? names[target.ticker] : undefined)
    return [target.ticker, name, noteText(event.note), sourceLabel(event.source)].some((text) => text?.toUpperCase().includes(query))
  })
}

// ------------------------------------------------------------------------------------------------
// Lines

export type LedgerLine =
  | { type: 'event'; key: string; event: LedgerEvent; /** One of the updates of the line above it. */ part?: boolean }
  | { type: 'fold'; key: string; account: string; /** In the order shown, at least two. */ events: LedgerEvent[]; open: boolean }

/**
 * The lines of the list: every event, except that the fund valuations of one account that follow each other (only
 * other valuations between them) are one line, which `open` ones show under it. A reversed one stays by itself.
 */
export function ledgerLines(events: LedgerEvent[], reversed: Set<string>, open: Set<string>): LedgerLine[] {
  const lines: LedgerLine[] = []
  const foldable = (event: LedgerEvent) => event.kind === 'fund_value' && !reversed.has(event.id)
  for (let start = 0; start < events.length;) {
    if (!foldable(events[start])) {
      lines.push({ type: 'event', key: events[start].id, event: events[start] })
      start += 1
      continue
    }
    let end = start
    while (end < events.length && foldable(events[end])) end += 1
    const byAccount = new Map<string, LedgerEvent[]>()
    for (const event of events.slice(start, end)) byAccount.set(event.account ?? '', [...(byAccount.get(event.account ?? '') ?? []), event])
    for (const [account, run] of byAccount) {
      if (run.length === 1) {
        lines.push({ type: 'event', key: run[0].id, event: run[0] })
        continue
      }
      // Named by its oldest event, so that it stays open when a newer valuation joins it.
      const oldest = run.reduce((a, b) => (a.date < b.date || (a.date === b.date && (a._sequence ?? 0) < (b._sequence ?? 0)) ? a : b))
      const key = `fold:${oldest.id}`
      lines.push({ type: 'fold', key, account, events: run, open: open.has(key) })
      if (open.has(key)) lines.push(...run.map((event): LedgerLine => ({ type: 'event', key: event.id, event, part: true })))
    }
    start = end
  }
  return lines
}

// ------------------------------------------------------------------------------------------------
// Sums

export interface LedgerTotal {
  currency: string
  /** 成交金额 of the purchases and sales, without fees. */
  buy: string
  sell: string
  /** The fees of trades and fund orders, and the fees booked on their own. */
  fees: string
  /** Dividends and interest. */
  income: string
}

const CURRENCY_ORDER = ['CNY', 'HKD', 'USD']

/**
 * What the events add up to per currency, exactly. An event that was reversed no longer counts, and neither does
 * its reversal: `skipped` says how many reversed ones there are.
 */
export function ledgerTotals(events: LedgerEvent[], reversed: Set<string>): { totals: LedgerTotal[]; skipped: number } {
  const totals = new Map<string, LedgerTotal>()
  const add = (currency: string | undefined, field: Exclude<keyof LedgerTotal, 'currency'>, amount: string | null | undefined) => {
    const unit = currency ?? 'CNY'
    const total = totals.get(unit) ?? { currency: unit, buy: '0', sell: '0', fees: '0', income: '0' }
    total[field] = decAdd(total[field], amount ?? '0') ?? total[field]
    totals.set(unit, total)
  }
  let skipped = 0
  for (const event of events) {
    if (reversed.has(event.id)) {
      skipped += 1
      continue
    }
    switch (event.kind) {
      case 'buy':
      case 'sell':
        add(event.currency, event.kind, decMul(event.quantity, event.price))
        add(event.currency, 'fees', event.fee)
        break
      case 'fund_buy':
      case 'fund_sell':
        if (event.fee) add('CNY', 'fees', event.fee)
        break
      case 'fee':
        add(event.currency, 'fees', event.amount)
        break
      case 'dividend':
      case 'interest':
        add(event.currency, 'income', event.amount)
        break
      default:
    }
  }
  const rank = (unit: string) => (CURRENCY_ORDER.includes(unit) ? CURRENCY_ORDER.indexOf(unit) : CURRENCY_ORDER.length)
  return { totals: [...totals.values()].sort((a, b) => rank(a.currency) - rank(b.currency) || a.currency.localeCompare(b.currency)), skipped }
}
