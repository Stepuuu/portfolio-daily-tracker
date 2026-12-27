// What a check has to say about single days, one line each, a click on the day shows it on the chart: first the few that matter most, the rest
// when they are asked for. And the jumps that no source explains, which only the owner can call real.
import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Button, cx, focusRing, numeric, toast } from '@/components/ui'
import type { DataCheck, DataQuality } from '@/features/backtest/contract'
import { t } from '@/lib/i18n'
import { BACKTEST_KEY, qualityKey, refusal, sayRealMove } from '@/services/backtest'
import { changeText } from '../shared/chartWords'

type Note = NonNullable<DataCheck['notes']>[number]

const DAY_BUTTON = cx('rounded-sm text-accent hover:underline', numeric, focusRing)
const Day = ({ day, onDay }: { day: string; onDay: (day: string) => void }) => (
  <button type="button" data-go={day} onClick={() => onDay(day)} title={t('在图上看 {day}', { day })} className={DAY_BUTTON}>{day}</button>
)

/** The words of a note without the day it begins with: that stands before it as a button. */
const words = ({ date, text }: Note): string => (date && text.startsWith(date) ? text.slice(date.length).replace(/^\s*[：:]?\s*/, '') : text)

export function Remarks({ notes, onDay, seen = 3 }: { notes: Note[]; onDay: (day: string) => void; seen?: number }) {
  const [all, setAll] = useState(false)
  // One more line is no longer than the button that hides it.
  const shown = all || notes.length <= seen + 1 ? notes : notes.slice(0, seen)
  if (!notes.length) return null
  return (
    <div data-remarks={notes.length} className="min-w-0">
      <ul className="flex min-w-0 flex-col gap-1 text-table text-fg-2">
        {shown.map((note, at) => (
          <li key={`${note.date}|${at}`} className={cx('min-w-0', all && note.kind === 'remark' && 'text-fg-3')}>
            {note.date && <><Day day={note.date} onDay={onDay} />{t('：')}</>}{words(note)}
          </li>
        ))}
      </ul>
      {shown.length < notes.length && (
        <button type="button" onClick={() => setAll(true)} className={cx('mt-1 rounded-sm text-table text-accent hover:underline', focusRing)}>{t('全部 {count} 条', { count: notes.length })}</button>
      )}
    </div>
  )
}

/** The days a jump makes the prices doubtful, each with the button that says it was real; what he said can be taken back. */
export function RealMoves({ ticker, days, onDay, readOnlyReason }: { ticker: string; days: NonNullable<DataCheck['days']>; onDay: (day: string) => void; readOnlyReason?: string }) {
  const client = useQueryClient()
  const [busy, setBusy] = useState<string | null>(null)
  const say = async (day: string, real: boolean) => {
    setBusy(day)
    try {
      client.setQueryData<DataQuality>(qualityKey(ticker), await sayRealMove(ticker, day, real))
      // The figures over that day are given again, or no more: on this page, in the list and wherever stocks stand beside each other.
      void client.invalidateQueries({ queryKey: BACKTEST_KEY })
    } catch (exc) {
      toast.warn(t('没有存下来：{problem}', { problem: refusal(exc).message }))
    } finally {
      setBusy(null)
    }
  }
  const asked = days.filter(({ confirmed, can_confirm }) => confirmed || can_confirm)
  if (!asked.length) return null
  return (
    <ul data-real-moves="" className="flex min-w-0 flex-col gap-1">
      {asked.map(({ date, change, confirmed }) => (
        <li key={date} className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 text-table text-fg-2">
          <Day day={date} onDay={onDay} /><span className={cx('text-fg', numeric)}>{changeText(change)}</span>
          {confirmed && <span className="text-fg-3">{t('你确认过这是真实的涨跌')}</span>}
          <Button size="sm" variant={confirmed ? 'ghost' : 'secondary'} loading={busy === date} disabledReason={readOnlyReason} onClick={() => void say(date, !confirmed)}>{confirmed ? t('收回') : t('这是真实的涨跌')}</Button>
        </li>
      ))}
    </ul>
  )
}
