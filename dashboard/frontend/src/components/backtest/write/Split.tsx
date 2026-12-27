// A line between two parts of the workspace that can be moved: with the mouse, and with the arrow keys once it has the focus.
import { useRef, type KeyboardEvent, type PointerEvent } from 'react'
import { cx } from '@/components/ui'

export interface SplitProps {
  /** upright: between left and right. */
  upright?: boolean
  label: string
  /** 0 to 100: where the line stands. */
  value: number
  /** Moved by so many pixels since it was taken hold of. */
  onMove: (pixels: number) => void
  onTake: () => void
  onReset: () => void
}

const STEP = 24

export function Split({ upright = false, label, value, onMove, onTake, onReset }: SplitProps) {
  const from = useRef<number | null>(null)
  const at = (event: PointerEvent) => (upright ? event.clientX : event.clientY)
  const onKey = (event: KeyboardEvent) => {
    const step = { ArrowLeft: upright ? -STEP : 0, ArrowRight: upright ? STEP : 0, ArrowUp: upright ? 0 : -STEP, ArrowDown: upright ? 0 : STEP }[event.key]
    if (!step) return
    event.preventDefault()
    onTake()
    onMove(step)
  }
  return (
    <div
      role="separator" tabIndex={0} aria-label={label} aria-orientation={upright ? 'vertical' : 'horizontal'} aria-valuenow={Math.round(value)} // exact-ok: where a line stands
      onKeyDown={onKey} onDoubleClick={onReset}
      onPointerDown={(event) => { from.current = at(event); event.currentTarget.setPointerCapture(event.pointerId); onTake() }}
      onPointerMove={(event) => { if (from.current !== null) onMove(at(event) - from.current) }}
      onPointerUp={() => { from.current = null }} onPointerCancel={() => { from.current = null }}
      className={cx(
        'group/split relative z-10 shrink-0 touch-none bg-line outline-none',
        upright ? 'w-px cursor-col-resize before:absolute before:inset-y-0 before:-left-1 before:w-[9px] before:content-[""]' : 'h-px cursor-row-resize before:absolute before:inset-x-0 before:-top-1 before:h-[9px] before:content-[""]',
        'before:transition-colors hover:before:bg-accent/30 focus-visible:before:bg-accent/40 active:before:bg-accent/40',
      )}
    />
  )
}
