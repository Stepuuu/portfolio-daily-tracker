// A stretch of the chart being measured: the days it spans, shaded over every pane, and what the stock and each line did between them.
// It reads the lines and changes nothing: the figures of the result stay those of the whole period.
import { X } from 'lucide-react'
import { IconButton, cx, numeric } from '@/components/ui'
import { toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { t, tc } from '@/lib/i18n'
import type { Measured } from './chartData'
import { changeText } from './chartWords'
import type { ChartLabels } from './ChartReadout'

const CARD = 208

export interface MeasureLayerProps {
  /** Pixels from the left of the plot; null while a day is out of view. */
  from: number
  to: number
  plotWidth: number
  /** The height of the panes, without the dates. */
  height: number
  measured: Measured
  labels: ChartLabels
  onClose: () => void
}

export function MeasureLayer({ from, to, plotWidth, height, measured, labels, onClose }: MeasureLayerProps) {
  const [left, right] = [Math.max(0, Math.min(from, to)), Math.min(plotWidth, Math.max(from, to))]
  // Beside the stretch where there is room, else over it.
  const card = right + 8 + CARD <= plotWidth ? right + 8 : left - 8 - CARD >= 0 ? left - 8 - CARD : Math.max(0, right - CARD - 8)
  const own = labels.price ?? t('价格（含分红）')
  // Where the line beside the strategy is the price itself, it is one figure and stands here once.
  const rows = ([
    [own, measured.stock],
    ...(measured.strategy === null && measured.hold === null ? [] : [
      [labels.strategy ?? t('这个策略'), measured.strategy], [labels.hold ?? t('一直持有'), measured.hold],
    ]),
    ...(measured.index === null ? [] : [[labels.index ?? tc('chart', '指数'), measured.index]]),
  ] as [string, number | null][]).filter(([name], at) => !at || name !== own)

  return (
    <div className="pointer-events-none absolute left-0 top-0 z-10 overflow-hidden" style={{ width: plotWidth, height }}>
      <div className="absolute inset-y-0 border-x border-accent bg-accent/10" style={{ left, width: Math.max(1, right - left) }} />
      <div
        role="status" data-chart-measure=""
        className={cx('pointer-events-auto absolute top-7 rounded-md border border-line bg-surface-3 py-2 pl-3 pr-2 text-caption shadow-overlay', numeric)}
        style={{ left: card, width: CARD }}
      >
        <div className="flex items-start justify-between gap-2">
          <p className="text-fg-2">
            {t('{from} 至 {to}', { from: measured.from, to: measured.to })}
            <span className="block text-fg-3">{t('{count} 个交易日', { count: measured.sessions })}</span>
          </p>
          <IconButton icon={X} label={t('结束测量')} size="sm" tipAlign="end" onClick={onClose} className="-mr-0.5 -mt-1 h-6 w-6" />
        </div>
        <dl className="mt-1 flex flex-col gap-0.5 pr-1">
          {rows.map(([name, value]) => (
            <div key={name} className="flex justify-between gap-3">
              <dt className="truncate text-fg-2">{name}</dt>
              <dd className={cx('font-medium', value === null ? 'text-fg-3' : pnlTextClass(toneOf(changeText(value))))}>{changeText(value)}</dd>
            </div>
          ))}
        </dl>
      </div>
    </div>
  )
}
