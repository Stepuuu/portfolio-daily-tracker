// 更正: replacing a booked event by a corrected one. History is never edited: one proposal reverses the event and
// books the corrected one, so both are booked or neither. The corrected event is a new entry made here: it does
// not take over the original's `source` and `external_id`, because the ledger builds an event's id from them and
// the reversed original must keep blocking a second import of the same card or statement line. Its note names
// the event it replaces. Pure TypeScript.
import { identityKey } from '../../lib/instrument.ts'
import { decCmp } from './decimal.ts'
import { CORRECTION_MARK, feeEstimated, noteText } from './events.ts'
import { LEDGER_KIND_STORED } from './kinds.ts'
import { kindLabel, type EntryKind } from './kinds.ts'
import type { LedgerEvent } from './types.ts'
import { t } from '../../lib/i18n.ts'

/** What can be corrected in the form: trades and cash. An opening, a split or a fund entry is reversed and entered again. */
export const CORRECTABLE: EntryKind[] = ['buy', 'sell', 'deposit', 'withdrawal', 'dividend', 'fee', 'interest', 'transfer', 'fx']

export function canCorrect(event: Pick<LedgerEvent, 'kind'>): boolean {
  return (CORRECTABLE as string[]).includes(event.kind)
}

/** "更正 2026-11-16 买入": the form's title. */
export function correctionTitle(event: Pick<LedgerEvent, 'kind' | 'date'>): string {
  return t('更正 {date} {kindLabel}', { date: event.date, kindLabel: kindLabel(event.kind) })
}

/** What the entry form opens with. */
export interface CorrectionDraft {
  corrects: string
  kind: string
  date: string
  account?: string
  ticker?: string
  name?: string
  currency?: string
  quantity?: string
  price?: string
  fee?: string
  amount?: string
  fxRate?: string
  toAccount?: string
  toCurrency?: string
  receivedAmount?: string
  allowMargin?: boolean
  note?: string
}

/**
 * The event as the form's values. A fee that was the estimate is left empty, so that it is estimated again for
 * the corrected figures; the booking marks of the note are left out (what still holds is written again).
 */
export function correctionDraft(event: LedgerEvent, names: Record<string, string> = {}): CorrectionDraft {
  return {
    corrects: event.id, kind: event.kind, date: event.date, account: event.account, ticker: event.ticker,
    name: event.name ?? (event.ticker ? names[event.ticker] : undefined), currency: event.currency, quantity: event.quantity, price: event.price,
    fee: feeEstimated(event) ? undefined : event.fee, amount: event.amount, fxRate: event.fx_rate, toAccount: event.to_account,
    toCurrency: event.to_currency, receivedAmount: event.received_amount, allowMargin: event.allow_margin, note: noteText(event.note) || undefined,
  }
}

/** "〔更正自 2026-11-16 买入 · 记录 3f2a9c01〕": the start of the replaced event's id tells two alike apart. */
export function correctionMark(event: Pick<LedgerEvent, 'id' | 'kind' | 'date'>): string {
  const kind = (LEDGER_KIND_STORED as Record<string, string>)[event.kind] ?? event.kind
  return `〔${CORRECTION_MARK} ${event.date} ${kind} · 记录 ${event.id.slice(0, 8)}〕` // zh-ok: stored
}

const FIGURES = ['quantity', 'price', 'fee', 'amount', 'fx_rate', 'received_amount'] as const
const WORDS = ['kind', 'date', 'account', 'currency', 'to_account', 'to_currency'] as const

/** Whether the corrected event says the same as the original: there is nothing to correct then. */
export function sameEntry(original: LedgerEvent, corrected: Record<string, unknown>): boolean {
  const next = corrected as Partial<LedgerEvent>
  return WORDS.every((key) => (original[key] ?? '') === (next[key] ?? ''))
    && FIGURES.every((key) => (original[key] ?? '') === (next[key] ?? '') || decCmp(original[key] ?? '0', next[key] ?? '0') === 0)
    && identityKey(original.ticker) === identityKey(next.ticker)
    && Boolean(original.allow_margin) === Boolean(next.allow_margin)
    && noteText(original.note) === noteText(next.note)
}

/**
 * The one proposal: the reversal, dated today or on the original's day when that is later (the ledger refuses a
 * reversal before the event it undoes), and the corrected event. `today` is the backend's; null while unknown.
 */
export function correctionEvents(original: LedgerEvent, corrected: Record<string, unknown>, today: string | null): Record<string, unknown>[] {
  return [{ kind: 'reverse', date: today && today > original.date ? today : original.date, target_id: original.id }, corrected]
}
