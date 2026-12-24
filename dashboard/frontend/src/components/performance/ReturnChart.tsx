import { useMemo } from 'react'
import { ArrowDown } from 'lucide-react'
import {
  Button, ChartFrame, MethodNote, SegmentedControl, TimeSeries, cx, numeric, useMediaQuery, wrapText, type ChartLegendItem, type SeriesLine,
} from '@/components/ui'
import { axisAmount, axisRatio, fmtDateTime } from '@/lib/format'
import { fmtWan } from '@/lib/trackerFormat'
import { amountText, benchmarkSeries, dayDetails, dayMarks, performanceSeries, qualityNotes, ratioText } from '@/features/performance/series'
import type { ChartView } from '@/features/performance/view'
import type { PerformancePayload } from '@/services/performance'
import { CHART_ID } from './hooks'
import { INDEX_NOTE, benchName, type BenchmarkState } from './Summary'

const VIEWS: { value: ChartView; label: string }[] = [{ value: 'return', label: '收益率' }, { value: 'assets', label: '净资产' }]
const signedAxis = (value: number) => axisRatio(value, { signed: true })

/** The strip under the returns and its gap: the other view gives that space to the plot, so switching moves nothing. */
const STRIP = 76

/** How the lines are worked out, and where they come from. */
function Method({ data, benchmark }: { data: PerformancePayload; benchmark: BenchmarkState }) {
  const index = benchmark.bench === 'none' ? undefined : benchmark.data
  return (
    <MethodNote align="end">
      <p>收益率把每天的结果连乘（时间加权）：入金和出金不会抬高或压低这条线。当日的入金按收盘后到账计算，是近似。</p>
      <p>收益率以净资产为底，融资放大的部分也在里面。</p>
      <p>回撤是离这段时间最高点的距离。{INDEX_NOTE}。</p>
      <p>周末生成的记录算在那一周的周五。</p>
      {data.generated_at && <p>来源：每日收盘后保存的记录，最近一次在 {fmtDateTime(data.generated_at)}。</p>}
      {index?.source && <p>{benchName(benchmark.bench)}：{index.source}{index.fetched_at ? `，${fmtDateTime(index.fetched_at)} 读取` : ''}。</p>}
    </MethodNote>
  )
}

export interface ReturnChartProps {
  data: PerformancePayload
  busy: boolean
  benchmark: BenchmarkState
  onRetryBenchmark: () => void
  chart: ChartView
  onChart: (chart: ChartView) => void
  /** The chosen day, when it lies in the period. */
  date: string | null
  onSelect: (date: string) => void
  /** Brings the holdings of the chosen day into view. */
  onShowDay: () => void
}

/** The period as a line: the return with the index and the drawdown, or net assets over the money put in. */
export function ReturnChart({ data, busy, benchmark, onRetryBenchmark, chart, onChart, date, onSelect, onShowDay }: ReturnChartProps) {
  const phone = useMediaQuery('(max-width: 639px)')
  const points = data.points
  const series = useMemo(() => performanceSeries(points), [points])
  const marks = useMemo(() => dayMarks(points), [points])
  const index = useMemo(() => (benchmark.bench === 'none' ? null : benchmarkSeries(benchmark.data, points)), [benchmark.bench, benchmark.data, points])
  const selected = date === null ? -1 : points.findIndex((point) => point.source_date === date)
  const last = points[points.length - 1]
  const own = data.account ?? '我的组合'
  const name = benchName(benchmark.bench)
  const assets = chart === 'assets'

  const lines = useMemo<SeriesLine[]>(() => (assets
    ? [{ id: 'value', label: '净资产', tone: 'own', ...series.value }, { id: 'contributed', label: '累计净投入', tone: 'basis', ...series.contributed }]
    : [{ id: 'own', label: own, tone: 'own', ...series.returns }, ...(index ? [{ id: 'index', label: name, tone: 'benchmark' as const, ...index }] : [])]
  ), [assets, series, own, index, name])
  const legend: ChartLegendItem[] = !last ? [] : assets
    ? [
      { id: 'value', label: '净资产', tone: 'own', value: amountText(last.value) },
      { id: 'contributed', label: '累计净投入', tone: 'basis', value: amountText(last.contributed) },
    ]
    : [
      { id: 'own', label: own, tone: 'own', value: series.returns.display[points.length - 1] },
      ...(index ? [{ id: 'index', label: name, tone: 'benchmark' as const, value: ratioText(benchmark.data!.return) }] : []),
    ]

  const chosen = selected >= 0 ? points[selected] : null
  const notes = qualityNotes(data)
  const drawable = points.length > 1
  return (
    <div id={CHART_ID} role="group" aria-label="走势" tabIndex={-1} className="min-w-0 outline-none">
      <ChartFrame
        title={assets ? '净资产走势' : '收益率走势'}
        state={drawable ? 'ready' : 'empty'}
        message="这段时间只有一条记录，还画不出走势。"
        busy={busy}
        hasUnder={drawable && !assets}
        height={!drawable ? 120 : assets ? (phone ? 180 : 240) + STRIP : undefined}
        readoutFigures={assets ? 4 : 5}
        legend={drawable ? legend : undefined}
        actions={(
          <>
            <Method data={data} benchmark={benchmark} />
            <SegmentedControl size="sm" ariaLabel="图表内容" options={VIEWS} value={chart} onChange={onChart} />
          </>
        )}
        note={drawable && (chosen ? (
          <p className={cx('flex min-h-6 flex-wrap items-center gap-x-2', numeric)}>
            <span>已选 <span className="whitespace-nowrap">{chosen.date}</span>：当日 {fmtWan(chosen.pnl, { signed: true }).text}（{ratioText(chosen.return)}）</span>
            <Button size="sm" variant="ghost" icon={ArrowDown} className="-my-1.5" onClick={onShowDay}>看这一天的持仓</Button>
          </p>
        ) : <p className="flex min-h-6 items-center text-fg-3">点一天，看那天的持仓和每只股票的盈亏。</p>)}
        caption={drawable && (
          <div className="flex flex-col gap-1">
            {!assets && benchmark.failure !== null && (
              <p role="alert" className="flex flex-wrap items-center gap-x-2 text-warn">
                {name}没有读到：{benchmark.failure}
                <Button size="sm" variant="ghost" className="-my-1.5" onClick={onRetryBenchmark}>重试</Button>
              </p>
            )}
            {notes.length > 0 && <p>{wrapText(`${notes.join('；')}。`)}</p>}
          </div>
        )}
      >
        <TimeSeries
          label={assets ? '净资产与累计净投入' : index ? `累计收益率与${name}` : '累计收益率'}
          dates={series.dates}
          lines={lines}
          baseline={assets ? undefined : { value: 0, label: '起点' }}
          markers={marks}
          under={assets ? undefined : { label: '回撤', ...series.drawdown }}
          formatAxis={assets ? axisAmount : signedAxis}
          selected={selected >= 0 ? selected : null}
          onSelect={(at) => onSelect(points[at].source_date)}
          details={(at) => dayDetails(points[at], at === 0)}
        />
      </ChartFrame>
    </div>
  )
}
