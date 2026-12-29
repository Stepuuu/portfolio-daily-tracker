// 怎么分: four ways to share the money out, each in one sentence, and the few numbers of the chosen one under them.
import { CodeFields, ScoreFields, type CodeAccess } from './CustomMethod'
import { useId } from 'react'
import { Button, Checkbox, Field, NumberInput, cx, numeric } from '@/components/ui'
import { USUAL, WAYS, firstWeights, sumOf, usualCount, type PortfolioErrors, type PortfolioForm, type Way } from '@/features/backtest/portfolio/form'
import { stockWord } from '@/features/backtest/portfolio/words'
import { fmtNumber } from '@/lib/format'
import { t, tc } from '@/lib/i18n'

export interface FieldsProps { form: PortfolioForm; onChange: (changes: Partial<PortfolioForm>) => void; errors: PortfolioErrors }

export function WayLine({ form, onChange, errors, names, values, access }: FieldsProps & { access: CodeAccess; names: Record<string, string>; values: Map<string, number> }) {
  const group = useId()
  const choose = (way: Way) => onChange({ way, ...(way === 'weights' && !form.tickers.some((ticker) => form.weights[ticker]) && { weights: firstWeights(form.tickers, values) }) })
  return (
    <div className="flex min-w-0 flex-col gap-3">
      <fieldset className="grid min-w-0 gap-2 sm:grid-cols-2 lg:grid-cols-3">
        <legend className="sr-only">{t('怎么分')}</legend>
        {WAYS.map(({ value, label, says }) => (
          <label
            key={value} data-way={value}
            className={cx(
              'flex min-w-0 cursor-pointer items-start gap-2.5 rounded-md border px-3 py-2 has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-accent',
              form.way === value ? 'border-line-input bg-surface-2' : 'border-line hover:border-line-input',
            )}
          >
            <input type="radio" name={group} checked={form.way === value} onChange={() => choose(value)} className="mt-0.5 h-4 w-4 shrink-0 accent-[rgb(var(--accent))]" />
            <span className="min-w-0">
              <span className="block text-table font-medium text-fg">{label}</span>
              <span className="block text-caption text-fg-3">{says}</span>
            </span>
          </label>
        ))}
      </fieldset>
      {form.way === 'score' && <ScoreFields form={form} onChange={onChange} errors={errors} />}
      {form.way === 'code' && <CodeFields form={form} onChange={onChange} errors={errors} access={access} />}
      {form.way === 'top' && (
        <div className="flex min-w-0 flex-wrap items-start gap-x-4 gap-y-3">
          <Field label={t('拿几只')} error={errors.count} className="w-28"><NumberInput size="sm" value={form.count} onValueChange={(count) => onChange({ count })} step={1} min={1} suffix={t('只')} placeholder={usualCount(form.tickers)} /></Field>
          <Field label={t('比最近多久涨的')} error={errors.lookback} className="w-40"><NumberInput size="sm" value={form.lookback} onValueChange={(lookback) => onChange({ lookback })} step={5} min={2} suffix={t('个交易日')} placeholder={USUAL.lookback} /></Field>
          <Checkbox className="sm:mt-7" label={<span className="text-table">{t('自己在跌的不拿')}</span>} checked={form.skipFalling} onChange={(event) => onChange({ skipFalling: event.target.checked })} />
        </div>
      )}
      {form.way === 'above' && (
        <Field label={t('看多少天的均线')} error={errors.days} className="w-40"><NumberInput size="sm" value={form.days} onValueChange={(days) => onChange({ days })} step={10} min={2} suffix={t('个交易日')} placeholder={USUAL.days} /></Field>
      )}
      {form.way === 'weights' && form.tickers.length > 0 && <Weights form={form} onChange={onChange} errors={errors} names={names} own={values.size > 0} />}
    </div>
  )
}

const shown = (value: number) => fmtNumber(value, { digits: 0, exact: true })

/** 固定比例: a number for each stock, and what is left over, while typing. */
function Weights({ form, onChange, errors, names, own }: FieldsProps & { names: Record<string, string>; own: boolean }) {
  const sum = sumOf(form)
  const rest = Math.round((100 - sum) * 100) / 100 // exact-ok: typed percentages with two places
  const set = (ticker: string, text: string) => onChange({ weights: { ...form.weights, [ticker]: text } })
  return (
    <div role="group" aria-label={t('每只占多少')} data-weights="" className="flex min-w-0 flex-col gap-2">
      <ul className="grid min-w-0 grid-cols-[repeat(auto-fill,minmax(min(13rem,100%),1fr))] gap-x-6 gap-y-1.5">
        {form.tickers.map((ticker) => (
          <li key={ticker}>
            <label className="flex min-w-0 items-center justify-between gap-3 text-table text-fg">
              <span className="min-w-0 truncate">{stockWord(ticker, names[ticker])}</span>
              <span className="w-24 shrink-0"><NumberInput size="sm" value={form.weights[ticker] ?? ''} onValueChange={(text) => set(ticker, text)} step={1} min={0} suffix="%" onFocus={(event) => event.target.select()} /></span>
            </label>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <p role="status" className={cx('text-table', errors.weights ? 'text-warn' : 'text-fg-2', numeric)}>
          {errors.weights ?? (sum < 100 ? t('加起来 {sum}%，剩下的 {rest}% 留作现金。', { sum: shown(sum), rest: shown(rest) }) : t('加起来 100%。'))}
        </p>
        <Button size="sm" variant="ghost" onClick={() => onChange({ weights: firstWeights(form.tickers, new Map()) })}>{tc('weights', '平均分')}</Button>
      </div>
      {own && <p className="text-caption text-fg-3">{t('用你的持仓算出来的占比会和回测一起存下来，股数不会。')}</p>}
    </div>
  )
}
