// 参数搜索: the form, its request, the link that holds it, the shapes of the answer (dashboard/backtesting/
// sweep.py) and how its figures are laid out: two maps for two parameters, two lines for one. Pure TypeScript
// (no `@/` imports, no JSX) so node tests can load it.
import type { Shown } from '../../lib/format.ts'
import { backtestHref, checkNumber, linkCode, paramKeys } from './model.ts'
import { pctFigure, ratioFigure } from './result.ts'
import type { Preset, PresetParam } from './types.ts'
import { t, tc } from '../../lib/i18n.ts'

export type SweepMetric = 'sharpe_ratio' | 'total_return' | 'calmar_ratio'
export type SweepPeriod = '1y' | '3y' | '5y'

export interface SweepBody {
  tickers: string[]
  preset: string
  grid: Record<string, number[]>
  period: SweepPeriod
  train_ratio: number
  metric: SweepMetric
  capital?: number
}

export interface SweepFigures {
  total_return: number | null
  annualized_return: number | null
  max_drawdown: number | null
  sharpe_ratio: number | null
  calmar_ratio: number | null
  closed_trades: number
  fills: number
  fees_total: number | null
}

export interface SweepRow {
  params: Record<string, number | string | null>
  train: SweepFigures
  test: SweepFigures
  train_rank: number
  test_rank: number
}

export interface SweepPart {
  start: string
  end: string
  bars: number
  hold_return: number | null
}

export type VerdictCode = 'ahead' | 'behind' | 'unstable' | 'few_trades' | 'no_trades' | 'unknown'

export interface SweepTicker {
  ticker: string
  name: string | null
  currency: string
  error: string | null
  train?: SweepPart
  test?: SweepPart
  metric_used?: SweepMetric
  rows?: SweepRow[]
  /** `closed_trades`: how many trades the picked parameters completed out of sample. */
  verdict?: { code: VerdictCode; text: string; closed_trades?: number }
  /** Bars before each part, the same for every combination. */
  warmup?: number
}

export interface SweepResult {
  sweep_id: string
  preset: string
  preset_name: string
  param_labels: Record<string, string>
  /** The parameters that were searched, in the form's order. */
  grid_keys: string[]
  /** What was asked for, to fill the form with. */
  grid?: Record<string, number[]>
  params?: Record<string, unknown>
  metric: SweepMetric
  metric_label: string
  train_ratio: number
  period: SweepPeriod
  capital: number | null
  combos: number
  skipped: number
  demo: boolean
  tickers: SweepTicker[]
  caveats: string[]
}

export interface SweepSnapshot {
  run_id: string
  status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled'
  stage_detail: string | null
  progress: number | null
  error: { status: number; message: string } | null
  result: SweepResult | null
}

export interface SweepForm {
  tickers: string
  preset: string
  /** Candidate values as typed, by parameter key; '' means the default only. */
  values: Record<string, string>
  period: SweepPeriod
  trainPercent: '60' | '70' | '80'
  metric: SweepMetric
  /** Per instrument, in its market's currency; '' is the service's 100,000. */
  capital: string
}

export const SWEEP_METRICS: { value: SweepMetric; label: string }[] = [
  { value: 'sharpe_ratio', label: t('夏普比率（收益 / 波动）') },
  { value: 'total_return', label: t('总收益') },
  { value: 'calmar_ratio', label: t('收益回撤比（年化 / 最大回撤）') },
]

/** How much of the history picks the parameters; the rest only checks them. */
export const SWEEP_SPLITS: { value: SweepForm['trainPercent']; label: string; ratio: number }[] = [
  { value: '60', label: '60%', ratio: 0.6 }, { value: '70', label: '70%', ratio: 0.7 }, { value: '80', label: '80%', ratio: 0.8 },
]

/** Same limits as the service, checked first here so the count is shown while typing. */
export const MAX_TICKERS = 6
export const MAX_COMBOS = 60
export const MAX_RUNS = 240

const SUGGESTED: Record<string, Record<string, string>> = {
  ma_trend: { period: '10, 20, 30, 60, 120' },
  rsi_rebound: { buy_below: '20, 25, 30, 35', sell_above: '60, 70, 80' },
  breakout: { high_days: '20, 40, 60, 120', low_days: '10, 20, 40' },
}

/** The presets a search can use: a one-time entry (a date parameter) has nothing to repeat out of sample. */
export function sweepPresets(presets: Preset[]): Preset[] {
  return presets.filter((preset) => !preset.params.some((param) => param.unit === 'date'))
}

export function sweepForm(preset: string, base?: Partial<SweepForm>): SweepForm {
  return { tickers: '', period: '5y', trainPercent: '70', metric: 'sharpe_ratio', capital: '', ...base, preset, values: { ...SUGGESTED[preset] } }
}

/** "600519, 0700.HK AAPL" (commas of either kind, spaces, new lines) as codes, each once. */
export function parseTickers(text: string): string[] {
  return [...new Set(text.split(/[\s,，、;；]+/).map((item) => item.trim().toUpperCase()).filter(Boolean))]
}

/** The codes in an address, without text no code can be. */
export const linkTickers = (query: URLSearchParams): string[] => parseTickers(query.get('tickers') ?? query.get('ticker') ?? '').filter((code) => linkCode(code) !== null)

/** "10, 20, 60" or "10-60/10" (from-to/step) as numbers, or a Chinese message. */
export function parseValues(text: string, param: Pick<PresetParam, 'label' | 'min' | 'max'>): { values: number[] } | { error: string } {
  const out: number[] = []
  for (const part of text.split(/[\s,，、;；]+/).filter(Boolean)) {
    const range = /^(\d+(?:\.\d+)?)[-~～](\d+(?:\.\d+)?)\/(\d+(?:\.\d+)?)$/.exec(part)
    if (range) {
      const [from, to, step] = range.slice(1).map(Number) // exact-ok: typed input to the request's numbers
      if (step <= 0 || to < from) return { error: t('{label}：范围「{part}」不正确', { label: param.label, part }) }
      if ((to - from) / step > MAX_COMBOS) return { error: t('{label}：范围「{part}」的候选值太多', { label: param.label, part }) }
      // exact-ok: how many steps fit in the typed range
      const count = Math.floor((to - from) / step + 1e-9)
      // exact-ok: evenly spaced candidates, rounded to the typed precision
      for (let i = 0; i <= count; i += 1) out.push(Number((from + i * step).toFixed(6)))
    } else if (/^\d+(?:\.\d+)?$/.test(part)) {
      out.push(Number(part)) // exact-ok: typed input to the request's number
    } else {
      return { error: t('{label}：看不懂「{part}」，请写成 10, 20, 60 或 10-60/10', { label: param.label, part }) }
    }
  }
  const low = param.min ?? -Infinity
  const high = param.max ?? Infinity
  const outside = out.find((value) => value < low || value > high)
  if (outside !== undefined) return { error: t('{label}：{outside} 超出范围 {min}–{max}', { label: param.label, outside, min: param.min, max: param.max }) }
  return { values: [...new Set(out)] }
}

// -------------------------------------------------------------------------------------------------
// The link: the whole form, so a search the service has forgotten can be run again

const GRID = 'grid.'
/** A candidate field left empty (the default only). */
const DEFAULT_ONLY = 'default'
const compact = (text: string) => text.split(/[\s,，、;；]+/).filter(Boolean).join(',')

/** `/backtest?tab=sweep&…` for a form (see model.ts); with `id` it also opens that search. */
export function sweepHref(form: SweepForm, id?: string | null): string {
  return backtestHref({
    tab: 'sweep', sweep: id, tickers: parseTickers(form.tickers).join(','), preset: form.preset, period: form.period, train: form.trainPercent,
    metric: form.metric, capital: form.capital,
    ...Object.fromEntries(Object.entries(form.values).map(([key, value]) => [`${GRID}${key}`, compact(value) || DEFAULT_ONLY])),
  })
}

/** The form a link holds; null when it names no instrument and no method (an old link with only the id). */
export function parseSweepLink(query: URLSearchParams): SweepForm | null {
  const tickers = linkTickers(query)
  const preset = query.get('preset')?.trim()
  if (!tickers.length && !preset) return null
  const base = sweepForm(preset || 'ma_trend')
  const given: [string, string][] = [...query].filter(([key]) => key.startsWith(GRID))
    .map(([key, value]) => [key.slice(GRID.length), value.trim() === DEFAULT_ONLY ? '' : value.split(',').join(', ')])
  const period = query.get('period')
  const train = query.get('train')
  const metric = query.get('metric')
  return {
    ...base, tickers: tickers.join(', '), values: given.length ? Object.fromEntries(given) : base.values,
    period: period === '1y' || period === '3y' || period === '5y' ? period : base.period,
    trainPercent: train === '60' || train === '70' || train === '80' ? train : base.trainPercent,
    metric: SWEEP_METRICS.find((item) => item.value === metric)?.value ?? base.metric,
    capital: (query.get('capital') ?? '').trim(),
  }
}

/** The form a finished search was made with. */
export function formFromSweep(result: SweepResult): SweepForm {
  const percent = SWEEP_SPLITS.find((item) => item.ratio === result.train_ratio)?.value
  return {
    tickers: result.tickers.map((item) => item.ticker).join(', '), preset: result.preset, period: result.period, metric: result.metric,
    trainPercent: percent ?? '70', capital: result.capital === null ? '' : String(result.capital),
    values: Object.fromEntries(Object.entries(result.grid ?? {}).map(([key, values]) => [key, values.join(', ')])),
  }
}

// -------------------------------------------------------------------------------------------------
// The answer, laid out

export type SweepPartKey = 'train' | 'test'

export const VERDICTS: Record<VerdictCode, { label: string; tone: 'accent' | 'warn' | 'neutral' }> = {
  ahead: { label: t('样本外跑赢持有'), tone: 'accent' },
  behind: { label: t('样本外没跑赢持有'), tone: 'warn' },
  unstable: { label: t('参数不稳定'), tone: 'warn' },
  few_trades: { label: t('样本外交易太少'), tone: 'warn' },
  no_trades: { label: t('样本外没有交易'), tone: 'neutral' },
  unknown: { label: t('无法判断'), tone: 'neutral' },
}

const METRIC_SHORT: Record<SweepMetric, string> = { sharpe_ratio: t('夏普比率'), total_return: t('总收益'), calmar_ratio: t('收益回撤比') }
/** The name of a metric as a label, or where a line begins with it. */
export const metricShort = (metric: SweepMetric) => METRIC_SHORT[metric]

const METRIC_INLINE: Record<SweepMetric, string> = {
  sharpe_ratio: tc('inline', '夏普比率'), total_return: tc('inline', '总收益'), calmar_ratio: tc('inline', '收益回撤比'),
}
/** The same within a sentence. */
export const metricInline = (metric: SweepMetric) => METRIC_INLINE[metric]

/** "均线天数" for a parameter's label, without what is in brackets (those of either language). */
export const shortLabel = (key: string, labels: Record<string, string>) => (labels[key] ?? key).replace(/（.*）| \(.*\)/, '')

/** No order was filled: the return of 0 is not a result. */
export const isIdle = (figures: Pick<SweepFigures, 'fills'>) => !figures.fills

/** A combination's figure in one part; 没有交易 when it never bought. */
export function metricFigure(figures: SweepFigures, metric: SweepMetric): Shown {
  if (isIdle(figures)) return { text: t('没有交易') }
  return metric === 'total_return' ? pctFigure(figures.total_return) : ratioFigure(figures[metric])
}

export interface MapCell {
  row: SweepRow
  text: string
  idle: boolean
  /** How deep the cell is filled, 0 to 4, on the one scale both maps share. */
  step: 0 | 1 | 2 | 3 | 4
  /** The sign, for a return's colour. */
  value: number | null
  picked: boolean
}

export interface SweepMap {
  /** Down the side and across the top. */
  rowKey: string
  colKey: string
  rowValues: number[]
  colValues: number[]
  /** The other searched parameters, held at the picked combination's values. */
  fixed: { key: string; value: number | string | null }[]
  /** One line of cells per row value; undefined where the combination was skipped. */
  parts: Record<SweepPartKey, (MapCell | undefined)[][]>
}

const PARTS: SweepPartKey[] = ['train', 'test']
const sorted = (values: number[]) => [...new Set(values)].sort((a, b) => a - b)
const asNumber = (value: unknown): number | null => (typeof value === 'number' && Number.isFinite(value) ? value : null)

/** The searched parameters that took more than one value, in the form's order. */
export function variedKeys(item: Pick<SweepTicker, 'rows'>, keys: string[]): string[] {
  return keys.filter((key) => new Set((item.rows ?? []).map((row) => row.params[key])).size > 1)
}

/** One scale for both parts: a return by its size against the largest one, a ratio by its place from lowest to highest. */
function scaleOf(values: number[], metric: SweepMetric): (value: number | null) => MapCell['step'] {
  const low = Math.min(...values)
  const high = Math.max(...values)
  const largest = Math.max(...values.map(Math.abs))
  return (value) => {
    if (value === null || !values.length) return 0
    if (metric === 'total_return') {
      if (value === 0 || largest === 0) return 0
      return Math.min(4, Math.max(1, Math.ceil((Math.abs(value) / largest) * 4))) as MapCell['step'] // exact-ok: picks a shade
    }
    if (high === low) return 2
    return Math.round(((value - low) / (high - low)) * 4) as MapCell['step'] // exact-ok: picks a shade
  }
}

/** Two parameters as two maps (训练期, 样本外); null when fewer than two took more than one value. */
export function sweepMap(item: SweepTicker, keys: string[], metric: SweepMetric): SweepMap | null {
  const varied = variedKeys(item, keys)
  if (varied.length < 2 || !item.rows?.length) return null
  const pick = item.rows[0]
  const values = (key: string) => sorted(item.rows!.map((row) => row.params[key]).filter((value): value is number => typeof value === 'number'))
  // The parameter with more values goes down the side: two maps stand next to each other.
  const [rowKey, colKey] = values(varied[0]).length >= values(varied[1]).length ? [varied[0], varied[1]] : [varied[1], varied[0]]
  const fixed = varied.slice(2).map((key) => ({ key, value: pick.params[key] }))
  const rows = item.rows.filter((row) => fixed.every(({ key, value }) => row.params[key] === value))
  const step = scaleOf(rows.flatMap((row) => PARTS.flatMap((part) => (isIdle(row[part]) ? [] : [asNumber(row[part][metric])]))).filter((value): value is number => value !== null), metric)
  const cells = (part: SweepPartKey) => values(rowKey).map((down) => values(colKey).map((across): MapCell | undefined => {
    const row = rows.find((entry) => entry.params[rowKey] === down && entry.params[colKey] === across)
    if (!row) return undefined
    const idle = isIdle(row[part])
    const value = idle ? null : asNumber(row[part][metric])
    return { row, text: metricFigure(row[part], metric).text, idle, value, step: step(value), picked: row === pick }
  }))
  return { rowKey, colKey, rowValues: values(rowKey), colValues: values(colKey), fixed, parts: { train: cells('train'), test: cells('test') } }
}

export interface SweepLines {
  key: string
  /** The candidate values, rising, as the axis writes them. */
  steps: string[]
  rows: SweepRow[]
  train: (number | null)[]
  test: (number | null)[]
  picked: number
}

/** One parameter as two lines over its candidate values; null when not exactly one varies. */
export function sweepLines(item: SweepTicker, keys: string[], metric: SweepMetric): SweepLines | null {
  const varied = variedKeys(item, keys)
  if (varied.length !== 1 || !item.rows?.length) return null
  const key = varied[0]
  const rows = [...item.rows].sort((a, b) => (asNumber(a.params[key]) ?? 0) - (asNumber(b.params[key]) ?? 0))
  const line = (part: SweepPartKey) => rows.map((row) => (isIdle(row[part]) ? null : asNumber(row[part][metric])))
  return { key, steps: rows.map((row) => String(row.params[key])), rows, train: line('train'), test: line('test'), picked: rows.indexOf(item.rows[0]) }
}

/** The backtest of one combination over the whole period, or over one part (then with the very figures of the cell). */
export function rowHref(item: SweepTicker, result: Pick<SweepResult, 'preset' | 'period' | 'capital'>, row: SweepRow, part?: SweepPartKey): string {
  const span = part ? item[part] : undefined
  return backtestHref({
    ticker: item.ticker, preset: result.preset, ...(span ? { start: span.start, end: span.end } : { period: result.period }),
    warmup: item.warmup, capital: result.capital, ...paramKeys(rowLinkParams(row)),
  })
}

// -------------------------------------------------------------------------------------------------
// The request

export interface SweepCheck {
  body: SweepBody | null
  errors: Record<string, string>
  combos: number
  runs: number
}

export function checkSweep(form: SweepForm, preset: Preset | undefined): SweepCheck {
  const errors: Record<string, string> = {}
  const tickers = parseTickers(form.tickers)
  if (!tickers.length) errors.tickers = t('请填写标的代码')
  else if (tickers.length > MAX_TICKERS) errors.tickers = t('一次最多 {most} 个标的，现在有 {count} 个', { most: MAX_TICKERS, count: tickers.length })
  const grid: Record<string, number[]> = {}
  for (const param of preset?.params ?? []) {
    const text = form.values[param.key] ?? ''
    if (!text.trim()) continue
    const parsed = parseValues(text, param)
    if ('error' in parsed) errors[param.key] = parsed.error
    else grid[param.key] = parsed.values
  }
  const capital = form.capital.trim()
  const problem = checkNumber(capital, { label: t('本金'), min: 0, minExclusive: true, max: 1e12 })
  if (problem) errors.capital = problem
  const combos = Object.values(grid).reduce((total, values) => total * values.length, 1)
  const runs = combos * tickers.length * 2
  if (combos > MAX_COMBOS) errors.form = t('一共 {combos} 组参数，最多 {most} 组，请减少候选值', { combos, most: MAX_COMBOS })
  else if (runs > MAX_RUNS) errors.form = t('一共 {runs} 次回测，最多 {most} 次，请减少标的或候选值', { runs, most: MAX_RUNS })
  if (!preset) errors.form = t('请选择一个方法')
  const body: SweepBody | null = Object.keys(errors).length || !preset ? null : {
    tickers, preset: preset.id, grid, period: form.period, metric: form.metric,
    train_ratio: SWEEP_SPLITS.find((item) => item.value === form.trainPercent)!.ratio,
    ...(capital ? { capital: Number(capital) } : {}), // exact-ok: typed input to the request's number
  }
  return { body, errors, combos, runs }
}

/** "均线天数 20" for each parameter, in the preset's order. */
export function paramsText(params: SweepRow['params'], labels: Record<string, string>): string {
  const parts = Object.entries(params).map(([key, value]) => `${shortLabel(key, labels)} ${value ?? tc('inline', '默认')}`)
  return parts.length ? parts.join(t('，')) : t('无参数')
}

/** The quick-backtest link's parameters for a row, as text. */
export function rowLinkParams(row: SweepRow): Record<string, string> {
  return Object.fromEntries(Object.entries(row.params).filter(([, value]) => value !== null).map(([key, value]) => [key, String(value)]))
}
