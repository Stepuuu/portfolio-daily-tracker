import { useState } from 'react'
import { Button, DataTable, Panel, cx, numeric, type Column } from '@/components/ui'
import { changeText, notBoughtSale, plainPrice } from '@/features/trades/rule'
import { toneOf } from '@/lib/format'
import { t, tc } from '@/lib/i18n'
import { pnlTextClass } from '@/lib/pnlColor'
import type { NotBoughtRow, RuleCheckPayload } from '@/services/ruleCheck'
import { StockCell } from './Working'

const FIRST = 10

/** Purchases the rule asked for and he did not make: a percentage, never an amount, because nobody knows how many shares. Closed at first. */
export function NotBought({ data }: { data: RuleCheckPayload }) {
  const [open, setOpen] = useState(false)
  const [all, setAll] = useState(false)
  const { not_bought: rows, counts: { not_bought: count } } = data
  if (!rows.length) return null
  const account = data.accounts.length > 1 && data.account === null
  const more = rows.length - FIRST
  const bought = (row: NotBoughtRow) => `${row.day} @ ${plainPrice(row.price, row.currency).text}`
  const change = (row: NotBoughtRow) => <span className={pnlTextClass(toneOf(row.change_pct))}>{changeText(row)}</span>
  const columns: Column<NotBoughtRow>[] = [
    { key: 'signal', header: t('条件成立那天'), render: (row) => <span className={numeric} title={row.because.join(t('；'))}>{row.signal}</span> },
    { key: 'name', header: t('股票'), render: (row) => <StockCell row={row} account={account} under /> },
    { key: 'bought', header: t('规则买入'), render: (row) => <span className={numeric}>{bought(row)}</span> },
    { key: 'sold', header: t('规则卖出'), render: (row) => <span className={numeric}>{notBoughtSale(row)}</span> },
    { key: 'change', header: tc('rule', '涨跌'), numeric: true, render: change },
  ]
  return (
    <Panel
      padding="none" title={t('规则要求买、你没买的')} fold={{ open, onToggle: () => setOpen(!open), summary: t('有 {count} 次', { count }) }}
      description={t('没有真实金额，不算进合计。只看你买过的股票。')}
    >
      <div className="border-t border-line">
        <DataTable
          caption={t('规则要求买、你没买的')} columns={columns} rows={rows} rowKey={(row) => row.id} mobile="cards" limit={all ? undefined : FIRST}
          card={(row) => (
            <div className={cx('flex flex-col gap-1', numeric)}>
              <div className="flex min-w-0 items-start justify-between gap-3 text-body"><span className="font-medium"><StockCell row={row} account={account} /></span>{change(row)}</div>
              <p className="text-table text-fg-2">{t('{day} 条件成立', { day: row.signal })}</p>
              <p className="text-table text-fg-2">{t('规则买入')} {bought(row)}</p>
              <p className="text-table text-fg-2">{t('规则卖出')} {notBoughtSale(row)}</p>
            </div>
          )}
          footer={more > 0 || count > rows.length ? (
            <div className="flex flex-wrap items-center gap-x-3">
              {more > 0 && <Button size="sm" variant="ghost" className="-ml-2" onClick={() => setAll(!all)}>{all ? t('收起') : t('再显示 {more} 次', { more })}</Button>}
              {count > rows.length && <span className="text-fg-3">{t('只列出最近的 {shown} 次，一共 {count} 次。', { shown: rows.length, count })}</span>}
            </div>
          ) : undefined}
        />
      </div>
    </Panel>
  )
}
