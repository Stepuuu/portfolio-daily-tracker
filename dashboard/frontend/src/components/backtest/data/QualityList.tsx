// What was looked at in the stored days, in the service's words: what is in doubt first, with its days, each of which moves the chart to it.
import { useMemo, useState } from 'react'
import { cx, focusRing, numeric } from '@/components/ui'
import type { DataCheck, DataQuality } from '@/features/backtest/contract'
import { byGravity, datedNotes, dayRuns, withoutTableNote } from '@/features/backtest/bars3'
import { STATUS_WORD } from '@/features/backtest/words3'
import { fmtDateTime } from '@/lib/format'
import { t } from '@/lib/i18n'
import { Dated } from '../shared/Dated'
import { StatusIcon } from '../shared/TrustPanel'
import { RealMoves, Remarks } from './Remarks'

/** Days shown before the rest is asked for. */
const SEEN = 6

/** Days as small buttons: a click shows the day on the chart. `unlisted`: later days that the service counted and did not name; they have no mark on
 *  the chart either, and that is said. */
export function DayChips({ days, onDay, seen = SEEN, unlisted = 0 }: { days: string[]; onDay: (day: string) => void; seen?: number; unlisted?: number }) {
  const [all, setAll] = useState(false)
  const runs = useMemo(() => dayRuns(days), [days])
  const shown = all ? runs : runs.slice(0, seen)
  const left = runs.slice(shown.length).reduce((sum, { count }) => sum + count, 0)
  if (!runs.length) return null
  return (
    <span className={cx('flex flex-wrap gap-1', numeric)}>
      {shown.map(({ from: day, to, count }) => (
        <button key={day} type="button" data-go={day} onClick={() => onDay(day)} title={t('在图上看 {day}', { day })} className={cx('h-6 rounded border border-line px-1.5 text-caption text-fg-2 hover:border-line-input hover:text-fg coarse:h-9 coarse:px-2.5', focusRing)}>{count > 1 ? t('{from} 至 {to}', { from: day, to: to.slice(0, 5) === day.slice(0, 5) ? to.slice(5) : to }) : day}</button>
      ))}
      {left > 0 && <button type="button" onClick={() => setAll(true)} className={cx('h-6 rounded px-1.5 text-caption text-accent hover:underline coarse:h-9', focusRing)}>{t('还有 {count} 天', { count: left })}</button>}
      {left === 0 && unlisted > 0 && <span className="self-center text-caption text-fg-3">{t('这里和图上只标了最早的 {count} 天，后面还有 {more} 天', { count: days.length, more: unlisted })}</span>}
    </span>
  )
}

/** The sentence of a check whose notes stand under it, without them: "9 处要留意". */
function withoutNotes({ text, notes }: DataCheck): string {
  const left = (notes ?? []).reduce((rest, note) => rest.replace(note.text, ''), text)
  return left.replace(MORE_NOTES, '').replace(/\s+/g, ' ').trim()
}
/** The end of that sentence in a run, which sends the reader here. */
const MORE_NOTES = /(还有 \d+ 处，在[^。]*。|There (?:is|are) \d+ more;[^.]*\.)\s*$/ // zh-ok: the service's sentence

export function QualityList({ quality, onDay, readOnlyReason }: { quality: DataQuality; onDay: (day: string) => void; readOnlyReason?: string }) {
  // What is true of every US stock is no finding about this one: it stands under the list, small.
  const general = quality.checks.map(({ id, text }) => (id === 'events' ? withoutTableNote(text).general : '')).join('')
  const checks = byGravity(general ? quality.checks.map((check) => (check.id === 'events' ? { ...check, text: withoutTableNote(check.text).found } : check)) : quality.checks)
  const doubtful = checks.filter(({ status }) => status === 'warn' || status === 'bad')
  const rest = checks.filter(({ status }) => status !== 'warn' && status !== 'bad')
  const notesOf = ({ notes }: DataCheck) => (notes ?? []).filter(({ text }) => !general || !text.includes(general.trim()))
  if (!checks.length) return <p className="text-table text-fg-3">{t('还没有核对过。更新一次就会核对。')}</p>
  return (
    <div data-quality={quality.status} className="flex min-w-0 flex-col">
      {doubtful.map((check) => (
        <div key={check.id} data-check={check.id} className="flex min-w-0 gap-2 border-t border-line py-2 first:border-t-0 first:pt-1">
          <span className="pt-[3px]"><StatusIcon status={check.status} /></span>
          <div className="flex min-w-0 flex-1 flex-col gap-1.5">
            <p className="text-table text-fg-2"><span className="font-medium text-fg">{check.title}</span>{check.status === 'bad' && <span className="ml-1.5 rounded bg-warn/10 px-1 text-caption text-fg">{STATUS_WORD.bad}</span>}<span className="block">{notesOf(check).length ? withoutNotes(check) : <Dated text={check.text} onDay={onDay} />}</span></p>
            <Remarks notes={notesOf(check)} onDay={onDay} />
            {check.days && <RealMoves ticker={quality.ticker} days={check.days} onDay={onDay} readOnlyReason={readOnlyReason} />}
            {check.dates.length > 0 && !notesOf(check).length && !datedNotes(check.text) && <DayChips days={check.dates.filter((day) => !check.days?.some(({ date, confirmed, can_confirm }) => date === day && (confirmed || can_confirm)))} onDay={onDay} unlisted={check.count - check.dates.length} />}
          </div>
        </div>
      ))}
      <ul className={cx('min-w-0 gap-x-10 lg:columns-2 [&>li]:break-inside-avoid', doubtful.length > 0 && 'border-t border-line pt-1')}>
        {rest.map((check) => (
          <li key={check.id} data-check={check.id} className="flex min-w-0 gap-2 py-1 text-table">
            <span className="pt-[3px]"><StatusIcon status={check.status} /></span>
            <div className="min-w-0 text-fg-3"><p><span className="text-fg-2">{check.title}</span>{t('：')}{check.text}</p><Hidden notes={notesOf(check).filter(({ text }) => !check.text.includes(text))} onDay={onDay} />{check.days && <RealMoves ticker={quality.ticker} days={check.days} onDay={onDay} readOnlyReason={readOnlyReason} />}</div>
          </li>
        ))}
      </ul>
      {general && <p data-general="" className="pt-1 text-caption text-fg-3">{general}</p>}
      {quality.checked_at && <p className={cx('pt-1 text-caption text-fg-3', numeric)}>{t('{time} 核对', { time: fmtDateTime(quality.checked_at, { timeZone: 'Asia/Shanghai' }) })}</p>}
    </div>
  )
}

/** Remarks that put nothing in doubt: there for whoever asks. */
function Hidden({ notes, onDay }: { notes: NonNullable<DataCheck['notes']>; onDay: (day: string) => void }) {
  const [open, setOpen] = useState(false)
  if (!notes.length) return null
  return open ? <div className="pt-1"><Remarks notes={notes} onDay={onDay} seen={notes.length} /></div>
    : <button type="button" onClick={() => setOpen(true)} className={cx('rounded-sm text-accent hover:underline', focusRing)}>{t('另有 {count} 条说明', { count: notes.length })}</button>
}
