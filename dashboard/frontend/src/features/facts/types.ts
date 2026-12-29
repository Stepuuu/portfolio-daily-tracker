// `GET /api/facts/…` (backend/api/facts.py): what was published about one listing, and what of it was known at each of his trades. Numbers
// are decimal strings; days and times are the exchange's own. The server decides what was known; the page draws it and writes the sentence.

export interface Cover {
  state: 'ok' | 'partly' | 'none'
  from: string | null
  to: string | null
  checked_at: string | null
  reason: null | 'gap' | 'waiting' | 'not_connected' | 'not_applicable'
  /** A finished sentence of the server. */
  problem: string | null
}

/** The first trading day whose decisions it can be part of; 'during': it came while that day could still be traded. */
export interface At { session: string; part: 'before' | 'during' }

export type GrowthWord = 'turned_profit' | 'turned_loss' | 'still_loss_more' | 'still_loss_less' | 'no_base' | 'over_ten'

export interface Growth {
  value: string | null
  growth: string | null
  words: GrowthWord | null
  /** 'later': only today's value is there, not proven to be the one first published. */
  grade: 'text' | 'untouched' | 'later'
  now: { growth: string; seen: string } | null
}

export type Metric = 'revenue' | 'profit'

export interface Figure {
  id: string
  period_end: string
  report: 'q1' | 'h1' | 'q3' | 'fy'
  label: string
  at: At
  /** A time with its zone, or only a day. */
  published: string
  url: string | null
  /** Younger than 15 days: it may still be corrected. */
  fresh: boolean
  revenue: Growth
  profit: Growth
}

export interface FactEvent {
  id: string
  kind: string
  label: string
  level: number
  /** A third party's text, unchanged. */
  title: string
  /** US: "8-K 2.02". */
  form: string | null
  at: At
  published: string
  url: string | null
}

export interface Trade {
  id: string
  day: string
  /** The first and the last day on which it can have happened; `first_day` null: nobody knows since when. */
  first_day: string | null
  last_day: string
  side: 'buy' | 'sell'
  shares: string
  price: string
  account: string
  /** Worked out from snapshots. */
  estimated: boolean
  /** How many bookings of that day it stands for. */
  fills: number
  /** Ids, newest first. */
  company: {
    known: string | null
    with: string | null
    before: string | null
    year_ago: string | null
    newer: string[]
    same_day: string[]
    latest: string | null
    report: string | null
  }
  events: { known: string[]; known_other: number; same_day: string[]; same_day_other: number; after: number; after_other: number }
}

export type UsDays = 'new_york' | 'shanghai'

export interface Timeline {
  ticker: string
  name: string
  market: 'CN' | 'HK' | 'US'
  kind: 'stock' | 'fund' | 'maybe_fund'
  from: string
  /** The day on which the server answered. */
  to: string
  rules: { window_days: number }
  /** By account with trades of a US share: whose days its ledger has; null: he has not said. */
  us_days: Record<string, UsDays | null>
  /** Held when the records began. */
  openings: { account: string; day: string; shares: string }[]
  lanes: {
    company: { cover: Cover; figures: Figure[] }
    /** Only the important ones; the others are counted. */
    events: { cover: Cover; items: FactEvent[]; minor: number; other: number }
  }
  /** Oldest first, like the figures and the events. */
  trades: Trade[]
}

/** 1 important, 2 minor, 0 all others. */
export type Level = 1 | 2 | 0

export interface EventPage {
  ticker: string
  name: string
  level: Level
  total: number
  more: boolean
  cover: Cover
  /** Newest first. */
  items: FactEvent[]
}

export interface NextResults {
  day: string | null
  report: Figure['report'] | null
  sure: 'booked' | 'announced' | 'unread'
  /** The day it was booked for first. */
  before: string | null
  url: string | null
}

export interface FactsStatus {
  checked_at: string | null
  next_at: string | null
  waiting_texts: number
  stocks: { ticker: string; name: string; events: Cover; company: Cover; next: NextResults | null }[]
}
