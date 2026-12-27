// The figures of a result beside what else the money could have done: the strategy, holding, holding with the strategy's average share,
// and the index. One row each, the same columns for all. A value that does not exist is "—", never a zero, and says why: for the
// strategy in a line under the table, for the others on the value itself. On a phone: four figures with holding beside them, and the whole table behind a button.
import { useState, type ReactNode } from 'react'
import { AlertTriangle } from 'lucide-react'
import { Dialog, Popover, cx, focusRing, numeric, touchArea } from '@/components/ui'
import { fmtMoney, fmtNumber, fmtPct, toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { t, tc } from '@/lib/i18n'
import type { CoreRow, RunResult3 } from '@/features/backtest/contract'
import { comparedWith } from '@/features/backtest/result3'
import { useSpace } from './space'

export type Core = RunResult3['core']
export type CoreKey = 'total_return' | 'annualized_return' | 'max_drawdown' | 'volatility' | 'sharpe' | 'exposure' | 'closed_trades' | 'costs'

const NONE = '—'
// exact-ok: two places for reading; the detail tabs and the export keep every digit
const percent = (value: number | null, digits = 2, signed = false) => (value === null ? NONE : fmtPct(value, { ratio: true, digits, signed }))
const plain = (value: number | null) => (value === null ? NONE : fmtNumber(value, { digits: 2 })) // exact-ok: as above
const span = (low: number | null, high: number | null, show: (value: number) => string) => (low === null || high === null ? null : t('{low} 到 {high}', { low: show(low), high: show(high) }))

interface Figure { text: string; more?: string | null; tone?: boolean }

/** `slot`: the width kept for what stands behind a value, in every row, so that the values themselves stand under each other. */
const COLUMNS: { key: CoreKey; head: string; says: string; cell: (row: CoreRow, currency: string) => Figure; narrow?: 'hide'; slot?: string }[] = [
  { key: 'total_return', head: tc('core', '收益'), says: t('从第一天前的收盘到最后一天的收盘，本金一共变化多少。含分红，扣了费用、税和买卖的代价。最后还拿着的股票按收盘价算，再扣掉卖出要付的费用和税。'), cell: (row) => ({ text: percent(row.total_return, 2, true), tone: true }) },
  { key: 'annualized_return', head: tc('core', '年化'), says: t('折成每年的复利。不满一年不算，因为短时间折成一年会夸大。'), cell: (row) => ({ text: percent(row.annualized_return, 2, true) }) },
  { key: 'max_drawdown', head: tc('core', '最大回撤'), says: t('从最高点到之后最低点，最多跌掉多少。'), cell: (row) => ({ text: percent(row.max_drawdown) }) },
  { key: 'volatility', head: tc('core', '波动'), says: t('每天涨跌的起伏，折成一年。越大越颠簸。'), cell: (row) => ({ text: percent(row.volatility, 1) }), narrow: 'hide' },
  {
    key: 'sharpe', head: tc('core', '夏普'), says: t('整个账户每天的收益减去当时的无风险利率，平均值除以波动，折算成一年。没投出去的现金也算在内，所以常空仓的方法会低一些。后面是大约九成五把握的范围：跨过 0，就分不清是本事还是运气。'),
    cell: (row) => ({ text: plain(row.sharpe), more: span(row.sharpe_low, row.sharpe_high, plain) }), slot: 'min-w-[4.75rem] text-caption',
  },
  { key: 'exposure', head: tc('core', '仓位'), says: t('平均有多少钱在股票里。不在场的钱不涨也不跌。'), cell: (row) => ({ text: percent(row.exposure, 0) }) },
  {
    key: 'closed_trades', head: t('笔数 · 胜率'), says: t('做完了几笔，赚钱的占多少。笔数少的时候，胜率说明不了什么。'),
    cell: (row) => ({ text: row.closed_trades === null ? NONE : String(row.closed_trades), more: row.win_rate === null ? null : percent(row.win_rate, 0) }), slot: 'min-w-[2.25rem]',
  },
  { key: 'costs', head: tc('core', '成本'), says: t('买卖一共花掉的钱：佣金、印花税等费用，买卖的代价（估计），和分红要交的税。收益里已经扣掉。'), cell: ({ costs }, currency) => ({ text: costs == null ? NONE : fmtMoney(costs, currency, { digits: 0 }) }), narrow: 'hide' }, // exact-ok: whole units for reading
]

/** The rows there are, in their order: the strategy first. */
export const coreRows = (core: Core): { id: keyof Core; row: CoreRow }[] =>
  (['strategy', 'hold', 'stock', 'same_exposure', 'index'] as const).flatMap((id) => { const row = core[id]; return row ? [{ id, row }] : [] })

/** What the rows beside the strategy are: one sentence behind each name. */
const ROW_SAYS: Partial<Record<keyof Core, string>> = {
  hold: t('同样的本金和费用，从第一个能买的开盘起全部买入，之后一直拿着。一天最多买当天成交量的一成，买不完的后面几天接着买。'),
  stock: t('股票本身涨跌了多少：分红当天再买入，不算本金、整手和费用。'),
  same_exposure: t('每天都拿着这么多仓位，不挑日子。策略比它好，才说明买卖的日子挑得有用。'),
}

/** Why values of the strategy are missing, each reason once with the names it is about. The other rows say theirs on the value itself. */
function reasonsOf({ strategy }: Core, columns: Column[]): string[] {
  const reasons = new Map<string, Set<string>>()
  for (const { key, head } of columns) {
    const reason = strategy[key] == null ? strategy.missing[key] : undefined
    if (reason) reasons.set(reason, (reasons.get(reason) ?? new Set()).add(head))
  }
  return [...reasons].map(([reason, names]) => t('{names}：{reason}', { names: [...names].join(t('、')), reason }))
}

function Head({ head, says, align = 'end' }: { head: string; says: string; align?: 'start' | 'end' }) {
  return (
    <Popover
      align={align} className="w-64 text-table text-fg-2" label={head}
      trigger={<button type="button" title={head} className={cx('max-w-full truncate rounded-sm decoration-line-input/50 decoration-dotted underline-offset-4 hover:text-fg-2 hover:underline', focusRing)}>{head}</button>}
    >
      <p><span className="font-medium text-fg">{head}</span>{t('：')}{says}</p>
    </Popover>
  )
}

type Column = (typeof COLUMNS)[number]
/** What the rows and the figures mean, where it is not what it is for one stock. */
export type CoreSays = Partial<Record<keyof Core | CoreKey, string>>
/** The figures that are shown, each with what it means here. */
const columnsFor = (hide: CoreKey[] = [], says: CoreSays = {}): Column[] =>
  COLUMNS.filter(({ key }) => !hide.includes(key)).map((column) => (says[column.key] ? { ...column, says: says[column.key]! } : column))

function Cell({ row, column, currency, strong, says, slot, gap }: { row: CoreRow; column: Column; currency: string; strong: boolean; says?: string; slot: boolean; gap: string }) {
  const { text, more, tone } = column.cell(row, currency)
  const missing = row[column.key] == null ? row.missing[column.key] : undefined
  return (
    <td title={missing ?? says} className={cx(gap, 'text-right', text === NONE ? 'text-fg-3' : tone ? pnlTextClass(toneOf(text)) : strong ? 'text-fg' : 'text-fg-2')}>
      {text}
      {missing && <span className="sr-only">{missing}</span>}
      {slot && <span className={cx('ml-1.5 inline-block text-table font-normal text-fg-3', column.slot)}>{more}</span>}
    </td>
  )
}

export interface CoreTableProps {
  core: Core
  currency: string
  /** What the strategy's cost is made of, in one sentence, for whoever points at it. */
  spent?: string
  /** What one has to know to read the figures: in full under them. */
  notes?: string[]
  /** Figures that say nothing here: closed trades, for several stocks in one account. */
  hide?: CoreKey[]
  says?: CoreSays
}

export function CoreTable({ core, currency, spent, notes = [], hide, says }: CoreTableProps) {
  const space = useSpace()
  const all = columnsFor(hide, says)
  const meant = { ...ROW_SAYS, ...says }
  if (space === 'phone') return <CoreCards core={core} currency={currency} notes={notes} columns={all} says={meant} />
  const columns = space === 'slim' ? all.filter(({ narrow }) => narrow !== 'hide') : all
  const reasons = reasonsOf(core, all)
  const rows = coreRows(core)
  // All eight beside the verdict: a cost of five digits needs the room.
  const gap = columns.length > 7 ? 'pl-3' : 'pl-4'
  const slots = new Set(columns.filter(({ cell }) => rows.some(({ row }) => cell(row, currency).more)).map(({ key }) => key))
  return (
    <div className="min-w-0">
      <table data-core-table="" className={cx('w-full whitespace-nowrap text-table', numeric)}>
        <caption className="sr-only">{t('策略和不同持有方式的结果')}</caption>
        <thead>
          <tr className="h-[26px] text-caption text-fg-3">
            <th scope="col" className="text-left font-normal"><span className="sr-only">{t('比较的对象')}</span></th>
            {columns.map(({ key, head, says }) => <th key={key} scope="col" className={cx(gap, 'text-right font-normal')}><Head head={head} says={says} /></th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map(({ id, row }) => {
            const strong = id === 'strategy'
            return (
              <tr key={id} data-core={id} className={cx('border-t border-line', strong ? 'h-10 text-title' : 'h-[26px]')}>
                <th scope="row" className={cx('max-w-[11rem] truncate text-left', strong ? 'text-fg' : 'font-normal text-fg-2')}>{meant[id] ? <Head head={row.label} says={meant[id]!} align="start" /> : row.label}</th>
                {columns.map((column) => <Cell key={column.key} row={row} column={column} currency={currency} strong={strong} slot={slots.has(column.key)} gap={gap} says={strong && column.key === 'costs' ? spent : undefined} />)}
              </tr>
            )
          })}
        </tbody>
      </table>
      {reasons.map((reason) => <p key={reason} className="mt-1 text-caption text-fg-3">{NONE} {reason}</p>)}
      <Notes notes={notes} />
    </div>
  )
}

const Notes = ({ notes }: { notes: string[] }) => (
  <>{notes.map((note) => <p key={note} data-note="" className="mt-1 flex gap-1.5 text-caption text-fg-2"><AlertTriangle size={12} aria-hidden className="mt-0.5 shrink-0 text-warn" />{note}</p>)}</>
)

const CARDS: CoreKey[] = ['total_return', 'max_drawdown', 'sharpe', 'closed_trades']

/** Four figures, two by two, each with holding beside it. */
function CoreCards({ core, currency, notes, columns, says }: { core: Core; currency: string; notes: string[]; columns: Column[]; says: CoreSays }) {
  const [open, setOpen] = useState(false)
  const reasons = reasonsOf(core, columns).slice(0, 1)
  const shown = (key: CoreKey) => columns.some((column) => column.key === key)
  const beside = (key: CoreKey): ReactNode => {
    if (key === 'closed_trades') return core.strategy.win_rate === null ? null : t('胜率 {rate}', { rate: percent(core.strategy.win_rate, 0) })
    if (key === 'sharpe') return span(core.strategy.sharpe_low, core.strategy.sharpe_high, plain)
    const column = COLUMNS.find((item) => item.key === key)!
    const other = comparedWith(core)
    return other ? <>{other.label} <span className="whitespace-nowrap">{column.cell(other, currency).text}</span></> : null
  }
  return (
    <section aria-label={t('结果')} data-core-table="">
      <dl className="grid grid-cols-2 gap-x-4 gap-y-3">
        {[...CARDS.filter(shown), ...(CARDS.every(shown) ? [] : ['costs' as const])].map((key) => {
          const column = COLUMNS.find((item) => item.key === key)!
          const { text, tone } = column.cell(core.strategy, currency)
          return (
            <div key={key} data-core={key} className="flex min-w-0 flex-col">
              <dt className="text-caption text-fg-3">{key === 'closed_trades' ? tc('core', '笔数') : column.head}</dt>
              <dd className={cx('flex min-w-0 flex-col whitespace-nowrap', numeric)}>
                <span className={cx(key === 'total_return' ? 'text-figure' : 'text-page', text === NONE ? 'text-fg-3' : tone ? pnlTextClass(toneOf(text)) : 'text-fg')}>{text}</span>
                <span className="min-w-0 whitespace-normal text-caption text-fg-3">{beside(key)}</span>
              </dd>
            </div>
          )
        })}
      </dl>
      {reasons.map((reason) => <p key={reason} className="mt-1 text-caption text-fg-3">{reason}</p>)}
      <Notes notes={notes} />
      <button type="button" onClick={() => setOpen(true)} className={cx('mt-1.5 block rounded-sm text-table text-accent hover:underline', touchArea, focusRing)}>{t('全部数字')}</button>
      <Dialog open={open} onClose={() => setOpen(false)} title={t('全部数字')} size="lg"><CoreSheet core={core} currency={currency} columns={columns} says={says} /></Dialog>
    </section>
  )
}

/** The whole table turned round for a narrow screen: a line for each figure, a column for each way of holding. */
function CoreSheet({ core, currency, columns, says }: { core: Core; currency: string; columns: Column[]; says: CoreSays }) {
  const rows = coreRows(core)
  return (
    <>
      <table className={cx('w-full table-fixed text-table', numeric)}>
        <thead>
          <tr className="align-bottom text-caption text-fg-3">
            <th scope="col" className="w-[4.5rem] pb-1.5 text-left font-normal"><span className="sr-only">{t('数字')}</span></th>
            {rows.map(({ id, row }) => <th key={id} scope="col" className={cx('pb-1.5 pl-2 text-right', id === 'strategy' ? 'font-medium text-fg' : 'font-normal')}>{row.label}</th>)}
          </tr>
        </thead>
        <tbody>
          {columns.map((column) => (
            <tr key={column.key} className="border-t border-line align-top">
              <th scope="row" className="py-2 text-left font-normal text-fg-2">
                {column.head.split(' · ').map((part) => <span key={part} className="block whitespace-nowrap">{part}</span>)}
              </th>
              {rows.map(({ id, row }) => {
                const { text, more, tone } = column.cell(row, currency)
                const missing = row[column.key] == null ? row.missing[column.key] : undefined
                return (
                  <td key={id} className={cx('py-2 pl-2 text-right', text === NONE ? 'text-fg-3' : tone ? pnlTextClass(toneOf(text)) : 'text-fg', id === 'strategy' && 'font-medium')}>
                    {text}
                    {missing && <span className="sr-only">{missing}</span>}
                    {more && <span className="block text-caption font-normal text-fg-3">{more}</span>}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <dl className="mt-4 flex flex-col gap-2 text-table text-fg-2">
        {rows.map(({ id, row }) => says[id] && <div key={id}><dt className="inline font-medium text-fg">{row.label}{t('：')}</dt><dd className="inline">{says[id]}</dd></div>)}
        {columns.map(({ key, head, says }) => <div key={key}><dt className="inline font-medium text-fg">{head}{t('：')}</dt><dd className="inline">{says}</dd></div>)}
      </dl>
    </>
  )
}
