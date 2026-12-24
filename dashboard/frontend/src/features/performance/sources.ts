// 盈亏来源: the rows of /contribution in the order the page lists them, and the one sentence above the figures. The
// rows always end with 基金, 其他 and the part before the first holdings snapshot, so that they add up to the total.
// Amounts stay the API's decimal strings; the sums made here are exact (ledger/decimal.ts). Pure TypeScript.
import { fmtAmount } from '../../lib/format.ts'
import { language, lookup, pieces, t, tc, zh } from '../../lib/i18n.ts'
import { fmtSignedWan } from '../../lib/trackerFormat.ts'
import { identityKey, stockName } from '../../lib/instrument.ts'
import { decCmp, decMul, decSign, decSub, decSum } from '../ledger/decimal.ts'
import { NO_ESTIMATES, periodEstimates, type EstimateSummary } from './estimates.ts'
import type { ContributionPayload, ContributionRow, Market, PerformancePayload } from './types.ts'

export type SourceGrouping = 'holding' | 'account' | 'market'

/** How many stocks stand in the list before the rest is one row. */
export const FIRST_SOURCES = 10
/** The most stocks the sentence gives as the cause. */
const CAUSES = 3

export const MARKET_NAME: Record<Market, string> = { CN: t('A 股'), HK: t('港股'), US: t('美股') }

export interface SourceRow {
  key: string
  label: string
  sub?: string
  amount: string
  /** The stock this row is about. */
  ticker?: string
  /** A row that opens: 其余 N 项, 其他. */
  opens?: 'rest' | 'other'
  indent?: boolean
  divider?: boolean
}

const order = (a: string, b: string) => decCmp(a, b) ?? 0
const total = (amounts: string[]) => decSum(amounts) ?? '0'
/** Without its sign, for a sentence that says 亏损 or 盈利 in words. */
export const absolute = (amount: string) => amount.replace(/^-/, '')

const join = (...parts: (string | false | null | undefined)[]) => parts.filter(Boolean).join(' · ') || undefined

interface Stock {
  key: string
  ticker: string
  name: string
  pnl: string
  estimated: boolean
  stillHeld: boolean
  /** Its result in each account, in the order of the answer. */
  accounts: { account: string; pnl: string }[]
}

const listingOf = (row: ContributionRow) => identityKey(row.ticker) ?? row.ticker
/** The name one of the accounts has for it, else its code. */
function nameOf(rows: ContributionRow[]): string {
  const named = rows.find((row) => stockName(row.name, row.ticker) !== stockName(null, row.ticker)) ?? rows[0]
  return stockName(named.name, named.ticker)
}

/** One entry per stock: the same one in two accounts is one row and one cause, with the accounts as its detail. */
function perStock(rows: ContributionRow[]): Stock[] {
  const stocks = new Map<string, ContributionRow[]>()
  for (const row of rows) {
    stocks.set(listingOf(row), [...(stocks.get(listingOf(row)) ?? []), row])
  }
  return [...stocks.values()].map((list) => ({
    key: list[0].key,
    ticker: list[0].ticker,
    name: nameOf(list),
    pnl: total(list.map((row) => row.pnl)),
    estimated: list.some((row) => row.estimated),
    stillHeld: list.some((row) => row.still_held),
    accounts: list.map(({ account, pnl }) => ({ account, pnl })),
  }))
}

/** The last days of the period, after the last holdings snapshot: their result belongs to no stock. */
export interface Late {
  amount: string
  from: string
  to: string
}

/**
 * The days at the end of the period that have a record and no holdings snapshot, from the daily records of the same
 * period; null without any. /contribution has their result in 未能解释, where it would read as an error of the books.
 */
export function lateDays(performance: PerformancePayload | undefined, data: ContributionPayload | undefined): Late | null {
  const last = performance?.exposure.as_of
  if (!performance || !last || !data || data.reason !== null) return null
  if (performance.range.from !== data.from || performance.range.to !== data.to) return null
  const days = performance.points.slice(1).filter((point) => point.source_date > last)
  const amount = decSum(days.map((point) => point.pnl))
  return days.length && amount !== null ? { amount, from: days[0].source_date, to: days[days.length - 1].source_date } : null
}

const span = ({ from, to }: Late) => (from === to ? from : t('{first} 至 {last}', { first: from, last: to }))

/** Before the first holdings record ever there is none; later than that only this day's snapshot is missing. */
const neverHeld = (part: { reason: string; reason_original?: string }) => /以前没有持仓记录/.test(part.reason_original ?? part.reason) // zh-ok: the backend's Chinese text

/** 其他 without the days after the last snapshot, which are named by themselves. */
function otherParts({ other }: ContributionPayload, late: Late | null) {
  const without = (amount: string) => (late ? decSub(amount, late.amount) ?? amount : amount)
  return { ...other, total: without(other.total), unexplained: without(other.unexplained) }
}

/** From the worst to the best, or the other way round after a gain: what made the result stands first. */
function ordered(stocks: Stock[], gain: boolean): Stock[] {
  return [...stocks].sort((a, b) => (gain ? -1 : 1) * order(a.pnl, b.pnl) || a.key.localeCompare(b.key))
}

/**
 * The stocks that stand in the closed list: the worst and the best one, then the largest amounts of either sign. So the
 * row for the rest never hides something larger than what is shown.
 */
function split(rows: Stock[], count: number): { first: Stock[]; rest: Stock[] } {
  // One row more would take the place of 其余 1 项.
  if (rows.length <= count + 1) return { first: rows, rest: [] }
  const ends = new Set([rows[0], rows[rows.length - 1]])
  const bySize = [...rows].sort((a, b) => Number(ends.has(b)) - Number(ends.has(a)) || order(absolute(b.pnl), absolute(a.pnl))) // exact-ok: true before false
  const chosen = new Set(bySize.slice(0, count))
  return { first: rows.filter((row) => chosen.has(row)), rest: rows.filter((row) => !chosen.has(row)) }
}

export interface SourceOptions {
  by: SourceGrouping
  /** 其余 N 项 is open. */
  all?: boolean
  /** 其他 is open. */
  other?: boolean
  /** One account is chosen: its name does not stand under every row. */
  oneAccount?: boolean
  /** The days after the last holdings snapshot (`lateDays`): a row of their own. */
  late?: Late | null
}

/** Every stock rests on an estimate: said once over the list instead of on every row. */
export const allEstimated = (rows: ContributionRow[]) => rows.length > 1 && rows.every((row) => row.estimated)

/** That sentence; null when some amounts are exact, and the others say so themselves. */
export function allEstimatedText({ rows, fund }: Pick<ContributionPayload, 'rows' | 'fund'>): string | null {
  if (!allEstimated(rows)) return null
  return fund.estimated ? t('每只股票和基金的金额都含估算') : t('每只股票的金额都含估算')
}

/** What the rounding of the rows alone can leave over. */
const ROUNDING = '1'

/**
 * 未能解释, when it is worth its place in the closed list: the larger half of 其他, or more than 1% of all the amounts
 * together. Null otherwise, and when it is no more than cents.
 */
export function unexplainedPart(data: ContributionPayload, late: Late | null = null): string | null {
  const { unexplained, cash_fx, dividends_fees } = otherParts(data, late)
  if (order(absolute(unexplained), ROUNDING) < 0) return null
  const half = order(absolute(unexplained), total([cash_fx, dividends_fees].map(absolute))) >= 0
  const amounts = total([...perStock(data.rows).map((row) => row.pnl), data.fund.pnl].map(absolute))
  return half || order(absolute(unexplained), decMul(amounts, '0.01') ?? '0') > 0 ? unexplained : null
}

/** Why there is such a part. */
export const UNEXPLAINED = t('未能解释的部分是前后两天的快照对不上的差额：账本以前的日子没有各币种现金、费用和分红的记录')

/** Every row of the list, in order. Their amounts add up to `total`; indented rows are parts of the row above. */
export function sourceRows(data: ContributionPayload, { by, all = false, other = false, oneAccount = false, late = null }: SourceOptions): SourceRow[] {
  const gain = decSign(data.total) === 1
  const early = data.uncovered
  const without: SourceRow[] = [
    ...(early ? [{
      key: 'uncovered', amount: early.amount, sub: t('分不到每只股票'),
      label: neverHeld(early) ? t('{day} 以前（没有持仓记录）', { day: early.until }) : t('{day} 以前（没有持仓快照）', { day: early.until }),
    }] : []),
    ...(late ? [{ key: 'late', label: t('{days} 没有持仓快照', { days: span(late) }), amount: late.amount, sub: t('分不到每只股票') }] : []),
  ].map((row, index) => ({ ...row, divider: index === 0 }))
  // No snapshot in the whole period: that part is all there is.
  if (data.reason !== null) return without
  const out: SourceRow[] = []
  const marked = !allEstimated(data.rows)
  const unexplained = unexplainedPart(data, late)
  if (by === 'holding') {
    const stock = (row: Stock): SourceRow => ({
      key: row.key,
      label: row.name,
      ticker: row.ticker,
      amount: row.pnl,
      sub: join(
        !oneAccount && (row.accounts.length === 1 ? row.accounts[0].account
          : row.accounts.map(({ account, pnl }) => `${account} ${fmtSignedWan(pnl).text}`).join(t('，'))),
        !row.stillHeld && t('已清仓'), marked && row.estimated && t('含估算'),
      ),
    })
    const { first, rest } = split(ordered(perStock(data.rows), gain), FIRST_SOURCES)
    out.push(...first.map(stock))
    if (rest.length) {
      out.push({
        key: 'rest', label: all ? t('其余 {count} 项', { count: rest.length }) : t('展开全部（其余 {count} 项）', { count: rest.length }),
        amount: total(rest.map((row) => row.pnl)), opens: 'rest',
      })
      if (all) out.push(...rest.map((row) => ({ ...stock(row), indent: true })))
    }
  } else {
    const groups = by === 'account'
      ? data.by_account.map(({ account, pnl }) => ({ key: `account:${account}`, label: account, amount: pnl }))
      : data.by_market.map(({ market, pnl }) => ({ key: `market:${market}`, label: MARKET_NAME[market] ?? market, amount: pnl }))
    out.push(...groups.sort((a, b) => (gain ? -1 : 1) * order(a.amount, b.amount)))
  }
  out.push({ key: 'fund', label: t('基金'), amount: data.fund.pnl, sub: marked && data.fund.estimated ? t('含估算') : undefined, divider: true })
  const parts = otherParts(data, late)
  out.push({
    key: 'other', label: t('其他'), amount: parts.total, opens: 'other',
    sub: other ? undefined : unexplained ? t('其中未能解释 {amount}', { amount: fmtAmount(unexplained, 'CNY', { signed: true }).text }) : t('现金汇率、分红和费用、未能解释'),
  })
  if (other) {
    out.push(
      { key: 'other:fx', label: t('现金汇率'), amount: parts.cash_fx, sub: t('外币现金和融资随汇率的变化'), indent: true },
      { key: 'other:fees', label: t('分红和费用'), amount: parts.dividends_fees, sub: t('没有记到某只股票上的'), indent: true },
      { key: 'other:rest', label: t('未能解释'), amount: parts.unexplained, sub: t('前后两天的快照对不上的差额'), indent: true },
    )
  }
  return [...out, ...without]
}

/** Why the stocks' amounts are estimates: at most two lines, and every reason with the stocks it is about. */
export function sourceEstimates({ rows, from, to }: Pick<ContributionPayload, 'rows' | 'from' | 'to'>): EstimateSummary {
  const estimated = rows.filter((row) => row.estimated)
  if (!estimated.length) return NO_ESTIMATES
  const names = new Map(perStock(rows).map((stock) => [identityKey(stock.ticker) ?? stock.ticker, stock.name]))
  return periodEstimates(
    estimated.map((row) => {
      const reason = row.estimated_reason ?? t('没有写明原因')
      return {
        ticker: row.ticker, listing: listingOf(row), name: names.get(listingOf(row)) ?? row.ticker, reason, original: row.estimated_reason_original,
        detail: row.estimated_detail ?? reason,
      }
    }),
    { from: from ?? '', to: to ?? '', stocks: names.size },
  )
}

// ---------------------------------------------------------------------------------------------
// The sentence

export type HeadlinePart =
  | { kind: 'text'; text: string }
  | { kind: 'stock'; ticker: string; name: string }
  /** `bare`: printed without its sign, because the words before it say 亏损 or 盈利. */
  | { kind: 'amount'; value: string; bare: boolean }

/** A name in Latin letters stands apart from the Chinese after it. */
const spaced = (name: string) => (language() === 'zh' && /[\x21-\x7e]$/.test(name) ? `${name} ` : name)

type Slots = Record<string, string | HeadlinePart | HeadlinePart[]>
/** `t` for a sentence with stocks and amounts in its slots; `text` is marked with `zh`. */
const filled = (text: string, values: Slots): HeadlinePart[] => pieces(lookup(text)).flatMap((piece): HeadlinePart | HeadlinePart[] => {
  const value = typeof piece === 'string' ? piece : values[piece.name]
  return typeof value === 'string' ? { kind: 'text', text: value } : value
})

/** Something the result can come from: a stock, or a part that is no stock's. */
interface Cause {
  /** null for 基金, 现金汇率 and the other parts without a stock. */
  ticker: string | null
  name: string
  pnl: string
  estimated: boolean
}

/** A cause under this part of the largest one is not worth a word next to it. */
const SMALL = '0.1'

const size = (cause: Cause) => absolute(cause.pnl)
/** `a` is at least `part` of `whole`, both without their signs. */
const atLeast = (a: string, part: string, whole: string) => order(absolute(a), decMul(absolute(whole), part) ?? '0') >= 0

/** The parts of the result that belong to no stock. */
function otherCauses(data: ContributionPayload, late: Late | null): Cause[] {
  const parts = otherParts(data, late)
  const cause = (name: string, pnl: string, estimated = false): Cause => ({ ticker: null, name, pnl, estimated })
  return [
    cause(tc('sentence', '基金'), data.fund.pnl, data.fund.estimated),
    cause(t('现金的汇率变动'), parts.cash_fx),
    cause(tc('sentence', '分红和费用'), parts.dividends_fees),
    cause(t('未能解释的差额'), parts.unexplained),
    ...(late ? [cause(t('没有持仓快照的 {days}', { days: span(late) }), late.amount)] : []),
  ]
}

/**
 * "今年亏损 ¥44.8万，主要来自 A、B、C（合计 -¥61.2万）；赚得最多的是 D（+¥20.1万）。" At most three causes are named, stocks and
 * the parts that are no stock's alike, and those that rest on an estimate are said to. 主要来自 is only said of causes that
 * make at least half of the result; otherwise the sentence says how it divides. When a large part of the result lies
 * before the first holdings snapshot, the sentence says that first, and the causes are those of the time after it: that
 * time may have gone the other way. Null when there is nothing to say: no contribution, or no result.
 */
export function headline(data: ContributionPayload | undefined, period: string, late: Late | null = null): HeadlinePart[] | null {
  if (!data || data.total === null || data.reason !== null) return null
  const sign = decSign(data.total) ?? 0
  const parts: HeadlinePart[] = []
  const say = (text: string, values: Slots = {}) => { parts.push(...filled(text, values)) }
  const amount = (value: string, bare = false): HeadlinePart => ({ kind: 'amount', value, bare })
  const names = (causes: Cause[]) => causes.flatMap(({ ticker, name }, index): HeadlinePart[] => [
    ...(index ? [{ kind: 'text' as const, text: t('、') }] : []), ticker === null ? { kind: 'text', text: name } : { kind: 'stock', ticker, name },
  ])
  /** "A、B（合计 -¥3.2万）", "A（-¥1.1万）". */
  const listed = (causes: Cause[]) => filled(causes.length > 1 ? zh('{names}（合计 {amount}）') : zh('{names}（{amount}）'), {
    names: names(causes), amount: amount(total(causes.map((cause) => cause.pnl))),
  })
  /** The result of the period or of a part of it, in the words for a gain, a loss and neither. */
  const result = (value: string, [gained, lost, neither]: [string, string, string]) => {
    const direction = decSign(value) ?? 0
    say(direction > 0 ? gained : direction < 0 ? lost : neither, { period, amount: amount(value, true) })
  }

  result(data.total, [zh('{period}盈利 {amount}'), zh('{period}亏损 {amount}'), zh('{period}不赚不亏')])

  // A part no stock can be named for is said before the causes, when it went the same way and is at least a quarter of
  // the result. (When it went the other way the time after it went the way of the result, only further.)
  const before = data.uncovered
  const early = before !== null && sign !== 0 && decSign(before.amount) === sign && atLeast(before.amount, '0.25', data.total)
  const rest = early ? decSub(data.total, before.amount) ?? data.total : data.total
  const way = decSign(rest) ?? 0
  if (early) {
    say(neverHeld(before) ? zh('，其中 {amount} 发生在 {day} 以前，没有持仓记录') : zh('，其中 {amount} 发生在 {day} 以前，没有持仓快照'), {
      amount: amount(before.amount), day: before.until,
    })
  }

  const stocks: Cause[] = perStock(data.rows).sort((a, b) => order(a.pnl, b.pnl))
  const down = stocks.filter((item) => decSign(item.pnl) === -1)
  const up = stocks.filter((item) => decSign(item.pnl) === 1).reverse()
  const others = otherCauses(data, late)
  const pool = [...stocks, ...others].filter((item) => decSign(item.pnl) === way).sort((a, b) => order(size(b), size(a)))
  const largest = pool.slice(0, CAUSES).filter((item) => atLeast(item.pnl, SMALL, pool[0].pnl))
  const main = way !== 0 && largest.length > 0 && atLeast(total(largest.map((item) => item.pnl)), '0.5', rest)
  const said: Cause[] = []
  const [MOST_GAINED, MOST_LOST] = [zh('；赚得最多的是 {causes}'), zh('；亏得最多的是 {causes}')]
  /** "；赚得最多的是 A（+¥1.2万）": the stock at one end of the list. */
  const end = (text: string, found: Cause | undefined) => {
    if (!found) return
    said.push(found)
    say(text, { causes: listed([found]) })
  }

  if (early && (way !== sign || !main)) result(rest, [zh('；之后盈利 {amount}'), zh('；之后亏损 {amount}'), zh('；之后不赚不亏')])
  if (main) {
    said.push(...largest)
    say(early && way === sign ? zh('；之后主要来自 {causes}') : zh('，主要来自 {causes}'), { causes: listed(largest) })
    if (way > 0) end(MOST_LOST, down[0])
    else end(MOST_GAINED, up[0])
  } else if (way !== 0) {
    // Nothing stands out: how it divides, then the two ends.
    const share = [
      { name: t('股票合计'), pnl: total(stocks.map((item) => item.pnl)) }, ...others,
      ...(before && !early ? [{ name: t('{day} 以前', { day: before.until }), pnl: before.amount }] : []),
    ].filter((item) => decSign(item.pnl) !== 0)
    share.forEach(({ name, pnl }, index) => say(index ? zh('，{name} {amount}') : zh('，其中{name} {amount}'), { name, amount: amount(pnl) }))
    end(MOST_GAINED, up[0])
    end(MOST_LOST, down[0])
  } else if (down.length) {
    const worst = down.slice(0, CAUSES)
    said.push(...worst)
    say(zh('，亏得最多的是 {causes}'), { causes: listed(worst) })
    end(MOST_GAINED, up[0])
  } else end(zh('，赚得最多的是 {causes}'), up[0])
  say(zh('。'))

  const guessed = said.filter((item) => item.estimated)
  if (guessed.length > 1 && guessed.length === said.length) say(guessed.every((item) => item.ticker !== null) ? zh('这几只的金额都含估算。') : zh('这几项的金额都含估算。'))
  else if (guessed.length) say(zh('{names}的金额含估算。'), { names: spaced(guessed.map((item) => item.name).join(t('、'))) })
  return parts
}
