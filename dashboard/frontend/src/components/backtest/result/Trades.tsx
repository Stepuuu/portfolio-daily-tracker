// 交易: whether a few trades made the result, what each went through, and every trade with the reason it ended. A column of the first picture
// keeps its trades in the table; a trade, wherever it is clicked, is shown on the chart.
import { useMemo, useState } from 'react'
import { CalendarClock } from 'lucide-react'
import { cx, numeric } from '@/components/ui'
import { fmtNumber, fmtPct } from '@/lib/format'
import type { RunResult3 } from '@/features/backtest/contract'
import { sortTrades, tradesIn, type Order } from '@/features/backtest/result3'
import { t, tc } from '@/lib/i18n'
import type { Jump } from './jump'
import { Alone, CARD, Figures, Gain, Pair, Part } from './parts'
import { TradeHistogram, binText } from './TradeHistogram'
import { TradeRanges } from './TradeRanges'
import { TradeTable, type TradeFilter } from './TradeTable'
import { Unfilled } from './Unfilled'

const share = (value: number | null) => (value === null ? '—' : fmtPct(value, { ratio: true, digits: 0 })) // exact-ok: a rough share, with its range beside it
const times = (value: number | null) => (value === null ? '—' : t('{count} 倍', { count: String(value).replace(/^(\d+\.\d{2})\d+$/, '$1') }))
/** Fewer than these are read faster in the table than in a picture. */
const PICTURED = 3

/** What the rules want at the next open, in one line of the service: it says itself that this is no advice. */
export function NextOrder({ text }: { text: string }) {
  return (
    <p data-next-order="" className={cx(CARD, 'flex items-start gap-2 px-4 py-2.5 text-body text-fg', numeric)}>
      <CalendarClock size={16} aria-hidden className="mt-0.5 shrink-0 text-accent" />{text}
    </p>
  )
}

export function Trades({ result, jump, selected }: { result: RunResult3; jump: Jump; selected: number | null }) {
  const { trades, trade_stats: stats, core, unfilled } = result
  const [filter, setFilter] = useState<TradeFilter>({ kind: 'all' })
  const [order, setOrder] = useState<Order>({ key: 'no', down: true })
  const row = core.strategy
  const done = row.closed_trades ?? trades.filter(({ open }) => !open).length
  const shown = useMemo(() => {
    const kept = filter.kind === 'bin' ? tradesIn(trades, stats.bins, filter.at)
      : filter.kind === 'won' ? trades.filter(({ pnl }) => pnl > 0) : filter.kind === 'lost' ? trades.filter(({ pnl }) => pnl <= 0) : trades
    return sortTrades(kept, order)
  }, [trades, stats.bins, filter, order])
  const next = result.next_order ? <NextOrder text={result.next_order.text} /> : null
  if (!trades.length) {
    return (
      <div className="flex min-w-0 flex-col gap-4">
        {next}
        <Alone>{t('一次都没有买入')}</Alone>
        <Unfilled unfilled={unfilled} jump={jump} />
      </div>
    )
  }
  return (
    <div className="flex min-w-0 flex-col gap-4">
      {next}
      <div className={cx(CARD, 'px-4 py-3')}><Figures
        label={t('交易的数字')}
        items={[
          { name: t('做完的笔数'), value: done, more: trades.some(({ open }) => open) ? t('另有 1 笔还拿着') : undefined },
          ...(done === 0 ? [] : [
            {
              name: tc('trade', '胜率'), says: t('赚钱的笔数占多少。后面是真实胜率大约在哪里：笔数越少，范围越宽。'), value: share(row.win_rate),
              more: row.win_low === null || row.win_high === null ? undefined : t('{low} 到 {high}', { low: share(row.win_low), high: share(row.win_high) }),
            },
            { name: t('平均一笔'), value: <Gain value={stats.average} />, more: stats.median === null ? undefined : <>{t('中间的一笔')} <Gain value={stats.median} /></> },
            { name: t('赚的平均赚'), value: <Gain value={stats.average_win} /> },
            { name: t('亏的平均亏'), value: <Gain value={stats.average_loss} /> },
            { name: tc('trade', '盈亏比'), says: t('赚的一笔平均赚的钱，是亏的一笔平均亏的钱的几倍。胜率低的方法要靠它。'), value: times(stats.payoff) },
            { name: t('总赚比总亏'), says: t('所有赚的钱加起来，是所有亏的钱的几倍。小于 1 就是亏。'), value: times(stats.profit_factor) },
            { name: t('平均拿几天'), value: stats.average_days === null ? '—' : t('{count} 天', { count: fmtNumber(stats.average_days, { digits: 0 }) }) }, // exact-ok: days, roughly
          ]),
        ]}
      /></div>
      {done >= PICTURED && (
        <Pair>
          <Part title={t('每笔赚亏的分布')} note={t('点一根柱子，下面只看这些')}>
            <TradeHistogram bins={stats.bins} chosen={filter.kind === 'bin' ? filter.at : null} onChoose={(at) => setFilter(at === null ? { kind: 'all' } : { kind: 'bin', at })} />
          </Part>
          <Part title={t('拿着的时候')} says={t('一根竖线是一笔交易：从买入后最差的时候，到最好的时候；点是最后的结果。点离上端很远，就是赚过又还回去了。')} note={t('最差、最好和最后')}>
            <TradeRanges trades={trades} selected={selected} onPick={jump.trade} />
          </Part>
        </Pair>
      )}
      <TradeTable
        result={result} rows={shown} order={order} onOrder={setOrder} filter={filter} onFilter={setFilter} selected={selected} onPick={jump.trade}
        chosen={filter.kind === 'bin' ? binText(stats.bins[filter.at]) : null}
      />
      <Unfilled unfilled={unfilled} jump={jump} />
    </div>
  )
}
