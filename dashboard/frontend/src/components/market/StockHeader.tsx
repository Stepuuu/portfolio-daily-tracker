// The top of the stock page: the name and code, the price with its change, the session's own prices, where the quote
// comes from and how fresh it is, and what can be done with the stock. On a phone the actions are a bar that stays at
// the bottom of the page. Writes are refused in the demo or an unknown mode, with the reason.
import { useEffect, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { BellPlus, ClipboardList, FlaskConical, MessageSquare, MoreHorizontal, Plus, Star, StarOff } from 'lucide-react'
import { Badge, Button, IconButton, Popover, Skeleton, cx, numeric, toast, useMediaQuery } from '@/components/ui'
import { UNAVAILABLE, fmtClose, fmtCompact, fmtNumber, fmtPct, toneOf } from '@/lib/format'
import { exchangeLabel } from '@/lib/instrument'
import { pnlTextClass } from '@/lib/pnlColor'
import { isSuspended } from '@/features/today/quoteStatus'
import { instrumentKind } from '@/features/today/rows'
import { changeAmount, hasPrice } from '@/features/market/watchlist'
import { currencyOf, fmtTickerPrice } from '@/features/market/format'
import { holdingLink, watchLink } from '@/features/backtest/model'
import { decMul } from '@/features/ledger/decimal'
import { assistantPrefillFor, useShell } from '@/components/shell/shellStore'
import { useAppMode } from '@/components/shell/useAppMode'
import { useWideNav } from '@/components/shell/useNavModel'
import { openNewAlert } from '@/components/alerts/alertDialogStore'
import { clearInstrumentCache } from '@/components/inputs/useInstrumentSearch'
import { WATCHLIST_KEY, addToWatchlist, removeFromWatchlist, updateWatchlistItem } from '@/services/watchlist'
import { QuoteMeta } from './QuoteMeta'
import { errorText } from './hooks'
import type { StockData } from './useStock'
import { language, t, tc } from '@/lib/i18n'

function Figure({ label, children }: { label: string; children: ReactNode }) {
  return (
    // One line each on a phone, where the chart should come soon.
    <div className="flex min-w-0 items-baseline gap-1.5 sm:block">
      <dt className="text-caption text-fg-3">{label}</dt>
      <dd className="truncate text-fg max-sm:text-caption sm:text-table">{children}</dd>
    </div>
  )
}

function Quote({ ticker, stock }: { ticker: string; stock: StockData }) {
  const { quote, object, date, index, close } = stock
  const { demo } = useAppMode()
  const currency = object?.currency ?? currencyOf(ticker)
  const change = changeAmount(object)
  const tone = pnlTextClass(toneOf(object?.change_pct))
  const suspended = isSuspended(object?.quote)
  const reason = quote.isError ? errorText(quote.error) : demo && !suspended ? t('演示数据里没有它的实时行情') : object?.quote.reason ?? t('没有取得行情')
  // Only what the source gives: a row of dashes says nothing.
  const session = ([[t('今开'), object?.open], [t('最高'), object?.high], [t('最低'), object?.low], [t('昨收'), object?.prev_close]] as const)
    .flatMap(([label, value]) => (value ? [{ label, text: fmtTickerPrice(value, ticker, currency, { exact: true }) }] : []))
  return (
    <section aria-label={tc('quote', '行情')} className="flex flex-wrap items-end justify-between gap-x-10 gap-y-3">
      <div className="min-w-0">
        {quote.isPending || (stock.closePending && !close) ? (
          <div role="status" aria-label={t('正在读取行情')} className="flex h-10 items-center"><Skeleton w={180} h={24} /></div>
        ) : hasPrice(object) ? (
          <p className={cx('flex flex-wrap items-baseline gap-x-3', numeric)}>
            <span className={cx('text-display', object.change_pct === null ? 'text-fg' : tone)}>{fmtTickerPrice(object.price, ticker, currency, { symbol: true, exact: true })}</span>
            <span className={cx('text-title', change === null ? 'text-fg-3' : tone)} title={change === null ? t('缺少昨收价，涨跌额不可用') : undefined}>
              {change === null ? UNAVAILABLE : fmtTickerPrice(change, ticker, currency, { signed: true, exact: true })}
            </span>
            <span className={cx('text-title', object.change_pct === null ? 'text-fg-3' : tone)}>{fmtPct(object.change_pct, { signed: true, exact: true })}</span>
          </p>
        ) : close ? (
          <p className={cx('flex flex-wrap items-baseline gap-x-3', numeric)}>
            <span className={cx('text-display', pnlTextClass(toneOf(close.changePct)))}>{index ? fmtNumber(close.price) : fmtClose(close.price, currency, instrumentKind(ticker)).text}</span>
            <span className={cx('text-title', close.changePct === null ? 'text-fg-3' : pnlTextClass(toneOf(close.changePct)))}>{fmtPct(close.changePct, { signed: true, exact: true })}</span>
          </p>
        ) : (
          <p className="text-page font-normal leading-10 text-fg-3">{UNAVAILABLE}</p>
        )}
        {!quote.isPending && (hasPrice(object) ? (
          <QuoteMeta ticker={ticker} quote={object} today={date} showTicker={false} className="mt-1" extra={suspended ? <Badge tone="warn">{t('停牌')}</Badge> : undefined} />
        ) : (
          <p className={cx('mt-1 flex flex-wrap items-center gap-x-1.5 gap-y-1 text-caption text-fg-3', numeric)}>
            {suspended && <Badge tone="warn">{t('停牌')}</Badge>}
            {close && <><span>{close.source}</span><Badge>{close.date} {close.provisional ? t('盘中') : t('收盘价')}</Badge></>}
            <span>{reason}{close ? t('，显示的是日线的价格') : ''}</span>
          </p>
        ))}
      </div>
      {hasPrice(object) && (
        <dl className={cx('flex flex-wrap gap-x-4 gap-y-1 sm:gap-x-8', numeric)}>
          {session.map(({ label, text }) => <Figure key={label} label={label}>{text}</Figure>)}
          {object.volume && <Figure label={index ? t('成交量') : t('成交量（股）')}>{fmtCompact(object.volume)}</Figure>}
        </dl>
      )}
    </section>
  )
}

/** Adds the stock to the watchlist, or takes it off (撤销 puts it back where it was). */
function useWatchToggle(ticker: string, label: string, watched: StockData['watched']) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async () => {
      if (watched) return { removed: (await removeFromWatchlist(watched.ticker)).item }
      return { added: await addToWatchlist(ticker) }
    },
    onSuccess: (result) => {
      clearInstrumentCache()
      void client.invalidateQueries({ queryKey: WATCHLIST_KEY })
      if (!('removed' in result) || !result.removed) {
        toast.success(t('已加入自选：{label}', { label }))
        return
      }
      const removed = result.removed
      toast.info(t('已移出自选：{label}', { label }), {
        action: {
          label: t('撤销'),
          onClick: () => {
            void addToWatchlist(removed.ticker, removed.note)
              .then(() => updateWatchlistItem(removed.ticker, { order: removed.order }))
              .then(() => client.invalidateQueries({ queryKey: WATCHLIST_KEY }), (exc) => toast.warn(t('撤销失败：{errorText}', { errorText: errorText(exc) })))
          },
        },
      })
    },
    onError: (exc) => toast.warn(errorText(exc)),
  })
}

/** The backtest form filled in for this stock: with the holding's cost as capital when it is held. */
export function backtestLink(ticker: string, held: StockData['held']): string {
  return held.length ? holdingLink(ticker, decMul(held[0].row.quantity, held[0].row.cost_price)) : watchLink(ticker)
}

/** The entry about this stock, in the only account that holds it. */
function entryDraft(ticker: string, label: string, held: StockData['held']) {
  return { ticker, name: label, currency: held[0]?.row.currency ?? currencyOf(ticker), account: held.length === 1 ? held[0].account : undefined }
}

/** While the page is open, every 记一笔 (the header's, the phone's bottom bar, N) is about its stock. */
function usePageEntry(ticker: string, label: string, stock: StockData) {
  const setPageEntry = useShell((state) => state.setPageEntry)
  const { index } = stock
  const { name, currency, account } = entryDraft(ticker, label, stock.held)
  useEffect(() => {
    if (index) return
    setPageEntry({ ticker, name, currency, account })
    return () => setPageEntry(null)
  }, [setPageEntry, index, ticker, name, currency, account])
}

/** What can be done with the stock: a row beside the name, on a phone a bar at the bottom. */
function useActions({ ticker, label, stock }: { ticker: string; label: string; stock: StockData }) {
  const navigate = useNavigate()
  const { readOnlyReason: reason } = useAppMode()
  const openEntry = useShell((state) => state.openEntry)
  const openAssistant = useShell((state) => state.openAssistant)
  const { held, watched, watch } = stock
  const toggle = useWatchToggle(ticker, label, watched)
  const account = held.length === 1 ? held[0].account : undefined
  return {
    reason, watched, watchPending: watch.isPending, toggling: toggle.isPending,
    entry: () => openEntry(entryDraft(ticker, label, held)),
    alert: () => openNewAlert({ ticker, name: label }),
    plan: () => navigate(`/plans?new=${encodeURIComponent(ticker)}${account ? `&account=${encodeURIComponent(account)}` : ''}`),
    backtest: () => navigate(backtestLink(ticker, held)),
    // A chat is a write (its history). Only the validated ticker: names come from providers and must not become the
    // person's own words.
    ask: () => openAssistant(assistantPrefillFor(ticker)),
    watch: () => toggle.mutate(),
  }
}
type Actions = ReturnType<typeof useActions>

function ActionRow({ actions, index }: { actions: Actions; index: boolean }) {
  const { reason, watched } = actions
  return (
    <div className="flex flex-wrap items-center gap-2">
      {!index && <Button variant="primary" icon={Plus} disabledReason={reason} onClick={actions.entry}>{t('记一笔')}</Button>}
      <Button icon={BellPlus} disabledReason={reason} onClick={actions.alert}>{t('设提醒')}</Button>
      {!index && <Button icon={ClipboardList} disabledReason={reason} onClick={actions.plan}>{t('建计划')}</Button>}
      {!index && <Button variant="ghost" icon={FlaskConical} onClick={actions.backtest}>{t('回测')}</Button>}
      <Button variant="ghost" icon={MessageSquare} disabledReason={reason} onClick={actions.ask}>{t('问助手')}</Button>
      <Button variant="ghost" icon={watched ? StarOff : Star} loading={actions.toggling} disabled={actions.watchPending} disabledReason={reason} tipAlign="end" onClick={actions.watch}>
        {watched ? t('移出自选') : t('加入自选')}
      </Button>
    </div>
  )
}

/** The phone's bar. The space at its right end is kept free for a button floating over the page. */
export function StockActionBar({ ticker, label, stock }: { ticker: string; label: string; stock: StockData }) {
  const actions = useActions({ ticker, label, stock })
  const { reason, watched } = actions
  const item = 'flex h-11 w-full items-center gap-2 rounded-md px-3 text-left text-body text-fg aria-disabled:text-fg-3'
  const more = [
    ...(stock.index ? [] : [{ label: t('回测'), icon: FlaskConical, run: actions.backtest, blocked: undefined as string | undefined }]),
    { label: t('问助手'), icon: MessageSquare, run: actions.ask, blocked: reason },
    { label: watched ? t('移出自选') : t('加入自选'), icon: watched ? StarOff : Star, run: actions.watch, blocked: reason },
  ]
  return (
    <div role="group" aria-label={t('操作')} className={cx('sticky bottom-0 z-10 -mx-4 -mb-4 flex items-center border-t border-line bg-surface py-2 pl-4 pr-24', language() === 'en' ? 'gap-1' : 'gap-2')}>
      {!stock.index && <Button size="sm" variant="primary" icon={Plus} disabledReason={reason} tipAlign="start" onClick={actions.entry}>{t('记一笔')}</Button>}
      <Button size="sm" disabledReason={reason} onClick={actions.alert}>{t('设提醒')}</Button>
      {!stock.index && <Button size="sm" disabledReason={reason} onClick={actions.plan}>{t('建计划')}</Button>}
      <Popover align="end" label={t('更多操作')} className="w-44 p-1" trigger={<IconButton icon={MoreHorizontal} size="sm" label={t('更多操作')} tipAlign="end" />}>
        {(close) => (
          <div className="flex flex-col">
            {more.map(({ label: text, icon: Icon, run, blocked }) => (
              <button
                key={text} type="button" aria-disabled={blocked ? true : undefined} className={item}
                onClick={() => {
                  if (blocked) {
                    toast.info(blocked)
                    return
                  }
                  close()
                  run()
                }}
              >
                <Icon size={16} aria-hidden className="shrink-0 text-fg-3" />
                {text}
              </button>
            ))}
          </div>
        )}
      </Popover>
    </div>
  )
}

export function StockHeader({ ticker, stock }: { ticker: string; stock: StockData }) {
  const phone = useMediaQuery('(max-width: 639px)')
  const wide = useWideNav() // then the header above the page shows the name
  const label = stock.name ?? ticker
  const actions = useActions({ ticker, label, stock })
  const exchange = exchangeLabel(ticker.split(':')[0])
  usePageEntry(ticker, label, stock)
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div className="min-w-0">
          <h1 className={wide ? 'sr-only' : 'text-page text-fg [overflow-wrap:anywhere]'}>{label}</h1>
          <p className={cx(!wide && 'mt-1', 'flex flex-wrap items-center gap-x-2 gap-y-1 text-table text-fg-3', numeric)}>
            <span>{[stock.name ? ticker : '', exchange, stock.index ? '' : currencyOf(ticker)].filter(Boolean).join(' · ')}</span>
            {stock.booked && <Link className="rounded-sm text-accent hover:underline" to={'/financials?ticker=' + encodeURIComponent(ticker)}>{t('财务报表')}</Link>}
            {stock.held.length > 0 && <Badge>{tc('badge', '持仓')}</Badge>}
            {stock.watched && <Badge>{t('自选')}</Badge>}
          </p>
        </div>
        {stock.desk && !phone && <ActionRow actions={actions} index={stock.index} />}
      </div>
      <Quote ticker={ticker} stock={stock} />
    </div>
  )
}
