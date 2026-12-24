// What the extension answers, made to fit features/reports/types.ts when it is read. Its rows are written by another
// program and its texts by a model: a field of another type, or JSON kept as text, must not take the whole list
// down. A field that cannot be used reads as missing; a row without an id is left out. Pure TypeScript for node tests.
import { t } from '../../lib/i18n.ts'
import type { ReportDetail, ReportItem, ReportMetadata, ReportPeer, ReportQuote, ReportSection } from './types.ts'

type Fields = Record<string, unknown>

/** The value itself, or what the JSON in a text holds. */
function parsed(value: unknown): unknown {
  if (typeof value !== 'string') return value
  try {
    return JSON.parse(value)
  } catch {
    return null
  }
}

const fields = (value: unknown): Fields | null => {
  const held = parsed(value)
  return held !== null && typeof held === 'object' && !Array.isArray(held) ? held as Fields : null
}
const list = (value: unknown): unknown[] => {
  const held = parsed(value)
  return Array.isArray(held) ? held : []
}
const text = (value: unknown): string => (typeof value === 'string' ? value : typeof value === 'number' ? String(value) : '')
const textOrNull = (value: unknown): string | null => text(value) || null
const texts = (value: unknown): string[] => list(value).map(text).filter(Boolean)
const number = (value: unknown): number | null => (typeof value === 'number' && Number.isFinite(value) ? value : null)

function section(value: unknown): ReportSection | null {
  const row = fields(value)
  return row && { step_id: text(row.step_id), title: text(row.title), content: text(row.content) }
}

function peer(value: unknown): ReportPeer | null {
  const row = fields(value)
  if (!row || !(text(row.symbol) || text(row.name))) return null
  return { symbol: text(row.symbol), name: text(row.name), price: number(row.price), change_pct: number(row.change_pct), pe: number(row.pe), turnover: number(row.turnover) }
}

const QUOTE = ['price', 'change_pct', 'open', 'high', 'low', 'prev_close', 'volume', 'amount', 'turnover', 'pe'] as const

function quote(value: unknown): ReportQuote | undefined {
  const row = fields(value)
  if (!row) return undefined
  const known: ReportQuote = Object.fromEntries(QUOTE.filter((key) => number(row[key]) !== null).map((key) => [key, number(row[key])]))
  return text(row.timestamp) ? { ...known, timestamp: text(row.timestamp) } : known
}

/** What was missing: a list, or the one sentence an older report has there. Undefined when it was not recorded. */
function items(value: unknown): string[] | undefined {
  if (value === null || value === undefined) return undefined
  if (Array.isArray(parsed(value))) return texts(value)
  return text(value).trim() ? [text(value).trim()] : undefined
}

function metadata(value: unknown): ReportMetadata | null {
  const row = fields(value)
  if (!row) return null
  const coverage = fields(row.coverage)
  const counts = fields(row.news_counts)
  return {
    quote: quote(row.quote),
    news_counts: counts ? { company: number(counts.company) ?? undefined, industry: number(counts.industry) ?? undefined } : undefined,
    evidence_urls: row.evidence_urls === null || row.evidence_urls === undefined ? undefined : texts(row.evidence_urls),
    coverage: coverage ? {
      used_items: items(coverage.used_items), missing_items: items(coverage.missing_items), evidence_url_count: number(coverage.evidence_url_count) ?? undefined,
    } : undefined,
  }
}

/** One row of the list; null when it has no id to open it by. */
export function cleanReport(value: unknown): ReportItem | null {
  const row = fields(value)
  const id = row && text(row.report_id)
  if (!row || !id) return null
  const symbol = text(row.symbol)
  return {
    report_id: id,
    industry_name: textOrNull(row.industry_name),
    symbol,
    company_name: text(row.company_name) || symbol || t('未写明公司'),
    title: text(row.title),
    summary: textOrNull(row.summary),
    sections_json: list(row.sections_json).map(section).filter((item): item is ReportSection => item !== null),
    charts_json: { peer_quotes: list(fields(row.charts_json)?.peer_quotes).map(peer).filter((item): item is ReportPeer => item !== null) },
    metadata_json: metadata(row.metadata_json),
    publish_status: textOrNull(row.publish_status),
    feishu_doc_url: textOrNull(row.feishu_doc_url),
    created_at: text(row.created_at),
  }
}

/** The rows of a list answer that can be used. An answer without a list is an error, not an empty library. */
export function cleanReports(items: unknown): ReportItem[] {
  if (!Array.isArray(items)) throw new Error('no list of reports')
  return items.map(cleanReport).filter((item): item is ReportItem => item !== null)
}

/** The one report asked for by `id`. */
export function cleanDetail(value: unknown, id: string): ReportDetail {
  const row = fields(value)
  const item = row && cleanReport({ ...row, report_id: text(row.report_id) || id })
  if (!item) throw new Error('no report')
  return { ...item, markdown: text(row.markdown) }
}
