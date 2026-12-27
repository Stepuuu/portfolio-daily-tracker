// Returns beside each other as bars on one scale: to the right of zero a gain, to the left a loss, and a thin line where holding ended, the
// one result every method has to beat.
import { cx, numeric } from '@/components/ui'
import { pnlBarClass } from '@/lib/pnlColor'
import { t } from '@/lib/i18n'
import { Gain } from './parts'

export interface ReturnBar {
  key: string
  label: string
  /** Quiet words after the label. */
  sub?: string
  value: number | null
  /** The run itself. */
  own?: boolean
}

export function ReturnBars({ label, bars, hold }: { label: string; bars: ReturnBar[]; hold: { label: string; value: number } | null }) {
  const values = [...bars.map(({ value }) => value ?? 0), hold?.value ?? 0, 0]
  const [low, high] = [Math.min(...values), Math.max(...values)]
  const range = high - low || 1
  const place = (value: number) => ((value - low) / range) * 100
  return (
    <div role="group" aria-label={label} className="grid min-w-0 grid-cols-[max-content_minmax(0,1fr)_max-content] items-center gap-x-4 text-table">
      {bars.map(({ key, label: name, sub, value, own }) => (
        <div key={key} className="contents">
          <span className={cx('flex h-7 items-center gap-1.5', own ? 'font-medium text-fg' : 'text-fg-2', numeric)}>{name}{sub && <span className="text-caption font-normal text-fg-3">{sub}</span>}</span>
          <span aria-hidden className="relative h-7">
            {hold && <span className="absolute inset-y-0 w-px bg-fg-3" style={{ left: `${place(hold.value)}%` }} />}
            {value !== null && <span className={cx('absolute top-2 h-3 min-w-0.5 rounded-sm', pnlBarClass(value))} style={{ left: `${place(Math.min(0, value))}%`, width: `${place(Math.max(0, value)) - place(Math.min(0, value))}%` }} />}
          </span>
          <Gain value={value} className={cx('text-right', numeric, own && 'font-medium')} />
        </div>
      ))}
      {hold && (
        <>
          <span className={cx('flex h-7 items-center text-caption text-fg-3', numeric)}>{hold.label}</span>
          <span aria-hidden className="relative h-7 text-caption"><span className="absolute top-0 h-2 w-px bg-fg-3" style={{ left: `${place(hold.value)}%` }} /></span>
          <Gain value={hold.value} className={cx('text-right text-caption', numeric)} />
        </>
      )}
      {!bars.length && <span className="col-span-3 text-fg-3">{t('没有可以比的。')}</span>}
    </div>
  )
}
