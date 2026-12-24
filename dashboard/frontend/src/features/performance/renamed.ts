// The note that 组合走势 is now called 收益与回撤 (components/performance/RenamedNote.tsx), said once to people who
// may know the old name: those in whose browser an earlier version left something. That is settled when the application
// starts for the first time, before this version stores anything of its own. Up to 4.0.0 only a chosen theme, a trade
// entered by hand (`pdt.…`) and a visit to the research workbench left something, so somebody who only read the pages
// is not told; a new user never is.

const KEY = 'pdt.tracker-renamed'
/** The workbench's draft, under the same name since 3.2. */
const WORKBENCH = 'portfolio-research-draft-v1'

type Store = Pick<Storage, 'getItem' | 'setItem' | 'key' | 'length'>

function browser(): Store | null {
  try {
    return globalThis.localStorage ?? null
  } catch {
    return null
  }
}

/** Called once at the start (main.tsx), before anything is stored but the language (index.html). */
export function noteRename(store: Store | null = browser()): void {
  try {
    if (!store || store.getItem(KEY) !== null) return
    const used = Array.from({ length: store.length }, (_, index) => store.key(index)).some((key) => key === WORKBENCH || (key?.startsWith('pdt.') && !key.startsWith('pdt.language')))
    store.setItem(KEY, used ? 'show' : 'seen')
  } catch {
    // No storage: nobody is told, rather than everybody on every visit.
  }
}

export function renameNoteShown(store: Store | null = browser()): boolean {
  try {
    return store?.getItem(KEY) === 'show'
  } catch {
    return false
  }
}

export function dismissRenameNote(store: Store | null = browser()): void {
  try {
    store?.setItem(KEY, 'seen')
  } catch {
    // It comes back on the next visit.
  }
}
