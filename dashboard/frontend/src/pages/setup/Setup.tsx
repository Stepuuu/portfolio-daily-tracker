// 设置向导 (/setup, plan EN-5): from a fresh checkout (or the v3.2 holdings file) to a working Today page.
// Six steps (研究模式: 欢迎, AI 助手, 完成), each showing its real state from GET /api/setup/status; every
// step can be skipped and opened again, and none blocks the app. `?step=` is the step shown (without it a
// visit resumes where setup stands), `?start=` the way chosen on 欢迎. 稍后再说 dismisses the wizard, so
// Today never sends the person here again. In the demo every step is viewable and nothing can be saved.
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useMutation } from '@tanstack/react-query'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { Button, InlineAlert, Page, PageHeader, Skeleton, buttonClass, toast } from '@/components/ui'
import { getApiErrorMessage } from '@/services/api'
import { dismissSetup } from '@/services/setup'
import {
  STEP_LABELS, itemsOf, neighbours, parseStart, parseStep, resumeStep, stepState, stepsFor, type StartChoice, type StepId,
} from '@/features/setup/steps'
import { useAppMode } from '@/components/shell/useAppMode'
import { useWideNav } from '@/components/shell/useNavModel'
import { AccountStep } from './AccountStep'
import { AiStep } from './AiStep'
import { DoneStep } from './DoneStep'
import { FeesStep } from './FeesStep'
import { MarketStep } from './MarketStep'
import { Stepper } from './Stepper'
import { WelcomeStep } from './WelcomeStep'
import { useRefreshSetup, useSetupStatus } from './useSetup'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

export default function Setup() {
  const { mode, lab, demo, readOnly, readOnlyReason } = useAppMode()
  const wide = useWideNav() // then the header above the page names it
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const status = useSetupStatus()
  const refresh = useRefreshSetup()
  const steps = stepsFor(mode)
  const items = status.data?.items
  const requested = parseStep(params.get('step'), steps)
  const step: StepId | null = requested ?? (status.isPending ? null : resumeStep(steps, items))
  const start = parseStart(params.get('start'))
  const { previous, next } = step ? neighbours(steps, step) : { previous: null, next: null }
  const state = step ? stepState(step, items) : 'unknown'

  const go = (target: StepId, choice: StartChoice | null = start) => {
    const query: Record<string, string> = { step: target }
    if (choice) query.start = choice
    setParams(query)
    document.getElementById('main')?.scrollTo(0, 0)
  }
  const dismiss = useMutation({
    mutationFn: dismissSetup,
    onSuccess: async () => {
      await refresh()
      toast.info(t('已关闭设置向导：今日页不会再自动打开它，可在设置中重新运行。'))
      navigate(lab ? '/lab' : '/')
    },
    onError: (error) => toast.warn(t('没有关闭：{getApiErrorMessage}', { getApiErrorMessage: getApiErrorMessage(error) })),
  })

  const later = readOnly ? (
    <Link to={lab ? '/lab' : '/'} className={buttonClass({ variant: 'ghost' })}>{tx('返回{labPart}', { labPart: lab ? t('研究工作台') : t('今日') })}</Link>
  ) : (
    <Button variant="ghost" loading={dismiss.isPending} onClick={() => dismiss.mutate()} title={t('以后不再自动打开向导；可在设置中重新运行')}>
      {t('稍后再说')}
    </Button>
  )

  const nextLabel = step === 'welcome' ? t('开始') : state === 'todo' ? t('跳过这一步') : t('下一步')
  return (
    <Page narrow className="text-body text-fg">
      <PageHeader title={t('设置向导')} titleShown={!wide} description={t('每一步都显示当前状态，都可以跳过；之后可在设置中重新打开。')} actions={later} />
      {demo && (
        <InlineAlert tone="info" title={t('演示模式：只能浏览')}>
          {tx('每一步都可以查看，但不能保存任何设置（{readOnlyReason}）。', { readOnlyReason })}
        </InlineAlert>
      )}
      {status.isError && (
        <InlineAlert tone="warn" title={t('读不到设置状态')} action={<Button size="sm" onClick={() => void status.refetch()}>{t('重试')}</Button>}>
          {tx('{getApiErrorMessage}；各步骤仍可浏览，状态显示为不可用。', { getApiErrorMessage: getApiErrorMessage(status.error) })}
        </InlineAlert>
      )}
      <Stepper steps={steps} current={step} items={items} onSelect={(target) => go(target)} />

      <section aria-label={step ? STEP_LABELS[step] : t('正在读取')} className="flex min-w-0 flex-col gap-6">
        {step === null && <Skeleton lines={5} />}
        {step === 'welcome' && (
          <WelcomeStep
            lab={lab}
            start={start}
            onChoose={(choice) => (choice === 'demo' ? go('welcome', 'demo') : go('account', choice))}
          />
        )}
        {step === 'account' && (
          <AccountStep
            start={start}
            onStart={(way) => go('account', way)}
            opening={items?.find((item) => item.id === 'opening')}
            legacy={items?.find((item) => item.id === 'legacy')}
            refresh={() => void refresh()}
            refreshing={status.isFetching}
          />
        )}
        {step === 'fees' && <FeesStep item={items?.find((item) => item.id === 'fees')} refresh={() => void refresh()} />}
        {step === 'market' && <MarketStep items={itemsOf('market', items)} refresh={() => void status.refetch()} refreshing={status.isFetching} />}
        {step === 'ai' && <AiStep refresh={refresh} />}
        {step === 'done' && <DoneStep items={items ?? []} complete={status.data?.setup_complete ?? null} refresh={refresh} />}
      </section>

      {step && step !== 'done' && (
        <nav aria-label={t('向导翻页')} className="flex items-center justify-between gap-3 border-t border-line pt-4">
          {previous ? (
            <Button variant="ghost" icon={ChevronLeft} onClick={() => go(previous)}>{t('上一步')}</Button>
          ) : <span />}
          {next && (
            <Button variant={state === 'todo' ? 'secondary' : 'primary'} onClick={() => go(next)}>
              {nextLabel}
              <ChevronRight size={16} aria-hidden />
            </Button>
          )}
        </nav>
      )}
    </Page>
  )
}
