import { useLayoutEffect, useRef, useState, type ReactNode } from 'react'

import { toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { cx, numeric } from './cx'
import { useMediaQuery } from './hooks'
import { language, t } from '@/lib/i18n'

const WEEKDAY = [t('周日'), t('周一'), t('周二'), t('周三'), t('周四'), t('周五'), t('周六')]

/** "2026-03-12 周四" (the date itself, no time zone). */
export function dayLabel(date: string): string {
  const time = Date.parse(`${date.slice(0, 10)}T00:00:00Z`)
  return Number.isNaN(time) ? date : `${date} ${WEEKDAY[new Date(time).getUTCDay()]}`
}

export interface ChartTipProps {
  /** Pixels from the left of the plot to the day being read. */
  x: number
  /** The width of the plot, and of the whole chart with its value labels. */
  plotWidth: number
  width: number
  /** The day ("2026-03-12"); its weekday is added. Any other text stays as it is. */
  date: string
  /** ChartTipRow elements. */
  children: ReactNode
  /** Under the rows, after a hairline; on a phone beside the day, on one line. */
  footer?: ReactNode
}

/** Pixels the readout takes above the plot on a phone, for this many figures (three to a line). */
export const readoutHeight = (figures: number) => 22 + 38 * Math.ceil(figures / 3) // exact-ok: pixels

/**
 * The readout of a chart. With a mouse: beside the crosshair, on the side with room, never outside the chart. On a
 * phone, where it would cover what is being read: a block of its own above the plot, always there. So render it
 * before the drawing, on a phone also when no day is being read (with the marked or the last day), and give the
 * drawing its own box with the fixed height.
 */
export function ChartTip({ x, plotWidth, width, date, children, footer }: ChartTipProps) {
  const phone = useMediaQuery('(max-width: 639px)')
  const box = useRef<HTMLDivElement>(null)
  const [own, setOwn] = useState(0)
  // The block above the plot grows when a day has more to say, and never shrinks: the plot must not jump.
  const [tallest, setTallest] = useState(0)
  useLayoutEffect(() => {
    if (!box.current) return
    setOwn(box.current.offsetWidth)
    if (phone) setTallest(Math.max(tallest, box.current.offsetHeight))
  }, [phone, x, width, date, tallest])
  if (phone) {
    return (
      <div ref={box} data-chart-readout="" className={cx('min-w-0 pb-2 text-caption', numeric)} style={{ minHeight: tallest || undefined }}>
        <div className="mb-1 flex gap-3 overflow-hidden whitespace-nowrap text-fg-3">
          <p className="shrink-0">{dayLabel(date)}</p>
          {footer && <div className="min-w-0 text-fg-2">{footer}</div>}
        </div>
        <dl className="grid grid-cols-3 gap-x-3 gap-y-1.5">{children}</dl>
      </div>
    )
  }
  const left = x <= plotWidth / 2 ? x + 12 : x - 12 - own
  return (
    <div
      ref={box}
      data-chart-readout=""
      className={cx(
        'pointer-events-none absolute top-0 z-10 w-max max-w-[min(20rem,100%)] rounded-md border border-line bg-surface-3 px-3 py-2 text-caption shadow-overlay',
        numeric,
      )}
      style={{ left: Math.max(0, Math.min(left, width - own)), opacity: own ? 1 : 0 }}
    >
      <p className="mb-1 text-fg-3">{dayLabel(date)}</p>
      <dl className="flex flex-col gap-1">{children}</dl>
      {footer && <div className="mt-1.5 border-t border-line pt-1.5 text-fg-2">{footer}</div>}
    </div>
  )
}

export interface ChartTipRowProps {
  label: ReactNode
  value: ReactNode
  /** The line's key, 16 px wide (LineKey). */
  mark?: ReactNode
  /** 'auto' colours a signed profit or price move by its sign. */
  tone?: 'auto' | 'flat'
  /** A hairline above: the first of a group of further figures. */
  divided?: boolean
}

export function ChartTipRow({ label, value, mark, tone = 'flat', divided = false }: ChartTipRowProps) {
  return (
    <div
      className={cx(
        // On a phone the figure stands under its name, three to a line.
        'flex min-w-0 items-center justify-between gap-5 max-sm:flex-col max-sm:items-start max-sm:gap-0',
        divided && 'mt-0.5 border-t border-line pt-1.5 max-sm:mt-0 max-sm:border-t-0 max-sm:pt-0',
      )}
    >
      <dt className="flex min-w-0 items-center gap-2 text-fg-2 max-sm:max-w-full max-sm:gap-1.5">
        {mark}
        <span className={cx('truncate', language() === 'en' && 'max-sm:whitespace-normal max-sm:break-words')}>{label}</span>
      </dt>
      <dd className={cx('shrink-0 font-medium', tone === 'auto' && typeof value === 'string' ? pnlTextClass(toneOf(value)) : 'text-fg')}>{value}</dd>
    </div>
  )
}
