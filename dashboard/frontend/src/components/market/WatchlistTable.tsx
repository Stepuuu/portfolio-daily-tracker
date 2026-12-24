// The watchlist table: 名称 / 代码 (with the quote's source, time and state), 现价, 涨跌幅, 涨跌额, 备注
// (edited in place), 提醒 (rules for the listing; 不可用 when the rules could not be read, never 0) and row
// actions (上移 · 下移 · 设提醒 · 移出). A row and its name open the stock's page. Phones get two-line rows
// like Today's holdings, with the actions while the list is being arranged. An unavailable quote reads 不可用
// with its reason, never 0.
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowDown, ArrowUp, BellPlus, X } from 'lucide-react'
import { Badge, Button, DataTable, IconButton, Input, cx, focusRing, numeric, useMediaQuery, type Column } from '@/components/ui'
import { fmtPct, UNAVAILABLE } from '@/lib/format'
import { changeAmount, displayName, hasPrice, ruleCountFor, type WatchlistItem } from '@/features/market/watchlist'
import { currencyOf, fmtTickerPrice } from '@/features/market/format'
import { signed } from '@/components/today/cells'
import { openNewAlert } from '@/components/alerts/alertDialogStore'
import { StockLink, stockHref } from '@/components/stock'
import { QuoteMeta } from './QuoteMeta'
import { t, tc } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

export interface WatchlistTableProps {
  items: WatchlistItem[]
  loading: boolean
  today: string | null
  /** Alert rules per listing identity; null while unknown (`rulesState` says why). */
  ruleCounts: Map<string, { total: number; enabled: number }> | null
  /** The rules request: still loading, or failed (with its message). */
  rulesState: { loading: boolean; error: string | null }
  /** Why writes are refused (demo, or the app mode is not known), else undefined. */
  readOnly?: string
  /** The rows stand in the person's own order, so 上移 and 下移 mean something. */
  movable: boolean
  /** Phones: the row buttons and the note fields are there (整理). */
  arranging: boolean
  onMove: (ticker: string, delta: -1 | 1) => void
  onRemove: (item: WatchlistItem) => void
  onNote: (ticker: string, note: string | null) => Promise<unknown>
  empty: ReactNode
}

function NoteCell({ item, readOnly, onSave }: { item: WatchlistItem; readOnly?: string; onSave: (note: string | null) => Promise<unknown> }) {
  const [editing, setEditing] = useState(false)
  const [text, setText] = useState(item.note ?? '')
  const [saving, setSaving] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  /** Back to the note's button once it is rendered again (after save or Esc). */
  const refocus = useRef(false)
  useEffect(() => {
    if (!editing) setText(item.note ?? '')
  }, [item.note, editing])
  useEffect(() => {
    if (editing) input.current?.focus()
    else if (refocus.current) {
      refocus.current = false
      trigger.current?.focus()
    }
  }, [editing])
  const stop = () => {
    refocus.current = true
    setEditing(false)
  }
  const finish = async (save: boolean) => {
    if (!editing || saving) return
    const next = text.trim() || null
    if (save && next !== (item.note ?? null)) {
      setSaving(true)
      try {
        await onSave(next)
      } catch {
        // The page shows the error; keep what was typed so nothing is lost.
        setSaving(false)
        return
      }
      setSaving(false)
    }
    stop()
  }
  if (readOnly) return <span className="block min-w-0 whitespace-normal text-fg-2">{item.note ?? ''}</span>
  if (editing) {
    return (
      <Input
        ref={input}
        size="sm"
        value={text}
        maxLength={200}
        aria-label={t('{displayName} 的备注', { displayName: displayName(item) })}
        placeholder={t('写点什么，回车保存')}
        disabled={saving}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event: KeyboardEvent<HTMLInputElement>) => {
          if (event.nativeEvent.isComposing) return
          if (event.key === 'Enter') {
            event.preventDefault()
            void finish(true)
          } else if (event.key === 'Escape') {
            event.preventDefault()
            event.stopPropagation()
            setText(item.note ?? '')
            stop()
          }
        }}
        onBlur={() => void finish(true)}
      />
    )
  }
  return (
    <button
      ref={trigger}
      type="button"
      onClick={() => setEditing(true)}
      aria-label={item.note ? t('修改备注：{note}', { note: item.note }) : t('给 {displayName} 添加备注', { displayName: displayName(item) })}
      className={cx('block w-full min-w-0 rounded-sm text-left hover:text-fg', item.note ? 'whitespace-normal text-fg-2' : 'text-fg-3 opacity-0 group-hover/row:opacity-100 focus-visible:opacity-100 coarse:opacity-100', focusRing)}
    >
      {item.note ?? t('添加备注')}
    </button>
  )
}

export function WatchlistTable({ items, loading, today, ruleCounts, rulesState, readOnly, movable, arranging, onMove, onRemove, onNote, empty }: WatchlistTableProps) {
  const navigate = useNavigate()
  const phone = useMediaQuery('(max-width: 639px)')
  const price = (item: WatchlistItem) => {
    const quote = item.quote
    if (!hasPrice(quote)) return <span className="text-fg-3" title={quote?.quote.reason ?? t('没有可用行情')}>{UNAVAILABLE}</span>
    const currency = quote.currency ?? currencyOf(item.ticker)
    return fmtTickerPrice(quote.price, item.ticker, currency, { symbol: true, exact: true })
  }
  const pct = (item: WatchlistItem) => {
    const value = hasPrice(item.quote) ? item.quote.change_pct : null
    return signed(fmtPct(value, { signed: true, exact: true }), value, item.quote?.quote.reason ?? undefined)
  }
  const amount = (item: WatchlistItem) => {
    const value = changeAmount(item.quote)
    return signed(fmtTickerPrice(value, item.ticker, item.quote?.currency ?? currencyOf(item.ticker), { signed: true, exact: true }), value)
  }
  const rules = (item: WatchlistItem) => ruleCountFor(ruleCounts, item)
  const rulesCell = (item: WatchlistItem) => {
    const count = rules(item)
    if (count === null) {
      return rulesState.loading
        ? <span className="text-fg-3" title={t('正在读取提醒规则')}>…</span>
        : <span className="text-fg-3" title={t('提醒规则暂时无法读取{errorPart}', { errorPart: rulesState.error ? t('：{error}', { error: rulesState.error }) : '' })}>{UNAVAILABLE}</span>
    }
    return <span className={count ? 'text-fg' : 'text-fg-3'} title={count ? t('{count} 条启用的提醒', { count }) : t('没有启用的提醒')}>{count}</span>
  }
  const name = (item: WatchlistItem) => (
    <StockLink
      ticker={item.ticker}
      name={displayName(item)}
      sub={<QuoteMeta ticker={item.ticker} quote={item.quote} today={today} extra={item.in_holdings && <Badge>{tc('badge', '持仓')}</Badge>} />}
    />
  )
  const position = (item: WatchlistItem) => items.findIndex((entry) => entry.ticker === item.ticker)

  const columns: Column<WatchlistItem>[] = [
    { key: 'name', header: t('名称 / 代码'), label: t('名称'), render: name },
    { key: 'price', header: t('现价'), numeric: true, render: price },
    { key: 'pct', header: t('涨跌幅'), numeric: true, render: pct },
    { key: 'amount', header: t('涨跌额'), numeric: true, hideBelow: 'md', render: amount },
    {
      key: 'note', header: t('备注'), wrap: true, hideBelow: 'md', width: '28%',
      render: (item) => <NoteCell item={item} readOnly={readOnly} onSave={(note) => onNote(item.ticker, note)} />,
    },
    {
      key: 'alerts', header: t('提醒'), numeric: true, hideBelow: 'sm',
      render: rulesCell,
    },
  ]

  const actions = (item: WatchlistItem) => {
    const index = position(item)
    const label = displayName(item)
    return (
      <>
        {movable && <IconButton icon={ArrowUp} size="sm" label={t('上移 {label}', { label })} disabled={index <= 0 && !readOnly} disabledReason={readOnly} onClick={() => onMove(item.ticker, -1)} />}
        {movable && <IconButton icon={ArrowDown} size="sm" label={t('下移 {label}', { label })} disabled={index >= items.length - 1 && !readOnly} disabledReason={readOnly} onClick={() => onMove(item.ticker, 1)} />}
        <Button size="sm" variant="ghost" icon={BellPlus} disabledReason={readOnly} onClick={() => openNewAlert({ ticker: item.ticker, name: label })}>{t('设提醒')}</Button>
        <IconButton icon={X} size="sm" label={t('移出 {label}', { label })} disabledReason={readOnly} tipAlign="end" onClick={() => onRemove(item)} />
      </>
    )
  }

  const card = (item: WatchlistItem) => (
    <div className="flex flex-col gap-1">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex min-w-0 items-center gap-2">
            <StockLink ticker={item.ticker} name={displayName(item)} className="text-body" />
            {item.in_holdings && <Badge>{tc('badge', '持仓')}</Badge>}
            {(rules(item) ?? 0) > 0 && <Badge>{tx('提醒 {rules}', { rules: rules(item) })}</Badge>}
            {rules(item) === null && !rulesState.loading && <Badge title={rulesState.error ?? undefined}>{tx('提醒 {UNAVAILABLE}', { UNAVAILABLE })}</Badge>}
          </div>
          <QuoteMeta ticker={item.ticker} quote={item.quote} today={today} />
        </div>
        <div className={cx('shrink-0 text-right text-body', numeric)}>
          <div>{price(item)}</div>
          <div className="text-table">{pct(item)} <span className="ml-1">{amount(item)}</span></div>
        </div>
      </div>
      {phone && arranging
        ? <div className="text-table"><NoteCell item={item} readOnly={readOnly} onSave={(note) => onNote(item.ticker, note)} /></div>
        : item.note && <p className="text-table text-fg-2">{item.note}</p>}
    </div>
  )

  return (
    <DataTable
      caption={t('自选')}
      columns={columns}
      rows={items}
      rowKey={(item) => item.ticker}
      loading={loading}
      mobile="cards"
      card={card}
      onRowClick={(item) => navigate(stockHref(item.ticker))}
      rowActions={phone && !arranging ? undefined : actions}
      empty={empty}
    />
  )
}
