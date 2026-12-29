import { Button, DataTable, Panel, cx, numeric, type Column } from '@/components/ui'
import { askedText, heldRows, heldText, marksOld, passedText, purchaseText, saleWorking, soldSince } from '@/features/trades/rule'
import { fmtQty } from '@/lib/format'
import { t } from '@/lib/i18n'
import type { RuleCheckPayload, SaleRow } from '@/services/ruleCheck'
import { RowReasons, useQuietRows } from '@/components/myRule/RowReasons'
import { Compared, Marks, OpenButton, Steps, StockCell, Working, rowDetail, useOpenRows, type Wanted } from './Working'

const ROOM = 1080

/** What the rule asked to sell and he still holds. It says so and wishes nothing: the page never tells anybody to sell. */
export function StillHeld({ data, wanted = null, onAll }: { data: RuleCheckPayload; wanted?: Wanted | null; onAll: () => void }) {
  const { isOpen, toggle } = useOpenRows(wanted)
  const rests = useQuietRows(data)
  const rows = heldRows(data)
  const sold = soldSince(data)
  const { older } = data.counts
  if (!rows.length && !older) return null
  const account = data.accounts.length > 1 && data.account === null
  const old = marksOld(data)
  const why = (row: SaleRow) => row.rule.because.join(t('；'))
  const held = (row: SaleRow) => {
    const [all, booked] = heldText(row, sold.get(row.id))
    return <div className={cx(booked && 'whitespace-normal sm:py-1.5')}>{all}{booked && <span className="block text-caption text-fg-3">{booked}</span>}</div>
  }
  const columns: Column<SaleRow>[] = [
    {
      key: 'name', header: t('股票'), render: (row) => (
        <div className="flex flex-col items-start gap-0.5 py-1.5">
          <OpenButton id={row.id} open={isOpen(row.id)} onClick={() => toggle(row.id)} about={t('{quantity} 股', { quantity: fmtQty(row.shares.actual) })}><StockCell row={row} account={account} under={purchaseText(row)} /></OpenButton>
          <Marks row={row} old={old} quiet={rests(row.id)} />
        </div>
      ),
    },
    // On a narrower screen the reason stands under the day, so that the amount at the end stays in sight.
    { key: 'asked', header: t('规则要求卖'), hideUnder: ROOM, render: (row) => <span className={numeric}>{askedText(row)}</span> },
    { key: 'asked-why', header: t('规则要求卖'), wrap: true, onlyUnder: ROOM, render: (row) => <Steps lines={[askedText(row), why(row)]} /> },
    { key: 'why', header: t('为什么'), wrap: true, hideUnder: ROOM, render: (row) => <div className="py-1.5 text-fg-2">{why(row)}</div> },
    { key: 'passed', header: t('已经过了'), render: (row) => <span className={numeric}>{passedText(row, data.within)}</span> },
    { key: 'held', header: t('还拿着'), numeric: true, render: held },
    { key: 'difference', header: t('比照做'), numeric: true, render: (row) => <Compared row={row} strong /> },
  ]
  return (
    <Panel
      padding="none" title={t('规则要求卖、你还拿着的')}
      description={t('只是按规则核对出来的，不是让你现在卖。')}
    >
      {rows.length > 0 && (
        <div className="border-t border-line">
          <DataTable
            caption={t('规则要求卖、你还拿着的')} columns={columns} rows={rows} rowKey={(row) => row.id} onRowClick={(row) => toggle(row.id)} mobile="cards"
            renderRowExtra={(row) => isOpen(row.id) && <Working lines={saleWorking(row, data.stocks.find(({ ticker }) => ticker === row.ticker))} ticker={row.ticker}><RowReasons data={data} row={row} /></Working>}
            card={(row) => (
              <div className={cx('flex flex-col gap-1', numeric)}>
                <div className="flex min-w-0 items-start justify-between gap-3 text-body">
                  <OpenButton id={row.id} open={isOpen(row.id)} onClick={() => toggle(row.id)} about={rowDetail(row)} className="font-medium"><StockCell row={row} account={account} /></OpenButton>
                  <span className="shrink-0"><Compared row={row} strong /></span>
                </div>
                <p className="text-table text-fg-2">{purchaseText(row)}</p>
                <p className="text-table text-fg">{t('规则要求卖')} {askedText(row)}</p>
                <p className="text-table text-fg-2">{why(row)}</p>
                <p className="text-table text-fg-2">{row.status === 'missed' && `${t('已经过了')} `}{passedText(row, data.within)}</p>
                <div className="flex gap-1.5 text-table text-fg-2">{t('还拿着')} {held(row)}</div>
                <div className="flex flex-wrap gap-2 empty:hidden"><Marks row={row} old={old} quiet={rests(row.id)} /></div>
              </div>
            )}
          />
        </div>
      )}
      {older > 0 && (
        <p className="flex flex-wrap items-center gap-x-2 border-t border-line px-4 py-2 text-table text-fg-2">
          {t('还有 {older} 次更早买的，规则也要求卖，不在这段时间里。', { older })}
          <Button size="sm" variant="ghost" onClick={onAll}>{t('看全部')}</Button>
        </p>
      )}
    </Panel>
  )
}
