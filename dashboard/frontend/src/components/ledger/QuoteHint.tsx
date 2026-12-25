// The quote under 标的 once the ticker is known: 现价 … · 昨收 … · 来源 时间, with [按现价] / [按昨收] to fill
// the price; after the close, the verified close of the entry's own day fills as [按收盘价]; in the midday break its last
// price is still 现价. Only a fresh price can
// be used; a stale, unknown-time or missing quote is labelled as such and offers nothing to fill. A previous close that is itself not verified fills as 估算 and says so. What fills
// the field carries its origin (`PriceFill`) until the price is edited. The fill price on the broker's
// confirmation is what counts.
import { Badge, Button, cx, numeric } from '@/components/ui'
import { fmtPrice } from '@/lib/format'
import { quoteLine } from '@/features/today/quoteStatus'
import { storedSource } from '@/features/today/session'
import type { QuoteObject } from '@/features/today/types'
import { instrumentKind } from '@/features/today/rows'
import { useMidday } from '@/components/market/hooks'
import type { PriceFill } from '@/features/ledger/entry'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

/** Quote statuses whose price can fill the field. */
const FRESH = new Set(['live', 'delayed'])
/** Statuses whose previous close can fill the field. */
const CLOSE_OK = new Set(['live', 'delayed', 'closed', 'prev_close'])
/** Statuses under which the previous close is verified (anything else fills it as 估算). */
const CLOSE_VERIFIED = new Set(['live', 'delayed', 'closed'])

export interface QuoteHintProps {
  ticker: string
  currency: string
  quote: QuoteObject | undefined
  loading?: boolean
  failed?: boolean
  today: string | null
  /** The entry's date: a close can only fill a trade of its own session. */
  date?: string
  /** Fill the price; `fill` says where it came from. */
  onPrice?: (price: string, fill: PriceFill) => void
  className?: string
}

export function QuoteHint({ ticker, currency, quote, loading = false, failed = false, today, date, onPrice, className }: QuoteHintProps) {
  const kind = instrumentKind(ticker)
  const midday = useMidday(ticker, quote?.quote)
  if (loading && !quote) return <p className={cx('text-table text-fg-3', className)}>{t('正在读取行情…')}</p>
  if (failed || !quote) return <p className={cx('text-table text-fg-3', className)}>{t('行情暂时不可用，请按成交回报填写价格')}</p>
  const status = quote.quote.status
  const line = quoteLine(quote.quote, today, quote.estimated, quote.estimated_reason, midday)
  const price = quote.price && status !== 'unavailable' ? quote.price : null
  // The last price of the entry's own day: its close, or at midday the price it stands at.
  const own = Boolean(price && status === 'closed' && !quote.estimated && quote.quote.session_date && quote.quote.session_date === date)
  const fresh = Boolean(price && FRESH.has(status) && !quote.estimated) || (own && midday)
  const closing = own && !midday
  const close = quote.prev_close && CLOSE_OK.has(status) ? quote.prev_close : null
  const closeEstimated = Boolean(close) && (quote.estimated || !CLOSE_VERIFIED.has(status))
  const fill = (basis: PriceFill['basis'], value: string, estimated: boolean): PriceFill => ({
    ticker, basis, value, source: storedSource(quote.quote.source) || null, time: quote.quote.quote_time, estimated,
  })
  return (
    <div className={cx('flex flex-wrap items-center gap-x-2 gap-y-1 text-table text-fg-2', className)}>
      {price || close ? (
        <span className={numeric}>
          {price && <>{status === 'closed' && !midday ? t('收盘价') : t('现价')} {fmtPrice(price, currency, kind, { exact: true })}</>}
          {price && close && ' · '}
          {close && <>{tx('昨收 {close}', { close: fmtPrice(close, currency, kind, { exact: true }) })}</>}
          {line.meta && <span className="text-fg-3"> · {line.meta}</span>}
        </span>
      ) : (
        <span>{tx('行情不可用{reasonPart}', { reasonPart: quote.quote.reason ? t('（{reason}）', { reason: quote.quote.reason }) : '' })}</span>
      )}
      {line.chip && status !== 'unavailable' && <Badge tone={line.chip.tone} title={line.chip.title}>{line.chip.label}</Badge>}
      {onPrice && fresh && (
        <Button size="sm" variant="ghost" className="-my-1 text-accent hover:text-accent" onClick={() => onPrice(price!, fill('price', price!, false))}>{t('按现价')}</Button>
      )}
      {onPrice && closing && (
        <Button size="sm" variant="ghost" className="-my-1 text-accent hover:text-accent" onClick={() => onPrice(price!, fill('close', price!, false))}>{t('按收盘价')}</Button>
      )}
      {onPrice && close && (
        <Button
          size="sm"
          variant="ghost"
          className="-my-1 text-accent hover:text-accent"
          title={closeEstimated ? t('昨收价未经核实，填入后标为估算') : undefined}
          onClick={() => onPrice(close, fill('prev_close', close, closeEstimated))}
        >
          {tx('按昨收{closeEstimatedPart}', { closeEstimatedPart: closeEstimated ? t('（估算）') : '' })}
        </Button>
      )}
      <span className="text-fg-3">{t('成交价以成交回报为准')}</span>
    </div>
  )
}
