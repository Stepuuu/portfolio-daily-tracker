// Why figures are estimates, in at most two short lines. The backend gives every price its own reason, down to the minute
// of the quote ("行情时间 12-22 15:01（北京时间）"): twenty holdings give twenty of them for one cause. Here the reasons are put
// into causes; the page prints a cause once and keeps every reason behind 详情. Pure TypeScript for node tests.
import { marketOf } from '../today/session.ts'
import { t } from '../../lib/i18n.ts'

export interface Cause {
  key: string
  /** A sentence without its full stop. */
  text: string
  /** Two to five characters for the one row that differs from the others. */
  mark: string
}

export interface EstimateDetail {
  /** The backend's own words, with the times. */
  reason: string
  /** What it is about; empty for a reason that names its subject itself. */
  names: string[]
}

/** What the page says about its estimates. */
export interface EstimateSummary {
  /** At most two, without full stops. */
  lines: string[]
  details: EstimateDetail[]
}

export const NO_ESTIMATES: EstimateSummary = { lines: [], details: [] }

const CAUSES = {
  after: { key: 'after', text: t('价格取自收盘后的行情，不是交易所公布的最终价'), mark: t('收盘后行情') },
  quote: { key: 'quote', text: t('价格取自保存快照时的行情，不是交易所公布的收盘价'), mark: t('当时行情') },
  earlier: { key: 'earlier', text: t('价格来自更早一个交易日，当天没有新的成交价'), mark: t('更早的价格') },
  carried: { key: 'carried', text: t('价格沿用更早的快照，当时没有取到行情'), mark: t('沿用旧价') },
  last: { key: 'last', text: t('价格是当天最后一笔成交，收盘竞价没有新的成交'), mark: t('最后成交') },
  rate: { key: 'rate', text: t('汇率取自保存快照时的行情，未经核实'), mark: t('汇率估算') },
  trades: { key: 'trades', text: t('账本以前的买卖按快照价估算，没有手续费'), mark: t('买卖估算') },
  unverified: { key: 'unverified', text: t('价格未经核实'), mark: t('估算') },
} as const satisfies Record<string, Cause>

const QUOTE_TIME = /^行情时间 (\d{2})-(\d{2}) (\d{2}):(\d{2})/ // zh-ok: the backend's Chinese text
/** A day, a minute, or how long ago something was: what makes two reasons of one cause differ. */
const TIMES = /(?:行情时间为?)?(?:当地)? ?(?:\d{4}-)?\d{2}-\d{2}(?: \d{2}:\d{2}(?::\d{2})?)?(?:（北京时间）)?|\d{2}:\d{2}(?::\d{2})?(?:（北京时间）)?|\d+ 分钟/g // zh-ok: the backend's Chinese text

const NEW_YORK = new Intl.DateTimeFormat('en-GB', { timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })

/** The exchange's own day and time ("2026-12-22", "16:00") of a Beijing time without a year, written on or about `day`. */
function atExchange(us: boolean, [month, date, hour, minute]: string[], day: string): { day: string; time: string } | null {
  // A reason written in January about a quote of December.
  const year = parseInt(day, 10) - (`${month}-${date}` > '11' && day.slice(5) < '02' ? 1 : 0)
  const moment = new Date(`${year}-${month}-${date}T${hour}:${minute}:00+08:00`)
  if (Number.isNaN(moment.getTime())) return null
  if (!us) return { day: `${year}-${month}-${date}`, time: `${hour}:${minute}` }
  const parts = Object.fromEntries(NEW_YORK.formatToParts(moment).map(({ type, value }) => [type, value]))
  return { day: `${parts.year}-${parts.month}-${parts.day}`, time: `${parts.hour}:${parts.minute}` }
}

export interface About {
  ticker: string
  /** The day the figure is about: gives the year of the reason's time. */
  day: string
  /** The trading day whose price is expected, when the caller knows it: an older quote is then an older price. */
  session?: string
}

function quoteCause(match: RegExpExecArray, { ticker, day, session }: About): Cause {
  const market = marketOf(ticker)
  const quoted = market && atExchange(market === 'US', match.slice(1), day)
  if (!quoted) return CAUSES.quote
  // Not asked of New York, whose session ends in the Beijing morning after it: which day to expect is not known here.
  if (session && market !== 'US' && quoted.day < session) return CAUSES.earlier
  const closes = market === 'CN' ? '15:00' : '16:00'
  return quoted.time >= closes || (market === 'US' && quoted.time < '09:30') ? CAUSES.after : CAUSES.quote
}

/** Which end of the period a reason is about: one of them, or one or both without saying which. */
type End = 'start' | 'end' | 'ends'

export interface PlacedCause {
  cause: Cause
  /** null when the reason is about no end. */
  at: End | null
}

/**
 * The causes in one reason. A rate is only a cause when nothing is wrong with the price beside it. `reason` is the
 * backend's Chinese text; `words` is the same in the language of the page, for a cause that is none of those above.
 */
export function causesOf(reason: string, about: About, words = reason): PlacedCause[] {
  const out: PlacedCause[] = []
  let at: PlacedCause['at'] = null
  const parts = reason.split('；').map((text) => text.trim()).filter(Boolean) // zh-ok: the backend's Chinese text
  // The same parts in English: a "; " inside one of them is followed by a small letter.
  const said = words.split(/; (?=[A-Z\d])/)
  for (const [index, part] of parts.entries()) {
    // "区间终点的价格或汇率是估算：行情时间 …" (the full text), "区间起止日的价格取自…" (the short one).
    const end = /^区间(起|终)点的价格或汇率是估算：?(.*)$/.exec(part) ?? /^区间(起止)日的?(.*)$/.exec(part) // zh-ok: the backend's Chinese text
    if (end) at = end[1] === '起' ? 'start' : end[1] === '终' ? 'end' : 'ends' // zh-ok: the backend's Chinese text
    const text = end ? end[2] : part
    const quoted = QUOTE_TIME.exec(text)
    const found = /^账本.*估算/.test(text) ? CAUSES.trades // zh-ok: the backend's Chinese text
      : /^汇率/.test(text) ? CAUSES.rate // zh-ok: the backend's Chinese text
        : quoted ? quoteCause(quoted, about)
          : /^价格取自保存快照时的行情/.test(text) ? CAUSES.quote // zh-ok: the backend's Chinese text
            : /^沿用/.test(text) ? CAUSES.carried // zh-ok: the backend's Chinese text
              : /没有新的成交价/.test(text) ? CAUSES.earlier // zh-ok: the backend's Chinese text
                : /收盘竞价/.test(text) ? CAUSES.last // zh-ok: the backend's Chinese text
                  : text === '价格未经核实' ? CAUSES.unverified // zh-ok: the backend's Chinese text
                    : null
    const plain = text.replace(TIMES, '').replace(/^[，：\s]+|[，：\s]+$/g, '').replace(/（）/g, '')
    const cause: Cause = found ?? { key: `other:${plain}`, text: (words === reason ? plain : said.length === parts.length ? said[index] : words) || t('价格或汇率未经核实'), mark: t('估算') }
    out.push({ cause, at: found === CAUSES.trades ? null : at })
  }
  const priced = out.some(({ cause }) => cause !== CAUSES.rate && cause !== CAUSES.trades)
  return priced ? out.filter(({ cause }) => cause !== CAUSES.rate) : out
}

/** The reasons as they are, each once, with what they are about. */
export function detailsOf(entries: { reason: string; name: string }[]): EstimateDetail[] {
  const groups = new Map<string, string[]>()
  for (const { reason, name } of entries) {
    const names = groups.get(reason) ?? []
    groups.set(reason, name && !names.includes(name) ? [...names, name] : names)
  }
  return [...groups].map(([reason, names]) => ({ reason, names })).sort((a, b) => b.names.length - a.names.length)
}

/** Two lines at most: the second one stands for all the smaller groups when there are more. `counts` are of one kind of thing (只). */
export function twoLines(groups: { text: string; names: Set<string> }[], write: (text: string, count: number) => string): string[] {
  const sorted = groups.filter(({ names }) => names.size).sort((a, b) => b.names.size - a.names.size)
  if (sorted.length <= 2) return sorted.map(({ text, names }) => write(text, names.size))
  const rest = new Set(sorted.slice(1).flatMap(({ names }) => [...names]))
  return [write(sorted[0].text, sorted[0].names.size), t('{count} 只股票有别的原因，见详情', { count: rest.size })]
}

export interface PeriodEstimate {
  ticker: string
  name: string
  /** The stock, whichever accounts hold it. */
  listing: string
  /** The short reason, which puts the rows into causes. */
  reason: string
  /** Its Chinese text, where the reason is English. */
  original?: string
  /** The full one, for the details. */
  detail: string
}

/** The estimates of a period's results by stock: the trades before the ledger, and the prices at the two ends. */
export function periodEstimates(rows: PeriodEstimate[], { from, to, stocks }: { from: string; to: string; stocks: number }): EstimateSummary {
  const trades = new Set<string>()
  const prices = { names: new Set<string>(), causes: new Map<string, Cause>(), ends: new Set<End>() }
  const others = new Map<string, Set<string>>()
  for (const row of rows) {
    const original = row.original ?? row.reason
    for (const { cause, at } of causesOf(original, { ticker: row.ticker, day: /起点/.test(original) && !/终点/.test(original) ? from : to }, row.reason)) { // zh-ok: the backend's Chinese text
      if (cause === CAUSES.trades) trades.add(row.listing)
      else if (at === null && cause.key.startsWith('other:')) others.set(cause.text, (others.get(cause.text) ?? new Set()).add(row.listing))
      else {
        prices.names.add(row.listing)
        prices.causes.set(cause.key, cause)
        if (at) prices.ends.add(at)
      }
    }
  }
  const where = prices.ends.has('ends') ? t('期初或期末') : [prices.ends.has('start') && t('期初'), prices.ends.has('end') && t('期末')].filter(Boolean).join(t('和'))
  const single = prices.causes.size === 1 ? [...prices.causes.values()][0].text : t('价格或汇率不是交易所公布的收盘价')
  const all = new Set(rows.map((row) => row.listing)).size === stocks && stocks > 1
  return {
    lines: twoLines(
      [
        { text: CAUSES.trades.text, names: trades },
        { text: where ? t('{where}的{text}', { where, text: single }) : single, names: prices.names },
        ...[...others].map(([text, names]) => ({ text, names })),
      ],
      // Where every stock is an estimate the panel says so above; the line then only says of how many this is true.
      (text, count) => (all ? `${text}${count === stocks ? '' : t('（{count} 只）', { count })}` : t('含估算 {count} 只：{text}', { count, text })),
    ),
    details: detailsOf(rows.map(({ name, detail }) => ({ name, reason: detail }))),
  }
}

// ---------------------------------------------------------------------------------------------
// One day's holdings

export interface DayMark { label: string; title: string }

export interface DayEstimates extends EstimateSummary {
  /** Only the rows that differ from most of the others, by row key. */
  marks: Map<string, DayMark>
}

export interface DayRow {
  key: string
  ticker: string
  name: string
  /** Why this row is an estimate; null when it is not. */
  estimated: string | null
  /** Its Chinese text, where the reason is English. */
  original?: string | null
}

/** A reason in the language of the page, and the backend's Chinese text. */
export interface Reason { text: string; original: string }

/**
 * One calm line about a day's prices. What most rows have in common stands in it once; a row carries a mark only when it
 * differs. `general` are the day's reasons that belong to no row. `session` is the day whose closes the rows should have.
 */
export function dayEstimates(rows: DayRow[], general: (string | Reason)[], session: string): DayEstimates {
  const causes = rows.map((row) => {
    if (row.estimated === null) return null
    const found = causesOf(row.original ?? row.estimated, { ticker: row.ticker, day: session, session }, row.estimated)
    // The price of the day itself first; a reason about the day before is about the result only.
    return found.find(({ at }) => at !== 'start')?.cause ?? (found.length ? { key: 'before', text: t('前一天的价格是估算，当日盈亏按它计算'), mark: t('估算') } : null)
  })
  const count = new Map<string, number>()
  for (const cause of causes) count.set(cause?.key ?? '', (count.get(cause?.key ?? '') ?? 0) + 1)
  // On a tie the plain rows are the rule, so that the estimates are the ones marked.
  const usual = [...count].sort((a, b) => b[1] - a[1] || (a[0] === '' ? -1 : b[0] === '' ? 1 : 0))[0]?.[0] ?? ''
  const marks = new Map<string, DayMark>()
  rows.forEach((row, index) => {
    const cause = causes[index]
    if (cause && cause.key !== usual) marks.set(row.key, { label: cause.mark, title: row.estimated! })
  })
  const main = causes.find((cause) => cause?.key === usual)
  const said = main && (count.get(usual) === rows.length ? main.text : t('{get} 只的{text}', { get: count.get(usual), text: main.text }))
  const marked = marks.size > 0 && (said ? t('另有 {count} 只不同，表里已标出', { count: marks.size }) : t('{count} 只的数字含估算，表里已标出', { count: marks.size }))
  const reasons = general.map((reason) => (typeof reason === 'string' ? { text: reason, original: reason } : reason))
  const others = [...new Set(reasons.filter(({ original }) => !/^汇率/.test(original)) // zh-ok: the backend's Chinese text
    .map(({ text, original }) => (text === original ? text.replace(TIMES, '').trim() : text)))]
  const own = said || marked
    ? [[said, marked].filter(Boolean).join(t('；'))]
    : reasons.some(({ original }) => /^汇率/.test(original)) ? [CAUSES.rate.text] : [] // zh-ok: the backend's Chinese text
  return {
    lines: [...own, ...(others.length > 1 ? [t('另有别的原因，见详情')] : others)].slice(0, 2),
    details: [
      ...detailsOf(rows.flatMap((row) => (row.estimated === null ? [] : [{ reason: row.estimated, name: row.name }]))),
      // The day's own list repeats the rate that the rows name.
      ...[...new Set(reasons.map(({ text }) => text))].filter((reason) => !rows.some((row) => row.estimated?.includes(reason))).map((reason) => ({ reason, names: [] })),
    ],
    marks,
  }
}
