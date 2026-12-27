// The net value beside what it is compared with, above the part of the account that was in shares. The names stand over the chart with the change up to
// the day being read; a click on one takes its line away or brings it in. A row of the tables below shows its days here (`stretch`).
import { useEffect, useMemo, useRef, useState } from 'react'
import { X } from 'lucide-react'
import { IconButton, SegmentedControl, cx, dayLabel, focusRing, numeric } from '@/components/ui'
import type { PortfolioResult } from '@/features/backtest/portfolio/contract'
import { measuredBy } from '@/features/backtest/portfolio/words'
import { axisRatio, toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { t, tc } from '@/lib/i18n'
import { TimeChart, type TimeChartHandle } from '../data/TimeChart'
import type { TimeScene } from '../data/timeEngine'
import { asIndex, indexOn, lastSeen, periodOf, periodViews, type ChartInput, type PeriodId, type View } from '../shared/chartData'
import { LookKey } from '../shared/ChartReadout'
import { HOLD_LINE, INDEX_LINE, OWN_LINE, type LineLook } from '../shared/chartTheme'
import { changeText, chartWords, shareText } from '../shared/chartWords'
import type { Stretch } from '../shared/LinkedChart'
import { useSpace, useTall } from '../shared/space'

type LineId = 'strategy' | 'hold' | 'stock' | 'same_exposure' | 'index'
const LOOKS: Record<LineId, LineLook> = {
  strategy: OWN_LINE, hold: HOLD_LINE, stock: { token: 'chart-2', width: 1.5, style: 'solid' }, same_exposure: { token: 'chart-3', width: 1.5, style: 'dotted' }, index: INDEX_LINE,
}

export function NetChart({ result, stretch, onStretchEnd }: { result: PortfolioResult; stretch: Stretch | null; onStretchEnd: () => void }) {
  const { core, series, title } = result
  const { dates, capital } = series
  const phone = useSpace() === 'phone'
  const tall = useTall()
  const chart = useRef<TimeChartHandle>(null)
  const last = dates.length - 1
  const [on, setOn] = useState<LineId[]>(['strategy', measuredBy(core), 'index'])
  const [view, setView] = useState<View | null>(null)
  const [cursor, setCursor] = useState<number | null>(null)
  const read = Math.max(0, Math.min(cursor ?? (view ? lastSeen(view) : last), last))

  const all = useMemo(() => {
    const values: Record<LineId, number[] | null> = { strategy: series.equity, hold: series.hold, stock: series.stock, same_exposure: series.same_exposure, index: series.index }
    return (Object.keys(LOOKS) as LineId[]).flatMap((id) => { const [row, own] = [core[id], values[id]]; return row && own ? [{ id, label: row.label, values: own }] : [] })
  }, [core, series])
  const marked = useMemo(() => (stretch ? { from: indexOn(dates, stretch.from), to: Math.min(last, indexOn(dates, stretch.to)) } : null), [stretch, dates])
  const scene = useMemo<TimeScene>(() => {
    const words = chartWords(() => dates, result.home)
    const round = (value: number) => Number(value.toPrecision(12)) // exact-ok: a mark of an axis, without the dust of binary numbers
    return {
      // At 1440 × 900 the tabs under the chart are still on the first screen: nobody looks for what does not show.
      dates, marks: [], bands: marked ? [{ from: marked.from - 0.5, to: marked.to + 0.5 }] : [], day: words.day, tick: words.tick,
      panes: [
        {
          id: 'net', height: phone ? 190 : 188 + tall, margins: { top: 0.06, bottom: 0.06 }, guides: [100], zero: 100, value: words.net, mark: (value) => axisRatio(round(value / 100 - 1), { signed: true }),
          // The method is drawn last, over the others, and once before them: the cross of the keyboard stands on the first line.
          lines: ['strategy' as const, ...all.map(({ id }) => id).filter((id) => on.includes(id)).reverse()]
            .map((id, at) => ({ key: at ? id : 'cross', look: LOOKS[id], values: asIndex(all.find((item) => item.id === id)!.values, capital) })),
        },
        { id: 'position', height: 42, margins: { top: 0.45, bottom: 0 }, value: shareText, mark: (value) => (value > 0 ? axisRatio(round(value)) : ''), lines: [{ key: 'position', look: OWN_LINE, values: series.position, columns: true }] },
      ],
    }
  }, [all, on, marked, phone, tall])
  const input = useMemo(() => ({ dates, window: 1 }) as unknown as ChartInput, [dates])
  const periods = useMemo(() => periodViews(input), [input])

  useEffect(() => {
    if (!marked) return
    const room = Math.max(20, (marked.to - marked.from) / 3)
    chart.current?.show({ from: Math.max(0, marked.from - room), to: Math.min(last, marked.to + room) })
  }, [marked])

  const gain = (values: number[], at: number) => changeText(values[at] / capital - 1)
  const spoken = (at: number) => [dayLabel(dates[at]), ...all.filter(({ id }) => on.includes(id)).map(({ label, values }) => `${label} ${gain(values, at)}`), t('股票占 {share}', { share: shareText(series.position[at]) })].join(t('，'))
  return (
    <section aria-label={tc('chart', '净值')} className="flex min-w-0 flex-col gap-1.5">
      <div role="toolbar" aria-label={t('图的工具')} className="flex min-h-8 min-w-0 flex-wrap items-center gap-x-4 gap-y-1.5">
        <SegmentedControl
          size="sm" ariaLabel={t('图上的区间')} value={(view ? periodOf(input, view) ?? '' : 'all') as PeriodId} options={periods.map(({ id, label }) => ({ value: id, label }))}
          onChange={(id) => { const found = periods.find((item) => item.id === id); if (found) chart.current?.show(found.view) }}
        />
        <div data-net-day={dates[read]} className={cx('flex min-w-0 flex-wrap items-center gap-x-1 gap-y-0.5 text-table', numeric)}>
          <span className="mr-2 text-fg-3">{dayLabel(dates[read])}</span>
          {all.map(({ id, label, values }) => {
            const shown = on.includes(id)
            const text = gain(values, read)
            const inner = <><LookKey look={LOOKS[id]} /><span className={shown ? 'text-fg' : 'text-fg-3'}>{label}</span>{shown && <span className={pnlTextClass(toneOf(text))}>{text}</span>}</>
            return id === 'strategy' ? <span key={id} className="inline-flex h-7 items-center gap-1.5 px-1.5 font-medium">{inner}</span> : (
              <button
                key={id} type="button" aria-pressed={shown} data-line={id} title={shown ? t('不画这条线') : t('把这条线也画上')} onClick={() => setOn(shown ? on.filter((item) => item !== id) : [...on, id])}
                className={cx('inline-flex h-7 items-center gap-1.5 rounded-md px-1.5 hover:bg-surface-2 coarse:h-9', !shown && 'opacity-80', focusRing)}
              >
                {inner}
              </button>
            )
          })}
        </div>
      </div>
      {stretch && (
        <p className={cx('flex items-center gap-1 text-table text-fg-2', numeric)} data-stretch=""><span className="min-w-0">{stretch.label}</span><IconButton icon={X} size="sm" label={t('不再标出这一段')} onClick={onStretchEnd} /></p>
      )}
      <div data-linked-chart="">
        <TimeChart
          ref={chart} label={t('{name}的净值，{from} 至 {to}', { name: title, from: dates[0], to: dates[last] })} scene={scene} scope={`${result.id}|${dates.length}`} start={{ from: 0, to: last }} phone={phone}
          onView={setView} onRead={setCursor} spoken={spoken} keysHint={t('← → 移动一天，Shift 十天，+ − 缩放，Esc 结束')}
        >
          {({ index, tops }) => (
            <span className={cx('absolute left-1 rounded-sm bg-surface px-1 text-caption text-fg-3', numeric)} style={{ top: tops[1] + 2 }}>{t('股票占 {share}', { share: shareText(series.position[index]) })}</span>
          )}
        </TimeChart>
      </div>
    </section>
  )
}
