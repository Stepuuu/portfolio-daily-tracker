import { DataTable, LongValue, Panel, cx, numeric, useMediaQuery, type Column } from '@/components/ui'
import { StockLink } from '@/components/stock'
import { UNAVAILABLE, fmtNumber, fmtRatio, toneOf, type Shown } from '@/lib/format'
import { language, t, tc } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'
import { pnlTextClass } from '@/lib/pnlColor'
import { wanColumn } from '@/lib/trackerFormat'
import { hasDebt } from '@/features/performance/series'
import type { Exposure, PerformancePayload } from '@/services/performance'

const shown = (value: Shown, reason: string | null) =>
  (value.text === UNAVAILABLE ? <span title={reason ?? undefined} className="text-fg-3">{UNAVAILABLE}</span> : <LongValue value={value} />)
const signed = (value: Shown, reason: string | null) =>
  (value.text === UNAVAILABLE ? shown(value, reason) : <span className={pnlTextClass(toneOf(value.text))}><LongValue value={value} /></span>)

type Amount = ReturnType<typeof wanColumn>

/** One unit for the amounts of a column, so that they can be compared by eye. */
function amounts(rows: Exposure[], full: boolean): Record<'net' | 'contributed' | 'pnl' | 'margin_debt', Amount> {
  const of = (key: 'net' | 'contributed' | 'pnl' | 'margin_debt') => wanColumn(rows.map((row) => row[key]), full)
  return { net: of('net'), contributed: of('contributed'), pnl: of('pnl'), margin_debt: of('margin_debt') }
}

/** 融资负债 is a figure of its own: amber with a loan, and said to be none otherwise. */
function Debt({ row, amount }: { row: Exposure; amount: Amount }) {
  if (row.margin_debt === null) return shown({ text: UNAVAILABLE }, row.reason)
  return hasDebt(row.margin_debt)
    ? <span className="font-medium text-warn"><LongValue value={amount(row.margin_debt)} /></span>
    : <span className="text-fg-3">{t('无融资')}</span>
}

function Leverage({ row }: { row: Exposure }) {
  if (row.margin_debt !== null && !hasDebt(row.margin_debt)) return <span className="text-fg-3">{t('无融资')}</span>
  if (row.leverage === null) return shown({ text: UNAVAILABLE }, row.reason)
  return <span className={cx('font-medium', row.margin_debt === null ? 'text-fg-2' : 'text-warn')}>{tx('{leverage} 倍', { leverage: fmtNumber(row.leverage) })}</span>
}

// English names are long: cut (the full one on hover), so that the last column stays in sight on a wide screen.
const LARGEST_NAME = cx('font-normal', language() === 'en' && 'max-w-[11.5rem]')

function Largest({ row }: { row: Exposure }) {
  if (!row.largest) return <span className="text-fg-3">{t('没有持仓')}</span>
  return (
    <span className="flex min-w-0 items-baseline justify-end gap-2">
      <StockLink ticker={row.largest.ticker} name={row.largest.name} className={LARGEST_NAME} />
      <span className={cx('shrink-0 text-fg-2', numeric)}>{fmtRatio(row.largest.weight).text}</span>
    </span>
  )
}

const nameOf = (row: Exposure) => row.account ?? t('全部账户')

/** Two figures that belong together, for a screen without room for a column each. */
const TwoLines = ({ first, second }: { first: JSX.Element; second: JSX.Element }) => (
  <span className="inline-flex max-w-full flex-col items-end py-1">
    <span className="max-w-full">{first}</span>
    <span className="text-caption">{second}</span>
  </span>
)

/** On a wide screen a column for every figure; below that they stand in pairs, so that the last one is never cut off. */
function columnsFor(rows: Exposure[], wide: boolean): Column<Exposure>[] {
  const amount = amounts(rows, true)
  const cells = {
    net: (row: Exposure) => shown(amount.net(row.net), row.reason),
    contributed: (row: Exposure) => shown(amount.contributed(row.contributed), row.reason),
    pnl: (row: Exposure) => signed(amount.pnl(row.pnl, { signed: true }), row.reason),
    return: (row: Exposure) => signed(fmtRatio(row.return, { signed: true }), row.reason),
    debt: (row: Exposure) => <Debt row={row} amount={amount.margin_debt} />,
    leverage: (row: Exposure) => <Leverage row={row} />,
    top3: (row: Exposure) => shown(fmtRatio(row.top3_weight), row.reason),
  }
  const pair = (key: string, header: string, first: (row: Exposure) => JSX.Element, second: (row: Exposure) => JSX.Element): Column<Exposure> =>
    ({ key, header, numeric: true, render: (row) => <TwoLines first={first(row)} second={second(row)} /> })
  const account: Column<Exposure> = {
    key: 'account', header: t('账户'), render: (row) => <span className={row.account === null ? 'font-medium' : undefined}>{nameOf(row)}</span>,
  }
  if (!wide) {
    return [
      account,
      pair('net', t('净资产 / 累计净投入'), cells.net, (row) => <span className="text-fg-2">{cells.contributed(row)}</span>),
      pair('pnl', t('盈亏 / 收益率'), cells.pnl, cells.return),
      pair('debt', t('融资负债 / 杠杆'), cells.debt, (row) => (row.margin_debt !== null && !hasDebt(row.margin_debt) ? <></> : cells.leverage(row))),
      pair('largest', t('最大持仓 / 前三大合计'), (row) => <Largest row={row} />, (row) => <span className="text-fg-2">{cells.top3(row)}</span>),
    ]
  }
  return [
    account,
    { key: 'net', header: t('净资产'), numeric: true, render: cells.net },
    { key: 'contributed', header: t('累计净投入'), numeric: true, render: cells.contributed },
    { key: 'pnl', header: t('盈亏'), numeric: true, render: cells.pnl },
    { key: 'return', header: t('收益率'), numeric: true, render: cells.return },
    { key: 'debt', header: t('融资负债'), numeric: true, render: cells.debt },
    { key: 'leverage', header: t('杠杆'), numeric: true, render: cells.leverage },
    { key: 'largest', header: t('最大持仓'), align: 'right', render: (row) => <Largest row={row} /> },
    { key: 'top3', header: t('前三大合计'), numeric: true, render: cells.top3 },
  ]
}

/** A phone's card: the result first, then the loan, then how concentrated the account is. */
function AccountCard({ row, amount }: { row: Exposure; amount: ReturnType<typeof amounts> }) {
  const cell = (label: string, value: JSX.Element) => (
    <div className="min-w-0">
      <dt className="text-caption text-fg-3">{label}</dt>
      <dd className={cx('text-table', numeric)}>{value}</dd>
    </div>
  )
  return (
    <div className="flex flex-col gap-2">
      <p className="flex items-baseline justify-between gap-3 text-body font-medium text-fg">
        {nameOf(row)}
        <span className={numeric}>{shown(amount.net(row.net), row.reason)}</span>
      </p>
      <dl className="grid grid-cols-3 gap-x-3 gap-y-2">
        {cell(tc('curve', '累计净投入'), shown(amount.contributed(row.contributed), row.reason))}
        {cell(t('盈亏'), signed(amount.pnl(row.pnl, { signed: true }), row.reason))}
        {cell(t('收益率'), signed(fmtRatio(row.return, { signed: true }), row.reason))}
        {cell(t('融资负债'), <Debt row={row} amount={amount.margin_debt} />)}
        {cell(t('杠杆'), <Leverage row={row} />)}
        {cell(t('前三大合计'), shown(fmtRatio(row.top3_weight), row.reason))}
      </dl>
      {row.largest && (
        <p className="flex min-w-0 items-baseline gap-2 text-table text-fg-3">
          <span className="shrink-0">{t('最大持仓')}</span>
          <StockLink ticker={row.largest.ticker} name={row.largest.name} className="font-normal" />
          <span className={cx('shrink-0 text-fg-2', numeric)}>{fmtRatio(row.largest.weight).text}</span>
        </p>
      )}
    </div>
  )
}

/** The accounts side by side, from the last snapshot of the period: result, loan and how much rests on a few stocks. */
export function Accounts({ data }: { data: PerformancePayload }) {
  const wide = useMediaQuery('(min-width: 1400px)')
  const { as_of: day, total, accounts } = data.exposure
  if (!day) {
    return <Panel title={t('账户对比')}><p className="text-table text-fg-2">{t('这段时间没有持仓快照，看不到各账户的资产和融资。')}</p></Panel>
  }
  // One account is its own total.
  const rows = accounts.length > 1 ? [...accounts, total] : accounts.length ? accounts : [total]
  const short = amounts(rows, false)
  return (
    <Panel title={t('账户对比')} description={t('{day} 的快照 · 最大持仓和前三大是占持仓市值（含基金）的比例 · 盈亏从开户算起', { day })} padding="none">
      <DataTable
        caption={t('账户对比')}
        columns={columnsFor(rows, wide)}
        rows={rows}
        rowKey={(row) => row.account ?? 'total'}
        rowClassName={(row) => (row.account === null ? 'bg-surface-2/50' : undefined)}
        mobile="cards"
        card={(row) => <AccountCard row={row} amount={short} />}
      />
    </Panel>
  )
}
