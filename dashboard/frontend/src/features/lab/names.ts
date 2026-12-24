// The research templates and settings in words, where a run only carries their keys. Pure TypeScript (node tests).
import { t } from '../../lib/i18n.ts'
import { ownText } from './texts.ts'

const TEMPLATES: Record<string, string> = { momentum: t('价格动量'), mean_reversion: t('均值回归'), volatility: t('波动率') }

/** A template's own name when the list has it, else the known word for its key; an unknown key stays readable. */
export function templateName(id: unknown, templates?: { id: string; name: string }[]): string {
  const key = typeof id === 'string' ? id.trim() : ''
  const listed = templates?.find((template) => template.id === key)?.name
  return (listed && ownText(listed)) || TEMPLATES[key] || key || t('不可用')
}

const known = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value)

/** "价格动量 · 看过去 20 天 · 预测后 5 天" of one experiment's settings. */
export function experimentText(spec: Record<string, unknown>): string {
  const { lookback, horizon } = spec
  return [
    templateName(spec.template_id || spec.template),
    known(lookback) ? t('看过去 {lookback} 天', { lookback }) : t('看过去 不可用'),
    known(horizon) ? t('预测后 {horizon} 天', { horizon }) : t('预测后 不可用'),
  ].join(' · ')
}
