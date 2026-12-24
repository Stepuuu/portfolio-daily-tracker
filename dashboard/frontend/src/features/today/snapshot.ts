// The "今日快照" chip on the session line, from `GET /api/routines/status` (kind `close_snapshot`).
import { fmtTime } from '../../lib/format.ts'
import type { Chip } from './quoteStatus.ts'
import { DISPLAY_ZONE } from './session.ts'
import { t } from '../../lib/i18n.ts'

export interface RoutineRun {
  status: 'pending' | 'running' | 'ok' | 'failed' | 'skipped' | 'unavailable'
  status_text?: string
  summary?: string
  /** `waiting` on a `pending` run that waits for a moment (a close not final yet): not a failure. */
  error_category?: string | null
  finished_at?: string | null
  next_attempt_at?: string | null
}

export interface RoutineStatus {
  kind: string
  title?: string
  trading_date?: string | null
  due_at?: string | null
  next_due_at?: string | null
  today?: RoutineRun | null
  error?: string
}

export interface RoutinesStatus {
  now?: string
  scheduler?: { alive: boolean; mode?: string; note?: string | null }
  routines?: RoutineStatus[]
}

export const SNAPSHOT_KIND = 'close_snapshot'

/** A run that waits for a moment (the close snapshot before a market's close is final): not a failure or a retry. */
export const isWaiting = (run: RoutineRun): boolean => run.status === 'pending' && run.error_category === 'waiting'

const time = (iso: string | null | undefined) => (iso ? fmtTime(iso, { timeZone: DISPLAY_ZONE, seconds: false }) : '')

/** The chip, or null when the backend has no close-snapshot routine (the chip is then not shown). */
export function snapshotChip(status: RoutinesStatus | undefined, now: number = Date.now()): Chip | null {
  const routine = status?.routines?.find((item) => item.kind === SNAPSHOT_KIND)
  if (!routine) return null
  const name = t('今日快照')
  if (routine.error) return { label: t('{name} 状态不可用', { name }), tone: 'warn', title: routine.error }
  const run = routine.today
  const alive = status?.scheduler?.alive ?? false
  const note = status?.scheduler?.note ?? undefined
  if (run) {
    switch (run.status) {
      case 'ok': return { label: t('{name} 已完成{finished_atPart}', { name, finished_atPart: run.finished_at ? ` ${time(run.finished_at)}` : '' }), tone: 'neutral', title: run.summary }
      case 'running': return { label: t('{name} 生成中', { name }), tone: 'neutral', title: run.summary }
      case 'pending':
        if (isWaiting(run)) {
          return { label: `${name} ${run.next_attempt_at ? t('{time} 后记入', { time: time(run.next_attempt_at) }) : t('等待中')}`, tone: 'neutral', title: run.summary }
        }
        return { label: t('{name} 待重试{next_attempt_atPart}', { name, next_attempt_atPart: run.next_attempt_at ? ` ${time(run.next_attempt_at)}` : '' }), tone: 'warn', title: run.summary }
      case 'failed': return { label: t('{name} 失败', { name }), tone: 'warn', title: run.summary || t('收盘快照没有生成，可在设置中重试') }
      case 'skipped': return { label: t('{name} 已跳过', { name }), tone: 'neutral', title: run.summary }
      default: return { label: t('{name} 不可用', { name }), tone: 'warn', title: run.summary }
    }
  }
  if (!routine.trading_date || !routine.due_at) return { label: t('今日休市 · 无快照'), tone: 'neutral' }
  const due = Date.parse(routine.due_at)
  if (!alive) return { label: t('{name} 不会自动生成', { name }), tone: 'warn', title: note ?? t('后台调度器未运行') }
  if (Number.isFinite(due) && due > now) return { label: t('{name} {time} 自动生成', { name, time: time(routine.due_at) }), tone: 'neutral' }
  return { label: t('{name} 即将生成', { name }), tone: 'neutral' }
}
