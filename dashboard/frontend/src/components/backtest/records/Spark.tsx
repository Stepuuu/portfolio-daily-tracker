// The course of a run in the height of a line of text: where it was above or below the money it began with (the dotted line), and how
// rough it was. The figures stand beside it, so it is hidden from a screen reader.
import { cx } from '@/components/ui'

/** Room for the width of the line at both edges. */
const EDGE = 2

export function Spark({ values, width = 88, height = 22, faint = false }: { values: number[] | null | undefined; width?: number; height?: number; faint?: boolean }) {
  if (!values || values.length < 2) return <span aria-hidden className="block text-center text-fg-3" style={{ width }}>—</span>
  const low = Math.min(1, ...values)
  const high = Math.max(1, ...values)
  const y = (value: number) => (high === low ? height / 2 : EDGE + (height - 2 * EDGE) * (1 - (value - low) / (high - low)))
  const x = (index: number) => (index * (width - EDGE)) / (values.length - 1)
  const path = values.map((value, index) => `${index ? 'L' : 'M'}${x(index).toFixed(1)} ${y(value).toFixed(1)}`).join('') // exact-ok: pixels
  return (
    <svg aria-hidden width={width} height={height} className="block overflow-visible">
      <line x1={0} x2={width} y1={y(1)} y2={y(1)} strokeDasharray="1.5 2.5" className="stroke-line-input/70" />
      <path d={path} fill="none" strokeWidth={1.25} strokeLinejoin="round" className={cx(faint ? 'stroke-fg-3/70' : 'stroke-fg-2')} />
    </svg>
  )
}
