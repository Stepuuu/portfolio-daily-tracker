// The records as rows of one line: tick, star, course, stock, method with its numbers, period, figures, checks, note, time. Only the
// rows in view exist, so thousands of them scroll like ten. One row at a time is the active one: ↑ ↓ move it, and its keys act on it
// (KEYS below); Tab goes through the controls of that row only.
import { Fragment, memo, useLayoutEffect, useMemo, useRef, type MouseEvent, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ArrowDown, ArrowUp, Download, Loader2, RotateCw, Star, Trash2, X } from 'lucide-react'
import { Button, Checkbox, Skeleton, buttonClass, cx, focusRing, numeric } from '@/components/ui'
import type { HistoryRow3 } from '@/features/backtest/contract'
import { runPath } from '@/features/backtest/model'
import { canRerun, marksOf, nameOf, namesOf, numbersBeside, roomOf, spanOf, whenOf, type RowWindow } from '@/features/backtest/records'
import { exportUrl, type HistorySort } from '@/services/backtest'
import { language, t, tc } from '@/lib/i18n'
import { Change, Marks, NONE, Verdict, ratioText } from './figures'
import { NoteField } from './NoteField'
import { Spark } from './Spark'
import type { Rerun } from './work'

type ColumnId = 'box' | 'star' | 'spark' | 'stock' | 'method' | 'span' | 'return' | 'excess' | 'fall' | 'sharpe' | 'trades' | 'checks' | 'note' | 'time'

const HEADS: Record<ColumnId, { head: string; hidden?: true; width?: number; right?: true; sort?: HistorySort; says?: string }> = {
  box: { head: t('勾选'), hidden: true, width: 48 },
  star: { head: t('收藏'), hidden: true, width: 28 },
  spark: { head: tc('records', '走势'), width: 88 },
  stock: { head: t('股票'), width: 142 },
  method: { head: t('方法和参数') },
  span: { head: t('区间'), width: 152 },
  return: { head: tc('core', '收益'), width: 94, right: true, sort: '-return', says: t('整段时间一共赚了多少，含分红，扣了费用。') },
  excess: { head: tc('records', '比持有'), width: 82, right: true, sort: '-excess', says: t('比同一时间一直拿着这只股票多赚或少赚几个百分点。本金买不满时，比的是股票本身的涨跌。') },
  fall: { head: tc('records', '回撤'), width: 74, right: true, sort: 'drawdown', says: t('从最高点往下最多跌过多少。') },
  sharpe: { head: tc('core', '夏普'), width: 54, right: true, sort: '-sharpe', says: t('整个账户每天的收益减去当时的无风险利率，平均值除以波动，折算成一年。没投出去的现金也算在内，所以常空仓的方法会低一些。') },
  trades: { head: tc('core', '笔数'), width: language() === 'en' ? 58 : 48, right: true },
  checks: { head: tc('records', '检查'), width: language() === 'en' ? 88 : 76 },
  note: { head: t('备注'), width: 86 },
  time: { head: tc('records', '时间'), width: 92, right: true, sort: '-created' },
}

const ALL: ColumnId[] = ['box', 'star', 'spark', 'stock', 'method', 'span', 'return', 'excess', 'fall', 'sharpe', 'trades', 'checks', 'note', 'time']
const NOTE_ICON = 32
/** What gives way when there is less room, the first first: what matters least when choosing among runs. 'icon': the note becomes a mark. */
const GIVES: (ColumnId | 'icon')[] = ['trades', 'sharpe', 'icon', 'spark', 'span', 'fall', 'note']

/** The columns a table of this width has room for, with enough left for the method and its numbers, and how much that is in letters of full width. */
export function columnsFor(width: number): { columns: ColumnId[]; icon: boolean; room: number } {
  let columns = ALL
  let icon = false
  const needed = () => columns.reduce((sum, id) => sum + (id === 'note' && icon ? NOTE_ICON : HEADS[id].width ?? 0), 0)
  for (const next of GIVES) {
    if (needed() + (columns.includes('span') ? 176 : 120) <= width) break
    if (next === 'icon') icon = true
    else columns = columns.filter((id) => id !== next)
  }
  return { columns, icon, room: (width - needed() - 16) / 13 }
}

/** The keys of the active row. */
export const KEYS: [string, string][] = [
  ['↑ ↓', t('上一条、下一条')], ['Enter', t('打开')], [t('空格'), t('勾选')], ['C', t('对比勾选的')], ['S', t('收藏')], ['E', t('写备注')], ['R', t('重新运行')], ['Delete', t('删除')], ['F', t('查找')],
]

export interface RowActs {
  activate: (index: number, focus?: boolean) => void
  open: (row: HistoryRow3) => void
  tick: (index: number, row: HistoryRow3, range: boolean) => void
  star: (row: HistoryRow3) => void
  edit: (id: string | null, byKey?: boolean) => void
  note: (row: HistoryRow3, text: string) => Promise<void>
  rerun: (row: HistoryRow3) => void
  remove: (row: HistoryRow3) => void
  forget: (id: string) => void
}

export interface RunsTableProps {
  /** Of the table, in pixels. */
  width: number
  window: RowWindow
  total: number
  row: (index: number) => HistoryRow3 | null
  /** Its height in pixels: rows are placed by counting. */
  height: number
  active: number
  /** The active row takes the keyboard: it was reached with it. */
  focused: boolean
  chosen: ReadonlySet<string>
  hidden: ReadonlySet<string>
  editing: string | null
  reruns: Record<string, Rerun>
  sort: HistorySort
  onSort: (sort: HistorySort) => void
  acts: RowActs
  today: string
  readOnlyReason?: string
}

/** Clicks on these do something of their own. */
const OWN = 'a,button,input,label'
const CELL = 'overflow-hidden whitespace-nowrap border-b border-line px-2'

export function RunsTable(props: RunsTableProps) {
  const { width, window: view, total, row, height, active, focused, chosen, hidden, editing, reruns, sort, onSort, acts, today, readOnlyReason } = props
  const { columns, icon, room } = useMemo(() => columnsFor(width), [width])
  const indexes = Array.from({ length: view.last - view.first }, (_, at) => view.first + at)
  return (
    <table aria-rowcount={total} data-runs-table="" className={cx('w-full table-fixed border-separate border-spacing-0 text-table', numeric)}>
      <caption className="sr-only">{t('回测记录')}</caption>
      <colgroup>
        {columns.map((id) => <col key={id} style={{ width: id === 'note' && icon ? NOTE_ICON : HEADS[id].width }} />)}
      </colgroup>
      <thead>
        <tr>
          {columns.map((id) => <Head key={id} id={id} sort={sort} onSort={onSort} bare={HEADS[id].hidden || (id === 'note' && icon)} />)}
        </tr>
      </thead>
      <tbody>
        {view.before > 0 && <tr aria-hidden><td colSpan={columns.length} style={{ height: view.before, padding: 0 }} /></tr>}
        {indexes.map((index) => {
          const record = row(index)
          if (!record) return <tr key={`wait-${index}`} aria-rowindex={index + 2}><td colSpan={columns.length} className="border-b border-line px-4" style={{ height }}><Skeleton w="38%" /></td></tr>
          if (hidden.has(record.run_id)) return null
          const rerun = reruns[record.run_id]
          return (
            <Fragment key={record.run_id}>
              <Row
                record={record} index={index} columns={columns} height={height} active={index === active} focused={focused && index === active} chosen={chosen.has(record.run_id)}
                editing={editing === record.run_id} busy={rerun?.state === 'running' || rerun?.state === 'waiting'} joined={rerun !== undefined} noteIcon={icon} room={room} acts={acts} today={today} readOnlyReason={readOnlyReason}
              />
              {rerun && <NewRow rerun={rerun} columns={columns} height={height} onForget={() => acts.forget(rerun.id)} onRetry={() => acts.rerun(record)} />}
            </Fragment>
          )
        })}
        {view.after > 0 && <tr aria-hidden><td colSpan={columns.length} style={{ height: view.after, padding: 0 }} /></tr>}
      </tbody>
    </table>
  )
}

function Head({ id, sort, onSort, bare }: { id: ColumnId; sort: HistorySort; onSort: (sort: HistorySort) => void; bare?: boolean }) {
  const { head, right, sort: own, says } = HEADS[id]
  const on = own !== undefined && own === sort
  const Arrow = own === 'drawdown' ? ArrowUp : ArrowDown
  return (
    <th
      scope="col" aria-sort={own ? (on ? (own === 'drawdown' ? 'ascending' : 'descending') : 'none') : undefined}
      // Under the bar (44 px), which stays on top as well.
      className={cx('sticky top-11 z-10 h-8 whitespace-nowrap bg-surface px-2 text-caption font-normal text-fg-3 shadow-[inset_0_-1px_0_rgb(var(--border))] first:pl-4 last:pr-4 md:first:pl-6 md:last:pr-6', right ? 'text-right' : 'text-left')}
    >
      {bare ? <span className="sr-only">{head}</span> : own ? (
        <button type="button" title={says} onClick={() => onSort(on ? '-created' : own)} className={cx('group/head relative rounded-sm hover:text-fg', on && 'font-medium text-fg', focusRing)}>
          <Arrow size={11} aria-hidden className={cx('absolute right-full top-[3px] mr-0.5', on ? '' : 'opacity-0 group-hover/head:opacity-60')} />
          {head}
        </button>
      ) : <span title={says}>{head}</span>}
    </th>
  )
}

interface RowProps extends Pick<RunsTableProps, 'height' | 'acts' | 'today' | 'readOnlyReason'> {
  record: HistoryRow3
  index: number
  columns: ColumnId[]
  room: number
  active: boolean
  focused: boolean
  chosen: boolean
  editing: boolean
  busy: boolean
  /** The figures of a re-run stand under it: no line between the two. */
  joined: boolean
  noteIcon: boolean
}

const Row = memo(function Row({ record, index, columns, room, height, active, focused, chosen, editing, busy, joined, noteIcon, acts, today, readOnlyReason }: RowProps) {
  const link = useRef<HTMLAnchorElement>(null)
  const line = useRef<HTMLTableRowElement>(null)
  useLayoutEffect(() => {
    if (!focused || editing || !link.current || !line.current) return
    link.current.focus({ preventScroll: true })
    keepInView(line.current)
  }, [focused, editing])

  const { stock, code, method } = namesOf(record)
  const name = nameOf(record)
  // A mark takes the room of its words and its frame from the numbers.
  const marks = marksOf(record).map(({ text }) => text)
  const { numbers, whole } = numbersBeside(record, room - marks.reduce((sum, text) => sum + roomOf(text) + 1.4, 0))
  const legacy = record.era === 'legacy'
  const span = spanOf(record)
  const when = whenOf(record.run_date, today)
  const tab = active ? 0 : -1
  const starred = Boolean(record.starred)
  const cells: Record<ColumnId, ReactNode> = {
    box: (
      <Checkbox
        checked={chosen} tabIndex={tab} aria-label={t('勾选 {name}', { name })} onChange={() => {}}
        onClick={(event) => acts.tick(index, record, event.shiftKey)} className={cx('align-middle', !chosen && 'opacity-60 group-hover/row:opacity-100 group-focus-within/row:opacity-100')}
      />
    ),
    star: (
      <button
        type="button" tabIndex={tab} aria-pressed={starred} aria-label={starred ? t('取消收藏 {name}', { name }) : t('收藏 {name}', { name })} title={readOnlyReason} disabled={Boolean(readOnlyReason)} onClick={() => acts.star(record)}
        className={cx('grid h-7 w-7 place-items-center rounded-md enabled:hover:bg-fg/[.06]', starred ? 'text-accent' : 'text-fg-3 opacity-40 group-hover/row:opacity-100 focus-visible:opacity-100', focusRing)}
      >
        <Star size={14} aria-hidden className={cx(starred && 'fill-current')} />
      </button>
    ),
    spark: <Spark values={record.spark} width={72} faint={legacy} />,
    stock: <span className="flex min-w-0 items-baseline gap-1.5" title={[stock, code].filter(Boolean).join(' ')}><span className="truncate font-medium text-fg">{stock}</span><span className="shrink-0 text-fg-3">{code}</span></span>,
    method: (
      <Link
        ref={link} to={runPath(record.run_id)} tabIndex={tab} data-row-link="" title={[method, record.params_text, ...marks.filter((text) => !record.params_text?.includes(text))].filter(Boolean).join(' · ')}
        aria-label={[name, record.params_text, span?.full].filter(Boolean).join(t('，'))} className="flex min-w-0 outline-none"
      >
        {/* The name is what one looks for, and the last to be cut: longer numbers are cut before it, and a mark without room goes whole. */}
        <span className={cx('truncate text-fg', whole ? 'min-w-0' : 'max-w-full shrink-0')}>{method}</span>
        {numbers && <span className={cx('ml-2 text-fg-2', whole ? 'shrink-0' : 'min-w-0 shrink truncate')}>{numbers}</span>}
        {marks.length > 0 && (
          <span className="flex h-[18px] min-w-0 shrink-[9999] flex-wrap gap-x-2 self-center overflow-hidden">
            <span aria-hidden className="h-full w-0" />
            <Marks row={record} />
          </span>
        )}
      </Link>
    ),
    span: span ? <span title={span.full} className="text-fg-2">{span.text}</span> : NONE,
    return: <span className="font-medium"><Change value={record.total_return} quiet={legacy} /></span>,
    excess: <Change value={record.excess} quiet={legacy} />,
    fall: <Change value={record.max_drawdown} tone={false} quiet={legacy} />,
    sharpe: <span className={legacy ? 'text-fg-3' : 'text-fg'}>{ratioText(record.sharpe)}</span>,
    trades: <span className="text-fg-2">{record.closed_trades ?? NONE}</span>,
    checks: <Verdict trust={record.trust} era={record.era} />,
    note: (
      <NoteField
        value={record.notes ?? ''} name={name} editing={editing} icon={noteIcon} tabIndex={tab} readOnlyReason={readOnlyReason}
        onEditing={(on, byKey) => acts.edit(on ? record.run_id : null, byKey)} onSave={(text) => acts.note(record, text)}
      />
    ),
    time: (
      <>
        <span title={when?.full} className="text-fg-3 group-hover/row:opacity-0 group-has-[:focus-visible]/row:opacity-0">{when?.text ?? NONE}</span>
        <span data-row-actions="" className="pointer-events-none absolute inset-y-0 right-0 flex items-center pr-2 opacity-0 group-hover/row:pointer-events-auto group-hover/row:opacity-100 group-has-[:focus-visible]/row:pointer-events-auto group-has-[:focus-visible]/row:opacity-100 md:pr-4">
          <Act icon={busy ? Loader2 : RotateCw} spin={busy} label={canRerun(record) ? t('重新运行') : t('这条记录太旧，没有记下当时的设定，不能重新运行')} name={name} tabIndex={tab} disabledReason={readOnlyReason ?? (busy || !canRerun(record) ? ' ' : undefined)} onClick={() => acts.rerun(record)} />
          <a href={exportUrl(record.run_id)} download tabIndex={tab} title={t('导出 CSV')} aria-label={t('导出 {name} 的 CSV', { name })} className={ACT}><Download size={14} aria-hidden /></a>
          <Act icon={Trash2} label={t('删除')} name={name} tabIndex={tab} disabledReason={readOnlyReason} onClick={() => acts.remove(record)} />
        </span>
      </>
    ),
  }
  const onClick = (event: MouseEvent<HTMLElement>) => {
    if ((event.target as Element).closest(OWN)) return
    if (event.metaKey || event.ctrlKey) window.open(runPath(record.run_id), '_blank')
    else acts.open(record)
  }
  return (
    <tr
      ref={line} data-run={record.run_id} aria-rowindex={index + 2} onClick={onClick} onFocus={() => acts.activate(index)}
      className={cx('group/row scroll-mt-20 cursor-pointer hover:bg-surface-2', chosen && 'bg-surface-2 hover:bg-surface-3', 'has-[[data-row-link]:focus-visible]:bg-surface-2 has-[[data-row-link]:focus-visible]:shadow-[inset_2px_0_0_rgb(var(--accent))]')}
    >
      {columns.map((id) => (
        <td
          key={id} style={{ height }}
          className={cx(CELL, joined && 'border-transparent', HEADS[id].right && 'text-right', id === 'star' && 'px-0', id === 'note' && (cx(noteIcon ? 'relative px-0' : 'px-0.5', editing && 'overflow-visible')), id === 'time' && 'relative', 'first:pl-4 last:pr-4 md:first:pl-6 md:last:pr-6')}
        >
          {cells[id]}
        </td>
      ))}
    </tr>
  )
})

const ACT = cx('grid h-7 w-7 place-items-center rounded-md text-fg-2 hover:bg-fg/[.08] hover:text-fg aria-disabled:cursor-not-allowed aria-disabled:opacity-50', focusRing)

function Act({ icon: Icon, spin, label, name, tabIndex, disabledReason, onClick }: { icon: typeof Star; spin?: boolean; label: string; name: string; tabIndex: number; disabledReason?: string; onClick: () => void }) {
  return (
    <button type="button" tabIndex={tabIndex} title={disabledReason?.trim() || label} aria-label={t('{action}：{name}', { action: label, name })} aria-disabled={disabledReason !== undefined || undefined} onClick={() => { if (disabledReason === undefined) onClick() }} className={ACT}>
      <Icon size={14} aria-hidden className={cx(spin && 'animate-spin motion-reduce:animate-none')} />
    </button>
  )
}

/** Moves the page just far enough to show a row between the head of the table and what stands at the lower edge. */
function keepInView(row: HTMLElement): void {
  const main = row.closest('main')
  if (!main) return
  const area = main.getBoundingClientRect()
  const at = row.getBoundingClientRect()
  const [above, below] = [at.top - (area.top + 44 + 32), at.bottom - (area.bottom - 52)]
  if (above < 0) main.scrollTop += above
  else if (below > 0) main.scrollTop += below
}

/** Under a record that was run again: the new figures in the same columns, so that old and new stand one over the other. */
function NewRow({ rerun, columns, height, onForget, onRetry }: { rerun: Rerun; columns: ColumnId[]; height: number; onForget: () => void; onRetry: () => void }) {
  const { state, newId, text, now } = rerun
  if (state !== 'done' || !now) {
    const waiting = state === 'waiting'
    return (
      <tr data-rerun={rerun.id} data-state={state}>
        <td colSpan={2} className="border-b border-line p-0" style={{ height }} />
        <td colSpan={columns.length - 2} className="border-b border-line pl-2 pr-4 md:pr-6">
          <span role="status" className="flex min-w-0 items-center gap-2 text-fg-2">
            {state === 'running' && <Loader2 size={14} aria-hidden className="shrink-0 animate-spin text-accent motion-reduce:animate-none" />}
            <span className="truncate">{state === 'failed' ? t('没有跑完：{reason}', { reason: text ?? t('服务没有给出原因') }) : waiting ? t('等前面的跑完') : text ?? t('正在开始')}</span>
            {state === 'failed' && <>{rerun.settle ? <Link to={runPath(newId!)} className={buttonClass({ size: 'sm' })}>{t('改设定再跑')}</Link> : <Button size="sm" onClick={onRetry}>{t('重试')}</Button>}<Fold onClick={onForget} /></>}
          </span>
        </td>
      </tr>
    )
  }
  const cells: Partial<Record<ColumnId, ReactNode>> = {
    spark: <Spark values={now.spark} width={72} />,
    method: <Link to={runPath(newId!)} className={cx('inline-flex items-center gap-1.5 rounded-sm font-medium text-accent hover:underline', focusRing)}>{t('重新运行的结果')}</Link>,
    return: <span className="font-medium"><Change value={now.total_return} /></span>,
    excess: <Change value={now.excess} />,
    fall: <Change value={now.max_drawdown} tone={false} />,
    sharpe: <span className="text-fg">{ratioText(now.sharpe)}</span>,
    trades: <span className="text-fg-2">{now.closed_trades ?? NONE}</span>,
    checks: <Verdict trust={now.trust} era="current" />,
    time: <Fold onClick={onForget} />,
  }
  return (
    <tr data-rerun={rerun.id} data-state={state} className="bg-surface-2/50">
      {columns.map((id) => <td key={id} style={{ height }} className={cx(CELL, HEADS[id].right && 'text-right', 'first:pl-4 last:pr-4 md:first:pl-6 md:last:pr-6')}>{cells[id]}</td>)}
    </tr>
  )
}

function Fold({ onClick }: { onClick: () => void }) {
  return <button type="button" title={t('收起')} aria-label={t('收起重新运行的结果')} onClick={onClick} className={cx(ACT, 'ml-auto')}><X size={14} aria-hidden /></button>
}
