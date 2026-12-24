// 交易复盘 (backend/api/trades.py): what the owner's own buying and selling did to the result, for every
// stock together and for one stock. Read only.
import api from './api'
import type { TradeRange, TradeReviewPayload, TradeSummaryPayload } from '@/features/trades/types'

export type * from '@/features/trades/types'

/** Root key: invalidating it refreshes both. */
export const TRADES_KEY = ['trades'] as const
export const tradeSummaryKey = (range: TradeRange, account?: string) => [...TRADES_KEY, 'summary', range, account ?? null] as const
export const tradeReviewKey = (ticker: string, account?: string) => [...TRADES_KEY, 'review', ticker, account ?? null] as const

/** Both wait for quotes or daily bars the first time. A provider that fails gives a `reason`, not an error status. */
const SLOW = { timeout: 40_000 }
/** Daily bars may be asked of two sources, for the stock and for the index, before there is a reason to give. */
const SLOWEST = { timeout: 75_000 }

export async function fetchTradeSummary(range: TradeRange, account?: string, signal?: AbortSignal): Promise<TradeSummaryPayload> {
  return (await api.get<TradeSummaryPayload>('/trades/summary', { params: account ? { range, account } : { range }, signal, ...SLOW })).data
}

/** `ticker` is an `EXCH:CODE` ledger ticker; all accounts together when `account` is left out. */
export async function fetchTradeReview(ticker: string, account?: string, signal?: AbortSignal): Promise<TradeReviewPayload> {
  return (await api.get<TradeReviewPayload>('/trades/review', { params: account ? { ticker, account } : { ticker }, signal, ...SLOWEST })).data
}
