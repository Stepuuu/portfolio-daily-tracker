import { useState } from 'react'
import { Button, Checkbox, Field, Input, NumberInput, cx, numeric } from '@/components/ui'
import { DEFENSIVE, EQUAL_RISK, ROTATE } from '@/features/backtest/portfolio/custom'
import { USUAL, usualCount, type PortfolioForm } from '@/features/backtest/portfolio/form'
import { fmtNumber } from '@/lib/format'
import { t } from '@/lib/i18n'
import { CodeEditor } from '../write/CodeEditor'
import type { FieldsProps } from './WayLine'

export function ScoreFields({ form, errors, onChange }: FieldsProps) {
  const count = form.count.trim() || usualCount(form.tickers)
  const room = form.exposure.trim() || USUAL.exposure
  const cap = form.cap.trim() || USUAL.cap
  const perStock = Math.min(Number(cap), Number(room) / Number(count)) // exact-ok: preview of target percentages
  const pretty = (n: number) => fmtNumber(n, { digits: 2, exact: true })
  const amount = (key: 'count' | 'lookback' | 'trend' | 'momentum' | 'volatility' | 'drawdown' | 'cap' | 'exposure', label: string, step: number, suffix?: string) => (
    <Field label={label} error={errors[key]} className="min-w-0">
      <NumberInput size="sm" value={form[key]} onValueChange={(typed) => onChange({ [key]: typed })}
                   placeholder={key === 'count' ? usualCount(form.tickers) : USUAL[key]} step={step} suffix={suffix} min={0} />
    </Field>
  )
  const preset = (settings: Partial<PortfolioForm>) => onChange({ count: '', lookback: '60', trend: '120', cap: '40', exposure: '100', skipFalling: true, ...settings })
  return (
    <div className="flex min-w-0 flex-col gap-3" data-score="">
      <div className="flex flex-wrap gap-2">
        <Button size="sm" onClick={() => preset({ momentum: '1', volatility: '0.5', drawdown: '0.25' })}>{t('动量与风险均衡')}</Button>
        <Button size="sm" onClick={() => preset({ momentum: '1', volatility: '0', drawdown: '0', trend: '0' })}>{t('只看涨幅')}</Button>
        <Button size="sm" onClick={() => preset({ momentum: '0.5', volatility: '1', drawdown: '1', cap: '25', exposure: '75' })}>{t('侧重控制回撤')}</Button>
      </div>
      <div className="grid min-w-0 grid-cols-2 gap-x-3 gap-y-2 sm:grid-cols-3 lg:grid-cols-5">
        {amount('lookback', t('回看天数'), 5)}
        {amount('trend', t('均线天数'), 10)}
        {amount('count', t('拿几只'), 1, t('只'))}
        {amount('cap', t('单只上限'), 5, '%')}
        {amount('exposure', t('总仓位上限'), 5, '%')}
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <Checkbox label={<span className="text-table">{t('只选期间涨幅为正的股票')}</span>} checked={form.skipFalling} onChange={(event) => onChange({ skipFalling: event.target.checked })} />
        <p className="text-caption text-fg-3">{t('均线填 0 可关闭趋势过滤，否则只选收盘价高于均线的股票。')}</p>
      </div>
      <div className="grid min-w-0 grid-cols-2 gap-x-3 gap-y-2 sm:grid-cols-3">
        {amount('momentum', t('涨幅系数'), 0.25)}
        {amount('volatility', t('波动系数'), 0.25)}
        {amount('drawdown', t('回撤系数'), 0.25)}
      </div>
      <div className={cx('flex flex-col gap-1 rounded-md bg-surface-2 px-3 py-2 text-table text-fg-2', numeric)}>
        <p>{t('得分 = 涨幅 × {m} − 年化波动率 × {v} − 最大回撤幅度 × {d}', {
          m: form.momentum || USUAL.momentum, v: form.volatility || USUAL.volatility, d: form.drawdown || USUAL.drawdown,
        })}</p>
        {!errors.count && !errors.exposure && !errors.cap && Number.isFinite(perStock) && perStock > 0 &&
          <p>{t('按得分从高到低选 {count} 只，每只目标约 {part}%，至少留 {cash}% 现金。缺额不补仓。', {
            // exact-ok: preview of user-entered weights only
            count, part: pretty(perStock), cash: pretty(Math.max(0, 100 - perStock * Number(count))),
          })}</p>}
      </div>
    </div>
  )
}

const templates = [
  { title: t('涨幅轮动'), source: ROTATE },
  { title: t('均线与现金'), source: DEFENSIVE },
  { title: t('波动率倒数加权'), source: EQUAL_RISK },
]

export interface CodeAccess {
  blocked?: string
  rights?: string | null
  run: () => void
}

export function CodeFields({ form, errors, onChange, access }: FieldsProps & { access: CodeAccess }) {
  const [pending, setPending] = useState<(typeof templates)[number] | null>(null)
  function load(template: (typeof templates)[number]) {
    setPending(null)
    onChange({ source: template.source, codeName: template.title, params: '', warmup: '' })
  }
  return (
    <div className="flex min-w-0 flex-col gap-3">
      {access.blocked ? (
        <div className="flex flex-wrap items-center gap-2 rounded-md bg-surface-2 px-3 py-2 text-table">
          <p className="min-w-0 flex-1 basis-56 text-fg-2">{access.blocked}</p>
          <Button size="sm" onClick={() => onChange({ way: 'score' })}>{t('改用多因子回测')}</Button>
        </div>
      ) : access.rights && <p className="text-table text-fg-2">{access.rights}</p>}
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-table text-fg-3">{t('载入示例')}</span>
        {templates.map((item) => (
          <Button key={item.title} size="sm" onClick={() => {
            if (form.params || form.codeName || (form.source.trim() && form.source !== ROTATE)) setPending(item)
            else load(item)
          }}>{item.title}</Button>
        ))}
      </div>
      {pending && (
        <div className="flex flex-wrap items-center gap-2 text-table text-warn">
          {t('用“{name}”替换当前代码和参数？', { name: pending.title })}
          <Button size="sm" onClick={() => load(pending)}>{t('替换')}</Button>
          <Button size="sm" variant="ghost" onClick={() => setPending(null)}>{t('取消')}</Button>
        </div>
      )}
      <div className="grid min-w-0 grid-cols-1 gap-3 sm:grid-cols-[1fr_8rem_1.5fr]">
        <Field label={t('策略名称')} error={errors.codeName}>
          <Input size="sm" value={form.codeName} onChange={(event) => onChange({ codeName: event.target.value })} placeholder={t('可选')} maxLength={80} />
        </Field>
        <Field label={t('预热天数')} error={errors.warmup}>
          <NumberInput size="sm" value={form.warmup} onValueChange={(warmup) => onChange({ warmup })} placeholder={USUAL.warmup} min={2} step={10} />
        </Field>
        <Field label={t('覆盖函数默认参数')} error={errors.params}>
          <Input size="sm" value={form.params} onChange={(event) => onChange({ params: event.target.value })} placeholder="top=3, lookback=60" autoComplete="off" />
        </Field>
      </div>
      <CodeEditor id="portfolio-weights" label={t('组合权重函数')} code={form.source} entries={[]} problems={[]} stopped={null}
                  className="h-64 overflow-hidden rounded-md border border-line-input"
                  onChange={(source) => onChange({ source })} onRun={access.run} onReady={() => {}} onPlace={() => {}} onHistory={() => {}} />
      {errors.source && <p role="alert" className="text-table text-warn">{errors.source}</p>}
      <details className="text-table text-fg-2">
        <summary className="cursor-pointer text-fg">{t('函数输入、返回值和保存方式')}</summary>
        <p className="mt-2">{t('closes 每列一只股票，含分红和拆股，截止调仓日收盘。未上市的价格为空，休市沿用上次收盘价。')}</p>
        <p>{t('可选参数 held 为上次目标权重，turnover 为成交额表。其他参数填数字，预热天数需覆盖计算窗口。')}</p>
        <p>{t('返回代码到权重的字典、Series 或表格的最后一行。权重非负，合计最多 1，剩余留现金。返回 None 跳过当次调仓。')}</p>
        <p>{t('草稿保存在本浏览器，运行后代码和参数随回测保存。')}</p>
      </details>
    </div>
  )
}
