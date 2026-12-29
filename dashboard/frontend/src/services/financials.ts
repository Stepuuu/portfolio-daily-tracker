import api from './api'
import type { Statements } from '@/features/financials'

export const financialKey = (ticker: string) => ['financials', ticker] as const

export async function fetchFinancials(ticker: string, signal?: AbortSignal) {
  return (await api.get<Statements>('/financials', { params: { ticker }, signal })).data
}

export async function refreshFinancials(ticker: string) {
  return (await api.post<Statements>('/financials/refresh', { ticker }, { timeout: 90_000 })).data
}
