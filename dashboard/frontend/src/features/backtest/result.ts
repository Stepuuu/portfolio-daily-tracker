// Words for what a run did, in one place for the pages that show it: orders, where bars came from and what is wrong with them, and a
// model's reading as plain text. Figures are written by lib/format.ts. Pure TypeScript so node tests can load it.
import { UNAVAILABLE, fmtNumber } from '../../lib/format.ts'
import type { Coverage, Unfilled } from './types.ts'
import { language, t } from '../../lib/i18n.ts'

/** The service's number as plain decimal text (no exponent), for exact arithmetic on it; null when it is none. */
export const decimalText = (value: unknown): string | null =>
  (typeof value === 'number' && Number.isFinite(value) ? fmtNumber(value, { exact: true, digits: 0 }).replace(/,/g, '') : null)

const UNFILLED_REASON: Record<string, string> = {
  lot_unaffordable: t('一手超过可用资金'), insufficient_cash: t('资金不足'), limit_up: t('涨停买不进'), limit_down: t('跌停卖不出'),
  suspended: t('停牌或缺少当日行情'), t_plus_one: t('T+1 当日不能卖出'), volume_cap: t('超过当日成交量的 10%'),
  limit_queue: t('涨跌停排队只成交一部分'), below_min_lot: t('数量不足一手'), no_position: t('没有可卖持仓'),
  price_not_reached: t('限价未触及'), lot_rounding: t('数量不是整手'), end_of_data: t('数据结束时仍未成交'),
}

const OUTCOME: Record<string, string> = {
  not_submitted: t('没有下单'), expired: t('过期作废'), partial: t('只成交一部分，其余取消'), filled_late: t('之后才成交'),
  open_at_end: t('期末仍未成交'), rejected: t('被拒绝'), cancelled: t('已取消'), blocked: t('没能成交'),
}

/**
 * Why an order did not fill: the service's words, else ours, else its code; never blank. In English ours come first, because a run saved
 * by an older version keeps only the service's Chinese words beside its codes.
 */
export function unfilledReason({ reason, reason_zh: said }: Pick<Unfilled, 'reason' | 'reason_zh'>): string {
  const own = UNFILLED_REASON[reason ?? '']
  return (language() === 'en' ? own || said : said || own) || reason || t('服务没有给出原因')
}

export function unfilledOutcome(entry: Pick<Unfilled, 'outcome'>): string {
  return entry.outcome ? OUTCOME[entry.outcome] ?? entry.outcome : UNAVAILABLE
}

export const directionText = (direction: string | null | undefined) => (direction === 'buy' ? t('买入') : direction === 'sell' ? t('卖出') : direction ?? UNAVAILABLE)

/**
 * The AI reading as plain text: markdown markers (headings, emphasis, code ticks) are taken out, never
 * rendered, so the model's text stays text.
 */
export function plainReading(text: string | null | undefined): string {
  return String(text ?? '')
    .replace(/^\s{0,3}#{1,6}\s+/gm, '')
    .replace(/\*\*([^*\n]+)\*\*/g, '$1')
    .replace(/__([^_\n]+)__/g, '$1')
    .replace(/(^|[^*])\*([^*\n]+)\*(?!\*)/g, '$1$2')
    .replace(/`([^`\n]+)`/g, '$1')
    // Emoji pictographs (a cross mark, a red circle) are not the page's language and show as boxes without an emoji font.
    .replace(/[\p{Extended_Pictographic}\u{1F1E6}-\u{1F1FF}][\u{FE0F}\u{200D}\p{Extended_Pictographic}]*\s?/gu, '')
    .replace(/\n{3,}/g, '\n\n')
    .trim()
}

export function sourceText(source: string | null | undefined): string {
  if (!source) return UNAVAILABLE
  if (source.startsWith('demo')) return t('演示数据（程序生成，不是真实行情）')
  if (source === 'import') return t('CSV 导入')
  if (source === 'unknown') return t('来源未记录（旧缓存）')
  return source
}

function days(list: string[] | undefined): string {
  const items = list ?? []
  const shown = items.slice(0, 5).join(t('、'))
  return items.length > 5 ? t('{list} 等 {count} 天', { list: shown, count: items.length }) : shown
}

/** What is wrong with one coverage's bars, in words (empty when nothing is). */
export function coverageProblems(item: Coverage): string[] {
  const out: string[] = []
  if (item.splice_seams?.length) out.push(t('在 {days} 从一次下载换到另一次，两段的复权基准可能不同', { days: days(item.splice_seams) }))
  if (item.unverified?.length) out.push(t('{days} 的 K 线来自更早的下载，没有和这次下载核对', { days: days(item.unverified) }))
  if (item.dropped_provisional?.length) out.push(t('去掉了收盘前存下的临时 K 线 {days}，没能重新下载', { days: days(item.dropped_provisional) }))
  if (item.ends_early) out.push(t('数据到 {last}，比最近收盘日 {close} 早', { last: item.last ?? UNAVAILABLE, close: item.last_session ?? UNAVAILABLE }))
  return out
}
