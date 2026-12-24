// The report library: what a list row says about a report, which reports the filters keep, and what the page may
// claim before the whole list has arrived. Pure TypeScript; node tests load it.
import { codeOf, inferInstrument, sameTicker } from '../../lib/instrument.ts'
import type { ReportItem } from './types'
import { t } from '../../lib/i18n.ts'

// ---------------------------------------------------------------------------------------------
// One report

/** The report's day, from the end of its title. Null when the title has none: `created_at` is not that day. */
export function reportDay(title: string): string | null {
  const day = /(\d{4}-\d{2}-\d{2})\s*$/.exec(title)?.[1]
  // A date that does not exist (2026-02-30) reads back as another one.
  return day && !Number.isNaN(Date.parse(`${day}T00:00:00Z`)) && new Date(`${day}T00:00:00Z`).toISOString().startsWith(day) ? day : null
}

/** One line of Markdown as plain words: no list mark, no emphasis, a link's text only. */
export function plainLine(line: string): string {
  return line
    .replace(/^\s*(?:[-*+]|\d+[.)、]|>|#{1,6})\s+/, '') // zh-ok: a list mark of the report
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/\*\*|__|`|~~/g, '')
    .replace(/\s+/g, ' ')
    .trim()
}

/** What the report service writes where it could not make a summary: "本次研究已完成，但摘要生成不足，请直接阅读全文。" */
const NO_SUMMARY = /^本次研究已完成.*(?:摘要|全文)/ // zh-ok: the report's own words

/** The summary without the service's stand-in for one; empty when nothing else is there. */
export const realSummary = (summary: string | null): string =>
  (summary ?? '').split('\n').filter((line) => !NO_SUMMARY.test(plainLine(line))).join('\n').trim()

/** The first line of the summary that says something; empty when there is none. */
export function summaryLine(summary: string | null): string {
  return realSummary(summary).split('\n').map(plainLine).find(Boolean) ?? ''
}

/** Headings, tables, rules, pictures: lines that are no sentence. */
const NO_SENTENCE = /^\s*(?:#{1,6}\s|\||!\[|[-*_=]{3,}\s*$)/

/** The first sentence of a text in Markdown, as plain words; empty when it has none. */
export function firstSentence(content: string): string {
  let code = false
  for (const line of content.split('\n')) {
    if (/^\s*(?:```|~~~)/.test(line)) code = !code
    else if (!code && !NO_SENTENCE.test(line)) {
      // "核心结论：" only announces what follows; "一、公司概况" is a heading without its mark.
      const sentence = /^(.{5,}?[。！？])/.exec(plainLine(line))?.[1] // zh-ok: where a sentence of the report ends
      if (sentence) return sentence
    }
  }
  return ''
}

export interface Gist {
  text: string
  /** The section it was taken from; null for the summary itself. */
  section: string | null
}

/** What a list says about a report: the first line of its summary, else the first sentence of its first section. Null when neither has any. */
export function gistOf(item: Pick<ReportItem, 'summary' | 'sections_json'>): Gist | null {
  const line = summaryLine(item.summary)
  if (line) return { text: line, section: null }
  const [first] = item.sections_json ?? []
  const text = first ? firstSentence(first.content) : ''
  return text ? { text, section: first.title } : null
}

/** How many rows of the library stand open at first, and how many more each time. */
export const FIRST_ROWS = 30

/** What the report had to do without. Null: it was not recorded, which is not the same as nothing missing. */
export function missingItems(item: Pick<ReportItem, 'metadata_json'>): string[] | null {
  return item.metadata_json?.coverage?.missing_items ?? null
}

const FEISHU_HOSTS = ['feishu.cn', 'larksuite.com']

/** The Feishu document's address when it is one: https, on Feishu's own hosts. Anything else is not offered. */
export function feishuHref(url: string | null | undefined): string | null {
  if (!url) return null
  try {
    const { protocol, hostname, username, password, port, href } = new URL(url)
    const known = FEISHU_HOSTS.some((host) => hostname === host || hostname.endsWith(`.${host}`))
    return protocol === 'https:' && known && !username && !password && !port ? href : null
  } catch {
    return null
  }
}

const PUBLISH: Record<string, string> = { published: t('已发布'), publishing: t('发布中'), failed: t('发布失败'), not_published: t('未发布') }

/** Where the Feishu copy stands, in words. */
export function feishuState(item: Pick<ReportItem, 'publish_status'>): string {
  return PUBLISH[item.publish_status ?? 'not_published'] ?? t('未发布')
}

/**
 * The listing a report is about. Reports carry a bare code; `known` are tickers the ledger uses (a US symbol's
 * exchange, a code no rule can place). Null when the code cannot be placed: then the name is not a link.
 */
export function reportTicker(symbol: string, known: string[] = []): string | null {
  const inferred = inferInstrument(symbol, known)
  if (inferred?.supported && inferred.ticker) return inferred.ticker
  const code = symbol.trim().toUpperCase()
  // An index is never what a company report is about, even with the same digits.
  return known.find((ticker) => !ticker.startsWith('IDX:') && codeOf(ticker).toUpperCase() === code) ?? null
}

/** Newest first by the report's own day; without one, last. Reports of one day keep the backend's order. */
export function newestFirst(items: ReportItem[]): ReportItem[] {
  const day = new Map(items.map((item) => [item, reportDay(item.title) ?? '']))
  return [...items].sort((a, b) => (day.get(b)! > day.get(a)! ? 1 : day.get(b)! < day.get(a)! ? -1 : 0))
}

/** The reports about one listing, newest first. */
export function reportsOf(items: ReportItem[], ticker: string): ReportItem[] {
  return newestFirst(items.filter((item) => sameTicker(reportTicker(item.symbol, [ticker]), ticker)))
}

// ---------------------------------------------------------------------------------------------
// Filters (they live in the address)

export type Period = '30' | '90' | 'all'
export type Order = 'time' | 'company'

export interface Filters {
  q: string
  industry: string
  period: Period
  held: boolean
  order: Order
}

export const NO_FILTERS: Filters = { q: '', industry: '', period: 'all', held: false, order: 'time' }

export function readFilters(params: URLSearchParams): Filters {
  const period = params.get('period')
  return {
    q: params.get('q') ?? '',
    industry: params.get('industry') ?? '',
    period: period === '30' || period === '90' ? period : 'all',
    held: params.get('held') === '1',
    order: params.get('by') === 'company' ? 'company' : 'time',
  }
}

/** The address of the filters; what is at its default is left out. */
export function writeFilters(filters: Filters): URLSearchParams {
  const params = new URLSearchParams()
  if (filters.q.trim()) params.set('q', filters.q.trim())
  if (filters.industry) params.set('industry', filters.industry)
  if (filters.period !== 'all') params.set('period', filters.period)
  if (filters.held) params.set('held', '1')
  if (filters.order === 'company') params.set('by', 'company')
  return params
}

/** Something narrows the list (the order does not). */
export const narrowed = (filters: Filters): boolean =>
  Boolean(filters.q.trim() || filters.industry || filters.period !== 'all' || filters.held)

/** The day `days` calendar days before `today`. */
export function daysBefore(today: string, days: number): string {
  return new Date(Date.parse(`${today}T00:00:00Z`) - days * 86_400_000).toISOString().slice(0, 10)
}

export interface Hit {
  /** The section whose text holds the words. */
  section: string
  before: string
  match: string
  after: string
}

export interface FoundReport {
  item: ReportItem
  /** Set when the words are only in a section's text. */
  hit: Hit | null
}

interface Indexed {
  head: string
  sections: { title: string; text: string; lower: string }[]
}

// Every keystroke searches a few megabytes: lower-case and strip each report once.
const INDEX = new WeakMap<ReportItem, Indexed>()

function indexOf(item: ReportItem): Indexed {
  let entry = INDEX.get(item)
  if (!entry) {
    entry = {
      head: [item.company_name, item.symbol, item.industry_name, item.title, realSummary(item.summary)].filter(Boolean).join('\n').toLowerCase(),
      sections: (item.sections_json ?? []).map((section) => {
        const text = section.content.split('\n').map(plainLine).filter(Boolean).join(' ')
        return { title: section.title, text, lower: text.toLowerCase() }
      }),
    }
    INDEX.set(item, entry)
  }
  return entry
}

/** Characters around a hit: enough to judge it, short enough for two lines. */
const BEFORE = 16
const AFTER = 44

function search(item: ReportItem, words: string[]): FoundReport | null {
  const { head, sections } = indexOf(item)
  const left = words.filter((word) => !head.includes(word))
  if (left.length === 0) return { item, hit: null }
  // What the head does not have must stand together in one section, or the section named would not explain the hit.
  const section = sections.find(({ lower }) => left.every((word) => lower.includes(word)))
  if (!section) return null
  const at = section.lower.indexOf(left[0])
  const start = Math.max(0, at - BEFORE)
  const end = at + left[0].length
  return {
    item,
    hit: {
      section: section.title,
      before: `${start > 0 ? '…' : ''}${section.text.slice(start, at)}`,
      match: section.text.slice(at, end),
      after: `${section.text.slice(end, end + AFTER)}${end + AFTER < section.text.length ? '…' : ''}`,
    },
  }
}

export interface Scope {
  /** Today, `YYYY-MM-DD`. */
  today: string
  /** The tickers held; null when the holdings are not known, and then `held` filters nothing. */
  held: string[] | null
}

/**
 * The reports the filters keep, newest first; with words, those that have them in the company, code, industry,
 * title or summary come before those that have them in a section's text only.
 */
export function filterReports(items: ReportItem[], filters: Filters, { today, held }: Scope): FoundReport[] {
  const words = filters.q.toLowerCase().split(/\s+/).filter(Boolean)
  const from = filters.period === 'all' ? null : daysBefore(today, filters.period === '30' ? 30 : 90)
  const kept = newestFirst(items).filter((item) => {
    if (filters.industry && item.industry_name !== filters.industry) return false
    // A report without a day of its own cannot be placed in a period.
    if (from !== null && (reportDay(item.title) ?? '') < from) return false
    if (filters.held && held) {
      const ticker = reportTicker(item.symbol, held)
      if (!held.some((other) => sameTicker(other, ticker))) return false
    }
    return true
  })
  if (words.length === 0) return kept.map((item) => ({ item, hit: null }))
  const found = kept.map((item) => search(item, words)).filter((entry): entry is FoundReport => entry !== null)
  return [...found.filter((entry) => !entry.hit), ...found.filter((entry) => entry.hit)]
}

/** The industries in the list, the most frequent first. */
export function industriesOf(items: ReportItem[]): { name: string; count: number }[] {
  const counts = new Map<string, number>()
  for (const { industry_name: name } of items) if (name) counts.set(name, (counts.get(name) ?? 0) + 1)
  return [...counts].map(([name, count]) => ({ name, count })).sort((a, b) => b.count - a.count || a.name.localeCompare(b.name, 'zh-CN'))
}

export const companyCount = (items: ReportItem[]): number => new Set(items.map((item) => item.symbol)).size

export interface CompanyReports {
  symbol: string
  /** The name in the latest report. */
  name: string
  latest: FoundReport
  /** The others, newest first. */
  earlier: FoundReport[]
}

/** One entry per company, in the order its first report has in `found`; inside it, newest first. */
export function byCompany(found: FoundReport[]): CompanyReports[] {
  const groups = new Map<string, FoundReport[]>()
  for (const entry of found) {
    // A report without a code is grouped by its company's name.
    const key = entry.item.symbol || entry.item.company_name
    groups.set(key, [...(groups.get(key) ?? []), entry])
  }
  return [...groups].map(([symbol, entries]) => {
    const order = newestFirst(entries.map((entry) => entry.item))
    const sorted = order.map((item) => entries.find((entry) => entry.item === item)!)
    return { symbol, name: sorted[0].item.company_name, latest: sorted[0], earlier: sorted.slice(1) }
  })
}

// ---------------------------------------------------------------------------------------------
// The two requests

export interface LibraryState {
  /** What there is to show; undefined before the first answer. */
  items: ReportItem[] | undefined
  /** Every report the route gives is in `items`. */
  complete: boolean
  /** The rest is on its way. */
  loadingRest: boolean
  /** The rest could not be read; `items` is the first page only. */
  restFailed: boolean
  /** The route gave as many as it ever does: older reports may exist. */
  capped: boolean
}

export function libraryState(
  first: { data?: ReportItem[] }, full: { data?: ReportItem[]; isError: boolean; isFetching: boolean }, sizes: { first: number; max: number },
): LibraryState {
  if (full.data) return { items: full.data, complete: true, loadingRest: false, restFailed: false, capped: full.data.length >= sizes.max }
  const items = first.data
  // Fewer than were asked for: that is all there are, and the second request is not needed.
  const complete = items !== undefined && items.length < sizes.first
  return {
    items, complete, capped: false,
    loadingRest: items !== undefined && !complete && (full.isFetching || !full.isError),
    restFailed: items !== undefined && !complete && full.isError && !full.isFetching,
  }
}

/** The line over the list: how much of it there is, and what the filters cover. */
export function libraryLine(state: LibraryState, shown: number, filtering: boolean): string {
  const items = state.items ?? []
  if (!state.complete) return filtering ? t('已读到的 {count} 份里筛出 {shown} 份', { count: items.length, shown }) : t('先显示最近 {count} 份', { count: items.length })
  const total = t('共 {count} 份 · {companies} 家公司', { count: items.length, companies: companyCount(items) })
  return filtering ? t('筛出 {shown} 份，{total}', { shown, total }) : total
}
