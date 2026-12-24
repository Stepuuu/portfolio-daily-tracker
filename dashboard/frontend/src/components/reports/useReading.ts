import { useCallback, useEffect, useRef, useState } from 'react'
import { currentIndex, type SubHeading } from '@/features/reports/reader'

/** The page's one scroll container (AppShell). */
const scrollBox = () => document.getElementById('main')
/** Clear of the contents bar that stays at the top on narrow screens. */
const CLEARANCE = 56

/**
 * Where the reader is: the section being read, its sub-headings as they stand on the page, and `go`, which moves
 * to an anchor. The box is moved with `scrollTop` (never scrollIntoView, which also moves where Tab goes on from).
 */
export function useReading(ids: string[], scope: { current: HTMLElement | null }) {
  const [current, setCurrent] = useState(0)
  const [headings, setHeadings] = useState<SubHeading[]>([])
  /** Set by `go`: a short last section never reaches the top, but it is what was asked for. */
  const asked = useRef<{ index: number; top: number } | null>(null)
  const key = ids.join(' ')

  useEffect(() => {
    const box = scrollBox()
    if (!box || ids.length === 0) return
    let frame = 0
    const place = () => {
      frame = 0
      if (asked.current && Math.abs(box.scrollTop - asked.current.top) < 2) return setCurrent(asked.current.index)
      asked.current = null
      const line = box.getBoundingClientRect().top + CLEARANCE + 24
      setCurrent(currentIndex(ids.map((id) => document.getElementById(id)?.getBoundingClientRect().top ?? Infinity), line))
    }
    const later = () => { frame ||= requestAnimationFrame(place) }
    place()
    box.addEventListener('scroll', later, { passive: true })
    window.addEventListener('resize', later)
    return () => {
      cancelAnimationFrame(frame)
      box.removeEventListener('scroll', later)
      window.removeEventListener('resize', later)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `key` stands for the ids
  }, [key])

  // Read from the page, so the list is what the text shows, whatever Markdown made of it.
  useEffect(() => {
    const section = ids[current] ? scope.current?.querySelector(`#${CSS.escape(ids[current])}`) : null
    setHeadings(Array.from(section?.querySelectorAll<HTMLElement>('h3[id],h4[id],h5[id]') ?? [], (node) => ({
      id: node.id, text: node.textContent ?? '', level: Number(node.tagName.slice(1)), // exact-ok: h3, h4 or h5
    })))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `key` stands for the ids
  }, [key, current, scope])

  const go = useCallback((id: string, focus = true) => {
    const box = scrollBox()
    const target = document.getElementById(id)
    if (!box || !target) return
    box.scrollTop += target.getBoundingClientRect().top - box.getBoundingClientRect().top - CLEARANCE
    const index = ids.findIndex((section) => section === id || document.getElementById(section)?.contains(target))
    if (index >= 0) {
      asked.current = { index, top: box.scrollTop }
      setCurrent(index)
    }
    // The keyboard and a screen reader go on from there.
    if (focus) (target.querySelector<HTMLElement>('h2') ?? target).focus({ preventScroll: true })
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `key` stands for the ids
  }, [key])

  return { current, headings, go }
}
