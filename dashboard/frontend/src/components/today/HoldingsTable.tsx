// Holdings by account at live prices. Cells are in the instrument's own currency (HK$ / $ shown), group
// rows in CNY from the backend; nothing is added up here. A missing price makes every figure that needs
// it say 不可用, never 0. Positions sold out today stay listed (their day profit is in the totals). Cash and
// fund are one line of the account row, opened on demand; borrowed cash is always named 融资负债 there.
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ChevronRight, MoreHorizontal } from 'lucide-react'
import {
  Badge, Button, DataTable, DotLine, IconButton, LongValue, Panel, Popover, Select, Skeleton, buttonClass, cx, focusRing, numeric, useMediaQuery, wrapText,
  type Column,
} from '@/components/ui'
import { UNAVAILABLE, fmtAmount, fmtPct, fmtPrice, fmtQty } from '@/lib/format'
import { identityKey } from '@/lib/instrument'
import {
  accountNames, accountSummaries, accountWeightsEstimated, cashParts, costFigure, holdingRows, instrumentKind, largestWeight, priceMoves,
  priceSnapshot, totalsEstimateReason, weightBar, weightEstimate, weightText, weightsEstimated, type HoldingRow, type Move,
} from '@/features/today/rows'
import { HOLDINGS_ID } from '@/features/today/attention'
import { barSize } from '@/features/today/parts'
import { sharedQuotes } from '@/features/today/quoteStatus'
import { snapshotDate } from '@/features/today/session'
import { isMidday } from '@/features/market/watchlist'
import { leverageText } from '@/features/today/totals'
import type { TodayRow } from '@/features/today/types'
import type { TodayPayload } from '@/services/today'
import { assistantPrefillFor, useShell } from '@/components/shell/shellStore'
import { useAppMode } from '@/components/shell/useAppMode'
import { openNewAlert } from '@/components/alerts/alertDialogStore'
import { StockLink, stockHref } from '@/components/stock'
import { holdingLink } from '@/features/backtest/model'
import { decMul } from '@/features/ledger/decimal'
import { QuoteLine, QuoteWarning } from './QuoteLine'
import { Unavailable, money, signed } from './cells'
import { language, t } from '@/lib/i18n'

export interface HoldingsTableProps {
  data: TodayPayload | undefined
  /**
   * Chips after a holding's quote line, e.g. `[计划 15%] [止损 1,520]`. Later packages (plans, alerts)
   * contribute through components/today/rowExtras.tsx; return null for nothing.
   */
  renderRowExtra?: (ticker: string, account?: string) => ReactNode
  /** Listings (`identityKey`) an alert fired for today: marked on a phone too, where the other chips are left out. */
  fired?: Set<string>
}

const ALL = '__all__'
const position = (row: HoldingRow) => row.position
const isHolding = (row: HoldingRow) => row.kind === 'position' || row.kind === 'closed'
const isBalance = (row: HoldingRow) => row.kind === 'cash' || row.kind === 'fund'

/** Keeps the last prices and returns which rows moved in the latest data, with a key to restart the flash. */
function useFlash(rows: HoldingRow[]): { moves: Map<string, Move>; round: number } {
  const previous = useRef<Map<string, string>>(new Map())
  const round = useRef(0)
  const moves = useMemo(() => {
    round.current += 1
    return priceMoves(previous.current, rows)
  }, [rows])
  useEffect(() => {
    previous.current = priceSnapshot(rows)
  }, [rows])
  return { moves, round: round.current }
}

function MenuItem({ children, onClick, hint }: { children: ReactNode; onClick?: () => void; hint?: string }) {
  return (
    <button
      type="button"
      aria-disabled={hint ? true : undefined}
      onClick={hint ? undefined : onClick}
      className={cx(
        'flex h-8 w-full items-center justify-between gap-4 rounded-md px-2 text-left text-body focus-visible:bg-surface-2 focus-visible:outline-none',
        hint ? 'cursor-not-allowed text-fg-3' : 'text-fg hover:bg-surface-2',
      )}
    >
      {children}
      {hint && <span className="text-caption">{hint}</span>}
    </button>
  )
}

function RowActions({ row, readOnlyReason }: { row: HoldingRow; readOnlyReason: string | undefined }) {
  const go = useNavigate()
  const openEntry = useShell((state) => state.openEntry)
  const openAssistant = useShell((state) => state.openAssistant)
  const draft = { ticker: row.ticker ?? undefined, name: row.name, account: row.account, currency: row.currency }
  const reason = readOnlyReason
  return (
    <>
      <Button size="sm" variant="ghost" disabledReason={reason} onClick={() => openEntry({ ...draft, kind: 'buy' })}>{t('买')}</Button>
      {row.kind === 'position' && (
        <Button size="sm" variant="ghost" disabledReason={reason} tipAlign="end" onClick={() => openEntry({ ...draft, kind: 'sell' })}>{t('卖')}</Button>
      )}
      {row.kind === 'position' && row.ticker && (
        <Link to={holdingLink(row.ticker, decMul(row.position?.quantity, row.position?.cost_price))} aria-label={t('回测这只持仓：{name}', { name: row.name })} className={buttonClass({ variant: 'ghost', size: 'sm' })}>{t('回测')}</Link>
      )}
      <Popover
        align="end"
        label={t('{name} 更多操作', { name: row.name })}
        className="w-44 p-1"
        trigger={<IconButton icon={MoreHorizontal} label={t('更多操作')} size="sm" tipAlign="end" />}
      >
        {(close) => (
          <div className="flex flex-col">
            {row.ticker && (
              <>
                <MenuItem onClick={() => { close(); go('/financials?ticker=' + encodeURIComponent(row.ticker!)) }}>{t('财务报表')}</MenuItem>
                <MenuItem onClick={() => { close(); go('/portfolio-research?ticker=' + encodeURIComponent(row.ticker!)) }}>{t('持仓研判')}</MenuItem>
              </>
            )}
            <MenuItem
              hint={readOnlyReason}
              onClick={() => {
                close()
                openNewAlert({ ticker: row.ticker ?? undefined, name: row.name, account: row.account })
              }}
            >
              {t('设提醒')}
            </MenuItem>
            <MenuItem
              hint={readOnlyReason}
              onClick={() => {
                close()
                openAssistant(assistantPrefillFor(row.ticker))
              }}
            >
              {t('问助手')}
            </MenuItem>
          </div>
        )}
      </Popover>
    </>
  )
}

/** A figure with a second one under it, in line with the name and the code. */
const TwoLines = ({ first, second }: { first: ReactNode; second: ReactNode }) => (
  <span className="inline-flex flex-col items-end">
    <span>{first}</span>
    <span className="text-caption text-fg-2">{second}</span>
  </span>
)

export function HoldingsTable({ data, renderRowExtra, fired }: HoldingsTableProps) {
  const { readOnlyReason } = useAppMode()
  const navigate = useNavigate()
  const phone = useMediaQuery('(max-width: 639px)')
  // On a laptop the ten columns do not fit beside the sidebar: 成本 goes under 数量 and 收益率 under 持仓盈亏.
  const laptop = useMediaQuery('(max-width: 1399px)')
  // A small window or a tablet: 涨跌幅 goes under 现价 and 占比 under 市值 as well, so that no column is cut off.
  const tight = useMediaQuery('(min-width: 640px) and (max-width: 1179px)')
  const [account, setAccount] = useState(ALL)
  /** Accounts whose cash and fund are shown as rows. */
  const [opened, setOpened] = useState<string[]>([])
  const rows = useMemo(() => holdingRows(data), [data])
  const summaries = useMemo(() => accountSummaries(data), [data])
  const midday = useCallback((row: Pick<TodayRow, 'ticker' | 'quote'>) => isMidday(row.ticker, row.quote, data?.session), [data])
  const quotes = useMemo(() => sharedQuotes(rows.flatMap((row) => (row.position ? [row.position] : [])), midday), [rows, midday])
  const heaviest = useMemo(() => largestWeight(rows), [rows])
  // Weights are of the whole portfolio: an estimated total makes every one an estimate.
  const totalsQuality = data?.totals.quality
  const totalsReason = totalsEstimateReason(data)
  const names = accountNames(data)
  const today = snapshotDate(data)
  const { moves, round } = useFlash(rows)
  const shown = rows.filter((row) => (account === ALL || !names.includes(account) || row.account === account)
    && (!isBalance(row) || opened.includes(row.account)))
  const byAccount = new Map((data?.accounts ?? []).map((item) => [item.name, item]))
  const open = (row: HoldingRow) => {
    if (row.ticker && isHolding(row)) navigate(stockHref(row.ticker))
  }

  const flash = (row: HoldingRow, text: ReactNode) => {
    const move = moves.get(row.key)
    if (!move) return text
    return (
      <span key={`${row.key}:${round}`} className={cx('-mx-1 rounded-sm px-1 motion-reduce:animate-none', move === 'up' ? 'animate-flash-up' : 'animate-flash-down')}>
        {text}
      </span>
    )
  }
  const price = (row: HoldingRow) => flash(row, fmtPrice(position(row)!.price, row.currency, instrumentKind(row.ticker), { symbol: true, exact: true }))
  const change = (row: HoldingRow) => signed(fmtPct(position(row)!.change_pct, { signed: true }), position(row)!.change_pct)

  const cost = (row: HoldingRow) => {
    const figure = costFigure(row)
    if (figure === null) return ''
    return figure.text === UNAVAILABLE ? <Unavailable title={t('账本中没有这项持仓的成本')} /> : <LongValue value={figure} />
  }
  const profitPct = (row: HoldingRow) => signed(fmtPct(position(row)!.total_pnl_pct, { signed: true }), position(row)!.total_pnl_pct)
  // An estimated total makes every weight an estimate: the account's own line says that once, and the reason is each title.
  const everyWeight = weightsEstimated(rows, totalsQuality)
  const weight = (row: HoldingRow) => {
    const held = position(row)!
    if (held.weight_pct === null) return <Unavailable />
    const mark = weightEstimate(held, totalsQuality, totalsReason)
    return <span title={mark ?? undefined}>{weightText(held)}{mark && !everyWeight && <span className="ml-1 text-caption text-warn">{t('估算')}</span>}</span>
  }

  const columns: Column<HoldingRow>[] = [
    {
      key: 'name', header: t('名称 / 代码'), label: t('名称'),
      render: (row) => {
        const quote = position(row)
        return (
          // Wide enough that the row's buttons, which appear over its end, leave a short name free to click.
          // English names are long: a longer one is cut, or the last columns would leave the panel.
          <div className={cx('min-w-60 py-1.5', language() === 'en' && 'max-w-60')}>
            <div className="flex min-w-0 items-center gap-2">
              {quote && row.ticker ? (
                <StockLink ticker={row.ticker} name={row.name} />
              ) : (
                <span className={cx('truncate', row.debt ? 'text-warn' : isBalance(row) ? 'text-fg-2' : 'font-medium text-fg')}>{row.name}</span>
              )}
              {row.kind === 'closed' && <Badge>{t('今日清仓')}</Badge>}
            </div>
            {quote && (
              <QuoteLine
                row={quote} today={today} covered={quotes.covers(quote)} midday={midday(quote)}
                extra={renderRowExtra && row.ticker ? renderRowExtra(row.ticker, row.account) : null}
              />
            )}
          </div>
        )
      },
      sortValue: (row) => (isHolding(row) ? row.name : null),
    },
    {
      key: 'price', header: tight ? t('现价 / 涨跌幅') : t('现价'), numeric: true,
      render: (row) => {
        const quote = position(row)
        if (!quote) return ''
        const now = quote.price === null ? <Unavailable title={quote.quote.reason ?? undefined} /> : price(row)
        return tight ? <TwoLines first={now} second={quote.price === null ? '' : change(row)} /> : now
      },
    },
    {
      key: 'change', header: t('涨跌幅'), numeric: true,
      render: (row) => (position(row) ? change(row) : ''),
      sortValue: (row) => barSize(position(row)?.change_pct ?? null),
    },
    {
      key: 'day', header: t('今日盈亏'), numeric: true,
      render: (row) => {
        const quote = position(row)
        return quote ? signed(money(quote.day_pnl, row.currency, true), quote.day_pnl) : ''
      },
      sortValue: (row) => barSize(position(row)?.day_pnl_cny ?? null),
    },
    {
      key: 'qty', header: laptop ? t('数量 / 成本') : t('数量'), numeric: true, hideBelow: 'md', hideUnder: 820,
      render: (row) => {
        const quote = position(row)
        if (!quote) return ''
        const held = quote.quantity === null || quote.quantity === undefined ? <Unavailable /> : fmtQty(quote.quantity)
        return laptop && row.kind === 'position' ? <TwoLines first={held} second={cost(row)} /> : held
      },
    },
    {
      key: 'cost', header: t('成本'), numeric: true, hideBelow: 'lg', hideUnder: 980,
      render: cost,
    },
    {
      key: 'value', header: tight ? t('市值 / 占比') : t('市值'), numeric: true,
      render: (row) => {
        if (isBalance(row)) return row.debt ? <span className="text-warn">{money(row.amount, row.currency)}</span> : money(row.amount, row.currency)
        if (row.kind === 'closed') return ''
        const value = money(position(row)!.market_value, row.currency)
        return tight ? <TwoLines first={value} second={weight(row)} /> : value
      },
      sortValue: (row) => (row.kind === 'position' ? barSize(position(row)!.market_value_cny) : null),
    },
    {
      key: 'pnl', header: t('持仓盈亏'), numeric: true, hideBelow: 'sm',
      render: (row) => {
        if (row.kind !== 'position') return ''
        const profit = signed(money(position(row)!.total_pnl, row.currency, true), position(row)!.total_pnl)
        return laptop ? <TwoLines first={profit} second={profitPct(row)} /> : profit
      },
      sortValue: (row) => (row.kind === 'position' ? barSize(position(row)!.total_pnl_cny) : null),
    },
    {
      key: 'pnlPct', header: t('收益率'), numeric: true, hideBelow: 'lg', hideUnder: 980,
      render: (row) => (row.kind === 'position' ? profitPct(row) : ''),
      sortValue: (row) => (row.kind === 'position' ? barSize(position(row)!.total_pnl_pct) : null),
    },
    {
      key: 'weight', header: t('占比'), numeric: true, hideBelow: 'md', hideUnder: 820,
      render: (row) => {
        if (row.kind !== 'position') return ''
        const bar = weightBar(position(row)!.weight_pct, heaviest)
        return (
          <span className="inline-flex min-w-16 flex-col items-stretch gap-1">
            {weight(row)}
            {bar !== null && (
              <span aria-hidden className="block h-[3px] overflow-hidden rounded-full bg-fg/[.08]">
                <span className="block h-full rounded-full bg-accent" style={{ width: bar }} />
              </span>
            )}
          </span>
        )
      },
      sortValue: (row) => (row.kind === 'position' ? barSize(position(row)!.weight_pct) : null),
    },
  ]

  const under = [...(laptop ? ['cost', 'pnlPct'] : []), ...(tight ? ['change', 'weight'] : [])]
  const beside = columns.filter((column) => !under.includes(column.key))

  // Two lines, about 60 px: the name and what it is worth, then the price, its change and today's result.
  const card = (row: HoldingRow) => {
    const quote = position(row)
    if (!quote) {
      return (
        <div className={cx('flex items-baseline justify-between gap-3 text-table', row.debt ? 'text-warn' : 'text-fg-2')}>
          <span>{row.name}</span>
          <span className={numeric}>{money(row.amount, row.currency)}</span>
        </div>
      )
    }
    return (
      <div className={numeric}>
        <div className="flex items-baseline justify-between gap-3 text-body">
          <span className="flex min-w-0 items-baseline gap-2">
            {row.ticker ? <StockLink ticker={row.ticker} name={row.name} /> : <span className="truncate font-medium text-fg">{row.name}</span>}
            {row.ticker && fired?.has(identityKey(row.ticker) ?? row.ticker) && <Badge tone="warn" className="shrink-0">{t('已触发')}</Badge>}
          </span>
          <span className="shrink-0 text-fg">{row.kind === 'closed' ? <span className="text-fg-3">{t('今日清仓')}</span> : money(quote.market_value, row.currency)}</span>
        </div>
        <div className="flex items-baseline justify-between gap-3 text-table">
          <span className="flex min-w-0 items-baseline gap-2">
            {quote.price === null ? <Unavailable title={quote.quote.reason ?? undefined} /> : <span className="text-fg-3">{price(row)}</span>}
            {quote.price !== null && change(row)}
            <QuoteWarning row={quote} today={today} midday={midday(quote)} />
          </span>
          <span className="shrink-0">{signed(money(quote.day_pnl, row.currency, true), quote.day_pnl)}</span>
        </div>
      </div>
    )
  }

  const accountHeader = (key: string) => {
    const summary = summaries.get(key)
    const item = byAccount.get(key)
    const parts = item ? cashParts(item) : []
    const isOpen = opened.includes(key)
    const times = summary?.marginDebtCny ? leverageText(summary.leverage) : null
    return (
      // As wide as the empty price columns next to it allow, without making the name column wider.
      <div className="sm:w-0">
        <div className="flex flex-col gap-0.5 py-1.5 sm:w-[21rem] min-[1180px]:w-[27rem]">
          <span className="flex flex-wrap items-baseline gap-x-2">
            {key}
            <span className="font-normal text-fg-3">
              {wrapText([
                t('{holdings} 项持仓', { holdings: summary?.holdings ?? 0 }), summary?.closedToday ? t('今日清仓 {closedToday}', { closedToday: summary.closedToday }) : '', summary?.missing ?? '',
              ].filter(Boolean).join(' · '))}
            </span>
            {summary?.quality === 'estimated' && <span className="text-caption font-normal text-warn" title={t('部分行情或汇率未经核实，账户合计为估算')}>{t('估算')}</span>}
            {summary && accountWeightsEstimated(summary, totalsQuality) && (
              <span className="text-caption font-normal text-warn" title={t('账户合计已核实；占比按组合合计计算，组合合计为估算（{totalsReason}）', { totalsReason: totalsReason ?? t('组合中有未经核实的价格或汇率') })}>{t('占比估算')}</span>
            )}
            {summary?.marginDebtCny && (
              <span className={cx('font-normal text-warn', numeric)}>
                {t('融资负债')}{' '}<LongValue value={fmtAmount(summary.marginDebtCny, 'CNY')} />
                {times && <span className="whitespace-nowrap">{' '}{t('· 杠杆')}{' '}<LongValue value={times} /></span>}
              </span>
            )}
          </span>
          {parts.length > 0 && (
            <button
              type="button"
              aria-expanded={isOpen}
              title={isOpen ? t('收起现金和基金') : t('展开现金和基金')}
              onClick={() => setOpened((current) => (current.includes(key) ? current.filter((name) => name !== key) : [...current, key]))}
              className={cx('-ml-1 flex w-fit max-w-full items-start gap-1 rounded-sm px-1 text-left text-caption font-normal text-fg-2 hover:text-fg coarse:min-h-11 coarse:items-center', numeric, focusRing)}
            >
              <ChevronRight size={12} aria-hidden className={cx('mt-0.5 shrink-0 text-fg-3 transition-transform duration-[120ms] coarse:mt-0', isOpen && 'rotate-90')} />
              <DotLine
                className="gap-y-0"
                items={parts.map((part) => ({
                  key: `${part.key}${part.debt ? ':debt' : ''}`,
                  className: cx('whitespace-nowrap', part.debt && 'font-medium text-warn'),
                  node: <>{part.label && `${part.label} `}<LongValue plain value={part.amount} /></>,
                }))}
              />
            </button>
          )}
        </div>
      </div>
    )
  }

  return (
    <div id={HOLDINGS_ID} className="min-w-0 scroll-mt-20">
      <Panel
        padding="none"
        title={t('持仓')}
        description={data ? quotes.caption ?? undefined : <Skeleton w={200} className="my-1" />}
        actions={names.length > 1 ? (
          <Select
            size="sm"
            aria-label={t('显示账户')}
            className="w-36"
            value={account}
            onChange={(event) => setAccount(event.target.value)}
            options={[{ value: ALL, label: t('全部账户') }, ...names.map((name) => ({ value: name, label: name }))]}
          />
        ) : undefined}
      >
        <DataTable
          caption={t('持仓')}
          columns={beside}
          rows={shown}
          rowKey={(row) => row.key}
          loading={!data}
          mobile="cards"
          card={card}
          onRowClick={open}
          rowClassName={(row) => cx(phone && 'py-2', row.kind === 'closed' && 'text-fg-2', isBalance(row) && 'cursor-default') || undefined}
          rowActions={phone ? undefined : (row) => (isHolding(row) && row.ticker ? <RowActions row={row} readOnlyReason={readOnlyReason} /> : null)}
          rowActionsIn="name"
          groupBy={{
            key: (row) => row.account,
            header: accountHeader,
            summary: (key) => {
              const summary = summaries.get(key)
              if (!summary) return {}
              return {
                day: signed(<LongValue value={fmtAmount(summary.dayPnlCny, 'CNY', { signed: true })} />, summary.dayPnlCny),
                value: summary.totalCny === null ? <Unavailable /> : <LongValue value={fmtAmount(summary.totalCny, 'CNY')} />,
                pnl: signed(<LongValue value={fmtAmount(summary.totalPnlCny, 'CNY', { signed: true })} />, summary.totalPnlCny),
              }
            },
          }}
          footer={t('港股、美股按原币显示；账户行为人民币合计（含现金和基金，减去融资负债），按当前汇率折算。今日盈亏不含分红和单独记录的费用。')}
        />
      </Panel>
    </div>
  )
}
