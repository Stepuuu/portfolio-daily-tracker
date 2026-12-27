// 研究 › 回测 › 对比 (/backtest/compare?ids=a,b): two to five runs beside each other: their figures, their net value on one scale, what they
// were made with where it differs, and their code line by line. What must not be compared is said first, and then nothing is called better.
import { useEffect, useMemo } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft } from 'lucide-react'
import { InlineAlert, Skeleton, buttonClass, cx, focusRing, numeric, toast } from '@/components/ui'
import { useAppMode } from '@/components/shell/useAppMode'
import { BacktestFrame, FrameBar } from '@/components/backtest/shared/BacktestFrame'
import { EmptyPlace, Unreachable } from '@/components/backtest/shared/PageStates'
import { AddRun, PickOther } from '@/components/backtest/records/AddRun'
import { CodeDiff } from '@/components/backtest/records/CodeDiff'
import { DifferenceTable } from '@/components/backtest/records/DifferenceTable'
import { FigureTable } from '@/components/backtest/records/FigureTable'
import { OverlayChart } from '@/components/backtest/records/OverlayChart'
import { forgetReruns, rerunRecords, useWork } from '@/components/backtest/records/work'
import { comparePath } from '@/features/backtest/model'
import { MOST, doubts, shortNames } from '@/features/backtest/records'
import { fetchOverlay, overlayKey, refusal } from '@/services/backtest'
import { t } from '@/lib/i18n'

/** The runs an address names: each once, five at most. */
export const idsOf = (text: string | null): string[] => [...new Set((text ?? '').split(',').map((id) => id.trim()).filter(Boolean))].slice(0, MOST)

export default function BacktestCompare() {
  const client = useQueryClient()
  const navigate = useNavigate()
  const { readOnlyReason } = useAppMode()
  const [params] = useSearchParams()
  const ids = useMemo(() => idsOf(params.get('ids')), [params])
  const enough = ids.length >= 2
  const query = useQuery({
    queryKey: overlayKey(ids), queryFn: ({ signal }) => fetchOverlay(ids, signal), enabled: enough, staleTime: 60_000, placeholderData: keepPreviousData,
  })
  const overlay = enough ? query.data ?? null : null
  const runs = overlay?.runs ?? []
  const names = useMemo(() => shortNames(runs), [runs])
  const reasons = useMemo(() => (overlay ? doubts(overlay) : []), [overlay])
  const here = ids.filter((id) => !overlay?.missing.includes(id))
  const go = (next: string[]) => navigate(comparePath(next), { replace: true })

  // A run made again takes the place of the one it came from; a click takes it back.
  const reruns = useWork((state) => state.reruns)
  useEffect(() => {
    const done = ids.map((id) => reruns[id]).find((item) => item?.state === 'done' && item.newId)
    if (!done?.newId) return
    forgetReruns([done.id])
    go(ids.map((id) => (id === done.id ? done.newId! : id)))
    toast.success(t('{title} 换成了新的结果', { title: done.title }), { action: { label: t('换回旧的'), onClick: () => go(ids) } })
  }, [reruns, ids])

  const usable = runs.length >= 2
  return (
    <BacktestFrame
      place="runs"
      bar={(
        <FrameBar label={t('回测对比')}>
          <Link to="/backtest/runs" className={cx('inline-flex items-center gap-1 rounded-sm text-table text-fg-2 hover:text-fg', focusRing)}><ArrowLeft size={14} aria-hidden />{t('记录')}</Link>
          <span aria-hidden className="h-4 w-px bg-line" />
          <h1 className={cx('min-w-0 flex-1 truncate text-body font-medium text-fg', numeric)}>{here.length >= 2 ? t('对比 {count} 次', { count: here.length }) : t('回测对比')}</h1>
          {enough && <AddRun ids={here} onAdd={(id) => go([...here, id])} />}
        </FrameBar>
      )}
    >
      {ids.length === 1 && <PickOther id={ids[0]} onAdd={(id) => navigate(comparePath([...ids, id]))} />}
      {ids.length === 0 && <EmptyPlace id="compare" action={<Link to="/backtest/runs" className={buttonClass({ variant: 'primary' })}>{t('去记录里选')}</Link>} />}
      {enough && query.isPending && <div role="status" aria-label={t('正在读取记录')} className="flex flex-col gap-3"><Skeleton lines={4} h={18} className="max-w-3xl" /><Skeleton h={354} className="rounded-lg" /></div>}
      {enough && query.isError && !overlay && <Unreachable what={t('读不到这几次回测')} error={refusal(query.error)} onRetry={() => void query.refetch()} />}
      {overlay && (
        <div aria-busy={query.isPlaceholderData || undefined} className={cx('flex min-w-0 flex-col gap-4 transition-opacity', query.isPlaceholderData && 'opacity-60')}>
          {overlay.missing.length > 0 && (
            <InlineAlert title={here.length === 0 ? t('这几次回测已经不在了') : t('有 {count} 次回测已经不在了', { count: overlay.missing.length })}>{t('可能没有存进记录，程序重启后就没有了；也可能在“记录”里删掉了。')}</InlineAlert>
          )}
          {runs.length === 1 && <PickOther id={runs[0].run_id} onAdd={(id) => navigate(comparePath([runs[0].run_id, id]))} />}
          {runs.length === 0 && <EmptyPlace id="compare" action={<Link to="/backtest/runs" className={buttonClass({ variant: 'primary' })}>{t('去记录里选')}</Link>} />}
          {usable && (
            <>
              {reasons.length > 0 && (
                <InlineAlert tone="warn" title={t('这几个不能直接比，所以没有标出哪个更好')}>
                  {reasons.length === 1 ? reasons[0] : <ul className="list-disc pl-4">{reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>}
                </InlineAlert>
              )}
              <FigureTable
                runs={runs} names={names} doubts={reasons} reruns={reruns} readOnlyReason={readOnlyReason} onRemove={(run) => go(ids.filter((id) => id !== run.run_id))}
                onRerun={(run) => void rerunRecords(client, [{ ...run, title: [run.name, run.title].filter(Boolean).join(' · ') }])}
              />
              <OverlayChart runs={runs} names={names} />
              <DifferenceTable overlay={overlay} names={names} />
              <CodeDiff runs={runs} names={names} />
            </>
          )}
        </div>
      )}
    </BacktestFrame>
  )
}
