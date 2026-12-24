// 新建 / 编辑计划: short on purpose. Required: 标的, 为什么买, 什么情况说明我错了. Everything else is
// optional and prefilled where it can be (the only account that holds the ticker, a review date a month
// ahead, the current price as a placeholder). Saving makes a draft; 保存并启用 also turns the alert rules
// on and lists them. The backend's 409 / 422 messages are shown as they are. Every way of submitting (Enter,
// 保存草稿, 保存并启用) shares one in-flight guard, so a slow save is never sent twice. An edit sends only what
// changed, with the version it was made against; a plan changed meanwhile is refused (409) and the dialog
// lists what changed. A save without an answer is looked up before anything is said or sent again, so no plan is
// stored twice. The price hint keeps the backend's digits, with the quote's source, time and status.
import { useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Badge, Button, DateInput, Dialog, Field, InlineAlert, MoneyInput, NumberInput, SegmentedControl, Select, Textarea, cx, toast } from '@/components/ui'
import { TickerInput } from '@/components/inputs/TickerInput'
import { useAppMode } from '@/components/shell/useAppMode'
import { fmtDate, fmtNumber, fmtPrice } from '@/lib/format'
import { getApiErrorMessage, httpStatus } from '@/services/api'
import { activatePlan, createPlan, fetchPlan, fetchPlans, updatePlan } from '@/services/plans'
import { fetchQuotes } from '@/services/today'
import {
  currencyOf, editRequest, emptyForm, estimateMaxLoss, formFromPlan, formToBody, missingFields, type FormField, type PlanForm, type SizeMode,
} from '@/features/plans/form'
import { useCachedToday, usePlanDetail, usePlanList, useRefreshPlans } from '@/features/plans/hooks'
import { UnknownOutcome, lostAnswer, notConfirmed, planHolds, readBack, storedPlan } from '@/features/plans/readBack'
import { usePlanUi, type PlanFormRequest } from '@/features/plans/store'
import { alertRuleText, changedFields, isEnded, plansOfListing, sameListing } from '@/features/plans/view'
import type { Plan, PlanBody, PlanDetail } from '@/features/plans/types'
import { isMidday } from '@/features/market/watchlist'
import { quoteLine } from '@/features/today/quoteStatus'
import { DISPLAY_ZONE } from '@/features/today/session'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

const TICKER_SHAPE = /^[A-Za-z]{2,6}:[A-Za-z0-9.\-]{1,12}$/

function Body({ request, plan: opened }: { request: PlanFormRequest; plan: Plan | null }) {
  // The plan as it was when the form opened: the form's values and the edit's base and version. The detail
  // query refreshes underneath; following it would send the form's old values against the new version and
  // silently revert a change made elsewhere instead of refusing it (409).
  const [plan] = useState(opened)
  const close = usePlanUi((state) => state.closeForm)
  const openPlan = usePlanUi((state) => state.openPlan)
  const { readOnlyReason } = useAppMode()
  const today = useCachedToday()
  const refresh = useRefreshPlans()
  const todayDate = today ? fmtDate(today.as_of, { timeZone: DISPLAY_ZONE }) : fmtDate(new Date(), { timeZone: DISPLAY_ZONE })
  const [form, setForm] = useState<PlanForm>(() => (plan ? formFromPlan(plan) : emptyForm(todayDate, request.mode === 'new' ? request.preset : undefined)))
  const [errors, setErrors] = useState<Partial<Record<FormField, string>>>({})
  const [apiError, setApiError] = useState<{ title: string; message: string; saved: boolean; changes?: string[] } | null>(null)
  const [busy, setBusy] = useState<'draft' | 'activate' | null>(null)
  // The plan as last saved from this dialog: later saves are edits of it.
  const [saved, setSaved] = useState<Plan | null>(null)
  const [result, setResult] = useState<PlanDetail | null>(null)
  const [accountTouched, setAccountTouched] = useState(false)
  // One save at a time, whichever way it was asked for (Enter, 保存草稿, 保存并启用).
  const inFlight = useRef(false)
  /** The last new plan that got no answer: what was sent, and the plans there were before it. */
  const lost = useRef<{ sent: PlanBody; known: ReadonlySet<number> | null } | null>(null)
  const [checking, setChecking] = useState(false)

  const locked = plan?.status === 'active'
  const editing = plan !== null || saved !== null
  const status = plan?.status ?? 'draft'
  const set = <K extends keyof PlanForm>(key: K, value: PlanForm[K]) => setForm((current) => ({ ...current, [key]: value }))
  const currency = currencyOf(form.ticker)
  const ticker = form.ticker.trim().toUpperCase()
  const quote = useQuery({
    queryKey: ['plan-form-quote', ticker],
    queryFn: () => fetchQuotes([ticker]),
    enabled: TICKER_SHAPE.test(ticker),
    staleTime: 30_000,
    retry: false,
  })
  const quoted = quote.data?.quotes[0] ?? null
  const price = quoted?.price ?? null
  const accounts = (today?.accounts ?? []).map((account) => account.name)
  const heldIn = (today?.accounts ?? []).filter((account) => account.positions.some((row) => sameListing(row.ticker, ticker))).map((account) => account.name)
  const plans = usePlanList().data?.items
  // The open plans this one would stand beside: only one of an account can be active.
  const beside = plan || saved || !ticker ? [] : plansOfListing(plans ?? [], ticker, form.account || null).filter((item) => !isEnded(item.status))
  const estimate = estimateMaxLoss(form)
  const reason = readOnlyReason

  // The only account that holds the ticker is the likely scope of the plan; a choice the user made stays.
  const changeTicker = (value: string) => {
    const held = (today?.accounts ?? []).filter((account) => account.positions.some((row) => sameListing(row.ticker, value)))
    setForm((current) => ({ ...current, ticker: value, account: accountTouched || locked ? current.account : held.length === 1 ? held[0].name : '' }))
    setErrors((current) => ({ ...current, ticker: undefined }))
  }

  const submit = async (activate: boolean) => {
    if (inFlight.current) return
    inFlight.current = true
    try {
      await save(activate)
    } finally {
      inFlight.current = false
    }
  }

  const look = async <T,>(read: () => Promise<T | undefined>, waits?: number[]) => {
    setChecking(true)
    const found = await readBack(read, waits)
    setChecking(false)
    return found
  }

  /** The form as a new plan: stored now, or found among the plans when the answer to it was lost. */
  const create = async (body: PlanBody): Promise<Plan> => {
    const before = lost.current
    const known = before ? before.known : plans ? new Set(plans.map((item) => item.id)) : null
    const find = (sent: PlanBody) => async () => storedPlan((await fetchPlans('all')).items, sent, known)
    if (before) {
      const found = await look(find(before.sent), [0])
      if (found.state === 'unreadable') throw new UnknownOutcome(notConfirmed(found.state, t('个计划'), t('保存草稿')))
      if (found.state === 'stored') {
        lost.current = null
        setSaved(found.record)
        return update(found.record, body)
      }
    }
    try {
      return await createPlan(body)
    } catch (exc) {
      if (!lostAnswer(httpStatus(exc))) throw exc
      lost.current = { sent: body, known }
      const found = await look(find(body))
      if (found.state !== 'stored') throw new UnknownOutcome(notConfirmed(found.state, t('个计划'), t('保存草稿')))
      lost.current = null
      return found.record
    }
  }

  /** The form as an edit of `base`. A lost answer, and a refusal because of it (409), may mean that it is stored. */
  const update = async (base: Plan, body: PlanBody): Promise<Plan> => {
    const edit = planHolds(base, body) ? null : editRequest(base, form)
    if (!edit) return base
    try {
      return await updatePlan(base.id, edit)
    } catch (exc) {
      const unanswered = lostAnswer(httpStatus(exc))
      if (!unanswered && httpStatus(exc) !== 409) throw exc
      const found = await look(async () => {
        const now = await fetchPlan(base.id)
        return planHolds(now, body) ? now : undefined
      }, unanswered ? undefined : [0])
      if (found.state === 'stored') return found.record
      throw unanswered ? new UnknownOutcome(notConfirmed(found.state, t('次修改'), base.status === 'draft' ? t('保存草稿') : t('保存'))) : exc
    }
  }

  const save = async (activate: boolean) => {
    const missing = missingFields(form)
    setErrors(missing)
    setApiError(null)
    if (Object.keys(missing).length) return
    setBusy(activate ? 'activate' : 'draft')
    const base = saved ?? plan
    let current: Plan
    try {
      const body = formToBody(form)
      current = base === null ? await create(body) : await update(base, body)
      setSaved(current)
      await refresh()
    } catch (exc) {
      let changes: string[] | undefined
      if (base !== null && httpStatus(exc) === 409) {
        // Changed elsewhere since this form was opened: say what, so the person can decide.
        try {
          changes = changedFields(base, await fetchPlan(base.id))
        } catch {
          changes = undefined
        }
      }
      setApiError({ title: exc instanceof UnknownOutcome ? t('结果未知') : t('没有保存'), message: getApiErrorMessage(exc), saved: false, changes })
      setBusy(null)
      return
    }
    if (!activate) {
      setBusy(null)
      toast.success(plan ? t('计划已保存') : t('计划已保存为草稿'))
      close()
      openPlan(current.id)
      return
    }
    const { id } = current
    try {
      let activated: PlanDetail
      if (current.status === 'active') activated = await fetchPlan(id)
      else {
        try {
          activated = await activatePlan(id)
        } catch (exc) {
          if (!lostAnswer(httpStatus(exc))) throw exc
          const found = await look(async () => {
            const now = await fetchPlan(id)
            return now.status === 'active' ? now : undefined
          })
          if (found.state !== 'stored') throw new UnknownOutcome(t('没有收到后端的回答，还不知道计划有没有启用。'))
          activated = found.record
        }
      }
      await refresh()
      setResult(activated)
    } catch (exc) {
      setApiError({
        title: exc instanceof UnknownOutcome ? t('已保存为草稿，是否启用未知') : t('已保存为草稿，但没有启用'), message: getApiErrorMessage(exc), saved: true,
      })
    } finally {
      setBusy(null)
    }
  }

  if (result) {
    const rules = (result.alerts ?? []).filter((rule) => rule.enabled)
    return (
      <Dialog
        key="done"
        open
        onClose={() => { close(); openPlan(result.id) }}
        size="md"
        title={t('计划已启用')}
        description={rules.length ? t('已创建 {count} 条提醒规则；触发时会通知你，不会自动下单。', { count: rules.length }) : t('没有创建新的提醒规则。')}
        footer={<Button variant="primary" data-autofocus onClick={() => { close(); openPlan(result.id) }}>{t('查看计划')}</Button>}
      >
        <div className="flex flex-col gap-3">
          {result.alerts === null && <InlineAlert tone="warn">{result.alerts_error ?? t('提醒规则暂时无法读取（不可用）。')}</InlineAlert>}
          {rules.length > 0 && (
            <ul aria-label={t('提醒规则')} className="flex flex-col gap-1 text-body">
              {rules.map((rule) => <li key={rule.id}>{alertRuleText(rule)}</li>)}
            </ul>
          )}
          {result.alert_notes.map((note) => <InlineAlert key={note} tone="info">{note}</InlineAlert>)}
        </div>
      </Dialog>
    )
  }

  const sizeLabel = form.sizeMode === 'weight' ? t('计划仓位（占组合）') : t('计划股数')
  // The backend's digits, its source and time, and amber when the quote is not verified (stale, 昨收价 ...).
  const line = quoted ? quoteLine(quoted.quote, todayDate, quoted.estimated, quoted.estimated_reason, isMidday(ticker, quoted.quote, today?.session)) : null
  const priceHint = price && quoted ? (
    <span title={line?.chip?.title ?? undefined}>
      {tx('现价 {price}', { price: fmtPrice(price, currency ?? 'CNY', 'stock', { symbol: (currency ?? 'CNY') !== 'CNY', exact: true }) })}
      {line?.meta && <span className="ml-1 text-fg-3">{line.meta}</span>}
      {line?.chip && <span className={cx('ml-1', line.chip.tone === 'warn' ? 'text-warn' : 'text-fg-3')}>{line.chip.label}</span>}
    </span>
  ) : undefined
  const placeholder = price ? fmtPrice(price, currency ?? 'CNY', 'stock', { exact: true }) : ''
  const money = (label: string, key: 'entryLow' | 'entryHigh' | 'stop' | 'target', hint?: string) => (
    <Field label={label} hint={hint}>
      <MoneyInput currency={currency ?? 'CNY'} value={form[key]} onValueChange={(value) => set(key, value)} placeholder={placeholder} />
    </Field>
  )

  return (
    <Dialog
      key="form"
      open
      onClose={close}
      size="md"
      closeOnBackdrop={false}
      askBeforeDiscard
      title={plan ? t('编辑交易计划') : t('新建交易计划')}
      description={t('写下为什么买、什么情况说明判断错了；价格和仓位可以之后再补。计划只用于记录和提醒，不会下单。')}
      footer={(
        <>
          <Button variant="ghost" onClick={close}>{t('取消')}</Button>
          <Button loading={busy === 'draft'} disabledReason={reason ?? (busy ? t('正在保存') : undefined)} onClick={() => void submit(false)}>{editing && status !== 'draft' ? t('保存') : t('保存草稿')}</Button>
          {status !== 'active' && (
            <Button variant="primary" loading={busy === 'activate'} disabledReason={reason ?? (busy ? t('正在保存') : undefined)} onClick={() => void submit(true)}>{t('保存并启用')}</Button>
          )}
        </>
      )}
    >
      <form
        className="flex flex-col gap-4"
        noValidate
        onSubmit={(event) => { event.preventDefault(); void submit(false) }}
      >
        {checking && <p role="status" className="text-table text-fg-2">{t('没有收到后端的回答，正在核对是否已经存入…')}</p>}
        {apiError && (
          <InlineAlert tone="warn" title={apiError.title}>
            {apiError.message}
            {apiError.changes && apiError.changes.length > 0 && (
              <div className="mt-1">
                {t('期间的修改：')}
                <ul aria-label={t('期间的修改')} className="mt-0.5 list-disc pl-5">
                  {apiError.changes.map((change) => <li key={change}>{change}</li>)}
                </ul>
                {t('关闭后重新打开可以看到最新内容；你这次的修改没有保存。')}
              </div>
            )}
            {apiError.saved && <span className="mt-1 block">{t('计划已保存为草稿。处理后可再次点击“保存并启用”，不会重复创建。')}</span>}
          </InlineAlert>
        )}
        {locked && (
          <p className="text-table text-fg-2">{t('这是启用中的计划：保存后，它的提醒规则会立即按新的止损、目标和计划仓位更新。')}</p>
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t('标的')} required error={errors.ticker} hint={locked ? t('启用中的计划不能改标的') : priceHint}>
            <TickerInput
              value={form.ticker}
              onChange={changeTicker}
              onSelect={(choice) => changeTicker(choice.ticker ?? form.ticker)}
              disabled={locked || saved !== null}
              invalid={Boolean(errors.ticker)}
            />
          </Field>
          <Field label={t('账户')} hint={locked ? t('启用中的计划不能改账户') : t('不选则对所有账户生效')}>
            <Select
              value={form.account}
              disabled={locked || saved !== null}
              onChange={(event) => { setAccountTouched(true); set('account', event.target.value) }}
              options={[{ value: '', label: t('全部账户') }, ...accounts.map((name) => ({ value: name, label: name })),
                ...(form.account && !accounts.includes(form.account) ? [{ value: form.account, label: form.account }] : [])]}
            />
          </Field>
        </div>
        {heldIn.length > 1 && !form.account && !locked && (
          <p className="-mt-2 text-table text-fg-3">{tx('这只标的在 {list} 都有持仓，可以选定一个账户。', { list: heldIn.join(t('、')) })}</p>
        )}
        {beside.length > 0 && (
          <p className="-mt-2 text-table text-fg-2">
            {t('已有{list}；同一账户同一标的只能启用一个，也可以关闭后去修改它。', { list: beside.map((item) => t('{status_label}的计划 #{id}', { status_label: item.status_label, id: item.id })).join(t('、')) })}
          </p>
        )}
        <Field label={t('为什么买')} required error={errors.thesis}>
          <Textarea rows={2} value={form.thesis} onChange={(event) => { set('thesis', event.target.value); setErrors((c) => ({ ...c, thesis: undefined })) }} />
        </Field>
        <Field label={t('什么情况说明我错了')} required error={errors.invalidation}>
          <Textarea rows={2} value={form.invalidation} onChange={(event) => { set('invalidation', event.target.value); setErrors((c) => ({ ...c, invalidation: undefined })) }} />
        </Field>
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
          {money(t('入场下限'), 'entryLow')}
          {money(t('入场上限'), 'entryHigh')}
          {money(t('止损'), 'stop')}
          {money(t('目标'), 'target')}
        </div>
        <div className="flex flex-col gap-2">
          <SegmentedControl<SizeMode>
            ariaLabel={t('计划仓位的填写方式')}
            options={[{ value: 'weight', label: t('计划仓位 %') }, { value: 'quantity', label: t('计划股数') }]}
            value={form.sizeMode}
            onChange={(value) => set('sizeMode', value)}
          />
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={sizeLabel} hint={form.sizeMode === 'weight' ? t('占整个组合（含现金和基金）的比例') : t('填股数后可估算最大亏损')}>
              <NumberInput
                value={form.size}
                onValueChange={(value) => set('size', value)}
                suffix={form.sizeMode === 'weight' ? '%' : t('股')}
              />
            </Field>
            <Field label={t('复查日')} hint={t('启用后，到期时会列在今日页的「今日事项」里')}>
              <DateInput value={form.reviewOn} onChange={(event) => set('reviewOn', event.target.value)} />
            </Field>
          </div>
        </div>
        <p className={cx('flex flex-wrap items-center gap-x-2 gap-y-1 text-table', estimate ? 'text-fg-2' : 'text-fg-3')} aria-live="polite">
          {estimate ? (
            <>
              <Badge tone="warn">{t('估算')}</Badge>
              <span>{tx('最大亏损约 {amount} {currency}：{formula}。', { amount: fmtNumber(estimate.amount), currency: estimate.currency, formula: estimate.formula })}</span>
              {estimate.currency !== 'CNY' && <span className="text-fg-3">{t('保存后按当前汇率折算人民币。')}</span>}
            </>
          ) : form.sizeMode === 'weight' ? (
            t('用股数填写仓位，并填上入场价和止损，这里会估算最大亏损。')
          ) : (
            t('填上入场价、止损和股数，这里会估算最大亏损；保存后以系统计算为准。')
          )}
        </p>
        <button type="submit" className="sr-only" tabIndex={-1}>{t('保存')}</button>
      </form>
    </Dialog>
  )
}

export function PlanFormDialog() {
  const request = usePlanUi((state) => state.form)
  const editId = request?.mode === 'edit' ? request.id : null
  const detail = usePlanDetail(editId)
  if (!request) return null
  if (request.mode === 'edit') {
    const plan = detail.data && detail.data.id === request.id ? detail.data : null
    if (!plan) return null
    return <Body key={`edit:${request.id}`} request={request} plan={plan} />
  }
  return <Body key="new" request={request} plan={null} />
}
