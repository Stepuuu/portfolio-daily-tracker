import api from './api'
import type { ModelParams } from '../features/microstructure'

export type TradeEvent = 'add' | 'trade' | 'cancel'
export type Direction = 0 | 1 | 2
export interface Tick {
  timestamp: string
  event: TradeEvent
  side: 'buy' | 'sell'
  price: number
  size: number
  bid: number
  ask: number
  token: string
  token_id: number
}
export interface Dataset {
  id: string
  created_at: string
  synthetic: boolean
  ticker: string
  rows: number
  sessions: number
  start: string
  end: string
  types: Record<TradeEvent, number>
  buys: number
  sells: number
  depth: boolean
  tied_timestamps: number
  sequence_gaps: number
  preview: Tick[]
  warnings: string[]
  features: string[]
  vocab_size: number
}

export interface Prediction {
  ticker: string
  time: string
  direction: Direction
  probabilities: number[]
  horizon: number
  threshold_bps: number
  model: ModelParams['model']
}
export interface Metrics {
  accuracy: number
  macro_f1: number
  log_loss: number
  confusion: number[][]
}
export interface Evaluation {
  test: Metrics
  validation: Metrics
  best_epoch: number
  history: { epoch: number; train_loss: number; validation_loss: number }[]
}
export interface Report {
  model: ModelParams['model']
  samples: number
  purged: number
  split: Record<'train' | 'validation' | 'test', { count: number; from: string; to: string; labels: number[] }>
  majority: Metrics
  linear: Evaluation
  sequence: Evaluation | null
  simulation: {
    trades: number
    win_rate: number | null
    return_pct: number
    max_drawdown_pct: number
    gross_return_pct: number
    curve: { time: string; return_pct: number }[]
  }
  latest: Prediction | null
  params: ModelParams
}
export interface Run {
  id: string
  dataset_id: string
  ticker: string
  synthetic: boolean
  created_at: string
  finished_at: string | null
  status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled'
  epoch: number
  total: number
  params: ModelParams
  report?: Report | null
  error: string | null
}

const root = '/microstructure'
const datasets = root + '/datasets'
const runs = root + '/runs'
const url = (id: string) => runs + '/' + encodeURIComponent(id)
export const listDatasets = async (signal: AbortSignal) => (await api.get<Dataset[]>(datasets, { signal })).data
export const listRuns = async (signal: AbortSignal) => (await api.get<Run[]>(runs, { signal })).data
export const readRun = async (id: string, signal: AbortSignal) => (await api.get<Run>(url(id), { signal })).data
export const example = async () => (await api.post<Dataset>(datasets + '/example', { seed: 42 }, { timeout: 30000 })).data
export const upload = async (file: File, mapping: Record<string, string>) =>
  (await api.post<Dataset>(datasets, file, {
    headers: { 'Content-Type': 'text/csv' }, timeout: 120000,
    params: Object.keys(mapping).length ? { mapping: JSON.stringify(mapping) } : undefined,
  })).data
export const train = async (id: string, params: ModelParams, key: string) =>
  (await api.post<Run>(runs, { ...params, dataset_id: id, client_request_id: key }, { timeout: 30000 })).data
export const cancel = async (id: string) => (await api.post<Run>(url(id) + '/cancel')).data
export const removeRun = async (id: string) => api.delete(url(id))
export const removeDataset = async (id: string) => api.delete(datasets + '/' + encodeURIComponent(id))
export const predict = async (id: string, dataset: string) =>
  (await api.post<Prediction>(url(id) + '/predict', { dataset_id: dataset }, { timeout: 60000 })).data
export const templateUrl = '/api' + root + '/template'
export const exportUrl = (id: string) => '/api' + url(id) + '/export'
