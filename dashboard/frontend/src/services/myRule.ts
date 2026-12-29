// 我的规则 (backend/api/my_rule.py): one standing rule, what it asks for after every close, and what he said about it. Reading writes and
// downloads nothing.
import api from './api'
import { TRADES_KEY } from './trades'
import type { AnswerCode, Comparison, EarlierQuotes, GivenAnswer, LeftOut, MyRuleState, PurchaseCheck, Reflection, RulePreview, WhyPayload } from '@/features/myRule/types'
import type { TradeRange } from '@/features/trades/types'

export type * from '@/features/myRule/types'

/** Under the key of 交易复盘, so what refreshes that after a booking refreshes this too. */
export const MY_RULE_KEY = [...TRADES_KEY, 'my-rule'] as const
export const MY_RULE_STATE_KEY = [...MY_RULE_KEY, 'state'] as const
export const previewKey = (rule: string, out: LeftOut) => [...MY_RULE_KEY, 'preview', rule, out.accounts.join(), out.tickers.join()] as const
export const purchaseKey = (proposal: string) => [...MY_RULE_KEY, 'purchase', proposal] as const
export const WHY_KEY = [...MY_RULE_KEY, 'why'] as const
export const whyKey = (account: string | null) => [...WHY_KEY, account] as const

/** The same question as that of the page: its period, its account and what is left out of it. */
export interface ReflectionQuestion { range: TradeRange; account: string | null; skip: string[] }
export const reflectionKey = ({ range, account, skip }: ReflectionQuestion) => [...MY_RULE_KEY, 'reflection', range, account, skip.join()] as const
export const compareKey = (rule: string) => [...MY_RULE_KEY, 'compare', rule] as const
export const earlierKey = (rule: string) => [...MY_RULE_KEY, 'earlier', rule] as const

/** The first look at a rule works every stock out. */
const SLOW = { timeout: 75_000 }
const BASE = '/my-rule'

export async function fetchMyRule(signal?: AbortSignal): Promise<MyRuleState> {
  return (await api.get<MyRuleState>(BASE, { signal, ...SLOW })).data
}

/** What choosing this rule would mean; `rule` "mine": the one in force, with other things left out. */
export async function previewRule(rule: string, out: LeftOut, signal?: AbortSignal): Promise<RulePreview> {
  const params = { rule, ...(out.accounts.length && { out_accounts: out.accounts.join(',') }), ...(out.tickers.length && { out_tickers: out.tickers.join(',') }) }
  return (await api.get<RulePreview>(`${BASE}/preview`, { params, signal, ...SLOW })).data
}

/** 409: the rule, its text or the first sessions have changed since the preview the token came with. */
export async function chooseRule(rule: string, leftOut: LeftOut, token: string): Promise<MyRuleState> {
  return (await api.post<MyRuleState>(BASE, { rule, left_out: leftOut, token }, SLOW)).data
}

export async function stopRule(token: string): Promise<MyRuleState> {
  return (await api.post<MyRuleState>(`${BASE}/stop`, { token }, SLOW)).data
}

/** `code` null takes the answer back. */
export async function answerRule(subject: string, code: AnswerCode | null): Promise<{ answers: GivenAnswer[] }> {
  return (await api.post<{ answers: GivenAnswer[] }>(`${BASE}/answers`, { subject, code })).data
}

export async function fetchPurchaseCheck(proposal: string, signal?: AbortSignal): Promise<PurchaseCheck> {
  return (await api.get<PurchaseCheck>(`${BASE}/purchase`, { params: { proposal }, signal, ...SLOW })).data
}

export async function fetchWhy(account: string | null, signal?: AbortSignal): Promise<WhyPayload> {
  return (await api.get<WhyPayload>(`${BASE}/why`, { params: account ? { account } : {}, signal, ...SLOW })).data
}

export async function fetchReflection({ range, account, skip }: ReflectionQuestion, signal?: AbortSignal): Promise<Reflection> {
  const params = { range, ...(account && { account }), ...(skip.length && { skip: skip.join(',') }) }
  return (await api.get<Reflection>(`${BASE}/reflection`, { params, signal, ...SLOW })).data
}

export async function fetchCompare(rule: string, signal?: AbortSignal): Promise<Comparison> {
  return (await api.get<Comparison>(`${BASE}/compare`, { params: { rule }, signal, ...SLOW })).data
}

export async function fetchEarlier(rule: string, signal?: AbortSignal): Promise<EarlierQuotes> {
  return (await api.get<EarlierQuotes>(`${BASE}/earlier`, { params: { rule }, signal, ...SLOW })).data
}
