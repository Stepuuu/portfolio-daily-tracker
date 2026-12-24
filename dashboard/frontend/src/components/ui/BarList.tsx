import type { ReactNode } from 'react'
import { ChevronRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { barFractions } from '@/lib/chart'
import { UNAVAILABLE, toneOf, type Shown } from '@/lib/format'
import { pnlBarClass, pnlTextClass } from '@/lib/pnlColor'
import { cx, focusRing, numeric } from './cx'
import { LongValue } from './LongValue'
import { wrapText } from './wrapText'
import { t } from '@/lib/i18n'

export interface BarListItem {
  key: string
  label: ReactNode
  /** The value as the page formats it. */
  display: string | Shown
  /** The bar's length, geometry only; null when the value is not known. */
  size: number | null
  /** Quiet words under the label ("波段账户 · 已清仓"). They wrap and are never cut: a status stands at their end. */
  sub?: ReactNode
  /** The whole row leads somewhere, or does something. */
  href?: string
  onClick?: () => void
  /** With `onClick`: the row opens and closes its parts, which the page adds as further items (`indent`). */
  expanded?: boolean
  /** A part of the row above it. */
  indent?: boolean
  /** A hairline above: another kind of row begins ("基金", "其他"). */
  divider?: boolean
  /** What is left of a whole ("其余 13 项"): its bar is grey, so that it does not read as the largest item. */
  rest?: boolean
}

export interface BarListProps {
  /** What the list compares; read by screen readers. */
  caption: string
  /**
   * 'signed': gains to the right (red) and losses to the left (green) of a middle axis.
   * 'share': parts of a whole. Lengths come from the positive items only; a negative one is listed below
   * without a bar.
   */
  mode: 'signed' | 'share'
  items: BarListItem[]
  /** The size that fills the space of a bar, for lists that share one scale. Default: the largest item, or the sum. */
  max?: number
  /** The last row, under a hairline: what the rows add up to. */
  total?: { label: ReactNode; display: string | Shown }
  className?: string
}

/** Never thinner than this, so a small value still shows on which side it is. */
const MIN = 2

function Bar({ mode, size, fraction, rest }: { mode: 'signed' | 'share'; size: number | null; fraction: number | null; rest: boolean }) {
  const length = `max(${MIN}px, ${(fraction ?? 0) * 100}%)`
  if (mode === 'share') {
    return (
      <span aria-hidden className="block h-2 overflow-hidden rounded-full bg-fg/[.08]">
        {fraction !== null && fraction > 0 && <span className={cx('block h-full rounded-full', rest ? 'bg-line-input' : 'bg-accent')} style={{ width: length }} />}
      </span>
    )
  }
  return (
    <span aria-hidden className="relative grid min-h-5 grid-cols-2 items-center self-stretch max-sm:min-h-4">
      {size !== null && size !== 0 && (
        <span
          className={cx('h-2.5', size > 0 ? 'col-start-2 rounded-r-sm' : 'col-start-1 justify-self-end rounded-l-sm', pnlBarClass(size))}
          style={{ width: length }}
        />
      )}
      {/* The middle axis, through the row's own padding, so it runs unbroken down the list. */}
      <span className="absolute -inset-y-1 left-1/2 w-px bg-line-input/40 max-sm:inset-y-0" />
    </span>
  )
}

const shownText = (value: string | Shown) => (typeof value === 'string' ? value : value.text)

/**
 * Names, bars and values in three aligned columns, for contributions (signed) and weights (share). On a phone the
 * bar has a line of its own under the name and the value, so that neither is cut.
 */
export function BarList({ caption, mode, items, max, total, className }: BarListProps) {
  const fractions = barFractions(items.map((item) => item.size), mode, max)
  const row = (item: BarListItem, fraction: number | null, outside = false) => {
    const name = 'block max-w-full rounded-sm text-left text-table text-fg [overflow-wrap:anywhere] sm:truncate'
    const hit = 'after:absolute after:inset-0 after:content-[""]'
    const active = Boolean(item.href || item.onClick)
    const title = typeof item.label === 'string' ? item.label : undefined
    const unknown = shownText(item.display) === UNAVAILABLE
    const opens = item.onClick !== undefined && item.expanded !== undefined
    return (
      <li
        key={item.key}
        className={cx(
          'relative col-span-full grid min-h-9 grid-cols-subgrid items-center gap-y-1 rounded-md px-2 py-1 coarse:min-h-11 max-sm:py-1.5',
          active && 'transition-colors duration-[120ms] focus-within:bg-surface-2 hover:bg-surface-2',
        )}
      >
        <div className={cx('min-w-0', item.indent && 'pl-5')}>
          {item.href ? (
            <Link to={item.href} title={title} className={cx(name, hit, focusRing)}>{item.label}</Link>
          ) : item.onClick ? (
            <button
              type="button"
              onClick={item.onClick}
              title={title}
              aria-expanded={opens ? item.expanded : undefined}
              className={cx(name, hit, focusRing, opens && 'flex items-center gap-1.5')}
            >
              {opens && <ChevronRight size={14} aria-hidden className={cx('shrink-0 text-fg-3 transition-transform duration-[120ms]', item.expanded && 'rotate-90')} />}
              {opens ? <span className="min-w-0 sm:truncate">{item.label}</span> : item.label}
            </button>
          ) : (
            <span title={title} className={name}>{item.label}</span>
          )}
          {item.sub && <span className="block text-caption text-fg-3 break-keep [overflow-wrap:anywhere]">{wrapText(item.sub)}</span>}
        </div>
        <div className="grid min-w-0 self-stretch max-sm:order-last max-sm:col-span-full sm:items-center">
          {outside ? <span className="text-caption text-fg-3">{t('负债，不画占比条')}</span> : <Bar mode={mode} size={item.size} fraction={fraction} rest={item.rest ?? false} />}
        </div>
        <span
          className={cx(
            'text-right text-table max-sm:self-start', numeric,
            unknown ? 'text-fg-3' : mode === 'signed' ? pnlTextClass(item.size) : 'text-fg',
          )}
        >
          <LongValue value={item.display} plain={active} />
        </span>
      </li>
    )
  }
  const inside = items.map((item, index) => ({ item, fraction: fractions[index] }))
    .filter(({ item }) => mode === 'signed' || item.size === null || item.size >= 0)
  const below = mode === 'share' ? items.filter((item) => item.size !== null && item.size < 0) : []
  const hairline = (key: string) => <li key={key} aria-hidden className="col-span-full mx-2 my-1 h-px bg-line" />
  return (
    <ul
      aria-label={caption}
      className={cx(
        // The bars stop at 640 px, so that a value never stands far from its bar.
        '-mx-2 grid min-w-0 grid-cols-[fit-content(16rem)_minmax(3rem,40rem)_auto] justify-start gap-x-4 max-sm:grid-cols-[minmax(0,1fr)_auto]',
        className,
      )}
    >
      {inside.map(({ item, fraction }, index) => [item.divider && index > 0 && hairline(`${item.key}:line`), row(item, fraction)])}
      {below.length > 0 && hairline('below')}
      {below.map((item) => row(item, null, true))}
      {total && (
        <>
          {hairline('total')}
          <li className="col-span-full grid min-h-9 grid-cols-subgrid items-center px-2 py-1 text-table font-medium text-fg">
            <span className="min-w-0 sm:col-span-2">{total.label}</span>
            <span
              className={cx(
                'text-right', numeric,
                shownText(total.display) === UNAVAILABLE ? 'text-fg-3' : mode === 'signed' && pnlTextClass(toneOf(shownText(total.display))),
              )}
            >
              <LongValue value={total.display} />
            </span>
          </li>
        </>
      )}
    </ul>
  )
}
