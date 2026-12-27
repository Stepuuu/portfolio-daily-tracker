// The form of a run, version 3: what the bar above every result holds. It becomes the body of POST /runs with only what the person
// chose (the service applies its own defaults and says so in `settings`), it is read back from a finished run, and two forms are
// compared chip by chip, because the figures on screen may belong to other settings than the bar shows. Pure TypeScript so
// node tests can load it.
import { fmtMoney } from '../../lib/format.ts'
import { t, tc } from '../../lib/i18n.ts'
import { currencyOf } from '../market/format.ts'
import type { CostModel, LibraryItem, Param, PriceMode, RunBody3, RunResult3, Setting } from './contract.ts'
import { draftId, textOfRequest } from './own3.ts'
import {
  EMPTY_FORM, NUMBER, accountFields, checkNumber, customPeriod, formFromSpec, fractionToPercentText, linkSource, percentToFraction,
  planPercents, unitSuffix, validDay, type EntryLink, type FieldErrors, type FormState, type PeriodPreset,
} from './model.ts'

export type Period3 = PeriodPreset

export interface Form3 extends FormState {
  /** The stock's name, once it is known; shown before its code. */
  name: string | null
  /** '': as the method needs it (真实价格, or 前复权 for one that remembers prices). */
  adjust: '' | PriceMode
  /** '': by the holding-period rule. 'rate': the percentage in `dividendRate`. */
  dividendTax: '' | 'none' | 'rate'
  /** Percent units: "10" is 10 %. */
  dividendRate: string
  reinvest: boolean
  rights: 'subscribe' | 'skip'
  /** '': none. 'rate': the yearly percentage in `cashYearly`. */
  cashRate: '' | 'market' | 'rate'
  cashYearly: string
  /** What a trade costs beside its fees, always sent. A new form takes 'size'; what names no model was made with 'fixed', the only one that `slippage` counts for. */
  costModel: CostModel
  /** 'size' only: all of it so many times ("0.5", "1", "2"). */
  costTimes: string
}

export const EMPTY_FORM3: Form3 = {
  ...EMPTY_FORM, name: null, adjust: '', dividendTax: '', dividendRate: '', reinvest: false, rights: 'subscribe', cashRate: '', cashYearly: '',
  costModel: 'size', costTimes: '1',
}

/** 买卖的代价, in the words of its field and of the bars on the tab 成本. */
export const COST_WORDS: Record<CostModel, string> = { size: t('按单子大小估（往高里估的）'), fixed: t('固定比例'), none: tc('cost', '不计') }
export const COST_TIMES: { value: string; label: string }[] = [{ value: '0.5', label: t('一半') }, { value: '1', label: t('照估计') }, { value: '2', label: t('两倍') }]
export const timesWord = (times: number | string): string =>
  (String(times) === '0' ? COST_WORDS.none : COST_TIMES.find(({ value }) => value === String(times))?.label ?? t('{count} 倍', { count: times }))

export const PERIODS3: { value: Period3; label: string }[] = [
  { value: '1y', label: t('近1年') },
  { value: '3y', label: t('近3年') },
  { value: '5y', label: t('近5年') },
  { value: '10y', label: t('近10年') },
  { value: 'custom', label: t('自定义') },
]


export type FieldKey3 = keyof FieldErrors | 'dividendRate' | 'cashYearly'
export type FieldErrors3 = Partial<Record<FieldKey3, string>>

/** The entry of the library the form names; null when it has none (not chosen, or gone). */
export function methodOf(library: LibraryItem[], method: Form3['method']): LibraryItem | null {
  return library.find((item) => item.id === method?.id) ?? null
}

export const methodRef = (item: Pick<LibraryItem, 'id' | 'kind'>): NonNullable<Form3['method']> => ({ kind: item.kind === 'preset' ? 'preset' : 'strategy', id: item.id })

/** The method a fresh form starts with: 均线趋势 when the library has it, else the first that can run. */
export function defaultMethod3(library: LibraryItem[]): Form3['method'] {
  const item = library.find(({ id, problem }) => id === 'ma_trend' && !problem) ?? library.find(({ problem }) => !problem)
  return item ? methodRef(item) : null
}

// -------------------------------------------------------------------------------------------------
// Parameters

const shownUnit = (unit: string | null) => (unit === null ? '' : unit === '%' ? '%' : ` ${unit}`)

/** A parameter's value as typed: what the form holds, else the method's own. */
export function paramText(param: Param, values: Record<string, string>): string {
  const typed = values[param.key]
  if (typed !== undefined && typed.trim() !== '') return typed.trim()
  return param.default === null ? '' : String(param.default)
}

/** The name of a parameter without the remark in brackets ("亏损多少止损（0 表示不用）"), where it stands beside others. Its field says it in full. */
export const plainLabel = (label: string): string => label.replace(/（.*）| \(.*\)/, '')

/**
 * A label and its number as one reads them: what stands before the number, the number, what follows. A number the label asks for stands in its
 * place: "RSI 低于多少时买入" and "30 点" read "RSI 低于", "30", "时买入"; any other follows its label.
 */
export function aroundNumber(label: string, text: string): [string, string, string] {
  const plain = plainLabel(label)
  const [before, after] = plain.split(/多少|几日/, 2) // zh-ok: the service's words
  if (after === undefined || !/^-?[\d.]/.test(text)) return [plain, text, '']
  const days = plain.includes('几日') && /\d$/.test(text) // zh-ok
  return [before, days ? `${text} 日` : text.replace(/ 点$/, ''), after] // zh-ok: the units the label asks for
}

/** The same in one text: "RSI 低于 30 时买入". */
export function withNumber(label: string, text: string): string {
  const [before, number, after] = aroundNumber(label, text)
  return `${before} ${number}${after && /[\d%]$/.test(number) ? ' ' : ''}${after}`
}

/** The value for a chip: "10", "8%", "开", the label of a choice. */
export function paramShown(param: Param, values: Record<string, string>): string {
  const text = paramText(param, values)
  if (param.type === 'boolean') return text === 'true' ? t('开') : t('关')
  if (param.type === 'choice') return param.choices?.find(({ value }) => value === text)?.label ?? text
  if (param.type === 'date') return text || t('不限')
  return param.unit === '%' && text ? `${text}%` : text
}

/** What is wrong with a typed parameter, in words; null when nothing is. An empty field means the default. */
export function checkParam(param: Param, text: string): string | null {
  const value = text.trim()
  if (value === '') return null
  if (param.type === 'date') return validDay(value) ? null : t('{label}应为 YYYY-MM-DD 格式的日期', { label: param.label })
  if (param.type === 'integer' || param.type === 'number') {
    return checkNumber(value, { label: param.label, min: param.min, max: param.max, integer: param.type === 'integer', unit: unitSuffix(param.unit) })
  }
  if (param.type === 'choice') return param.choices?.some((choice) => choice.value === value) ? null : t('{label}没有这个选项', { label: param.label })
  return null
}

/** One line under a parameter: "默认 10 日 · 可填 2–60 日". */
export function paramHint3(param: Param): string {
  const unit = shownUnit(param.unit)
  const parts: string[] = []
  if (param.default !== null && param.default !== '' && typeof param.default !== 'boolean') {
    const chosen = param.choices?.find(({ value }) => value === String(param.default))?.label ?? param.default
    parts.push(t('默认 {default}{unit}', { default: chosen, unit }))
  }
  if (param.min !== null && param.max !== null) parts.push(t('可填 {min}–{max}{unit}', { min: param.min, max: param.max, unit }))
  return parts.join(' · ')
}

function paramValue(param: Param, text: string): number | string | boolean {
  if (param.type === 'boolean') return text === 'true'
  // exact-ok: typed input to the request's number
  return (param.type === 'integer' || param.type === 'number') && NUMBER.test(text) ? Number(text) : text
}

// -------------------------------------------------------------------------------------------------
// The request

export type BuildResult3 = { ok: true; body: RunBody3 } | { ok: false; errors: FieldErrors3 }

/**
 * The body of POST /runs for the form, or what is wrong, field by field. Only what was chosen is sent. A method the library does not
 * have, or one that cannot run, is an error: the page never runs another one in its place.
 */
export function buildBody3(form: Form3, library: LibraryItem[]): BuildResult3 {
  const errors: FieldErrors3 = {}
  const body: RunBody3 = { ticker: form.ticker.trim() }
  if (!body.ticker) errors.ticker = t('请先选一只股票')
  const item = methodOf(library, form.method)
  if (!form.method) errors.method = t('请选择一个方法')
  else if (!item) errors.method = t('这个方法现在没有了，请重新选择')
  else if (item.problem) errors.method = t('这个方法现在不能运行：{problem}', { problem: item.problem.message })
  if (item) {
    if (item.kind === 'preset') body.preset = item.id
    else body.strategy = item.id
    const params: NonNullable<RunBody3['params']> = {}
    for (const param of item.params) {
      const text = (form.params[param.key] ?? '').trim()
      if (text === '') continue
      const problem = checkParam(param, text)
      if (problem) errors[`param:${param.key}`] = problem
      else params[param.key] = paramValue(param, text)
    }
    if (Object.keys(params).length) body.params = params
  }
  if (form.period === 'custom') Object.assign(body, { period: 'custom' }, customPeriod(form, errors))
  else body.period = form.period
  Object.assign(body, accountFields({ ...form, slippage: form.costModel === 'fixed' ? form.slippage : '' }, errors), { cost_model: form.costModel })
  if (form.costModel === 'size' && form.costTimes !== '1') body.cost_times = Number(form.costTimes) // exact-ok: one of the choices as the request's number
  if (form.adjust) body.adjust = form.adjust
  if (form.adjust === 'none') body.allow_unadjusted = true
  const rate = (key: 'dividendRate' | 'cashYearly', label: string, most: number) => {
    const problem = form[key].trim() ? checkNumber(form[key], { label, min: 0, max: most, unit: '%' }) : t('请填写{label}', { label })
    if (problem) errors[key] = problem
    return problem ? 0 : percentToFraction(form[key])
  }
  if (form.dividendTax === 'none') body.dividend_tax = 'none'
  else if (form.dividendTax === 'rate') body.dividend_tax = rate('dividendRate', t('股息税率'), 50)
  if (form.reinvest) body.reinvest_dividends = true
  if (form.rights === 'skip') body.rights = 'skip'
  if (form.cashRate === 'market') body.cash_rate = 'market'
  else if (form.cashRate === 'rate') body.cash_rate = rate('cashYearly', t('现金年利率'), 20)
  return Object.keys(errors).length ? { ok: false, errors } : { ok: true, body }
}

// -------------------------------------------------------------------------------------------------
// Words of the bar

/** "近3年", or the days of a custom period. */
export function periodText(form: Pick<Form3, 'period' | 'start' | 'end'>): string {
  if (form.period !== 'custom') return PERIODS3.find(({ value }) => value === form.period)!.label
  if (!form.start) return t('自定义')
  return form.end ? t('{start} 至 {end}', { start: form.start, end: form.end }) : t('{start} 起', { start: form.start })
}

/**
 * "¥500,000" as typed, or "自动 ¥100,000": while nobody typed one, the service takes the usual capital, or as much as a stock with an
 * expensive lot needs, and `settings` say which. Before it has said, the word alone.
 */
export function capitalText(form: Pick<Form3, 'capital'>, currency: string, settings: Setting[] = []): string {
  const amount = amountText(form, currency, settings)
  return form.capital.trim() || usualText(settings, 'capital') === null ? amount : t('自动 {amount}', { amount })
}

/** The same for a phone, where there is no room to say that nobody typed it. */
export function amountText(form: Pick<Form3, 'capital'>, currency: string, settings: Setting[] = []): string {
  const amount = form.capital.trim() || usualText(settings, 'capital')
  return amount === null ? tc('capital', '自动') : fmtMoney(amount, currency, { digits: 0, exact: true })
}

/** The settings of the dialog that were changed, in words, for the bar ("设定 · 2") and its title. */
export function changedSettings3(form: Form3): string[] {
  const out: string[] = []
  const said = (text: string, label: string, unit = '') => { if (text.trim()) out.push(`${label} ${text.trim()}${unit}`) }
  said(form.commissionBuy, t('买入佣金'), '%')
  said(form.commissionSell, t('卖出佣金'), '%')
  said(form.minCommission, t('每笔最低佣金'))
  if (form.costModel !== EMPTY_FORM3.costModel) out.push(`${t('买卖的代价')} ${COST_WORDS[form.costModel]}`)
  else if (form.costTimes !== '1') out.push(`${t('买卖的代价')} ${timesWord(form.costTimes)}`)
  if (form.costModel === 'fixed') said(form.slippage, t('滑点'), '%')
  said(form.lotSize, t('每手股数'))
  if (form.dividendTax === 'none') out.push(t('不算股息税'))
  if (form.dividendTax === 'rate') said(form.dividendRate, t('股息税率'), '%')
  if (form.reinvest) out.push(t('分红再买入'))
  if (form.rights === 'skip') out.push(t('不参加配股'))
  if (form.cashRate === 'market') out.push(t('现金按市场利率计息'))
  if (form.cashRate === 'rate') said(form.cashYearly, t('现金年利率'), '%')
  if (form.adjust) out.push(PRICE_WORDS[form.adjust])
  said(form.warmup, t('提前读的天数'))
  if (form.benchmark === 'none') out.push(t('不对比指数'))
  if (form.benchmark === 'custom') said(form.benchmarkCode, t('对比指数'))
  return out
}

export const PRICE_WORDS: Record<PriceMode, string> = { real: t('真实价格'), qfq: t('前复权'), hfq: t('后复权'), none: t('不复权') }

// -------------------------------------------------------------------------------------------------
// From a link, from a run, and against a run

export interface Prefill3 {
  form: Form3
  /** Lines under the bar: where the link came from. */
  notes: string[]
  /** What was converted, by parameter. */
  conversions: Record<string, string>
  /** The link names a method that is missing or broken: said, and 运行 waits for a choice. */
  blocked: string | null
}

/** The form a link asks for (`parseLink`), on top of `base`. The method it names is taken, or none. */
export function prefill3(link: EntryLink, library: LibraryItem[], base: Form3 = EMPTY_FORM3): Prefill3 {
  const form: Form3 = { ...base, params: {} }
  if (link.ticker) Object.assign(form, { ticker: link.ticker, name: link.ticker === base.ticker ? base.name : null })
  const named = link.strategy ?? link.preset
  const item = named ? library.find(({ id }) => id === named) ?? null : methodOf(library, base.method)
  let blocked: string | null = null
  if (named) form.method = item ? methodRef(item) : null
  if (named && !item) blocked = t('链接里的方法 {name} 现在没有了，请另选一个。', { name: named })
  else if (item?.problem) blocked = t('链接里的方法“{name}”现在不能运行：{problem}', { name: item.name, problem: item.problem.message })
  const params = item?.params ?? []
  for (const param of params) {
    const given = link.params[param.key]
    if (given !== undefined) form.params[param.key] = given
    else if (param.type === 'date' && link.entry) form.params[param.key] = link.entry
  }
  const conversions = planPercents(link, params.map(({ key }) => key), form.params)
  if (link.start) Object.assign(form, { period: 'custom', start: link.start, end: link.end ?? '' })
  else if (link.period) form.period = link.period
  if (link.warmup) form.warmup = link.warmup
  if (link.capital) form.capital = link.capital
  Object.assign(form, { ...costsFrom({ cost_model: link.slippage ? 'fixed' : link.costModel ?? undefined }), slippage: link.slippage ?? '', ...(link.costTimes && { costTimes: link.costTimes }) })
  return { form, notes: linkSource(link), conversions, blocked }
}

const finite = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value)

/** The costs of a record, a request or a link. One that names no model is from before there was a choice, or from a script: the fixed rate. */
const costsFrom = ({ cost_model: model, cost_times: times }: Pick<RunBody3, 'cost_model' | 'cost_times'>): Pick<Form3, 'costModel' | 'costTimes'> =>
  ({ costModel: model && model in COST_WORDS ? model : 'fixed', costTimes: finite(times) ? String(times) : '1' })

/**
 * The form a finished run was made with: what was left to the service then (`settings[].default`) is left to it again, so running it
 * once more asks for the same. A run without a specification (a very old record) gives only its stock. A text
 * that was never saved is its method by the id own3.ts gives it, never another one.
 */
export function formFromRun(result: Pick<RunResult3, 'facts' | 'manifest' | 'settings' | 'price_mode' | 'file_id' | 'source' | 'source_sha256' | 'run_id'>): Form3 {
  const spec = result.manifest?.spec
  const base: Form3 = { ...EMPTY_FORM3, ticker: result.facts.ticker, name: result.facts.name ?? null, ...costsFrom(spec ?? {}) }
  if (!spec) return base
  const read = formFromSpec(spec)
  const draft = draftId(result)
  const form: Form3 = {
    ...base, ...read, ticker: read.ticker || base.ticker, adjust: result.price_mode, method: draft ? { kind: 'strategy', id: draft } : read.method ?? null,
    reinvest: spec.reinvest_dividends === true, rights: spec.rights === 'skip' ? 'skip' : 'subscribe',
  }
  if (spec.dividend_tax === 'none') form.dividendTax = 'none'
  else if (finite(spec.dividend_tax)) Object.assign(form, { dividendTax: 'rate', dividendRate: fractionToPercentText(spec.dividend_tax) })
  if (spec.cash_rate === 'market') form.cashRate = 'market'
  else if (finite(spec.cash_rate) && spec.cash_rate !== 0) Object.assign(form, { cashRate: 'rate', cashYearly: fractionToPercentText(spec.cash_rate) })
  const left = new Set(result.settings.filter((setting) => setting.default).map(({ key }) => key))
  for (const [key, field] of LEFT) if (left.has(key)) Object.assign(form, { [field]: EMPTY_FORM3[field] })
  if (form.costModel !== 'fixed') form.slippage = ''
  for (const { key, group } of result.settings) if (group === 'strategy' && left.has(key)) delete form.params[key]
  return form
}

/**
 * The form a request came from (`RunSnapshot3.request`), the other way round than `buildBody3`: a run that failed fills the bar as a
 * finished one does, so that what it is offered (改成 ¥500,000，并运行) runs the stock the message is about. A text that was never saved
 * is its own method (own3.ts), also when it was begun from a stored strategy: the stored one is another text.
 */
export function formFromRequest(body: RunBody3, runId = ''): Form3 {
  const id = body.preset ?? body.strategy ?? textOfRequest(body, runId)?.id
  const percent = (value: number | undefined) => fractionToPercentText(value)
  const plain = (value: number | undefined) => (finite(value) ? String(value) : '')
  const { benchmark = 'auto', dividend_tax: tax, cash_rate: cash } = body
  return {
    ...EMPTY_FORM3, ticker: body.ticker, method: id ? { kind: body.preset ? 'preset' : 'strategy', id } : null,
    params: Object.fromEntries(Object.entries(body.params ?? {}).map(([key, value]) => [key, String(value)])),
    period: body.period ?? EMPTY_FORM3.period, start: body.start_date ?? '', end: body.end_date ?? '', capital: plain(body.capital),
    commissionBuy: percent(body.commission_buy), commissionSell: percent(body.commission_sell), minCommission: plain(body.min_commission), slippage: percent(body.slippage_pct),
    lotSize: plain(body.lot_size), warmup: plain(body.warmup), adjust: body.adjust ?? '', reinvest: body.reinvest_dividends === true, rights: body.rights ?? 'subscribe', ...costsFrom(body),
    ...(tax === 'none' ? { dividendTax: 'none' } : finite(tax) ? { dividendTax: 'rate', dividendRate: percent(tax) } : {}),
    ...(cash === 'market' ? { cashRate: 'market' } : finite(cash) && cash ? { cashRate: 'rate', cashYearly: percent(cash) } : {}),
    ...(benchmark === 'auto' || benchmark === 'none' ? { benchmark } : { benchmark: 'custom', benchmarkCode: benchmark }),
  }
}

/**
 * The form with what a note offers (`fix.set`: { capital: 500000 }), or null when it asks for something the form does not have: then
 * the note is shown without its button.
 */
export function withFix(form: Form3, set: Partial<RunBody3>): Form3 | null {
  const next: Form3 = { ...form, params: { ...form.params } }
  for (const [key, value] of Object.entries(set)) {
    if (key === 'params' && value && typeof value === 'object') {
      for (const [name, chosen] of Object.entries(value)) next.params[name] = String(chosen)
    } else if (key === 'slippage_pct' && finite(value)) Object.assign(next, { costModel: 'fixed', slippage: fractionToPercentText(value) })
    else if (key === 'cost_model' && typeof value === 'string' && value in COST_WORDS) next.costModel = value as CostModel
    else if (key === 'cost_times' && finite(value)) next.costTimes = String(value)
    else if ((key === 'capital' || key === 'lot_size' || key === 'warmup') && finite(value)) next[key === 'lot_size' ? 'lotSize' : key] = String(value)
    else if (key === 'adjust' && typeof value === 'string' && value in PRICE_WORDS) next.adjust = value as PriceMode
    else if (key === 'period' && PERIODS3.some((item) => item.value === value)) next.period = value as Period3
    else if (key === 'start_date' && typeof value === 'string') Object.assign(next, { period: 'custom', start: value })
    else if (key === 'end_date' && typeof value === 'string') Object.assign(next, { period: 'custom', end: value })
    else return null
  }
  return next
}

/** Settings of a run and the field of the form each one fills. */
const LEFT: [string, keyof Form3][] = [
  ['capital', 'capital'], ['commission_buy', 'commissionBuy'], ['commission_sell', 'commissionSell'], ['min_commission', 'minCommission'],
  ['slippage_pct', 'slippage'], ['lot_size', 'lotSize'], ['warmup', 'warmup'], ['adjust', 'adjust'], ['benchmark', 'benchmark'],
]

const PERCENTS = new Set(['commission_buy', 'commission_sell', 'slippage_pct'])

/** What the service takes where a field of 设定 is empty, as the field itself would show it; null when it has not said. */
export function usualText(settings: Setting[], key: string): string | null {
  const setting = settings.find((item) => item.key === key)
  if (!setting?.default) return null
  if (typeof setting.value !== 'number') return setting.text
  return PERCENTS.has(key) ? fractionToPercentText(setting.value) : String(setting.value)
}

/** The chips of the bar, by name: `param:<key>` for a parameter. */
export type ChipKey = 'ticker' | 'method' | 'period' | 'capital' | 'settings' | `param:${string}`

/** A code as the backtest knows it: the ledger says on which US exchange a stock is listed (NASDAQ:AAPL), the backtest only US:AAPL. */
export const oneName = (ticker: string): string => ticker.trim().toUpperCase().replace(/^(NASDAQ|NYSE|AMEX):/, 'US:')
/** Whether two codes mean the same stock. */
export const sameStock = (one: string, other: string): boolean => oneName(one) === oneName(other)
/** A code without its exchange, as people and links write it (600036, 700), beside the full one of the run made from it (SHA:600036, HKG:00700). */
export const shortFor = (typed: string, full: string): boolean => {
  const code = typed.trim().toUpperCase()
  return code !== '' && !code.includes(':') && code.replace(/^0+/, '') === (full.split(':')[1] ?? '').toUpperCase().replace(/^0+/, '')
}

/** The changes that put another stock into the form. An amount that was typed for a stock of another currency is not taken along. */
export const withStock = (form: Pick<Form3, 'ticker' | 'capital'>, ticker: string, name: string | null): Partial<Form3> =>
  ({ ticker, name, ...(form.capital && form.ticker && currencyFor(form.ticker) !== currencyFor(ticker) && { capital: '' }) })

/** The currency a stock is traded in as far as its code says, also a short one (700, AAPL): for amounts shown before the service has answered. */
export function currencyFor(ticker: string): string {
  const code = oneName(ticker)
  if (/^US:|^[A-Z][A-Z.-]*$/.test(code)) return 'USD'
  return /^\d{1,5}$|\.HK$/.test(code) ? 'HKD' : currencyOf(code)
}

/** The form with a value left empty that was typed and is what the run took by itself (¥100,000 is the usual capital): the same run. */
function plainAs(form: Form3, shown: Form3, settings: Setting[]): Form3 {
  const same = LEFT.filter(([key, field]) => !shown[field] && form[field] && String(form[field]).trim() === usualText(settings, key))
  return same.length ? { ...form, ...Object.fromEntries(same.map(([, field]) => [field, EMPTY_FORM3[field]])) } : form
}

/** The chips whose value is another than in `shown`, the form of the result on screen; `settings`: that run's own. */
export function changedChips(given: Form3, shown: Form3, library: LibraryItem[], settings: Setting[] = []): Set<ChipKey> {
  const form = plainAs(given, shown, settings)
  const out = new Set<ChipKey>()
  if (!sameStock(form.ticker, shown.ticker) && !shortFor(form.ticker, shown.ticker)) out.add('ticker')
  if (form.method?.id !== shown.method?.id) out.add('method')
  else {
    for (const param of methodOf(library, form.method)?.params ?? []) {
      if (paramText(param, form.params) !== paramText(param, shown.params)) out.add(`param:${param.key}`)
    }
  }
  if (periodText(form) !== periodText(shown)) out.add('period')
  if (form.capital.trim() !== shown.capital.trim()) out.add('capital')
  if (changedSettings3(form).join('|') !== changedSettings3(shown).join('|')) out.add('settings')
  return out
}
