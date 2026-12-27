// Every stored day as a table, newest first. A date typed into the field scrolls to it (or to the next day there was trading); a click on a
// day shows it on the chart. Ten years are 2,400 rows, so only the rows in sight are in the page.
import { useEffect, useMemo, useRef, useState } from 'react'
import { Checkbox, DateInput, cx, focusRing, numeric } from '@/components/ui'
import type { DataSeries } from '@/features/backtest/contract'
import { barOf } from '@/features/backtest/bars3'
import { toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { t } from '@/lib/i18n'
import { dayChange } from '../shared/chartData'
import { changeText, priceText, volumeText } from '../shared/chartWords'
import { useSpace } from '../shared/space'

const ROW = 28
const HEIGHT = 420
const SPARE = 10

export function BarsTable({ series, doubts, digits, onDay }: { series: DataSeries; doubts: Map<string, string[]>; digits: number; onDay: (day: string) => void }) {
  const phone = useSpace() === 'phone'
  const box = useRef<HTMLDivElement>(null)
  const [first, setFirst] = useState(0)
  const [typed, setTyped] = useState('')
  const [only, setOnly] = useState(false)
  const [found, setFound] = useState<string | null>(null)
  const { dates } = series
  const notes = useMemo(() => {
    const out = new Map<string, { text: string; doubt: boolean }[]>()
    for (const event of series.events) out.set(event.date, [...out.get(event.date) ?? [], { text: event.text, doubt: false }])
    for (const [day, names] of doubts) out.set(day, [...out.get(day) ?? [], { text: names.join(t('、')), doubt: true }])
    return out
  }, [series.events, doubts])
  const rows = useMemo(() => {
    const all = dates.map((_, index) => dates.length - 1 - index)
    return only ? all.filter((index) => notes.has(dates[index])) : all
  }, [dates, only, notes])
  const noted = dates.some((day) => notes.has(day))
  const find = (day: string) => {
    setTyped(day)
    if (!/^\d{4}-\d{2}-\d{2}$/.test(day) || day < '1980') return
    setOnly(false)
    const at = barOf(series, day)
    setFound(dates[at])
    box.current?.scrollTo({ top: Math.max(0, (dates.length - 1 - at) * ROW - HEIGHT / 2 + ROW) })
  }
  useEffect(() => { box.current?.scrollTo({ top: 0 }); setFirst(0) }, [only])
  const shown = rows.slice(first, first + HEIGHT / ROW + 2 * SPARE)
  const price = (index: number, key: 'open' | 'high' | 'low' | 'close') => (series[key][index] === null && key === 'close' ? t('停牌') : priceText(series[key][index], digits))
  const head = 'px-3 text-right font-normal first:pl-4 last:pr-4 shadow-[inset_0_-1px_0_rgb(var(--border))]'
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <div className="flex min-h-8 flex-wrap items-center gap-x-4 gap-y-2">
        <label className="flex items-center gap-2 text-table text-fg-2">{t('找哪一天')}
          <DateInput size="sm" className="w-36" min={dates[0]} max={dates[dates.length - 1]} value={typed} onChange={(event) => find(event.target.value)} />
        </label>
        {found && typed && found !== typed && <p role="status" className={cx('text-table text-fg-3', numeric)}>{t('那天没有交易，下一个交易日是 {day}。', { day: found })}</p>}
        {noted && <Checkbox checked={only} onChange={(event) => setOnly(event.target.checked)} label={<span className="text-table">{t('只看有分红、拆股或疑问的日子')}</span>} />}
        <p className="ml-auto text-caption text-fg-3 max-sm:hidden">{series.events_known === false ? t('价格是当天的成交价，没有复权；还没有问过分红，涨跌不含分红。') : t('价格是当天的成交价，没有复权；涨跌含分红。')}
</p>
      </div>
      <div
        ref={box} tabIndex={0} role="group" aria-label={t('每天的数字')} style={{ height: Math.min(HEIGHT, rows.length * ROW + 30) }}
        onScroll={(event) => { const top = Math.max(0, Math.floor(event.currentTarget.scrollTop / ROW) - SPARE); if (Math.abs(top - first) >= 4 || top === 0) setFirst(top) }} // exact-ok: rows
        className={cx('min-w-0 overflow-auto rounded-lg border border-line bg-surface', focusRing)}
      >
        <table className={cx('w-full whitespace-nowrap text-table', numeric)} aria-rowcount={rows.length + 1}>
          <thead className="sticky top-0 z-10 bg-surface">
            <tr className="h-7 text-caption text-fg-3">
              <th scope="col" className={cx(head, 'text-left')}>{t('日期')}</th>
              {!phone && <><th scope="col" className={head}>{t('开')}</th><th scope="col" className={head}>{t('高')}</th><th scope="col" className={head}>{t('低')}</th></>}
              <th scope="col" className={head}>{t('收')}</th><th scope="col" className={head}>{t('涨跌')}</th><th scope="col" className={head}>{t('成交量')}</th>
              {noted && <th scope="col" className={cx(head, 'w-[38%] text-left')}>{t('当天')}</th>}
            </tr>
          </thead>
          <tbody>
            {first > 0 && <tr aria-hidden style={{ height: first * ROW }}><td /></tr>}
            {shown.map((index) => {
              const change = changeText(dayChange(series, index))
              const day = dates[index]
              return (
                <tr key={day} data-day={day} className={cx('h-7 border-b border-line', found === day && 'bg-accent/10')}>
                  <td className="px-3 pl-4"><button type="button" onClick={() => onDay(day)} title={t('在图上看 {day}', { day })} className={cx('rounded-sm text-fg-2 hover:text-accent hover:underline', focusRing)}>{day}</button></td>
                  {!phone && <><td className="px-3 text-right text-fg">{price(index, 'open')}</td><td className="px-3 text-right text-fg">{price(index, 'high')}</td><td className="px-3 text-right text-fg">{price(index, 'low')}</td></>}
                  <td className="px-3 text-right font-medium text-fg">{price(index, 'close')}</td>
                  <td className={cx('px-3 text-right', pnlTextClass(toneOf(change)))}>{change}</td>
                  <td className="px-3 text-right text-fg-2 last:pr-4">{volumeText(series.volume[index])}</td>
                  {noted && <td className="px-3 pr-4">{(notes.get(day) ?? []).map(({ text, doubt }) => <span key={text} className={cx('mr-2', doubt ? 'text-warn' : 'text-fg-2')}>{text}</span>)}</td>}
                </tr>
              )
            })}
            {rows.length - first - shown.length > 0 && <tr aria-hidden style={{ height: (rows.length - first - shown.length) * ROW }}><td /></tr>}
          </tbody>
        </table>
      </div>
    </div>
  )
}
