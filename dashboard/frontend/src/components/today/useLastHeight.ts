import { useEffect, useRef, useState, type RefObject } from 'react'
import { useMediaQuery } from '@/components/ui'
import { keepOf, lastOf } from '@/features/today/firstScreen'

/** Higher than any part of the first screen; anything above it was not measured there. */
const MOST = 1200

/**
 * For a part of the first screen whose height is known only once it is read: a ref for the element its content is in,
 * and until `ready` the height that element had on the last visit (null on a first one). A phone and a wide window
 * each have their own.
 */
export function useLastHeight<E extends HTMLElement = HTMLDivElement>(name: string, ready: boolean): [RefObject<E>, number | null] {
  const phone = useMediaQuery('(max-width: 639px)')
  const key = `${name}.${phone ? 'phone' : 'wide'}`
  const [last] = useState(() => lastOf(key, MOST))
  const box = useRef<E>(null)
  useEffect(() => {
    const element = box.current
    if (!ready || !element || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(() => keepOf(key, element.offsetHeight))
    observer.observe(element)
    return () => observer.disconnect()
  }, [ready, key])
  return [box, ready ? null : last]
}

/** Lines standing in for figures take exactly the height that was kept. */
export const exactly = (height: number | null) => (height === null ? undefined : { height, overflow: 'hidden' })

/** A part that already shows what it has takes at least that height. */
export const atLeast = (height: number | null) => (height === null ? undefined : { minHeight: height })
