// A text of the service that goes through several days: one line, then a line for each day, and what is true of all of them once at the end.
// Anything else is shown as it is. With `onDay` a day is a button that shows it on the chart.
import { cx, focusRing, numeric } from '@/components/ui'
import { datedNotes } from '@/features/backtest/bars3'
import { t } from '@/lib/i18n'

export function Dated({ text, onDay }: { text: string; onDay?: (day: string) => void }) {
  const parts = datedNotes(text)
  if (!parts) return <>{text}</>
  return (
    <>
      <span>{parts.lead}</span>
      {parts.notes.map((note) => (
        <span key={note.day} data-dated={note.day} className={cx('mt-1 flex gap-2', numeric)}>
          {onDay
            ? <button type="button" data-go={note.day} onClick={() => onDay(note.day)} title={t('在图上看 {day}', { day: note.day })} className={cx('shrink-0 self-start rounded-sm text-accent hover:underline', focusRing)}>{note.day}</button>
            : <span className="shrink-0 text-fg-3">{note.day}</span>}
          <span className="min-w-0">{note.text}</span>
        </span>
      ))}
      {parts.tail && <span className="mt-1 block text-fg-3">{parts.tail}</span>}
    </>
  )
}
