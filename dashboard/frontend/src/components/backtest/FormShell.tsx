// The left column of 快速回测, 几种方法一起比 and 参数搜索: a panel that stays in view next to the result, its fields
// scrolling inside it, its one button always on screen. In one column (narrow screens) it is folded to a line once
// there is something to read under it.
import { useId, useRef, type CSSProperties, type FormEventHandler, type ReactNode } from 'react'
import { ChevronDown, ChevronUp } from 'lucide-react'
import { cx, focusRing, useMediaQuery } from '@/components/ui'
import { useColumnHeight } from './hooks'
import { language, t, tc } from '@/lib/i18n'

export interface FormShellProps {
  /** The form's accessible name. */
  label: string
  onSubmit: () => void
  /** The button, and what stops it. */
  footer: ReactNode
  /** What is set, in one line: shown for the folded form. */
  summary: string
  /** There is a result to read: in one column the form starts folded. */
  folded: boolean
  onFold: (folded: boolean) => void
  children: ReactNode
}

export function FormShell({ label, onSubmit, footer, summary, folded, onFold, children }: FormShellProps) {
  const wide = useMediaQuery('(min-width: 1024px)')
  const column = useRef<HTMLDivElement>(null)
  const height = useColumnHeight(column)
  const body = useId()
  const hidden = folded && !wide
  const submit: FormEventHandler = (event) => {
    event.preventDefault()
    onSubmit()
  }
  return (
    <div ref={column} className="min-w-0 self-start lg:sticky lg:top-6" style={wide ? ({ maxHeight: height, display: 'flex' } as CSSProperties) : undefined}>
      <form noValidate aria-label={label} onSubmit={submit} className="flex w-full min-w-0 flex-col rounded-lg border border-line bg-surface">
        {!wide && (
          <button
            type="button"
            aria-expanded={!hidden}
            aria-controls={body}
            onClick={() => onFold(!hidden)}
            className={cx('flex min-h-11 w-full items-center justify-between gap-3 rounded-lg px-4 py-2 text-left', focusRing)}
          >
            <span className={cx('min-w-0 text-body text-fg', language() === 'zh' && 'truncate')}>{summary}</span>
            <span className="inline-flex shrink-0 items-center gap-1 text-table text-accent">
              {hidden ? t('修改') : tc('form', '收起')}
              {hidden ? <ChevronDown size={14} aria-hidden /> : <ChevronUp size={14} aria-hidden />}
            </span>
          </button>
        )}
        <div id={body} hidden={hidden} className={cx('min-h-0 min-w-0 flex-col gap-4 overflow-x-clip p-4 [&>*]:shrink-0', hidden ? 'hidden' : 'flex', wide ? 'flex-1 overflow-y-auto' : 'border-t border-line')}>
          {children}
        </div>
        <div className={cx('flex min-w-0 flex-col gap-2 rounded-b-lg border-t border-line bg-surface px-4 py-3', hidden && 'hidden', !wide && 'sticky bottom-0 z-[3]')}>
          {footer}
        </div>
      </form>
    </div>
  )
}
