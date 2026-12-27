// The stretch and the capital of a search or a comparison, as chips of the bar.
import { Button, Field, MoneyInput, Popover, cx, focusRing, numeric } from '@/components/ui'
import { EMPTY_FORM3, capitalText, periodText, type FieldErrors3, type Form3 } from '@/features/backtest/form3'
import { t, tc } from '@/lib/i18n'
import { PeriodField, onEnter } from '../shared/RunFields'
import { CHIP, WRONG } from './look'

type Span = Pick<Form3, 'period' | 'start' | 'end'>

export function PeriodPick({ span, onChange, errors }: { span: Span; onChange: (changes: Partial<Span>) => void; errors: FieldErrors3 }) {
  return (
    <Popover
      label={t('回测的区间')} className="w-max max-w-[calc(100vw-16px)]"
      trigger={<button type="button" data-chip="period" title={t('回测的区间')} className={cx(CHIP, numeric, (errors.start || errors.end) && WRONG, focusRing)}>{periodText(span)}</button>}
    >
      {(close) => (
        <PeriodField
          form={{ ...EMPTY_FORM3, ...span }} errors={errors} onRun={close}
          set={({ period = span.period, start = span.start, end = span.end }) => { onChange({ period, start, end }); if (period !== 'custom') close() }}
        />
      )}
    </Popover>
  )
}

export function CapitalPick({ capital, currency, several, onChange, error }: { capital: string; currency: string; several: boolean; onChange: (capital: string) => void; error?: string }) {
  return (
    <Popover
      label={t('本金')} className="w-64"
      trigger={<button type="button" data-chip="capital" title={several ? t('每只股票的本金') : t('本金')} className={cx(CHIP, numeric, error && WRONG, focusRing)}>{error ? capital : capitalText({ capital }, currency)}</button>}
    >
      {(close) => (
        <div className="flex flex-col gap-3">
          <Field label={several ? t('每只股票的本金') : t('本金')} error={error} hint={several ? t('空着：每只各取够用的整数，按自己市场的货币') : t('空着：自动取一个够用的整数')}>
            <MoneyInput wan currency={currency} value={capital} placeholder={tc('capital', '自动')} step={10000} onValueChange={onChange} onKeyDown={(event) => { if (event.currentTarget.dataset.refused === undefined) onEnter(close)(event) }} autoFocus onFocus={(event) => event.target.select()} />
          </Field>
          <div className="flex justify-end gap-2">
            {capital !== '' && <Button size="sm" variant="ghost" onClick={() => { onChange(''); close() }}>{t('改回自动')}</Button>}
            <Button size="sm" variant="primary" onClick={close}>{t('好')}</Button>
          </div>
        </div>
      )}
    </Popover>
  )
}
