import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Badge, Button, DataTable, LongValue, Panel, cx, numeric, useMediaQuery, type Column } from '@/components/ui'
import { averageText, everyEstimated, sellNames, tradePrice } from '@/features/trades/model'
import { UNAVAILABLE, fmtAmount, fmtLong, fmtQty, toneOf } from '@/lib/format'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'
import { pnlTextClass } from '@/lib/pnlColor'
import type { SellRow, TradeSummaryPayload } from '@/services/trades'
import { ReviewLink, reviewHref } from './ReviewLink'

/** Cards on a phone are taller than rows. */
const FIRST = { phone: 5, wide: 10 }

function Signed({ value, currency }: { value: string | null; currency: string }) {
  if (value === null) return <span className="text-fg-3">{UNAVAILABLE}</span>
  const shown = fmtAmount(value, currency, { signed: true })
  return <span className={pnlTextClass(toneOf(shown.text))}><LongValue value={shown} /></span>
}

const estimatedMark = <Badge tone="warn" title={t('从账本之前的每日快照看出来：按当日收盘价估算，没有手续费')}>{t('估算')}</Badge>

const columns = (name: (row: SellRow) => string, marked: boolean): Column<SellRow>[] => [
  {
    key: 'name', header: t('股票'), render: (row) => (
      <div className="flex min-w-0 max-w-[18rem] items-center gap-2">
        <ReviewLink ticker={row.ticker} name={name(row)} />
        {marked && row.estimated && estimatedMark}
      </div>
    ),
  },
  { key: 'date', header: t('卖出日期'), render: (row) => <span className={numeric}>{row.date}</span>, sortValue: (row) => row.date },
  { key: 'account', header: t('账户'), hideUnder: 1080, render: (row) => <span className="text-fg-2">{row.account}</span> },
  { key: 'quantity', header: t('数量'), numeric: true, hideUnder: 700, render: (row) => <LongValue value={fmtLong(row.quantity, fmtQty)} /> },
  { key: 'price', header: t('卖出价'), numeric: true, render: (row) => <LongValue value={tradePrice(row, row.currency, row.ticker)} /> },
  {
    key: 'cost', header: t('当时成本'), numeric: true, hideUnder: 760,
    render: (row) => (row.cost_price === null ? <span className="text-fg-3">{UNAVAILABLE}</span> : <LongValue value={averageText(row.cost_price, row.currency, row.ticker)} />),
  },
  {
    key: 'fee', header: t('费用'), numeric: true, hideUnder: 960,
    render: (row) => (row.fee === null ? <span className="text-fg-3">{t('没有记录')}</span> : <LongValue value={fmtLong(row.fee, (fee) => fmtAmount(fee, row.currency).text)} />),
  },
  { key: 'realized', header: t('已实现盈亏'), numeric: true, render: (row) => <Signed value={row.realized} currency={row.currency} /> },
  {
    key: 'effect', header: t('和拿着比（不算买回）'), label: t('和拿着比'), numeric: true, render: (row) => <Signed value={row.effect} currency="CNY" />,
    sortValue: (row) => (row.effect === null ? null : Number(row.effect)), // exact-ok: the order of the rows
  },
]

const dealt = (row: SellRow) => ({
  shares: <LongValue value={fmtLong(row.quantity, fmtQty)} />, price: <LongValue value={tradePrice(row, row.currency, row.ticker)} />,
})

/** Every sale of the period, newest first. */
export function SellsPanel({ data }: { data: TradeSummaryPayload }) {
  const navigate = useNavigate()
  const [all, setAll] = useState(false)
  const first = useMediaQuery('(max-width: 639px)') ? FIRST.phone : FIRST.wide
  const { sells } = data
  if (!sells.length) return null
  const name = sellNames(data)
  const every = everyEstimated(sells)
  const shown = all ? sells : sells.slice(0, first)
  const more = sells.length - first
  return (
    <Panel
      padding="none"
      title={t('每次卖出')}
      description={every
        ? t('「和拿着比」按人民币计：卖出后跌了是正的，涨了是负的，后来有没有买回不算在内；点一行看算上买回的结果。每一笔都从账本之前的每日快照看出来：按当日收盘价估算，没有手续费')
        : t('「和拿着比」按人民币计：卖出后跌了是正的，涨了是负的，后来有没有买回不算在内；点一行看算上买回的结果')}
    >
      <div className="border-t border-line">
        <DataTable
          caption={t('每次卖出')} columns={columns(name, !every)} rows={shown} rowKey={(row) => row.event_id ?? `${row.date}|${row.account}|${row.ticker}`}
          onRowClick={(row) => navigate(reviewHref(row.ticker))}
          mobile="cards"
          card={(row) => (
            <div className={cx('flex flex-col gap-1', numeric)}>
              <div className="flex min-w-0 items-center justify-between gap-3 text-body">
                <ReviewLink ticker={row.ticker} name={name(row)} />
                {!every && row.estimated && estimatedMark}
              </div>
              <p className="text-table text-fg-2">
                {row.cost_price === null ? tx('卖出 {shares} 股 @ {price}', dealt(row))
                  : tx('卖出 {shares} 股 @ {price}，成本 {cost}', { ...dealt(row), cost: <LongValue value={averageText(row.cost_price, row.currency, row.ticker)} /> })}
              </p>
              <dl className="grid grid-cols-2 gap-x-4 text-table">
                <div><dt className="text-caption text-fg-3">{t('已实现盈亏')}</dt><dd><Signed value={row.realized} currency={row.currency} /></dd></div>
                <div><dt className="text-caption text-fg-3">{t('和拿着比（不算买回）')}</dt><dd><Signed value={row.effect} currency="CNY" /></dd></div>
              </dl>
              <p className="text-caption text-fg-3">{row.date} · {row.account}</p>
            </div>
          )}
          footer={more > 0 ? (
            <Button size="sm" variant="ghost" className="-ml-2" onClick={() => setAll(!all)}>{all ? t('收起') : t('再显示 {more} 笔', { more })}</Button>
          ) : undefined}
        />
      </div>
    </Panel>
  )
}
