import type { ReactNode } from 'react'
import type { LucideIcon } from 'lucide-react'
import { stripColumns } from '@/lib/chart'
import { UNAVAILABLE, toneOf, type Shown } from '@/lib/format'
import { cx, numeric } from './cx'
import { LongValue } from './LongValue'
import { wrapText } from './wrapText'
import { tx } from '@/lib/i18nRich'

export type StatTone = 'auto' | 'up' | 'down' | 'flat'

export interface StatProps {
  label: ReactNode
  /**
   * Already formatted, as text or as a `Shown` figure (its full value is then one tap away); null shows
   * "不可用" (never 0).
   */
  value: string | Shown | null
  /** Shown after the value on the same line, e.g. a signed percentage. */
  sub?: ReactNode
  /** 'auto' colours a plain-text `sub` by its own sign, for a change that belongs to the value. Default 'flat'. */
  subTone?: 'auto' | 'flat'
  /** A quiet line under the value, e.g. the dates a figure covers. */
  note?: ReactNode
  /** 'auto' colours by the sign of `value` (red up, green down). Default 'flat': plain text. */
  tone?: StatTone
  /** 'display' is the one number a page leads with; use it once per page. */
  size?: 'md' | 'lg' | 'display'
  /** Why the value is unavailable, e.g. "1 项缺价". */
  unavailableReason?: string
  /** The exact value when `value` is shortened (万/亿); shown on hover and read by screen readers. */
  exactTitle?: string
  className?: string
}

const TONE = { up: 'text-up', down: 'text-down', flat: 'text-fg' } as const

const SIZE = {
  md: 'text-title', lg: 'text-figure', display: 'text-display',
  // In a StatStrip: two signed figures of eight digits fit side by side on a phone 360 px wide.
  strip: 'text-title cq-md:text-figure',
} as const
const MISSING = { md: 'text-title', lg: 'text-page leading-8', display: 'text-page leading-10' } as const

/** A labelled figure. Plain text on the page, never a tinted card. Lay several out with StatStrip. */
export function Stat(props: StatProps) {
  return <Figure {...props} />
}

function Figure({
  label, value, sub, subTone = 'flat', note, tone = 'flat', size = 'md', unavailableReason, exactTitle, className, inStrip = false,
}: StatProps & { inStrip?: boolean }) {
  const text = typeof value === 'string' || value === null ? value : value.text
  const missing = text === null || text === UNAVAILABLE
  const resolved = tone === 'auto' ? toneOf(text) : tone
  return (
    <dl className={cx('min-w-0', className)}>
      <dt className="text-table text-fg-2">{label}</dt>
      <dd className="flex min-w-0 flex-wrap items-baseline gap-x-2">
        {missing ? (
          <>
            <span className={cx(MISSING[size], 'font-normal text-fg-3')}>{UNAVAILABLE}</span>
            {unavailableReason && <span className="text-table text-fg-3">{tx('（{unavailableReason}）', { unavailableReason })}</span>}
          </>
        ) : (
          <span title={exactTitle} className={cx(SIZE[inStrip && size === 'lg' ? 'strip' : size], 'min-w-0', numeric, TONE[resolved])}>
            <LongValue value={value!} />
            {exactTitle && <span className="sr-only">{tx('（精确值 {exactTitle}）', { exactTitle })}</span>}
          </span>
        )}
        {sub && !missing && (
          <span className={cx('text-body', numeric, typeof sub === 'string' && (subTone === 'auto' ? TONE[toneOf(sub)] : 'text-fg-2'))}>{sub}</span>
        )}
      </dd>
      {/* Clear of the dotted line under a value that has a full value behind it. */}
      {note && <dd className={cx('text-caption text-fg-3', size === 'display' ? 'mt-1' : 'mt-0.5', numeric)}>{wrapText(note)}</dd>}
    </dl>
  )
}

// Column counts and spans, written out so Tailwind keeps them. The strip is 2 columns wide in a narrow space,
// about 3 in a medium one and up to 6 in a wide one, by the strip's own width (`cq-…` in tailwind.config.js).
const COLS_MD: Record<number, string> = { 1: 'cq-md:grid-cols-1', 2: 'cq-md:grid-cols-2', 3: 'cq-md:grid-cols-3', 4: 'cq-md:grid-cols-4' }
const COLS_XL: Record<number, string> = {
  1: 'cq-xl:grid-cols-1', 2: 'cq-xl:grid-cols-2', 3: 'cq-xl:grid-cols-3', 4: 'cq-xl:grid-cols-4', 5: 'cq-xl:grid-cols-5', 6: 'cq-xl:grid-cols-6',
}
const COLS_2XL: Record<number, string> = {
  1: 'cq-2xl:grid-cols-1', 2: 'cq-2xl:grid-cols-2', 3: 'cq-2xl:grid-cols-3', 4: 'cq-2xl:grid-cols-4', 5: 'cq-2xl:grid-cols-5', 6: 'cq-2xl:grid-cols-6',
}
const SPAN = { 1: 'col-span-1', 2: 'col-span-2' } as const
const SPAN_MD: Record<number, string> = { 1: 'cq-md:col-span-1', 2: 'cq-md:col-span-2', 3: 'cq-md:col-span-3', 4: 'cq-md:col-span-4' }
const SPAN_XL: Record<number, string> = {
  1: 'cq-xl:col-span-1', 2: 'cq-xl:col-span-2', 3: 'cq-xl:col-span-3', 4: 'cq-xl:col-span-4', 5: 'cq-xl:col-span-5', 6: 'cq-xl:col-span-6',
}
const SPAN_2XL: Record<number, string> = {
  1: 'cq-2xl:col-span-1', 2: 'cq-2xl:col-span-2', 3: 'cq-2xl:col-span-3', 4: 'cq-2xl:col-span-4', 5: 'cq-2xl:col-span-5', 6: 'cq-2xl:col-span-6',
}

/**
 * The figures a page or a section leads with: one bordered strip with hairlines between the figures. A
 * 'display' figure takes two columns; the last figure fills what its row leaves empty. The sign colours the
 * number only.
 */
export function StatStrip({ items, ariaLabel, className }: { items: StatProps[]; ariaLabel?: string; className?: string }) {
  if (items.length === 0) return null
  const weight = (item: StatProps) => (item.size === 'display' && items.length > 1 ? 2 : 1)
  const units = items.reduce((sum, item) => sum + weight(item), 0)
  const large = items.some((item) => item.size === 'lg')
  const upTo = (max: number, from: number) => (units <= max ? [units] : Array.from({ length: max - from + 1 }, (_, i) => from + i))
  const base = units === 1 ? 1 : 2
  const md = stripColumns(units, units <= 3 ? [units] : large ? [2, 3] : [3, 4])
  const xl = stripColumns(units, upTo(large ? 4 : 6, 3))
  const widest = stripColumns(units, upTo(large ? 5 : 6, 3))
  const span = (index: number, cols: number) => {
    const own = Math.min(weight(items[index]), cols)
    return index === items.length - 1 ? own + ((cols - (units % cols)) % cols) : own
  }
  return (
    <div role={ariaLabel ? 'group' : undefined} aria-label={ariaLabel}
      className={cx('w-full min-w-0 overflow-clip rounded-lg border border-line bg-surface [container-type:inline-size]', className)}>
      <div className={cx('-mb-px -mr-px grid', base === 1 ? 'grid-cols-1' : 'grid-cols-2', COLS_MD[md], COLS_XL[xl], COLS_2XL[widest])}>
        {items.map((item, index) => (
          <Figure
            key={index}
            {...item}
            inStrip
            className={cx(
              'border-b border-r border-line px-4 py-3',
              SPAN[span(index, base) as 1 | 2], SPAN_MD[span(index, md)], SPAN_XL[span(index, xl)], SPAN_2XL[span(index, widest)],
              item.className,
            )}
          />
        ))}
      </div>
    </div>
  )
}

/** A loose row of Stats inside a panel, with even spacing that wraps on small screens. */
export function StatGroup({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cx('flex flex-wrap gap-x-8 gap-y-4', className)}>{children}</div>
}

export type BadgeTone = 'neutral' | 'accent' | 'warn' | 'up' | 'down'

const BADGE_TONE: Record<BadgeTone, string> = {
  neutral: 'bg-fg/[.08] text-fg-2',
  accent: 'bg-accent/10 text-accent',
  warn: 'bg-warn/10 text-warn',
  up: 'bg-up/10 text-up',
  down: 'bg-down/10 text-down',
}

/** A short status chip ("已过期 10:20", "演示", "2"). Colour only when the status means something. */
export function Badge({
  tone = 'neutral', icon: Icon, children, className, title,
}: { tone?: BadgeTone; icon?: LucideIcon; children: ReactNode; className?: string; title?: string }) {
  return (
    <span
      title={title}
      className={cx(
        'inline-flex h-5 max-w-full items-center gap-1 whitespace-nowrap rounded-full px-2 text-caption font-medium',
        numeric,
        BADGE_TONE[tone],
        className,
      )}
    >
      {Icon && <Icon size={12} className="shrink-0" aria-hidden />}
      <span className="truncate">{children}</span>
    </span>
  )
}
