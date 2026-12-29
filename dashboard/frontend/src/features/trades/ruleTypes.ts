// The shapes of 按规则对账: `GET /api/rule-check/rules` and `GET /api/rule-check` (backend/api/rule_check.py). One invented answer of
// each is in tests/fixtures/ruleCheckRules.json and ruleCheck.json.
//
// Amounts, prices and quantities are decimal strings; null is unknown, never zero, and stands with a reason. Days are those of the
// stock's exchange. Every difference is what the owner really has less what he would have by the rule.
import type { Span, Starts } from '../myRule/types.ts'
import type { TradeRange } from './types.ts'

export interface Rule {
  id: string
  /** ready: one that comes with the app, not the owner's own. mine: 我的规则, from the day it began and with all its versions. */
  kind: 'own' | 'ready' | 'mine'
  name: string
  /** The rule in words. */
  sentence: string
  /** Since when it has asked for what it asks for now; null for a ready-made one. mine: its first session. */
  saved_at: string | null
  /** mine only: the last session of a rule that was stopped. */
  until?: string | null
  /** mine only: each time it was in use without a stop, the oldest first. */
  spans?: Span[]
  /** Whether purchases are compared too, and why not. */
  judges_entry: boolean
  entry_reason: string | null
}

/** A rule of the list, with the reason why it cannot be used here at all. */
export interface ListedRule extends Rule { reason: string | null }

export interface RulesPayload {
  rules: ListedRule[]
  /** The one to begin with; null when the owner has none of his own. */
  default: string | null
  /** false: nothing is on record that a rule could be laid over. */
  booked: boolean
}

export type SaleStatus = 'early' | 'late' | 'missed' | 'on_time' | 'brief' | 'due'
export type PartName = 'bought' | SaleStatus

/** One side of a row. net = gross − fee + dividends − tax. */
export interface Side {
  price: string | null
  gross: string | null
  fee: string | null
  dividends: string | null
  tax: string | null
  net: string | null
}

/** A split or bonus issue: what one share became on that day. */
export interface Split { day: string; ratio: string }

/** 我的规则 only, of what was sold in time: what the same shares held on would have come to, on `until`; the difference is his less that. */
export interface HeldOn { until: string; net: string; difference: string; difference_cny: string | null }

export interface SaleRow {
  id: string
  ticker: string
  name: string
  account: string
  currency: string
  status: SaleStatus
  /** false: the shares of a purchase the rule never asked for; their money is with that purchase, so every amount here is null. */
  counted: boolean
  day: string
  /** From the rule's sale to his (or to the end of the row); null when the rule had not asked. */
  sessions: number | null
  /**
   * Without a day and a price: held when the records begin. `taken`, only of 我的规则: held when that rule began, and followed from this close
   * (接手价); `day` is then the day of the real purchase and there is no price.
   */
  buy: { event_id: string | null; day: string | null; quantity: string; price: string | null; taken?: { day: string; price: string } | null }
  /** As they were counted on that side's day. */
  shares: { rule: string; actual: string }
  /** `decided` null: the row ended before the rule asked. `day` null: asked, and not carried out yet. */
  rule: Side & {
    decided: string | null
    day: string | null
    reason: 'signal' | 'stop' | 'target' | 'trailing' | 'max_hold' | null
    because: string[]
    /** What the conditions read on the day of `decided`. */
    seen: { label: string; value: string }[]
    close: string | null
    /** The price of the stop, the target or the trailing line itself; null when a condition or the holding time sells. */
    level?: string | null
    /** The rule's own last purchase of these shares, from which its stop, target, trailing line and holding time count; null: the owner's. */
    own: { day: string; price: string } | null
  }
  /** `day` null: not sold. */
  actual: Side & { event_id: string | null; day: string | null }
  /** Who bought the shares again and so ended the row; the fee is inside the fee of that side. */
  again: { by: 'own' | 'rule'; event_id: string | null; day: string; price: string; fee: string | null } | null
  /** After the purchase, up to the end of the row. */
  splits: Split[]
  difference: string | null
  difference_cny: string | null
  reason: string | null
  /** null: not sold in time, or less than twenty sessions ago. */
  held_on?: HeldOn | null
  /** 我的规则 only: the rule ended here (停用, or it does not look after the stock any more), and what is still open is valued at this close. */
  ended?: Ended | null
  before_rule: boolean
  estimated: boolean
}

/** `day`, `close`: at which what is still open is valued. `from`, `until`: the first and the last session of that time; `stopped` false: only this stock was left out. */
export interface Ended { day: string; close: string; from?: string | null; until?: string | null; stopped?: boolean }

/** A piece of a purchase that was not asked for. Of kind `rule` (the rule bought these shares too) the fee is added. */
export interface BuyPart extends Side {
  kind: 'sold' | 'rule' | 'held'
  event_id: string | null
  day: string
  shares: string
  held_on?: HeldOn | null
}

export interface BuyRow {
  id: string
  ticker: string
  name: string
  account: string
  currency: string
  event_id: string | null
  day: string
  quantity: string
  price: string
  /** What the rule was doing on his day. sold_since: it held some when its condition was last true, and had sold them by his day. */
  why: 'late' | 'no_signal' | 'adding' | 'cooldown' | 'sold_since'
  last_signal: string | null
  /** late: after the rule; no_signal, sold_since: after `last_signal`. */
  sessions: number | null
  /** Without those that replaced shares sold before. */
  shares: string
  fee: string | null
  cost: string
  /** late only. `quantity`: the shares as they were counted on the day of the rule's purchase. */
  rule: { signal: string; because: string[]; day: string; price: string; quantity?: string | null; fee: string | null; dividends: string | null; cost: string } | null
  /** Not when late. */
  parts: BuyPart[]
  splits: Split[]
  result: string
  result_cny: string | null
  reason: string | null
  ended?: Ended | null
  before_rule: boolean
  estimated: boolean
}

export interface NotBoughtRow {
  id: string
  ticker: string
  name: string
  account: string
  currency: string
  signal: string
  because: string[]
  day: string
  price: string
  sold: string | null
  sold_price: string | null
  last_close: string | null
  change_pct: string
}

export interface StockLine {
  ticker: string
  name: string
  currency: string
  last_day: string | null
  last_close: string | null
  departed: string | null
  departed_cny: string | null
  difference: string | null
  difference_cny: string | null
  /** Left out by the owner: its figures are in no sum. */
  skipped: boolean
  reason: string | null
  /** What the checks of its prices warn of. The figures rest on these prices all the same. */
  doubt: string | null
}

export interface NotJudged {
  ticker: string
  name: string
  account: string | null
  day: string | null
  quantity: string | null
  reason: string
}

export interface PartTotal { count: number; difference_cny: string | null }

export interface RuleCheckPayload {
  rule: Rule
  range: TradeRange
  from: string | null
  /** The newest and the oldest last close of the stocks that were compared. */
  to: string | null
  to_oldest: string | null
  account: string | null
  accounts: string[]
  /** Sessions within which a sale or a purchase is on time. */
  within: number
  counts: {
    purchases: number
    /** Purchases and opening holdings that were followed. */
    judged: number
    /** Of the departures. */
    before_rule: number
    estimated: number
    /** Both still hold and the rule has not asked. */
    holding: number
    /** Sales the rule asked for of purchases before the period, not done. */
    older: number
    not_bought: number
  }
  /** The first departure, sales before purchases. */
  first: { kind: 'sale' | 'buy'; id: string; day: string } | null
  total: {
    /** bought + missed + late + early: only a part of the difference, never what he has more or less than by the rule. */
    departed_cny: string | null
    /** All seven parts: what he has less what he would have by the rule. */
    difference_cny: string | null
    reason: string | null
    by_currency: { currency: string; departed: string; difference: string }[]
    parts: Record<PartName, PartTotal>
  }
  /** null: the rule has no entry condition. */
  purchases: { asked: number; late: number; not_asked: number; back: number; unknown: number } | null
  rows: SaleRow[]
  bought: BuyRow[]
  /** The newest 200; `counts.not_bought` has them all. */
  not_bought: NotBoughtRow[]
  stocks: StockLine[]
  not_judged: NotJudged[]
  /** Booked after the last close, not looked at yet. */
  later: { ticker: string; name: string; account: string; day: string; side: 'buy' | 'sell'; quantity: string }[]
  funds: boolean
  /** mine only: stocks he holds that it has not seen a close of yet, and the first session of each of their markets. */
  waiting?: { stocks: number; starts: Partial<Starts> }
  quotes: {
    behind: { ticker: string; last_day: string | null }[]
    /** What to ask the existing download for; null: nothing. */
    update: { tickers: string[]; start: string | null } | null
  }
  /** `checked`: accounts and stocks worked out by both programs. */
  proof: { checked: number; withheld: number }
}
