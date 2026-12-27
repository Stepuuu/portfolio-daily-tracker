// What each trade went through, in the order they were made: a line from its worst to its best point while held and a dot at its result.
import { cx, numeric, useCrosshair, useWidth, ChartTip, ChartTipRow } from '@/components/ui'
import { crisp, evenLabels, labelWidth, valueAxis, xScale, yScale } from '@/lib/chart'
import { axisRatio } from '@/lib/format'
import type { Trade } from '@/features/backtest/contract'
import { t } from '@/lib/i18n'
import { changeText } from '../shared/chartWords'
import { Missing } from './parts'

const HEIGHT = 128
const mark = (value: number) => axisRatio(value, { signed: true })

export function TradeRanges({ trades, selected, onPick }: { trades: Trade[]; selected: number | null; onPick: (no: number | null) => void }) {
  const [box, width] = useWidth()
  const rows = trades.filter(({ mae, mfe }) => mae !== null && mfe !== null)
  const axis = valueAxis(rows.flatMap((trade) => [trade.mae, trade.mfe, trade.return]), { include: [0], label: mark })
  const labels = evenLabels(axis?.ticks.map(mark) ?? [])
  const gutter = Math.max(28, ...labels.map(labelWidth)) + 10
  const plot = Math.max(0, width - gutter)
  const { index: at, bind } = useCrosshair({ count: rows.length, width: plot, band: true, onSelect: (index) => onPick(rows[index].no) })
  if (!rows.length || !axis) return <Missing>{t('没有记下交易过程中的最好和最差。')}</Missing>
  const x = xScale(rows.length, plot, { band: true })
  const y = yScale(axis, HEIGHT)
  const slot = plot / rows.length
  const [line, dot] = [Math.min(6, Math.max(1, slot * 0.35)), Math.min(3.5, Math.max(1.25, slot * 0.3))]
  const read = at === null ? null : rows[at]
  const lines = (trade: Trade) => [[t('最差'), changeText(trade.mae)], [t('最好'), changeText(trade.mfe)], [t('最后'), changeText(trade.return)]] as const
  return (
    <div ref={box} className="relative min-w-0 select-none" style={{ height: HEIGHT + 20 }}>
      {width > 0 && (
        <svg width={width} height={HEIGHT} aria-hidden className="block overflow-visible">
          {axis.ticks.map((tick, index) => (
            <g key={tick}>
              <line x1={0} x2={plot} y1={crisp(y(tick))} y2={crisp(y(tick))} strokeWidth={1} className={tick === 0 ? 'stroke-line-input' : 'stroke-line'} />
              <text x={plot + 10} y={y(tick)} dy="0.35em" className={cx('fill-fg-3 text-caption', numeric)}>{labels[index]}</text>
            </g>
          ))}
          {rows.map((trade, index) => (
            <g key={trade.no}>
              {(index === at || trade.no === selected) && <rect x={x(index) - slot / 2} width={slot} y={0} height={HEIGHT} className="fill-accent/10" />}
              <rect x={x(index) - line / 2} width={line} y={y(trade.mfe!)} height={Math.max(1, y(trade.mae!) - y(trade.mfe!))} rx={Math.min(1, line / 2)} className="fill-line-input/60" />
              <circle cx={x(index)} cy={y(trade.return)} r={dot} className={trade.return > 0 ? 'fill-up' : trade.return < 0 ? 'fill-down' : 'fill-fg-2'} />
            </g>
          ))}
        </svg>
      )}
      <p aria-hidden className="absolute bottom-0 left-0 text-caption text-fg-3">{t('早')}</p>
      <p aria-hidden className="absolute bottom-0 text-caption text-fg-3" style={{ right: gutter }}>{t('晚')}</p>
      <div
        {...bind} className={cx(bind.className, 'cursor-pointer')} style={{ ...bind.style, right: gutter }} aria-label={t('每笔交易的最差、最好和最后')}
        aria-valuetext={t('第 {no} 笔，{figures}', { no: (read ?? rows[rows.length - 1]).no, figures: lines(read ?? rows[rows.length - 1]).map(([name, value]) => `${name} ${value}`).join(t('，')) })}
      />
      {read && (
        <ChartTip x={x(at!)} plotWidth={plot} width={width} date={t('第 {no} 笔 · {day}', { no: read.no, day: read.buy_date })}>
          {lines(read).map(([name, value], index) => <ChartTipRow key={name} label={name} value={value} tone={index === 2 ? 'auto' : 'flat'} />)}
        </ChartTip>
      )}
    </div>
  )
}
