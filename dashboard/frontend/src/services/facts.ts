// 买卖当时 on the stock page (backend/api/facts.py). Reading writes nothing and asks no source: the answers come out of what the evening
// and morning runs have stored.
import api from './api'
import { TRADES_KEY } from './trades'
import type { EventPage, FactsStatus, Level, Timeline, UsDays } from '@/features/facts/types'

/** Under the key of 交易复盘, so what refreshes that after a booking refreshes this too. */
export const FACTS_KEY = [...TRADES_KEY, 'facts'] as const
export const timelineKey = (ticker: string) => [...FACTS_KEY, 'timeline', ticker] as const
export const factEventsKey = (ticker: string, level: Level) => [...FACTS_KEY, 'events', ticker, level] as const
export const FACTS_STATUS_KEY = [...FACTS_KEY, 'status'] as const

export const EVENTS_A_PAGE = 50
const BASE = '/facts'

export async function fetchTimeline(ticker: string, signal?: AbortSignal): Promise<Timeline> {
  return (await api.get<Timeline>(`${BASE}/timeline`, { params: { ticker }, signal, timeout: 30_000 })).data
}

/** The announcements of one level, newest first; `after`: the id of the last row that is there already. */
export async function fetchFactEvents(ticker: string, level: Level, after: string | null, signal?: AbortSignal): Promise<EventPage> {
  return (await api.get<EventPage>(`${BASE}/events`, { params: { ticker, level, limit: EVENTS_A_PAGE, ...(after && { after }) }, signal })).data
}

export async function fetchFactsStatus(signal?: AbortSignal): Promise<FactsStatus> {
  return (await api.get<FactsStatus>(`${BASE}/status`, { signal })).data
}

/** Whether the days of the US trades of this account are New York's or Beijing's. */
export async function sayUsDays(account: string, days: UsDays): Promise<{ account: string; days: UsDays }> {
  return (await api.post<{ account: string; days: UsDays }>(`${BASE}/us-days`, { account, days })).data
}
