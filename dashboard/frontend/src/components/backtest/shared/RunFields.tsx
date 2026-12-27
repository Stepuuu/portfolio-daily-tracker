// The controls that set a run, one for each part of the form: the chips of the bar open them one at a time, the phone shows them all in
// one dialog, and 设定 holds the rest. Empty fields leave the choice to the service, whose value stands in them in grey.
import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { Checkbox, DateInput, Field, Input, MoneyInput, NumberInput, SegmentedControl, Select, cx } from '@/components/ui'
import { focusRingInset } from '@/components/ui/cx'
import { TickerInput } from '@/components/inputs/TickerInput'
import { useSelectOnFocus } from '@/components/inputs/useSelectOnFocus'
import { fmtMoney } from '@/lib/format'
import { inferredResults, usableResult } from '@/lib/instrument'
import type { CostModel, LibraryItem, Param } from '@/features/backtest/contract'
import { COST_TIMES, COST_WORDS, PERIODS3, PRICE_WORDS, methodRef, paramHint3, paramText, sameStock, timesWord, usualText, withStock, type FieldErrors3, type Form3, type Period3 } from '@/features/backtest/form3'
import { SIZE_SAYS } from '@/features/backtest/words3'
import { t, tc } from '@/lib/i18n'
import type { RunControl } from './useRunControl'

type Fields = Pick<RunControl, 'form' | 'set' | 'errors' | 'currency' | 'before' | 'usual'>

/** Enter in a field starts the run; not while an input method is composing. */
export const onEnter = (act: () => void) => (event: KeyboardEvent) => {
  if (event.key !== 'Enter' || event.nativeEvent.isComposing || event.metaKey || event.ctrlKey) return
  event.preventDefault()
  act()
}

/**
 * The stock of the form. What is typed becomes the form's when the field is left or Enter is pressed, never letter by letter: the service is
 * asked about it then, says when it does not know it, and puts its full code and its name in the place of a short one (700, 腾讯).
 */
export function StockField({ control, onPicked, autoFocus, size }: { control: Pick<RunControl, 'form' | 'set' | 'desk'>; onPicked?: () => void; autoFocus?: boolean; size?: 'sm' | 'md' }) {
  const { form, set, desk } = control
  const [text, setText] = useState(form.ticker)
  useEffect(() => setText(form.ticker), [form.ticker])
  const picked = useRef(false)
  const whole = useSelectOnFocus()
  const take = (typed: string, name: string | null = null) => {
    const ticker = typed.trim().toUpperCase()
    // Leaving the field reads the code again, at times without its name: the same stock keeps the one it had.
    if (ticker && ticker !== form.ticker) set(withStock(form, ticker, name || (sameStock(ticker, form.ticker) ? form.name : null)))
    else setText(form.ticker)
  }
  if (!desk) {
    return (
      <Input
        value={text} autoFocus={autoFocus} size={size} aria-label={t('股票代码')} placeholder={t('代码，如 600519、00700、AAPL')} spellCheck={false} autoComplete="off"
        {...whole} onChange={(event) => setText(event.target.value)} onBlur={(event) => { whole.onBlur(event); take(text) }} onKeyDown={onEnter(() => { take(text); onPicked?.() })}
      />
    )
  }
  const pick = (ticker: string, name: string | null) => {
    picked.current = true
    take(ticker, name)
    onPicked?.()
  }
  // Enter before the list has come: a code that can be only one stock needs no list.
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key !== 'Enter' || picked.current || event.nativeEvent.isComposing || event.metaKey || event.ctrlKey) return
    const found = inferredResults(text).filter(usableResult)
    if (found.length === 1 && found[0].ticker) pick(found[0].ticker, found[0].name)
  }
  return (
    <div className="contents" onKeyDownCapture={() => { picked.current = false }} onKeyDown={onKeyDown} onBlur={() => { if (!picked.current) take(text) }}>
      <TickerInput place="backtest" value={text} autoFocus={autoFocus} size={size} showName name={text === form.ticker ? form.name : null} aria-label={t('股票')} onChange={setText} onSelect={(choice) => { if (choice.ticker) pick(choice.ticker, choice.name) }} />
    </div>
  )
}

const GROUPS: { id: string; title: string; has: (item: LibraryItem) => boolean }[] = [
  { id: 'own', title: t('自己写的'), has: (item) => !item.builtin },
  { id: 'preset', title: t('现成的方法'), has: (item) => item.kind === 'preset' },
  { id: 'example', title: t('示例代码'), has: (item) => item.builtin && item.kind !== 'preset' },
]

/** Every method with its one line; one that cannot run says why and cannot be chosen. */
export function MethodList({ library, chosen, onChoose, className }: { library: LibraryItem[]; chosen: string | null; onChoose: (item: LibraryItem) => void; className?: string }) {
  const name = useId()
  return (
    <div className={cx('flex flex-col gap-2', className)}>
      {GROUPS.map(({ id, title, has }) => {
        const items = library.filter(has)
        return items.length === 0 ? null : (
          <fieldset key={id} className="min-w-0">
            <legend className="px-2 pb-1 text-caption text-fg-3">{title}</legend>
            {items.map((item) => (
              <label
                key={item.id}
                className={cx(
                  'flex min-h-11 min-w-0 items-center gap-2.5 rounded-md px-2 py-1 has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:-outline-offset-2 has-[:focus-visible]:outline-accent',
                  item.problem ? 'cursor-not-allowed' : 'cursor-pointer hover:bg-surface-2', item.id === chosen && 'bg-surface-2',
                )}
              >
                <input type="radio" name={name} checked={item.id === chosen} disabled={item.problem !== null} onChange={() => onChoose(item)} className="h-4 w-4 shrink-0 accent-[rgb(var(--accent))]" />
                <span className="min-w-0 flex-1">
                  <span className={cx('block truncate text-table', item.problem ? 'text-fg-3' : 'font-medium text-fg')}>{item.name}</span>
                  <span title={item.problem?.message ?? item.summary} className={cx('line-clamp-2 text-caption', item.problem ? 'text-warn' : 'text-fg-3')}>
                    {item.problem ? t('不能运行：{problem}', { problem: item.problem.message }) : item.summary}
                  </span>
                </span>
              </label>
            ))}
          </fieldset>
        )
      })}
    </div>
  )
}

export function chooseMethod(control: Pick<RunControl, 'form' | 'set'>, item: LibraryItem) {
  // The numbers belong to the method: another one starts with its own.
  if (item.id !== control.form.method?.id) control.set({ method: methodRef(item), params: {} })
}

export function ParamField({ param, form, setParam, error, onRun, autoFocus }: {
  param: Param; form: Form3; setParam: RunControl['setParam']; error?: string; onRun?: () => void; autoFocus?: boolean
}) {
  const typed = form.params[param.key] ?? ''
  const enter = onRun && onEnter(onRun)
  if (param.type === 'boolean') {
    return <Checkbox label={param.label} checked={paramText(param, form.params) === 'true'} onChange={(event) => setParam(param.key, String(event.target.checked))} autoFocus={autoFocus} />
  }
  return (
    <Field label={param.label} hint={paramHint3(param)} error={error}>
      {param.type === 'choice' ? (
        <Select value={paramText(param, form.params)} onChange={(event) => setParam(param.key, event.target.value)} options={param.choices ?? []} autoFocus={autoFocus} />
      ) : param.type === 'date' ? (
        <DateInput value={typed} onChange={(event) => setParam(param.key, event.target.value)} onKeyDown={enter} autoFocus={autoFocus} />
      ) : (
        <NumberInput
          value={typed} onValueChange={(value) => setParam(param.key, value)} step={param.step ?? 1} min={param.min ?? undefined} allowNegative={(param.min ?? 0) < 0}
          suffix={param.unit ?? undefined} placeholder={param.default === null ? undefined : String(param.default)} onKeyDown={enter} autoFocus={autoFocus}
          onFocus={(event) => event.target.select()}
        />
      )}
    </Field>
  )
}

export function PeriodField({ form, set, errors, onRun }: Pick<Fields, 'form' | 'set' | 'errors'> & { onRun?: () => void }) {
  const custom = form.period === 'custom'
  return (
    <div className="flex min-w-0 flex-col gap-3">
      <SegmentedControl<Period3> ariaLabel={t('回测的区间')} value={form.period} onChange={(period) => set({ period })} options={PERIODS3} />
      {custom && (
        <div className="grid grid-cols-2 gap-3">
          <Field label={t('从')} error={errors.start}><DateInput value={form.start} onChange={(event) => set({ start: event.target.value })} onKeyDown={onRun && onEnter(onRun)} /></Field>
          <Field label={t('到')} hint={t('空着：到最近一天')} error={errors.end}><DateInput value={form.end} onChange={(event) => set({ end: event.target.value })} onKeyDown={onRun && onEnter(onRun)} /></Field>
        </div>
      )}
    </div>
  )
}

const AMOUNTS = ['100000', '500000', '1000000']

/** The capital: empty is 自动, the usual amount or as much as an expensive lot needs. One click takes a typed one back. */
export function CapitalField({ form, set, errors, currency, before, usual, onRun, autoFocus }: Fields & { onRun?: () => void; autoFocus?: boolean }) {
  const lot = before?.lot
  const hint = lot?.cost ? t('一手 {shares} 股，按 {on} 的收盘价要 {cost}', { shares: lot.shares, on: lot.on, cost: fmtMoney(lot.cost, before!.currency, { digits: 0 }) }) : t('空着：自动取一个够用的整数') // exact-ok: whole units for reading
  return (
    <div className="flex flex-col gap-2">
      <Field label={t('本金')} hint={hint} error={errors.capital}>
        <MoneyInput currency={currency} value={form.capital} placeholder={usualText(usual, 'capital') ?? tc('capital', '自动')} step={10000} onValueChange={(capital) => set({ capital })} onKeyDown={onRun && onEnter(onRun)} autoFocus={autoFocus} onFocus={(event) => event.target.select()} />
      </Field>
      <div className="flex flex-wrap gap-1.5">
        {['', ...AMOUNTS].map((amount) => (
          <button
            key={amount} type="button" aria-pressed={form.capital === amount} onClick={() => set({ capital: amount })}
            className={cx('h-7 rounded-md border px-2 text-table coarse:h-9', form.capital === amount ? 'border-line-input bg-surface-2 text-fg' : 'border-line text-fg-2 hover:border-line-input hover:text-fg', focusRingInset)}
          >
            {amount ? fmtMoney(amount, currency, { digits: 0, exact: true }) : tc('capital', '自动')}
          </button>
        ))}
      </div>
    </div>
  )
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <fieldset className="min-w-0 border-t border-line pt-4 first:border-t-0 first:pt-0">
      <legend className="float-left mb-3 w-full text-table font-medium text-fg">{title}</legend>
      <div className="clear-both grid gap-x-4 gap-y-3 sm:grid-cols-2">{children}</div>
    </fieldset>
  )
}

/** Everything that is not a chip: costs, dividends and interest, prices and what to compare with. */
export function AccountFields({ form, set, errors, usual: settings }: Fields) {
  const usual = (key: string) => usualText(settings, key) ?? (key === 'warmup' ? t('按方法') : key === 'adjust' ? t('按策略') : t('按市场'))
  const number = (key: 'commissionBuy' | 'commissionSell' | 'minCommission' | 'slippage' | 'lotSize' | 'warmup' | 'dividendRate' | 'cashYearly', label: string, setting: string, suffix?: string) => (
    <Field label={label} error={errors[key]}>
      <NumberInput value={form[key]} onValueChange={(value) => set({ [key]: value })} suffix={suffix} placeholder={usual(setting)} />
    </Field>
  )
  const select = <K extends keyof Form3>(key: K, label: string, options: { value: string; label: string }[], hint?: string, error?: string) => (
    <Field label={label} hint={hint} error={error}><Select value={String(form[key])} onChange={(event) => set({ [key]: event.target.value } as Partial<Form3>)} options={options} /></Field>
  )
  return (
    <div className="flex flex-col gap-5">
      <Group title={t('费用和成交')}>
        {number('commissionBuy', t('买入佣金'), 'commission_buy', '%')}
        {number('commissionSell', t('卖出佣金'), 'commission_sell', '%')}
        {number('minCommission', t('每笔最低佣金'), 'min_commission')}
        <p className="self-end text-table text-fg-3">{t('印花税和过户费按成交那天的规定自动算。')}</p>
        {select('costModel', t('买卖的代价'), (['size', 'fixed', 'none'] as CostModel[]).map((value) => ({ value, label: COST_WORDS[value] })))}
        {form.costModel === 'size' && (
          <Field label={t('估多少')}>
            <SegmentedControl value={form.costTimes} onChange={(costTimes) => set({ costTimes })} options={COST_TIMES.some(({ value }) => value === form.costTimes) ? COST_TIMES : [...COST_TIMES, { value: form.costTimes, label: timesWord(form.costTimes) }]} />
          </Field>
        )}
        {form.costModel === 'fixed' && number('slippage', t('滑点'), 'slippage_pct', '%')}
        {form.costModel === 'size' && <p className="text-table text-fg-3 sm:col-span-2">{SIZE_SAYS}</p>}
        {number('lotSize', t('每手股数'), 'lot_size', t('股'))}
      </Group>
      <Group title={t('分红和利息')}>
        {select('dividendTax', t('股息税'), [
          { value: '', label: t('按持有多久算') }, { value: 'none', label: t('不算') }, { value: 'rate', label: t('固定税率') },
        ])}
        {form.dividendTax === 'rate' && number('dividendRate', t('股息税率'), '', '%')}
        {select('rights', t('配股'), [{ value: 'subscribe', label: t('钱够就参加') }, { value: 'skip', label: t('不参加') }])}
        {select('cashRate', t('闲钱的利息'), [
          { value: '', label: t('不计') }, { value: 'market', label: t('按市场利率') }, { value: 'rate', label: t('固定年利率') },
        ])}
        {form.cashRate === 'rate' && number('cashYearly', t('现金年利率'), '', '%')}
        <Checkbox className="self-center" label={t('分红再买入')} checked={form.reinvest} onChange={(event) => set({ reinvest: event.target.checked })} />
      </Group>
      <Group title={t('价格和对比')}>
        {select('adjust', t('策略看到的价格'), [
          { value: '', label: t('自动：{mode}', { mode: usual('adjust') }) },
          ...Object.entries(PRICE_WORDS).map(([value, label]) => ({ value, label })),
        ], t('一般不用改。真实价格：按当时的价格成交，分红和拆股记进账户。前复权：给自己记住价格的策略用，成交价和股数不是当时的，分红算作立刻再买入。'))}
        {number('warmup', t('提前读的天数'), 'warmup', tc('unit', '天'))}
        {select('benchmark', t('对比指数'), [
          { value: 'auto', label: t('自动：{mode}', { mode: usual('benchmark') }) }, { value: 'none', label: t('不对比') }, { value: 'custom', label: t('自己填') },
        ])}
        {form.benchmark === 'custom' && (
          <Field label={t('指数代码')} error={errors.benchmark}><Input value={form.benchmarkCode} placeholder="000300" onChange={(event) => set({ benchmarkCode: event.target.value })} /></Field>
        )}
      </Group>
    </div>
  )
}

/** True when a field of 设定 holds an error, so that the chip can say so. */
export const settingsError = (errors: FieldErrors3): boolean =>
  (['commissionBuy', 'commissionSell', 'minCommission', 'slippage', 'lotSize', 'warmup', 'dividendRate', 'cashYearly', 'benchmark', 'adjust'] as const).some((key) => errors[key])
