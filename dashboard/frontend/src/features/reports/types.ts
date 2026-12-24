// The company reports of the optional reports extension: `GET /api/research/reports?limit=N` and
// `GET /api/research/reports/{id}`. The routes exist only when the extension is installed
// (`useFeature('research_reports')`), and take no other parameter.
//
// Only the fields the pages show are typed here. The answers carry more (file paths, run ids, raw errors):
// never show or log those. Texts were written by a model from outside sources: render them through
// components/SafeMarkdown.tsx only. The figures are numbers, not decimal strings, and never ledger money.
// One fictional answer of each route is in tests/fixtures/reports.json.

/** One of the report's eight sections. */
export interface ReportSection {
  step_id: string
  title: string
  /** Markdown; may start with its own heading. */
  content: string
}

export interface ReportPeer {
  symbol: string
  name: string
  price: number | null
  change_pct: number | null
  pe: number | null
  turnover: number | null
}

/** The quote when the report was written; `{}` when there was none. */
export interface ReportQuote {
  price?: number | null
  change_pct?: number | null
  open?: number | null
  high?: number | null
  low?: number | null
  prev_close?: number | null
  volume?: number | null
  amount?: number | null
  turnover?: number | null
  pe?: number | null
  timestamp?: string | null
}

export interface ReportMetadata {
  quote?: ReportQuote
  news_counts?: { company?: number; industry?: number }
  evidence_urls?: string[]
  /** Absent in older reports: 资料覆盖未记录. */
  coverage?: {
    used_items?: string[]
    missing_items?: string[]
    evidence_url_count?: number
  }
}

export interface ReportItem {
  report_id: string
  industry_name: string | null
  /** The bare code, without an exchange. */
  symbol: string
  company_name: string
  /** Ends with the report's day; `created_at` is a clock time without a zone: do not show it as that day. */
  title: string
  summary: string | null
  sections_json: ReportSection[]
  charts_json: { peer_quotes?: ReportPeer[] } | null
  metadata_json: ReportMetadata | null
  publish_status: string | null
  feishu_doc_url: string | null
  created_at: string
}

/** The single report also has its whole text. */
export interface ReportDetail extends ReportItem {
  markdown: string
}
