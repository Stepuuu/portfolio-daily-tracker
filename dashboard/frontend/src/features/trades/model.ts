// 交易复盘 in words and rows: the address of the overview, the sentence above the figures, the parts that add up, and
// the lines and rows of one stock. The amounts are the API's decimal strings; the few differences made here are exact
// (ledger/decimal.ts). Nothing here judges a trade: a positive effect means it has helped so far. Pure TypeScript.
import { fmtAmount, fmtClose, fmtCost, fmtLong, fmtPrice, fmtQty, longLine, priceDigits, type NumericInput, type Shown } from '../../lib/format.ts'
import { stockName } from '../../lib/instrument.ts'
import { decCmp, decSign, decSub, decSum } from '../ledger/decimal.ts'
import { detailsOf, twoLines, type EstimateSummary } from '../performance/estimates.ts'
import { instrumentKind } from '../today/rows.ts'
import type { ReviewPoint, ReviewTrade, SellRow, TradeRange, TradeReviewPayload, TradeRow, TradeSummaryPayload } from './types.ts'
import { t, tc } from '../../lib/i18n.ts'

// ---------------------------------------------------------------------------------------------
// The address of the overview

export const RANGES: { value: TradeRange; label: string }[] = [
  { value: '3m', label: t('3月') },
  { value: '6m', label: t('6月') },
  { value: 'ytd', label: t('今年') },
  { value: '1y', label: t('1年') },
  { value: 'all', label: t('全部') },
]

export interface TradesView {
  range: TradeRange
  /** null: all accounts together. */
  account: string | null
}

/** The question is about everything on record, so that is where the page starts. */
export const DEFAULT_VIEW: TradesView = { range: 'all', account: null }

export function readView(params: URLSearchParams): TradesView {
  const range = params.get('range')
  return { range: RANGES.find((item) => item.value === range)?.value ?? DEFAULT_VIEW.range, account: params.get('account') || null }
}

/** The address with these changes: default values are left out, other parameters stay. */
export function writeView(params: URLSearchParams, change: Partial<TradesView>): URLSearchParams {
  const view = { ...readView(params), ...change }
  const next = new URLSearchParams(params)
  if (view.range === DEFAULT_VIEW.range) next.delete('range')
  else next.set('range', view.range)
  if (view.account) next.set('account', view.account)
  else next.delete('account')
  return next
}

// ---------------------------------------------------------------------------------------------
// Sentences

export type Part =
  | { kind: 'text'; text: string }
  /** Printed without a sign, because the word before it says which way; `sign` is for the colour. */
  | { kind: 'amount'; shown: Shown; sign: -1 | 0 | 1 }

const text = (value: string): Part => ({ kind: 'text', text: value })
const absolute = (value: string) => value.replace(/^-/, '')

/** The sentence as one string, for screen readers and tests. */
export const sentenceText = (parts: Part[]) => parts.map((part) => (part.kind === 'text' ? part.text : part.shown.text)).join('')

/**
 * "多赚 ¥100.00" / "少赚 …", and when both results are losses "少亏 …" / "多亏 …": a smaller loss is not a gain.
 * null when the two are the same or one is not known.
 */
function difference(actual: string | null, other: string | null, currency: string): Part[] | null {
  const gap = decSub(actual, other)
  const sign = decSign(gap)
  if (!gap || !sign) return null
  const lost = decSign(actual) === -1 && decSign(other) === -1
  const word = sign > 0 ? (lost ? t('少亏') : t('多赚')) : lost ? t('多亏') : t('少赚')
  return [text(`${word} `), { kind: 'amount', shown: fmtAmount(absolute(gap), currency), sign }]
}

/** Did the trades help: the one sentence of the overview. null when there is nothing to compare. */
export function summarySentence({ from, total }: TradeSummaryPayload, account: string | null = null): Part[] | null {
  if (!from || !total.trades || total.effect_cny === null) return null
  const start = t('从 {from} 到现在，你{accountPart}的买卖让股票部分', { from, accountPart: account ? t('在「{account}」', { account }) : '' })
  // The dividends here are those of the shares held at the start, so they belong to both sides.
  const untouched = decSum([total.untouched_cny, total.dividends_cny])
  const gap = difference(total.actual_cny, untouched, 'CNY')
  return gap ? [text(t('{start}比不动', { start })), ...gap, text(t('。'))] : [text(t('{start}和不动一样。', { start }))]
}

export interface Fact {
  text: string
  /** A warning: it stays visible in the warning colour. */
  warn: boolean
}

export interface Counts {
  /** Purchases and sales. */
  trades: number
  sells: number
  /** Trades of stocks that could not be compared: no amount has them. */
  left: number
}

/** How many trades the amounts are about: those of the stocks that are compared, not of the withheld ones. */
export function countedTrades({ total, rows, withheld }: Pick<TradeSummaryPayload, 'total' | 'rows' | 'withheld'>): Counts {
  // Nothing can be compared, or everything: the total's own counts.
  if (!withheld || total.effect_cny === null) return { trades: total.trades, sells: total.sells, left: 0 }
  const count = (list: TradeRow[], read: (row: TradeRow) => number) => list.reduce((sum, row) => sum + read(row), 0)
  const compared = rows.filter((row) => row.withheld_reason === null)
  const both = (row: TradeRow) => row.buys + row.sells
  return {
    trades: count(compared, both), sells: count(compared, (row) => row.sells), left: count(rows.filter((row) => row.withheld_reason !== null), both),
  }
}

/** What the figures rest on: how many trades, how many of them are estimates, what is left out. */
export function summaryFacts(data: TradeSummaryPayload): Fact[] {
  const { total, withheld } = data
  if (!total.trades) return []
  const { trades, sells, left } = countedTrades(data)
  const guessed = total.estimated_trades
  const count = t('{trades} 笔买卖（{sellsPart}）', { trades, sellsPart: sells ? t('卖出 {sells} 笔', { sells }) : t('还没有卖出') })
  const estimated = t('{guessedPart}来自账本之前的每日快照：按当日收盘价估算，没有手续费。', { guessedPart: guessed === trades ? t('全部') : t('其中 {guessed} 笔', { guessed }) })
  return [
    total.sample === 'thin' ? { text: t('只有 {count}，样本太少，只供回看。', { count }), warn: true } : { text: t('共 {count}。', { count }), warn: false },
    ...(guessed ? [{ text: estimated, warn: false }] : []),
    // With nothing to compare the sentence above says it already.
    ...(withheld && total.effect_cny !== null
      ? [{ text: t('另有 {withheld} 只股票{leftPart}不能可靠地比较，没有算进来，原因在下面。', { withheld, leftPart: left ? t('（{left} 笔买卖）', { left }) : '' }), warn: true }] : []),
  ]
}

// ---------------------------------------------------------------------------------------------
// The overview's stocks

/** How many stocks stand in the list before the rest is one row. */
export const FIRST_STOCKS = 10

const order = (a: string | null, b: string | null) => decCmp(a, b) ?? 0

export interface EffectRow {
  key: string
  ticker: string
  label: string
  sub: string
  amount: string
}

export interface EffectList {
  rows: EffectRow[]
  /** The stocks behind 展开全部, and what they add up to. */
  rest: EffectRow[]
  restAmount: string
  /** Stocks held in the period and never traded: their effect is nothing. */
  untouched: number
}

const effectRow = (marked: boolean) => (row: TradeRow): EffectRow => ({
  key: row.ticker,
  ticker: row.ticker,
  label: stockName(row.name, row.ticker),
  sub: [
    row.buys && t('买 {buys} 次', { buys: row.buys }), row.sells && t('卖 {sells} 次', { sells: row.sells }), marked && row.estimated && t('含估算'), !row.still_held && t('已清仓'),
  ].filter(Boolean).join(' · '),
  amount: row.effect_cny!,
})

const tradedRows = (rows: TradeRow[]) => rows.filter((row) => row.effect_cny !== null && row.buys + row.sells > 0)
/** Every stock in the list rests on an estimate: said once over the list instead of on every row. */
export const everyEffectEstimated = (rows: TradeRow[]) => tradedRows(rows).length > 1 && tradedRows(rows).every((row) => row.estimated)
/** The same for a table of trades: all of them were read from the snapshots. */
export const everyEstimated = (trades: { estimated: boolean }[]) => trades.length > 1 && trades.every((trade) => trade.estimated)

/**
 * The stocks that were traded and can be compared, what made the result first. The closed list has the largest effects of
 * either sign, so the row for the rest never hides something larger than what is shown.
 */
export function effectRows({ rows, total }: TradeSummaryPayload): EffectList {
  const compared = rows.filter((row) => row.effect_cny !== null)
  const traded = tradedRows(rows)
  const down = decSign(total.effect_cny) === -1
  const all = [...traded].sort((a, b) => (down ? 1 : -1) * order(a.effect_cny, b.effect_cny) || a.ticker.localeCompare(b.ticker))
    .map(effectRow(!everyEffectEstimated(rows)))
  // One row more would take the place of 其余 1 项.
  const closed = all.length <= FIRST_STOCKS + 1
  const chosen = new Set(closed ? all : [...all].sort((a, b) => order(absolute(b.amount), absolute(a.amount))).slice(0, FIRST_STOCKS))
  const rest = all.filter((row) => !chosen.has(row))
  return { rows: all.filter((row) => chosen.has(row)), rest, restAmount: decSum(rest.map((row) => row.amount)) ?? '0', untouched: compared.length - traded.length }
}

export interface WithheldGroup {
  reason: string
  /** Best known by name, in the order of the API. */
  stocks: { ticker: string; name: string }[]
}

/** A reason with a reason of its own reads as one sentence: "没有可用的现价：模拟行情，停牌". */
const oneColon = (reason: string) => {
  const first = reason.indexOf('：')
  return first < 0 ? reason : reason.slice(0, first + 1) + reason.slice(first + 1).replace(/：/g, '，')
}

/** The stocks that could not be compared, by reason. */
export function withheldGroups(rows: TradeRow[]): WithheldGroup[] {
  const groups = new Map<string, WithheldGroup>()
  for (const row of rows) {
    if (row.withheld_reason === null) continue
    const group = groups.get(row.withheld_reason) ?? { reason: oneColon(row.withheld_reason), stocks: [] }
    group.stocks.push({ ticker: row.ticker, name: stockName(row.name, row.ticker) })
    groups.set(row.withheld_reason, group)
  }
  return [...groups.values()].sort((a, b) => b.stocks.length - a.stocks.length)
}

/** The cause in a reason that carries a day or the minute of a quote: "起点 2026-11-12 的价格是估算", "现价或汇率未经核实：…". */
const causeText = (reason: string, original: string) => (/^起点/.test(original) ? t('起点那天的价格是估算') : reason.replace(/：.*$|: .*$/, '')) // zh-ok: the backend's Chinese text

/**
 * Estimates other than trades read from snapshots (those are counted above the list), by cause: "3 只：现价或汇率未经核实",
 * at most two lines, with every reason and its stocks behind them.
 */
export function effectEstimates(rows: TradeRow[]): EstimateSummary {
  const groups = new Map<string, Set<string>>()
  const reasons: { reason: string; name: string }[] = []
  for (const row of rows) {
    const reason = row.withheld_reason === null && row.estimated ? row.estimated_reason : null
    const original = row.estimated_reason_original ?? reason
    if (!reason || !original || /笔成交按每日快照估算$/.test(original)) continue // zh-ok: the backend's Chinese text
    const name = stockName(row.name, row.ticker)
    const text = causeText(reason, original)
    groups.set(text, (groups.get(text) ?? new Set()).add(name))
    reasons.push({ reason: row.estimated_detail ?? reason, name })
  }
  return { lines: twoLines([...groups].map(([text, names]) => ({ text, names })), (text, count) => t('{count} 只：{text}', { count, text })), details: detailsOf(reasons) }
}

/** The name of a sale's stock: its own, else the one its row above has, else the code. */
export function sellNames({ rows, sells }: Pick<TradeSummaryPayload, 'rows' | 'sells'>): (sale: Pick<SellRow, 'ticker' | 'name'>) => string {
  const names = new Map<string, string>()
  for (const { ticker, name } of [...rows, ...sells]) if (stockName(name, ticker) !== stockName(null, ticker)) names.set(ticker, stockName(name, ticker))
  return ({ ticker, name }) => names.get(ticker) ?? stockName(name, ticker)
}

export interface RealizedRow {
  currency: string
  amount: string
  sells: number
  wins: number
  avg_gain: string | null
  avg_loss: string | null
  payoff: string | null
}

const CURRENCY_ORDER = ['CNY', 'HKD', 'USD']
export const CURRENCY_NAME: Record<string, string> = { CNY: t('人民币'), HKD: t('港元'), USD: tc('currency', '美元') }

/** One row for each currency; they are never added up. */
export function realizedRows({ realized }: TradeSummaryPayload): RealizedRow[] {
  const place = (currency: string) => (CURRENCY_ORDER.indexOf(currency) + CURRENCY_ORDER.length + 1) % (CURRENCY_ORDER.length + 1)
  return Object.entries(realized).map(([currency, figures]) => ({ currency, ...figures }))
    .sort((a, b) => place(a.currency) - place(b.currency) || a.currency.localeCompare(b.currency))
}

// ---------------------------------------------------------------------------------------------
// One stock

const sold = (trades: ReviewTrade[]) => trades.filter((trade) => trade.side === 'sell' && trade.effect !== null).length

/** Whether there is a sale in the comparison: without one it is only against the index. */
export const comparesSales = ({ trades, summary }: TradeReviewPayload) => summary.actual_pnl !== null && sold(trades) > 0

/** Whether the owner ever had this stock. */
export const everHeld = ({ from, trades }: TradeReviewPayload) => from !== null || trades.length > 0

/** The one sentence about a stock: the sales against keeping, or without a sale the money against the index. The day it all begins stands above it. */
export function reviewSentence(data: TradeReviewPayload): Part[] | null {
  const { from, summary, currency, index } = data
  if (!from || summary.actual_pnl === null) return null
  if (comparesSales(data)) {
    const gap = difference(summary.actual_pnl, summary.kept_pnl, currency)
    return gap ? [text(t('你的卖出比一直没卖')), ...gap, text(t('。'))] : [text(t('到现在为止，你的卖出和一直没卖结果一样。'))]
  }
  if (summary.index_pnl === null || !index) return [text(t('你没有卖过，指数日线也没有取到，还没有可以比较的。'))]
  const gap = difference(summary.actual_pnl, summary.index_pnl, currency)
  const against = t('同样的钱买{name}', { name: index.name })
  return gap ? [text(t('你没有卖过，比{against}', { against })), ...gap, text(t('。'))] : [text(t('你没有卖过，和{against}结果一样。', { against }))]
}

export interface ReviewLine {
  id: 'actual' | 'kept' | 'index'
  label: string
  values: (number | null)[]
  display: (string | null)[]
}

const signed = (value: string | null, currency: string) => (value === null ? null : fmtAmount(value, currency, { signed: true }).text)
const position = (value: string | null) => (value === null ? null : Number(value)) // exact-ok: the height of a line

/** The lines of the chart, the owner's first. 一直没卖 is left out while nothing was sold: it is the same line. */
export function reviewLines(data: TradeReviewPayload): ReviewLine[] {
  const { points, currency, index } = data
  const line = (id: ReviewLine['id'], label: string, read: (point: ReviewPoint) => string | null): ReviewLine => ({
    id, label, values: points.map((point) => position(read(point))), display: points.map((point) => signed(read(point), currency)),
  })
  return [
    line('actual', t('实际'), (point) => point.actual_pnl),
    ...(comparesSales(data) ? [line('kept', t('一直没卖'), (point) => point.kept_pnl)] : []),
    ...(index && points.some((point) => point.index_pnl !== null) ? [line('index', index.name, (point) => point.index_pnl)] : []),
  ]
}

const sideName = { buy: t('买入'), sell: t('卖出') } as const

/** A recorded price keeps every digit, with its currency's sign; more than eight places are shown shorter. */
export const priceText = (value: NumericInput, currency: string, ticker?: string): Shown =>
  fmtLong(value, (digits) => fmtPrice(digits, currency, instrumentKind(ticker), { symbol: true, exact: true }))

/** An average of several purchases, or an average cost: like a price when it is one, else the places of a cost (a fund's has four). */
export function averageText(value: string, currency: string, ticker?: string): Shown {
  const kind = instrumentKind(ticker)
  const places = value.includes('.') ? value.split('.')[1].replace(/0+$/, '').length : 0
  return places <= priceDigits(currency, kind) ? { text: fmtPrice(value, currency, kind, { symbol: true }) } : fmtCost(value, currency, kind)
}

/** The price of a trade: the owner's own record, or for one read from the snapshots that day's saved close, which is rounded. */
export const tradePrice = ({ price, estimated }: { price: string; estimated: boolean }, currency: string, ticker?: string): Shown =>
  (estimated ? fmtClose(price, currency, instrumentKind(ticker)) : priceText(price, currency, ticker))

/** "买入 1,000 股 @ ¥98.86" */
export const tradeText = (trade: Pick<ReviewTrade, 'side' | 'quantity' | 'price' | 'estimated'>, currency: string, ticker?: string): Shown =>
  longLine((pick) => t('{sideName} {pick} 股 @ {pick2}', { sideName: sideName[trade.side], pick: pick(fmtLong(trade.quantity, fmtQty)), pick2: pick(tradePrice(trade, currency, ticker)) }))

export interface TradeMark {
  index: number
  kind: 'event' | 'estimated'
  label: string
}

/** The days of the trades on the chart. A trade after the last close is not on it yet. */
export function tradeMarks({ points, trades, currency, ticker }: TradeReviewPayload): TradeMark[] {
  const at = new Map(points.map((point, index) => [point.date, index]))
  return trades.flatMap((trade): TradeMark[] => {
    const index = at.get(trade.date)
    if (index === undefined) return []
    return [{ index, kind: trade.estimated ? 'estimated' : 'event', label: `${tradeText(trade, currency, ticker).text}${trade.estimated ? t('（估算）') : ''}` }]
  })
}

/** What stands under a trade: why it is not compared yet. That it is an estimate has a mark of its own. */
export const tradeNote = (trade: ReviewTrade): string | null => (trade.reason && trade.reason !== trade.estimated_reason ? trade.reason : null)

/** Newest first, as every list of records. */
export const newestFirst = (trades: ReviewTrade[]): ReviewTrade[] => [...trades].reverse()

/** Whether the stock was still held on the last day of the comparison. */
export const stillHeld = ({ points }: TradeReviewPayload) => points.length > 0 && decSign(points[points.length - 1].quantity) === 1
