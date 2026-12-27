// 更多设置: what most people leave as it is. The commission, its minimum and the tax on dividends belong to a market, so a list of three markets has three
// rows of them; the exchange is there only when something is exchanged.
import { useId, useState, type ReactNode } from 'react'
import { ChevronRight } from 'lucide-react'
import { Field, Input, NumberInput, Select, cx, focusRing } from '@/components/ui'
import type { CostModel } from '@/features/backtest/contract'
import type { Place } from '@/features/backtest/portfolio/contract'
import { COST_WORDS, EMPTY_MARKET, USUAL, changedMore, chosenEvery, isMixed, placesOf, type MarketForm, type PortfolioErrors, type PortfolioField } from '@/features/backtest/portfolio/form'
import { t, tc } from '@/lib/i18n'
import type { FieldsProps } from './WayLine'

const PLACE_WORDS: Record<Place, string> = { CN: t('A 股'), HK: t('港股'), US: t('美股') }

/** Something here is wrong: it is opened, whatever the person did with it. */
const inHere = (errors: PortfolioErrors): boolean => (Object.keys(errors) as PortfolioField[]).some((key) => key === 'exchange' || key === 'leaveSmall' || key === 'benchmark' || key.includes('.'))

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <fieldset className="min-w-0 border-t border-line pt-3">
      <legend className="float-left mb-2 w-full text-table font-medium text-fg">{title}</legend>
      <div className="clear-both grid gap-x-4 gap-y-3 sm:grid-cols-2 lg:grid-cols-4">{children}</div>
    </fieldset>
  )
}

export function MoreSettings({ form, onChange, errors }: FieldsProps) {
  const [asked, setOpen] = useState(false)
  const id = useId()
  const open = asked || inHere(errors)
  const places = placesOf(form.tickers)
  const mixed = isMixed(form.tickers)
  const own = changedMore(form)
  const band = chosenEvery(form) === 'day'
  const what = [t('买卖的代价'), t('佣金和股息税（按市场）'), ...(mixed ? [t('换汇')] : []), ...(band ? [] : [t('小变动不动')]), t('对比指数')].join(' · ')
  return (
    <div className="min-w-0">
      <button type="button" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)} className={cx('flex min-h-7 max-w-full items-center gap-1.5 rounded-sm text-left text-table text-fg-2 hover:text-fg coarse:min-h-11', focusRing)}>
        <ChevronRight size={14} aria-hidden className={cx('shrink-0 transition-transform motion-reduce:transition-none', open && 'rotate-90')} />
        <span className="shrink-0 font-medium">{t('更多设置')}</span>
        {!open && <span className={cx('min-w-0', own.length ? 'text-fg' : 'text-fg-3')}>{own.length ? own.join(t('；')) : what}</span>}
      </button>
      {open && (
        <div id={id} className="mt-2 flex min-w-0 flex-col gap-4">
          <Group title={t('买卖的代价')}>
            <Field label={t('怎么算')} className="sm:col-span-2">
              <Select size="sm" value={form.costModel} onChange={(event) => onChange({ costModel: event.target.value as CostModel })} options={(['size', 'fixed', 'none'] as const).map((value) => ({ value, label: COST_WORDS[value] }))} />
            </Field>
            {form.costModel === 'size' && <p className="text-caption text-fg-3 sm:col-span-2 lg:col-span-4">{t('点差是买价和卖价之间的差，冲击是单子把价格推开的部分：股票越小、单子越大，付得越多。这是往高里估的；一笔超过 300 万时可能反而估低了。')}</p>}
          </Group>
          {places.map((place) => (
            <Market
              key={place} place={place} form={form.markets[place] ?? EMPTY_MARKET} errors={errors}
              onChange={(changes) => onChange({ markets: { ...form.markets, [place]: { ...EMPTY_MARKET, ...form.markets[place], ...changes } } })}
            />
          ))}
          <Group title={t('其他')}>
            {mixed && <Field label={t('换汇要扣')} hint={t('换一次钱就扣一次')} error={errors.exchange}><NumberInput size="sm" value={form.exchange} onValueChange={(exchange) => onChange({ exchange })} suffix="%" placeholder={USUAL.exchange} /></Field>}
            {!band && <Field label={t('相差多少以内不动')} hint={t('只差一点就不买卖，省费用')} error={errors.leaveSmall}><NumberInput size="sm" value={form.leaveSmall} onValueChange={(leaveSmall) => onChange({ leaveSmall })} suffix="%" placeholder={USUAL.leaveSmall} /></Field>}
            <Field label={t('对比指数')}>
              <Select
                size="sm" value={form.benchmark} onChange={(event) => onChange({ benchmark: event.target.value as 'auto' | 'none' | 'custom' })}
                options={[{ value: 'auto', label: t('自动：股票最多的那个市场') }, { value: 'none', label: t('不对比') }, { value: 'custom', label: t('自己填') }]}
              />
            </Field>
            {form.benchmark === 'custom' && <Field label={t('指数代码')} error={errors.benchmark}><Input size="sm" value={form.benchmarkCode} placeholder="000300" onChange={(event) => onChange({ benchmarkCode: event.target.value })} /></Field>}
          </Group>
        </div>
      )}
    </div>
  )
}

function Market({ place, form, onChange, errors }: { place: Place; form: MarketForm; onChange: (changes: Partial<MarketForm>) => void; errors: PortfolioErrors }) {
  const field = (key: 'buy' | 'sell' | 'least' | 'taxRate', label: string, suffix?: string) => (
    <Field label={label} error={errors[`${place}.${key}`]}><NumberInput size="sm" value={form[key]} onValueChange={(value) => onChange({ [key]: value })} suffix={suffix} placeholder={key === 'taxRate' ? undefined : t('按市场')} /></Field>
  )
  // At home the rate goes by how long the shares were held; abroad nothing is taken off unless somebody says so.
  const taxes = place === 'CN' ? [{ value: '', label: t('按持有多久算') }, { value: 'none', label: t('不算') }, { value: 'rate', label: t('固定税率') }] : [{ value: '', label: t('不算') }, { value: 'rate', label: t('固定税率') }]
  return (
    <Group title={t('{place}的佣金和股息税', { place: PLACE_WORDS[place] })}>
      {field('buy', t('买入佣金'), '%')}
      {field('sell', t('卖出佣金'), '%')}
      {field('least', t('每笔最低佣金'), place === 'CN' ? tc('currency', '元') : place === 'HK' ? t('港元') : t('美元'))}
      <Field label={t('股息税')}><Select size="sm" value={form.tax} onChange={(event) => onChange({ tax: event.target.value as MarketForm['tax'] })} options={taxes} /></Field>
      {form.tax === 'rate' && field('taxRate', t('股息税率'), '%')}
    </Group>
  )
}
