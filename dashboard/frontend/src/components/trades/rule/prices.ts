// The prices an answer still waits for: the download of 看数据, started by the page itself. For 按规则对账 and for the line before a purchase.
import { useEffect, useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useUpdateJob, useUpdates } from '@/components/backtest/data/updates'
import { useAppMode } from '@/components/shell/useAppMode'
import { stockKey } from '@/features/backtest/bars3'
import { stocksToFetch } from '@/features/trades/rule'
import { MY_RULE_STATE_KEY } from '@/services/myRule'
import type { RuleCheckPayload } from '@/services/ruleCheck'

const NONE: string[] = []

/** The download, whoever started it. */
export function usePriceUpdate() {
  const { readOnlyReason } = useAppMode()
  const job = useUpdateJob()
  const { id, starting, start } = useUpdates()
  // A job that is known by its number only, before the first word about it, counts as one that runs.
  return { job, start, readOnlyReason, running: starting !== null || (id !== null && (!job || job.status === 'running')) }
}

/**
 * The page starts the download by itself, once a visit for each stock and not while another one runs, and asks once more when it has ended.
 * A stock that failed is left to the person (再试一次). `coming`: the figures will still change by themselves.
 */
export function useMissingPrices(
  { job, running, start, readOnlyReason }: ReturnType<typeof usePriceUpdate>, quotes: Pick<RuleCheckPayload['quotes'], 'update'> | undefined, isFetching: boolean,
  refetch: () => Promise<unknown>,
) {
  const asked = useRef(new Map<string, string | null>())
  const failed = useRef(new Set<string>())
  // A question is due when the download has ended: what it brought came after the last one.
  const due = useRef(false)
  const client = useQueryClient()
  const [asking, setAsking] = useState(false)
  const [started, setStarted] = useState(false)
  for (const { ticker, status } of job?.items ?? []) if (status === 'failed') failed.current.add(stockKey(ticker))
  const next = quotes && !readOnlyReason ? stocksToFetch(quotes, asked.current, failed.current) : NONE

  useEffect(() => {
    if (!next.length || running) return
    const from = quotes!.update!.start
    next.forEach((ticker) => asked.current.set(ticker, from))
    setStarted(true)
    void start(next, from ? { start: from } : undefined)
  })
  useEffect(() => {
    if (running) due.current = true
    if (running || !due.current || isFetching) return
    due.current = false
    if (!quotes) return
    setAsking(true)
    void refetch().finally(() => setAsking(false))
    // What his own rule asks for rests on the same prices.
    void client.invalidateQueries({ queryKey: MY_RULE_STATE_KEY })
  })
  return { started, coming: running || asking || due.current || next.length > 0 }
}
