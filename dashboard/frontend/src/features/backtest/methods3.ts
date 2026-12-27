// 比方法: the same stocks, days and capital with several methods of the library, through the ordinary POST /runs with `save: false`, one after
// the other, so that the person's own run always finds a place. Here: the requests, the queue, the few figures kept of each run and what can
// be said about them. A row always has holding the stock beside it, because in a rising stock every method looks good. Pure TypeScript.
import { t } from '../../lib/i18n.ts'
import type { CoreRow, LibraryItem, RunBody3, RunSnapshot3, Trust } from './contract.ts'
import { methodOf, periodText, type FieldErrors3, type Period3 } from './form3.ts'
import { checkNumber, customPeriod } from './model.ts'
import { comparedValues, comparedWith } from './result3.ts'
import { MAX_TICKERS, linkTickers, median, searchable } from './search3.ts'

export interface MethodsForm {
  tickers: string[]
  /** Ids of the library, in the order chosen. */
  methods: string[]
  period: Period3
  start: string
  end: string
  capital: string
}

export const EMPTY_METHODS: MethodsForm = { tickers: [], methods: [], period: '3y', start: '', end: '', capital: '' }
/** 48 runs are ten minutes of a small machine. */
export const MAX_METHODS = 8
export const HOLD = 'buy_and_hold'
/** Bars before the period, the same for every method: with its own number each would start on another day. */
export const WARMUP = 120

/** The methods a comparison starts with: the ready ones that go in and out by a rule. */
export const firstMethods = (library: LibraryItem[]): string[] => library.filter((item) => item.kind === 'preset' && item.id !== HOLD && searchable(item)).slice(0, 3).map(({ id }) => id)
/** Holding is in every comparison, so it is not one of the choices. */
export const comparable = (library: LibraryItem[]): LibraryItem[] => library.filter((item) => item.id !== HOLD && !item.params.some(({ type }) => type === 'date'))

export function methodsPath(form: MethodsForm): string {
  const query = new URLSearchParams({ mode: 'methods' })
  const put = (key: string, value: string) => { if (value) query.set(key, value) }
  put('tickers', form.tickers.join(','))
  put('with', form.methods.join(','))
  put('period', form.period)
  if (form.period === 'custom') { put('start', form.start); put('end', form.end) }
  put('capital', form.capital.trim())
  return `/backtest/search?${query}`
}

/** What an address asks for, on top of the form kept; null when it is not one of a comparison. */
export function readMethods(query: URLSearchParams, base: MethodsForm = EMPTY_METHODS): MethodsForm | null {
  if (query.get('mode') !== 'methods') return null
  const tickers = linkTickers(query).slice(0, MAX_TICKERS)
  const methods = [...new Set((query.get('with') ?? '').split(',').map((id) => id.trim()).filter(Boolean))].slice(0, MAX_METHODS)
  const period = (['1y', '3y', '5y', '10y', 'custom'] as const).find((value) => value === query.get('period'))
  return {
    tickers: tickers.length ? tickers : base.tickers, methods: methods.length ? methods : base.methods, period: period ?? base.period,
    start: query.get('start') ?? base.start, end: query.get('end') ?? base.end, capital: query.get('capital') ?? base.capital,
  }
}

export interface Job { key: string; ticker: string; method: string; body: RunBody3 }

export function checkMethods(form: MethodsForm, library: LibraryItem[]): { jobs: Job[] | null; errors: FieldErrors3 & Record<string, string> } {
  const errors: Record<string, string> = {}
  if (!form.tickers.length) errors.tickers = t('请先选一只股票')
  const items = form.methods.map((id) => methodOf(library, { kind: 'strategy', id }))
  if (!form.methods.length) errors.method = t('请选择一个方法')
  const gone = items.findIndex((item) => !item)
  if (gone >= 0) errors.method = t('方法 {name} 现在没有了，请另选一个', { name: form.methods[gone] })
  const capital = form.capital.trim()
  const poor = capital ? checkNumber(capital, { label: t('本金'), min: 0, minExclusive: true, max: 1e12 }) : null
  if (poor) errors.capital = poor
  const span = form.period === 'custom' ? customPeriod(form, errors) : {}
  if (Object.keys(errors).length) return { jobs: null, errors }
  const jobs = form.tickers.flatMap((ticker) => (items as LibraryItem[]).map((item): Job => ({
    key: cellKey(ticker, item.id), ticker, method: item.id,
    body: {
      ticker, ...(item.kind === 'preset' ? { preset: item.id } : { strategy: item.id }), period: form.period, ...span, warmup: WARMUP, benchmark: 'none', save: false, cost_model: 'size',
      ...(capital ? { capital: Number(capital) } : {}), // exact-ok: typed input to the request's number
    },
  })))
  return { jobs, errors }
}

export const cellKey = (ticker: string, method: string): string => `${ticker}|${method}`

// ---- what is kept of a run

export interface MethodFigures {
  runId: string; ticker: string; name: string | null; currency: string
  first: string; last: string; data: string | null
  /** hold: what the method is compared with; priced: why that is the price and not an account that always holds. */
  own: CoreRow; hold: CoreRow | null; priced: string | null; same: CoreRow | null
  trust: Trust['verdict'] | null
  /** Net value over capital, and that of holding, from the first day an order could be filled. */
  dates: string[]; net: (number | null)[]; held: (number | null)[]
}

export interface MethodCell { status: 'waiting' | 'running' | 'done' | 'failed' | 'stopped'; note: string | null; figures: MethodFigures | null }
export type MethodCells = Record<string, MethodCell>

export function figuresOf(snapshot: RunSnapshot3): MethodFigures | null {
  const result = snapshot.result
  if (!result?.core || !result.series) return null
  const { series, facts, core } = result
  const begin = Math.max(0, series.window - 1)
  const capital = facts.capital
  const over = (values: (number | null)[]) => values.slice(begin).map((value) => (value === null || !capital ? null : value / capital))
  return {
    runId: snapshot.run_id, ticker: facts.ticker, name: facts.name ?? null, currency: facts.currency, first: facts.first_date ?? series.dates[begin], last: facts.last_date ?? series.dates[series.dates.length - 1], data: result.manifest?.data_sha256 ?? null,
    own: core.strategy, hold: comparedWith(core), priced: core.hold?.usable === false && core.stock ? core.hold.note ?? '' : null, same: core.same_exposure, trust: result.trust?.verdict ?? null, dates: series.dates.slice(begin), net: over(series.equity), held: over(comparedValues(result)),
  }
}

// ---- the queue

export interface QueueDeps {
  start: (body: RunBody3) => Promise<string>
  /** The state alone while it runs. */
  state: (runId: string) => Promise<RunSnapshot3>
  read: (runId: string) => Promise<RunSnapshot3>
  cancel: (runId: string) => Promise<unknown>
  wait: (ms: number) => Promise<void>
  refusal: (error: unknown) => { status?: number; message: string }
}

const BUSY = 1500
const POLL = 350
const TRIES = 4

/** Runs the jobs one after the other and reports each change. A full service (429) is waited out; a refused job fails alone, in the service's words. */
export async function runQueue(jobs: Job[], deps: QueueDeps, onChange: (key: string, cell: MethodCell) => void, stopped: () => boolean): Promise<void> {
  const away = (error: unknown) => {
    const { status } = deps.refusal(error)
    return status === undefined || status >= 500 || status === 429
  }
  const patient = async <T>(act: () => Promise<T>, busy?: () => void): Promise<T> => {
    for (let tries = 1; ; tries += 1) {
      try {
        return await act()
      } catch (error) {
        const full = deps.refusal(error).status === 429
        if (stopped() || !away(error) || (tries >= TRIES && !full)) throw error
        if (full) {
          tries = 0
          busy?.()
        }
        await deps.wait(BUSY)
      }
    }
  }
  for (const { key, body } of jobs) {
    const say = (status: MethodCell['status'], note: string | null = null, figures: MethodFigures | null = null) => onChange(key, { status, note, figures })
    if (stopped()) {
      say('stopped')
      continue
    }
    say('running')
    try {
      const id = await patient(() => deps.start(body), () => say('waiting', t('服务正忙，排队等空位')))
      say('running')
      for (;;) {
        if (stopped()) {
          await deps.cancel(id).catch(() => undefined)
          say('stopped')
          break
        }
        const { status, error } = await patient(() => deps.state(id))
        if (status === 'completed') {
          const figures = figuresOf(await patient(() => deps.read(id)))
          if (figures) say('done', null, figures)
          else say('failed', t('服务没有返回结果'))
          break
        }
        if (status === 'failed' || status === 'cancelled') {
          say(status === 'failed' ? 'failed' : 'stopped', error?.message ?? null)
          break
        }
        await deps.wait(POLL)
      }
    } catch (error) {
      say(stopped() ? 'stopped' : 'failed', deps.refusal(error).status === 404 ? t('服务重启过，这一次没有跑完') : deps.refusal(error).message)
    }
  }
}

// ---- reading them

/** Why the runs of one stock must not be compared; null when they can be. */
export function apart(cells: MethodFigures[]): string | null {
  const days = new Set(cells.map(({ first, last }) => `${first}|${last}`))
  if (days.size > 1) return t('几次回测的起止日期不一样，收益不能直接比。')
  const data = new Set(cells.map((cell) => cell.data))
  return data.size > 1 ? t('跑到一半时行情更新过，几次回测用的数据不一样，请再比一次。') : null
}

/** What a method did over several stocks: the middle of its return beyond the same exposure, and on how many it was ahead. */
export function overStocks(cells: (MethodFigures | null)[]): { middle: number | null; ahead: number; of: number } {
  const over = cells.flatMap((cell) => (cell?.own.total_return != null && cell.same?.total_return != null && cell.own.closed_trades ? [cell.own.total_return - cell.same.total_return] : []))
  return { middle: median(over), ahead: over.filter((value) => value > 0).length, of: over.length }
}

/** "3 种方法，2 只股票，近3年". */
export const methodsTitle = (form: MethodsForm): string => t('{methods} 种方法 · {stocks} 只股票 · {period}', { methods: form.methods.length, stocks: form.tickers.length, period: periodText(form) })
