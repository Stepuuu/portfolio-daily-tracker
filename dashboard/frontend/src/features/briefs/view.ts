// What the 今日简报 page shows for each brief and fact. Pure TypeScript (relative `.ts` imports only) so
// node tests can load it. Numbers are only formatted here, never computed: every value comes from the
// backend with its source and time (a percentage is shown with two places, its full value one tap away);
// null stays 不可用 and the backend's sentence (why, or what the number means) goes on the line under it,
// never in the value's place. The digest at the end decides what is said first, and folds the rest.
//
// A sentence is cut where the value begins or a bracket opens, so these places know the backend's words in both languages
// (core/routines/*, core/texts_en.py; tests/briefs.test.mjs holds the two together). A brief stored before the
// English interface stays Chinese on an English page, and is cut as a Chinese one.
import { UNAVAILABLE, fmtAmount, fmtDate, fmtLong, fmtMoney, fmtRatio, fmtTime, toneOf, type Shown } from '../../lib/format.ts'
import { language, t, tc } from '../../lib/i18n.ts'
import type { PnlDirection } from '../../lib/pnlColor.ts'
import { stockHref } from '../../components/stock/href.ts'
import { decCmp, decNeg, decShift, decSign } from '../ledger/decimal.ts'
import { newPlanHref } from '../plans/link.ts'
import { statusChip, type Chip } from '../today/quoteStatus.ts'
import { DISPLAY_ZONE, sourceLabel } from '../today/session.ts'
import type { QuoteStatus } from '../today/types.ts'
import type { Brief, BriefDay, BriefItem, BriefKind, BriefSection, Fact, FactItem, FactRef } from './types.ts'

export const KINDS: BriefKind[] = ['premarket', 'postmarket']
export const KIND_TITLE: Record<BriefKind, string> = { premarket: t('盘前简报'), postmarket: t('盘后简报') }

/** Whether the run waits for something (the announcements that are still being read) and is not at work. The brief it
 * already made, if there is one, stands; its `reason` says that it will be made once more. */
const isWaiting = (item: BriefItem): boolean => item.state === 'pending' && item.run?.error_category === 'waiting'

/** While a brief is being generated the page asks every 2 s; on today's page, or while a retry is scheduled,
 * once a minute. */
export const POLL_BUSY_MS = 2_000
export const POLL_TODAY_MS = 60_000

const QUOTE_STATUSES = new Set<string>(['live', 'delayed', 'closed', 'stale', 'prev_close', 'time_unknown', 'unavailable'])

// -- dates --------------------------------------------------------------------------------------

const WEEKDAYS = [t('周日'), t('周一'), t('周二'), t('周三'), t('周四'), t('周五'), t('周六')]

/** "2026-11-17 周二". */
export function dateLabel(date: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(date)
  if (!match) return date
  const day = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3]))).getUTCDay()
  return `${date} ${WEEKDAYS[day]}`
}

/** "11-17 08:45" or "08:45:12" when the time is on `day` (Beijing). */
export function timeLabel(iso: string | null | undefined, day: string | null, seconds = false): string {
  if (!iso) return ''
  const date = fmtDate(iso, { timeZone: DISPLAY_ZONE })
  if (date === UNAVAILABLE) return ''
  const time = fmtTime(iso, { timeZone: DISPLAY_ZONE, seconds })
  return day && date !== day ? `${date.slice(5)} ${fmtTime(iso, { timeZone: DISPLAY_ZONE, seconds: false })}` : time
}

/**
 * The date the demo should open on: the newest stored brief, when the page was opened without a date
 * and the current trading day has none. Elsewhere null (the page stays on the day it shows).
 */
export function demoJump(day: BriefDay | undefined, explicitDate: string | null): string | null {
  if (!day || explicitDate || day.mode !== 'demo' || !day.latest_date || day.latest_date === day.date) return null
  return KINDS.some((kind) => day.items[kind].brief) ? null : day.latest_date
}

/**
 * Ask again while something is being generated, while either brief has an automatic retry scheduled (its run
 * row's `next_attempt_at`: a failed post-market brief retried at 16:00 must replace the failure on an open
 * page), and now and then on the current day while a brief is still to come.
 */
export function pollInterval(day: BriefDay | undefined): number | false {
  if (!day) return false
  const items = KINDS.map((kind) => day.items[kind])
  if (items.some((item) => item.state === 'running' || (item.state === 'pending' && !isWaiting(item)))) return POLL_BUSY_MS
  if (items.some((item) => Boolean(item.run?.next_attempt_at) && item.run?.status !== 'ok')) return POLL_TODAY_MS
  if (day.date === day.current_trading_date && items.some((item) => item.state === 'scheduled' || item.state === 'due')) {
    return POLL_TODAY_MS
  }
  return false
}

/** Above the briefs of a day that has none: which is the newest. The brief of a day that is to come (the page an evening's notification
 * leads to) is not missing: what was seen for it so far stands below. */
export function newestText(day: BriefDay): string | null {
  if (!day.latest_date || day.latest_date === day.date || KINDS.some((kind) => day.items[kind].brief)) return null
  const dates = { date: day.date, latest: day.latest_date }
  return day.items.premarket.so_far ? t('{date} 的简报还没有生成，最近一期是 {latest}。', dates) : t('{date} 没有简报，最近一期是 {latest}。', dates)
}

/** The mark of a day whose mainland calendar is only the weekday fallback (it may be a holiday), else null. */
export function calendarMark(day: BriefDay | undefined, date: string | null | undefined): string | null {
  if (!day || !date) return null
  return day.calendar?.[date] === 'weekday_only' ? t('交易日历未核实（按工作日推算）') : null
}

// -- a column -----------------------------------------------------------------------------------

export type ColumnTone = 'neutral' | 'warn' | 'busy'

export interface ColumnState {
  /** The line under the column title: "08:45 生成" / "生成中" / "失败" ... */
  status: string
  tone: ColumnTone
  /** Why, in a sentence (the backend's reason), or null. */
  reason: string | null
  /** Show the stored brief below (a failed run keeps what it built). */
  showBrief: boolean
  /** 'run' for the first manual run of the day, 'rerun' after a failed or skipped one: offered only when the
   * backend's `can_run` says the run would be accepted. */
  action: 'run' | 'rerun' | null
  /** Why it cannot be run now (the backend's `run_refusal`), shown instead of the action. */
  actionBlocked: string | null
}

export function columnState(item: BriefItem, demo: boolean): ColumnState {
  const generated = item.brief ? timeLabel(item.brief.generated_at, item.trading_date, false) : ''
  const base = { reason: item.reason, showBrief: Boolean(item.brief), action: null, actionBlocked: null } as const
  const offer = (action: 'run' | 'rerun'): Pick<ColumnState, 'action' | 'actionBlocked'> => {
    if (demo) return { action: null, actionBlocked: null }
    return item.can_run ? { action, actionBlocked: null } : { action: null, actionBlocked: item.run_refusal }
  }
  switch (item.state) {
    case 'ok':
      return { ...base, status: generated ? t('{time} 生成', { time: generated }) : t('已生成'), tone: 'neutral', reason: null }
    case 'demo':
      return { ...base, status: item.brief ? t('演示数据 · {time} 生成', { time: generated }) : t('演示数据'), tone: 'neutral' }
    case 'running':
      return { ...base, status: t('生成中'), tone: 'busy', reason: null }
    case 'pending':
      if (isWaiting(item)) return { ...base, status: generated ? t('{time} 生成', { time: generated }) : t('等待生成'), tone: 'neutral' }
      return { ...base, status: t('等待生成'), tone: 'busy', reason: null }
    case 'failed':
      return { ...base, status: t('失败'), tone: 'warn', ...offer('rerun') }
    case 'skipped':
    case 'unavailable':
      return { ...base, status: item.state_text, tone: 'neutral', ...offer('rerun') }
    case 'scheduled':
      return { ...base, status: t('尚未生成 · {time} 自动生成', { time: item.time }), tone: 'neutral', reason: null }
    case 'due':
      return { ...base, status: t('尚未生成'), tone: 'neutral', ...offer('run') }
    case 'disabled':
      return { ...base, status: t('已关闭'), tone: 'neutral' }
    default:
      return { ...base, status: item.state_text, tone: 'neutral' }
  }
}

/** Amber summary of what is not known or not verified in a brief, or null when nothing is. */
export function qualityNote(brief: Brief): string | null {
  return brief.quality.level === 'complete' ? null : brief.quality.text
}

// -- a fact -------------------------------------------------------------------------------------

export interface FactValue extends Shown {
  /** Red up / green down for signed facts; null otherwise. */
  tone: PnlDirection | null
  missing: boolean
}

const MONEY = new Set(['CNY', 'HKD', 'USD'])

function unknown(fact: Fact): boolean {
  return fact.value === null || fact.value === undefined
}

const STOP = /^(?:止损|stop)$/ // zh-ok: the backend's word

/** `示例宽基（长期账户） 止损 54.00` → the holding's name and which level the row is about. */
function levelOf(fact: Fact): { subject: string; stop: boolean } | null {
  const match = fact.metric === 'distance_pct' ? /^(.*?) ?(止损|目标|stop|target) [\d.,]+$/.exec(fact.label) : null // zh-ok: the backend's words
  return match && { subject: match[1], stop: STOP.test(match[2]) }
}

/**
 * How far the price has to go to a level, as the plans and alerts pages write it: "-11.18%" down to a stop, "+8.55%"
 * up to a target (the backend gives both as positive), and in words once it is there.
 */
function levelDistance(fact: Fact, ratio: string): Shown | null {
  const level = levelOf(fact)
  if (!level) return null
  if (decSign(ratio) !== 1) return { text: level.stop ? t('已触及止损') : t('已达到目标') }
  return fmtRatio(level.stop ? decNeg(ratio) : ratio, { signed: true })
}

/**
 * The figure on the right of a row: money with every digit the backend gives, a percentage with two places
 * (its full value in `full`), a count as its number, 不可用 for null. Never a sentence: a zero review count is
 * "0" and its "没有到期的复查" goes on the detail line.
 */
export function factValue(fact: Fact): FactValue {
  if (fact.value === null || fact.value === undefined) return { text: UNAVAILABLE, tone: null, missing: true }
  const value = fact.value
  const signed = Boolean(fact.signed)
  const unit = fact.unit
  let shown: Shown
  const ratio = unit === 'pct' ? decShift(String(value), -2) : null
  if (ratio !== null) shown = levelDistance(fact, ratio) ?? fmtRatio(ratio, { signed })
  else if (unit && MONEY.has(unit)) shown = fmtLong(value, (v) => fmtMoney(v, unit, { signed, exact: true }))
  else shown = { text: String(value) }
  return { ...shown, tone: signed ? toneOf(String(value)) : null, missing: false }
}

/** What is left of a sentence begins like one: "since the close of 11-16" → "Since the close of 11-16". */
const sentence = (text: string) => (language() === 'en' ? text.charAt(0).toUpperCase() + text.slice(1) : text)

/** The count a sentence starts with: "3 项", "2 笔", "4 trades". */
const countStart = (value: string) => new RegExp(`^${value}(?: ?(?:项|条|笔|个)| [a-z]+)`) // zh-ok: the backend's words

/** All of a text in brackets, brackets inside it allowed: "（买入 1，卖出 1）", " (1 bought, 1 sold)". */
const IN_BRACKETS = /^（([^（）]*(?:（[^（）]*）[^（）]*)*)）$|^ \(([^()]*(?:\([^()]*\)[^()]*)*)\)$/

/**
 * A sentence without the value it starts with, which stands on the right of the same row: "3 项" is nothing more,
 * "2 笔（买入 1，卖出 1）" goes on as "买入 1，卖出 1", "+¥480.00（A股 12-22 收盘）" as "A股 12-22 收盘".
 */
function withoutValue(fact: Fact): string {
  const text = fact.text ?? ''
  const starts = fact.unit === 'count'
    ? [countStart(String(fact.value)).exec(text)?.[0]]
    : [factValue(fact).text, factValue(fact).full]
  const start = starts.find((part) => part && text.startsWith(part))
  // An index: "6,050.12 点 +0.50%（纽约 11-16 收盘价）" beside "+0.50%".
  if (!start) {
    if (!fact.signed || fact.unit !== 'pct') return text
    return text.replace(` ${factValue(fact).text}（`, '（').replace(` ${factValue(fact).text} (`, ' (')
  }
  const rest = text.slice(start.length)
  const inner = IN_BRACKETS.exec(rest)
  if (inner) return sentence(inner[1] ?? inner[2])
  // A digit or a unit goes on: the value was only the beginning of another figure.
  return /^(?:[\d%]|[.,](?! ))/.test(rest) ? text : sentence(rest.replace(/^[，；：,;:\s]+/, ''))
}

/**
 * The line under the label: the backend's sentence, without what the value or the sub-rows already say (the
 * value itself, a deviation's message repeated in its trade row, a list of names repeated as rows). For a null
 * value it is the reason (without the leading 不可用, which the value says).
 */
export function factDetail(fact: Fact): string | null {
  if (unknown(fact)) {
    const reason = fact.text.replace(/^(?:不可用：|Unavailable: )/, '') // zh-ok: the backend's words
    return (reason === fact.text ? reason : sentence(reason)) || null
  }
  const rows = (fact.items ?? []).map((item) => itemText(item).text)
  const names = (fact.text ?? '').split(language() === 'en' ? /、|, / : '、') // zh-ok: the backend's separator
  if (fact.text && rows.length > 0 && names.every((part) => rows.some((row) => row.includes(part)))) {
    return null
  }
  return withoutValue(fact) || null
}

/**
 * A detail of several lines (an alert's text): the first line, the note in brackets that ends the last one (whether
 * the alert was read, whether it still holds), and the lines between, which the page keeps behind 展开.
 */
export function detailParts(detail: string): { first: string; note: string | null; more: string | null } {
  const lines = detail.split('\n').map((line) => line.trim()).filter(Boolean)
  if (lines.length < 2) return { first: detail.trim(), note: null, more: null }
  const last = lines[lines.length - 1]
  const note = /（([^（）]*)）$/.exec(last) ?? (language() === 'en' ? / \(([^()]*)\)$/.exec(last) : null)
  if (note) lines[lines.length - 1] = last.slice(0, note.index)
  return { first: lines[0], note: note ? sentence(note[1]) : null, more: lines.slice(1).filter(Boolean).join('\n') || null }
}

/**
 * The amber marks of a value that is not a verified figure, each on its own: the quote's state when it is
 * not a fresh or verified closing price, 估算 whenever the value is estimated (a live price converted at a
 * stale rate included), 盘中价 when it comes from a session still trading; 未查询 for a source not asked.
 */
export function factChips(fact: Fact, day: string | null): Chip[] {
  const status = fact.status
  if (!status) return []
  if (unknown(fact)) {
    return status.code === 'not_queried' ? [{ label: t('未查询'), tone: 'warn', title: status.reason ?? t('没有查询这个数据源') }] : []
  }
  const chips: Chip[] = []
  const quoteChip = QUOTE_STATUSES.has(status.code) && status.code !== 'live' && (status.code !== 'closed' || status.estimated)
  if (quoteChip) {
    const quote = {
      source: fact.source, quote_time: fact.as_of, fetched_at: null, status: status.code as QuoteStatus,
      reason: status.reason, session_date: null,
    }
    // Made in the middle of a day, a brief says so by itself (盘中价, below).
    const chip = statusChip(quote, day, status.estimated, status.reason, false)
    if (chip) chips.push(status.estimated ? { ...chip, tone: 'warn', title: status.reason ?? chip.title } : chip)
  }
  if (status.estimated) chips.push({ label: t('估算'), tone: 'warn', title: status.reason ?? t('基于未经核实的行情或汇率') })
  if (status.provisional) {
    chips.push({ label: t('盘中价'), tone: 'warn', title: status.reason ?? t('交易时段尚未结束：这是盘中价，不是收盘价，之后会变') })
  }
  return chips
}

/**
 * "东财 15:00" (quote facts), or the source alone when the time is the brief's own; a converted amount adds
 * the rate it used, with that rate's source and time: "模拟行情 05:00 · 汇率 USD 7.1 模拟行情 15:44".
 */
export function factMeta(fact: Fact, generatedAt: string | null, day: string | null): string {
  const source = sourceLabel(fact.source)
  const time = fact.as_of && fact.as_of !== generatedAt ? timeLabel(fact.as_of, day) : ''
  const own = [source, time].filter(Boolean).join(' ')
  if (!fact.fx || !fact.fx.rate) return own
  const rate = [t('汇率 {currency} {rate}', { currency: fact.fx.currency, rate: fact.fx.rate }), sourceLabel(fact.fx.source), fact.fx.as_of ? timeLabel(fact.fx.as_of, day) : '']
    .filter(Boolean).join(' ')
  return own ? `${own} · ${rate}` : rate
}

export function isWarning(fact: Fact): boolean {
  return fact.level === 'warning'
}

// -- links --------------------------------------------------------------------------------------

export interface Target {
  href: string
  label: string
}

/** Where a fact's (or sub-row's) reference leads, among the routes that exist; null for none. */
export function refTarget(ref: FactRef | null | undefined, routes: ReadonlySet<string>): Target | null {
  if (!ref) return null
  if (ref.plan_id != null && routes.has('/plans')) return { href: `/plans?plan=${ref.plan_id}`, label: t('查看计划 #{id}', { id: ref.plan_id }) }
  if ((ref.alert_event_id != null || ref.alert_rule_id != null) && routes.has('/alerts')) {
    return { href: '/alerts', label: t('查看提醒') }
  }
  if (ref.journal_id != null && routes.has('/notes')) {
    return { href: `/notes?note=${encodeURIComponent(ref.journal_id)}`, label: t('查看笔记') }
  }
  if (ref.ticker && routes.has('/stock')) return { href: stockHref(ref.ticker), label: t('查看走势和持仓') }
  return null
}

/** A sub-row's display: its text, or a headline (third-party text, shown as plain text and labelled). */
export function itemText(item: FactItem): { text: string; thirdParty: boolean; when: string | null } {
  if (item.title && typeof item.title.untrusted_text === 'string') {
    return { text: item.title.untrusted_text, thirdParty: true, when: item.published ?? null }
  }
  return { text: item.text ?? '', thirdParty: false, when: null }
}

// -- the digest ---------------------------------------------------------------------------------
//
// A brief of fourteen holdings has some forty facts. The page says first what needs attention, then what
// happened; what is zero and certain folds into one line, what is not known into another. Nothing is left out:
// every fact of the brief stands in exactly one of `sections`, `unavailable` and `quiet`.

export type SectionWeight = 'warning' | 'content' | 'unavailable' | 'zero'

/** Where one fact goes. A warning always stays in the open, also one whose value is not known. */
function foldOf(fact: Fact): 'shown' | 'unavailable' | 'zero' {
  if (isWarning(fact)) return 'shown'
  if (unknown(fact)) return 'unavailable'
  // Only a count that is certainly 0 is nothing to handle: 0 on an unverified price, or 0 yuan, is a figure.
  const certain = !fact.status || (!fact.status.estimated && !fact.status.provisional)
  return fact.unit === 'count' && certain && decSign(String(fact.value)) === 0 && !fact.items?.length ? 'zero' : 'shown'
}

/** What a section holds at its most important: a warning, something that happened, something unknown, only zeros. */
export function sectionWeight(section: BriefSection): SectionWeight {
  if (section.facts.some((fact) => isWarning(fact) || fact.items?.some((item) => item.level === 'warning'))) return 'warning'
  const folds = section.facts.map(foldOf)
  return folds.includes('shown') ? 'content' : folds.includes('unavailable') ? 'unavailable' : 'zero'
}

export interface DigestSection {
  section: BriefSection
  weight: 'warning' | 'content'
  /** The section's own count ("今日成交 2"): it stands beside the title instead of repeating it in a row. */
  lead: Fact | null
  facts: Fact[]
}

/** Facts of one section inside a folded line. */
export interface FoldedGroup {
  section: BriefSection
  /** The section's title when all of it is here, else the names of the facts. */
  label: string
  facts: Fact[]
}

export interface Folded {
  count: number
  groups: FoldedGroup[]
}

export interface DigestStat {
  label: string
  fact: Fact

  /** Coloured by its sign. */
  signed: boolean
  sub: string | null
  note: string | null
}

export interface BriefDigest {
  /** The strip: figures of facts that also stand below, with their source. */
  stats: DigestStat[]
  /** Warnings first, then the rest in the brief's order. */
  sections: DigestSection[]
  unavailable: Folded
  quiet: Folded
}

/** The counts that sum their section up. */
const LEADS = new Set([
  'trade_count', 'deviation_trade_count', 'recent_alert_count', 'alert_count', 'levels_reached_count', 'review_due_count', 'lesson_count',
])


function premarketStats(facts: Fact[]): DigestStat[] {
  const of = (metric: string) => facts.find((fact) => fact.metric === metric)
  const stats: DigestStat[] = []
  // Without a quote the overnight market is one of the unavailable facts, which the line under the strip counts.
  const overnight = facts.filter((fact) => fact.metric === 'index_change_pct' && !unknown(fact))
  const index = overnight.find((fact) => fact.ref?.ticker === 'IDX:SPX') ?? overnight[0]
  if (index) stats.push({ label: index.label, fact: index, signed: true, sub: null, note: null })
  let nearest: Fact | undefined
  for (const fact of facts) {
    if (unknown(fact) || !levelOf(fact)?.stop) continue
    if (!nearest || decCmp(String(fact.value), String(nearest.value)) === -1) nearest = fact
  }
  const bare = of('without_levels_count')
  if (nearest) stats.push({ label: t('距止损最近'), fact: nearest, signed: false, sub: null, note: levelOf(nearest)!.subject })
  else if (bare) stats.push({ label: t('未设止损或目标'), fact: bare, signed: false, sub: null, note: null })
  for (const [metric, label] of [['recent_alert_count', t('触发提醒')], ['review_due_count', t('到期复查')], ['pending_count', t('待确认方案')]]) {
    const fact = of(metric)
    if (fact && stats.length < 4) stats.push({ label, fact, signed: false, sub: null, note: null })
  }
  return stats
}

function postmarketStats(facts: Fact[]): DigestStat[] {
  const stats: DigestStat[] = []
  const add = (metric: string, label: string, more: (fact: Fact) => Partial<DigestStat> = () => ({})) => {
    const fact = facts.find((item) => item.metric === metric)
    if (fact) stats.push({ label, fact, signed: false, sub: null, note: null, ...more(fact) })
  }
  add('day_pnl_total', t('今日盈亏'), (fact) => {
    const pct = fact.figures?.day_pnl_pct
    const ratio = pct === undefined ? null : decShift(pct, -2)
    return { signed: true, sub: ratio === null ? null : fmtRatio(ratio, { signed: true }).text }
  })
  add('trade_count', tc('count', '成交'), (fact) => ({ note: decSign(String(fact.value)) === 1 ? factDetail(fact) : null }))
  add('alert_count', t('触发提醒'))
  add('levels_reached_count', t('越过止损或目标'), () => ({ note: t('计划和提醒里的') }))
  return stats
}

export function briefDigest(brief: Pick<Brief, 'kind' | 'sections'>): BriefDigest {
  const sections: DigestSection[] = []
  const unavailable: FoldedGroup[] = []
  const quiet: FoldedGroup[] = []
  for (const section of brief.sections) {
    const parts = { shown: [] as Fact[], unavailable: [] as Fact[], zero: [] as Fact[] }
    for (const fact of section.facts) parts[foldOf(fact)].push(fact)
    const fold = (facts: Fact[]): FoldedGroup => ({
      section, facts, label: facts.length === section.facts.length ? section.title : facts.map((fact) => fact.label).join(t('、')),
    })
    if (parts.unavailable.length) unavailable.push(fold(parts.unavailable))
    // A section without a single fact is listed too: it was looked at.
    if (parts.zero.length || !section.facts.length) quiet.push(fold(parts.zero))
    if (!parts.shown.length) continue
    const [first, ...rest] = parts.shown
    const lead = first === section.facts[0] && first.unit === 'count' && LEADS.has(first.metric ?? '') && !first.items?.length
    sections.push({
      section, weight: sectionWeight(section) === 'warning' ? 'warning' : 'content', lead: lead ? first : null, facts: lead ? rest : parts.shown,
    })
  }
  const count = (groups: FoldedGroup[]) => groups.reduce((sum, group) => sum + group.facts.length, 0)
  const facts = brief.sections.flatMap((section) => section.facts)
  return {
    stats: brief.kind === 'premarket' ? premarketStats(facts) : postmarketStats(facts),
    sections: [...sections.filter((part) => part.weight === 'warning'), ...sections.filter((part) => part.weight !== 'warning')],
    unavailable: { count: count(unavailable), groups: unavailable },
    quiet: { count: count(quiet), groups: quiet },
  }
}

/** The source line all of `facts` share, said once beside the title; null when they differ. */
export function commonMeta(facts: Fact[], generatedAt: string | null, day: string | null): string | null {
  const metas = new Set(facts.map((fact) => factMeta(fact, generatedAt, day)))
  const [only] = metas
  return metas.size === 1 && only ? only : null
}

/** What the header still has to say about a brief's quality: not the count the unavailable line shows anyway. */
export function headerQuality(brief: Brief, digest: BriefDigest): string | null {
  const said = `${digest.unavailable.count} 项不可用` // zh-ok: compared with the backend's words
  if (language() === 'en') return englishQuality(brief, digest)
  return qualityNote(brief)?.split('；').filter((part) => part !== said).join('；') || null // zh-ok: the same
}

/** The same from the numbers, so that a brief stored in Chinese has it in English too. */
function englishQuality({ quality }: Brief, digest: BriefDigest): string | null {
  if (quality.level === 'complete') return null
  const counts: [number | undefined, string][] = [
    [quality.unavailable === digest.unavailable.count ? 0 : quality.unavailable, t('{count} 项不可用', { count: quality.unavailable })],
    [quality.estimated, t('{count} 项为估算', { count: quality.estimated })],
    [quality.provisional, t('{count} 项为盘中价（非收盘价）', { count: quality.provisional })],
  ]
  return counts.filter(([count]) => count).map(([, text]) => text).join(t('；')) || null
}

/** Notices that say how dates are kept go behind 口径; what did not happen, or may not hold, stays in the open. */
export function noticesOf(brief: Pick<Brief, 'notices'>): { shown: Brief['notices']; method: Brief['notices'] } {
  const method = (notice: Brief['notices'][number]) => notice.kind === 'exchange_local_dates'
  return { shown: brief.notices.filter((notice) => !method(notice)), method: brief.notices.filter(method) }
}

// -- parts of a section --------------------------------------------------------------------------

/** `示例宽基（长期账户）` with its account → the name alone. */
function nameOnly(label: string, account: string | undefined): string {
  const tails = !account ? [] : language() === 'en' ? [`（${account}）`, ` (${account})`] : [`（${account}）`]
  const tail = tails.find((text) => label.endsWith(text))
  return tail ? label.slice(0, -tail.length) : label
}

export interface PnlRow {
  fact: Fact
  name: string
  account: string | null
  value: FactValue
  /** The amount in the trade currency, for a row that was converted. */
  native: string | null
  /** 估算, 盘中价 and the like, with the reason. */
  marks: Chip[]
  /** Length of the bar; geometry only. */
  size: number | null
  href: string | null
}

/** The rows of 今日贡献, the largest first whatever its sign: what made the day. */
export function pnlRows(facts: Fact[], day: string | null, routes: ReadonlySet<string>): PnlRow[] {
  const size = (fact: Fact) => (unknown(fact) ? null : Number(fact.value)) // exact-ok: bar length and order only
  return facts.filter((fact) => fact.metric === 'day_pnl_cny')
    .map((fact) => ({
      fact,
      name: nameOnly(fact.label, fact.ref?.account),
      account: fact.ref?.account ?? null,
      value: factValue(fact),
      native: fact.fx && fact.figures?.day_pnl !== undefined ? fmtAmount(fact.figures.day_pnl, fact.fx.currency, { signed: true }).text : null,
      marks: factChips(fact, day).filter((chip) => chip.tone === 'warn'),
      size: size(fact),
      href: refTarget(fact.ref, routes)?.href ?? null,
    }))
    .sort((a, b) => Math.abs(b.size ?? 0) - Math.abs(a.size ?? 0))
}

export interface BareGroup {
  /** The account, or null for holdings and watched stocks named without one. */
  account: string | null
  items: { name: string; ticker: string; href: string }[]
}

/** The holdings of 未设止损或目标 by account, each with the address that starts its plan. */
export function withoutLevels(fact: Fact): BareGroup[] {
  const groups = new Map<string | null, BareGroup>()
  for (const item of fact.items ?? []) {
    const ticker = item.ref?.ticker
    if (!ticker) continue
    const account = item.ref?.account ?? null
    const name = nameOnly(nameOnly(item.text ?? ticker, ticker), account ?? undefined)
    const group = groups.get(account) ?? { account, items: [] }
    group.items.push({ name, ticker, href: newPlanHref(ticker, account) })
    groups.set(account, group)
  }
  return [...groups.values()]
}
