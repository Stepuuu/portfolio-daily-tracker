// 需要处理: what the page asks the owner to look at now, one line each with the place that settles it. Alerts
// that fired today, what the owner's own rule asks to sell, plans and notes whose review date has come, entries waiting
// for confirmation, and prices or rates that are missing or not verified. Pure TypeScript.
import { identityKey } from '../../lib/instrument.ts'
import { alertLine, type AlertEventLike } from './alerts.ts'
import { estimateStatusLabel } from './quoteStatus.ts'
import type { EstimatedEntry, TodayPayload, UnavailableEntry } from './types.ts'
import { tickerNames } from './totals.ts'
import { t } from '../../lib/i18n.ts'

export type AttentionKind = 'rule' | 'alert' | 'due' | 'pending' | 'quote'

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
  /** What the owner's rule asks to sell, as `askLines` (features/myRule/rule.ts) words it, and where it is explained. */
  rule?: { lines: { key: string; text: string; detail?: string }[]; href: string }
  /** The address of a stock's page. */
  stockHref: (ticker: string) => string
}

/** Where the holdings table is, for a line about several of its rows. */
export const HOLDINGS_ID = 'holdings'

const CURRENCY_NAME: Record<string, string> = { USD: t('美元'), HKD: t('港币') }

/** "示例宽基", or "示例宽基、示例控股 等 5 项". */
function named(subjects: string[]): string {
  return subjects.length > 2 ? t('{list} 等 {count} 项', { list: subjects.slice(0, 2).join(t('、')), count: subjects.length }) : subjects.join(t('、'))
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
  const subject = (entry: EstimatedEntry | UnavailableEntry) => (entry.ticker ? names.get(entry.ticker) ?? entry.ticker : t('{CURRENCY_NAME}汇率', { CURRENCY_NAME: CURRENCY_NAME[entry.currency ?? ''] ?? entry.currency ?? '' }))
  const [only] = unique
  return [{
    key, kind: 'quote', warn: true,
    text: unique.length === 1 ? `${subject(only)} ${single(only)}` : `${named(unique.map(subject))}${several}`,
    detail: unique.length === 1 ? only.reason : undefined,
    href: unique.length === 1 && only.ticker ? stockHref(only.ticker) : `#${HOLDINGS_ID}`,
  }]
}

/** The lines, the most pressing first. */
export function attentionItems({ payload, fired, plans, notes, pending, rule, stockHref }: AttentionInput): AttentionItem[] {
  const names = tickerNames(payload)
  const missing = (payload?.totals.unavailable ?? [])
  const estimated = (payload?.totals.estimated ?? []).filter((entry) => !missing.some((gone) => gone.ticker === entry.ticker && gone.currency === entry.currency))
  return [
    // At most two, so they never push the others out of sight.
    ...(rule?.lines ?? []).map((line): AttentionItem => ({ ...line, kind: 'rule', href: rule!.href, warn: true })),
    ...fired.map((event): AttentionItem => {
      const line = alertLine(event)
      return { key: `alert:${event.id}`, kind: 'alert', text: line.text, detail: line.time, href: stockHref(event.ticker), warn: true }
    }),
    ...pending.map((proposal): AttentionItem => ({
      key: `pending:${proposal.id}`, kind: 'pending', text: proposal.text, detail: t('尚未入账'),
      href: `/ledger?proposal=${encodeURIComponent(proposal.id)}`, warn: false,
    })),
    ...plans.map((plan): AttentionItem => ({
      key: `plan:${plan.id}`, kind: 'due', text: t('{get} 的计划到了复查日', { get: names.get(plan.ticker) ?? plan.ticker }), detail: plan.review_on ?? undefined,
      href: `/plans?plan=${plan.id}`, warn: false,
    })),
    ...notes.map((note): AttentionItem => ({
      key: `note:${note.id}`, kind: 'due', text: t('{get} 的笔记到了复查日', { get: names.get(note.ticker) ?? note.ticker }), detail: note.review_on, href: '/notes', warn: false,
    })),
    ...quoteItem('quote:missing', missing, names, (entry) => (entry.currency && !entry.ticker ? t('不可用') : (entry as UnavailableEntry).field === 'day_pnl' ? t('算不出今日盈亏') : t('没有价格')), t('缺价格或汇率'), stockHref),
    ...quoteItem('quote:estimated', estimated, names, (entry) => estimateStatusLabel((entry as EstimatedEntry).status), t('不是最新行情，按估算显示'), stockHref),
  ]
}
