import { Fragment } from 'react'
import { Skeleton, StatStrip, cx, numeric, wrapText, type StatProps } from '@/components/ui'
import { StockLink } from '@/components/stock'
import { fmtAmount, fmtRatio, toneOf } from '@/lib/format'
import { t } from '@/lib/i18n'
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
        <span className="sr-only">{t('正在找出盈亏来源')}</span><Skeleton w="60%" h={14} />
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
export const INDEX_NOTE = t('大盘为价格指数，不含股息，按本币计')

function excessStat({ bench, data, loading, failure }: BenchmarkState): StatProps {
  const name = benchName(bench)
  const label = t('超额（对{name}）', { name })
  if (loading) return { label, value: '…', note: t('正在读取{what}', { what: name }) }
  if (failure !== null || !data || data.excess === null) return { label, value: null, note: failure ?? data?.reason ?? t('没有{name}的数据', { name }) }
  const own = `${name} ${ratioText(data.return)}`
  const cut = () => t('{index}（指数只到 {day}，按同一天比）', { index: own, day: data.points[data.points.length - 1]?.session })
  return {
    label, value: pointsText(data.excess), sub: t('个百分点'), tone: 'auto', note: `${data.complete ? own : cut()} · ${INDEX_NOTE}`,
  }
}

/** The five figures of the period. 当前回撤 belongs to the whole history: it is the same for every period. */
export function Figures({ data, benchmark, busy }: { data: PerformancePayload; benchmark: BenchmarkState; busy: boolean }) {
  const { summary, drawdown, current_drawdown: now, range } = data
  const until = data.points[data.points.length - 1]?.date ?? '—'
  const atPeak = now.days_since_peak === 0
  const late = startsLate(range) !== null && (range.key !== 'all' || data.account !== null)
  const span = { from: range.base_date ?? '—', until, account: data.account ? ` · ${data.account}` : '' }
  const items: StatProps[] = [
    {
      label: t('收益金额'), size: 'display', tone: 'auto',
      value: summary.pnl.value === null ? null : fmtAmount(summary.pnl.value, 'CNY', { signed: true }),
      note: summary.pnl.reason ?? (late ? t('{from} 收盘至 {until}{account}，从这一天起才有记录', span) : t('{from} 收盘至 {until}{account}', span)),
    },
    {
      label: t('收益率（时间加权）'), tone: 'auto', value: summary.twr.value === null ? null : fmtRatio(summary.twr.value, { signed: true }),
      note: summary.twr.reason ?? t('去掉入金、出金的影响'),
    },
    ...(benchmark.bench === 'none' ? [] : [excessStat(benchmark)]),
    {
      label: t('当前回撤'), tone: 'auto', value: now.value === null ? null : fmtRatio(now.value),
      note: now.reason ?? (atPeak ? t('就在历史最高点') : t('距历史最高点 {date}，{days} 天', { date: now.peak_date, days: now.days_since_peak })),
    },
    {
      label: t('区间最大回撤'), tone: 'auto', value: summary.max_drawdown.value === null ? null : fmtRatio(summary.max_drawdown.value),
      note: summary.max_drawdown.reason
        ?? (drawdown.peak_date && drawdown.trough_date
          ? drawdown.recovered_date
            ? t('{peak} → {trough}，已收复', { peak: drawdown.peak_date, trough: drawdown.trough_date })
            : `${drawdown.peak_date} → ${drawdown.trough_date}`
          : t('这段时间没有回撤')),
    },
  ]
  return (
    <div aria-busy={busy || undefined} className={cx('min-w-0 transition-opacity duration-[120ms]', busy && 'opacity-60')}>
      <StatStrip
        ariaLabel={t('{period}的收益与回撤', { period: rangeWords(range.key === 'custom' ? (range.from ?? '').slice(0, 7) : range.key) })} items={items}
      />
    </div>
  )
}
