// What holding the stock was like: by span and by year, dividends counted in, and what it paid. The figures are the service's; a year is
// drawn as a bar from zero, so that the good and the bad ones are seen at once.
import { cx, numeric } from '@/components/ui'
import type { DataEvent } from '@/features/backtest/bars3'
import { cashByYear, heardHere, inKind, perShare } from '@/features/backtest/bars3'
import type { DataStats, SpanKey } from '@/features/backtest/contract'
import { currencySymbol, fmtNumber, fmtPct, toneOf } from '@/lib/format'
import { pnlBarClass, pnlTextClass } from '@/lib/pnlColor'
import { t, tc } from '@/lib/i18n'
import { changeText } from '../shared/chartWords'

const SPAN_NAME: Record<SpanKey, string> = { '1y': t('1年'), '3y': t('3年'), '5y': t('5年'), '10y': t('10年'), all: t('全部') }
const NONE = '—'
const percent = (value: number | null) => (value === null ? NONE : fmtPct(value, { ratio: true, digits: 2 })) // exact-ok: two places, as the returns beside it

export function SpanTable({ stats }: { stats: DataStats }) {
  const cell = 'pl-3 text-right max-sm:pl-2'
  return (
    <table className={cx('w-full whitespace-nowrap text-table', numeric)} data-spans="">
      <caption className="sr-only">{t('拿着这只股票，各段时间的收益')}</caption>
      <thead>
        <tr className="h-[26px] text-caption text-fg-3">
          <th scope="col" className="text-left font-normal"><span className="sr-only">{t('多久')}</span></th>
          <th scope="col" className={cx(cell, 'font-normal')}>{tc('core', '收益')}</th>
          <th scope="col" className={cx(cell, 'font-normal')}>{tc('core', '年化')}</th>
          <th scope="col" className={cx(cell, 'font-normal')}>{tc('spans', '最大回撤')}</th>
          <th scope="col" className={cx(cell, 'font-normal')}>{tc('core', '波动')}</th>
        </tr>
      </thead>
      <tbody>
        {stats.spans.map((span) => (
          <tr key={span.key} className="h-[26px] border-t border-line" title={span.problem ?? undefined}>
            <th scope="row" className="text-left font-normal text-fg-2 max-sm:py-1">{SPAN_NAME[span.key]}<span className="ml-1.5 text-caption text-fg-3 max-sm:ml-0 max-sm:block max-sm:leading-4">{t('{day} 起', { day: span.start })}</span></th>
            <td className={cx(cell, 'font-medium', pnlTextClass(toneOf(span.total_return)))}>{changeText(span.total_return)}</td>
            <td className={cx(cell, 'text-fg')}>{span.key === '1y' ? <span title={t('一年的收益就是年化')}>{NONE}</span> : span.annualized_return === null ? NONE : changeText(span.annualized_return)}</td>
            <td className={cx(cell, 'text-fg')}>{percent(span.max_drawdown)}</td>
            <td className={cx(cell, 'text-fg-2')}>{percent(span.volatility)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

/** Why there is a — in the place of a figure, once for each reason. */
export function Refused({ stats }: { stats: DataStats }) {
  const reasons = [...new Set([stats.problem, ...stats.spans.map(({ problem }) => problem), ...stats.yearly.map(({ problem }) => problem)])].filter((text): text is string => Boolean(text))
  return <>{reasons.map((text) => <p key={text} data-refused="" className="text-table text-fg-2">{heardHere(text, true)}</p>)}</>
}

export function YearBars({ stats, most }: { stats: DataStats; most?: number }) {
  const years = [...stats.yearly].reverse().slice(0, most)
  const [up, down] = [Math.max(0, ...years.map((item) => item.total_return ?? 0)), Math.max(0, ...years.map((item) => -(item.total_return ?? 0)))]
  // Zero stands where the largest loss ends, so that both sides use the width there is.
  const whole = up + down || 1
  const zero = down / whole
  return (
    <table className={cx('w-full table-fixed text-table', numeric)} data-years="">
      <caption className="sr-only">{t('拿着这只股票，每一年的收益')}</caption>
      <thead>
        <tr className="h-[26px] text-caption text-fg-3">
          <th scope="col" className="w-[3.25rem] text-left font-normal"><span className="sr-only">{t('年份')}</span></th>
          <td aria-hidden />
          <th scope="col" className="w-[4.75rem] text-right font-normal">{tc('core', '收益')}</th>
          <th scope="col" className="w-[4.25rem] text-right font-normal">{t('年内最深')}</th>
        </tr>
      </thead>
      <tbody>
        {years.map((item) => {
          const gain = item.total_return ?? 0
          const share = Math.abs(gain) / whole
          return (
            <tr key={item.year} className="h-[26px] border-t border-line" title={item.problem ?? undefined}>
              <th scope="row" className="text-left font-normal text-fg-2" title={item.partial ? t('不是完整的一年') : undefined}>{item.year}{item.partial && <span className="text-fg-3" aria-label={t('不是完整的一年')}>*</span>}</th>
              <td aria-hidden className="px-2">
                <span className="relative block h-3">
                  <span className="absolute inset-y-[-3px] w-px bg-line-input/50" style={{ left: `${zero * 100}%` }} />
                  <span className={cx('absolute inset-y-0 rounded-[2px]', pnlBarClass(gain))} style={{ left: `${(gain < 0 ? zero - share : zero) * 100}%`, width: `${share * 100}%` }} />
                </span>
              </td>
              <td className={cx('text-right font-medium', pnlTextClass(toneOf(item.total_return)))}>{changeText(item.total_return)}</td>
              <td className="text-right text-fg-2">{percent(item.max_drawdown)}</td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}

/** What the last twelve months paid, in one line; nothing for a stock that never paid. */
export function YieldLine({ stats, events }: { stats: DataStats; events: DataEvent[] }) {
  // Nobody was asked for them, or what is stored of that year is refused: what is not known is not said.
  if (stats.dividends === false || stats.dividends_12m === null) return null
  const paid = events.some(({ cash_per_share }) => cash_per_share > 0)
  if (!paid) return <p className="text-table text-fg-3">{t('存下的这段时间里没有派过现金。')}</p>
  const { dividends_12m: cash, dividend_yield: yielded } = stats
  return (
    <p className={cx('text-table text-fg-2', numeric)} data-yield="">
      {cash ? t('最近一年每股分了 {cash}，按最后的收盘价算是 {rate}。', { cash: perShare(cash, currencySymbol(stats.currency)), rate: percent(yielded) }) : t('最近一年没有派过现金。')}
    </p>
  )
}

/** Cash per share by year, in the shares of today. */
export function CashYears({ events, currency }: { events: DataEvent[]; currency: string }) {
  const years = cashByYear(events).slice(0, 12)
  const most = Math.max(...years.map(({ cash }) => cash), 0)
  // One number of places for the whole column, so that the points stand under each other.
  const digits = most >= 1 ? 2 : most >= 0.1 ? 3 : 4
  const symbol = currencySymbol(currency)
  const left = events.filter((event) => event.cash_per_share > 0 && inKind(event)).length
  if (!years.length) return null
  return (
    <section aria-label={t('每年每股分了多少')} className="min-w-0">
    <h3 className="pb-1 text-table font-medium text-fg">{t('每年每股分了多少')}</h3>
    <table className={cx('w-full table-fixed text-table', numeric)}>
      <tbody>
        {years.map(({ year, cash, times }) => (
          <tr key={year} className="h-[26px] border-t border-line">
            <th scope="row" className="w-[3.25rem] text-left font-normal text-fg-2">{year}</th>
            <td aria-hidden className="px-2"><span className="block h-3 rounded-[2px] bg-line-input" style={{ width: `${(100 * cash) / most}%` }} /></td>
            <td className="w-24 text-right font-medium text-fg">{symbol}{fmtNumber(cash, { digits })}</td>{/* exact-ok: a sum on today's shares */}
            <td className="w-14 text-right text-fg-3">{t('{count} 次', { count: times })}</td>
          </tr>
        ))}
      </tbody>
    </table>
    <p className="pt-1 text-caption text-fg-3">{t('按现在的一股算：以前的一股后来拆成几股，就除以几。')}{left > 0 && t('分出去的股票和实物不是现金分红，没有算在里面（{count} 次）。', { count: left })}</p>
    </section>
  )
}
