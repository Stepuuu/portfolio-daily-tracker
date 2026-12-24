// The instrument's price over the run (the closes it traded on, adjusted as the run was) with a marker
// per fill: a buy below its price, a sale above it, the end mark hollow in amber (a valuation, not a
// sale), an order that did not fill as a hollow circle on that day's close. Hover or the arrow keys
// show a marker's date, side, price, quantity and reason. In the kit's frame, on its axes and ticks; buy
// and sell are not gains or losses, so they are told apart by shape, not by red and green.
import { useMemo, useState, type KeyboardEvent } from 'react'
import { CHART_AXIS, CHART_TOP, ChartFrame, cx, numeric, usePlotHeight, useWidth } from '@/components/ui'
import { crisp, dateTicks, evenLabels, labelWidth, valueAxis } from '@/lib/chart'
import { axisNumber } from '@/lib/format'
import { drawnPrices, markerAt, markerOffset, priceData, priceGeometry, type PriceMarker } from '@/features/backtest/chart'
import { adjustInline, endMarkOf, markerCounts, markerLines, priceSummary } from '@/features/backtest/result'
import type { RunResult } from '@/features/backtest/types'
import { t } from '@/lib/i18n'

/** Room for a marker's shape above the highest and below the lowest price. */
const PAD = 14

/** A marker's shape around (x, y): buys point up from below, sales point down from above. */
function Shape({ marker, x, y, active }: { marker: PriceMarker; x: number; y: number; active: boolean }) {
  if (marker.kind === 'unfilled') {
    return <circle cx={x} cy={y} r={active ? 5 : 4} fill="none" strokeWidth={1.5} className="stroke-fg-3" />
  }
  const middle = y + markerOffset(marker)
  const tip = middle > y ? middle - 4.5 : middle + 4.5
  const base = middle > y ? middle + 4.5 : middle - 4.5
  const points = `${x.toFixed(1)},${tip.toFixed(1)} ${(x - 5).toFixed(1)},${base.toFixed(1)} ${(x + 5).toFixed(1)},${base.toFixed(1)}` // exact-ok: pixels
  if (marker.kind === 'end_mark') return <polygon points={points} fill="none" strokeWidth={active ? 2 : 1.5} className="stroke-warn" />
  return <polygon points={points} strokeWidth={active ? 1.5 : 0} className={marker.kind === 'buy' ? 'fill-accent stroke-fg' : 'fill-fg stroke-accent'} />
}

function LegendShape({ kind }: { kind: PriceMarker['kind'] }) {
  return (
    <svg width={12} height={12} aria-hidden className="shrink-0">
      {kind === 'unfilled' ? <circle cx={6} cy={6} r={4} fill="none" strokeWidth={1.5} className="stroke-fg-3" />
        : kind === 'buy' ? <polygon points="6,1 1,11 11,11" className="fill-accent" />
          : kind === 'sell' ? <polygon points="6,11 1,1 11,1" className="fill-fg" />
            : <polygon points="6,11 1,1 11,1" fill="none" strokeWidth={1.5} className="stroke-warn" />}
    </svg>
  )
}

function Plot({ result }: { result: RunResult }) {
  const data = useMemo(() => priceData(result), [result])
  const [box, width] = useWidth()
  const [active, setActive] = useState<number | null>(null)
  const plot = usePlotHeight()
  const facts = result.facts
  const axis = useMemo(() => valueAxis(drawnPrices(data), { label: axisNumber }), [data])
  const labels = evenLabels(axis?.ticks.map(axisNumber) ?? [])
  const gutter = Math.max(28, ...labels.map(labelWidth)) + 10
  const plotWidth = Math.max(0, width - gutter)
  const height = CHART_TOP + plot + CHART_AXIS
  const geometry = useMemo(() => (axis && plotWidth > 0 ? priceGeometry(data, plotWidth, CHART_TOP + plot, PAD, axis) : null), [data, axis, plotWidth, plot])
  const ticks = useMemo(() => dateTicks(data.dates, Math.max(2, Math.floor(plotWidth / 68))), [data, plotWidth]) // exact-ok: how many labels fit
  const endMark = endMarkOf(result)
  const markers = data.markers
  const count = data.dates.length

  const onKeyDown = (event: KeyboardEvent) => {
    if (!markers.length) return
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      event.preventDefault()
      const step = event.key === 'ArrowLeft' ? -1 : 1
      setActive((current) => Math.max(0, Math.min(markers.length - 1, current === null ? (step > 0 ? 0 : markers.length - 1) : current + step)))
    } else if (event.key === 'Home' || event.key === 'End') {
      event.preventDefault()
      setActive(event.key === 'Home' ? 0 : markers.length - 1)
    } else if (event.key === 'Escape' && active !== null) {
      event.stopPropagation()
      setActive(null)
    }
  }
  const current = active === null ? null : markers[active] ?? null
  const reading = current ? markerLines(current, facts, endMark) : null
  const at = current && geometry ? geometry.x(current.index) : 0

  return (
    <div ref={box} className="relative min-w-0" style={{ minHeight: height }}>
      {geometry && axis ? (
        <svg
          width={width}
          height={height}
          role="img"
          tabIndex={0}
          aria-label={priceSummary(data, facts)}
          onMouseMove={(event) => {
            const rect = event.currentTarget.getBoundingClientRect()
            setActive(markerAt(markers, geometry, event.clientX - rect.left, event.clientY - rect.top))
          }}
          onMouseLeave={() => setActive(null)}
          onBlur={() => setActive(null)}
          onKeyDown={onKeyDown}
          className="block overflow-visible rounded-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
        >
          {axis.ticks.map((tick, index) => {
            const y = crisp(geometry.y(tick))
            return (
              <g key={tick}>
                <line x1={0} x2={plotWidth} y1={y} y2={y} strokeWidth={1} className="stroke-line" />
                <text x={plotWidth + 10} y={y} dy="0.35em" className={cx('fill-fg-3 text-caption', numeric)}>{labels[index]}</text>
              </g>
            )
          })}
          {ticks.map((tick, index) => (
            <text
              key={tick.index}
              x={geometry.x(tick.index)}
              y={height - 6}
              textAnchor={index === 0 && geometry.x(tick.index) < 24 ? 'start' : plotWidth - geometry.x(tick.index) < 24 ? 'end' : 'middle'}
              className={cx('fill-fg-3 text-caption', numeric)}
            >
              {tick.label}
            </text>
          ))}
          <path d={geometry.path} fill="none" strokeWidth={1.5} strokeLinejoin="round" className="stroke-fg-3" />
          {current && <line x1={crisp(at)} x2={crisp(at)} y1={CHART_TOP} y2={CHART_TOP + plot} strokeWidth={1} className="stroke-line-input" />}
          {/* Orders that did not fill underneath, the fills on top of them. */}
          {[true, false].map((under) => markers.map((marker, index) => ((marker.kind === 'unfilled') === under ? (
            <g key={index} data-marker={marker.kind} data-side={marker.side} data-date={marker.date}>
              <Shape marker={marker} x={geometry.x(marker.index)} y={geometry.y(marker.value)} active={index === active} />
            </g>
          ) : null)))}
        </svg>
      ) : (
        <p className="py-8 text-table text-fg-3">{count < 2 ? t('不足两个交易日，画不出价格走势。') : ' '}</p>
      )}
      {geometry && reading && (
        <div
          role="status"
          data-marker-reading
          className={cx('pointer-events-none absolute top-1 z-10 flex max-w-64 flex-col gap-0.5 rounded-md border border-line bg-surface-3 px-3 py-2 text-caption text-fg-2 shadow-overlay', numeric)}
          style={at > plotWidth / 2 ? { right: width - at + 12 } : { left: at + 12 }}
        >
          <span className="font-medium text-fg">{reading.title}</span>
          {reading.lines.map((line) => <span key={line} className="whitespace-normal">{line}</span>)}
        </div>
      )}
    </div>
  )
}

export function PriceChart({ result }: { result: RunResult }) {
  const counts = useMemo(() => markerCounts(priceData(result)), [result])
  const facts = result.facts
  const available = Boolean(result.prices?.length)
  const marks = [
    t('买入 {count} 次', { count: counts.buy }), t('卖出 {count} 次', { count: counts.sell }),
    counts.endMark > 0 && t('期末估值 {count} 次', { count: counts.endMark }),
    counts.unfilled > 0 && t('没有成交 {count} 个', { count: counts.unfilled }),
    counts.undrawn > 0 && t('{count} 个日期不在价格数据里，没有画出', { count: counts.undrawn }),
  ].filter(Boolean).join(' · ')
  return (
    <div data-chart="price" className="min-w-0">
      <ChartFrame
        title={t('价格与买卖点')}
        state={available ? 'ready' : 'empty'}
        height={available ? undefined : 48}
        message={t('不可用：这条结果里没有价格数据（较早保存的记录没有这一项）。')}
        caption={available && (
          <span className={numeric}>
            {t('{marks}。收盘价为{adjust}价，和成交价同一口径；悬停或用方向键查看每个点。', { marks, adjust: adjustInline(facts.adjust) })}
          </span>
        )}
      >
        <ul aria-label={t('图例')} className="mb-2 flex flex-wrap items-center gap-x-5 gap-y-1 text-table text-fg-2">
          <li className="inline-flex items-center gap-1.5"><span aria-hidden className="inline-block h-0.5 w-4 bg-fg-3" />{t('收盘价')}</li>
          <li className="inline-flex items-center gap-1.5"><LegendShape kind="buy" />{t('买入')}</li>
          <li className="inline-flex items-center gap-1.5"><LegendShape kind="sell" />{t('卖出')}</li>
          {counts.endMark > 0 && <li className="inline-flex items-center gap-1.5"><LegendShape kind="end_mark" />{t('期末估值（没有卖出）')}</li>}
          {counts.unfilled > 0 && <li className="inline-flex items-center gap-1.5"><LegendShape kind="unfilled" />{t('没有成交')}</li>}
        </ul>
        <Plot result={result} />
      </ChartFrame>
    </div>
  )
}
