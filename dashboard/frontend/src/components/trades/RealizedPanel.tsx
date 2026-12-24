import { DataTable, EmptyState, LongValue, MethodNote, Panel, cx, numeric, type Column } from '@/components/ui'
import { CURRENCY_NAME, realizedRows, type RealizedRow } from '@/features/trades/model'
import { fmtAmount, fmtNumber, toneOf } from '@/lib/format'
import { t, tc } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'
import { pnlTextClass } from '@/lib/pnlColor'
import type { TradeSummaryPayload } from '@/services/trades'

function Amount({ value, currency, none, strong = false }: { value: string | null; currency: string; none: string; strong?: boolean }) {
  if (value === null) return <span className="text-fg-3">{none}</span>
  const shown = fmtAmount(value, currency, { signed: true })
  return <span className={cx(pnlTextClass(toneOf(shown.text)), strong && 'font-medium')}><LongValue value={shown} /></span>
}

const COLUMNS: Column<RealizedRow>[] = [
  { key: 'currency', header: t('币种'), render: (row) => CURRENCY_NAME[row.currency] ?? row.currency },
  { key: 'amount', header: t('已实现盈亏'), numeric: true, render: (row) => <Amount value={row.amount} currency={row.currency} none="" strong /> },
  { key: 'sells', header: tc('count', '卖出'), numeric: true, render: (row) => tc('sales', '{count} 笔', { count: row.sells }) },
  { key: 'wins', header: t('其中赚钱'), numeric: true, render: (row) => tc('sales', '{count} 笔', { count: row.wins }) },
  { key: 'gain', header: t('赚钱时平均'), numeric: true, render: (row) => <Amount value={row.avg_gain} currency={row.currency} none={tc('days', '没有')} /> },
  { key: 'loss', header: t('亏钱时平均'), numeric: true, render: (row) => <Amount value={row.avg_loss} currency={row.currency} none={tc('days', '没有')} /> },
  { key: 'payoff', header: t('盈亏比'), numeric: true, render: (row) => (row.payoff === null ? <span className="text-fg-3">—</span> : fmtNumber(row.payoff)) },
]

/** 已实现盈亏 of the ledger's sales, each currency on its own. */
export function RealizedPanel({ data }: { data: TradeSummaryPayload }) {
  const rows = realizedRows(data)
  return (
    <Panel
      padding="none"
      title={t('已实现盈亏')}
      description={t('账本里的卖出，各币种分开，不相加 · 不含分红和单独记录的费用')}
      actions={(
        <MethodNote align="end">
          <p>{t('每笔卖出：数量 ×（卖出价 − 卖出前的平均成本）− 这笔的手续费。')}</p>
          <p>{t('不含分红和单独记录的费用。账本之前从每日快照看出来的卖出没有确切的成交价，不算在这里，在下面的表里标为估算。')}</p>
          <p>{t('盈亏比：赚钱时平均赚的，除以亏钱时平均亏的。')}</p>
        </MethodNote>
      )}
    >
      {rows.length === 0
        ? <EmptyState inline className="px-4 pb-3" title={data.total.sells ? t('这段时间账本里没有卖出，只有从每日快照看出来的。') : t('这段时间没有卖出。')} />
        : (
          <div className="border-t border-line">
            <DataTable
              caption={t('已实现盈亏，按币种')} columns={COLUMNS} rows={rows} rowKey={(row) => row.currency} mobile="cards"
              card={(row) => (
                <div className={cx('flex flex-col gap-1', numeric)}>
                  <p className="flex items-baseline justify-between gap-3 text-body">
                    <span className="font-medium text-fg">{CURRENCY_NAME[row.currency] ?? row.currency}</span>
                    <Amount value={row.amount} currency={row.currency} none="" strong />
                  </p>
                  <p className="text-table text-fg-2">
                    {row.payoff === null ? t('卖出 {sells} 笔，其中 {wins} 笔赚钱', { sells: row.sells, wins: row.wins })
                      : t('卖出 {sells} 笔，其中 {wins} 笔赚钱，盈亏比 {ratio}', { sells: row.sells, wins: row.wins, ratio: fmtNumber(row.payoff) })}
                  </p>
                  <p className="flex flex-wrap gap-x-4 text-table text-fg-3">
                    {row.avg_gain !== null && <span>{tx('赚钱时平均 {amount}', { amount: <Amount value={row.avg_gain} currency={row.currency} none="" /> })}</span>}
                    {row.avg_loss !== null && <span>{tx('亏钱时平均 {amount}', { amount: <Amount value={row.avg_loss} currency={row.currency} none="" /> })}</span>}
                  </p>
                </div>
              )}
            />
          </div>
        )}
    </Panel>
  )
}
