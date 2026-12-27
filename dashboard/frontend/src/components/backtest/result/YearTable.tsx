// Every year of the run beside holding and the index, with its months as a heat table in the same row. A cell prints its value, so the
// shade is never needed to read it. One tab stop: the arrow keys go from month to month, Enter shows the month on the chart. Where twelve
// months do not fit beside the years they stand under them, on a phone in rows of six.
import { useMemo, useRef, useState, type KeyboardEvent } from 'react'
import { SegmentedControl, cx, numeric } from '@/components/ui'
import { focusRingInset } from '@/components/ui/cx'
import { heatStep } from '@/lib/chart'
import { fmtPct } from '@/lib/format'
import { language, monthWord, t, tc } from '@/lib/i18n'
import { pnlDirection, pnlHeatClass } from '@/lib/pnlColor'
import type { RunResult3 } from '@/features/backtest/contract'
import { comparedName, comparedValues, comparedWith, less, monthsOf, type MonthCell3, type MonthLine } from '@/features/backtest/result3'
import { changeText } from '../shared/chartWords'
import { useSpace } from '../shared/space'
import type { Jump } from './jump'
import { CELL, Gain, HEAD, Part, ROW, Table, Th } from './parts'

const MONTHS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
const linesOf = (own: string, other: string): { value: MonthLine; label: string }[] => [{ value: 'strategy', label: own }, { value: 'hold', label: other }, { value: 'ahead', label: tc('month', '相差') }]
/** Years shown first on a phone, where a year takes two rows. */
const FIRST_YEARS = 3

const monthName = (month: number) => (language() === 'en' ? monthWord(month) : t('{month}月', { month: monthWord(month) }))
/** One place: the shade and the place in the table say the rest, the exact change is on the chart. */
const short = (value: number | null) => (value === null ? '—' : fmtPct(value, { ratio: true, signed: true, digits: 1 })) // exact-ok: see above
const cellId = (year: number, month: number) => `${year}-${month}`

type Year = RunResult3['yearly'][number]

export interface YearTableProps {
  result: Pick<RunResult3, 'yearly' | 'core'> & { series: Pick<RunResult3['series'], 'dates' | 'window' | 'capital' | 'equity' | 'hold'>; trades: { length: number } }
  jump: Jump
  /** For several stocks: what the row `hold` of the core is called there, and what the last column counts. */
  words?: { own: string; other: string; trades: { head: string; says: string } }
}

export function YearTable({ result, jump, words }: YearTableProps) {
  const space = useSpace()
  const phone = space === 'phone'
  const [line, setLine] = useState<MonthLine>(result.trades.length ? 'strategy' : 'hold')
  const [all, setAll] = useState(false)
  const { series, yearly, core } = result
  const [own, other] = [words?.own ?? t('策略'), words?.other ?? comparedName(core)]
  const lines = useMemo(() => linesOf(own, other), [own, other])
  const months = useMemo(() => monthsOf({ ...series, hold: comparedValues({ core, series: series as RunResult3['series'] }) }, line), [core, series, line])
  const years = useMemo(() => [...yearly].sort((a, b) => b.year - a.year), [yearly])
  const table = useRef<HTMLDivElement>(null)
  const [at, setAt] = useState<string | null>(null)
  if (!months.length) return null
  const withIndex = core.index !== null
  const first = at ?? cellId(months[0].year, months[0].months[months[0].months.length - 1].month)

  const move = (event: KeyboardEvent<HTMLElement>, year: number, month: number) => {
    const row = months.findIndex((item) => item.year === year)
    const place = months[row].months.findIndex((item) => item.month === month)
    const around = months[row + (event.key === 'ArrowDown' ? 1 : -1)]?.months
    const next: Record<string, string | undefined> = {
      ArrowLeft: months[row].months[place - 1] && cellId(year, month - 1),
      ArrowRight: months[row].months[place + 1] && cellId(year, month + 1),
      ArrowDown: around?.some((item) => item.month === month) ? cellId(year - 1, month) : undefined,
      ArrowUp: around?.some((item) => item.month === month) ? cellId(year + 1, month) : undefined,
    }
    if (!(event.key in next)) return
    event.preventDefault()
    const id = next[event.key]
    if (!id) return
    setAt(id)
    table.current?.querySelector<HTMLElement>(`[data-month="${id}"]`)?.focus()
  }
  const cell = (year: number, item: MonthCell3, block = false) => {
    const text = short(item.value)
    const name = t('{year} 年 {month}', { year, month: monthName(item.month) })
    const said = changeText(item.value)
    return (
      <button
        key={item.month} type="button" data-month={cellId(year, item.month)} tabIndex={first === cellId(year, item.month) ? 0 : -1}
        title={[t('{name}：{value}', { name, value: said }), ...(item.partial ? [t('不是整月')] : [])].join(' · ')}
        onKeyDown={(event) => move(event, year, item.month)} onFocus={() => setAt(cellId(year, item.month))}
        onClick={() => jump.days({ from: item.from, to: item.to, label: `${name} · ${lines.find(({ value }) => value === line)!.label} ${said}` })}
        className={cx(
          'flex w-full items-center justify-center rounded-[3px] text-caption text-fg hover:shadow-[inset_0_0_0_1px_rgb(var(--border-input))]', numeric,
          block ? 'h-11 flex-col leading-4' : 'h-[26px] coarse:h-11', item.value === null ? 'bg-surface-2' : pnlHeatClass(pnlDirection(item.value), heatStep(item.value)), focusRingInset,
        )}
      >
        {block && <span className="text-fg-2">{monthName(item.month)}</span>}
        {text}
      </button>
    )
  }
  const yearCells = (row: Year | undefined) => (row ? (
    <>
      <td className="pl-5 text-right font-medium max-sm:pl-2.5"><Gain value={row.strategy} /></td>
      <td className={CELL}><Gain value={row.hold} /></td>
      {withIndex && space !== 'phone' && <td className={CELL}><Gain value={row.index} /></td>}
      <td className={CELL}><Gain value={less(row.strategy, row.hold)} /></td>
      <td className={cx(CELL, 'text-fg-2')}>{changeText(row.max_drawdown)}</td>
      {space !== 'phone' && <td className={cx(CELL, 'text-fg-2')}>{row.trades}</td>}
    </>
  ) : <td colSpan={6} />)
  const yearHeads = (
    <>
      <th scope="col" className="pl-5 text-right font-normal max-sm:pl-2.5">{own}</th><Th wrap={phone} says={core.stock && comparedWith(core) === core.stock ? core.hold?.note ?? core.stock.label : undefined}>{other}</Th>
      {withIndex && space !== 'phone' && <Th says={core.index!.label}>{tc('chart', '指数')}</Th>}
      <Th says={t('策略比{label}多多少，单位是百分点。', { label: other })}>{tc('month', '相差')}</Th>
      <Th says={t('这一年里从最高点到之后最低点，最多跌掉多少。')}>{space === 'phone' ? tc('records', '最大回撤') : t('最大回撤')}</Th>
      {space !== 'phone' && <Th says={words?.trades.says ?? t('这一年里卖出的笔数。')}>{words?.trades.head ?? tc('core', '笔数')}</Th>}
    </>
  )
  const yearName = (row: { year: number; partial?: boolean }) => (
    <th scope="row" className="text-left font-normal text-fg">
      {row.year}{row.partial && <span title={t('不满一年')} className="ml-0.5 text-fg-3">*</span>}
    </th>
  )
  const partial = years.some((row) => row.partial)
  const note = [t('点一个月，在图上看它'), ...(partial ? [t('* 不满一年')] : [])].join(' · ')
  const pick = <SegmentedControl<MonthLine> size="sm" ariaLabel={t('每个月显示谁的涨跌')} value={line} onChange={setLine} options={lines} />
  const beside = space === 'wide' || space === 'mid'

  if (beside) {
    return (
      <Part title={t('每年和每月')} note={note} actions={pick}>
        <div ref={table}>
          <Table label={t('每年和每月')} head={<><Th left>{t('年份')}</Th>{MONTHS.map((month) => <th key={month} scope="col" className="w-[4.4%] text-center font-normal">{monthName(month)}</th>)}{yearHeads}</>}>
            {months.map(({ year, months: cells }) => (
              <tr key={year} className={ROW}>
                {yearName(years.find((row) => row.year === year) ?? { year })}
                {MONTHS.map((month) => {
                  const item = cells.find((entry) => entry.month === month)
                  return <td key={month} className="p-px">{item && cell(year, item)}</td>
                })}
                {yearCells(years.find((row) => row.year === year))}
              </tr>
            ))}
          </Table>
        </div>
      </Part>
    )
  }
  const shown = phone && !all ? months.slice(0, FIRST_YEARS) : months
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <Part title={t('每年')} note={partial ? t('* 不满一年') : undefined}>
        <Table label={t('每年')} head={<><Th left>{t('年份')}</Th>{yearHeads}</>}>
          {years.map((row) => <tr key={row.year} className={ROW}>{yearName(row)}{yearCells(row)}</tr>)}
        </Table>
      </Part>
      <Part title={t('每月')} note={t('点一个月，在图上看它')} actions={pick}>
        <div ref={table}>
          {phone ? (
            <div className="flex flex-col gap-3">
              {shown.map(({ year, months: cells }) => (
                <div key={year} className="flex flex-col gap-1">
                  <p className={cx('text-caption text-fg-2', numeric)}>{year}</p>
                  <div className="grid grid-cols-6 gap-0.5">
                    {MONTHS.filter((month) => cells.some((item) => (item.month > 6) === (month > 6))).map((month) => {
                      const item = cells.find((entry) => entry.month === month)
                      return item ? cell(year, item, true) : <span key={month} aria-hidden />
                    })}
                  </div>
                </div>
              ))}
              {shown.length < months.length && (
                <button type="button" onClick={() => setAll(true)} className="h-11 self-start text-table text-accent">{t('全部 {count} 年', { count: months.length })}</button>
              )}
            </div>
          ) : (
            <table className={cx('w-full table-fixed text-table', numeric)}>
              <caption className="sr-only">{t('每月')}</caption>
              <thead><tr className={HEAD}><th scope="col" className="w-12 text-left font-normal">{t('年份')}</th>{MONTHS.map((month) => <th key={month} scope="col" className="text-center font-normal">{monthName(month)}</th>)}</tr></thead>
              <tbody>
                {months.map(({ year, months: cells }) => (
                  <tr key={year} className={ROW}>
                    <th scope="row" className="text-left font-normal text-fg">{year}</th>
                    {MONTHS.map((month) => {
                      const item = cells.find((entry) => entry.month === month)
                      return <td key={month} className="p-px">{item && cell(year, item)}</td>
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </Part>
    </div>
  )
}
