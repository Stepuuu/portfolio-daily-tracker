// 买卖当时 on the stock page: his trades of one stock against what had been published on each of those days. The panel reads the answer of the
// server and the daily bars, keeps which trade is chosen, and puts the picture, the line under it and the card together. It never says that an
// announcement moved the price, and never what to do.
import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { MethodNote, Panel, QueryState, SegmentedControl, Skeleton, cx, useMediaQuery, useWidth } from '@/components/ui'
import { barsRefreshMs, barsStaleMs, barsToFetch } from '@/features/market/candles'
import { isUnadjusted, splitAdjusted, type Split } from '@/features/market/splits'
import { outside, pricesOf, reachable, wantsYears, windowOf, tradeSlot } from '@/features/facts/model'
import type { Level, Timeline, Trade } from '@/features/facts/types'
import { nextText, underLines } from '@/features/facts/words'
import { FACTS_STATUS_KEY, fetchFactsStatus, fetchTimeline, timelineKey } from '@/services/facts'
import { barsKey, fetchBars } from '@/services/market'
import { sameTicker } from '@/lib/instrument'
import { t } from '@/lib/i18n'
import { EventsDialog } from './EventsDialog'
import { FactsCard } from './FactsCard'
import { FactsPlot, plotHeight } from './FactsPlot'
import { LineParts } from './lines'

const NARROW = 560
type Range = '1y' | '3y'

export interface TradeFactsProps {
  ticker: string
  name: string
  /** The splits his ledger has, for a source whose prices are as traded. */
  splits: Split[]
}

export function TradeFacts({ ticker, name, splits }: TradeFactsProps) {
  const query = useQuery({ queryKey: timelineKey(ticker), queryFn: ({ signal }) => fetchTimeline(ticker, signal), staleTime: 5 * 60_000, retry: false })
  const phone = useMediaQuery('(max-width: 639px)')
  const [range, setRange] = useState<Range>('1y')
  const long = range === '3y' && !phone
  return (
    <Panel
      title={t('买卖当时')}
      description={t('竖线左边是那天已经公布的，右边变淡的是后来才有的。时间相近，不代表有关。')}
      actions={(
        <>
          <Method />
          {!phone && <SegmentedControl size="sm" ariaLabel={t('时间范围')} options={[{ value: '1y', label: t('1年') }, { value: '3y', label: t('3年') }]} value={range} onChange={setRange} />}
        </>
      )}
    >
      <QueryState query={query} what={t('买卖当时')} skeleton={<div style={{ height: plotHeight(phone) + (phone ? 600 : 340) }}><Skeleton lines={3} /></div>}>
        {() => <Body facts={query.data!} name={name} splits={splits} long={long} />}
      </QueryState>
    </Panel>
  )
}

function Method() {
  return (
    <MethodNote align="end">
      <p>{t('收入和净利润是公司自己公布的「年初至期末」同比增速。左栏只放能证明是当时公布的数：来源从公布起没有改过。证明不了就只写是哪份财报。')}</p>
      <p>{t('账本只记日期，不记时间。沪深和港股早上 9 点以前公布的，算「那天已经公布」；9 点以后、当天还能买卖时公布的，算「先后不明」；再晚的算后来。美股盘前盘后也能买卖，所以纽约时间凌晨 4 点到晚上 8 点公布的都算「先后不明」。')}</p>
      <p>{t('价格线用的是上面日线的收盘价：数据源能调整的，按分红和拆股调整过。')}</p>
    </MethodNote>
  )
}

function Body({ facts, name, splits, long }: { facts: Timeline; name: string; splits: Split[]; long: boolean }) {
  const [box, width] = useWidth()
  const [picked, setPicked] = useState<string | null>(null)
  const [titles, setTitles] = useState<Level | null>(null)
  const days = barsToFetch(long || wantsYears(facts) ? '3y' : '1y')
  const query = useQuery({
    queryKey: barsKey(facts.ticker, days), queryFn: ({ signal }) => fetchBars(facts.ticker, days, signal), retry: false, placeholderData: (previous) => previous,
    staleTime: (current) => barsStaleMs(current.state.data), refetchInterval: (current) => barsRefreshMs(current.state.data),
  })
  const status = useQuery({ queryKey: FACTS_STATUS_KEY, queryFn: ({ signal }) => fetchFactsStatus(signal), staleTime: 5 * 60_000, retry: false })
  const { bars, adjusted } = useMemo(() => {
    if (!query.data) return { bars: null, adjusted: false }
    const raw = isUnadjusted(query.data)
    const own = raw ? splitAdjusted(query.data.bars, splits) : { bars: query.data.bars, applied: [] }
    return { bars: own.bars, adjusted: !raw || own.applied.length > 0 }
  }, [query.data, splits])
  const prices = useMemo(() => bars && pricesOf(bars), [bars])
  const reach = useMemo(() => prices && reachable(facts.trades, prices), [facts.trades, prices])
  // Without prices every trade still has its card.
  const trades = reach ? reach.trades : facts.trades
  const trade: Trade | null = trades.find((item) => item.id === picked) ?? trades[trades.length - 1] ?? null
  const choose = (item: Trade) => setPicked(item.id)

  const narrow = width > 0 && width < NARROW
  const shown = useMemo(() => {
    if (!prices || !reach || !prices.days.length) return null
    const slot = trade && tradeSlot(trade.day, prices.days)
    const [from, to] = windowOf(prices.days.length, typeof slot === 'number' ? slot : null, long)
    return { from: prices.days[from], to: prices.days[to - 1], early: reach.early, bare: reach.bare }
  }, [prices, reach, trade, long])
  const next = nextText(status.data?.stocks.find((stock) => sameTicker(stock.ticker, facts.ticker))?.next ?? null, facts.to)
  return (
    <div ref={box} className="flex min-w-0 flex-col gap-3">
      {next && <p className="text-table text-fg-2">{next}</p>}
      <QueryState query={query} what={t('日线')} skeleton={<div style={{ height: plotHeight(narrow) }} />}>
        {() => (width > 0 && prices ? <FactsPlot facts={facts} prices={prices} trade={trade} width={width} long={long} name={name} onChoose={choose} /> : <div style={{ height: plotHeight(narrow) }} />)}
      </QueryState>
      <div className={cx('flex flex-col gap-0.5 text-caption text-fg-3')}>
        {underLines(facts, shown).map((line, at) => <p key={at}><LineParts line={line} onTitles={setTitles} /></p>)}
      </div>
      {trade && (
        <FactsCard facts={facts} trades={trades} trade={trade} narrow={narrow} onChoose={choose} onTitles={setTitles}
                   adjusted={adjusted && outside(trade, bars?.find((bar) => bar.date === trade.day))} />
      )}
      <EventsDialog facts={facts} name={name} level={titles} onClose={() => setTitles(null)} />
    </div>
  )
}
