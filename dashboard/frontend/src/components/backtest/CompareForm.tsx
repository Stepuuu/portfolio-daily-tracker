// 几种方法一起比's form: which stocks, how long, how much each. The methods are fixed, with their default parameters;
// what each of them does is said here, because the comparison is only as good as the rules it compares.
import type { ReactNode } from 'react'
import { Play, Square } from 'lucide-react'
import { Button, Field, InlineAlert, NumberInput, SegmentedControl, cx, numeric } from '@/components/ui'
import { COMPARE_METHODS, METHOD_NAMES, METHOD_RULES, checkCompare, type ComparePeriod, type CompareSpec } from '@/features/backtest/compare'
import { FormShell } from './FormShell'
import { StockSet } from './StockSet'
import type { Holdings } from './hooks'

const PERIODS: { value: ComparePeriod; label: string }[] = [{ value: '1y', label: '近1年' }, { value: '3y', label: '近3年' }, { value: '5y', label: '近5年' }]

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
      label="几种方法一起比"
      onSubmit={onStart}
      folded={folded}
      onFold={onFold}
      summary={`${names.length > 1 ? `${names.length} 只股票` : names[0] ?? '还没有选标的'} · 四种方法 · ${PERIODS.find((item) => item.value === spec.period)?.label}`}
      footer={(
        <>
          <p className={cx('text-table text-fg-2', numeric)}>
            {runs ? `${spec.tickers.length} 只 × ${COMPARE_METHODS.length} 种方法 = ${runs} 次回测，不存进历史` : '选好股票就可以开始'}
          </p>
          {running
            ? <Button icon={Square} onClick={onStop} className="w-full">停止</Button>
            : <Button type="submit" variant="primary" icon={Play} className="w-full">开始比较</Button>}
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
      {holdings.problem && <InlineAlert tone="warn">读不到持仓：{holdings.problem}</InlineAlert>}
      <Field label="区间">
        <SegmentedControl<ComparePeriod> options={PERIODS} value={spec.period} onChange={(period) => onChange({ ...spec, period })} />
      </Field>
      <Field label="每只股票的本金" hint="按它自己的货币；留空为 100,000，要够买一手" error={errors.capital}>
        <NumberInput value={spec.capital} onValueChange={(capital) => onChange({ ...spec, capital })} placeholder="100000" />
      </Field>
      <div className="flex min-w-0 flex-col gap-1">
        <p className="text-table font-medium text-fg-2">比哪几种方法</p>
        <dl className="flex flex-col gap-1 text-table">
          {COMPARE_METHODS.map((method) => (
            <div key={method} className="flex min-w-0 gap-2">
              <dt className="w-16 shrink-0 text-fg">{METHOD_NAMES[method]}</dt>
              <dd className="min-w-0 text-fg-3">{METHOD_RULES[method]}</dd>
            </div>
          ))}
        </dl>
      </div>
    </FormShell>
  )
}
