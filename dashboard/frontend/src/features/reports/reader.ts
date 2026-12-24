// One report on its page: its sections and their ids, the contents list, the neighbours, the outside addresses it
// may link to, and the price since. Pure TypeScript; node tests load it.
import { newestFirst, plainLine } from './library.ts'
import type { ReportDetail, ReportItem, ReportQuote } from './types'

export interface ReaderSection {
  /** `s-<step_id>`: the anchor. */
  id: string
  title: string
  /** Markdown without a heading that only repeats the section's title. */
  body: string
}

const HEADING = /^ {0,3}(#{1,6})[ \t]+(.*?)[ \t]*#*[ \t]*$/

/** A section's text without its leading H1, or a leading heading of any level with the section's own title. */
export function sectionBody(content: string, title: string): string {
  const text = content.replace(/^\uFEFF/, '').replace(/^\s*\n/, '')
  const end = text.indexOf('\n')
  const first = HEADING.exec(end < 0 ? text : text.slice(0, end))
  if (!first || (first[1].length > 1 && plainLine(first[2]) !== title.trim())) return text.trim()
  return end < 0 ? '' : text.slice(end + 1).trim()
}

/** The report's sections in order. One without text stays, so a gap in the report shows. */
export function readerSections(item: Pick<ReportItem, 'sections_json'>): ReaderSection[] {
  const used = new Set<string>()
  return (item.sections_json ?? []).map((section, index) => {
    const base = `s-${section.step_id.replace(/[^A-Za-z0-9_-]+/g, '-') || index + 1}`
    const id = used.has(base) ? `${base}-${index + 1}` : base
    used.add(id)
    return { id, title: section.title, body: sectionBody(section.content, section.title) }
  })
}

/** The text of a report without sections: everything after its title. */
export function wholeText(detail: Pick<ReportDetail, 'markdown' | 'title'>): string {
  return sectionBody(detail.markdown, detail.title)
}

// ---------------------------------------------------------------------------------------------
// Contents

export interface SubHeading {
  id: string
  text: string
  /** 3 for the section's largest headings, 4 and 5 under them. */
  level: number
}

/**
 * The sub-headings the contents list shows for the section being read: its largest ones, or all of them when
 * there is only one of those.
 */
export function listedHeadings(headings: SubHeading[]): SubHeading[] {
  const top = headings.filter((heading) => heading.level === 3)
  return top.length > 1 ? top : headings
}

/** Which of the sections (their tops in pixels, in order) is being read at `line`: the last one that began. */
export function currentIndex(tops: number[], line: number): number {
  let current = 0
  tops.forEach((top, index) => { if (top <= line) current = index })
  return current
}

// ---------------------------------------------------------------------------------------------
// The company's other reports

export interface Neighbours {
  /** Every report about the company, newest first, this one included. */
  all: ReportItem[]
  /** The next older and the next newer one. */
  older: ReportItem | null
  newer: ReportItem | null
}

/** From the list this session has read; null when it has none with this report in it. */
export function neighbours(items: ReportItem[] | undefined, id: string): Neighbours | null {
  const own = items?.find((item) => item.report_id === id)
  if (!items || !own) return null
  const all = newestFirst(items.filter((item) => item.symbol === own.symbol))
  const at = all.indexOf(own)
  return { all, older: all[at + 1] ?? null, newer: all[at - 1] ?? null }
}

// ---------------------------------------------------------------------------------------------
// Sources

export interface SourceLink {
  href: string
  host: string
  /** The rest of the address, readable; empty for a bare host. */
  path: string
}

/** The addresses a report names, each once; only http and https become links. */
export function sourceLinks(urls: string[] | undefined): SourceLink[] {
  const seen = new Set<string>()
  return (urls ?? []).flatMap((raw) => {
    try {
      const url = new URL(raw.trim())
      if (!/^https?:$/.test(url.protocol) || !url.hostname || url.username || url.password || seen.has(url.href)) return []
      seen.add(url.href)
      let path = `${url.pathname}${url.search}`
      try { path = decodeURI(path) } catch { /* shown as it is written */ }
      return [{ href: url.href, host: url.hostname.replace(/^www\./, ''), path: path === '/' ? '' : path }]
    } catch {
      return []
    }
  })
}

/** Whether the report came with any figure of a quote. */
export function hasQuote(quote: ReportQuote | undefined): quote is ReportQuote {
  return Boolean(quote) && Object.entries(quote!).some(([key, value]) => key !== 'timestamp' && typeof value === 'number')
}

// ---------------------------------------------------------------------------------------------
// The price since

export interface DayClose {
  date: string
  close: number
}

/** A daily bar as the route sends it: a day may have no close. */
export interface DayBar {
  date: string
  close: number | null
}

export interface PriceSince {
  from: DayClose
  to: DayClose
  /** A ratio (0.05 is 5%) as a decimal string, for lib/format.ts. */
  change: string
}

/** Daily bars to ask for, to reach back over `day`; null when the route does not go back that far. */
export function barsNeeded(day: string, today: string, most = 250): number | null {
  const calendar = (Date.parse(`${today}T00:00:00Z`) - Date.parse(`${day}T00:00:00Z`)) / 86_400_000
  if (!(calendar >= 0)) return null
  // Five sessions a week, and some to spare for a report written on a day without one.
  const sessions = Math.ceil((calendar * 5) / 7) + 10 // exact-ok: a number of bars to ask for
  // Holidays take about 15 sessions a year, so a little over the limit may still reach.
  return sessions > most + 20 ? null : Math.max(5, Math.min(most, sessions))
}

/**
 * From the last close on or before the report's day to the newest one, both from one adjusted series, so a
 * dividend or a split in between is not a loss. Null when the bars begin after that day or nothing came after it.
 */
export function priceSince(all: DayBar[], day: string): PriceSince | null {
  const bars = all.filter((bar): bar is DayClose => bar.close !== null && bar.close > 0)
  const from = bars.filter((bar) => bar.date <= day).at(-1)
  const to = bars.at(-1)
  if (!from || !to || to.date <= from.date) return null
  // exact-ok: market prices for one displayed percentage, not ledger money
  return { from, to, change: (to.close / from.close - 1).toFixed(8) }
}
