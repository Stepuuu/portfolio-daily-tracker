// The backtest API (dashboard/backend/api/backtest*.py); features/backtest/contract.ts holds every shape.
// A run: POST /runs/preflight says what stands in its way, POST /runs (202, run_id) starts it, GET /runs/{id}?include_result=false is
// polled for the stage, ?view=page is its result, /trust the checks that go on after it. A saved run is found by the same GET.
// Refusals a person can fix are 4xx with a `detail` (an English one has the Chinese beside it, `detail_original`) and
// `errors: [{field, message}]`: read them with `refusal`.
// Demo mode allows runs, cancel and the AI reading; records and bars are not kept there, and the other writes answer 403.
import axios from 'axios'
import api, { apiErrorOriginal, getApiErrorMessage, httpStatus } from './api'
import type { SearchSnapshot } from '@/features/backtest/search3'
import type {
  Catalog, CheckAnswer, CheckBody, CsvLook, DataCompare, DataQuote, DataQuality, DataSeries, DataStats, FileVersions, HistoryList3, Library, NewFileBody, Overlay, Preflight, Problem, RunBody3,
  RunSnapshot3, SaveFileBody, SelfCheck, SourceBody, StrategyFile, SweepBody3, SweepList, TrustAnswer, UpdateJob,
} from '@/features/backtest/contract'
import type { ApiRefusal, CacheStats, Defaults, ReflectionSnapshot } from '@/features/backtest/types'
import { englishNames } from '@/features/backtest/names3'
import { plainTitle } from '@/features/backtest/records'
import { language, t } from '@/lib/i18n'

export type { ApiRefusal } from '@/features/backtest/types'

const BASE = '/backtest'
/** Planning a run or a rerun reads the bar cache and the ledger's names; give it longer than a quote. */
const SLOW = { timeout: 30_000 }

// An English page calls an American stock by its code, not by the Chinese name the service keeps.
api.interceptors.response.use((response) => {
  const { url, params } = response.config
  // Records of before have another name for the price by itself: one thing has one name on the pages.
  const { core, facts } = (url?.startsWith(BASE) && response.data?.result) || {}
  if (core?.stock) core.stock.label = facts?.dividends_known === false ? t('价格（不含分红）') : t('价格（含分红）')
  if (language() === 'en' && (url?.startsWith(BASE) || params?.place === 'backtest')) response.data = englishNames(response.data)
  return response
})

export const BACKTEST_KEY = ['backtest'] as const
export const HISTORY_KEY = [...BACKTEST_KEY, 'history'] as const
export const CACHE_KEY = [...BACKTEST_KEY, 'cache'] as const
export const LIBRARY_KEY = [...BACKTEST_KEY, 'library'] as const
export const CATALOG_KEY = [...BACKTEST_KEY, 'catalog'] as const
export const QUOTES_KEY = [...BACKTEST_KEY, 'quotes'] as const
const FILES_KEY = [...BACKTEST_KEY, 'files'] as const
export const defaultsKey = (ticker: string) => [...BACKTEST_KEY, 'defaults', ticker] as const
/** The state of a run without its result, the result as the pages use it, and its later checks. */
export const runStateKey = (id: string) => [...BACKTEST_KEY, 'run3', id, 'state'] as const
export const runPageKey = (id: string) => [...BACKTEST_KEY, 'run3', id, 'page'] as const
export const runTrustKey = (id: string) => [...BACKTEST_KEY, 'run3', id, 'trust'] as const
export const preflightKey = (body: RunBody3) => [...BACKTEST_KEY, 'preflight', body] as const
export const SWEEPS_KEY = [...BACKTEST_KEY, 'sweeps'] as const
export const sweepKey = (id: string) => [...BACKTEST_KEY, 'sweep', id] as const
export const fileKey = (id: string) => [...FILES_KEY, id] as const
export const versionsKey = (id: string) => [...FILES_KEY, id, 'versions'] as const
export const seriesKey = (ticker: string, start?: string, end?: string, lines?: string) =>
  [...BACKTEST_KEY, 'series', ticker, start ?? '', end ?? '', lines ?? ''] as const
export const statsKey = (ticker: string) => [...BACKTEST_KEY, 'stats', ticker] as const
export const compareKey = (tickers: string[], start?: string, end?: string) => [...BACKTEST_KEY, 'compare', start ?? '', end ?? '', ...tickers] as const
export const qualityKey = (ticker: string) => [...BACKTEST_KEY, 'quality', ticker] as const
export const updateKey = (id: string) => [...BACKTEST_KEY, 'update', id] as const
export const recordsKey = (query: HistoryQuery) => [...HISTORY_KEY, 'records', query] as const
export const overlayKey = (ids: string[]) => [...HISTORY_KEY, 'overlay', ...ids] as const

const run3 = (id: string) => `${BASE}/runs/${encodeURIComponent(id)}`
const strategyFile = (id: string) => `${BASE}/strategies/files/${encodeURIComponent(id)}`

/** A failed request as status, the service's message (and its Chinese original), its per-field errors, and what a refused save says. */
export function refusal(error: unknown): ApiRefusal {
  const status = httpStatus(error)
  const data = axios.isAxiosError(error)
    ? (error.response?.data as { detail?: unknown; errors?: unknown; problem?: Problem; current?: StrategyFile; replaced_by?: unknown } | undefined) : undefined
  const errors = Array.isArray(data?.errors)
    ? (data!.errors as unknown[]).filter((item): item is { field: string; message: string } =>
      Boolean(item) && typeof (item as { message?: unknown }).message === 'string')
      .map((item) => ({ field: String(item.field ?? ''), message: item.message }))
    : []
  let message = getApiErrorMessage(error)
  if (status === 403 && message === 'Demo mode is read-only') message = t('演示模式只读：这个操作会改动保存的数据')
  return { status, message, original: apiErrorOriginal(error), errors, ...(data?.problem && { problem: data.problem }), ...(data?.current && { current: data.current }), ...(typeof data?.replaced_by === 'string' && { replaced_by: data.replaced_by }) }
}

export async function fetchDefaults(ticker: string, signal?: AbortSignal): Promise<Defaults> {
  return (await api.get<Defaults>(`${BASE}/defaults`, { params: { ticker }, signal, ...SLOW })).data
}

/** Starts a parameter search (202); poll it with fetchSweep. */
export async function startSweep(body: SweepBody3): Promise<{ sweep_id: string; runs: number }> {
  return (await api.post(`${BASE}/sweeps`, body, SLOW)).data
}

export async function fetchSweep(id: string, signal?: AbortSignal): Promise<SearchSnapshot> {
  return (await api.get<SearchSnapshot>(`${BASE}/sweeps/${encodeURIComponent(id)}`, { signal, ...SLOW })).data
}

/** The searches made last, newest first; they outlive a restart. */
export async function fetchSweeps(signal?: AbortSignal): Promise<SweepList> {
  return (await api.get<SweepList>(`${BASE}/sweeps`, { signal, ...SLOW })).data
}

export async function cancelSweep(id: string): Promise<void> {
  await api.post(`${BASE}/sweeps/${encodeURIComponent(id)}/cancel`)
}

/** Puts a search that could not be stored into the records after all. */
export async function saveSweep(id: string): Promise<SearchSnapshot> {
  return (await api.post<SearchSnapshot>(`${BASE}/sweeps/${encodeURIComponent(id)}/save`, undefined, SLOW)).data
}

export async function cancelRun(id: string): Promise<RunSnapshot3> {
  return (await api.post(`${BASE}/runs/${encodeURIComponent(id)}/cancel`)).data
}

/** Starts the AI reading (202); its outcome appears in the run's `reflection`. */
export async function reflectRun(id: string): Promise<{ run_id: string; reflection: ReflectionSnapshot }> {
  return (await api.post(`${BASE}/runs/${encodeURIComponent(id)}/reflect`, undefined, SLOW)).data
}

/** The download link of a finished run: CSV (every table, headings in the language of the page) or JSON (the whole result). */
export function exportUrl(id: string, format: 'csv' | 'json' = 'csv'): string {
  return `/api${BASE}/runs/${encodeURIComponent(id)}/export?format=${format}${language() === 'en' ? '&lang=en' : ''}`
}

export async function deleteHistory(id: string): Promise<void> {
  await api.delete(`${BASE}/history/${encodeURIComponent(id)}`)
}

export async function fetchCacheStats(): Promise<CacheStats> {
  return (await api.get<CacheStats>(`${BASE}/data/cache`)).data
}

export interface CsvImportAnswer {
  symbol: string
  rows_imported: number
  filename: string | null
  adjust: string
  sorted_by_date?: boolean
  provisional_dates?: string[]
  provisional_note?: string
}

/** What an import would read in this file; nothing is stored. A file that cannot be taken is an answer with `problem`, not an error. */
export async function lookAtCsv(file: File): Promise<CsvLook> {
  const form = new FormData()
  form.append('file', file)
  return (await api.post<CsvLook>(`${BASE}/data/look-csv`, form, { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 60_000 })).data
}

/** Imports the daily bars of a CSV under `symbol` and `adjust`. `unit`: 'lots' when the file counts lots of 100 shares without saying so. */
export async function importBarsCsv(file: File, symbol: string, adjust: string, unit: '' | 'lots' = ''): Promise<CsvImportAnswer> {
  const form = new FormData()
  form.append('file', file)
  form.append('symbol', symbol)
  form.append('adjust', adjust)
  if (unit) form.append('volume_unit', unit)
  return (await api.post(`${BASE}/data/import-csv`, form, { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 60_000 })).data
}

export async function deleteCachedSymbol(symbol: string): Promise<{ deleted_rows: number }> {
  return (await api.delete(`${BASE}/data/cache/${encodeURIComponent(symbol)}`)).data
}

// -- a run

/** Starts a run from the bar, a draft or a rule. `replaces`: the run it takes the place of on the page, whose checks stop. */
export async function startRun3(body: RunBody3): Promise<{ run_id: string; status: string }> {
  return (await api.post(`${BASE}/runs`, body, SLOW)).data
}

/** What stands in the way of a run and what it would use. Reads only what is stored; writes and downloads nothing. */
export async function preflightRun(body: RunBody3, signal?: AbortSignal): Promise<Preflight> {
  return (await api.post<Preflight>(`${BASE}/runs/preflight`, body, { signal, ...SLOW })).data
}

/** A run's state, for polling: `result` stays null. */
export async function fetchRunState(id: string, signal?: AbortSignal): Promise<RunSnapshot3> {
  return (await api.get<RunSnapshot3>(`${run3(id)}?include_result=false`, { signal, ...SLOW })).data
}

/** A run with its result as the pages use it: without the daily tables that `series` holds already. */
export async function fetchRunPage(id: string, signal?: AbortSignal): Promise<RunSnapshot3> {
  return (await api.get<RunSnapshot3>(`${run3(id)}?view=page`, { signal, ...SLOW })).data
}

/** The checks that go on after a run is completed, with the figures they fill in. */
export async function fetchRunTrust(id: string, signal?: AbortSignal): Promise<TrustAnswer> {
  return (await api.get<TrustAnswer>(`${run3(id)}/trust`, { signal, ...SLOW })).data
}

/** Makes up the checks of a kept run that were cut short (`checks.state` 'stopped'); then they are followed as after a fresh run. 409: they cannot be. */
export async function finishChecks(id: string): Promise<RunSnapshot3> {
  return (await api.post<RunSnapshot3>(`${run3(id)}/checks`, undefined, SLOW)).data
}

/** The program's check of itself: the stored answer, nothing is run. */
export const SELFCHECK_KEY = [...BACKTEST_KEY, 'selfcheck'] as const
export async function fetchSelfCheck(signal?: AbortSignal): Promise<SelfCheck> {
  return (await api.get<SelfCheck>(`${BASE}/selfcheck`, { signal, ...SLOW })).data
}

/** Keeps a finished run that was made without saving, while the service still has it. */
export async function saveRun(id: string): Promise<{ run_id: string; saved: boolean }> {
  return (await api.post(`${run3(id)}/save`, undefined, SLOW)).data
}

// -- strategies

/** Every method that can be run or repaired: presets, examples, own rules and code. */
export async function fetchLibrary(signal?: AbortSignal): Promise<Library> {
  return (await api.get<Library>(`${BASE}/strategies/library`, { signal, ...SLOW })).data
}

/** Checks a text without saving it; `load` also loads code in the child process. */
export async function checkStrategy(body: CheckBody, signal?: AbortSignal): Promise<CheckAnswer> {
  return (await api.post<CheckAnswer>(`${BASE}/strategies/check`, body, { signal, ...SLOW })).data
}

export async function createStrategy(body: NewFileBody): Promise<StrategyFile> {
  return (await api.post<StrategyFile>(`${BASE}/strategies/files`, body, SLOW)).data
}

export async function fetchStrategyFile(id: string, signal?: AbortSignal): Promise<StrategyFile> {
  return (await api.get<StrategyFile>(strategyFile(id), { signal, ...SLOW })).data
}

/** Saves over the version the edit began from. 422: it does not pass its check (`refusal().problem`); 409: another one is there. */
export async function saveStrategy(id: string, body: SaveFileBody): Promise<StrategyFile> {
  return (await api.put<StrategyFile>(strategyFile(id), body, SLOW)).data
}

export async function deleteStrategy(id: string): Promise<{ deleted: string }> {
  return (await api.delete(strategyFile(id))).data
}

/** Gives up the text that could not be saved; the file itself stays as it is. */
export async function forgetStrategyDraft(id: string): Promise<StrategyFile> {
  return (await api.delete<StrategyFile>(`${strategyFile(id)}/draft`, SLOW)).data
}

export async function fetchVersions(id: string, signal?: AbortSignal): Promise<FileVersions> {
  return (await api.get<FileVersions>(`${strategyFile(id)}/versions`, { signal, ...SLOW })).data
}

export async function fetchVersion(id: string, sha256: string, signal?: AbortSignal): Promise<SourceBody> {
  return (await api.get<SourceBody>(`${strategyFile(id)}/versions/${encodeURIComponent(sha256)}`, { signal, ...SLOW })).data
}

// -- stored bars

export async function fetchCatalog(signal?: AbortSignal): Promise<Catalog> {
  return (await api.get<Catalog>(`${BASE}/data/catalog`, { signal, ...SLOW })).data
}

/** The last price of every stored stock, its change and the year behind it. */
export async function fetchQuotes(signal?: AbortSignal): Promise<Record<string, DataQuote | null>> {
  return (await api.get<{ quotes: Record<string, DataQuote | null> }>(`${BASE}/data/quotes`, { signal, ...SLOW })).data.quotes
}

/** The stored bars of one stock (the last ten years without `start`); `dates` is empty when there are none. */
export async function fetchSeries(ticker: string, start?: string, end?: string, signal?: AbortSignal, lines?: string): Promise<DataSeries> {
  return (await api.get<DataSeries>(`${BASE}/data/series/${encodeURIComponent(ticker)}`, { params: { start, end, lines: lines || undefined }, signal, ...SLOW })).data
}

/** What holding it was like: returns with dividends, by span and by year. */
export async function fetchStats(ticker: string, signal?: AbortSignal): Promise<DataStats> {
  return (await api.get<DataStats>(`${BASE}/data/stats/${encodeURIComponent(ticker)}`, { signal, ...SLOW })).data
}

/** Two to six stocks on one scale, with the correlation of their days. */
export async function fetchCompare(tickers: string[], start?: string, end?: string, signal?: AbortSignal): Promise<DataCompare> {
  return (await api.get<DataCompare>(`${BASE}/data/compare`, { params: { tickers: tickers.join(','), start, end }, signal, ...SLOW })).data
}

export async function fetchQuality(ticker: string, signal?: AbortSignal): Promise<DataQuality> {
  return (await api.get<DataQuality>(`${BASE}/data/quality/${encodeURIComponent(ticker)}`, { signal, ...SLOW })).data
}

/** `unasked`: the stocks whose dividends nobody asked for yet. */
export type UpdateWhat = string[] | 'all' | 'old' | 'unasked'
export interface UpdateHow {
  /** Older days too, from this one on. */
  start?: string
  /** The whole series anew, also what is stored already. */
  again?: true
}

/** Downloads what is missing (202); follow it with `fetchUpdate`. 'old': what an earlier version stored in another way (Catalog.old_note). */
export async function startUpdate(tickers: UpdateWhat, how: UpdateHow = {}): Promise<UpdateJob> {
  return (await api.post<UpdateJob>(`${BASE}/data/update`, { tickers, ...how }, SLOW)).data
}

/** Whether a jump that no source explains is a real one: his word counts from then on, and can be taken back. */
export async function sayRealMove(ticker: string, day: string, real: boolean): Promise<DataQuality> {
  return (await api.post<DataQuality>(`${BASE}/data/real-move`, { ticker, day, real }, SLOW)).data
}

/** His volumes are lots: they are stored as shares. */
export async function scaleVolume(ticker: string): Promise<void> {
  await api.post(`${BASE}/data/imported/volume`, { ticker }, SLOW)
}

/** POST /data/imported: 'download' removes his rows of this stock and starts an update (job). */
export interface ImportedAnswer { ticker: string; keep: 'import' | 'download'; job: UpdateJob | null }

/** Which prices of a stock are used from now on, when the imported ones and the download do not agree. 'download' removes the imported rows. */
export async function chooseImported(ticker: string, keep: ImportedAnswer['keep']): Promise<ImportedAnswer> {
  return (await api.post<ImportedAnswer>(`${BASE}/data/imported`, { ticker, keep }, SLOW)).data
}

export async function fetchUpdate(id: string, signal?: AbortSignal): Promise<UpdateJob> {
  return (await api.get<UpdateJob>(`${BASE}/data/update/${encodeURIComponent(id)}`, { signal, ...SLOW })).data
}

/** The update that is being made, else the last one since the service was started; null when there was none. */
export const LATEST_UPDATE_KEY = [...BACKTEST_KEY, 'update', 'latest'] as const
export async function fetchLatestUpdate(signal?: AbortSignal): Promise<UpdateJob | null> {
  return (await api.get<{ job: UpdateJob | null }>(`${BASE}/data/update`, { signal, ...SLOW })).data.job
}

/** Stops an update: the stock being read is finished, the waiting ones are left as they are. */
export async function cancelUpdate(id: string): Promise<UpdateJob> {
  return (await api.post<UpdateJob>(`${BASE}/data/update/${encodeURIComponent(id)}/cancel`, undefined, SLOW)).data
}

/** Deletes what Catalog.old lists; without a code all of it. */
export async function deleteOldSeries(ticker?: string): Promise<{ deleted_rows: number }> {
  return (await api.delete<{ deleted_rows: number }>(`${BASE}/data/old`, { params: { ticker }, ...SLOW })).data
}

export const barsCsvUrl = (ticker: string): string => `/api${BASE}/data/export/${encodeURIComponent(ticker)}.csv`

// -- records

export type HistorySort = '-created' | '-return' | '-excess' | '-sharpe' | 'drawdown'
export interface HistoryQuery {
  q?: string
  ticker?: string
  strategy?: string
  starred?: 1
  /** Only records of the old method. */
  era?: 'legacy'
  sort?: HistorySort
  limit?: number
  offset?: number
}

export async function fetchRecords(query: HistoryQuery = {}, signal?: AbortSignal): Promise<HistoryList3> {
  const { runs, ...rest } = (await api.get<HistoryList3>(`${BASE}/history`, { params: query, signal, ...SLOW })).data
  return { ...rest, runs: runs.map((row) => ({ ...row, title: plainTitle(row.title) })) }
}

/** Two to five runs on one scale, with what differs between them. */
export async function fetchOverlay(ids: string[], signal?: AbortSignal): Promise<Overlay> {
  const { runs, ...rest } = (await api.get<Overlay>(`${BASE}/history/overlay`, { params: { ids: ids.join(',') }, signal, ...SLOW })).data
  return { ...rest, runs: runs.map((run) => ({ ...run, title: plainTitle(run.title) })) }
}

/** 收藏 on or off; the answer says which it is now. */
export async function toggleStar(id: string): Promise<{ run_id: string; starred: boolean }> {
  return (await api.post(`${BASE}/history/${encodeURIComponent(id)}/star`)).data
}

export async function saveNote(id: string, notes: string): Promise<{ run_id: string; updated: boolean }> {
  return (await api.put(`${BASE}/history/${encodeURIComponent(id)}/notes`, { notes })).data
}

/** Runs a record again: with every setting as saved, or ('real') on traded prices, for a record made on the vendor's adjusted ones. */
export async function rerunRecord(id: string, prices: 'same' | 'real' = 'same', save = true): Promise<{ run_id: string; rerun_of: string; status: string }> {
  return (await api.post(`${BASE}/history/${encodeURIComponent(id)}/rerun`, { save, prices }, SLOW)).data
}

