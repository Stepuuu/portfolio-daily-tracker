// The person's own stocks and those with stored prices, one click each: the largest holding first, then what was looked at last. Everything
// else is typed into the bar.
import { cx, focusRing, numeric } from '@/components/ui'
import type { Catalog } from '@/features/backtest/contract'
import type { HoldingChoice } from '@/features/backtest/holdings'
import { sameStock } from '@/features/backtest/form3'
import { t } from '@/lib/i18n'

export interface Pick { ticker: string; name: string | null }

/** More than this is a list to search, not to look over. */
const MOST = 12

/** Stocks with stored prices that are not held, the last downloaded first; indices cannot be bought. */
export function seenStocks(items: Catalog['items'], held: string[]): Pick[] {
  return items.filter(({ ticker, kind }) => kind !== 'index' && !held.some((own) => sameStock(own, ticker)))
    .sort((a, b) => (b.fetched_at ?? '').localeCompare(a.fetched_at ?? '')).map(({ ticker, name }) => ({ ticker, name }))
}

export function StockStrip({ holdings, seen, chosen, onPick }: { holdings: HoldingChoice[]; seen: Pick[]; chosen: string; onPick: (pick: Pick) => void }) {
  const groups = [
    { title: t('持仓'), items: holdings.slice(0, MOST) },
    { title: t('看过的'), items: seen.slice(0, Math.max(3, MOST - holdings.length)) },
  ].filter(({ items }) => items.length > 0)
  if (!groups.length) return null
  return (
    <div className="relative -mr-4 flex min-w-0 items-center gap-x-5 overflow-x-auto pr-4 [mask-image:linear-gradient(to_right,#000_calc(100%-32px),transparent)] [scrollbar-width:none]">
      {groups.map(({ title, items }) => (
        <div key={title} role="group" aria-label={title} className="flex shrink-0 items-center gap-1">
          <span aria-hidden className="mr-1 text-caption text-fg-3">{title}</span>
          {items.map((item) => {
            const code = item.ticker.split(':')[1] ?? item.ticker
            const on = sameStock(item.ticker, chosen)
            return (
              <button
                key={item.ticker} type="button" aria-pressed={on} title={code} onClick={() => onPick(item)}
                className={cx('inline-flex h-7 max-w-[11rem] items-center whitespace-nowrap rounded-md px-2 text-table coarse:h-9', numeric, on ? 'bg-surface-3 font-medium text-fg ring-1 ring-inset ring-line-input' : 'text-fg-2 hover:bg-fg/[.06] hover:text-fg', focusRing)}
              >
                <span className="truncate">{item.name && item.name !== item.ticker ? item.name : code}</span>
              </button>
            )
          })}
        </div>
      ))}
    </div>
  )
}
