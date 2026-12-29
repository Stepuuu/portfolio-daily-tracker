// The form of 几只股票 outside its page, so that a result and the way back find it as it was left, and what starts, reads and stops a run.
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { create } from 'zustand'
import { cancelPortfolio, fetchPortfolio, portfolioKey, portfolioListKey, portfolioPath, startPortfolio } from '@/features/backtest/portfolio/api'
import type { PortfolioBody, PortfolioSnapshot } from '@/features/backtest/portfolio/contract'
import { keepPortfolio, keptPortfolio, type PortfolioForm } from '@/features/backtest/portfolio/form'
import { isGoing } from '@/features/backtest/portfolio/words'
import { refusal, type ApiRefusal } from '@/services/backtest'

interface PortfolioState {
  /** Account scope stays in this tab and never goes into a saved portfolio or request. */
  account: string
  selectAccount: (account: string) => void
  form: PortfolioForm
  change: (changes: Partial<PortfolioForm>) => void
  replace: (form: PortfolioForm) => void
}

export const usePortfolioForm = create<PortfolioState>((set, get) => ({
  account: '',
  selectAccount: (account) => set({ account }),
  form: keptPortfolio(),
  change: (changes) => get().replace({ ...get().form, ...changes }),
  replace: (form) => {
    keepPortfolio(form)
    set({ form })
  },
}))

/** Starts a run and goes to its address. What the service refuses is `refused`, until the next try. */
export function useStartPortfolio(): { start: (body: PortfolioBody) => Promise<void>; busy: boolean; refused: ApiRefusal | null } {
  const navigate = useNavigate()
  const client = useQueryClient()
  const [busy, setBusy] = useState(false)
  const [refused, setRefused] = useState<ApiRefusal | null>(null)
  const start = async (body: PortfolioBody) => {
    setBusy(true)
    setRefused(null)
    try {
      const { id } = await startPortfolio(body)
      void client.invalidateQueries({ queryKey: portfolioListKey })
      navigate(portfolioPath(id))
    } catch (error) {
      setRefused(refusal(error))
    } finally {
      setBusy(false)
    }
  }
  return { start, busy, refused }
}

export interface PortfolioRun {
  snapshot: PortfolioSnapshot | null
  loading: boolean
  /** It could not be read; `gone`: the service has no such run. */
  error: ApiRefusal | null
  gone: boolean
  stop: () => Promise<void>
  stopping: boolean
  retry: () => void
}

/** A run as the service has it, read every second until it is over. */
export function usePortfolioRun(id: string): PortfolioRun {
  const client = useQueryClient()
  const [stopping, setStopping] = useState(false)
  const query = useQuery({
    queryKey: portfolioKey(id), queryFn: ({ signal }) => fetchPortfolio(id, signal), staleTime: Infinity,
    retry: (count, error) => count < 2 && refusal(error).status !== 404,
    refetchInterval: ({ state }) => (isGoing(state.data) ? 1000 : false),
  })
  const error = query.isError && !query.data ? refusal(query.error) : null
  const stop = async () => {
    setStopping(true)
    try {
      client.setQueryData(portfolioKey(id), await cancelPortfolio(id))
    } catch {
      // It may have ended by itself in the meantime: the next read says so.
      void query.refetch()
    } finally {
      setStopping(false)
    }
  }
  return { snapshot: query.data ?? null, loading: query.isPending, error, gone: error?.status === 404, stop, stopping, retry: () => void query.refetch() }
}
