// 股票: the list as chips, each with its way out, a field for the next one, and the two lists the app already knows.
import { useQuery } from '@tanstack/react-query'
import { X } from 'lucide-react'
import { Button, Select, cx, focusRing, numeric } from '@/components/ui'
import { MOST, onlyStocks, withStocks, without, type Picked, type PortfolioForm } from '@/features/backtest/portfolio/form'
import { stockWord } from '@/features/backtest/portfolio/words'
import { holdingsOf } from '@/features/backtest/holdings'
import { todayQuery } from '@/services/today'
import { WATCHLIST_KEY, fetchWatchlist } from '@/services/watchlist'
import { t } from '@/lib/i18n'
import { useHoldings, type Holdings } from '../hooks'
import { usePortfolioForm } from './store'
import { StockField } from '../data/StockField'

export interface OwnLists {
  holdings: Holdings
  accounts: { name: string; stocks: ReturnType<typeof holdingsOf> }[]
  accountValues: Map<string, number>
  watched: Picked[]
  /** What the holdings are worth in yuan, by stock: today's shares of a list. */
  values: Map<string, number>
  loading: boolean
}

/** What the person has and what he watches; indexes cannot be bought. */
export function useOwnLists(desk: boolean): OwnLists {
  const holdings = useHoldings(desk)
  const scoped = usePortfolioForm((state) => state.account)
  const today = useQuery({ ...todayQuery, enabled: desk })
  const accounts = (desk ? today.data?.accounts ?? [] : []).map((account) => ({
    name: account.name,
    stocks: holdingsOf({ accounts: [account] }).filter((stock) => holdings.usable.some((item) => item.ticker === stock.ticker)),
  })).filter((account) => account.stocks.length > 0)
  const watch = useQuery({ queryKey: [...WATCHLIST_KEY, 'names'], queryFn: ({ signal }) => fetchWatchlist({ quotes: false, signal }), enabled: desk, staleTime: 60_000, retry: 1 })
  const watched = (watch.data?.items ?? []).filter(({ ticker }) => !ticker.startsWith('IDX:')).map(({ ticker, name }) => ({ ticker, name }))
  const values = new Map([...holdings.usable, ...holdings.refused].map(({ ticker, value }) => [ticker, Number(value ?? 0)])) // exact-ok: only for parts in whole per cent
  const selected = accounts.find((item) => item.name === scoped)
  const accountValues = selected ? new Map(selected.stocks.map((item) => [item.ticker, Number(item.value ?? 0)])) : values // exact-ok: weights shown as percentages
  return { holdings, watched, values, accounts, accountValues, loading: holdings.loading || (desk && watch.isPending) }
}

const CHIP = 'inline-flex h-7 min-w-0 max-w-full items-center rounded-md border border-line-input/40 bg-surface pl-2 text-table text-fg coarse:h-9'

export function StocksLine({ form, names, own, desk, onChange, problem }: {
  form: PortfolioForm; names: Record<string, string>; own: OwnLists; desk: boolean; onChange: (form: PortfolioForm) => void; problem?: string
}) {
  const { tickers } = form
  const { account, selectAccount } = usePortfolioForm()
  const word = (ticker: string) => stockWord(ticker, names[ticker])
  const { holdings, watched, values, accounts } = own
  const load = (stocks: Picked[], source = '', parts = values) => {
    selectAccount(source)
    onChange(onlyStocks(form, stocks, parts))
  }
  return (
    <div className="flex min-w-0 flex-col gap-2">
      {tickers.length > 0 && (
        <ul aria-label={t('选好的股票')} className="flex min-w-0 flex-wrap gap-1.5">
          {tickers.map((ticker) => (
            <li key={ticker} data-stock={ticker} className={CHIP}>
              <span className="truncate">{word(ticker)}</span>
              <button type="button" aria-label={t('去掉{name}', { name: word(ticker) })} onClick={() => onChange(without(form, [ticker]))} className={cx('ml-0.5 grid h-full w-7 shrink-0 place-items-center rounded-md text-fg-3 hover:text-fg coarse:w-9', focusRing)}>
                <X size={13} aria-hidden />
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="flex min-w-0 flex-wrap items-center gap-2">
        {tickers.length < MOST && (
          <div className="w-52 max-w-full max-sm:w-full">
            <StockField desk={desk} label={t('加股票')} placeholder={desk ? t('加股票：代码或名称') : undefined} onPick={(ticker, name) => onChange(withStocks(form, [{ ticker, name }]))} />
          </div>
        )}
        {holdings.usable.length > 1 && <Button size="sm" onClick={() => load(holdings.usable)}>{t('用我的持仓')}</Button>}
        {accounts.length > 1 && (
          <Select size="sm" className="!w-44" aria-label={t('按账户载入持仓')} value={account}
                  options={[{ value: '', label: t('按账户载入持仓') }, ...accounts.map(({ name, stocks }) => ({ value: name, label: t('{name} · {count} 只', { name, count: stocks.length }) }))]}
                  onChange={(event) => {
                    const choice = event.target.value
                    const picked = accounts.find((item) => item.name === choice)?.stocks
                    if (!picked) return load(holdings.usable)
                    const parts = new Map(picked.map((item) => [item.ticker, Number(item.value ?? 0)])) // exact-ok: weights shown as percentages
                    load(picked, choice, parts)
                  }} />
        )}
        {watched.length > 1 && <Button size="sm" onClick={() => load(watched)}>{t('用自选股')}</Button>}
        <p className={cx('text-table text-fg-3', numeric)}>{t('{count} 只，最多 {most} 只', { count: tickers.length, most: MOST })}</p>
      </div>
      {holdings.usable.length > MOST && <p className="text-caption text-fg-3">{t('持仓超过 {most} 只，载入时按市值从高到低取前 {most} 只。', { most: MOST })}</p>}
      {holdings.refused.map((stock) => <p key={stock.ticker} className="text-caption text-warn">{word(stock.ticker)} · {stock.refused}</p>)}
      {holdings.problem && <p className="text-table text-warn">{t('读不到持仓：{problem}', { problem: holdings.problem })}</p>}
      {problem && <p role="alert" className="text-table text-warn">{problem}</p>}
    </div>
  )
}
