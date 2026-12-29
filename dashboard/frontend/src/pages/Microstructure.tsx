import { useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, FlaskConical, History, Play, Square, Trash2 } from 'lucide-react'
import { ImportDialog, Source, UploadButton } from '@/components/microstructure/DataSource'
import { Results } from '@/components/microstructure/Results'
import { Training } from '@/components/microstructure/Training'
import { useAppMode } from '@/components/shell/useAppMode'
import { usePageTitle } from '@/components/shell/usePageTitle'
import { Button, Dialog, Field, InlineAlert, Page, PageHeader, Panel, QueryState, Select, buttonClass } from '@/components/ui'
import { active, datasetName, defaults, modelName, runName, type ModelParams } from '@/features/microstructure'
import { fmtDateTime } from '@/lib/format'
import { t } from '@/lib/i18n'
import { getApiErrorMessage } from '@/services/api'
import {
  cancel, example, listDatasets, listRuns, readRun, removeDataset, removeRun, templateUrl, train, type Dataset, type Run,
} from '@/services/microstructure'

const dataKey = ['microstructure', 'datasets']
const runsKey = ['microstructure', 'runs']
const runKey = (id: string) => ['microstructure', 'run', id]
const runLabel = (run: Run) => [run.ticker, modelName(run.params.model), fmtDateTime(run.created_at), run.id.slice(0, 6)].join(' · ')

export default function Microstructure() {
  usePageTitle(t('逐笔实验'))
  const { readOnlyReason } = useAppMode()
  const client = useQueryClient()
  const [importing, setImporting] = useState(false)
  const [history, setHistory] = useState(false)
  const [deleting, setDeleting] = useState<Run | Dataset>()
  const [selection, select] = useState<{ data?: string; run?: string }>({})
  const tapes = useQuery({ queryKey: dataKey, queryFn: ({ signal }) => listDatasets(signal) })
  const runs = useQuery({
    queryKey: runsKey, queryFn: ({ signal }) => listRuns(signal),
    refetchInterval: (query) => query.state.data?.some(active) ? 1500 : false,
  })
  const all = tapes.data ?? []
  const records = runs.data ?? []
  const data = all.find((item) => item.id === selection.data) ?? all.find((item) => item.id === records[0]?.dataset_id) ?? all[0]
  const matching = records.filter((item) => item.dataset_id === data?.id)
  const run = matching.find((item) => item.id === selection.run) ?? matching[0]
  const details = useQuery({
    queryKey: runKey(run?.id ?? ''), queryFn: ({ signal }) => readRun(run.id, signal),
    enabled: run?.status === 'completed', staleTime: Infinity,
  })

  function imported(tape: Dataset) {
    setImporting(false)
    client.setQueryData<Dataset[]>(dataKey, (old) => [tape, ...(old ?? []).filter((entry) => entry.id !== tape.id)])
    select({ data: tape.id })
  }
  function update(record: Run) {
    client.setQueryData<Run[]>(runsKey, (old) => [record, ...(old ?? []).filter((item) => item.id !== record.id)])
    select({ data: record.dataset_id, run: record.id })
    void client.invalidateQueries({ queryKey: runsKey })
  }
  const request = useRef<{ payload: string; key: string }>()
  const training = useMutation({
    mutationFn: ({ id, params }: { id: string; params: ModelParams }) => {
      const payload = JSON.stringify([id, params])
      if (request.current?.payload !== payload) {
        request.current = { payload, key: crypto.randomUUID?.() ?? Date.now() + '-' + Math.random().toString(16).slice(2) }
      }
      return train(id, params, request.current.key)
    },
    onSuccess: (record) => { request.current = undefined; update(record) },
    onError: () => void client.invalidateQueries({ queryKey: runsKey }),
  })
  const demo = useMutation({
    mutationFn: (_start: boolean) => example(),
    onSuccess: (tape, start) => {
      imported(tape)
      if (start && !readOnlyReason) training.mutate({ id: tape.id, params: { ...defaults, model: 'sequence' } })
    },
  })
  const stop = useMutation({ mutationFn: cancel, onSuccess: update })
  const remove = useMutation({
    mutationFn: (item: Run | Dataset) => 'status' in item ? removeRun(item.id) : removeDataset(item.id),
    onSuccess: async (_, item) => {
      if ('status' in item) client.removeQueries({ queryKey: runKey(item.id) })
      await client.invalidateQueries({ queryKey: 'status' in item ? runsKey : dataKey })
      setDeleting(undefined)
    },
  })
  const pending = demo.isPending || training.isPending
  const problem = demo.error || (training.variables?.id === data?.id && training.error) || (stop.variables === run?.id && stop.error)
  const choose = (item: Run) => {
    setHistory(false)
    select({ data: item.dataset_id, run: item.id })
  }
  const showExample = (start: boolean) => {
    training.reset()
    demo.mutate(start)
  }
  const openDelete = (item: Dataset | Run) => {
    remove.reset()
    setDeleting(item)
  }
  return (
    <Page>
      <PageHeader title={t('逐笔实验')} description={t('从申报、成交和撤单序列预测中间价方向。只做离线研究，不会下单或修改持仓。')}
        actions={<>
          <Button icon={History} size="sm" onClick={() => setHistory(true)} disabled={pending}>{t('训练记录')}</Button>
          {data && <Button size="sm" icon={FlaskConical} onClick={() => showExample(false)} loading={demo.isPending}
            disabled={training.isPending} disabledReason={readOnlyReason}>{t('生成示例')}</Button>}
          {!pending && <UploadButton open={() => setImporting(true)} />}
        </>} />
      {problem && <InlineAlert tone="warn">{getApiErrorMessage(problem)}</InlineAlert>}
      <QueryState query={tapes} what={t('逐笔数据')}>
        <QueryState query={runs} what={t('训练记录')}>
          {!data ? (
            <Panel title={t('没有逐笔数据？先试一次合成实验')}
              description={t('用 10 个虚构交易时段的 4,800 笔事件训练序列网络和线性模型，再用最后 20% 的事件检验预测。')}>
              <div className="flex flex-wrap gap-2">
                <Button variant="primary" icon={Play} loading={demo.isPending && demo.variables} disabled={pending}
                  disabledReason={readOnlyReason} onClick={() => showExample(true)}>{t('用示例训练')}</Button>
                <Button icon={FlaskConical} loading={demo.isPending && !demo.variables} disabled={pending}
                  disabledReason={readOnlyReason} onClick={() => showExample(false)}>{t('生成示例')}</Button>
                <a className={buttonClass({})} href={templateUrl} download="events.csv"><Download size={16} />{t('下载模板')}</a>
              </div>
              <p className="mt-3 text-table text-fg-2">{t('模板包含合成示例，也可导入有权使用的逐笔行情。')}</p>
            </Panel>
          ) : (
            <>
              <div className="flex min-w-0 flex-wrap items-end gap-2">
                <div className="min-w-0 flex-1">
                  <Field label={t('逐笔数据')}>
                    <Select value={data.id} disabled={pending} onChange={(event) => select({ data: event.target.value })}
                      options={all.map((item) => ({ value: item.id, label: datasetName(item) }))} />
                  </Field>
                </div>
                <Button icon={Trash2} onClick={() => openDelete(data)} disabled={pending}
                  disabledReason={readOnlyReason || (matching.length ? t('请先删除该数据的训练记录。') : undefined)}>{t('删除数据')}</Button>
              </div>
              {data.synthetic && <InlineAlert tone="warn">{t('合成数据仅用于验证训练流程。收益和预测不代表真实市场表现，不能用于实盘。')}</InlineAlert>}
              <div className="grid min-w-0 items-start gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(320px,360px)]">
                <div className="flex min-w-0 flex-col gap-5">
                  <Source data={data} />
                  {run && (
                    <Panel title={runName(run)} description={runLabel(run)} actions={active(run) &&
                      <Button size="sm" icon={Square} onClick={() => stop.mutate(run.id)} disabledReason={readOnlyReason} loading={stop.isPending}>{t('停止训练')}</Button>}>
                      <div className="text-table text-fg-2" role="status">
                        {t('回看 {window} 笔，预测第 {horizon} 笔，涨跌阈值 ±{threshold} bp。', {
                          window: run.params.window, horizon: run.params.horizon, threshold: run.params.threshold_bps,
                        })}
                        {active(run) && <div className="mt-2 flex items-center gap-3">
                          <progress aria-label={t('训练进度')} className="min-w-0 flex-1 accent-accent" value={run.epoch} max={run.total || 1} />
                          {run.epoch} / {run.total}
                        </div>}
                      </div>
                      {run.error && <InlineAlert tone="warn">{run.error}</InlineAlert>}
                    </Panel>
                  )}
                  {run?.status === 'completed' && <QueryState query={details} what={t('实验结果')}>
                    {() => details.data?.report
                      ? <Results key={run.id} run={run} report={details.data.report} datasets={all} />
                      : <InlineAlert tone="warn">{t('未读取到训练报告。')}</InlineAlert>}
                  </QueryState>}
                </div>
                <Training key={run?.id ?? data.id} initial={run?.params} pending={pending}
                  submit={(params) => training.mutate({ id: data.id, params })} />
              </div>
            </>
          )}
        </QueryState>
      </QueryState>
      {importing && <ImportDialog onClose={() => setImporting(false)} onImported={imported} />}
      {history && !deleting && (
        <Dialog open onClose={() => setHistory(false)} title={t('训练记录')} size="lg">
          <QueryState query={runs} isEmpty={!records.length} what={t('训练记录')}>
            {records.map((item) => (
              <div key={item.id} className="flex flex-wrap items-center gap-2 border-b border-line py-3 last:border-0">
                <div className="min-w-0 flex-auto text-table">
                  <p>{runLabel(item)}</p>
                  <p className="text-caption text-fg-2">{[item.synthetic && t('合成示例'), runName(item),
                    t('窗口 {window} · 步长 {horizon}', item.params)].filter(Boolean).join(' · ')}</p>
                </div>
                <Button size="sm" onClick={() => choose(item)}>{t('查看')}</Button>
                {!active(item) && <Button size="sm" icon={Trash2} onClick={() => openDelete(item)} disabledReason={readOnlyReason}>{t('删除')}</Button>}
              </div>
            ))}
          </QueryState>
        </Dialog>
      )}
      {deleting && (
        <Dialog open onClose={() => !remove.isPending && setDeleting(undefined)} title={'status' in deleting ? t('删除训练记录') : t('删除数据')}
          footer={<>
            <Button onClick={() => setDeleting(undefined)} disabled={remove.isPending}>{t('取消')}</Button>
            <Button variant="warn-outline" onClick={() => remove.mutate(deleting)} loading={remove.isPending} disabledReason={readOnlyReason}>{t('确认删除')}</Button>
          </>}>
          <p className="mb-2">{'status' in deleting ? runLabel(deleting) : datasetName(deleting)}</p>
          <p>{'status' in deleting ? t('将永久删除本次训练的权重和报告，保留原始数据。') : t('将永久删除这份逐笔数据。')}</p>
          {remove.isError && <InlineAlert tone="warn">{getApiErrorMessage(remove.error)}</InlineAlert>}
        </Dialog>
      )}
    </Page>
  )
}
