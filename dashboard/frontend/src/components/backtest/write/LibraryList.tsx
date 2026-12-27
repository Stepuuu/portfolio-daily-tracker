// The strategies one has and the templates to begin with. A click opens; a template is a copy at once, with its name free, and leaves nothing behind
// when nothing was changed. What else can be done with a strategy is behind the three dots of its row.
import { useState } from 'react'
import { AlertTriangle, Code2, ListTree, MoreHorizontal, Plus } from 'lucide-react'
import { Button, IconButton, Popover, cx, numeric } from '@/components/ui'
import { focusRingInset } from '@/components/ui/cx'
import { toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { codeOf } from '@/features/backtest/bars3'
import type { LibraryItem } from '@/features/backtest/contract'
import { PERIODS3 } from '@/features/backtest/form3'
import { EMPTY_WORDS } from '@/features/backtest/words3'
import { t, tc } from '@/lib/i18n'
import { changeText } from '../shared/chartWords'
import { isDirty, isNew, nameOf, type Work } from './drafts'
import { NameField } from './WriteBar'
import type { Writer } from './useWriter'

/** The last good result of a strategy: a return says nothing without its stock and its days. */
export interface LastResult { stock: string; period: string | null; total_return: number }
interface Row { id: string; name: string; kind: 'rule' | 'code'; unsaved: boolean; problem: string | null; last: LastResult | null }

/** That of the records. */
function storedResult({ last_run: run }: LibraryItem): LastResult | null {
  if (!run || run.total_return === null) return null
  return { stock: run.name ?? codeOf(run.ticker), period: PERIODS3.find(({ value }) => value === run.period)?.label ?? null, total_return: run.total_return }
}

export interface LibraryListProps {
  writer: Writer
  /** The last good result of a strategy that was tried here. */
  lastOf: (id: string) => LastResult | null
  /** After something was opened: the menu closes. */
  onDone?: () => void
  onVersions: (id: string) => void
}

const HEAD = 'flex h-9 items-center justify-between gap-2 pl-4 pr-2 text-caption font-medium text-fg-3'
const MENU = cx('flex h-8 w-full items-center rounded-md px-2 text-left text-table text-fg hover:bg-surface-2 disabled:text-fg-3 coarse:h-11', focusRingInset)

export function LibraryList({ writer, lastOf, onDone, onVersions }: LibraryListProps) {
  const { own, works, work, templates, open, openTemplate, startNew, codeAllowed, codeReason, library } = writer
  const fresh = Object.values(works).filter((item) => isNew(item) && (item.touched || item.id === work?.id) && !(item.template && !item.touched)).sort((a, b) => b.changed_at - a.changed_at)
  const rows: Row[] = [
    ...fresh.map((item: Work): Row => ({ id: item.id, name: nameOf(item), kind: item.kind, unsaved: true, problem: null, last: lastOf(item.id) })),
    ...own.map((item): Row => {
      const mine = works[item.id]
      return { id: item.id, name: mine ? nameOf(mine) : item.name, kind: item.kind === 'rule' ? 'rule' : 'code', unsaved: Boolean(mine && isDirty(mine)), problem: item.problem?.message ?? null, last: lastOf(item.id) ?? (mine && isDirty(mine) ? null : storedResult(item)) }
    }),
  ]
  const looking = work && isNew(work) && !work.touched ? work.template : null
  return (
    <nav aria-label={t('策略列表')} className="flex min-w-0 flex-col pb-3 text-table">
      <div className={HEAD}>
        <h2>{t('我的策略')}</h2>
        <Popover align="end" label={t('新建')} className="w-60 p-1" trigger={<Button size="sm" variant="ghost" icon={Plus}>{t('新建')}</Button>}>
          {(close) => (
            <>
              <button type="button" className={cx(MENU, 'h-auto flex-col items-start py-1.5')} onClick={() => { close(); startNew('rule'); onDone?.() }}>
                <span className="font-medium">{t('用规则')}</span><span className="text-caption text-fg-3">{t('选条件、填数字，不用写代码')}</span>
              </button>
              <button type="button" disabled={!codeAllowed} title={codeAllowed ? undefined : codeReason ?? undefined} className={cx(MENU, 'h-auto flex-col items-start py-1.5')} onClick={() => { close(); startNew('code'); onDone?.() }}>
                <span className="font-medium">{t('用代码')}</span><span className="text-caption text-fg-3">{codeAllowed ? t('写 Python，什么条件都能写') : t('这台机器上没有开')}</span>
              </button>
            </>
          )}
        </Popover>
      </div>
      {library && rows.length === 0 && <p className="px-4 pb-2 text-fg-3">{EMPTY_WORDS.write}</p>}
      <ul>
        {rows.map((row) => <OwnRow key={row.id} row={row} current={row.id === work?.id} writer={writer} onOpen={() => { open(row.id); onDone?.() }} onVersions={() => onVersions(row.id)} />)}
      </ul>
      {templates.length > 0 && (
        <>
          <div className={cx(HEAD, 'mt-2')}><h2>{t('模板')}</h2></div>
          <ul>
            {templates.map((item) => {
              const current = item.id === looking
              const closed = item.rule === null && !codeAllowed
              return (
                <li key={item.id}>
                  <button
                    type="button" data-template={item.id} aria-current={current || undefined} title={item.text} onClick={() => { openTemplate(item.id); onDone?.() }}
                    className={cx('flex min-h-[2.75rem] w-full min-w-0 flex-col justify-center py-1 pl-4 pr-3 text-left hover:bg-surface-2', current && 'bg-fg/[.08] hover:bg-fg/[.08]', focusRingInset)}
                  >
                    <span className={cx('truncate font-medium', closed ? 'text-fg-2' : 'text-fg')}>{item.name}</span>
                    <span className="line-clamp-2 text-caption text-fg-3">{item.text}</span>
                  </button>
                </li>
              )
            })}
          </ul>
        </>
      )}
    </nav>
  )
}

function OwnRow({ row, current, writer, onOpen, onVersions }: { row: Row; current: boolean; writer: Writer; onOpen: () => void; onVersions: () => void }) {
  const { rename, copy, remove, readOnlyReason, codeAllowed } = writer
  const [naming, setNaming] = useState(false)
  const Icon = row.kind === 'rule' ? ListTree : Code2
  const canName = !readOnlyReason && (row.kind === 'rule' || codeAllowed)
  const gain = row.last && changeText(row.last.total_return)
  if (naming) return <li className="px-3 py-0.5"><NameField name={row.name} className="w-full" onDone={(name) => { setNaming(false); if (name !== null) void rename(row.id, name) }} /></li>
  return (
    <li className={cx('group/own relative flex min-h-8 items-center hover:bg-surface-2 coarse:min-h-11', current && 'bg-fg/[.08] hover:bg-fg/[.08]')}>
      <button
        type="button" data-strategy={row.id} aria-current={current || undefined} title={row.problem ? t('{name}。不能运行：{problem}', { name: row.name, problem: row.problem }) : row.name} onClick={onOpen} onDoubleClick={() => canName && setNaming(true)}
        className={cx('flex min-w-0 flex-1 flex-col justify-center self-stretch py-1 pl-4 pr-3 text-left', focusRingInset)}
      >
        <span className="flex min-w-0 items-center gap-1.5">
          <Icon size={13} aria-hidden className="shrink-0 text-fg-3" />
          <span className={cx('truncate', current ? 'font-medium text-fg' : 'text-fg')}>{row.name}</span>
          <span className="sr-only">{row.kind === 'rule' ? t('，规则') : t('，代码')}</span>
          {row.unsaved && <span title={t('有没保存的改动')} className="h-1.5 w-1.5 shrink-0 rounded-full bg-accent"><span className="sr-only">{t('，有没保存的改动')}</span></span>}
          {row.problem && <AlertTriangle size={13} aria-hidden className="shrink-0 text-warn" />}
        </span>
        {row.last && gain && (
          <span className={cx('flex min-w-0 items-baseline gap-2 pl-[19px] text-caption text-fg-3', numeric)}>
            <span className="truncate">{[row.last.stock, row.last.period].filter(Boolean).join(' · ')}</span>
            <span className={cx('ml-auto shrink-0', pnlTextClass(toneOf(gain)))}>{gain}</span>
          </span>
        )}
      </button>
      <span className="absolute right-1 top-0.5 rounded-md bg-surface opacity-0 focus-within:opacity-100 group-hover/own:opacity-100 has-[[aria-expanded=true]]:opacity-100 coarse:static coarse:bg-transparent coarse:opacity-100">
        <Popover align="end" label={row.name} className="p-1" trigger={<IconButton icon={MoreHorizontal} size="sm" label={t('{name}：更多操作', { name: row.name })} tipAlign="end" className="h-6 w-6 text-fg-2" />}>
          {(close) => (
            <>
              <button type="button" className={MENU} disabled={!canName} onClick={() => { close(); setNaming(true) }}>{t('改名')}</button>
              <button type="button" className={MENU} onClick={() => { close(); void copy(row.id) }}>{t('复制一份')}</button>
              {!row.id.startsWith('new:') && <button type="button" className={MENU} onClick={() => { close(); onVersions() }}>{t('以前的版本')}</button>}
              <button type="button" className={MENU} disabled={Boolean(readOnlyReason) && !row.id.startsWith('new:')} onClick={() => { close(); remove(row.id) }}>{tc('verb', '删除')}</button>
            </>
          )}
        </Popover>
      </span>
    </li>
  )
}
