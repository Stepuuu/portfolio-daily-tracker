// Choosing again every half year, as one would have done: the joined line was never chosen on, so it is the fairest picture of what searching
// for numbers with this method was worth. It stands beside holding the stock with the same money in it.
import { useMemo } from 'react'
import { cx, numeric } from '@/components/ui'
import type { Param, WalkForward } from '@/features/backtest/contract'
import { choices, settingText, valueText, type SearchResult, type TriedRow } from '@/features/backtest/search3'
import { plainLabel } from '@/features/backtest/form3'
import { axisRatio, toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { language, t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'
import { ONE_LINE } from '../data/BarsReadout'
import { TimeChart } from '../data/TimeChart'
import type { TimeScene } from '../data/timeEngine'
import { LookKey } from '../shared/ChartReadout'
import { HOLD_LINE, OWN_LINE, labelStrip } from '../shared/chartTheme'
import { changeText, chartWords } from '../shared/chartWords'
import { useSpace } from '../shared/space'
import { Return } from './figures'

export function WalkLine({ walk, name, currency, result, params }: { walk: WalkForward; name: string; currency: string; result: SearchResult; params: Param[] }) {
  const space = useSpace()
  const phone = space === 'phone'
  const { dates, net, same_exposure: same } = walk
  const scene = useMemo<TimeScene>(() => {
    const words = chartWords(() => dates, currency)
    const from1 = (values: number[]) => values.map((value) => (100 * value) / values[0])
    return {
      dates, marks: [], bands: [], day: words.day, tick: words.tick,
      panes: [{
        id: 'net', height: phone ? 186 : 210, margins: { top: labelStrip(phone ? 186 : 210, phone ? 2 : 1), bottom: 0.06 }, guides: [100], zero: 100, value: words.net, mark: (value) => axisRatio(Number((value / 100 - 1).toPrecision(12)), { signed: true }), // exact-ok: a mark of the axis
        lines: [{ key: 'same', look: HOLD_LINE, values: from1(same) }, { key: 'own', look: OWN_LINE, values: from1(net) }],
      }],
    }
  }, [dates, net, same, currency, phone])
  const { times, different } = choices(walk)
  // Each number has a column of its own while there is room for them; the newest choice comes first.
  const picks = walk.picks.map((pick, at) => ({ ...pick, again: at > 0 && walk.picks[at - 1].text === pick.text, params: pick.params as TriedRow['params'] })).reverse()
  const keys = result.grid_keys.filter((key) => (result.grid?.[key]?.length ?? 2) > 1)
  const columns = keys.length > 0 && keys.length <= 3 ? keys : null
  const gain = (values: number[], index: number) => changeText(values[index] / values[0] - 1)
  const lines = [{ look: OWN_LINE, label: phone ? t('重挑') : t('每半年重挑'), values: net }, { look: HOLD_LINE, label: phone ? t('同样仓位') : t('每天同样仓位'), values: same }]
  return (
    <section aria-label={t('每半年重新挑一次')} data-walk="" className="flex min-w-0 flex-col gap-2">
      <div>
        <h3 className="text-title text-fg">{t('要是每半年重新挑一次')}</h3>
        <p className={cx('text-table text-fg-2', numeric)}>
          {tx('只看前两年挑，用半年，再重挑：一共 {own}，每天同样仓位是 {same}。', { own: <Return value={walk.total_return} className="font-medium" />, same: <Return value={walk.same_exposure_return} /> })}
          {language() === 'en' && ' '}{different > 1 ? t('挑了 {times} 次，一共用过 {different} 组不同的数。', { times, different }) : t('挑了 {times} 次，每次都是同一组。', { times })}
        </p>
        {walk.text && <p className="text-table text-fg-3">{walk.text}</p>}
      </div>
      <div className={cx('grid min-w-0 gap-x-8 gap-y-3', space === 'wide' || space === 'mid' ? 'grid-cols-[minmax(0,1fr)_17rem]' : 'grid-cols-1')}>
        <TimeChart
          label={t('{name}：每半年重挑和同样仓位', { name })} scene={scene} scope={`${name}|${dates[0]}|${dates.length}`} start={{ from: 0, to: dates.length - 1 }} phone={phone}
          spoken={(index) => [dates[index], ...lines.map(({ label, values }) => `${label} ${gain(values, index)}`)].join(t('，'))}
        >
          {({ index, width }) => (
            <div className="absolute left-1 top-1" style={{ width: width - 8 }}>
              <div data-chart-day="" className={cx(phone ? 'flex flex-wrap gap-x-2' : ONE_LINE, 'rounded-sm bg-surface px-1 text-caption', numeric)}>
                <span className={cx('font-medium text-fg', phone && 'w-full')}>{dates[index]}</span>
                {lines.map(({ look, label, values }) => <span key={label} className="inline-flex items-center gap-1"><LookKey look={look} /><span className="text-fg-2">{label}</span><span className={pnlTextClass(toneOf(gain(values, index)))}>{gain(values, index)}</span></span>)}
              </div>
            </div>
          )}
        </TimeChart>
        <div className="relative max-h-[248px] min-w-0 overflow-y-auto" tabIndex={picks.length > 8 ? 0 : undefined} role={picks.length > 8 ? 'region' : undefined} aria-label={picks.length > 8 ? t('每半年用的数') : undefined}>
          <table className={cx('w-full text-table', numeric)}>
            <caption className="sr-only">{t('每半年用的数')}</caption>
            <thead className="sticky top-0 bg-surface">
              <tr className="h-[26px] align-bottom text-caption text-fg-3">
                <th scope="col" className="text-left font-normal">{t('从')}</th>
                {columns ? columns.map((key) => <th key={key} scope="col" className="pl-3 text-right font-normal">{plainLabel(result.param_labels[key] ?? key)}</th>) : <th scope="col" className="pl-3 text-left font-normal">{t('用的数')}</th>}
              </tr>
            </thead>
            <tbody>
              {picks.map((pick) => (
                <tr key={pick.from} className={cx('h-[26px] border-t border-line', pick.again ? 'text-fg-3' : 'text-fg')}>
                  <td className="whitespace-nowrap text-fg-2" title={t('{from} 至 {to}', { from: pick.from, to: pick.to })}>{pick.from.slice(0, 7)}</td>
                  {columns ? columns.map((key) => <td key={key} className="pl-3 text-right">{valueText(params.find((param) => param.key === key) ?? null, pick.params[key])}</td>) : <td className="pl-3">{settingText(result, pick, params)}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  )
}
