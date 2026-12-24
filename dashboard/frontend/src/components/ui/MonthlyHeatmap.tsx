import { heatStep } from '@/lib/chart'
import { fmtRatio, toneOf } from '@/lib/format'
import { pnlDirection, pnlHeatClass, pnlTextClass } from '@/lib/pnlColor'
import { cx, focusRing, focusRingInset, numeric } from './cx'
import { useWidth } from './chartHooks'
import { useMediaQuery } from './hooks'
import { monthWord, t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

export interface HeatmapMonth {
  /** 1 to 12. */
  month: number
  /** The month's return as a ratio ("0.0312"); null when it is not known. */
  ratio: string | null
  /** Not a whole month (the first one, the current one). */
  partial?: boolean
  /** More about the month, on hover. */
  title?: string
}

export interface HeatmapYear {
  year: number
  /** Only the months the records cover; the others stay blank. */
  months: HeatmapMonth[]
  total: string | null
}

export interface MonthlyHeatmapProps {
  /** What the table shows; read by screen readers. */
  caption: string
  rows: HeatmapYear[]
  onSelect?: (year: number, month: number) => void
  className?: string
}

const MONTHS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
const LEGEND = [t('1% 以内'), '1–3%', '3–6%', t('6% 以上')]

/** Twelve months side by side need this many pixels; under it a year is rows of six, on a phone rows of four. */
const TWELVE = 720
const SIX = 480

/** The months of the rows of `size` that have a record. */
const filled = (row: HeatmapYear, size: number) =>
  MONTHS.filter((month) => row.months.some((item) => Math.ceil(item.month / size) === Math.ceil(month / size))) // exact-ok: calendar months

const shade = (ratio: string | null) => {
  if (ratio === null) return pnlHeatClass('flat', 0)
  const value = Number(ratio) // exact-ok: only picks the cell's shade; the cell prints the string
  return pnlHeatClass(pnlDirection(value), heatStep(value))
}

function Total({ value }: { value: string | null }) {
  return <span className={cx('font-medium', pnlTextClass(toneOf(value)))}>{value === null ? '—' : fmtRatio(value, { signed: true }).text}</span>
}

/**
 * Returns by month: a row per year with its total, deeper colour for a larger move. Every cell prints its
 * signed value, so the colour is never needed to read it. Where twelve months do not fit, each year is a block.
 */
export function MonthlyHeatmap({ caption, rows, onSelect, className }: MonthlyHeatmapProps) {
  const phone = useMediaQuery('(max-width: 767px)')
  const [box, width] = useWidth()
  const across = width === 0 ? (phone ? 4 : 12) : width < SIX ? 4 : width < TWELVE ? 6 : 12
  const partial = rows.some((row) => row.months.some((month) => month.partial))

  const cell = (year: number, month: HeatmapMonth, inset: boolean) => {
    const text = month.ratio === null ? '—' : fmtRatio(month.ratio, { signed: true }).text
    const words = t('{year} 年 {month} 月 {ratioPart}{partialPart}', { year, month: monthWord(month.month), ratioPart: month.ratio === null ? t('不可用') : text, partialPart: month.partial ? t('（不是整月）') : '' })
    const look = cx(
      'relative flex h-9 w-full items-center justify-center rounded-md text-caption coarse:h-11', numeric,
      inset && 'h-12 flex-col leading-4 coarse:h-12',
      month.ratio === null ? 'text-fg-3' : 'text-fg',
      shade(month.ratio),
      month.partial && 'outline-dashed outline-1 -outline-offset-1 outline-line-input/60',
    )
    const content = (
      <>
        {inset && <span>{tx('{month}月', { month: monthWord(month.month) })}</span>}
        <span className={inset ? 'font-medium' : undefined}>{text}</span>
      </>
    )
    const title = [month.title, month.partial ? t('不是整月') : ''].filter(Boolean).join(' · ') || undefined
    if (!onSelect) return <span className={look} title={title}>{content}{month.partial && <span className="sr-only">{t('（不是整月）')}</span>}</span>
    return (
      <button
        type="button"
        title={title}
        aria-label={words}
        onClick={() => onSelect(year, month.month)}
        className={cx(look, 'transition-shadow duration-[120ms] hover:shadow-[inset_0_0_0_1px_rgb(var(--border-input))]', month.partial ? focusRing : focusRingInset)}
      >
        {content}
      </button>
    )
  }

  const key = (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-caption text-fg-3">
      <span>{t('颜色深浅按涨跌幅度')}</span>
      <ul className="flex flex-wrap items-center gap-x-3 gap-y-1">
        {LEGEND.map((text, index) => (
          <li key={text} className="inline-flex items-center gap-1.5">
            <span aria-hidden className="inline-flex gap-0.5">
              <span className={cx('h-3 w-3 rounded-sm', pnlHeatClass('up', (index + 1) as 1 | 2 | 3 | 4))} />
              <span className={cx('h-3 w-3 rounded-sm', pnlHeatClass('down', (index + 1) as 1 | 2 | 3 | 4))} />
            </span>
            {text}
          </li>
        ))}
      </ul>
      {partial && (
        <span className="inline-flex items-center gap-1.5">
          <span aria-hidden className="h-3 w-3 rounded-sm outline-dashed outline-1 -outline-offset-1 outline-line-input/60" />
          {t('不是整月')}
        </span>
      )}
    </div>
  )

  if (across < 12) {
    return (
      <div ref={box} role="group" aria-label={caption} className={cx('flex min-w-0 flex-col gap-4', className)}>
        {rows.map((row) => (
          <section key={row.year} aria-label={t('{year} 年', { year: row.year })}>
            <p className={cx('mb-1 flex items-baseline justify-between text-table', numeric)}>
              <span className="font-medium text-fg">{row.year}</span>
              <span><span className="mr-2 text-fg-3">{t('全年')}</span><Total value={row.total} /></span>
            </p>
            <div className={cx('grid gap-0.5', across === 4 ? 'grid-cols-4' : 'grid-cols-6')}>
              {filled(row, across).map((month) => {
                const found = row.months.find((item) => item.month === month)
                return found ? <div key={month}>{cell(row.year, found, true)}</div> : <div key={month} aria-hidden className="h-12" />
              })}
            </div>
          </section>
        ))}
        {key}
      </div>
    )
  }

  return (
    <div ref={box} className={cx('flex min-w-0 flex-col gap-3', className)}>
      <table className="w-full table-fixed border-separate border-spacing-0.5 text-table">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="text-caption text-fg-3">
            <th scope="col" className="w-14 pb-1 text-left font-medium">{t('年份')}</th>
            {MONTHS.map((month) => <th key={month} scope="col" className="pb-1 text-center font-medium">{tx('{month}月', { month: monthWord(month) })}</th>)}
            <th scope="col" className="w-20 pb-1 pr-1 text-right font-medium">{t('全年')}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.year}>
              <th scope="row" className={cx('text-left font-medium text-fg', numeric)}>{row.year}</th>
              {MONTHS.map((month) => {
                const found = row.months.find((item) => item.month === month)
                return <td key={month} className="p-0">{found ? cell(row.year, found, false) : null}</td>
              })}
              <td className={cx('pr-1 text-right', numeric)}><Total value={row.total} /></td>
            </tr>
          ))}
        </tbody>
      </table>
      {key}
    </div>
  )
}
