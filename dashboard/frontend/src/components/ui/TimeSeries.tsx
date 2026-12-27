import { useContext, useId, useMemo } from 'react'
import {
  LIVE_NAME, areaPath, crisp, dateTicks, deepestDay, drawdownArea, evenLabels, labelWidth, linePath, liveNameOver, loneDays, placedTicks, stepAreaPath, stretches,
  valueAxis, xScale, yScale,
  type Point,
} from '@/lib/chart'
import { UNAVAILABLE } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import {
  CHART_AXIS, CHART_TOP, CHART_UNDER, FrameHeight, LINE_FILL, LINE_STROKE, LINE_WIDTH, LineKey, lineDash, usePlotHeight, type LineTone,
} from './ChartFrame'
import { ChartTip, ChartTipRow, dayLabel } from './ChartTip'
import { useCrosshair, useWidth } from './chartHooks'
import { cx, numeric } from './cx'
import { useMediaQuery } from './hooks'
import { t, tc } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

export interface SeriesLine {
  id: string
  label: string
  /** One value per date; null leaves a gap. Geometry only: what is printed comes from `display`. */
  values: Point[]
  /** The value of each day as the page formats it. Without it the axis format is used. */
  display?: (string | null)[]
  tone: LineTone
  dash?: boolean
}

export interface SeriesMarker {
  index: number
  /** flow: money in or out (a tick). estimated: that day is an estimate (an amber line on the axis). event: a diamond. */
  kind: 'flow' | 'estimated' | 'event'
  /** Read out with the day. */
  label: string
}

export interface SeriesDetail {
  label: string
  value: string
  /** 'auto' colours a signed profit or price move by its sign. */
  tone?: 'auto' | 'flat'
}

export interface SeriesLive {
  value: number
  /** The value as the page formats it. */
  display: string
  /** One word for what it is: "盘中", "现在". */
  label: string
}

export interface TimeSeriesProps {
  /** What the chart shows; read by screen readers. */
  label: string
  /** ISO dates, rising, one step each. */
  dates: string[]
  /** Text of a step, when the steps are not dates ("20 天"). `dates` then holds any strings, evenly spaced. */
  formatStep?: (step: string) => string
  /** The same under the axis, where the title has said already what is counted. */
  markStep?: (step: string) => string
  lines: SeriesLine[]
  /**
   * Where the owner's line stands right now, apart from the saved days: a ring after the line's end, joined to it
   * by dots and named on the plot. It can be read like a day and not selected.
   */
  live?: SeriesLive
  /** A light fill under the line. Only for a chart with one line. */
  area?: boolean
  /** A dashed reference across the plot (the start, a cost). */
  baseline?: { value: number; label: string }
  markers?: SeriesMarker[]
  /** What the key under the chart calls the marks; "资金进出", "事件" and "估算" by default. */
  markerNames?: Partial<Record<SeriesMarker['kind'], string>>
  /** A strip on the same days. Values at or below 0 hang from the top (a drawdown); others stand on the bottom. */
  under?: { label: string; values: Point[]; display?: (string | null)[] }
  /** Text of an axis mark: `axisAmount`, `axisRatio` or `axisNumber` from lib/format.ts. */
  formatAxis: (value: number) => string
  /** Plot height in pixels. Default: the ChartFrame's, else 240 (180 on a phone). */
  height?: number
  /** A day that stays marked (the one the page shows below). */
  selected?: number | null
  onSelect?: (index: number) => void
  /** More lines for a day's readout ("当日盈亏", "入金"). */
  details?: (index: number) => SeriesDetail[]
  className?: string
}

const MARKER_NAME: Record<SeriesMarker['kind'], string> = { flow: t('资金进出'), estimated: t('估算'), event: t('事件') }
const KINDS: SeriesMarker['kind'][] = ['flow', 'event', 'estimated']

/** Room after the last saved day for the ring of the live value. */
const LIVE_ROOM = 28
const RING = 4

const diamond = (x: number, y: number, r: number) => `M${x} ${y - r}L${x + r} ${y}L${x} ${y + r}L${x - r} ${y}Z`

function MarkerKey({ kind }: { kind: SeriesMarker['kind'] }) {
  return (
    <svg aria-hidden width={12} height={10} className="shrink-0">
      {kind === 'flow' && <line x1={6} x2={6} y1={1} y2={9} strokeWidth={1.5} className="stroke-fg-2" />}
      {kind === 'event' && <path d={diamond(6, 5, 4)} className="fill-fg-2" />}
      {kind === 'estimated' && <line x1={0} x2={12} y1={5} y2={5} strokeWidth={2} className="stroke-warn" />}
    </svg>
  )
}

/**
 * The one time series: up to a few lines over trading days, 3 or 4 gridlines with round values on the right,
 * month marks below, an optional strip on the same days. Read a day with the mouse, a sideways drag on a
 * touch screen, or the arrow keys (Home, End, Page Up / Down, Esc). Days without a value break the line. On a
 * phone the day's figures stand above the plot, the last day's when none is being read.
 */
export function TimeSeries({
  label, dates, formatStep, markStep = formatStep, lines, live, area = false, baseline, markers, markerNames, under, formatAxis, height, selected = null, onSelect,
  details, className,
}: TimeSeriesProps) {
  const [box, width] = useWidth()
  const phone = useMediaQuery('(max-width: 639px)')
  const framed = useContext(FrameHeight)
  const plot = usePlotHeight(height ?? framed)
  const clipId = useId()
  const count = dates.length

  const text = (line: SeriesLine, index: number): string => {
    const shown = line.display?.[index]
    if (shown !== undefined && shown !== null) return shown
    const value = line.values[index]
    return value === null || value === undefined ? UNAVAILABLE : formatAxis(value)
  }

  const axis = useMemo(
    () => valueAxis(lines.flatMap((line) => line.values.slice(0, count)), {
      include: [baseline?.value, live?.value].filter((value): value is number => value !== undefined), label: formatAxis,
    }),
    [lines, count, baseline?.value, live?.value, formatAxis], // eslint-disable-line react-hooks/exhaustive-deps
  )
  const tickLabels = evenLabels(axis?.ticks.map(formatAxis) ?? [])
  const gutter = Math.max(28, ...tickLabels.map(labelWidth)) + 10
  // The gridlines run to `gridWidth`; the saved days end before it when there is a live value.
  const gridWidth = Math.max(0, width - gutter)
  const plotWidth = Math.max(0, gridWidth - (live ? LIVE_ROOM : 0))
  const liveX = gridWidth - RING - 1
  const strip = under ? CHART_UNDER.gap + CHART_UNDER.height : 0
  const total = CHART_TOP + plot + strip + CHART_AXIS

  const drawn = useMemo(() => {
    if (!axis || plotWidth <= 0) return null
    const x = xScale(count, plotWidth)
    const scale = yScale(axis, plot)
    const y = (value: number) => CHART_TOP + scale(value)
    const floor = CHART_TOP + plot
    return {
      x, y, floor,
      paths: lines.map((line) => {
        const values = line.values.slice(0, count)
        const lone = loneDays(values)
        let last = values.length - 1
        while (last >= 0 && values[last] === null) last -= 1
        return { path: linePath(values, x, y), lone, last }
      }),
      area: area && lines.length === 1 ? areaPath(lines[0].values.slice(0, count), x, y, floor) : null,
    }
  }, [axis, plotWidth, plot, count, lines, area])

  const ticks = useMemo(() => {
    const marks = dateTicks(dates, Math.max(2, Math.floor(plotWidth / 68))) // exact-ok: how many labels fit
    return markStep ? marks.map(({ index }) => ({ index, label: markStep(dates[index]) })) : marks
  }, [dates, plotWidth, markStep])

  const { index: at, bind } = useCrosshair({ count, width: plotWidth, tail: live ? LIVE_ROOM : 0, onSelect, start: selected })
  const stepName = (index: number) => (formatStep ? formatStep(dates[index]) : dates[index])

  // ------------------------------------------------------------------ the strip under the plot
  const stripTop = CHART_TOP + plot + CHART_UNDER.gap
  const hanging = under ? under.values.every((value) => value === null || value <= 0) : false
  const drop = under && hanging ? drawdownArea(under.values.slice(0, count), plotWidth, CHART_UNDER.height) : null
  const peak = under && !hanging ? Math.max(0, ...under.values.filter((value): value is number => value !== null)) : 0
  const standing = under && !hanging && peak > 0 && plotWidth > 0
    ? stepAreaPath(under.values.slice(0, count), plotWidth, (value) => stripTop + CHART_UNDER.height * (1 - value / peak), stripTop + CHART_UNDER.height)
    : null
  const underText = (index: number): string => {
    const shown = under?.display?.[index]
    if (shown !== undefined && shown !== null) return shown
    const value = under?.values[index]
    return value === null || value === undefined ? UNAVAILABLE : formatAxis(value)
  }
  const extreme = under ? (hanging ? deepestDay(under.values.slice(0, count)) : peak > 0 ? under.values.indexOf(peak) : null) : null

  // ------------------------------------------------------------------ words
  const summary = useMemo(() => {
    if (!count) return t('{label}：没有数据。', { label })
    const parts = lines.map((line) => {
      let low = -1
      let high = -1
      line.values.slice(0, count).forEach((value, index) => {
        if (value === null) return
        if (low < 0 || value < (line.values[low] as number)) low = index
        if (high < 0 || value > (line.values[high] as number)) high = index
      })
      if (low < 0) return t('{label} 没有数据', { label: line.label })
      return t('{label} 期末 {text}，最高 {text2}（{stepName}），最低 {text3}（{stepName2}）', { label: line.label, text: text(line, count - 1), text2: text(line, high), stepName: stepName(high), text3: text(line, low), stepName2: stepName(low) })
    })
    if (under && extreme !== null) parts.push(t('{label} {hangingPart} {underText}（{stepName}）', { label: under.label, hangingPart: hanging ? t('最深') : tc('peak', '最高'), underText: underText(extreme), stepName: stepName(extreme) }))
    if (live) parts.push(`${live.label} ${live.display}`)
    return t('{label}，{stepName} 至 {stepName2}：{list}。', { label, stepName: stepName(0), stepName2: stepName(count - 1), list: parts.join(t('；')) })
  }, [label, dates, lines, live, under, extreme, formatStep]) // eslint-disable-line react-hooks/exhaustive-deps

  const shownMarkers = (markers ?? []).filter((marker) => marker.index >= 0 && marker.index < count)
  const kinds = KINDS.filter((kind) => shownMarkers.some((marker) => marker.kind === kind))

  if (!count || (width > 0 && !axis)) {
    return (
      <div ref={box} className={cx('flex min-w-0 items-center justify-center text-table text-fg-3', className)} style={{ height: total }}>
        {t('这段时间没有数据。')}
      </div>
    )
  }

  const own = lines.find((line) => line.tone === 'own') ?? lines[0]
  const cursor = (index: number, active: boolean) => {
    if (!drawn) return null
    const x = crisp(index === count ? liveX : drawn.x(index))
    return (
      <g>
        <line x1={x} x2={x} y1={CHART_TOP} y2={drawn.floor} strokeWidth={1} className={active ? 'stroke-line-input' : 'stroke-accent'} />
        {under && <line x1={x} x2={x} y1={stripTop} y2={stripTop + CHART_UNDER.height} strokeWidth={1} className={active ? 'stroke-line-input' : 'stroke-accent'} />}
        {lines.map((line) => {
          const value = line.values[index]
          return value === null || value === undefined ? null : (
            <circle key={line.id} cx={drawn.x(index)} cy={drawn.y(value)} r={4} strokeWidth={2} className={cx(LINE_FILL[line.tone], 'stroke-surface')} />
          )
        })}
      </g>
    )
  }

  // The day in words: for the readout, and for a screen reader on every step.
  const markersOn = (index: number) => shownMarkers.filter((marker) => marker.index === index)
  const spoken = (index: number): string => {
    if (live && index === count) return t('{label}：{label2} {display}', { label: live.label, label2: own.label, display: live.display })
    return t('{formatStepPart}：{list}', { formatStepPart: formatStep ? stepName(index) : dayLabel(dates[index]), list: [
      ...lines.map((line) => `${line.label} ${text(line, index)}`),
      ...(under ? [`${under.label} ${underText(index)}`] : []),
      ...(details?.(index) ?? []).map((row) => `${row.label} ${row.value}`),
      ...markersOn(index).map((marker) => marker.label),
    ].join(t('，')) })
  }
  const readout = (at: number) => {
    if (!drawn) return null
    const today = markersOn(at)
    if (live && at === count) {
      return (
        <ChartTip x={liveX} plotWidth={gridWidth} width={width} date={live.label}>
          <ChartTipRow mark={<LineKey tone={own.tone} dash={own.dash} />} label={own.label} value={live.display} />
        </ChartTip>
      )
    }
    return (
      <ChartTip
        x={drawn.x(at)}
        plotWidth={plotWidth}
        width={width}
        date={stepName(at)}
        footer={today.length > 0 && (
          <ul className="flex flex-col gap-0.5 max-sm:flex-row max-sm:gap-3">
            {today.map((marker, index) => (
              <li key={index} className="flex items-center gap-2 max-sm:gap-1"><MarkerKey kind={marker.kind} />{marker.label}</li>
            ))}
          </ul>
        )}
      >
        {lines.map((line) => (
          <ChartTipRow key={line.id} mark={<LineKey tone={line.tone} dash={line.dash} />} label={line.label} value={text(line, at)} />
        ))}
        {under && (
          <ChartTipRow
            mark={(
              <svg aria-hidden width={16} height={8} className={cx('shrink-0', hanging ? pnlTextClass('down') : 'text-fg-3')}>
                <rect width={16} height={8} rx={1} fill="currentColor" fillOpacity={0.4} />
              </svg>
            )}
            label={under.label}
            value={underText(at)}
          />
        )}
        {(details?.(at) ?? []).map((row, index) => (
          <ChartTipRow key={row.label} label={row.label} value={row.value} tone={row.tone} divided={index === 0} />
        ))}
      </ChartTip>
    )
  }

  const ownLast = own?.values[Math.max(0, count - 1)] ?? null
  const baseY = baseline && drawn ? crisp(drawn.y(baseline.value)) : 0
  const flowsAt = (kind: SeriesMarker['kind']) => shownMarkers.filter((marker) => marker.kind === kind).map((marker) => marker.index)
  const marked = selected !== null && selected >= 0 && selected < count ? selected : null
  const now = at ?? marked ?? count - 1

  // The live value: its height, where the own line ends, and the side of the ring its name fits on.
  const ownEnd = drawn && own ? drawn.paths[lines.indexOf(own)].last : -1
  const liveY = live && drawn ? drawn.y(live.value) : 0
  const endY = drawn && ownEnd >= 0 ? drawn.y(own.values[ownEnd] as number) : liveY
  // The room over the plot belongs to it; under the floor stand the dates.
  const liveOver = drawn !== null && liveNameOver({ live: liveY, end: endY, top: -4, floor: drawn.floor })

  return (
    <div className={cx('min-w-0 select-none', className)}>
      {/* On a phone a block above the plot, always there; else beside the crosshair, inside the box below. */}
      {phone && readout(now)}
      <div ref={box} className="relative min-w-0" style={{ height: total }}>
        {drawn && axis && (
          <svg width={width} height={total} role="img" aria-label={summary} className="block overflow-visible">
            <defs>
              <clipPath id={clipId}><rect x={-4} y={0} width={plotWidth + 8} height={drawn.floor} /></clipPath>
            </defs>
            {axis.ticks.map((tick, index) => {
              const y = crisp(drawn.y(tick))
              return (
                <g key={tick}>
                  <line x1={0} x2={gridWidth} y1={y} y2={y} strokeWidth={1} className="stroke-line" />
                  <text x={gridWidth + 10} y={y} dy="0.35em" className={cx('fill-fg-3 text-caption', numeric)}>{tickLabels[index]}</text>
                </g>
              )
            })}
            {/* The floor of the plot, unless the lowest gridline is as good as there. */}
            {drawn.floor - drawn.y(axis.ticks[0]) > 4 && (
              <line x1={0} x2={gridWidth} y1={crisp(drawn.floor)} y2={crisp(drawn.floor)} strokeWidth={1} className="stroke-line" />
            )}

            {marked !== null && marked !== at && cursor(marked, false)}

            <g clipPath={`url(#${clipId})`}>
              {drawn.area && <path d={drawn.area} fillOpacity={0.08} className={LINE_FILL[lines[0].tone]} />}
              {baseline && <line x1={0} x2={plotWidth} y1={baseY} y2={baseY} strokeWidth={1} strokeDasharray="4 4" className="stroke-fg-3" />}
              {/* The first line is the most important one: drawn last, on top. */}
              {lines.map((line, index) => (
                <g key={line.id}>
                  <path
                    d={drawn.paths[index].path}
                    fill="none"
                    strokeWidth={LINE_WIDTH[line.tone]}
                    strokeDasharray={lineDash(line.tone, line.dash)}
                    strokeLinejoin="round"
                    strokeLinecap={lineDash(line.tone, line.dash) ? 'butt' : 'round'}
                    className={LINE_STROKE[line.tone]}
                  />
                  {drawn.paths[index].lone.map((day) => (
                    <circle key={day} cx={drawn.x(day)} cy={drawn.y(line.values[day] as number)} r={3} className={LINE_FILL[line.tone]} />
                  ))}
                </g>
              )).reverse()}
              {ownEnd >= 0 && <circle cx={drawn.x(ownEnd)} cy={endY} r={3} className={LINE_FILL[own.tone]} />}
            </g>
            {live && (
              <g data-live="">
                {ownEnd >= 0 && (
                  <line
                    x1={drawn.x(ownEnd)} y1={endY} x2={liveX} y2={liveY}
                    strokeWidth={1.75} strokeLinecap="round" strokeDasharray="0.1 4" className={LINE_STROKE[own.tone]}
                  />
                )}
                <circle cx={liveX} cy={liveY} r={at === count ? RING + 1 : RING} strokeWidth={1.75} className={cx('fill-surface', LINE_STROKE[own.tone])} />
                {/* While it is being read, the readout names it. */}
                {at !== count && (
                  <text
                    x={gridWidth} y={liveY} dy={liveOver ? LIVE_NAME.over : LIVE_NAME.under} textAnchor="end" strokeWidth={3} paintOrder="stroke"
                    className="fill-fg-2 stroke-surface text-caption"
                  >
                    {live.label}
                  </text>
                )}
              </g>
            )}
            {baseline && (
              <text
                x={plotWidth - 6}
                y={baseY}
                dy={ownLast !== null && ownLast >= baseline.value ? 14 : -6}
                textAnchor="end"
                strokeWidth={3}
                paintOrder="stroke"
                className={cx('fill-fg-3 stroke-surface text-caption', numeric)}
              >
                {baseline.label}
              </text>
            )}

            {stretches(flowsAt('estimated')).map(([from, to]) => {
              const half = count > 1 ? plotWidth / (count - 1) / 2 : 6
              return (
                <line
                  key={from}
                  x1={Math.max(0, drawn.x(from) - half)}
                  x2={Math.min(plotWidth, drawn.x(to) + half)}
                  y1={drawn.floor}
                  y2={drawn.floor}
                  strokeWidth={2}
                  className="stroke-warn"
                />
              )
            })}
            {flowsAt('flow').map((index, key) => (
              <line key={key} x1={drawn.x(index)} x2={drawn.x(index)} y1={drawn.floor - 8} y2={drawn.floor - 1} strokeWidth={1.5} className="stroke-fg-2" />
            ))}
            {flowsAt('event').map((index, key) => (
              <path key={key} d={diamond(drawn.x(index), drawn.floor - 6, 4)} strokeWidth={1.5} paintOrder="stroke" className="fill-fg-2 stroke-surface" />
            ))}

            {under && (
              <g>
                <text x={0} y={stripTop - 9} className="fill-fg-3 text-caption">{under.label}</text>
                {extreme !== null && (
                  <text x={plotWidth} y={stripTop - 9} textAnchor="end" className={cx('fill-fg-3 text-caption', numeric)}>
                    {hanging ? t('最深') : tc('peak', '最高')} {underText(extreme)}
                  </text>
                )}
                {hanging && (
                  <g transform={`translate(0 ${stripTop})`}>
                    <line x1={0} x2={plotWidth} y1={0.5} y2={0.5} strokeWidth={1} className="stroke-line" />
                    {drop ? (
                      <g className={pnlTextClass('down')}>
                        <path d={drop.area} fill="currentColor" fillOpacity={0.16} />
                        <path d={drop.line} fill="none" stroke="currentColor" strokeWidth={1} strokeLinejoin="round" />
                      </g>
                    ) : (
                      <text x={0} y={18} className="fill-fg-3 text-caption">{tx('没有{label}', { label: under.label })}</text>
                    )}
                  </g>
                )}
                {!hanging && (
                  <g>
                    <line x1={0} x2={plotWidth} y1={crisp(stripTop + CHART_UNDER.height)} y2={crisp(stripTop + CHART_UNDER.height)} strokeWidth={1} className="stroke-line" />
                    {standing && <path d={standing} fillOpacity={0.3} className="fill-fg-3" />}
                  </g>
                )}
              </g>
            )}

            {placedTicks(ticks, drawn.x, width, count < 2).map((tick) => (
              <text key={tick.index} x={tick.x} y={total - 6} textAnchor={tick.anchor} className={cx('fill-fg-3 text-caption', numeric)}>
                {tick.label}
              </text>
            ))}

            {at !== null && cursor(at, true)}
          </svg>
        )}
        {drawn && (
          <div {...bind} aria-label={t('{label}，左右方向键逐日查看', { label })} aria-valuetext={spoken(now)} className={cx(bind.className, onSelect && 'cursor-pointer')} />
        )}
        {!phone && at !== null && readout(at)}
      </div>
      {kinds.length > 0 && (
        <ul aria-label={t('标记')} className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-caption text-fg-3">
          {kinds.map((kind) => (
            <li key={kind} className="inline-flex items-center gap-1.5"><MarkerKey kind={kind} />{markerNames?.[kind] ?? MARKER_NAME[kind]}</li>
          ))}
        </ul>
      )}
    </div>
  )
}
