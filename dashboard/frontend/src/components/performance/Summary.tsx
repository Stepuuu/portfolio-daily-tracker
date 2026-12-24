import { Fragment } from 'react'
import { Skeleton, StatStrip, cx, numeric, wrapText, type StatProps } from '@/components/ui'
import { StockLink } from '@/components/stock'
import { fmtAmount, fmtRatio, toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { fmtWan } from '@/lib/trackerFormat'
import { absolute, headline, type Late } from '@/features/performance/sources'
import { pointsText, ratioText } from '@/features/performance/series'
import { BENCHES, rangeWords, startsLate, type Bench } from '@/features/performance/view'
import type { BenchmarkPayload, ContributionPayload, PerformancePayload } from '@/services/performance'

export interface HeadlineProps {
  data: ContributionPayload | undefined
  /** The period the data is about, in words. */
  period: string
  /** The days at its end without a holdings snapshot. */
  late: Late | null
  loading: boolean
  busy: boolean
}

/** What made the result, in one sentence. Nothing at all when the sources could not be read. */
export function Headline({ data, period, late, loading, busy }: HeadlineProps) {
  if (loading) {
    return (
      <div role="status" className="flex h-6 items-center max-sm:h-12">
        <span className="sr-only">正在找出盈亏来源</span><Skeleton w="60%" h={14} />
      </div>
    )
  }
  const parts = headline(data, period, late)
  if (!parts) return null
  return (
    <p
      data-headline="" aria-busy={busy || undefined}
      className={cx('max-w-[72rem] text-body leading-6 text-fg-2 transition-opacity duration-[120ms]', busy && 'opacity-60')}
    >
      {parts.map((part, index) => {
        if (part.kind === 'text') return <Fragment key={index}>{wrapText(part.text)}</Fragment>
        if (part.kind === 'stock') return <StockLink key={index} ticker={part.ticker} name={part.name} className="inline overflow-visible whitespace-normal" />
        const shown = fmtWan(part.bare ? absolute(part.value) : part.value, { signed: !part.bare })
        return (
          <span key={index} title={shown.full} className={cx('whitespace-nowrap font-medium', numeric, pnlTextClass(toneOf(part.value)))}>{shown.text}</span>
        )
      })}
    </p>
  )
}

export interface BenchmarkState {
  bench: Bench
  data: BenchmarkPayload | undefined
  loading: boolean
  /** Why there is no index, in words. */
  failure: string | null
}

export const benchName = (bench: Bench) => BENCHES.find((item) => item.value === bench)?.label ?? bench

/** Said wherever the index is compared with. */
export const INDEX_NOTE = '大盘为价格指数，不含股息，按本币计'

function excessStat({ bench, data, loading, failure }: BenchmarkState): StatProps {
  const name = benchName(bench)
  const label = `超额（对${name}）`
  if (loading) return { label, value: '…', note: `正在读取${name}` }
  if (failure !== null || !data || data.excess === null) return { label, value: null, note: failure ?? data?.reason ?? `没有${name}的数据` }
  return {
    label, value: pointsText(data.excess), sub: '个百分点', tone: 'auto',
    note: `${name} ${ratioText(data.return)}${data.complete ? '' : `（指数只到 ${data.points[data.points.length - 1]?.session}，按同一天比）`} · ${INDEX_NOTE}`,
  }
}

/** The five figures of the period. 当前回撤 belongs to the whole history: it is the same for every period. */
export function Figures({ data, benchmark, busy }: { data: PerformancePayload; benchmark: BenchmarkState; busy: boolean }) {
  const { summary, drawdown, current_drawdown: now, range } = data
  const until = data.points[data.points.length - 1]?.date ?? '—'
  const atPeak = now.days_since_peak === 0
  const late = startsLate(range) !== null && (range.key !== 'all' || data.account !== null)
  const who = `${data.account ? ` · ${data.account}` : ''}${late ? '，从这一天起才有记录' : ''}`
  const items: StatProps[] = [
    {
      label: '收益金额', size: 'display', tone: 'auto',
      value: summary.pnl.value === null ? null : fmtAmount(summary.pnl.value, 'CNY', { signed: true }),
      note: summary.pnl.reason ?? `${range.base_date ?? '—'} 收盘至 ${until}${who}`,
    },
    {
      label: '收益率（时间加权）', tone: 'auto', value: summary.twr.value === null ? null : fmtRatio(summary.twr.value, { signed: true }),
      note: summary.twr.reason ?? '去掉入金、出金的影响',
    },
    ...(benchmark.bench === 'none' ? [] : [excessStat(benchmark)]),
    {
      label: '当前回撤', tone: 'auto', value: now.value === null ? null : fmtRatio(now.value),
      note: now.reason ?? (atPeak ? '就在历史最高点' : `距历史最高点 ${now.peak_date}，${now.days_since_peak} 天`),
    },
    {
      label: '区间最大回撤', tone: 'auto', value: summary.max_drawdown.value === null ? null : fmtRatio(summary.max_drawdown.value),
      note: summary.max_drawdown.reason
        ?? (drawdown.peak_date && drawdown.trough_date
          ? `${drawdown.peak_date} → ${drawdown.trough_date}${drawdown.recovered_date ? '，已收复' : ''}`
          : '这段时间没有回撤'),
    },
  ]
  return (
    <div aria-busy={busy || undefined} className={cx('min-w-0 transition-opacity duration-[120ms]', busy && 'opacity-60')}>
      <StatStrip ariaLabel={`${rangeWords(range.key === 'custom' ? (range.from ?? '').slice(0, 7) : range.key)}的收益与回撤`} items={items} />
    </div>
  )
}
