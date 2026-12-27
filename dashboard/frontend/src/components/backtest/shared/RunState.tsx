// A run that is not a result yet, or never became one. While it is made, the last finished result stays below, dimmed, and one line says
// how far it is; when it fails, that place says why, where, and what to do.
import { useEffect, useState, type ReactNode } from 'react'
import { Loader2 } from 'lucide-react'
import { Button, InlineAlert, Skeleton, cx, numeric } from '@/components/ui'
import type { Note, RunResult3, RunSnapshot3 } from '@/features/backtest/contract'
import { codeOf, sameStock } from '@/features/backtest/bars3'
import { useDraft } from '@/features/backtest/draft'
import { askedKey, leadsBack } from '@/features/backtest/run3'
import { fmtPct } from '@/lib/format'
import { t } from '@/lib/i18n'
import { ChartPlace, Unreachable } from './PageStates'
import { ProblemNote } from './ProblemNote'
import type { Run3 } from './useRun3'

/** Whole seconds since this appeared, or since `of` changed (another run). */
function useSeconds(of?: string): number {
  const [seconds, setSeconds] = useState(0)
  useEffect(() => {
    setSeconds(0)
    const timer = window.setInterval(() => setSeconds((count) => count + 1), 1000)
    return () => window.clearInterval(timer)
  }, [of])
  return seconds
}

/** "正在模拟交易 40%": what the service says it is doing, and how far it is. */
export function stageText({ status, stage_text, stage_label, progress }: Pick<RunSnapshot3, 'status' | 'stage_text' | 'stage_label' | 'progress'>): string {
  if (status === 'queued') return t('在排队，前面还有别的回测')
  const share = progress ? fmtPct(progress, { ratio: true, digits: 0 }) : null // exact-ok: how far a run is
  return [stage_text ?? stage_label ?? t('正在回测'), share].filter(Boolean).join(' ')
}

/**
 * How far a run is. As a line it goes into the bar (RunBar), whose lower edge its hair of progress follows, so the page under it does
 * not move; `framed`: in the place of the chart, for a first run.
 */
export function RunLine({ snapshot, framed = false, onStop }: { snapshot: RunSnapshot3 | null; framed?: boolean; onStop?: () => void }) {
  const seconds = useSeconds(snapshot?.run_id)
  const said = (
    <span className={cx('inline-flex items-center gap-2 text-table text-fg', numeric)}>
      <Loader2 size={14} aria-hidden className="shrink-0 animate-spin text-accent motion-reduce:animate-none" />
      {snapshot ? stageText(snapshot) : t('正在开始')}
      {seconds >= 2 && <span className="text-fg-3">{t('{count} 秒', { count: seconds })}</span>}
    </span>
  )
  const progress = snapshot?.progress ?? null
  const bar = (
    <span aria-hidden className={cx('absolute inset-x-0 h-0.5 overflow-hidden', framed ? 'top-0' : 'bottom-0')}>
      <span className="block h-full bg-accent transition-[width] duration-300 motion-reduce:transition-none" style={{ width: `${(progress ?? 0) * 100}%` }} />
    </span>
  )
  if (!framed) return <div role="status" aria-label={t('回测进度')} data-run-line="" className="flex min-w-0 shrink-0 items-center">{bar}{said}</div>
  return (
    <ChartPlace className="relative overflow-hidden">
      {bar}
      <div role="status" aria-label={t('回测进度')} data-run-line="">{said}</div>
      <p className="mt-2 text-table text-fg-3">{t('第一次用一只股票要先下载行情，大约 5 到 20 秒。可以离开这一页，回来时进度还在。')}</p>
      {onStop && <Button size="sm" className="mt-4" onClick={onStop}>{t('停止')}</Button>}
    </ChartPlace>
  )
}

export interface RunFailedProps {
  snapshot: RunSnapshot3
  code?: string | null
  onRetry?: () => void
  /** Applies what the service offers and runs again. */
  onFix?: (fix: NonNullable<Note['fix']>) => void
  onLine?: (line: number) => void
  onData?: () => void
  onCode?: () => void
}

const TITLES: Record<NonNullable<RunSnapshot3['error']>['code'], string> = {
  strategy: t('策略运行出错'), data: t('行情有问题，没有跑完'), lot: t('本金不够买一手'), settings: t('设定有问题'),
  timeout: t('跑得太久，已经停止'), memory: t('用的内存太多，已经停止'), internal: t('程序出错，没有跑完'),
}

export function RunFailed({ snapshot, code, onRetry, onFix, onLine, onData, onCode }: RunFailedProps) {
  const { error, problem, logs, status, request } = snapshot
  const { refused, refuse } = useDraft()
  const asked = request && status === 'failed' ? askedKey(request) : null
  useEffect(() => { if (asked) refuse(asked) }, [asked])
  if (status === 'cancelled') return <InlineAlert title={t('已经停止，没有结果。')} action={onRetry && <Button size="sm" onClick={onRetry}>{t('重新运行')}</Button>} />
  const kind = error?.code ?? 'internal'
  const circle = Boolean(error?.fix && request && leadsBack(request, error.fix.set, refused))
  const fix = circle ? null : error?.fix ?? null
  const actions = (
    <>
      {(kind === 'data' || circle) && onData && <Button size="sm" onClick={onData}>{t('看数据')}</Button>}
      {(kind === 'timeout' || kind === 'memory') && onCode && <Button size="sm" onClick={onCode}>{t('看代码')}</Button>}
      {fix && onFix && <Button size="sm" variant="primary" onClick={() => onFix(fix)}>{t('{label}，并运行', { label: fix.label })}</Button>}
      {kind !== 'strategy' && !fix && onRetry && <Button size="sm" onClick={onRetry}>{t('重试')}</Button>}
    </>
  )
  return (
    <div role="alert" data-run-failed={kind} className="flex min-w-0 flex-col gap-3 rounded-lg border border-warn/50 bg-surface p-4">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <p className="text-title font-medium text-fg">{TITLES[kind]}</p>
        <div className="flex flex-wrap items-center gap-2">{actions}</div>
      </div>
      {problem ? <ProblemNote problem={problem} code={code} logs={logs} onLine={onLine} /> : <p className="text-body text-fg-2">{error?.message ?? t('服务没有给出原因')}</p>}
    </div>
  )
}

export interface RunViewProps extends Omit<RunFailedProps, 'snapshot'> {
  run: Run3
  /** Draws a finished result; `live` false: it is the one before, dimmed. */
  children: (result: RunResult3, live: boolean) => ReactNode
  /** The run is not kept any more, but the address says what it was: offered to be made again. */
  goneAction?: ReactNode
}

/** A run is being made, or its result is on its way, while an older one is on screen. */
export const isWorking = ({ phase, before }: Pick<Run3, 'phase' | 'before'>): boolean => phase === 'waiting' || phase === 'running' || (phase === 'loading' && before !== null)

/**
 * The page of a run in whatever state it is. The result before stays while a new one is made, and the new one takes its place in the
 * same elements: the chart is not built again and keeps the days one was looking at.
 */
export function RunView({ run, children, goneAction, ...failed }: RunViewProps) {
  const { phase, result, before } = run
  const live = result !== null && phase === 'completed'
  const shown = live ? result : phase === 'gone' ? null : before
  const working = isWorking(run)
  return (
    <>
      {live ? null : <NoResult run={run} goneAction={goneAction} {...failed} />}
      {shown && (
        <section
          aria-label={live ? t('回测结果') : t('上一次的结果')} aria-busy={working || undefined} data-before={live ? undefined : ''}
          className={cx('flex min-w-0 flex-col gap-3 transition-opacity motion-reduce:transition-none', !live && 'opacity-60')}
        >
          {children(shown, live)}
        </section>
      )}
    </>
  )
}

/** What is still below a run that has no result: another run, of the same stock or not. */
function belowText({ facts }: RunResult3, snapshot: RunSnapshot3 | null): string {
  const asked = snapshot?.request?.ticker
  return !asked || sameStock(asked, facts.ticker) ? t('下面是上一次的结果。') : t('下面是上一次的结果，是{name}的。', { name: facts.name ?? codeOf(facts.ticker) })
}

function NoResult({ run, goneAction, ...failed }: Omit<RunViewProps, 'children'>) {
  const { phase, before, snapshot, error } = run
  const ended = phase === 'failed' || phase === 'cancelled'
  return (
    <>
      {isWorking(run) && !before && <RunLine snapshot={snapshot} framed onStop={() => void run.stop()} />}
      {phase === 'loading' && !before && <ResultSkeleton />}
      {ended && snapshot && <RunFailed snapshot={snapshot} {...failed} />}
      {phase === 'gone' && (
        <InlineAlert title={t('这次回测已经不在了')} action={goneAction}>{t('可能没有存进记录，程序重启后就没有了；也可能在“记录”里删掉了。')}</InlineAlert>
      )}
      {phase === 'unreachable' && error && <Unreachable error={error} what={t('读不到这次回测')} onRetry={run.retry} />}
      {ended && before && <p className="text-table text-fg-2">{belowText(before, snapshot)}</p>}
    </>
  )
}

/** The shape of a result while it is read. */
export function ResultSkeleton() {
  return (
    <div role="status" aria-label={t('正在读取回测')} data-no-chart="" className="flex flex-col gap-3">
      <Skeleton lines={5} h={14} className="max-w-3xl py-2" />
      <Skeleton h={380} className="rounded-lg" />
    </div>
  )
}
