// 流水: every confirmed event, newest first, with filters (kept in the address), where each came from, and per row
// 更正 (a corrected copy replaces it) and 冲销; both are previewed and confirmed like any entry, and history is
// never deleted. Filtered by an account, a transfer shows that account's side and a reversal of its events is
// listed; the order applies to the whole list before a page of it is shown. Consecutive valuations of an account's
// funds are one line that opens. What an event did to the cash is worked out (two places, the exact value one tap
// away); prices, fees and amounts as booked keep the ledger's digits, and one that was not typed carries its mark.
import { useMemo, useState, type ReactNode } from 'react'
import { ArrowDown, ArrowUp, ChevronRight, MoreHorizontal, PencilLine, Undo2 } from 'lucide-react'
import {
  Badge, Button, DataTable, EmptyState, IconButton, LongValue, MethodNote, Panel, Popover, cx, focusRing, numeric, useMediaQuery, type Column,
} from '@/components/ui'
import { fmtAmount, fmtLong, fmtMoney, fmtPrice, fmtQty, UNAVAILABLE, type Shown } from '@/lib/format'
import { instrumentKind } from '@/features/today/rows'
import { canCorrect } from '@/features/ledger/correction'
import { cardLine, eventCash, feeEstimated, FEE_MARK, markText, markWarns, noteMarks, noteText, reversedIds, sortEvents, sourceLabel } from '@/features/ledger/events'
import {
  ALL, NO_FILTER, filterCount, filterEvents, ledgerLines, ledgerTotals, type LedgerLine, type LedgerTotal,
} from '@/features/ledger/filters'
import { decSign } from '@/features/ledger/decimal'
import { kindLabel } from '@/features/ledger/kinds'
import type { LedgerEvent } from '@/features/ledger/types'
import { StockLink } from '@/components/stock'
import { EventFilters } from './EventFilters'
import { useEventFilter } from './useEventFilter'
import { t, tc } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

const PAGE = 200

/** The source without its detail, which the pointer still shows: CSV（csv-fills） is CSV. */
const withoutDetail = (text: string) => text.replace(/（[^）]*）$| \([^)]*\)$/, '')

const shortCard = (line: Shown): Shown => ({ ...line, text: withoutDetail(line.text) })

/** Money as booked, in a column that mixes currencies: every currency by its symbol, CNY included; every digit kept. */
function cash(amount: string | null | undefined, currency: string | null | undefined, signed = false) {
  if (amount === null || amount === undefined) return ''
  return <LongValue value={fmtLong(amount, (value) => fmtMoney(value, currency || 'CNY', { signed, exact: true }))} />
}

const quantity = (value: string | undefined) => <LongValue value={fmtLong(value, fmtQty)} />

/** The widths from which 数量 and 价格, and 类型 and 来源, have a column each; under them they share one. */
const APART = 1040
const SOURCE_APART = 1130

function Kind({ line, reversed }: { line: LedgerLine; reversed: boolean }) {
  if (line.type === 'fold') return <>{kindLabel('fund_value')}</>
  return (
    <span className={cx('inline-flex items-center gap-1.5', line.part && 'pl-5 text-fg-3')}>
      {kindLabel(line.event.kind)}
      {reversed && <Badge>{t('已冲销')}</Badge>}
    </span>
  )
}

function Source({ line, className }: { line: LedgerLine; className?: string }) {
  const source = sourceLabel((line.type === 'fold' ? line.events[0] : line.event).source)
  return <span title={source} className={cx('block max-w-20 truncate', className)}>{withoutDetail(source)}</span>
}

function Quantity({ line }: { line: LedgerLine }) {
  if (line.type === 'fold') return null
  const e = line.event
  return e.kind === 'split' ? <>×{quantity(e.ratio)}</> : e.quantity ? quantity(e.quantity) : null
}

function Price({ line }: { line: LedgerLine }) {
  const e = line.type === 'event' ? line.event : null
  return e?.price
    ? <LongValue value={fmtLong(e.price, (value) => fmtPrice(value, e.currency ?? 'CNY', instrumentKind(e.ticker), { symbol: true, exact: true }))} />
    : null
}

function Subject({ event, names, lookup, code = true }: { event: LedgerEvent; names: Record<string, string>; lookup: Map<string, LedgerEvent>; /** The code after a name. */ code?: boolean }) {
  if (event.kind === 'reverse') {
    const target = event.target_id ? lookup.get(event.target_id) : undefined
    return <span className="text-fg-2">{target ? `${target.date} ${kindLabel(target.kind)} ${target.ticker ?? ''}` : t('一笔记录')}</span>
  }
  if (event.kind === 'opening') return <span className="text-fg-2">{tx('{count} 项持仓', { count: event.positions?.length ?? 0 })}</span>
  if (event.kind === 'fx') return <span className="text-fg-2">{event.currency} → {event.to_currency}</span>
  if (event.kind === 'transfer') return <span className="text-fg-2">{event.account} → {event.to_account}</span>
  if (event.kind.startsWith('fund_')) return <span className="text-fg-2">{t('基金合计')}</span>
  if (!event.ticker) return <span className="text-fg-3">{t('现金')}</span>
  const name = event.name ?? names[event.ticker]
  const named = Boolean(name) && name !== event.ticker
  return (
    <span className="flex min-w-0 items-baseline gap-1.5">
      <StockLink ticker={event.ticker} name={named ? name : event.ticker} className="font-normal" />
      {named && code && <span className="shrink-0 text-caption text-fg-3">{event.ticker}</span>}
    </span>
  )
}

/** Longer than fits on the line under a name: 272 px, a Chinese character 12 of them and any other about 7. */
const isLong = (text: string) => text.replace(/[^\u2e80-\uffff]/g, '').length * 5 + text.length * 7 > 272

/** The note and its booking marks on one quiet line; a long one opens under the row. */
function NoteLine({ event, open, onToggle }: { event: LedgerEvent; open: boolean; onToggle: () => void }) {
  if (event.kind === 'reverse') return null
  // The estimated fee is marked in its own column.
  const text = [noteText(event.note), ...noteMarks(event.note).filter((mark) => !mark.startsWith(FEE_MARK)).map(markText)].filter(Boolean).join(' · ')
  if (!text) return null
  if (!isLong(text)) return <span title={text} className="block truncate text-caption text-fg-3">{text}</span>
  return (
    <button
      type="button"
      aria-expanded={open}
      title={open ? t('收起备注') : text}
      onClick={onToggle}
      className={cx('flex min-w-0 max-w-full items-center gap-0.5 rounded-sm text-left text-caption text-fg-3 hover:text-fg-2 coarse:min-h-8', focusRing)}
    >
      <span className="min-w-0 truncate">{text}</span>
      <ChevronRight size={12} aria-hidden className={cx('shrink-0 transition-transform duration-[120ms]', open && 'rotate-90')} />
    </button>
  )
}

/** The whole note, with its marks apart. */
function FullNote({ event }: { event: LedgerEvent }) {
  const text = noteText(event.note)
  return (
    <div className="flex flex-wrap items-center gap-1.5 text-fg-2">
      {text && <p className="min-w-0 whitespace-pre-line [overflow-wrap:anywhere]">{text}</p>}
      {noteMarks(event.note).map((mark) => <Badge key={mark} tone={markWarns(mark) ? 'warn' : 'neutral'}>{markText(mark)}</Badge>)}
    </div>
  )
}

const CASH_KINDS = new Set(['buy', 'sell', 'deposit', 'withdrawal', 'dividend', 'fee', 'interest', 'transfer', 'fx', 'fund_buy', 'fund_sell'])
/** Kinds whose cash is worked out from price, quantity and fee; the others are amounts as booked. */
const WORKED_OUT = new Set(['buy', 'sell', 'fund_buy', 'fund_sell'])

/** Two amounts of one line, under each other so that the column stays as narrow as one amount. */
const Pair = ({ from, to }: { from: ReactNode; to: ReactNode }) => (
  <span className="inline-flex flex-col items-end py-1"><span>{from}</span><span>→ {to}</span></span>
)

/** The cash effect seen from `side` (the filtered account); 不可用 when a cash event lacks its figures. */
function Amount({ event, side }: { event: LedgerEvent; side: string | null }) {
  const effect = eventCash(event, side)
  if (event.kind === 'fund_value') return <span className="text-fg-2">{tx('估值 {cash}', { cash: cash(event.amount, 'CNY') })}</span>
  if (effect.amount === null) return CASH_KINDS.has(event.kind) ? <span className="text-fg-3">{UNAVAILABLE}</span> : null
  const main = WORKED_OUT.has(event.kind)
    ? <LongValue value={fmtAmount(effect.amount, effect.currency ?? 'CNY', { signed: true })} />
    : cash(effect.amount, effect.currency, true)
  if (!effect.received) return <>{main}</>
  return <Pair from={main} to={cash(effect.received.amount, effect.received.currency, true)} />
}

type Fold = Extract<LedgerLine, { type: 'fold' }>

/** "2026-11-03 至 2026-12-22": the days of a folded run, whatever the order shown. */
function foldDays(fold: Fold): string {
  const [first, last] = foldEnds(fold)
  return t('{first} 至 {last}', { first, last })
}

/** The earliest and the latest day of a folded run. */
function foldEnds({ events }: Fold): [string, string] {
  const [first, last] = [events[0].date, events[events.length - 1].date]
  return first <= last ? [first, last] : [last, first]
}

function FoldButton({ fold, onToggle }: { fold: Fold; onToggle: () => void }) {
  return (
    <button
      type="button"
      aria-expanded={fold.open}
      onClick={onToggle}
      className={cx('-ml-1 inline-flex items-center gap-1 rounded-sm px-1 text-fg-2 hover:text-fg coarse:min-h-11', focusRing)}
    >
      <ChevronRight size={14} aria-hidden className={cx('shrink-0 text-fg-3 transition-transform duration-[120ms]', fold.open && 'rotate-90')} />
      {tx('连续 {count} 次更新', { count: fold.events.length })}
    </button>
  )
}

/** From the oldest valuation of the run to the newest. */
function FoldAmount({ fold }: { fold: Fold }) {
  const ends = [fold.events[0], fold.events[fold.events.length - 1]]
  if (ends[0].date > ends[1].date) ends.reverse()
  return <span className="text-fg-2"><Pair from={<>{tx('估值 {cash}', { cash: cash(ends[0].amount, 'CNY') })}</>} to={cash(ends[1].amount, 'CNY')} /></span>
}

function TotalsNote({ skipped }: { skipped: number }) {
  return (
    <MethodNote label={t('合计口径')}>
      <p>{t('按原币把列出的全部记录逐笔相加，没有折算；没显示完的和折叠起来的也算在内。')}</p>
      <p>{t('买入、卖出是成交金额，不含费用；费用是交易、基金申赎的费用和单独记录的费用；基金申购、赎回的本金不计入买入卖出。')}</p>
      <p>{tx('已冲销的记录和冲销本身不计入。{skippedPart}', { skippedPart: skipped > 0 ? t('这次有 {skipped} 笔。', { skipped }) : '' })}</p>
    </MethodNote>
  )
}

function Totals({ totals }: { totals: LedgerTotal[] }) {
  if (!totals.length) return null
  const figure = (label: string, value: string, currency: string): ReactNode => (decSign(value) === 0 ? null : (
    <span key={label} className="whitespace-nowrap">{label} <span className="text-fg"><LongValue value={fmtAmount(value, currency)} /></span></span>
  ))
  return (
    <dl aria-label={t('合计')} className="flex min-w-0 flex-col gap-1">
      {totals.map((total) => (
        <div key={total.currency} className="flex items-baseline gap-x-4">
          <dt className="w-8 shrink-0 text-fg-3">{total.currency}</dt>
          <dd className="flex min-w-0 flex-wrap gap-x-5 gap-y-0.5">
            {figure(t('买入'), total.buy, total.currency)}
            {figure(t('卖出'), total.sell, total.currency)}
            {figure(t('费用'), total.fees, total.currency)}
            {figure(t('分红利息'), total.income, total.currency)}
            {[total.buy, total.sell, total.fees, total.income].every((value) => decSign(value) === 0) && <span className="text-fg-3">{t('费用为 0')}</span>}
          </dd>
        </div>
      ))}
    </dl>
  )
}

export interface EventsTableProps {
  events: LedgerEvent[]
  accounts: string[]
  names: Record<string, string>
  /** The backend's today (YYYY-MM-DD, Beijing time); null while unknown: the date presets are off then. */
  today: string | null
  loading?: boolean
  /** 更正 for a row; absent hides the action. */
  onCorrect?: (event: LedgerEvent) => void
  /** 冲销 for a row; absent hides the action. */
  onReverse?: (event: LedgerEvent) => void
  reversing?: string | null
  /** Why 更正 and 冲销 are off (demo, or the app mode is not known). */
  writeBlocked?: string
}

function toggled(set: Set<string>, key: string): Set<string> {
  const next = new Set(set)
  if (!next.delete(key)) next.add(key)
  return next
}

export function EventsTable({ events, accounts, names, today, loading = false, onCorrect, onReverse, reversing, writeBlocked }: EventsTableProps) {
  const [chosen, change] = useEventFilter()
  // An account the ledger does not have (an old link) filters nothing.
  const account = accounts.includes(chosen.account) ? chosen.account : ALL
  const { kind, query, from, to, order } = chosen
  const filter = useMemo(() => ({ account, kind, query, from, to }), [account, kind, query, from, to])
  const phone = useMediaQuery('(max-width: 639px)')
  const [limit, setLimit] = useState(PAGE)
  const [open, setOpen] = useState<Set<string>>(new Set())
  const [notes, setNotes] = useState<Set<string>>(new Set())
  const reversed = useMemo(() => reversedIds(events), [events])
  const lookup = useMemo(() => new Map(events.map((event) => [event.id, event])), [events])
  const sorted = useMemo(() => sortEvents(events, order), [events, order])
  const filtered = useMemo(() => filterEvents(sorted, filter, names), [sorted, filter, names])
  const lines = useMemo(() => ledgerLines(filtered, reversed, open), [filtered, reversed, open])
  const { totals, skipped } = useMemo(() => ledgerTotals(filtered, reversed), [filtered, reversed])
  const kinds = useMemo(() => [...new Set(events.map((event) => event.kind))], [events])
  const shown = lines.slice(0, limit)
  // What the lines after the last one shown stand for, an opened run counted once.
  const behind = lines.slice(limit).reduce((sum, line) => sum + (line.type === 'fold' ? (line.open ? 0 : line.events.length) : 1), 0)
  const side = account || null
  const set = (next: Parameters<typeof change>[0]) => {
    change(next)
    setLimit(PAGE)
  }

  const kindCell = (line: LedgerLine) => <Kind line={line} reversed={line.type === 'event' && reversed.has(line.event.id)} />
  const columns: Column<LedgerLine>[] = [
    {
      key: 'date', label: t('日期'), width: 104,
      header: (
        <button
          type="button"
          title={order === 'desc' ? t('新的在前，点一下改成旧的在前') : t('旧的在前，点一下改成新的在前')}
          aria-label={t('日期，{orderPart}', { orderPart: order === 'desc' ? t('新的在前') : t('旧的在前') })}
          onClick={() => set({ order: order === 'desc' ? 'asc' : 'desc' })}
          className={cx('-mx-1 inline-flex items-center gap-1 rounded-sm px-1 hover:text-fg', focusRing)}
        >
          {t('日期')}{' '}{order === 'desc' ? <ArrowDown size={12} aria-hidden /> : <ArrowUp size={12} aria-hidden />}
        </button>
      ),
      render: (line) => {
        if (line.type === 'event') return <span className={cx(numeric, line.part && 'text-fg-3')}>{line.event.date}</span>
        const [from, to] = foldEnds(line)
        return <span className={cx('inline-flex flex-col py-1', numeric)}><span>{from}</span><span>{tx('至 {toPart}', { toPart: to.slice(0, 4) === from.slice(0, 4) ? to.slice(5) : to })}</span></span>
      },
    },
    { key: 'kind', header: t('类型'), hideUnder: SOURCE_APART, render: kindCell },
    {
      key: 'origin', header: t('类型 / 来源'), onlyUnder: SOURCE_APART,
      render: (line) => (
        <span className="flex flex-col items-start">
          {kindCell(line)}
          <Source line={line} className={cx('text-caption text-fg-3', line.type === 'event' && line.part && 'ml-5')} />
        </span>
      ),
    },
    { key: 'account', header: t('账户'), hideBelow: 'md', hideUnder: 760, render: (line) => <span className="text-fg-2">{line.type === 'fold' ? line.account : line.event.account ?? ''}</span> },
    {
      key: 'subject', header: t('标的'),
      render: (line) => (line.type === 'fold' ? <FoldButton fold={line} onToggle={() => setOpen((current) => toggled(current, line.key))} /> : (
        <div className={cx('max-w-[17rem] min-[1500px]:max-w-[24rem]', noteText(line.event.note) || noteMarks(line.event.note).length ? 'py-1.5' : undefined)}>
          <Subject event={line.event} names={names} lookup={lookup} />
          <NoteLine event={line.event} open={notes.has(line.key)} onToggle={() => setNotes((current) => toggled(current, line.key))} />
        </div>
      )),
    },
    { key: 'quantity', header: t('数量'), numeric: true, hideUnder: APART, render: (line) => <Quantity line={line} /> },
    { key: 'price', header: t('价格'), numeric: true, hideUnder: APART, render: (line) => <Price line={line} /> },
    {
      key: 'trade', header: t('数量 / 价格'), numeric: true, onlyUnder: APART,
      render: (line) => (
        <span className="inline-flex flex-col items-end">
          <Quantity line={line} />
          <span className="text-caption text-fg-3"><Price line={line} /></span>
        </span>
      ),
    },
    {
      key: 'amount', header: side ? t('金额（{side} 视角，原币）', { side }) : t('金额（原币）'), numeric: true,
      render: (line) => (line.type === 'fold' ? <FoldAmount fold={line} /> : <Amount event={line.event} side={side} />),
    },
    {
      key: 'fee', header: t('费用'), numeric: true, hideBelow: 'sm', hideUnder: 820,
      render: (line) => {
        const e = line.type === 'event' ? line.event : null
        return e?.fee && ['buy', 'sell', 'fund_buy', 'fund_sell'].includes(e.kind) ? (
          <span className="inline-flex items-center justify-end gap-1">
            {feeEstimated(e) && <Badge tone="warn" title={t('按费率估算，不是成交单上的费用')}>{t('估算')}</Badge>}
            {cash(e.fee, e.kind.startsWith('fund') ? 'CNY' : e.currency ?? 'CNY')}
          </span>
        ) : ''
      },
    },
    { key: 'source', header: t('来源'), hideUnder: SOURCE_APART, render: (line) => <Source line={line} className="text-fg-2" /> },
  ]

  const actions = (line: LedgerLine) => {
    if (line.type === 'fold') return null
    const e = line.event
    if (e.kind === 'reverse' || reversed.has(e.id)) return null
    const what = `${e.date} ${kindLabel(e.kind)}${e.ticker ? ` ${e.ticker}` : ''}`
    return (
      <>
        {onCorrect && canCorrect(e) && (
          <Button size="sm" variant="ghost" icon={PencilLine} disabledReason={writeBlocked} tipAlign="end" onClick={() => onCorrect(e)} aria-label={t('更正 {what}', { what })}>{t('更正')}</Button>
        )}
        {onReverse && (
          <Button size="sm" variant="ghost" icon={Undo2} loading={reversing === e.id} disabledReason={writeBlocked} tipAlign="end" onClick={() => onReverse(e)} aria-label={t('冲销 {what}', { what })}>{tc('action', '冲销')}</Button>
        )}
      </>
    )
  }
  // On a phone the two are behind one button, so that a record stays three short lines.
  const more = (line: LedgerLine) => {
    const items = actions(line)
    return items && (
      <Popover align="end" label={t('更正或冲销')} className="p-1" trigger={<IconButton icon={MoreHorizontal} label={t('更正或冲销')} size="sm" tipAlign="end" className="-my-1.5 -mr-1.5" />}>
        {(close) => <div className="flex gap-1" onClick={() => close()}>{items}</div>}
      </Popover>
    )
  }
  const dates = filtered.map((event) => event.date)
  const first = dates.length ? dates.reduce((a, b) => (a < b ? a : b)) : null
  const last = dates.length ? dates.reduce((a, b) => (a > b ? a : b)) : null
  const filtering = filterCount(filter) > 0

  return (
    <div className="flex flex-col gap-3">
      <EventFilters filter={{ ...filter, order }} onChange={set} accounts={accounts} kinds={kinds} today={today} />
      <Panel padding="none" aria-label={t('流水')}>
        <DataTable
          caption={t('账本流水')}
          columns={columns}
          rows={shown}
          rowKey={(line) => line.key}
          loading={loading}
          mobile="cards"
          rowClassName={(line) => (line.type === 'event' && reversed.has(line.event.id) ? '[&>td]:text-fg-3' : undefined)}
          rowActions={!phone && (onCorrect || onReverse) ? actions : undefined}
          rowActionsIn="subject"
          renderRowExtra={(line) => (line.type === 'event' && notes.has(line.key) ? <FullNote event={line.event} /> : null)}
          card={(line) => (line.type === 'fold' ? (
            <div className="flex flex-col gap-1">
              <div className={cx('flex items-start justify-between gap-3', numeric)}>
                <div className="min-w-0">
                  <p className="text-body text-fg">{kindLabel('fund_value')}</p>
                  <p className="text-caption text-fg-3">{foldDays(line)} · {line.account}</p>
                </div>
                <span className="-my-1 shrink-0 text-table"><FoldAmount fold={line} /></span>
              </div>
              <div className="text-table"><FoldButton fold={line} onToggle={() => setOpen((current) => toggled(current, line.key))} /></div>
            </div>
          ) : (
            <div className={cx('flex flex-col gap-1', line.part && 'pl-4')}>
              <div className="flex items-baseline justify-between gap-3">
                <span className="flex min-w-0 items-baseline gap-1.5 text-body text-fg">
                  <span className="shrink-0">{kindLabel(line.event.kind)}</span>
                  <Subject event={line.event} names={names} lookup={lookup} code={false} />
                </span>
                <span className={cx('shrink-0 text-body', numeric)}><Amount event={line.event} side={side} /></span>
              </div>
              <div className={cx('flex items-center justify-between gap-2 text-caption text-fg-3', numeric)}>
                <p className="min-w-0">
                  <LongValue value={shortCard(cardLine(line.event))} />
                  {feeEstimated(line.event) && <Badge tone="warn" className="ml-2">{t('费用估算')}</Badge>}
                  {reversed.has(line.event.id) && <Badge className="ml-2">{t('已冲销')}</Badge>}
                </p>
                {more(line)}
              </div>
              {!notes.has(line.key) && <NoteLine event={line.event} open={false} onToggle={() => setNotes((current) => toggled(current, line.key))} />}
            </div>
          ))}
          empty={filtering
            ? <EmptyState title={t('没有符合筛选的记录')} action={<Button size="sm" onClick={() => set(NO_FILTER)}>{t('清除筛选')}</Button>} />
            : <EmptyState title={t('还没有已确认的记录')} description={t('记一笔并确认后，流水会出现在这里。')} />}
          footer={filtered.length ? (
            <div className={cx('flex flex-col gap-2', numeric)}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="flex flex-wrap items-baseline gap-x-3">
                  {tx('共 {count} 笔 · {firstPart}', { count: filtered.length, firstPart: first === last ? first : t('{first} 至 {last}', { first, last }) })}
                  {totals.length > 0 && <TotalsNote skipped={skipped} />}
                </span>
                {behind > 0 && (
                  <Button size="sm" variant="ghost" onClick={() => setLimit((value) => value + PAGE * 5)}>
                    {tx('显示{orderPart}的（还有 {behind} 笔）', { orderPart: order === 'desc' ? t('更早') : t('更晚'), behind })}
                  </Button>
                )}
              </div>
              <Totals totals={totals} />
            </div>
          ) : undefined}
        />
      </Panel>
    </div>
  )
}
