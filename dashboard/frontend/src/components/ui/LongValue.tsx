import { useLayoutEffect, useRef, useState } from 'react'
import { Check, Copy } from 'lucide-react'
import type { Shown } from '@/lib/format'
import { Button } from './Button'
import { cx, focusRing, numeric } from './cx'
import { Popover } from './Popover'
import { t } from '@/lib/i18n'

export interface LongValueProps {
  /** A figure or a line from lib/format.ts (`fmtAmount`, `fmtCost`, `fmtLong`, `longLine` …), or plain text. */
  value: Shown | string
  /**
   * Text only, without the button: inside a link or another button. A value that finds itself inside one is
   * plain anyway.
   */
  plain?: boolean
  className?: string
}

/**
 * One figure ("≈-HK$1,204.50", "11.42%", "1.23亿"): it stays on one line, because a sign that wraps away from its
 * digits is easily missed. A range or a sentence may wrap.
 */
const FIGURE = /^[^\s\d\u2e80-\u9fff]{0,6}\d[\d,.]*\S{0,3}$/

/** Copies text; false when the browser refuses (an insecure address has no clipboard). */
async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    return false
  }
}

function FullValue({ value }: { value: string }) {
  const [state, setState] = useState<'idle' | 'copied' | 'failed'>('idle')
  const text = useRef<HTMLParagraphElement>(null)
  const copy = async () => {
    if (await copyText(value)) {
      setState('copied')
      return
    }
    // Leave it selected, ready for the browser's own copy.
    if (text.current) getSelection()?.selectAllChildren(text.current)
    setState('failed')
  }
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center justify-between gap-6">
        <span className="text-caption text-fg-3">{t('完整值')}</span>
        <Button size="sm" variant="ghost" icon={state === 'copied' ? Check : Copy} onClick={() => void copy()} className="-my-1 -mr-1">
          {state === 'copied' ? t('已复制') : t('复制')}
        </Button>
      </div>
      <p ref={text} className={cx('select-all text-table text-fg [overflow-wrap:anywhere]', numeric)}>{value}</p>
      {state === 'failed' && <p role="status" className="text-caption text-fg-3">{t('浏览器不允许自动复制，已选中，请按 Ctrl+C / ⌘C。')}</p>}
    </div>
  )
}

/**
 * A figure that may have been rounded for display: the rounded text ("¥51.471") on the page with a dotted
 * underline; a click opens the full value with 复制. The full value is also the title, and screen readers get
 * both ("¥51.471，完整值 ¥51.4708333…"). A figure that was not rounded is plain text.
 */
export function LongValue({ value, plain = false, className }: LongValueProps) {
  const shown = typeof value === 'string' ? { text: value } : value
  const full = shown.full
  const probe = useRef<HTMLSpanElement>(null)
  // A button must not sit inside a link or another button: the page decides which this is, before the first paint.
  const [free, setFree] = useState(false)
  useLayoutEffect(() => {
    if (full && !plain) setFree(!probe.current?.parentElement?.closest('a,button,label,summary,[role="button"],[role="option"]'))
  }, [full, plain])

  const whole = FIGURE.test(shown.text) ? 'whitespace-nowrap' : undefined
  if (!full) return whole || className ? <span className={cx(whole, className)}>{shown.text}</span> : <>{shown.text}</>
  const content = (
    <>
      <span aria-hidden="true">{shown.text}</span>
      <span className="sr-only">{shown.label ?? full}</span>
    </>
  )
  if (plain || !free) return <span ref={probe} title={full} className={cx(whole, className)}>{content}</span>
  return (
    <Popover
      label={t('完整值')}
      className="max-w-[min(28rem,calc(100vw-16px))]"
      trigger={(
        <button
          type="button"
          title={full}
          className={cx(
            'relative max-w-full cursor-pointer rounded-sm coarse:-my-1.5 coarse:py-1.5 [text-align:inherit] [white-space:inherit]',
            'underline decoration-line-input/50 decoration-dotted decoration-1 underline-offset-4 hover:decoration-line-input',
            whole, focusRing, className,
          )}
        >
          {content}
        </button>
      )}
    >
      <FullValue value={full} />
    </Popover>
  )
}
