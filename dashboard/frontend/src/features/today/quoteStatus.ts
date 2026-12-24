// What a row says about its quote: the source and time, and a chip for anything that is not a fresh
// price. Wording rules (plan 2.7): 实时 / 延迟 / 已过期 hh:mm / 收盘价 / 时间未知 / 不可用. In a market's midday
// break the morning's last price (features/today/session.ts `isMorningPrice`) is 午间价: the day has no close yet. The
// callers must say which it is (`midday`), so that none forgets it. Amber (`warn`)
// marks every price the backend does not count as verified (the row is then estimated or unavailable).
import { UNAVAILABLE, fmtDate, fmtTime } from '../../lib/format.ts'
import { DISPLAY_ZONE, MARKETS, MARKET_LABEL, marketOf, sourceLabel } from './session.ts'
import type { Market, Quote, QuoteStatus, TodayRow } from './types.ts'
import { t } from '../../lib/i18n.ts'

export type ChipTone = 'neutral' | 'warn'

export interface Chip {
  label: string
  tone: ChipTone
  /** Longer explanation (the backend's reason), for the tooltip. */
  title?: string
}

export interface QuoteLine {
  /** "东财 10:32:05": source and exchange time when the price is fresh, else the source only. */
  meta: string
  /** The quote state, when it is anything but live. */
  chip: Chip | null
  /** An extra amber chip when the row is estimated for another reason (a currency rate). */
  estimate: Chip | null
}

/** Statuses whose price the backend counts as verified (unless a weekday-only calendar says closed). */
const VERIFIED: QuoteStatus[] = ['live', 'delayed', 'closed']

/** "10:32", or "11-16 05:00" when the time is not on `today` (YYYY-MM-DD, Beijing). */
export function shortTime(iso: string | null | undefined, today: string | null, seconds = false): string {
  if (!iso) return ''
  const day = fmtDate(iso, { timeZone: DISPLAY_ZONE })
  const time = fmtTime(iso, { timeZone: DISPLAY_ZONE, seconds })
  if (day === UNAVAILABLE || time === UNAVAILABLE) return ''
  return today && day !== today ? `${day.slice(5)} ${fmtTime(iso, { timeZone: DISPLAY_ZONE, seconds: false })}` : time
}

/** The chip for a quote status. `estimated` comes from the row (or quote object). */
export function statusChip(quote: Quote, today: string | null, estimated: boolean, estimatedReason: string | null, midday: boolean): Chip | null {
  const reason = quote.reason ?? undefined
  switch (quote.status) {
    case 'live':
      return null
    case 'delayed':
      return { label: t('延迟'), tone: 'neutral', title: reason ?? t('行情延迟，非实时价格') }
    case 'closed': {
      const when = shortTime(quote.quote_time, today)
      const label = midday ? t('午间价') : t('收盘价')
      // A close from a market without a holiday table is not verified: the row is estimated.
      return {
        label: when ? `${label} ${when}` : label, tone: estimated ? 'warn' : 'neutral',
        title: (estimated ? estimatedReason : null) ?? reason ?? (midday ? t('上午最后的价格，下午开盘后继续变动') : undefined),
      }
    }
    case 'stale': {
      const when = shortTime(quote.quote_time, today)
      return { label: when ? t('已过期 {when}', { when }) : t('已过期'), tone: 'warn', title: estimatedReason ?? reason ?? t('行情未及时更新，按最后一次价格估算') }
    }
    case 'prev_close':
      return { label: t('昨收价'), tone: 'warn', title: estimatedReason ?? reason ?? t('今日尚无成交，按昨收价估算') }
    case 'time_unknown':
      return { label: t('时间未知'), tone: 'warn', title: estimatedReason ?? reason ?? t('行情缺少交易所时间，按此价格估算') }
    case 'unavailable':
    default:
      return { label: t('不可用'), tone: 'warn', title: reason ?? t('没有可用行情') }
  }
}

/** Whether the source itself says the listing is suspended; "可能无成交、停牌" is only a guess at why a price is old. */
export const isSuspended = (quote: Pick<Quote, 'reason' | 'reason_original'> | null | undefined): boolean =>
  /(?:^|：|标记)停牌(?:，|$)/.test(quote?.reason_original ?? quote?.reason ?? '') // zh-ok: the backend's Chinese text

/** Everything the quote line under a holding's name shows. */
export function quoteLine(
  quote: Quote, today: string | null, estimated: boolean, estimatedReason: string | null, midday: boolean,
): QuoteLine {
  const source = sourceLabel(quote.source)
  const fresh = quote.status === 'live' || quote.status === 'delayed'
  const time = fresh ? shortTime(quote.quote_time, today, true) : ''
  const chip = statusChip(quote, today, estimated, estimatedReason, midday)
  // The status chip already says "estimated" for the quote's own reasons; a verified quote on an
  // estimated row means another input (the currency rate) is not verified.
  const estimate = estimated && VERIFIED.includes(quote.status) && chip?.tone !== 'warn'
    ? { label: t('估算'), tone: 'warn' as const, title: estimatedReason ?? t('汇率未经核实，按最近汇率估算') }
    : null
  return { meta: [source, time].filter(Boolean).join(' '), chip, estimate }
}

type QuotedRow = Pick<TodayRow, 'ticker' | 'quote' | 'estimated'>

export interface SharedQuotes {
  /** "模拟行情 · A股、港股 收盘价 12-23 · 美股 实时": what the rows of each market have in common; null for nothing. */
  caption: string | null
  /** The caption says it all for this row: its own line needs no source and no chip. */
  covers: (row: QuotedRow) => boolean
}

const STATE_TEXT: Record<string, string> = { live: t('实时'), delayed: t('延迟'), closed: t('收盘价'), midday: t('午间价') }

/** Source and state of a verified quote, as one text to compare; null for anything a row must say itself. */
function quoteState(row: QuotedRow, midday: boolean): string | null {
  if (row.estimated || !VERIFIED.includes(row.quote.status)) return null
  const closed = row.quote.status === 'closed'
  return [row.quote.source ?? '', closed && midday ? 'midday' : row.quote.status, closed && !midday ? row.quote.session_date ?? '' : ''].join('|')
}

/**
 * What most rows of a market say alike goes into one caption over the table; a row keeps its own source and
 * chip only when it differs, or when its price is not verified. `midday`: whether a row's price is the morning's last.
 */
export function sharedQuotes(rows: QuotedRow[], midday: (row: QuotedRow) => boolean): SharedQuotes {
  const states = new Map<Market, string>()
  for (const market of MARKETS) {
    const counts = new Map<string, number>()
    for (const row of rows) {
      const state = marketOf(row.ticker) === market ? quoteState(row, midday(row)) : null
      if (state !== null) counts.set(state, (counts.get(state) ?? 0) + 1)
    }
    const [most] = [...counts].sort((a, b) => b[1] - a[1])
    if (most) states.set(market, most[0])
  }
  const sources = new Set([...states.values()].map((state) => state.split('|')[0]))
  const oneSource = sources.size === 1 ? sourceLabel([...sources][0]) : ''
  const markets = new Map<string, Market[]>()
  for (const [market, state] of states) markets.set(state, [...(markets.get(state) ?? []), market])
  const parts = [...markets].map(([state, held]) => {
    const [source, status, day] = state.split('|')
    return [
      held.map((market) => MARKET_LABEL[market]).join(t('、')), oneSource ? '' : sourceLabel(source),
      STATE_TEXT[status], day.slice(5),
    ].filter(Boolean).join(' ')
  })
  return {
    caption: parts.length ? [oneSource, ...parts].filter(Boolean).join(' · ') : null,
    covers: (row) => {
      const market = marketOf(row.ticker)
      const state = market === null ? null : quoteState(row, midday(row))
      return market !== null && state !== null && states.get(market) === state
    },
  }
}

const ESTIMATE_STATUS: Record<string, string> = {
  stale: t('已过期'), prev_close: t('昨收价'), time_unknown: t('时间未知'), closed: t('收盘价未核实'), delayed: t('延迟'),
}

/** "已过期" for an `estimated[]` entry's status. */
export function estimateStatusLabel(status: string): string {
  return ESTIMATE_STATUS[status] ?? status
}
