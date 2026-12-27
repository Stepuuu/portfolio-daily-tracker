// The method of a search (one), or the methods of a comparison (several to tick).
import { ChevronDown } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Button, Checkbox, Popover, cx, focusRing } from '@/components/ui'
import type { LibraryItem } from '@/features/backtest/contract'
import { MAX_METHODS, comparable } from '@/features/backtest/methods3'
import { searchable, tryable } from '@/features/backtest/search3'
import { t } from '@/lib/i18n'
import { MethodList } from '../shared/RunFields'
import { CHIP, WRONG } from './look'

interface Shared { library: LibraryItem[]; problem: string | null; onRetry: () => void; wrong: boolean }

function Unread({ problem, onRetry }: Pick<Shared, 'problem' | 'onRetry'>) {
  return <p className="p-2 text-table text-fg-2">{problem} <Button size="sm" onClick={onRetry} className="ml-2">{t('重试')}</Button></p>
}

export function MethodPick({ library, problem, onRetry, wrong, chosen, onChoose }: Shared & { chosen: LibraryItem | null; onChoose: (item: LibraryItem) => void }) {
  // A method without a number, or one that buys on a day of its own, has nothing to search.
  const usable = library.filter((item) => item.problem || (searchable(item) && tryable(item).length > 0))
  return (
    <Popover
      label={t('选一个方法')} className="w-[min(22rem,calc(100vw-16px))] p-2"
      trigger={(
        <button type="button" data-chip="method" className={cx(CHIP, wrong && WRONG, focusRing)}>
          <span className="truncate font-medium">{chosen?.name ?? t('选一个方法')}</span><ChevronDown size={13} aria-hidden className="shrink-0 text-fg-3" />
        </button>
      )}
    >
      {(close) => (
        <>
          {problem ? <Unread {...{ problem, onRetry }} />
            : <MethodList library={usable} chosen={chosen?.id ?? null} onChoose={(item) => { onChoose(item); close() }} className="max-h-[min(440px,60vh)] overflow-auto" />}
          <Link to="/backtest/write" className={cx('mt-1 flex h-8 items-center rounded-md px-2 text-table text-accent hover:bg-surface-2', focusRing)}>{t('写自己的策略')}</Link>
        </>
      )}
    </Popover>
  )
}

export function MethodsPick({ library, problem, onRetry, wrong, chosen, onChange }: Shared & { chosen: string[]; onChange: (ids: string[]) => void }) {
  const names = chosen.map((id) => library.find((item) => item.id === id)?.name ?? id)
  return (
    <Popover
      label={t('选几个方法')} className="w-[min(22rem,calc(100vw-16px))] p-2"
      trigger={(
        <button type="button" data-chip="methods" title={names.join(t('、'))} className={cx(CHIP, 'max-w-[20rem]', wrong && WRONG, focusRing)}>
          <span className="truncate font-medium">{names.length === 0 ? t('选几个方法') : names.length <= 3 ? names.join(t('、')) : t('{name} 等 {count} 种', { name: names[0], count: names.length })}</span>
          <ChevronDown size={13} aria-hidden className="shrink-0 text-fg-3" />
        </button>
      )}
    >
      {problem ? <Unread {...{ problem, onRetry }} /> : <MethodChecks {...{ library, chosen, onChange }} className="max-h-[min(440px,60vh)] overflow-auto" />}
      <p className="px-2 pb-1 pt-2 text-caption text-fg-3">{DEFAULTS}</p>
    </Popover>
  )
}

export const DEFAULTS = t('都用默认的参数。一直持有总在里面，不用选。')

/** The methods to tick: in the popover of the bar, and on the page before anything has been compared. */
export function MethodChecks({ library, chosen, onChange, whole = false, className }: Pick<Shared, 'library'> & { chosen: string[]; onChange: (ids: string[]) => void; whole?: boolean; className?: string }) {
  const full = chosen.length >= MAX_METHODS
  return (
    <ul className={className}>
      {comparable(library).map((item) => (
        <li key={item.id} className={cx('min-w-0 rounded-md px-2 py-1 hover:bg-surface-2', whole && 'break-inside-avoid')}>
          <Checkbox
            checked={chosen.includes(item.id)} disabled={item.problem !== null || (full && !chosen.includes(item.id))}
            onChange={() => onChange(chosen.includes(item.id) ? chosen.filter((id) => id !== item.id) : [...chosen, item.id])}
            label={<span className="block truncate text-table font-medium">{item.name}</span>}
            description={<span title={item.summary} className={cx('block text-caption', whole ? 'line-clamp-2' : 'truncate', item.problem && 'text-warn')}>{item.problem ? t('不能运行：{problem}', { problem: item.problem.message }) : item.summary}</span>}
          />
        </li>
      ))}
    </ul>
  )
}
