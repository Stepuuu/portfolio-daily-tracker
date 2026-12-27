// The days in view of the linked chart as a table, newest first: for a screen reader, for reading a figure off, and for whoever trusts
// numbers more than a picture. Ten years are 2,400 rows, so only the rows in sight are in the page.
import { useEffect, useRef, useState } from 'react'
import { Dialog, cx, focusRing, numeric } from '@/components/ui'
import { fmtMoney, toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { t, tc } from '@/lib/i18n'
import type { RunEvent, Trade } from '@/features/backtest/contract'
import { dayChange, type ChartInput, type View } from './chartData'
import { changeText, plainText, priceText, shareText, volumeText } from './chartWords'

const ROW = 28
const SEEN = 40
/** The first and the last column keep the margin of the dialog. */
const EDGE = 'first:pl-4 last:pr-4 sm:first:pl-6 sm:last:pr-6'

interface Column { key: string; head: string; cell: (index: number) => string; tone?: boolean; left?: boolean }

export interface ChartTableProps {
  open: boolean
  onClose: () => void
  input: ChartInput
  view: View
  digits: number
  currency: string
  trades: Trade[]
  events: Pick<RunEvent, 'date' | 'text'>[]
  /** What the money beside the strategy is, when it is not an account that always holds. */
  held?: string
}

function columnsOf({ input, digits, currency, trades, events, held }: Omit<ChartTableProps, 'open' | 'onClose' | 'view'>): Column[] {
  const price = (key: 'open' | 'high' | 'low' | 'close') => (index: number) => (input[key][index] === null && key === 'close' ? t('停牌') : priceText(input[key][index], digits))
  const money = (values: (number | null)[]) => (index: number) => (values[index] === null ? '—' : fmtMoney(values[index], currency, { exact: true, digits: 2 }))
  const notes = new Map<string, string[]>()
  const note = (day: string | null, text: string) => { if (day) notes.set(day, [...notes.get(day) ?? [], text]) }
  for (const { date, text } of events) note(date, text)
  for (const { buy_date, buy_price, sell_date, sell_price } of trades) {
    note(buy_date, t('买 {price}', { price: priceText(buy_price, digits) }))
    note(sell_date, t('卖 {price}', { price: priceText(sell_price, digits) }))
  }
  return [
    { key: 'date', head: t('日期'), cell: (index) => input.dates[index], left: true },
    { key: 'open', head: t('开'), cell: price('open') }, { key: 'high', head: t('高'), cell: price('high') },
    { key: 'low', head: t('低'), cell: price('low') }, { key: 'close', head: t('收'), cell: price('close') },
    { key: 'change', head: t('涨跌'), cell: (index) => changeText(dayChange(input, index)), tone: true },
    { key: 'volume', head: t('成交量'), cell: (index) => volumeText(input.volume[index]) },
    ...(input.indicators ?? []).map((line) => ({ key: line.key, head: line.label, cell: (index: number) => (line.scale === 'price' ? priceText(line.values[index], digits) : plainText(line.values[index])) })),
    ...(input.equity ? [{ key: 'equity', head: tc('chart', '净值'), cell: money(input.equity) }] : []),
    ...(input.hold ? [{ key: 'hold', head: held ?? t('一直持有'), cell: money(input.hold) }] : []),
    ...(input.drawdown ? [{ key: 'drawdown', head: t('回撤'), cell: (index: number) => changeText(input.drawdown![index]) }] : []),
    ...(input.position ? [{ key: 'position', head: tc('chart', '仓位'), cell: (index: number) => shareText(input.position![index]) }] : []),
    ...(notes.size ? [{ key: 'notes', head: t('当天'), cell: (index: number) => (notes.get(input.dates[index]) ?? []).join('；'), left: true }] : []), // zh-ok: a mark between notes
  ]
}

export function ChartTable({ open, onClose, view, ...rest }: ChartTableProps) {
  const box = useRef<HTMLDivElement>(null)
  const [first, setFirst] = useState(0)
  const [last, from] = [Math.round(view.to), Math.round(view.from)] // exact-ok: days' numbers
  const count = Math.max(0, last - from + 1)
  useEffect(() => { if (open) setFirst(0) }, [open])
  if (!open) return null
  const columns = columnsOf(rest)
  const shown = Array.from({ length: Math.min(SEEN, count - first) }, (_, place) => last - first - place)
  return (
    <Dialog
      open onClose={onClose} size="lg" className="sm:max-w-[min(1120px,calc(100%-32px))]"
      title={t('图上这段时间的每一天')} description={t('{from} 至 {to}，共 {count} 天。价格是当天的成交价，没有复权。', { from: rest.input.dates[from], to: rest.input.dates[last], count })}
    >
      <div
        ref={box} tabIndex={0} role="group" aria-label={t('每天的数字')}
        onScroll={(event) => {
          const top = Math.max(0, Math.floor(event.currentTarget.scrollTop / ROW) - 8) // exact-ok: rows
          if (Math.abs(top - first) >= 4 || top === 0) setFirst(Math.min(top, Math.max(0, count - SEEN)))
        }}
        className={cx('relative -mx-4 max-h-[min(560px,60dvh)] overflow-auto sm:-mx-6', focusRing)}
      >
        <table className={cx('w-full whitespace-nowrap text-table', numeric)} aria-rowcount={count + 1}>
          <thead className="sticky top-0 z-10 bg-surface">
            <tr className="h-7 text-caption text-fg-3">
              {columns.map(({ key, head, left }) => (
                <th key={key} scope="col" className={cx('px-3 font-normal shadow-[inset_0_-1px_0_rgb(var(--border))]', EDGE, left ? 'text-left' : 'text-right')}>{head}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {first > 0 && <tr aria-hidden style={{ height: first * ROW }}><td /></tr>}
            {shown.map((index) => (
              <tr key={index} aria-rowindex={last - index + 2} className="h-7 border-b border-line">
                {columns.map(({ key, cell, tone, left }) => {
                  const text = cell(index)
                  return <td key={key} className={cx('px-3', EDGE, left ? 'text-left' : 'text-right', tone ? pnlTextClass(toneOf(text)) : key === 'date' ? 'text-fg-2' : 'text-fg')}>{text}</td>
                })}
              </tr>
            ))}
            {count - first - shown.length > 0 && <tr aria-hidden style={{ height: (count - first - shown.length) * ROW }}><td /></tr>}
          </tbody>
        </table>
      </div>
    </Dialog>
  )
}
