import { identityKey, stockName } from '../../lib/instrument.ts'
import { fmtDateTime } from '../../lib/format.ts'
import { t } from '../../lib/i18n.ts'
import type { Holding, Mode, Point, Portfolio, Run, Scope } from '../../services/portfolioResearch'

export const active = (run: Run) => run.status === 'queued' || run.status === 'running'
export const modeName = (mode: Mode) => mode === 'agent' ? t('多 Agent 研判') : t('整理资料')
export const stamp = (value: string) => value.length === 10 ? value : fmtDateTime(value, { timeZone: 'Asia/Shanghai' })
export const titleOf = (row: Holding) => stockName(row.name, row.ticker)

/** A selected account and the combined portfolio have different denominators. */
export function universe({ holdings }: Portfolio, account: string | null): Holding[] {
  const stocks = new Map<string, Holding>()
  for (const row of holdings) {
    if (account !== null && row.account !== account) continue
    const key = identityKey(row.ticker) ?? row.ticker
    const existing = stocks.get(key)
    const weight = account === null ? row.weight_pct : row.account_weight_pct
    if (existing) {
      existing.weight_pct = weight == null || existing.weight_pct === null ? null : existing.weight_pct + weight
    } else {
      stocks.set(key, { name: row.name, ticker: row.ticker, weight_pct: weight ?? null })
    }
  }
  return [...stocks.values()].sort((a, b) => (b.weight_pct ?? -1) - (a.weight_pct ?? -1))
}

export function scopeText(scope: Pick<Scope, 'account' | 'tickers'>, stocks: Holding[]) {
  const selected = scope.tickers.map((ticker) => stocks.find((item) => item.ticker === ticker))
  const names = selected.slice(0, 3).map((item, i) => item ? titleOf(item) : scope.tickers[i]).join(t('、'))
  const what = selected.length > 3 ? t('{names} 等 {count} 只', { names, count: selected.length }) : names
  return [scope.account || t('全部账户'), what || t('全部持仓')].join(' · ')
}

export const mentions = (point: Pick<Point, 'tickers'>, ticker: string) =>
  !ticker || point.tickers.some((candidate) => identityKey(candidate) === identityKey(ticker))

/** Each weight uses the account scope at run time. A missing price is not a zero weight. */
export function citedWeight(point: Point, holdings: Holding[]): number | null {
  const symbols = new Set(point.tickers.map(identityKey))
  if (!symbols.size) return null
  let total = 0
  for (const row of holdings) {
    if (!symbols.delete(identityKey(row.ticker))) continue
    if (row.weight_pct == null) return null
    total += row.weight_pct
  }
  return symbols.size ? null : total
}

export const statusLabel = (run: Run) => ({
  queued: t('排队中'), running: t('研判中'), completed: t('已完成'), failed: t('失败'), cancelled: t('已取消'),
})[run.status]
