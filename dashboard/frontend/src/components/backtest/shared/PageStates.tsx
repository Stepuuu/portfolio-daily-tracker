// What stands in the place of a chart or a list while there is nothing to show: always what is missing, why, and what to do next.
import type { ReactNode } from 'react'
import { Download, type LucideIcon } from 'lucide-react'
import { Button, EmptyState, InlineAlert, cx, numeric } from '@/components/ui'
import { spaced } from '@/features/backtest/bars3'
import { EMPTY_WORDS, type EmptyId } from '@/features/backtest/words3'
import type { RunResult3, UpdateJob } from '@/features/backtest/contract'
import type { ApiRefusal } from '@/services/backtest'
import { t } from '@/lib/i18n'

/** The frame of the chart, 380 px high, so that nothing jumps when the chart comes. */
export function ChartPlace({ children, className, short = false }: { children: ReactNode; className?: string; short?: boolean }) {
  return (
    <div data-no-chart="" className={cx('grid min-w-0 place-items-center rounded-lg border border-line bg-surface px-4 text-center', short ? 'h-[220px]' : 'h-[380px] max-sm:h-[220px]', className)}>
      <div className="max-w-md">{children}</div>
    </div>
  )
}

/** One of the sentences of words3.ts, with its next step. */
export function EmptyPlace({ id, action, icon, inline }: { id: EmptyId; action?: ReactNode; icon?: LucideIcon; inline?: boolean }) {
  return <EmptyState inline={inline} icon={icon} title={EMPTY_WORDS[id]} action={action} />
}

export interface NoBarsProps {
  name: string
  onRun?: () => void
  onDownload?: () => void
  /** Downloading: what the service says about it. */
  job?: UpdateJob | null
  onCancel?: () => void
  /** Something is there, but not what a run needs: the service's sentence about it. */
  note?: string | null
  readOnlyReason?: string
}

/** A stock without stored bars, and the same frame while they are downloaded. */
export function NoBars({ name: plain, onRun, onDownload, job, onCancel, note, readOnlyReason }: NoBarsProps) {
  const name = spaced(plain)
  const item = job?.items[0]
  if (job && job.status === 'running') {
    return (
      <ChartPlace>
        <p role="status" className={cx('text-body text-fg', numeric)}>{t('正在下载{name}的行情…', { name })}</p>
        <p className={cx('mt-1 text-table text-fg-3', numeric)}>{item?.message ?? t('第一次大约 5 到 20 秒，以后只补新的几天。')}</p>
        {onCancel && <Button size="sm" className="mt-4" onClick={onCancel}>{t('取消')}</Button>}
      </ChartPlace>
    )
  }
  return (
    <ChartPlace>
      <Download size={20} aria-hidden className="mx-auto mb-2 text-fg-3" />
      <p className="text-body font-medium text-fg">{note ?? t('还没有{name}的行情。', { name })}</p>
      <p className="mt-1 text-table text-fg-3">{t('运行时会自动下载，大约 5 到 20 秒。')}</p>
      {item?.status === 'failed' && <p role="alert" className="mt-2 text-table text-warn">{item.message ?? t('没有下载成功。')}</p>}
      <div className="mt-4 flex flex-wrap justify-center gap-2">
        {onRun && <Button variant="primary" onClick={onRun}>{t('运行')}</Button>}
        {onDownload && <Button onClick={onDownload} disabledReason={readOnlyReason}>{t('只下载行情')}</Button>}
      </div>
    </ChartPlace>
  )
}

/** Something could not be read: what the service said, and asking again. What was on screen stays. */
export function Unreachable({ error, what, onRetry }: { error: ApiRefusal; what: string; onRetry: () => void }) {
  return <InlineAlert tone="warn" title={what} action={<Button size="sm" onClick={onRetry}>{t('重试')}</Button>}>{error.message}</InlineAlert>
}

/** A line across the top of a result that must not be read like the others. */
export function ResultNotice({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return <InlineAlert tone="warn" title={title} action={action}>{children}</InlineAlert>
}

/** A record made on the vendor's adjusted prices, before the checks existed. */
export function LegacyNotice({ onRerun, busy, readOnlyReason }: { onRerun: () => void; busy?: boolean; readOnlyReason?: string }) {
  return (
    <ResultNotice title={t('旧算法，收益不可靠')} action={<Button size="sm" loading={busy} disabledReason={readOnlyReason} tipAlign="end" onClick={onRerun}>{t('用现在的程序重新运行')}</Button>}>
      {t('这次回测用的是数据商调整过的价格，也没有做过现在的检查。没有记下来的部分不显示。')}
    </ResultNotice>
  )
}

/** The bars were downloaded again since: the figures are those of then. */
export function DataChangedNotice({ days, onRerun, onDays, busy }: { days: number | null; onRerun: () => void; onDays?: () => void; busy?: boolean }) {
  return (
    <ResultNotice
      title={days === null ? t('行情更新过，和当时不一样') : t('行情更新过，有 {count} 天和当时不一样', { count: days })}
      action={<>{onDays && <Button size="sm" variant="ghost" onClick={onDays}>{t('看哪几天')}</Button>}<Button size="sm" loading={busy} onClick={onRerun}>{t('重新运行')}</Button></>}
    >
      {t('下面仍是当时的数字。')}
    </ResultNotice>
  )
}

/** A run that never bought: on how many days each condition was true, or where to look when that is not known. */
export function NoTradesNote({ conditions, unfilled, onChange }: Pick<RunResult3, 'conditions'> & { unfilled: number; onChange?: () => void }) {
  return (
    <section aria-label={t('为什么没有交易')} className="flex min-w-0 flex-col gap-2 rounded-lg border border-line bg-surface px-4 py-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-body font-medium text-fg">{t('一次都没有买入')}</p>
        {onChange && <Button size="sm" onClick={onChange}>{t('改条件')}</Button>}
      </div>
      {conditions.length > 0 ? (
        <table className={cx('w-full max-w-xl text-table', numeric)}>
          <caption className="pb-1 text-left text-table text-fg-3">{t('这段时间里，每个条件各有几天成立：')}</caption>
          <tbody>
            {[...conditions].sort((a, b) => a.true_days - b.true_days).map(({ label, true_days, days }) => (
              <tr key={label} className="h-7 border-t border-line">
                <th scope="row" className="pr-4 text-left font-normal text-fg-2">{label}</th>
                <td className={cx('whitespace-nowrap text-right', true_days === 0 ? 'font-medium text-warn' : 'text-fg')}>{t('{count} 天', { count: true_days })}</td>
                <td className="w-28 whitespace-nowrap pl-3 text-right text-fg-3">{t('共 {count} 天', { count: days })}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="text-table text-fg-2">
          {unfilled > 0 ? t('策略下过 {count} 个委托，都没有成交，原因在“交易”里。', { count: unfilled }) : t('策略没有下过买入委托。可以换一段时间，或在策略里写日志，看看条件差在哪里。')}
        </p>
      )}
    </section>
  )
}

/** It should have gone into the records and could not: the service says why, and it can be tried once more while the result is still there. */
export function NotKeptNotice({ title = t('这次结果没有存进记录'), text, busy, onKeep, readOnlyReason }: { title?: string; text: string; busy?: boolean; onKeep?: () => void; readOnlyReason?: string }) {
  return <ResultNotice title={title} action={onKeep && <Button size="sm" loading={busy} disabledReason={readOnlyReason} tipAlign="end" onClick={onKeep}>{t('再存一次')}</Button>}>{text}</ResultNotice>
}

/** A run that was only tried: it is there until the program ends. */
export function OnlyTriedNote({ busy, onKeep, readOnlyReason }: { busy?: boolean; onKeep: () => void; readOnlyReason?: string }) {
  return (
    <p data-only-tried="" className="flex flex-wrap items-center gap-x-2 text-table text-fg-3">
      {t('这次只是试跑，没有存进记录，程序重启后就没有了。')}
      <Button size="sm" variant="ghost" loading={busy} disabledReason={readOnlyReason} tipAlign="start" onClick={onKeep}>{t('存进记录')}</Button>
    </p>
  )
}

/** Own code is switched off on this machine: why, and the setting that switches it on. */
export function SwitchOffNote({ reason, onCopy }: { reason: string; onCopy?: () => void }) {
  return (
    <InlineAlert title={t('这台机器上没有开自己写的代码')} action={onCopy && <Button size="sm" onClick={onCopy}>{t('复制设置')}</Button>}>
      <p>{reason}</p>
      <p>{t('用规则搭的策略不受影响，照常能改、能运行。')}</p>
    </InlineAlert>
  )
}
