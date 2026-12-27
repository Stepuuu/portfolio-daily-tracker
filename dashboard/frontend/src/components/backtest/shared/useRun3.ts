// A run on the page: its state read quickly at first and then every second, its result once, and the later checks until they are done.
// While a new one is made, `before` is the finished run that was on screen, to stay there dimmed.
import { useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'

import { toast } from '@/components/ui'
import { codeOf } from '@/features/backtest/bars3'
import type { LibraryItem, RunBody3, RunResult3, RunSnapshot3 } from '@/features/backtest/contract'
import { previousOf, useDraft, type RunMark } from '@/features/backtest/draft'
import { paramShown } from '@/features/backtest/form3'
import { freshestReflection } from '@/features/backtest/reflection'
import { titleNumbers } from '@/features/backtest/result3'
import { isOpen, mergeTrust, nextCheck, nextRead, runPhase, type RunPhase } from '@/features/backtest/run3'
import {
  BACKTEST_KEY, CATALOG_KEY, HISTORY_KEY, LIBRARY_KEY, cancelRun, fetchRunPage, fetchRunState, fetchRunTrust, finishChecks, refusal, runPageKey, runStateKey, runTrustKey, type ApiRefusal,
} from '@/services/backtest'
import { t } from '@/lib/i18n'

export interface Run3 {
  id: string | null
  phase: RunPhase
  /** The newest state read: stage, progress, problem, log. */
  snapshot: RunSnapshot3 | null
  /** The result with the latest word of its checks; null until there is one. */
  result: RunResult3 | null
  /** The checks that are still being made. */
  checking: boolean
  /** The checks of this record were cut short: makes them up. null: there is nothing to make up. */
  finish: { act: () => void; busy: boolean } | null
  /** The finished run before this one, while this one has no result. */
  before: RunResult3 | null
  error: ApiRefusal | null
  stop: () => Promise<void>
  retry: () => void
}

const lasting = (count: number, error: unknown) => count < 2 && refusal(error).status !== 404

export function useRun3(id: string | null): Run3 {
  const client = useQueryClient()
  const last = useDraft((state) => state.last)
  const state = useQuery({
    queryKey: runStateKey(id ?? ''),
    queryFn: ({ signal }) => fetchRunState(id!, signal),
    enabled: Boolean(id),
    staleTime: 0,
    refetchOnMount: 'always',
    retry: lasting,
    refetchInterval: ({ state: { data, dataUpdateCount, error } }) => nextRead(data?.status, dataUpdateCount, error ? refusal(error) : null),
    refetchIntervalInBackground: true,
  })
  const finished = state.data?.status === 'completed'
  const page = useQuery({
    queryKey: runPageKey(id ?? ''), queryFn: ({ signal }) => fetchRunPage(id!, signal), enabled: Boolean(id) && finished, staleTime: Infinity, retry: lasting,
  })
  // Asked for schema 3, an older service answers with its own shape, which these pages cannot read.
  const older = Boolean(page.data?.result) && (page.data?.result?.schema as number | undefined) !== 3
  const full = older ? null : page.data?.result ?? null
  const trust = useQuery({
    queryKey: runTrustKey(id ?? ''),
    queryFn: ({ signal }) => fetchRunTrust(id!, signal),
    enabled: Boolean(id) && Boolean(full) && isOpen(page.data?.checks),
    staleTime: 0,
    retry: false,
    refetchInterval: ({ state: { data, error } }) => nextCheck(data?.checks, Boolean(data), error ? refusal(error) : null),
    refetchIntervalInBackground: true,
  })
  // The last word goes into the kept result, so opening the run again shows it at once.
  const answer = trust.data
  useEffect(() => {
    if (!id || !answer || isOpen(answer.checks)) return
    client.setQueryData<RunSnapshot3>(runPageKey(id), (old) => (old?.result ? { ...old, checks: answer.checks, result: mergeTrust(old.result, answer) } : old))
  }, [id, answer, client])

  // A record whose checks were cut short (another run began, the program was closed) says so, and they are made up when somebody asks for it: a page
  // that is only opened runs nothing and changes no record.
  const cut = full !== null && page.data?.checks?.state === 'stopped' && page.data.saved_to_history
  const [finishing, setFinishing] = useState(false)
  const finish = () => {
    if (!id || finishing) return
    setFinishing(true)
    finishChecks(id).then(({ checks }) => {
      client.removeQueries({ queryKey: runTrustKey(id) })
      client.setQueryData<RunSnapshot3>(runPageKey(id), (old) => old && { ...old, checks: checks ?? { state: 'waiting', done: 0, total: 0 } })
    }, (exc) => { toast.warn(refusal(exc).message) }).finally(() => setFinishing(false))
  }

  // A run that came to an end here is a new record, and may have brought bars: the lists that were read before it are old.
  const open = useRef<string | null>(null)
  const status = state.data?.status
  useEffect(() => {
    if (status === 'queued' || status === 'running') open.current = id
    else if (status && open.current === id) {
      open.current = null
      for (const queryKey of [HISTORY_KEY, CATALOG_KEY, LIBRARY_KEY, [...BACKTEST_KEY, 'preflight']]) void client.invalidateQueries({ queryKey })
    }
  }, [id, status, client])

  const failure = state.isError ? state.error : page.isError ? page.error : null
  const error: ApiRefusal | null = failure ? refusal(failure) : older ? { status: undefined, message: t('后端比网页旧，读不出这种结果。请更新并重启后端。'), errors: [] } : null
  const before = !full && last && last.id !== id ? client.getQueryData<RunSnapshot3>(runPageKey(last.id))?.result ?? null : null
  // A model's reading is written later, on request: a run opened again must not show the one kept with its result when its state says more.
  const reflection = freshestReflection({ data: state.data, updatedAt: state.dataUpdatedAt }, { data: page.data, updatedAt: page.dataUpdatedAt })
  const found = page.data ?? state.data ?? null
  return {
    id, before, error,
    phase: runPhase(id, state.data, error, Boolean(full)),
    snapshot: found && reflection && reflection !== found.reflection ? { ...found, reflection } : found,
    result: full && mergeTrust(full, answer),
    checking: isOpen((answer ?? page.data)?.checks),
    finish: cut ? { act: finish, busy: finishing } : null,
    stop: async () => {
      if (!id) return
      await cancelRun(id)
      await state.refetch()
    },
    retry: () => {
      void state.refetch()
      if (finished) void page.refetch()
    },
  }
}

const titled = (stock: string, method: string | null, numbers: string): string => [stock, [method, numbers].filter(Boolean).join(' ')].filter(Boolean).join(' · ')

/** "贵州茅台 · 双均线 10/30", for the bar, the lists and the line of the previous run. `method`: its name in the list; a text that is not in it is called what the run
 *  calls it. */
export const runTitle = (result: Pick<RunResult3, 'facts' | 'settings' | 'manifest'>, method: string | null): string =>
  titled(result.facts.name ?? codeOf(result.facts.ticker), method ?? result.facts.strategy?.name ?? null, titleNumbers(result.settings))

/** The same of a run that has no result: what it was asked with. */
export const askedTitle = (body: Pick<RunBody3, 'ticker' | 'params'>, name: string | null, method: LibraryItem | null): string =>
  titled(name ?? codeOf(body.ticker), method?.name ?? null, titleNumbers((method?.params ?? []).map((param) => ({
    group: 'strategy', label: param.label, value: body.params?.[param.key] ?? param.default, text: paramShown(param, asTexts(body.params)),
    default: (body.params?.[param.key] ?? param.default) === param.default,
  }))))

const asTexts = (params: RunBody3['params']): Record<string, string> => Object.fromEntries(Object.entries(params ?? {}).map(([key, value]) => [key, String(value)]))

/** Keeps the finished run on screen among those of this visit. */
export function useShownRun(result: RunResult3 | null, title: string) {
  const id = result?.run_id
  useEffect(() => {
    if (!result || !id) return
    useDraft.getState().shown({ id, ticker: result.facts.ticker, title, total_return: result.core.strategy.total_return })
  }, [id, title])
}

/** The run of the same stock before this one and its lines, read once 上一次 is laid over the chart. */
export function usePreviousRun(id: string | null, ticker: string | undefined): { mark: RunMark | null; on: boolean; toggle: () => void; result: RunResult3 | null; problem: string | null } {
  const { recent, overlay, setOverlay } = useDraft()
  const mark = previousOf(recent, id, ticker)
  const on = overlay && mark !== null
  const query = useQuery({
    queryKey: runPageKey(mark?.id ?? ''), queryFn: ({ signal }) => fetchRunPage(mark!.id, signal), enabled: on, staleTime: Infinity, retry: lasting,
  })
  return { mark, on, toggle: () => setOverlay(!overlay), result: on ? query.data?.result ?? null : null, problem: on && query.isError ? refusal(query.error).message : null }
}
