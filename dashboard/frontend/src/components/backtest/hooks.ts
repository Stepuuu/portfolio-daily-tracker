// Data hooks of the backtest page: presets, strategies, an instrument's defaults (debounced), the person's own
// holdings and which of them can be backtested, a run that is polled until it finishes, and the AI reading
// polled until it is written; and how tall a column next to the page's scrolling may be.
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type RefObject } from 'react'
import { useQueries, useQuery, useQueryClient } from '@tanstack/react-query'
import { fmtDate } from '@/lib/format'
import { todayQuery } from '@/services/today'
import { requestQueue } from '@/features/market/queue'
import { holdingsOf, splitSupport, type HoldingChoice, type Support } from '@/features/backtest/holdings'
import { isFinished } from '@/features/backtest/result'
import { freshestReflection, pollReflection, type ReflectionState } from '@/features/backtest/reflection'
import {
  PRESETS_KEY, STRATEGIES_KEY, defaultsKey, fetchDefaults, fetchPresets, fetchRun, fetchStrategies, reflectRun, refusal, runKey,
  type ReflectionSnapshot, type RunSnapshot,
} from '@/services/backtest'

/**
 * For what takes a moment to start: `const still = here()` before the request; `still()` after it says whether the
 * person is where they started it. If not, the answer is offered in a message, never opened over the page they went to.
 */
export function here(): () => boolean {
  const { href } = window.location
  return () => window.location.href === href
}

/** Today in Beijing time (the service counts periods back from its own today). */
export function useToday(): string {
  const [today] = useState(() => fmtDate(new Date(), { timeZone: 'Asia/Shanghai' }))
  return today
}

export function usePresets() {
  return useQuery({ queryKey: PRESETS_KEY, queryFn: fetchPresets, staleTime: Infinity })
}

export function useStrategies(enabled = true) {
  return useQuery({ queryKey: STRATEGIES_KEY, queryFn: fetchStrategies, staleTime: 60_000, enabled })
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

const LOOKS_COMPLETE = /^([A-Z]+:[A-Z0-9.]+|\d{4,6}|\d{1,5}\.HK|[A-Z]{1,5}(\.US)?)$/i

/** GET /defaults for the typed instrument, once typing pauses; the refusal (unknown code) as `error`. */
export function useDefaults(ticker: string) {
  const settled = useDebounced(ticker.trim().toUpperCase(), 400)
  const enabled = LOOKS_COMPLETE.test(settled)
  const query = useQuery({
    queryKey: defaultsKey(settled),
    queryFn: ({ signal }) => fetchDefaults(settled, signal),
    enabled,
    staleTime: 5 * 60_000,
    retry: false,
  })
  return {
    data: enabled ? query.data : undefined,
    loading: enabled && query.isFetching,
    error: enabled && query.isError ? refusal(query.error).message : null,
    settled,
  }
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
 * The person's own stocks as things to backtest. The service says which it takes (GET /defaults, the same answer
 * the form shows under a code). `desk` false (research-only mode, or the mode is not known): nothing is asked.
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
    if (answer.data) support[holdings[index].ticker] = { lot: answer.data.lot.minimum, refused: null }
    else if (answer.isError) {
      const { status, message } = refusal(answer.error)
      // Only the service's own refusal makes a stock unusable; after a failed request the run itself will tell.
      support[holdings[index].ticker] = { lot: null, refused: status !== undefined && status >= 400 && status < 500 ? message : null }
    }
  })
  const { usable, refused, pending } = splitSupport(holdings, support)
  return {
    usable, refused, loading: desk && (today.isPending || pending > 0),
    problem: today.isError && !today.data ? refusal(today.error).message : null,
    names: new Map(holdings.map((item) => [item.ticker, item.name])),
  }
}

/**
 * The height left for a column that stays in view while the page scrolls: from its place (or `gap` below the top)
 * down to `gap` above the end of the page's scroll box.
 */
export function useColumnHeight(column: RefObject<HTMLElement>, gap = 24): number | undefined {
  const [height, setHeight] = useState<number>()
  useLayoutEffect(() => {
    const element = column.current
    const page = element?.closest<HTMLElement>('#main')
    if (!element || !page) return
    const measure = () => {
      const top = element.getBoundingClientRect().top - page.getBoundingClientRect().top
      setHeight(Math.round(page.clientHeight - Math.max(top, gap) - gap)) // exact-ok: pixels
    }
    measure()
    page.addEventListener('scroll', measure, { passive: true })
    const observer = new ResizeObserver(measure)
    observer.observe(page)
    if (element.parentElement?.parentElement) observer.observe(element.parentElement.parentElement)
    return () => {
      page.removeEventListener('scroll', measure)
      observer.disconnect()
    }
  }, [column, gap])
  return height
}

/**
 * A run: its state polled every second until it finishes, then the full result once. The state is read
 * again whenever the run is shown (its AI reading may have been written since); the reading comes from
 * the newer of the two reads, never from the full result cached when the run finished.
 */
export function useRun(runId: string | null) {
  const state = useQuery({
    queryKey: runKey(runId ?? '', false),
    queryFn: ({ signal }) => fetchRun(runId!, false, signal),
    enabled: Boolean(runId),
    staleTime: 0,
    refetchOnMount: 'always',
    retry: (count, error) => count < 2 && refusal(error).status !== 404,
    refetchInterval: (query) => (query.state.data && isFinished(query.state.data.status) ? false : 1000),
    refetchIntervalInBackground: true,
  })
  const finished = state.data?.status === 'completed'
  const full = useQuery({
    queryKey: runKey(runId ?? '', true),
    queryFn: ({ signal }) => fetchRun(runId!, true, signal),
    enabled: Boolean(runId) && finished,
    staleTime: Infinity,
  })
  const snapshot: RunSnapshot | undefined = full.data ?? state.data
  return {
    snapshot,
    reflection: freshestReflection({ data: state.data, updatedAt: state.dataUpdatedAt }, { data: full.data, updatedAt: full.dataUpdatedAt }),
    result: full.data?.result ?? null,
    loading: Boolean(runId) && (state.isPending || (finished && full.isPending)),
    error: state.isError ? refusal(state.error) : full.isError ? refusal(full.error) : null,
    refetch: () => {
      void state.refetch()
      if (finished) void full.refetch()
    },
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
  const client = useQueryClient()
  const [view, setView] = useState<ReflectionView>({ status: 'none', result: null, message: null })
  const [starting, setStarting] = useState(false)
  const token = useRef(0)

  // A finished reading goes into both cached reads of the run, so reopening it shows the reading.
  const keep = (id: string, reflection: ReflectionSnapshot) => {
    for (const withResult of [false, true]) {
      client.setQueryData<RunSnapshot>(runKey(id, withResult), (old) => (old ? { ...old, reflection } : old))
    }
  }

  const poll = (id: string) => {
    const mine = ++token.current
    setView((current) => ({ ...current, status: 'pending', message: null }))
    void pollReflection(id, (run) => fetchRun(run, false), {
      isCancelled: () => token.current !== mine,
      onUpdate: (state: ReflectionState) => {
        if (token.current !== mine) return
        setView({ status: state.status === 'cancelled' ? 'none' : state.status, result: state.result, message: state.message })
        if (state.status === 'completed' || state.status === 'failed') keep(id, { status: state.status, result: state.result, message: state.message })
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
      if (answer.reflection?.status === 'completed') {
        setView({ status: 'completed', result: answer.reflection.result, message: null })
        keep(runId, answer.reflection)
      } else poll(runId)
    } catch (exc) {
      setView({ status: 'failed', result: null, message: refusal(exc).message })
    } finally {
      setStarting(false)
    }
  }
  return { view, start, starting }
}
