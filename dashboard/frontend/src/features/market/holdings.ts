// 我的持仓 on 行情: one row per listing, whichever accounts hold it, from `/api/today`. The figures of several accounts
// are added exactly (decimal strings); one that is unknown makes the sum unknown. Pure TypeScript.
import { identityOf, stockName } from '../../lib/instrument.ts'
import type { TodayRow } from '../today/types.ts'
import { sum } from './decimal.ts'
import { t } from '../../lib/i18n.ts'

export interface HeldStock {
  /** The listing identity. */
  key: string
  ticker: string
  name: string
  currency: string
  accounts: string[]
  /** Price, change and the quote behind them: the same in every account. */
  row: TodayRow
  quantity: string | null
  /** In the stock's own currency. */
  dayPnl: string | null
  totalPnl: string | null
  /** Of the whole portfolio, in percent. */
  weight: string | null
}

export function heldStocks(accounts: { name: string; positions: TodayRow[] }[] | undefined): HeldStock[] {
  const groups = new Map<string, { name: string; row: TodayRow }[]>()
  for (const account of accounts ?? []) {
    for (const row of account.positions) {
      const key = identityOf(row) ?? row.ticker
      groups.set(key, [...(groups.get(key) ?? []), { name: account.name, row }])
    }
  }
  return [...groups.entries()].map(([key, held]) => {
    const { row } = held[0]
    const total = (pick: (row: TodayRow) => string | null | undefined) => sum(held.map((item) => pick(item.row) ?? null))
    return {
      key, ticker: row.ticker, name: stockName(row.name, row.ticker), currency: row.currency, accounts: held.map((item) => item.name), row,
      quantity: total((item) => item.quantity), dayPnl: total((item) => item.day_pnl), totalPnl: total((item) => item.total_pnl),
      // The exact weights: rounded ones would add up to another figure than Today's.
      weight: total((item) => item.weight_pct_exact ?? item.weight_pct),
    }
  })
}

/** How the watchlist is ordered: as the person arranged it, or by today's change. */
export type WatchOrder = 'own' | 'gainers' | 'losers'

export const WATCH_ORDERS: { value: WatchOrder; label: string }[] = [
  { value: 'own', label: t('我的顺序') },
  { value: 'gainers', label: t('涨幅') },
  { value: 'losers', label: t('跌幅') },
]

/** The list in that order; items without a known change come last, in their own order. */
export function orderWatchlist<T extends { quote: { change_pct: string | null } | null }>(items: T[], order: WatchOrder): T[] {
  if (order === 'own') return items
  const change = (item: T) => (item.quote?.change_pct ? Number(item.quote.change_pct) : null) // exact-ok: the order only
  const factor = order === 'gainers' ? -1 : 1
  return items
    .map((item, index) => ({ item, index, value: change(item) }))
    .sort((a, b) => {
      if (a.value === null || b.value === null) return a.value === b.value ? a.index - b.index : a.value === null ? 1 : -1
      return factor * (a.value - b.value) || a.index - b.index
    })
    .map((entry) => entry.item)
}
