import {
  Fragment, useCallback, useLayoutEffect, useMemo, useRef, useState,
  type KeyboardEvent, type MouseEvent, type ReactNode,
} from 'react'
import { ArrowDown, ArrowUp, ChevronRight, ChevronsUpDown } from 'lucide-react'
import { cx, focusRing, focusRingInset, numeric } from './cx'
import { EmptyState, Skeleton } from './feedback'
import { useMediaQuery } from './hooks'
import { locale, t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

export interface Column<T> {
  key: string
  header: ReactNode
  /** Plain-text name for card layouts when `header` is not a string. */
  label?: string
  align?: 'left' | 'right' | 'center'
  /** Right-aligned tabular figures, header included. Use for every number column. */
  numeric?: boolean
  width?: number | string
  render: (row: T) => ReactNode
  /** Makes the column sortable. Return null for unknown values; they always sort last. */
  sortValue?: (row: T) => number | string | null
  /** Hide the column on screens narrower than this breakpoint (and in mobile cards). */
  hideBelow?: 'sm' | 'md' | 'lg'
  /**
   * Hide the column while the table itself has fewer pixels than this (and in mobile cards). For a column that
   * matters least in a wide table: the sidebar leaves a table 1006 px on a 1280 px screen, 1166 px on 1440.
   */
  hideUnder?: number
  /** The other half of `hideUnder`: only while the table has less width than this, e.g. two figures under each other in place of two columns. */
  onlyUnder?: number
  /** Let long text wrap (notes). Cells stay on one line otherwise, and a narrow table scrolls sideways. */
  wrap?: boolean
}

export interface GroupBy<T> {
  key: (row: T) => string
  /** Label of the group row (first column). */
  header: (key: string, rows: T[]) => ReactNode
  /** Figures for the group row, aligned under their columns (e.g. account totals from the server). */
  summary?: (key: string, rows: T[]) => Partial<Record<string, ReactNode>>
  /** A row after the group, spanning the table. */
  footer?: (key: string, rows: T[]) => ReactNode
  /** Groups that show their header and summary only. With `onToggle` the header is a button that opens them. */
  collapsed?: (key: string) => boolean
  onToggle?: (key: string) => void
}

export interface DataTableProps<T> {
  columns: Column<T>[]
  rows: T[]
  rowKey: (row: T) => string
  /** What the table lists; read by screen readers (not shown). Required. */
  caption: string
  /**
   * Opens the row. Put a link or a button on the name in the first column: that is how the keyboard gets there.
   * Only a row without one is a tab stop itself.
   */
  onRowClick?: (row: T) => void
  /**
   * Buttons for a row. With a mouse they take no width: on hover and keyboard focus they appear over the end of
   * the widest text column, usually the name, so no figure of the row is covered. On touch screens they are a
   * column of their own, always shown.
   */
  rowActions?: (row: T) => ReactNode
  /** The key of the column whose end holds the row buttons, when the widest text column is not the right one. */
  rowActionsIn?: string
  groupBy?: GroupBy<T>
  /** Only the first so many rows, in the order they are sorted by; the page puts 再显示 into `footer`. Not for groups. */
  limit?: number
  /** A line under the table (totals, "共 214 行"). */
  footer?: ReactNode
  /** First load: skeleton rows. With rows already shown, they stay and the table is marked busy. */
  loading?: boolean
  /** Shown when there are no rows; an EmptyState with the next step. */
  empty?: ReactNode
  /** Header sticks to the top of the scrolling page (offset by `--sticky-top`). Default true. */
  stickyHeader?: boolean
  /** Rows of 32 px (compact) or 36 px (default); 44 px on touch screens either way. */
  density?: 'compact' | 'comfortable'
  /** Below 640 px: scroll sideways (default) or show one card per row. */
  mobile?: 'scroll' | 'cards'
  /** Custom card for `mobile="cards"`; the default lists the visible columns. */
  card?: (row: T) => ReactNode
  /** Extra line under a row, spanning the table (plan chips, notes). */
  renderRowExtra?: (row: T) => ReactNode
  /** Limit the height and scroll inside the table (the header sticks within it). */
  maxHeight?: number | string
  defaultSort?: { key: string; direction: 'asc' | 'desc' }
  rowClassName?: (row: T) => string | undefined
  className?: string
}

type SortState = { key: string; direction: 'asc' | 'desc' } | null

/** Label / value pairs of a phone card; blank values (cash rows have no price) are left out. */
function CardFields<T>({ columns, values }: { columns: Column<T>[]; values: ReactNode[] }) {
  const fields = columns.map((column, index) => ({ column, value: values[index] })).filter((field) => !isBlank(field.value))
  if (fields.length === 0) return null
  return (
    <dl className="mt-2 grid grid-cols-2 gap-x-6 gap-y-1 font-normal">
      {fields.map(({ column, value }) => (
        <div key={column.key} className="flex min-w-0 flex-wrap items-baseline justify-between gap-x-2">
          <dt className="shrink-0 text-caption text-fg-3">{columnLabel(column)}</dt>
          <dd className={cx('ml-auto min-w-0 truncate text-right text-table', column.numeric && numeric)}>{value}</dd>
        </div>
      ))}
    </dl>
  )
}

const HIDE = { sm: 'max-sm:hidden', md: 'max-md:hidden', lg: 'max-lg:hidden' } as const
const ALIGN = { left: 'text-left', right: 'text-right', center: 'text-center' } as const
// Clicks on these inside a row do not trigger onRowClick.
const INTERACTIVE = 'a,button,input,select,textarea,label,summary,[role="button"],[role="checkbox"],[data-row-ignore]'

function compareValues(a: number | string, b: number | string): number {
  if (typeof a === 'number' && typeof b === 'number') return a - b
  return String(a).localeCompare(String(b), locale(), { numeric: true })
}

function columnLabel<T>(column: Column<T>): string {
  return column.label ?? (typeof column.header === 'string' ? column.header : column.key)
}

const isBlank = (value: ReactNode) => value === null || value === undefined || value === false || value === ''

/** The element whose scrolling moves `element` up and down; null for the window. */
function scrollParent(element: HTMLElement): HTMLElement | null {
  for (let parent = element.parentElement; parent; parent = parent.parentElement) {
    if (/auto|scroll/.test(getComputedStyle(parent).overflowY)) return parent
  }
  return null
}

/**
 * A table that scrolls sideways is its own scroll box, so its header cannot stick to the page. This moves the
 * header down inside the table instead, as far as its top has scrolled away.
 */
function useCarriedHeader(active: boolean, wrapper: { current: HTMLElement | null }, table: { current: HTMLTableElement | null }) {
  useLayoutEffect(() => {
    const box = wrapper.current
    const inner = table.current
    if (!active || !box || !inner) return
    const parent = scrollParent(box)
    let frame = 0
    const place = () => {
      frame = 0
      const offset = Number.parseFloat(getComputedStyle(box).getPropertyValue('--sticky-top')) || 0 // exact-ok: pixels
      const top = (parent ? parent.getBoundingClientRect().top : 0) + offset
      const area = inner.getBoundingClientRect()
      const room = area.height - (inner.tHead?.offsetHeight ?? 0)
      inner.style.setProperty('--head-shift', `${Math.max(0, Math.min(room, top - area.top))}px`)
    }
    const later = () => { frame ||= requestAnimationFrame(place) }
    place()
    const target = parent ?? window
    target.addEventListener('scroll', later, { passive: true })
    window.addEventListener('resize', later)
    return () => {
      cancelAnimationFrame(frame)
      target.removeEventListener('scroll', later)
      window.removeEventListener('resize', later)
      inner.style.removeProperty('--head-shift')
    }
  }, [active, wrapper, table])
}

/**
 * The table for every list of records: holdings, ledger events, imports, alerts, backtest trades.
 * Number columns are right-aligned with tabular figures; the header sticks while the page scrolls. A table
 * that does not fit scrolls sideways inside itself: its first column stays, and a shade at the right edge says
 * that there is more.
 */
export function DataTable<T>({
  columns: allColumns, rows, rowKey, caption, onRowClick, rowActions, rowActionsIn, groupBy, limit, footer, loading = false, empty,
  stickyHeader = true, density = 'comfortable', mobile = 'scroll', card, renderRowExtra, maxHeight,
  defaultSort, rowClassName, className,
}: DataTableProps<T>) {
  const [sort, setSort] = useState<SortState>(defaultSort ?? null)
  const phone = useMediaQuery('(max-width: 639px)')
  const touch = useMediaQuery('(pointer: coarse)')
  const cards = mobile === 'cards' && phone
  const wrapper = useRef<HTMLDivElement>(null)
  const table = useRef<HTMLTableElement>(null)
  const [room, setRoom] = useState(0)
  const [overflowing, setOverflowing] = useState(false)
  /** Higher than `maxHeight`. */
  const [tall, setTall] = useState(false)
  const capped = maxHeight !== undefined
  const [more, setMore] = useState(false)
  /** The first column stays at the left while the rest scrolls, unless it is most of the space (a phone). */
  const [pinned, setPinned] = useState(false)
  const [widest, setWidest] = useState<string | null>(null)

  const columns = useMemo(
    () => allColumns.filter((column) => (room > 0
      ? (column.hideUnder === undefined || room >= column.hideUnder) && (column.onlyUnder === undefined || room < column.onlyUnder)
      : column.onlyUnder === undefined)),
    [allColumns, room],
  )
  const shownKeys = columns.map((column) => column.key).join(' ')
  const atEnd = useCallback(() => {
    const outer = wrapper.current
    if (outer) setMore(outer.scrollLeft + outer.clientWidth < outer.scrollWidth - 1)
  }, [])

  useLayoutEffect(() => {
    const outer = wrapper.current
    const inner = table.current
    if (!outer || !inner || typeof ResizeObserver === 'undefined') return
    const check = () => {
      setRoom(outer.clientWidth)
      setOverflowing(inner.offsetWidth > outer.clientWidth + 1)
      setTall(capped && outer.scrollHeight > outer.clientHeight + 1)
      const heads = Array.from(inner.querySelectorAll<HTMLElement>('thead th[data-column]'))
      setPinned(heads.length > 1 && heads[0].offsetWidth < outer.clientWidth * 0.45)
      const texts = heads.filter((head) => head.dataset.column !== '' && head.offsetWidth > 0)
      setWidest(texts.reduce<HTMLElement | null>((best, head) => (best && best.offsetWidth >= head.offsetWidth ? best : head), null)?.dataset.column ?? null)
      atEnd()
    }
    check()
    const observer = new ResizeObserver(check)
    observer.observe(outer)
    observer.observe(inner)
    return () => observer.disconnect()
  }, [cards, shownKeys, atEnd, capped])
  useCarriedHeader(!cards && stickyHeader && overflowing && maxHeight === undefined, wrapper, table)

  // A clickable row is a tab stop only when its first cell offers nothing to focus (see `onRowClick`).
  useLayoutEffect(() => {
    if (!onRowClick) return
    wrapper.current?.querySelectorAll<HTMLElement>('[data-row-open]').forEach((row) => {
      const name = row.querySelector('[data-row-name]') ?? row
      // The row's own buttons may sit in that cell; they do not open the row.
      const reachable = Array.from(name.querySelectorAll('a[href],button:not([aria-haspopup])')).some((item) => !item.closest('[data-row-actions]'))
      if (reachable) row.removeAttribute('tabindex')
      else row.tabIndex = 0
    })
  })

  const sortRows = useMemo(() => {
    const column = sort && columns.find((item) => item.key === sort.key)
    if (!sort || !column?.sortValue) return (list: T[]) => list
    const value = column.sortValue
    const factor = sort.direction === 'asc' ? 1 : -1
    return (list: T[]) =>
      list
        .map((row, index) => ({ row, index, value: value(row) }))
        .sort((a, b) => {
          if (a.value === null || a.value === undefined) return b.value === null || b.value === undefined ? a.index - b.index : 1
          if (b.value === null || b.value === undefined) return -1
          return factor * compareValues(a.value, b.value) || a.index - b.index
        })
        .map((item) => item.row)
  }, [sort, columns])

  const groups = useMemo(() => {
    if (!groupBy) return null
    const order: string[] = []
    const byKey = new Map<string, T[]>()
    for (const row of rows) {
      const key = groupBy.key(row)
      if (!byKey.has(key)) {
        byKey.set(key, [])
        order.push(key)
      }
      byKey.get(key)!.push(row)
    }
    return order.map((key) => ({ key, rows: byKey.get(key)! }))
  }, [rows, groupBy])

  const toggleSort = (column: Column<T>) => {
    const first = column.numeric ? 'desc' : 'asc'
    setSort((current) => {
      if (!current || current.key !== column.key) return { key: column.key, direction: first }
      if (current.direction === first) return { key: column.key, direction: first === 'asc' ? 'desc' : 'asc' }
      return null
    })
  }

  const isCollapsed = (key: string) => groupBy?.collapsed?.(key) ?? false
  /** The group's name, as the button that opens and closes it when the page allows that. */
  const groupName = (key: string, list: T[]) => {
    const name = groupBy!.header(key, list)
    if (!groupBy!.onToggle) return name
    const open = !isCollapsed(key)
    return (
      <button
        type="button"
        aria-expanded={open}
        onClick={() => groupBy!.onToggle!(key)}
        className={cx('-ml-1 inline-flex max-w-full items-center gap-1.5 rounded-sm py-1 pr-1 text-left font-medium hover:text-accent coarse:min-h-11', focusRing)}
      >
        <ChevronRight size={14} aria-hidden className={cx('shrink-0 text-fg-3 transition-transform duration-[120ms]', open && 'rotate-90')} />
        <span className="min-w-0">{name}</span>
      </button>
    )
  }

  const clickable = Boolean(onRowClick)
  const rowProps = (row: T) =>
    clickable
      ? {
        'data-row-open': '',
        onClick: (event: MouseEvent<HTMLElement>) => {
          const target = event.target as Element
          // A click in a popover opened from the row reaches the row through React, but is not on it.
          if (event.currentTarget.contains(target) && !target.closest(INTERACTIVE)) onRowClick!(row)
        },
        onKeyDown: (event: KeyboardEvent<HTMLElement>) => {
          if ((event.key === 'Enter' || event.key === ' ') && event.target === event.currentTarget) {
            event.preventDefault()
            onRowClick!(row)
          }
        },
      }
      : {}

  // A column of its own on touch screens only. With a mouse the buttons sit in one of the page's columns.
  const actionColumn = Boolean(rowActions) && touch
  const texts = columns.filter((column) => !column.numeric && !column.wrap && (column.align ?? 'left') === 'left')
  const known = (key: string | null | undefined) => (columns.some((column) => column.key === key) ? key : undefined)
  const host = rowActions && !touch ? known(rowActionsIn) ?? known(widest) ?? texts[0]?.key ?? columns[0]?.key : undefined
  const colCount = columns.length + (actionColumn ? 1 : 0)
  const isEmpty = rows.length === 0 && !loading
  // Not under the placeholder rows: the real ones would push it away.
  const note = loading && rows.length === 0 ? null : footer
  const emptyContent = empty ?? <EmptyState title={t('暂无记录')} />
  const busyText = loading ? <span role="status" className="sr-only">{tx('正在加载{caption}', { caption })}</span> : null

  // ---------------------------------------------------------------- cards (phones)
  if (cards) {
    const cardColumns = allColumns.filter((column) => !column.hideBelow && column.hideUnder === undefined && column.onlyUnder === undefined)
    const [first, ...rest] = cardColumns
    const renderCard = (row: T) => {
      const actions = rowActions?.(row)
      return (
        <li
          key={rowKey(row)}
          {...rowProps(row)}
          className={cx('px-4 py-3', clickable && 'cursor-pointer hover:bg-surface-2', clickable && focusRingInset, rowClassName?.(row))}
        >
          {card ? card(row) : (
            <>
              {first && <div data-row-name="" className="min-w-0 text-body font-medium text-fg">{first.render(row)}</div>}
              <CardFields columns={rest} values={rest.map((column) => column.render(row))} />
            </>
          )}
          {renderRowExtra?.(row)}
          {/* The buttons are ghosts: their own padding goes out to the left, so their text lines up with the card's. */}
          {!isBlank(actions) && <div className="-ml-2 mt-2 flex flex-wrap gap-2">{actions}</div>}
        </li>
      )
    }
    return (
      <div ref={wrapper} className={cx('relative min-w-0', className)} aria-busy={loading || undefined}>
        {busyText}
        {loading && rows.length === 0 ? (
          <ul aria-label={caption} className="divide-y divide-line">
            {Array.from({ length: 4 }, (_, index) => (
              <li key={index} className="px-4 py-3"><Skeleton lines={2} /></li>
            ))}
          </ul>
        ) : isEmpty ? (
          emptyContent
        ) : (
          <ul aria-label={caption} className="divide-y divide-line">
            {groups
              ? groups.map((group) => (
                <Fragment key={group.key}>
                  <li className="bg-surface-2/50 px-4 py-2 text-table font-medium text-fg">
                    <div className="min-w-0">{groupName(group.key, group.rows)}</div>
                    {groupBy!.summary && (() => {
                      const summary = groupBy!.summary(group.key, group.rows)
                      return <CardFields columns={rest} values={rest.map((column) => summary[column.key])} />
                    })()}
                  </li>
                  {!isCollapsed(group.key) && sortRows(group.rows).map(renderCard)}
                  {groupBy!.footer && !isCollapsed(group.key) && <li className="px-4 py-2 text-table text-fg-2">{groupBy!.footer(group.key, group.rows)}</li>}
                </Fragment>
              ))
              : sortRows(rows).slice(0, limit).map(renderCard)}
          </ul>
        )}
        {note && <div className="border-t border-line px-4 py-2 text-table text-fg-2">{note}</div>}
      </div>
    )
  }

  // ---------------------------------------------------------------- table
  const rowHeight = density === 'compact' ? 'h-8 coarse:h-11' : 'h-9 coarse:h-11'
  const cell = 'border-b border-line px-3 align-middle first:pl-4 last:pr-4'
  const actionCell = 'w-px whitespace-nowrap'
  // The first column stays in view, over the columns that scroll under it.
  const stays = overflowing && pinned
  const firstKey = columns[0]?.key
  const staying = 'sticky left-0 z-[1] shadow-[1px_0_0_rgb(var(--border))]'
  const bodyCell = (column: Column<T>) =>
    cx(
      cell, rowHeight, 'text-table',
      ALIGN[column.align ?? (column.numeric ? 'right' : 'left')],
      column.wrap ? 'min-w-[12rem]' : 'whitespace-nowrap',
      column.numeric && numeric,
      column.hideBelow && HIDE[column.hideBelow],
    )
  const headCell = (column?: Column<T>) =>
    cx(
      'h-9 whitespace-nowrap bg-surface px-3 text-caption font-medium text-fg-3 first:pl-4 last:pr-4',
      'shadow-[inset_0_-1px_0_rgb(var(--border))]',
      !column && actionCell,
      stickyHeader && (maxHeight !== undefined ? 'sticky top-0 z-[2]'
        : overflowing ? 'relative z-[2] [transform:translateY(var(--head-shift,0px))]' : 'sticky top-[var(--sticky-top,0px)] z-[2]'),
      stays && column?.key === firstKey && 'sticky left-0 z-[3]',
      column && ALIGN[column.align ?? (column.numeric ? 'right' : 'left')],
      column?.hideBelow && HIDE[column.hideBelow],
    )

  const renderRow = (row: T) => {
    const key = rowKey(row)
    const extra = renderRowExtra?.(row)
    const actions = rowActions?.(row)
    // A row and the line under it are one: pointing at either marks both.
    const marked = 'group-hover/row:bg-surface-2 group-has-[+[data-row-extra]:hover]/row:bg-surface-2'
    return (
      <Fragment key={key}>
        <tr
          {...rowProps(row)}
          className={cx(
            'group/row transition-colors duration-[120ms] hover:bg-surface-2 has-[+[data-row-extra]:hover]:bg-surface-2',
            clickable && cx('cursor-pointer focus-visible:bg-surface-2', focusRingInset),
            rowClassName?.(row),
          )}
        >
          {columns.map((column, index) => (
            <td
              key={column.key}
              data-row-name={clickable && index === 0 ? '' : undefined}
              className={cx(
                bodyCell(column), extra && 'border-b-0', column.key === host && 'relative',
                stays && index === 0 && cx(staying, 'bg-surface transition-colors duration-[120ms]', marked),
              )}
            >
              {column.render(row)}
              {column.key === host && !isBlank(actions) && (
                <div
                  data-row-actions=""
                  className={cx(
                    'pointer-events-none absolute right-0 top-0 z-[1] flex items-center justify-end gap-1 whitespace-nowrap bg-surface-2 pl-1 pr-2 [&>*]:pointer-events-auto',
                    // A row of one line (36 px) is covered in full height; of two lines (46 px or more) only the
                    // first, so the badges and buttons a page puts under the name stay in sight and in reach.
                    'h-[max(28px,calc(64px_-_78%))]',
                    // A short fade, so the text underneath is not cut in the middle of a character.
                    'before:absolute before:inset-y-0 before:right-full before:w-8 before:bg-[linear-gradient(to_right,transparent,rgb(var(--surface-2)))]',
                    'opacity-0 transition-opacity duration-[120ms] group-hover/row:opacity-100 group-focus-visible/row:opacity-100 group-has-[:focus-visible]/row:opacity-100 group-has-[[aria-expanded=true]]/row:opacity-100',
                  )}
                >
                  {actions}
                </div>
              )}
            </td>
          ))}
          {actionColumn && (
            <td className={cx(cell, rowHeight, actionCell, extra && 'border-b-0')}>
              {!isBlank(actions) && <div data-row-actions="" className="flex items-center justify-end gap-1">{actions}</div>}
            </td>
          )}
        </tr>
        {extra && (
          <tr data-row-extra="" className="transition-colors duration-[120ms] hover:bg-surface-2 [tr:hover+&]:bg-surface-2">
            <td colSpan={colCount} className="border-b border-line px-4 pb-2 text-table text-fg-2">
              {/* The line is read as a whole, so it stays while the columns above it scroll. */}
              {overflowing ? <div className="sticky left-4 w-fit" style={{ maxWidth: room - 32 }}>{extra}</div> : extra}
            </td>
          </tr>
        )}
      </Fragment>
    )
  }

  const content = (
    <div
      ref={wrapper}
      onScroll={overflowing ? atEnd : undefined}
      // While there is something to scroll to, the keyboard can reach the table: it has no other way to scroll it.
      {...(overflowing || tall ? { tabIndex: 0, role: 'group', 'aria-label': t('滚动查看{caption}', { caption }) } : {})}
      // relative: absolutely positioned descendants (sr-only text, tooltips) stay inside the scroll box.
      className={cx('relative min-w-0', (overflowing || capped) && 'overflow-auto', (overflowing || tall) && focusRingInset)}
      style={maxHeight !== undefined ? { maxHeight } : undefined}
    >
      {busyText}
      <table
        ref={table}
        aria-busy={loading || undefined}
        className="w-full border-separate border-spacing-0 text-fg [&>tbody:last-of-type>tr:last-child>*]:border-b-0"
      >
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr>
            {columns.map((column) => {
              const active = sort?.key === column.key
              const direction = active ? sort!.direction : null
              const right = (column.align ?? (column.numeric ? 'right' : 'left')) === 'right'
              return (
                <th
                  key={column.key}
                  scope="col"
                  data-column={texts.includes(column) ? column.key : ''}
                  aria-sort={column.sortValue ? (direction === 'asc' ? 'ascending' : direction === 'desc' ? 'descending' : 'none') : undefined}
                  style={column.width !== undefined ? { width: column.width } : undefined}
                  className={headCell(column)}
                >
                  {column.sortValue ? (
                    <button
                      type="button"
                      onClick={() => toggleSort(column)}
                      className={cx('group/sort inline-flex items-center gap-1 rounded-sm hover:text-fg', right && 'flex-row-reverse', active && 'text-fg-2', focusRing)}
                    >
                      {column.header}
                      {direction === 'asc' ? (
                        <ArrowUp size={12} aria-hidden />
                      ) : direction === 'desc' ? (
                        <ArrowDown size={12} aria-hidden />
                      ) : (
                        <ChevronsUpDown size={12} aria-hidden className="opacity-0 group-hover/sort:opacity-100 group-focus-visible/sort:opacity-100" />
                      )}
                    </button>
                  ) : (
                    column.header
                  )}
                </th>
              )
            })}
            {actionColumn && (
              <th scope="col" className={headCell()}><span className="sr-only">{t('操作')}</span></th>
            )}
          </tr>
        </thead>
        {loading && rows.length === 0 ? (
          <tbody>
            {Array.from({ length: 5 }, (_, index) => (
              <tr key={index}>
                {columns.map((column) => (
                  <td key={column.key} className={bodyCell(column)}>
                    <Skeleton w={column.numeric ? 56 : index % 2 ? '45%' : '65%'} className={column.numeric ? 'ml-auto' : undefined} />
                  </td>
                ))}
                {actionColumn && <td className={cx(cell, rowHeight, actionCell)} />}
              </tr>
            ))}
          </tbody>
        ) : isEmpty ? (
          <tbody>
            <tr>
              <td colSpan={colCount} className={cell}>{emptyContent}</td>
            </tr>
          </tbody>
        ) : groups ? (
          groups.map((group) => {
            const summary = groupBy!.summary?.(group.key, group.rows)
            return (
              <tbody key={group.key}>
                <tr className="bg-surface-2/50">
                  <th
                    scope="rowgroup"
                    colSpan={summary ? 1 : colCount}
                    className={cx(
                      cell, rowHeight, 'whitespace-nowrap text-left text-table font-medium text-fg',
                      stays && summary && cx(staying, 'bg-surface-2'),
                    )}
                  >
                    {groupName(group.key, group.rows)}
                  </th>
                  {summary && columns.slice(1).map((column) => (
                    <td key={column.key} className={cx(bodyCell(column), 'font-medium')}>{summary[column.key]}</td>
                  ))}
                  {summary && actionColumn && <td className={cx(cell, rowHeight, actionCell)} />}
                </tr>
                {!isCollapsed(group.key) && sortRows(group.rows).map(renderRow)}
                {groupBy!.footer && !isCollapsed(group.key) && (
                  <tr>
                    <td colSpan={colCount} className={cx(cell, rowHeight, 'text-table text-fg-2')}>{groupBy!.footer(group.key, group.rows)}</td>
                  </tr>
                )}
              </tbody>
            )
          })
        ) : (
          <tbody>{sortRows(rows).slice(0, limit).map(renderRow)}</tbody>
        )}
        {note && (
          <tfoot>
            <tr>
              <td colSpan={colCount} className="border-t border-line px-4 py-2 text-table text-fg-2">{note}</td>
            </tr>
          </tfoot>
        )}
      </table>
    </div>
  )
  return (
    <div className={cx('relative min-w-0', className)}>
      {content}
      {overflowing && more && (
        <span
          aria-hidden
          data-more=""
          className="pointer-events-none absolute inset-y-0 right-0 z-[3] w-6 bg-[linear-gradient(to_left,rgb(var(--border-input)/0.35),transparent)]"
        />
      )}
    </div>
  )
}
