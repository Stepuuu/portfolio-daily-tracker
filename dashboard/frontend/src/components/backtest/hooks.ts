// Hooks of the backtest pages: the person's own holdings and which of them can be backtested, a model's reading of a run, asked for and
// followed until it is written, and a value once it has settled.
import { useEffect, useMemo, useRef, useState } from 'react'
import { useQueries, useQuery } from '@tanstack/react-query'
import { useLatest } from '@/components/ui/hooks'
import { fmtDate } from '@/lib/format'
import { todayQuery } from '@/services/today'
import { requestQueue } from '@/features/market/queue'
import { holdingsOf, splitSupport, type HoldingChoice, type Support } from '@/features/backtest/holdings'
import { pollReflection, type ReflectionState } from '@/features/backtest/reflection'
import type { ReflectionSnapshot } from '@/features/backtest/types'
import { defaultsKey, fetchDefaults, fetchRunState, reflectRun, refusal } from '@/services/backtest'

/**
 * For what takes a moment to start: `const still = here()` before the request; `still()` after it says whether the
 * person is where they started it. If not, the answer is offered in a message, never opened over the page they went to.
 */
export function here(): () => boolean {
  const { href } = window.location
  return () => window.location.href === href
}

/**
 * A button that needs something the page is still reading (the list of methods). A press before it is there is kept, `waiting` until it can be
 * done, and then done with what the page holds by then: it is never dropped without a word.
 */
export function useKeptPress(ready: boolean, act: () => void): { press: () => void; waiting: boolean } {
  const [waiting, setWaiting] = useState(false)
  const latest = useLatest(act)
  useEffect(() => {
    if (!waiting || !ready) return
    // What has come fills the form first, in effects of its own.
    const timer = window.setTimeout(() => {
      setWaiting(false)
      latest.current()
    }, 0)
    return () => window.clearTimeout(timer)
  }, [waiting, ready, latest])
  return { waiting, press: () => (ready ? act() : setWaiting(true)) }
}

/** Today in Beijing time (the service counts periods back from its own today). */
export function useToday(): string {
  const [today] = useState(() => fmtDate(new Date(), { timeZone: 'Asia/Shanghai' }))
  return today
}

/** `value`, once it has not changed for `ms`. */
export function useDebounced<T>(value: T, ms: number): T {
  const [settled, setSettled] = useState(value)
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(value), ms)
    return () => window.clearTimeout(timer)
  }, [value, ms])
  return settled
}

export interface Holdings {
  /** Each stock once, the largest first; only those the service can backtest. */
  usable: HoldingChoice[]
  /** The others, each with the service's reason. */
  refused: HoldingChoice[]
  /** Still reading the holdings, or asking the service about them. */
  loading: boolean
  /** Why the holdings could not be read; null when they were. */
  problem: string | null
  names: Map<string, string>
}

/** One question per holding, two at a time: the browser opens few connections, and the page's own requests need them. */
const ask = requestQueue(2)

/**
 * The person's own stocks as things to backtest. The service says which it takes (GET /defaults answers or refuses).
 * `desk` false (research-only mode, or the mode is not known): nothing is asked.
 */
export function useHoldings(desk: boolean): Holdings {
  const today = useQuery({ ...todayQuery, enabled: desk })
  const holdings = useMemo(() => (desk ? holdingsOf(today.data) : []), [desk, today.data])
  const answers = useQueries({
    queries: holdings.map(({ ticker }) => ({
      queryKey: defaultsKey(ticker), queryFn: ({ signal }) => ask(() => fetchDefaults(ticker, signal), signal), staleTime: 5 * 60_000, retry: false,
    })),
  })
  const support: Record<string, Support> = {}
  answers.forEach((answer, index) => {
    if (answer.data) support[holdings[index].ticker] = { refused: null }
    else if (answer.isError) {
      const { status, message } = refusal(answer.error)
      // Only the service's own refusal makes a stock unusable; after a failed request the run itself will tell.
      support[holdings[index].ticker] = { refused: status !== undefined && status >= 400 && status < 500 ? message : null }
    }
  })
  const { usable, refused, pending } = splitSupport(holdings, support)
  return {
    usable, refused, loading: desk && (today.isPending || pending > 0),
    problem: today.isError && !today.data ? refusal(today.error).message : null,
    names: new Map(holdings.map((item) => [item.ticker, item.name])),
  }
}

export interface ReflectionView {
  status: 'none' | 'pending' | 'completed' | 'failed' | 'timeout'
  result: ReflectionSnapshot['result']
  message: string | null
}

/**
 * The AI reading of a run: what the snapshot says, then `start()` asks for one and polls every 2 s
 * (bounded) until it is written. Polling stops when the page is left or another run is shown.
 */
export function useReflection(runId: string | null, initial: ReflectionSnapshot | undefined) {
  const [view, setView] = useState<ReflectionView>({ status: 'none', result: null, message: null })
  const [starting, setStarting] = useState(false)
  const token = useRef(0)

  const poll = (id: string) => {
    const mine = ++token.current
    setView((current) => ({ ...current, status: 'pending', message: null }))
    void pollReflection(id, (run) => fetchRunState(run), {
      isCancelled: () => token.current !== mine,
      onUpdate: (state: ReflectionState) => {
        if (token.current !== mine) return
        setView({ status: state.status === 'cancelled' ? 'none' : state.status, result: state.result, message: state.message })
      },
    }).then((state) => {
      if (token.current === mine && state.status === 'timeout') setView({ status: 'timeout', result: null, message: state.message })
    })
  }

  // A new run (or a run opened from history) starts from what its snapshot says.
  const initialStatus = initial?.status
  useEffect(() => {
    token.current += 1
    if (!runId || !initial) {
      setView({ status: 'none', result: null, message: null })
      return
    }
    const status = initial.status
    if (status === 'completed') setView({ status: 'completed', result: initial.result, message: null })
    else if (status === 'failed') setView({ status: 'failed', result: null, message: initial.message })
    else if (status === 'pending') poll(runId)
    else setView({ status: 'none', result: null, message: null })
    return () => {
      token.current += 1
    }
  }, [runId, initialStatus]) // the snapshot object changes on every poll; its status is what matters

  const start = async () => {
    if (!runId) return
    setStarting(true)
    try {
      const answer = await reflectRun(runId)
      if (answer.reflection?.status === 'completed') setView({ status: 'completed', result: answer.reflection.result, message: null })
      else poll(runId)
    } catch (exc) {
      setView({ status: 'failed', result: null, message: refusal(exc).message })
    } finally {
      setStarting(false)
    }
  }
  return { view, start, starting }
}
