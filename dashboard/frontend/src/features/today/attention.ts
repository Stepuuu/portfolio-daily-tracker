// 需要处理: what the page asks the owner to look at now, one line each with the place that settles it. Alerts
// that fired today, plans and notes whose review date has come, entries waiting for confirmation, and prices
// or rates that are missing or not verified. Pure TypeScript.
import { identityKey } from '../../lib/instrument.ts'
import { alertLine, type AlertEventLike } from './alerts.ts'
import { estimateStatusLabel } from './quoteStatus.ts'
import type { EstimatedEntry, TodayPayload, UnavailableEntry } from './types.ts'
import { tickerNames } from './totals.ts'

export type AttentionKind = 'alert' | 'due' | 'pending' | 'quote'

export interface AttentionItem {
  key: string
  kind: AttentionKind
  text: string
  /** A quieter second part ("尚未入账"). */
  detail?: string
  href: string
  /** Amber: a level was reached, or a figure on the page rests on it. */
  warn: boolean
}

export interface AttentionInput {
  payload: Pick<TodayPayload, 'accounts' | 'totals'> | undefined
  fired: AlertEventLike[]
  plans: { id: number; ticker: string; review_on: string | null }[]
  notes: { id: string; ticker: string; review_on: string }[]
  pending: { id: string; text: string }[]
  /** The address of a stock's page. */
  stockHref: (ticker: string) => string
}

/** Where the holdings table is, for a line about several of its rows. */
export const HOLDINGS_ID = 'holdings'

const CURRENCY_NAME: Record<string, string> = { USD: '美元', HKD: '港币' }

/** "示例宽基", or "示例宽基、示例控股 等 5 项". */
function named(subjects: string[]): string {
  return subjects.length > 2 ? `${subjects.slice(0, 2).join('、')} 等 ${subjects.length} 项` : subjects.join('、')
}

function quoteItem(
  key: string, entries: (EstimatedEntry | UnavailableEntry)[], names: Map<string, string>, single: (entry: EstimatedEntry | UnavailableEntry) => string,
  several: string, stockHref: (ticker: string) => string,
): AttentionItem[] {
  const seen = new Map<string, EstimatedEntry | UnavailableEntry>()
  for (const entry of entries) {
    const id = entry.ticker ? identityKey(entry.ticker) ?? entry.ticker : `fx:${entry.currency}`
    if (!seen.has(id)) seen.set(id, entry)
  }
  const unique = [...seen.values()]
  if (!unique.length) return []
  const subject = (entry: EstimatedEntry | UnavailableEntry) => (entry.ticker ? names.get(entry.ticker) ?? entry.ticker : `${CURRENCY_NAME[entry.currency ?? ''] ?? entry.currency ?? ''}汇率`)
  const [only] = unique
  return [{
    key, kind: 'quote', warn: true,
    text: unique.length === 1 ? `${subject(only)} ${single(only)}` : `${named(unique.map(subject))}${several}`,
    detail: unique.length === 1 ? only.reason : undefined,
    href: unique.length === 1 && only.ticker ? stockHref(only.ticker) : `#${HOLDINGS_ID}`,
  }]
}

/** The lines, the most pressing first. */
export function attentionItems({ payload, fired, plans, notes, pending, stockHref }: AttentionInput): AttentionItem[] {
  const names = tickerNames(payload)
  const missing = (payload?.totals.unavailable ?? [])
  const estimated = (payload?.totals.estimated ?? []).filter((entry) => !missing.some((gone) => gone.ticker === entry.ticker && gone.currency === entry.currency))
  return [
    ...fired.map((event): AttentionItem => {
      const line = alertLine(event)
      return { key: `alert:${event.id}`, kind: 'alert', text: line.text, detail: line.time, href: stockHref(event.ticker), warn: true }
    }),
    ...pending.map((proposal): AttentionItem => ({
      key: `pending:${proposal.id}`, kind: 'pending', text: proposal.text, detail: '尚未入账',
      href: `/ledger?proposal=${encodeURIComponent(proposal.id)}`, warn: false,
    })),
    ...plans.map((plan): AttentionItem => ({
      key: `plan:${plan.id}`, kind: 'due', text: `${names.get(plan.ticker) ?? plan.ticker} 的计划到了复查日`, detail: plan.review_on ?? undefined,
      href: `/plans?plan=${plan.id}`, warn: false,
    })),
    ...notes.map((note): AttentionItem => ({
      key: `note:${note.id}`, kind: 'due', text: `${names.get(note.ticker) ?? note.ticker} 的笔记到了复查日`, detail: note.review_on, href: '/notes', warn: false,
    })),
    ...quoteItem('quote:missing', missing, names, (entry) => (entry.currency && !entry.ticker ? '不可用' : (entry as UnavailableEntry).field === 'day_pnl' ? '算不出今日盈亏' : '没有价格'), '缺价格或汇率', stockHref),
    ...quoteItem('quote:estimated', estimated, names, (entry) => estimateStatusLabel((entry as EstimatedEntry).status), '不是最新行情，按估算显示', stockHref),
  ]
}
