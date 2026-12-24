import {
  useCallback, useEffect, useRef, useState,
  type CSSProperties, type FocusEvent, type KeyboardEvent, type MouseEvent, type PointerEvent, type RefCallback,
} from 'react'
import { indexAt } from '@/lib/chart'
import { focusRing } from './cx'
import { useLatest } from './hooks'

/**
 * The width of an element in whole pixels, followed as the layout changes: `const [box, width] = useWidth()`,
 * then `<div ref={box}>`. 0 until it is measured. The element may appear later (after loading).
 */
export function useWidth<E extends Element = HTMLDivElement>(): [RefCallback<E>, number] {
  const [width, setWidth] = useState(0)
  const observer = useRef<ResizeObserver | null>(null)
  const ref = useCallback((element: E | null) => {
    observer.current?.disconnect()
    observer.current = null
    if (!element) return
    setWidth(Math.floor(element.getBoundingClientRect().width)) // exact-ok: pixels
    if (typeof ResizeObserver === 'undefined') return
    observer.current = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width))) // exact-ok: pixels
    observer.current.observe(element)
  }, [])
  return [ref, width]
}

export interface CrosshairOptions {
  /** How many days there are. */
  count: number
  /** The width of the plot in pixels. The element `bind` goes on starts at the plot's left edge. */
  width: number
  /** Pixels after the plot that stand for one more step, index `count` (the live value). It is read, not selected. */
  tail?: number
  /** A click, a tap, or Enter on the day under the crosshair. */
  onSelect?: (index: number) => void
  /** Candles and columns: every day has a slot (see `xScale`). */
  band?: boolean
  /** Where the keyboard starts; the last day by default. */
  start?: number | null
}

export interface Crosshair {
  /** The day being read, or null. */
  index: number | null
  /**
   * Spread on an empty <div> laid over the drawing (`className` places it), and add `aria-label` (what is read)
   * and `aria-valuetext` (the day with its values). It is a slider to screen readers: they pass the arrow keys on
   * and read the new text out. The drawing itself stays `role="img"` with its summary, and takes no focus.
   */
  bind: {
    role: 'slider'
    tabIndex: number
    className: string
    'aria-valuemin': number
    'aria-valuemax': number
    'aria-valuenow': number
    style: CSSProperties
    onPointerDown: (event: PointerEvent<Element>) => void
    onPointerMove: (event: PointerEvent<Element>) => void
    onPointerLeave: (event: PointerEvent<Element>) => void
    onPointerCancel: () => void
    onClick: (event: MouseEvent<Element>) => void
    onKeyDown: (event: KeyboardEvent<Element>) => void
    onFocus: (event: FocusEvent<Element>) => void
    onBlur: () => void
  }
}

const PAGE = 20

/**
 * Reads a chart day by day. Mouse: follows the pointer. Touch: a sideways drag reads, an up or down drag still
 * scrolls the page (touch-action: pan-y), and the day stays readable after the finger lifts until the next touch
 * elsewhere. Keyboard: arrows, Page Up / Down (20 days), Home, End, Enter to select, Esc to stop.
 */
export function useCrosshair({ count, width, tail = 0, onSelect, band = false, start = null }: CrosshairOptions): Crosshair {
  const [state, setState] = useState<{ index: number; count: number } | null>(null)
  const [touched, setTouched] = useState<Element | null>(null)
  const chosen = useLatest(onSelect)
  const last = tail > 0 ? count : count - 1
  // Another period or another series: the old position means nothing there.
  const index = state && state.count === count && state.index <= last ? state.index : null

  const show = (next: number) =>
    setState((current) => (current && current.index === next && current.count === count ? current : { index: next, count }))
  const select = (day: number) => {
    if (day < count) chosen.current?.(day)
  }
  const clear = useCallback(() => {
    setState(null)
    setTouched(null)
  }, [])

  useEffect(() => {
    if (!touched) return
    const away = (event: globalThis.PointerEvent) => {
      if (!touched.contains(event.target as Node)) clear()
    }
    document.addEventListener('pointerdown', away)
    return () => document.removeEventListener('pointerdown', away)
  }, [touched, clear])

  const at = (event: MouseEvent<Element>) => {
    const x = event.clientX - event.currentTarget.getBoundingClientRect().left
    return tail > 0 && x > width + tail / 2 ? count : indexAt(count, width, x, { band })
  }

  return {
    index,
    bind: {
      role: 'slider',
      tabIndex: count > 0 ? 0 : -1,
      // A click or a tap draws no box around the chart; the keyboard's ring stays.
      className: `absolute inset-0 rounded-sm outline-none ${focusRing}`,
      'aria-valuemin': 0,
      'aria-valuemax': Math.max(0, last),
      'aria-valuenow': index ?? (start !== null && start < count ? start : Math.max(0, last)),
      style: { touchAction: 'pan-y' },
      onPointerDown: (event) => {
        if (!count) return
        if (event.pointerType !== 'mouse') setTouched(event.currentTarget)
        show(at(event))
      },
      onPointerMove: (event) => {
        if (count) show(at(event))
      },
      onPointerLeave: (event) => {
        if (event.pointerType === 'mouse') clear()
      },
      // The browser took the touch over to scroll the page.
      onPointerCancel: clear,
      onClick: (event) => {
        if (count) select(at(event))
      },
      onKeyDown: (event) => {
        if (!count || event.metaKey || event.ctrlKey || event.altKey) return
        const from = index ?? (start !== null && start < count ? start : null)
        const next: Record<string, number> = {
          ArrowLeft: from === null ? last : from - 1,
          ArrowRight: from === null ? last : from + 1,
          PageUp: (from ?? last) - PAGE,
          PageDown: (from ?? last) + PAGE,
          Home: 0,
          End: last,
        }
        if (event.key in next) {
          event.preventDefault()
          show(Math.max(0, Math.min(last, next[event.key])))
        } else if ((event.key === 'Enter' || event.key === ' ') && index !== null && chosen.current) {
          event.preventDefault()
          select(index)
        } else if (event.key === 'Escape' && index !== null) {
          // Handled here, so an enclosing dialog stays open.
          event.preventDefault()
          event.stopPropagation()
          clear()
        }
      },
      // Reached with the keyboard: say something at once, like a hover does.
      onFocus: (event) => {
        if (count && index === null && event.currentTarget.matches(':focus-visible')) {
          show(start !== null && start < count ? start : last)
        }
      },
      onBlur: clear,
    },
  }
}
