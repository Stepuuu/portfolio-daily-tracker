// What the bar needs to run: the form (features/backtest/draft.ts), the library of methods, what the service says before a run, and the
// start itself. A run it starts opens at its own address and replaces the one on screen.
import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useAppMode } from '@/components/shell/useAppMode'
import { toast } from '@/components/ui'
import type { LibraryItem, Note, Preflight, RunBody3, RunResult3, Setting } from '@/features/backtest/contract'
import { useDraft } from '@/features/backtest/draft'
import {
  buildBody3, changedChips, currencyFor, defaultMethod3, formFromRequest, formFromRun, methodOf, sameStock, shortFor, withFix, type ChipKey, type FieldErrors3, type FieldKey3, type Form3,
} from '@/features/backtest/form3'
import { bodyWith, draftId, isDraft, textOfRequest, textOfRun, withOwn, type OwnText } from '@/features/backtest/own3'
import { refusalErrors, runPath } from '@/features/backtest/model'
import { LIBRARY_KEY, fetchLibrary, preflightKey, preflightRun, refusal, startRun3 } from '@/services/backtest'
import { here, useDebounced, useKeptPress } from '../hooks'
import { t, tc } from '@/lib/i18n'

export interface RunControl {
  form: Form3
  library: LibraryItem[]
  /** Why the methods could not be read; null when they were. */
  libraryProblem: string | null
  retryLibrary: () => void
  method: LibraryItem | null
  currency: string
  /** Search by name with the person's holdings first; not in research-only mode, where only a code can be typed. */
  desk: boolean
  errors: FieldErrors3
  /** Chips that differ from the run on screen. */
  changed: Set<ChipKey>
  /** What the service says about the form as it is; null while it is being asked, or cannot be. */
  before: Preflight | null
  /** The settings the service would use, as far as it has said: for the grey text of empty fields. */
  usual: Setting[]
  set: (changes: Partial<Form3>) => void
  setParam: (key: string, value: string) => void
  /** Runs the form, or the one given, which also becomes the form. */
  run: (form?: Form3) => void
  starting: boolean
  /** The run cannot be started now, and why (shown on the button). */
  blocked: string | null
}

/** That of a page of 测策略, which can also ask for its own run once more. */
export interface PageControl extends RunControl {
  /** Runs again what the page's run was asked with, with these changes: about that run, whatever the bar holds by now. */
  again: (changes?: Partial<RunBody3>) => void
}

export interface RunControlOptions {
  /** The finished run on screen, and the id of the page's run: a new one takes its place. */
  shown?: RunResult3 | null
  runId?: string | null
  /** What the page's run was asked with, while it has no result, or for good when it failed. */
  request?: RunBody3 | null
  /** The link named a method that is missing or broken: nothing runs until another is chosen. */
  linkProblem?: string | null
}

const typedOnly = (errors: FieldErrors3): FieldErrors3 =>
  Object.fromEntries(Object.entries(errors).filter(([key]) => key !== 'ticker' && key !== 'method')) as FieldErrors3

export function useRunControl({ shown = null, runId = null, request = null, linkProblem = null }: RunControlOptions = {}): PageControl {
  const navigate = useNavigate()
  const { mode, unknown } = useAppMode()
  const { form, formOf, own, change, replace, began } = useDraft()
  const libraryQuery = useQuery({ queryKey: LIBRARY_KEY, queryFn: ({ signal }) => fetchLibrary(signal), staleTime: 60_000 })
  const stored = useMemo(() => libraryQuery.data?.items ?? [], [libraryQuery.data])
  // A text that is not among the stored strategies stands in the list by its name, as long as the bar is about its run.
  const library = useMemo(() => withOwn(stored, own), [stored, own])
  const [asked, setAsked] = useState(false)
  const [refused, setRefused] = useState<FieldErrors3>({})
  const [starting, setStarting] = useState(false)

  // A run opened from a list, a link or with Back fills the form with its settings, once; the person's edits stay theirs.
  useEffect(() => {
    if (!shown) return
    if (formOf !== shown.run_id) return replace(formFromRun(shown), shown.run_id, textOfRun(shown))
    // The run was made from the form: its text has one id from now on, also when it was asked for by another.
    if (isDraft(form.method?.id) && draftId(shown)) replace({ ...form, method: formFromRun(shown).method }, shown.run_id, textOfRun(shown))
  }, [shown?.run_id])
  // So does one without a result: the bar and what the page says about a failure are then about the same stock.
  const asking = !shown && runId !== null && request !== null
  useEffect(() => {
    if (asking && formOf !== runId) replace(formFromRequest(request!, runId!), runId!, textOfRequest(request!, runId!))
  }, [asking, runId])
  // Only where a run is begun: a run that is there says itself what it was made with, and when it does not, nothing is put in its place.
  useEffect(() => {
    if (library.length && !useDraft.getState().form.method && !linkProblem && runId === null) change({ method: defaultMethod3(library) })
  }, [library])

  const built = useMemo(() => buildBody3(form, library), [form, library])
  const typed = built.ok ? {} : asked ? built.errors : typedOnly(built.errors)
  const changed = useMemo(() => (shown ? changedChips(form, formFromRun(shown), library, shown.settings) : new Set<ChipKey>()), [form, shown, library])

  // The service is asked about a form that is complete and is not the one on screen already.
  const body = useMemo(() => (built.ok && (!shown || changed.size > 0) ? bodyWith(built.body, stored, own) : null), [built, shown === null, changed, stored, own])
  const settled = useDebounced(body, 250)
  const preflight = useQuery({
    queryKey: preflightKey(settled ?? { ticker: '' }), queryFn: ({ signal }) => preflightRun(settled as RunBody3, signal), enabled: Boolean(settled), staleTime: 30_000,
    retry: false, placeholderData: keepPreviousData,
  })
  const answered = settled !== null && settled === body && !preflight.isPlaceholderData
  const before = answered ? preflight.data ?? null : null
  const bad = before?.notes.find(({ status }) => status === 'bad') ?? null
  // What the service cannot use is said at once, not after a click on 运行: above all a code it does not know.
  const method = methodOf(library, form.method)
  const refusedBefore = useMemo(() => {
    const problem = answered && preflight.isError ? refusal(preflight.error) : null
    return problem?.status !== undefined && problem.status >= 400 && problem.status < 500 && problem.status !== 429 ? refusalErrors(problem, method?.params ?? []) : {}
  }, [answered, preflight.error, method])
  // It has one code and one name for a stock, whatever was typed (700, aapl, 腾讯).
  useEffect(() => {
    if (!before) return
    const name = before.name && before.name !== before.ticker ? before.name : null
    if (!sameStock(before.ticker, form.ticker)) change({ ticker: before.ticker, name })
    else if (name && !form.name) change({ name })
  }, [before])
  // The run made from the form brings the full code of a short one, and the name: with a link, or a quick press, the service was not asked before.
  useEffect(() => {
    if (!shown) return
    const { ticker, name = null } = shown.facts
    if (shortFor(form.ticker, ticker)) change({ ticker, name: name ?? form.name })
    else if (name && !form.name && sameStock(ticker, form.ticker)) change({ name })
  }, [shown?.run_id, form.name])
  // Another stock or method has other defaults than the run on screen.
  const usual = before?.settings ?? (shown && !changed.has('ticker') && !changed.has('method') ? shown.settings : [])

  const set = (changes: Partial<Form3>) => {
    setRefused({})
    change(changes)
  }
  // Pressed while the methods are still being read, 运行 waits for them (and for the link that fills the form with one).
  const early = useKeptPress(library.length > 0 || libraryQuery.isError, () => run())
  const run = (given?: Form3, text: OwnText | null = own) => {
    if (given) replace(given, undefined, text)
    if (!library.length && !libraryQuery.isError) return early.press()
    const built = buildBody3(given ?? form, withOwn(stored, text))
    setAsked(!built.ok)
    if (built.ok) void start(bodyWith(built.body, stored, text), given ?? form)
  }
  const start = async (body: RunBody3, of: Form3) => {
    if (starting) return
    setRefused({})
    setStarting(true)
    const still = here()
    try {
      // While the mode cannot be read (it may be a demo) the run is made but not kept.
      const { run_id } = await startRun3({ ...body, ...(unknown && { save: false }), ...(runId && { replaces: runId }) })
      began(run_id)
      if (still()) navigate(runPath(run_id))
      else toast.success(t('回测已经开始'), { action: { label: tc('toast', '查看'), onClick: () => navigate(runPath(run_id)) } })
    } catch (exc) {
      const problem = refusal(exc)
      if (still()) setRefused(refusalErrors(problem, methodOf(library, of.method)?.params ?? []))
      else toast.warn(t('回测没有开始：{message}', { message: problem.message }))
    } finally {
      setStarting(false)
    }
  }
  const again = (changes: Partial<RunBody3> = {}) => {
    // A run with a result says itself what it was made with, and what was left to the service then.
    if (!request) return shown ? run(withFix(formFromRun(shown), changes) ?? undefined, textOfRun(shown)) : run()
    const body = { ...request, ...changes, params: { ...request.params, ...changes.params } }
    const next = { ...formFromRequest(body, runId ?? ''), name: sameStock(body.ticker, form.ticker) ? form.name : null }
    replace(next, undefined, textOfRequest(body, runId ?? ''))
    void start(body, next)
  }
  return {
    form, library, method, // The run on screen knows the currency of its own stock.
    currency: before?.currency ?? (shown && !changed.has('ticker') ? shown.currency : currencyFor(form.ticker)), desk: mode === 'full' || mode === 'demo',
    libraryProblem: libraryQuery.isError && !libraryQuery.data ? refusal(libraryQuery.error).message : null, retryLibrary: () => void libraryQuery.refetch(),
    errors: { ...typed, ...refusedBefore, ...refused }, changed, before, usual, set, setParam: (key, value) => set({ params: { ...form.params, [key]: value } }),
    run: (given) => run(given), again, starting: starting || early.waiting, blocked: bad?.text ?? null,
  }
}

/** The one line under the bar: what was refused, else the gravest note of the service with its remedy. */
export function barNote(control: Pick<RunControl, 'errors' | 'before' | 'form'>): { text: string; note: Note | null; fixed: Form3 | null } | null {
  const error = (Object.keys(control.errors) as FieldKey3[]).map((key) => control.errors[key]).find(Boolean)
  if (error) return { text: error, note: null, fixed: null }
  const notes = control.before?.notes ?? []
  const note = notes.find(({ status }) => status === 'bad') ?? notes.find(({ status }) => status === 'warn') ?? null
  return note && { text: note.text, note, fixed: note.fix ? withFix(control.form, note.fix.set) : null }
}
