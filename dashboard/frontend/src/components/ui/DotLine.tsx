import type { ReactNode } from 'react'
import { cx } from './cx'

export interface DotLineProps {
  items: { key: string; node: ReactNode; className?: string }[]
  /** Of the line itself: its text size, alignment (`items-center`) and row gap. */
  className?: string
}

/**
 * Short facts in one line with a dot between them. Where the line wraps, neither line keeps a loose dot: each item
 * carries the one before it in its own left padding, and what lies left of the line is cut off.
 */
export function DotLine({ items, className }: DotLineProps) {
  return (
    <span className="-ml-1 block min-w-0 pl-1 [overflow-x:clip]">
      <span className={cx('-ml-4 flex flex-wrap items-baseline gap-y-0.5', className)}>
        {items.map((item) => (
          <span
            key={item.key}
            className={cx(
              'relative min-w-0 max-w-full pl-4 before:absolute before:left-[7px] before:top-[calc(0.5lh-1px)] before:h-[3px] before:w-[3px] before:rounded-full before:bg-fg-3 before:content-[""]',
              item.className,
            )}
          >
            {item.node}
          </span>
        ))}
      </span>
    </span>
  )
}
