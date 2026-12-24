import type { ReactNode } from 'react'
import { Badge } from '@/components/ui'
import { quoteLine } from '@/features/today/quoteStatus'
import type { TodayRow } from '@/features/today/types'
import { Dot } from './cells'

export interface QuoteLineProps {
  row: TodayRow
  today: string | null
  extra?: ReactNode
  /** The table's caption already gives this row's source and state (features/today/quoteStatus.ts `sharedQuotes`). */
  covered?: boolean
  /** Its price is the morning's last, in the midday break. */
  midday: boolean
}

/**
 * The line under a holding's name: ticker, source and exchange time, a chip for any quote that is not
 * live (amber when the price is not verified), then the row's extra chips (plans, alert rules).
 */
export function QuoteLine({ row, today, extra, covered = false, midday }: QuoteLineProps) {
  const line = quoteLine(row.quote, today, row.estimated, row.estimated_reason, midday)
  const meta = covered ? null : line.meta
  return (
    <div className="flex flex-wrap items-center gap-x-1.5 gap-y-1 text-caption text-fg-3">
      <span className="inline-flex items-center gap-x-1.5 whitespace-nowrap tabular-nums" title={covered && line.meta ? line.meta : undefined}>
        {row.ticker}
        {meta && <><Dot />{meta}</>}
      </span>
      {!covered && line.chip && <Badge tone={line.chip.tone} title={line.chip.title} className="ml-0.5">{line.chip.label}</Badge>}
      {line.estimate && <Badge tone="warn" title={line.estimate.title}>{line.estimate.label}</Badge>}
      {extra}
    </div>
  )
}

/** On a phone a row keeps its chip only when the price is not what it should be. */
export function QuoteWarning({ row, today, midday }: { row: TodayRow; today: string | null; midday: boolean }) {
  // An unavailable price already says so where its figures would stand.
  if (row.quote.status === 'unavailable') return null
  const line = quoteLine(row.quote, today, row.estimated, row.estimated_reason, midday)
  const chip = line.estimate ?? (line.chip?.tone === 'warn' ? line.chip : null)
  return chip ? <Badge tone="warn" title={chip.title}>{chip.label}</Badge> : null
}
