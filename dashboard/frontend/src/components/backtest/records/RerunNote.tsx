// The line over the list: how many records are of the old method, and running them again with the present program, one after another.
// Each new result appears under the record it came from, in the same columns; this line says how far the round is.
import type { ReactNode } from 'react'
import { AlertTriangle, Check, Loader2 } from 'lucide-react'
import { Button, cx, numeric } from '@/components/ui'
import { t } from '@/lib/i18n'
import { LEGACY_WHY } from './figures'
import { roundOf, type Rerun } from './work'

function Strip({ tone, icon, children, actions }: { tone: 'warn' | 'plain'; icon: ReactNode; children: ReactNode; actions?: ReactNode }) {
  return (
    <div role="status" data-rerun-note="" className={cx('-mx-4 border-b border-line bg-surface md:-mx-6', numeric)}>
      <div className={cx('flex min-h-9 flex-wrap items-center gap-x-2 gap-y-1 px-4 py-1 text-table text-fg md:px-6', tone === 'warn' && 'bg-warn/10')}>
        <span className="shrink-0">{icon}</span>
        <span className="min-w-0 flex-1">{children}</span>
        <span className="flex shrink-0 flex-wrap items-center gap-2 max-sm:w-full">{actions}</span>
      </div>
    </div>
  )
}

export interface RerunNoteProps {
  /** Records of the old method; null: not known. */
  legacy: number | null
  /** Only they are listed. */
  only: boolean
  onOnly: (only: boolean) => void
  onAll: () => void
  /** The list of what to run is being read. */
  preparing: boolean
  round: Rerun[]
  stopping: boolean
  onStop: () => void
  onDone: (ids: string[]) => void
  /** Runs those again that ended without a result. */
  onRetry: () => void
  /** Deletes the old records whose new result is there. */
  onDeleteOld: (runs: Rerun[]) => void
  readOnlyReason?: string
}

export function RerunNote({ legacy, only, onOnly, onAll, preparing, round, stopping, onStop, onDone, onRetry, onDeleteOld, readOnlyReason }: RerunNoteProps) {
  const { total, done, failed, open, current, list } = roundOf({ round: round.map(({ id }) => id), reruns: Object.fromEntries(round.map((item) => [item.id, item])) })
  if (open > 0) {
    return (
      <Strip tone="plain" icon={<Loader2 size={14} aria-hidden className="animate-spin text-accent motion-reduce:animate-none" />} actions={total > 1 && <Button size="sm" disabled={stopping} onClick={onStop}>{stopping ? t('跑完这一个就停') : t('停止')}</Button>}>
        {total > 1 ? t('正在重新运行第 {at} 个，共 {total} 个：{title}', { at: Math.min(total, done + failed + 1), total, title: current?.title ?? '' }) : t('正在重新运行：{title}', { title: current?.title ?? list[0]?.title ?? '' })}
      </Strip>
    )
  }
  const finished = list.filter(({ state }) => state === 'done')
  if (total > 1) {
    return (
      <Strip
        tone="plain" icon={failed ? <AlertTriangle size={14} aria-hidden className="text-warn" /> : <Check size={14} aria-hidden className="text-fg-2" />}
        actions={(
          <>
            {list.some(({ state, settle }) => state === 'failed' && !settle) && !readOnlyReason && <Button size="sm" onClick={onRetry}>{t('没跑完的再试一次')}</Button>}
            {finished.length > 0 && !readOnlyReason && <Button size="sm" onClick={() => onDeleteOld(finished)}>{t('删掉旧的 {count} 条', { count: finished.length })}</Button>}
            <Button size="sm" variant="ghost" onClick={() => onDone(list.map(({ id }) => id))}>{t('收起')}</Button>
          </>
        )}
      >
        {failed === total ? t('{count} 个都没有跑完，原因在每条旧记录下面。', { count: total }) : failed > 0 ? t('重新运行了 {done} 个，{failed} 个没有跑完。新的数字在每条旧记录下面。', { done, failed }) : t('重新运行了 {done} 个。新的数字在每条旧记录下面。', { done })}
      </Strip>
    )
  }
  if (!legacy) return null
  return (
    <Strip
      tone="warn" icon={<AlertTriangle size={14} aria-hidden className="text-warn" />}
      actions={(
        <>
          <Button size="sm" variant="ghost" onClick={() => onOnly(!only)}>{only ? t('回到全部记录') : t('只看这些')}</Button>
          <Button size="sm" loading={preparing} disabledReason={readOnlyReason} tipAlign="end" onClick={onAll}>{legacy > 1 ? t('全部用现在的程序重新运行') : t('用现在的程序重新运行')}</Button>
        </>
      )}
    >
      <span className="font-medium">{t('{count} 条记录是旧算法', { count: legacy })}</span>{t('：')}{LEGACY_WHY}
    </Strip>
  )
}
