// The API of several stocks in one account (dashboard/backend/api/backtest_portfolios.py; the shapes are in contract.ts). A run: preflight says what
// stands in its way, `startPortfolio` answers 202 with an id, the snapshot is read until it is over and has the result in it. Refusals are read with
// `refusal` of services/backtest.ts, as everywhere.
import api from '@/services/api'
import { BACKTEST_KEY } from '@/services/backtest'
import { t } from '@/lib/i18n'
import type { NowAnswer, NowBody, PortfolioBody, PortfolioDeleted, PortfolioList, PortfolioPreflight, PortfolioSnapshot, PortfolioStarted } from './contract'

const BASE = '/backtest/portfolios'
const run = (id: string) => `${BASE}/runs/${encodeURIComponent(id)}`
/** Several stocks are read from the store in one request. */
const SLOW = { timeout: 30_000 }

export const PORTFOLIOS_KEY = [...BACKTEST_KEY, 'portfolios'] as const
export const portfolioListKey = [...PORTFOLIOS_KEY, 'list'] as const
export const portfolioKey = (id: string) => [...PORTFOLIOS_KEY, 'run', id] as const
export const portfolioPreflightKey = (body: PortfolioBody | null) => [...PORTFOLIOS_KEY, 'preflight', body] as const

/** The address of a result, and of one of its tabs. */
export const portfolioPath = (id: string): string => `/backtest/portfolio/${encodeURIComponent(id)}`

/** services/backtest.ts gives the row `stock` of every result the name it has for one stock; here it is the whole list. */
function named(snapshot: PortfolioSnapshot): PortfolioSnapshot {
  if (snapshot.result) snapshot.result.core.stock.label = t('这些股票本身')
  return snapshot
}

export async function preflightPortfolio(body: PortfolioBody, signal?: AbortSignal): Promise<PortfolioPreflight> {
  return (await api.post<PortfolioPreflight>(`${BASE}/preflight`, body, { signal, ...SLOW })).data
}

export async function startPortfolio(body: PortfolioBody): Promise<PortfolioStarted> {
  return (await api.post<PortfolioStarted>(`${BASE}/runs`, body, SLOW)).data
}

export async function fetchPortfolio(id: string, signal?: AbortSignal): Promise<PortfolioSnapshot> {
  return named((await api.get<PortfolioSnapshot>(run(id), { signal, ...SLOW })).data)
}

export async function cancelPortfolio(id: string): Promise<PortfolioSnapshot> {
  return named((await api.post<PortfolioSnapshot>(`${run(id)}/cancel`)).data)
}

export async function fetchPortfolios(signal?: AbortSignal): Promise<PortfolioList> {
  return (await api.get<PortfolioList>(`${BASE}/runs`, { signal })).data
}

export async function deletePortfolio(id: string): Promise<PortfolioDeleted> {
  return (await api.delete<PortfolioDeleted>(run(id))).data
}

/** What the method would hold now, against the shares in `body`. Neither side keeps them. */
export async function askNow(id: string, body: NowBody, signal?: AbortSignal): Promise<NowAnswer> {
  return (await api.post<NowAnswer>(`${run(id)}/now`, body, { signal, ...SLOW })).data
}
