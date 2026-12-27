// How a figure of a search is written, in one place for the maps, the lines, the table and the sentences.
import type { ReactNode } from 'react'
import { cx, numeric } from '@/components/ui'
import type { SweepMetric } from '@/features/backtest/search3'
import { fmtNumber, toneOf } from '@/lib/format'
import { t } from '@/lib/i18n'
import { pnlTextClass } from '@/lib/pnlColor'
import { changeText } from '../shared/chartWords'
import { StatusIcon } from '../shared/TrustPanel'

export const NONE = '—'

/** A ratio with two places, a return with one: as the maps have room for. */
export const aimText = (value: number | null, metric: SweepMetric): string => (value === null ? NONE : metric === 'total_return' ? shortReturn(value) : fmtNumber(value, { digits: 2 })) // exact-ok: one place for reading

export const shortReturn = (value: number): string => {
  const percent = value * 100
  const text = fmtNumber(percent, { digits: Math.abs(percent) >= 100 ? 0 : 1, signed: true }) // exact-ok: one place for reading
  return `${text}%`
}

/** What lies between two returns, in percentage points and without a sign that would make it read as a return: "+12.34". */
export const pointsText = (value: number): string => fmtNumber(value * 100, { digits: 2, signed: true }) // exact-ok: two places, like the returns beside it
export function Points({ value, className }: { value: number | null | undefined; className?: string }) {
  if (value === null || value === undefined) return <span className="text-fg-3">{NONE}</span>
  return <span className={cx('whitespace-nowrap', numeric, pnlTextClass(toneOf(value)), className)}>{pointsText(value)}</span>
}

/** A return in its colour. */
export function Return({ value, className }: { value: number | null | undefined; className?: string }) {
  if (value === null || value === undefined) return <span className="text-fg-3">{NONE}</span>
  return <span className={cx('whitespace-nowrap', numeric, pnlTextClass(toneOf(value)), className)}>{changeText(value)}</span>
}

/** Holding the stock; where that account could not be filled it is the price with its dividends, and says so. */
export const Held = ({ of }: { of: { hold_return: number | null; hold_note?: string | null } | undefined }) => (
  of?.hold_note ? <span title={of.hold_note} className="whitespace-nowrap"><span className="mr-1 text-caption text-fg-3">{t('价格')}</span><Return value={of.hold_return} /></span> : <Return value={of?.hold_return} />
)

/** Under a row of a table: why it has no figures, or what makes them mean little. */
export function RowNote({ status, children }: { status: 'unknown' | 'warn' | 'skipped'; children: ReactNode }) {
  return <p className="flex max-w-[60rem] gap-1.5 text-caption text-fg-2"><span className="pt-0.5"><StatusIcon status={status} size={12} /></span>{children}</p>
}
