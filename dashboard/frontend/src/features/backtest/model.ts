// 快速回测: the form, its request, its errors, and the links other pages use to open it. Pure TypeScript
// (no `@/` imports, no JSX) so node tests can load it.
//
// URL contract (WP6). Other pages link to the backtest page with
//
//   /backtest?ticker=EXCH:CODE&preset=<id>&entry=<YYYY-MM-DD>&from=holding|plan|watch
//
// and these optional keys:
//   capital=<amount>        本金 in the instrument's currency (a holding passes its cost)
//   period=1y|3y|5y         the period preset (default 3y)
//   <param key>=<value>     a parameter of the chosen preset by its key in GET /presets, e.g.
//                           stop_pct=8&target_pct=20 (unknown keys are ignored)
//   entry_price=, stop_price=, target_price=
//                           a trade plan's absolute prices: when the preset has stop_pct / target_pct and
//                           they are not given, they are converted to % of entry_price on the page, and
//                           the conversion is shown next to the fields
//   plan=<id>               the trade plan the link came from (shown only)
//   strategy=<id>           a strategy id from GET /strategies instead of a preset
//   run=<id>                open that run (in progress, finished or saved); a ticker next to it fills the
//                           form, so a run that is no longer kept can be made again
//   start=, end=            a custom period (instead of period=); warmup=<bars> bars before it
//   p.<param key>=<value>   as <param key>=, for a parameter named like a key above (均线趋势's `period`)
//   tab=sweep|history|data|strategies
// `entry` fills the preset's date parameter (unit "date", e.g. stop_target's entry_date). A link
// prefills the form and never starts a run by itself. Build links with `backtestHref`, `holdingLink`,
// `planLink` or `watchLink`.
//
// 几种方法一起比 (compare.ts `compareHref`):
//   /backtest?tab=quick&methods=1&tickers=SHA:600519,HKG:00700&period=1y|3y|5y&capital=<amount each>
// 参数搜索 (sweep.ts `sweepHref`):
//   /backtest?tab=sweep&tickers=<up to 6>&preset=<id>&period=1y|3y|5y&capital=&train=60|70|80
//            &metric=sharpe_ratio|total_return|calmar_ratio&grid.<param key>=10,20,60
//   and sweep=<id> to open that search while the service still has it.
// Both say what to run, so they open again after a restart; they too run only after a click.
//
// Requests (POST /api/backtest/runs, RunSpec in dashboard/backtesting/service.py): fields the person did
// not touch are left out, so the service applies its own defaults (period 3y, capital 100,000 in the
// market's currency, the market's commission and lot rule, slippage 0.05%, 前复权, the market's index).
// The three commission fields are the broker commission only: RunSpec has no fee_basis field (it rejects
// unknown fields) because on this route they never include stamp duty; taxes and levies are charged by
// the dated fee schedule. Percentages are typed in percent units ("0.025" for 0.025%) and sent as
// fractions (0.00025), converted on the decimal string, not through float arithmetic.
import { fmtPct } from '../../lib/format.ts'
import { decAdd, decCmp, decMul } from '../ledger/decimal.ts'
import { percentChange } from '../market/decimal.ts'
import { FEE_NAMES, SIDES, UNITS, worded } from './words.ts'
import type { ApiRefusal, Defaults, Preset, PresetParam, RunBody, StrategyInfo } from './types.ts'
import { t, tc } from '../../lib/i18n.ts'

const finite = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value)

export type PeriodPreset = '1y' | '3y' | '5y' | 'custom'
export type AdjustChoice = 'qfq' | 'hfq' | 'none'
export type BenchmarkChoice = 'auto' | 'none' | 'custom'
export type TabId = 'quick' | 'sweep' | 'history' | 'data' | 'strategies'
export type LinkSource = 'holding' | 'plan' | 'watch'

export const TABS: { id: TabId; label: string }[] = [
  { id: 'quick', label: t('快速回测') },
  { id: 'sweep', label: t('参数搜索') },
  { id: 'history', label: t('历史') },
  { id: 'data', label: t('数据') },
  { id: 'strategies', label: t('策略文件') },
]

export const PERIODS: { value: PeriodPreset; label: string }[] = [
  { value: '1y', label: t('近1年') },
  { value: '3y', label: t('近3年') },
  { value: '5y', label: t('近5年') },
  { value: 'custom', label: t('自定义') },
]

/** The method of a run: a preset from GET /presets or a strategy from GET /strategies. */
export type Method = { kind: 'preset'; id: string } | { kind: 'strategy'; id: string }

export interface FormState {
  ticker: string
  method: Method | null
  /** Parameters as typed, by key; '' (or missing) means the default. Booleans of a strategy as 'true'/'false'. */
  params: Record<string, string>
  period: PeriodPreset
  start: string
  end: string
  capital: string
  /** Percent units: "0.025" is 0.025%. */
  commissionBuy: string
  commissionSell: string
  minCommission: string
  /** Percent units: "0.05" is 0.05%. */
  slippage: string
  lotSize: string
  adjust: AdjustChoice
  allowUnadjusted: boolean
  benchmark: BenchmarkChoice
  benchmarkCode: string
  /** Bars before the period that only feed the indicators; '' lets the method decide. */
  warmup: string
}

export const EMPTY_FORM: FormState = {
  ticker: '', method: null, params: {}, period: '3y', start: '', end: '', capital: '', commissionBuy: '',
  commissionSell: '', minCommission: '', slippage: '', lotSize: '', adjust: 'qfq', allowUnadjusted: false,
  benchmark: 'auto', benchmarkCode: '', warmup: '',
}

/** The method a fresh form starts with: 均线趋势 when the service has it, else the first preset. */
export function defaultMethod(presets: Preset[]): Method | null {
  const preset = presets.find((item) => item.id === 'ma_trend') ?? presets[0]
  return preset ? { kind: 'preset', id: preset.id } : null
}

export const isDateParam = (param: Pick<PresetParam, 'unit'>) => param.unit === 'date'

// -------------------------------------------------------------------------------------------------
// Periods

const DAY = /^\d{4}-\d{2}-\d{2}$/

function validDay(text: string): boolean {
  if (!DAY.test(text)) return false
  const [y, m, d] = text.split('-').map(Number)
  const date = new Date(Date.UTC(y, m - 1, d))
  return date.getUTCFullYear() === y && date.getUTCMonth() === m - 1 && date.getUTCDate() === d
}

/** `day` minus `years` whole years; 29 February becomes 28 February (as the service counts). */
export function yearsBefore(day: string, years: number): string {
  const [y, m, d] = day.split('-').map(Number)
  const year = y - years
  const leap = (year % 4 === 0 && year % 100 !== 0) || year % 400 === 0
  const dd = m === 2 && d === 29 && !leap ? 28 : d
  return `${String(year).padStart(4, '0')}-${String(m).padStart(2, '0')}-${String(dd).padStart(2, '0')}`
}

/**
 * The dates a period preset means on `today` (YYYY-MM-DD): the service counts back from its own today and
 * ends at the latest complete bar, so this is what the form shows, not what is sent.
 */
export function periodRange(period: PeriodPreset, today: string, form?: Pick<FormState, 'start' | 'end'>): { start: string; end: string } {
  if (period === 'custom') return { start: form?.start ?? '', end: form?.end || today }
  const years = { '1y': 1, '3y': 3, '5y': 5 }[period]
  return { start: yearsBefore(today, years), end: today }
}

// -------------------------------------------------------------------------------------------------
// Numbers typed into the form

/** "0.025" (percent units) as the fraction 0.00025, moving the decimal point on the text. */
export function percentToFraction(text: string): number {
  return Number(`${text.trim()}e-2`) // exact-ok: typed text to the request's number, point moved on the text
}

/** 0.00025 as "0.025": a backend fraction in percent units, every digit kept, for placeholders. */
export function fractionToPercentText(value: number | null | undefined): string {
  if (typeof value !== 'number' || !Number.isFinite(value)) return ''
  return fmtPct(value, { ratio: true, exact: true, digits: 0 }).replace('%', '')
}

const NUMBER = /^-?\d+(?:\.\d+)?$/

interface Bounds {
  label: string
  min?: number | null
  max?: number | null
  /** min and max exclude the bound itself. */
  minExclusive?: boolean
  maxExclusive?: boolean
  integer?: boolean
  unit?: string
}

function boundText(value: number, unit: string | undefined): string {
  return `${value}${unit ?? ''}`
}

/** A Chinese message when `text` is not a number within the bounds, else null. '' is fine (default). */
export function checkNumber(text: string, bounds: Bounds): string | null {
  const value = text.trim()
  if (value === '') return null
  if (!NUMBER.test(value)) return t('{label}应为数字', { label: bounds.label })
  const number = Number(value) // exact-ok: checking typed input against bounds
  if (bounds.integer && !Number.isInteger(number)) return t('{label}应为整数', { label: bounds.label })
  const { min, max, unit } = bounds
  const low = min !== null && min !== undefined && (bounds.minExclusive ? number <= min : number < min)
  const high = max !== null && max !== undefined && (bounds.maxExclusive ? number >= max : number > max)
  if (low || high) {
    if (min !== null && min !== undefined && max !== null && max !== undefined && !bounds.minExclusive && !bounds.maxExclusive) {
      return t('{label}应在 {min} 到 {max} 之间', { label: bounds.label, min: boundText(min, unit), max: boundText(max, unit) })
    }
    const said = { label: bounds.label, bound: boundText(low ? min! : max!, unit) }
    if (low) return bounds.minExclusive ? t('{label}必须大于 {bound}', said) : t('{label}不能小于 {bound}', said)
    return bounds.maxExclusive ? t('{label}必须小于 {bound}', said) : t('{label}不能大于 {bound}', said)
  }
  return null
}

// -------------------------------------------------------------------------------------------------
// The request

/** Field keys for errors: the form's fields, `param:<key>` for a parameter, `form` for the whole form. */
export type FieldKey =
  | 'ticker' | 'method' | 'start' | 'end' | 'capital' | 'commissionBuy' | 'commissionSell' | 'minCommission'
  | 'slippage' | 'lotSize' | 'adjust' | 'benchmark' | 'warmup' | 'form' | `param:${string}`

export type FieldErrors = Partial<Record<FieldKey, string>>

export type BuildResult = { ok: true; body: RunBody } | { ok: false; errors: FieldErrors }

export interface BuildContext {
  presets: Preset[]
  strategies?: StrategyInfo[]
}

/** The parameter fields of the chosen method: the preset's schema, or a strategy's own parameters. */
export function methodParams(method: Method | null, context: BuildContext): PresetParam[] {
  if (!method) return []
  if (method.kind === 'preset') return context.presets.find((item) => item.id === method.id)?.params ?? []
  const strategy = context.strategies?.find((item) => item.id === method.id)
  return Object.entries(strategy?.parameters ?? {}).map(([key, value]) => ({
    key, label: key, unit: null, min: null, max: null, step: null,
    default: typeof value === 'number' || typeof value === 'string' ? value : typeof value === 'boolean' ? String(value) : null,
  }))
}

function strategyValue(text: string, original: unknown): number | string | boolean {
  if (typeof original === 'boolean') return text === 'true'
  // exact-ok: typed input to the request's number
  if (typeof original === 'number' && NUMBER.test(text.trim())) return Number(text.trim())
  return text
}

/**
 * The POST /runs body for the form, or the errors to show next to the fields (Chinese). Untouched fields
 * are left out; `save` is left to the service (true: the run goes into 历史, except in the demo).
 */
export function buildRunBody(form: FormState, context: BuildContext): BuildResult {
  const errors: FieldErrors = {}
  const body: RunBody = { ticker: form.ticker.trim() }
  if (!body.ticker) errors.ticker = t('请填写要回测的标的，例如 600519 或 SHA:600519')

  if (!form.method) {
    errors.method = t('请选择一个方法')
  } else if (form.method.kind === 'preset') {
    const preset = context.presets.find((item) => item.id === form.method!.id)
    if (!preset) errors.method = t('这个方法现在不可用，请重新选择')
    body.preset = form.method.id
    const params: Record<string, number | string> = {}
    for (const param of preset?.params ?? []) {
      const text = (form.params[param.key] ?? '').trim()
      if (text === '') continue
      if (isDateParam(param)) {
        if (!validDay(text)) errors[`param:${param.key}`] = t('{label}应为 YYYY-MM-DD 格式的日期', { label: param.label })
        params[param.key] = text
        continue
      }
      const problem = checkNumber(text, { label: param.label, min: param.min, max: param.max, unit: unitSuffix(param.unit) })
      if (problem) errors[`param:${param.key}`] = problem
      params[param.key] = Number(text) // exact-ok: typed input to the request's number
    }
    if (Object.keys(params).length) body.params = params
  } else {
    body.strategy = form.method.id
    const strategy = context.strategies?.find((item) => item.id === form.method!.id)
    const params: Record<string, number | string | boolean> = {}
    for (const [key, original] of Object.entries(strategy?.parameters ?? {})) {
      const text = form.params[key]
      if (text === undefined || text.trim() === '') continue
      if (typeof original === 'number' && !NUMBER.test(text.trim())) errors[`param:${key}`] = t('{key} 应为数字', { key })
      params[key] = strategyValue(text, original)
    }
    if (Object.keys(params).length) body.params = params
  }

  if (form.period === 'custom') {
    body.period = 'custom'
    if (!form.start.trim()) errors.start = t('自定义区间需要开始日期')
    else if (!validDay(form.start.trim())) errors.start = t('开始日期应为 YYYY-MM-DD')
    else body.start_date = form.start.trim()
    if (form.end.trim()) {
      if (!validDay(form.end.trim())) errors.end = t('结束日期应为 YYYY-MM-DD')
      else body.end_date = form.end.trim()
    }
    if (body.start_date && body.end_date && body.start_date >= body.end_date) errors.end = t('结束日期必须晚于开始日期')
  } else if (form.period !== '3y') {
    body.period = form.period
  }

  const numberField = (key: FieldKey, text: string, bounds: Bounds, set: (value: number) => void) => {
    if (!text.trim()) return
    const problem = checkNumber(text, bounds)
    if (problem) errors[key] = problem
    else set(Number(text.trim())) // exact-ok: typed input to the request's number
  }
  numberField('capital', form.capital, { label: t('本金'), min: 0, minExclusive: true, max: 1e12 }, (v) => { body.capital = v })
  const rate = (key: FieldKey, text: string, label: string, set: (value: number) => void) => {
    if (!text.trim()) return
    const problem = checkNumber(text, { label, min: 0, max: 1, maxExclusive: true, unit: '%' })
    if (problem) errors[key] = problem
    else set(percentToFraction(text))
  }
  rate('commissionBuy', form.commissionBuy, t('买入佣金率'), (v) => { body.commission_buy = v })
  rate('commissionSell', form.commissionSell, t('卖出佣金率'), (v) => { body.commission_sell = v })
  numberField('minCommission', form.minCommission, { label: t('每笔最低佣金'), min: 0, max: 1000 }, (v) => { body.min_commission = v })
  if (form.slippage.trim()) {
    const problem = checkNumber(form.slippage, { label: t('滑点'), min: 0, max: 5, maxExclusive: true, unit: '%' })
    if (problem) errors.slippage = problem
    else body.slippage_pct = percentToFraction(form.slippage)
  }
  numberField('lotSize', form.lotSize, { label: t('每手股数'), min: 1, max: 1_000_000, integer: true }, (v) => { body.lot_size = v })
  numberField('warmup', form.warmup, { label: t('预热'), min: 0, max: 400, integer: true, unit: t(' 根') }, (v) => { body.warmup = v })
  if (form.adjust !== 'qfq') body.adjust = form.adjust === 'none' ? 'none' : form.adjust
  if (form.adjust === 'none' && form.allowUnadjusted) body.allow_unadjusted = true
  if (form.benchmark === 'none') body.benchmark = 'none'
  if (form.benchmark === 'custom') {
    const code = form.benchmarkCode.trim().toUpperCase()
    if (!code) errors.benchmark = t('请填写指数代码，例如 IDX:000905')
    else body.benchmark = code
  }
  return Object.keys(errors).length ? { ok: false, errors } : { ok: true, body }
}

function unitSuffix(unit: string | null | undefined): string | undefined {
  if (!unit || unit === 'date') return undefined
  return unit === '%' ? '%' : ` ${unit}`
}

/** The unit shown inside a parameter field ("日", "%", "点"); none for dates. */
export function paramUnit(param: Pick<PresetParam, 'unit'>): string | undefined {
  return param.unit && param.unit !== 'date' ? param.unit : undefined
}

/** One line under a parameter: its default and range, e.g. "默认 20 日 · 可填 2–250". */
export function paramHint(param: PresetParam): string {
  if (isDateParam(param)) return param.default ? t('默认 {default}', { default: param.default }) : t('留空表示从区间第一个交易日买入')
  const unit = param.unit && param.unit !== '%' ? ` ${param.unit}` : param.unit ?? ''
  const parts: string[] = []
  if (param.default !== null && param.default !== undefined && param.default !== '') parts.push(t('默认 {default}{unit}', { default: param.default, unit }))
  if (param.min !== null && param.max !== null) parts.push(t('可填 {min}–{max}{unit}', { min: param.min, max: param.max, unit }))
  return parts.join(' · ')
}

// -------------------------------------------------------------------------------------------------
// Refusals of POST /runs, next to the field they are about

const SPEC_FIELDS: Record<string, FieldKey> = {
  ticker: 'ticker', preset: 'method', strategy: 'method', period: 'start', start_date: 'start', end_date: 'end',
  capital: 'capital', commission_rate: 'commissionBuy', commission_buy: 'commissionBuy', commission_sell: 'commissionSell',
  min_commission: 'minCommission', slippage_pct: 'slippage', lot_size: 'lotSize', adjust: 'adjust',
  allow_unadjusted: 'adjust', benchmark: 'benchmark', warmup: 'warmup',
}

// Words that name a field in the service's messages, checked in this order. They are the Chinese ones: an English
// answer carries the Chinese message beside the shown one (`detail_original`).
const MESSAGE_FIELDS: [RegExp, FieldKey][] = [
  [/开始日期|start_date|自定义区间/, 'start'], // zh-ok
  [/结束日期|end_date/, 'end'], // zh-ok
  [/对比基准|指数代码|IDX:/, 'benchmark'], // zh-ok
  [/本金|初始资金/, 'capital'], // zh-ok
  [/买入佣金/, 'commissionBuy'], // zh-ok
  [/卖出佣金/, 'commissionSell'], // zh-ok
  [/最低佣金/, 'minCommission'], // zh-ok
  [/滑点/, 'slippage'], // zh-ok
  [/每手|整手|lot_size/, 'lotSize'], // zh-ok
  [/预热|warmup/, 'warmup'], // zh-ok
  [/复权|除权/, 'adjust'], // zh-ok
  [/预设方法|方法|策略/, 'method'], // zh-ok
  [/标的|代码|演示模式只能|指数，不能/, 'ticker'], // zh-ok
]

// Messages about two parameters together (the presets' own checks, backtesting/presets.py), shown next to
// each of them when the method has both.
const PARAM_PAIRS: [RegExp, string[]][] = [
  [/买入的 RSI 线.*卖出的 RSI 线/, ['buy_below', 'sell_above']], // zh-ok
]

/**
 * Where to show the service's refusal of a run: the field each message is about (from `errors[].field`,
 * a parameter's 「label」, “label” in English, or the words of the message), else `form`. Messages are shown as
 * the service wrote them; the words are looked for in the Chinese message. A server error (5xx) is never a field's fault.
 */
export function refusalErrors(refusal: ApiRefusal, params: PresetParam[]): FieldErrors {
  const out: FieldErrors = {}
  const add = (key: FieldKey, message: string) => {
    out[key] = out[key] ? `${out[key]}${t('；')}${message}` : message
  }
  if (refusal.status === undefined || refusal.status >= 500 || refusal.status === 429) {
    add('form', refusal.message)
    return out
  }
  const original = refusal.original ?? refusal.message
  const items = refusal.errors.length ? refusal.errors : [{ field: '', message: refusal.message }]
  for (const item of items) {
    const message = item.message || refusal.message
    const words = message === refusal.message ? original : message
    const field = item.field ? SPEC_FIELDS[item.field] : undefined
    const param = params.find(({ label }) => message.includes(`「${label}」`) || message.includes(`“${label}”`) || message.startsWith(label))
      ?? (item.field === 'params' || !field ? params.find((p) => message.includes(p.label)) : undefined)
    if (param && (!field || item.field === 'params')) {
      add(`param:${param.key}`, message)
      continue
    }
    if (field) {
      add(field, message)
      continue
    }
    const pair = PARAM_PAIRS.find(([pattern, keys]) => pattern.test(words) && keys.every((key) => params.some((p) => p.key === key)))
    if (pair) {
      for (const key of pair[1]) add(`param:${key}`, message)
      continue
    }
    const matched = MESSAGE_FIELDS.find(([pattern]) => pattern.test(words))
    add(matched ? matched[1] : 'form', message)
  }
  return out
}

// -------------------------------------------------------------------------------------------------
// Links into the page

export interface EntryLink {
  ticker: string | null
  preset: string | null
  strategy: string | null
  entry: string | null
  from: LinkSource | null
  capital: string | null
  period: PeriodPreset | null
  /** A custom period; `start` alone runs to the latest complete bar. */
  start: string | null
  end: string | null
  warmup: string | null
  params: Record<string, string>
  entryPrice: string | null
  stopPrice: string | null
  targetPrice: string | null
  plan: string | null
  run: string | null
  tab: TabId | null
}

const RESERVED = new Set(['ticker', 'preset', 'strategy', 'entry', 'from', 'capital', 'period', 'plan', 'run', 'tab', 'sweep',
  'entry_price', 'stop_price', 'target_price', 'start', 'end', 'warmup', 'methods', 'tickers', 'train', 'metric'])
/** A parameter whose own name is one of the keys above is written `p.<key>`. */
const PARAM_PREFIX = 'p.'

/** A method's parameters as link keys: `stop_pct`, or `p.period` when the name means something else in a link. */
export function paramKeys(params: Record<string, string | number | null | undefined>): Record<string, string | number | null | undefined> {
  return Object.fromEntries(Object.entries(params).map(([key, value]) => [RESERVED.has(key) ? `${PARAM_PREFIX}${key}` : key, value]))
}

const clean = (value: string | null) => (value === null || value.trim() === '' ? null : value.trim())

/** Longer than any code or name of one: an address that holds more is not a link of this app. */
const MAX_CODE = 32

/** A code from an address, or null for text no code can be (it would only stretch the page). */
export const linkCode = (value: string | null): string | null => {
  const text = clean(value)?.toUpperCase().replace('：', ':') ?? null
  return text !== null && text.length <= MAX_CODE ? text : null
}

/** A run's id from an address: letters and digits (the service makes 12 hex digits), else null. */
export const linkId = (value: string | null): string | null => {
  const text = clean(value)
  return text !== null && /^[\w-]{1,64}$/.test(text) ? text : null
}

/** The link's keys (see the contract at the top of this file). */
export function parseLink(search: string | URLSearchParams): EntryLink {
  const query = typeof search === 'string' ? new URLSearchParams(search.startsWith('?') ? search.slice(1) : search) : search
  const from = clean(query.get('from'))
  const period = clean(query.get('period'))
  const tab = clean(query.get('tab'))
  const params: Record<string, string> = {}
  query.forEach((value, key) => {
    if (value.trim() === '') return
    if (key.startsWith(PARAM_PREFIX)) params[key.slice(PARAM_PREFIX.length)] = value.trim()
    else if (!RESERVED.has(key) && !key.startsWith('grid.')) params[key] = value.trim()
  })
  const start = clean(query.get('start'))
  const end = clean(query.get('end'))
  return {
    ticker: linkCode(query.get('ticker')),
    preset: clean(query.get('preset')),
    strategy: clean(query.get('strategy')),
    entry: clean(query.get('entry')),
    from: from === 'holding' || from === 'plan' || from === 'watch' ? from : null,
    capital: clean(query.get('capital')),
    period: period === '1y' || period === '3y' || period === '5y' ? period : null,
    start: start && validDay(start) ? start : null,
    end: end && validDay(end) ? end : null,
    warmup: clean(query.get('warmup')),
    params,
    entryPrice: clean(query.get('entry_price')),
    stopPrice: clean(query.get('stop_price')),
    targetPrice: clean(query.get('target_price')),
    plan: clean(query.get('plan')),
    run: linkId(query.get('run')),
    tab: tab === 'sweep' || tab === 'history' || tab === 'data' || tab === 'strategies' || tab === 'quick' ? tab : null,
  }
}

/** True when the link asks to prefill the form (as opposed to opening a run or a tab). */
export function hasPrefill(link: EntryLink): boolean {
  return Boolean(link.ticker || link.preset || link.strategy || link.entry)
}

export interface Prefill {
  form: FormState
  /** Lines to show near the form: where the link came from and any conversion it made. */
  notes: string[]
  /** Parameter conversions shown under the field, by parameter key. */
  conversions: Record<string, string>
}

const SOURCE_TEXT: Record<LinkSource, string> = { holding: t('来自持仓'), plan: t('来自交易计划'), watch: t('来自行情') }

function stripSign(text: string): string {
  return text.startsWith('-') ? text.slice(1) : text
}

/** The form a link asks for, on top of `base` (presets and strategies decide which keys apply). */
export function prefillFromLink(link: EntryLink, context: BuildContext, base: FormState = EMPTY_FORM): Prefill {
  const form: FormState = { ...base, params: {} }
  const notes: string[] = []
  const conversions: Record<string, string> = {}
  if (link.ticker) form.ticker = link.ticker
  let method: Method | null = base.method
  if (link.strategy && (!context.strategies || context.strategies.some((item) => item.id === link.strategy))) {
    method = { kind: 'strategy', id: link.strategy }
  } else if (link.preset) {
    if (context.presets.some((item) => item.id === link.preset)) method = { kind: 'preset', id: link.preset }
    else notes.push(t('链接里的方法 {preset} 现在没有，已改用默认方法', { preset: link.preset }))
  }
  form.method = method ?? defaultMethod(context.presets)
  const params = methodParams(form.method, context)
  for (const param of params) {
    const given = link.params[param.key]
    if (given !== undefined) form.params[param.key] = given
    else if (isDateParam(param) && link.entry) form.params[param.key] = link.entry
  }
  // A plan's absolute prices as % of its entry price, for presets that take stop / target in %.
  if (link.entryPrice) {
    const convert = (key: string, price: string | null, below: boolean) => {
      const param = params.find((item) => item.key === key)
      if (!param || !price || form.params[key] !== undefined) return
      const change = percentChange(link.entryPrice, price, 2)
      if (change === null) return
      const lower = change.startsWith('-')
      if (lower !== below || change === '0' || change === '0.00') {
        const said = { price, entry: link.entryPrice }
        conversions[key] = below ? t('计划止损价 {price} 不低于买入价 {entry}，没有换算', said) : t('计划止盈价 {price} 不高于买入价 {entry}，没有换算', said)
        return
      }
      form.params[key] = stripSign(change)
      const said = { price, entry: link.entryPrice, percent: stripSign(change) }
      conversions[key] = below ? t('按计划换算：止损价 {price} 相对计划买入价 {entry} 为 {percent}%', said) : t('按计划换算：止盈价 {price} 相对计划买入价 {entry} 为 {percent}%', said)
    }
    convert('stop_pct', link.stopPrice, true)
    convert('target_pct', link.targetPrice, false)
  }
  if (link.start) {
    form.period = 'custom'
    form.start = link.start
    form.end = link.end ?? ''
  } else if (link.period) form.period = link.period
  if (link.warmup) form.warmup = link.warmup
  if (link.capital) form.capital = link.capital
  if (link.from) notes.unshift(link.plan ? t('{source}（计划 #{plan}）', { source: SOURCE_TEXT[link.from], plan: link.plan }) : SOURCE_TEXT[link.from])
  return { form, notes, conversions }
}

/** `/backtest?...` for the given keys; empty values are left out. */
export function backtestHref(keys: Record<string, string | number | null | undefined>): string {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(keys)) {
    if (value === null || value === undefined || String(value).trim() === '') continue
    query.set(key, String(value))
  }
  const text = query.toString()
  return text ? `/backtest?${text}` : '/backtest'
}

/** From a holding: 均线趋势 on the stock, with the position's cost as 本金 when it is known and positive. */
export function holdingLink(ticker: string, cost?: string | null): string {
  // exact-ok: only the sign of the cost is read; the text is passed on as it is
  const capital = cost && /^\d+(?:\.\d+)?$/.test(cost.trim()) && Number(cost) > 0 ? cost.trim() : null
  return backtestHref({ ticker, preset: 'ma_trend', from: 'holding', capital })
}

/** From the stock's page or the watchlist. */
export function watchLink(ticker: string): string {
  return backtestHref({ ticker, preset: 'ma_trend', from: 'watch' })
}

export interface PlanLinkInput {
  id: number | string
  ticker: string
  entry_low: string | null
  entry_high: string | null
  stop_price: string | null
  target_price: string | null
  /** The day the plan applies from (activation, else creation), YYYY-MM-DD. */
  entry_day: string | null
}

/**
 * From a trade plan: the 止损止盈 preset bought on the plan's day, with its absolute stop and target (the
 * page converts them to % of the entry price: the middle of the entry range, or its one bound).
 */
export function planLink(plan: PlanLinkInput): string {
  const low = plan.entry_low?.trim() || null
  const high = plan.entry_high?.trim() || null
  const entry = low && high ? decMul(decAdd(low, high), '0.5') : low ?? high
  return backtestHref({
    ticker: plan.ticker, preset: 'stop_target', entry: plan.entry_day, from: 'plan', plan: plan.id,
    entry_price: entry, stop_price: plan.stop_price, target_price: plan.target_price,
  })
}

// -------------------------------------------------------------------------------------------------
// What the form says about the defaults


/** The market default commission and the taxes the schedule adds, for the hint under the fee fields. */
export function feeDefaultsLine(defaults: Pick<Defaults, 'commission' | 'currency' | 'taxes'> | null | undefined): string {
  if (!defaults?.commission || typeof defaults.commission.rate !== 'number') {
    return t('留空按市场默认佣金；印花税、过户费等法定费用由系统按成交日另计，不要算进佣金率')
  }
  const unit = UNITS[defaults.currency] ?? defaults.currency
  const { rate, min } = defaults.commission
  const commission = rate === 0 && !min ? t('佣金 0') : t('佣金 {rate}%，每笔最低 {min} {unit}', { rate: fractionToPercentText(rate), min: min ?? 0, unit })
  const taxes = (defaults.taxes ?? [])
    .map((tax) => {
      const [side, name] = [worded(tax.side_label, SIDES[(tax.sides ?? []).join('/')]), worded(tax.name, FEE_NAMES[tax.id])]
      return side && name ? t('{side}{name}', { side, name }) : side || name || ''
    }).filter(Boolean)
  return taxes.length
    ? t('留空按市场默认：{commission}；{taxes}按成交日的法定费率另计，不含在佣金里', { commission, taxes: taxes.join(t('、')) })
    : t('留空按市场默认：{commission}；这个市场没有另计的印花税', { commission })
}

/** Edited advanced settings in words, e.g. ["本金 50000", "滑点 0.1%"], for the line above the run button. */
export function changedSettings(
  form: FormState,
  currency: string | null,
  defaults?: { capital?: number | null; slippage_pct?: number | null } | null,
): string[] {
  const unit = currency ? UNITS[currency] ?? currency : ''
  const out: string[] = []
  // A value equal to the market default (as a run opened from history carries it) is not an edit.
  const same = (typed: string, value: number | null | undefined) => finite(value) && decCmp(typed, String(value)) === 0
  const capital = form.capital.trim()
  const behind = unit ? ` ${unit}` : ''
  if (capital && !same(capital, defaults?.capital)) out.push(t('本金 {amount}', { amount: `${capital}${behind}` }))
  if (form.commissionBuy.trim() || form.commissionSell.trim()) {
    const rate = (typed: string) => (typed.trim() ? `${typed.trim()}%` : tc('inline', '默认'))
    out.push(t('佣金 买 {buy} / 卖 {sell}', { buy: rate(form.commissionBuy), sell: rate(form.commissionSell) }))
  }
  if (form.minCommission.trim()) out.push(t('每笔最低佣金 {amount}', { amount: `${form.minCommission.trim()}${behind}` }))
  const slippage = form.slippage.trim()
  if (slippage && !(finite(defaults?.slippage_pct) && decCmp(slippage, fractionToPercentText(defaults?.slippage_pct)) === 0)) out.push(t('滑点 {slippage}%', { slippage }))
  if (form.lotSize.trim()) out.push(t('每手 {shares} 股', { shares: form.lotSize.trim() }))
  if (form.warmup.trim()) out.push(t('预热 {bars} 根', { bars: form.warmup.trim() }))
  if (form.adjust !== 'qfq') out.push(form.adjust === 'hfq' ? tc('inline', '后复权') : tc('inline', '不复权'))
  if (form.benchmark === 'none') out.push(tc('inline', '不对比指数'))
  if (form.benchmark === 'custom' && form.benchmarkCode.trim()) out.push(t('对比 {code}', { code: form.benchmarkCode.trim().toUpperCase() }))
  return out
}

/**
 * The form a finished run was made with (its manifest spec), to change a parameter and run again: the
 * method, its parameters, the period, and the settings the run used (capital, fees, slippage, lot,
 * adjustment, index). What the spec does not carry stays as in `base`.
 */
export function formFromSpec(spec: Record<string, any> | null | undefined, base: FormState = EMPTY_FORM): FormState {
  if (!spec || typeof spec !== 'object') return base
  const strategy = spec.strategy ?? {}
  const method: Method | null = strategy.kind === 'preset' && strategy.id
    ? { kind: 'preset', id: String(strategy.id) }
    : strategy.kind === 'strategy' && strategy.id ? { kind: 'strategy', id: String(strategy.id) } : base.method
  const params: Record<string, string> = {}
  for (const [key, value] of Object.entries((strategy.params ?? {}) as Record<string, unknown>)) {
    if (value === null || value === undefined) continue
    params[key] = typeof value === 'object' ? JSON.stringify(value) : String(value)
  }
  const period = spec.period?.preset
  const plain = (value: unknown, fallback: string) => (finite(value) ? String(value) : fallback)
  const percent = (value: unknown, fallback: string) => (finite(value) ? fractionToPercentText(value) : fallback)
  const benchmark = typeof spec.benchmark === 'string' ? spec.benchmark.trim() : ''
  return {
    ...base,
    ticker: typeof spec.ticker === 'string' ? spec.ticker : base.ticker,
    method,
    params,
    period: period === '1y' || period === '3y' || period === '5y' || period === 'custom' ? period : base.period,
    start: period === 'custom' ? spec.period?.start ?? '' : '',
    end: period === 'custom' ? spec.period?.requested_end ?? spec.period?.end ?? '' : '',
    capital: plain(spec.capital, base.capital),
    commissionBuy: percent(spec.commission_buy, base.commissionBuy),
    commissionSell: percent(spec.commission_sell, base.commissionSell),
    minCommission: plain(spec.min_commission, base.minCommission),
    slippage: percent(spec.slippage_pct, base.slippage),
    lotSize: plain(spec.lot_size, base.lotSize),
    // The service stores 不复权 as an empty string ('none' is how the form sends it).
    adjust: spec.adjust === '' || spec.adjust === 'none' ? 'none' : spec.adjust === 'qfq' || spec.adjust === 'hfq' ? spec.adjust : base.adjust,
    allowUnadjusted: typeof spec.allow_unadjusted === 'boolean' ? spec.allow_unadjusted : base.allowUnadjusted,
    benchmark: !benchmark ? base.benchmark : benchmark === 'auto' || benchmark === 'none' ? benchmark : 'custom',
    benchmarkCode: benchmark && benchmark !== 'auto' && benchmark !== 'none' ? benchmark : base.benchmarkCode,
  }
}
