import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Button, Checkbox, Dialog, Field, InlineAlert, Input, Select, cx, focusRing, toast } from '@/components/ui'
import { getApiErrorMessage } from '@/services/api'
import { saveSchedule, scheduleKey, type Portfolio, type Schedule } from '@/services/portfolioResearch'
import { t } from '@/lib/i18n'
import { fromScope, invalidScope, ScopeForm, type Draft } from './ScopeForm'

const weekdays = [t('周一'), t('周二'), t('周三'), t('周四'), t('周五'), t('周六'), t('周日')]

export function ScheduleDialog({ current, draft, portfolio, onClose, readOnly }: {
  current: Schedule
  draft: Draft
  portfolio: Portfolio
  onClose: () => void
  readOnly?: string
}) {
  const client = useQueryClient()
  const [enabled, setEnabled] = useState(current.enabled)
  const [time, setTime] = useState(current.time)
  const [days, setDays] = useState(current.weekdays)
  const [language, setLanguage] = useState(current.language)
  const [scope, setScope] = useState(() => fromScope(current))
  const saving = useMutation({
    mutationFn: saveSchedule,
    onSuccess: (next) => {
      client.setQueryData(scheduleKey, next)
      toast.success(next.enabled ? t('定时研判已保存') : t('定时研判已暂停'))
      onClose()
    },
  })
  const blocked = readOnly || (enabled && (!days.length || !time) ? t('请选择运行日期和时间。') : undefined)
    || (enabled ? invalidScope(scope, portfolio) : undefined)
  const submit = () => {
    if (blocked || saving.isPending) return
    const { next_run_at: _, ...previous } = current
    saving.mutate(enabled
      ? { ...scope, tickers: scope.tickers ?? [], question: scope.question.trim(), language, weekdays: days, time, enabled }
      : { ...previous, enabled })
  }
  return (
    <Dialog open size="lg" title={t('定时研判')} onClose={() => { if (!saving.isPending) onClose() }} closeOnBackdrop={false}
      footer={<>
        <Button onClick={onClose} disabled={saving.isPending}>{t('取消')}</Button>
        <Button variant="primary" onClick={submit} disabledReason={blocked} disabled={!enabled && !current.enabled} loading={saving.isPending}>
          {enabled ? t('保存计划') : t('暂停计划')}
        </Button>
      </>}>
      <div className="flex flex-col gap-4">
        <Checkbox label={t('开启定时研判')} checked={enabled} disabled={!!readOnly || saving.isPending} onChange={(event) => setEnabled(event.target.checked)} />
        {enabled && (
          <fieldset disabled={!!readOnly || saving.isPending} className="flex min-w-0 flex-col gap-4">
            <div className="flex flex-wrap items-start gap-4">
              <Field label={t('运行时间（北京时间）')} className="min-w-0 flex-1 basis-40">
                <Input type="time" value={time} onChange={(event) => setTime(event.target.value)} />
              </Field>
              <Field label={t('报告语言')} className="min-w-0 flex-1 basis-40">
                <Select options={[{ value: 'zh', label: t('中文') }, { value: 'en', label: 'English' }]} value={language}
                  onChange={(event) => setLanguage(event.target.value === 'zh' ? 'zh' : 'en')} />
              </Field>
            </div>
            <div className="flex flex-wrap gap-1.5" role="group" aria-label={t('运行日期')}>
              {weekdays.map((label, i) => {
                const day = i + 1
                const selected = days.includes(day)
                return (
                  <button key={day} type="button" aria-pressed={selected} onClick={() => setDays(selected ? days.filter((d) => d !== day) : [...days, day].sort())}
                    className={cx('min-h-9 flex-1 whitespace-nowrap rounded-md border border-line px-2 text-table aria-pressed:border-accent aria-pressed:bg-accent/10 aria-pressed:text-accent', focusRing)}>
                    {label}
                  </button>
                )
              })}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
              <h3 className="text-body font-medium">{t('定时研究范围')}</h3>
              <Button size="sm" onClick={() => setScope(draft)}>{t('使用页面当前选择')}</Button>
            </div>
            <ScopeForm draft={scope} onChange={setScope} portfolio={portfolio} />
            <p className="text-table text-fg-2">{scope.tickers === null
              ? t('每次按所选账户的最新持仓运行，包含新买入的标的。')
              : t('定时只看已选标的，卖出清仓后自动略过。点全选可跟随最新持仓。')}</p>
          </fieldset>
        )}
        {readOnly && <InlineAlert>{readOnly}</InlineAlert>}
        {saving.isError && <InlineAlert tone="warn">{getApiErrorMessage(saving.error)}</InlineAlert>}
      </div>
    </Dialog>
  )
}
