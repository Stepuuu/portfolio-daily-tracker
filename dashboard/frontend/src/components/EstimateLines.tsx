import { useId, useState, type ReactNode } from 'react'
import { ChevronRight } from 'lucide-react'
import { cx, focusRing, numeric, wrapText } from '@/components/ui'
import type { EstimateSummary } from '@/features/performance/estimates'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

export interface EstimateLinesProps {
  estimates: EstimateSummary
  /** What the list is, for screen readers. */
  label: string
  /** More lines of the same kind, before these. */
  before?: ReactNode
  className?: string
}

/**
 * What a list or a table says about its estimates: one or two calm lines, and behind 详情 every reason in the backend's
 * own words with what it is about (features/performance/estimates.ts).
 */
export function EstimateLines({ estimates: { lines, details }, label, before, className }: EstimateLinesProps) {
  const [open, setOpen] = useState(false)
  const id = useId()
  if (!lines.length && !before) return null
  return (
    <div className={cx('flex min-w-0 flex-col gap-1 text-caption text-fg-3', className)}>
      <ul aria-label={label} className="flex flex-col gap-1">
        {before}
        {lines.map((line, index) => (
          <li key={line}>
            {tx('{wrapText}。', { wrapText: wrapText(line) })}
            {index === lines.length - 1 && details.length > 0 && (
              <button
                type="button"
                aria-expanded={open}
                aria-controls={open ? id : undefined}
                onClick={() => setOpen(!open)}
                className={cx('ml-1 inline-flex items-center gap-0.5 whitespace-nowrap rounded-sm text-fg-2 underline-offset-4 hover:text-fg hover:underline coarse:-my-1.5 coarse:py-1.5', focusRing)}
              >
                <ChevronRight size={12} aria-hidden className={cx('shrink-0 text-fg-3 transition-transform duration-[120ms]', open && 'rotate-90')} />
                {t('详情')}
              </button>
            )}
          </li>
        ))}
      </ul>
      {open && (
        <ul id={id} aria-label={t('{label}，详情', { label })} className={cx('flex flex-col gap-1.5 border-l border-line pl-3', numeric)}>
          {details.map(({ reason, names }) => (
            <li key={reason} className="[overflow-wrap:anywhere]">
              <span className="text-fg-2">{wrapText(reason)}</span>
              {names.length > 0 && <span className="block">{names.join(t('、'))}</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
