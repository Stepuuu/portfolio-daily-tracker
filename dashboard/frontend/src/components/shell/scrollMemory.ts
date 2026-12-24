// Going back returns to the same place on the page. The page scrolls inside #main, not the window, so the browser
// does not do it. A position is kept for each entry of the tab's history; a page opened by a link starts at its top.
import { useLayoutEffect, useRef, type RefObject } from 'react'
import { useLocation, useNavigationType } from 'react-router-dom'

/** Positions kept at most: the oldest go first. */
export const MAX_POSITIONS = 100
/** How long the page may take to be long enough again (its data read once more, its charts drawn). */
export const RESTORE_MS = 3000

/** Keeps `top` for a history entry; the entries used longest ago go beyond MAX_POSITIONS. */
export function remember(positions: Map<string, number>, key: string, top: number): void {
  positions.delete(key)
  positions.set(key, top)
  for (const oldest of positions.keys()) {
    if (positions.size <= MAX_POSITIONS) break
    positions.delete(oldest)
  }
}

/**
 * Where a page starts: `kept` when the person came back to it (`POP`), the top when a link led to it, and null
 * (stay) when the address changed on the same page.
 */
export function startingTop(navigation: string, samePlace: boolean, kept: number | undefined): number | null {
  if (samePlace) return null
  return navigation === 'POP' ? kept ?? 0 : 0
}

/**
 * Holds `box` to `top` until the page is long enough to scroll there, the person scrolls or types, or RESTORE_MS
 * have passed. Returns the stop.
 */
function restore(box: HTMLElement, top: number): () => void {
  const page = box.lastElementChild
  const stops: (() => void)[] = []
  const stop = () => {
    for (const end of stops.splice(0)) end()
  }
  const place = () => {
    box.scrollTop = top
    if (Math.abs(box.scrollTop - top) < 1) stop()
  }
  const observer = new ResizeObserver(place)
  if (page) observer.observe(page)
  const timer = window.setTimeout(stop, RESTORE_MS)
  stops.push(() => observer.disconnect(), () => window.clearTimeout(timer))
  for (const event of ['wheel', 'touchstart', 'pointerdown', 'keydown'] as const) {
    window.addEventListener(event, stop, { passive: true })
    stops.push(() => window.removeEventListener(event, stop))
  }
  place()
  return stop
}

/** For the shell: `place` names the page shown (the path, and the ticker of a stock's page). */
export function useScrollMemory(main: RefObject<HTMLElement>, place: string): void {
  const { key } = useLocation()
  const navigation = useNavigationType()
  const positions = useRef(new Map<string, number>())
  const shown = useRef<{ key: string; place: string } | null>(null)

  useLayoutEffect(() => {
    const box = main.current
    if (!box) return
    const previous = shown.current
    const top = startingTop(navigation, previous?.place === place, positions.current.get(key))
    shown.current = { key, place }
    if (top === null) {
      remember(positions.current, key, box.scrollTop)
      return
    }
    if (top > 0) return restore(box, top)
    box.scrollTop = 0
  }, [main, key, place, navigation])

  useLayoutEffect(() => {
    const box = main.current
    if (!box) return
    const onScroll = () => {
      if (shown.current) remember(positions.current, shown.current.key, box.scrollTop)
    }
    box.addEventListener('scroll', onScroll, { passive: true })
    return () => box.removeEventListener('scroll', onScroll)
  }, [main])
}
