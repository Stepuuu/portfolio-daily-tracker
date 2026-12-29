// The form of 几只股票: what the page holds while somebody chooses, and the body of POST /portfolios/runs made of it. Percentages are typed in
// percent units and sent as fractions; a field that is left empty keeps the usual value, which stands in it in grey. The person's shares are never in
// here: the page 现在该拿什么 sends them by itself. Pure TypeScript (no `@/` imports, no JSX) so node tests can load it.
import { t, tc } from '../../../lib/i18n.ts'
import { ROTATE, readParams } from './custom.ts'
import type { CostModel } from '../contract.ts'
import { currencyFor, sameStock, shortFor, type FieldErrors3, type Period3 } from '../form3.ts'
import { checkNumber, customPeriod, fractionToPercentText, percentToFraction } from '../model.ts'
import type { MarketCosts, Place, PortfolioBody, PortfolioCosts, PortfolioMethod, PortfolioSchedule } from './contract.ts'

export const LEAST = 2
export const MOST = 50
/** How many the list is filled with by itself. */
export const FIRST = 10

/** 各买一样多 and 固定比例 are one method of the service, but two questions for a person. */
export type Way = 'equal' | 'weights' | 'top' | 'above' | 'score' | 'code'
export type Every = PortfolioSchedule['every']

/** What the costs of one market can be set to; every field as typed. */
export interface MarketForm { buy: string; sell: string; least: string; tax: '' | 'none' | 'rate'; taxRate: string }

export interface PortfolioForm {
  tickers: string[]
  /** What the stocks are called, as far as it is known. */
  names: Record<string, string>
  way: Way
  /** Percent, by stock: "40". Only for 固定比例. */
  weights: Record<string, string>
  count: string; lookback: string; skipFalling: boolean; days: string
  trend: string; momentum: string; volatility: string; drawdown: string; cap: string; exposure: string
  codeName: string; source: string; params: string; warmup: string
  /** '': the usual one of the method. */
  every: '' | Every
  /** Percentage points. */
  band: string
  period: Period3; start: string; end: string
  capital: string
  costModel: CostModel
  markets: Partial<Record<Place, MarketForm>>
  exchange: string
  leaveSmall: string
  benchmark: 'auto' | 'none' | 'custom'; benchmarkCode: string
}

export const EMPTY_MARKET: MarketForm = { buy: '', sell: '', least: '', tax: '', taxRate: '' }
export const EMPTY_PORTFOLIO: PortfolioForm = {
  tickers: [], names: {}, way: 'equal', weights: {}, count: '', lookback: '', skipFalling: true, days: '', every: '', band: '', period: '5y', start: '', end: '', capital: '',
  trend: '', momentum: '', volatility: '', drawdown: '', cap: '', exposure: '',
  codeName: '', source: ROTATE, params: '', warmup: '',
  costModel: 'size', markets: {}, exchange: '', leaveSmall: '', benchmark: 'auto', benchmarkCode: '',
}

/** What an empty field means, as it is typed. */
export const USUAL = { trend: '120', momentum: '1', volatility: '0.5', drawdown: '0.25', cap: '40', exposure: '100', warmup: '120', count: '3', lookback: '60', days: '200', band: '5', exchange: '0.2', leaveSmall: '10' }

export const WAYS: { value: Way; label: string; says: string }[] = [
  { value: 'equal', label: t('各买一样多'), says: t('每只分到同样多的钱。') },
  { value: 'weights', label: tc('way', '固定比例'), says: t('每只占多少由你定，没分完的留作现金。') },
  { value: 'top', label: t('涨得最多的几只'), says: t('只拿最近涨得最多的几只，每只一样多。') },
  { value: 'above', label: t('各自在均线上才拿'), says: t('哪只站在自己的均线上就拿哪只，跌到下面就换成现金。') },
  { value: 'score', label: t('自定义多因子'), says: t('综合涨幅、波动和回撤排名，限制每只股票的仓位。') },
  { value: 'code', label: t('Python 组合策略'), says: t('编写权重函数，决定每次调仓的目标比例。') },
]

// -------------------------------------------------------------------------------------------------
// The list

const PLACES: Record<string, Place> = { CNY: 'CN', HKD: 'HK', USD: 'US' }
/** The markets of the list, in the order of the settings. */
export function placesOf(tickers: string[]): Place[] {
  const found = new Set(tickers.map((ticker) => PLACES[currencyFor(ticker)] ?? 'CN'))
  return (['CN', 'HK', 'US'] as const).filter((place) => found.has(place))
}
export const isMixed = (tickers: string[]): boolean => placesOf(tickers).length > 1
/** The currency of the account: that of the stocks when they share one, else yuan. */
export const homeOf = (tickers: string[]): string => (tickers.length && !isMixed(tickers) ? currencyFor(tickers[0]) : 'CNY')

export interface Picked { ticker: string; name?: string | null }

/** The list with more stocks at its end; one that is there already, or for which there is no room, is left out. */
export function withStocks(form: PortfolioForm, more: Picked[]): PortfolioForm {
  const tickers = [...form.tickers]
  const names = { ...form.names }
  for (const { ticker, name } of more) {
    if (tickers.length < MOST && !tickers.some((item) => sameStock(item, ticker))) tickers.push(ticker)
    const key = tickers.find((item) => sameStock(item, ticker))
    if (name && key) names[key] = name
  }
  return settled(form, { ...form, tickers, names })
}

/** `gone`: whole tickers, as a run has them, or as they stand in the form (600519). */
export function without(form: PortfolioForm, gone: string[]): PortfolioForm {
  const stays = (ticker: string) => !gone.some((item) => sameStock(item, ticker) || shortFor(ticker, item))
  const kept = <T>(by: Record<string, T>) => Object.fromEntries(Object.entries(by).filter(([ticker]) => stays(ticker)))
  return settled(form, { ...form, tickers: form.tickers.filter(stays), names: kept(form.names), weights: kept(form.weights) })
}

/** An amount typed in one currency is not taken along into another. */
const settled = (form: PortfolioForm, next: PortfolioForm): PortfolioForm =>
  (next.capital && form.tickers.length && next.tickers.length && homeOf(form.tickers) !== homeOf(next.tickers) ? { ...next, capital: '' } : next)

/** Shares of 100 in whole numbers that keep to `values` as closely as whole numbers can: the largest remainders get what rounding down leaves over. */
export function wholeParts(values: number[]): number[] {
  const all = values.reduce((sum, value) => sum + value, 0)
  if (!(all > 0)) return values.map(() => 0)
  const exact = values.map((value) => (value / all) * 100)
  const parts = exact.map(Math.floor)
  const left = 100 - parts.reduce((sum, value) => sum + value, 0)
  const order = exact.map((value, at) => ({ at, rest: value - parts[at] })).sort((a, b) => b.rest - a.rest || a.at - b.at)
  for (const { at } of order.slice(0, left)) parts[at] += 1
  return parts
}

/** Another list in the place of the one there is: the holdings, or the watchlist. With 固定比例 it comes with its shares (`firstWeights`). */
export function onlyStocks(form: PortfolioForm, picked: Picked[], values: Map<string, number>): PortfolioForm {
  const next = withStocks({ ...form, tickers: [], weights: {} }, picked)
  return settled(form, { ...next, weights: form.way === 'weights' ? firstWeights(next.tickers, values) : {} })
}

/** 固定比例 to begin with: today's parts when the person holds every stock of the list (`values`: what they are worth, in one currency), else equal ones. */
export function firstWeights(tickers: string[], values: Map<string, number>): Record<string, string> {
  const worth = tickers.map((ticker) => [...values].find(([item]) => sameStock(item, ticker))?.[1] ?? 0)
  const parts = wholeParts(worth.every((value) => value > 0) ? worth : tickers.map(() => 1))
  return Object.fromEntries(tickers.map((ticker, at) => [ticker, String(parts[at])]))
}

// -------------------------------------------------------------------------------------------------
// When it decides

export const usualEvery = (way: Way): Every => (way === 'weights' ? 'day' : 'month')
/** Looking every evening whether a stock is off its share needs shares that stay the same. */
export const everyOf = ({ way }: Pick<PortfolioForm, 'way'>): Every[] => (way !== 'top' && way !== 'above' ? ['week', 'month', 'quarter', 'day', 'once'] : ['week', 'month', 'quarter'])
export const chosenEvery = (form: Pick<PortfolioForm, 'way' | 'every'>): Every => (form.every && everyOf(form).includes(form.every) ? form.every : usualEvery(form.way))
export const usesBand = (form: Pick<PortfolioForm, 'way' | 'every'>) =>
  chosenEvery(form) === 'day' && (form.way === 'equal' || form.way === 'weights')
export const EVERY_WORDS: Record<Every, string> = {
  week: t('每周末'), month: t('每月末'), quarter: t('每季度末'), day: t('偏离了才调'), once: t('只在开始时买一次'),
}

const plain = (text: string, usual: string) => text.trim() || usual
/** 拿几只: three, or fewer than there are when the list is short. */
export const usualCount = (tickers: string[]): string => String(Math.max(1, Math.min(3, tickers.length - 1)))

// -------------------------------------------------------------------------------------------------
// The request

export type PortfolioField = 'trend' | 'momentum' | 'volatility' | 'drawdown' | 'cap' | 'exposure' | 'source' | 'codeName' | 'params' | 'warmup' | 'stocks' | 'weights' | 'count' | 'lookback' | 'days' | 'band' | 'start' | 'end' | 'capital' | 'exchange' | 'leaveSmall' | 'benchmark' | `${Place}.${keyof MarketForm}`
export type PortfolioErrors = Partial<Record<PortfolioField, string>>
export type Built = { ok: true; body: PortfolioBody } | { ok: false; errors: PortfolioErrors }

/** All typed shares together, in percent; what is no number counts as nothing. */
export const sumOf = (form: Pick<PortfolioForm, 'tickers' | 'weights'>): number =>
  Math.round(form.tickers.reduce((sum, ticker) => sum + (parseFloat(form.weights[ticker]) || 0), 0) * 100) / 100 // exact-ok: typed percentages with two places

const number = (text: string) => Number(text.trim()) // exact-ok: typed input to the request's number

/** The body of POST /runs, or what is wrong, field by field. What nobody chose is left out, but for the cost model and the evenings, which are always said. */
export function buildPortfolio(form: PortfolioForm): Built {
  const errors: PortfolioErrors = {}
  const { tickers, way } = form
  if (!tickers.length) errors.stocks = t('先选股票，至少两只。')
  else if (tickers.length < LEAST) errors.stocks = t('只有一只股票，请用“一只股票”。')
  else if (tickers.length > MOST) errors.stocks = t('最多 {most} 只，现在有 {count} 只。', { most: MOST, count: tickers.length })
  const read = (key: PortfolioField, text: string, bounds: Parameters<typeof checkNumber>[1]): number => {
    const problem = checkNumber(text.trim(), bounds)
    if (problem) errors[key] = problem
    return problem ? 0 : number(text)
  }
  const percent = (key: PortfolioField, text: string, label: string, max: number): number => {
    read(key, text, { label, min: 0, max, unit: '%' })
    return errors[key] ? 0 : percentToFraction(text.trim())
  }

  let method: PortfolioMethod = { kind: 'fixed' }
  if (way === 'top' || way === 'score') {
    const count = read('count', plain(form.count, usualCount(tickers)), { label: t('拿几只'), min: 1, max: MOST, integer: true })
    if (!errors.count && tickers.length >= LEAST && count > tickers.length) errors.count = t('名单里只有 {count} 只', { count: tickers.length })
    const lookback = read('lookback', plain(form.lookback, USUAL.lookback), { label: t('天数'), min: 2, max: 750, integer: true })
    if (way === 'top') method = { kind: 'top', count, lookback, skip_falling: form.skipFalling }
    else {
      const trend = read('trend', plain(form.trend, USUAL.trend), { label: t('均线天数'), min: 0, max: 750, integer: true })
      if (trend === 1) errors.trend = t('均线至少 2 天，填 0 关闭过滤。')
      const coefficient = (key: 'momentum' | 'volatility' | 'drawdown', label: string) => read(key, plain(form[key], USUAL[key]), { label, min: 0, max: 100 })
      const momentum = coefficient('momentum', t('涨幅系数'))
      const volatility = coefficient('volatility', t('波动系数'))
      const drawdown = coefficient('drawdown', t('回撤系数'))
      if (!momentum && !volatility && !drawdown && !errors.momentum) errors.momentum = t('至少要有一个系数大于 0。')
      const fraction = (key: 'cap' | 'exposure', label: string) => {
        const input = plain(form[key], USUAL[key])
        read(key, input, { label, min: 0, minExclusive: true, max: 100, unit: '%' })
        return errors[key] ? 0 : percentToFraction(input)
      }
      method = { kind: 'score', count, lookback, trend, momentum, volatility, drawdown, skip_falling: form.skipFalling,
        cap: fraction('cap', t('单只上限')), exposure: fraction('exposure', t('总仓位上限')) }
    }
  }
  if (way === 'code') {
    const name = form.codeName.trim()
    if (!form.source.trim() || form.source.length > 50000) errors.source = t('请写入策略代码，最多 50,000 个字符。')
    if (name.length > 80) errors.codeName = t('名称最多 80 个字符。')
    const { params, problem } = readParams(form.params)
    if (problem) errors.params = problem
    const lookback = read('warmup', plain(form.warmup, USUAL.warmup), { label: t('预热天数'), min: 2, max: 750, integer: true })
    method = { kind: 'code', source: form.source, params, lookback, ...(name && { name }) }
  }
  if (way === 'above') method = { kind: 'above', days: read('days', plain(form.days, USUAL.days), { label: t('均线天数'), min: 2, max: 750, integer: true }) }

  let stocks: PortfolioBody['stocks'] = tickers.map((ticker) => ({ ticker, weight: null }))
  if (way === 'weights') {
    const open = tickers.filter((ticker) => !(form.weights[ticker] ?? '').trim())
    const wrong = tickers.map((ticker) => ((form.weights[ticker] ?? '').trim() ? checkNumber(form.weights[ticker].trim(), { label: t('比例'), min: 0, max: 100, unit: '%' }) : null)).find(Boolean)
    const sum = sumOf(form)
    if (open.length) errors.weights = t('还有 {count} 只没有填占多少。', { count: open.length })
    else if (wrong) errors.weights = wrong
    else if (sum > 100) errors.weights = t('加起来是 {sum}%，不能超过 100%。', { sum })
    else if (tickers.length && sum <= 0) errors.weights = t('比例都是 0，什么也不会买。')
    stocks = tickers.map((ticker) => ({ ticker, weight: errors.weights ? null : percentToFraction(form.weights[ticker].trim()) }))
  }

  const every = chosenEvery(form)
  const schedule: PortfolioSchedule = { every }
  if (usesBand(form)) {
    schedule.band = percent('band', plain(form.band, USUAL.band), t('偏离范围'), 50)
    if (!errors.band && !schedule.band) errors.band = t('每天都调仓只会多付费用。请选每周、每月，或者设一个偏离范围。')
  }

  const body: PortfolioBody = { stocks, method, schedule }
  if (form.period === 'custom') {
    const own: FieldErrors3 = {}
    Object.assign(body, { period: 'custom' }, customPeriod(form, own))
    if (own.start) errors.start = own.start
    if (own.end) errors.end = own.end
  } else body.period = form.period
  if (form.capital.trim()) body.capital = read('capital', form.capital, { label: t('本金'), min: 0, minExclusive: true, max: 1e12 })
  if (form.leaveSmall.trim() && !usesBand(form)) body.leave_small = percent('leaveSmall', form.leaveSmall, t('小变动不动'), 50)
  if (form.benchmark === 'none') body.benchmark = 'none'
  if (form.benchmark === 'custom') {
    const code = form.benchmarkCode.trim().toUpperCase()
    if (code) body.benchmark = code
    else errors.benchmark = t('请填写指数代码，例如 IDX:000905')
  }

  const costs: PortfolioCosts = { cost_model: form.costModel }
  if (isMixed(tickers) && form.exchange.trim()) costs.exchange_cost = percent('exchange', form.exchange, t('换汇'), 5)
  for (const place of placesOf(tickers)) {
    const typed = form.markets[place]
    if (!typed) continue
    const own: MarketCosts = {}
    if (typed.buy.trim()) own.commission_buy = percent(`${place}.buy`, typed.buy, t('买入佣金'), 1)
    if (typed.sell.trim()) own.commission_sell = percent(`${place}.sell`, typed.sell, t('卖出佣金'), 1)
    if (typed.least.trim()) own.min_commission = read(`${place}.least`, typed.least, { label: t('每笔最低佣金'), min: 0, max: 1000 })
    if (typed.tax === 'none') own.dividend_tax = 'none'
    if (typed.tax === 'rate') own.dividend_tax = percent(`${place}.taxRate`, typed.taxRate, t('股息税率'), 50)
    if (Object.keys(own).length) costs.by_market = { ...costs.by_market, [place]: own }
  }
  body.costs = costs
  return Object.keys(errors).length ? { ok: false, errors } : { ok: true, body }
}

const finite = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value)
const text = (value: number | null | undefined) => (finite(value) ? String(value) : '')

/** The form a request came from, the other way round: a result, a failed run or a remedy fills the page with what it was asked with. */
export function formOf(body: PortfolioBody, names: Record<string, string> = {}): PortfolioForm {
  const { stocks, method, schedule, costs = {}, benchmark = 'auto' } = body
  const tickers = stocks.map(({ ticker }) => ticker)
  const typed = stocks.some(({ weight }) => finite(weight))
  const way: Way = method.kind === 'fixed' ? (typed ? 'weights' : 'equal') : method.kind
  const usual = (value: string, plainValue: string) => (value === plainValue ? '' : value)
  const markets = Object.fromEntries(Object.entries(costs.by_market ?? {}).flatMap(([place, own]) => {
    const { commission_buy: buy, commission_sell: sell, min_commission: least, dividend_tax: tax } = own
    // Nothing withheld is the usual thing abroad; at home it would be a choice.
    const plainTax = tax == null || tax === 'rule' || (tax === 0 && place !== 'CN')
    const form: MarketForm = {
      buy: fractionToPercentText(buy), sell: fractionToPercentText(sell), least: text(least),
      ...(plainTax ? { tax: '', taxRate: '' } : tax === 'none' || tax === 0 ? { tax: 'none', taxRate: '' } : { tax: 'rate', taxRate: fractionToPercentText(tax as number) }),
    }
    return Object.values(form).some(Boolean) ? [[place, form]] : []
  }))
  return {
    ...EMPTY_PORTFOLIO, tickers, names: Object.fromEntries(tickers.flatMap((ticker) => (names[ticker] ? [[ticker, names[ticker]]] : []))), way,
    weights: typed ? Object.fromEntries(stocks.map(({ ticker, weight }) => [ticker, fractionToPercentText(weight)])) : {},
    ...((method.kind === 'top' || method.kind === 'score') && { count: usual(String(method.count), usualCount(tickers)), lookback: usual(String(method.lookback), USUAL.lookback), skipFalling: method.skip_falling }),
    ...(method.kind === 'score' && {
      trend: text(method.trend), momentum: text(method.momentum), volatility: text(method.volatility), drawdown: text(method.drawdown),
      cap: fractionToPercentText(method.cap), exposure: fractionToPercentText(method.exposure),
    }),
    ...(method.kind === 'code' && {
      source: method.source, codeName: method.name ?? '', warmup: text(method.lookback),
      params: Object.entries(method.params ?? {}).map(([key, value]) => `${key}=${value}`).join(', '),
    }),
    ...(method.kind === 'above' && { days: usual(String(method.days), USUAL.days) }),
    every: schedule && schedule.every !== usualEvery(way) ? schedule.every : '',
    band: schedule?.band ? usual(fractionToPercentText(schedule.band), USUAL.band) : '',
    period: body.period ?? EMPTY_PORTFOLIO.period, start: body.start_date ?? '', end: body.end_date ?? '', capital: text(body.capital),
    costModel: costs.cost_model ?? 'fixed', markets, exchange: usual(fractionToPercentText(costs.exchange_cost), USUAL.exchange),
    leaveSmall: usual(fractionToPercentText(body.leave_small), USUAL.leaveSmall),
    ...(benchmark === 'auto' || benchmark === 'none' ? { benchmark } : { benchmark: 'custom' as const, benchmarkCode: benchmark }),
  }
}

/** The body with what a remedy offers in it, and the body without some of its stocks (null: fewer than two would be left). */
export const bodyWith = (body: PortfolioBody, set: Partial<PortfolioBody>): PortfolioBody => ({ ...body, ...set })
export function bodyWithout(body: PortfolioBody, gone: string[]): PortfolioBody | null {
  const stocks = body.stocks.filter(({ ticker }) => !gone.some((item) => sameStock(item, ticker)))
  if (stocks.length < LEAST) return null
  const method = (body.method.kind === 'top' || body.method.kind === 'score') && body.method.count > stocks.length ? { ...body.method, count: stocks.length } : body.method
  return { ...body, stocks, method }
}

/** Under 更多设置: what was changed there, in words. */
export function changedMore(form: PortfolioForm): string[] {
  const out: string[] = []
  if (form.costModel !== 'size') out.push(t('买卖的代价：{model}', { model: COST_WORDS[form.costModel] }))
  if (placesOf(form.tickers).some((place) => Object.values(form.markets[place] ?? {}).some(Boolean))) out.push(t('佣金和股息税'))
  if (isMixed(form.tickers) && form.exchange.trim()) out.push(t('换汇 {rate}%', { rate: form.exchange.trim() }))
  if (form.leaveSmall.trim() && !usesBand(form)) out.push(t('相差不到 {rate}% 就不动', { rate: form.leaveSmall.trim() }))
  if (form.benchmark === 'none') out.push(t('不对比指数'))
  if (form.benchmark === 'custom') out.push(`${t('对比指数')} ${form.benchmarkCode.trim()}`)
  return out
}
export const COST_WORDS: Record<CostModel, string> = { size: t('按单子大小估（往高里估的）'), fixed: tc('cost_model', '固定比例'), none: t('不计') }

// -------------------------------------------------------------------------------------------------
// Kept in this browser, so that the next visit begins where the last one ended

const STORAGE_KEY = 'pdt.backtest.portfolio'
interface Store { getItem(key: string): string | null; setItem(key: string, value: string): void }
const browserStore = (): Store | null => { try { return globalThis.localStorage ?? null } catch { return null } }

export function keptPortfolio(store: Store | null = browserStore()): PortfolioForm {
  try {
    const kept = JSON.parse(store?.getItem(STORAGE_KEY) ?? 'null') as Partial<PortfolioForm> | null
    if (!kept || typeof kept !== 'object' || !Array.isArray(kept.tickers)) return EMPTY_PORTFOLIO
    // A value of another kind than the form's own is what an older version kept.
    const sound = Object.entries(EMPTY_PORTFOLIO).filter(([key, usual]) => typeof kept[key as keyof PortfolioForm] === typeof usual && kept[key as keyof PortfolioForm] !== null)
    return { ...EMPTY_PORTFOLIO, ...Object.fromEntries(sound.map(([key]) => [key, kept[key as keyof PortfolioForm]])) }
  } catch {
    return EMPTY_PORTFOLIO
  }
}

export function keepPortfolio(form: PortfolioForm, store: Store | null = browserStore()): void {
  try {
    store?.setItem(STORAGE_KEY, JSON.stringify(form))
  } catch {
    // Full or blocked storage only loses the convenience.
  }
}
