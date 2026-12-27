// The strategies that are being worked on. What is typed is kept in this browser with every pause, so a reload, a crash or a way to another
// page loses nothing; it goes away when it is saved to its file or given up. Every tab keeps its own text of a file: two tabs never write
// over each other here, and the service finds out when both save (409).
//
// A strategy that was never saved has an id beginning with "new:". One that was only looked at (a template nobody changed) is not kept.
import { create } from 'zustand'
import type { Library, RuleSpec, StrategyFile, StrategyTemplate } from '@/features/backtest/contract'
import { formFromText, formOf, formText, indicatorTable, type RuleForm, type Table } from '@/features/backtest/rules3'
import { asSaved, nameIn, renamed } from './codeText'

export type Way = 'rule' | 'code'

export interface Work {
  id: string
  kind: Way
  name: string
  /** kind code. */
  code: string
  /** kind rule. */
  rule: RuleForm | null
  /** The saved version the changes began from; null for one that was never saved. `text` as `textOf` gives it. */
  base: { sha256: string; updated_at: string; text: string } | null
  /** The template it began with. */
  template: string | null
  /** Somebody changed something: worth keeping. */
  touched: boolean
  /** Values tried in place of the code's own, as typed. */
  params: Record<string, string>
  changed_at: number
}

/** What is compared, kept and shown as a difference: the code, or the rule without its ids. */
export const textOf = (work: Pick<Work, 'kind' | 'code' | 'rule'>): string => (work.kind === 'code' ? asSaved(work.code) : work.rule ? formText(work.rule) : '')
export const isNew = (work: Pick<Work, 'id'>): boolean => work.id.startsWith('new:')
/** There is something here that no file holds. */
export const isDirty = (work: Work): boolean => (work.base ? textOf(work) !== work.base.text : work.touched)

// -------------------------------------------------------------------------------------------------
// The browser's store

interface Store { getItem(key: string): string | null; setItem(key: string, value: string): void; removeItem(key: string): void; key(index: number): string | null; readonly length: number }

const PREFIX = 'pdt.backtest.write.'
const STATE = 'pdt.backtest.write'

function box(kind: 'localStorage' | 'sessionStorage'): Store | null {
  try {
    return globalThis[kind] ?? null
  } catch {
    return null
  }
}

/** This tab's name; a reload keeps it. */
function tabName(): string {
  const session = box('sessionStorage')
  try {
    const kept = session?.getItem(STATE)
    if (kept) return kept
    const name = Math.random().toString(36).slice(2, 8)
    session?.setItem(STATE, name)
    return name
  } catch {
    return 'tab'
  }
}

type Kept = Omit<Work, 'rule' | 'base'> & { rule: string | null; base: Work['base']; tab: string }

const nameOfKey = (id: string, tab: string) => `${PREFIX}${id}|${tab}`

/** Every text kept in this browser: this tab's own first, then the newest. */
export function keptWorks(store: Store | null = box('localStorage'), tab = tabName()): (Work & { tab: string })[] {
  const out: (Work & { tab: string })[] = []
  try {
    for (let index = 0; index < (store?.length ?? 0); index += 1) {
      const key = store!.key(index)
      if (!key?.startsWith(PREFIX)) continue
      try {
        const kept = JSON.parse(store!.getItem(key) ?? 'null') as Kept | null
        const rule = kept?.rule ? formFromText(kept.rule) : null
        if (!kept || typeof kept.id !== 'string' || (kept.kind === 'rule' ? !rule : typeof kept.code !== 'string')) continue
        out.push({ ...kept, code: kept.code ?? '', rule, params: kept.params ?? {}, touched: true })
      } catch {
        // One that cannot be read is left where it is.
      }
    }
  } catch {
    return out
  }
  return out.sort((a, b) => Number(b.tab === tab) - Number(a.tab === tab) || b.changed_at - a.changed_at) // exact-ok: an order
}

export function keepWork(work: Work, store: Store | null = box('localStorage'), tab = tabName()): boolean {
  try {
    if (!isDirty(work)) store?.removeItem(nameOfKey(work.id, tab))
    else store?.setItem(nameOfKey(work.id, tab), JSON.stringify({ ...work, rule: work.rule && JSON.stringify(work.rule), tab } satisfies Kept))
    return true
  } catch {
    return false
  }
}

/** Forgets the texts of an id: this tab's, and those of other tabs that say what is saved now anyway. */
export function forgetWork(id: string, saved: string | null, store: Store | null = box('localStorage'), tab = tabName()): void {
  for (const kept of keptWorks(store, tab)) {
    if (kept.id !== id || (kept.tab !== tab && (saved === null || textOf(kept) !== saved))) continue
    try { store?.removeItem(nameOfKey(id, kept.tab)) } catch { /* It is offered again on the next visit. */ }
  }
}

// -------------------------------------------------------------------------------------------------
// Beginning one

const freshId = (): string => `new:${Date.now().toString(36)}${Math.random().toString(36).slice(2, 5)}`

/** A name nobody has yet: 双均线, 双均线 2, 双均线 3. */
export function freeName(wanted: string, taken: Iterable<string>): string {
  const names = new Set(taken)
  if (!names.has(wanted)) return wanted
  const stem = wanted.replace(/ \d+$/, '')
  let number = 2
  while (names.has(`${stem} ${number}`)) number += 1
  return `${stem} ${number}`
}

const blank = (more: Pick<Work, 'kind' | 'name'> & Partial<Work>): Work => ({
  id: freshId(), code: '', rule: null, base: null, template: null, touched: false, params: {}, changed_at: Date.now(), ...more,
})

export function workFromTemplate(template: StrategyTemplate, way: Way, name: string, table: Table): Work {
  if (way === 'rule' && template.rule) return blank({ kind: 'rule', name, rule: { ...formOf(template.rule, table), name }, template: template.id })
  return blank({ kind: 'code', name, code: renamed(template.code, name), template: template.id })
}
export const workFromRule = (rule: RuleForm, name: string): Work => blank({ kind: 'rule', name, rule: { ...rule, name }, touched: true })
export const workFromCode = (code: string, name: string): Work => blank({ kind: 'code', name, code: renamed(code, name), touched: true })

type Source = { kind: 'code'; code: string } | { kind: 'rule'; rule: RuleSpec }

/** A body of the service as the page holds it. */
export function partsOf(source: Source, table: Table): Pick<Work, 'kind' | 'code' | 'rule'> {
  return source.kind === 'code' ? { kind: 'code', code: source.code, rule: null } : { kind: 'rule', code: '', rule: formOf(source.rule, table) }
}

/** An open file: as it is saved, or with the text the service could not save the last time. */
export function workFromFile(file: StrategyFile, table: Table): Work {
  const parts = partsOf(file, table)
  const base = { sha256: file.sha256, updated_at: file.updated_at, text: textOf(parts) }
  const draft = file.draft ? partsOf(file.draft.source, table) : null
  const mine = draft && draft.kind === parts.kind ? draft : parts
  return { ...blank({ kind: parts.kind, name: file.name }), ...mine, id: file.id, base, touched: draft !== null }
}

/** The name as it stands in the text; the file's when the text has none. */
export const nameOf = (work: Pick<Work, 'kind' | 'code' | 'rule' | 'name'>): string =>
  (work.kind === 'code' ? nameIn(work.code) : work.rule?.name.trim()) || work.name

// -------------------------------------------------------------------------------------------------
// The state of the page

export type PanelId = 'problems' | 'log' | 'trades' | 'checks' | 'help'
/** The runs of one strategy: the one on screen or being made, and the last two that ended well. */
export interface Runs { id: string | null; key: string; good: string | null; goodKey: string; before: string | null }
export const NO_RUNS: Runs = { id: null, key: '', good: null, goodKey: '', before: null }

export interface WriteState {
  works: Record<string, Work>
  open: string | null
  /** The way one likes to write: what a template opens as. */
  way: Way
  /** null until one was chosen: what matters most for the way it is written. */
  panel: PanelId | null
  folded: boolean
  /** Shares of the room: the editor beside the result, and the height of the panel under it in px. */
  split: number
  panelHeight: number
  runs: Record<string, Runs>
  /** What own code may do on this machine was read once and put away. */
  rightsRead: boolean
  /** Deleted on the page, not yet by the service: 撤销 is still possible. */
  leaving: string[]
  put: (work: Work) => void
  edit: (id: string, changes: Partial<Work>) => void
  drop: (id: string) => void
  /** A first save gave it the id of its file. */
  settle: (id: string, work: Work) => void
  show: (id: string | null) => void
  set: (changes: Partial<Pick<WriteState, 'way' | 'panel' | 'folded' | 'split' | 'panelHeight' | 'leaving' | 'rightsRead'>>) => void
  ran: (id: string, changes: Partial<Runs>) => void
}

type KeptState = Pick<WriteState, 'open' | 'way' | 'panel' | 'folded' | 'split' | 'panelHeight' | 'runs' | 'rightsRead'>
const PANELS: PanelId[] = ['problems', 'log', 'trades', 'checks', 'help']

function keptState(): KeptState {
  const usual: KeptState = { open: null, way: 'rule', panel: null, folded: false, split: 0.54, panelHeight: 200, runs: {}, rightsRead: false }
  try {
    const kept = JSON.parse(box('localStorage')?.getItem(STATE) ?? 'null') as Partial<KeptState> | null
    if (!kept) return usual
    return {
      open: typeof kept.open === 'string' ? kept.open : null, way: kept.way === 'code' ? 'code' : 'rule', panel: PANELS.find((id) => id === kept.panel) ?? usual.panel,
      folded: kept.folded === true, split: typeof kept.split === 'number' ? Math.min(0.7, Math.max(0.3, kept.split)) : usual.split,
      panelHeight: typeof kept.panelHeight === 'number' ? Math.min(600, Math.max(120, kept.panelHeight)) : usual.panelHeight,
      runs: kept.runs && typeof kept.runs === 'object' ? kept.runs : {}, rightsRead: kept.rightsRead === true,
    }
  } catch {
    return usual
  }
}

function keepState({ open, way, panel, folded, split, panelHeight, runs, rightsRead }: WriteState) {
  try {
    // The runs of the strategies used last are enough: the service forgets old ones too.
    const last = Object.fromEntries(Object.entries(runs).slice(-12))
    box('localStorage')?.setItem(STATE, JSON.stringify({ open, way, panel, folded, split, panelHeight, runs: last, rightsRead } satisfies KeptState))
  } catch {
    // Full or blocked storage only loses the convenience.
  }
}

const waiting = new Map<string, number>()
/** Written a moment after the last key, and at once when the page is left. */
const LATER = 300

export const useWrite = create<WriteState>((set, get) => {
  const keepSoon = (id: string) => {
    window.clearTimeout(waiting.get(id))
    waiting.set(id, window.setTimeout(() => keepNow(id), LATER))
  }
  const keepNow = (id: string) => {
    window.clearTimeout(waiting.get(id))
    waiting.delete(id)
    const work = get().works[id]
    if (work) keepWork(work)
  }
  if (typeof window !== 'undefined') {
    const all = () => [...waiting.keys()].forEach(keepNow)
    window.addEventListener('pagehide', all)
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') all() })
  }
  const state = (changes: Partial<WriteState>) => {
    set(changes)
    keepState(get())
  }
  // Another tab's text of a file is not opened by itself when this tab has one; otherwise the newest is.
  const works: Record<string, Work> = {}
  for (const { tab: _tab, ...work } of typeof window === 'undefined' ? [] : keptWorks()) works[work.id] ??= work
  return {
    ...keptState(), works, leaving: [],
    put: (work) => {
      set({ works: { ...get().works, [work.id]: work } })
      keepSoon(work.id)
    },
    edit: (id, changes) => {
      const old = get().works[id]
      if (!old) return
      get().put({ ...old, ...changes, touched: true, changed_at: Date.now() })
    },
    drop: (id) => {
      window.clearTimeout(waiting.get(id))
      waiting.delete(id)
      const { [id]: gone, ...rest } = get().works
      if (gone) forgetWork(id, textOf(gone))
      set({ works: rest })
    },
    settle: (id, work) => {
      const { [id]: _old, ...rest } = get().works
      const { [id]: runs, ...others } = get().runs
      forgetWork(id, null)
      state({ works: { ...rest, [work.id]: work }, runs: runs ? { ...others, [work.id]: runs } : others, open: get().open === id ? work.id : get().open })
      keepSoon(work.id)
    },
    show: (open) => {
      // A template that was only looked at leaves nothing behind.
      const { open: old, works } = get()
      const left = old && old !== open ? works[old] : null
      if (left && isNew(left) && !left.touched) get().drop(left.id)
      state({ open })
    },
    set: state,
    ran: (id, changes) => {
      const { [id]: old = NO_RUNS, ...rest } = get().runs
      state({ runs: { ...rest, [id]: { ...old, ...changes } } })
    },
  }
})

export const runsOf = (runs: WriteState['runs'], id: string | null): Runs => (id && runs[id]) || NO_RUNS


export const tableOf = (library: Library | undefined): Table => indicatorTable(library?.indicators ?? [])

/** Puts the text of a run on the page as a strategy that is not saved yet, to go on with it; its id, for the address. */
export function openText(source: Source, name: string, library: Library | undefined): string {
  const parts = partsOf(source, tableOf(library))
  const work = parts.kind === 'code' ? workFromCode(parts.code, name) : workFromRule(parts.rule!, name)
  useWrite.getState().put(work)
  return work.id
}
