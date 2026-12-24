// Where a notification leads. What the event says itself (`data.href` or `data.link`) counts only when it is an
// address inside this app that a page exists for: anything else in a stored row (another site, `//host`, a
// script) is ignored. Pure TypeScript, so node tests can hold it to that.
import { matchesPattern } from '../../lib/navigation.ts'
import { stockHref } from '../../components/stock/href.ts'
import { parseTicker } from '../ledger/entry.ts'
import type { Notification } from './inbox.ts'

const ALERTS = '/alerts'
const BRIEF_KINDS = new Set(['routine.premarket', 'routine.postmarket'])
const DATE = /^\d{4}-\d{2}-\d{2}$/

/** The address when it starts with a single "/" and one of `pages` (route patterns) shows it, else null. */
export function inAppHref(href: unknown, pages: readonly string[]): string | null {
  // A backslash or a control character is read as "/" or dropped by browsers: no address of ours has one.
  // eslint-disable-next-line no-control-regex
  if (typeof href !== 'string' || !/^\/(?!\/)/.test(href) || /[\\\s\u0000-\u001f\u007f]/.test(href)) return null
  let url: URL
  try {
    url = new URL(href, 'http://app.invalid')
  } catch {
    return null
  }
  // `/../` and the like are resolved first: what counts is where the address ends up.
  if (url.host !== 'app.invalid' || !pages.some((page) => matchesPattern(page, url.pathname))) return null
  return `${url.pathname}${url.search}${url.hash}`
}

/**
 * The page a notification opens: the brief of its day, the stock an alert is about, or the address it names.
 * Null when there is none: the row then only opens its full text.
 */
export function notificationTarget(item: Pick<Notification, 'kind' | 'data'>, pages: readonly string[]): string | null {
  const data = item.data ?? {}
  const named = inAppHref(data.href, pages) ?? inAppHref(data.link, pages)
  const alert = item.kind === 'alert' || item.kind.startsWith('alert.')
  // Every alert names the alerts page; the stock it is about says more.
  if (named && !(alert && named === ALERTS)) return named
  if (alert) {
    const ticker = parseTicker(typeof data.ticker === 'string' ? data.ticker : null)
    return inAppHref(ticker ? stockHref(ticker) : ALERTS, pages)
  }
  if (BRIEF_KINDS.has(item.kind)) {
    const day = typeof data.trading_date === 'string' && DATE.test(data.trading_date) ? `?date=${data.trading_date}` : ''
    return inAppHref(`/review${day}`, pages)
  }
  return null
}
