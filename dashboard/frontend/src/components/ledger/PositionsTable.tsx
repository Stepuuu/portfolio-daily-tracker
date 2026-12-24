// 持仓与成本: what each account holds by the confirmed ledger, at weighted average cost (buy fees included),
// with each account's realized profit (also for an account with nothing left open). Not market value: live
// prices are on 今日. Quantities keep the ledger's digits; an average cost and what is worked out from it are
// shortened with the exact value one tap away. Sorting compares the exact decimals.
import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Button, DataTable, EmptyState, LongValue, buttonClass, cx, numeric, type Column } from '@/components/ui'
import { fmtAmount, fmtCost, fmtLong, fmtQty, toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { instrumentKind } from '@/features/today/rows'
import { decMul, decRanks } from '@/features/ledger/decimal'
import { closedAccounts } from '@/features/ledger/events'
import type { LedgerAccount, LedgerPosition } from '@/features/ledger/types'
import { useShell } from '@/components/shell/shellStore'
import { StockLink } from '@/components/stock'
import { holdingLink } from '@/features/backtest/model'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

type Row = LedgerPosition & { account: string; basis: string | null }

function columns(rows: Row[]): Column<Row>[] {
  const index = new Map(rows.map((row, position) => [row, position]))
  const quantityRank = decRanks(rows.map((row) => row.quantity))
  const basisRank = decRanks(rows.map((row) => row.basis))
  const rank = (ranks: (number | null)[]) => (row: Row) => ranks[index.get(row) ?? -1] ?? null
  return [
    {
      key: 'name', header: t('标的'), sortValue: (row) => row.name,
      render: (row) => (
        <span className="flex min-w-60 items-baseline gap-1.5">
          <StockLink ticker={row.ticker} name={row.name} />
          {row.name !== row.ticker && <span className="shrink-0 text-caption text-fg-3">{row.ticker}</span>}
        </span>
      ),
    },
    { key: 'quantity', header: t('数量'), numeric: true, render: (row) => <LongValue value={fmtLong(row.quantity, fmtQty)} />, sortValue: rank(quantityRank) },
    {
      key: 'cost', header: t('成本'), numeric: true,
      render: (row) => <LongValue value={fmtCost(row.cost_price, row.currency, instrumentKind(row.ticker))} />,
    },
    { key: 'basis', header: t('成本金额'), numeric: true, render: (row) => <LongValue value={fmtAmount(row.basis, row.currency)} />, sortValue: rank(basisRank) },
    { key: 'currency', header: t('币种'), hideBelow: 'sm', render: (row) => <span className="text-fg-2">{row.currency}</span> },
  ]
}

function RealizedList({ entries }: { entries: [string, string][] }) {
  return (
    <>
      {entries.map(([unit, value], index) => (
        <span key={unit} className={cx('whitespace-nowrap', index > 0 && 'ml-2', pnlTextClass(toneOf(value)))}>
          <LongValue value={fmtAmount(value, unit, { signed: true })} />
        </span>
      ))}
    </>
  )
}

function Realized({ account }: { account: LedgerAccount }) {
  const entries = Object.entries(account.realized).filter(([, value]) => toneOf(value) !== 'flat')
  if (!entries.length) return null
  return (
    <span className={cx('ml-3 font-normal text-fg-2', numeric)}>
      {t('已实现盈亏')}{' '}<RealizedList entries={entries} />
    </span>
  )
}

export interface PositionsTableProps {
  accounts: Record<string, LedgerAccount>
  loading?: boolean
  /** Why 买 / 卖 are off (demo, or the app mode is not known). */
  writeBlocked?: string
}

export function PositionsTable({ accounts, loading = false, writeBlocked }: PositionsTableProps) {
  const openEntry = useShell((state) => state.openEntry)
  const rows: Row[] = useMemo(() => Object.entries(accounts).flatMap(([account, state]) =>
    Object.values(state.positions).map((position) => ({ ...position, account, basis: decMul(position.quantity, position.cost_price) }))), [accounts])
  const table = useMemo(() => columns(rows), [rows])
  const closed = closedAccounts(accounts)
  return (
    <div className="flex flex-col">
      <DataTable
        caption={t('持仓与成本')}
        columns={table}
        rows={rows}
        rowKey={(row) => `${row.account}:${row.ticker}`}
        loading={loading}
        mobile="cards"
        groupBy={{
          key: (row) => row.account,
          header: (account, group) => (
            <span>
              {account}
              <Badge className="ml-2">{tx('{count} 项', { count: group.length })}</Badge>
              {accounts[account] && <Realized account={accounts[account]} />}
            </span>
          ),
        }}
        card={(row) => (
          <div className={cx('flex flex-col gap-0.5', numeric)}>
            <div className="flex items-baseline justify-between gap-3 text-body">
              <StockLink ticker={row.ticker} name={row.name} />
              <span className="shrink-0"><LongValue value={fmtAmount(row.basis, row.currency)} /></span>
            </div>
            <p className="flex items-baseline justify-between gap-3 text-table text-fg-3">
              <span>{row.name !== row.ticker ? row.ticker : ''}</span>
              <span className="shrink-0">
                <LongValue value={fmtLong(row.quantity, fmtQty)} /> × <LongValue value={fmtCost(row.cost_price, row.currency, instrumentKind(row.ticker))} />
              </span>
            </p>
          </div>
        )}
        rowActions={(row) => {
          const draft = { ticker: row.ticker, name: row.name !== row.ticker ? row.name : undefined, account: row.account }
          return (
            <>
              <Button size="sm" variant="ghost" disabledReason={writeBlocked} onClick={() => openEntry({ ...draft, kind: 'buy' })}>{t('买')}</Button>
              <Button size="sm" variant="ghost" disabledReason={writeBlocked} tipAlign="end" onClick={() => openEntry({ ...draft, kind: 'sell' })}>{t('卖')}</Button>
              <Link to={holdingLink(row.ticker, row.basis)} aria-label={t('回测这只持仓：{name}', { name: row.name })} className={buttonClass({ variant: 'ghost', size: 'sm' })}>{t('回测')}</Link>
            </>
          )
        }}
        empty={<EmptyState title={t('没有持仓')} description={closed.length ? t('账户都已清仓；已实现盈亏见下方。') : t('买入并确认后，持仓和加权成本会出现在这里。')} />}
      />
      {closed.length > 0 && (
        <ul aria-label={t('已清仓账户的已实现盈亏')} className="divide-y divide-line border-t border-line">
          {closed.map(([account, realized]) => (
            <li key={account} className={cx('flex flex-wrap items-baseline gap-x-3 gap-y-1 px-4 py-2 text-table text-fg-2', numeric)}>
              <span className="min-w-0 break-words font-medium text-fg">{account}</span>
              <Badge>{t('无持仓')}</Badge>
              <span>{t('已实现盈亏')}{' '}<RealizedList entries={realized} /></span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
