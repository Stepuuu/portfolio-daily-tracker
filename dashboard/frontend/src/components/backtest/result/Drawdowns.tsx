// The deepest falls, five at most, of the net value: how deep, from when to when, and how long the way back took. A row shows its days on the chart.
import { cx, focusRing } from '@/components/ui'
import type { RunResult3 } from '@/features/backtest/contract'
import { t } from '@/lib/i18n'
import { changeText } from '../shared/chartWords'
import { useSpace } from '../shared/space'
import type { Jump } from './jump'
import { CELL, Missing, Part, ROW, Table, Th } from './parts'

type Fall = RunResult3['drawdowns'][number]

export interface DrawdownsProps {
  result: Pick<RunResult3, 'drawdowns' | 'era'> & { series: Pick<RunResult3['series'], 'dates'>; trades: { length: number } }
  jump: Jump
}

export function Drawdowns({ result, jump }: DrawdownsProps) {
  const { drawdowns } = result
  const space = useSpace()
  const phone = space === 'phone'
  // Two parts share the room, or there is little of it.
  const short = phone || space === 'mid'
  const day = (date: string) => (short ? date.slice(2) : date)
  const deepest = drawdowns[0]?.depth ?? null
  const show = (fall: Fall) => jump.days({
    from: fall.peak, to: fall.recovered ?? result.series.dates[result.series.dates.length - 1],
    label: fall.recovered
      ? t('回撤 {depth} · {peak} 起跌，{trough} 最低，{recovered} 回到原来的高点', { depth: changeText(fall.depth), peak: fall.peak, trough: fall.trough, recovered: fall.recovered })
      : t('回撤 {depth} · {peak} 起跌，{trough} 最低，到最后一天还没有回到原来的高点', { depth: changeText(fall.depth), peak: fall.peak, trough: fall.trough }),
  })
  return (
    <Part title={t('最深的几次回撤')} says={t('净值从一个高点跌下来，直到回到这个高点，算一次。天数是交易日。')} note={drawdowns.length ? t('点一行，在图上看它') : undefined}>
      {!drawdowns.length ? <Missing>{result.era === 'legacy' ? t('旧记录里没有这一项。') : result.trades.length ? t('净值没有跌破过之前的高点。') : t('没有买入，净值一直没有变。')}</Missing> : (
        <Table
          label={t('最深的几次回撤')}
          head={<><Th left>{t('跌了多少')}</Th><Th>{t('高点')}</Th><Th>{t('最低')}</Th>{!phone && <Th>{t('回到高点')}</Th>}<Th>{t('跌了几天')}</Th><Th>{t('回来几天')}</Th></>}
        >
          {drawdowns.map((fall) => (
            <tr key={fall.peak} onClick={() => show(fall)} className={cx(ROW, 'cursor-pointer hover:bg-surface-2')}>
              <td className="text-left">
                <button type="button" aria-label={t('在图上看 {peak} 开始的这次回撤', { peak: fall.peak })} className={cx('flex items-center gap-2 rounded-sm text-fg', focusRing)}>
                  <span className="w-14 text-left">{changeText(fall.depth)}</span>
                  {!short && <span aria-hidden className="h-1.5 w-12"><span className="block h-full rounded-sm bg-line-input/60" style={{ width: `${deepest ? (fall.depth / deepest) * 100 : 0}%` }} /></span>}
                </button>
              </td>
              <td className={cx(CELL, 'text-fg-2')}>{day(fall.peak)}</td>
              <td className={cx(CELL, 'text-fg-2')}>{day(fall.trough)}</td>
              {!phone && <td className={cx(CELL, fall.recovered ? 'text-fg-2' : 'text-fg-3')}>{fall.recovered ? day(fall.recovered) : t('还没有')}</td>}
              <td className={cx(CELL, 'text-fg-2')}>{fall.days_down}</td>
              <td className={cx(CELL, fall.days_back === null ? 'text-fg-3' : 'text-fg-2')}>{fall.days_back ?? t('还没有')}</td>
            </tr>
          ))}
        </Table>
      )}
    </Part>
  )
}
