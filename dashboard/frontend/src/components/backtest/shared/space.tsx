// How much room a backtest page has. The layouts follow the width of the page's own space, not the window's: at 1440 px the assistant
// beside the page takes 400 of them. BacktestFrame measures it; whatever stands inside asks `useSpace`.
import { createContext, useContext, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'

/** wide: from 1120 px, two columns. mid: from 800. slim: from 600, tables lose their least important columns. phone: below. */
export type Space = 'wide' | 'mid' | 'slim' | 'phone'

export const spaceOf = (width: number): Space => (width >= 1120 ? 'wide' : width >= 800 ? 'mid' : width >= 600 ? 'slim' : 'phone')

const SpaceContext = createContext<Space>('wide')

export const useSpace = (): Space => useContext(SpaceContext)

/** Measures its own width and tells what stands inside. Nothing is drawn before it is known, so no layout is shown and taken back. */
export function SpaceBox({ className, children }: { className?: string; children: ReactNode }) {
  const box = useRef<HTMLDivElement>(null)
  const [space, setSpace] = useState<Space | null>(null)
  useLayoutEffect(() => {
    const element = box.current
    if (!element) return
    // The room inside its padding is what counts.
    const read = () => {
      const { paddingLeft, paddingRight } = getComputedStyle(element)
      setSpace(spaceOf(element.clientWidth - parseInt(paddingLeft, 10) - parseInt(paddingRight, 10)))
    }
    read()
    const observer = new ResizeObserver(read)
    observer.observe(element)
    return () => observer.disconnect()
  }, [])
  return (
    <div ref={box} className={className}>
      {space && <SpaceContext.Provider value={space}>{children}</SpaceContext.Provider>}
    </div>
  )
}

/** What a window has below the 900 px the pages are laid out for, in steps of 20, at most 260: a large screen gets a taller chart. */
export const tallOf = (height: number): number => Math.max(0, Math.min(260, Math.floor((height - 900) / 20) * 20)) // exact-ok: pixels

export function useTall(): number {
  const phone = useSpace() === 'phone'
  const [tall, setTall] = useState(() => (typeof window === 'undefined' ? 0 : tallOf(window.innerHeight)))
  useEffect(() => {
    const read = () => setTall(tallOf(window.innerHeight))
    window.addEventListener('resize', read)
    return () => window.removeEventListener('resize', read)
  }, [])
  return phone ? 0 : tall
}

/** Fixes the room for what stands inside, for a preview in the gallery. */
export const SpaceFixed = SpaceContext.Provider
