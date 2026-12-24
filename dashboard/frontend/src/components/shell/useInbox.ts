// The bell's inbox: polls with `after=<cursor>` so nothing is skipped (backend/api/notifications.py; rules in
// features/notifications): every 15 s while the tab is visible, not at all while it is hidden (also not when it
// opens hidden; one poll on return), backing off to 5 min after failures, keeping the newest 200 (and, while the
// panel is open, everything loaded with 加载更早的通知). Marking read is shown at once; each row then follows what
// the server confirmed: a refused read is undone (the row stays clickable to retry) unless another read
// the server accepted covers it, and after overlapping reads the counts are read again from the server.
import { useCallback, useEffect, useRef, useState } from 'react'
import { getApiErrorMessage } from '@/services/api'
import { fetchInbox, markNotificationRead, markNotificationsRead } from '@/services/notifications'
import {
  FIRST_PAGE, POLL_PAGE, addNewer, addOlder, confirmRead, firstPage, markAllRead, markRead, nextPollDelay, oldestSeq, releaseOlder,
  rollbackRead, type Inbox, type ReadOperation, type UnreadCounts,
} from '@/features/notifications/inbox'
import { t } from '@/lib/i18n'

export interface InboxFeed {
  /** Null until the first answer. */
  inbox: Inbox | null
  error: string | null
  markError: string | null
  loadOlder: () => Promise<void>
  release: () => void
  read: (seq: number) => Promise<void>
  readAll: () => Promise<void>
}

export function useInbox(enabled: boolean): InboxFeed {
  const [inbox, setInbox] = useState<Inbox | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [markError, setMarkError] = useState<string | null>(null)
  const current = useRef<Inbox | null>(null)
  // Asks the poller for an immediate poll (after overlapping reads, for the server's counts).
  const pollNow = useRef<() => void>(() => {})
  const reads = useRef({ inFlight: 0, overlapped: false })

  /** Applies `change` to the latest inbox, in the ref (read by async work) and in state. */
  const update = useCallback((change: (inbox: Inbox) => Inbox) => {
    if (!current.current) return
    current.current = change(current.current)
    setInbox(current.current)
  }, [])

  useEffect(() => {
    if (!enabled) return
    let stopped = false
    let running = false
    let again = false
    let failures = 0
    let timer: number | undefined
    const hidden = () => document.visibilityState === 'hidden'
    const schedule = () => {
      window.clearTimeout(timer)
      if (!stopped && !hidden()) timer = window.setTimeout(() => void poll(), nextPollDelay(failures))
    }
    const poll = async () => {
      if (stopped) return
      if (running) {
        again = true
        return
      }
      running = true
      try {
        if (!current.current) {
          const page = await fetchInbox({ limit: FIRST_PAGE })
          if (stopped) return
          current.current = firstPage(page)
          setInbox(current.current)
        } else {
          // A full page means more are waiting: ask again at once, from the last item received.
          for (let more = true; more && !stopped;) {
            const page = await fetchInbox({ after: current.current!.cursor, limit: POLL_PAGE })
            if (stopped) return
            const result = addNewer(current.current!, page)
            more = result.more
            current.current = result.inbox
            setInbox(current.current)
          }
        }
        failures = 0
        setError(null)
      } catch (exc) {
        failures += 1
        if (!stopped) setError(getApiErrorMessage(exc))
      } finally {
        running = false
      }
      if (again && !stopped) {
        again = false
        void poll()
        return
      }
      schedule()
    }
    pollNow.current = () => {
      if (!hidden()) void poll()
    }
    // A hidden tab does not poll, also not when it opens hidden; coming back polls at once.
    const onVisibility = () => {
      window.clearTimeout(timer)
      if (!hidden()) void poll()
    }
    document.addEventListener('visibilitychange', onVisibility)
    if (!hidden()) void poll()
    return () => {
      stopped = true
      pollNow.current = () => {}
      window.clearTimeout(timer)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [enabled])

  const loadOlder = useCallback(async () => {
    const before = current.current && oldestSeq(current.current)
    if (!before) return
    try {
      const page = await fetchInbox({ before, limit: FIRST_PAGE })
      update((inbox) => addOlder(inbox, page))
    } catch (exc) {
      setError(getApiErrorMessage(exc))
    }
  }, [update])

  /** The panel closed: rows loaded on request go, the list is bounded again. */
  const release = useCallback(() => update(releaseOlder), [update])

  /**
   * Shows the rows read at once, then follows the server: confirmed, they stay read (with its counts);
   * refused, the rows this read marked are unread again unless another confirmed read covers them.
   */
  const optimistic = useCallback(async (operation: ReadOperation, send: () => Promise<UnreadCounts>) => {
    const before = current.current
    if (!before) return
    const at = new Date().toISOString()
    const mark = (inbox: Inbox) => ('seq' in operation ? markRead(inbox, operation.seq, at) : markAllRead(inbox, operation.upTo, at))
    const seqs = before.items.filter((item) => !item.read_at && ('seq' in operation ? item.seq === operation.seq : item.seq <= operation.upTo)).map((item) => item.seq)
    update(mark)
    const marked = current.current!
    setMarkError(null)
    reads.current.inFlight += 1
    if (reads.current.inFlight > 1) reads.current.overlapped = true
    try {
      const result = await send()
      update((inbox) => confirmRead(inbox, operation, result))
    } catch (exc) {
      update((inbox) => rollbackRead(inbox, seqs, at, marked))
      setMarkError(t('标记已读失败：{getApiErrorMessage}。请再点一次。', { getApiErrorMessage: getApiErrorMessage(exc) }))
    } finally {
      reads.current.inFlight -= 1
      // Answers to overlapping reads may arrive in another order than the server applied them: the count
      // of the last one to arrive is not necessarily the latest. Ask the server once they are all done.
      if (reads.current.inFlight === 0 && reads.current.overlapped) {
        reads.current.overlapped = false
        pollNow.current()
      }
    }
  }, [update])

  const read = useCallback((seq: number) => optimistic({ seq }, () => markNotificationRead(seq)), [optimistic])

  const readAll = useCallback(() => {
    const upTo = current.current?.items[0]?.seq
    if (!upTo) return Promise.resolve()
    return optimistic({ upTo }, () => markNotificationsRead(upTo))
  }, [optimistic])

  return { inbox, error, markError, loadOlder, release, read, readAll }
}
