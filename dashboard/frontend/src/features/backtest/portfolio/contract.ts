// The API of several stocks in one account, under /api/backtest/portfolios: the one description of it for both sides (schema 1).
// One example per route: pages/dev/backtestPortfolioExamples.ts, exported as tests/fixtures/backtestPortfolio.json.
// Units, signs, null and words for people as in ../contract.ts. Money is in home money, the currency of the account (`home`), but for the
// figures of a fill that say otherwise. `ticker` is the canonical one ('SHA:600519'), and the key wherever something is kept by stock.
// A refusal is what every backtest route answers: 4xx with {detail, errors: [{field, message}]}; field as in the body ('stocks', 'capital', 'schedule').
import type { CoreRow, CostModel, Day, Money, Note, Price, Ratio, RunResult3, Setting, Shares, Time, Trust } from '../contract.ts'

/** CN: the mainland, HK, US. Commission, its minimum and the tax on dividends belong to a market. */
export type Place = 'CN' | 'HK' | 'US'

// ---- the request --------------------------------------------------------------------------------------------------------------
export type PortfolioMethod =
  /** 各买一样多 (no weights) and 固定比例 (typed ones): the same method. */
  | { kind: 'fixed' }
  /** 涨得最多的几只: 1/`count` each for the best by growth over `lookback` sessions; a free place stays cash. */
  | { kind: 'top'; count: number; lookback: number; skip_falling: boolean }
  /** 各自在均线上才拿: a place of 1/n each, filled while the close is above the average of `days` sessions. */
  | { kind: 'above'; days: number }
  | { kind: 'score'; count: number; lookback: number; trend: number; momentum: number; volatility: number; drawdown: number; cap: number; exposure: number; skip_falling: boolean }
  | { kind: 'code'; source: string; params?: Record<string, number>; lookback?: number; name?: string }
export interface PortfolioSchedule {
  /** The evenings of decision; 'once': the base day only. 'day' uses a band for fixed shares, every session for custom methods. */
  every: 'day' | 'week' | 'month' | 'quarter' | 'once'
  /** 0.05: decide when a stock is more than 5 points away from its weight. null, 0 or left out: no band. */
  band?: Ratio | null
}
/** null or left out: what is usual in that market, as for one stock. */
export interface MarketCosts { commission_buy?: Ratio | null; commission_sell?: Ratio | null; min_commission?: Money | null; dividend_tax?: 'rule' | 'none' | Ratio | null }
export interface PortfolioCosts {
  /** Left out: 'fixed', as everywhere. The page always sends one. */
  cost_model?: CostModel; cost_times?: number
  /** Taken off every amount that is exchanged. */
  exchange_cost?: Ratio
  by_market?: Partial<Record<Place, MarketCosts>>
}
/** POST /runs and POST /preflight. Unknown fields are refused. Everything but `stocks` and `method` may be left out. */
export interface PortfolioBody {
  /** 2 to 50 different ones. `weight` null for all: equal parts; for some only: refused. Together at most 1, the rest stays cash. */
  stocks: { ticker: string; weight?: Ratio | null }[]
  method: PortfolioMethod
  schedule?: PortfolioSchedule
  period?: '1y' | '3y' | '5y' | '10y' | 'custom'; start_date?: Day | null; end_date?: Day | null
  /** null: worked out, 100,000 at least: every part pays for two of the dearest lots, and 买入后不动 can spend its parts. */
  capital?: Money | null
  costs?: PortfolioCosts
  /** 0.1: a held stock that is off by less than a tenth of its target is left alone. Not used with a band. */
  leave_small?: Ratio
  /** 'auto': the index of the market with most stocks; 'none'; or an index. */
  benchmark?: string
}

/** A note or an error, and the one change that would settle it. `tickers`: the stocks it is about; the page offers to take them off the list. */
export interface PortfolioNote { id: string; status: Note['status']; text: string; tickers: string[]; fix: PortfolioFix | null }
export interface PortfolioFix { label: string; set: Partial<PortfolioBody> }

/** POST /preflight: reads only what is stored. */
export interface PortfolioPreflight {
  /** false: a note is `bad`; the run would end without a result. */
  ready: boolean
  home: string; capital: Money
  /** Nobody typed one. */
  capital_auto: boolean
  /** The base day: the evening of the first decision. null while no stock of the list is stored. */
  first_decision: Day | null
  /** In the order of the list. */
  stocks: {
    ticker: string; name: string | null; currency: string
    /** ready: stored up to the end of the period. stale: it ends before that, a run fetches the rest. missing: nothing is stored, and the five below are null. */
    state: 'ready' | 'stale' | 'missing'
    first: Day | null; last: Day | null
    /** The dearest lot of the period and its day, and what the stock gets of the capital. `part_money` is known without prices too. */
    lot_money: Money | null; lot_day: Day | null; part_money: Money
  }[]
  notes: PortfolioNote[]
}

/** POST /runs answers 202 with this. */
export interface PortfolioStarted { id: string; status: PortfolioStatus; poll: string }
export type PortfolioStatus = 'queued' | 'running' | 'completed' | 'failed' | 'cancelled'

/** GET /runs/{id}, polled while it is queued or running; POST /runs/{id}/cancel answers it too. Everything is done before `completed`. */
export interface PortfolioSnapshot {
  id: string; status: PortfolioStatus
  /** '五只股票 · 涨得最多的 2 只 · 近 5 年', as in the list and in the result. */
  title: string
  /** One short sentence: '正在下载行情：第 5 只，一共 12 只'; null when it is over. */
  stage_text: string | null
  /** Of the present stage; null when it has nothing to count. */
  progress: { done: number; total: number } | null
  error: { status: number; message: string; code: 'data' | 'lot' | 'settings' | 'rates' | 'internal'; tickers: string[]; fix: PortfolioFix | null } | null
  /** The body it was asked with, fields that were left out left out. */
  request: PortfolioBody
  /** null until `completed`. */
  result: PortfolioResult | null
}
/** GET /runs: the last 50, newest first. */
export interface PortfolioList {
  runs: {
    id: string; created_at: Time; status: PortfolioStatus
    /** '五只股票 · 涨得最多的 2 只 · 近 5 年', and what tells two of the same title apart: '每周末调仓 · 本金 ¥300,000' (the capital only when somebody typed it). */
    title: string; about: string
    total_return: Ratio | null; verdict: Trust['verdict'] | null
  }[]
}
/** DELETE /runs/{id} */
export interface PortfolioDeleted { id: string; deleted: true }

// ---- the result ---------------------------------------------------------------------------------------------------------------
export interface PortfolioResult {
  schema: 1
  code_check?: { logs: string[]; dropped: number; checked: number } | null
  id: string; created_at: Time; engine_version: string
  title: string
  home: string
  /** The stocks have several currencies: exchange plays a part. */
  mixed: boolean
  /** Checks: data, books, rules (the second program), lookahead, repeat, tries. None is still running. */
  trust: Trust
  /** The sentences under the verdict, in this order; none when nothing was bought. */
  honest: string[]
  /** `strategy` and `hold` have no closed trades and no win rate; the lines without an account have no costs either. hold: `usable` false when too
   *  little of the parts could be bought; then `note` says why and everything is compared with `stock`. */
  core: {
    strategy: CoreRow
    hold: CoreRow & { usable: boolean; note: string | null }
    stock: CoreRow; same_exposure: CoreRow | null; index: CoreRow | null
  }
  series: PortfolioSeries
  /** In the order of the list. The sum of `earned` is final value - capital, to the cent. */
  stocks: PortfolioStock[]
  /** Every decision, oldest first. */
  rebalances: Rebalance[]
  /** In the order they were booked. */
  fills: PortfolioFill[]
  /** One row per order that did not fill in full at its first try, oldest first. */
  blocked: BlockedOrder[]
  costs: {
    /** Largest first, only parts that are not 0. slippage: with the model 'fixed', in place of spread and impact. dividend_tax: with what is withheld
     *  abroad. exchange: of fills and of dividends. */
    parts: { key: 'commission' | 'stamp_duty' | 'other_fees' | 'spread' | 'impact' | 'slippage' | 'dividend_tax' | 'exchange'; label: string; amount: Money }[]
    total: Money
    /** total / capital */
    share: Ratio
  }
  /** What the method would hold if it decided on the last evening of the data, whatever day that is. */
  now: {
    unchanged?: boolean
    day: Day
    /** The next evening of decision by the calendar; null: none is known (every 'once', or a band alone). */
    next: Day | null
    /** Only what is above 0. */
    weights: Record<string, Ratio>
    /** The period ends with the data, not on a typed day: the tab 现在该拿什么 is shown. */
    open_end: boolean
  }
  /** `trades`: fills of that year. */
  yearly: RunResult3['yearly']
  drawdowns: RunResult3['drawdowns']
  settings: Setting[]
  /** Sentences that belong to the result: exchange, a stock that listed later, the end that is not a sale. */
  notes: { id: string; text: string; ticker?: string }[]
}

/** One entry per day in every array: every day on which a market of the list was open. dates[0] is the base day, on which every line is `capital`. */
export interface PortfolioSeries {
  dates: Day[]; capital: Money
  equity: Money[]
  hold: Money[]; stock: Money[]; same_exposure: Money[] | null
  /** In home money. */
  index: Money[] | null
  /** Of the equity. */
  drawdown: Ratio[]
  /** Shares' value / net value. */
  position: Ratio[]
}

export interface PortfolioStock {
  ticker: string; name: string; currency: string
  /** What it made or lost: price, rates, dividends, less everything it cost. */
  earned: Money
  /** Its part of the account: on average after the base day, on the last evening, and as the last decision wanted it. */
  average: Ratio; weight: Ratio; target: Ratio
  /** Everything: fees, both costs, taxes on dividends, exchange. `fees` (commission, levies, stamp duty) and `exchange` are in it. */
  costs: Money; fees: Money; exchange: Money
  /** One sentence about this stock (it listed later, it has no prices any more), or null. */
  note: string | null
}

/** fees_unpaid: a sale that brings less than its fees, while there is no cash for the difference. */
export type BlockedReason = 'limit_down' | 'limit_up' | 'suspended' | 'cash_waiting' | 'cash' | 'lot_too_dear' | 'volume' | 'not_listed' | 'fees_unpaid'
export interface Rebalance {
  /** The evening of the decision, and the day of its last fill; null: nothing was traded. */
  date: Day; done_on: Day | null
  /** Of the account that evening. */
  value: Money
  /** Purchases and sales together, and everything they cost. */
  traded: Money; costs: Money
  /** 离目标还差: the sum over the stocks of the money between the part each was meant to have and `after`, at the prices of the evening, / value. Whole lots
   *  leave a little; a stock of which no lot was paid counts with its whole part. */
  off: Ratio
  /** The stocks that were held or wanted, in the order of the list. In shares; `after`: at the close of `done_on` (nothing traded: = before).
   *  reason: why `after` is not the target; left_alone: too little was missing to trade. text: the same in words. */
  rows: { ticker: string; target: Shares; before: Shares; after: Shares; reason: BlockedReason | 'left_alone' | null; text: string | null }[]
}
/** At the open of `date`. price, fees, spread_cost, impact_cost and dividend_tax in the currency of the stock, exchange in home money. */
export interface PortfolioFill {
  date: Day
  /** The evening of its decision. */
  decided: Day
  ticker: string; side: 'buy' | 'sell'; shares: Shares
  price: Price
  /** By name: commission, stamp_duty, transfer_fee ... */
  fees: Record<string, Money>
  /** 0 with the cost models 'fixed' and 'none'. */
  spread_cost: Money; impact_cost: Money
  dividend_tax: Money
  /** Home money for one unit of the stock's currency that day; 1 for the home currency. */
  rate: number
  exchange: Money
}
export interface BlockedOrder {
  /** The first day it did not fill in full; an order that never was (lot_too_dear, not_listed): the evening of the decision. */
  date: Day
  ticker: string; side: 'buy' | 'sell'
  /** What was wanted. lot_too_dear: one lot; not_listed: 0. */
  shares: Shares
  /** Of that day, and the same in words: '跌停，卖不掉'. */
  reason: BlockedReason; text: string
  /** What became of it, in words: '9 月 5 日卖掉了。' */
  ended: string
}

// ---- 现在该拿什么 ---------------------------------------------------------------------------------------------------------------
/** POST /runs/{id}/now. Nothing of it is kept. `held`: his shares, also of stocks outside the list; `money`: 另外投入, in home money. */
export interface NowBody { held: Record<string, Shares>; money: Money | null }
export interface NowAnswer {
  day: Day; next: Day | null
  /** His shares of the list at the last close, and `money`. */
  total: Money
  /** Every stock of the list, in its order. */
  rows: {
    ticker: string; name: string
    held: Shares; worth: Money
    target: Shares; target_worth: Money
    /** Shares to buy, below 0: to sell; in valid lots, so 0 too when what is missing makes no lot. */
    change: Shares; change_worth: Money
    /** Nothing is traded whatever the target: off by less than `leave_small`, everything inside the band, no price today (it cannot be traded), or a method
     *  that bought once and leaves it. */
    leave: boolean
    /** Nothing to do and nothing to know: the page folds these. */
    quiet: boolean
    /** '现在 100 股，该拿 300 股：买 200 股，约 ¥3,000' */
    text: string
  }[]
  /** The run has a band and no stock is outside of it. */
  inside_band: boolean
  /** Bars were stored after the run was made: the page offers to test again. */
  newer_bars: boolean
  /** The run had more money and held a stock of which his part pays no lot: why his own result would be another one, and his money in two figures for a run
   *  with it. The page offers it; only a click puts the figure into a request. */
  own: { capital: Money; text: string } | null
  /** The other sentences, in the order they stand. */
  texts: string[]
}
