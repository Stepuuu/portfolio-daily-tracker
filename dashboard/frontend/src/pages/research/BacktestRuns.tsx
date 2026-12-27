// 研究 › 回测 › 记录 (/backtest/runs): the runs that were kept, one line each, however many there are. Found by a word, a stock, a method or
// a star; put in order by a column; ticked to be compared; those of the old method run again in place.
import { useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { Button, InlineAlert, Skeleton, buttonClass, toast } from '@/components/ui'
import { useAppMode } from '@/components/shell/useAppMode'
import { BacktestFrame } from '@/components/backtest/shared/BacktestFrame'
import { EmptyPlace, Unreachable } from '@/components/backtest/shared/PageStates'
import { RecordsBar } from '@/components/backtest/records/RecordsBar'
import { RecordsList } from '@/components/backtest/records/RecordsList'
import { RerunNote } from '@/components/backtest/records/RerunNote'
import { SelectBar } from '@/components/backtest/records/SelectBar'
import { legacyRecords, useFacets, useRecordsHead } from '@/components/backtest/records/useRecords'
import { deleteRecords, forgetReruns, rerunRecords, retryReruns, stopReruns, useWork } from '@/components/backtest/records/work'
import { NO_FILTER, filterOf, filterParams, isFiltered, type RecordFilter } from '@/features/backtest/records'
import { refusal } from '@/services/backtest'
import { t } from '@/lib/i18n'

export default function BacktestRuns() {
  const client = useQueryClient()
  const { readOnlyReason } = useAppMode()
  const [params, setParams] = useSearchParams()
  const filter = useMemo(() => filterOf(params), [params])
  const onFilter = (changes: Partial<RecordFilter>) => setParams((old) => filterParams({ ...filterOf(old), ...changes }), { replace: true })
  const onClear = () => onFilter({ ...NO_FILTER, sort: filter.sort })
  const head = useRecordsHead(filter)
  const facets = useFacets(head.data)
  const { chosen, hidden, reruns, round, stopping } = useWork()
  const search = useRef<HTMLInputElement>(null)
  const [preparing, setPreparing] = useState(false)

  const { data } = head
  const kept = data?.stats.kept !== false
  const goneHere = data ? data.runs.filter(({ run_id }) => hidden.has(run_id)).length : 0
  const found = data ? Math.max(0, data.total - goneHere) : null
  const all = data ? data.stats.total_runs ?? null : null
  const filtered = isFiltered(filter)
  const legacy = data ? data.facets?.legacy ?? data.runs.filter(({ era, run_id }) => era === 'legacy' && !hidden.has(run_id)).length : null

  const runLegacy = async () => {
    setPreparing(true)
    try {
      const rows = await legacyRecords(client, hidden)
      if (!rows.length) toast.info(t('这些记录都太旧，没有记下当时的设定，不能重新运行。'))
      else {
        // Only they are listed then, so that every new result appears in sight.
        onFilter({ ...NO_FILTER, legacy: true })
        void rerunRecords(client, rows)
      }
    } catch (exc) {
      toast.warn(t('没有开始：{message}', { message: refusal(exc).message }))
    } finally {
      setPreparing(false)
    }
  }

  const bar = <RecordsBar filter={filter} onFilter={onFilter} onClear={onClear} facets={facets} found={found} total={all} search={search} />
  return (
    <BacktestFrame place="runs" className="gap-0 pt-0" bar={kept && (filtered || (found ?? 1) > 0) ? bar : undefined}>
      <h1 className="sr-only">{t('回测记录')}</h1>
      {kept && (
        <RerunNote
          legacy={filtered && !filter.legacy ? null : legacy} only={filter.legacy} onOnly={(only) => onFilter({ legacy: only })} onAll={() => void runLegacy()} preparing={preparing}
          round={round.flatMap((id) => (reruns[id] ? [reruns[id]] : []))} stopping={stopping} onStop={stopReruns} onRetry={() => void retryReruns(client)} onDone={forgetReruns}
          onDeleteOld={(runs) => { deleteRecords(client, runs.map(({ id, title }) => ({ id, title }))); forgetReruns(runs.map(({ id }) => id)); onFilter({ legacy: false }) }}
          readOnlyReason={readOnlyReason}
        />
      )}
      {head.pending && <div role="status" aria-label={t('正在读取记录')} className="pt-4"><Skeleton lines={8} h={18} className="gap-[18px]" /></div>}
      {head.error && !data && <div className="pt-3"><Unreachable what={t('读不到记录')} error={head.error} onRetry={head.retry} /></div>}
      {!kept && <div className="pt-3"><InlineAlert>{t('演示模式不保存回测，重启后就没有了。')}</InlineAlert></div>}
      {data && found === 0 && (filtered
        ? <EmptyPlace id="runsFiltered" action={<Button onClick={onClear}>{t('清除筛选')}</Button>} />
        : <EmptyPlace id="runs" action={<Link to="/backtest" className={buttonClass({ variant: 'primary' })}>{t('去做一次回测')}</Link>} />)}
      {data && (found ?? 0) > 0 && <RecordsList filter={filter} head={head} onSort={(sort) => onFilter({ sort })} search={search} readOnlyReason={readOnlyReason} />}
      {kept && <SelectBar chosen={chosen.filter(({ id }) => !hidden.has(id))} onDelete={(runs) => deleteRecords(client, runs)} readOnlyReason={readOnlyReason} />}
    </BacktestFrame>
  )
}
