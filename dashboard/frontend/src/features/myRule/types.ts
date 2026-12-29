// The shapes of 我的规则 (backend/api/my_rule.py). One invented answer of each endpoint is in tests/fixtures/myRule.json.
//
// Amounts, prices and shares are decimal strings; null is unknown and stands with a reason. Days are those of the stock's exchange, and
// every answer rests on stored closes only: what it names as the last close is what it knows.

/** The first session of a version in each market. */
export type MarketWord = 'a_share' | 'hk' | 'us'
export type Starts = Record<MarketWord, string>

export interface LeftOut { accounts: string[]; tickers: string[] }

export interface Version {
  id: number
  name: string
  /** The rule in words. */
  sentence: string
  origin: 'own' | 'ready' | 'assistant'
  /** custom:… | template:… | ready:… */
  source: string | null
  starts: Starts
  confirmed_at: string
  left_out: LeftOut
  judges_entry: boolean
  /** The rule as the editor has it, to put a copy into the library. Older services do not send it. */
  rule?: Record<string, unknown> | null
}

/** A line of the history. A stop has the name of the rule that was stopped, and `starts` is the first session without it. */
export interface VersionLine { id: number; name: string; sentence: string; starts: Starts; confirmed_at: string; stopped: boolean }

/** One time a rule was in use without a stop, its first and last session; `until` null: it still is. */
export interface Span { from: string; until: string | null }

export type AnswerCode = 'hard' | 'fear' | 'news' | 'blocked' | 'forgot' | 'on_purpose'
export interface AnswerOption { code: AnswerCode; label: string }
/** `on`: the day he said it. */
export interface GivenAnswer { code: AnswerCode; label: string; on: string }
/** What he can be asked about, and what he has said: oldest first, the last one counts. */
export interface Answerable { options: AnswerOption[]; answers: GivenAnswer[] }

/** Shares of one stock in one account that the rule asked to sell on one day, and that he still holds. */
export interface RuleRequest extends Answerable {
  id: string
  ticker: string
  name: string
  account: string
  shares: string
  decided: string
  /** The day it is to be sold, and at what price; null while that day is still to come. */
  day: string | null
  price: string | null
  /** missing: that session is over and there is no close of it. */
  wait: null | 'next' | 'missing' | 'limit' | 'halt'
  due_on: string | null
  reason: 'signal' | 'stop' | 'target' | 'trailing' | 'max_hold'
  because: string[]
  seen: { label: string; value: string }[]
  /** Of `decided`. */
  close: string | null
  /** `price`: what the level counts from; `line`: the level itself; `now`: the same in the shares of today, after a split. */
  level: { pct: string; from: 'buy' | 'taken' | 'high'; price: string; line: string; now: string } | null
  /** The last close, and how far in percent it is from `level.now`. */
  now: { day: string; close: string; pct: string | null } | null
  /** Since `decided`. */
  splits: { day: string; ratio: string }[]
  /** Shares that were not all to be sold on one day; the first are those the other fields are about. */
  parts: { day: string | null; sessions: number | null; shares: string }[]
  /** Bought after `decided`, and not in `shares`. */
  added: { day: string; shares: string; new: boolean } | null
  /** Since `day`, up to the last close. */
  sessions: number | null
  in_time: boolean
  still: boolean
  /** Decided at the last close. */
  new: boolean
  bought_by_rule: boolean
  version: number
  /** Asked for by an earlier version: the first session of the one after it. */
  old_rule: string | null
  /** Its condition was not true and it rested; with the close of `day` it is true again. Until the evening after `on` has spoken. */
  woken?: { on: string | null; day: string | null } | null
  /** It is said again after 想好了 of that day. */
  again: { on: string; kind: 'fallen' | 'true_again' | 'later'; pct: string | null } | null
  /** Cannot be compared now: as it was last said, and why. */
  problem: string | null
  /** Some were sold after the last close. */
  later_sale: boolean
  /** Some of what was asked for has been sold. Older services do not send it. */
  sold_part?: boolean
}

export type QuietRequest = RuleRequest & { why: 'on_purpose' | 'not_true' }

/** A booked trade unlike the rule, asked about once. */
export interface Deviation extends Answerable {
  id: string
  kind: 'sale' | 'buy'
  ticker: string
  name: string
  account: string
  event_id: string
  day: string
  shares: string
  price: string
  code: 'early' | 'late' | 'no_signal' | 'adding' | 'cooldown' | 'sold_since'
  /** late: when the rule bought. */
  rule_day: string | null
  last_signal: string | null
  sessions: number | null
  /** The rule asks to sell what was just bought. `sale`: that request. */
  asks_sale: boolean
  sale?: RuleRequest | null
}

export interface RuleNote {
  code: 'back' | 'corrected' | 'not_true' | 'no_price'
  ticker: string
  name: string
  account: string
  decided: string | null
  day: string | null
  price: string | null
  text: string
}

export interface Unwatched { ticker: string; name: string; account: string; reason: string; last_day: string | null; new: boolean }

export interface MissingQuotes { tickers: string[]; start: string | null }

/** `GET /api/my-rule`. */
export interface MyRuleState {
  /** In force in at least one market; null: none, or stopped. */
  rule: Version | null
  /** Confirmed, and not begun in every market. */
  next: Version | null
  /** Newest first. */
  versions: VersionLine[]
  /** The oldest first, in the sessions of the markets of his stocks. */
  spans: Span[]
  holdings: { under: number; left_out: number }
  closes: { market: MarketWord; to: string | null; expected: string }[]
  requests: RuleRequest[]
  quiet: QuietRequest[]
  news: Deviation[]
  news_more: number
  notes: RuleNote[]
  unwatched: Unwatched[]
  /** Names of everything the rule asks to sell. */
  asks: string[]
  checked_at: string | null
  update: MissingQuotes | null
}

/** `GET /api/my-rule/preview`: what choosing this rule would mean. */
export interface PreviewHolding {
  ticker: string
  name: string
  account: string
  shares: string
  under: boolean
  /** The close it would be taken over at, and its day; null: it goes on from before. */
  price: string | null
  day: string | null
  /** false: that close is not there yet, `price` is the last one that is. */
  settled: boolean | null
  stop: string | null
  state: null | 'condition' | 'unknown'
  text: string | null
}

export interface RulePreview {
  rule: { id: string; kind: 'own' | 'ready' | 'mine'; name: string; sentence: string; judges_entry: boolean; levels: ('stop' | 'target' | 'trailing' | 'max_hold')[] }
  starts: Starts
  first: boolean
  /** The same text as the rule in force. */
  same: boolean
  old: Version | null
  holdings: PreviewHolding[]
  would_ask: { sessions: number; of: number; asked: number } | null
  /** What the first evening would ask for as the prices stand; null when the rule stays the same. */
  first_evening: { names: string[]; unknown: number; text: string } | null
  warnings: { code: string; text: string }[]
  token: string
  /** Prices it lacks. */
  update: MissingQuotes | null
}

/** `GET /api/my-rule/purchase`: purchases of a ledger preview the rule does not ask for. */
export interface PurchaseCheck {
  lines: { ticker: string; name: string; account: string; code: string; to: string; text: string }[]
  more: number
  /** Stocks without enough stored bars. */
  missing: string[]
  update: MissingQuotes | null
}

/** `GET /api/my-rule/why`: by the id of a row of 按规则对账. */
export type WhyPayload = Record<string, Answerable & {
  subject: string
  /** Of a request that is open: why it is not said, and why it is said again after 想好了. */
  quiet: QuietRequest['why'] | null
  again: RuleRequest['again']
  /** What it asks with, for the sentence of what wakes it. */
  asks: { reason: RuleRequest['reason']; level: { pct: string } | null } | null
  /** What the evenings said of it; null: they did not. Older services do not send it. */
  told?: Told | null
}>

/** The first and the last evening on which something was said, and the request as it was said last; null for a trade that was asked about. */
export interface Told { first_on: string; last_on: string; said: RuleRequest | null }

// ---------------------------------------------------------------------------------------------
// Looking back

/** followed: better, worse (he sold, and it fell or rose after it); not: more, less (than by the rule). even: exactly nothing. */
export type CaseState = 'better' | 'worse' | 'more' | 'less' | 'even' | 'open'
export interface CaseSum { count: number; cny: string | null }

/** One time he did, or did not do, as the rule asked. */
export interface ReflectionCase {
  followed: boolean
  state: CaseState
  what: 'on_time' | 'missed' | 'late' | 'early' | 'bought'
  day: string
  /** Up to which day it counts; null while it is open. */
  until: string | null
  ticker: string
  name: string
  account: string
  cny: string | null
  /** The rows of 按规则对账 it is made of. */
  rows: string[]
  /** The answer that counts. */
  answer: GivenAnswer | null
}
export interface ReflectionReason { kind: 'ask' | 'sale' | 'buy'; code: AnswerCode; label: string; count: number }

/** `GET /api/my-rule/reflection`. more + less + open is the amount of the departures on the page. */
export interface Reflection {
  since: string
  to: string | null
  until: string | null
  reason: string | null
  /** From how many cases on how many days on a sentence judges, and how many sessions a sale is looked after. */
  few: number
  days: number
  sessions: number
  followed: { count: number; better: CaseSum; worse: CaseSum; even: number; open: CaseSum }
  departed: { count: number; more: CaseSum; less: CaseSum; even: number; open: CaseSum; cny: string | null }
  say: { code: string; text: string }[]
  reasons: ReflectionReason[]
  /** Newest first. */
  cases: ReflectionCase[]
  /** The rule from before the last change, which runs along. */
  shadow: { version: number; name: string; sentence: string; since: string; different: { sales: number; purchases: number }; text: string[] } | null
}

export interface LeftStock { partial?: boolean; ticker: string; name: string; reason: string }
/** `own_cny`: what following it wholly would come to beside what he has. `not_bought` null: it does not look at purchases. */
export interface ComparedRule { id: string; name: string; sentence: string; own_cny: string | null; sales: number; not_bought: number | null }

/** `GET /api/my-rule/compare`: the rule in force and another one on all his trades. */
export interface Comparison {
  since: string | null
  to: string | null
  stocks: number
  /** In neither of the sums. */
  left: LeftStock[]
  old: ComparedRule
  new: ComparedRule
  more_cny: string | null
  different: { sales: number; purchases: number }
  days: number
  clear: boolean
  tries: number
  text: string[]
  /** Where to compare them on quotes from before his first trade. months: GET /earlier. */
  earlier: { kind: 'methods' | 'months'; tickers: string[]; start: string | null; end: string | null } | null
}

/** `GET /api/my-rule/earlier`: a purchase assumed every month, sold by each rule or held. */
export interface EarlierQuotes {
  start: string | null
  end: string | null
  sessions: number
  stocks: { ticker: string; name: string; purchases: number; reason: string | null }[]
  purchases: number
  old_pct: string | null
  new_pct: string | null
  hold_pct: string | null
  better: number
  worse: number
  same: number
  reason: string | null
  update: MissingQuotes | null
}
