// The stocks of a search or a comparison: one chip that opens a list to tick, with the person's holdings and the stored stocks, and
// a field for any other.
import { useQuery } from '@tanstack/react-query'
import { ChevronDown } from 'lucide-react'
import { Button, Checkbox, Popover, cx, focusRing, numeric } from '@/components/ui'
import { codeOf, isIndex, listOrder, nameOf, sameStock, stockKey } from '@/features/backtest/bars3'
import { CATALOG_KEY, fetchCatalog } from '@/services/backtest'
import { t } from '@/lib/i18n'
import { useHoldings, type Holdings } from '../hooks'
import { StockField } from '../data/StockField'
import { CHIP, WRONG } from './look'

export interface Stocks { names: Map<string, string>; stored: { ticker: string; name: string }[]; holdings: Holdings }

/** What can be ticked, and the names of codes. */
export function useStocks(desk: boolean): Stocks {
  const holdings = useHoldings(desk)
  const catalog = useQuery({ queryKey: CATALOG_KEY, queryFn: ({ signal }) => fetchCatalog(signal), staleTime: 60_000 })
  const stored = listOrder(catalog.data?.items ?? []).filter((item) => !isIndex(item)).map((item) => ({ ticker: item.ticker, name: nameOf(item) }))
  return { names: new Map([...stored.map(({ ticker, name }) => [stockKey(ticker), name] as const), ...[...holdings.names].map(([ticker, name]) => [stockKey(ticker), name] as const)]), stored, holdings }
}

export const stockName = (stocks: Pick<Stocks, 'names'>, ticker: string): string => stocks.names.get(stockKey(ticker)) ?? codeOf(ticker)

export interface StockSetProps {
  tickers: string[]
  onChange: (tickers: string[]) => void
  stocks: Stocks
  desk: boolean
  /** How many go into one search. */
  most: number
  wrong: boolean
}

/** So that a long name leaves room for how many there are. */
const brief = (name: string) => (name.length > 14 ? `${name.slice(0, 13).trimEnd()}…` : name)

export function StockSet({ tickers, onChange, stocks, desk, most, wrong }: StockSetProps) {
  const { holdings, stored } = stocks
  const name = (ticker: string) => stockName(stocks, ticker)
  const label = tickers.length === 0 ? t('选股票') : tickers.length <= 2 ? tickers.map(name).join(t('、')) : t('{name} 等 {count} 只', { name: brief(name(tickers[0])), count: tickers.length })
  const full = tickers.length >= most
  const own = holdings.usable.map(({ ticker }) => ticker)
  const isOwn = (ticker: string) => own.some((item) => sameStock(item, ticker))
  // One line for each stock, whatever code it goes by; the one that was chosen keeps its own.
  const listed = [...new Map([...stored.map(({ ticker }) => ticker), ...own, ...tickers].map((ticker) => [stockKey(ticker), ticker])).values()]
  const order = (ticker: string) => (tickers.includes(ticker) ? 0 : isOwn(ticker) ? 1 : 2)
  listed.sort((a, b) => order(a) - order(b))
  const tick = (ticker: string) => onChange(tickers.includes(ticker) ? tickers.filter((item) => item !== ticker) : [...tickers, ticker])
  // The list comes first: a field with the cursor in it would open its own list over this one.
  return (
    <Popover
      label={t('选股票')} className="w-[min(20rem,calc(100vw-16px))]"
      trigger={(
        <button type="button" data-chip="tickers" title={tickers.map(name).join(t('、')) || t('选股票')} className={cx(CHIP, wrong && WRONG, focusRing)}>
          <span className="truncate font-medium">{label}</span>
          {tickers.length === 1 && name(tickers[0]) !== codeOf(tickers[0]) && <span className={cx('text-fg-3', numeric)}>{codeOf(tickers[0])}</span>}
          <ChevronDown size={13} aria-hidden className="shrink-0 text-fg-3" />
        </button>
      )}
    >
      <div className="flex flex-col gap-2">
        <ul className="-mx-2 empty:hidden max-h-[min(20rem,50vh)] overflow-y-auto">
          {listed.map((ticker) => (
            <li key={ticker} className="flex h-8 min-w-0 items-center gap-2 rounded-md px-2 hover:bg-surface-2 coarse:h-11">
              <Checkbox
                className="min-w-0 flex-1" checked={tickers.includes(ticker)} disabled={full && !tickers.includes(ticker)} onChange={() => tick(ticker)}
                label={<span className="flex min-w-0 items-baseline gap-2 text-table"><span className="truncate">{name(ticker)}</span><span className={cx('text-caption text-fg-3', numeric)}>{codeOf(ticker)}</span></span>}
              />
              {isOwn(ticker) && <span className="shrink-0 text-caption text-fg-3">{t('持仓')}</span>}
            </li>
          ))}
          {holdings.refused.map((item) => (
            <li key={item.ticker} title={item.refused ?? undefined} className="flex h-8 min-w-0 items-center gap-2 px-2 text-table text-fg-3">
              <Checkbox className="min-w-0 flex-1" checked={false} disabled label={<span className="truncate text-table">{item.name}</span>} /><span className="max-w-[45%] shrink-0 truncate text-caption">{item.refused}</span>
            </li>
          ))}
        </ul>
        <StockField desk={desk} autoFocus={listed.length === 0} label={t('加一只股票')} placeholder={desk ? t('加一只：代码或名称') : undefined} onPick={(ticker) => { if (!tickers.some((item) => sameStock(item, ticker)) && !full) onChange([...tickers, ticker]) }} />
        <div className="flex items-center gap-2">
          <p className={cx('flex-1 text-caption text-fg-3', numeric)}>{t('已选 {count} / {most}', { count: tickers.length, most })}</p>
          {tickers.length > 0 && <Button size="sm" variant="ghost" onClick={() => onChange([])}>{t('清空')}</Button>}
          {most > 6 && tickers.length < Math.min(most, stored.length) && <Button size="sm" onClick={() => onChange(listed.slice(0, most))}>{t('全选')}</Button>}
          {own.length > 1 && <Button size="sm" onClick={() => onChange(own.slice(0, most))}>{t('用我的持仓')}</Button>}
        </div>
      </div>
    </Popover>
  )
}
