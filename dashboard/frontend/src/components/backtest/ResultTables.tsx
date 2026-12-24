// The trades of a result: the completed round trips with their exit reason, what was still held at the
// end (valued at the last close, never shown as a sale), every fill with the fees charged on its date,
// and the orders that did not fill in full with the reason. On a phone, where a table is a list of cards, the
// first ten stand on the page and the rest are asked for.
import { useState, type ReactNode } from 'react'
import { Badge, Button, DataTable, EmptyState, LongValue, Panel, cx, numeric, useMediaQuery, type Column } from '@/components/ui'
import { UNAVAILABLE, fmtQty, type Shown } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import {
  averageFigure, directionText, exitReason, feeFigure, fillKind, gainTone, moneyFigure, pctFigure, priceFigure, rowBlocked, splitRoundTrips,
  unfilledOutcome, unfilledReason,
} from '@/features/backtest/result'
import type { EndMark, Facts, Fill, RoundTrip, Unfilled } from '@/features/backtest/types'

type Keyed<T> = T & { key: string }

/** Rows with their position as the key: two fills can match in every field. */
const keyed = <T,>(rows: T[]): Keyed<T>[] => rows.map((row, index) => ({ ...row, key: String(index) }))
const byKey = (row: { key: string }) => row.key

/** Cards a phone shows at first, and how many more each tap adds. */
const FIRST_CARDS = 10
const MORE_CARDS = 20

/** The rows to show, and under them the button for the rest (phones only: a wide screen scrolls inside the table). */
function useCards<T>(rows: T[]): { rows: Keyed<T>[]; footer: ReactNode } {
  const phone = useMediaQuery('(max-width: 639px)')
  const [count, setCount] = useState(FIRST_CARDS)
  const all = keyed(rows)
  const left = all.length - count
  if (!phone || left <= 0) return { rows: all, footer: undefined }
  return {
    rows: all.slice(0, count),
    footer: <Button size="sm" className="w-full" onClick={() => setCount(count + MORE_CARDS)}>再显示 {Math.min(MORE_CARDS, left)} 条（还有 {left} 条）</Button>,
  }
}

/** A gain or loss figure, red up / green down, its full value one tap away. */
function Signed({ value, tone }: { value: Shown; tone: 'up' | 'down' | 'flat' }) {
  return <LongValue value={value} className={cx(numeric, value.text === UNAVAILABLE ? 'text-fg-3' : pnlTextClass(tone))} />
}

/** A table with its name, how many rows it has and what counts as one; with no rows, one line instead of a table. */
function TablePanel({ title, count, note, empty, children }: { title: string; count: number; note?: string; empty?: ReactNode; children: ReactNode }) {
  return (
    <Panel
      padding="none"
      aria-label={title}
      title={<>{title}<span className={cx('ml-2 text-table font-normal text-fg-3', numeric)}>{count} 条</span></>}
      description={note}
    >
      {count === 0 && empty ? <div className="px-4 pb-4">{empty}</div> : children}
    </Panel>
  )
}

/** A part a record saved by an older version does not have: its heading and why it is 不可用. */
function Missing({ title, text }: { title: string; text: string }) {
  return (
    <Panel aria-label={title} title={title}><p className="text-table text-fg-3">{text}</p></Panel>
  )
}

export function RoundTripsTable({ trips, facts, endMark, unavailable }: { trips: RoundTrip[]; facts: Facts; endMark: EndMark | null; unavailable?: string | null }) {
  const { closed, held } = splitRoundTrips(trips)
  const shown = useCards(closed)
  if (unavailable) return <Missing title="完整交易" text={unavailable} />
  const columns: Column<Keyed<RoundTrip>>[] = [
    { key: 'entry', header: '买入日', render: (row) => <span className={numeric}>{row.entry_date}</span>, sortValue: (row) => row.entry_date },
    { key: 'exit', header: '卖出日', render: (row) => <span className={numeric}>{row.exit_date}</span> },
    { key: 'qty', header: '股数', numeric: true, render: (row) => fmtQty(row.quantity) },
    { key: 'entry_price', header: '买入均价', numeric: true, hideUnder: 780, render: (row) => <LongValue value={averageFigure(row.entry_price, facts)} /> },
    { key: 'exit_price', header: '卖出均价', numeric: true, hideUnder: 780, render: (row) => <LongValue value={averageFigure(row.exit_price, facts)} /> },
    { key: 'pnl', header: '盈亏', numeric: true, render: (row) => <Signed value={moneyFigure(row.pnl, facts.currency, { signed: true })} tone={gainTone(row.pnl)} /> },
    { key: 'ret', header: '收益率', numeric: true, render: (row) => <Signed value={pctFigure(row.return_pct)} tone={gainTone(row.return_pct)} /> },
    { key: 'days', header: '持有', numeric: true, hideUnder: 700, render: (row) => (row.holding_days === null ? UNAVAILABLE : `${fmtQty(row.holding_days)} 天`) },
    { key: 'reason', header: '离场原因', render: (row) => exitReason(row) },
  ]
  return (
    <>
      <TablePanel
        title="完整交易"
        count={closed.length}
        note="从空仓买入到全部卖出算一笔"
        empty={<EmptyState inline title="没有完整交易。" description={held.length ? '买入后一直持有到数据结束，没有卖出；见下面的期末仍持有。' : '这段时间里这个方法没有买入后卖出。'} />}
      >
        <DataTable
          caption="完整交易"
          columns={columns}
          rows={shown.rows}
          footer={shown.footer}
          rowKey={byKey}
          mobile="cards"
          density="compact"
          maxHeight={420}
        />
      </TablePanel>
      {held.length > 0 && <HeldAtEndTable trips={held} facts={facts} endMark={endMark} />}
    </>
  )
}

/** What was still held after the last bar: valued at the last close, not sold (and maybe not sellable). */
function HeldAtEndTable({ trips, facts, endMark }: { trips: RoundTrip[]; facts: Facts; endMark: EndMark | null }) {
  const columns: Column<Keyed<RoundTrip>>[] = [
    { key: 'entry', header: '买入日', render: (row) => <span className={numeric}>{row.entry_date}</span> },
    { key: 'qty', header: '股数', numeric: true, render: (row) => fmtQty(row.quantity) },
    { key: 'entry_price', header: '买入均价', numeric: true, hideUnder: 780, render: (row) => <LongValue value={averageFigure(row.entry_price, facts)} /> },
    { key: 'mark_price', header: '最后收盘价', numeric: true, hideUnder: 780, render: (row) => <LongValue value={priceFigure(row.exit_price, facts)} /> },
    { key: 'pnl', header: '浮动盈亏', numeric: true, render: (row) => <Signed value={moneyFigure(row.pnl, facts.currency, { signed: true })} tone={gainTone(row.pnl)} /> },
    { key: 'ret', header: '浮动收益率', numeric: true, render: (row) => <Signed value={pctFigure(row.return_pct)} tone={gainTone(row.return_pct)} /> },
    { key: 'days', header: '持有', numeric: true, hideBelow: 'sm', render: (row) => (row.holding_days === null ? UNAVAILABLE : `${fmtQty(row.holding_days)} 天`) },
    {
      key: 'state', header: '状态', wrap: true,
      render: (row) => {
        const blocked = rowBlocked(row, endMark)
        return (
          <span className="inline-flex flex-wrap items-center gap-1">
            <Badge tone="warn" title="期末仍持有，按最后收盘价估值，没有真的卖出">期末估值（未卖出）</Badge>
            {blocked && <span className="whitespace-normal text-table text-warn">{blocked}</span>}
          </span>
        )
      },
    },
  ]
  return (
    <TablePanel title="期末仍持有" count={trips.length} note={`数据结束时还没卖，按 ${trips[0].exit_date} 的收盘价估值，不算完整交易`}>
      <DataTable caption="期末仍持有" columns={columns} rows={keyed(trips)} rowKey={byKey} mobile="cards" density="compact" />
    </TablePanel>
  )
}

export function FillsTable({ fills, facts, endMark, detailUnavailable }: { fills: Fill[]; facts: Facts; endMark: EndMark | null; detailUnavailable?: string | null }) {
  const shown = useCards(fills)
  const columns: Column<Keyed<Fill>>[] = [
    { key: 'date', header: '日期', render: (row) => <span className={numeric}>{row.date}</span> },
    {
      key: 'dir', header: '方向', wrap: fills.some((row) => fillKind(row, endMark).blocked !== null),
      render: (row) => {
        const kind = fillKind(row, endMark)
        if (!kind.mark) return kind.text
        return (
          <span className="inline-flex flex-wrap items-center gap-1">
            <Badge tone="warn">{kind.text}</Badge>
            {kind.blocked && <span className="whitespace-normal text-table text-warn">{kind.blocked}</span>}
          </span>
        )
      },
    },
    { key: 'qty', header: '股数', numeric: true, render: (row) => fmtQty(row.quantity) },
    {
      key: 'price', header: '成交价', numeric: true,
      render: (row) => (row.end_mark || row.reason === 'end_mark' ? (
        <span title="按最后收盘价估值，不是成交价"><LongValue value={priceFigure(row.price, facts)} /><span className="sr-only">（按最后收盘价估值，不是成交价）</span><span aria-hidden className="ml-1 text-fg-3">估值</span></span>
      ) : <LongValue value={priceFigure(row.price, facts)} />),
    },
    { key: 'fees', header: '费用', wrap: true, render: (row) => <LongValue value={feeFigure(row, facts.currency)} className={cx('text-table', numeric)} /> },
    {
      key: 'pnl', header: '盈亏', numeric: true, hideUnder: 740,
      render: (row) => (row.direction === 'sell' ? <Signed value={moneyFigure(row.pnl, facts.currency, { signed: true })} tone={gainTone(row.pnl)} /> : ''),
    },
    { key: 'reason', header: '原因', hideUnder: 780, render: (row) => (row.end_mark || row.reason === 'end_mark' ? '期末估值' : row.reason_zh ?? '') },
  ]
  return (
    <TablePanel
      title="逐笔成交"
      count={fills.length}
      note={detailUnavailable ? `${detailUnavailable}；费用一栏只有当时记下的佣金。` : '次日开盘价加减滑点成交，费用按成交日的费率'}
      empty={<EmptyState inline title="没有成交。" description="这个方法在这段时间里没有发出能成交的买卖。" />}
    >
      <DataTable
        caption="逐笔成交"
        columns={columns}
        rows={shown.rows}
        footer={shown.footer}
        rowKey={byKey}
        mobile="cards"
        density="compact"
        maxHeight={420}
      />
    </TablePanel>
  )
}

/** Partly filled orders are here too, so the name says 没有完全成交. */
export function UnfilledTable({ entries, unavailable }: { entries: Unfilled[]; unavailable?: string | null }) {
  const shown = useCards(entries)
  if (unavailable) return <Missing title="没有完全成交的委托" text={unavailable} />
  const columns: Column<Keyed<Unfilled>>[] = [
    { key: 'signal', header: '信号日', render: (row) => <span className={numeric}>{row.signal_date ?? row.date ?? UNAVAILABLE}</span> },
    { key: 'dir', header: '方向', render: (row) => directionText(row.direction) },
    { key: 'qty', header: '股数', numeric: true, render: (row) => (typeof row.quantity === 'number' ? fmtQty(row.quantity) : UNAVAILABLE) },
    { key: 'reason', header: '原因', wrap: true, render: (row) => <span className="text-warn">{unfilledReason(row)}</span> },
    { key: 'outcome', header: '结果', render: (row) => unfilledOutcome(row) },
  ]
  return (
    <TablePanel title="没有完全成交的委托" count={entries.length} empty={<EmptyState inline title="每个信号都成交了。" />}>
      <DataTable
        caption="没有完全成交的委托"
        columns={columns}
        rows={shown.rows}
        footer={shown.footer}
        rowKey={byKey}
        mobile="cards"
        density="compact"
        maxHeight={320}
      />
    </TablePanel>
  )
}
