import type { ReactNode } from 'react'
import { cx, focusRing } from './cx'
import { Popover } from './Popover'
import { t } from '@/lib/i18n'

export interface MethodNoteProps {
  /** How the figure is worked out: a sentence or a few short paragraphs. */
  children: ReactNode
  /** The button's text. */
  label?: string
  align?: 'start' | 'center' | 'end'
  className?: string
}

/** "口径": how a figure is worked out, one tap away. Warnings do not go in here; they stay visible. */
export function MethodNote({ children, label = t('口径'), align = 'start', className }: MethodNoteProps) {
  return (
    <Popover
      align={align}
      label={label}
      className="w-80 text-table text-fg-2"
      trigger={(
        <button
          type="button"
          className={cx(
            'rounded-sm text-caption font-normal leading-6 text-fg-3 underline decoration-line-input/60 decoration-dotted underline-offset-4 hover:text-fg-2 coarse:py-1.5',
            focusRing, className,
          )}
        >
          {label}
        </button>
      )}
    >
      <div className="flex flex-col gap-2">{children}</div>
    </Popover>
  )
}
