// How far an update is, and what it brought: one line under the bar, the same on the list and on a stock. It can be stopped; what is being read is
// finished then. A stock that could not be updated is named with the reason, and only those that are missing are tried again.
import { X } from 'lucide-react'
import { Button, IconButton, cx, numeric } from '@/components/ui'
import type { UpdateJob } from '@/features/backtest/contract'
import { spaced, codeOf } from '@/features/backtest/bars3'
import { fmtQty } from '@/lib/format'
import { language, t } from '@/lib/i18n'
import { StatusIcon } from '../shared/TrustPanel'
import { leftOut, useUpdates } from './updates'

/** Between two sentences: Chinese ones follow each other without a space. */
const between = (): string => (language() === 'en' ? ' ' : '')

export interface UpdateStripProps {
  job: UpdateJob | null
  names: Map<string, string>
  readOnlyReason?: string
}

export function UpdateStrip({ job, names, readOnlyReason }: UpdateStripProps) {
  const { starting, stopping, problem, start, stop, dismiss } = useUpdates()
  const nameOf = (ticker: string) => names.get(ticker) ?? codeOf(ticker)
  if (problem) {
    return (
      <Strip>
        <StatusIcon status="warn" /><p role="alert" className="min-w-0 flex-1">{t('没有更新：{problem}', { problem })}</p>
        <IconButton icon={X} size="sm" label={t('收起')} tipAlign="end" onClick={dismiss} />
      </Strip>
    )
  }
  if (!job && !starting) return null
  if (!job || job.status === 'running') {
    const now = job?.items.find(({ status }) => status === 'running')
    const [done, total] = [job?.done ?? 0, job?.total ?? 0]
    const ending = job !== null && (stopping || leftOut(job).length > 0)
    const waiting = job?.items.some(({ status }) => status === 'waiting') ?? false
    return (
      <Strip>
        <StatusIcon status="running" />
        <p role="status" className="min-w-0 flex-1 truncate">
          {ending ? t('正在停下，读到一半的先读完') : total > 1 ? t('正在更新 {done} / {total}', { done, total }) : t('正在下载')}
          {now && <span className="text-fg-2"> · {nameOf(now.ticker)}{now.message ? ` · ${now.message}` : ''}</span>}
        </p>
        {total > 1 && (
          <span role="progressbar" aria-label={t('更新的进度')} aria-valuemin={0} aria-valuemax={total} aria-valuenow={done} className="h-1.5 w-40 shrink-0 overflow-hidden rounded-full bg-fg/[.08] max-sm:w-16">
            <span className="block h-full rounded-full bg-accent transition-[width] duration-300" style={{ width: `${(100 * done) / total}%` }} />
          </span>
        )}
        {(waiting || ending) && <Button size="sm" disabled={ending} onClick={() => void stop()}>{t('停止')}</Button>}
      </Strip>
    )
  }
  const failed = job.items.filter(({ status }) => status === 'failed')
  const good = job.items.filter(({ status }) => status === 'done')
  const left = leftOut(job)
  const added = good.reduce((sum, item) => sum + item.added, 0)
  // Nothing was downloaded, and the service says why (he keeps his own prices).
  const reason = good.length === 1 && !added ? good[0].message : null
  const said = reason ? reason : good.length === 1 && job.total === 1 ? (added ? t('{name}新存了 {days} 天，到 {last}。', { name: spaced(nameOf(good[0].ticker)), days: fmtQty(added), last: good[0].last }) : t('{name}已经是最新的，到 {last}。', { name: spaced(nameOf(good[0].ticker)), last: good[0].last }))
    : !good.length ? null : added ? t('更新了 {count} 只，一共新存了 {days} 天。', { count: good.length, days: fmtQty(added) }) : t('更新了 {count} 只，都已经是最新的。', { count: good.length })
  const again = [...failed.map(({ ticker }) => ticker), ...left]
  return (
    <Strip>
      <StatusIcon status={failed.length ? 'warn' : left.length ? 'skipped' : 'ok'} />
      <div role="status" className="min-w-0 flex-1">
        {said}
        {left.length > 0 && <span>{said ? between() : ''}{t('停下了，还有 {count} 只没有更新。', { count: left.length })}</span>}
        {failed.length > 0 && <span className="text-fg-2">{said || left.length ? between() : ''}{t('没有成功：{list}', { list: failed.map((item) => t('{name}（{reason}）', { name: nameOf(item.ticker), reason: (item.message ?? t('没有说原因')).replace(/[。.]$/, '') })).join(t('；')) })}</span>}
      </div>
      {again.length > 0 && <Button size="sm" disabledReason={readOnlyReason} onClick={() => void start(again)}>{failed.length ? t('再试一次') : t('接着更新')}</Button>}
      <IconButton icon={X} size="sm" label={t('收起')} tipAlign="end" onClick={dismiss} />
    </Strip>
  )
}

export const Strip = ({ children }: { children: React.ReactNode }) => (
  <div data-update="" className={cx('flex min-h-9 min-w-0 items-center gap-2 rounded-md bg-surface px-3 py-1 text-table text-fg shadow-[inset_0_0_0_1px_rgb(var(--border))]', numeric)}>{children}</div>
)
