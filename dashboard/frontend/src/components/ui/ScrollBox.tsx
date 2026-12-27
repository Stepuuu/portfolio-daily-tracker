import { useEffect, useRef, useState, type ReactNode } from 'react'
import { cx, focusRing } from './cx'

/**
 * Content that scrolls inside itself: a wide table, a long list with a `max-h-…`. While there is something to scroll
 * to, the keyboard can reach it (it has no other way to scroll it), with `label` for a screen reader. It is `relative`, so that a
 * text for screen readers inside it scrolls along: placed by the page, it would make the page itself wider or longer.
 */
export function ScrollBox({ label, className, children }: { label: string; className?: string; children: ReactNode }) {
  const [scrolls, setScrolls] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const outer = box.current
    if (!outer || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(() => setScrolls(outer.scrollWidth > outer.clientWidth + 1 || outer.scrollHeight > outer.clientHeight + 1))
    observer.observe(outer)
    if (outer.firstElementChild) observer.observe(outer.firstElementChild)
    return () => observer.disconnect()
  }, [])
  return (
    <div
      ref={box}
      {...(scrolls ? { tabIndex: 0, role: 'group', 'aria-label': label } : {})}
      className={cx('relative overflow-auto', scrolls && focusRing, className)}
    >
      {children}
    </div>
  )
}
