// The year before each week of the run: the return of the strategy beside that of holding, or the strategy's Sharpe ratio. One lucky stretch
// shows as one hill; a method that keeps working stays above the other line. A click shows that year on the chart.
import { useMemo, useState } from 'react'
import { LineKey, SegmentedControl, TimeSeries, type SeriesLine } from '@/components/ui'
import { axisNumber, axisRatio } from '@/lib/format'
import type { RunResult3 } from '@/features/backtest/contract'
import { comparedName } from '@/features/backtest/result3'
import { t, tc } from '@/lib/i18n'
import { indexOn } from '../shared/chartData'
import { changeText, plainText } from '../shared/chartWords'
import type { Jump } from './jump'
import { Missing, Part } from './parts'

type Shown = 'return' | 'sharpe'
const SHOWN: { value: Shown; label: string }[] = [{ value: 'return', label: tc('core', '收益') }, { value: 'sharpe', label: tc('core', '夏普') }]
/** Sessions of a year, as the service counts them. */
const YEAR = 252
const signedAxis = (value: number) => axisRatio(value, { signed: true })

export function Rolling({ result, jump }: { result: RunResult3; jump: Jump }) {
  const { rolling, series } = result
  const other = comparedName(result.core)
  const [shown, setShown] = useState<Shown>('return')
  const lines = useMemo((): SeriesLine[] => {
    if (!rolling) return []
    if (shown === 'sharpe') return [{ id: 'sharpe', label: t('策略的夏普'), values: rolling.sharpe, display: rolling.sharpe.map((value) => plainText(value)), tone: 'own' }]
    return [
      { id: 'hold', label: other, values: rolling.hold, display: rolling.hold.map((value) => changeText(value)), tone: 'basis' },
      { id: 'strategy', label: t('这个策略'), values: rolling.strategy, display: rolling.strategy.map((value) => changeText(value)), tone: 'own' },
    ]
  }, [rolling, shown, other])
  const show = (at: number) => {
    if (!rolling) return
    const day = rolling.dates[at]
    const from = series.dates[Math.max(0, indexOn(series.dates, day) - YEAR)]
    jump.days({
      from, to: day, label: t('{from} 至 {to} 这一年 · 策略 {gain}，{label} {hold}', { from, to: day, label: other, gain: changeText(rolling.strategy[at]), hold: changeText(rolling.hold[at]) }),
    })
  }
  return (
    <Part
      title={t('回看一年')} says={t('每一周往回数一年（252 个交易日），这一年赚了多少。只有一段好、其他时候都差的方法，在这里看得出来。')}
      note={rolling && shown === 'return' ? <span className="inline-flex items-center gap-3"><Key tone="own" name={t('这个策略')} /><Key tone="basis" name={other} /></span> : undefined}
      actions={rolling && <SegmentedControl<Shown> size="sm" ariaLabel={t('回看一年的什么')} value={shown} onChange={setShown} options={SHOWN} />}
    >
      {rolling ? (
        <TimeSeries
          label={t('回看一年')} dates={rolling.dates} lines={lines} formatAxis={shown === 'return' ? signedAxis : axisNumber} baseline={{ value: 0, label: '' }} height={168} onSelect={show}
        />
      ) : <Missing>{result.era === 'legacy' ? t('旧记录里没有这一项。') : result.trades.length ? t('不满一年，没有可以比的“往前一年”。') : t('没有买入，净值一直没有变。')}</Missing>}
    </Part>
  )
}

function Key({ tone, name }: { tone: 'own' | 'basis'; name: string }) {
  return <span className="inline-flex items-center gap-1.5"><LineKey tone={tone} />{name}</span>
}
