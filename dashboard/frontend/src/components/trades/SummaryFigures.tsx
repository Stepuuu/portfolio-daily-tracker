import { StatStrip, type StatProps } from '@/components/ui'
import { decSign } from '@/features/ledger/decimal'
import { countedTrades } from '@/features/trades/model'
import { fmtAmount } from '@/lib/format'
import { t, tc } from '@/lib/i18n'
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
    {
      ...figure(t('买卖的影响'), total.effect_cny, [
        t('{from} 至今', { from: from ?? '—' }), paid ? t('实际减去不动和分红') : t('实际减去不动'), estimated && t('含估算'),
      ].filter(Boolean).join(' · ')),
      size: 'display',
    },
    figure(t('其中卖出'), total.sells_effect_cny, t('{count} 笔，和一直拿着比', { count: sells })),
    figure(t('其中买入'), total.buys_effect_cny, t('{count} 笔，和留着现金比', { count: trades - sells })),
    figure(t('实际'), total.actual_cny, paid ? t('不动 + 买卖的影响 + 分红') : t('不动 + 买卖的影响')),
    figure(t('不动'), total.untouched_cny, t('起点的股数一直拿着')),
    ...(paid ? [figure(tc('figure', '分红'), total.dividends_cny, t('起点的股数应得的'))] : []),
  ]
  return <StatStrip ariaLabel={t('买卖和不动的比较')} items={items} />
}
