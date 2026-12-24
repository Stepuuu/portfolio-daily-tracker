import type { ReactNode } from 'react'
import { cx } from './cx'

export interface PageProps {
  /** Settings, setup and other form pages: 1120 px instead of 1600 px. */
  narrow?: boolean
  children: ReactNode
  className?: string
}

/**
 * The frame of every page: left-aligned, at most 1600 px wide, 24 px between its blocks. The shell owns the
 * space around it, so a page adds no padding of its own.
 */
export function Page({ narrow = false, children, className }: PageProps) {
  return (
    <div className={cx('flex w-full min-w-0 flex-col gap-6', narrow ? 'max-w-[1120px]' : 'max-w-[1600px]', className)}>
      {children}
    </div>
  )
}
