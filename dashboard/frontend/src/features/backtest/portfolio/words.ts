// What the pages of several stocks work out from the answers of the service: orders told once instead of ten times, the shares of the person that go
// into 现在该拿什么, and names. No figure of a result is made here. Pure TypeScript (no `@/` imports, no JSX) so node tests can load it.
import { t } from '../../../lib/i18n.ts'
import { fmtMoney, fmtQty } from '../../../lib/format.ts'
import { codeOf } from '../bars3.ts'
import type { CoreRow, RunResult3 } from '../contract.ts'
import { sameStock } from '../form3.ts'
import type { Holding } from '../holdings.ts'
import type { BlockedOrder, NowAnswer, PortfolioBody, PortfolioFill, PortfolioResult, PortfolioSnapshot, Rebalance } from './contract.ts'
import { EVERY_WORDS, homeOf } from './form.ts'

/** The name of a stock, or its code where nobody knows a name (an English page calls American companies by their code). */
export const stockWord = (ticker: string, name?: string | null): string => name || codeOf(ticker)
export const namesOf = (result: Pick<PortfolioResult, 'stocks'>): Record<string, string> => Object.fromEntries(result.stocks.map(({ ticker, name }) => [ticker, stockWord(ticker, name)]))

/** What the method is measured against: holding, or, where that account could not buy enough, the stocks by themselves. */
export const measuredBy = (core: PortfolioResult['core']): 'hold' | 'stock' => (core.hold.usable ? 'hold' : 'stock')

/** The core and the lines in the shape of one stock, for the table of years and months: there the row it is compared with is called `hold`. */
export function asOneStock({ core, series, yearly }: Pick<PortfolioResult, 'core' | 'series' | 'yearly'>): { core: RunResult3['core']; series: Pick<RunResult3['series'], 'dates' | 'window' | 'capital' | 'equity' | 'hold'>; yearly: RunResult3['yearly'] } {
  const by = measuredBy(core)
  const row: CoreRow = core[by]
  return {
    core: { ...core, hold: { ...row, usable: true, note: null }, stock: null }, yearly,
    // dates[0] is the day before the first trade, where every line is the capital.
    series: { dates: series.dates, window: 1, capital: series.capital, equity: series.equity, hold: series[by] },
  }
}

// -------------------------------------------------------------------------------------------------
// 没成交的

export interface BlockedRow extends BlockedOrder {
  /** The same thing on several evenings: how often, and the last of them with its figures. */
  times: number; last: string; lastText: string
}

/** Orders that never were (one lot too dear, not listed yet) come back on every evening of decision: told once for each stock. The rest one by one, newest first. */
export function blockedRows(blocked: BlockedOrder[]): BlockedRow[] {
  const rows: BlockedRow[] = []
  const open = new Map<string, BlockedRow>()
  for (const order of blocked) {
    const again = order.reason === 'not_listed' || order.reason === 'lot_too_dear' ? `${order.ticker}|${order.reason}|${order.ended}` : null
    const known = again ? open.get(again) : undefined
    if (known) {
      known.times += 1
      known.last = order.date
      known.lastText = order.text
      continue
    }
    const row = { ...order, times: 1, last: order.date, lastText: order.text }
    rows.push(row)
    if (again) open.set(again, row)
  }
  return rows.sort((a, b) => b.last.localeCompare(a.last))
}

/** "想卖 1,800 股，跌停，卖不掉；9 月 5 日卖掉了。"; of many times the first and the last one with their figures. */
export function blockedText({ side, shares, text, ended, times, lastText }: BlockedRow): string {
  const wanted = shares > 0 ? (side === 'buy' ? t('想买 {shares} 股', { shares: fmtQty(shares) }) : t('想卖 {shares} 股', { shares: fmtQty(shares) })) : side === 'buy' ? t('想买') : t('想卖')
  if (times === 1) return t('{wanted}，{why}；{ended}', { wanted, why: text, ended })
  return text === lastText ? t('有 {times} 次{wanted}，都没有买：{why}。', { times, wanted, why: text })
    : t('有 {times} 次{wanted}，都没有买。第一次是{why}；最近一次是{last}。', { times, wanted, why: text, last: lastText })
}

// -------------------------------------------------------------------------------------------------
// 每次调仓

/** The newest first; how often something was really traded. */
export const newestFirst = (rebalances: Rebalance[]): Rebalance[] => [...rebalances].reverse()
/** All fees of a fill, to the cent: the parts are added as binary numbers. */
export const feesOf = ({ fees }: Pick<PortfolioFill, 'fees'>): number => Math.round(Object.values(fees).reduce((sum, value) => sum + value, 0) * 100) / 100 // exact-ok: parts in cents
export const tradedOnes = (rebalances: Rebalance[]): number => rebalances.filter(({ done_on: done }) => done !== null).length

// -------------------------------------------------------------------------------------------------
// 现在该拿什么

/** The person's shares by the codes of the run (the ledger may name another American exchange). Whole shares only; `cut`: some had a part of a share. */
export function heldFor(holdings: Pick<Holding, 'ticker' | 'quantity'>[], tickers: string[]): { held: Record<string, number>; mine: number; cut: boolean } {
  const held: Record<string, number> = {}
  let [mine, cut] = [0, false]
  for (const { ticker, quantity } of holdings) {
    const whole = parseInt(quantity, 10)
    if (/\.\d*[1-9]/.test(quantity)) cut = true
    if (!(whole > 0)) continue
    const known = tickers.find((item) => sameStock(item, ticker))
    if (known) mine += 1
    held[known ?? ticker] = (held[known ?? ticker] ?? 0) + whole
  }
  return { held, mine, cut }
}

/** What has to be done first, then what else has to be known; `folded`: stocks with nothing to do and nothing to say, one line for all of them. */
export function nowRows(rows: NowAnswer['rows']): { shown: NowAnswer['rows']; folded: NowAnswer['rows'] } {
  const said = rows.filter(({ quiet }) => !quiet)
  // With nothing else to show they are the answer.
  if (!said.length) return { shown: rows, folded: [] }
  return { shown: [...said.filter(({ change }) => change !== 0), ...said.filter(({ change }) => change === 0)], folded: rows.filter(({ quiet }) => quiet) }
}

// -------------------------------------------------------------------------------------------------
// What a run was asked

/** What the title leaves out: "每月末调仓 · 本金 ¥1,000,000 · 2026-12-26 测的". The capital is known for certain once there is a result. */
export function askedWith(body: PortfolioBody, result: Pick<PortfolioResult, 'home' | 'created_at' | 'series'> | null): string {
  const { schedule, capital, stocks } = body
  const every = schedule?.every ?? 'month'
  const amount = result?.series.capital ?? capital
  return [
    every === 'once' ? EVERY_WORDS.once : every === 'day' && (body.method.kind === 'score' || body.method.kind === 'code') ? t('每个交易日调仓') : every === 'day' ? t('偏离 {band} 个百分点以上才调仓', { band: Math.round((schedule?.band ?? 0) * 10000) / 100 }) : t('{every}调仓', { every: EVERY_WORDS[every] }), // exact-ok: a typed share in points
    amount == null ? t('本金自动') : t('本金 {amount}', { amount: fmtMoney(amount, result?.home ?? homeOf(stocks.map(({ ticker }) => ticker)), { digits: 0, exact: true }) }),
    ...(result ? [t('{day} 测的', { day: result.created_at.slice(0, 10) })] : []),
  ].join(' · ')
}

export const isGoing = (snapshot: Pick<PortfolioSnapshot, 'status'> | null | undefined): boolean => snapshot?.status === 'queued' || snapshot?.status === 'running'
export const goingText = ({ status, stage_text }: Pick<PortfolioSnapshot, 'status' | 'stage_text'>): string => stage_text ?? (status === 'queued' ? t('在排队，前面还有别的回测') : t('正在回测'))
