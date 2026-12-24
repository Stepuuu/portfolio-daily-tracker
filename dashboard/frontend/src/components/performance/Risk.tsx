import type { ReactNode } from 'react'
import { LongValue, MethodNote, Panel, Stat, cx, focusRing, numeric, useMediaQuery, wrapText, type PanelFold } from '@/components/ui'
import { UNAVAILABLE, fmtNumber, fmtRatio, toneOf } from '@/lib/format'
import { t, tc } from '@/lib/i18n'
import { pnlTextClass } from '@/lib/pnlColor'
import { wanColumn } from '@/lib/trackerFormat'
import { endsNow, ratioText } from '@/features/performance/series'
import type { DayResult, Metric, PerformancePayload } from '@/services/performance'

const ratio = (metric: Metric, signed = false) => (metric.value === null ? null : fmtRatio(metric.value, { signed }))

function Returns({ label, metric, children }: { label: string; metric: Metric; children: ReactNode }) {
  const shown = fmtRatio(metric.value, { signed: true })
  return (
    <div className="grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-4 border-b border-line py-2 last:border-b-0">
      <dt className="min-w-0 text-table text-fg-2">
        <span className="text-fg">{label}</span>
        <span className="ml-2 text-fg-3">{metric.value === null ? metric.reason : children}</span>
      </dt>
      <dd className={cx('text-body font-medium', numeric, metric.value === null ? 'font-normal text-fg-3' : pnlTextClass(toneOf(shown.text)))}>
        {metric.value === null ? UNAVAILABLE : <LongValue value={shown} />}
      </dd>
    </div>
  )
}

function Days({ title, days, amount, onDay }: {
  title: string; days: DayResult[]; amount: ReturnType<typeof wanColumn>; onDay: (date: string) => void
}) {
  return (
    <section className="min-w-0">
      <h3 className="mb-1 text-table text-fg-2">{title}</h3>
      {days.length === 0 ? <p className="text-table text-fg-3">{tc('days', '没有')}</p> : (
        <ul>
          {days.map((day) => (
            <li
              key={day.source_date}
              className={cx(
                'relative -mx-2 grid min-h-8 grid-cols-[1fr_auto_4.5rem] items-center gap-x-3 rounded-md px-2 text-table hover:bg-surface-2 coarse:min-h-11',
                numeric,
              )}
            >
              <button
                type="button"
                onClick={() => onDay(day.source_date)}
                className={cx('w-fit rounded-sm text-left text-fg after:absolute after:inset-0 after:content-[""] hover:text-accent', focusRing)}
              >
                {day.date}
              </button>
              <span className="text-right text-fg-2">{amount(day.pnl, { signed: true }).text}</span>
              <span className={cx('text-right', pnlTextClass(toneOf(day.return)))}>{ratioText(day.return)}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

/** How bumpy the period was, the three ways to state its return, and its largest days. */
export function Risk({ data, onDay, fold }: { data: PerformancePayload; onDay: (date: string) => void; fold?: PanelFold }) {
  const { summary } = data
  const wide = useMediaQuery('(min-width: 1280px)')
  // The two lists stand side by side: one unit for both.
  const amount = wanColumn([...data.best_days, ...data.worst_days].map((day) => day.pnl), wide)
  const until = data.points[data.points.length - 1]?.date ?? '—'
  const figure = (metric: Metric) => ({ value: metric.value, unavailableReason: metric.reason ?? undefined })
  return (
    <Panel
      title={t('风险与口径')}
      fold={fold}
      actions={(
        <MethodNote align="end">
          <p>{t('年化波动：每日收益率的标准差乘以 √252。夏普：超过 2% 无风险利率的部分，除以波动。')}</p>
          <p>{t('日胜率：上涨的天数占有结果的天数。盈亏比：上涨日的平均涨幅除以下跌日的平均跌幅。')}</p>
          <p>{t('收益率以净资产为底，含融资放大。当日入金按当日收盘后到账计算，为近似。')}</p>
        </MethodNote>
      )}
    >
      <div className="flex flex-col gap-5">
        <div className="grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-4">
          <Stat label={t('年化波动')} {...figure(summary.volatility)} value={ratio(summary.volatility)} />
          <Stat label={t('夏普')} {...figure(summary.sharpe)} value={summary.sharpe.value === null ? null : fmtNumber(summary.sharpe.value)} />
          <Stat
            label={t('日胜率')} {...figure(summary.win_rate)} value={ratio(summary.win_rate)}
            note={data.return_days > 0 ? t('{days} 天里 {up} 天上涨', { days: data.return_days, up: data.win_days }) : undefined}
          />
          <Stat
            label={t('盈亏比')} {...figure(summary.payoff)} value={summary.payoff.value === null ? null : fmtNumber(summary.payoff.value)}
            note={summary.avg_gain.value !== null && summary.avg_loss.value !== null
              ? t('平均涨 {gain}，跌 {loss}', { gain: ratioText(summary.avg_gain.value, false), loss: ratioText(summary.avg_loss.value.replace(/^-/, ''), false) })
              : undefined}
          />
        </div>
        <div className="grid gap-x-8 gap-y-5 lg:grid-cols-2 xl:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_minmax(0,1fr)]">
          <section className="min-w-0 lg:col-span-2 xl:col-span-1">
            <h3 className="text-table text-fg-2">{t('三种收益率')}</h3>
            <dl>
              <Returns label={t('时间加权')} metric={summary.twr}>{t('去掉入金、出金的影响')}</Returns>
              <Returns label={t('相对累计净投入')} metric={summary.simple_return}>
                {wrapText(endsNow(data)
                  ? t('（净资产 − 累计净投入）÷ 累计净投入，截至 {until}；今日页的总盈亏% 用同一算法', { until })
                  : t('（净资产 − 累计净投入）÷ 累计净投入，截至 {until}', { until }))}
              </Returns>
              <Returns label={t('资金加权')} metric={summary.money_weighted}>{t('考虑入金时点，按年计')}</Returns>
              <Returns label={t('时间加权折年化')} metric={summary.annualized}>{t('按日历天数折算')}</Returns>
            </dl>
          </section>
          <Days title={t('最好的五天')} days={data.best_days} amount={amount} onDay={onDay} />
          <Days title={t('最差的五天')} days={data.worst_days} amount={amount} onDay={onDay} />
        </div>
      </div>
    </Panel>
  )
}
