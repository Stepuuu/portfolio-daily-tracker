import { useEffect, useState } from 'react'
import { Button, DataTable, Panel, Select, cx, numeric, type Column } from '@/components/ui'
import { Sentence } from '@/components/trades/Sentence'
import {
  marksOld, partSum, partWord, purchaseText, ruleCell, saleEnded, saleParts, saleRows, saleWorking, statusWord, yourCell, type SalePart,
} from '@/features/trades/rule'
import { t, tc } from '@/lib/i18n'
import type { RuleCheckPayload, SaleRow } from '@/services/ruleCheck'
import { RowReasons } from '@/components/myRule/RowReasons'
import { Compared, Marks, OpenButton, Steps, StockCell, Working, rowDetail, rowName, useOpenRows, type Wanted } from './Working'

const FIRST = 20

interface SalesProps {
  data: RuleCheckPayload
  /** Only the rows of this part, which make up its figure; null: everything unlike the rule that the table above has not. */
  only: SalePart | null
  wanted?: Wanted | null
  onOnly: (part: SalePart | null) => void
}

/** Sales unlike the rule's, in the order they went apart; or the rows behind one figure. Without any it is not there. */
export function Sales({ data, only: chosen, wanted = null, onOnly }: SalesProps) {
  const { isOpen, toggle } = useOpenRows(wanted)
  const [all, setAll] = useState(false)
  // A wanted row may be beyond the first ones.
  useEffect(() => { if (wanted && data.rows.some(({ id }) => wanted.rows.includes(id))) setAll(true) }, [wanted])
  const parts = saleParts(data)
  // Another period may have no such row; and where nothing is unlike the rule, those in time are what there is to see.
  const only = chosen && parts.includes(chosen) ? chosen : !saleRows(data).length && parts.includes('on_time') ? 'on_time' : null
  const rows = saleRows(data, only)
  if (!rows.length) return null
  const more = rows.length - FIRST
  const account = data.accounts.length > 1 && data.account === null
  const old = marksOld(data)
  const columns: Column<SaleRow>[] = [
    {
      key: 'day', header: t('哪天起不一样'),
      render: (row) => <OpenButton id={row.id} open={isOpen(row.id)} onClick={() => toggle(row.id)} about={rowName(row, account)} className={numeric}>{row.day}</OpenButton>,
    },
    { key: 'name', header: t('股票'), render: (row) => <StockCell row={row} account={account} under={purchaseText(row)} /> },
    {
      key: 'status', header: <span className="sr-only">{t('哪里不一样')}</span>, label: t('哪里不一样'),
      render: (row) => <div className="flex max-w-[8.5rem] flex-col items-start gap-0.5 whitespace-normal py-1.5 min-[1400px]:max-w-none">{statusWord(row)}<Marks row={row} old={old} ended={saleEnded(row)} /></div>,
    },
    { key: 'rule', header: tc('rule', '规则'), render: (row) => <Steps lines={ruleCell(row)} /> },
    { key: 'own', header: tc('rule', '你'), render: (row) => <div className="max-w-[12.5rem] whitespace-normal min-[1400px]:max-w-none"><Steps lines={yourCell(row)} /></div> },
    { key: 'difference', header: t('比照做'), numeric: true, render: (row) => <Compared row={row} strong /> },
  ]
  return (
    <Panel
      padding="none" title={only ? t('卖出：{part}', { part: partWord(only) }) : t('和规则不一样的卖出')}
      actions={parts.length > 0 && (
        <Select
          size="sm" className="w-44" aria-label={t('看哪些卖出')} value={only ?? ''} onChange={(event) => onOnly((event.target.value || null) as SalePart | null)}
          options={[...(saleRows(data).length ? [{ value: '', label: t('不一样的都看') }] : []), ...parts.map((part) => ({ value: part, label: t('只看{part}', { part: partWord(part) }) }))]}
        />
      )}
    >
      {only && <div className="-mt-1 px-4 pb-3"><Sentence parts={partSum(data, only)} className="text-table text-fg-2" /></div>}
      <div className="border-t border-line">
        <DataTable
          caption={t('和规则不一样的卖出')} columns={columns} rows={rows} rowKey={(row) => row.id} onRowClick={(row) => toggle(row.id)} mobile="cards" limit={all ? undefined : FIRST}
          renderRowExtra={(row) => isOpen(row.id) && <Working lines={saleWorking(row, data.stocks.find(({ ticker }) => ticker === row.ticker))} ticker={row.ticker}><RowReasons data={data} row={row} /></Working>}
          card={(row) => (
            <div className={cx('flex flex-col gap-1', numeric)}>
              <div className="flex min-w-0 items-start justify-between gap-3 text-body">
                <OpenButton id={row.id} open={isOpen(row.id)} onClick={() => toggle(row.id)} about={rowDetail(row)} className="font-medium"><StockCell row={row} account={account} /></OpenButton>
                <span className="shrink-0"><Compared row={row} strong /></span>
              </div>
              <p className="text-table text-fg-2">{purchaseText(row)}</p>
              <div className="flex flex-wrap items-center gap-2 text-table text-fg">{row.day} {statusWord(row)}<Marks row={row} old={old} ended={saleEnded(row)} /></div>
              <dl className="grid grid-cols-[max-content_minmax(0,1fr)] gap-x-3 text-table text-fg-2">
                <CardLine who={tc('rule', '规则')} lines={ruleCell(row)} />
                <CardLine who={tc('rule', '你')} lines={yourCell(row)} />
              </dl>
            </div>
          )}
          footer={more > 0 ? <Button size="sm" variant="ghost" className="-ml-2" onClick={() => setAll(!all)}>{all ? t('收起') : t('再显示 {more} 笔', { more })}</Button> : undefined}
        />
      </div>
    </Panel>
  )
}

const CardLine = ({ who, lines }: { who: string; lines: string[] }) => <><dt className="text-fg-3">{who}</dt><dd>{lines.join(t('；'))}</dd></>
