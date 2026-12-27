// The list under the bar of 记录: which rows are in view, what is done with them by mouse and by keyboard, and the figures of a re-run
// under the record they belong to.
import { useCallback, useEffect, useMemo, useRef, useState, type RefObject } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { cx, toast, useMediaQuery, useWidth } from '@/components/ui'
import { useLatest } from '@/components/ui/hooks'
import type { HistoryRow3 } from '@/features/backtest/contract'
import { comparePath, runPath } from '@/features/backtest/model'
import { canRerun, nameOf, type Extra, type RecordFilter } from '@/features/backtest/records'
import type { HistorySort } from '@/services/backtest'
import { t } from '@/lib/i18n'
import { useToday } from '../hooks'
import { Unreachable } from '../shared/PageStates'
import { useSpace } from '../shared/space'
import { CARD, CARD_MORE, RunCards } from './RunCards'
import { RunsTable, type RowActs } from './RunsTable'
import { notComparable } from './SelectBar'
import { usePlaces, useRecordActions, useRecordsPages, useWindow, type RecordsHead } from './useRecords'
import { choose, clearChosen, deleteRecords, forgetReruns, rerunRecords, toggleChosen, useWork } from './work'

export interface RecordsListProps {
  filter: RecordFilter
  head: RecordsHead
  onSort: (sort: HistorySort) => void
  search: RefObject<HTMLInputElement>
  readOnlyReason?: string
}

/** The row one was on, by the list it is in: coming back from a result, the keys go on from there. */
const left = { list: '', index: 0 }

const chosenOf = (row: HistoryRow3) => ({ id: row.run_id, title: [nameOf(row), row.params_text].filter(Boolean).join(' ') })

export function RecordsList({ filter, head, onSort, search, readOnlyReason }: RecordsListProps) {
  const client = useQueryClient()
  const navigate = useNavigate()
  const space = useSpace()
  const touch = useMediaQuery('(pointer: coarse)')
  const today = useToday()
  const { star, note } = useRecordActions()
  const { chosen, hidden, reruns } = useWork()
  const phone = space === 'phone'
  const [frame, width] = useWidth()
  const height = phone ? CARD : touch ? 44 : 36
  const total = head.data?.total ?? 0
  const list = JSON.stringify(filter)
  const [active, setActive] = useState(left.list === list ? left.index : 0)
  const [focused, setFocused] = useState(false)
  const [editing, setEditing] = useState<string | null>(null)
  const ticked = useRef<number | null>(null)

  const changedHeights = useMemo(() => new Set([...hidden, ...Object.keys(reruns)]), [hidden, reruns])
  const places = usePlaces(filter, total, changedHeights)
  const extras: Extra[] = [...places].map(([id, index]) => ({ index, more: (hidden.has(id) ? -height : 0) + (reruns[id] && !hidden.has(id) ? (phone ? CARD_MORE : height) : 0) }))
    .sort((a, b) => a.index - b.index)
  const box = useRef<HTMLDivElement | null>(null)
  const hold = useCallback((element: HTMLDivElement | null) => { box.current = element; frame(element) }, [frame])
  const view = useWindow(box, total, height, extras)
  const pages = useRecordsPages(filter, head, view)

  const shownList = useRef(list)
  useEffect(() => {
    if (shownList.current === list) return
    shownList.current = list
    setActive(0)
    setFocused(false)
    ticked.current = null
    box.current?.closest('main')?.scrollTo({ top: 0 })
  }, [list])
  useEffect(() => { left.list = list; left.index = active }, [list, active])

  const failed = (what: string) => (exc: unknown) => { toast.warn(t('{what}：{message}', { what, message: exc instanceof Error ? exc.message : '' })) }
  const now = useLatest({ row: pages.row, chosen, hidden, active, total, readOnlyReason, view, editing, reruns })
  const acts = useMemo<RowActs>(() => ({
    activate: (index, focus = false) => { setActive(index); setFocused(focus) },
    open: (row) => navigate(runPath(row.run_id)),
    tick: (index, row, range) => {
      const from = range ? ticked.current : null
      if (from !== null && from !== index) {
        const rows = Array.from({ length: Math.abs(index - from) + 1 }, (_, at) => now.current.row(Math.min(index, from) + at))
        choose(rows.flatMap((one) => (one && !now.current.hidden.has(one.run_id) ? [chosenOf(one)] : [])))
      } else toggleChosen(chosenOf(row))
      ticked.current = index
    },
    star: (row) => void star(row.run_id).catch(failed(t('没有收藏'))),
    edit: (id, byKey = false) => { setEditing(id); if (id === null && byKey) setFocused(true) },
    note: (row, text) => note(row.run_id, text),
    rerun: (row) => void rerunRecords(client, [row]),
    remove: (row) => deleteRecords(client, [chosenOf(row)]),
    forget: (id) => forgetReruns([id]),
  }), [client, navigate, star, note, now])

  useEffect(() => {
    if (phone) return
    const onKey = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey || event.isComposing || document.querySelector('dialog[open]')) return
      const target = event.target as HTMLElement
      if (target.isContentEditable || (['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName) && (target as HTMLInputElement).type !== 'checkbox')) return
      // Keys belong to the list while it, or nothing at all, has the focus.
      const inList = box.current?.contains(target) ?? false
      if (!inList && target !== document.body && target.id !== 'main') return
      const { row, total: count, active: at, hidden: gone, view: shown, readOnlyReason: readOnly, chosen: marked, reruns: again } = now.current
      const act = (does: () => void) => { event.preventDefault(); does() }
      const step = (by: 1 | -1) => {
        // From nowhere the first key goes to the row one was on last, or to the first in view.
        let next = inList ? at + by : Math.max(shown.first, Math.min(shown.last - 1, at))
        while (next >= 0 && next < count && gone.has(row(next)?.run_id ?? '')) next += by
        if (next >= 0 && next < count) { setActive(next); setFocused(true) }
      }
      const key = event.key.length === 1 ? event.key.toLowerCase() : event.key
      if (key === 'ArrowDown' || key === 'j') return act(() => step(1))
      if (key === 'ArrowUp' || key === 'k') return act(() => step(-1))
      if (key === 'f') return act(() => { search.current?.focus(); search.current?.select() })
      if (key === 'c' && marked.length && !notComparable(marked.length)) return act(() => navigate(comparePath(marked.map(({ id }) => id))))
      if (key === 'Escape' && marked.length) return act(clearChosen)
      const record = inList ? row(at) : null
      if (!record) return
      const onButton = target.closest('button,input') !== null
      if ((key === ' ' && !onButton) || key === 'x') return act(() => acts.tick(at, record, event.shiftKey))
      if (readOnly) return
      if (key === 's') return act(() => acts.star(record))
      if (key === 'e') return act(() => { setFocused(true); setEditing(record.run_id) })
      const busy = ['waiting', 'running'].includes(again[record.run_id]?.state ?? '')
      if (key === 'r' && canRerun(record) && !busy) return act(() => acts.rerun(record))
      if (key === 'Delete' || key === 'Backspace') return act(() => { acts.remove(record); setFocused(true); step(1) })
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [phone, acts, navigate, now, search])

  const ids = useMemo(() => new Set(chosen.map(({ id }) => id)), [chosen])
  const shared = { window: view, total, row: pages.row, chosen: ids, hidden, editing, reruns, acts, today, readOnlyReason }
  return (
    <div ref={hold} aria-busy={head.older || undefined} className={cx('-mx-4 bg-surface transition-opacity duration-[120ms] md:-mx-6', head.older && 'opacity-60')}>
      {phone ? <RunCards {...shared} /> : <RunsTable {...shared} width={width} height={height} active={active} focused={focused} sort={filter.sort} onSort={onSort} />}
      {pages.error && <div className="p-4"><Unreachable what={t('读不到更多记录')} error={pages.error} onRetry={pages.retry} /></div>}
    </div>
  )
}
