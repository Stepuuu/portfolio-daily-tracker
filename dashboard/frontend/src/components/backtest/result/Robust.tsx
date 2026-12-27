// 是不是碰巧: four ways a good result can be luck, each as one picture and one sentence that says only what was counted.
import { cx, numeric } from '@/components/ui'
import { fmtNumber, fmtPct } from '@/lib/format'
import type { CoreRow, Robust as RobustPart, RunResult3 } from '@/features/backtest/contract'
import { comparedWith, yearsLong } from '@/features/backtest/result3'
import { t } from '@/lib/i18n'
import { coreRows } from '../shared/CoreTable'
import { changeText, plainText } from '../shared/chartWords'
import { ReturnBars } from './Bars'
import { Alone, Figures, Missing, Pair, Part } from './parts'

const share = (value: number) => fmtPct(value, { ratio: true, digits: 0 }) // exact-ok: a chance, never sharper than this
/** 0.947 is not shown as 95 %: it did not reach it. */
const sure = (value: number) => fmtPct(Math.floor(value * 100), { digits: 0 }) // exact-ok: rounded down on purpose

/** "赚 12.30%", "亏 6.34%": a loss is no gain with a minus in front. */
export function wonOrLost(value: number | null): string {
  if (value === null) return '—'
  const size = changeText(Math.abs(value)).replace('+', '')
  return Math.abs(value) < 0.00005 ? t('不赚不亏') : value > 0 ? t('赚 {value}', { value: size }) : t('亏 {value}', { value: size })
}

export function Robust({ result, checking }: { result: RunResult3; checking: boolean }) {
  const { robust, core, trade_stats: stats, era } = result
  if (era === 'legacy') return <Alone>{t('旧记录里没有这一项。')}</Alone>
  if (!result.trades.length) return <Alone>{t('没有交易，就没有什么可以检验。')}</Alone>
  const other = comparedWith(core)
  const hold = other && other.total_return !== null ? { label: other.label, value: other.total_return } : null
  const few = stats.without_best_1 === null && stats.without_best_3 === null
  const waiting = <p role={checking ? 'status' : undefined} className="text-table text-fg-3">{checking ? t('正在算，几秒钟后出现在这里。') : t('没有算完，没有结论。')}</p>
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <Pair>
        <Part title={t('夏普大概在哪里')} says={t('一段历史只是一次抽样。横线是大约九成五把握的范围，点是这段历史算出来的数。')} note={t('横线跨过 0，就分不清是本事还是运气')}>
          <SharpeRanges core={core} />
        </Part>
        <Part title={t('没有最好的几笔会怎样')} note={hold && !few ? t('竖线是{label}', { label: hold.label }) : undefined}>
          {few ? <Missing>{t('做完的交易太少，去掉几笔就没有了。')}</Missing> : (
            <ReturnBars
              label={t('没有最好的几笔会怎样')} hold={hold}
              bars={[
                { key: 'all', label: t('全部交易'), value: core.strategy.total_return, own: true }, { key: '1', label: t('去掉最好的 1 笔'), value: stats.without_best_1 },
                ...(stats.without_best_3 === null ? [] : [{ key: '3', label: t('去掉最好的 3 笔'), value: stats.without_best_3 }]),
              ]}
            />
          )}
        </Part>
      </Pair>
      <Pair>
        <Part title={t('随便挑日子买，也能这样吗')} says={t('同样多的交易，每笔拿同样久，只把买入的日子换成随机的，重复很多次。比大多数随机的都好，才说明日子挑得有用。')}>
          {robust ? <RandomEntry robust={robust} own={core.strategy.total_return} /> : waiting}
        </Part>
        <Part title={t('试了多少次')} says={t('同一只股票的同一段时间，试过的设定越多，越容易碰巧挑到好看的。删掉记录不会让次数变少。')}>
          {robust ? <Tries robust={robust} years={yearsLong(result.series)} /> : waiting}
        </Part>
      </Pair>
    </div>
  )
}

function RandomEntry({ robust, own }: { robust: RobustPart; own: number | null }) {
  const { random_entry: entry, missing } = robust
  if (!entry) return <Missing>{missing.random_entry ?? t('没有做随机对照。')}</Missing>
  return (
    <div className={cx('flex min-w-0 flex-col gap-2', numeric)}>
      <div aria-hidden className="relative mt-5 h-2 rounded-full bg-fg/[.08]">
        <span className="absolute inset-y-0 left-0 rounded-full bg-accent" style={{ width: `${entry.percentile * 100}%` }} />
        <span className="absolute -top-5 -translate-x-1/2 whitespace-nowrap text-caption font-medium text-fg" style={{ left: `clamp(24px, ${entry.percentile * 100}%, calc(100% - 24px))` }}>{t('这个策略')}</span>
        <span className="absolute -top-0.5 h-3 w-0.5 -translate-x-1/2 bg-fg" style={{ left: `${entry.percentile * 100}%` }} />
      </div>
      <p className="flex justify-between text-caption text-fg-3"><span>{t('随机里最差的')}</span><span>{t('随机里最好的')}</span></p>
      <p className="text-table text-fg-2">
        {t('随机挑日子 {draws} 次，{share} 的次数不如这个策略。中间的一次{median}，这个策略{own}。', {
          draws: fmtNumber(entry.draws, { digits: 0, exact: true }), share: share(entry.percentile), median: wonOrLost(entry.median_return), own: wonOrLost(own),
        })}
      </p>
    </div>
  )
}

/** Each way of holding as a line from the low to the high end of its range, on one scale with zero. */
function SharpeRanges({ core }: { core: RunResult3['core'] }) {
  const rows = coreRows(core).filter((item): item is typeof item & { row: CoreRow & { sharpe: number; sharpe_low: number; sharpe_high: number } } =>
    item.row.sharpe !== null && item.row.sharpe_low !== null && item.row.sharpe_high !== null)
  if (!rows.length) return <Missing>{core.strategy.missing.sharpe ?? t('这段时间太短，算不出来。')}</Missing>
  const values = rows.flatMap(({ row }) => [row.sharpe_low, row.sharpe_high])
  const [low, high] = [Math.min(0, ...values), Math.max(0, ...values)]
  const place = (value: number) => `${((value - low) / (high - low || 1)) * 100}%`
  return (
    <div className={cx('grid min-w-0 grid-cols-[max-content_minmax(0,1fr)_max-content] items-center gap-x-4 text-table', numeric)}>
      {rows.map(({ id, row }) => {
        const own = id === 'strategy'
        return (
          <div key={id} className="contents">
            <span className={cx('h-7 max-w-[10rem] truncate leading-7', own ? 'font-medium text-fg' : 'text-fg-2')}>{row.label}</span>
            <span aria-hidden className="relative h-7">
              <span className="absolute inset-y-0 w-px bg-line-input" style={{ left: place(0) }} />
              <span className={cx('absolute top-[13px] h-0.5', own ? 'bg-accent' : 'bg-fg-3')} style={{ left: place(row.sharpe_low), right: `calc(100% - ${place(row.sharpe_high)})` }} />
              <span className={cx('absolute top-[10px] h-2 w-2 -translate-x-1/2 rounded-full', own ? 'bg-accent' : 'bg-fg-3')} style={{ left: place(row.sharpe) }} />
            </span>
            <span className="text-right text-fg-2"><span className={own ? 'font-medium text-fg' : undefined}>{plainText(row.sharpe)}</span><span className="ml-2 text-caption text-fg-3">{t('{low} 到 {high}', { low: plainText(row.sharpe_low), high: plainText(row.sharpe_high) })}</span></span>
          </div>
        )
      })}
    </div>
  )
}

function Tries({ robust, years }: { robust: RobustPart; years: number }) {
  const { tries, other_stocks: others = 0, psr, dsr, min_years, missing } = robust
  const lacking = [...new Set([missing.psr, missing.dsr, missing.min_years].filter(Boolean))]
  return (
    <div className="flex flex-col gap-3">
      <Figures
        label={t('试了多少次')}
        items={[
          { name: t('试过几次'), says: t('换设定、换起止日期都算一次；同样的设定在别的股票上试过，也算进运气里。'), value: t('{count} 次', { count: tries }), more: others ? t('另外还有 {count} 只股票', { count: others }) : undefined },
          ...(psr === null ? [] : [{ name: t('比存利息强的把握'), says: t('按这段历史，夏普真正大于 0 的可能性有多大。这里还没有算上试了多少次。'), value: sure(psr) }]),
          ...(dsr === null ? [] : [{ name: t('比同样仓位好的把握'), says: t('试得多了，就算全都没有用，最好的一次也会好看一些。扣掉这一份以后，它好过每天同样仓位的把握有多大。要到 95% 才算数。'), value: sure(dsr) }]),
          ...(min_years === null ? [] : [{
            name: t('要看多久才够'), says: t('照这段历史的表现，要多少年的数据，把握才到九成五。'), value: min_years > 100 ? t('超过 100 年') : t('{count} 年', { count: fmtNumber(min_years, { digits: 1 }) }), // exact-ok: years, roughly
            more: t('这次是 {count} 年', { count: fmtNumber(years, { digits: 1 }) }), // exact-ok: the same
          }]),
        ]}
      />
      {lacking.map((reason) => <p key={reason} className="text-table text-fg-3">{reason}</p>)}
      {dsr !== null && <p className="text-table text-fg-2">{dsr >= 0.95 ? t('比同样仓位好的把握到了 95%。只说明这段历史。') : t('比同样仓位好的把握不到 95%：可能只是碰巧。')}</p>}
    </div>
  )
}
