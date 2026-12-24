import { useCallback, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { readFilters, writeFilters, type Filters } from '@/features/reports/library'

/**
 * The library's filters, kept in the address so a link, a reload and the way back show the same list. The controls
 * follow their own state: the router writes the address a moment later, and a ticked box must not wait for it.
 */
export function useFilters(): [Filters, (part: Partial<Filters>) => void] {
  const [params, setParams] = useSearchParams()
  const [filters, setFilters] = useState(() => readFilters(params))
  const latest = useRef(filters)
  const address = params.toString()
  /** The address the controls stand for; any other came from a link or the browser's own buttons. */
  const known = useRef(address)

  const change = useCallback((part: Partial<Filters>) => {
    latest.current = { ...latest.current, ...part }
    const next = writeFilters(latest.current)
    known.current = next.toString()
    setFilters(latest.current)
    setParams(next, { replace: true })
  }, [setParams])

  useEffect(() => {
    if (address === known.current) return
    known.current = address
    latest.current = readFilters(new URLSearchParams(address))
    setFilters(latest.current)
  }, [address])
  return [filters, change]
}
