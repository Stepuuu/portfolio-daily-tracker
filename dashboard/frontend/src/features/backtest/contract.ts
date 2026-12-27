// The backtest API, schema 3: the one description of it for both sides. SERVICE returns these shapes, the pages know no others.
// One example per route: pages/dev/backtest3Examples.ts, exported as tests/fixtures/backtest3.json.
// Units, for every field. Ratio: a fraction (0.1823 = 18.23 %), 6 places. Money: the run's `currency`, 2 places. Price: as traded
// that day, 4 places. Shares: whole numbers. Day: 'YYYY-MM-DD', the exchange's date. Time: ISO 8601 with offset.
// The only percent numbers (8 = 8 %) are strategy parameters whose `unit` is '%', and the *_pct keys of a RuleSpec.
// null: no value; the reason is in the neighbouring `missing`, `text` or `reason`. Never 0, '' or NaN in its place. []: looked, found
// none. A field that is absent comes from an older server and reads as null.
// Signs: drawdown, depth, mae <= 0; mfe, fees, taxes, slippage, costs >= 0.
// Words for people (`title`, `text`, `label`, `message`, `hint`, `*_zh`) are the server's msg(...), so they arrive in the page's
// language. Names, notes, code and log lines the owner wrote are passed on unchanged. The page never shows a key or an id as text.
import type { HistoryRow, RunBody, RunResult, RunSnapshot } from './types.ts'

export type Day = string; export type Time = string
export type Ratio = number; export type Money = number; export type Price = number; export type Shares = number
/** running: still being checked. skipped: not checked, `text` says why. unknown: tried, could not tell. */
export type Status = 'ok' | 'warn' | 'bad' | 'unknown' | 'skipped' | 'running'
/** What a trade costs beside its fees. fixed: `slippage_pct`, inside the fill price. size: half the spread and the push of the order's own size, worked
 *  out from the days before; booked beside the price, which stays one that was traded. none: neither. Runs that name no model: fixed. */
export type CostModel = 'fixed' | 'size' | 'none'
/** real: traded prices with dividends and splits booked in the account. none: traded prices, events ignored ('' inside the engine). */
export type PriceMode = 'real' | 'qfq' | 'hfq' | 'none'

// ---- strategies ---------------------------------------------------------------------------------------------------------------
export interface Param {
  key: string; label: string; type: 'integer' | 'number' | 'boolean' | 'choice' | 'date'; unit: string | null
  default: number | string | boolean | null; min: number | null; max: number | null; step: number | null
  choices: { value: string; label: string }[] | null
}
export interface Problem {
  level: 'error' | 'warning'
  kind: 'syntax' | 'import' | 'name' | 'future' | 'load' | 'runtime' | 'order' | 'timeout' | 'memory' | 'refused' | 'rule'
  message: string; hint: string | null
  /** 1-based; end_column is the first column after the mark. null: the whole file. */
  line: number | null; column: number | null; end_column: number | null
  /** The day the strategy was on; null outside a run. */
  bar_date: Day | null
  /** Rules: JSON pointer of the wrong part, '/entry/all/0/right'. */
  path: string | null
  /** Innermost last; the owner's own file only. */
  frames: { line: number; name: string; text: string }[]
}
export type IndicatorId = 'close' | 'open' | 'high' | 'low' | 'volume' | 'amount' | 'sma' | 'ema' | 'rsi' | 'macd_dif' | 'macd_dea'
  | 'macd_hist' | 'boll_upper' | 'boll_mid' | 'boll_lower' | 'atr' | 'highest_close' | 'lowest_close' | 'highest' | 'lowest'
  | 'volume_sma' | 'change_pct' | 'volatility' | 'kdj_k' | 'kdj_d'
/** `period` for an indicator with one number, `args` for several (macd: fast, slow, signal; boll: period, width; kdj: n, k, d). */
export interface Operand { indicator: IndicatorId; period?: number; args?: Record<string, number>; offset?: number; times?: number }
export type Op = '>' | '<' | '>=' | '<=' | 'cross_above' | 'cross_below'
export interface Condition { rule: 'compare'; left: Operand; op: Op; right: Operand | number }
export type RuleNode = Condition | { all: RuleNode[] } | { any: RuleNode[] }
export interface RuleSpec {
  version: 2; name: string; entry: { rule: 'always' } | RuleNode; exits: RuleNode[]
  position_pct: number; stop_pct?: number; target_pct?: number; trailing_pct?: number
  max_hold_days?: number; cooldown_days?: number; entry_date?: Day
}
export interface LibraryItem {
  /** Preset: its id. Built-in example: 'sma_cross'. Own: 'custom:<file>', for a rule as well as for code; the server names the file
   *  (s_ and 8 hex digits, .py or .rule.json), because names may be Chinese. Existing files keep their ids. */
  id: string; kind: 'preset' | 'rule' | 'code'; builtin: boolean; name: string; summary: string
  params: Param[]
  /** Not null: it cannot run, and this is why. Listed all the same. */
  problem: Problem | null
  sha256: string | null; updated_at: Time | null; versions: number
  last_run: { run_id: string; ticker: string; total_return: Ratio | null; created_at: Time; name?: string | null; period?: string | null } | null
}
/** GET /strategies/library */
export interface Library {
  items: LibraryItem[]
  /** Own Python code. Rules need no switch: they are always editable except in the demo. */
  /** `rights`: what own code may do on this machine, for the place where it is written; null where none can run. */
  code: { allowed: boolean; reason: string | null; rights?: string | null }
  indicators: { id: IndicatorId; label: string; unit: 'price' | 'shares' | 'money' | 'percent' | 'index'
    args: { key: string; label: string; default: number; min: number; max: number }[] }[]
  /** What one can begin with (strategies/library.py `template_items`): as a rule when it can be one, and always as code. */
  templates?: StrategyTemplate[]
}
export interface StrategyTemplate { id: string; name: string; text: string; rule: RuleSpec | null; code: string }
export type SourceBody = { kind: 'code'; code: string } | { kind: 'rule'; rule: RuleSpec }
/** POST /strategies/check: nothing is saved. `load`: also load it in the child process (code only), about 0.7 s more. */
export type CheckBody = SourceBody & { load?: boolean }
export interface CheckAnswer {
  /** No problem of level error. */
  ok: boolean; problems: Problem[]
  /** null while it cannot be read. A rule's numbers are parameters too: key = JSON pointer ('/entry/right/period'). */
  params: Param[] | null
  /** A rule in one Chinese or English sentence, and as code that makes the same trades. */
  sentence: string | null; python: string | null
}
/** GET, POST, PUT /strategies/files[/{id}] */
export type StrategyFile = SourceBody & {
  id: string; name: string; sha256: string; updated_at: Time; params: Param[]; problem: Problem | null
  /** The last text that could not be saved, newer than the file. */
  draft: { source: SourceBody; problem: Problem; saved_at: Time } | null
}
export type NewFileBody = SourceBody & { name: string; note?: string }
/** base_sha256: the version the edit began from; another one on disk answers 409 {detail, current: StrategyFile}. */
export type SaveFileBody = SourceBody & { base_sha256: string; note?: string }
/** GET /strategies/files/{id}/versions, newest first; one version: GET .../versions/{sha256} answers a SourceBody. */
export interface FileVersions { items: { sha256: string; created_at: Time; note: string; runs: number }[] }

// ---- a run --------------------------------------------------------------------------------------------------------------------
/** POST /runs: exactly one of preset, strategy, code, rule. */
export interface RunBody3 extends Omit<RunBody, 'adjust' | 'period'> {
  code?: string; rule?: RuleSpec
  /* From RunBody, with more to say about them:
   * capital   Left out as long as the person typed none: the usual 100,000, or, when one lot costs more than that on any day of the period, the first of
   *           1, 2, 5 x 10^k that pays three lots at the dearest price. `settings` says which and why (default: true). A typed capital is never changed.
   * save      Left out: the service decides. Runs of presets, examples and saved files without changes are kept, one record per text, numbers, stock, period
   *           and settings (the newer takes the place of the older, unless that has a star or a note); runs of `code` and `rule` are not, POST /runs/{id}/save
   *           keeps one. false: never kept. true: kept in any case. */
  period?: '1y' | '3y' | '5y' | '10y' | 'custom'
  /** The file a draft belongs to, for its versions and for counting tries. */
  file_id?: string
  /** Left out: 'real', or 'qfq' for a strategy that remembers prices without following events (the settings say why). */
  adjust?: PriceMode
  /** 'rule': the A-share holding-period rule. A number: a flat Ratio (HK, US). */
  dividend_tax?: 'rule' | 'none' | Ratio
  reinvest_dividends?: boolean
  /** Rights issues: taken up as far as the cash allows, or left. */
  rights?: 'subscribe' | 'skip'
  /** Interest on idle cash. Left out: 0. 'market': the dated table of the currency. */
  cash_rate?: 'market' | Ratio
  fill?: 'next_open'
  /** Left out: 'fixed'. With 'size' a `slippage_pct` is refused, with 'none' it does not count. */
  cost_model?: CostModel
  /** 'size' only: all of it so many times; left out: 1. */
  cost_times?: number
  /** The run this one replaces on the page: its unfinished checks stop. */
  replaces?: string
  /** The search the setting comes from: the check `out_of_sample` then says what came out of its part that nothing was chosen on. */
  sweep_id?: string
}
export interface Setting {
  key: string; label: string; value: string | number | boolean | null
  /** As shown: '20 日', '¥500,000', '0.05%'. */
  text: string
  /** The person did not choose it. */
  default: boolean
  group: 'strategy' | 'period' | 'account' | 'cost' | 'price'
}
export interface Note { id: string; status: Status; text: string; fix: { label: string; set: Partial<RunBody3> } | null }
/** POST /runs/preflight, body as POST /runs. Reads only what is stored: no download, nothing written. 422 as POST /runs. */
export interface Preflight {
  ticker: string; name: string | null; currency: string
  /** false: a note is `bad`; the run would end without a result. */
  ready: boolean
  notes: Note[]
  lot: { shares: Shares; source: 'exchange' | 'rule' | 'assumed'; cost: Money | null; on: Day | null; suggested_capital: Money | null }
  data: { state: 'ready' | 'stale' | 'missing'; first: Day | null; last: Day | null }
  /** The close the first decision can be made on, and the first day it can be filled. */
  first_decision: Day | null; first_fill: Day | null; warmup_bars: number
  settings: Setting[]
}
export interface Trust {
  /** bad: any check bad. running: any running. warn: data, books, rules, lookahead or repeat is warn or unknown. ok: the rest. skipped checks are counted in the text. */
  verdict: 'ok' | 'warn' | 'bad' | 'running'
  title: string; text: string
  /** That sentence without the number of checks. */
  reason?: string
  checks: { id: CheckId; status: Status; title: string; text: string; evidence: { date: Day | null; text: string }[]
    /** The one change that would settle it (real prices instead of 前复权), as a button. */
    fix?: Note['fix']; remark?: 'calendar' | 'typed_days' | 'many_tries' | 'rounding' | 'partly' }[]
}
export type CheckId = 'data' | 'books' | 'rules' | 'lookahead' | 'repeat' | 'sample' | 'out_of_sample' | 'tries'
export interface CoreRow {
  label: string
  total_return: Ratio | null; annualized_return: Ratio | null; max_drawdown: Ratio | null; volatility: Ratio | null
  sharpe: number | null; sharpe_low: number | null; sharpe_high: number | null
  /** Mean over the days of shares' value / net value. */
  exposure: Ratio | null
  closed_trades: number | null; win_rate: Ratio | null; win_low: Ratio | null; win_high: Ratio | null
  /** Commission, levies, stamp duty. Taxes on dividends are in costs.dividend_tax. */
  fees: Money | null; slippage: Money | null; dividends: Money | null; final_value: Money | null
  /** Everything it cost: fees + slippage + tax on dividends. The strategy's is costs.total, and costs.text names the parts. */
  costs?: Money | null
  /** Why a field above is null, by its name. */
  missing: Record<string, string>
}
/**
 * One entry per session in every array, all as long as `dates`. dates[window] is the first day an order can be filled;
 * dates[window - 1] is the base: equity = hold = same_exposure = index = capital there, and null before it. window = 0 only when no
 * earlier close exists; then equity[0] is already a day's result. The page divides by `capital`, never by the first value it finds.
 * The last entry of equity and hold is final_value: what is still held is valued as if it were sold at the last close, less the fees and the tax of that sale.
 * So the end of a line and the figure in the table are one number; `end_note` says it when something was still held.
 */
export interface Series {
  dates: Day[]; window: number; capital: Money
  /** As traded; null on a halt. The page shows 前复权 as price * factor[i] / factor[last]. */
  open: (Price | null)[]; high: (Price | null)[]; low: (Price | null)[]; close: (Price | null)[]
  /** Shares traded that day, never restated. */
  volume: (number | null)[]
  /** Growth factor F, 1 on dates[0], 8 places: the product of 1 / price_factor of the events. */
  factor: number[]
  /** S, 1 on dates[0], 8 places: the product of 1 + share_ratio of the events. A volume seen from day t is volume[i] * S[t] / S[i]. */
  share_factor: number[]
  equity: (Money | null)[]; hold: (Money | null)[]; same_exposure: (Money | null)[] | null
  /** The index scaled to `capital` at the base; null on a day it was closed. */
  index: (Money | null)[] | null
  drawdown: (Ratio | null)[]; hold_drawdown: (Ratio | null)[]
  /** Shares' value / net value at the close. */
  position: (Ratio | null)[]
  /** At most 8. scale 'price': in that day's traded price, drawn with the same factor as the candles; 'none': drawn as it is. */
  indicators: { key: string; label: string; pane: 'price' | 'own'; group: string; scale: 'price' | 'none'; values: (number | null)[] }[]
  indicators_dropped: number
  /** One sentence for the chart when shares were held to the end: what selling them would cost is already taken off. null: nothing was held. */
  end_note?: string | null
}
export interface RunEvent {
  date: Day; kind: 'cash' | 'bonus' | 'split' | 'rights' | 'in_kind' | 'spin_off' | 'unpaid'; text: string
  /** price_factor: what the event left of the close before for a holder, below 1 for a dividend or a split; prices are multiplied by it.
   *  reference_factor: the exchange's reference price of that day / the close before, from which the limits are counted; the same in most cases. */
  cash_per_share: number; share_ratio: number; price_factor: number; reference_factor?: number
  /** A spin-off: the company, or companies, that were handed out, by the table of the companies' notices; null when it does not know. */
  child?: string | null
  /** What the account got; 0 when nothing was held. */
  shares_held: Shares; received: Money; shares_added: Shares; paid_on: Day | null
}
export type ExitReason = 'signal' | 'stop' | 'target' | 'trailing' | 'max_hold' | 'end_mark'
/**
 * A round trip from flat to flat. Quantities differ when shares were split or given in between.
 * cost = purchases + purchase fees + rights paid. pnl = sales - sale fees + dividends (paid-out fractions with them) - dividend_tax - cost.
 * return = pnl / cost. capital + sum(pnl) + costs.interest = final_value, within 0.02: the page prints this sum.
 * With the cost model 'size' spread_cost and impact_cost are taken off like fees (`cost` has those of the purchases, `pnl` all), but `fees` is without them.
 */
export interface Trade {
  no: number; signal_date: Day | null
  /** The first purchase; buy_price is the average of all purchases, buy_quantity their sum. */
  buy_date: Day; buy_price: Price; buy_quantity: Shares
  /** The last sale, average and sum alike. Open at the end: sell_date null, and what is left is valued at the last close, less what selling it would cost. */
  sell_date: Day | null; sell_price: Price; sell_quantity: Shares; open: boolean
  /** Purchases and sales of the trip; 2 for one of each. */
  fills: number
  /** Sessions from the buy day to the sell day (same day: 0). */
  days: number
  cost: Money; pnl: Money; return: Ratio
  /** Cash from events, before tax: dividends and paid-out fractions. fees: every fee of both sides; open: with those a sale at the last close would pay. */
  dividends: Money; dividend_tax: Money; fees: Money
  /** Already inside the two prices; never subtract it again. Cost model 'size': spread_cost + impact_cost, and the prices are those of the market. */
  slippage: Money
  /** Cost model 'size' only: 点差 and 冲击 of all fills of the trip. */
  spread_cost?: Money; impact_cost?: Money
  /** Worst and best price while held against the buy price, restated over events. */
  mae: Ratio | null; mfe: Ratio | null
  /** The daily bar cannot tell which came first. */
  ambiguous: boolean
  exit_reason: ExitReason; exit_reason_zh: string
  /** Sum of pnl of the closed trades so far; null on an open one. */
  running_total: Money | null
}
export interface Costs {
  commission: Money; stamp_duty: Money; other_fees: Money; dividend_tax: Money; slippage: Money; total: Money
  dividends: Money; interest: Money
  /** total / profit before costs; null when there was none. */
  share_of_gross: Ratio | null
  /** The run made again with other costs, this run itself among them, ascending. fixed: 0, 1, 2 and 3 times its rate, the run itself is 1. size: 0, 0.5, 1
   *  and 2 times the estimate; the run itself is the one equal to its `cost_times`. Filled by the later checks; null until then. */
  by_slippage: { times: number; total_return: Ratio }[] | null
  /** Slippage per side at which it only equals holding; null: behind already at 0, or another cost model than 'fixed'. */
  break_even_slippage: Ratio | null
  /** The same in words, also why there is no such slippage; null or left out: nothing to compare with, or not worked out yet. Cost model 'size': from
   *  which capital on it only equals holding. */
  break_even_text?: string | null
  /** What `total` is made of, largest first, only parts that are not 0; they add up to it to the cent. */
  parts?: { key: 'commission' | 'stamp_duty' | 'other_fees' | 'slippage' | 'spread' | 'impact' | 'dividend_tax'; label: string; amount: Money }[] | null
  /** The same as one sentence, for the tooltip of the total. */
  text?: string | null
  /** What the slippage came to: a share of the money really traded, and the sentence that says it beside the setting. */
  slippage_paid?: Ratio | null; slippage_text?: string | null
  /** Cost model 'size': the sentences under the table, when there is something to say (an order above 1 % of a usual day, what stops really get). */
  notes?: string[] | null
}
export interface Robust {
  random_entry: { draws: number; percentile: Ratio; median_return: Ratio } | null
  /** `dsr`: the chance to beat the same exposure, less what luck explains after `tries` settings; `other_stocks`: how many more stocks the same search was on. */
  psr: Ratio | null; dsr: Ratio | null; tries: number; other_stocks?: number; min_years: number | null
  missing: Record<string, string>
}
/** GET /runs/{id}?view=page: RunResult without the tables that `series` repeats. */
export interface RunResult3 extends Omit<RunResult, 'equity' | 'prices' | 'benchmark'> {
  schema: 3; price_mode: PriceMode; currency: string
  /** 'legacy': made on vendor-adjusted prices or before the referee. Missing parts are null. */
  era: 'current' | 'legacy'
  settings: Setting[]; trust: Trust
  /** q-rules: `hold` puts the whole capital in on the first day it can and says when that did not succeed (usable false, note); `stock` is the stock by
   *  itself, dividends reinvested, no costs. Where the account could not be filled, `stock` is what everything is compared with. */
  core: { strategy: CoreRow; hold: (CoreRow & { usable?: boolean; note?: string | null }) | null; stock?: CoreRow | null; same_exposure: CoreRow | null; index: CoreRow | null }
  series: Series; events: RunEvent[]; trades: Trade[]
  trade_stats: {
    average: Ratio | null; median: Ratio | null; average_win: Ratio | null; average_loss: Ratio | null
    payoff: number | null; profit_factor: number | null; average_days: number | null
    /** Total return of the run without its best 1 and best 3 trades. */
    without_best_1: Ratio | null; without_best_3: Ratio | null
    bins: { from: Ratio; to: Ratio; count: number }[]
  }
  yearly: { year: number; partial: boolean; strategy: Ratio | null; hold: Ratio | null; index: Ratio | null; max_drawdown: Ratio | null; trades: number }[]
  /** The five deepest; recovered null: not yet. */
  drawdowns: { peak: Day; trough: Day; recovered: Day | null; depth: Ratio; days_down: number; days_back: number | null }[]
  /** 252 sessions, one point per week; null under a year. */
  rolling: { dates: Day[]; strategy: Ratio[]; hold: Ratio[]; sharpe: (number | null)[] } | null
  costs: Costs; robust: Robust | null
  /** What the strategy wrote, oldest first, at most 2,000. */
  logs: LogLine[]; logs_dropped: number
  /** Rules only: on how many days each condition was true, every one in the order of the rule (买入条件 1…, 卖出条件 1…). */
  conditions: { label: string; true_days: number; days: number }[]
  source: SourceBody | null; file_id: string | null; source_sha256: string | null
  /** What the last close decided for the session after it, from the orders that were still open; null: nothing. */
  next_order?: { day: Day; side: 'buy' | 'sell' | 'both'; text: string } | null
}
export interface LogLine { date: Day | null; level: 'info' | 'warn'; text: string; line: number | null }
/** GET /runs/{id}. A failed run has no result: what is known about the failure is here. */
export interface RunSnapshot3 extends Omit<RunSnapshot, 'result' | 'error'> {
  result: RunResult3 | null
  error: { status: number; message: string; code: 'strategy' | 'data' | 'lot' | 'settings' | 'timeout' | 'memory' | 'internal'; fix: Note['fix'] } | null
  problem: Problem | null
  /** What a FAILED run wrote before, and how many more lines there were. Of a completed one they are in `result` alone. */
  logs: LogLine[]; logs_dropped?: number
  /** After `completed`: the repeat, the look-ahead dates, slippage and random entries, in this order. null: nothing left to check. */
  checks: { state: 'waiting' | 'running' | 'done' | 'stopped'; done: number; total: number } | null
  /** 收藏; null: not a saved run. */
  starred?: boolean | null
  /** The stored bars of its period are no longer those it was made with; null or absent: they are, or nobody can tell. */
  data_changed?: { days: number | null; dates: Day[] } | null
  /** The body it was asked with, fields that were left out left out: what the bar is filled from when a run failed. null: read from the records. */
  request?: RunBody3 | null
  /** What it is doing, one short sentence without the stage twice: '下载行情，第一次要 5 到 20 秒'. null when it is over. */
  stage_text?: string | null
  /** q-store: it should have been kept and was not, one sentence why; the button beside it is POST /runs/{id}/save. null: nothing to say. */
  save_note?: string | null
}
/* q-store: a kept run whose checks were cut short has checks.state 'stopped'. POST /runs/{id}/checks (no body) makes them up: 202 with the
   snapshot (without result), then GET /runs/{id}/trust is polled as after a fresh run; 409 with a sentence when it cannot be done. */
/** GET /runs/{id}/trust, polled while checks.state is waiting or running. */
export interface TrustAnswer { checks: RunSnapshot3['checks']; trust: Trust; costs: Costs; robust: Robust | null }

// ---- data ---------------------------------------------------------------------------------------------------------------------
export interface DataCheck { id: 'sessions' | 'moves' | 'events' | 'second_source' | 'half_days' | 'scale' | 'fresh' | 'imported' | 'demo'
  status: Status; title: string; text: string; count: number; dates: Day[]
  /** events: every remark, those about something that is not counted (or that nobody knows) first. */
  notes?: { date: Day | null; text: string; kind: 'missing' | 'remark' }[]
  /** moves: every day the check names. `can_confirm`: the day makes the check bad and he may say that the price really moved so; `confirmed`: he did. */
  days?: { date: Day; change: Ratio; confirmed: boolean; can_confirm: boolean }[] }
/** GET /data/catalog */
export interface Catalog {
  /** false in the demo: made-up bars, nothing stored. */
  kept: boolean
  items: { ticker: string; name: string | null; market: 'CN' | 'HK' | 'US'; kind: 'stock' | 'etf' | 'index'
    first: Day; last: Day; bars: number; expected: number | null; missing: number | null; up_to_date: boolean | null
    /** `events` is null when nobody was asked for dividends and splits yet: they are unknown, not none. */
    status: Status; problems: number; events: number | null; source: string; fetched_at: Time | null; runs: number
    /** what to say beside a neutral status (还没有问过分红, 只核对了一部分, 价格只有一处来源); null when `status` says it. `unasked`: dividends were not asked for,
     *  or not for all of the stored days. `keep`: he chose his own prices, "all" leaves the stock out. */
    word?: string | null; unasked?: boolean; keep?: 'import' | null
    /** Sessions without a trade at two sources: the instrument was halted. They are not in `missing` and not in `gaps`. */
    halted?: number | null
    /** Missing stretches for the coverage bar, longest first, at most 20. */
    gaps: { from: Day; to: Day; days: number }[]
    /** q-store: the owner has to choose between his own prices and the downloaded ones (DataQuality.imported). */
    choose?: boolean }[]
  /** Series that earlier versions stored under another meaning; nothing reads them. DELETE /data/old[?ticker=] answers { deleted_rows }.
   *  q-store: `stored`: the instrument was downloaded again since, only its old rows are left. */
  old?: { ticker: string; name: string | null; first: Day; last: Day; rows: number; stored?: boolean }[]
  /** q-store: the line above the list, null without old series. `again`: how many have to be downloaded again (POST /data/update
   *  {"tickers": "old"}; "all" takes them too); `rows`: what DELETE /data/old takes away. */
  old_note?: { text: string; again: number; rows: number } | null
  /** The line for the `count` stocks with `unasked`; its button is POST /data/update {"tickers": "unasked"}. */
  unasked_note?: { text: string; count: number } | null
}
/**
 * GET /data/series/{ticker}?start=&end=&lines= : stored bars only (default: the last 10 years; at most 6,600 bars). None stored: `dates` is [].
 * `lines`: indicators to draw, 'sma:20,boll:20:2,rsi:14' (sma, ema, boll, highest, lowest, macd, rsi, kdj, atr, volume_sma with the numbers of
 * Library.indicators; at most 5). They are worked out on all stored bars, as a strategy sees them on each day.
 */
export interface DataSeries extends Pick<Series, 'dates' | 'open' | 'high' | 'low' | 'close' | 'volume' | 'factor' | 'share_factor'> {
  ticker: string; name: string | null; currency: string; stored: { first: Day; last: Day } | null
  events: Omit<RunEvent, 'shares_held' | 'received' | 'shares_added'>[]
  source: string | null; provisional_last: boolean
  /** The `lines` asked for, as Series.indicators; [] without them. */
  indicators: Series['indicators']
  /** q-store: `dates` is [] because only an adjusted series the owner imported is stored; `note` says so in a sentence. */
  adjusted_only?: 'qfq' | 'hfq' | null; note?: string | null
  /** false: nobody was asked for the dividends and splits of all these days, so an empty `events` says nothing and `factor` lacks them. */
  events_known?: boolean
}
export type SpanKey = '1y' | '3y' | '5y' | '10y' | 'all'
/** GET /data/stats/{ticker}: what holding the stock was like, from stored bars, dividends included (factor), before costs. */
export interface DataStats {
  ticker: string; currency: string; last: Day | null
  /** Only the spans that the stored bars cover in full; 'all' always. `problem` of a row: a run over these days is refused, so its figures are null; the sentence says why. */
  spans: { key: SpanKey; start: Day; total_return: Ratio | null; annualized_return: Ratio | null; volatility: Ratio | null; max_drawdown: Ratio | null; sharpe: number | null
    dividends?: boolean; problem?: string | null }[]
  yearly: { year: number; partial: boolean; total_return: Ratio | null; max_drawdown: Ratio | null; dividends?: boolean; problem?: string | null }[]
  /** Cash per share with an ex-date in the last 365 days, and over the last close. Null when nobody was asked. */
  dividends_12m: number | null; dividend_yield: Ratio | null
  /** false: not every return here has its dividends in it (`dividends` of a row says which), so none may be called 含分红; `dividends_note` says why
   *  in a sentence. `notes`: sentences to stand above the figures (a money fund). */
  dividends?: boolean; dividends_note?: string | null; notes?: string[]
  /** Some of the stored days are refused by a run: the sentence above the figures. */
  problem?: string | null
}
/** GET /data/compare?tickers=a,b (2 to 6)&start=&end= : stored bars, dividends included; every line is 1 on the first common day. */
export interface DataCompare {
  dates: Day[]
  lines: { ticker: string; name: string | null; currency: string; values: (number | null)[]
    total_return: Ratio | null; annualized_return: Ratio | null; volatility: Ratio | null; max_drawdown: Ratio | null; dividends?: boolean
    /** A run over these days is refused: the figures are null, the line may be drawn. The sentence is among `warnings` too. */
    problem?: string | null }[]
  /** Correlation of daily returns on common days, in the order of `lines`; null under 60 common days. */
  correlation: (Ratio | null)[][]
  warnings: string[]
  /** No stored bars. */
  missing: string[]
}
/** GET /data/quality/{ticker} */
export interface DataQuality {
  ticker: string; status: Status; checked_at: Time | null; checks: DataCheck[]
  /** first, last: the days that both have; before and after them there is one source. */
  second_source: {
    name: string; days: number; first?: Day; last?: Day; same: Ratio; differences: { date: Day; field: string; ours: number; theirs: number }[]; more: number
    /** `days` were compared, of the `traded` ones; `lacking`: days the other source does not have. `partly`: less than three quarters, or some not asked for yet: no tick. */
    traded?: number; lacking?: number; partly?: boolean
  } | null
  /** q-store: the prices the owner imported, null without any. A download never overwrites them. `choose`: they and the downloaded ones do not
   *  belong together, and no run is made until he chooses: POST /data/imported {ticker, keep: 'import' | 'download'} answers
   *  { ticker, keep, job: UpdateJob | null }; 'download' deletes his rows and begins an update. `keep`: what he chose before. `can_keep`: false for
   *  adjusted prices that were called traded ones: only 'download' is offered. */
  imported?: { days: number; first: Day; last: Day; status: Status; text: string; keep: 'import' | null; choose: boolean; can_keep: boolean
    /** His volumes are lots where shares are meant (or the other way round): what they have to be multiplied by, in a sentence too. POST /data/imported/volume {ticker}. */
    volume?: { factor: number; text: string } | null
    /** Which of the two is the main button; null: nothing speaks for one. `other_stock`: more than nine tenths of the closes differ. */
    advice?: 'download' | 'import' | null; other_stock?: boolean } | null
}
/** GET /data/quotes?tickers= : every stock of the list in one answer. `change` and `year` have the dividends in them; `spark`: that year in at most 40 points, 1 where it begins. */
export interface DataQuote { last: Day; close: Price | null; change: Ratio | null; year: Ratio | null; spark: number[]; dividends?: boolean
  /** Why `year` (and `change`) is null: a run on these days is refused. */
  problem?: string | null }
/** POST /data/update {tickers: string[] | 'all' | 'old' | 'unasked', start?: Day, again?: true} answers 202 with this; GET /data/update/{id} the same, polled.
 *  q-store: `again`: the whole series anew, whatever is stored; imported rows stay. 'old': Catalog.old that is not stored yet.
 *  POST /data/update/{id}/cancel answers it too; GET /data/update: { job: UpdateJob | null }, the last one. */
export interface UpdateJob {
  id: string; status: 'running' | 'done' | 'cancelled'; done: number; total: number
  items: { ticker: string; status: 'waiting' | 'running' | 'done' | 'failed'; added: number; last: Day | null; message: string | null }[]
}

/** POST /data/look-csv (multipart `file`): what an import would read, with the names and encodings the import knows; nothing is stored. A file that
 *  is not taken is an answer too: `problem` says why, `errors` by line. `columns`: ours to the file's own name. `sample`: the newest days, volume in
 *  shares. `lots`: the column says lots of 100. `sorted`: the rows were not in the order of the days. */
export interface CsvLook {
  rows: number; first: Day | null; last: Day | null; columns: Record<string, string>; lots: boolean; sorted: boolean; ignored: string[]
  sample: (string | number)[][]; problem: string | null; errors: { line: number; message: string }[]
}

// ---- searches -----------------------------------------------------------------------------------------------------------------
/** POST /sweeps: exactly one of preset, strategy, code, rule. `grid`: keys of the strategy's `params`; at most 60 combinations, 6 stocks.
 *  An empty grid: one setting (`params`) on up to 30 stocks, each over the whole period (SweepStock.whole instead of rows). */
export interface SweepBody3 extends Pick<RunBody3, 'code' | 'rule' | 'file_id' | 'adjust' | 'dividend_tax' | 'reinvest_dividends' | 'cost_model' | 'cost_times'> {
  tickers: string[]; preset?: string; strategy?: string; params?: Record<string, unknown>; grid: Record<string, (number | string | boolean)[]>
  period: '1y' | '3y' | '5y' | '10y' | 'custom'; start_date?: Day; end_date?: Day
  train_ratio: number; metric: 'sharpe_ratio' | 'total_return' | 'calmar_ratio'; capital?: number; slippage_pct?: Ratio
}
/** In the answer of GET /sweeps/{id}, one per ticker beside its rows. */
export interface SweepVerdict {
  /** no_evidence: ahead, but as good a result comes up by luck too often. Only 'ahead' speaks for the setting. */
  code: 'ahead' | 'behind' | 'no_evidence' | 'unstable' | 'few_trades' | 'no_trades' | 'unknown'
  text: string; closed_trades: number
  /** The chance that the setting beats the same exposure at all, after `tries` settings and `other_stocks` more stocks in the list (deflated Sharpe ratio of the active returns). */
  deflated_sharpe?: Ratio | null; tries?: number; other_stocks?: number; same_exposure_return?: Ratio | null
}
/** In `result` of GET /sweeps/{id}, beside what it always had: which of the two it was, and for 'stocks' one sentence about all of them. */
export interface SweepExtra { kind?: 'settings' | 'stocks'; summary?: string | null }
/** Per ticker, beside rows, train, test ('settings'), verdict and walk_forward. */
export interface SweepStock {
  /** 'stocks': the one setting over the whole period, holding the stock, and the same exposure. */
  whole?: { start: Day; end: Day; bars: number; total_return: Ratio; annualized_return: Ratio | null; max_drawdown: Ratio | null; sharpe_ratio: number | null
    calmar_ratio: number | null; closed_trades: number; fills: number; fees_total: number; exposure: Ratio | null; same_exposure_return: Ratio | null
    hold_return: Ratio | null; hold_drawdown: Ratio | null; hold_note?: string | null }
  /** The best setting (or own code on the first stock) once more over the whole period with every check; the run can be opened, it is not saved. */
  best_run?: { run_id: string; trust: Trust
    /** To run it again when the run itself is gone (a search opened after a restart): POST /runs. */
    request?: RunBody3 } | null
  /** One lot cost more than the capital on some days: the numbers mean little until the capital is raised. */
  note?: string | null
  /** The capital its runs began with: without a typed one, what is enough for this stock. */
  capital?: Money
  /** Beside `error` or `note`: the one change that would do, as a button. */
  fix?: Note['fix']
  /** Settings that ended with a mistake, or whose account the second program worked out differently: not in `rows`. */
  failed?: { params: Record<string, unknown>; error: string }[]
  /** The first day all settings count from, when it is later than the start that was asked for, and the sentence about it. */
  counts_from?: Day | null; counts_text?: string | null
  /** Remarks of the run that belong beside the figures. */
  notes?: string[]
  /** false: the dividends of its days were left out, or nobody knows them: the price beside the setting is without them. Missing: true. */
  dividends_known?: boolean
}
/** GET /sweeps: the last 50, newest first; they outlive a restart. DELETE /sweeps/{id} forgets one. */
export interface SweepList { kept: boolean; items: SweepItem[] }
export interface SweepItem {
  sweep_id: string; created_at: Time; status: 'queued' | 'running' | 'completed'; kind: 'settings' | 'stocks'
  /** '贵州茅台 等 3 只 · 均线趋势 · 近 5 年', in the language of the request. */
  title: string; method: string; tickers: { ticker: string; name: string | null }[]; combos: number
  preset: string | null; strategy: string | null; period: string; start_date: Day | null; end_date: Day | null
  /** The verdict in a few words, or the summary of a search over many stocks. */
  text: string | null
  /** false: it goes when the program ends. */
  kept?: boolean
}
/** On the snapshot of GET /sweeps/{id}, beside what it always had. */
export interface SweepKept {
  /** When it was made, and one sentence about what is no longer as it was then; null: nothing is known to have changed. */
  made_at?: Time | null; note?: string | null
  engine_version?: string | null
  /** The stocks whose stored prices are others now. */
  data_changed?: { tickers: string[] } | null
  request?: SweepBody3 | null
  /** Why it could not be put into the records, and whether POST /sweeps/{id}/save may work now. */
  save_note?: string | null; can_save?: boolean
}
/** Chosen again every 126 sessions on the 504 before; null when the period is too short. */
export interface WalkForward {
  dates: Day[]; net: number[]; same_exposure: number[]
  total_return: Ratio; same_exposure_return: Ratio
  picks: { from: Day; to: Day; params: Record<string, unknown>; text: string }[]
  /** How a change of the setting is counted, in a sentence. */
  text?: string
}

// ---- records ------------------------------------------------------------------------------------------------------------------
/** GET /history?q=&ticker=&strategy=&starred=1&era=legacy&sort=-created|-return|-excess|-sharpe|drawdown&limit=&offset= */
export interface HistoryRow3 extends HistoryRow {
  /** The stock's name, and the method's without its numbers: the two halves of `title`. */
  name?: string | null; method?: string
  title: string; params_text: string; excess: Ratio | null; sharpe: number | null; notes: string | null
  trust: Trust['verdict'] | null; era: 'current' | 'legacy'; source_sha256: string | null
  /** Net value / capital, at most 40 points, written when the run is saved. null: an older record. */
  spark: number[] | null
  /** q-store: the stored prices of its period are others by now. null or absent: they are the same, or nobody can tell. */
  data_changed?: boolean | null
  /** The check of the tries says that there were many: a quiet word, no doubt about the numbers. */
  many_tries?: boolean
}
export interface HistoryList3 {
  runs: HistoryRow3[]; total: number; stats: { total_runs?: number; kept?: boolean }
  /** Over all records, whatever the filter: what they can be narrowed down to, most runs first. `strategies[].id` is what `strategy=` takes. */
  facets?: { tickers: { ticker: string; name: string | null; runs: number }[]; strategies: { id: string; name: string; runs: number }[]; starred: number; legacy: number }
}
/** GET /history/overlay?ids=a,b (2 to 5; also runs not saved yet) */
export interface Overlay {
  runs: { run_id: string; title: string; ticker: string; name: string | null; currency: string; era: 'current' | 'legacy'
    settings: Setting[]; core: CoreRow; trust: Trust['verdict'] | null; dates: Day[]; net: (number | null)[]
    source_sha256: string | null; source: SourceBody | null; data_sha256: string | null
    /** Total return less that of holding, as in the list. */
    excess?: Ratio | null }[]
  /** What is not the same in all of them; `values` in the order of `runs`. */
  differences: { key: string; label: string; values: (string | null)[] }[]
  /** Periods, currencies or data differ, one is legacy. */
  warnings: string[]
  /** ids that are gone. */
  missing: string[]
}
/** GET /selfcheck: the stored answer, nothing is run. ran_at null: not run on this version yet. */
export interface SelfCheck { engine_version: string; ran_at: Time | null; status: Status; items: { id: string; title: string; status: Status; text: string }[] }
