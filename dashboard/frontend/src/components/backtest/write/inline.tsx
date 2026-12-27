// The controls that stand inside a sentence: a word that opens a list, and a short number. They look like the text around them, with just
// enough to be seen as something one can change.
import { forwardRef, type KeyboardEvent, type ReactNode } from 'react'
import { ChevronDown } from 'lucide-react'
import { NumberInput, cx, numeric } from '@/components/ui'

export interface Choice { value: string; label: string }

export interface WordSelectProps {
  value: string
  onChange: (value: string) => void
  /** What it chooses, for a screen reader. */
  label: string
  options?: Choice[]
  groups?: { label: string; options: Choice[] }[]
  /** What is shown; the native list lies over it, so the word is as wide as itself. */
  children?: ReactNode
  quiet?: boolean
  /** Beside a number: an arrow alone, to take something else in its place. */
  bare?: boolean
  invalid?: boolean
  field?: string
  className?: string
}

/** A word of the sentence that is one of several. */
export function WordSelect({ value, onChange, label, options = [], groups = [], children, quiet = false, bare = false, invalid = false, field, className }: WordSelectProps) {
  return (
    <span
      className={cx(
        'group/word relative inline-flex h-7 min-w-0 items-center gap-0.5 whitespace-nowrap rounded-md px-1.5 text-table transition-colors duration-[120ms] hover:bg-fg/[.08] coarse:h-10',
        'has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:-outline-offset-1 has-[:focus-visible]:outline-accent',
        quiet ? 'text-fg-2' : 'font-medium text-fg', invalid && 'text-warn', className,
      )}
    >
      {bare ? <ChevronDown size={12} aria-hidden className="shrink-0 text-fg-3" /> : <span className="truncate pb-px underline decoration-fg-3 decoration-dotted decoration-1 underline-offset-[3px]">{children}</span>}
      <select
        value={value} aria-label={label} aria-invalid={invalid || undefined} data-field={field} onChange={(event) => onChange(event.target.value)}
        className="absolute inset-0 h-full w-full cursor-pointer appearance-none bg-surface text-body text-fg opacity-0"
      >
        {options.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
        {groups.map((group) => (
          <optgroup key={group.label} label={group.label}>
            {group.options.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
          </optgroup>
        ))}
      </select>
    </span>
  )
}

export interface ShortNumberProps {
  value: string
  onChange: (value: string) => void
  label: string
  field?: string
  /** Enter: the rule as it is now is tried. */
  onEnter?: () => void
  step?: number
  min?: number
  allowNegative?: boolean
  placeholder?: string
  invalid?: boolean
  autoFocus?: boolean
}

/** A number of a few digits. A click selects it, so typing replaces it. */
export const ShortNumber = forwardRef<HTMLInputElement, ShortNumberProps>(function ShortNumber({ value, onChange, label, field, onEnter, step = 1, min, allowNegative, placeholder, invalid, autoFocus }, ref) {
  const wide = Math.max(2.5, value.length, placeholder ? placeholder.length * 2 : 0)
  return (
    <span className="inline-flex shrink-0" style={{ width: `calc(${wide}ch + 1.125rem)` }}>
      <NumberInput
        ref={ref} size="sm" value={value} onValueChange={onChange} step={step} min={min} allowNegative={allowNegative} placeholder={placeholder} aria-label={label} data-field={field}
        aria-invalid={invalid || undefined} autoFocus={autoFocus} onFocus={(event) => event.target.select()}
        onKeyDown={(event: KeyboardEvent<HTMLInputElement>) => {
          if (event.key !== 'Enter' || event.nativeEvent.isComposing || event.metaKey || event.ctrlKey || !onEnter) return
          event.preventDefault()
          onEnter()
        }}
        className={cx('px-1.5 text-center', numeric, !invalid && (value.trim() === '' && placeholder ? 'border-line bg-surface-2 hover:border-line-input' : 'border-line-input/50 hover:border-line-input'))}
      />
    </span>
  )
})
