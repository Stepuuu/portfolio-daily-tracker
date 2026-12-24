// 我的持仓 on 行情: the stocks held now with their live quotes, the largest rise first, one row per stock whichever
// accounts hold it. A row and its name open the stock's page; the star puts it on the watchlist. Data: `/api/today`,
// polled by the shell.
import { useMemo } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { BellPlus, Star, StarOff } from 'lucide-react'
import { Button, DataTable, EmptyState, LongValue, Panel, buttonClass, cx, numeric, useMediaQuery, type Column } from '@/components/ui'
import { UNAVAILABLE, fmtAmount, fmtPct, fmtQty, toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { changeAmount } from '@/features/market/watchlist'
import { fmtTickerPrice } from '@/features/market/format'
import { heldStocks, type HeldStock } from '@/features/market/holdings'
import { sharedQuotes } from '@/features/today/quoteStatus'
import { isMidday } from '@/features/market/watchlist'
import { signed } from '@/components/today/cells'
import { openNewAlert } from '@/components/alerts/alertDialogStore'
import { useTodayFeed } from '@/components/shell/useTodayFeed'
import { StockLink, stockHref } from '@/components/stock'
import { QuoteMeta } from './QuoteMeta'
import { errorText } from './hooks'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

export interface HoldingQuotesProps {
  today: string | null
  /** The listings on the watchlist, by identity; null while it is not known. */
  watched: Set<string> | null
  /** Why writes are refused, else undefined. */
  readOnly?: string
  onWatch: (stock: HeldStock) => void
  onUnwatch: (stock: HeldStock) => void
}

type Quoted = Parameters<typeof QuoteMeta>[0]['quote']
const quoteOf = (stock: HeldStock) => stock.row as unknown as Quoted
// exact-ok: a sort key only; the cells show the backend's strings.
const order = (value: string | null) => (value === null ? null : Number(value))

export function HoldingQuotes({ today, watched, readOnly, onWatch, onUnwatch }: HoldingQuotesProps) {
  const navigate = useNavigate()
  const feed = useTodayFeed()
  const stocks = useMemo(() => heldStocks(feed.data?.accounts), [feed.data])
  const several = (feed.data?.accounts.length ?? 0) > 1
  const phone = useMediaQuery('(max-width: 639px)')
  // What the quotes have in common stands once over the table; a row says only what is different about its own.
  const shared = useMemo(() => sharedQuotes(stocks.map((stock) => stock.row), (row) => isMidday(row.ticker, row.quote, feed.data?.session)), [stocks, feed.data])

  const price = (stock: HeldStock) => (stock.row.price === null
    ? <span className="text-fg-3" title={stock.row.quote.reason ?? undefined}>{UNAVAILABLE}</span>
    : fmtTickerPrice(stock.row.price, stock.ticker, stock.currency, { symbol: true, exact: true }))
  const pct = (stock: HeldStock) => signed(fmtPct(stock.row.change_pct, { signed: true, exact: true }), stock.row.change_pct, stock.row.quote.reason ?? undefined)
  const move = (stock: HeldStock) => {
    const value = changeAmount(quoteOf(stock))
    return signed(fmtTickerPrice(value, stock.ticker, stock.currency, { signed: true, exact: true }), value)
  }
  const amount = (value: string | null, stock: HeldStock) => {
    const shown = fmtAmount(value, stock.currency, { signed: true })
    return <span className={value === null ? 'text-fg-3' : pnlTextClass(toneOf(value))}><LongValue value={shown} /></span>
  }
  const meta = (stock: HeldStock) => {
    const accounts = several && <span className="truncate">{stock.accounts.join(t('、'))}</span>
    return shared.covers(stock.row)
      ? <span className={cx('flex flex-wrap items-center gap-x-1.5 text-caption text-fg-3', numeric)}>{stock.ticker}{accounts && <><span aria-hidden>·</span>{accounts}</>}</span>
      : <QuoteMeta ticker={stock.ticker} quote={quoteOf(stock)} today={today} extra={accounts} />
  }

  const columns: Column<HeldStock>[] = [
    { key: 'name', header: t('名称 / 代码'), label: t('名称'), render: (stock) => <StockLink ticker={stock.ticker} name={stock.name} sub={meta(stock)} />, sortValue: (stock) => stock.name },
    { key: 'price', header: t('现价'), numeric: true, render: price },
    { key: 'pct', header: t('涨跌幅'), numeric: true, render: pct, sortValue: (stock) => order(stock.row.change_pct) },
    { key: 'move', header: t('涨跌额'), numeric: true, hideUnder: 620, render: move },
    { key: 'quantity', header: t('数量'), numeric: true, hideUnder: 900, render: (stock) => fmtQty(stock.quantity) },
    { key: 'day', header: t('今日盈亏'), numeric: true, hideUnder: 700, render: (stock) => amount(stock.dayPnl, stock) },
    { key: 'total', header: t('持仓盈亏'), numeric: true, hideUnder: 820, render: (stock) => amount(stock.totalPnl, stock) },
    { key: 'weight', header: t('占比'), numeric: true, hideUnder: 560, render: (stock) => <span className={stock.weight === null ? 'text-fg-3' : undefined}>{fmtPct(stock.weight)}</span>, sortValue: (stock) => order(stock.weight) },
  ]

  const actions = (stock: HeldStock) => {
    const on = watched?.has(stock.key) ?? false
    return (
      <>
        <Button size="sm" variant="ghost" icon={BellPlus} disabledReason={readOnly} onClick={() => openNewAlert({ ticker: stock.ticker, name: stock.name })}>{t('设提醒')}</Button>
        <Button
          size="sm" variant="ghost" icon={on ? StarOff : Star} disabled={watched === null && !readOnly} disabledReason={readOnly} tipAlign="end"
          onClick={() => (on ? onUnwatch(stock) : onWatch(stock))}
        >
          {on ? t('移出自选') : t('加入自选')}
        </Button>
      </>
    )
  }

  if (feed.isError && !feed.data) {
    return (
      <Panel title={t('我的持仓')} padding="none">
        <p className="px-4 pb-3 text-table text-warn">
          {tx('持仓暂时读不到：{errorText}', { errorText: errorText(feed.error) })}
          <Button size="sm" variant="ghost" className="ml-2" onClick={() => void feed.refetch()}>{t('重试')}</Button>
        </p>
      </Panel>
    )
  }
  return (
    <Panel title={t('我的持仓')} padding="none" description={stocks.length ? (
      <span className={cx('flex flex-wrap gap-x-1.5', numeric)}>
        {[t('{count} 只', { count: stocks.length }), ...(shared.caption?.split(' · ') ?? [])].map((part, index, parts) => (
          <span key={part} className="whitespace-nowrap">{part}{index < parts.length - 1 && <span aria-hidden> ·</span>}</span>
        ))}
      </span>
    ) : undefined}>
      {!feed.isPending && stocks.length === 0 ? (
        <EmptyState
          inline className="px-4 pb-3" title={t('账本里还没有持仓。')}
          action={<Link to="/ledger/import" className={buttonClass({ size: 'sm' })}>{t('导入交割单')}</Link>}
        />
      ) : (
        <DataTable
          caption={t('我的持仓')}
          columns={columns}
          rows={stocks}
          rowKey={(stock) => stock.key}
          loading={feed.isPending}
          defaultSort={{ key: 'pct', direction: 'desc' }}
          onRowClick={(stock) => navigate(stockHref(stock.ticker))}
          // On a phone the same buttons are on the stock's page, one touch away.
          rowActions={phone ? undefined : actions}
          mobile="cards"
          card={(stock) => (
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <StockLink ticker={stock.ticker} name={stock.name} className="text-body" />
                {meta(stock)}
              </div>
              <div className={cx('shrink-0 text-right', numeric)}>
                <div className="text-body text-fg">{price(stock)}</div>
                <div className="text-table">{pct(stock)}</div>
              </div>
            </div>
          )}
        />
      )}
    </Panel>
  )
}
