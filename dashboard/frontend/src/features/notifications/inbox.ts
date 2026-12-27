// The notification bell's list, kept in step with `GET /api/notifications` (backend/api/notifications.py):
// the first page comes newest first; polling asks `after=<cursor>` and gets the newer ones oldest first;
// older pages come with `before=<smallest seq shown>`. Pure functions, so the paging rules are tested.
//
// Two counts are kept: everything unread, and how much of it is a warning or critical (`urgent`). Only the
// second is a number on the bell: a brief that is ready is worth a dot, a stop that was reached a count.
import { t } from '../../lib/i18n.ts'

export type NotificationLevel = 'info' | 'warning' | 'critical'

export interface Notification {
  seq: number
  kind: string
  level: NotificationLevel | string
  title: string
  body: string
  data: Record<string, unknown> | null
  created_at: string
  read_at: string | null
}

/** What every answer of the inbox says about the whole inbox. */
export interface UnreadCounts {
  unread: number
  /** Absent from a backend older than this page. */
  unread_by_level?: Record<NotificationLevel, number>
}

export interface InboxPage extends UnreadCounts {
  items: Notification[]
  last_seq: number
}

export interface Inbox {
  /** Newest first, no duplicates. */
  items: Notification[]
  /** The highest seq seen; the next poll asks for `after=cursor`. */
  cursor: number
  /** Unread in the whole inbox (from the server). */
  unread: number
  /** How many of them are warnings or critical. */
  urgent: number
  /** Whether older notifications may exist beyond the last item shown. */
  hasOlder: boolean
  /** Counts the server's unread counts received; an optimistic change leaves it alone. */
  synced: number
  /**
   * Reads the server confirmed: everything up to `upTo` (全部已读) and single rows. A read that fails
   * later never makes these rows unread again, and a confirmation marks them read whatever came before.
   */
  confirmed: { upTo: number; seqs: number[] }
  /**
   * The oldest seq the person loaded with 加载更早的通知 while the panel is open: polling keeps every row
   * from it on, beyond the usual bound, until the panel closes (`releaseOlder`). Null otherwise.
   */
  keepFrom: number | null
}

/** A mark-read: one row, or everything up to a seq (全部已读). */
export type ReadOperation = { seq: number } | { upTo: number }

function covers(operation: ReadOperation, seq: number): boolean {
  return 'seq' in operation ? operation.seq === seq : seq <= operation.upTo
}

function confirmedRead(inbox: Inbox, seq: number): boolean {
  return seq <= inbox.confirmed.upTo || inbox.confirmed.seqs.includes(seq)
}

export const FIRST_PAGE = 20
export const POLL_PAGE = 200
/** At most this many notifications are kept from polling; older ones can be loaded again on request. */
export const MAX_KEPT = 200
export const POLL_MS = 15_000
const MAX_POLL_MS = 300_000

/** The wait before the next poll after `failures` failed polls in a row: 15 s, then doubling, at most 5 min. */
export function nextPollDelay(failures: number): number {
  return Math.min(POLL_MS * 2 ** Math.max(0, failures), MAX_POLL_MS)
}

/** A warning or critical: something that may need the person, not only their attention some time. */
export function isUrgent(item: Pick<Notification, 'level'>): boolean {
  return item.level === 'warning' || item.level === 'critical'
}

/** The two counts of an answer. Without the levels (an older backend) the urgent rows at hand are counted. */
function counted(counts: UnreadCounts, items: Notification[]): Pick<Inbox, 'unread' | 'urgent'> {
  const levels = counts.unread_by_level
  return { unread: counts.unread, urgent: levels ? levels.warning + levels.critical : items.filter((item) => !item.read_at && isUrgent(item)).length }
}

/** The rows that a newer one took the place of (`data.replaces`: core/routines/evening_notice.py) are read on the server; here too. */
function withoutReplaced(items: Notification[]): Notification[] {
  const by = new Map(items.flatMap(({ data, created_at }) => (Array.isArray(data?.replaces) ? data.replaces.map((seq) => [seq, created_at] as const) : [])))
  return by.size ? items.map((item) => (!item.read_at && by.has(item.seq) ? { ...item, read_at: by.get(item.seq) ?? null } : item)) : items
}

function byNewest(items: Notification[]): Notification[] {
  const seen = new Map<number, Notification>()
  for (const item of items) seen.set(item.seq, item)
  return [...seen.values()].sort((a, b) => b.seq - a.seq)
}

/** The inbox after the first page (no cursor, newest first). */
export function firstPage(page: InboxPage, limit = FIRST_PAGE): Inbox {
  const items = byNewest(page.items)
  return {
    items,
    cursor: Math.max(page.last_seq, ...page.items.map((item) => item.seq), 0),
    ...counted(page, items),
    hasOlder: page.items.length >= limit,
    synced: 1,
    confirmed: { upTo: 0, seqs: [] },
    keepFrom: null,
  }
}

/** How many of the newest rows a list keeps: MAX_KEPT, or more while rows loaded on request are open. */
function bound(items: Notification[], keepFrom: number | null): number {
  if (keepFrom === null) return MAX_KEPT
  return Math.max(MAX_KEPT, items.filter((item) => item.seq >= keepFrom).length)
}

/**
 * Adds a page of newer notifications (`after=cursor`, oldest first). `more` is true when the page was
 * full: more are waiting and the caller asks again right away.
 */
export function addNewer(inbox: Inbox, page: InboxPage, limit = POLL_PAGE): { inbox: Inbox; more: boolean } {
  const last = page.items.length ? page.items[page.items.length - 1].seq : inbox.cursor
  const items = withoutReplaced(byNewest([...page.items, ...inbox.items]))
  // A long-lived page keeps only the newest MAX_KEPT; the rest stay on the server (加载更早的通知). What the
  // person loaded on request stays while the panel is open.
  const kept = items.slice(0, bound(items, inbox.keepFrom))
  return {
    inbox: {
      ...inbox, items: kept, cursor: Math.max(inbox.cursor, last), ...counted(page, kept),
      hasOlder: inbox.hasOlder || kept.length < items.length, synced: inbox.synced + 1,
    },
    more: page.items.length >= limit,
  }
}

/**
 * Adds a page of older notifications (`before=<oldest shown>`, newest first), asked for by the person:
 * they stay, through polls, until the panel closes.
 */
export function addOlder(inbox: Inbox, page: InboxPage, limit = FIRST_PAGE): Inbox {
  const items = byNewest([...inbox.items, ...page.items])
  return {
    ...inbox, items, ...counted(page, items), hasOlder: page.items.length >= limit, synced: inbox.synced + 1,
    keepFrom: items.length ? items[items.length - 1].seq : inbox.keepFrom,
  }
}

/** The panel closed: the list is bounded to the newest MAX_KEPT again; the rest can be loaded again. */
export function releaseOlder(inbox: Inbox): Inbox {
  if (inbox.keepFrom === null) return inbox
  const items = inbox.items.slice(0, MAX_KEPT)
  return { ...inbox, items, keepFrom: null, hasOlder: inbox.hasOlder || items.length < inbox.items.length }
}

/**
 * A mark-read the server accepted, with its unread counts: the rows it covers are read (also one that a
 * failed read had made unread again), and stay read whatever fails later.
 */
export function confirmRead(inbox: Inbox, operation: ReadOperation, counts: UnreadCounts, at = new Date().toISOString()): Inbox {
  const items = inbox.items.map((item) => (covers(operation, item.seq) && !item.read_at ? { ...item, read_at: at } : item))
  const confirmed = 'seq' in operation
    ? { ...inbox.confirmed, seqs: [...inbox.confirmed.seqs.filter((seq) => seq !== operation.seq), operation.seq] }
    : { ...inbox.confirmed, upTo: Math.max(inbox.confirmed.upTo, operation.upTo) }
  return { ...inbox, items, ...counted(counts, items), synced: inbox.synced + 1, confirmed }
}

/** The `before` cursor for the next older page; null when nothing is shown. */
export function oldestSeq(inbox: Inbox): number | null {
  return inbox.items.length ? inbox.items[inbox.items.length - 1].seq : null
}

/** The unread rows `covered` marks, stamped `at`, and both counts down by them. */
function mark(inbox: Inbox, covered: (item: Notification) => boolean, at: string): Inbox {
  const marked = inbox.items.filter((item) => !item.read_at && covered(item))
  if (!marked.length) return inbox
  return {
    ...inbox,
    items: inbox.items.map((item) => (marked.includes(item) ? { ...item, read_at: at } : item)),
    unread: Math.max(0, inbox.unread - marked.length),
    urgent: Math.max(0, inbox.urgent - marked.filter(isUrgent).length),
  }
}

/** One notification marked read locally (the server's counts follow). */
export function markRead(inbox: Inbox, seq: number, at = new Date().toISOString()): Inbox {
  return mark(inbox, (item) => item.seq === seq, at)
}

/** Everything up to `upTo` marked read (what the user has been shown). */
export function markAllRead(inbox: Inbox, upTo: number, at = new Date().toISOString()): Inbox {
  return mark(inbox, (item) => item.seq <= upTo, at)
}

/** "99+" above 99, nothing at zero. */
export function badgeCount(unread: number): string | null {
  if (!unread || unread < 0) return null
  return unread > 99 ? '99+' : String(unread)
}

/** What of a text the list shows before 展开: its first line and its last, which on an evening with other news is the sale his rule asks for.
 * `more`: there are others between them. */
export function shortBody(text: string): { first: string; last: string | null; more: boolean } {
  const lines = text.split('\n').filter((line) => line.trim())
  return { first: lines[0] ?? '', last: lines.length > 1 ? lines[lines.length - 1] : null, more: lines.length > 2 }
}

export interface Bell {
  /** The number on the bell: unread warnings and critical notices. Null for none. */
  count: string | null
  /** Only information is unread: a dot, no number. */
  dot: boolean
  /** The button's name: everything that is unread, and how much of it may need the person. */
  label: string
}

export function bellOf(inbox: Pick<Inbox, 'unread' | 'urgent'> | null): Bell {
  if (!inbox || inbox.unread <= 0) return { count: null, dot: false, label: t('通知') }
  const count = badgeCount(inbox.urgent)
  const urgent = count ? t('，其中 {count} 条需要留意', { count }) : ''
  return { count, dot: !count, label: t('通知，{badgeCount} 条未读{urgent}', { badgeCount: badgeCount(inbox.unread), urgent }) }
}

/**
 * Undoes an optimistic `markRead` / `markAllRead` (stamped `at`) that the server refused: those rows are
 * unread again, so clicking one retries, and the counts go back up by them, unless a server count
 * arrived since `marked` (it is the truth then: the server never marked them). A row another read has
 * confirmed in the meantime stays read: the server has it read.
 */
export function rollbackRead(inbox: Inbox, seqs: number[], at: string, marked: Pick<Inbox, 'synced'>): Inbox {
  const wanted = new Set(seqs)
  const restored = inbox.items.filter((item) => wanted.has(item.seq) && item.read_at === at && !confirmedRead(inbox, item.seq))
  const items = inbox.items.map((item) => (restored.includes(item) ? { ...item, read_at: null } : item))
  if (inbox.synced !== marked.synced) return { ...inbox, items }
  return { ...inbox, items, unread: inbox.unread + restored.length, urgent: inbox.urgent + restored.filter(isUrgent).length }
}
