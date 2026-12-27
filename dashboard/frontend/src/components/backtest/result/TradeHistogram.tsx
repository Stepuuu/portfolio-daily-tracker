// How many trades ended with which return, in the columns the service counted. Red and green meet at zero. A column is a button.
import { cx, numeric } from '@/components/ui'
import { focusRingInset } from '@/components/ui/cx'
import { axisRatio } from '@/lib/format'
import { pnlBarClass } from '@/lib/pnlColor'
import type { Bin } from '@/features/backtest/result3'
import { t } from '@/lib/i18n'

const HEIGHT = 128
const edge = (value: number) => axisRatio(value, { signed: true })
export const binText = (bin: Bin): string => t('{from} 到 {to}', { from: edge(bin.from), to: edge(bin.to) })

export function TradeHistogram({ bins, chosen, onChoose }: { bins: Bin[]; chosen: number | null; onChoose: (at: number | null) => void }) {
  const [low, high] = [bins[0].from, bins[bins.length - 1].to]
  const range = high - low || 1
  const most = Math.max(...bins.map(({ count }) => count))
  const left = (value: number) => ((value - low) / range) * 100
  // At most eight marks on the axis, and always the zero between red and green.
  const edges = [...new Set(bins.flatMap(({ from, to }) => [from, to]))].sort((a, b) => a - b)
  const step = Math.ceil(edges.length / 8) // exact-ok: every how many marks
  const zero = edges.indexOf(0)
  const marks = edges.filter((_, at) => (at - Math.max(0, zero)) % step === 0)
  return (
    <div className={cx('min-w-0 px-4 text-caption', numeric)}>
      <div className="relative border-b border-line" style={{ height: HEIGHT }} role="group" aria-label={t('每笔赚亏的分布')}>
        {bins.map((bin, at) => (
          <button
            key={bin.from} type="button" aria-pressed={chosen === at} disabled={bin.count === 0} title={t('{range}：{count} 笔', { range: binText(bin), count: bin.count })}
            onClick={() => onChoose(chosen === at ? null : at)}
            className={cx('absolute inset-y-0 flex flex-col items-center justify-end rounded-sm px-px enabled:hover:bg-fg/[.06]', chosen !== null && chosen !== at && 'opacity-50', focusRingInset)}
            style={{ left: `${left(bin.from)}%`, width: `${left(bin.to) - left(bin.from)}%` }}
          >
            {bin.count > 0 && <span className="text-fg-2">{bin.count}</span>}
            <span aria-hidden className={cx('mt-0.5 block w-full rounded-t-sm', pnlBarClass(bin.from < 0 ? 'down' : 'up'))} style={{ height: (bin.count / most) * (HEIGHT - 24) }} />
          </button>
        ))}
      </div>
      <div aria-hidden className="relative h-5 text-fg-3">
        {marks.map((mark) => <span key={mark} className="absolute top-1 -translate-x-1/2 whitespace-nowrap" style={{ left: `${left(mark)}%` }}>{mark === 0 ? '0' : edge(mark)}</span>)}
      </div>
    </div>
  )
}
