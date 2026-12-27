// The numbers to try, one field for each number of the method. A range is written as it is said (5-60 步长 5); what it comes to is shown while
// typing, and Enter anywhere starts the search. An empty field keeps the method's own value.
import { Checkbox, Input, cx, numeric } from '@/components/ui'
import type { Param } from '@/features/backtest/contract'
import { readTried, valueText, valuesText, type SearchCheck, type SearchForm, type Value } from '@/features/backtest/search3'
import { t } from '@/lib/i18n'
import { onEnter } from '../shared/RunFields'

const unitOf = (param: Param): string => (param.unit ? (param.unit === '%' ? '%' : ` ${param.unit}`) : '')

function Under({ param, values, text }: { param: Param; values: Value[]; text: string }) {
  if (!values.length) return <>{t('不试，用默认的 {value}', { value: `${valueText(param, param.default)}${param.unit === '%' ? '' : unitOf(param)}` })}</>
  const written = valuesText(param, values)
  // A list says itself what it is; a range is written out.
  if (text.replace(/[\s,，、;；]+/g, ' ').trim() === written.replace(/%/g, '')) return <>{param.min !== null && param.max !== null ? t('可填 {min}–{max}{unit}', { min: param.min, max: param.max, unit: unitOf(param) }) : ' '}</>
  return <>{written}</>
}

export function TryFields({ params, form, check, onChange, onRun }: { params: Param[]; form: SearchForm; check: SearchCheck; onChange: (values: Record<string, string>) => void; onRun: () => void }) {
  const set = (key: string, text: string) => onChange({ ...form.values, [key]: text })
  return (
    <div role="group" aria-label={t('试哪些数')} className="flex min-w-0 flex-wrap gap-x-5 gap-y-3">
      {params.map((param) => {
        const text = form.values[param.key] ?? ''
        const { values } = readTried(param, text)
        const problem = check.errors[`param:${param.key}`]
        const id = `try-${param.key}`
        const choices = param.type === 'boolean' ? [{ value: 'true', label: t('开') }, { value: 'false', label: t('关') }] : param.type === 'choice' ? param.choices ?? [] : null
        const chosen = text.split(',').filter(Boolean)
        return (
          <div key={param.key} className="flex w-60 min-w-0 max-w-full flex-col gap-1 max-sm:w-full" data-try={param.key}>
            <div className="flex items-baseline justify-between gap-2 text-table">
              <label htmlFor={choices ? undefined : id} className="truncate font-medium text-fg">{param.label}</label>
              {values.length > 0 && <span className={cx('shrink-0 text-caption text-fg-3', numeric)}>{t('{count} 个', { count: values.length })}</span>}
            </div>
            {choices ? (
              <div className="flex min-h-7 flex-wrap items-center gap-x-4 gap-y-1">
                {choices.map(({ value, label }) => (
                  <Checkbox key={value} checked={chosen.includes(value)} label={<span className="text-table">{label}</span>} onChange={(event) => set(param.key, (event.target.checked ? [...chosen, value] : chosen.filter((item) => item !== value)).join(','))} />
                ))}
              </div>
            ) : (
              <Input
                id={id} size="sm" value={text} placeholder={t('5, 10, 20 或 5-60 步长 5')} aria-invalid={Boolean(problem) || undefined} aria-describedby={`${id}-says`} spellCheck={false} autoComplete="off"
                onChange={(event) => set(param.key, event.target.value)} onKeyDown={onEnter(onRun)} className={numeric}
              />
            )}
            <p id={`${id}-says`} role={problem ? 'alert' : undefined} title={problem ?? undefined} className={cx('min-h-4 text-caption', problem ? 'text-warn' : 'truncate text-fg-3', numeric)}>
              {problem ?? <Under {...{ param, values, text }} />}
            </p>
          </div>
        )
      })}
    </div>
  )
}
