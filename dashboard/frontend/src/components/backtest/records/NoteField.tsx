// A note where it stands: a click (or E on the row) turns it into a field, Enter or leaving keeps it, Esc takes the change back. A note
// that could not be saved stays in the field with the reason, so what was typed is never lost.
import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { Pencil, StickyNote } from 'lucide-react'
import { Input, cx, focusRing, toast } from '@/components/ui'
import { useLatest } from '@/components/ui/hooks'
import { t } from '@/lib/i18n'

export interface NoteFieldProps {
  value: string
  /** What the note is about, for a screen reader. */
  name: string
  editing: boolean
  /** `byKey`: ended with Enter or Esc, so the keys go on from the row. */
  onEditing: (editing: boolean, byKey?: boolean) => void
  /** Rejects with the reason when it was not saved. */
  onSave: (text: string) => Promise<void>
  readOnlyReason?: string
  tabIndex?: number
  /** Without the text: a mark that there is one. */
  icon?: boolean
}

export function NoteField({ value, name, editing, onEditing, onSave, readOnlyReason, tabIndex, icon = false }: NoteFieldProps) {
  if (editing) {
    const field = <Editor value={value} name={name} onDone={(byKey) => onEditing(false, byKey)} onSave={onSave} />
    // Where the note is a mark only, the field lies over the row.
    return icon ? <span className="absolute right-0 top-1 z-20 w-72 rounded-md bg-surface shadow-overlay">{field}</span> : field
  }
  const label = value ? t('{name}的备注：{text}', { name, text: value }) : t('给{name}写备注', { name })
  if (icon && !value) {
    return (
      <button type="button" tabIndex={tabIndex} aria-label={label} title={readOnlyReason ?? t('写备注')} disabled={Boolean(readOnlyReason)} onClick={() => onEditing(true)} className={cx(ICON, 'opacity-0 focus-visible:opacity-100 group-hover/row:opacity-100')}>
        <Pencil size={13} aria-hidden />
      </button>
    )
  }
  if (icon) {
    return (
      <button type="button" tabIndex={tabIndex} aria-label={label} title={value} disabled={Boolean(readOnlyReason)} onClick={() => onEditing(true)} className={ICON}>
        <StickyNote size={14} aria-hidden />
      </button>
    )
  }
  return (
    <button
      type="button" tabIndex={tabIndex} aria-label={label} title={readOnlyReason ?? (value || undefined)} disabled={Boolean(readOnlyReason)} onClick={() => onEditing(true)}
      className={cx('block h-7 w-full truncate rounded-md px-1.5 text-left text-table enabled:hover:bg-fg/[.06]', value ? 'text-fg-2' : 'text-fg-3 opacity-0 focus-visible:opacity-100 group-hover/row:opacity-100', focusRing)}
    >
      {value || t('写备注')}
    </button>
  )
}

const ICON = cx('grid h-7 w-7 place-items-center rounded-md text-fg-3 enabled:hover:bg-fg/[.06] enabled:hover:text-fg', focusRing)

/** The field itself, also used alone in the menu of a phone. */
function Editor({ value, name, onDone, onSave }: { value: string; name: string; onDone: (byKey: boolean) => void; onSave: (text: string) => Promise<void> }) {
  const [text, setText] = useState(value)
  const [problem, setProblem] = useState<string | null>(null)
  const field = useRef<HTMLInputElement>(null)
  const ended = useRef(false)
  const latest = useLatest({ text, value, onSave })
  useEffect(() => {
    field.current?.focus()
    field.current?.select()
    // Its row was scrolled away or the page was left with a word unsaved: it is kept all the same.
    return () => {
      const { text: typed, value: was, onSave: save } = latest.current
      if (ended.current || typed.trim() === was.trim()) return
      ended.current = true
      void save(typed.trim()).catch((exc) => toast.warn(t('没有存上：{message}', { message: exc instanceof Error ? exc.message : '' })))
    }
  }, [latest])
  const keep = async (byKey: boolean) => {
    if (ended.current) return
    const next = text.trim()
    if (next === value.trim()) { ended.current = true; onDone(byKey); return }
    ended.current = true
    try {
      await onSave(next)
      onDone(byKey)
    } catch (exc) {
      ended.current = false
      setProblem(exc instanceof Error ? exc.message : t('没有存上'))
      field.current?.focus()
    }
  }
  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    event.stopPropagation()
    if (event.nativeEvent.isComposing) return
    if (event.key === 'Enter') { event.preventDefault(); void keep(true) }
    if (event.key === 'Escape') { event.preventDefault(); ended.current = true; onDone(true) }
  }
  return (
    <span className="relative block">
      <Input
        ref={field} size="sm" value={text} maxLength={500} aria-label={t('{name}的备注', { name })} aria-invalid={problem !== null || undefined} className="px-1.5"
        onChange={(event) => { setText(event.target.value); setProblem(null) }} onKeyDown={onKeyDown} onBlur={() => void keep(false)}
      />
      {problem && <span role="alert" className="absolute right-0 top-full z-20 mt-1 w-max max-w-xs rounded-md bg-fg px-2 py-1 text-caption text-bg shadow-overlay">{t('没有存上：{message}', { message: problem })}</span>}
    </span>
  )
}
