// The method's net value against holding the same stock and the index, as the change against the capital, and under
// it the method's drawdown (the service's daily `equity[].drawdown`). Above it what each earned, or why it is not
// there. The kit draws; the values under the cursor are the result's own.
import { useMemo } from 'react'
import { ChartFrame, LineKey, LongValue, TimeSeries, cx, numeric, type LineTone, type SeriesLine } from '@/components/ui'
import { axisRatio } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { chartData, type Series } from '@/features/backtest/chart'
import { changeOf } from '@/features/backtest/compare'
import { comparisons, gapFigure, pctText, type Comparison } from '@/features/backtest/result'
import type { RunResult } from '@/features/backtest/types'
import { language, t } from '@/lib/i18n'

const TONE: Record<Series['key'], LineTone> = { strategy: 'own', same_stock: 'basis', index: 'benchmark' }
const signedAxis = (value: number) => axisRatio(value, { signed: true })

/** What each line earned, or 不可用 with the reason; the chart's legend at the same time. */
function ComparisonItem({ item, drawn }: { item: Comparison; drawn: boolean }) {
  return (
    <div className="min-w-0" data-comparison={item.key}>
      <dt className="flex min-w-0 items-center gap-2 text-table text-fg-2">
        {drawn && <LineKey tone={TONE[item.key]} />}
        <span className={cx('min-w-0', language() === 'zh' && 'truncate')}>{item.label}</span>
      </dt>
      <dd className="text-table">
        {item.value === null
          ? <><span className="text-body text-fg-3">{t('不可用')}</span><span className="block text-caption text-fg-3">{item.reason}</span></>
          : <LongValue value={item.value} className={cx('text-body font-medium', numeric, pnlTextClass(item.tone))} />}
      </dd>
    </div>
  )
}

export function EquityChart({ result }: { result: RunResult }) {
  const data = useMemo(() => chartData(result), [result])
  const facts = result.facts
  const lines = useMemo<SeriesLine[]>(() => data.series.map((series) => ({
    id: series.key, label: series.label, tone: TONE[series.key],
    values: series.values.map((value) => (value === null ? null : value - 1)),
    display: series.values.map((value) => { const change = changeOf(value); return change === null ? null : gapFigure(change).text }),
  })), [data])
  const under = useMemo(() => ({
    label: t('回撤'), values: data.drawdown, display: data.drawdown.map((value) => (value === null ? null : pctText(value))),
  }), [data])
  const when = facts.max_drawdown_peak && facts.max_drawdown_trough ? t('（{peak} → {trough}）', { peak: facts.max_drawdown_peak, trough: facts.max_drawdown_trough }) : ''
  const enough = data.dates.length > 1
  return (
    <div data-chart="equity" className="min-w-0">
      <ChartFrame
        title={t('净值走势')}
        state={enough ? 'ready' : 'empty'}
        message={t('不足两个交易日，画不出走势。')}
        hasUnder
        readoutFigures={lines.length + 1}
        caption={(
          <span data-chart="drawdown" className={numeric}>
            {t('相对本金的涨跌。一直持有是同一只股票、同样本金和费用，第一天买入拿到最后；指数不扣费用。回撤是从此前最高点下跌的幅度，最大回撤 {drawdown}{when}。', { drawdown: pctText(facts.max_drawdown), when })}
          </span>
        )}
      >
        <dl className="mb-3 grid min-w-0 gap-x-6 gap-y-2 sm:grid-cols-3">
          {comparisons(result).map((item) => <ComparisonItem key={item.key} item={item} drawn={data.series.some((series) => series.key === item.key)} />)}
        </dl>
        <TimeSeries
          label={t('净值走势，相对本金的涨跌')}
          dates={data.dates}
          lines={lines}
          baseline={{ value: 0, label: t('本金') }}
          under={under}
          formatAxis={signedAxis}
        />
      </ChartFrame>
    </div>
  )
}
