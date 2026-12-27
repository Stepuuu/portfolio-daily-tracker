// 按规则对账 (backend/api/rule_check.py): the owner's own trades beside one saved rule. Read only: missing prices are fetched with the
// download of 看数据 (services/backtest.ts `startUpdate`).
import api from './api'
import { TRADES_KEY } from './trades'
import type { TradeRange } from '@/features/trades/types'
import type { RuleCheckPayload, RulesPayload } from '@/features/trades/ruleTypes'

export type * from '@/features/trades/ruleTypes'

export interface RuleQuestion {
  rule: string
  range: TradeRange
  account: string | null
  /** Stocks left out of every sum. */
  skip: string[]
}

/** Under the key of 交易复盘, so what refreshes that after a booking refreshes this too. */
const RULE_KEY = [...TRADES_KEY, 'rule'] as const
export const RULES_KEY = [...RULE_KEY, 'list'] as const
export const ruleCheckKey = ({ rule, range, account, skip }: Omit<RuleQuestion, 'rule'> & { rule: string | null }) => [...RULE_KEY, 'check', rule, range, account, ...skip] as const

/** A hundred stocks and a second question that waits for the first take their time. */
const SLOW = { timeout: 75_000 }

export async function fetchRules(signal?: AbortSignal): Promise<RulesPayload> {
  return (await api.get<RulesPayload>('/rule-check/rules', { signal })).data
}

export async function fetchRuleCheck({ rule, range, account, skip }: RuleQuestion, signal?: AbortSignal): Promise<RuleCheckPayload> {
  const params = { rule, range, ...(account && { account }), ...(skip.length && { skip: skip.join(',') }) }
  return (await api.get<RuleCheckPayload>('/rule-check', { params, signal, ...SLOW })).data
}
