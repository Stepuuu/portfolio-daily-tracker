// What goes on with the records while somebody is on another page: the runs ticked for a comparison, records on their way out (a
// deletion can be taken back while its message is on screen), and records that are run again, one after another. It lives outside the
// pages, so opening a result and coming back finds everything as it was.
import { create } from 'zustand'
import type { QueryClient } from '@tanstack/react-query'
import { toast } from '@/components/ui'
import { useToastStore } from '@/lib/toast'
import { languageHeaders, t } from '@/lib/i18n'
import type { HistoryRow3, Overlay } from '@/features/backtest/contract'
import { comparedOf, nameOf, thinned, type Compared } from '@/features/backtest/records'
import { FAILED_WAIT, pollDelay } from '@/features/backtest/run3'
import { HISTORY_KEY, deleteHistory, fetchOverlay, fetchRunState, refusal, rerunRecord } from '@/services/backtest'
import { stageText } from '../shared/RunState'

export interface Chosen { id: string; title: string }

export interface Rerun {
  /** The record that is run again. */
  id: string
  title: string
  state: 'waiting' | 'running' | 'done' | 'failed'
  /** The run it became. */
  newId: string | null
  /** The service's words for the stage, or why it failed. */
  text: string | null
  /** It failed because of what was set (one lot costs more than the capital): to run it once more changes nothing. */
  settle?: boolean
  was: Compared | null
  now: (Compared & { trust: Overlay['runs'][number]['trust']; spark: number[] }) | null
}

interface Work {
  chosen: Chosen[]
  /** Records that are deleted or about to be: no longer listed. */
  hidden: ReadonlySet<string>
  reruns: Record<string, Rerun>
  /** The ids of the round that is being made or was made last, in its order. */
  round: string[]
  stopping: boolean
}

export const useWork = create<Work>(() => ({ chosen: [], hidden: new Set(), reruns: {}, round: [], stopping: false }))
const { getState, setState } = useWork

// -- ticked

export function toggleChosen(run: Chosen): void {
  setState(({ chosen }) => ({ chosen: chosen.some(({ id }) => id === run.id) ? chosen.filter(({ id }) => id !== run.id) : [...chosen, run] }))
}
/** Ticks all of them (Shift with a click takes every row in between). */
export function choose(runs: Chosen[]): void {
  setState(({ chosen }) => ({ chosen: [...chosen, ...runs.filter(({ id }) => !chosen.some((one) => one.id === id))] }))
}
export const clearChosen = (): void => setState({ chosen: [] })

// -- deleted

const show = (ids: string[]) => setState(({ hidden }) => ({ hidden: new Set([...hidden].filter((id) => !ids.includes(id))) }))
/** Deletions the service has not been told of: their message is still on screen. */
const leaving = new Map<number, string[]>()

/** The tab is closed: the message goes with it, so what it says is done now. */
function flush(): void {
  for (const ids of leaving.values()) {
    for (const id of ids) void fetch(`/api/backtest/history/${encodeURIComponent(id)}`, { method: 'DELETE', keepalive: true, headers: languageHeaders() })
  }
  leaving.clear()
}
if (typeof window !== 'undefined') window.addEventListener('pagehide', flush)

/** Takes records off the list at once and deletes them when their message goes, unless 撤销 was pressed. */
export function deleteRecords(client: QueryClient, runs: Chosen[]): void {
  if (!runs.length) return
  const ids = runs.map(({ id }) => id)
  const before = getState().chosen
  setState(({ hidden, chosen }) => ({ hidden: new Set([...hidden, ...ids]), chosen: chosen.filter(({ id }) => !ids.includes(id)) }))
  const undo = () => {
    leaving.delete(message)
    show(ids)
    choose(before.filter(({ id }) => ids.includes(id)))
  }
  const message = toast.success(runs.length === 1 ? t('已删除 {title}', { title: runs[0].title }) : t('已删除 {count} 条记录', { count: runs.length }), { action: { label: t('撤销'), onClick: undo } })
  leaving.set(message, ids)
  const stop = useToastStore.subscribe(({ toasts }) => {
    if (toasts.some(({ id }) => id === message)) return
    stop()
    if (!leaving.delete(message)) return
    void Promise.allSettled(ids.map((id) => deleteHistory(id))).then((answers) => {
      const failed = ids.filter((_, index) => {
        const answer = answers[index]
        return answer.status === 'rejected' && refusal(answer.reason).status !== 404
      })
      if (failed.length) {
        show(failed)
        const reason = answers.find((answer): answer is PromiseRejectedResult => answer.status === 'rejected')
        toast.warn(t('没有删掉 {count} 条：{message}', { count: failed.length, message: refusal(reason?.reason).message }))
      }
      void client.invalidateQueries({ queryKey: HISTORY_KEY })
    })
  })
}

// -- run again

const pause = (ms: number) => new Promise((done) => { window.setTimeout(done, ms) })
const patch = (id: string, changes: Partial<Rerun>) => setState(({ reruns }) => (reruns[id] ? { reruns: { ...reruns, [id]: { ...reruns[id], ...changes } } } : {}))

/** Follows a run until it has ended; a service that does not answer is asked again. */
async function finished(newId: string, id: string): Promise<{ text: string; settle: boolean } | null> {
  for (let read = 1; ; read += 1) {
    try {
      const state = await fetchRunState(newId)
      if (state.status === 'completed') return null
      if (state.status === 'failed' || state.status === 'cancelled') {
        return { text: state.error?.message ?? t('没有跑完'), settle: ['lot', 'settings', 'strategy'].includes(state.error?.code ?? '') }
      }
      patch(id, { text: stageText(state) })
      await pause(pollDelay(read))
    } catch (exc) {
      const { status, message } = refusal(exc)
      if (status === 404) return { text: message, settle: false }
      await pause(FAILED_WAIT)
    }
  }
}

async function runAgain(id: string): Promise<void> {
  patch(id, { state: 'running', text: null, settle: false })
  try {
    // A record of the old method is made again on traded prices; any other with exactly the settings it had.
    const { run_id } = await rerunRecord(id, legacyIds.has(id) ? 'real' : 'same', true)
    patch(id, { newId: run_id })
    const problem = await finished(run_id, id)
    if (problem) return patch(id, { state: 'failed', ...problem })
    const { runs } = await fetchOverlay([id, run_id])
    const [was, now] = [runs.find((run) => run.run_id === id), runs.find((run) => run.run_id === run_id)]
    patch(id, { state: 'done', text: null, was: was ? comparedOf(was) : null, now: now ? { ...comparedOf(now), trust: now.trust, spark: thinned(now.net) } : null })
  } catch (exc) {
    patch(id, { state: 'failed', text: refusal(exc).message })
  }
}

const legacyIds = new Set<string>()
let working = false

/** Runs records again, one after another; more of them join the round that is under way. */
export async function rerunRecords(client: QueryClient, rows: Pick<HistoryRow3, 'run_id' | 'era' | 'title' | 'ticker' | 'symbol' | 'strategy_name' | 'name' | 'method'>[]): Promise<void> {
  for (const row of rows) if (row.era === 'legacy') legacyIds.add(row.run_id)
  await begin(client, rows.map((row) => ({ id: row.run_id, title: nameOf(row as HistoryRow3) })))
}

/** Those of the last round that ended without a result, once more. */
export const retryReruns = (client: QueryClient): Promise<void> => begin(client, roundOf(getState()).list.filter(({ state, settle }) => state === 'failed' && !settle), true)

/** `joins`: they belong to the round that was made last, whose results stay on the line over the list. */
async function begin(client: QueryClient, runs: Chosen[], joins = false): Promise<void> {
  const fresh = runs.filter(({ id }) => !['waiting', 'running'].includes(getState().reruns[id]?.state ?? ''))
  const added = Object.fromEntries(fresh.map(({ id, title }) => [id, { id, title, state: 'waiting', newId: null, text: null, was: null, now: null } satisfies Rerun]))
  setState(({ reruns, round }) => ({
    reruns: { ...reruns, ...added }, stopping: false, round: [...(working || joins ? round.filter((id) => !added[id]) : []), ...fresh.map(({ id }) => id)],
  }))
  if (working) return
  working = true
  try {
    for (let next = waiting(); next && !getState().stopping; next = waiting()) await runAgain(next)
  } finally {
    working = false
    // What was not begun is forgotten; what is done stays under its record.
    setState(({ reruns, round }) => ({
      reruns: Object.fromEntries(Object.entries(reruns).filter(([, { state }]) => state !== 'waiting')), round: round.filter((id) => reruns[id]?.state !== 'waiting'), stopping: false,
    }))
    // The list on screen stays as it is, so that no row moves under the pointer; the next visit reads it anew.
    void client.invalidateQueries({ queryKey: HISTORY_KEY, refetchType: 'none' })
  }
}
const waiting = (): string | undefined => getState().round.find((id) => getState().reruns[id]?.state === 'waiting')

/** The one being made is finished, the others are not begun. */
export const stopReruns = (): void => setState({ stopping: true })

/** Folds the new figures away; the runs themselves stay in the list. */
export function forgetReruns(ids: string[]): void {
  setState(({ reruns, round }) => ({ reruns: Object.fromEntries(Object.entries(reruns).filter(([id]) => !ids.includes(id))), round: round.filter((id) => !ids.includes(id)) }))
}

export const roundOf = ({ round, reruns }: Pick<Work, 'round' | 'reruns'>) => {
  const list = round.flatMap((id) => (reruns[id] ? [reruns[id]] : []))
  const count = (state: Rerun['state']) => list.filter((item) => item.state === state).length
  return { list, total: list.length, done: count('done'), failed: count('failed'), open: count('waiting') + count('running'), current: list.find(({ state }) => state === 'running') ?? null }
}
