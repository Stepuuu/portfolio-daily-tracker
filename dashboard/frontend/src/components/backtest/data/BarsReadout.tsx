// The figures over the bars of a stock: the bar being read, else the last one, and in every other pane its lines with their values.
// Prices are always those of that day; the view 前复权 only changes the drawing.
import type { ReactNode } from 'react'
import { AlertTriangle } from 'lucide-react'
import { cx, dayLabel, numeric } from '@/components/ui'
import { fmtNumber, toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { t, tc } from '@/lib/i18n'
import type { Bars, Indicator, Step } from '@/features/backtest/bars3'
import { dayChange } from '../shared/chartData'
import type { LineLook } from '../shared/chartTheme'
import { LookKey } from '../shared/ChartReadout'
import { changeText, plainText, priceText, volumeText } from '../shared/chartWords'

export interface DrawnIndicator extends Indicator { look: LineLook }

/** What does not fit wraps out of sight as a whole: a number cut in the middle would be read as another one. */
export const ONE_LINE = 'flex h-4 w-max max-w-full flex-wrap items-center gap-x-2.5 overflow-hidden whitespace-nowrap [&>*]:h-4'

function Figure({ name, value, look }: { name: ReactNode; value: string; look?: LineLook }) {
  return (
    <span className="inline-flex shrink-0 items-center gap-1">
      {look && <LookKey look={look} />}
      <span className="text-fg-3">{name}</span>
      <span className="text-fg">{value}</span>
    </span>
  )
}

/** "2026-12-24 周四", "2026-12-21 至 12-24", "2026-12". */
export function barLabel(bars: Bars, days: string[], index: number, step: Step): string {
  if (step === 'day') return dayLabel(bars.dates[index])
  if (step === 'month') return bars.dates[index].slice(0, 7)
  const [from, to] = [days[bars.from[index]], bars.dates[index]]
  return t('{from} 至 {to}', { from, to: from.slice(0, 5) === to.slice(0, 5) ? to.slice(5) : to })
}

export interface BarLineProps {
  bars: Bars
  days: string[]
  step: Step
  index: number
  digits: number
  /** In the prices of the bar, not of the drawing. */
  lines: DrawnIndicator[]
  /** What was paid, and what is in question, in the days of the bar. */
  events: string[]
  doubts: string[]
  /** The bar is drawn at other prices than these: an event after it changed the scale. */
  apart?: boolean
  phone: boolean
}

export function BarLine({ bars, days, step, index, digits, lines, events, doubts, apart = false, phone }: BarLineProps) {
  const [open, high, low, close] = [bars.open[index], bars.high[index], bars.low[index], bars.close[index]]
  const text = (value: number | null) => priceText(value, digits)
  const change = changeText(dayChange(bars, index))
  const date = <span className="font-medium text-fg">{barLabel(bars, days, index, step)}</span>
  const moved = close === null ? <span className="text-fg-2">{t('停牌')}</span> : <span className={pnlTextClass(toneOf(change))}>{change}</span>
  const then = close !== null && apart && <span className="text-fg-3">{t('当时成交价')}</span>
  const range = close !== null && <><Figure name={t('开')} value={text(open)} /><Figure name={t('高')} value={text(high)} /><Figure name={t('低')} value={text(low)} /></>
  const last = close !== null && <Figure name={t('收')} value={text(close)} />
  const volume = <Figure name={tc('chart', '量')} value={volumeText(bars.volume[index])} />
  const happened = events.length > 0 && <span className="text-fg-2">{events.join(t('；'))}</span>
  const asked = doubts.length > 0 && <span className="inline-flex items-center gap-1 text-warn"><AlertTriangle size={12} aria-hidden />{t('有疑问：{names}', { names: doubts.join(t('、')) })}</span>
  if (phone) {
    return (
      <div data-chart-day="" className={cx('flex h-9 flex-col justify-center text-caption', numeric)}>
        <div className={ONE_LINE}>{date}{last}{moved}{asked}{happened}</div>
        <div className={ONE_LINE}>{then}{range}{volume}</div>
      </div>
    )
  }
  return (
    <div className="flex min-w-0 flex-col items-start">
      <div data-chart-day="" className={cx(ONE_LINE, 'rounded-sm bg-surface px-1 text-caption', numeric)}>{date}{moved}{then}{range}{last}{volume}{asked}{happened}</div>
      {lines.length > 0 && (
        <div data-chart-lines="" className={cx(ONE_LINE, 'mt-0.5 rounded-sm bg-surface px-1 text-caption', numeric)}>
          {lines.map((line) => <Figure key={line.key} look={line.look} name={line.label} value={line.values[index] === null ? '—' : fmtNumber(line.values[index]!, { digits })} />)}{/* exact-ok: a derived price, in the digits of a price */}
        </div>
      )}
    </div>
  )
}

/** The lines of a pane under the candles, with their values on the bar being read. */
export function PaneFigures({ lines, index, volume, name, value = plainText }: { lines: DrawnIndicator[]; index: number; volume?: (number | null)[]; name?: string; value?: (value: number | null) => string }) {
  return (
    <div className={cx(ONE_LINE, 'rounded-sm bg-surface px-1 text-caption', numeric)}>
      {volume && <Figure name={name} value={volumeText(volume[index])} />}
      {lines.map((line) => <Figure key={line.key} look={line.look} name={line.label} value={value(line.values[index])} />)}
    </div>
  )
}
