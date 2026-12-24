import { createContext, useId, type ReactNode } from 'react'
import { cx, numeric } from './cx'
import { Button } from './Button'
import { readoutHeight } from './ChartTip'
import { SegmentedControl } from './Tabs'
import { useMediaQuery } from './hooks'
import { wrapText } from './wrapText'
import { language, t } from '@/lib/i18n'

/** What a line stands for; the colour follows it. The owner's own line is the only accent one. */
export type LineTone = 'own' | 'benchmark' | 'basis' | 'cat2' | 'cat3'

export const LINE_STROKE: Record<LineTone, string> = {
  own: 'stroke-accent', benchmark: 'stroke-fg-3', basis: 'stroke-fg-3', cat2: 'stroke-chart-2', cat3: 'stroke-chart-3',
}
export const LINE_FILL: Record<LineTone, string> = {
  own: 'fill-accent', benchmark: 'fill-fg-3', basis: 'fill-fg-3', cat2: 'fill-chart-2', cat3: 'fill-chart-3',
}
/** The owner's line is the strong one, the benchmark the thin grey one: they differ in more than their hue. */
export const LINE_WIDTH: Record<LineTone, number> = { own: 2, benchmark: 1.25, basis: 1.5, cat2: 1.5, cat3: 1.5 }
/**
 * The cost basis is dashed and the third colour dotted unless told otherwise (in the dark theme that colour is
 * close to the accent for a red-green colour-blind eye); everything else is solid.
 */
export const lineDash = (tone: LineTone, dash?: boolean) =>
  ((dash ?? tone === 'basis') ? '5 3' : tone === 'cat3' && dash === undefined ? '2 3' : undefined)

/** A short piece of the line, as in the chart: the key of a legend entry or a tooltip row. */
export function LineKey({ tone, dash, className }: { tone: LineTone; dash?: boolean; className?: string }) {
  return (
    <svg aria-hidden width={16} height={8} className={cx('shrink-0', className)}>
      <line x1={0} x2={16} y1={4} y2={4} strokeWidth={LINE_WIDTH[tone]} strokeDasharray={lineDash(tone, dash)} className={LINE_STROKE[tone]} />
    </svg>
  )
}

/** Pixels a chart needs around its plot: air for the top label, the date labels, and the strip under it. */
export const CHART_TOP = 8
export const CHART_AXIS = 24
export const CHART_UNDER = { gap: 28, height: 48 } as const

/** The plot height every chart uses unless told otherwise: 240 px, 180 px on a phone. */
export function usePlotHeight(height?: number): number {
  const phone = useMediaQuery('(max-width: 639px)')
  return height ?? (phone ? 180 : 240)
}

/** The height a ChartFrame gives the charts inside it. */
export const FrameHeight = createContext<number | undefined>(undefined)

export interface ChartLegendItem {
  id: string
  label: string
  /** Already formatted, e.g. the value on the last day. */
  value?: string
  tone: LineTone
  dash?: boolean
}

export interface ChartFrameProps {
  title: ReactNode
  /** Period buttons ("1月", "3月" …), on the right of the title. */
  ranges?: { value: string; label: string }[]
  range?: string
  onRangeChange?: (range: string) => void
  legend?: ChartLegendItem[]
  /** One line under the chart: source, time, what it leaves out. */
  caption?: ReactNode
  /** One line over the plot: the chosen day, what a click does. */
  note?: ReactNode
  state?: 'ready' | 'loading' | 'empty' | 'error'
  /** What to say when empty or failed. */
  message?: ReactNode
  onRetry?: () => void
  /** Plot height in pixels; the chart inside follows it. Default 240, on a phone 180. */
  height?: number
  children?: ReactNode
  /** Other controls (what to show, a benchmark, MethodNote), before the periods. */
  actions?: ReactNode
  /** The chart has a strip under it: keep that space while loading, so nothing jumps. */
  hasUnder?: boolean
  /**
   * How many figures a day's readout has (the lines, the strip, the page's `details`). On a phone they stand above
   * the plot: keep that space while loading too. Default 1.
   */
  readoutFigures?: number
  /** Newer data is on its way: the chart stays, dimmed. */
  busy?: boolean
  /** Without its own border and padding, for use inside a Panel. */
  bare?: boolean
  className?: string
}

/** Four quiet lines where the plot will be. */
function PlotPlaceholder({ height }: { height: number }) {
  return (
    <div role="status" className="flex animate-delayed-in flex-col justify-between" style={{ height: height - CHART_AXIS, paddingTop: CHART_TOP }}>
      <span className="sr-only">{t('正在加载图表')}</span>
      {[0, 1, 2, 3].map((line) => <span key={line} aria-hidden className="block h-px bg-line" />)}
    </div>
  )
}

/**
 * The frame of every chart: title, periods, legend, the plot in a space of fixed height, and a caption. While
 * loading, when there is nothing, and after a failure the frame keeps that height, so the page does not move.
 */
export function ChartFrame({
  title, ranges, range, onRangeChange, legend, caption, note, state = 'ready', message, onRetry, height, children,
  actions, hasUnder = false, readoutFigures = 1, busy = false, bare = false, className,
}: ChartFrameProps) {
  const titleId = useId()
  const phone = useMediaQuery('(max-width: 639px)')
  const plot = usePlotHeight(height)
  const total = plot + CHART_TOP + CHART_AXIS + (hasUnder ? CHART_UNDER.gap + CHART_UNDER.height : 0)
    + (phone ? readoutHeight(readoutFigures) : 0)
  return (
    <section
      aria-labelledby={titleId}
      aria-busy={busy || state === 'loading' || undefined}
      className={cx('flex min-w-0 flex-col gap-3', !bare && 'rounded-lg border border-line bg-surface px-4 pb-4 pt-3', className)}
    >
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <h2 id={titleId} className="min-w-0 text-title text-fg">{title}</h2>
        {(actions || (ranges && ranges.length > 0)) && (
          <div className="flex min-w-0 flex-wrap items-center gap-2">
            {actions}
            {ranges && ranges.length > 0 && (
              <SegmentedControl size="sm" ariaLabel={t('时间范围')} options={ranges} value={range ?? ''} onChange={(value) => onRangeChange?.(value)} />
            )}
          </div>
        )}
      </div>
      {legend && legend.length > 0 && (
        <ul aria-label={t('图例')} className="flex flex-wrap gap-x-5 gap-y-1 text-table">
          {legend.map((item) => (
            <li key={item.id} className="inline-flex min-w-0 items-center gap-2">
              <LineKey tone={item.tone} dash={item.dash} />
              <span className={cx('min-w-0 text-fg-2', language() === 'en' ? 'break-words' : 'truncate')}>{item.label}</span>
              {item.value !== undefined && <span className={cx('font-medium text-fg', numeric)}>{item.value}</span>}
            </li>
          ))}
        </ul>
      )}
      {note && <div className="text-table text-fg-2">{note}</div>}
      <FrameHeight.Provider value={height}>
        {state === 'ready' ? (
          <div className={cx('min-w-0 transition-opacity duration-[120ms]', busy && 'opacity-60')}>{children}</div>
        ) : state === 'loading' ? (
          <div style={{ height: total }}><PlotPlaceholder height={total} /></div>
        ) : (
          <div
            role={state === 'error' ? 'alert' : undefined}
            className="flex flex-col items-center justify-center gap-3 px-6 text-center text-body text-fg-2"
            style={{ minHeight: total }}
          >
            <div className="max-w-md">{message ?? (state === 'error' ? t('图表数据读取失败。') : t('这段时间没有数据。'))}</div>
            {state === 'error' && onRetry && <Button size="sm" onClick={onRetry}>{t('重试')}</Button>}
          </div>
        )}
      </FrameHeight.Provider>
      {caption && <div className="text-caption text-fg-3">{wrapText(caption)}</div>}
    </section>
  )
}
