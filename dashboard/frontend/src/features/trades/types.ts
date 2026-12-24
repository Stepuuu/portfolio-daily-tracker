// The trade review contract: `GET /api/trades/summary` (every stock, CNY) and `GET /api/trades/review`
// (one stock, its own currency), backend/api/trades.py. One fictional answer of each is in
// tests/fixtures/trades.json.
//
// Every figure is a decimal string; null means it could not be worked out, never zero. "Untouched" is the
// result had the shares held at the start simply been kept. A positive effect means the trade helped so far.
import type { Market } from '@/features/today/types'

export type { Market }

export type TradeRange = '3m' | '6m' | 'ytd' | '1y' | 'all'

export interface TradeTotals {
  /** untouched_cny + effect_cny + dividends_cny. */
  actual_cny: string | null
  untouched_cny: string | null
  /** buys_effect_cny + sells_effect_cny. */
  effect_cny: string | null
  buys_effect_cny: string | null
  sells_effect_cny: string | null
  /** What the shares held at the start were due; the rest of a dividend is in the effect of the trades it came from. */
  dividends_cny: string | null
  trades: number
  sells: number
  /** Trades of the compared stocks read from the difference between two daily snapshots, not from the ledger. */
  estimated_trades: number
  /** thin: fewer than 10 trades of compared stocks. */
  sample: 'thin' | 'ok'
  reason: string | null
}

/** One stock. Its four CNY figures are null, with `withheld_reason`, when the comparison is not safe. */
export interface TradeRow {
  ticker: string
  name: string
  currency: string
  market: Market
  still_held: boolean
  buys: number
  sells: number
  actual_cny: string | null
  untouched_cny: string | null
  effect_cny: string | null
  /** The dividends of the shares held at the start: actual_cny = untouched_cny + effect_cny + dividends_cny. */
  dividends_cny: string | null
  estimated: boolean
  /** Why it is an estimate: "2 笔成交按每日快照估算". */
  estimated_reason?: string | null
  /** The Chinese text of `estimated_reason`, sent with an English answer: rules that read the text read this. */
  estimated_reason_original?: string
  /** The same with the days, the times of the quotes and the quantities; an older server leaves it out. */
  estimated_detail?: string | null
  withheld_reason: string | null
}

/** One sale, in the stock's currency except `effect` (CNY). */
export interface SellRow {
  /** null for a sale read from snapshots. */
  event_id: string | null
  date: string
  account: string
  ticker: string
  name: string
  currency: string
  quantity: string
  price: string
  cost_price: string | null
  fee: string | null
  realized: string | null
  effect: string | null
  estimated: boolean
}

/** Sales booked in the ledger only, never added up across currencies. */
export interface RealizedTotals {
  amount: string
  sells: number
  wins: number
  avg_gain: string | null
  avg_loss: string | null
  payoff: string | null
}

export interface TradeSummaryPayload {
  from: string | null
  to: string | null
  /** The ledger's first day: trades before it are estimates. */
  ledger_from: string | null
  /** The first day with a holdings snapshot. */
  history_from: string | null
  /** When the prices of "now" were quoted. */
  price_time: string | null
  /** Every account on record, whichever is asked about. */
  accounts?: string[]
  /** The sum over the stocks that are not withheld. */
  total: TradeTotals
  rows: TradeRow[]
  /** Stocks left out of `total`. */
  withheld: number
  sells: SellRow[]
  realized: Record<string, RealizedTotals>
  reason: string | null
}

export interface ReviewPoint {
  date: string
  close: string
  quantity: string
  actual_pnl: string
  /** Had no share been sold. */
  kept_pnl: string | null
  /** The same money in the market's index. */
  index_pnl: string | null
}

/**
 * Without `?account=` the trades of all accounts are listed together. A sale is matched with later purchases of
 * the same account only (a purchase in another account is a purchase, not a buy-back); the figures of the accounts
 * are then added up.
 */
export interface ReviewTrade {
  event_id: string | null
  date: string
  account: string
  side: 'buy' | 'sell'
  quantity: string
  price: string
  fee: string | null
  estimated: boolean
  /** Sales: the shares bought again later, at their average price. */
  bought_back: { quantity: string; price: string; effect: string } | null
  /** Sales: the shares not bought again, against the latest close. */
  not_bought_back: { quantity: string; effect: string } | null
  effect: string | null
  reason: string | null
  /** Where an estimated trade comes from; `reason` is the same text unless there is more to say. */
  estimated_reason?: string | null
  /** The Chinese text of `estimated_reason`, sent with an English answer: rules that read the text read this. */
  estimated_reason_original?: string
  /** Sales: the average cost before it, and what it realised by that cost. */
  cost_price?: string | null
  realized?: string | null
}

export interface ReviewCaveat {
  code: string
  level: 'info' | 'warn'
  text: string
}

export interface TradeReviewPayload {
  ticker: string
  name: string
  currency: string
  /** The first buy or the first day held; `start_reason` says which. */
  from: string | null
  start_reason: string | null
  to: string | null
  source: string | null
  /** Invented prices (demo mode). */
  demo: boolean
  fetched_at: string | null
  points: ReviewPoint[]
  trades: ReviewTrade[]
  summary: {
    actual_pnl: string | null
    kept_pnl: string | null
    /** actual_pnl - kept_pnl. */
    sell_effect: string | null
    index_pnl: string | null
    fees: string | null
    dividends: string | null
    /** The ledger's sales only, by average cost. */
    realized?: string | null
  }
  index: { ticker: string; name: string } | null
  caveats: ReviewCaveat[]
  /** Why the comparison is withheld; trades and realised figures may still be there. */
  reason: string | null
}
