// 快速回测's form: 标的 → 方法 (a row each; the chosen one opens with its sentence and its numbers) → 区间 → the
// assumptions behind 默认假设 and 修改 → 开始回测, always on screen. 高级设置 holds 本金, 佣金 (commission only; taxes
// are added by date), 滑点, 每手, 复权, 预热 and the index to compare with; empty fields keep the market's defaults
// from GET /defaults.
import { useId, useState, type ReactNode } from 'react'
import { ChevronDown, ChevronRight, Play } from 'lucide-react'
import {
  Button, Checkbox, DateInput, Field, InlineAlert, Input, MethodNote, MoneyInput, NumberInput, SegmentedControl, Select, cx, focusRing,
} from '@/components/ui'
import { TickerInput } from '@/components/inputs/TickerInput'
import { fmtMoney } from '@/lib/format'
import {
  PERIODS, changedSettings, feeDefaultsLine, fractionToPercentText, isDateParam, methodParams, paramHint, paramUnit, periodRange,
  type FieldErrors, type FormState, type Method, type PeriodPreset,
} from '@/features/backtest/model'
import type { Preset, PresetParam, StrategyInfo } from '@/features/backtest/types'
import { FormShell } from './FormShell'
import { useDefaults } from './hooks'
import { t, tc } from '@/lib/i18n'

export interface QuickFormProps {
  form: FormState
  onChange: (next: FormState) => void
  presets: Preset[]
  /** Why the method list is missing (GET /presets failed or has none). */
  presetsProblem: string | null
  strategies: StrategyInfo[]
  errors: FieldErrors
  /** Where a link came from (来自持仓 ...). */
  notes: string[]
  /** A plan's prices converted to %, by parameter key. */
  conversions: Record<string, string>
  /** Research-only mode: no holdings or watchlist search (desk endpoints), a plain code field. */
  lab: boolean
  today: string
  running: boolean
  onRun: () => void
  /** 一个方法 / 几种方法一起比, on top of the form. */
  mode: ReactNode
  /** The names of the holdings, for the folded form's line. */
  names: Map<string, string>
  folded: boolean
  onFold: (folded: boolean) => void
}

/** One method: a row, and under the chosen one its sentence and its numbers. */
function MethodRow({ name, summary, checked, onSelect, group, children }: {
  name: string; summary: string; checked: boolean; onSelect: () => void; group: string; children?: ReactNode
}) {
  const about = useId()
  return (
    <div className={cx('min-w-0 first:rounded-t-md last:rounded-b-md', checked && 'bg-surface-2')}>
      <label
        className={cx(
          'flex min-h-9 cursor-pointer items-center gap-2.5 rounded-md px-3 coarse:min-h-11',
          'has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:-outline-offset-2 has-[:focus-visible]:outline-accent',
          !checked && 'hover:bg-surface-2',
        )}
      >
        <input type="radio" name={group} checked={checked} onChange={onSelect} aria-describedby={checked ? about : undefined} className="h-4 w-4 shrink-0 accent-[rgb(var(--accent))]" />
        <span className={cx('min-w-0 truncate text-body', checked ? 'font-medium text-fg' : 'text-fg-2')}>{name}</span>
      </label>
      {checked && (
        <div className="flex min-w-0 flex-col gap-3 px-3 pb-3">
          <p id={about} className="text-table text-fg-2">{summary}</p>
          {children}
        </div>
      )}
    </div>
  )
}

function Disclosure({ open, onToggle, children, controls }: { open: boolean; onToggle: () => void; children: ReactNode; controls: string }) {
  const Icon = open ? ChevronDown : ChevronRight
  return (
    <button
      type="button"
      aria-expanded={open}
      aria-controls={controls}
      onClick={onToggle}
      className={cx('inline-flex items-center gap-1 rounded-sm text-body font-medium text-fg-2 hover:text-fg coarse:min-h-11', focusRing)}
    >
      <Icon size={16} aria-hidden />
      {children}
    </button>
  )
}

const ADVANCED: (keyof FieldErrors)[] = ['capital', 'commissionBuy', 'commissionSell', 'minCommission', 'slippage', 'lotSize', 'adjust', 'benchmark', 'warmup']

export function QuickForm({
  form, onChange, presets, presetsProblem, strategies, errors, notes, conversions, lab, today, running, onRun, mode, names, folded, onFold,
}: QuickFormProps) {
  const group = useId()
  const advancedId = useId()
  const [advanced, setAdvanced] = useState(false)
  const defaults = useDefaults(form.ticker)
  const set = (patch: Partial<FormState>) => onChange({ ...form, ...patch })
  const setParam = (key: string, value: string) => onChange({ ...form, params: { ...form.params, [key]: value } })
  const choose = (method: Method) => onChange({ ...form, method, params: {} })
  const params = methodParams(form.method, { presets, strategies })
  const strategy = form.method?.kind === 'strategy' ? strategies.find((item) => item.id === form.method!.id) : undefined
  const preset = form.method?.kind === 'preset' ? presets.find((item) => item.id === form.method!.id) : undefined
  const range = periodRange(form.period, today, form)
  const currency = defaults.data?.currency ?? null
  const lot = defaults.data?.lot
  const marketIndex = defaults.data?.benchmark?.name ?? defaults.data?.benchmark?.ticker
  const changed = changedSettings(form, currency, defaults.data)
  const showAdvanced = advanced || ADVANCED.some((key) => errors[key])
  const methodName = preset?.name ?? strategy?.name ?? ''

  const tickerHint = defaults.loading ? t('正在识别…') : defaults.data ? defaults.data.line_zh : lab ? t('代码，如 SHA:600519、600519、0700.HK、AAPL') : t('代码或名称；点开列表可选持仓')
  const tickerError = errors.ticker ?? defaults.error ?? undefined

  const paramField = (param: PresetParam) => {
    const key = `param:${param.key}` as const
    const hint = [conversions[param.key], paramHint(param)].filter(Boolean).join(t('；'))
    const standard = param.default !== null && param.default !== undefined ? String(param.default) : ''
    const value = form.params[param.key] ?? ''
    if (isDateParam(param)) {
      return (
        <Field key={param.key} label={param.label} hint={hint} error={errors[key]}>
          <DateInput value={value} max={today} onChange={(event) => setParam(param.key, event.target.value)} />
        </Field>
      )
    }
    if (form.method?.kind === 'strategy' && typeof param.default !== 'number') {
      return (
        <Field key={param.key} label={param.label} hint={param.default !== null ? t('默认 {default}', { default: String(param.default) }) : undefined} error={errors[key]}>
          <Input value={value} placeholder={param.default !== null ? String(param.default) : ''} onChange={(event) => setParam(param.key, event.target.value)} />
        </Field>
      )
    }
    return (
      <Field key={param.key} label={param.label} hint={hint} error={errors[key]}>
        <NumberInput
          // Untouched, the field holds the number the run will use, not a grey hint of it.
          value={form.params[param.key] ?? standard}
          onValueChange={(text) => setParam(param.key, text)}
          placeholder={standard}
          suffix={paramUnit(param)}
          step={param.step ?? undefined}
          min={param.min ?? undefined}
          allowNegative={form.method?.kind === 'strategy'}
        />
      </Field>
    )
  }
  const fields = params.length > 0 && (
    <div className="flex min-w-0 flex-col gap-3" role="group" aria-label={t('{method}的参数', { method: methodName })}>{params.map(paramField)}</div>
  )

  return (
    <FormShell
      label={t('快速回测')}
      onSubmit={onRun}
      folded={folded}
      onFold={onFold}
      summary={[
        names.get(form.ticker) ?? (form.ticker || t('还没有选标的')), methodName || t('还没有选方法'),
        form.period === 'custom' ? t('{first} 至 {last}', { first: range.start, last: range.end }) : PERIODS.find((item) => item.value === form.period)?.label,
      ].join(' · ')}
      footer={(
        <>
          {errors.form && <InlineAlert tone="warn" title={t('没有开始回测')}>{errors.form}</InlineAlert>}
          {changed.length > 0 && <p className="line-clamp-2 text-table text-fg-2" title={changed.join(t('，'))}>{t('已修改：{list}', { list: changed.join(t('，')) })}</p>}
          <Button type="submit" variant="primary" icon={Play} loading={running} className="w-full">{t('开始回测')}</Button>
        </>
      )}
    >
      {mode}
      {notes.length > 0 && <p className="text-table text-fg-2">{notes.join(' · ')}</p>}

      <Field label={t('标的')} required hint={tickerHint} error={tickerError}>
        {lab ? (
          <Input value={form.ticker} onChange={(event) => set({ ticker: event.target.value })} placeholder={t('如 SHA:600519')} autoComplete="off" spellCheck={false} />
        ) : (
          <TickerInput value={form.ticker} onChange={(ticker) => set({ ticker })} showName />
        )}
      </Field>

      <fieldset className="flex min-w-0 flex-col">
        <legend className="mb-1 text-table font-medium text-fg-2">{t('方法')}</legend>
        {presetsProblem && <InlineAlert tone="warn">{presetsProblem}</InlineAlert>}
        <div className="divide-y divide-line rounded-md border border-line empty:hidden">
          {presets.map((item) => {
            const checked = form.method?.kind === 'preset' && form.method.id === item.id
            return (
              <MethodRow key={item.id} group={group} name={item.name} summary={item.summary} checked={checked} onSelect={() => choose({ kind: 'preset', id: item.id })}>
                {checked && fields}
              </MethodRow>
            )
          })}
          {form.method?.kind === 'strategy' && (
            <MethodRow
              group={group}
              name={t('策略文件：{name}', { name: strategy?.name ?? form.method.id })}
              summary={strategy?.description?.split('\n')[0] || t('Python 策略，参数按它自己的名字填写')}
              checked
              onSelect={() => undefined}
            >
              {fields}
            </MethodRow>
          )}
        </div>
        {errors.method && <p className="mt-1 text-table text-warn">{errors.method}</p>}
      </fieldset>

      <Field label={t('区间')} hint={form.period === 'custom' ? t('结束日期留空表示到最新一根完整 K 线') : t('{first} 至 {last}（结束于最新一根完整 K 线）', { first: range.start, last: range.end })}>
        <SegmentedControl<PeriodPreset>
          options={PERIODS}
          value={form.period}
          onChange={(period) => set(period === 'custom' && !form.start
            ? { period, start: periodRange('3y', today).start, end: '' }
            : { period })}
        />
      </Field>
      {form.period === 'custom' && (
        <div className="grid grid-cols-2 gap-3">
          <Field label={t('开始日期')} required error={errors.start}>
            <DateInput value={form.start} max={today} onChange={(event) => set({ start: event.target.value })} />
          </Field>
          <Field label={t('结束日期')} error={errors.end}>
            <DateInput value={form.end} max={today} onChange={(event) => set({ end: event.target.value })} />
          </Field>
        </div>
      )}

      <div className="flex min-w-0 flex-col gap-3">
        <div className="flex min-w-0 flex-wrap items-center justify-between gap-2">
          <Disclosure open={showAdvanced} onToggle={() => setAdvanced(!showAdvanced)} controls={advancedId}>
            {showAdvanced ? t('收起高级设置') : t('修改（高级设置）')}
          </Disclosure>
          <MethodNote label={t('默认假设')} align="end">
            <p>{defaults.data ? defaults.data.assumptions_zh : t('按标的所在市场的费率、每手股数和指数；滑点 0.05%，次日开盘成交，前复权。')}</p>
          </MethodNote>
        </div>
        <div id={advancedId} hidden={!showAdvanced} className={cx('min-w-0 flex-col gap-3', showAdvanced ? 'flex' : 'hidden')}>
          <Field label={t('本金')} hint={defaults.data ? t('留空为 {amount}', { amount: fmtMoney(defaults.data.capital, defaults.data.currency, { exact: true, digits: 0 }) }) : t('留空为 100,000（该市场货币）')} error={errors.capital}>
            <MoneyInput currency={currency ?? 'CNY'} value={form.capital} onValueChange={(capital) => set({ capital })} placeholder="100000" />
          </Field>
          <p className="text-table text-fg-3">{feeDefaultsLine(defaults.data)}</p>
          <div className="grid grid-cols-2 gap-3">
            <Field label={t('买入佣金率（只含佣金）')} error={errors.commissionBuy}>
              <NumberInput value={form.commissionBuy} onValueChange={(commissionBuy) => set({ commissionBuy })} suffix="%"
                placeholder={fractionToPercentText(defaults.data?.commission.rate) || t('默认')} />
            </Field>
            <Field label={t('卖出佣金率（只含佣金）')} error={errors.commissionSell}>
              <NumberInput value={form.commissionSell} onValueChange={(commissionSell) => set({ commissionSell })} suffix="%"
                placeholder={fractionToPercentText(defaults.data?.commission.rate) || t('默认')} />
            </Field>
          </div>
          <Field label={t('每笔最低佣金')} error={errors.minCommission}>
            <MoneyInput currency={currency ?? 'CNY'} value={form.minCommission} onValueChange={(minCommission) => set({ minCommission })}
              placeholder={defaults.data ? String(defaults.data.commission.min) : t('默认')} />
          </Field>
          <Field label={t('滑点（每边）')} hint={t('买入按开盘价加这么多，卖出按开盘价减这么多')} error={errors.slippage}>
            <NumberInput value={form.slippage} onValueChange={(slippage) => set({ slippage })} suffix="%"
              placeholder={fractionToPercentText(defaults.data?.slippage_pct) || '0.05'} />
          </Field>
          <Field label={t('每手股数')} hint={lot ? t('留空按市场规则：{rule}', { rule: lot.note || (lot.assumed ? t('最少 {shares} 股（假设，请核对）', { shares: lot.minimum }) : t('最少 {shares} 股', { shares: lot.minimum })) }) : t('留空按市场规则')} error={errors.lotSize}>
            <NumberInput value={form.lotSize} onValueChange={(lotSize) => set({ lotSize })} suffix={t('股')} placeholder={tc('default', '按市场')} />
          </Field>
          <Field label={t('预热')} hint={t('开始日期之前多读几根 K 线，只用来算指标，不计入收益；留空按方法自动')} error={errors.warmup}>
            <NumberInput value={form.warmup} onValueChange={(warmup) => set({ warmup })} suffix={t('根')} placeholder={t('自动')} />
          </Field>
          <Field label={t('复权')} hint={form.adjust === 'none' ? t('不复权：现金分红不计，送转会显示成下跌；有疑似除权跳空时会拒绝运行') : t('前复权：分红、送转视为再投入')} error={errors.adjust}>
            <Select
              value={form.adjust}
              onChange={(event) => set({ adjust: event.target.value as FormState['adjust'] })}
              options={[{ value: 'qfq', label: t('前复权（默认）') }, { value: 'hfq', label: t('后复权') }, { value: 'none', label: t('不复权（不推荐）') }]}
            />
          </Field>
          {form.adjust === 'none' && (
            <Checkbox
              checked={form.allowUnadjusted}
              onChange={(event) => set({ allowUnadjusted: event.target.checked })}
              label={t('有疑似除权跳空也运行')}
              description={t('结果会把除权当成真实涨跌，并带上提醒')}
            />
          )}
          <Field label={t('对比指数')} hint={form.benchmark === 'auto' ? marketIndex ? t('按市场：{index}', { index: marketIndex })
            : defaults.data?.demo ? t('按市场：演示模式没有指数行情') : t('按市场：A股沪深300、港股恒生、美股标普500') : undefined} error={errors.benchmark}>
            <Select
              value={form.benchmark}
              onChange={(event) => set({ benchmark: event.target.value as FormState['benchmark'] })}
              options={[{ value: 'auto', label: t('按市场自动') }, { value: 'none', label: t('不对比指数') }, { value: 'custom', label: t('其他指数') }]}
            />
          </Field>
          {form.benchmark === 'custom' && (
            <Field label={t('指数代码')} hint={t('如 IDX:000905（中证500）、IDX:HSTECH')} error={errors.benchmark}>
              <Input value={form.benchmarkCode} onChange={(event) => set({ benchmarkCode: event.target.value })} placeholder="IDX:000905" autoComplete="off" spellCheck={false} />
            </Field>
          )}
        </div>
      </div>

    </FormShell>
  )
}
