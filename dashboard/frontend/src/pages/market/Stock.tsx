// One stock, one page (/stock?ticker=EXCH:CODE): where every stock name, search result, alert and index leads. The
// quote and what to do with it, the candle chart with the owner's own trades and price levels, how those trades
// worked out, the position, plans, alerts, backtests and reports. An index has no position and no trades; the
// research-only mode shows the quote, the chart and backtests.
import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { Search } from 'lucide-react'
import { EmptyState, Page, PageHeader, Panel, cx, useMediaQuery } from '@/components/ui'
import { codeOf } from '@/lib/instrument'
import { stockTicker } from '@/features/market/stock'
import { hasPrice } from '@/features/market/watchlist'
import { TradeFacts } from '@/components/facts/TradeFacts'
import { InstrumentCombobox } from '@/components/inputs/InstrumentCombobox'
import { StockChart } from '@/components/market/StockChart'
import { StockActionBar, StockHeader, backtestLink } from '@/components/market/StockHeader'
import { AlertSection, BacktestSection, PositionPanel, RecordPanel, SideSection } from '@/components/market/StockSections'
import { useStock } from '@/components/market/useStock'
import { PlanSection } from '@/components/plans/PlanSection'
import { StockReports } from '@/components/reports/StockReports'
import { useAppMode } from '@/components/shell/useAppMode'
import { usePageTitle } from '@/components/shell/usePageTitle'
import { stockHref } from '@/components/stock'
import { StockTrades } from '@/components/trades/StockTrades'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

/** Another stock, by code or name. */
function StockSearch({ autoFocus = false }: { autoFocus?: boolean }) {
  const navigate = useNavigate()
  const [text, setText] = useState('')
  return (
    <InstrumentCombobox
      value={text}
      onValueChange={setText}
      onPick={(choice) => { if (choice.ticker) navigate(stockHref(choice.ticker)) }}
      pickFirstOnEnter
      ariaLabel={t('查找股票')}
      placeholder={t('代码或名称，如 600519 / 茅台 / 00700')}
      prefix={<Search size={16} aria-hidden />}
      autoFocus={autoFocus}
      className="w-full max-w-md"
    />
  )
}

/**
 * `#trades` (from 交易复盘): the page starts at the owner's trades. They arrive after the rest, so the place is kept
 * while the page grows, until the reader scrolls.
 */
function useTradesAnchor(target: { current: HTMLElement | null }, wanted: boolean) {
  useEffect(() => {
    const main = document.getElementById('main')
    const element = target.current
    if (!wanted || !main || !element) return
    const place = () => {
      if (element.offsetHeight > 0) main.scrollTop += element.getBoundingClientRect().top - main.getBoundingClientRect().top - 16
    }
    const observer = new ResizeObserver(place)
    const stop = () => observer.disconnect()
    observer.observe(element)
    if (element.parentElement?.parentElement) observer.observe(element.parentElement.parentElement)
    const over = ['wheel', 'touchstart', 'keydown', 'pointerdown'] as const
    over.forEach((name) => main.addEventListener(name, stop, { passive: true, once: true }))
    const timer = window.setTimeout(stop, 20_000)
    return () => {
      stop()
      window.clearTimeout(timer)
      over.forEach((name) => main.removeEventListener(name, stop))
    }
  }, [target, wanted])
}

function StockPage({ ticker }: { ticker: string }) {
  const phone = useMediaQuery('(max-width: 639px)')
  const { hash } = useLocation()
  const { lab } = useAppMode()
  const stock = useStock(ticker)
  const label = stock.name ?? ticker
  const trades = useRef<HTMLDivElement>(null)
  useTradesAnchor(trades, hash === '#trades' && stock.booked)
  usePageTitle(stock.name ?? codeOf(ticker))
  const unknown = !stock.index && !stock.quote.isPending && !stock.quote.isError && !hasPrice(stock.object) && stock.name === null && stock.ownEvents.length === 0
  // Not held and never traded: the few short sections stand in two even columns.
  const quiet = stock.held.length === 0 && stock.ownEvents.length === 0 && stock.trades.length === 0
  const backtests = <BacktestSection ticker={ticker} href={backtestLink(ticker, stock.held)} />
  return (
    <Page>
      <StockHeader ticker={ticker} stock={stock} />
      {unknown && (
        <div className="flex flex-col gap-2">
          <p className="text-table text-fg-2">{tx('没有取得 {ticker} 的名称和行情：代码可能写错了，或数据源暂时没有它。', { ticker })}</p>
          <StockSearch />
        </div>
      )}
      <StockChart ticker={ticker} name={label} stock={stock} />
      {stock.booked && !quiet && <TradeFacts ticker={ticker} name={label} splits={stock.splits} />}

      {stock.booked && (
        <div className={cx('grid min-w-0 gap-6 lg:grid-rows-[auto_1fr]', quiet ? 'lg:grid-cols-2' : 'lg:grid-cols-[minmax(0,1fr)_20rem] xl:grid-cols-[minmax(0,1fr)_22rem]')}>
          <div className={cx('min-w-0', !quiet && 'lg:col-start-2')}><PositionPanel stock={stock} /></div>
          <div className={cx('flex min-w-0 flex-col gap-6 lg:col-start-1', quiet ? 'lg:row-start-2' : 'lg:row-span-2 lg:row-start-1')}>
            <div id="trades" ref={trades} className="min-w-0 empty:hidden"><StockTrades ticker={ticker} /></div>
            <RecordPanel ticker={ticker} label={label} stock={stock} />
          </div>
          <div className={cx('flex min-w-0 flex-col gap-6 lg:col-start-2', quiet && 'lg:row-span-2 lg:row-start-1')}>
            <Panel padding="none" as="div" className="divide-y divide-line [&>div]:divide-y [&>div]:divide-line">
              <div className="px-4 py-3"><PlanSection ticker={ticker} /></div>
              <AlertSection ticker={ticker} label={label} stock={stock} />
              {backtests}
              {stock.watched?.note && (
                <SideSection title={t('自选备注')}><p className="whitespace-pre-wrap text-table text-fg">{stock.watched.note}</p></SideSection>
              )}
            </Panel>
            <StockReports ticker={ticker} />
          </div>
        </div>
      )}
      {stock.desk && stock.index && (
        <Panel padding="none" as="div" className="lg:max-w-[40rem]">
          <AlertSection ticker={ticker} label={label} stock={stock} />
          {stock.watched?.note && <SideSection title={t('自选备注')}><p className="whitespace-pre-wrap text-table text-fg">{stock.watched.note}</p></SideSection>}
        </Panel>
      )}
      {lab && !stock.index && <Panel padding="none" as="div" className="lg:max-w-[40rem]">{backtests}</Panel>}
      {stock.desk && phone && <StockActionBar ticker={ticker} label={label} stock={stock} />}
    </Page>
  )
}

export default function Stock() {
  const [params] = useSearchParams()
  const asked = params.get('ticker')?.trim() ?? ''
  const ticker = stockTicker(asked)
  if (ticker) return <StockPage key={ticker} ticker={ticker} />
  return <NoStock asked={asked} />
}

function NoStock({ asked }: { asked: string }) {
  usePageTitle(null)
  return (
    <Page>
      <PageHeader title={t('查找股票')} description={t('输入代码或名称，选中后打开它的行情、日线、持仓和你的买卖。')} />
      {asked && <EmptyState inline title={t('“{asked}” 不是可以识别的代码。', { asked: asked.slice(0, 40) })} description={t('写法是“交易所:代码”，如 SHA:600519、HKG:00700、NYSE:BRK.B。')} />}
      <StockSearch autoFocus />
    </Page>
  )
}
