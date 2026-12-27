// What can be done with a finished run besides running it: 收藏, and running a saved one again.
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from '@/components/ui'
import { useAppMode } from '@/components/shell/useAppMode'
import type { RunSnapshot3 } from '@/features/backtest/contract'
import { runPath } from '@/features/backtest/model'
import { HISTORY_KEY, refusal, rerunRecord, runPageKey, saveRun, toggleStar } from '@/services/backtest'
import { t } from '@/lib/i18n'

/** The star of the bar. A run that is not kept yet is kept first. */
export function useStar(snapshot: RunSnapshot3 | null): { on: boolean; toggle: () => void; disabledReason?: string } | null {
  const client = useQueryClient()
  const { readOnlyReason } = useAppMode()
  const [mine, setMine] = useState<{ id: string; on: boolean } | null>(null)
  if (!snapshot?.result) return null
  const id = snapshot.run_id
  const on = mine?.id === id ? mine.on : snapshot.starred === true
  const toggle = async () => {
    try {
      if (!snapshot.saved_to_history) await saveRun(id)
      const { starred } = await toggleStar(id)
      setMine({ id, on: starred })
      client.setQueryData<RunSnapshot3>(runPageKey(id), (old) => old && { ...old, starred, saved_to_history: true })
      void client.invalidateQueries({ queryKey: HISTORY_KEY })
    } catch (exc) {
      toast.warn(t('没有收藏：{message}', { message: refusal(exc).message }))
    }
  }
  return { on, toggle: () => void toggle(), disabledReason: readOnlyReason }
}

/** Puts a finished run into the records after all, when the service could not do it by itself. */
export function useKeep(id: string): { busy: boolean; keep: () => void } {
  const client = useQueryClient()
  const [busy, setBusy] = useState(false)
  const keep = async () => {
    setBusy(true)
    try {
      await saveRun(id)
      client.setQueryData<RunSnapshot3>(runPageKey(id), (old) => old && { ...old, saved_to_history: true, save_note: null })
      void client.invalidateQueries({ queryKey: HISTORY_KEY })
      toast.success(t('已存进记录'))
    } catch (exc) {
      toast.warn(t('还是没有存成：{message}', { message: refusal(exc).message }))
    } finally {
      setBusy(false)
    }
  }
  return { busy, keep: () => void keep() }
}

/** Runs a saved record again and opens the new run: 'real' for one made on the vendor's adjusted prices. */
export function useRerun(): { busy: boolean; rerun: (id: string, prices?: 'same' | 'real') => void } {
  const navigate = useNavigate()
  const { unknown } = useAppMode()
  const [busy, setBusy] = useState(false)
  const rerun = async (id: string, prices: 'same' | 'real' = 'same') => {
    setBusy(true)
    try {
      navigate(runPath((await rerunRecord(id, prices, !unknown)).run_id))
    } catch (exc) {
      toast.warn(t('回测没有开始：{message}', { message: refusal(exc).message }))
    } finally {
      setBusy(false)
    }
  }
  return { busy, rerun: (id, prices) => void rerun(id, prices) }
}
