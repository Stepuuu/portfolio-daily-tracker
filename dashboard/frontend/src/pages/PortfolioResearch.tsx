import { useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import { ArrowRight, CalendarClock, Check, History, Loader2, Play, Square } from 'lucide-react'
import {
  Badge, Button, Dialog, EmptyState, InlineAlert, Page, PageHeader, Panel, QueryState, buttonClass, cx, focusRing, numeric,
} from '@/components/ui'
import { useAppMode } from '@/components/shell/useAppMode'
import { ResearchReport } from '@/components/portfolioResearch/ResearchReport'
import { ScheduleDialog } from '@/components/portfolioResearch/ScheduleDialog'
import { fromScope, invalidScope, ScopeForm, type Draft } from '@/components/portfolioResearch/ScopeForm'
import { active, modeName, scopeText, stamp, statusLabel, universe } from '@/features/portfolioResearch/model'
import { identityKey } from '@/lib/instrument'
import { language, t } from '@/lib/i18n'
import { getApiErrorMessage } from '@/services/api'
import {
  cancelRun, loadRun, loadRuns, loadSchedule, loadUniverse, researchKey, runKey, runsKey, scheduleKey, startRun,
  type Portfolio, type Run, type Scope,
} from '@/services/portfolioResearch'

const steps = [
  { id: 'collect', label: t('整理资料') },
  { id: 'analysis', label: t('行业、宏观与政策') },
  { id: 'review', label: t('交叉复核') },
  { id: 'summary', label: t('汇总结论') },
]

function Progress({ run, readOnly }: { run: Run; readOnly?: string }) {
  const client = useQueryClient()
  const cancel = useMutation({
    mutationFn: () => cancelRun(run.id),
    onSuccess: (next) => {
      client.setQueryData(runKey(next.id), next)
      void client.invalidateQueries({ queryKey: runsKey })
    },
  })
  const stage = steps.findIndex((step) => step.id === run.stage)
  return (
    <Panel title={statusLabel(run)} actions={
      <Button size="sm" icon={Square} onClick={() => cancel.mutate()} disabledReason={readOnly} loading={cancel.isPending}>{t('停止研判')}</Button>
    }>
      <ol role="status" className="grid gap-3 text-table sm:grid-cols-4">
        {steps.map((step, i) => (
          <li key={step.id} aria-current={stage === i ? 'step' : undefined}
            className={cx('flex items-center gap-2 border-l-2 pl-2 sm:border-l-0 sm:border-t-2 sm:pl-0 sm:pt-2',
              stage >= i ? 'border-accent' : 'border-line text-fg-3')}>
            {stage > i && <Check size={15} aria-hidden className="text-accent" />}
            {stage === i && <Loader2 size={15} aria-hidden className="animate-spin text-accent motion-reduce:animate-none" />}
            {step.label}
          </li>
        ))}
      </ol>
      {cancel.isError && <InlineAlert className="mt-3" tone="warn">{getApiErrorMessage(cancel.error)}</InlineAlert>}
    </Panel>
  )
}

function RunDetail({ id, readOnly, onReuse }: { id: string; readOnly?: string; onReuse: (run: Run) => void }) {
  const query = useQuery({
    queryKey: runKey(id), queryFn: ({ signal }) => loadRun(id, signal),
    refetchInterval: (q) => q.state.data && active(q.state.data) ? 3000 : false,
  })
  return (
    <QueryState query={query} what={t('研判记录')}>
      {() => {
        const run = query.data!
        return (
          <section className="flex min-w-0 flex-col gap-4" aria-label={t('研判记录')}>
            <div className="flex flex-wrap items-start justify-between gap-3 border-t border-line pt-4">
              <div className="min-w-0 flex-1 basis-64 [overflow-wrap:anywhere]">
                <div className="mb-1 flex flex-wrap items-center gap-2 text-caption text-fg-3">
                  <Badge tone={run.status === 'failed' ? 'warn' : 'neutral'}>{statusLabel(run)}</Badge>
                  <span>{modeName(run.mode)}</span>
                  {run.trigger === 'schedule' && <span>{t('定时研判')}</span>}
                  <span className={numeric}>{t('开始于 {time}（北京时间）', { time: stamp(run.created_at) })}</span>
                </div>
                <h2 className="text-title font-medium">{run.question || scopeText(run, run.holdings)}</h2>
                {run.question && <p className="mt-1 text-table text-fg-2">{scopeText(run, run.holdings)}</p>}
              </div>
              {!active(run) && <Button size="sm" onClick={() => onReuse(run)}>{t('沿用这次选择')}</Button>}
            </div>
            {active(run) && <Progress run={run} readOnly={readOnly} />}
            {run.error && <InlineAlert tone="warn">{run.error}</InlineAlert>}
            {run.result && <ResearchReport report={run.result} holdings={run.holdings} />}
          </section>
        )
      }}
    </QueryState>
  )
}

function Desk({ portfolio, ticker }: { portfolio: Portfolio; ticker: string | null }) {
  const client = useQueryClient()
  const [params, setParams] = useSearchParams()
  const run = params.get('run')
  const requested = ticker && universe(portfolio, null).find((row) => identityKey(row.ticker) === identityKey(ticker))
  const [draft, setDraft] = useState<Draft>(() => ({
    account: null, tickers: requested ? [requested.ticker] : ticker ? [] : null, question: '',
    mode: portfolio.agent_available ? 'agent' : 'manual',
  }))
  const [editing, setEditing] = useState<boolean | null>(null)
  const [dialog, setDialog] = useState<'history' | 'schedule' | null>(null)
  const submission = useRef<{ key: string; payload: string } | null>(null)
  const { readOnlyReason } = useAppMode()
  const readOnly = readOnlyReason || (portfolio.read_only ? t('当前为只读模式') : undefined)
  const history = useQuery({
    queryKey: runsKey, queryFn: ({ signal }) => loadRuns(signal),
    refetchInterval: (q) => q.state.data?.some(active) ? 5000 : 60000,
  })
  const schedule = useQuery({ queryKey: scheduleKey, queryFn: ({ signal }) => loadSchedule(signal), refetchInterval: 60000 })
  const runs = history.data ?? []
  const selected = run || (ticker ? null : runs[0]?.id)
  const expanded = editing ?? !selected

  function show(id: string) {
    setParams(ticker ? { ticker, run: id } : { run: id })
    setEditing(false)
    setDialog(null)
  }

  const launch = useMutation({
    mutationFn: (scope: Scope) => {
      const payload = JSON.stringify(scope)
      if (submission.current?.payload !== payload) {
        submission.current = { payload, key: 'insight-' + (crypto.randomUUID?.() ?? Date.now() + '-' + Math.random().toString(16).slice(2)) }
      }
      return startRun(scope, submission.current.key)
    },
    onSuccess: (next) => {
      submission.current = null
      client.setQueryData(runKey(next.id), next)
      void client.invalidateQueries({ queryKey: runsKey })
      show(next.id)
    },
    onError: () => { setEditing(true); void client.invalidateQueries({ queryKey: runsKey }) },
  })
  const refusal = readOnly || invalidScope(draft, portfolio)
  function start() {
    if (refusal || launch.isPending) return
    launch.mutate({ ...draft, question: draft.question.trim(), tickers: draft.tickers ?? [], language: language() })
  }

  const due = schedule.data?.next_run_at
  return (
    <>
      <PageHeader title={t('持仓研判')} actions={
        <>
          <Button icon={History} onClick={() => setDialog('history')}>{t('历史记录')}</Button>
          <Button icon={CalendarClock} onClick={() => setDialog('schedule')}>{t('定时研判')}</Button>
          <Link className={buttonClass()} to="/backtest/portfolio?holdings=1&method=score">{t('组合回测')} <ArrowRight size={15} aria-hidden /></Link>
        </>
      } />
      {due && <button type="button" className={cx('-mt-3 self-start rounded text-left text-table text-accent hover:underline', focusRing)}
        onClick={() => setDialog('schedule')}>{t('下次研判 {time}（北京时间）', { time: stamp(due) })}</button>}
      {!portfolio.holdings.length ? (
        <EmptyState title={t('当前没有持仓')} description={t('在账本中记录买入后，即可按持仓研究。')}
          action={<Link className={buttonClass()} to="/ledger">{t('打开账本')}</Link>} />
      ) : (
        <Panel title={t('新建研判')} description={expanded
          ? t('持仓日期 {day} · 估值日期 {price}', { day: portfolio.as_of ?? '—', price: portfolio.price_date ?? '—' })
          : undefined}
          fold={selected ? { open: expanded, onToggle: () => setEditing(!expanded) } : undefined}>
          <div className="flex flex-col gap-4">
            {ticker && !requested && draft.tickers?.length === 0 && <InlineAlert tone="warn">{t('链接中的证券未在当前持仓中，请选择其他标的。')}</InlineAlert>}
            <ScopeForm draft={draft} onChange={(next) => { setDraft(next); setEditing(true) }} portfolio={portfolio} />
            {launch.isError && <InlineAlert tone="warn">{getApiErrorMessage(launch.error)}</InlineAlert>}
            <Button variant="primary" icon={Play} loading={launch.isPending} disabledReason={refusal} onClick={start}
              className="sm:self-end">{t('开始研判')}</Button>
          </div>
        </Panel>
      )}
      {history.isError && !run && <InlineAlert tone="warn" action={<Button size="sm" onClick={() => void history.refetch()}>{t('重试')}</Button>}>{getApiErrorMessage(history.error)}</InlineAlert>}
      {selected && <RunDetail key={selected} id={selected} readOnly={readOnly} onReuse={(prior) => {
        setDraft(fromScope(prior))
        setEditing(true)
        document.getElementById('main')?.scrollTo({ top: 0 })
      }} />}
      {dialog === 'history' && (
        <Dialog open size="sheet" title={t('历史记录')} onClose={() => setDialog(null)}>
          <QueryState query={history} what={t('历史记录')} isEmpty={!runs.length} empty={<EmptyState title={t('还没有研判记录')} />}>
            <ul className="divide-y divide-line">
              {runs.map((item) => (
                <li key={item.id}>
                  <button onClick={() => show(item.id)} type="button" aria-current={item.id === selected ? 'true' : undefined}
                    className={cx('flex w-full flex-col items-start gap-1 rounded-md px-2 py-3 text-left hover:bg-surface-2 aria-current:bg-accent/10', focusRing)}>
                    <div className="flex w-full flex-wrap items-center gap-2 text-caption text-fg-3">
                      <span>{stamp(item.created_at)}</span>
                      <span>{modeName(item.mode)}</span>
                      {item.trigger === 'schedule' && <CalendarClock size={14} aria-label={t('定时研判')} />}
                      <Badge tone={item.status === 'failed' ? 'warn' : 'neutral'}>{statusLabel(item)}</Badge>
                    </div>
                    <span className="line-clamp-2 max-w-full text-body font-medium [overflow-wrap:anywhere]">{item.question || scopeText(item, item.holdings)}</span>
                    {item.question && <span className="max-w-full truncate text-table text-fg-3">{scopeText(item, item.holdings)}</span>}
                  </button>
                </li>
              ))}
            </ul>
          </QueryState>
        </Dialog>
      )}
      {dialog === 'schedule' && (schedule.data
        ? <ScheduleDialog current={schedule.data} draft={draft} portfolio={portfolio} readOnly={readOnly} onClose={() => setDialog(null)} />
        : <Dialog open title={t('定时研判')} onClose={() => setDialog(null)}><QueryState query={schedule} what={t('定时研判')}>{null}</QueryState></Dialog>)}
    </>
  )
}

export default function PortfolioResearch() {
  const [params] = useSearchParams()
  const ticker = params.get('ticker')
  const query = useQuery({
    queryKey: [...researchKey, 'portfolio'], queryFn: ({ signal }) => loadUniverse(signal), staleTime: 15000,
  })
  return (
    <Page narrow>
      <QueryState query={query} what={t('持仓研判')}>
        {() => <Desk key={ticker} ticker={ticker} portfolio={query.data!} />}
      </QueryState>
    </Page>
  )
}
