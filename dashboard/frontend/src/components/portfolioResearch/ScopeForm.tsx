import { useState } from 'react'
import { Check } from 'lucide-react'
import { Button, Field, InlineAlert, Input, SegmentedControl, Select, Textarea, cx, focusRing, numeric } from '@/components/ui'
import { fmtPct } from '@/lib/format'
import { codeOf } from '@/lib/instrument'
import { t } from '@/lib/i18n'
import { modeName, titleOf, universe } from '@/features/portfolioResearch/model'
import type { Mode, Portfolio, Scope } from '@/services/portfolioResearch'

/** null is the dynamic selection, [] is a cleared form and must never be submitted. */
export interface Draft {
  account: string | null
  tickers: string[] | null
  mode: Mode
  question: string
}

export function fromScope(scope: Scope): Draft {
  return { account: scope.account, mode: scope.mode, question: scope.question, tickers: scope.tickers.length ? scope.tickers : null }
}

export function invalidScope(draft: Draft, portfolio: Portfolio) {
  const rows = universe(portfolio, draft.account)
  if (draft.account && !portfolio.accounts.includes(draft.account)) return t('账户已变更，请重新选择。')
  if (!rows.length) return t('当前范围内还没有持仓。')
  if (draft.tickers?.length === 0) return t('请至少选择一只持仓。')
  if ((draft.tickers?.length ?? rows.length) > 50) return t('每次最多研判 50 只，请缩小范围。')
  if (draft.tickers?.some((ticker) => !rows.some((row) => row.ticker === ticker))) return t('部分标的已不在当前持仓，请重新选择。')
  if (draft.mode === 'agent' && !portfolio.agent_available) return t('模型暂不可用，可先整理资料。')
  return undefined
}

interface Props {
  draft: Draft
  onChange: (draft: Draft) => void
  portfolio: Portfolio
}

export function ScopeForm({ draft, onChange, portfolio }: Props) {
  const [filter, setFilter] = useState('')
  const stocks = universe(portfolio, draft.account)
  const selected = draft.tickers ?? stocks.map((row) => row.ticker)
  const visible = stocks.filter((row) => (row.ticker + ' ' + row.name).toLowerCase().includes(filter.trim().toLowerCase()))
  const update = (fields: Partial<Draft>) => onChange({ ...draft, ...fields })
  const toggle = (ticker: string) => update({
    tickers: selected.includes(ticker) ? selected.filter((code) => code !== ticker) : [...selected, ticker],
  })
  const invalid = invalidScope(draft, portfolio)
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <Field label={t('研究账户')} className="max-w-full min-w-0 flex-1 basis-48">
          <Select value={draft.account ?? ''} onChange={(event) => {
            setFilter('')
            update({ account: event.target.value || null, tickers: null })
          }} options={[{ label: t('全部账户'), value: '' }, ...portfolio.accounts.map((account) => ({ label: account, value: account }))]} />
        </Field>
        <SegmentedControl<Mode> ariaLabel={t('研判方式')} value={draft.mode}
          options={[{ value: 'agent', label: modeName('agent'), disabled: !portfolio.agent_available }, { value: 'manual', label: modeName('manual') }]}
          onChange={(mode) => update({ mode })} />
      </div>
      <fieldset className="flex min-w-0 flex-col gap-2">
        <legend className="sr-only">{t('选择研究标的')}</legend>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span className="text-table font-medium">{t('已选 {selected} / {total} 只', { selected: selected.length, total: stocks.length })}</span>
          <span className="text-caption text-fg-3">{t('占所选账户证券市值')}</span>
          <div className="ml-auto flex items-center">
            <Button size="sm" variant="ghost" onClick={() => { update({ tickers: null }); setFilter('') }}>{t('全选')}</Button>
            <Button size="sm" variant="ghost" onClick={() => update({ tickers: [] })}>{t('清空')}</Button>
          </div>
        </div>
        {stocks.length > 12 && (
          <Input type="search" aria-label={t('筛选持仓')} placeholder={t('按名称或代码筛选')} value={filter} onChange={(event) => setFilter(event.target.value)} />
        )}
        <div className="grid max-h-64 grid-cols-1 gap-1.5 overflow-y-auto p-1 min-[440px]:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {visible.map((stock) => {
            const chosen = selected.includes(stock.ticker)
            const title = titleOf(stock)
            return (
              <button type="button" key={stock.ticker} onClick={() => toggle(stock.ticker)} aria-pressed={chosen}
                className={cx('flex min-h-11 min-w-0 items-center gap-2 rounded-md border px-2.5 py-1.5 text-left text-table hover:border-accent', focusRing,
                  chosen ? 'border-accent bg-surface-2' : 'border-line text-fg-2')}>
                <span className={cx('grid size-4 shrink-0 place-content-center rounded border', chosen ? 'border-accent bg-accent text-accent-fg' : 'border-line-input')}>
                  {chosen && <Check size={12} strokeWidth={3} aria-hidden />}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium" title={title}>{title}</span>
                  {title !== codeOf(stock.ticker) && <span className="block truncate text-caption text-fg-3">{stock.ticker}</span>}
                </span>
                <span className={cx('shrink-0 text-fg-2', numeric)}>{fmtPct(stock.weight_pct, { digits: 1 })}</span>
              </button>
            )
          })}
          {!visible.length && !!stocks.length && <p className="col-span-full text-table text-fg-3">{t('没有匹配的持仓。')}</p>}
        </div>
      </fieldset>
      <Field label={t('关注的问题（可选）')} hint={draft.mode === 'agent'
        ? t('模型会收到证券代码、研究问题与公开资料。请勿填写账户、金额或其他隐私。')
        : t('获取公开资料后在本地整理，不调用模型。')}>
        <Textarea rows={2} maxLength={500} placeholder={t('例如，出口政策和汇率变化会怎样影响这些公司的订单与利润？')}
          value={draft.question} onChange={(event) => update({ question: event.target.value })} />
      </Field>
      {invalid && <InlineAlert tone="warn">{invalid}</InlineAlert>}
    </div>
  )
}
