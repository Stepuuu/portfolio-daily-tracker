// Looking back, in words: 回看 (was it the rule, or keeping it) and 和我的规则比 (two rules on his own trades and on earlier quotes). The counts,
// the amounts and the sentences that judge are the service's; nothing is added up here. Pure TypeScript.
import { dayWords } from '../../lib/days.ts'
import { UNAVAILABLE, fmtAmount, fmtPct, fmtQty } from '../../lib/format.ts'
import { language, t, tc } from '../../lib/i18n.ts'
import { stockName } from '../../lib/instrument.ts'
import { partWord } from '../trades/rule.ts'
import { MINE, listed, requestLines, sentences } from './rule.ts'
import type { CaseState, CaseSum, Comparison, EarlierQuotes, LeftStock, Reflection, ReflectionCase, ReflectionReason, Told, Version } from './types.ts'

const times = (count: number) => tc('rule', '{count} 次', { count })
const yuan = (value: string | null) => (value === null ? UNAVAILABLE : fmtAmount(value, 'CNY', { signed: true }).text)

// ---------------------------------------------------------------------------------------------
// 回看: the table

export interface ReflectionCell { state: CaseState; count: number; text: string; amount: string | null; note: string | null }
export interface ReflectionRow { followed: boolean; count: number; head: string; against: string; even: string | null; cells: ReflectionCell[] }

/** The columns: 好, 不好, 还没定. */
export const columnHeads = () => [tc('reflection', '好'), tc('reflection', '不好'), t('还没定')]

/** Two rows of three cells. An empty cell has its 0 and nothing else; a case of exactly nothing is in neither column and is told beside the head. */
export function reflectionRows({ followed, departed, sessions }: Pick<Reflection, 'followed' | 'departed' | 'sessions'>): ReflectionRow[] {
  const cell = (state: CaseState, { count, cny }: CaseSum, text: string, note: string, money = true): ReflectionCell =>
    ({ state, count, text: count ? text : times(0), amount: count && money ? yuan(cny) : null, note: count ? note : null })
  const even = (count: number) => (count ? t('其中 {count} 次不多不少', { count }) : null)
  return [
    {
      followed: true, count: followed.count, head: t('照做 {count} 次', { count: followed.count }), against: t('和再拿 {sessions} 个交易日比', { sessions }), even: even(followed.even),
      cells: [
        cell('better', followed.better, times(followed.better.count), t('卖了以后更低')), cell('worse', followed.worse, times(followed.worse.count), t('卖了以后更高')),
        cell('open', followed.open, times(followed.open.count), t('卖了还不到 {sessions} 个交易日', { sessions }), false),
      ],
    },
    {
      followed: false, count: departed.count, head: t('没照做 {count} 次', { count: departed.count }), against: t('和照做比'), even: even(departed.even),
      cells: [
        cell('more', departed.more, t('多拿 {count} 次', { count: departed.more.count }), t('已结算')), cell('less', departed.less, t('少拿 {count} 次', { count: departed.less.count }), t('纪律')),
        cell('open', departed.open, times(departed.open.count), t('还拿着')),
      ],
    },
  ]
}

// ---------------------------------------------------------------------------------------------
// From a cell, a sentence or a reason to its cases, and from a case to its rows

/** Which cases: of one row, of one cell, or those he gave one reason for. */
export interface Picked { followed?: boolean; state?: CaseState; reason?: Omit<ReflectionReason, 'count'> }

const KIND: Record<ReflectionCase['what'], ReflectionReason['kind']> = { missed: 'ask', late: 'ask', on_time: 'ask', early: 'sale', bought: 'buy' }

export const picked = ({ cases }: Pick<Reflection, 'cases'>, { followed, state, reason }: Picked): ReflectionCase[] => cases.filter((one) =>
  (followed === undefined || one.followed === followed) && (state === undefined || one.state === state)
  && (!reason || (!one.followed && KIND[one.what] === reason.kind && one.answer?.code === reason.code)))

export const samePick = (a: Picked | null, b: Picked) =>
  a !== null && a.followed === b.followed && a.state === b.state && a.reason?.kind === b.reason?.kind && a.reason?.code === b.reason?.code

/** What a list of cases is called. */
export function pickTitle({ followed, state, reason }: Picked, count: number, sessions: number): string {
  const values = { count, sessions, label: reason?.label }
  if (reason) return t('你说“{label}”的 {count} 次', values)
  if (followed === undefined) return t('全部 {count} 次', values)
  if (state === undefined) return followed ? t('照做的 {count} 次', values) : t('没照做的 {count} 次', values)
  if (followed) return state === 'better' ? t('照做，卖了以后更低的 {count} 次', values) : state === 'worse' ? t('照做，卖了以后更高的 {count} 次', values) : t('照做，卖了还不到 {sessions} 个交易日的 {count} 次', values)
  return state === 'more' ? t('没照做，比照做多拿的 {count} 次', values) : state === 'less' ? t('没照做，比照做少拿的 {count} 次', values) : t('没照做，还没定的 {count} 次', values)
}

/** The cases a sentence is about; null for one that is about none. */
export const saidOf = (code: string): Picked | null =>
  (code === 'few' || code === 'versions' ? {} : code.startsWith('departed') ? { followed: false } : code.startsWith('followed') || code === 'all_kept' ? { followed: true } : null)

export interface CaseText { day: string; name: string; what: string; amount: string | null; answer: string | null }

/** One case: "3 月 6 日 · 示例银行 · 没卖 · −¥151.92 · 你说：怕卖完又涨". `account`: there are several. */
export function caseText({ day, ticker, name, account, what, state, cny, followed, answer }: ReflectionCase, several: boolean, today: string): CaseText {
  const open = state === 'open'
  return {
    day: dayWords(day, today), name: several ? `${stockName(name, ticker)} · ${account}` : stockName(name, ticker),
    what: what === 'missed' && open ? t('没卖，还拿着') : partWord(what),
    amount: followed && open ? null : yuan(cny),
    answer: answer && t('你说：{label}', { label: answer.label }),
  }
}

/** "怕卖完又涨 1 次". */
export const reasonText = ({ label, count }: ReflectionReason) => t('{label} {count} 次', { label, count })

// ---------------------------------------------------------------------------------------------
// In a row: what the evenings said

const quoted = (lines: string[]) => lines.join(language() === 'en' ? ' ' : '')

/**
 * What he was told of it, and on which evenings: the words of the last one, whose 现在 is that evening's. Of a trade it was asked once. `due`: the
 * rule had asked for this sale, so that an evening that said nothing is worth saying too.
 */
export function toldText(told: Told | null | undefined, due: boolean, today: string): string | null {
  if (told === undefined) return null
  if (!told) return due ? t('那时候晚上没有提醒过这一次。') : null
  const { first_on: first, last_on: last, said } = told
  const values = { from: dayWords(first, today), to: dayWords(last, today) }
  if (!said) return t('{from}晚上问过你这一笔。', values)
  const text = quoted(requestLines(said, today))
  return first === last ? t('{from}晚上提醒过你：“{text}”', { ...values, text }) : t('{from}到 {to}，晚上提醒过你。最后一次说的是：“{text}”', { ...values, text })
}

// ---------------------------------------------------------------------------------------------
// 和我的规则比

export interface VersusRow { label: string; old: string; new: string }

export function versusRows({ old, new: other }: Pick<Comparison, 'old' | 'new'>): VersusRow[] {
  const notBought = (count: number | null) => (count === null ? t('不看买入') : t('{count} 笔', { count }))
  return [
    { label: t('完全照做，比你实际'), old: yuan(old.own_cny), new: yuan(other.own_cny) },
    { label: t('规则要求卖'), old: times(old.sales), new: times(other.sales) },
    // Two rules that only sell have nothing to say about it.
    ...(old.not_bought === null && other.not_bought === null ? [] : [{ label: t('规则不会买的'), old: notBought(old.not_bought), new: notBought(other.not_bought) }]),
  ]
}

/** Which trades: all of them, whatever the page above is narrowed to. */
export const versusTrades = ({ since }: Pick<Comparison, 'since'>, narrowed: boolean, today: string) => sentences(
  since ? t('在你自己的买卖上，从 {day}第一笔算起。', { day: dayWords(since, today) }) : t('在你自己的买卖上。'),
  narrowed && t('全部账户和股票都在里面，不看上面选的。'))

/** Which stocks are in neither sum, one line for each reason. */
export function leftLines(stocks: LeftStock[]): string[] {
  const names = new Map<string, string[]>()
  for (const { ticker, name, reason, partial } of stocks) {
    const key = partial ? t('仅排除部分买入，其余已计入。{reason}', { reason }) : reason
    names.set(key, [...(names.get(key) ?? []), stockName(name, ticker)])
  }
  return [...names].map(([reason, some]) => t('没有算进来：{names}。{reason}。', { names: listed(some, 3), reason: reason.replace(/[。.]$/, '') }))
}

const pct = (value: string | null) => (value === null ? UNAVAILABLE : fmtPct(value, { signed: true }))

/** The assumed purchases: their averages under both rules and held on. */
export const earlierRow = ({ old_pct: old, new_pct: other, hold_pct: hold }: EarlierQuotes) => [pct(old), pct(other), pct(hold)]
export const earlierText = ({ better, worse, same }: EarlierQuotes) => sentences(
  t('换成这条，{better} 次更好，{worse} 次更差，{same} 次一样。', { better, worse, same }),
  t('这不是你的买卖。挨着的几个月走的是同一段行情，算不上很多次机会。'))
export const earlierHead = ({ purchases }: EarlierQuotes) => t('假定每个月第一天买入，{count} 次', { count: fmtQty(String(purchases)) })

/** A rule of the library with exactly this text, to run it on other quotes; null: it has to be put there first. `copy`: the one made for this version before. */
export function fileOfText({ source, sentence }: Pick<Version, 'source' | 'sentence'>, rules: { id: string; sentence: string }[], copy: string | null): string | null {
  const same = rules.filter((rule) => rule.id !== MINE && !rule.id.startsWith('ready:') && rule.sentence === sentence).map(({ id }) => id)
  return [source, copy].find((id): id is string => id !== null && same.includes(id)) ?? same[0] ?? null
}
