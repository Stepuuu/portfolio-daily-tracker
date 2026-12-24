// 行情 (/market): the main indexes, the stocks held now with live quotes (the largest rise first), then the
// watchlist. Every name leads to the stock's page. Add by search (type 茅台 or 600519, pick or Enter on a row
// on screen: leaving the field never adds anything), notes edited in place, reorder with ↑ ↓ or look at the
// list by today's change, remove with 撤销 (back where it was on screen). An empty watchlist is one line with
// the search and the held stocks to add; nothing is added without a click. Polls like Today: every 5 s while a
// watched market trades, every 60 s otherwise; the quote age is the age of the last answer, not of a local
// edit. Data: /api/today, GET /api/watchlist, GET /api/quotes and /api/market/bars (indexes); writes are
// refused in the demo, with the reason.
import { useMemo, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { Badge, Button, InlineAlert, Page, Panel, SegmentedControl, cx, numeric, toast, useMediaQuery } from '@/components/ui'
import { fmtDate, fmtRelative, fmtTime } from '@/lib/format'
import { identityOf } from '@/lib/instrument'
import { connectionState } from '@/features/today/connection'
import { DISPLAY_ZONE, sourceLabel } from '@/features/today/session'
import { displayName, moveItem, restoreItem, ruleCounts, watchPollMs, type WatchlistItem, type WatchlistPayload } from '@/features/market/watchlist'
import { WATCH_ORDERS, heldStocks, orderWatchlist, type HeldStock, type WatchOrder } from '@/features/market/holdings'
import { TickerInput } from '@/components/inputs/TickerInput'
import { clearInstrumentCache } from '@/components/inputs/useInstrumentSearch'
import { useAppMode } from '@/components/shell/useAppMode'
import { useNow } from '@/components/shell/useNow'
import { useTodayFeed } from '@/components/shell/useTodayFeed'
import { HoldingQuotes } from '@/components/market/HoldingQuotes'
import { IndexStrip } from '@/components/market/IndexStrip'
import { WatchlistTable } from '@/components/market/WatchlistTable'
import { errorText, useAlertRules, useSession, useWatchlist } from '@/components/market/hooks'
import { addToWatchlist, removeFromWatchlist, updateWatchlistItem, WATCHLIST_KEY } from '@/services/watchlist'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

const QUOTES_KEY = [...WATCHLIST_KEY, 'quotes']

function Freshness({ payload, receivedAt, failed }: { payload: WatchlistPayload | undefined; receivedAt: number; failed: boolean }) {
  const now = useNow(1000)
  const session = useSession()
  if (!payload?.as_of) return null
  const state = connectionState({
    receivedAt: receivedAt || null, intervalMs: watchPollMs(payload.items.map((item) => item.ticker), session), failed, now,
  })
  const time = fmtTime(payload.as_of, { timeZone: DISPLAY_ZONE })
  if (state !== 'ok') {
    return <Badge tone="warn" title={t('显示的是 {time} 的行情', { time })}>{state === 'failed' ? t('连接中断') : t('行情未更新')} · {time}</Badge>
  }
  return <span className={numeric}>{sourceLabel(payload.source)} {fmtRelative(receivedAt || payload.as_of, now)}</span>
}

export default function Watchlist() {
  const client = useQueryClient()
  const { readOnlyReason } = useAppMode()
  const phone = useMediaQuery('(max-width: 639px)')
  const watch = useWatchlist(true)
  const rules = useAlertRules(false)
  const feed = useTodayFeed().data
  const [adding, setAdding] = useState('')
  const [order, setOrder] = useState<WatchOrder>('own')
  const [arranging, setArranging] = useState(false)
  const readOnly = readOnlyReason
  const data = watch.data
  const items = useMemo(() => data?.items ?? [], [data])
  const shown = useMemo(() => orderWatchlist(items, order), [items, order])
  const asOf = data?.as_of ?? feed?.as_of
  const today = asOf ? fmtDate(asOf, { timeZone: DISPLAY_ZONE }) : null
  // Unknown while the rules have not been read (or could not be): 不可用, never 0.
  const counts = rules.data ? ruleCounts(rules.data.items) : null
  const watched = useMemo(() => (data ? new Set(items.flatMap((item) => identityOf(item) ?? [])) : null), [data, items])
  const held = useMemo(() => heldStocks(feed?.accounts), [feed])

  const refresh = () => {
    clearInstrumentCache()
    return client.invalidateQueries({ queryKey: WATCHLIST_KEY })
  }
  /** A local change of the list; it keeps the time of the last answer, so the quote age stays true. */
  const setItems = (next: (items: WatchlistItem[]) => WatchlistItem[]) => {
    const received = client.getQueryState(QUOTES_KEY)?.dataUpdatedAt
    client.setQueryData<WatchlistPayload>(
      QUOTES_KEY,
      (old) => {
        if (!old) return old
        const items = next(old.items)
        return { ...old, items, count: items.length }
      },
      received ? { updatedAt: received } : undefined,
    )
  }

  const add = useMutation({
    mutationFn: (choice: { ticker: string; name?: string | null }) => addToWatchlist(choice.ticker),
    onSuccess: (item, choice) => {
      toast.success(t('已加入自选：{name}', { name: choice.name ?? item.name ?? item.ticker }))
      setAdding('')
      void refresh()
    },
    onError: (exc) => toast.warn(t('没有加入：{errorText}', { errorText: errorText(exc) })),
  })

  const move = useMutation({
    mutationFn: ({ ticker, order }: { ticker: string; order: number }) => updateWatchlistItem(ticker, { order }),
    onError: (exc) => {
      toast.warn(t('顺序没有保存：{errorText}', { errorText: errorText(exc) }))
      void refresh()
    },
  })

  const remove = useMutation({
    mutationFn: (item: WatchlistItem) => removeFromWatchlist(item.ticker),
    // Where it was on screen (after any move not yet polled back): that is where undo puts it.
    onMutate: (item) => {
      const position = Math.max(0, items.findIndex((entry) => entry.ticker === item.ticker))
      setItems((list) => list.filter((entry) => entry.ticker !== item.ticker))
      return { position }
    },
    onSuccess: (_result, item, context) => {
      clearInstrumentCache()
      const position = context?.position ?? item.order
      toast.info(t('已移出自选：{displayName}', { displayName: displayName(item) }), {
        action: {
          label: t('撤销'),
          onClick: () => {
            setItems((list) => restoreItem(list, { ...item, order: position }, position))
            void addToWatchlist(item.ticker, item.note)
              .then(() => updateWatchlistItem(item.ticker, { order: position }))
              .catch((exc) => toast.warn(t('撤销失败：{errorText}', { errorText: errorText(exc) })))
              .finally(() => void refresh())
          },
        },
      })
    },
    onError: (exc) => {
      toast.warn(t('没有移出：{errorText}', { errorText: errorText(exc) }))
      void refresh()
    },
  })

  const onMove = (ticker: string, delta: -1 | 1) => {
    const result = moveItem(items, ticker, delta)
    if (!result) return
    setItems(() => result.items)
    move.mutate({ ticker, order: result.order })
  }

  const onNote = async (ticker: string, note: string | null) => {
    try {
      const item = await updateWatchlistItem(ticker, { note })
      setItems((list) => list.map((entry) => (entry.ticker === ticker ? { ...entry, note: item.note } : entry)))
      toast.success(note ? t('备注已保存') : t('备注已清除'))
    } catch (exc) {
      toast.warn(t('备注没有保存：{errorText}', { errorText: errorText(exc) }))
      throw exc
    }
  }

  const unwatch = (stock: HeldStock) => {
    const item = items.find((entry) => identityOf(entry) === stock.key)
    if (item) remove.mutate(item)
  }

  const addField = readOnly ? (
    <Button size="sm" disabledReason={readOnly} tipAlign="end">{t('添加自选')}</Button>
  ) : (
    <TickerInput
      value={adding}
      onChange={setAdding}
      // Adding is a write: only a pick or Enter on a row on screen adds, never leaving the field.
      resolveOnBlur={false}
      onSelect={(choice) => {
        if (choice.in_watchlist) {
          toast.info(t('{name} 已在自选中', { name: choice.name ?? choice.ticker }))
          setAdding('')
          return
        }
        add.mutate({ ticker: choice.ticker!, name: choice.name })
      }}
      placeholder={t('添加自选：代码或名称')}
      aria-label={t('添加自选')}
      size="sm"
      disabled={add.isPending}
      className="w-full sm:w-64"
    />
  )
  const orderControl = items.length > 1 && (
    <SegmentedControl ariaLabel={t('自选的排列')} size="sm" value={order} onChange={(value) => setOrder(value as WatchOrder)} options={WATCH_ORDERS} />
  )
  const none = Boolean(data) && items.length === 0
  const suggested = held.filter((stock) => !watched?.has(stock.key))

  return (
    <Page>
      <h1 className="sr-only">{t('行情')}</h1>
      <IndexStrip />

      <HoldingQuotes
        today={today}
        watched={watched}
        readOnly={readOnly}
        onWatch={(stock) => add.mutate({ ticker: stock.ticker, name: stock.name })}
        onUnwatch={unwatch}
      />

      {watch.isError && !data && (
        <InlineAlert tone="warn" title={t('无法读取自选')} action={<Button size="sm" onClick={() => void watch.refetch()}>{t('重试')}</Button>}>
          {errorText(watch.error)}
        </InlineAlert>
      )}

      <Panel
        padding="none"
        title={t('自选')}
        description={data && !none ? (
          <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className={numeric}>{tx('{count} 只', { count: data.count })}</span>
            <Freshness payload={data} receivedAt={watch.dataUpdatedAt} failed={watch.isError} />
          </span>
        ) : undefined}
        actions={phone ? addField : <div className="flex flex-wrap items-center gap-3">{orderControl}{addField}</div>}
        className={cx(watch.isError && !data && 'hidden')}
      >
        {none ? (
          <div className="flex flex-col gap-3 px-4 pb-4">
            <p className="text-table text-fg-3">{tx('自选是空的：搜索一只加进来{countPart}。没买的也可以放，行情会自动刷新。', { countPart: suggested.length > 0 && !readOnly ? t('，或从持仓里挑') : '' })}</p>
            {suggested.length > 0 && (
              <ul aria-label={t('持仓中可以加入自选的')} className="flex flex-wrap gap-2">
                {suggested.map((stock) => (
                  <li key={stock.key}>
                    <Button
                      size="sm" icon={Plus} disabledReason={readOnly} disabled={add.isPending} aria-label={t('把 {name} 加入自选', { name: stock.name })}
                      onClick={() => add.mutate({ ticker: stock.ticker, name: stock.name })}
                    >
                      {stock.name}
                    </Button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        ) : (
          <>
            {phone && items.length > 0 && (
              <div className="flex flex-wrap items-center justify-between gap-2 px-4 pb-3">
                {orderControl}
                {!readOnly && (
                  <Button size="sm" variant="ghost" className="ml-auto" aria-pressed={arranging} onClick={() => setArranging((on) => !on)}>{arranging ? t('完成') : t('整理')}</Button>
                )}
              </div>
            )}
            <WatchlistTable
              items={shown}
              loading={watch.isPending}
              today={today}
              ruleCounts={counts}
              rulesState={{ loading: rules.isPending, error: rules.isError ? errorText(rules.error) : null }}
              readOnly={readOnly}
              movable={order === 'own'}
              arranging={arranging}
              onMove={onMove}
              onRemove={(item) => remove.mutate(item)}
              onNote={onNote}
              empty={null}
            />
          </>
        )}
      </Panel>
    </Page>
  )
}
