import { StatStrip, type StatProps } from '@/components/ui'
import { decSign } from '@/features/ledger/decimal'
import { countedTrades } from '@/features/trades/model'
import { fmtAmount } from '@/lib/format'
import type { TradeSummaryPayload } from '@/services/trades'

const signed = (value: string | null) => (value === null ? null : fmtAmount(value, 'CNY', { signed: true }))

/**
 * The effect of the trades and its two parts, then the result it belongs to: 实际 = 不动 + 买卖的影响 + 分红. Every part
 * is shown, so the figures can be added up on the page.
 */
export function SummaryFigures({ data }: { data: TradeSummaryPayload }) {
  const { total, from, rows } = data
  const paid = decSign(total.dividends_cny) !== 0 && total.dividends_cny !== null
  const estimated = rows.some((row) => row.withheld_reason === null && row.estimated)
  const { trades, sells } = countedTrades(data)
  const figure = (label: string, value: string | null, note: string): StatProps => ({ label, value: signed(value), tone: 'auto', note })
  const items: StatProps[] = [
    { ...figure('买卖的影响', total.effect_cny, `${from ?? '—'} 至今 · 实际减去不动${paid ? '和分红' : ''}${estimated ? ' · 含估算' : ''}`), size: 'display' },
    figure('其中卖出', total.sells_effect_cny, `${sells} 笔，和一直拿着比`),
    figure('其中买入', total.buys_effect_cny, `${trades - sells} 笔，和留着现金比`),
    figure('实际', total.actual_cny, `不动 + 买卖的影响${paid ? ' + 分红' : ''}`),
    figure('不动', total.untouched_cny, '起点的股数一直拿着'),
    ...(paid ? [figure('分红', total.dividends_cny, '起点的股数应得的')] : []),
  ]
  return <StatStrip ariaLabel="买卖和不动的比较" items={items} />
}
