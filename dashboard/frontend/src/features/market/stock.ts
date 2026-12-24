// The stock page's own decisions: which ticker an address names, a holding as the page shows it, the owner's trades,
// dividends and splits for the chart and the record list, and the price levels a cost, a plan or an alert puts on the
// chart. A listing is matched by the backend's identity in any spelling (HKG:700 = HKG:00700). Pure TypeScript.
import { UNAVAILABLE, currencySymbol, fmtAmount, fmtCost, fmtLong, fmtMoney, fmtPct, fmtQty, longLine, type InstrumentKind, type Shown } from '../../lib/format.ts'
import { identityKey, identityOf, normalizeQuery, type Identified } from '../../lib/instrument.ts'
import { conditionText } from '../alerts/rules.ts'
import { reversedIds } from '../ledger/events.ts'
import type { JournalEntry, LedgerEvent } from '../ledger/types.ts'
import type { Plan } from '../plans/types.ts'
import { instrumentKind } from '../today/rows.ts'
import type { Quality, TodayRow } from '../today/types.ts'
import type { ReviewTrade } from '../trades/types.ts'
import type { ChartEvent, ChartTrade, PriceLevel } from './candles.ts'
import type { Split } from './splits.ts'
import { sum } from './decimal.ts'
import { currencyOf, fmtTickerPrice } from './format.ts'
import { t } from '../../lib/i18n.ts'

// ---------------------------------------------------------------------------------------------
// The address

const LISTED = /^(SHA|SHE|HKG|NASDAQ|NYSE):[A-Z0-9.-]{1,20}$/

/**
 * The listing an address names, in the one spelling the backend compares by (HKG:700 and HKG:0700 are HKG:00700), so
 * that every request of the page asks for the same thing; null when it is no `EXCH:CODE` this app knows.
 */
export function stockTicker(text: string | null | undefined): string | null {
  const ticker = normalizeQuery(text ?? '').toUpperCase()
  if (LISTED.test(ticker)) return identityKey(ticker) ?? ticker
  // An index this app knows is its own identity; another one comes back as it was typed, or not at all.
  return /^IDX:[A-Z0-9]{2,8}$/.test(ticker) && identityKey(ticker.toLowerCase()) === ticker ? ticker : null
}

export const isIndex = (ticker: string) => ticker.toUpperCase().startsWith('IDX:')

// ---------------------------------------------------------------------------------------------
// The holding

export interface PositionView {
  quantity: string
  /** The average cost, rounded for display; the full value is one tap away. */
  cost: Shown
  marketValue: Shown
  dayPnl: Shown
  totalPnl: Shown
  /** "+12.34%". */
  totalPct: string
  /** Of the whole portfolio, as the backend computed it ("57.93%"). */
  weight: string
  /**
   * The weight rests on a price or rate that is not verified: the row's own (stale quote, stale rate) or any other
   * holding's (the portfolio total behind every weight).
   */
  weightEstimated: boolean
  weightTitle: string | undefined
}

/**
 * A holding of one account. `totalsQuality` is `/api/today`'s `totals.quality`: anything but `complete` makes every
 * weight an estimate (the denominator is the whole portfolio), exactly when the alert monitor also refuses to use it.
 */
export function positionView(row: TodayRow, totalsQuality: Quality | undefined, totalsReason: string | null = null): PositionView {
  const ownEstimate = row.estimated
  const weightEstimated = row.weight_pct !== null && (ownEstimate || totalsQuality !== 'complete')
  return {
    quantity: fmtQty(row.quantity),
    cost: row.cost_price === null ? { text: UNAVAILABLE } : fmtCost(row.cost_price, row.currency, instrumentKind(row.ticker) as InstrumentKind),
    marketValue: fmtAmount(row.market_value, row.currency),
    dayPnl: fmtAmount(row.day_pnl, row.currency, { signed: true }),
    totalPnl: fmtAmount(row.total_pnl, row.currency, { signed: true }),
    totalPct: fmtPct(row.total_pnl_pct, { signed: true }),
    weight: fmtPct(row.weight_pct),
    weightEstimated,
    weightTitle: weightEstimated
      ? t('估算：{ownEstimatePart}', { ownEstimatePart: (ownEstimate ? row.estimated_reason : null) ?? totalsReason ?? t('组合中有未经核实的价格或汇率') })
      : undefined,
  }
}

export interface HeldRow { account: string; row: TodayRow }

/** The holdings of one listing, account by account. */
export function holdingsOf(accounts: { name: string; positions: TodayRow[] }[] | undefined, ticker: string): HeldRow[] {
  const key = identityKey(ticker)
  return (accounts ?? []).flatMap((account) => account.positions
    .filter((row) => identityOf(row) === key)
    .map((row) => ({ account: account.name, row })))
}

/** Several accounts together: exact sums of what the backend sent; null for a single account. */
export function heldTogether(held: HeldRow[]): { quantity: string; marketValue: Shown; totalPnl: Shown } | null {
  if (held.length < 2) return null
  const { currency } = held[0].row
  return {
    quantity: fmtQty(sum(held.map(({ row }) => row.quantity))),
    marketValue: fmtAmount(sum(held.map(({ row }) => row.market_value)), currency),
    totalPnl: fmtAmount(sum(held.map(({ row }) => row.total_pnl)), currency, { signed: true }),
  }
}

// ---------------------------------------------------------------------------------------------
// The record: trades, dividends, splits, notes

const ofListing = (key: string | null) => (item: Pick<LedgerEvent, 'ticker'>) => Boolean(item.ticker) && identityKey(item.ticker) === key

/** The confirmed events of one listing that still count: without reversed ones and the reversals themselves. */
export function eventsOf(events: LedgerEvent[] | undefined, ticker: string): LedgerEvent[] {
  const all = events ?? []
  const undone = reversedIds(all)
  return all.filter(ofListing(identityKey(ticker))).filter((event) => !undone.has(event.id))
}

/** How many entries of this listing were booked and taken back later. */
export function reversedCount(events: LedgerEvent[] | undefined, ticker: string): number {
  const all = events ?? []
  const undone = reversedIds(all)
  return all.filter(ofListing(identityKey(ticker))).filter((event) => undone.has(event.id)).length
}

/** The purchases and sales in the ledger, for the chart. */
export function ledgerTrades(events: LedgerEvent[]): ChartTrade[] {
  return events.flatMap((event) => ((event.kind === 'buy' || event.kind === 'sell') && event.quantity && event.price
    ? [{ id: event.id, date: event.date, side: event.kind, account: event.account ?? '', quantity: event.quantity, price: event.price, estimated: false }]
    : []))
}

/** The trades before the ledger, read from the differences between daily snapshots. Ledger trades are left out. */
export function snapshotTrades(trades: ReviewTrade[] | undefined): ChartTrade[] {
  return (trades ?? []).flatMap((trade, index) => (trade.event_id === null
    ? [{ id: `snapshot-${index}`, date: trade.date, side: trade.side, account: trade.account, quantity: trade.quantity, price: trade.price, estimated: true }]
    : []))
}

/** Dividends and splits, for the chart. */
export function chartEvents(events: LedgerEvent[]): ChartEvent[] {
  return events.flatMap((event): ChartEvent[] => {
    const account = event.account ? ` · ${event.account}` : ''
    if (event.kind === 'dividend') return [{ id: event.id, date: event.date, kind: 'dividend', text: t('分红 {text}{account}', { text: fmtAmount(event.amount, event.currency ?? 'CNY').text, account }) }]
    if (event.kind === 'split') return [{ id: event.id, date: event.date, kind: 'split', text: `${splitText(event.ratio)}${account}`, ratio: event.ratio }]
    return []
  })
}

/** The splits among them, for prices that do not know about them. */
export const splitsOf = (events: ChartEvent[]): Split[] =>
  events.flatMap(({ kind, date, ratio }) => (kind === 'split' && ratio ? [{ date, ratio }] : []))

/** "每 1 股变 2 股" (the ledger's ratio is new shares per old share). */
const splitRatio = (ratio: string) => t('每 1 股变 {ratio} 股', { ratio: fmtQty(ratio) })
export const splitText = (ratio: string | undefined) => [t('拆股/送转'), ratio && splitRatio(ratio)].filter(Boolean).join(' ')

export type RecordKind = 'buy' | 'sell' | 'dividend' | 'split' | 'opening' | 'fee' | 'note'

export interface RecordRow {
  id: string
  date: string
  kind: RecordKind
  label: string
  account: string | null
  /** "1,200 股 @ 36.20 · 费用 5.00", or the note's text. */
  detail: Shown
  /** What moved in the account's cash, in the stock's currency; null when nothing did. */
  amount: string | null
  currency: string | null
  /** A second line: what would prove a note wrong, and when to look again. */
  more: string | null
  order: number
}

const RECORD_LABEL: Record<string, string> = { buy: t('买入'), sell: t('卖出'), dividend: t('分红'), split: t('拆股/送转'), fee: t('费用'), opening: t('期初持仓') }

/**
 * Everything on record about one listing, newest first: trades, dividends, splits, fees, the holding an account
 * started the ledger with, and research notes. `cash` gives an event's effect on the account's cash.
 */
export function stockRecords(
  events: LedgerEvent[], openings: LedgerEvent[], notes: JournalEntry[] | undefined, ticker: string,
  cash: (event: LedgerEvent) => { amount: string | null; currency: string | null },
): RecordRow[] {
  const key = identityKey(ticker)
  const price = (value: string | undefined) => fmtLong(value, (text) => fmtTickerPrice(String(text), ticker, undefined, { exact: true }))
  const rows: RecordRow[] = []
  events.forEach((event) => {
    const label = RECORD_LABEL[event.kind]
    if (!label) return
    const moved = cash(event)
    const order = event._sequence ?? 0
    const detail = longLine((pick) => {
      if (event.kind === 'buy' || event.kind === 'sell') {
        const fee = event.fee && /[1-9]/.test(event.fee) ? t(' · 费用 {pick}', { pick: pick(fmtLong(event.fee, (text) => fmtMoney(text, event.currency ?? currencyOf(ticker), { exact: true }))) }) : ''
        return t('{pick} 股 @ {pick2}{fee}', { pick: pick(fmtLong(event.quantity, fmtQty)), pick2: pick(price(event.price)), fee })
      }
      return event.kind === 'split' ? event.ratio ? splitRatio(event.ratio) : splitText(event.ratio) : event.note ?? ''
    })
    rows.push({ id: event.id, date: event.date, kind: event.kind as RecordKind, label, account: event.account ?? null, detail, ...moved, more: null, order })
  })
  for (const opening of openings) {
    for (const held of opening.positions ?? []) {
      if (identityKey(held.ticker) !== key) continue
      rows.push({
        id: `${opening.id}:${held.ticker}`, date: opening.date, kind: 'opening', label: RECORD_LABEL.opening, account: opening.account ?? null,
        detail: longLine((pick) => t('{pick} 股 · 成本 {pick2}', { pick: pick(fmtLong(held.quantity, fmtQty)), pick2: pick(fmtCost(held.cost_price, currencyOf(held.ticker), instrumentKind(held.ticker))) })),
        amount: null, currency: null, more: null, order: opening._sequence ?? 0,
      })
    }
  }
  for (const note of notes ?? []) {
    if (identityKey(note.ticker) !== key) continue
    rows.push({
      id: note.id, date: note.created_at.slice(0, 10), kind: 'note', label: t('笔记'), account: null, detail: { text: note.thesis }, amount: null, currency: null,
      more: [note.invalidation ? t('不成立的条件：{invalidation}', { invalidation: note.invalidation }) : '', note.review_on ? t('复盘 {review_on}', { review_on: note.review_on }) : ''].filter(Boolean).join(' · ') || null,
      order: Number.MAX_SAFE_INTEGER,
    })
  }
  return rows.sort((a, b) => b.date.localeCompare(a.date) || b.order - a.order)
}

/** The records without the trades that 我的买卖复盘 above them lists one by one (`listed`: its event ids). */
export function recordsBesides(rows: RecordRow[], listed: ReadonlySet<string>): { rows: RecordRow[]; dropped: number } {
  const rest = rows.filter((row) => !((row.kind === 'buy' || row.kind === 'sell') && listed.has(row.id)))
  return { rows: rest, dropped: rows.length - rest.length }
}

// ---------------------------------------------------------------------------------------------
// Price levels

interface LevelRule extends Identified { ticker: string; id: number; kind: string; threshold: string; enabled: boolean; source: string }

const height = (value: string | null | undefined) => {
  const number = Number(value) // exact-ok: a height in the plot; the text beside it is the recorded figure
  return value && Number.isFinite(number) && number > 0 ? number : null
}

/**
 * The lines on the chart: the average cost of each account (once when they are equal), the prices of the open plans,
 * and the enabled price alerts. An alert a plan owns is the plan's own stop or target and is not drawn twice.
 */
export function priceLevels(
  ticker: string, held: HeldRow[], plans: Pick<Plan, 'id' | 'entry_low' | 'entry_high' | 'stop_price' | 'target_price' | 'account'>[], rules: LevelRule[],
): PriceLevel[] {
  const levels: PriceLevel[] = []
  const costs = new Set(held.map(({ row }) => row.cost_price))
  held.forEach(({ account, row }, index) => {
    const price = height(row.cost_price)
    if (price === null || (costs.size === 1 && index > 0)) return
    levels.push({
      id: `cost:${account}`, group: 'cost', name: costs.size > 1 ? t('{account}成本', { account }) : t('成本'), price,
      // In the currency of the price axis beside it, which shows none.
      text: fmtCost(row.cost_price, row.currency, instrumentKind(row.ticker) as InstrumentKind).text.replace(currencySymbol(row.currency), '').trim(),
    })
  })
  const text = (value: string) => fmtTickerPrice(value, ticker, undefined, { exact: true })
  for (const plan of plans) {
    const whose = plans.length > 1 && plan.account ? `${plan.account} ` : ''
    const low = height(plan.entry_low)
    const high = height(plan.entry_high)
    if (low !== null && high !== null && high > low) {
      levels.push({ id: `plan:${plan.id}:entry`, group: 'plan', name: t('{whose}计划买入', { whose }), text: `${text(plan.entry_low!)}–${text(plan.entry_high!)}`, price: high, low })
    } else if (low !== null || high !== null) {
      levels.push({ id: `plan:${plan.id}:entry`, group: 'plan', name: t('{whose}计划买入', { whose }), text: text((plan.entry_high ?? plan.entry_low)!), price: (high ?? low)! })
    }
    const stop = height(plan.stop_price)
    if (stop !== null) levels.push({ id: `plan:${plan.id}:stop`, group: 'plan', name: t('{whose}计划止损', { whose }), text: text(plan.stop_price!), price: stop })
    const target = height(plan.target_price)
    if (target !== null) levels.push({ id: `plan:${plan.id}:target`, group: 'plan', name: t('{whose}计划目标', { whose }), text: text(plan.target_price!), price: target })
  }
  for (const rule of rules) {
    if (!rule.enabled || (rule.kind !== 'stop_loss' && rule.kind !== 'target_price')) continue
    if (/^plan:/.test(rule.source) && plans.some((plan) => rule.source === `plan:${plan.id}`)) continue
    const price = height(rule.threshold)
    if (price !== null) levels.push({ id: `alert:${rule.id}`, group: 'alert', name: t('提醒'), text: conditionText(rule), price })
  }
  return levels
}
