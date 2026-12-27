// Which days are stored, on one scale for the whole list: the longer the bar, the longer the history; a break is a stretch without prices, amber
// when the checks have a doubt about it, at least 2 px wide so that a single day can be seen.
import { cx, numeric } from '@/components/ui'
import { useWidth } from '@/components/ui/chartHooks'
import { yearMarks, type StockItem, type coverageScale } from '@/features/backtest/bars3'
import { t } from '@/lib/i18n'

type Scale = NonNullable<ReturnType<typeof coverageScale>>
const percent = (share: number): string => `${share * 100}%`

/** Days that nobody has a doubt about (a halt, as a rule) are a break in the bar; those in question are amber. */
export const inDoubt = ({ status, missing }: Pick<StockItem, 'status' | 'missing'>): boolean => Boolean(missing) && (status === 'warn' || status === 'bad')

export function CoverageBar({ item, scale, className }: { item: StockItem; scale: Scale; className?: string }) {
  const [from, to] = [scale.place(item.first), scale.place(item.last)]
  const missing = item.missing ? t('，缺 {count} 天', { count: item.missing }) : ''
  return (
    <span role="img" aria-label={t('{from} 至 {to}{missing}', { from: item.first, to: item.last, missing })} className={cx('relative block h-2 min-w-0 rounded-sm bg-fg/[.06]', className)}>
      <span className="absolute inset-y-0 rounded-sm bg-line-input" style={{ left: percent(from), width: percent(Math.max(0.004, to - from)) }} />
      {item.gaps.map((gap) => (
        <span
          key={gap.from} title={gap.from === gap.to ? t('缺 {day}', { day: gap.from }) : t('缺 {from} 至 {to}，{count} 个交易日', { from: gap.from, to: gap.to, count: gap.days })}
          className={cx('absolute min-w-[2px]', inDoubt(item) ? 'inset-y-[-2px] rounded-[1px] bg-warn' : 'inset-y-0 bg-surface')} style={{ left: percent(scale.place(gap.from)), width: percent(scale.place(gap.to) - scale.place(gap.from)) }}
        />
      ))}
    </span>
  )
}

/** Pixels for the name of a year and the space after it. */
const YEAR_ROOM = 40

/** The years over the bars. */
export function CoverageHead({ scale }: { scale: Scale }) {
  const [box, width] = useWidth<HTMLSpanElement>()
  const room = Math.floor(width / YEAR_ROOM) // exact-ok: how many years fit, in pixels
  return (
    <span ref={box} aria-hidden className={cx('relative block h-4 w-full min-w-36 font-normal', numeric)}>
      {room > 0 && yearMarks(scale.years, room).map((year) => <span key={year} className="absolute top-0 whitespace-nowrap" style={{ left: percent(scale.place(`${year}-01-01`)) }}>{year}</span>)}
    </span>
  )
}
