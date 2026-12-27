// At the lower edge while runs are ticked: which they are, and what can be done with them. The ticks stay while one looks for the next.
import { Link } from 'react-router-dom'
import { GitCompareArrows, Trash2, X } from 'lucide-react'
import { Button, buttonClass, cx, focusRing } from '@/components/ui'
import { comparePath } from '@/features/backtest/model'
import { MOST } from '@/features/backtest/records'
import { t } from '@/lib/i18n'
import { useSpace } from '../shared/space'
import { clearChosen, toggleChosen, type Chosen } from './work'

/** Why these cannot be compared; null: they can. */
export const notComparable = (count: number): string | null =>
  (count < 2 ? t('再勾一次就能对比') : count > MOST ? t('一次最多对比 {most} 次回测', { most: MOST }) : null)

export function SelectBar({ chosen, onDelete, readOnlyReason }: { chosen: Chosen[]; onDelete: (runs: Chosen[]) => void; readOnlyReason?: string }) {
  const space = useSpace()
  if (!chosen.length) return null
  const why = notComparable(chosen.length)
  const label = t('对比 {count} 次', { count: chosen.length })
  return (
    <div role="region" aria-label={t('勾选的记录')} data-select-bar="" className="sticky bottom-0 z-20 -mx-4 flex h-12 min-w-0 items-center gap-2 border-t border-line bg-surface px-4 shadow-overlay md:-mx-6 md:px-6">
      <span className="shrink-0 whitespace-nowrap text-table text-fg-2">{t('勾选了 {count} 条', { count: chosen.length })}</span>
      <ul className={cx('relative flex min-w-0 flex-1 items-center gap-1.5 overflow-x-auto [mask-image:linear-gradient(to_right,#000_calc(100%-24px),transparent)] [scrollbar-width:none]', space === 'phone' && 'invisible')}>
        {chosen.map((run) => (
          <li key={run.id} className="inline-flex h-7 max-w-64 shrink-0 items-center gap-1 rounded-md bg-surface-2 pl-2 pr-0.5 text-table text-fg shadow-[inset_0_0_0_1px_rgb(var(--border))]">
            <span className="truncate">{run.title}</span>
            <button type="button" aria-label={t('不要 {name}', { name: run.title })} onClick={() => toggleChosen(run)} className={cx('grid h-6 w-6 shrink-0 place-items-center rounded text-fg-3 hover:text-fg', focusRing)}><X size={13} aria-hidden /></button>
          </li>
        ))}
      </ul>
      {space !== 'phone' && why && <span className="shrink-0 whitespace-nowrap text-table text-fg-3">{why}</span>}
      {!readOnlyReason && <Button size="sm" variant="ghost" icon={Trash2} aria-label={t('删除勾选的 {count} 条', { count: chosen.length })} onClick={() => onDelete(chosen)}>{space === 'phone' ? null : t('删除')}</Button>}
      <Button size="sm" variant="ghost" onClick={clearChosen}>{t('取消勾选')}</Button>
      {why
        ? <Button size="sm" variant="primary" icon={GitCompareArrows} disabledReason={why} tipAlign="end">{label}</Button>
        : <Link to={comparePath(chosen.map(({ id }) => id))} className={buttonClass({ variant: 'primary', size: 'sm' })}><GitCompareArrows size={14} aria-hidden />{label}</Link>}
    </div>
  )
}
