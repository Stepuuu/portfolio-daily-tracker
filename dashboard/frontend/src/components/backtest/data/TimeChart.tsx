// A chart of panes over one time axis (timeEngine.ts) as a part of the page: it loads the library when it is first shown, reads a bar with the
// mouse or the arrow keys, measures a stretch, and shows figures of its page over the panes.
// Keyboard: one tab stop; ← → a bar, Shift ten, Home and End, + and − to zoom, M starts a measurement, Esc ends it. What else a page
// wants from the keys (↑ ↓ for the next stock) comes through `onKey`.
import {
  forwardRef, useEffect, useId, useImperativeHandle, useMemo, useRef, useState, type CSSProperties, type KeyboardEvent, type ReactNode,
} from 'react'
import { Button, cx, focusRing, useTokens } from '@/components/ui'
import { useLatest } from '@/components/ui/hooks'
import { t } from '@/lib/i18n'
import { DATES, paneTops, plotHeight, type PaneSize } from '../shared/chartTheme'
import { lastSeen, type View } from '../shared/chartData'
import type { TimeEngine, TimeEvents, TimeScene } from './timeEngine'

/** The name the licence of the library asks to be shown with (NOTICE, 设置 › 关于). */
const CHART_LIBRARY = 'TradingView Lightweight Charts\u2122'

export interface TimeChartHandle {
  show: (view: View) => void
  view: () => View | null
  /** Puts the crosshair on a bar and brings it into view. */
  go: (index: number, view?: View) => void
  focus: () => void
}

export interface ChartPlaceNow {
  /** The bar under the crosshair, else the last one in view. */
  index: number
  /** True while a bar is being read. */
  reading: boolean
  /** Where each pane starts, and how wide the plot is without its axis. */
  tops: number[]
  width: number
}

export interface TimeChartProps {
  /** What the chart is of, for a screen reader. */
  label: string
  scene: TimeScene
  /** What is in view at first, and again when `scope` changes: another stock, or weeks in the place of days. */
  start: View
  scope: string
  /** Figures over the panes. */
  children?: (now: ChartPlaceNow) => ReactNode
  /** The stretch between two bars, drawn over the chart; without it nothing can be measured. */
  measured?: (stretch: { from: number; to: number; left: number; right: number; width: number; height: number; close: () => void }) => ReactNode
  measuring?: boolean
  onMeasuring?: (measuring: boolean) => void
  onView?: (view: View) => void
  /** The bar being read; null when the mouse leaves. */
  onRead?: (index: number | null) => void
  stressed?: string | null
  /** Returns true when it used the key. */
  onKey?: (event: KeyboardEvent) => boolean
  /** The bar in a sentence, read out once the keys rest. */
  spoken?: (index: number) => string
  /** Beside the name of the library, under the chart. */
  foot?: ReactNode
  keysHint?: string
  phone?: boolean
  className?: string
}

export const TimeChart = forwardRef<TimeChartHandle, TimeChartProps>(function TimeChart({
  label, scene, start, scope, children, measured, measuring = false, onMeasuring, onView, onRead, stressed = null, onKey, spoken, foot, keysHint, phone = false, className,
}, ref) {
  const tokens = useTokens()
  const hintId = useId()
  const host = useRef<HTMLDivElement>(null)
  const frame = useRef<HTMLDivElement>(null)
  const engine = useRef<TimeEngine | null>(null)
  const [state, setState] = useState<'loading' | 'ready' | 'failed'>('loading')
  const [cursor, setCursor] = useState<number | null>(null)
  const [width, setWidth] = useState(0)
  /** Only to draw the measured stretch again when the bars move under it. */
  const [, setMoved] = useState(0)
  const [keyed, setKeyed] = useState(false)
  const [quiet, setQuiet] = useState(false)
  const [span, setSpan] = useState<[number, number] | null>(null)
  const [said, setSaid] = useState('')
  const [attempt, setAttempt] = useState(0)
  const last = scene.dates.length - 1
  /** Without a pointer the last bar in view is read: that is what one is looking at. */
  const [edge, setEdge] = useState<number | null>(null)
  const index = Math.max(0, Math.min(cursor ?? edge ?? last, last))
  const sizes = useMemo(() => scene.panes.map(({ id, height }): PaneSize => ({ id: id as PaneSize['id'], height })), [scene.panes])
  const tops = useMemo(() => paneTops(sizes), [sizes])
  const height = plotHeight(sizes)

  const latest = useLatest({ onView, onRead, measuring, measured, start, span })
  const read = (at: number | null) => {
    setCursor(at)
    latest.current.onRead?.(at)
  }
  const handlers = useRef<TimeEvents>({
    onCursor: read,
    onView: (view, plot) => {
      setWidth(plot)
      setEdge(lastSeen(view))
      if (latest.current.span) setMoved((count) => count + 1)
      latest.current.onView?.(view)
    },
  })

  useEffect(() => {
    let on = true
    setState('loading')
    import('./timeEngine').then(({ createTimeEngine }) => {
      if (!on || !host.current) return
      engine.current = createTimeEngine(host.current, tokens, handlers.current)
      setState('ready')
    }, () => on && setState('failed'))
    return () => {
      on = false
      engine.current?.destroy()
      engine.current = null
    }
    // The theme has an effect of its own.
  }, [attempt])

  const drawn = useRef<string | null>(null)
  useEffect(() => {
    if (state !== 'ready' || !engine.current || !scene.dates.length) return
    engine.current.draw(scene)
    if (drawn.current === scope) return
    drawn.current = scope
    engine.current.show(latest.current.start)
    engine.current.cursor(null)
    read(null)
    setSpan(null)
  }, [state, scene, scope])
  useEffect(() => { if (state !== 'ready') drawn.current = null }, [state])
  useEffect(() => { engine.current?.theme(tokens) }, [tokens, state])
  useEffect(() => { engine.current?.stress(stressed) }, [stressed, state, scene])
  useEffect(() => { engine.current?.hold(measuring) }, [measuring, state])
  useEffect(() => { if (!measuring && !keyed) setSpan(null) }, [measuring])

  useImperativeHandle(ref, () => ({
    show: (view) => engine.current?.show(view),
    view: () => engine.current?.view() ?? null,
    go: (at, view) => {
      if (view) engine.current?.show(view)
      read(at)
      // The library moves the days with its next picture; only then is the day at its place.
      requestAnimationFrame(() => requestAnimationFrame(() => engine.current?.cursor(at)))
    },
    // A chart that was given the arrows by the page is no field to type in: its edge darkens, the ring comes with the first key.
    focus: () => {
      setQuiet(true)
      frame.current?.focus({ preventScroll: true })
    },
  }), [])

  // Measuring: a drag while the button is on, or with Shift. The chart itself never sees that press.
  useEffect(() => {
    const element = host.current
    if (!element || phone) return
    const dayAt = (event: MouseEvent) => engine.current?.dayAt(event.clientX - element.getBoundingClientRect().left) ?? 0
    const onDown = (event: MouseEvent) => {
      if (event.button !== 0 || !engine.current || !latest.current.measured || !(latest.current.measuring || event.shiftKey)) return
      if (event.clientX - element.getBoundingClientRect().left > engine.current.plotWidth()) return
      event.preventDefault()
      event.stopPropagation()
      frame.current?.focus({ preventScroll: true })
      const from = dayAt(event)
      setSpan([from, from])
      const onMove = (move: MouseEvent) => {
        setSpan([from, dayAt(move)])
        engine.current?.cursor(dayAt(move))
        read(dayAt(move))
      }
      const onUp = (up: MouseEvent) => {
        document.removeEventListener('mousemove', onMove)
        document.removeEventListener('mouseup', onUp)
        if (dayAt(up) === from) setSpan(null)
      }
      document.addEventListener('mousemove', onMove)
      document.addEventListener('mouseup', onUp)
    }
    element.addEventListener('mousedown', onDown, true)
    return () => element.removeEventListener('mousedown', onDown, true)
  }, [phone, latest])

  const move = (to: number) => {
    const next = Math.max(0, Math.min(last, to))
    engine.current?.cursor(next)
    read(next)
    if (span && keyed) setSpan([span[0], next])
  }
  const measure = () => { if (measured) setSpan([index, index]) }
  const keyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.target !== event.currentTarget || event.ctrlKey || event.metaKey || event.altKey) return
    if (onKey?.(event)) {
      event.preventDefault()
      return
    }
    const view = engine.current?.view()
    const step = event.shiftKey ? 10 : 1
    const acts: Record<string, () => void> = {
      ArrowLeft: () => move(index - step), ArrowRight: () => move(index + step),
      Home: () => move(Math.ceil(view?.from ?? 0)), End: () => move(Math.floor(view?.to ?? last)), // exact-ok: bars' numbers
      '+': () => engine.current?.zoom(1.5, index), '=': () => engine.current?.zoom(1.5, index), '-': () => engine.current?.zoom(1 / 1.5, index),
      m: measure, M: measure,
      Escape: () => { if (span) { setSpan(null); onMeasuring?.(false) } else { engine.current?.cursor(null); read(null) } },
    }
    const act = acts[event.key]
    if (!act || (event.key === 'Escape' && !span && cursor === null)) return
    event.preventDefault()
    event.stopPropagation()
    setQuiet(false)
    setKeyed(true)
    act()
  }

  useEffect(() => {
    if (!keyed || cursor === null || !spoken) return
    const timer = window.setTimeout(() => setSaid(spoken(index)), 300)
    return () => window.clearTimeout(timer)
  }, [keyed, cursor, index])

  const edges = span && engine.current ? [engine.current.xOf(Math.min(...span)), engine.current.xOf(Math.max(...span))] : null
  const style: CSSProperties = { height: height + 2 }
  return (
    <div className={cx('min-w-0', className)}>
      <div
        ref={frame} tabIndex={0} role="group" aria-label={label} aria-describedby={hintId} data-time-chart={state} onKeyDown={keyDown} onBlur={() => { setKeyed(false); setQuiet(false) }}
        className={cx('relative min-w-0 rounded-lg border bg-surface', quiet ? 'border-line-input/60 outline-none' : 'border-line', !quiet && focusRing)} style={style}
      >
        <div ref={host} aria-hidden className={cx('absolute inset-0 overflow-hidden rounded-[7px]', measuring && 'cursor-crosshair [&_*]:!cursor-crosshair')} />
        {state === 'ready' && width > 0 && children && (
          <div className="pointer-events-none absolute inset-0 z-[3]" aria-hidden>{children({ index, reading: cursor !== null, tops, width })}</div>
        )}
        {span && measured && edges?.[0] != null && edges[1] != null && measured({
          from: Math.min(...span), to: Math.max(...span), left: edges[0], right: edges[1], width, height: height - DATES, close: () => { setSpan(null); onMeasuring?.(false) },
        })}
        {state === 'loading' && <p className="absolute inset-0 grid animate-delayed-in place-items-center text-table text-fg-3">{t('正在画图…')}</p>}
        {state === 'failed' && (
          <div role="alert" className="absolute inset-0 grid place-items-center text-table text-fg-2">
            <span className="flex items-center gap-3">{t('图没有画出来。')}<Button size="sm" onClick={() => setAttempt((count) => count + 1)}>{t('重试')}</Button></span>
          </div>
        )}
      </div>
      <div className="flex min-h-5 flex-wrap items-center justify-between gap-x-3 text-caption text-fg-3">
        <a href="https://www.tradingview.com/" target="_blank" rel="noopener noreferrer" className={cx('shrink-0 truncate rounded-sm hover:text-fg-2 hover:underline', focusRing)}>
          {t('图表由 {library} 绘制', { library: CHART_LIBRARY })}
        </a>
        <p id={hintId} className={cx('min-w-0 truncate text-right', keyed ? '' : 'sr-only')}>{keysHint ?? t('← → 移动，Shift 一次十格，+ − 缩放，M 开始测量，Esc 结束')}</p>
        {!keyed && foot}
      </div>
      <p aria-live="polite" className="sr-only">{said}</p>
    </div>
  )
})
