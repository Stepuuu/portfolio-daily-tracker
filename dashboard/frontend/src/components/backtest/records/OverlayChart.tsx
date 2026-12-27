// The runs of a comparison on one scale: net value above, how far each is under its highest below, one crosshair, and the value of every
// run on the day under it. When the runs cover different times, only the days they share are drawn, each line from the same height.
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react'
import { Button, SegmentedControl, cx, dayLabel, focusRing, numeric, useTokens } from '@/components/ui'
import { useLatest } from '@/components/ui/hooks'
import type { Overlay } from '@/features/backtest/contract'
import { alikeLines, overlayLines, periodsDiffer } from '@/features/backtest/records'
import { toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { t, tc } from '@/lib/i18n'
import { periodOf, periodViews, type ChartInput, type PeriodId, type View } from '../shared/chartData'
import { LookKey } from '../shared/ChartReadout'
import { DATES, OWN_LINE, methodLine, type LineLook } from '../shared/chartTheme'
import { changeText, chartWords } from '../shared/chartWords'
import { useSpace, useTall } from '../shared/space'
import type { OverlayEngine } from './overlayEngine'

/** The line of each run by its place: they differ in width and dashes too, not in colour alone. */
export const lookOf = (index: number): LineLook => (index === 0 ? OWN_LINE : methodLine(index - 1))

const CHART_LIBRARY = 'TradingView Lightweight Charts\u2122'
const HEIGHTS = { desk: [252, 72], phone: [190, 56] } as const

export function OverlayChart({ runs, names }: { runs: Overlay['runs']; names: string[] }) {
  const phone = useSpace() === 'phone'
  const tokens = useTokens()
  const differ = periodsDiffer(runs)
  const [whole, setWhole] = useState(false)
  const [log, setLog] = useState(false)
  const lines = useMemo(() => overlayLines(runs, differ && !whole), [runs, differ, whole])
  const { dates, common } = lines
  const alike = useMemo(() => alikeLines(lines.net), [lines])
  const shared = differ && !whole && common !== null
  const last = dates.length - 1
  const input = useMemo(() => ({ dates, window: 1 }) as unknown as ChartInput, [dates])
  const periods = useMemo(() => periodViews(input), [input])
  const [cursor, setCursor] = useState<number | null>(null)
  const [view, setView] = useState<View | null>(null)
  const [width, setWidth] = useState(0)
  const [state, setState] = useState<'loading' | 'ready' | 'failed'>('loading')
  const [attempt, setAttempt] = useState(0)
  const [spoken, setSpoken] = useState('')
  const host = useRef<HTMLDivElement>(null)
  const engine = useRef<OverlayEngine | null>(null)
  const now = useLatest({ dates, tokens })
  const [plain, low] = HEIGHTS[phone ? 'phone' : 'desk']
  const top = plain + useTall()
  // The lines keep clear of the readout, which takes a second row for many or long names. It only grows: the scale must not move with the pointer.
  const legend = useRef<HTMLUListElement>(null)
  const [clear, setClear] = useState(30)
  useLayoutEffect(() => { setClear((was) => Math.max(was, (legend.current?.offsetHeight ?? 0) + 12)) })
  const read = Math.min(cursor ?? last, last)

  useEffect(() => {
    let on = true
    setState('loading')
    import('./overlayEngine').then(({ createOverlay }) => {
      if (!on || !host.current) return
      engine.current = createOverlay(host.current, now.current.tokens, chartWords(() => now.current.dates, 'CNY'), setCursor, (next, plot) => { setView(next); setWidth(plot) })
      setState('ready')
    }, () => on && setState('failed'))
    return () => {
      on = false
      engine.current?.destroy()
      engine.current = null
    }
  }, [attempt])
  const drawn = useRef<string[] | null>(null)
  useEffect(() => {
    if (state !== 'ready' || !dates.length) return
    engine.current?.draw({ dates, net: lines.net, fall: lines.fall, looks: runs.map((_, index) => lookOf(index)), heights: [top, low], clear: phone ? 10 : clear, log })
    if (drawn.current === dates) return
    drawn.current = dates
    setCursor(null)
    const all = periods[periods.length - 1]
    if (all) engine.current?.show(all.view)
  }, [state, lines, runs, top, low, clear, phone, log, periods, dates])
  useEffect(() => { engine.current?.theme(tokens) }, [tokens, state])

  const gain = (index: number, at: number) => { const value = lines.net[index][at]; return changeText(value === null || value === undefined ? null : value - 1) }
  const words = (at: number) => [dayLabel(dates[at]), ...names.map((name, index) => `${name} ${gain(index, at)}`)].join(t('，'))
  const onKey = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.target !== event.currentTarget || event.ctrlKey || event.metaKey || event.altKey) return
    const step = event.shiftKey ? 10 : 1
    const goes: Record<string, number | null> = { ArrowLeft: read - step, ArrowRight: read + step, Home: 0, End: last, Escape: null }
    if (!(event.key in goes)) return
    event.preventDefault()
    const to = goes[event.key]
    const next = to === null ? null : Math.max(0, Math.min(last, to))
    setCursor(next)
    engine.current?.cursor(next)
  }
  // Read out once the keyboard rests.
  useEffect(() => {
    if (cursor === null || !dates.length) return
    const timer = window.setTimeout(() => setSpoken(words(read)), 300)
    return () => window.clearTimeout(timer)
  }, [cursor, read, dates])

  if (!dates.length) return <p className="rounded-lg border border-line bg-surface px-4 py-10 text-center text-table text-fg-2">{t('它们没有共同的日子，画不到一张图上。')}</p>
  const readout = (
    <ul ref={legend} aria-hidden={!phone || undefined} data-overlay-day={dates[read]} className={cx(phone ? 'grid grid-cols-1 gap-y-0.5 pb-2 text-table' : 'flex max-w-full flex-wrap items-center gap-x-4 rounded-sm bg-surface px-1 text-caption', numeric)}>
      <li className="font-medium text-fg">{dayLabel(dates[read])}</li>
      {names.map((name, index) => {
        const text = gain(index, read)
        return (
          <li key={runs[index].run_id} className="flex min-w-0 items-center gap-1.5">
            <LookKey look={lookOf(index)} />
            <span className={cx('min-w-0 truncate text-fg-2', phone && 'flex-1')}>{name}</span>
            <span className={cx('shrink-0', pnlTextClass(toneOf(text)))}>{text}</span>
          </li>
        )
      })}
    </ul>
  )
  const toggle = (on: boolean) => cx(on && 'bg-surface-3 text-fg ring-1 ring-inset ring-line-input hover:bg-surface-3')
  return (
    <section aria-label={t('净值对比图')} className="flex min-w-0 flex-col gap-1">
      <div role="toolbar" aria-label={t('图的工具')} className="flex min-h-8 min-w-0 flex-wrap items-center gap-2">
        <SegmentedControl
          size="sm" ariaLabel={t('图上的区间')} value={(view ? periodOf(input, view) ?? '' : 'all') as PeriodId} options={periods.map(({ id, label }) => ({ value: id, label }))}
          onChange={(id) => { const found = periods.find((item) => item.id === id); if (found) engine.current?.show(found.view) }}
        />
        {differ && common && (
          <SegmentedControl
            size="sm" ariaLabel={t('从哪一天算起')} value={whole ? 'whole' : 'common'} onChange={(value) => setWhole(value === 'whole')}
            options={[{ value: 'common', label: t('只看共同的日子') }, { value: 'whole', label: t('各自从头算') }]}
          />
        )}
        {!phone && <Button size="sm" variant="ghost" aria-pressed={log} title={t('同样的涨幅画成同样的高度')} onClick={() => setLog(!log)} className={toggle(log)}>{tc('chart', '对数')}</Button>}
        <span className={cx('min-w-0 flex-1 text-caption text-fg-3 max-sm:basis-full sm:text-right', numeric)}>
          {shared ? t('都从 {day} 收盘算起，和表里各自整段的收益不同。', { day: dates[0] }) : null}
        </span>
      </div>
      {alike.map((group) => <p key={group[0]} data-alike="" className="text-table text-fg-2">{t('{names} 每天的净值都一样，图上只看得见一条线。', { names: group.map((at) => names[at]).join(t('、')) })}</p>)}
      {phone && readout}
      <div
        tabIndex={0} role="group" aria-label={t('净值对比，{from} 至 {to}，左右键移动一天', { from: dates[0], to: dates[last] })} data-overlay-chart={state} onKeyDown={onKey}
        className={cx('relative min-w-0 rounded-lg border border-line bg-surface', focusRing)} style={{ height: top + low + 1 + DATES + 2 }}
      >
        <div ref={host} aria-hidden className="absolute inset-0 overflow-hidden rounded-[7px]" />
        {state === 'ready' && width > 0 && (
          <div className="pointer-events-none absolute inset-0 z-[3]" aria-hidden>
            {!phone && <div className="absolute left-1 top-1" style={{ maxWidth: width - 8 }}>{readout}</div>}
            <span className="absolute left-1 rounded-sm bg-surface px-1 text-caption text-fg-3" style={{ top: top + low - 18 }}>{t('离最高点跌了多少')}</span>
          </div>
        )}
        {state === 'loading' && <p className="absolute inset-0 grid animate-delayed-in place-items-center text-table text-fg-3">{t('正在画图…')}</p>}
        {state === 'failed' && (
          <div role="alert" className="absolute inset-0 grid place-items-center text-table text-fg-2">
            <span className="flex items-center gap-3">{t('图没有画出来。')}<Button size="sm" onClick={() => setAttempt((count) => count + 1)}>{t('重试')}</Button></span>
          </div>
        )}
      </div>
      <a href="https://www.tradingview.com/" target="_blank" rel="noopener noreferrer" className={cx('self-start truncate rounded-sm text-caption text-fg-3 hover:text-fg-2 hover:underline', focusRing)}>
        {t('图表由 {library} 绘制', { library: CHART_LIBRARY })}
      </a>
      <p aria-live="polite" className="sr-only">{spoken}</p>
    </section>
  )
}
