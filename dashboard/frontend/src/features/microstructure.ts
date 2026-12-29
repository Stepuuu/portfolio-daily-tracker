import { t } from '../lib/i18n.ts'
import { fmtQty } from '../lib/format.ts'
import type { Dataset, Run } from '../services/microstructure.ts'

export const LIMIT = 16 * 1024 * 1024
export const defaults = {
  window: 24, horizon: 10, threshold_bps: 0.5, epochs: 8, fee_bps: 1, slippage_bps: 1, seed: 42, confidence: 0.5,
}
export type Parameter = keyof typeof defaults
export type ModelParams = typeof defaults & { model: 'linear' | 'sequence' }
export type Draft = Record<Parameter, string> & { model: ModelParams['model'] }
export const parameters = Object.keys(defaults) as Parameter[]
export const limits: Record<Parameter, [number, number, boolean]> = {
  window: [4, 128, true], horizon: [2, 1000, true], threshold_bps: [0, 1000, false], epochs: [1, 30, true],
  fee_bps: [0, 100, false], slippage_bps: [0, 100, false], confidence: [0.34, 0.99, false], seed: [0, 2147483647, true],
}
export function draftOf(params: ModelParams = { ...defaults, model: 'sequence' }): Draft {
  const draft = { model: params.model } as Draft
  for (const key of parameters) draft[key] = String(params[key])
  return draft
}
export function parsed(draft: Draft): { params: ModelParams; errors: Partial<Record<Parameter, string>> } {
  const params = { ...defaults, model: draft.model }
  const errors: Partial<Record<Parameter, string>> = {}
  for (const key of parameters) {
    const value = draft[key].trim()
    const [min, max, integer] = limits[key]
    const numeric = Number(value)
    if (!/^(?:\d+(?:\.\d*)?|\.\d+)$/.test(value) || !Number.isFinite(numeric) ||
      numeric < min || numeric > max || (integer && !Number.isInteger(numeric))) {
      errors[key] = integer ? t('请输入 {min} 至 {max} 的整数', { min, max }) : t('请输入 {min} 至 {max} 的数值', { min, max })
    } else params[key] = numeric
  }
  return { params, errors }
}

export const modelName = (model: ModelParams['model']) => model === 'sequence' ? t('序列网络') : t('线性模型')
export const active = (run: Run) => run.status === 'queued' || run.status === 'running'
export const runName = (run: Run) => ({
  queued: t('等待训练'), running: t('训练中'), completed: t('训练完成'), failed: t('训练失败'), cancelled: t('训练已取消'),
}[run.status])
export const datasetName = (data: Dataset) =>
  [data.synthetic ? t('合成示例') : data.ticker, data.start.slice(0, 10), t('{count} 笔事件', { count: fmtQty(data.rows) }), data.id.slice(0, 6)].join(' · ')

export const required = ['ticker', 'timestamp', 'event', 'side', 'price', 'size', 'bid', 'ask']
export const optional = ['sequence', 'bid_size', 'ask_size']
export function readColumns(text: string): string[] {
  const header = text.replace(/^\uFEFF/, '').split(/\r?\n/, 1)[0]
  const columns: string[] = []
  let name = ''
  let quoted = false
  for (let i = 0; i < header.length; i += 1) {
    const char = header[i]
    if (char === '"' && quoted && header[i + 1] === '"') {
      name += '"'
      i += 1
    } else if (char === '"') quoted = !quoted
    else if (char === ',' && !quoted) {
      columns.push(name.trim())
      name = ''
    } else name += char
  }
  columns.push(name.trim())
  if (quoted || columns.some((key) => !key || key.length > 100) || new Set(columns.map((key) => key.toLowerCase())).size !== columns.length || columns.length > 64) return []
  return columns
}
export function mappingProblem(mapping: Record<string, string>) {
  const missing = required.filter((key) => !mapping[key])
  if (missing.length) return t('请匹配必填列 {columns}', { columns: missing.join(', ') })
  const chosen = Object.values(mapping).filter(Boolean)
  if (new Set(chosen).size < chosen.length) return t('同一列只能分配给一个字段。')
  if (!!mapping.bid_size !== !!mapping.ask_size) return t('买一量和卖一量需要同时提供。')
  return null
}

export function eventWarning(message: string) {
  // zh-ok: server quality warnings are stored in their original language.
  if (message === '未提供买一量、卖一量，盘口深度特征已标为缺失。') return t('未提供买一量、卖一量，盘口深度特征已标为缺失。')
  // zh-ok: same server warning contract.
  if (message === '序号存在缺口，样本不会跨越这些缺口。') return t('序号存在缺口，样本不会跨越这些缺口。')
  // zh-ok: same server warning contract.
  if (message === '至少 30 分钟无事件，已分段处理。') return t('至少 30 分钟无事件，已分段处理。')
  return message
}
