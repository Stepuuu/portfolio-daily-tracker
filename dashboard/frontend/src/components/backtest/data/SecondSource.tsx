// The stored prices beside those of another source: on how many days both say the same, and the days on which they do not. A row shows its
// day on the chart.
import { cx, focusRing, numeric } from '@/components/ui'
import type { DataQuality } from '@/features/backtest/contract'
import { fmtNumber, fmtPct, fmtQty } from '@/lib/format'
import { t } from '@/lib/i18n'
import { EmptyPlace } from '../shared/PageStates'

const plain = (value: number, digits: number) => fmtNumber(value, { digits, exact: true })

export function SecondSource({ quality: { second_source: second, checks }, digits, onDay }: { quality: DataQuality; digits: number; onDay: (day: string) => void }) {
  // Nothing to compare with, or a source that has not answered yet: the check knows which.
  const why = checks.find(({ id }) => id === 'second_source')?.text
  if (!second) return why ? <p className="text-table text-fg-2">{why}</p> : <EmptyPlace id="noSecondSource" inline />
  const { name, days, first, last, same, differences, more, traded, lacking, partly } = second
  // Rounded down on purpose: 99.996 % is not all of them.
  const share = Math.floor(same * 10000) / 100 // exact-ok: a share that must not be rounded up to all of them
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <p className={cx('text-body text-fg', numeric)}>
        {differences.length === 0 && same >= 1 ? t('和{name}比了 {days} 天，每天都一样。', { name, days: fmtQty(days) })
          : t('和{name}比了 {days} 天，{share} 一样。', { name, days: fmtQty(days), share: fmtPct(share, { digits: 2, exact: true }) })}
        {first && last && <span className="ml-1.5 text-table text-fg-3">{t('{from} 到 {to}，两处都有价格的日子。', { from: first, to: last })}</span>}
      </p>
      {(partly || Boolean(lacking)) && (
        <p className={cx('text-table text-fg-2', numeric)}>
          {partly && traded !== undefined && <span className="mr-1">{t('存下的 {traded} 天里只比了这些，所以不能说整段都核对过。', { traded: fmtQty(traded) })}</span>}
          {lacking ? <span>{t('{name}没有其中 {count} 天的价格。', { name, count: fmtQty(lacking) })}</span> : null}
        </p>
      )}
      {differences.length > 0 && (
        <table className={cx('w-full max-w-2xl whitespace-nowrap text-table', numeric)}>
          <caption className="sr-only">{t('两处来源不同的日子')}</caption>
          <thead>
            <tr className="h-7 text-caption text-fg-3">
              <th scope="col" className="text-left font-normal">{t('日期')}</th>
              <th scope="col" className="pl-3 text-left font-normal">{t('哪个数')}</th>
              <th scope="col" className="pl-3 text-right font-normal">{t('存下的')}</th>
              <th scope="col" className="pl-3 text-right font-normal">{name}</th>
              <th scope="col" className="pl-3 text-right font-normal">{t('相差')}</th>
            </tr>
          </thead>
          <tbody>
            {differences.map(({ date, field, ours, theirs }) => (
              <tr key={`${date}|${field}`} className="h-7 border-t border-line">
                <td><button type="button" data-go={date} onClick={() => onDay(date)} title={t('在图上看 {day}', { day: date })} className={cx('rounded-sm text-accent hover:underline', focusRing)}>{date}</button></td>
                <td className="pl-3 text-fg-2">{FIELDS[field] ?? field}</td>
                <td className="pl-3 text-right font-medium text-fg">{plain(ours, digits)}</td>
                <td className="pl-3 text-right text-fg">{plain(theirs, digits)}</td>
                <td className="pl-3 text-right text-fg-2">{theirs ? fmtPct(ours / theirs - 1, { ratio: true, signed: true, digits: 2 }) : '—'}</td>{/* exact-ok: the size of the difference */}
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {more > 0 && <p className="text-caption text-fg-3">{t('还有 {count} 天没有列出来。', { count: more })}</p>}
    </div>
  )
}

/** The service names a price by its column where it has no words of its own for it. */
const FIELDS: Record<string, string> = { close: t('收盘价'), open: t('开盘价'), high: t('最高价'), low: t('最低价'), volume: t('成交量') }
