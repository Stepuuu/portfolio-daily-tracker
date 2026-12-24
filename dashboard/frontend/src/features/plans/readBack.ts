// A save whose answer was lost (the network, a timeout, a gateway's 5xx) may have been stored. Before anything is
// said, and before the same thing is sent again, the stored records are read back and compared with what was sent.
import { decCmp } from '../ledger/decimal.ts'
import { confirmFailure } from '../ledger/review.ts'
import type { Plan, PlanBody } from './types.ts'
import { listingKey } from './view.ts'
import { t } from '../../lib/i18n.ts'

/** What a failed save means: refused (nothing was stored) or unknown (it may have been). */
export const lostAnswer = (status: number | undefined) => confirmFailure(status) === 'unknown'

export type ReadBack<T> = { state: 'stored'; record: T } | { state: 'absent' } | { state: 'unreadable' }

/** The first look comes at once; a request still on its way may be stored a little later. */
const WAITS = [0, 2_000, 4_000]
const pause = (ms: number) => new Promise<void>((resolve) => { setTimeout(resolve, ms) })

/** Reads until the record shows up. 'absent' only when at least one read was answered. */
export async function readBack<T>(read: () => Promise<T | undefined>, waits: number[] = WAITS, wait = pause): Promise<ReadBack<T>> {
  let answered = false
  for (const ms of waits) {
    if (ms > 0) await wait(ms)
    try {
      const record = await read()
      if (record !== undefined) return { state: 'stored', record }
      answered = true
    } catch {
      // Not readable now: the next look may be.
    }
  }
  return { state: answered ? 'absent' : 'unreadable' }
}

export interface NoteBody {
  ticker: string
  thesis: string
  invalidation: string
  review_on: string
}

const words = (text: string) => text.trim().replace(/\r\n/g, '\n')

export const sameNote = (a: NoteBody, b: NoteBody) => listingKey(a.ticker) === listingKey(b.ticker)
  && words(a.thesis) === words(b.thesis) && words(a.invalidation) === words(b.invalidation) && a.review_on === b.review_on

/** The stored note that `sent` became: the same words, and not one that was there before it was sent. */
export function storedNote<T extends NoteBody & { id: string }>(entries: T[], sent: NoteBody, known: ReadonlySet<string>): T | undefined {
  return entries.find((entry) => !known.has(entry.id) && sameNote(entry, sent))
}

const NUMBERS = ['entry_low', 'entry_high', 'stop_price', 'target_price', 'planned_weight_pct', 'planned_quantity'] as const

const sameNumber = (a: string | null, b: string | null) => (a === null || b === null ? a === b : decCmp(a, b) === 0)

/** The plan holds exactly these fields; its numbers are compared as numbers ("54.50" is stored as "54.5"). */
export function planHolds(plan: Plan, body: PlanBody): boolean {
  return listingKey(plan.ticker) === listingKey(body.ticker) && (plan.account ?? null) === (body.account ?? null)
    && words(plan.thesis) === words(body.thesis) && words(plan.invalidation) === words(body.invalidation)
    && (plan.review_on ?? null) === (body.review_on ?? null)
    && NUMBERS.every((field) => sameNumber(plan[field], body[field] ?? null))
}

/** The stored plan that `sent` became; `known` are the plans there before it, null when the list had not been read. */
export function storedPlan<T extends Plan>(plans: T[], sent: PlanBody, known: ReadonlySet<number> | null): T | undefined {
  return plans.find((plan) => (known ? !known.has(plan.id) : plan.status === 'draft') && planHolds(plan, sent))
}

/** No answer and nothing certain to say: the page shows 结果未知 with this message, never 没有保存. */
export class UnknownOutcome extends Error {}

export const notConfirmed = (state: 'absent' | 'unreadable', what: string, again: string) => (state === 'absent'
  ? t('没有收到后端的回答，目前也没有查到这{what}。再按「{again}」会先核对，已经存入就不会重复。', { what, again })
  : t('没有收到后端的回答，也无法核对这{what}有没有存入。连接恢复后再按「{again}」：会先核对，已经存入就不会重复。', { what, again }))
