// The frame of every backtest page: the five places, the bar of the page (it stays in view while the page scrolls), and the content.
// It measures the room it has (space.tsx), so the bar and whatever stands below it use the same layout.
import type { ReactNode } from 'react'
import { cx } from '@/components/ui'
import type { PlaceId } from '@/features/backtest/words3'
import { PlacesNav } from './PlacesNav'
import { SpaceBox } from './space'

export interface BacktestFrameProps {
  /** The place marked in the row; null for a page that is none of them. */
  place: PlaceId | null
  /** 44 px, or 56 on a phone: RunBar, or what the page needs in its place (`FrameBar`). */
  bar?: ReactNode
  children: ReactNode
  className?: string
}

/** The shell's own space around a page, taken back so that the rows reach from edge to edge. */
const BLEED = '-mx-4 px-4 md:-mx-6 md:px-6'

/** `relative` keeps what is only read aloud inside the page: placed by the shell instead, it would make the shell itself scroll out of view. */
export function BacktestFrame({ place, bar, children, className }: BacktestFrameProps) {
  return (
    <SpaceBox className="relative flex min-w-0 max-w-[1600px] flex-col">
      <div className="-mx-4 -mt-4 md:-mx-6 md:-mt-6"><PlacesNav place={place} /></div>
      {bar}
      <div className={cx('flex min-w-0 flex-col gap-3 pt-3', className)}>{children}</div>
    </SpaceBox>
  )
}

/** The row of a page's controls: under the places, on top of the page while it scrolls. */
export function FrameBar({ label, children, className }: { label: string; children: ReactNode; className?: string }) {
  return (
    <div role="toolbar" aria-label={label} className={cx('sticky top-0 z-20 flex h-11 min-w-0 shrink-0 items-center gap-2 bg-surface shadow-[inset_0_-1px_0_rgb(var(--border))]', BLEED, className)}>
      {children}
    </div>
  )
}
