import { useState } from 'react'
import { Badge, Button, DataTable, LongValue, cx, numeric, useWidth, type Column } from '@/components/ui'
import { averageText, everyEstimated, newestFirst, tradeNote, tradePrice } from '@/features/trades/model'
import { UNAVAILABLE, fmtAmount, fmtLong, fmtQty, longLine, toneOf, type Shown } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import type { ReviewTrade, TradeReviewPayload } from '@/services/trades'
import { t } from '@/lib/i18n'

const FIRST = 8
/** Beside the side column of a 1280 px screen the date goes under the trade, and the realised result has no room. */
const WIDE = 740

const quiet = (value: string) => <span className="text-fg-3">{value}</span>

function Signed({ value, currency, strong = false }: { value: string | null | undefined; currency: string; strong?: boolean }) {
  if (value === null || value === undefined) return quiet(UNAVAILABLE)
  const shown = fmtAmount(value, currency, { signed: true })
  return <span className={cx(pnlTextClass(toneOf(shown.text)), strong && 'font-medium')}><LongValue value={shown} /></span>
}

/** A part of a sale: the shares, and under them what that part brought. */
function PartOf({ shares, effect, currency }: { shares: Shown; effect: string; currency: string }) {
  return (
    <div className="py-1.5">
      <div><LongValue value={shares} /></div>
      <div className="text-caption"><Signed value={effect} currency={currency} /></div>
    </div>
  )
}

const dealt = (trade: ReviewTrade, currency: string, ticker: string) =>
  longLine((pick) => t('{pick} 股 @ {pick2}', { pick: pick(fmtLong(trade.quantity, fmtQty)), pick2: pick(tradePrice(trade, currency, ticker)) }))
const back = ({ bought_back: part }: ReviewTrade, currency: string, ticker: string) => part
  && longLine((pick) => t('{pick} 股 @ {pick2}', { pick: pick(fmtLong(part.quantity, fmtQty)), pick2: pick(averageText(part.price, currency, ticker)) }))
const left = ({ not_bought_back: part }: ReviewTrade) => part && longLine((pick) => t('{pick} 股', { pick: pick(fmtLong(part.quantity, fmtQty)) }))
const feeText = (fee: string, currency: string) => fmtLong(fee, (value) => fmtAmount(value, currency).text)

/** Every trade of the stock, newest first: a sale with the part bought back and the part that was not. */
export function TradeTable({ data }: { data: TradeReviewPayload }) {
  const [box, width] = useWidth()
  const [all, setAll] = useState(false)
  const { trades, currency, ticker } = data
  if (!trades.length) return null
  const rows = newestFirst(trades)
  const shown = all ? rows : rows.slice(0, FIRST)
  const more = rows.length - FIRST
  const sells = trades.some((trade) => trade.side === 'sell')
  /** The parts of a sale have columns of their own; the fee goes under the trade to make room for them. */
  const parts = sells && data.summary.actual_pnl !== null
  const narrow = parts && width > 0 && width < WIDE
  const accounts = new Set(trades.map((trade) => trade.account)).size > 1
  // Where each of them is an estimate the line over the table says it once.
  const every = everyEstimated(trades)
  const mark = (trade: ReviewTrade) => !every && trade.estimated && <Badge tone="warn" title={trade.estimated_reason ?? undefined}>{t('估算')}</Badge>
  const about = (trade: ReviewTrade, { date, fee }: { date: boolean; fee: boolean }) =>
    [date && trade.date, fee && trade.fee !== null && t('费用 {text}', { text: feeText(trade.fee, currency).text }), accounts && trade.account].filter(Boolean).join(' · ')
  const sale = (trade: ReviewTrade, cell: JSX.Element) => (trade.side === 'sell' ? cell : null)
  const effect = (trade: ReviewTrade) => sale(trade, <Signed value={trade.effect} currency={currency} strong />)
  const realized = (trade: ReviewTrade) => sale(trade, <Signed value={trade.realized} currency={currency} />)
  const part = (trade: ReviewTrade, shares: Shown | null, value: string | undefined) => (shares
    ? <PartOf shares={shares} effect={value!} currency={currency} />
    : trade.effect !== null && quiet('—'))

  const columns: Column<ReviewTrade>[] = [
    ...(narrow ? [] : [{ key: 'date', header: t('日期'), width: 104, render: (trade) => <span className={numeric}>{trade.date}</span> } satisfies Column<ReviewTrade>]),
    {
      key: 'trade', header: t('成交'), wrap: narrow, render: (trade) => {
        const under = about(trade, { date: narrow, fee: parts })
        return (
          <div className={cx(under && 'py-1.5', numeric)}>
            <div className="flex items-center gap-2 whitespace-nowrap">
              <span>
                <span className={trade.side === 'sell' ? 'font-medium text-fg' : 'text-fg-2'}>{trade.side === 'sell' ? t('卖出') : t('买入')}</span>
                {' '}<LongValue value={dealt(trade, currency, ticker)} />
              </span>
              {mark(trade)}
            </div>
            {under && <div className="text-caption text-fg-3">{under}</div>}
          </div>
        )
      },
    },
    ...(parts ? [
      { key: 'back', header: t('买回部分'), numeric: true, render: (trade) => part(trade, back(trade, currency, ticker), trade.bought_back?.effect) },
      { key: 'left', header: t('未买回部分'), numeric: true, render: (trade) => part(trade, left(trade), trade.not_bought_back?.effect) },
      { key: 'effect', header: t('卖出的影响（算上买回）'), label: t('卖出的影响'), numeric: true, render: effect },
    ] satisfies Column<ReviewTrade>[] : [
      { key: 'fee', header: t('费用'), numeric: true, render: (trade) => (trade.fee === null ? quiet(t('没有记录')) : <LongValue value={feeText(trade.fee, currency)} />) },
    ] satisfies Column<ReviewTrade>[]),
    ...(sells && !narrow ? [{ key: 'realized', header: t('已实现盈亏'), numeric: true, render: realized } satisfies Column<ReviewTrade>] : []),
  ]
  return (
    <section aria-label={t('每笔买卖')} ref={box} className="border-t border-line">
      <div className="flex flex-wrap items-baseline gap-x-3 px-4 pb-2 pt-3">
        <h3 className="text-table font-medium text-fg">{t('每笔买卖')}</h3>
        {(parts || every) && (
          <p className="text-caption text-fg-3">{[parts && t('买回部分按买回价比，未买回部分按最近收盘价比'), every && t('每一笔都按每日快照估算')].filter(Boolean).join(t('；'))}</p>
        )}
      </div>
      <div className="border-t border-line">
        <DataTable
          caption={t('每笔买卖')} columns={columns} rows={shown} mobile="cards"
          rowKey={(trade) => trade.event_id ?? `${trade.date}|${trade.account}|${trade.side}`}
          renderRowExtra={(trade) => tradeNote(trade) && (
            <span className={cx('text-caption', data.reason === null ? 'text-fg-3' : 'text-warn')}>{tradeNote(trade)}</span>
          )}
          card={(trade) => {
            const [again, still] = [back(trade, currency, ticker), left(trade)]
            return (
              <div className={cx('flex flex-col gap-1', numeric)}>
                <div className="flex items-center justify-between gap-3 text-body text-fg">
                  <span className={trade.side === 'sell' ? 'font-medium' : undefined}>
                    {trade.side === 'sell' ? t('卖出') : t('买入')} <LongValue value={dealt(trade, currency, ticker)} />
                  </span>
                  {mark(trade)}
                </div>
                {trade.side === 'sell' && (
                  <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-0.5 text-table">
                    {again && <><dt className="text-fg-2">{t('买回')}{' '}<LongValue value={again} /></dt><dd className="text-right"><Signed value={trade.bought_back!.effect} currency={currency} /></dd></>}
                    {still && <><dt className="text-fg-2">{t('未买回')}{' '}<LongValue value={still} /></dt><dd className="text-right"><Signed value={trade.not_bought_back!.effect} currency={currency} /></dd></>}
                    {parts && <><dt className="text-fg-2">{t('卖出的影响（算上买回）')}</dt><dd className="text-right">{effect(trade)}</dd></>}
                    <dt className="text-fg-2">{t('已实现盈亏')}</dt><dd className="text-right">{realized(trade)}</dd>
                  </dl>
                )}
                <p className="text-caption text-fg-3">{about(trade, { date: true, fee: true })}</p>
              </div>
            )
          }}
          footer={more > 0 ? (
            <Button size="sm" variant="ghost" className="-ml-2" onClick={() => setAll(!all)}>{all ? t('收起') : t('再显示 {more} 笔', { more })}</Button>
          ) : undefined}
        />
      </div>
    </section>
  )
}
