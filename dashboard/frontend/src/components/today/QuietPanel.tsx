import type { ReactNode } from 'react'
import { Panel, cx } from '@/components/ui'

/** A section with nothing to list: its title and one sentence on a single line, instead of an empty block. */
export function QuietPanel({ title, busy = false, aside, className, children }: {
  title: string
  busy?: boolean
  /** A state that belongs to the section, at the end of the line. */
  aside?: ReactNode
  className?: string
  children: ReactNode
}) {
  return (
    <Panel aria-label={title} padding="none" className={className}>
      <div className="flex min-h-11 flex-wrap items-baseline gap-x-4 gap-y-1 px-4 py-2.5">
        <h2 className="text-title text-fg">{title}</h2>
        <p className="min-w-0 text-table text-fg-3" aria-busy={busy || undefined}>{children}</p>
        {aside && <div className={cx('flex min-w-0 flex-wrap items-baseline gap-x-3 gap-y-1 text-table text-fg-3 sm:ml-auto')}>{aside}</div>}
      </div>
    </Panel>
  )
}
