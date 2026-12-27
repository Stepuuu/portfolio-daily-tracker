// A run as the page follows it: how often its state is read, what it is in between, and the later checks that arrive after its
// figures. Pure TypeScript so node tests can load it; the requests are in components/backtest/shared/useRun3.ts.
import type { RunBody3, RunResult3, RunSnapshot3, TrustAnswer } from './contract.ts'

/** The first waits between two readings of a run's state, in ms: a run of a second is on screen when it is done, not a second later. */
const FIRST_WAITS = [150, 250, 400, 700]
export const LATER_WAIT = 1000
/** Between two readings of the checks that follow a run. */
export const CHECKS_WAIT = 700

/** While the service does not answer: it is asked now and then, so that a page left open goes on by itself. */
export const FAILED_WAIT = 5000

/** The wait before the next reading, after `read` of them. */
export const pollDelay = (read: number): number => FIRST_WAITS[Math.max(0, read - 1)] ?? LATER_WAIT

const OPEN: (string | undefined)[] = ['queued', 'running', undefined]

/** When a run's state is read again; false: never. A run that ended does not change, and one the service does not have never comes. */
export function nextRead(status: RunSnapshot3['status'] | undefined, reads: number, error: { status: number | undefined } | null): number | false {
  if (error) return error.status === 404 ? false : FAILED_WAIT
  return OPEN.includes(status) ? pollDelay(reads) : false
}

/** The same for the later checks: until they are done. */
export function nextCheck(checks: RunSnapshot3['checks'] | undefined, known: boolean, error: { status: number | undefined } | null): number | false {
  if (error) return error.status === 404 ? false : FAILED_WAIT
  return known && !isOpen(checks) ? false : CHECKS_WAIT
}

/** What a run is asked with, as one text: two requests with the same one get the same answer, however they are kept and whatever they replace. */
export function askedKey({ adjust = 'real', params = {}, save: _save, replaces: _replaces, allow_unadjusted: _allow, ...rest }: RunBody3 & { replaces?: string }): string {
  return JSON.stringify([adjust, Object.entries(params).sort(), Object.entries(rest).filter(([, value]) => value !== undefined && value !== null).sort(([a], [b]) => (a < b ? -1 : 1))])
}

/** Whether a remedy leads to what was refused already. Two of them can lead to each other: without the dividends, and on real prices. */
export const leadsBack = (request: RunBody3, set: Partial<RunBody3>, refused: string[]): boolean => refused.includes(askedKey({ ...request, ...set }))

export type RunPhase = 'none' | 'loading' | 'waiting' | 'running' | 'completed' | 'failed' | 'cancelled' | 'gone' | 'unreachable'

/** Where a run is. `gone`: the service does not have it (any more); `unreachable`: its state could not be read at all. */
export function runPhase(id: string | null, state: Pick<RunSnapshot3, 'status'> | undefined, error: { status: number | undefined } | null, complete: boolean): RunPhase {
  if (!id) return 'none'
  if (!state) return !error ? 'loading' : error.status === 404 ? 'gone' : 'unreachable'
  if (state.status === 'queued') return 'waiting'
  if (state.status !== 'completed') return state.status
  return complete ? 'completed' : error ? 'unreachable' : 'loading'
}

export const isOpen = (checks: RunSnapshot3['checks'] | undefined): boolean => checks?.state === 'waiting' || checks?.state === 'running'

/** The result with the latest word of the checks: only what they change. */
export function mergeTrust(result: RunResult3, answer: TrustAnswer | undefined): RunResult3 {
  return answer ? { ...result, trust: answer.trust, costs: answer.costs, robust: answer.robust } : result
}

/** "贵州茅台 600519": the stock as a title, its code alone when no name is known. */
export function stockTitle({ ticker, name }: { ticker: string; name?: string | null }): string {
  const code = ticker.split(':')[1] ?? ticker
  return name && name !== ticker && name !== code ? `${name} ${code}` : code
}
