import { useEffect, useState } from 'react'
import { Button, DataTable, Panel, cx, numeric, type Column } from '@/components/ui'
import { buyEnded, buyWorking, marksOld, plainPrice, whyBought } from '@/features/trades/rule'
import { fmtQty } from '@/lib/format'
import { t, tc } from '@/lib/i18n'
import type { BuyRow, RuleCheckPayload } from '@/services/ruleCheck'
import { RowReasons } from '@/components/myRule/RowReasons'
import { Compared, Marks, OpenButton, StockCell, Working, rowDetail, rowName, useOpenRows, type Wanted } from './Working'

const FIRST = 20

/** Purchases the rule did not ask for, or asked for earlier. */
export function Purchases({ data, wanted = null }: { data: RuleCheckPayload; wanted?: Wanted | null }) {
  const { isOpen, toggle } = useOpenRows(wanted)
  const [all, setAll] = useState(false)
  // A wanted row may be beyond the first ones.
  useEffect(() => { if (wanted && data.bought.some(({ id }) => wanted.rows.includes(id))) setAll(true) }, [wanted])
  const { bought: rows } = data
  if (!rows.length || !data.purchases) return null
  const account = data.accounts.length > 1 && data.account === null
  const old = marksOld(data)
  const more = rows.length - FIRST
  // The amount the rows are compared with is a result here, not a difference of two sides.
  const amount = (row: BuyRow) => <Compared row={{ ...row, difference: row.result, difference_cny: row.result_cny }} strong />
  const paid = (row: BuyRow) => t('{quantity} 股 @ {price}', { quantity: fmtQty(row.quantity), price: plainPrice(row.price, row.currency).text })
  const columns: Column<BuyRow>[] = [
    { key: 'day', header: t('日期'), render: (row) => <OpenButton id={row.id} open={isOpen(row.id)} onClick={() => toggle(row.id)} about={rowName(row, account)} className={numeric}>{row.day}</OpenButton> },
    { key: 'name', header: t('股票'), render: (row) => <StockCell row={row} account={account} under /> },
    {
      key: 'why', header: t('哪里不一样'), wrap: true,
      render: (row) => <div className={cx('flex flex-wrap items-center gap-x-2 gap-y-1 py-1.5', numeric)}><span>{whyBought(row)}</span><Marks row={row} old={old} ended={buyEnded(row)} /></div>,
    },
    { key: 'bought', header: tc('rule', '买入'), numeric: true, render: paid },
    { key: 'difference', header: t('比照做'), numeric: true, render: amount },
  ]
  return (
    <Panel padding="none" title={t('和规则不一样的买入')}>
      <div className="border-t border-line">
        <DataTable
          caption={t('和规则不一样的买入')} columns={columns} rows={rows} rowKey={(row) => row.id} onRowClick={(row) => toggle(row.id)} mobile="cards" limit={all ? undefined : FIRST}
          renderRowExtra={(row) => isOpen(row.id) && <Working lines={buyWorking(row)} ticker={row.ticker}><RowReasons data={data} row={row} /></Working>}
          card={(row) => (
            <div className={cx('flex flex-col gap-1', numeric)}>
              <div className="flex min-w-0 items-start justify-between gap-3 text-body">
                <OpenButton id={row.id} open={isOpen(row.id)} onClick={() => toggle(row.id)} about={`${row.day}${t('，')}${rowDetail(row)}`} className="font-medium"><StockCell row={row} account={account} /></OpenButton>
                <span className="shrink-0">{amount(row)}</span>
              </div>
              <p className="text-table text-fg">{row.day} · {paid(row)}</p>
              <p className="text-table text-fg-2">{whyBought(row)}</p>
              <div className="flex flex-wrap gap-2 empty:hidden"><Marks row={row} old={old} ended={buyEnded(row)} /></div>
            </div>
          )}
          footer={more > 0 ? <Button size="sm" variant="ghost" className="-ml-2" onClick={() => setAll(!all)}>{all ? t('收起') : t('再显示 {more} 笔', { more })}</Button> : undefined}
        />
      </div>
    </Panel>
  )
}
