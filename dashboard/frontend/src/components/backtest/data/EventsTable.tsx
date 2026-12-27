// Every dividend and split of the stored years, newest first, with what it was against the price of the day before.
import { useEffect, useState } from 'react'
import { Button, cx, focusRing, numeric } from '@/components/ui'
import type { DataQuality, DataSeries } from '@/features/backtest/contract'
import { partOfPrice, type DataEvent } from '@/features/backtest/bars3'
import { fmtPct } from '@/lib/format'
import { t } from '@/lib/i18n'
import { CashYears } from './HoldingFigures'
import { Remarks } from './Remarks'

/** The close before the day, as traded. */
function closeBefore(series: DataSeries, day: string): number | null {
  let at = series.dates.findIndex((date) => date >= day) - 1
  if (at === -2) at = series.dates.length - 1
  while (at >= 0 && series.close[at] === null) at -= 1
  return at >= 0 ? series.close[at] : null
}

/** Rows before the rest is asked for: a fund that pays every week has hundreds. */
const SEEN = 24

export interface EventsTableProps {
  series: DataSeries
  quality: DataQuality | null
  onDay: (day: string) => void
  /** Asks the sources, for a stock nobody asked them about yet. */
  onAsk: () => void
  /** Why that cannot be done now. */
  blocked?: string
}

export function EventsTable({ series, quality, onDay, onAsk, blocked }: EventsTableProps) {
  const events: (DataEvent & { checked?: boolean })[] = [...series.events].sort((a, b) => b.date.localeCompare(a.date))
  const [all, setAll] = useState(false)
  useEffect(() => setAll(false), [series.ticker])
  // An empty table is an answer only when somebody was asked.
  const unasked = series.events_known === false
  const missing = quality?.checks.find(({ id }) => id === 'events')?.notes?.filter(({ kind }) => kind === 'missing') ?? []
  const notes = (
    <>
      {unasked && (
        <p data-unasked="" className="flex flex-wrap items-center gap-x-3 gap-y-1 text-table text-fg">
          {events.length ? t('这段时间里有些日子还没有问过分红和拆股，下面可能不全。') : t('还没有问过这只股票的分红和拆股。')}
          <Button size="sm" disabledReason={blocked} onClick={onAsk}>{t('现在去问')}</Button>
        </p>
      )}
      {missing.length > 0 && (
        <section aria-label={t('没有算进收益的')} className="flex min-w-0 flex-col gap-1">
          <h3 className="text-table font-medium text-fg">{t('没有算进收益的')}</h3>
          <Remarks notes={missing} onDay={onDay} />
        </section>
      )}
    </>
  )
  if (!events.length) return <div className="flex min-w-0 flex-col gap-3">{notes}{!unasked && <p className="text-table text-fg-3">{t('存下的这段时间里没有分红，也没有拆股。')}</p>}</div>
  const rows = all || events.length <= SEEN + 6 ? events : events.slice(0, SEEN)
  const paid = events.some(({ cash_per_share }) => cash_per_share > 0)
  return (
    <div className="flex min-w-0 flex-col gap-4">
    {notes}
    <div className="grid min-w-0 gap-x-10 gap-y-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <div className="min-w-0">
      <table className={cx('w-full text-table', numeric)}>
        <caption className="sr-only">{t('分红和拆股')}</caption>
        <thead>
          <tr className="h-7 text-caption text-fg-3">
            <th scope="col" className="w-24 text-left font-normal">{t('除权日')}</th>
            <th scope="col" className="pl-3 text-left font-normal">{t('发生了什么')}</th>
            {paid && <th scope="col" className="whitespace-nowrap pl-3 text-right font-normal">{t('占股价')}</th>}
          </tr>
        </thead>
        <tbody>
          {rows.map((event) => {
            const part = partOfPrice(event, closeBefore(series, event.date))
            return (
              <tr key={`${event.date}|${event.text}`} className="h-7 border-t border-line">
                <td className="whitespace-nowrap"><button type="button" data-go={event.date} onClick={() => onDay(event.date)} title={t('在图上看 {day}', { day: event.date })} className={cx('rounded-sm text-accent hover:underline', focusRing)}>{event.date}</button></td>
                <td className="py-1 pl-3 text-fg">{event.text}{event.child && <span className="ml-1.5 text-fg-3">{t('分出 {child}，按收到现金记账', { child: event.child })}</span>}{event.checked === false && <span className="ml-1.5 text-fg-3">{t('只有一处来源')}</span>}{event.paid_on && event.paid_on !== event.date && <span className="ml-1.5 text-fg-3">{t('{day} 到账', { day: event.paid_on })}</span>}</td>
                {paid && <td className="whitespace-nowrap pl-3 text-right text-fg-2">{part === null ? '—' : fmtPct(part, { ratio: true, digits: 2 })}</td>}{/* exact-ok: read beside the amount */}
              </tr>
            )
          })}
        </tbody>
      </table>
      {rows.length < events.length && <Button size="sm" variant="ghost" className="mt-2" onClick={() => setAll(true)}>{t('列出全部 {count} 次', { count: events.length })}</Button>}
      </div>
      <CashYears events={series.events} currency={series.currency} />
    </div>
    </div>
  )
}
