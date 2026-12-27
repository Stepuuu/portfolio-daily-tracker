// 研究 › 回测 › 一次结果 (/backtest/runs/<id>): the bar it was made with, figures and checks beside the chart, and the details under them
// (?view=). A new run from the bar opens at its own address; until it is there, this one stays on screen, dimmed. When it is there, the
// one before is laid over it as a thin line with what was changed and what that did, until it is closed.
import { useEffect, useRef, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Button, toast } from '@/components/ui'
import { useAppMode } from '@/components/shell/useAppMode'
import { usePageTitle } from '@/components/shell/usePageTitle'
import { comparePath, hasPrefill, newAddress, parseLink, runPath } from '@/features/backtest/model'
import type { RunResult3 } from '@/features/backtest/contract'
import { useDraft } from '@/features/backtest/draft'
import { sameStock } from '@/features/backtest/bars3'
import { formFromRequest, formFromRun, methodOf } from '@/features/backtest/form3'
import { isDraft } from '@/features/backtest/own3'
import { searchAfter } from '@/features/backtest/search3'
import { fetchStrategyFile, fileKey } from '@/services/backtest'
import { BacktestFrame } from '@/components/backtest/shared/BacktestFrame'
import type { Stretch } from '@/components/backtest/shared/LinkedChart'
import { DataChangedNotice, LegacyNotice, NoTradesNote, NotKeptNotice, OnlyTriedNote } from '@/components/backtest/shared/PageStates'
import { ResultTop } from '@/components/backtest/shared/ResultTop'
import { RunBar } from '@/components/backtest/shared/RunBar'
import { RunView, isWorking } from '@/components/backtest/shared/RunState'
import { askedTitle, runTitle, usePreviousRun, useRun3, useShownRun } from '@/components/backtest/shared/useRun3'
import { useKeep, useRerun, useStar } from '@/components/backtest/shared/useRunActions'
import { useRunControl } from '@/components/backtest/shared/useRunControl'
import { editorHref, useEditText } from '@/components/backtest/result/Code'
import { Details } from '@/components/backtest/result/Details'
import { useChartInView } from '@/components/backtest/result/jump'
import { BackDown, LastRun, TradeSteps } from '@/components/backtest/result/LastRun'
import { useSpace } from '@/components/backtest/shared/space'
import { t } from '@/lib/i18n'

/** What is marked on the chart: a trade or a stretch of days, of one run. */
type Mark = { run: string; no: number } | { run: string; stretch: Stretch }

export default function BacktestResult() {
  const { id = '' } = useParams()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const run = useRun3(id)
  const { result, snapshot } = run
  const asked = result ? null : snapshot?.request ?? null
  const control = useRunControl({ shown: result, runId: id, request: asked })
  const previous = usePreviousRun(id, result?.facts.ticker)
  const star = useStar(result ? snapshot : null)
  const { busy, rerun } = useRerun()
  const kept = useKeep(id)
  const edit = useEditText()
  const { readOnlyReason } = useAppMode()

  // The address of a record that a later run of the same settings replaced leads to that run.
  const newer = run.error?.replaced_by ?? null
  useEffect(() => {
    if (!newer) return
    toast.info(t('同样的设定后来又跑过一次，这里是新的那一次。'))
    navigate(runPath(newer), { replace: true })
  }, [newer])

  // The heading names the run of this address, also while it has no result; what is still on screen below is then another one.
  const about = result ?? (asked ? null : run.before)
  const method = about ? methodOf(control.library, formFromRun(about).method) : null
  const form = asked ? formFromRequest(asked, id) : null
  const name = form && sameStock(form.ticker, control.form.ticker) ? control.form.name : null
  const title = about ? runTitle(about, method?.name ?? null) : form && asked ? askedTitle(asked, name, methodOf(control.library, form.method)) : ''
  useShownRun(result, title)
  usePageTitle(title || null)

  const running = isWorking(run)
  // A run that was made here, on the same stock, is compared with the one before it without being asked to.
  const made = useRef<string | null>(null)
  if (running) made.current = id
  const comparable = result !== null && made.current === id && previous.mark !== null
  useEffect(() => {
    if (!comparable) return
    made.current = null
    useDraft.getState().setOverlay(true)
  }, [comparable, id])

  // An address can say what the run was made with beside its id (features/backtest/model.ts): offered when the run is gone.
  const prefill = hasPrefill(parseLink(params)) ? `/backtest?${params.toString()}` : null
  const ownFile = control.form.method?.id.startsWith('custom:') ? control.form.method.id : asked?.file_id ?? null
  // The lines around the wrong one, for code of one's own.
  const failedFile = snapshot?.status === 'failed' && snapshot.problem?.line && control.form.method?.id === ownFile ? ownFile : null
  const file = useQuery({ queryKey: fileKey(failedFile ?? ''), queryFn: ({ signal }) => fetchStrategyFile(failedFile!, signal), enabled: failedFile !== null, retry: false })
  // A text that was only tried is in what the run was asked with, whatever its file says.
  const triedCode = snapshot?.status === 'failed' && snapshot.problem?.line ? asked?.code ?? null : null
  const failedCode = triedCode ?? (failedFile && file.data?.kind === 'code' ? file.data.code : null)
  const dataHref = (ticker: string) => `/backtest/data?ticker=${encodeURIComponent(ticker)}`

  return (
    <BacktestFrame
      place="run"
      bar={(
        <RunBar
          control={control} said={snapshot?.status === 'failed' ? snapshot.error?.message : null} running={running} snapshot={snapshot} onStop={() => void run.stop()} star={star}
          previous={previous} compareHref={result && comparePath(previous.mark ? [previous.mark.id, id] : [id])}
        />
      )}
    >
      <h1 className="sr-only">{title || t('回测结果')}</h1>
      <RunView
        run={run} code={failedCode} onRetry={() => control.again()} onData={() => navigate(dataHref(control.form.ticker))}
        onCode={() => navigate(ownFile ? editorHref(ownFile) : '/backtest/write')}
        onLine={triedCode !== null ? (line) => edit({ source: { kind: 'code', code: triedCode }, name: method?.name, run_id: id }, line) : failedFile ? (line) => navigate(editorHref(failedFile, line)) : undefined}
        onFix={(fix) => control.again(fix.set)}
        goneAction={prefill && newAddress(params) === null ? <Button size="sm" onClick={() => navigate(prefill)}>{t('按同样的设定再做一次')}</Button> : undefined}
      >
        {(shown, live) => (
          <>
            {shown.era === 'legacy' && <LegacyNotice busy={busy} onRerun={() => rerun(shown.run_id, 'real')} />}
            {live && snapshot?.save_note && <NotKeptNotice text={snapshot.save_note} busy={kept.busy} onKeep={kept.keep} readOnlyReason={readOnlyReason} />}
            {live && snapshot && !snapshot.save_note && snapshot.saved_to_history === false && !shown.manifest?.demo && <OnlyTriedNote busy={kept.busy} onKeep={kept.keep} readOnlyReason={readOnlyReason} />}
            {live && snapshot?.data_changed && <DataChangedNotice days={snapshot.data_changed.days} busy={busy} onRerun={() => rerun(id)} onDays={() => navigate(dataHref(shown.facts.ticker))} />}
            <Shown
              result={shown} live={live} previous={live && previous.on ? previous : null}
              onFix={live && !running ? (set) => control.again(set) : undefined}
              onChecks={live && run.finish ? { ...run.finish, disabledReason: readOnlyReason } : null}
              onChange={() => {
                if (isDraft(control.form.method?.id)) edit({ source: shown.source, name: shown.facts.strategy?.name, run_id: shown.run_id })
                else if (control.form.method && !method?.builtin) navigate(editorHref(control.form.method.id))
                else (document.querySelector<HTMLElement>('[data-chip^="param:"]') ?? document.querySelector<HTMLElement>('[data-chip=method]'))?.click()
              }}
              details={{ snapshot: live ? snapshot : null, checking: run.checking, method }}
            />
          </>
        )}
      </RunView>
    </BacktestFrame>
  )
}

/** A finished result: its first screen and its details, tied by what is marked on the chart. */
function Shown({ result, live, previous, onChange, onChecks, onFix, details }: {
  result: RunResult3
  live: boolean
  previous: ReturnType<typeof usePreviousRun> | null
  onChange: () => void
  onChecks: Parameters<typeof ResultTop>[0]['onChecks']
  onFix: Parameters<typeof ResultTop>[0]['onFix']
  details: Pick<Parameters<typeof Details>[0], 'snapshot' | 'checking' | 'method'>
}) {
  const space = useSpace()
  const phone = space === 'phone'
  const wide = space === 'wide'
  const [mark, setMark] = useState<Mark | null>(null)
  const { show, back } = useChartInView()
  const mine = live && mark?.run === result.run_id ? mark : null
  const selected = mine && 'no' in mine ? mine.no : null
  const stretch = mine && 'stretch' in mine ? mine.stretch : null
  const select = (no: number | null) => setMark(no === null ? null : { run: result.run_id, no })
  // Escape takes the mark away wherever the focus is; what is open over the page closes first, and typing is left alone.
  const marked = mine !== null
  useEffect(() => {
    if (!marked) return
    const onKey = (event: KeyboardEvent) => {
      const typing = event.target instanceof HTMLElement && event.target.closest('input, textarea, select, [role=dialog]')
      if (event.key === 'Escape' && !event.defaultPrevented && !typing) setMark(null)
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [marked])
  const overlay = previous?.result && previous.mark ? { title: previous.mark.title, series: previous.result.series } : null
  const compared = previous?.result && overlay && !mine ? <LastRun now={result} before={previous.result} onClose={previous.toggle} own={!wide} phone={phone} /> : null
  const tools = selected !== null ? <TradeSteps result={result} selected={selected} onSelect={select} back={back} phone={phone} />
    : stretch && back ? <BackDown back={back} phone={phone} /> : wide ? compared : null
  const none = result.trades.length === 0 && result.era === 'current'
  // A run on days one knows says nothing about other days: from here it is one click to the test that does.
  const open = result.era === 'current' && !none && result.trust.checks.some(({ id, status }) => id === 'out_of_sample' && status === 'skipped')
  // A text that is not stored cannot be searched with: the search names its method by its file.
  const stored = details.method && !isDraft(details.method.id) ? details.method : null
  const search = open ? searchAfter(formFromRun(result), stored) : null
  const next = search ? { label: t('用没见过的日子检验'), to: search } : null
  return (
    <>
      <ResultTop result={result} next={next} onChecks={onChecks} onFix={onFix} previous={overlay} selected={selected} onSelect={select} stretch={stretch} onStretchEnd={() => setMark(null)} tools={tools}>
        {none && <NoTradesNote conditions={result.conditions} unfilled={result.unfilled.length} onChange={onChange} />}
        {!wide && compared}
      </ResultTop>
      <Details
        result={result} selected={selected} {...details}
        onSelect={(no) => { select(no); if (no !== null) show() }}
        onDays={(next) => { setMark({ run: result.run_id, stretch: next }); show() }}
      />
    </>
  )
}
