// `GET /api/instruments/search` and `POST /api/instruments/aliases` (backend/api/instruments.py):
// code / name search over holdings, the watchlist, remembered aliases and the cached name index.
// The result types and the display rules live in lib/instrument.ts (pure, tested in node).
import api from './api'
import type { InstrumentSearch } from '@/lib/instrument'

export type { InstrumentKind, InstrumentResult, InstrumentSearch } from '@/lib/instrument'

/** `place`: where the pick is used. For a backtest the stored stocks come first, by the names the program shows, under the codes it stores them by. */
export type SearchPlace = 'backtest'

export async function searchInstruments(q: string, limit = 10, signal?: AbortSignal, place?: SearchPlace): Promise<InstrumentSearch> {
  return (await api.get<InstrumentSearch>('/instruments/search', { params: { q, limit, place }, signal })).data
}

/** Remember which exchange a letter symbol means (`symbol`), or a display name for a ticker (`name`). */
export async function rememberInstrument(body: { ticker: string; symbol?: string; name?: string }): Promise<void> {
  await api.post('/instruments/aliases', body)
}
