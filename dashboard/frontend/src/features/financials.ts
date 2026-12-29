// Amounts are decimal strings in each statement's own currency. Only the chart uses floating-point coordinates.
import { fmtNumber, fmtPct, fmtQty } from '../lib/format.ts'
import { t } from '../lib/i18n.ts'
import { stockName } from '../lib/instrument.ts'
import { decDiv, decPositive, decShift } from './ledger/decimal.ts'
import { isIndex, stockTicker } from './market/stock.ts'
import type { TodayAccount } from './today/types.ts'

export const statements = {
  income: { title: t('利润表'), rows: ['revenue', 'operating_revenue', 'operating_cost', 'gross_profit', 'operating_profit', 'net_profit'] },
  balance: { title: t('资产负债表'), rows: ['assets', 'cash', 'receivables', 'inventory', 'liabilities', 'equity'] },
  cash: { title: t('现金流量表'), rows: ['operating_cash', 'investing_cash', 'financing_cash', 'capex', 'free_cash'] },
} as const
export type Sheet = keyof typeof statements
export type Metric = typeof statements[Sheet]['rows'][number]
export const labels: Record<Metric, string> = {
  revenue: t('营业总收入'), operating_revenue: t('营业收入'), operating_cost: t('营业成本'), operating_profit: t('营业利润'), net_profit: t('归母净利润'), gross_profit: t('毛利润'),
  assets: t('资产总计'), liabilities: t('负债合计'), equity: t('股东权益合计'), cash: t('货币资金及等价物'),
  receivables: t('应收账款'), inventory: t('存货'), operating_cash: t('经营现金流净额'), investing_cash: t('投资现金流净额'),
  financing_cash: t('筹资现金流净额'), capex: t('资本开支'), free_cash: t('自由现金流'),
}
export const periods = { fy: t('年报'), q3: t('前三季度'), h1: t('半年报'), q1: t('一季报') }
export type Period = keyof typeof periods
export type Unit = 'million' | 'original'

export interface Filing {
  end: string
  fiscal_year?: number
  currency?: string
  period: Period
  published: string | null
  url: string | null
  values: Partial<Record<Metric, string | null>>
  yoy: Partial<Record<Metric, string | null>>
}
export interface Statements {
  ticker: string
  market: 'CN' | 'HK' | 'US'
  kind: 'stock' | 'fund' | 'maybe_fund'
  currency: string | null
  source: string
  url: string | null
  fetched_at: string | null
  stale: boolean
  status: 'ok' | 'partial' | 'empty' | 'fund'
  reason: string | null
  periods: Filing[]
}

export function financialTicker(raw: string | null) {
  const ticker = stockTicker(raw)
  return ticker && !isIndex(ticker) ? ticker : null
}

export function holdings(accounts: TodayAccount[]) {
  const result = new Map<string, string>()
  for (const account of accounts) {
    for (const position of account.positions) {
      const ticker = financialTicker(position.ticker)
      if (!ticker) continue
      const name = stockName(position.name, ticker)
      if (!result.has(ticker) || name !== ticker.split(':')[1]) result.set(ticker, name)
    }
  }
  return result
}

export function statementRows(sheet: Sheet, mainland: boolean) {
  return statements[sheet].rows.filter((row) => mainland || (row !== 'operating_revenue' && row !== 'operating_cost'))
}

export function statementAmount(value: string | null | undefined, unit: Unit): string {
  if (value == null) return '—'
  if (unit === 'original') return fmtQty(value)
  const millions = decShift(value, -6)
  // A small, non-zero figure should not look like a zero in a rounded table.
  if (millions && millions !== '0' && fmtNumber(millions) === '0.00') return fmtQty(millions)
  return fmtNumber(millions)
}

export function ratios(filing: Filing) {
  const v = filing.values
  const pct = (part: Metric, total: Metric) => {
    if (!decPositive(v[total])) return '—'
    const ratio = decDiv(v[part], v[total], 6)
    return ratio === null ? '—' : fmtPct(ratio, { ratio: true })
  }
  return [
    [t('毛利率'), pct('gross_profit', v.operating_revenue != null ? 'operating_revenue' : 'revenue')],
    [t('归母净利率'), pct('net_profit', 'revenue')],
    [t('经营现金流 / 营收'), pct('operating_cash', 'revenue')],
    [t('资产负债率'), pct('liabilities', 'assets')],
  ]
}

/** Comparing two fiscal years by year alone can match different lengths or reporting dates. */
export function samePeriod(filing: Filing, other: Statements | undefined) {
  return other?.periods.find((item) => item.period === filing.period && item.end === filing.end)
}

export function financialSource(raw: string | null) {
  if (!raw) return null
  try {
    const url = new URL(raw)
    const sources = ['https://emweb.securities.eastmoney.com', 'https://emweb.eastmoney.com', 'https://data.eastmoney.com']
    if (!sources.includes(url.origin) || url.username || url.password) return null
    return url.href
  } catch {
    return null
  }
}
