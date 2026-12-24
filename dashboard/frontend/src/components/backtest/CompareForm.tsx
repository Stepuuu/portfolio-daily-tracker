// 几种方法一起比's form: which stocks, how long, how much each. The methods are fixed, with their default parameters;
// what each of them does is said here, because the comparison is only as good as the rules it compares.
import type { ReactNode } from 'react'
import { Play, Square } from 'lucide-react'
import { Button, Field, InlineAlert, NumberInput, SegmentedControl, cx, numeric } from '@/components/ui'
import { COMPARE_METHODS, METHOD_NAMES, METHOD_RULES, checkCompare, type ComparePeriod, type CompareSpec } from '@/features/backtest/compare'
import { FormShell } from './FormShell'
import { StockSet } from './StockSet'
import type { Holdings } from './hooks'
import { language, t } from '@/lib/i18n'

const PERIODS: { value: ComparePeriod; label: string }[] = [{ value: '1y', label: t('近1年') }, { value: '3y', label: t('近3年') }, { value: '5y', label: t('近5年') }]

export interface CompareFormProps {
  spec: CompareSpec
  onChange: (spec: CompareSpec) => void
  onStart: () => void
  onStop: () => void
  running: boolean
  /** The form was sent once: show what is missing. */
  touched: boolean
  holdings: Holdings
  desk: boolean
  mode: ReactNode
  folded: boolean
  onFold: (folded: boolean) => void
}

export function CompareForm({ spec, onChange, onStart, onStop, running, touched, holdings, desk, mode, folded, onFold }: CompareFormProps) {
  const errors = checkCompare(spec)
  const runs = spec.tickers.length * COMPARE_METHODS.length
  const names = spec.tickers.map((ticker) => holdings.names.get(ticker) ?? ticker)
  return (
    <FormShell
      label={t('几种方法一起比')}
      onSubmit={onStart}
      folded={folded}
      onFold={onFold}
      summary={`${names.length > 1 ? t('{count} 只股票', { count: names.length }) : names[0] ?? t('还没有选标的')} · ${t('四种方法')} · ${PERIODS.find((item) => item.value === spec.period)?.label}`}
      footer={(
        <>
          <p className={cx('text-table text-fg-2', numeric)}>
            {runs ? t('{stocks} 只 × {methods} 种方法 = {runs} 次回测，不存进历史', { stocks: spec.tickers.length, methods: COMPARE_METHODS.length, runs }) : t('选好股票就可以开始')}
          </p>
          {running
            ? <Button icon={Square} onClick={onStop} className="w-full">{t('停止')}</Button>
            : <Button type="submit" variant="primary" icon={Play} className="w-full">{t('开始比较')}</Button>}
        </>
      )}
    >
      {mode}
      <StockSet
        tickers={spec.tickers}
        onChange={(tickers) => onChange({ ...spec, tickers })}
        holdings={holdings}
        desk={desk}
        error={touched || spec.tickers.length ? errors.tickers : undefined}
      />
      {holdings.problem && <InlineAlert tone="warn">{t('读不到持仓：{problem}', { problem: holdings.problem })}</InlineAlert>}
      <Field label={t('区间')}>
        <SegmentedControl<ComparePeriod> options={PERIODS} value={spec.period} onChange={(period) => onChange({ ...spec, period })} />
      </Field>
      <Field label={t('每只股票的本金')} hint={t('按它自己的货币；留空为 100,000，要够买一手')} error={errors.capital}>
        <NumberInput value={spec.capital} onValueChange={(capital) => onChange({ ...spec, capital })} placeholder="100000" />
      </Field>
      <div className="flex min-w-0 flex-col gap-1">
        <p className="text-table font-medium text-fg-2">{t('比哪几种方法')}</p>
        <dl className="flex flex-col gap-1 text-table">
          {COMPARE_METHODS.map((method) => (
            <div key={method} className="flex min-w-0 gap-2">
              <dt className={cx('shrink-0 text-fg', language() === 'en' ? 'w-[7.5rem]' : 'w-16')}>{METHOD_NAMES[method]}</dt>
              <dd className="min-w-0 text-fg-3">{METHOD_RULES[method]}</dd>
            </div>
          ))}
        </dl>
      </div>
    </FormShell>
  )
}
