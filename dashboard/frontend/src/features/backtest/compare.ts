// 几种方法一起比: the same instruments, dates, capital and costs with four simple methods, through the ordinary
// POST /runs (`save: false`, so nothing of it goes into 历史). Here: the link and the request, the queue that
// keeps two runs going at a time, the few figures kept of each run, the check that the runs of one instrument
// used the same days and data, and what the page says about them. Pure TypeScript so node tests can load it.
//
// The link holds what to run (see model.ts), never a run id: opening it asks for a click and runs again.
import { decSign } from '../ledger/decimal.ts'
import { backtestHref, checkNumber } from './model.ts'
import { adjustInline, pctText, ratioGap } from './result.ts'
import { MAX_TICKERS, linkTickers } from './sweep.ts'
import type { ApiRefusal, RunBody, RunSnapshot } from './types.ts'
import { t, tc } from '../../lib/i18n.ts'

export const HOLD = 'buy_and_hold'
/** In the order shown. All with their default parameters. */
export const COMPARE_METHODS = [HOLD, 'ma_trend', 'rsi_rebound', 'breakout'] as const
export type MethodId = (typeof COMPARE_METHODS)[number]
export const TIMING_METHODS = COMPARE_METHODS.filter((id) => id !== HOLD) as Exclude<MethodId, typeof HOLD>[]
export const METHOD_NAMES: Record<MethodId, string> = { buy_and_hold: t('一直持有'), ma_trend: t('均线趋势'), rsi_rebound: t('超跌反弹'), breakout: t('突破') }
/** What "default parameters" means, in words. */
export const METHOD_RULES: Record<MethodId, string> = {
  buy_and_hold: t('第一天买入，拿到最后'), ma_trend: t('站上 20 日均线买，跌破卖'),
  rsi_rebound: t('RSI 低于 30 买，高于 70、满 20 日或亏 8% 卖'), breakout: t('创 20 日新高买，跌破 10 日最低卖'),
}

/**
 * Bars before the period, the same for every method: left to itself each method takes its own number, the runs would
 * then read different bars, and their data could not be compared. 60 is what the service takes for these three.
 */
export const COMPARE_WARMUP = 60
/** Fewer completed trades than this say nothing about a method (the same bar as a search's verdict). */
export const FEW_TRADES = 5

// -------------------------------------------------------------------------------------------------
// The link and the request

export type ComparePeriod = '1y' | '3y' | '5y'

export interface CompareSpec {
  tickers: string[]
  period: ComparePeriod
  /** Per instrument, in its own currency; '' is the service's 100,000. */
  capital: string
}

export function compareHref(spec: CompareSpec): string {
  return backtestHref({ tab: 'quick', methods: 1, tickers: spec.tickers.join(','), period: spec.period, capital: spec.capital })
}

/** The comparison a link asks for; null when it is not a comparison link. */
export function parseCompare(query: URLSearchParams): CompareSpec | null {
  if (query.get('methods') !== '1') return null
  const period = query.get('period')
  return {
    tickers: linkTickers(query),
    period: period === '1y' || period === '5y' ? period : '3y',
    capital: (query.get('capital') ?? '').trim(),
  }
}

/** One specification, one key: what the results in memory are filed under. */
export const specKey = (spec: CompareSpec) => compareHref(spec)

export function checkCompare(spec: CompareSpec): { tickers?: string; capital?: string } {
  const errors: { tickers?: string; capital?: string } = {}
  if (!spec.tickers.length) errors.tickers = t('请先选一只股票')
  else if (spec.tickers.length > MAX_TICKERS) errors.tickers = t('一次最多比较 {most} 只，现在有 {count} 只', { most: MAX_TICKERS, count: spec.tickers.length })
  const problem = checkNumber(spec.capital, { label: t('本金'), min: 0, minExclusive: true, max: 1e12 })
  if (problem) errors.capital = problem
  return errors
}

export function compareBody(ticker: string, method: MethodId, spec: CompareSpec): RunBody {
  return {
    ticker, preset: method, period: spec.period, benchmark: 'none', warmup: COMPARE_WARMUP, save: false,
    ...(spec.capital.trim() ? { capital: Number(spec.capital) } : {}), // exact-ok: typed input to the request's number
  }
}

// -------------------------------------------------------------------------------------------------
// What is kept of a run

export interface MethodFigures {
  runId: string
  name: string | null
  currency: string
  capital: number | null
  first: string | null
  last: string | null
  adjust: string | null
  /** The hash of the bars the run read. */
  data: string | null
  demo: boolean
  total: number | null
  annual: number | null
  drawdown: number | null
  sharpe: number | null
  closed: number | null
  fills: number | null
  fees: number | null
  /** Why holding the stock was not possible (one lot costs more than the capital). */
  holdReason: string | null
  /** The net value per day; kept only when one instrument is compared (the chart). */
  curve: { dates: string[]; values: (number | null)[] } | null
}

const number = (value: unknown): number | null => (typeof value === 'number' && Number.isFinite(value) ? value : null)
const text = (value: unknown): string | null => (typeof value === 'string' && value ? value : null)

/** The figures the comparison shows, out of a finished run's answer; everything else of it is let go. */
export function figuresOf(snapshot: Pick<RunSnapshot, 'run_id' | 'result'>, withCurve: boolean): MethodFigures | null {
  const result = snapshot.result
  if (!result?.facts) return null
  const facts = result.facts
  const equity = result.equity ?? []
  return {
    runId: snapshot.run_id, name: text(facts.name), currency: facts.currency, capital: number(facts.capital),
    first: text(facts.first_date) ?? text(facts.period?.first_date), last: text(facts.last_date) ?? text(facts.period?.last_date),
    adjust: typeof facts.adjust === 'string' ? facts.adjust : null, data: text(result.manifest?.data_sha256), demo: Boolean(facts.demo),
    total: number(facts.total_return), annual: number(facts.annualized_return), drawdown: number(facts.max_drawdown),
    sharpe: number(result.metrics?.sharpe_ratio), closed: number(facts.closed_trades), fills: number(facts.fills), fees: number(facts.fees_total),
    holdReason: facts.same_stock_return === null || facts.same_stock_return === undefined ? text(facts.same_stock_reason) : null,
    curve: withCurve ? { dates: equity.map((row) => row.date), values: equity.map((row) => number(row.net_value)) } : null,
  }
}

// -------------------------------------------------------------------------------------------------
// The queue

export interface CellState {
  status: 'waiting' | 'running' | 'done' | 'failed' | 'stopped'
  /** Why it waits, failed or stopped. */
  note: string | null
  figures: MethodFigures | null
}

export type Cells = Record<string, CellState>

export const cellKey = (ticker: string, method: MethodId) => `${ticker}|${method}`

export interface Job { key: string; body: RunBody; withCurve: boolean }

export function compareJobs(spec: CompareSpec): Job[] {
  return spec.tickers.flatMap((ticker) => COMPARE_METHODS.map((method): Job => (
    { key: cellKey(ticker, method), body: compareBody(ticker, method, spec), withCurve: spec.tickers.length === 1 })))
}

export interface QueueDeps {
  start: (body: RunBody) => Promise<string>
  /** The run's state, with its figures once it has completed. */
  read: (runId: string) => Promise<RunSnapshot>
  cancel: (runId: string) => Promise<unknown>
  wait: (ms: number) => Promise<void>
  refusal: (error: unknown) => ApiRefusal
}

/**
 * One at a time. The engine works in one interpreter: two at once take longer together than one after the other,
 * and keep every other page waiting meanwhile. The service runs four, so the person's own backtest finds a place.
 */
export const MAX_ACTIVE = 1
const BUSY_WAIT = 1500
const POLL = 350
const NETWORK_TRIES = 4

/**
 * Runs the jobs, at most two at a time, and reports each change. A full service (429) is waited out, never shown as
 * an error; a refused job fails alone with the service's sentence. `stopped` ends the queue: the run in progress is
 * cancelled and what has not run is marked as stopped.
 */
export async function runJobs(jobs: Job[], deps: QueueDeps, onChange: (key: string, state: CellState) => void, stopped: () => boolean): Promise<void> {
  const queue = [...jobs]
  const set = (key: string, status: CellState['status'], note: string | null = null, figures: MethodFigures | null = null) => onChange(key, { status, note, figures })
  const unreachable = (error: unknown) => {
    const { status } = deps.refusal(error)
    return status === undefined || status >= 500
  }

  const begin = async (job: Job): Promise<string | null> => {
    for (let tries = 1; ; tries += 1) {
      if (stopped()) return null
      try {
        return await deps.start(job.body)
      } catch (error) {
        if (deps.refusal(error).status === 429) {
          tries = 0
          set(job.key, 'waiting', t('服务正忙，排队等空位'))
        } else if (!unreachable(error) || tries >= NETWORK_TRIES) throw error
        await deps.wait(BUSY_WAIT)
      }
    }
  }

  const finish = async (job: Job, id: string): Promise<void> => {
    for (let misses = 0; ;) {
      if (stopped()) {
        await deps.cancel(id).catch(() => undefined)
        set(job.key, 'stopped', t('已停止'))
        return
      }
      let snapshot: RunSnapshot
      try {
        snapshot = await deps.read(id)
        misses = 0
      } catch (error) {
        if (deps.refusal(error).status === 404) return set(job.key, 'failed', t('服务重启过，这次回测没有跑完，请再比较一次'))
        misses += 1
        if (!unreachable(error) || misses >= NETWORK_TRIES) throw error
        await deps.wait(BUSY_WAIT)
        continue
      }
      if (snapshot.status === 'completed') {
        const figures = figuresOf(snapshot, job.withCurve)
        return figures ? set(job.key, 'done', null, figures) : set(job.key, 'failed', t('服务没有返回结果'))
      }
      if (snapshot.status === 'failed') return set(job.key, 'failed', snapshot.error?.message ?? t('服务没有给出原因'))
      if (snapshot.status === 'cancelled') return set(job.key, 'stopped', t('已停止'))
      await deps.wait(POLL)
    }
  }

  const work = async () => {
    for (let job = queue.shift(); job; job = queue.shift()) {
      if (stopped()) {
        set(job.key, 'stopped', t('已停止'))
        continue
      }
      set(job.key, 'running')
      try {
        const id = await begin(job)
        if (id === null) set(job.key, 'stopped', t('已停止'))
        else await finish(job, id)
      } catch (error) {
        set(job.key, 'failed', deps.refusal(error).message)
      }
    }
  }
  await Promise.all(Array.from({ length: MAX_ACTIVE }, work))
}

// -------------------------------------------------------------------------------------------------
// Reading the results

export interface MethodCell extends CellState {
  method: MethodId
  /** Return minus that of 一直持有, as a ratio; null when either is missing or they must not be compared. */
  gap: string | null
  /** No order was filled: there is nothing to compare, and the return of 0 is not a result. */
  idle: boolean
  /** Fewer completed trades than FEW_TRADES. */
  few: boolean
}

export interface CompareRow {
  ticker: string
  name: string | null
  currency: string | null
  hold: MethodCell
  cells: MethodCell[]
  /** All four have ended, one way or another. */
  settled: boolean
  /** What differs between the runs (dates, adjustment, data): their returns are then not compared. */
  mismatch: string[]
  /** Why nothing can be compared for this instrument (it could not be bought, or holding it failed). */
  problem: string | null
}

const named = (methods: MethodId[]) => methods.map((id) => METHOD_NAMES[id]).join(t('、'))

/** What the runs of one instrument do not have in common, in words; empty when they can be compared. */
export function mismatches(done: { method: MethodId; figures: MethodFigures }[]): string[] {
  const out: string[] = []
  const differ = (what: string, read: (figures: MethodFigures) => string | null, show: (value: string) => string) => {
    const groups = new Map<string | null, MethodId[]>()
    for (const { method, figures } of done) {
      const value = read(figures)
      groups.set(value, [...(groups.get(value) ?? []), method])
    }
    if (groups.has(null)) out.push(t('{methods} 没有记录{what}，无法核对', { methods: named(groups.get(null)!), what }))
    else if (groups.size > 1) out.push(t('{what}不同：{list}', { what, list: [...groups].map(([value, methods]) => `${named(methods)} ${show(value!)}`).join(t('；')) }))
  }
  differ(tc('inline', '起止日期'), (item) => (item.first && item.last ? t('{first} 至 {last}', { first: item.first, last: item.last }) : null), (value) => value)
  differ(tc('inline', '复权方式'), (item) => item.adjust, adjustInline)
  differ(tc('inline', '行情数据'), (item) => item.data, (value) => t('指纹 {value}', { value: value.slice(0, 8) }))
  return out
}

const EMPTY: CellState = { status: 'waiting', note: null, figures: null }

export function compareRow(ticker: string, cells: Cells): CompareRow {
  const states = COMPARE_METHODS.map((method) => ({ method, ...(cells[cellKey(ticker, method)] ?? EMPTY) }))
  const done = states.flatMap(({ method, figures }) => (figures ? [{ method, figures }] : []))
  const hold = states[0]
  const mismatch = mismatches(done)
  const idle = (figures: MethodFigures | null) => figures !== null && !figures.fills
  const problem = hold.status === 'failed' ? t('一直持有没有跑成：{note}', { note: hold.note })
    : idle(hold.figures) ? hold.figures!.holdReason ?? t('一直持有没有买入，没有可以比较的基准') : null
  const read = (state: (typeof states)[number]): MethodCell => ({
    ...state,
    idle: idle(state.figures),
    few: state.method !== HOLD && state.figures !== null && (state.figures.closed ?? 0) < FEW_TRADES,
    gap: state.method === HOLD || mismatch.length || problem || idle(state.figures) ? null : ratioGap(state.figures?.total, hold.figures?.total),
  })
  const known = done[0]?.figures
  return {
    ticker, name: known?.name ?? null, currency: known?.currency ?? null, hold: read(hold), cells: states.slice(1).map(read),
    settled: states.every((state) => state.status !== 'waiting' && state.status !== 'running'), mismatch, problem,
  }
}

export const compareRows = (spec: CompareSpec, cells: Cells): CompareRow[] => spec.tickers.map((ticker) => compareRow(ticker, cells))

/** How many of the runs have ended. */
export function compareProgress(spec: CompareSpec, cells: Cells): { done: number; total: number } {
  const keys = compareJobs(spec).map((job) => job.key)
  return { done: keys.filter((key) => !['waiting', 'running'].includes((cells[key] ?? EMPTY).status)).length, total: keys.length }
}

const ahead = (cell: MethodCell) => decSign(cell.gap) === 1

/**
 * What a finished comparison of one instrument says, a sentence each. Nothing is ranked when the runs differ in
 * dates or data, and a method with a handful of trades is named as such whatever it earned.
 */
export function compareReading(row: CompareRow): string[] {
  if (row.problem) return [row.problem]
  if (row.mismatch.length) return [t('几次回测用的日期或数据不一样，不能排出高低。')]
  const compared = row.cells.filter((cell) => cell.gap !== null)
  if (!compared.length) return [t('没有可以和一直持有比较的结果。')]
  const held = pctText(row.hold.figures?.total)
  const list = (cells: MethodCell[], show: (cell: MethodCell) => string) => cells.map((cell) => t('{name}（{value}）', { name: METHOD_NAMES[cell.method], value: show(cell) })).join(t('、'))
  const better = compared.filter(ahead)
  const out = [better.length
    ? t('这段时间里跑赢一直持有（{held}）的有：{list}。', { held, list: list(better, (cell) => pctText(cell.figures?.total)) })
    : compared.length === TIMING_METHODS.length ? t('这段时间里，三个方法都没有跑赢一直持有（{held}）。', { held })
      : t('这段时间里，{methods}没有跑赢一直持有（{held}）。', { methods: named(compared.map((cell) => cell.method)), held })]
  const few = compared.filter((cell) => cell.few)
  if (few.length) out.push(t('{list}，结果多半是运气。', { list: few.map((cell) => t('{name}只完成 {trades} 笔交易', { name: METHOD_NAMES[cell.method], trades: cell.figures?.closed ?? 0 })).join(t('，')) }))
  const depth = row.hold.figures?.drawdown
  const milder = compared.filter((cell) => decSign(ratioGap(cell.figures?.drawdown, depth)) === 1)
  if (milder.length) out.push(t('最大回撤比一直持有（{held}）浅的：{list}。', { held: pctText(depth), list: list(milder, (cell) => pctText(cell.figures?.drawdown)) }))
  const idle = row.cells.filter((cell) => cell.idle)
  if (idle.length) out.push(t('{methods}一次都没有交易。', { methods: named(idle.map((cell) => cell.method)) }))
  return out
}

/** For several instruments: on how many of them each method did better than holding, out of those it can be compared on. */
export function methodTally(rows: CompareRow[]): { method: MethodId; ahead: number; compared: number }[] {
  return TIMING_METHODS.map((method, index) => {
    const compared = rows.map((row) => row.cells[index]).filter((cell) => cell.gap !== null)
    return { method, ahead: compared.filter(ahead).length, compared: compared.length }
  })
}

/** The full backtest of one cell: the run while the service keeps it, and the same settings to run it again. */
export function cellHref(ticker: string, cell: MethodCell, spec: CompareSpec): string {
  return backtestHref({ run: cell.figures?.runId, ticker, preset: cell.method, period: spec.period, capital: spec.capital, warmup: COMPARE_WARMUP })
}

/** The days of the first run of the comparison that has them, and its capital as the service took it. */
export function compareSpan(rows: CompareRow[]): { first: string; last: string } | null {
  for (const row of rows) {
    const figures = row.hold.figures ?? row.cells.find((cell) => cell.figures)?.figures
    if (figures?.first && figures.last) return { first: figures.first, last: figures.last }
  }
  return null
}

export const FIXED_NOTICE = t('从几个方法里挑最好的，本身就是在同一段历史上挑选，不代表以后有效。')

/** A run's net value as its change against the capital, for the chart's readout. */
export const changeOf = (value: number | null): string | null => (value === null ? null : ratioGap(value, 1))
