// 找参数, version 3: which numbers to try for any strategy of the library, the request, the address that holds the whole form, and what the
// answer says beside its verdict: whether the picked setting stands alone, whether the order of the first part held in the second. The page
// must never let a lucky setting look like a finding, so these readings are made here, where they can be tested. Pure TypeScript (no `@/`
// imports, no JSX) so node tests can load it.
import { t, tc } from '../../lib/i18n.ts'
import type { CostModel, LibraryItem, Note, Param, RunBody3, SweepBody3, SweepKept, SweepStock, SweepVerdict, Trust, WalkForward } from './contract.ts'
import { PERIODS3, checkParam, methodOf, plainLabel, type FieldErrors3, type Form3, type Period3 } from './form3.ts'
import { checkNumber, customPeriod, linkCode } from './model.ts'

export type Value = number | string | boolean
export type SweepMetric = SweepBody3['metric']

/** The limits of the service, said while typing. */
export const MAX_TICKERS = 6
export const MAX_COMBOS = 60
const MAX_RUNS = 240
/** With one setting: nothing is picked, so many stocks can be looked at together. */
export const MAX_STOCKS = 30

/** How much of the stretch the setting is picked on; the rest only checks it. */
export const SPLITS: { value: '60' | '70' | '80'; label: string; ratio: number }[] = [
  { value: '60', label: '60%', ratio: 0.6 }, { value: '70', label: '70%', ratio: 0.7 }, { value: '80', label: '80%', ratio: 0.8 },
]

// -------------------------------------------------------------------------------------------------
// The values to try, as typed

const NUMBER = '-?\\d+(?:\\.\\d+)?'
const GAP = /[\s,，、;；]+/y
/** "5-60 步长 5", "5~60/5", "5 到 60 每 5", "5 to 60 step 5"; without a step one is chosen. */
// zh-ok: what a person may type in either language
const RANGE = new RegExp(`(${NUMBER})\\s*%?\\s*(?:-|–|—|~|～|\\.\\.|到|至|to)\\s*(${NUMBER})\\s*%?(?:\\s*(?:/|步长|每隔|每|step|by)\\s*(${NUMBER})\\s*%?)?(?![\\d.])`, 'iy')
const ONE = new RegExp(`(${NUMBER})\\s*%?(?![\\d.])`, 'y')

/** 1, 2, 5, 10, 20, 50 …: the nearest that is not smaller. */
export function niceStep(value: number): number {
  if (!(value > 0)) return 1
  const power = 10 ** Math.floor(Math.log10(value) + 1e-9) // exact-ok: the size of a step
  for (const lead of [1, 2, 5]) if (lead * power >= value * (1 - 1e-9)) return tidy(lead * power)
  return tidy(10 * power)
}

const tidy = (value: number): number => Number(value.toFixed(6)) // exact-ok: evenly spaced candidates, without the dust of binary numbers

export type Tried = { values: Value[]; problem: null } | { values: Value[]; problem: string }

/** What a field holds, as values in rising order, each once; or what is wrong with it. Empty: nothing to try, the method's own value. */
export function readTried(param: Param, text: string): Tried {
  const wrong = (problem: string): Tried => ({ values: [], problem })
  if (param.type === 'boolean') return { values: ['true', 'false'].filter((word) => text.split(',').includes(word)).map((word) => word === 'true'), problem: null }
  if (param.type === 'choice') return { values: (param.choices ?? []).map(({ value }) => value).filter((value) => text.split(',').includes(value)), problem: null }
  const typed = text.normalize('NFKC').trim()
  const out: number[] = []
  let at = 0
  const next = (pattern: RegExp) => {
    pattern.lastIndex = at
    const found = pattern.exec(typed)
    if (found) at = pattern.lastIndex
    return found
  }
  while (at < typed.length) {
    if (next(GAP)) continue
    const range = next(RANGE)
    if (range) {
      const [from, to] = [Number(range[1]), Number(range[2])] // exact-ok: typed input to the request's numbers
      if (to < from) return wrong(t('{from} 到 {to}：前面的数应该更小', { from, to }))
      const least = param.type === 'integer' ? 1 : param.step ?? 0
      const step = range[3] ? Number(range[3]) : Math.max(least, niceStep((to - from) / 8)) // exact-ok: typed input to the request's number
      if (!(step > 0)) return wrong(t('步长要大于 0'))
      const count = Math.floor((to - from) / step + 1e-9) // exact-ok: how many steps fit in the typed range
      if (count >= MAX_COMBOS) return wrong(t('这一段有 {count} 个数，太多了，步长写大一点', { count: count + 1 }))
      for (let step_ = 0; step_ <= count; step_ += 1) out.push(tidy(from + step_ * step))
      continue
    }
    const one = next(ONE)
    if (!one) return wrong(t('看不懂“{part}”，写成 5, 10, 20 或 5-60 步长 5', { part: typed.slice(at).split(/[\s,，、;；]+/)[0] }))
    out.push(Number(one[1])) // exact-ok: typed input to the request's number
  }
  const values = [...new Set(out)].sort((a, b) => a - b)
  for (const value of values) {
    const problem = checkParam(param, String(value))
    if (problem) return wrong(problem)
  }
  return { values, problem: null }
}

/** The parameters a search can vary: everything but a day. */
export const tryable = (item: Pick<LibraryItem, 'params'> | null): Param[] => (item?.params ?? []).filter(({ type }) => type !== 'date')

/** A method with a day to enter on has nothing to repeat in the second part. */
export const searchable = (item: Pick<LibraryItem, 'params' | 'problem'>): boolean => item.problem === null && !item.params.some(({ type }) => type === 'date')

/** Five values around a parameter's own one, inside its limits: enough to see whether the numbers beside it do as well. */
export function around5(param: Param): number[] {
  const own = param.default
  if (typeof own !== 'number' || own <= 0) return []
  const whole = param.type === 'integer'
  const [low, high] = [param.min ?? -Infinity, param.max ?? Infinity]
  // Between two limits (a level from 5 to 50) the same distance up and down, else (days) a share of itself.
  const even = high <= 2.6 * own
  const step = niceStep(own / 6)
  const near = even ? [-2, -1, 0, 1, 2].map((far) => own + far * step) : [0.5, 1, 1.5, 2, 3].map((times) => own * times)
  const rounded = near.map((value) => (value === own ? own : whole ? Math.round(value >= 20 && !even ? Math.round(value / 5) * 5 : value) : tidy(value))) // exact-ok: candidates to begin with
  return [...new Set(rounded.filter((value) => value >= low && value <= high && value > 0))]
}

/** What a method starts with: its first two numbers around their own values, everything else as it is. */
export function firstTry(item: Pick<LibraryItem, 'id' | 'params'> | null): Record<string, string> {
  const known = item && FIRST[item.id]
  if (known && Object.keys(known).every((key) => item.params.some((param) => param.key === key))) return { ...known }
  const numbers = tryable(item).map((param) => [param.key, around5(param)] as const).filter(([, values]) => values.length > 1).slice(0, 2)
  return Object.fromEntries(numbers.map(([key, values]) => [key, values.join(', ')]))
}

/** "10-60 步长 10", in the language of the page. */
export const rangeText = (from: number | string, to: number | string, step: number | string): string => t('{from}-{to} 步长 {step}', { from, to, step })

const FIRST: Record<string, Record<string, string>> = {
  ma_trend: { period: rangeText(10, 60, 10) }, rsi_rebound: { buy_below: rangeText(20, 35, 5), sell_above: rangeText(60, 80, 10) }, breakout: { high_days: '20, 40, 60, 120', low_days: '10, 20, 40' },
}

/** "5 10 15 20 25 30", or the ends when there are many. */
export function valuesText(param: Param, values: Value[]): string {
  const shown = values.map((value) => valueText(param, value))
  return shown.length > 14 ? `${shown.slice(0, 6).join(' ')} … ${shown.slice(-3).join(' ')}` : shown.join(' ')
}

/** One value as the page writes it: 开, the label of a choice, 8%. */
export function valueText(param: Param | null, value: unknown): string {
  if (value === null || value === undefined) return tc('inline', '默认')
  if (typeof value === 'boolean') return value ? t('开') : t('关')
  const label = param?.choices?.find((choice) => choice.value === value)?.label
  return label ?? `${value}${param?.unit === '%' ? '%' : ''}`
}

// -------------------------------------------------------------------------------------------------
// The form, its address and its request

export interface SearchForm {
  tickers: string[]
  method: Form3['method']
  /** As typed, by parameter; for a choice or a switch the chosen values with commas between. */
  values: Record<string, string>
  period: Period3
  start: string
  end: string
  trainPercent: '60' | '70' | '80'
  metric: SweepMetric
  capital: string
}

export const EMPTY_SEARCH: SearchForm = { tickers: [], method: null, values: {}, period: '5y', start: '', end: '', trainPercent: '70', metric: 'sharpe_ratio', capital: '' }

/** How "better" is meant, in the order offered. */
export const AIMS: { value: SweepMetric; label: string; short: string }[] = [
  { value: 'sharpe_ratio', label: t('夏普比率（收益除以波动）'), short: t('夏普比率') },
  { value: 'total_return', label: t('收益'), short: t('收益') },
  { value: 'calmar_ratio', label: t('收益回撤比（年化除以最大回撤）'), short: t('收益回撤比') },
]
export const aimShort = (metric: SweepMetric): string => AIMS.find(({ value }) => value === metric)!.short

/** "600519, 0700.HK AAPL" as codes, each once. */
export const readCodes = (text: string): string[] => [...new Set(text.split(/[\s,，、;；]+/).map((item) => item.trim().toUpperCase()).filter(Boolean))]
/** The codes in an address, without text no code can be. */
export const linkTickers = (query: URLSearchParams): string[] => readCodes(query.get('tickers') ?? query.get('ticker') ?? '').filter((code) => linkCode(code) !== null && /^[\w:.^=-]+$/.test(code))

const GRID = 'grid.'
const OWN = 'default'
/** An address is the same in both languages: "10-60/10,120". */
// zh-ok: the same words, on their way into an address
const asLinked = (text: string): string => text.normalize('NFKC').trim().replace(/\s*(?:\/|步长|每隔|每|step|by)\s*/gi, '/').replace(/\s*(?:-|–|—|~|～|\.\.|到|至|to)\s*(?=\d)/gi, '-').replace(/[\s,，、;；]+/g, ',')
const asTyped = (text: string): string => text.split(',').filter(Boolean).map((part) => part.replace(/^(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\/(\d+(?:\.\d+)?)$/, (_, from: string, to: string, step: string) => rangeText(from, to, step))).join(', ')

/** The address of a form; with `id` it also opens that search. */
export function searchPath(form: SearchForm, id?: string | null): string {
  const query = new URLSearchParams()
  const put = (key: string, value: string) => { if (value) query.set(key, value) }
  put('tickers', form.tickers.join(','))
  if (form.method) put(form.method.kind, form.method.id)
  for (const [key, text] of Object.entries(form.values)) query.set(`${GRID}${key}`, asLinked(text) || OWN)
  put('period', form.period)
  if (form.period === 'custom') { put('start', form.start); put('end', form.end) }
  put('train', form.trainPercent)
  put('metric', form.metric)
  put('capital', form.capital.trim())
  put('sweep', id ?? '')
  return `/backtest/search?${query}`
}

/**
 * A run on to the question it leaves open: the numbers around its method's own, chosen on the first part of its days and tried on the rest. One
 * year is too short to be cut in two, so it becomes five. null: the method has nothing to choose.
 */
export function searchAfter(form: Pick<Form3, 'ticker' | 'method' | 'period' | 'start' | 'end' | 'capital'>, item: LibraryItem | null): string | null {
  if (!item || !searchable(item)) return null
  const values = firstTry(item)
  if (!Object.keys(values).length) return null
  const { ticker, method, period, start, end, capital } = form
  return searchPath({ ...EMPTY_SEARCH, tickers: [ticker], method, values, period: period === '1y' ? '5y' : period, start, end, capital })
}

/** The address of a search that was made before: its own answer says what it was made with. */
export const openedPath = (id: string): string => `/backtest/search?${new URLSearchParams({ sweep: id })}`

/**
 * The form an address holds, on top of the one kept; null when it names neither a stock nor a method. One that names a method names its numbers
 * too: without any it is to begin with the usual ones, not with what was tried here before.
 */
export function readSearch(query: URLSearchParams, base: SearchForm = EMPTY_SEARCH): SearchForm | null {
  const tickers = linkTickers(query)
  const [preset, strategy] = [query.get('preset')?.trim(), query.get('strategy')?.trim()]
  if (!tickers.length && !preset && !strategy) return null
  const pick = <T extends string>(key: string, allowed: readonly T[], usual: T): T => allowed.find((value) => value === query.get(key)) ?? usual
  const method = preset ? { kind: 'preset' as const, id: preset } : strategy ? { kind: 'strategy' as const, id: strategy } : base.method
  const given = [...query].filter(([key]) => key.startsWith(GRID)).map(([key, value]) => [key.slice(GRID.length), value === OWN ? '' : asTyped(value)])
  const capital = (query.get('capital') ?? '').trim()
  return {
    tickers: tickers.length ? tickers.slice(0, MAX_STOCKS) : base.tickers, method,
    values: given.length ? Object.fromEntries(given) : preset || strategy ? {} : base.values,
    period: pick('period', PERIODS3.map(({ value }) => value), base.period), start: query.get('start') ?? '', end: query.get('end') ?? '',
    trainPercent: pick('train', SPLITS.map(({ value }) => value), base.trainPercent), metric: pick('metric', AIMS.map(({ value }) => value), base.metric), capital,
  }
}

export interface SearchCheck {
  body: SweepBody3 | null
  errors: FieldErrors3 & Record<string, string>
  /** What each parameter will be tried with. */
  tried: Record<string, Value[]>
  combos: number
  /** Backtests in all. */
  runs: number
  /** One setting on several stocks: each has one run over the whole time, nothing is picked. */
  spread: boolean
}

export function checkSearch(form: SearchForm, library: LibraryItem[]): SearchCheck {
  const errors: Record<string, string> = {}
  const item = methodOf(library, form.method)
  if (!form.tickers.length) errors.tickers = t('请先选一只股票')
  if (!item) errors.method = t('请选择一个方法')
  else if (item.problem) errors.method = t('这个方法现在不能运行：{problem}', { problem: item.problem.message })
  else if (!searchable(item)) errors.method = t('这个方法只买一次，没有可以反复检验的地方，请换一个')
  const tried: Record<string, Value[]> = {}
  for (const param of tryable(item)) {
    const { values, problem } = readTried(param, form.values[param.key] ?? '')
    if (problem) errors[`param:${param.key}`] = problem
    else if (values.length) tried[param.key] = values
  }
  const combos = Object.values(tried).reduce((total, values) => total * values.length, 1)
  const spread = combos < 2 && form.tickers.length > 1
  const runs = Math.max(1, form.tickers.length) * (spread ? 2 : 1 + 2 * combos)
  const most = spread ? MAX_STOCKS : MAX_TICKERS
  if (form.tickers.length > most) errors.tickers = spread ? t('一次最多 {most} 只，现在有 {count} 只', { most, count: form.tickers.length }) : t('试几组数时一次最多 {most} 只，现在有 {count} 只；每个参数只填一个数，最多 {stocks} 只', { most, count: form.tickers.length, stocks: MAX_STOCKS })
  if (combos > MAX_COMBOS) errors.count = t('一共 {combos} 组，最多 {most} 组，请少试几个数', { combos, most: MAX_COMBOS })
  else if (!spread && !errors.tickers && form.tickers.length * combos * 2 > MAX_RUNS) errors.count = t('{stocks} 只股票时，每只最多试 {most} 组，现在是 {combos} 组', { stocks: form.tickers.length, combos, most: Math.floor(MAX_RUNS / 2 / form.tickers.length) }) // exact-ok: a count
  else if (item && !errors.method && combos < 2 && !spread) errors.count = t('给一个参数填两个数，或者多选几只股票')
  const money = form.capital.trim()
  const poor = money ? checkNumber(money, { label: t('本金'), min: 0, minExclusive: true, max: 1e12 }) : null
  if (poor) errors.capital = poor
  const span = form.period === 'custom' ? customPeriod(form, errors) : {}
  if (Object.keys(errors).length || !item) return { body: null, errors, tried, combos, runs, spread }
  const body: SweepBody3 = {
    tickers: form.tickers, ...(item.kind === 'preset' ? { preset: item.id } : { strategy: item.id }),
    ...(spread ? { grid: {}, ...(Object.keys(tried).length ? { params: Object.fromEntries(Object.entries(tried).map(([key, [value]]) => [key, value])) } : {}) } : { grid: tried }), period: form.period, ...span,
    train_ratio: SPLITS.find(({ value }) => value === form.trainPercent)!.ratio, metric: form.metric, cost_model: 'size',
    ...(money ? { capital: Number(money) } : {}), // exact-ok: typed input to the request's number
  }
  return { body, errors, tried, combos, runs, spread }
}

/** The body as one text: two searches with the same one are the same search. */
export const searchKey = (body: SweepBody3 | null): string => (body ? JSON.stringify(body) : '')

// ---- how long it will take

const YEARS: Record<string, number> = { '1y': 1, '3y': 3, '5y': 5, '10y': 10 }
/** Seconds a backtest of one year takes before this browser has seen one. */
export const USUAL_PACE = 0.03

/** Years of bars that are gone through in all: once the whole stretch, then its two parts for every setting. */
export function workOf(form: Pick<SearchForm, 'period' | 'start' | 'end' | 'tickers'>, combos: number, today = new Date().toISOString().slice(0, 10)): number {
  const custom = (Date.parse(form.end || today) - Date.parse(form.start)) / (365.25 * 86_400_000)
  const years = YEARS[form.period] ?? (custom > 0 ? custom : 5)
  return Math.max(1, form.tickers.length) * years * (1 + combos)
}

/** "几秒", "约 40 秒", "约 3 分钟": as rough as it is. */
export function roughTime(seconds: number): string {
  if (!(seconds >= 10)) return t('几秒')
  if (seconds < 55) return t('约 {count} 秒', { count: Math.ceil(seconds / 10) * 10 }) // exact-ok: a guess
  return t('约 {count} 分钟', { count: Math.ceil(seconds / 60) }) // exact-ok: a guess
}

// -------------------------------------------------------------------------------------------------
// The answer

export interface PartFigures {
  total_return: number | null; annualized_return: number | null; max_drawdown: number | null; sharpe_ratio: number | null; calmar_ratio: number | null
  closed_trades: number; fills: number; fees_total: number | null; same_exposure_return?: number | null
}
export interface TriedRow { params: Record<string, Value | null>; train: PartFigures; test: PartFigures; train_rank: number; test_rank: number }
export interface PartSpan { start: string; end: string; bars: number; hold_return: number | null
  /** Why hold_return is the price with its dividends and not always holding: that account could not be filled. */
  hold_note?: string | null }
/** One setting over the whole time, beside holding the stock and holding the same share of it. */
export interface WholeFigures extends PartFigures { start: string; end: string; bars: number; exposure?: number | null; hold_return: number | null; hold_drawdown?: number | null; hold_note?: string | null }
export interface SearchedStock extends Pick<SweepStock, 'counts_from' | 'counts_text' | 'notes' | 'dividends_known'> {
  ticker: string; name: string | null; currency: string; error: string | null
  train?: PartSpan; test?: PartSpan; metric_used?: SweepMetric; rows?: TriedRow[]; verdict?: SweepVerdict; walk_forward?: WalkForward | null; warmup?: number
  whole?: WholeFigures
  /** The picked setting over the whole time with every check of a run: it can be opened, and is not saved. */
  best_run?: { run_id: string; trust: Trust; request?: RunBody3 } | null
  /** What makes the figures mean little: one lot cost more than the capital. */
  note?: string | null
  /** Beside `error` or `note`: the one change that would do. */
  fix?: Note['fix']
  /** Settings that ended with a mistake: not among the rows. */
  failed?: { params: Record<string, Value | null>; error: string }[]
}
export interface SearchResult {
  sweep_id: string; preset?: string | null; strategy?: string | null; preset_name: string; param_labels: Record<string, string>; grid_keys: string[]
  grid?: Record<string, Value[]>; params?: Record<string, unknown>; metric: SweepMetric; metric_label: string; train_ratio: number
  period: Period3; start_date?: string | null; end_date?: string | null; capital: number | null; combos: number; skipped: number; demo: boolean
  /** Left out: made with the fixed rate, as every search before there was a choice. */
  cost_model?: CostModel; cost_times?: number
  tickers: SearchedStock[]; caveats: string[]
  kind?: 'settings' | 'stocks'; summary?: string | null
}
export interface SearchSnapshot extends SweepKept {
  status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled'; progress: number | null
  /** What it is doing, in the service's words. */
  stage_text?: string | null
  error: { status: number; message: string } | null; result: SearchResult | null
}

export type FullStock = SearchedStock & Required<Pick<SearchedStock, 'train' | 'test' | 'rows' | 'verdict'>>
/** A stock with figures; the others say why they have none. */
export const isFull = (item: SearchedStock | undefined): item is FullStock => Boolean(item && !item.error && item.train && item.test && item.rows?.length && item.verdict)
export type SpreadStock = SearchedStock & Required<Pick<SearchedStock, 'whole' | 'verdict'>>
export const isSpread = (item: SearchedStock | undefined): item is SpreadStock => Boolean(item && !item.error && item.whole && item.verdict)

/** What a search was made with, as its answer says it, or as it was asked. */
type Made = Pick<SearchResult, 'preset' | 'strategy' | 'grid' | 'params' | 'period' | 'start_date' | 'end_date' | 'train_ratio' | 'metric'> & { capital?: number | null }

function formOfMade(tickers: string[], { preset, strategy, grid = {}, params = {}, period, start_date, end_date, train_ratio, metric, capital }: Made): SearchForm {
  const id = strategy ?? preset
  return {
    tickers, method: id ? { kind: strategy ? 'strategy' : 'preset', id } : null,
    values: { ...Object.fromEntries(Object.entries(params).map(([key, value]) => [key, String(value)])), ...Object.fromEntries(Object.entries(grid).map(([key, values]) => [key, values.join(', ')])) },
    period, start: start_date ?? '', end: end_date ?? '', trainPercent: SPLITS.find(({ ratio }) => ratio === train_ratio)?.value ?? '70', metric, capital: capital == null ? '' : String(capital),
  }
}

/** The form a finished search was made with. */
export const formOfResult = (result: SearchResult): SearchForm => formOfMade(result.tickers.map(({ ticker }) => ticker), result)
/** The same of one that has no answer yet. */
export const formOfRequest = (body: SweepBody3): SearchForm => formOfMade(body.tickers, body)

/** What a first search takes along from 测策略: the stock with its years and its capital. */
export const alongFrom = (draft: Pick<Form3, 'ticker' | 'period' | 'start' | 'end' | 'capital'>): Pick<SearchForm, 'tickers' | 'period' | 'start' | 'end' | 'capital'> | null =>
  (draft.ticker ? { tickers: [draft.ticker], period: draft.period, start: draft.start, end: draft.end, capital: draft.capital } : null)

/** The stocks the typed capital was too small for, so that they have no figures or poor ones. A search without one gives each what is enough. */
export const tooPoor = (result: Pick<SearchResult, 'tickers'>): SearchedStock[] => result.tickers.filter(({ fix }) => fix?.set.capital !== undefined)

/** The verdict in two or three words, and whether it speaks for the setting. Only `ahead` does, and even that is said without a colour. */
export const FINDINGS: Record<SweepVerdict['code'], { title: string; short: string; status: 'ok' | 'warn' | 'unknown' }> = {
  ahead: { title: t('挑出来的这组，后面也跑赢了同样仓位'), short: t('后面也跑赢了'), status: 'ok' },
  no_evidence: { title: t('没有证据：可能只是碰巧'), short: t('可能是碰巧'), status: 'warn' },
  behind: { title: t('挑出来的这组，后面没有跑赢'), short: t('后面没跑赢'), status: 'warn' },
  unstable: { title: t('换一段时间就不灵了'), short: t('换一段就不灵'), status: 'warn' },
  few_trades: { title: t('交易太少，说明不了什么'), short: t('交易太少'), status: 'warn' },
  no_trades: { title: t('后面一次都没有交易，没法检验'), short: t('没有交易'), status: 'unknown' },
  unknown: { title: t('没法判断'), short: t('没法判断'), status: 'unknown' },
}

/** The same words where nothing was picked: one setting over the whole time. */
export const SPREAD_SAYS: Record<SweepVerdict['code'], string> = {
  ahead: t('跑赢了同样仓位'), no_evidence: t('可能是碰巧'), behind: t('没跑赢同样仓位'), unstable: t('可能是碰巧'), few_trades: t('交易太少'), no_trades: t('没有交易'), unknown: t('没法判断'),
}

/** 95 %: from here on luck is an unlikely reason. */
export const SURE = 0.95

export const idle = (figures: Pick<PartFigures, 'fills'>): boolean => !figures.fills
const finite = (value: unknown): number | null => (typeof value === 'number' && Number.isFinite(value) ? value : null)
export const figureOf = (row: TriedRow, part: 'train' | 'test', metric: SweepMetric): number | null => (idle(row[part]) ? null : finite(row[part][metric]))

const inOrder = (values: (Value | null)[]): (Value | null)[] => [...new Set(values)].sort((a, b) => (typeof a === 'number' && typeof b === 'number' ? a - b : String(a).localeCompare(String(b))))

/** The parameters that took more than one value, in the form's order. */
export const varied = (rows: TriedRow[], keys: string[]): string[] => keys.filter((key) => new Set(rows.map((row) => row.params[key])).size > 1)

/** The settings one step away in any of the numbers: what a small mistake about the best one would have given. */
export function neighboursOf(rows: TriedRow[], keys: string[], row: TriedRow): TriedRow[] {
  const steps = new Map(varied(rows, keys).map((key) => [key, inOrder(rows.map((item) => item.params[key]))]))
  return rows.filter((item) => item !== row && [...steps].every(([key, values]) => Math.abs(values.indexOf(item.params[key]) - values.indexOf(row.params[key])) <= 1))
}

export function median(values: number[]): number | null {
  const sorted = [...values].sort((a, b) => a - b)
  if (!sorted.length) return null
  const middle = sorted.length >> 1
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2
}

export interface Standing { count: number; own: number; beside: number; all: number; kind: 'lonely' | 'middle' | 'hill' }

/**
 * Whether the picked setting stands on a hill or alone: how far the median of its neighbours in the first part falls below it, measured by
 * how far it stands above the worst tenth of all settings. More than two fifths of that way down is a lonely peak, which is what luck looks like;
 * less than a seventh is a hill. Null with fewer than two neighbours.
 */
export function standing(rows: TriedRow[], keys: string[], metric: SweepMetric, row = rows[0]): Standing | null {
  const read = (items: TriedRow[]) => items.map((item) => figureOf(item, 'train', metric)).filter((value): value is number => value !== null)
  const own = figureOf(row, 'train', metric)
  const beside = read(neighboursOf(rows, keys, row))
  const [near, all] = [median(beside), median(read(rows))]
  if (own === null || near === null || all === null || beside.length < 2) return null
  const known = read(rows).sort((a, b) => a - b)
  const height = own - known[Math.floor((known.length - 1) / 10)] // exact-ok: a place in a list
  const fall = height > 0 ? (own - near) / height : 0
  return { count: beside.length, own, beside: near, all, kind: fall > 0.4 ? 'lonely' : fall < 0.15 ? 'hill' : 'middle' }
}

export interface Carried {
  count: number
  /** Spearman's rank correlation, −1 to 1. */
  alike: number
  /** The best in the first part, and the middle of their places in the second. */
  top: number
  place: number
}

/** Whether the order of the first part held in the second; null under eight settings that traded in both. */
export function carried(rows: TriedRow[]): Carried | null {
  const both = rows.filter((row) => !idle(row.train) && !idle(row.test))
  if (both.length < 8) return null
  const places = (key: 'train_rank' | 'test_rank') => {
    const order = [...both].sort((a, b) => a[key] - b[key])
    return new Map(order.map((row, at) => [row, at + 1]))
  }
  const [first, second] = [places('train_rank'), places('test_rank')]
  const count = both.length
  const apart = both.reduce((sum, row) => sum + (first.get(row)! - second.get(row)!) ** 2, 0)
  const top = Math.max(3, Math.round(count / 5)) // exact-ok: the best fifth
  const place = median(both.filter((row) => first.get(row)! <= top).map((row) => second.get(row)!))!
  return { count, alike: 1 - (6 * apart) / (count * (count * count - 1)), top, place: Math.round(place) } // exact-ok: a place
}

/** How many of all settings earned more than the same exposure in the second part: what an average choice would have met. */
export function beating(rows: TriedRow[]): { ahead: number; of: number } | null {
  const known = rows.filter((row) => !idle(row.test) && finite(row.test.total_return) !== null && finite(row.test.same_exposure_return) !== null)
  return known.length ? { ahead: known.filter((row) => row.test.total_return! > row.test.same_exposure_return!).length, of: known.length } : null
}

// ---- the map

export type Shade = 0 | 1 | 2 | 3 | 4
export interface TryCell { row: TriedRow; value: number | null; shade: Shade; picked: boolean; beside: boolean }
export interface TryMap {
  rowKey: string; colKey: string; rowValues: (Value | null)[]; colValues: (Value | null)[]
  /** The other varied parameters stand at the values of the setting shown. */
  fixed: { key: string; value: Value | null }[]
  train: (TryCell | null)[][]; test: (TryCell | null)[][]
}

/** One scale for both maps: a return by its size, a ratio by its place between the lowest and the highest. */
function shadeOf(values: number[], metric: SweepMetric): (value: number | null) => Shade {
  const [low, high] = [Math.min(...values), Math.max(...values)]
  const largest = Math.max(Math.abs(low), Math.abs(high))
  return (value) => {
    if (value === null || !values.length) return 0
    if (metric === 'total_return') return (value === 0 || !largest ? 0 : Math.min(4, Math.max(1, Math.ceil((4 * Math.abs(value)) / largest)))) as Shade // exact-ok: a shade
    return (high === low ? 2 : Math.round((4 * (value - low)) / (high - low))) as Shade // exact-ok: a shade
  }
}

/** Two numbers as two maps over the same places; null when fewer than two took more than one value. */
export function tryMap(rows: TriedRow[], keys: string[], metric: SweepMetric, shown = rows[0]): TryMap | null {
  const free = varied(rows, keys)
  if (free.length < 2) return null
  const values = (key: string) => inOrder(rows.map((row) => row.params[key]))
  // The one with more values goes down: two maps stand beside each other.
  const [rowKey, colKey] = values(free[0]).length > values(free[1]).length ? [free[0], free[1]] : [free[1], free[0]]
  const fixed = free.filter((key) => key !== rowKey && key !== colKey).map((key) => ({ key, value: shown.params[key] }))
  const drawn = rows.filter((row) => fixed.every(({ key, value }) => row.params[key] === value))
  const shade = shadeOf(drawn.flatMap((row) => [figureOf(row, 'train', metric), figureOf(row, 'test', metric)]).filter((value): value is number => value !== null), metric)
  const near = new Set(neighboursOf(drawn, keys, rows[0]))
  const cells = (part: 'train' | 'test') => values(rowKey).map((down) => values(colKey).map((across): TryCell | null => {
    const row = drawn.find((item) => item.params[rowKey] === down && item.params[colKey] === across)
    if (!row) return null
    const value = figureOf(row, part, metric)
    return { row, value, shade: shade(value), picked: row === rows[0], beside: near.has(row) }
  }))
  return { rowKey, colKey, rowValues: values(rowKey), colValues: values(colKey), fixed, train: cells('train'), test: cells('test') }
}

/** Different settings the walk-forward chose, and how often it chose at all. */
export const choices = (walk: WalkForward): { times: number; different: number } => ({ times: walk.picks.length, different: new Set(walk.picks.map(({ params }) => JSON.stringify(params))).size })

/** The run of one setting over the whole stretch, or over one part of it, with the bars before it that the search used. */
export function runOf(result: SearchResult, stock: SearchedStock, row: Pick<TriedRow, 'params'>, part?: 'train' | 'test'): RunBody3 {
  const span = part ? stock[part] : undefined
  const custom = span ? { start_date: span.start, end_date: span.end } : result.start_date ? { start_date: result.start_date, ...(result.end_date ? { end_date: result.end_date } : {}) } : null
  const params = { ...result.params, ...row.params }
  return {
    ticker: stock.ticker, ...(result.strategy ? { strategy: result.strategy } : { preset: result.preset ?? '' }), period: custom ? 'custom' : result.period, ...custom,
    params: Object.fromEntries(Object.entries(params).filter(([, value]) => value !== null)) as RunBody3['params'], ...(result.capital === null ? {} : { capital: result.capital }), ...(stock.warmup ? { warmup: stock.warmup } : {}),
    ...(result.cost_model && { cost_model: result.cost_model }), ...(result.cost_times != null && { cost_times: result.cost_times }),
    // Its check 样本外 then says what this search found there.
    sweep_id: result.sweep_id,
  }
}

/** "快线 10 · 慢线 60" of the numbers that were searched. */
export function settingText(result: Pick<SearchResult, 'grid_keys' | 'param_labels'>, row: Pick<TriedRow, 'params'>, params: Param[] = []): string {
  return result.grid_keys.map((key) => `${plainLabel(result.param_labels[key] ?? key)} ${valueText(params.find((param) => param.key === key) ?? null, row.params[key])}`).join(' · ')
}

/** The numbers of a search that picked nothing: those typed, and the method's own for the others. */
export function paramsText(result: Pick<SearchResult, 'params' | 'param_labels'>, params: Param[] = []): string {
  const values = { ...Object.fromEntries(tryable({ params }).map(({ key, default: own }) => [key, own])), ...result.params } as TriedRow['params']
  return settingText({ grid_keys: Object.keys(values), param_labels: result.param_labels }, { params: values }, params)
}


