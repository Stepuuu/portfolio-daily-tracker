// The comparison of methods in progress and the figures of the last one, outside the page: opening one of its runs and coming back shows them
// again, and leaving the page does not stop the queue.
import { create } from 'zustand'
import { EMPTY_METHODS, runQueue, type Job, type MethodCell, type MethodCells, type MethodsForm } from '@/features/backtest/methods3'
import { cancelRun, fetchRunPage, fetchRunState, refusal, startRun3 } from '@/services/backtest'

const STORAGE_KEY = 'pdt.backtest.methods'

function kept(): MethodsForm {
  try {
    const form = JSON.parse(globalThis.localStorage?.getItem(STORAGE_KEY) ?? 'null') as Partial<MethodsForm> | null
    return form && Array.isArray(form.tickers) && Array.isArray(form.methods) ? { ...EMPTY_METHODS, ...form } : EMPTY_METHODS
  } catch {
    return EMPTY_METHODS
  }
}

interface MethodsState {
  form: MethodsForm
  /** What the figures belong to; the form may say something else by now. */
  asked: MethodsForm | null
  running: boolean
  cells: MethodCells
  change: (changes: Partial<MethodsForm>) => void
  start: (form: MethodsForm, jobs: Job[]) => void
  stop: () => void
}

/** The queue that writes here; an older one that is still ending does not. */
let turn = 0

export const useMethods = create<MethodsState>((set, get) => ({
  form: kept(), asked: null, running: false, cells: {},
  change: (changes) => set({ form: { ...get().form, ...changes } }),
  start: (form, jobs) => {
    turn += 1
    const mine = turn
    const waiting: MethodCell = { status: 'waiting', note: null, figures: null }
    set({ asked: form, running: true, cells: Object.fromEntries(jobs.map(({ key }) => [key, waiting])) })
    void runQueue(
      jobs,
      {
        start: async (body) => (await startRun3(body)).run_id, state: (id) => fetchRunState(id), read: (id) => fetchRunPage(id), cancel: cancelRun, refusal,
        wait: (ms) => new Promise((resolve) => { window.setTimeout(resolve, ms) }),
      },
      (key, cell) => { if (turn === mine) set({ cells: { ...get().cells, [key]: cell } }) },
      () => turn !== mine,
    ).then(() => { if (turn === mine) set({ running: false }) })
  },
  stop: () => {
    turn += 1
    const cells = Object.fromEntries(Object.entries(get().cells).map(([key, cell]) => [key, cell.status === 'done' || cell.status === 'failed' ? cell : { ...cell, status: 'stopped' as const, note: null }]))
    set({ running: false, cells })
  },
}))

useMethods.subscribe(({ form }, before) => {
  if (form === before.form) return
  try {
    globalThis.localStorage?.setItem(STORAGE_KEY, JSON.stringify(form))
  } catch {
    // Full or blocked storage only loses the convenience.
  }
})
