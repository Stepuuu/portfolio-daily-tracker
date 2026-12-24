// The index cards at the top of 行情: six indexes from `GET /api/quotes` (the same quote objects and status contract
// as Today), each with its price, signed change, its own source and exchange time and, when the price is not live, a
// short state word: amber whenever the backend does not count the price as verified (stale, previous close, time
// unknown, or a close the calendar cannot confirm: `estimated`). Without a quote, an index that has daily bars shows
// its last close and the day of it. Pure TypeScript so node tests can load it.
import { quoteLine } from '../today/quoteStatus.ts'
import type { QuoteObject, QuoteStatus, TodaySession } from '../today/types.ts'
import { candleChange, candleView, shortSource, type BarsPayload } from './candles.ts'
import { isUnadjusted, splitAdjusted, type Split } from './splits.ts'
import { isMidday } from './watchlist.ts'
import { t } from '../../lib/i18n.ts'

export const INDEX_STRIP: { ticker: string; label: string }[] = [
  { ticker: 'IDX:000001', label: t('上证指数') },
  { ticker: 'IDX:000300', label: t('沪深300') },
  { ticker: 'IDX:399006', label: t('创业板指') },
  { ticker: 'IDX:HSI', label: t('恒生指数') },
  { ticker: 'IDX:SPX', label: t('标普500') },
  { ticker: 'IDX:IXIC', label: t('纳斯达克') },
]

/** The name of every index the app knows, for a page or a rule whose quote brings none. */
export const INDEX_NAMES: Record<string, string> = {
  'IDX:000001': t('上证指数'), 'IDX:000016': t('上证50'), 'IDX:000300': t('沪深300'), 'IDX:000688': t('科创50'), 'IDX:000852': t('中证1000'), 'IDX:000905': t('中证500'),
  'IDX:399001': t('深证成指'), 'IDX:399006': t('创业板指'), 'IDX:HSI': t('恒生指数'), 'IDX:HSTECH': t('恒生科技指数'), 'IDX:IXIC': t('纳斯达克'), 'IDX:DJIA': t('道琼斯'), 'IDX:SPX': t('标普500'),
}

const STATE: Partial<Record<QuoteStatus, string>> = {
  delayed: t('延迟'), closed: t('收盘'), stale: t('已过期'), prev_close: t('昨收'), time_unknown: t('时间未知'), unavailable: t('不可用'),
}

export interface StripItem {
  ticker: string
  label: string
  /** null: unavailable (shown as 不可用, never 0). */
  price: string | null
  changePct: string | null
  /** A short word for anything but a live price: 收盘, 午间, 已过期 …; null when live. */
  state: string | null
  /** Amber: the price is not verified (stale, previous close, time unknown, unavailable). */
  warn: boolean
  /** The backend's reason, for the tooltip. */
  title: string | undefined
  /** "东财 10:32:02": this index's own source and exchange time; undefined when unavailable. */
  meta: string | undefined
}

/** One item per index, in the order of the cards; an index missing from the answer is unavailable. `session`: `/api/today`'s. */
export function stripItems(quotes: QuoteObject[] | undefined, today: string | null, session?: TodaySession): StripItem[] {
  const byTicker = new Map((quotes ?? []).map((quote) => [quote.ticker.toUpperCase(), quote]))
  return INDEX_STRIP.map(({ ticker, label }) => {
    const quote = byTicker.get(ticker)
    if (!quote || quote.price === null || quote.quote.status === 'unavailable') {
      return { ticker, label, price: null, changePct: null, state: null, warn: true, title: quote?.quote.reason ?? t('没有可用行情'), meta: undefined }
    }
    const midday = isMidday(ticker, quote.quote, session)
    const line = quoteLine(quote.quote, today, quote.estimated, quote.estimated_reason, midday)
    const chip = line.chip ?? line.estimate
    const when = quote.quote.status === 'live' || quote.quote.status === 'delayed' ? '' : chip?.label ?? ''
    return {
      ticker,
      label,
      price: quote.price,
      changePct: quote.change_pct,
      state: (midday ? t('午间') : STATE[quote.quote.status]) ?? (line.estimate ? t('估算') : null),
      warn: chip?.tone === 'warn',
      title: chip?.title ?? chip?.label,
      meta: [line.meta, when].filter(Boolean).join(' ') || undefined,
    }
  })
}

export interface LastClose { date: string; price: string; changePct: string | null; provisional: boolean; source: string }

/** The newest daily bar as a price with its change, for a stock or an index without a quote; a split is no change. */
export function lastClose(bars: BarsPayload | undefined, splits: Split[] = []): LastClose | null {
  if (!bars) return null
  const days = splits.length && isUnadjusted(bars) ? splitAdjusted(bars.bars, splits).bars : bars.bars
  const { candles } = candleView(days, 1, { provisional: bars.last_bar_provisional })
  const last = candles[candles.length - 1]
  return last
    ? { date: last.date, price: String(last.close), changePct: candleChange(last), provisional: last.provisional, source: shortSource(bars.source) }
    : null
}

/** The last daily close in place of a quote that is not there: "12-23 收盘", with what the bars come from. */
export function closeItem(item: StripItem, bars: BarsPayload | undefined): StripItem {
  const last = item.price === null ? lastClose(bars) : null
  if (!last) return item
  return {
    ...item, price: last.price, changePct: last.changePct, warn: false, state: `${last.date.slice(5)} ${last.provisional ? t('盘中') : t('收盘')}`,
    title: t('{titlePart}显示的是 {date} 的日线价格', { titlePart: item.title ? t('{title}；', { title: item.title }) : '', date: last.date }), meta: last.source,
  }
}
