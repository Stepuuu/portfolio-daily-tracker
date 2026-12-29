import api from './api'
import type { Language } from '@/lib/i18n'

export interface Holding {
  ticker: string
  name: string
  weight_pct: number | null
}

export interface Portfolio {
  as_of: string | null
  price_date: string | null
  accounts: string[]
  holdings: (Holding & { account: string; account_weight_pct: number | null })[]
  agent_available: boolean
  read_only: boolean
}

export type Mode = 'manual' | 'agent'
export type Role = 'industry' | 'macro' | 'policy' | 'review' | 'summary'
export type Kind = 'fact' | 'view' | 'upside' | 'risk' | 'watch'
export interface Point {
  text: string
  kind: Kind
  tickers: string[]
  evidence_ids: string[]
}

export interface Section {
  role: Role
  status: 'ok' | 'fallback' | 'missing'
  reason: string | null
  points: Point[]
}

export interface Evidence {
  id: string
  kinds: string[]
  tickers: string[]
  title: string
  text: string
  published_at: string | null
  source: string
  url: string | null
  stale: boolean
}

export interface Report {
  mode: Mode
  status: 'complete' | 'partial' | 'unavailable'
  as_of: string
  sections: Section[]
  evidence: Evidence[]
  warnings: string[]
}

export interface Scope {
  account: string | null
  /** [] asks for all holdings at run time, including new positions. */
  tickers: string[]
  question: string
  mode: Mode
  language: Language
}

export interface Run extends Scope {
  id: string
  status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled'
  stage: 'queued' | 'collect' | 'analysis' | 'review' | 'summary' | 'completed' | 'failed' | 'cancelled'
  created_at: string
  finished_at: string | null
  error: string | null
  trigger: 'manual' | 'schedule'
  holdings: Holding[]
  result?: Report | null
}

export interface Schedule extends Scope {
  enabled: boolean
  time: string
  weekdays: number[]
  next_run_at: string | null
}

const prefix = '/portfolio-research'
export const researchKey = ['portfolio-research'] as const
export const runsKey = [...researchKey, 'runs'] as const
export const runKey = (id: string) => [...researchKey, 'run', id] as const
export const scheduleKey = [...researchKey, 'schedule'] as const
const runUrl = (id: string) => `${prefix}/runs/${encodeURIComponent(id)}`
export const loadUniverse = async (signal: AbortSignal) => (await api.get<Portfolio>(prefix + '/portfolio', { signal })).data
export const loadRuns = async (signal: AbortSignal) => (await api.get<Run[]>(prefix + '/runs', { signal })).data
export const loadRun = async (id: string, signal: AbortSignal) => (await api.get<Run>(runUrl(id), { signal })).data
export const startRun = async (scope: Scope, key: string) =>
  (await api.post<Run>(prefix + '/runs', { ...scope, client_request_id: key }, { timeout: 30000 })).data
export const cancelRun = async (id: string) => (await api.post<Run>(runUrl(id) + '/cancel')).data
export const loadSchedule = async (signal: AbortSignal) => (await api.get<Schedule>(prefix + '/schedule', { signal })).data
export const saveSchedule = async (schedule: Omit<Schedule, 'next_run_at'>) =>
  (await api.put<Schedule>(prefix + '/schedule', schedule)).data
