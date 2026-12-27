// What the detail tabs of a result are made of: a titled card, a table with one size of row, a figure under its name, and a word of
// explanation behind a name. Hierarchy comes from weight and space; colour only says up and down.
import type { ReactNode } from 'react'
import { Popover, ScrollBox, cx, focusRing, numeric } from '@/components/ui'
import { toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { t } from '@/lib/i18n'
import { changeText } from '../shared/chartWords'
import { CARD } from '../shared/edge'
import { useSpace } from '../shared/space'

/** A name that explains itself when asked. */
export function Says({ name, says, align = 'start', className }: { name: string; says: ReactNode; align?: 'start' | 'end'; className?: string }) {
  return (
    <Popover
      align={align} label={name} className="w-72 text-table text-fg-2"
      trigger={<button type="button" className={cx('rounded-sm text-left decoration-line-input/50 decoration-dotted underline-offset-4 hover:underline', className, focusRing)}>{name}</button>}
    >
      <p><span className="font-medium text-fg">{name}</span>{t('：')}{says}</p>
    </Popover>
  )
}

export { CARD }

export function Part({ title, says, note, actions, children, className }: {
  title: string
  /** What it is, behind its title. */
  says?: ReactNode
  /** One quiet line beside the title. */
  note?: ReactNode
  actions?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section aria-label={title} className={cx(CARD, 'flex flex-col gap-2 px-4 pb-4 pt-3', className)}>
      <div className="flex min-h-7 flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <div className="flex min-w-0 flex-wrap items-baseline gap-x-3">
          <h2 className="text-title text-fg">{says ? <Says name={title} says={says} className="font-semibold" /> : title}</h2>
          {note && <p className={cx('text-caption text-fg-3', numeric)}>{note}</p>}
        </div>
        {actions}
      </div>
      {children}
    </section>
  )
}

/** Two parts side by side where there is room; `wide`: only in the widest place. */
export function Pair({ wide = false, children }: { wide?: boolean; children: ReactNode }) {
  const space = useSpace()
  const two = space === 'wide' || (space === 'mid' && !wide)
  return <div className={cx('grid min-w-0 gap-4', two && 'grid-cols-2')}>{children}</div>
}

export const HEAD = 'h-7 whitespace-nowrap text-caption font-normal text-fg-3'
export const ROW = 'h-7 border-t border-line coarse:h-11'
export const CELL = 'pl-4 text-right max-sm:pl-2.5'

/** A table that scrolls inside itself when it is wider than its place, never the page. */
export function Table({ label, head, children, className }: { label: string; head: ReactNode; children: ReactNode; className?: string }) {
  return (
    <ScrollBox label={label} className="min-w-0">
      <table className={cx('w-full whitespace-nowrap text-table', numeric, className)}>
        <caption className="sr-only">{label}</caption>
        <thead><tr className={HEAD}>{head}</tr></thead>
        <tbody>{children}</tbody>
      </table>
    </ScrollBox>
  )
}

/** `width` in a table of fixed columns: the ones without it share the rest. `wrap`: a long name takes two lines before a figure is pushed out. */
export function Th({ children, left, says, width, wrap }: { children: string; left?: boolean; says?: string; width?: number; wrap?: boolean }) {
  return <th scope="col" style={width ? { width } : undefined} className={cx('font-normal', left ? 'text-left' : CELL, wrap && 'whitespace-normal break-keep')}>{says ? <Says name={children} says={says} align={left ? 'start' : 'end'} /> : children}</th>
}

/** A signed change in the colour of its sign; "—" stays grey. */
export function Gain({ value, className }: { value: number | null | undefined; className?: string }) {
  const text = changeText(value)
  return <span className={cx(value === null || value === undefined ? 'text-fg-3' : pnlTextClass(toneOf(text)), className)}>{text}</span>
}

/** Figures in one line under their names, as the heads and the first row of the table of results. */
export function Figures({ label, items }: { label: string; items: { name: string; says?: string; value: ReactNode; more?: ReactNode }[] }) {
  const phone = useSpace() === 'phone'
  return (
    <dl aria-label={label} className={cx(phone ? cx('grid gap-x-4 gap-y-3', items.length <= 3 ? 'grid-cols-3' : 'grid-cols-2') : 'flex flex-wrap gap-x-8 gap-y-3', numeric)}>
      {items.map(({ name, says, value, more }) => (
        // Where one name takes two lines, the figures still stand on one.
        <div key={name} className={cx('min-w-0', phone && 'flex flex-col justify-end')}>
          <dt className="text-caption text-fg-3">{says ? <Says name={name} says={says} /> : name}</dt>
          <dd className="whitespace-nowrap text-body font-medium text-fg">{value}{more && <span className="ml-1.5 text-caption font-normal text-fg-3">{more}</span>}</dd>
        </div>
      ))}
    </dl>
  )
}

/** The same as the whole of a tab. */
export const Alone = ({ children }: { children: ReactNode }) => <div className={cx(CARD, 'px-4 py-6')}><Missing>{children}</Missing></div>

/** In the place of a figure or a picture that does not exist: why. */
export function Missing({ children }: { children: ReactNode }) {
  return <p className="text-table text-fg-3">{children}</p>
}
