// 研究 › 回测 (/backtest): "would this simple rule have worked on the stock I hold, and how sure can I be?"
// Tabs 快速回测 / 参数搜索 / 历史 / 数据 / 策略文件. 快速回测 is the form on the left and the answer on the right: one method
// (?run=, so a run can be left and opened again, and saved runs open the same way) or 几种方法一起比 (?methods=1, the link
// holds what to compare). Before a run the right side offers questions about the person's own holdings. Links from
// a holding, a plan or a stock's page prefill the form (contract in features/backtest/model.ts) and never run by
// themselves. Running is not a ledger write: it works in the demo (on its synthetic bars) and in research-only mode,
// where the page calls no desk endpoint (no holdings, no instrument search).
import { useEffect, useRef, useState, type RefObject } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { Info } from 'lucide-react'
import { Button, InlineAlert, Page, SegmentedControl, Skeleton, Tabs, toast } from '@/components/ui'
import { useAppMode } from '@/components/shell/useAppMode'
import {
  EMPTY_FORM, TABS, backtestHref, buildRunBody, defaultMethod, formFromSpec, hasPrefill, methodParams, parseLink,
  prefillFromLink, refusalErrors, type FieldErrors, type FormState, type TabId,
} from '@/features/backtest/model'
import { checkCompare, compareHref, parseCompare, specKey, type CompareSpec } from '@/features/backtest/compare'
import { isFinished } from '@/features/backtest/result'
import { refusal, startRun } from '@/services/backtest'
import { CompareForm } from '@/components/backtest/CompareForm'
import { CompareView } from '@/components/backtest/CompareView'
import { startCompare, stopCompare, useCompare } from '@/components/backtest/compareStore'
import { DataTab } from '@/components/backtest/DataTab'
import { HistoryTab } from '@/components/backtest/HistoryTab'
import { QuickForm } from '@/components/backtest/QuickForm'
import { ResultView } from '@/components/backtest/ResultView'
import { RunProgress } from '@/components/backtest/RunProgress'
import { StartPane } from '@/components/backtest/StartPane'
import { SweepTab } from '@/components/backtest/SweepTab'
import { StrategiesTab } from '@/components/backtest/StrategiesTab'
import { here, useHoldings, usePresets, useReflection, useRun, useStrategies, useToday, type Holdings } from '@/components/backtest/hooks'
import { t, tc } from '@/lib/i18n'

const LAST_RUN = 'backtest:last-run'
/** The form of 快速回测 (QuickForm.tsx names it so), to move the focus into it. */
const QUICK_FORM = `form[aria-label="${t('快速回测')}"]`

function rememberRun(id: string) {
  try {
    sessionStorage.setItem(LAST_RUN, id)
  } catch {
    // Storage can be unavailable (private windows); the URL still holds the run.
  }
}

function lastRun(): string | null {
  try {
    return sessionStorage.getItem(LAST_RUN)
  } catch {
    return null
  }
}

type Mode = 'one' | 'several'
const MODES: { value: Mode; label: string }[] = [{ value: 'one', label: t('一个方法') }, { value: 'several', label: t('几种方法一起比') }]

function ModeSwitch({ mode, onChange }: { mode: Mode; onChange: (mode: Mode) => void }) {
  return <SegmentedControl<Mode> ariaLabel={t('回测方式')} options={MODES} value={mode} onChange={onChange} />
}

function RunPane({ runId, refill, onResult, onRetry, progressRef }: {
  runId: string
  /** The link also says what the run was made with: the form is filled with it. */
  refill: boolean
  onResult: (runId: string, spec: Record<string, any>) => void
  onRetry: () => void
  progressRef: RefObject<HTMLDivElement>
}) {
  const run = useRun(runId)
  const reflection = useReflection(runId, run.reflection)
  const spec = run.result?.manifest?.spec
  // When a result arrives (not on later edits of the form, which are the person's).
  useEffect(() => {
    if (spec) onResult(runId, spec)
  }, [spec])

  if (run.error && !run.snapshot) {
    const gone = run.error.status === 404 && refill
    return (
      <InlineAlert tone={gone ? 'info' : 'warn'} title={gone ? t('这次回测的结果已不在内存里') : t('打不开这次回测')} action={gone ? undefined : <Button size="sm" onClick={run.refetch}>{t('重试')}</Button>}>
        {gone ? t('表单已按同样的设定填好，点“开始回测”会得到同样的结果。') : run.error.message}
      </InlineAlert>
    )
  }
  if (!run.snapshot || run.loading) {
    return <div role="status" aria-label={t('正在读取回测')}><Skeleton lines={6} h={16} /></div>
  }
  if (run.snapshot.status !== 'completed' || !run.result) {
    return <RunProgress ref={progressRef} snapshot={run.snapshot} onRetry={isFinished(run.snapshot.status) ? onRetry : undefined} />
  }
  return <ResultView snapshot={run.snapshot} result={run.result} reflection={reflection} />
}

/** 几种方法一起比: the link is the state, so what is on screen can always be sent or kept. */
function ComparePane({ spec, onSpec, onMode, holdings, desk }: {
  spec: CompareSpec
  onSpec: (spec: CompareSpec) => void
  onMode: (mode: Mode) => void
  holdings: Holdings
  desk: boolean
}) {
  const entry = useCompare(specKey(spec))
  const [touched, setTouched] = useState(false)
  const [folded, setFolded] = useState(Boolean(entry))
  const start = () => {
    setTouched(true)
    if (Object.keys(checkCompare(spec)).length) {
      setFolded(false)
      return
    }
    setFolded(true)
    startCompare(spec)
  }
  return (
    <div className="grid min-w-0 gap-6 lg:grid-cols-[320px_minmax(0,1fr)]">
      <CompareForm
        spec={spec}
        onChange={onSpec}
        onStart={start}
        onStop={stopCompare}
        running={entry?.status === 'running'}
        touched={touched}
        holdings={holdings}
        desk={desk}
        mode={<ModeSwitch mode="several" onChange={onMode} />}
        folded={folded}
        onFold={setFolded}
      />
      <div className="min-w-0">
        <CompareView spec={spec} entry={entry} onStart={start} onStop={stopCompare} holdings={holdings} desk={desk} />
      </div>
    </div>
  )
}

export default function Backtest() {
  const [params, setParams] = useSearchParams()
  const navigate = useNavigate()
  const { mode, demo, lab, unknown, readOnlyReason } = useAppMode()
  const today = useToday()
  const presets = usePresets()
  const link = parseLink(params)
  const compare = parseCompare(params)
  const tab: TabId = link.tab ?? 'quick'
  const runId = link.run
  const [form, setForm] = useState<FormState>(EMPTY_FORM)
  const [errors, setErrors] = useState<FieldErrors>({})
  const [notes, setNotes] = useState<string[]>([])
  const [conversions, setConversions] = useState<Record<string, string>>({})
  const [starting, setStarting] = useState(false)
  // Folded or open by hand; until then (null) as the page needs it, see `formFolded`.
  const [folded, setFolded] = useState<boolean | null>(null)
  const needStrategies = form.method?.kind === 'strategy' || Boolean(link.strategy) || tab === 'strategies'
  const strategies = useStrategies(needStrategies)
  const presetList = presets.data?.presets ?? []
  const strategyList = strategies.data?.strategies ?? []
  const applied = useRef<string | null>(null)
  const progressRef = useRef<HTMLDivElement>(null)
  const focusProgress = useRef(false)
  const desk = mode === 'full' || mode === 'demo'
  const holdings = useHoldings(desk && (tab === 'quick' || tab === 'sweep'))
  // On a phone the form gives way to a result, and to the questions while nothing is chosen yet.
  const formFolded = folded ?? (Boolean(runId) || (!form.ticker.trim() && !hasPrefill(link) && (holdings.loading || holdings.usable.length > 0)))

  // A link's prefill, once the presets (and the strategies it names) are known; a new link applies again.
  const search = params.toString()
  useEffect(() => {
    if (!presets.data || compare || tab !== 'quick' || !hasPrefill(link) || applied.current === search) return
    if (link.strategy && !strategies.data) return
    applied.current = search
    const prefill = prefillFromLink(link, { presets: presetList, strategies: strategyList })
    setForm(prefill.form)
    setNotes(prefill.notes)
    setConversions(prefill.conversions)
    setErrors({})
  }, [search, presets.data, strategies.data]) // the link is read from `search`

  // A fresh form starts with the default method once the presets are known.
  useEffect(() => {
    if (presets.data && !form.method) setForm((current) => (current.method ? current : { ...current, method: defaultMethod(presetList) }))
  }, [presets.data]) // only when the list arrives

  // A refusal moves focus to the first field it is about (scrolling it into view), never a toast.
  useEffect(() => {
    if (!Object.keys(errors).length) return
    setFolded(false)
    const field = document.querySelector<HTMLElement>(`${QUICK_FORM} [aria-invalid="true"]`)
    if (field) field.focus()
    else document.querySelector<HTMLElement>(`${QUICK_FORM} [role="alert"]`)?.scrollIntoView({ block: 'center' })
  }, [errors])

  useEffect(() => {
    if (runId) rememberRun(runId)
    setFolded(null)
    if (runId && focusProgress.current) {
      focusProgress.current = false
      window.setTimeout(() => progressRef.current?.focus(), 50)
    }
  }, [runId])

  const setTab = (id: string) => {
    const next = new URLSearchParams()
    if (id !== 'quick') next.set('tab', id)
    else if (runId) next.set('run', runId)
    setParams(next)
  }
  const setMode = (next: Mode) => {
    if (next === 'one') {
      setParams(new URLSearchParams(compare?.tickers.length === 1 ? { ticker: compare.tickers[0] } : {}))
      return
    }
    const ticker = form.ticker.trim().toUpperCase()
    const period = form.period === 'custom' ? '3y' : form.period
    setParams(new URLSearchParams(compareHref({ tickers: ticker ? [ticker] : [], period, capital: form.capital }).split('?')[1]))
  }

  // The form shows the run on the right. A run this form started already matches it (and may have been
  // edited since); a run opened from history, a rerun or a reload fills it with that run's settings, once.
  const startedHere = useRef<string | null>(null)
  const filledFrom = useRef<string | null>(null)
  const onResult = (id: string, spec: Record<string, any>) => {
    if (filledFrom.current === id || startedHere.current === id) return
    filledFrom.current = id
    if (hasPrefill(link)) return   // a link's prefill wins
    setForm((current) => formFromSpec(spec, { ...EMPTY_FORM, method: current.method }))
    setNotes([])
    setConversions({})
    setErrors({})
  }
  const onRetry = () => {
    setFolded(false)
    window.setTimeout(() => document.querySelector<HTMLElement>(`${QUICK_FORM} input:not([type="radio"])`)?.focus(), 0)
  }

  const run = async () => {
    const context = { presets: presetList, strategies: strategyList }
    const built = buildRunBody(form, context)
    if (!built.ok) {
      setErrors(built.errors)
      return
    }
    setErrors({})
    setStarting(true)
    const still = here()
    try {
      // While the mode cannot be read (it may be a demo) the run is made but nothing is saved to history.
      const answer = await startRun(unknown ? { ...built.body, save: false } : built.body)
      if (!still()) {
        rememberRun(answer.run_id)
        toast.success(t('回测已经开始'), { action: { label: tc('toast', '查看'), onClick: () => navigate(backtestHref({ run: answer.run_id })) } })
        return
      }
      startedHere.current = answer.run_id
      focusProgress.current = true
      setParams(new URLSearchParams({ run: answer.run_id }))
    } catch (exc) {
      const problem = refusal(exc)
      if (still()) setErrors(refusalErrors(problem, methodParams(form.method, context)))
      else toast.warn(t('回测没有开始：{message}', { message: problem.message }))
    } finally {
      setStarting(false)
    }
  }

  const presetsProblem = presets.isError
    ? t('读不到方法列表：{message}', { message: refusal(presets.error).message })
    : presets.data && !presets.data.available ? presets.data.detail ?? t('预设方法不可用') : null

  return (
    <Page className="gap-4">
      <h1 className="sr-only">{t('回测')}</h1>
      <Tabs items={TABS.map((item) => ({ id: item.id, label: item.label }))} value={tab} onChange={setTab} ariaLabel={t('回测')} />
      {demo && (tab === 'quick' || tab === 'sweep') && (
        <p className="flex items-start gap-2 text-table text-fg-2">
          <Info size={14} aria-hidden className="mt-[3px] shrink-0 text-fg-3" />
          <span>{t('演示模式：回测用程序生成的虚构行情，只能选演示持仓里的标的；结果不代表任何真实股票，也不会保存到历史。')}</span>
        </p>
      )}
      {lab && tab === 'quick' && (
        <p className="text-table text-fg-2">{t('研究模式不读取持仓和自选：标的请直接填代码。')}</p>
      )}

      {tab === 'quick' && compare && (
        <ComparePane
          key="compare"
          spec={compare}
          onSpec={(spec) => setParams(new URLSearchParams(compareHref(spec).split('?')[1]), { replace: true })}
          onMode={setMode}
          holdings={holdings}
          desk={desk}
        />
      )}
      {tab === 'quick' && !compare && (
        <div className="grid min-w-0 gap-6 lg:grid-cols-[320px_minmax(0,1fr)]">
          <QuickForm
            form={form}
            onChange={(next) => {
              setForm(next)
              if (Object.keys(errors).length) setErrors({})
            }}
            presets={presetList}
            presetsProblem={presetsProblem}
            strategies={strategyList}
            errors={errors}
            notes={notes}
            conversions={conversions}
            lab={!desk}
            today={today}
            running={starting}
            onRun={() => void run()}
            mode={<ModeSwitch mode="one" onChange={setMode} />}
            names={holdings.names}
            folded={formFolded}
            onFold={setFolded}
          />
          <div className="min-w-0">
            {runId
              ? <RunPane runId={runId} refill={hasPrefill(link)} onResult={onResult} onRetry={onRetry} progressRef={progressRef} />
              : <StartPane holdings={holdings} desk={desk} typed={form.ticker} previous={lastRun()} />}
          </div>
        </div>
      )}
      {tab === 'sweep' && <SweepTab presets={presetList} presetsProblem={presetsProblem} holdings={holdings} desk={desk} demo={demo} />}
      {tab === 'history' && <HistoryTab readOnlyReason={readOnlyReason} />}
      {tab === 'data' && <DataTab readOnlyReason={readOnlyReason} today={today} />}
      {tab === 'strategies' && (
        <StrategiesTab
          onUse={(id) => {
            setForm((current) => ({ ...current, method: { kind: 'strategy', id }, params: {} }))
            setNotes([])
            setConversions({})
            setParams(new URLSearchParams())
          }}
        />
      )}
    </Page>
  )
}
