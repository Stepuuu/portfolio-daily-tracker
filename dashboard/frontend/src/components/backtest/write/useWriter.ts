// The work of the page: which strategy is open, what the service says about it, saving, trying, and what stands in the way. The texts themselves
// are in drafts.ts; here they meet the service. One rule runs through it: nothing that was typed is thrown away without the person saying so.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query'
import { useAppMode } from '@/components/shell/useAppMode'
import { toast } from '@/components/ui'
import { useLatest } from '@/components/ui/hooks'
import type { CheckAnswer, Library, LibraryItem, Param, Problem, RuleSpec, RunBody3, RunResult3, RunSnapshot3, SourceBody, StrategyFile, StrategyTemplate } from '@/features/backtest/contract'
import { useDraft } from '@/features/backtest/draft'
import { buildBody3, changedChips, formFromRun, methodRef, type ChipKey, type FieldErrors3, type Form3 } from '@/features/backtest/form3'
import { refusalErrors } from '@/features/backtest/model'
import { emptyRule, problemsByPlace, specOf, type RuleForm, type RuleRead, type Table } from '@/features/backtest/rules3'
import { currencyOf } from '@/features/market/format'
import {
  HISTORY_KEY, LIBRARY_KEY, checkStrategy, createStrategy, deleteStrategy, fetchLibrary, fetchRunPage, fetchStrategyFile, fileKey, forgetStrategyDraft, preflightKey, preflightRun, refusal, runPageKey, saveRun,
  saveStrategy, startRun3, versionsKey, type ApiRefusal,
} from '@/services/backtest'
import { t, tc } from '@/lib/i18n'
import { useDebounced } from '../hooks'
import type { RunControl } from '../shared/useRunControl'
import { useRun3, type Run3 } from '../shared/useRun3'
import { asSaved, nameless, renamed, shortHash } from './codeText'
import {
  NO_RUNS, forgetWork, freeName, isDirty, isNew, nameOf, partsOf, runsOf, tableOf, textOf, useWrite, workFromCode, workFromFile, workFromRule, workFromTemplate, type Way, type Work,
} from './drafts'
import { moveFile } from './editorSetup.lazy'
import { whatChanged } from './whatChanged'

export interface Conflict { id: string; current: StrategyFile }

export interface Writer {
  library: Library | undefined
  libraryProblem: ApiRefusal | null
  retryLibrary: () => void
  table: Table
  templates: StrategyTemplate[]
  own: LibraryItem[]
  /** Strategies with a text that is not in their file, and those that were never saved. */
  works: Record<string, Work>
  work: Work | null
  /** The open file is being read, or could not be. */
  opening: boolean
  openProblem: ApiRefusal | null
  retryOpen: () => void
  open: (id: string) => void
  openTemplate: (id: string, as?: Way) => void
  startNew: (way: Way) => void
  copy: (id: string) => Promise<void>
  rename: (id: string, name: string) => Promise<void>
  remove: (id: string) => void
  /** Gives up what is not saved. */
  discard: () => void
  edit: (changes: Partial<Work>) => void
  setRule: (rule: RuleForm) => void
  toCode: () => void
  /** Own code may be written and run here; else why not. */
  codeAllowed: boolean
  codeReason: string | null
  /** What own code may do on this machine, in the words of the service. */
  codeRights: string | null
  readOnlyReason: string | undefined

  read: RuleRead | null
  check: CheckAnswer | null
  problems: Problem[]
  params: Param[]
  sourceNow: SourceBody | null
  /** The text of a strategy is the one its last good result was made with. */
  asRun: (id: string) => boolean

  dirty: boolean
  saving: boolean
  /** What the last save was refused for. */
  refused: Problem | null
  /** The file was opened with a text of an earlier visit that could not be saved: why not, and since when. */
  leftOver: { problem: Problem; saved_at: string } | null
  conflict: Conflict | null
  resolve: (how: 'mine' | 'theirs' | 'both' | 'later') => void
  save: () => Promise<boolean>
  /** ⌘S: save, and show what comes out. */
  saveAndTry: () => void
  restore: (source: SourceBody) => void

  control: RunControl
  run: Run3
  /** The result to show: this one's, or the last good one of the same strategy, dimmed. */
  shown: RunResult3 | null
  live: boolean
  /** The figures belong to a text that has been changed since. */
  stale: boolean
  /** The good run before the one on screen, when both are about the same stock, days and money. */
  before: RunResult3 | null
  /** What is different about that run, or about the last good one when the two cannot stand side by side; null: nothing to tell. */
  changes: { parts: string[]; total_return: number | null; same: boolean } | null
  /** Whether the run on screen is in 记录: kept, not kept, or null where nothing is kept (the demo). */
  kept: boolean | null
  keeping: boolean
  /** 存进记录: a run of a text that is not saved is kept only when it is asked for. */
  keep: () => void
  /** The run on screen is about prices of then: they were downloaded again since (`days` of them differ), or there are later ones, stored up to
   *  `stored` or not downloaded yet (null). `day` is the last one it knows. */
  outdated: { why: 'changed'; days: number | null } | { why: 'more'; day: string; stored: string | null } | null
  /** The stock the open strategy was tried on last, from the records: this browser may not know it. */
  lastTicker: string | null
  /** The stored result of the strategy that was just opened is on its way: the bar is filled from it. */
  finding: boolean
  runProblem: Problem | null
  startProblem: string | null
  /** A try begins by itself in a moment, after a change of the person. */
  soon: boolean
  /** Counts what the person asked for: a save or a try, not those that begin by themselves. */
  asked: number
  tryNow: () => void
}

const NO_ITEMS: LibraryItem[] = []
const NO_PROBLEMS: Problem[] = []

/** The text without its name. */
const textSent = (source: SourceBody): string => (source.kind === 'code' ? nameless(source.code) : JSON.stringify({ ...source.rule, name: '' }))

/** What a result belongs to: "<text>.<settings>". The name is not part of it, and neither is whether the text was saved. */
function keyOf(source: SourceBody, body: RunBody3): string {
  const { ticker, params, period, start_date, end_date, strategy: _strategy, ...rest } = body
  return `${shortHash(textSent(source))}.${shortHash(JSON.stringify([ticker, params ?? {}, period, start_date, end_date, rest]))}`
}
const textKey = (key: string) => key.split('.')[0]
/** What is sent of a draft; null for a rule that is not complete. */
const sourceOf = (work: Work, spec: RuleSpec | null): SourceBody | null => (work.kind === 'code' ? { kind: 'code', code: asSaved(work.code) } : spec ? { kind: 'rule', rule: spec } : null)

/** The rule a question about a stock is asked with: it needs no code and no warm-up. */
const PLAIN: RuleSpec = { version: 2, name: '', entry: { rule: 'always' }, exits: [], position_pct: 100 }

export function useWriter(asked: { file: string | null; template: string | null }, onOpen: (id: string | null) => void): Writer {
  const client = useQueryClient()
  const { mode, unknown, readOnlyReason } = useAppMode()
  const state = useWrite()
  const { works, open: openId, leaving } = state
  const libraryQuery = useQuery({ queryKey: LIBRARY_KEY, queryFn: ({ signal }) => fetchLibrary(signal), staleTime: 30_000 })
  const library = libraryQuery.data
  const table = useMemo(() => tableOf(library), [library])
  const templates = useMemo(() => library?.templates ?? [], [library])
  const own = useMemo(() => inPlace(ownFiles(library?.items ?? NO_ITEMS)).filter(({ id }) => !leaving.includes(id)), [library, leaving])
  const codeAllowed = library?.code.allowed ?? false
  const names = useMemo(() => [...own.map(({ name }) => name), ...Object.values(works).map(nameOf)], [own, works])

  // -- opening

  // Opening runs nothing: what is stored of the strategy is shown, with the bar as that run was made. Only what the person changes from then on
  // is tried by itself; `changed` is the strategy they changed, or began.
  const [changedId, setChangedId] = useState<string | null>(null)
  const filled = useRef<string | null>(null)
  const openRef = useLatest(onOpen)
  const show = useCallback((id: string | null) => {
    setChangedId(null)
    filled.current = null
    useWrite.getState().show(id)
    openRef.current(id)
  }, [openRef])
  const start = useCallback((work: Work, byHand = true) => {
    useWrite.getState().put(work)
    show(work.id)
    if (byHand) setChangedId(work.id)
  }, [show])

  const openTemplate = useCallback((id: string, as: Way = useWrite.getState().way, byHand = true) => {
    const template = templates.find((item) => item.id === id)
    if (!template) return
    const untouched = Object.values(useWrite.getState().works).find((item) => isNew(item) && !item.touched)
    const taken = names.filter((name) => name !== (untouched && nameOf(untouched)))
    if (as !== useWrite.getState().way) useWrite.getState().set({ way: as })
    start(workFromTemplate(template, as === 'code' && codeAllowed ? 'code' : 'rule', freeName(template.name, taken), table), byHand)
  }, [templates, names, codeAllowed, table, start])

  const startNew = (kind: Way, byHand = true) => {
    const name = freeName(tc('name', '我的策略'), names)
    if (kind === 'rule') start({ ...workFromRule(emptyRule(table, name), name), touched: false }, byHand)
    else start({ ...workFromCode(emptyCode(), name), touched: false }, byHand)
    state.set({ way: kind })
  }

  // What the address asks for, else what was open the last time, else something that works: one's own newest, or the first template.
  const begun = useRef(false)
  const file = asked.file
  useEffect(() => {
    if (!library || begun.current) return
    begun.current = true
    const known = (id: string | null) => Boolean(id) && (Boolean(works[id!]) || own.some((item) => item.id === id))
    const template = templates.find(({ id }) => id === asked.template)
    if (template) return openTemplate(template.id, undefined, false)
    if (known(file)) return show(file)
    if (known(openId)) return show(openId)
    const newest = own[0]
    if (newest) return show(newest.id)
    if (templates.length) return openTemplate((templates.find(({ id }) => id === 'sma') ?? templates[0]).id, undefined, false)
    startNew('rule', false)
  }, [library])
  // Back and forward in the browser, and links from other pages.
  useEffect(() => {
    if (begun.current && file && file !== openId && (works[file] || own.some(({ id }) => id === file))) {
      setChangedId(null)
      filled.current = null
      useWrite.getState().show(file)
    }
  }, [file])

  const work = openId ? works[openId] ?? null : null
  const saved = Boolean(openId) && !openId!.startsWith('new:')
  const fileQuery = useQuery({
    queryKey: fileKey(openId ?? ''), queryFn: ({ signal }) => fetchStrategyFile(openId!, signal), enabled: saved && library !== undefined, staleTime: 5_000, refetchOnWindowFocus: true, retry: false,
  })
  const answer = fileQuery.data
  useEffect(() => {
    if (!answer || answer.id !== openId) return
    const now = useWrite.getState().works[answer.id]
    const fresh = workFromFile(answer, table)
    // Nothing of one's own here: the file as it is, also when another tab has saved it since.
    if (!now || (!isDirty(now) && now.base?.sha256 !== answer.sha256)) useWrite.getState().put({ ...fresh, params: now?.params ?? {} })
  }, [answer, openId, table])
  /** Somebody else has saved this file since the changes here began. */
  const behind = Boolean(work && answer && work.base && answer.id === work.id && answer.sha256 !== work.base.sha256 && isDirty(work))

  // -- what it says

  const read = useMemo(() => (work?.kind === 'rule' && work.rule ? specOf(work.rule, table) : null), [work?.kind, work?.rule, table])
  const sourceNow = useMemo((): SourceBody | null => (work ? sourceOf(work, read?.spec ?? null) : null), [work?.kind, work?.code, read])
  const settledSource = useDebounced(sourceNow, work?.kind === 'code' ? 600 : 200)
  const checkQuery = useQuery({
    queryKey: ['backtest', 'check', settledSource] as const, queryFn: ({ signal }) => checkStrategy(settledSource!, signal), enabled: settledSource !== null, staleTime: Infinity,
    gcTime: 60_000, retry: false, placeholderData: keepPreviousData,
  })
  const checkOf = settledSource && settledSource.kind === work?.kind && checkQuery.data ? checkQuery.data : null
  const settled = settledSource === sourceNow && !checkQuery.isPlaceholderData
  const [refused, setRefused] = useState<{ id: string; text: string; problem: Problem } | null>(null)
  const refusedNow = refused && work && refused.id === work.id && refused.text === textOf(work) ? refused.problem : null
  const problems = checkOf?.problems ?? NO_PROBLEMS
  const params = checkOf?.params ?? (work && answer?.id === work.id && answer.kind === work.kind ? answer.params : null) ?? []

  const edit = useCallback((changes: Partial<Work>) => {
    if (!openId) return
    setChangedId(openId)
    useWrite.getState().edit(openId, changes)
  }, [openId])

  // -- saving

  const [saving, setSaving] = useState(false)
  const [conflict, setConflict] = useState<Conflict | null>(null)
  /** Files whose last text could not be saved: the service keeps that text until the file is saved again. */
  const refusedFiles = useRef(new Set<string>())
  const dirty = work !== null && isDirty(work)

  /** The file as the service has it now, with whatever was typed while it was being saved. */
  const took = (id: string, sent: Work, answered: StrategyFile) => {
    const fresh = workFromFile(answered, table)
    const now = useWrite.getState().works[id] ?? sent
    const typedOn = textOf(now) !== textOf(sent)
    // The service may have written the name into the text; the ids of a rule's lines stay, so the cursor does too.
    const next: Work = typedOn ? { ...now, id: answered.id, base: fresh.base } : { ...fresh, rule: now.rule && textOf(now) === fresh.base!.text ? now.rule : fresh.rule, params: now.params, touched: false }
    client.setQueryData(fileKey(answered.id), answered)
    moveFile(id, answered.id)
    useWrite.getState().settle(id, next)
    setChangedId((old) => (old === id ? answered.id : old))
    if (answered.id !== id) openRef.current(answered.id)
    void client.invalidateQueries({ queryKey: LIBRARY_KEY })
    void client.invalidateQueries({ queryKey: versionsKey(answered.id) })
    try { localStorage.setItem('pdt.backtest.saved', `${answered.id}|${answered.sha256}|${Date.now()}`) } catch { /* Other tabs find out when they are looked at. */ }
  }

  const saveWork = async (sent: Work, base = sent.base?.sha256, note?: string): Promise<boolean> => {
    const spec = sent.kind === 'rule' && sent.rule ? specOf(sent.rule, table).spec : null
    if (sent.kind === 'rule' && !spec) return false
    const body: SourceBody = sent.kind === 'code' ? { kind: 'code', code: asSaved(sent.code) } : { kind: 'rule', rule: spec! }
    setSaving(true)
    try {
      const answered = base ? await saveStrategy(sent.id, { ...body, base_sha256: base, ...(note && { note }) }) : await createStrategy({ ...body, name: nameOf(sent) })
      setRefused(null)
      refusedFiles.current.delete(sent.id)
      took(sent.id, sent, answered)
      return true
    } catch (exc) {
      const found = refusal(exc)
      if (found.status === 409 && found.current) setConflict({ id: sent.id, current: found.current })
      else if (found.problem) {
        setRefused({ id: sent.id, text: textOf(sent), problem: found.problem })
        refusedFiles.current.add(sent.id)
      }
      else if (found.status === 404 && base) {
        // The file is gone: the text becomes a new one, it is not lost with it.
        const again: Work = { ...sent, id: `new:${Date.now().toString(36)}`, base: null, touched: true }
        moveFile(sent.id, again.id)
        useWrite.getState().settle(sent.id, again)
        openRef.current(again.id)
        toast.warn(t('这个策略已经被删除了。你的内容还在这里，再保存一次就是一个新的策略。'))
      } else toast.warn(t('没有保存：{message}', { message: found.message }))
      return false
    } finally {
      setSaving(false)
    }
  }

  /** The text that could not be saved is given up; the file itself stays as it is. */
  const forgetDraft = () => {
    if (!work?.base || !answer || answer.id !== work.id || !(answer.draft || refusedFiles.current.has(work.id))) return
    refusedFiles.current.delete(work.id)
    void forgetStrategyDraft(work.id).then((answered) => client.setQueryData(fileKey(answered.id), answered), () => { /* It is offered once more the next time the file is opened. */ })
  }
  const leftOver = work && dirty && answer?.draft && answer.id === work.id && !refusedFiles.current.has(work.id) ? answer.draft : null

  const save = async (): Promise<boolean> => {
    if (!work || saving) return false
    if (!isDirty(work) && !isNew(work)) {
      forgetDraft()
      return true
    }
    if (behind && answer) {
      setConflict({ id: work.id, current: answer })
      return false
    }
    return saveWork(work)
  }

  const resolve: Writer['resolve'] = (how) => {
    const found = conflict
    setConflict(null)
    const mine = found && useWrite.getState().works[found.id]
    if (!found || !mine || how === 'later') return
    client.setQueryData(fileKey(found.id), found.current)
    if (how === 'mine') void saveWork(mine, found.current.sha256).then((done) => { if (done) tryNow() })
    else if (how === 'both') {
      const name = freeName(nameOf(mine), names)
      const twin = mine.kind === 'code' ? workFromCode(mine.code, name) : workFromRule(mine.rule!, name)
      useWrite.getState().put({ ...workFromFile(found.current, table), params: mine.params })
      start(twin)
    } else {
      const theirs = workFromFile({ ...found.current, draft: null }, table)
      useWrite.getState().put({ ...theirs, params: mine.params })
      toast.info(t('用了那边存的内容'), { action: { label: t('撤销'), onClick: () => useWrite.getState().put({ ...mine, base: theirs.base, touched: true }) } })
    }
  }

  const discard = () => {
    if (!work) return
    const kept = work
    forgetWork(work.id, textOf(work))
    forgetDraft()
    setRefused(null)
    if (isNew(work)) {
      useWrite.getState().drop(work.id)
      const next = own[0]
      if (next) show(next.id)
      else if (templates.length) openTemplate(kept.template && templates.some(({ id }) => id === kept.template) ? kept.template : templates[0].id, undefined, false)
      else startNew('rule', false)
    } else if (answer) useWrite.getState().put({ ...workFromFile({ ...answer, draft: null }, table), params: work.params })
    toast.info(t('放弃了没保存的改动'), { action: { label: t('撤销'), onClick: () => { useWrite.getState().put({ ...kept, touched: true }); show(kept.id) } } })
  }

  const restore = (source: SourceBody) => {
    if (!work) return
    const kept = work
    const next: Work = { ...work, ...partsOf(source, table), touched: true, changed_at: Date.now() }
    useWrite.getState().put(next)
    void saveWork(next, work.base?.sha256, t('恢复的旧版本')).then((done) => {
      if (!done) return
      tryNow()
      toast.success(t('已经恢复成这一版'), { action: { label: t('撤销'), onClick: () => {
        const now = useWrite.getState().works[kept.id]
        const back: Work = { ...kept, base: now?.base ?? kept.base, touched: true, changed_at: Date.now() }
        useWrite.getState().put(back)
        void saveWork(back, back.base?.sha256).then((undone) => { if (undone) tryNow() })
      } } })
    })
  }

  // -- the list

  const bodyOf = async (id: string): Promise<{ parts: Pick<Work, 'kind' | 'code' | 'rule'>; name: string }> => {
    const here = useWrite.getState().works[id]
    if (here) return { parts: here, name: nameOf(here) }
    const found = await client.fetchQuery({ queryKey: fileKey(id), queryFn: () => fetchStrategyFile(id), staleTime: 5_000 })
    return { parts: partsOf(found, table), name: found.name }
  }
  const attempt = async (what: () => Promise<void>, failed: (message: string) => string) => {
    try { await what() } catch (exc) { toast.warn(failed(refusal(exc).message)) }
  }
  const copy = (id: string) => attempt(async () => {
    const { parts, name } = await bodyOf(id)
    const free = freeName(name, names)
    start(parts.kind === 'code' ? workFromCode(parts.code, free) : workFromRule(parts.rule!, free))
  }, (message) => t('没有复制成功：{message}', { message }))

  const rename = (id: string, name: string) => attempt(async () => {
    const wanted = name.trim().slice(0, 60)
    const { parts, name: old } = await bodyOf(id)
    if (!wanted || wanted === old) return
    const here = useWrite.getState().works[id]
    const next = parts.kind === 'code' ? { code: renamed(parts.code, wanted) } : { rule: { ...parts.rule!, name: wanted } }
    // With other changes waiting (or never saved) the name waits with them; else it is saved at once.
    if (here) useWrite.getState().edit(id, { ...next, name: wanted })
    if (!here || (!isDirty(here) && here.base)) {
      const found = here?.base ? { sha256: here.base.sha256 } : await fetchStrategyFile(id)
      const base: Work = { ...(here ?? workFromFile(await fetchStrategyFile(id), table)), ...next, name: wanted }
      await saveWork(base, found.sha256, t('改名'))
    }
  }, (message) => t('没有改名：{message}', { message }))

  const remove = (id: string) => {
    const item = own.find((found) => found.id === id)
    const kept = works[id]
    const name = kept ? nameOf(kept) : item?.name ?? ''
    if (openId === id) {
      const next = own.find((found) => found.id !== id)
      if (next) show(next.id)
      else if (templates.length) openTemplate(templates[0].id, undefined, false)
      else show(null)
    }
    if (id.startsWith('new:')) {
      useWrite.getState().drop(id)
      toast.info(t('已删除「{name}」', { name }), { action: { label: t('撤销'), onClick: () => { if (kept) { useWrite.getState().put({ ...kept, touched: true }); show(id) } } } })
      return
    }
    // The service is asked once 撤销 has gone, so that taking it back gives the same file with all its versions and runs.
    const { set } = useWrite.getState()
    set({ leaving: [...useWrite.getState().leaving, id] })
    const settle = () => set({ leaving: useWrite.getState().leaving.filter((other) => other !== id) })
    const go = () => {
      window.removeEventListener('pagehide', go)
      window.clearTimeout(timer)
      void deleteStrategy(id).then(async () => {
        useWrite.getState().drop(id)
        await client.invalidateQueries({ queryKey: LIBRARY_KEY })
        settle()
      }, (exc) => {
        settle()
        toast.warn(t('没有删除「{name}」：{message}', { name, message: refusal(exc).message }))
      })
    }
    const timer = window.setTimeout(go, UNDO_MS)
    window.addEventListener('pagehide', go)
    toast.info(t('已删除「{name}」', { name }), { duration: UNDO_MS - 500, action: { label: t('撤销'), onClick: () => {
      window.clearTimeout(timer)
      window.removeEventListener('pagehide', go)
      settle()
      show(id)
    } } })
  }

  const toCode = () => {
    if (!work || !checkOf?.python) return
    const template = templates.find(({ id }) => id === work.template)
    if (template && !work.touched) {
      useWrite.getState().drop(work.id)
      start(workFromTemplate(template, 'code', nameOf(work), table))
    } else start(workFromCode(checkOf.python, freeName(t('{name}（代码）', { name: nameOf(work) }), names)))
    state.set({ way: 'code' })
  }

  // -- trying it

  const { form, change } = useDraft()
  const runs = runsOf(state.runs, openId)
  const run = useRun3(runs.id)
  const [fieldErrors, setFieldErrors] = useState<FieldErrors3>({})
  const [startProblem, setStartProblem] = useState<string | null>(null)
  const [starting, setStarting] = useState(false)

  const item: LibraryItem = useMemo(() => ({
    id: openId ?? 'new', kind: work?.kind ?? 'rule', builtin: false, name: work ? nameOf(work) : '', summary: '', params: work?.kind === 'code' ? params : [], problem: null, sha256: null,
    updated_at: null, versions: 0, last_run: null,
  }), [openId, work, params])
  const runForm: Form3 = useMemo(() => ({ ...form, method: methodRef(item), params: work?.kind === 'code' ? work.params : {} }), [form, item, work?.kind, work?.params])
  const built = useMemo(() => buildBody3(runForm, [item]), [runForm, item])

  /** The body for a run of the text as it is, or null while the text or the bar cannot be sent. */
  const bodyFor = (source: SourceBody | null, unsaved: boolean): RunBody3 | null => {
    if (!built.ok || !source || !openId) return null
    const { strategy: _strategy, preset: _preset, ...rest } = built.body
    // A saved strategy says what it is, so its runs are kept: the service does that by itself. A text that is not saved is only tried.
    if (!unsaved) return { ...rest, strategy: openId }
    return { ...rest, ...(source.kind === 'code' ? { code: source.code } : { rule: source.rule }), ...(!openId.startsWith('new:') && { file_id: openId }), save: false }
  }
  /** What a result belongs to: the text and the settings, whether it was saved or not. */
  const nowKey = useMemo(() => (built.ok && sourceNow ? keyOf(sourceNow, built.body) : ''), [built, sourceNow])

  const asRun = (id: string): boolean => {
    const [item, ran] = [works[id], textKey(runsOf(state.runs, id).goodKey)]
    if (!item) return true
    const source = sourceOf(item, item.kind === 'rule' && item.rule ? specOf(item.rule, table).spec : null)
    return source !== null && ran === shortHash(textSent(source))
  }

  // -- what is there of a strategy that was just opened

  const changed = openId !== null && changedId === openId
  /** Runs the service does not have (any more): never asked for twice. */
  const lostRuns = useRef(new Set<string>())
  const newest = own.find(({ id }) => id === openId)?.last_run ?? null
  // The run of this browser, unless a newer one of the strategy is stored; when it is gone, the run that replaced it, else the newest stored one.
  useEffect(() => {
    if (!openId || !library || changed || starting) return
    const gone = runs.id !== null && run.id === runs.id && run.phase === 'gone'
    if (gone) lostRuns.current.add(runs.id!)
    const instead = gone ? run.error?.replaced_by : undefined
    if (instead && !lostRuns.current.has(instead)) return state.ran(openId, { id: instead })
    const older = run.result !== null && run.id === runs.id && newest !== null && newest.run_id !== runs.id && Date.parse(newest.created_at) > Date.parse(run.result.created_at ?? '')
    if (runs.id && !gone && !older) return
    const stored = newest && !lostRuns.current.has(newest.run_id) ? newest.run_id : null
    if (stored !== runs.id) state.ran(openId, { ...NO_RUNS, id: stored })
  }, [openId, library, changed, starting, runs.id, run.id, run.phase, run.result?.run_id, newest?.run_id])
  // The bar says what the result on screen was made with. The method of the bar of 测策略 stays its own.
  useEffect(() => {
    const found = run.phase === 'completed' && run.id === runs.id ? run.result : null
    if (!found || !work || work.id !== openId || changed || filled.current === openId) return
    filled.current = openId
    const { method: _method, params: numbers, ...settings } = formFromRun(found)
    change(settings)
    if (work.kind === 'code') useWrite.getState().put({ ...work, params: numbers })
  }, [openId, work?.id, changed, runs.id, run.id, run.phase])
  /** The text on the page is that of the run: what was sent then, or the file as it is saved now. */
  const sameText = run.result !== null && work !== null && nowKey !== '' && (textKey(runs.key) === textKey(nowKey) || (!isDirty(work) && work.base !== null && work.base.sha256 === run.result.source_sha256))
  const settledOn = !changed && filled.current === openId && sameText
  useEffect(() => { if (settledOn && openId && runs.key !== nowKey) state.ran(openId, { key: nowKey, ...(runs.good === runs.id && { goodKey: nowKey }) }) }, [settledOn, openId, nowKey, runs.key, runs.id, runs.good])

  const question = useMemo((): RunBody3 | null => {
    if (!built.ok) return null
    const { strategy: _strategy, params: _params, ...rest } = built.body
    return { ...rest, rule: PLAIN }
  }, [built])
  const settledQuestion = useDebounced(question, 250)
  const preflight = useQuery({
    queryKey: preflightKey(settledQuestion ?? { ticker: '' }), queryFn: ({ signal }) => preflightRun(settledQuestion!, signal), enabled: settledQuestion !== null, staleTime: 30_000, retry: false,
    placeholderData: keepPreviousData,
  })
  const before = settledQuestion && settledQuestion === question && !preflight.isPlaceholderData ? preflight.data ?? null : null
  const bad = before?.notes.find(({ status }) => status === 'bad') ?? null

  const tryLatest = useLatest(async (): Promise<void> => {
    const { works: all, open } = useWrite.getState()
    const now = open ? all[open] : null
    if (!now || starting) return
    const errors = built.ok ? {} : built.errors
    setFieldErrors(errors)
    if (!built.ok) return setStartProblem(null)
    const spec = now.kind === 'rule' && now.rule ? specOf(now.rule, table).spec : null
    const source: SourceBody | null = now.kind === 'code' ? { kind: 'code', code: asSaved(now.code) } : spec && { kind: 'rule', rule: spec }
    const body = source && bodyFor(source, isDirty(now) || isNew(now))
    if (!body || !source) return
    const key = keyOf(source, built.body)
    setStarting(true)
    setStartProblem(null)
    try {
      const old = runsOf(useWrite.getState().runs, now.id).id
      const { run_id } = await startRun3({ ...body, ...(old && { replaces: old }) })
      useWrite.getState().ran(useWrite.getState().works[now.id] ? now.id : useWrite.getState().open ?? now.id, { id: run_id, key })
    } catch (exc) {
      const found = refusal(exc)
      if (found.problem) setRefused({ id: now.id, text: textOf(now), problem: found.problem })
      const fields = refusalErrors(found, item.params)
      setFieldErrors(fields)
      setStartProblem(Object.keys(fields).length && !found.problem ? null : found.message)
    } finally {
      setStarting(false)
    }
  })
  const tryAlone = useCallback(() => { window.setTimeout(() => void tryLatest.current(), 0) }, [tryLatest])
  const [askedFor, setAskedFor] = useState(0)
  const tryNow = useCallback(() => {
    setAskedFor((count) => count + 1)
    tryAlone()
  }, [tryAlone])

  const saveAndTry = () => {
    if (!work) return
    setAskedFor((count) => count + 1)
    if (readOnlyReason || (work.kind === 'code' && !codeAllowed)) return tryNow()
    if (read && !read.spec) return
    // Also when this text has just been tried: that run belongs to no strategy, the one made now does and is kept.
    void save().then((done) => { if (done) tryNow() })
  }

  // A good result is remembered, so that the next one can be told apart from it and a failure does not take it away.
  const finished = run.phase === 'completed' ? run.result : null
  useEffect(() => {
    if (!finished || !openId || finished.run_id !== runs.id || runs.good === runs.id) return
    const old = runs.good ? client.getQueryData<RunSnapshot3>(runPageKey(runs.good))?.result : null
    // The same once more takes the place of itself, so that what it is compared with stays.
    const again = Boolean(old && runs.goodKey === runs.key && sameFigures(finished, old))
    state.ran(openId, { good: runs.id, goodKey: runs.key, before: again ? runs.before : runs.good })
    if (run.snapshot?.saved_to_history) void client.invalidateQueries({ queryKey: HISTORY_KEY })
  }, [finished?.run_id, openId, runs.id])
  // After a reload they are asked for once more; the service may have forgotten them.
  const good = useRunPage(finished ? null : runs.good)
  const last = useRunPage(runs.good === runs.id ? runs.before : runs.id && finished ? runs.good : runs.before)
  const shown = finished ?? good
  const like = (a: RunResult3, b: RunResult3) => a.facts.ticker === b.facts.ticker && a.series.capital === b.series.capital && a.series.dates[a.series.window] === b.series.dates[b.series.window]
    && a.series.dates[a.series.dates.length - 1] === b.series.dates[b.series.dates.length - 1]
  const shownKey = finished ? runs.key : runs.goodKey
  const other = finished && last && last.run_id !== finished.run_id ? last : null
  const comparable = other && like(finished!, other) && !sameFigures(finished!, other) ? other : null
  const changes = useMemo(() => {
    const parts = finished && other ? whatChanged(finished, other) : null
    if (!parts || !finished || !other) return null
    const same = sameFigures(finished, other)
    if (!parts.length && same) return null
    return { parts: parts.length ? parts : [t('什么都没有改，数字却不同，代码里可能用了随机数')], total_return: other.core.strategy.total_return, same }
  }, [finished, other])

  // -- what is kept of it

  const kept = !finished || mode === 'demo' || finished.manifest.demo ? null : run.snapshot?.saved_to_history === true
  const [keeping, setKeeping] = useState(false)
  const keep = () => {
    const id = finished?.run_id
    if (!id || keeping) return
    setKeeping(true)
    void saveRun(id).then(() => {
      client.setQueryData<RunSnapshot3>(runPageKey(id), (old) => old && { ...old, saved_to_history: true, save_note: null })
      void client.invalidateQueries({ queryKey: HISTORY_KEY })
    }, (exc) => { toast.warn(t('没有存进记录：{message}', { message: refusal(exc).message })) }).finally(() => setKeeping(false))
  }
  const ended = finished && finished.series.dates[finished.series.dates.length - 1]
  const open = !(form.period === 'custom' && form.end.trim() !== '' && ended !== null && form.end.trim() <= ended)
  const redone = run.snapshot?.data_changed ?? null
  const judged: Writer['outdated'] = !ended || !before ? null : redone ? { why: 'changed', days: redone.days } : !open ? null
    : before.data.last && before.data.last > ended ? { why: 'more', day: ended, stored: before.data.last } : before.data.state === 'stale' && !preflight.isFetching ? { why: 'more', day: ended, stored: null } : null
  // While the same question is asked again (the file has just been read), what was known of this result stays: a line that comes and goes moves the page.
  const told = useRef<{ run: string; value: Writer['outdated'] } | null>(null)
  if (finished && before) told.current = { run: finished.run_id, value: judged }
  const outdated: Writer['outdated'] = runs.key !== nowKey ? null : before ? judged : told.current?.run === finished?.run_id ? told.current?.value ?? null : null

  // After a change of the person, rules, and code that ran already with other settings, are tried by themselves: nothing is downloaded and no
  // unfinished line is run for it.
  const typing = () => { const element = document.activeElement; return element instanceof HTMLInputElement && element.type !== 'radio' && element.type !== 'checkbox' }
  const codeKnown = work?.kind === 'code' && (!dirty || (nowKey !== '' && textKey(runs.key) === textKey(nowKey)))
  const alone = changed && work !== null && nowKey !== '' && (work.kind === 'rule' || (codeAllowed && codeKnown)) && (nowKey !== runs.key || run.phase === 'gone') && work.id === openId
  const waits = Boolean(alone && settled && checkOf?.ok && before && before.ready && before.data.state !== 'missing' && !starting && !saving && !conflict)
  useEffect(() => {
    if (!waits) return
    const timer = window.setTimeout(tryAlone, typing() ? 900 : 150)
    return () => window.clearTimeout(timer)
  }, [waits, nowKey, tryAlone])

  const changedNow = useMemo(() => {
    if (!shown) return new Set<ChipKey>()
    const of = formFromRun(shown)
    const chips = changedChips(runForm, { ...of, method: runForm.method, params: work?.kind === 'code' ? of.params : {} }, [item])
    chips.delete('method')
    return chips
  }, [shown, runForm, item, work?.kind])

  const control: RunControl = {
    form: runForm, library: [item], method: item, libraryProblem: null, retryLibrary: () => {}, currency: before?.currency ?? currencyOf(form.ticker), desk: mode === 'full' || mode === 'demo',
    errors: { ...(built.ok ? {} : Object.fromEntries(Object.entries(built.errors).filter(([key]) => key !== 'ticker'))), ...fieldErrors }, changed: changedNow, before,
    usual: before?.settings ?? [],
    // The method is the open text: a whole form (a remedy) does not put it into the bar of 测策略.
    set: ({ method: _method, params: _params, ...changes }) => { setFieldErrors({}); setStartProblem(null); setChangedId(openId); change(changes) },
    setParam: (key, value) => { setFieldErrors({}); setChangedId(openId); if (work) useWrite.getState().put({ ...work, params: { ...work.params, [key]: value } }) },
    run: tryNow, starting, blocked: bad?.text ?? null,
  }

  return {
    library, libraryProblem: libraryQuery.isError && !library ? refusal(libraryQuery.error) : null, retryLibrary: () => void libraryQuery.refetch(), table, templates, own, works, work,
    opening: saved && !work && fileQuery.isPending, openProblem: saved && !work && fileQuery.isError ? refusal(fileQuery.error) : null, retryOpen: () => void fileQuery.refetch(),
    open: show, openTemplate, startNew, copy, rename, remove, discard, edit, setRule: (rule) => edit({ rule, name: rule.name }), toCode,
    codeAllowed, codeReason: library?.code.reason ?? null, codeRights: library?.code.rights ?? null, readOnlyReason: readOnlyReason ?? (unknown ? t('还不知道后端的状态，暂时不能保存') : undefined),
    read, check: checkOf, problems, params, sourceNow, asRun, dirty, saving, refused: refusedNow, leftOver, conflict, resolve, save, saveAndTry, restore,
    control, run, shown, live: finished !== null, stale: shown !== null && nowKey !== '' && shownKey !== nowKey && !settledOn && !(run.phase === 'running' || run.phase === 'waiting'), before: comparable,
    runProblem: run.phase === 'failed' && runs.key === nowKey ? run.snapshot?.problem ?? null : null, startProblem, changes, kept, keeping, keep, outdated, lastTicker: newest?.ticker ?? null, finding: !changed && ((saved && !work) || (runs.id !== null && (run.phase === 'loading' || (run.phase === 'completed' && filled.current !== openId)))), soon: waits || (alone && (!settled || before === null) && !preflight.isError && !checkQuery.isError), asked: askedFor, tryNow,
  }
}

const UNDO_MS = 10_000

/** Two runs that say the same: the same figures over the same days. */
const sameFigures = (a: RunResult3, b: RunResult3): boolean =>
  JSON.stringify([a.core.strategy, a.facts.ticker, a.series.dates.length, a.trades.length]) === JSON.stringify([b.core.strategy, b.facts.ticker, b.series.dates.length, b.trades.length])

/** A finished run from before: kept by the page, or read again. */
function useRunPage(id: string | null): RunResult3 | null {
  const query = useQuery({ queryKey: runPageKey(id ?? ''), queryFn: ({ signal }) => fetchRunPage(id!, signal), enabled: id !== null, staleTime: Infinity, retry: false })
  return id === null ? null : query.data?.result ?? null
}

/** Those changed last stand first when the page opens; from then on each keeps its place, and a new one goes on top. */
const places = new Map<string, number>()
function inPlace(items: LibraryItem[]): LibraryItem[] {
  for (const { id } of [...items].sort((a, b) => (a.updated_at ?? '').localeCompare(b.updated_at ?? ''))) if (!places.has(id)) places.set(id, places.size)
  return [...items].sort((a, b) => places.get(b.id)! - places.get(a.id)!)
}

/** One entry for each file: one with several classes is listed by the service once for each. */
function ownFiles(items: LibraryItem[]): LibraryItem[] {
  const files = new Map<string, LibraryItem>()
  for (const item of items) {
    if (item.builtin) continue
    const id = item.id.split(':').slice(0, 2).join(':')
    if (!files.has(id)) files.set(id, { ...item, id })
  }
  return [...files.values()]
}

/** A piece of code that runs, to begin with. */
const emptyCode = () => `from backtesting.write import *


def position(bars, days=Param(20, 2, 250, "${t('天数')}")):
    return bars.close > sma(bars.close, days)
`

/** The problems of a rule by the field they are about. */
export const fieldProblems = (writer: Pick<Writer, 'problems' | 'read'>) => problemsByPlace(writer.read ? writer.problems : NO_PROBLEMS, writer.read?.places ?? new Map())
