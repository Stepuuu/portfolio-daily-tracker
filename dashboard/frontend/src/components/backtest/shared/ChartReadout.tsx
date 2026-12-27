// The figures on the chart: the day under the crosshair (else the last one) in a line over the price, and in every other pane its name,
// its lines and their values on that day. Prices are always the traded ones; a pane's figures are those the service sent.
import type { ReactNode } from 'react'
import { cx, dayLabel, numeric } from '@/components/ui'
import { toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { t, tc } from '@/lib/i18n'
import type { RunEvent, Trade } from '@/features/backtest/contract'
import { dayChange, drawnApart, type ChartInput, type PriceView } from './chartData'
import { HOLD_LINE, INDEX_LINE, OWN_LINE, PREVIOUS_LINE, methodLine, type LineLook, type PaneId } from './chartTheme'
import { amountText, changeText, plainText, priceText, shareText, volumeText } from './chartWords'

export interface ChartLabels {
  strategy?: string; hold?: string; index?: string
  /** The stock itself over a measured stretch: 价格（含分红） unless its dividends are unknown, or it is an index. */
  price?: string

  /** `hold` where there is little room, over its fall, and over its money in the table. */
  held?: string; fall?: string; money?: string
}

const STROKE: Record<LineLook['token'], string> = {
  accent: 'stroke-accent', 'chart-2': 'stroke-chart-2', 'chart-3': 'stroke-chart-3', text: 'stroke-fg', 'text-3': 'stroke-fg-3', 'border-input': 'stroke-line-input',
} as Record<LineLook['token'], string>
const DASH = { solid: undefined, dotted: '1.5 2.5', dashed: '4 3' }

/** A short piece of a line, as in the drawing. */
export function LookKey({ look }: { look: LineLook }) {
  return (
    <svg aria-hidden width={14} height={8} className="shrink-0">
      <line x1={0} x2={14} y1={4} y2={4} strokeWidth={look.width} strokeDasharray={DASH[look.style]} className={STROKE[look.token]} />
    </svg>
  )
}

/** `short`: where there is no room its name is cut, never its value, and never the whole of it. */
function Figure({ name, value, look, tone, short }: { name: ReactNode; value: string; look?: LineLook; tone?: boolean; short?: boolean }) {
  return (
    <span className={cx('inline-flex items-center gap-1', short ? 'min-w-0' : 'shrink-0')}>
      {look && <LookKey look={look} />}
      <span className={cx('text-fg-3', short && 'min-w-0 truncate')}>{name}</span>
      <span className={tone ? pnlTextClass(toneOf(value)) : 'text-fg'}>{value}</span>
    </span>
  )
}

/** One line of figures. What does not fit wraps out of sight as a whole: a number cut in the middle would be read as another one. */
const ONE_LINE = 'flex h-4 w-max max-w-full flex-wrap items-center gap-x-2 overflow-hidden whitespace-nowrap [&>*]:h-4'

export interface ReadoutProps {
  input: ChartInput
  index: number
  digits: number
  currency: string
  labels: ChartLabels
  events: Pick<RunEvent, 'date' | 'text'>[]
  previous: { title: string; values: (number | null)[] } | null
}

/** Date, prices, change and volume of the day, the method's own lines, and what happened to the shares that day. The prices are those of the
 *  day: where the drawing puts them on another scale (`view` 前复权), the line says so. */
export function DayLine({ input, index, digits, events, view = 'traded', phone, tight = false }: Pick<ReadoutProps, 'input' | 'index' | 'digits' | 'events'> & { view?: PriceView; phone: boolean; tight?: boolean }) {
  const day = input.dates[index]
  const [open, high, low, close] = [input.open[index], input.high[index], input.low[index], input.close[index]]
  const text = (value: number | null) => priceText(value, digits)
  const change = changeText(dayChange(input, index))
  const event = events.find(({ date }) => date === day)
  const lines = (input.indicators ?? []).filter((line) => line.pane === 'price')
  const date = <span className="font-medium text-fg">{dayLabel(day)}</span>
  const halted = close === null
  const moved = halted ? <span className="text-fg-2">{t('停牌')}</span> : <span className={pnlTextClass(toneOf(change))}>{change}</span>
  const then = !halted && view === 'qfq' && drawnApart(input.factor, index) && <span className="text-fg-3">{t('当时成交价')}</span>
  const before = !halted && <><Figure name={t('开')} value={text(open)} /><Figure name={t('高')} value={text(high)} /><Figure name={t('低')} value={text(low)} /></>
  const last = !halted && <Figure name={t('收')} value={text(close)} />
  const volume = <Figure name={tc('chart', '量')} value={volumeText(input.volume[index])} />
  const happened = event && <span className="text-fg-2">{event.text}</span>
  if (phone) {
    return (
      <div data-chart-day="" className={cx('flex h-9 flex-col justify-center text-caption', numeric)}>
        <div className={ONE_LINE}>{date}{last}{moved}{happened}</div>
        <div className={ONE_LINE}>{then}{before}{volume}</div>
      </div>
    )
  }
  return (
    <div data-chart-day="" className={cx(ONE_LINE, 'rounded-sm bg-surface px-1 text-caption', numeric)}>
      {date}{tight ? <>{then}{last}{moved}{before}</> : <>{moved}{then}{before}{last}</>}
      {lines.map((line, at) => <Figure key={line.key} look={methodLine(at)} name={line.label} value={text(line.values[index])} />)}
      {/* The first to give way where there is no room. */}
      {happened}{volume}
    </div>
  )
}

/** The name of a pane with its lines and their values on the day being read; `tight`: short names, and no amount. */
export function PaneLine({ pane, own, tight, ...read }: ReadoutProps & { pane: PaneId; own: string | null; tight: boolean }) {
  const { input, index, currency, labels, previous } = read
  const at = (values: (number | null)[] | null | undefined) => values?.[index] ?? null
  const gain = (values: (number | null)[] | null | undefined) => {
    const value = at(values)
    return changeText(value === null || !input.capital ? null : value / input.capital - 1)
  }
  const parts: Partial<Record<PaneId, ReactNode>> = {
    volume: <Figure name={t('成交量')} value={volumeText(at(input.volume))} />,
    own: (input.indicators ?? []).filter((line) => line.pane === 'own' && line.group === own)
      .map((line, place) => <Figure key={line.key} look={methodLine(place)} name={line.label} value={line.group === 'volume' ? volumeText(line.values[index]) : plainText(line.values[index])} />),
    net: (
      <>
        <Figure look={OWN_LINE} name={labels.strategy ?? (tight ? t('策略') : t('这个策略'))} value={gain(input.equity)} tone />
        {!tight && at(input.equity) !== null && <span className="text-fg-2">{amountText(at(input.equity), currency)}</span>}
        {input.hold && <Figure look={HOLD_LINE} name={tight ? labels.held?.replace(/[（）]/g, '') ?? tc('chart', '持有') : labels.hold ?? t('一直持有')} value={gain(input.hold)} tone short={tight} />}
        {input.index && !tight && <Figure look={INDEX_LINE} name={labels.index ?? tc('chart', '指数')} value={gain(input.index)} tone />}
        {previous && <Figure look={PREVIOUS_LINE} name={tc('chart', '上一次')} value={gain(previous.values)} tone />}
      </>
    ),
    drawdown: (
      <>
        <Figure name={t('回撤')} value={changeText(at(input.drawdown))} />
        {input.hold_drawdown && <Figure look={HOLD_LINE} name={labels.fall ?? t('持有的回撤')} value={changeText(at(input.hold_drawdown))} />}
      </>
    ),
    position: <Figure name={tc('chart', '仓位')} value={shareText(at(input.position))} />,
  }
  return parts[pane] ? <div className={cx(ONE_LINE, tight && pane === 'net' && !previous && '!flex-nowrap', 'rounded-sm bg-surface px-1 text-caption', numeric)}>{parts[pane]}</div> : null
}

/** One trade in a line: its days, its prices as traded and what it brought. */
export function tradeLine(trade: Trade, digits: number, currency: string): string {
  const said = {
    no: trade.no, buy: trade.buy_date, bought: priceText(trade.buy_price, digits), sold: priceText(trade.sell_price, digits), days: trade.days,
    gain: changeText(trade.return), money: amountText(trade.pnl, currency), reason: trade.exit_reason_zh,
  }
  return trade.open
    ? t('第 {no} 笔 · {buy} 买 {bought} · 还拿着，最后收盘 {sold} · {days} 个交易日 · {gain}（{money}）', said)
    : t('第 {no} 笔 · {buy} 买 {bought} · {sell} 卖 {sold} · {days} 个交易日 · {gain}（{money}）· {reason}', { ...said, sell: trade.sell_date })
}
