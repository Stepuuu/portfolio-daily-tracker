import { useCallback, useEffect, useRef } from 'react'
import { useSearchParams } from 'react-router-dom'
import { filterPart, readFilter, writeFilter, type EventFilter, type Order } from '@/features/ledger/filters'

export type LedgerFilter = EventFilter & { order: Order }

/** What 流水 was filtered by when it was left; the address of a fresh visit does not carry it. */
let remembered = ''

/**
 * The filters of 流水. They are in the address, so a reload or a copied link shows the same list; going to another
 * tab and back brings them back. Everything else in the address (`?proposal=<id>`) stays as it is.
 */
export function useEventFilter(): [LedgerFilter, (next: Partial<LedgerFilter>) => void] {
  const [params, setParams] = useSearchParams()
  const started = useRef(false)
  const restore = !started.current && remembered !== '' && filterPart(params) === ''
  const filter = readFilter(restore ? new URLSearchParams(remembered) : params)

  useEffect(() => {
    if (!started.current) {
      started.current = true
      if (remembered && !filterPart(params)) {
        const saved = readFilter(new URLSearchParams(remembered))
        setParams((current) => writeFilter(current, saved), { replace: true })
        return
      }
    }
    remembered = filterPart(params)
  }, [params, setParams])

  const change = useCallback((next: Partial<LedgerFilter>) => {
    // From the address itself: `params` is of the last render, and a second change may come before the next one.
    const current = new URLSearchParams(window.location.search)
    setParams(writeFilter(current, { ...readFilter(current), ...next }), { replace: true })
  }, [setParams])
  return [filter, change]
}
