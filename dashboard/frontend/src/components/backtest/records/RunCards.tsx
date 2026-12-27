// The records on a phone: a card of three lines each, 88 px high. The tick has the left edge to itself; everything else that can be
// done with a run is behind one button.
import { Fragment } from 'react'
import { Link } from 'react-router-dom'
import { Loader2, MoreHorizontal, Star } from 'lucide-react'
import { Button, Checkbox, IconButton, Popover, Skeleton, buttonClass, cx, numeric } from '@/components/ui'
import { focusRingInset } from '@/components/ui/cx'
import type { HistoryRow3 } from '@/features/backtest/contract'
import { runPath } from '@/features/backtest/model'
import { canRerun, nameOf, namesOf, numbersBeside, spanOf, whenOf } from '@/features/backtest/records'
import { exportUrl } from '@/services/backtest'
import { t, tc } from '@/lib/i18n'
import { Change, Marks, Verdict, ratioText } from './figures'
import { NoteField } from './NoteField'
import type { RowActs, RunsTableProps } from './RunsTable'
import type { Rerun } from './work'

export const CARD = 88
/** What a method and its numbers have for themselves on the narrowest phone, in letters of full width. */
const LINE = 13
/** The new figures under a card. */
export const CARD_MORE = 64

type CardProps = Pick<RunsTableProps, 'acts' | 'today' | 'readOnlyReason'> & { record: HistoryRow3; index: number; chosen: boolean; editing: boolean; busy: boolean }

export function RunCards({ window: view, total, row, chosen, hidden, editing, reruns, acts, today, readOnlyReason }: Omit<RunsTableProps, 'width' | 'height' | 'sort' | 'onSort' | 'active' | 'focused'>) {
  return (
    <ul aria-label={t('回测记录')} data-runs-cards={total} className={cx('bg-surface', numeric)} style={{ paddingTop: view.before, paddingBottom: view.after }}>
      {Array.from({ length: view.last - view.first }, (_, at) => view.first + at).map((index) => {
        const record = row(index)
        if (!record) return <li key={`wait-${index}`} className="border-b border-line px-4 py-4" style={{ height: CARD }}><Skeleton lines={2} /></li>
        if (hidden.has(record.run_id)) return null
        const rerun = reruns[record.run_id]
        return (
          <Fragment key={record.run_id}>
            <Card record={record} index={index} chosen={chosen.has(record.run_id)} editing={editing === record.run_id} busy={rerun?.state === 'running' || rerun?.state === 'waiting'} acts={acts} today={today} readOnlyReason={readOnlyReason} />
            {rerun && <NewCard rerun={rerun} acts={acts} record={record} />}
          </Fragment>
        )
      })}
    </ul>
  )
}

function Card({ record, index, chosen, editing, busy, acts, today, readOnlyReason }: CardProps) {
  const { stock, code, method } = namesOf(record)
  const name = nameOf(record)
  const legacy = record.era === 'legacy'
  const span = spanOf(record)
  const { numbers, whole } = numbersBeside(record, LINE)
  const note = (text: string) => acts.note(record, text)
  return (
    <li data-run={record.run_id} className={cx('relative flex border-b border-line', chosen && 'bg-surface-2')} style={{ height: CARD }}>
      <label className="grid w-11 shrink-0 cursor-pointer place-items-center">
        <Checkbox checked={chosen} aria-label={t('勾选 {name}', { name })} onChange={() => {}} onClick={() => acts.tick(index, record, false)} />
      </label>
      <Link to={runPath(record.run_id)} aria-label={[name, record.params_text].filter(Boolean).join(t('，'))} className={cx('flex min-w-0 flex-1 flex-col justify-center gap-0.5', focusRingInset)}>
        <span className="flex items-baseline justify-between gap-3">
          <span className="flex min-w-0 items-center gap-1.5">
            {Boolean(record.starred) && <Star size={12} aria-label={t('已收藏')} className="shrink-0 fill-current text-accent" />}
            <span className="truncate text-body font-medium text-fg">{stock}</span><span className="shrink-0 text-table text-fg-3">{code}</span>
          </span>
          <span className="shrink-0 text-body font-medium"><Change value={record.total_return} quiet={legacy} /></span>
        </span>
        <span className="flex items-baseline justify-between gap-3 text-table">
          <span title={[method, numbers].filter(Boolean).join(' ')} className="flex min-w-0 gap-1.5 text-fg-2"><span className={cx('truncate', whole ? 'min-w-0' : 'max-w-full shrink-0')}>{method}</span><span className={cx('text-fg-3', whole ? 'shrink-0' : 'min-w-0 truncate')}>{numbers}</span></span>
          <span className="shrink-0 text-fg-3">{tc('records', '比持有')} <Change value={record.excess} quiet={legacy} /></span>
        </span>
        <span className="flex items-center justify-between gap-3 text-caption text-fg-3">
          <span className="flex min-w-0 items-center gap-1.5"><Verdict trust={record.trust} era={record.era} /><Marks row={record} /><span className="truncate">{[span?.text, record.notes].filter(Boolean).join(' · ')}</span></span>
          <span className="shrink-0">{whenOf(record.run_date, today)?.text}</span>
        </span>
      </Link>
      <div className="flex w-11 shrink-0 items-start justify-center pt-1.5">
        <Popover align="end" label={t('更多操作')} className="w-64 p-1" trigger={<IconButton icon={MoreHorizontal} label={t('{action}：{name}', { action: t('更多操作'), name })} size="sm" />}>
          {(close) => (
            <>
              <Item onClick={() => { acts.star(record); close() }} off={readOnlyReason}>{record.starred ? t('取消收藏') : t('收藏')}</Item>
              {editing
                ? <div className="p-1"><NoteField value={record.notes ?? ''} name={name} editing onEditing={(on) => { acts.edit(on ? record.run_id : null); if (!on) close() }} onSave={note} /></div>
                : <Item onClick={() => acts.edit(record.run_id)} off={readOnlyReason}>{record.notes ? t('改备注') : t('写备注')}</Item>}
              <Item onClick={() => { acts.rerun(record); close() }} off={readOnlyReason ?? (busy || !canRerun(record) ? '' : undefined)}>{legacy ? t('用现在的程序重新运行') : t('重新运行')}</Item>
              <a href={exportUrl(record.run_id)} download onClick={close} className={MENU}>{t('导出 CSV')}</a>
              <Item onClick={() => { close(); acts.remove(record) }} off={readOnlyReason}>{t('删除')}</Item>
            </>
          )}
        </Popover>
      </div>
    </li>
  )
}

const MENU = cx('flex h-9 w-full items-center rounded-md px-2 text-left text-body text-fg hover:bg-surface-2 disabled:text-fg-3 coarse:h-11', focusRingInset)
const Item = ({ onClick, off, children }: { onClick: () => void; off?: string; children: string }) => (
  <button type="button" disabled={off !== undefined} title={off || undefined} onClick={onClick} className={MENU}>{children}</button>
)

function NewCard({ rerun, record, acts }: { rerun: Rerun; record: HistoryRow3; acts: RowActs }) {
  const { state, now, newId, text, id } = rerun
  if (state !== 'done' || !now) {
    return (
      <li data-rerun={id} data-state={state} role="status" className="flex items-center gap-2 border-b border-line pl-11 pr-4 text-table text-fg-2" style={{ height: CARD_MORE }}>
        {state === 'running' && <Loader2 size={14} aria-hidden className="shrink-0 animate-spin text-accent motion-reduce:animate-none" />}
        <span className="line-clamp-2 min-w-0 flex-1">{state === 'failed' ? t('没有跑完：{reason}', { reason: text ?? t('服务没有给出原因') }) : state === 'waiting' ? t('等前面的跑完') : text ?? t('正在开始')}</span>
        {state === 'failed' && (rerun.settle ? <Link to={runPath(rerun.newId!)} className={buttonClass({ size: 'sm' })}>{t('改设定再跑')}</Link> : <Button size="sm" onClick={() => acts.rerun(record)}>{t('重试')}</Button>)}
      </li>
    )
  }
  return (
    <li data-rerun={id} data-state={state} className="border-b border-line bg-surface-2/50" style={{ height: CARD_MORE }}>
      <Link to={runPath(newId!)} className={cx('flex h-full flex-col justify-center gap-0.5 pl-11 pr-11 text-table', focusRingInset)}>
        <span className="flex justify-between gap-3"><span className="font-medium text-accent">{t('重新运行的结果')}</span><span className="font-medium"><Change value={now.total_return} /></span></span>
        <span className="flex justify-between gap-3 text-caption text-fg-3">
          <span>{tc('records', '回撤')} <Change value={now.max_drawdown} tone={false} /> · {tc('core', '夏普')} {ratioText(now.sharpe)}</span>
          <span>{tc('records', '比持有')} <Change value={now.excess} /></span>
        </span>
      </Link>
    </li>
  )
}
