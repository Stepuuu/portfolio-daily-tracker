// The research templates and settings in words, where a run only carries their keys. Pure TypeScript (node tests).

const TEMPLATES: Record<string, string> = { momentum: '价格动量', mean_reversion: '均值回归', volatility: '波动率' }

/** A template's own name when the list has it, else the known word for its key; an unknown key stays readable. */
export function templateName(id: unknown, templates?: { id: string; name: string }[]): string {
  const key = typeof id === 'string' ? id.trim() : ''
  return templates?.find((template) => template.id === key)?.name || TEMPLATES[key] || key || '不可用'
}

const days = (value: unknown) => (typeof value === 'number' && Number.isFinite(value) ? `${value} 天` : '不可用')

/** "价格动量 · 看过去 20 天 · 预测后 5 天" of one experiment's settings. */
export function experimentText(spec: Record<string, unknown>): string {
  return [templateName(spec.template_id || spec.template), `看过去 ${days(spec.lookback)}`, `预测后 ${days(spec.horizon)}`].join(' · ')
}
