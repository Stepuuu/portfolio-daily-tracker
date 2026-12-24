// 结束 / 取消计划: a short dialog. Closing needs a reason (the backend refuses without one); cancelling
// may leave it empty. The backend's message is shown as it is; without an answer the plan is read back first.
import { useState } from 'react'
import { Button, Dialog, Field, InlineAlert, Textarea, toast } from '@/components/ui'
import { getApiErrorMessage, httpStatus } from '@/services/api'
import { cancelPlan, closePlan, fetchPlan } from '@/services/plans'
import { useRefreshPlans } from '@/features/plans/hooks'
import { lostAnswer, readBack } from '@/features/plans/readBack'
import { t } from '@/lib/i18n'

export interface EndPlanDialogProps {
  open: boolean
  mode: 'close' | 'cancel'
  planId: number
  onClose: () => void
  onDone: () => void
}

export function EndPlanDialog({ open, mode, planId, onClose, onDone }: EndPlanDialogProps) {
  const closing = mode === 'close'
  const [reason, setReason] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const refresh = useRefreshPlans()

  const submit = async () => {
    if (closing && !reason.trim()) {
      setError(t('请写明结束原因，例如“已到目标价卖出”或“跌破止损已离场”。'))
      return
    }
    setBusy(true)
    setError(null)
    try {
      try {
        if (closing) await closePlan(planId, reason.trim())
        else await cancelPlan(planId, reason.trim() || undefined)
      } catch (exc) {
        const wanted = closing ? 'closed' : 'cancelled'
        const found = lostAnswer(httpStatus(exc)) ? await readBack(async () => ((await fetchPlan(planId)).status === wanted ? true : undefined)) : null
        if (!found) throw exc
        if (found.state !== 'stored') throw new Error(t('没有收到后端的回答，还不知道计划有没有结束。请刷新后再看它的状态。'))
      }
      await refresh()
      toast.success(closing ? t('计划已结束，相关提醒已停用') : t('计划已取消，相关提醒已停用'))
      setReason('')
      onDone()
    } catch (exc) {
      setError(getApiErrorMessage(exc))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog
      open={open}
      onClose={onClose}
      size="sm"
      askBeforeDiscard
      title={closing ? t('结束计划') : t('取消计划')}
      description={closing ? t('计划结束后不能再修改，它的提醒会停用。') : t('取消后不能再启用，它的提醒会停用。需要时请新建计划。')}
      footer={(
        <>
          <Button variant="ghost" onClick={onClose}>{t('返回')}</Button>
          <Button variant="primary" loading={busy} onClick={() => void submit()}>{closing ? t('结束计划') : t('取消计划')}</Button>
        </>
      )}
    >
      <div className="flex flex-col gap-3">
        <Field label={closing ? t('结束原因') : t('取消原因（可不填）')} required={closing} error={error ?? undefined}>
          <Textarea rows={3} value={reason} onChange={(event) => setReason(event.target.value)} placeholder={closing ? t('例如：已到目标价卖出') : t('例如：不再看好')} />
        </Field>
        {!closing && <InlineAlert tone="info">{t('取消只改变这个计划，不会改动账本里的任何交易。')}</InlineAlert>}
      </div>
    </Dialog>
  )
}
