// Every trade: when, at which traded prices, for how long, what it brought, how far it went either way, and why it ended. Sorted by any
// column; a click shows the trade on the chart, and under its row what 点差 and 冲击 came to. Narrow places lose columns, a phone has two lines for each trade, and that one.
import { Fragment, useState, type ReactNode } from 'react'
import { ArrowDown, ArrowUp, X } from 'lucide-react'
import { Button, SegmentedControl, Select, cx, focusRing, numeric } from '@/components/ui'
import { focusRingInset } from '@/components/ui/cx'
import { fmtMoney, fmtNumber, fmtQty, toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { decAdd } from '@/features/ledger/decimal'
import type { RunResult3, Trade } from '@/features/backtest/contract'
import { decimalText } from '@/features/backtest/result'
import { nextOrder, tradeCost, type Order, type TradeKey } from '@/features/backtest/result3'
import { language, t, tc } from '@/lib/i18n'
import { changeText, digitsOf, priceText } from '../shared/chartWords'
import { useSpace, type Space } from '../shared/space'
import { CELL, Gain, HEAD, Part, ROW } from './parts'
import { ScrollBox } from '@/components/ui'

export type TradeFilter = { kind: 'all' | 'won' | 'lost' } | { kind: 'bin'; at: number }

/** Rows drawn before 全部: enough to read, few enough to be there at once. */
const FIRST_ROWS = 100

const cents = (value: number | null, signed = false) => (value === null ? '—' : fmtNumber(value, { digits: 2, signed, exact: true }))

interface Column { key: TradeKey | 'buy_price' | 'sell_price' | 'quantity' | 'running'; head: string; cell: (trade: Trade) => ReactNode; from: Space; left?: boolean; sort?: TradeKey }

const ROOM: Space[] = ['phone', 'slim', 'mid', 'wide']

function columnsOf({ currency, trades, facts }: RunResult3): Column[] {
  const digits = digitsOf(currency, facts.kind)
  const shares = ({ buy_quantity, sell_quantity }: Trade) => (buy_quantity === sell_quantity ? fmtQty(buy_quantity) : `${fmtQty(buy_quantity)} → ${fmtQty(sell_quantity)}`)
  const quiet = (text: string) => <span className="text-fg-2">{text}</span>
  const paid = trades.some(({ dividends }) => dividends > 0)
  const sized = trades.some(({ spread_cost }) => spread_cost !== undefined)
  return [
    { key: 'buy_date', sort: 'buy_date', head: t('买入日'), cell: (trade) => trade.buy_date, from: 'slim', left: true },
    { key: 'buy_price', head: t('买入价'), cell: (trade) => quiet(priceText(trade.buy_price, digits)), from: 'slim' },
    { key: 'sell_date', sort: 'sell_date', head: t('卖出日'), cell: (trade) => trade.sell_date ?? <span className="text-fg-2">{t('还拿着')}</span>, from: 'slim' },
    { key: 'sell_price', head: t('卖出价'), cell: (trade) => quiet(priceText(trade.sell_price, digits)), from: 'slim' },
    { key: 'quantity', head: t('股数'), cell: (trade) => quiet(shares(trade)), from: 'mid' },
    { key: 'days', sort: 'days', head: t('天数'), cell: (trade) => quiet(String(trade.days)), from: 'slim' },
    { key: 'return', sort: 'return', head: tc('core', '收益'), cell: (trade) => <Gain value={trade.return} className="font-medium" />, from: 'slim' },
    { key: 'pnl', sort: 'pnl', head: t('盈亏'), cell: (trade) => { const text = cents(trade.pnl, true); return <span className={pnlTextClass(toneOf(text))}>{text}</span> }, from: 'slim' },
    { key: 'mae', sort: 'mae', head: t('最差'), cell: (trade) => quiet(changeText(trade.mae)), from: 'mid' },
    { key: 'mfe', sort: 'mfe', head: t('最好'), cell: (trade) => quiet(changeText(trade.mfe)), from: 'mid' },
    ...(paid ? [{ key: 'dividends' as const, sort: 'dividends' as const, head: t('分红'), cell: (trade: Trade) => quiet(trade.dividends ? cents(trade.dividends) : '—'), from: 'wide' as const }] : []),
    { key: 'fees', sort: 'fees', head: tc('core', '费用'), cell: (trade) => quiet(cents(trade.fees)), from: 'wide' },
    ...(sized ? [{ key: 'slippage' as const, sort: 'slippage' as const, head: t('点差和冲击'), cell: (trade: Trade) => <span title={tradeCost(trade, currency) ?? undefined} className="text-fg-2">{cents(trade.slippage)}</span>, from: 'wide' as const }] : []),
    {
      key: 'exit_reason_zh', sort: 'exit_reason_zh', head: t('为什么卖'), from: 'slim',
      cell: (trade) => <span className={trade.open ? 'text-fg-3' : 'text-fg-2'} title={trade.ambiguous ? t('当天的最高和最低谁先到，日线看不出来，按不利的算。') : undefined}>{trade.exit_reason_zh}{trade.ambiguous && ' *'}</span>,
    },
  ]
}

const FILTERS = [{ value: 'all', label: t('全部') }, { value: 'won', label: t('赚的') }, { value: 'lost', label: t('亏的') }] as const

/** The sum the figures of the page rest on: capital, every trade, interest, final value. */
function Sum({ result }: { result: RunResult3 }) {
  const { trades, costs, series, core, currency } = result
  const closed = trades.filter(({ open }) => !open)
  const held = trades.find(({ open }) => open)
  const done = [...closed].sort((a, b) => a.no - b.no).pop()?.running_total ?? 0
  const all = decAdd(decimalText(done), decimalText(held?.pnl ?? 0))
  const money = (value: string | number | null, signed = false) => fmtMoney(value, currency, { digits: 2, signed, exact: true })
  if (core.strategy.final_value === null || result.era === 'legacy') return null
  return (
    <p className={cx('text-caption text-fg-3', numeric)}>
      {costs.interest
        ? t('本金 {capital}，{count} 笔合计 {pnl}，利息 {interest}，最后 {final}。', { capital: money(series.capital), count: trades.length, pnl: money(all, true), interest: money(costs.interest, true), final: money(core.strategy.final_value) })
        : t('本金 {capital}，{count} 笔合计 {pnl}，最后 {final}。', { capital: money(series.capital), count: trades.length, pnl: money(all, true), final: money(core.strategy.final_value) })}
      {held && `${language() === 'en' ? ' ' : ''}${t('还拿着的一笔按最后收盘价算，已经扣掉卖出要付的费用和税。')}`}
    </p>
  )
}

export interface TradeTableProps {
  result: RunResult3
  rows: Trade[]
  order: Order
  onOrder: (order: Order) => void
  filter: TradeFilter
  onFilter: (filter: TradeFilter) => void
  /** The column of the histogram in words, when only its trades are shown. */
  chosen: string | null
  selected: number | null
  onPick: (no: number | null) => void
}

export function TradeTable({ result, rows, order, onOrder, filter, onFilter, chosen, selected, onPick }: TradeTableProps) {
  const space = useSpace()
  const [all, setAll] = useState(false)
  const shown = all ? rows : rows.slice(0, FIRST_ROWS)
  const columns = columnsOf(result).filter(({ from }) => ROOM.indexOf(from) <= ROOM.indexOf(space))
  const pick = (trade: Trade) => onPick(trade.no === selected ? null : trade.no)
  const controls = result.trades.length > 1 && (
    <div className="flex flex-wrap items-center gap-2">
      {chosen && (
        <Button size="sm" icon={X} onClick={() => onFilter({ kind: 'all' })} title={t('显示全部交易')}>{t('只看 {range}', { range: chosen })}</Button>
      )}
      <SegmentedControl size="sm" ariaLabel={t('显示哪些交易')} value={filter.kind === 'bin' ? '' as 'all' : filter.kind} onChange={(kind) => onFilter({ kind })} options={[...FILTERS]} />
      {space === 'phone' && (
        <Select
          size="sm" className="w-36" aria-label={t('排序')} value={`${order.key}:${order.down}`} onChange={(event) => { const [key, down] = event.target.value.split(':'); onOrder({ key: key as TradeKey, down: down === 'true' }) }}
          options={[{ value: 'no:true', label: t('最近的在前') }, { value: 'no:false', label: t('最早的在前') }, { value: 'return:true', label: t('赚得多的在前') }, { value: 'return:false', label: t('亏得多的在前') }]}
        />
      )}
    </div>
  )
  return (
    <Part title={t('每一笔')} note={t('点一笔，在图上看它')} actions={controls}>
      {space === 'phone' ? <Cards trades={shown} currency={result.currency} digits={digitsOf(result.currency, result.facts.kind)} selected={selected} onPick={pick} /> : (
        <ScrollBox label={t('每一笔交易')}>
          <table className={cx('w-full whitespace-nowrap text-table', numeric)}>
            <caption className="sr-only">{t('每一笔交易')}</caption>
            <thead>
              <tr className={HEAD}>
                <SortHead head={tc('trade', '第几笔')} sort="no" order={order} onOrder={onOrder} left />
                {columns.map(({ key, head, sort, left }) => (sort
                  ? <SortHead key={key} head={head} sort={sort} order={order} onOrder={onOrder} left={left} />
                  : <th key={key} scope="col" className="pl-4 text-right font-normal">{head}</th>))}
              </tr>
            </thead>
            <tbody>
              {shown.map((trade) => {
                const marked = trade.no === selected
                const cost = marked && tradeCost(trade, result.currency)
                return (
                  <Fragment key={trade.no}>
                    <tr aria-selected={marked} data-trade={trade.no} onClick={() => pick(trade)} className={cx(ROW, 'cursor-pointer hover:bg-surface-2', marked && 'bg-accent/10 hover:bg-accent/15')}>
                      <td className="pl-2 text-left"><button type="button" aria-label={t('在图上标出第 {no} 笔', { no: trade.no })} className={cx('rounded-sm text-fg-3', focusRing)}>{trade.no}</button></td>
                      {columns.map(({ key, cell, left }) => <td key={key} className={cx(left ? 'pl-4 text-left' : CELL, 'text-fg last:pr-2')}>{cell(trade)}</td>)}
                    </tr>
                    {cost && <tr data-trade-cost="" className="bg-accent/10"><td /><td colSpan={columns.length} className="pb-1.5 pl-4 text-left text-caption text-fg-2">{cost}</td></tr>}
                  </Fragment>
                )
              })}
            </tbody>
          </table>
        </ScrollBox>
      )}
      {!shown.length && <p className="text-table text-fg-3">{t('没有这样的交易。')}</p>}
      {shown.length < rows.length && <Button size="sm" className="self-start" onClick={() => setAll(true)}>{t('全部 {count} 笔', { count: rows.length })}</Button>}
      <Sum result={result} />
    </Part>
  )
}

function SortHead({ head, sort, order, onOrder, left }: { head: string; sort: TradeKey; order: Order; onOrder: (order: Order) => void; left?: boolean }) {
  const on = order.key === sort
  const Icon = order.down ? ArrowDown : ArrowUp
  return (
    <th scope="col" aria-sort={on ? (order.down ? 'descending' : 'ascending') : undefined} className={cx('font-normal last:pr-2', left ? 'text-left' : 'pl-4 text-right', left && sort !== 'no' && 'pl-4', sort === 'no' && 'pl-2')}>
      <button type="button" onClick={() => onOrder(nextOrder(order, sort))} className={cx('inline-flex items-center gap-0.5 rounded-sm hover:text-fg', on && 'text-fg', focusRing)}>
        {head}{on && <Icon size={12} aria-hidden />}
      </button>
    </th>
  )
}

function Cards({ trades, currency, digits, selected, onPick }: { trades: Trade[]; currency: string; digits: number; selected: number | null; onPick: (trade: Trade) => void }) {
  return (
    <ul aria-label={t('每一笔交易')} className="border-t border-line">
      {trades.map((trade) => {
        const money = cents(trade.pnl, true)
        const cost = tradeCost(trade, currency)
        return (
          <li key={trade.no} className="border-b border-line">
            <button type="button" aria-pressed={trade.no === selected} data-trade={trade.no} onClick={() => onPick(trade)} className={cx('grid w-full grid-cols-[minmax(0,1fr)_auto] gap-x-3 py-2 text-left text-table', numeric, trade.no === selected && 'bg-accent/10', focusRingInset)}>
              <span className="text-fg">{trade.buy_date} → {trade.sell_date ?? t('还拿着')}</span>
              <Gain value={trade.return} className="text-right font-medium" />
              <span className="text-caption text-fg-3">{priceText(trade.buy_price, digits)} → {priceText(trade.sell_price, digits)} · {t('{count} 天', { count: trade.days })} · {trade.exit_reason_zh}</span>
              <span className={cx('text-right text-caption', pnlTextClass(toneOf(money)))}>{money}</span>
              {cost && <span className="col-span-2 text-caption text-fg-3">{cost}</span>}
            </button>
          </li>
        )
      })}
    </ul>
  )
}
