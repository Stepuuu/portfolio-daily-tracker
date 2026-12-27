// The addresses of 回测 and the links other pages use to open it, what is typed as numbers and days, and where a refusal of the service is
// shown. The form itself is in form3.ts. Pure TypeScript (no `@/` imports, no JSX) so node tests can load it.
//
// URL contract (WP6). Other pages link to the backtest page with
//
//   /backtest?ticker=EXCH:CODE&preset=<id>&entry=<YYYY-MM-DD>&from=holding|plan|watch
//
// and these optional keys:
//   capital=<amount>        本金 in the instrument's currency (a holding passes its cost)
//   period=1y|3y|5y|10y     the period preset (default 3y)
//   <param key>=<value>     a parameter of the chosen preset by its key in the library, e.g.
//                           stop_pct=8&target_pct=20 (unknown keys are ignored)
//   entry_price=, stop_price=, target_price=
//                           a trade plan's absolute prices: when the preset has stop_pct / target_pct and
//                           they are not given, they are converted to % of entry_price on the page, and
//                           the conversion is shown next to the fields
//   plan=<id>               the trade plan the link came from (shown only)
//   strategy=<id>           a strategy of the library instead of a preset
//   run=<id>                open that run (in progress, finished or saved); a ticker next to it fills the
//                           form, so a run that is no longer kept can be made again
//   start=, end=            a custom period (instead of period=); warmup=<bars> bars before it
//   cost_model=size|fixed|none, cost_times=, slippage_pct=
//                           买卖的代价, as in the body of POST /runs. The links of the app say size; one that names no model, or a
//                           slippage, is an older one and gets the fixed rate it had
//   p.<param key>=<value>   as <param key>=, for a parameter named like a key above (均线趋势's `period`)
// From version 3 on the section has five places, each with an address of its own (`newAddress` says where an old one leads):
//   /backtest (测策略)  /backtest/write  /backtest/data?ticker=  /backtest/search  /backtest/runs
//   /backtest/runs/<id>?view=trades|costs|robust|data|code|log   one result; a prefill beside it is offered when it is gone
//   /backtest/compare?ids=<id>,<id>                              two to five results side by side
// `entry` fills the preset's date parameter (unit "date", e.g. stop_target's entry_date). A link
// prefills the form and never starts a run by itself. Build links with `backtestHref`, `holdingLink`,
// `planLink` or `watchLink`.
//
// The addresses of the page before version 3 (?tab=, ?run=, ?sweep=, ?methods=1) are in other people's bookmarks and notes: they lead on.
//
// Percentages are typed in percent units ("0.025" for 0.025%) and sent as fractions (0.00025), converted on the decimal string, not
// through float arithmetic. The commission fields are the commission alone: taxes and levies are charged by the dated fee schedule.
import { fmtPct } from '../../lib/format.ts'
import { decAdd, decMul } from '../ledger/decimal.ts'
import { percentChange } from '../market/decimal.ts'
import type { CostModel, Param } from './contract.ts'
import type { ApiRefusal, RunBody } from './types.ts'
import { t } from '../../lib/i18n.ts'

const finite = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value)

export type PeriodPreset = '1y' | '3y' | '5y' | '10y' | 'custom'
type LinkSource = 'holding' | 'plan' | 'watch'

/** The method of a run: a preset, or any other strategy of the library. */
export type Method = { kind: 'preset'; id: string } | { kind: 'strategy'; id: string }

export interface FormState {
  ticker: string
  method: Method | null
  /** Parameters as typed, by key; '' (or missing) means the default. Booleans as 'true'/'false'. */
  params: Record<string, string>
  period: PeriodPreset
  start: string
  end: string
  /** '': the service takes the usual one, or as much as one lot needs. */
  capital: string
  /** Percent units: "0.025" is 0.025%. */
  commissionBuy: string
  commissionSell: string
  minCommission: string
  /** Percent units: "0.05" is 0.05%. */
  slippage: string
  lotSize: string
  benchmark: 'auto' | 'none' | 'custom'
  benchmarkCode: string
  /** Bars before the period that only feed the indicators; '' lets the method decide. */
  warmup: string
}

export const EMPTY_FORM: FormState = {
  ticker: '', method: null, params: {}, period: '3y', start: '', end: '', capital: '', commissionBuy: '',
  commissionSell: '', minCommission: '', slippage: '', lotSize: '', benchmark: 'auto', benchmarkCode: '', warmup: '',
}

// -------------------------------------------------------------------------------------------------
// Days

const DAY = /^\d{4}-\d{2}-\d{2}$/

export function validDay(text: string): boolean {
  if (!DAY.test(text)) return false
  const [y, m, d] = text.split('-').map(Number)
  const date = new Date(Date.UTC(y, m - 1, d))
  return date.getUTCFullYear() === y && date.getUTCMonth() === m - 1 && date.getUTCDate() === d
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

export const NUMBER = /^-?\d+(?:\.\d+)?$/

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

/** The days of a custom period as the request names them; what is wrong with them goes into `errors`. */
export function customPeriod(form: Pick<FormState, 'start' | 'end'>, errors: FieldErrors): Pick<RunBody, 'start_date' | 'end_date'> {
  const body: Pick<RunBody, 'start_date' | 'end_date'> = {}
  if (!form.start.trim()) errors.start = t('自定义区间需要开始日期')
  else if (!validDay(form.start.trim())) errors.start = t('开始日期应为 YYYY-MM-DD')
  else body.start_date = form.start.trim()
  if (form.end.trim()) {
    if (!validDay(form.end.trim())) errors.end = t('结束日期应为 YYYY-MM-DD')
    else body.end_date = form.end.trim()
  }
  if (body.start_date && body.end_date && body.start_date >= body.end_date) errors.end = t('结束日期必须晚于开始日期')
  return body
}

/** MAX_WARMUP of the engine. */
const MAX_WARMUP = 3000

type AccountForm = Pick<FormState, 'capital' | 'commissionBuy' | 'commissionSell' | 'minCommission' | 'slippage' | 'lotSize' | 'warmup' | 'benchmark' | 'benchmarkCode'>

/** Capital, costs, lot, warm-up and index of a request: only what was typed; what is wrong goes into `errors`. */
export function accountFields(form: AccountForm, errors: FieldErrors): Partial<RunBody> {
  const body: Partial<RunBody> = {}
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
  numberField('warmup', form.warmup, { label: t('提前读的天数'), min: 0, max: MAX_WARMUP, integer: true, unit: t(' 天') }, (v) => { body.warmup = v })
  if (form.benchmark === 'none') body.benchmark = 'none'
  if (form.benchmark === 'custom') {
    const code = form.benchmarkCode.trim().toUpperCase()
    if (!code) errors.benchmark = t('请填写指数代码，例如 IDX:000905')
    else body.benchmark = code
  }
  return body
}

export function unitSuffix(unit: string | null | undefined): string | undefined {
  if (!unit || unit === 'date') return undefined
  return unit === '%' ? '%' : ` ${unit}`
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
  [/提前读的天数|warmup/, 'warmup'], // zh-ok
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
export function refusalErrors(refusal: ApiRefusal, params: Pick<Param, 'key' | 'label'>[]): FieldErrors {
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
  costModel: CostModel | null
  costTimes: string | null
  /** Percent units, as the form has it. */
  slippage: string | null
  params: Record<string, string>
  entryPrice: string | null
  stopPrice: string | null
  targetPrice: string | null
  plan: string | null
}

const RESERVED = new Set(['ticker', 'preset', 'strategy', 'entry', 'from', 'capital', 'period', 'plan', 'run', 'tab', 'sweep',
  'entry_price', 'stop_price', 'target_price', 'start', 'end', 'warmup', 'methods', 'tickers', 'train', 'metric', 'view', 'mode', 'ids', 'cost_model', 'cost_times', 'slippage_pct'])
/** A parameter whose own name is one of the keys above is written `p.<key>`. */
const PARAM_PREFIX = 'p.'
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
  const params: Record<string, string> = {}
  query.forEach((value, key) => {
    if (value.trim() === '') return
    if (key.startsWith(PARAM_PREFIX)) params[key.slice(PARAM_PREFIX.length)] = value.trim()
    else if (!RESERVED.has(key) && !key.startsWith('grid.')) params[key] = value.trim()
  })
  const start = clean(query.get('start'))
  const end = clean(query.get('end'))
  const plain = (key: string) => { const text = clean(query.get(key)); return text !== null && /^\d+(\.\d+)?$/.test(text) ? text : null }
  const slippage = plain('slippage_pct')
  return {
    ticker: linkCode(query.get('ticker')),
    preset: clean(query.get('preset')),
    strategy: clean(query.get('strategy')),
    entry: clean(query.get('entry')),
    from: from === 'holding' || from === 'plan' || from === 'watch' ? from : null,
    capital: clean(query.get('capital')),
    period: period === '1y' || period === '3y' || period === '5y' || period === '10y' ? period : null,
    start: start && validDay(start) ? start : null,
    end: end && validDay(end) ? end : null,
    warmup: clean(query.get('warmup')),
    costModel: (['size', 'fixed', 'none'] as const).find((model) => model === query.get('cost_model')) ?? null,
    costTimes: plain('cost_times'),
    slippage: slippage && fractionToPercentText(Number(slippage)), // exact-ok: typed text to the fraction the service takes
    params,
    entryPrice: clean(query.get('entry_price')),
    stopPrice: clean(query.get('stop_price')),
    targetPrice: clean(query.get('target_price')),
    plan: clean(query.get('plan')),
  }
}

/** The old tabs of /backtest and the places they became. */
const TAB_PLACES: Record<string, string> = {
  sweep: '/backtest/search', history: '/backtest/runs', data: '/backtest/data', strategies: '/backtest/write',
}

/**
 * Where an address of the old page (/backtest?tab=…, ?run=…, ?sweep=…, ?methods=1) leads now, or null when it stays on /backtest: a
 * prefill, which fills the bar and never runs. What else the address holds travels along, so a run that is gone can be made
 * again from the prefill beside it, and a search opens with its form.
 */
export function newAddress(search: string | URLSearchParams): string | null {
  const query = new URLSearchParams(typeof search === 'string' ? search.replace(/^\?/, '') : search)
  const tab = clean(query.get('tab'))
  const run = linkId(query.get('run'))
  const to = (path: string) => {
    const rest = query.toString()
    return rest ? `${path}?${rest}` : path
  }
  query.delete('tab')
  if (tab && TAB_PLACES[tab]) {
    query.delete('run')
    return to(TAB_PLACES[tab])
  }
  if (clean(query.get('sweep'))) return to('/backtest/search')
  if (run) {
    query.delete('run')
    return to(runPath(run))
  }
  if (query.get('methods') === '1') {
    query.delete('methods')
    query.set('mode', 'methods')
    return to('/backtest/search')
  }
  return null
}

/** The address of one result; `view` is the detail tab (概览 is left out). */
export function runPath(id: string, view?: string | null): string {
  const path = `/backtest/runs/${encodeURIComponent(id)}`
  return view ? `${path}?view=${encodeURIComponent(view)}` : path
}

/** Two to five results side by side; with one, the page asks for the other. */
export const comparePath = (ids: string[]): string => `/backtest/compare?ids=${ids.map(encodeURIComponent).join(',')}`

/** True when the link asks to prefill the form (as opposed to opening a run or a tab). */
export function hasPrefill(link: EntryLink): boolean {
  return Boolean(link.ticker || link.preset || link.strategy || link.entry)
}

const SOURCE_TEXT: Record<LinkSource, string> = { holding: t('来自持仓'), plan: t('来自交易计划'), watch: t('来自行情') }

function stripSign(text: string): string {
  return text.startsWith('-') ? text.slice(1) : text
}

/** Where the link came from, in words; nothing when it does not say. */
export function linkSource(link: EntryLink): string[] {
  if (!link.from) return []
  return [link.plan ? t('{source}（计划 #{plan}）', { source: SOURCE_TEXT[link.from], plan: link.plan }) : SOURCE_TEXT[link.from]]
}

/**
 * A plan's absolute prices as % of its entry price, for methods that take their stop and target in %: written into `values`, and
 * returned in words by parameter. `keys` are the method's parameters; one the link gives itself stays as it is.
 */
export function planPercents(link: EntryLink, keys: string[], values: Record<string, string>): Record<string, string> {
  const conversions: Record<string, string> = {}
  const convert = (key: string, price: string | null, below: boolean) => {
    if (!keys.includes(key) || !link.entryPrice || !price || values[key] !== undefined) return
    const change = percentChange(link.entryPrice, price, 2)
    if (change === null) return
    const lower = change.startsWith('-')
    if (lower !== below || change === '0' || change === '0.00') {
      const said = { price, entry: link.entryPrice }
      conversions[key] = below ? t('计划止损价 {price} 不低于买入价 {entry}，没有换算', said) : t('计划止盈价 {price} 不高于买入价 {entry}，没有换算', said)
      return
    }
    values[key] = stripSign(change)
    const said = { price, entry: link.entryPrice, percent: stripSign(change) }
    conversions[key] = below ? t('按计划换算：止损价 {price} 相对计划买入价 {entry} 为 {percent}%', said) : t('按计划换算：止盈价 {price} 相对计划买入价 {entry} 为 {percent}%', said)
  }
  convert('stop_pct', link.stopPrice, true)
  convert('target_pct', link.targetPrice, false)
  return conversions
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

/** A run begun in the app takes the costs a new form has, and its link says so. */
const COSTS = { cost_model: 'size' }

/** From a holding: 均线趋势 on the stock, with the position's cost as 本金 when it is known and positive. */
export function holdingLink(ticker: string, cost?: string | null): string {
  // exact-ok: only the sign of the cost is read; the text is passed on as it is
  const capital = cost && /^\d+(?:\.\d+)?$/.test(cost.trim()) && Number(cost) > 0 ? cost.trim() : null
  return backtestHref({ ticker, preset: 'ma_trend', from: 'holding', capital, ...COSTS })
}

/** From the stock's page or the watchlist. */
export function watchLink(ticker: string): string {
  return backtestHref({ ticker, preset: 'ma_trend', from: 'watch', ...COSTS })
}

interface PlanLinkInput {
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
    entry_price: entry, stop_price: plan.stop_price, target_price: plan.target_price, ...COSTS,
  })
}

// -------------------------------------------------------------------------------------------------
// A finished run, read back

const PRESETS: PeriodPreset[] = ['1y', '3y', '5y', '10y', 'custom']

/**
 * What a finished run was made with (its manifest spec), to change a parameter and run again: the method, its parameters, the period,
 * and the settings (capital, fees, slippage, lot, index). What the spec does not carry stays empty.
 */
export function formFromSpec(spec: Record<string, any> | null | undefined): FormState {
  if (!spec || typeof spec !== 'object') return EMPTY_FORM
  const strategy = spec.strategy ?? {}
  const method: Method | null = strategy.kind === 'preset' && strategy.id
    ? { kind: 'preset', id: String(strategy.id) }
    : strategy.kind === 'strategy' && strategy.id ? { kind: 'strategy', id: String(strategy.id) } : null
  const params: Record<string, string> = {}
  for (const [key, value] of Object.entries((strategy.params ?? {}) as Record<string, unknown>)) {
    if (value === null || value === undefined) continue
    params[key] = typeof value === 'object' ? JSON.stringify(value) : String(value)
  }
  const period = spec.period?.preset
  const plain = (value: unknown) => (finite(value) ? String(value) : '')
  const benchmark = typeof spec.benchmark === 'string' && spec.benchmark.trim() ? spec.benchmark.trim() : 'auto'
  const plainIndex = benchmark === 'auto' || benchmark === 'none'
  return {
    ...EMPTY_FORM,
    ticker: typeof spec.ticker === 'string' ? spec.ticker : '',
    method,
    params,
    period: PRESETS.find((value) => value === period) ?? EMPTY_FORM.period,
    start: period === 'custom' ? spec.period?.start ?? '' : '',
    end: period === 'custom' ? spec.period?.requested_end ?? spec.period?.end ?? '' : '',
    capital: plain(spec.capital),
    commissionBuy: fractionToPercentText(spec.commission_buy),
    commissionSell: fractionToPercentText(spec.commission_sell),
    minCommission: plain(spec.min_commission),
    slippage: fractionToPercentText(spec.slippage_pct),
    lotSize: plain(spec.lot_size),
    // Older records do not say whether somebody chose the number.
    warmup: spec.warmup_auto === false ? plain(spec.warmup) : '',
    benchmark: plainIndex ? benchmark : 'custom',
    benchmarkCode: plainIndex ? '' : benchmark,
  }
}
