// 买卖当时 in words: the two columns of the card, the box over them, the lines under the picture. The card says what the picture shows. No
// text connects an announcement with a price, none calls a figure good or bad, and none says that nothing happened: only what was looked at.
// Pure TypeScript (node tests).
import { dayWords, momentWords } from '../../lib/days.ts'
import { fmtNumber, fmtPct, fmtQty } from '../../lib/format.ts'
import { language, t } from '../../lib/i18n.ts'
import { sourceHref } from '../briefs/link.ts'
import { currencyOf, tickerPriceDigits } from '../market/format.ts'
import type { Cover, FactEvent, Figure, Growth, Level, Metric, NextResults, Timeline, Trade } from './types.ts'

/** A stretch of a line. `url`: it leads to the page of the source, `about` names what is there; `titles`: it opens the list of announcements at this level. */
export interface Piece { text: string; url?: string | null; about?: string; titles?: Level }
export type Line = Piece[]
/** One field of the card: what it says first (`strong`: a figure), and the small print under it. */
export interface Cell { head: Line; strong: boolean; small: Line[] }
export interface CardRow { id: Metric | 'events'; name: string; left: Cell; right: Cell }

const space = () => (language() === 'en' ? ' ' : '')
/** One sentence after the other. */
const joined = (parts: (string | null | false | undefined)[]) => parts.filter(Boolean).join(space())
const say = (text: string): Line => [{ text }]
const original = (item: { url: string | null }, about?: string): Line => {
  const url = sourceHref(item.url)
  return url ? [{ text: ' ' }, { text: t('原文'), url, about }] : []
}

// ---------------------------------------------------------------------------------------------
// Days, figures, names

const NEW_YORK = (text: string, market: Timeline['market']) => (market === 'US' ? t('{time}（纽约）', { time: text }) : text)
const clock = (published: string) => (published.length > 10 ? published.slice(11, 16) : '')
/** "8 月 28 日 20:14", "8 月 26 日 16:23（纽约）"; without a time when only the day is known, with the year when it is not that of `day`. */
export function whenText(published: string, day: string, market: Timeline['market']): string {
  const words = dayWords(published.slice(0, 10), day)
  return clock(published) ? NEW_YORK(`${words} ${clock(published)}`, market) : words
}
/** The same for a list: "2026-12-07 20:31". */
export const stampText = (published: string, market: Timeline['market']) =>
  (clock(published) ? NEW_YORK(`${published.slice(0, 10)} ${clock(published)}`, market) : published.slice(0, 10))

const WORDS = {
  turned_profit: t('扭亏'), turned_loss: t('由盈转亏'), still_loss_more: t('继续亏损，亏得比去年多'), still_loss_less: t('继续亏损，亏得比去年少'),
  no_base: t('去年同期没有可比的数'), over_ten: t('超过 10 倍'),
}
/** "+17.2%", or the words where a percentage would be nonsense; null when there is neither. */
export function growthText({ growth, words }: Pick<Growth, 'growth' | 'words'>): string | null {
  if (words) return WORDS[words]
  return growth === null ? null : fmtPct(growth, { signed: true, digits: 1 }) // exact-ok: the service gives one place
}
/** The figure as it stood that day; without evidence that this is the one first published there is none. */
export const proven = (growth: Growth): string | null => (growth.grade === 'later' ? null : growthText(growth))

const REPORT: Record<Figure['report'], string> = { q1: t('一季报'), h1: t('半年报'), q3: t('三季报'), fy: t('年报') }
export const reportWord = ({ report }: Pick<Figure, 'report'>) => REPORT[report]

/** A filing in New York says little in its title: there the word for its kind, with its form. */
export const nameOf = ({ form, label, title }: Pick<FactEvent, 'form' | 'label' | 'title'>) => (form ? t('{label}（{form}）', { label, form }) : title)

export const unitOf = ({ kind, market }: Pick<Timeline, 'kind' | 'market'>) => (kind === 'fund' && market === 'CN' ? t('份') : t('股'))

/** "买入 500 股 @ 12.40". A booked price keeps its digits; one from a snapshot, and an average, has those of its market. */
export function tradeText(trade: Trade, facts: Pick<Timeline, 'ticker' | 'kind' | 'market'>): string {
  return `${trade.side === 'buy' ? t('买入') : t('卖出')} ${fmtQty(trade.shares)} ${unitOf(facts)} @ ${priceText(trade, facts)}`
}
const priceText = (trade: Trade, { ticker }: Pick<Timeline, 'ticker'>) => (trade.estimated || trade.fills > 1
  ? fmtNumber(trade.price, { digits: tickerPriceDigits(ticker, currencyOf(ticker)) }) : fmtNumber(trade.price, { exact: true }))

// ---------------------------------------------------------------------------------------------
// The chosen trade: what stands beside it, and the box

/** Several bookings of a day are one trade here. */
export const fillsText = (trade: Trade, facts: Timeline): string | null => (trade.fills > 1
  ? t('当天 {fills} 笔，合计 {shares} {unit}，均价 {price}', { fills: trade.fills, shares: fmtQty(trade.shares), unit: unitOf(facts), price: priceText(trade, facts) }) : null)

export interface Box {
  /** What came out in the days of the trade, so that nobody knows whether before or after it. */
  lines: Line[]
  /** 'ask': whose days the ledger has; 'said': what he has answered, to be changed. */
  days: 'ask' | 'said' | null
}

export function boxOf(trade: Trade, facts: Timeline): Box {
  const { market, lanes, us_days: said } = facts
  const events = new Map(lanes.events.items.map((item) => [item.id, item]))
  const oneDay = trade.first_day === trade.last_day
  const lines: Line[] = []
  const open = trade.events.same_day.map((id) => events.get(id)).filter((item) => item !== undefined).reverse()
  if (open.length) {
    const list = open.flatMap((item, at): Line => {
      const time = clock(item.published) && NEW_YORK(clock(item.published), market)
      const when = oneDay ? time : whenText(item.published, trade.day, market)
      return [{ text: `${at ? t('；') : ''}${[when, nameOf(item)].filter(Boolean).join(' ')}` }, ...original(item, nameOf(item))]
    })
    lines.push([{ text: `${oneDay ? t('当天公布，先后不明：') : t('这几天公布，先后不明：')}${space()}` }, ...list, { text: t('。') }])
  }
  const words = (day: string) => dayWords(day, trade.day)
  if (trade.estimated) {
    lines.push(say(trade.first_day === null ? t('这笔是按每日快照推出来的，最晚在 {last}。之前公布的都算「先后不明」。', { last: words(trade.last_day) })
      : oneDay ? t('这笔是按每日快照推出来的，在 {last}。这天开盘后公布的都算「先后不明」。', { last: words(trade.last_day) })
        : t('这笔是按每日快照推出来的，在 {first}到 {last}之间。这几天公布的都算「先后不明」。', { first: words(trade.first_day), last: words(trade.last_day) })))
    return { lines, days: null }
  }
  if (trade.account in said) {
    const answer = said[trade.account]
    lines.push(say(answer === null ? t('账本写的是 {day}，可能是纽约的日期，也可能是北京的，所以前一天公布的也算「先后不明」。', { day: words(trade.day) })
      : answer === 'new_york' ? t('这个账户的美股按纽约日期算') : t('这个账户的美股按北京日期算')))
    return { lines, days: answer === null ? 'ask' : 'said' }
  }
  if (open.length) lines.push(say(trade.side === 'buy' ? t('账本只记了日期，看不出你买在它前面还是后面。') : t('账本只记了日期，看不出你卖在它前面还是后面。')))
  return { lines, days: null }
}

// ---------------------------------------------------------------------------------------------
// The two columns

const EMPTY: Cell = { head: [], strong: false, small: [] }
const cell = (head: Line, small: (Line | null | false)[] = [], strong = false): Cell => ({ head, strong, small: small.filter((line): line is Line => Boolean(line)) })
const TITLES = (level: Level): Line => [{ text: ' ' }, { text: t('看标题'), titles: level }]

/** Whether the list of announcements is complete for this period. */
const covered = (cover: Cover, from: string, to: string) => cover.from !== null && cover.to !== null && cover.from <= from && cover.to >= to
const MISSING = () => say(t('这段时间的公告没有取全，可能有遗漏'))

const minusDays = (day: string, count: number) => new Date(Date.parse(`${day}T00:00:00Z`) - count * 864e5).toISOString().slice(0, 10)

export function cardRows(trade: Trade, facts: Timeline): CardRow[] {
  if (facts.kind === 'fund') return []
  const { figures } = facts.lanes.company
  const names: Record<Metric, string> = { revenue: t('收入增速（年初至期末）'), profit: t('净利润增速（年初至期末）') }
  const metrics: Metric[] = figures.length ? ['revenue', 'profit'] : []
  const rows: CardRow[] = metrics.map((metric) => ({ id: metric, name: names[metric], ...figureCells(metric, trade, facts) }))
  // Hong Kong and New York: only which report was out, for its figures are not read yet.
  if (!figures.length && trade.company.report) rows.push({ id: 'revenue', name: t('收入增速'), ...figureCells('revenue', trade, facts) })
  return [...rows, { id: 'events', name: t('公司大事（前 {days} 天）', { days: facts.rules.window_days }), ...eventCells(trade, facts) }]
}

function figureCells(metric: Metric, trade: Trade, facts: Timeline): { left: Cell; right: Cell } {
  const { market, lanes } = facts
  const { company } = trade
  const reports = new Map(lanes.company.figures.map((item) => [item.id, item]))
  const events = new Map(lanes.events.items.map((item) => [item.id, item]))
  const report = (id: string | null) => (id === null ? undefined : reports.get(id))
  const [known, beside, before, yearAgo, latest] = [company.known, company.with, company.before, company.year_ago, company.latest].map(report)
  const paper = company.report === null ? undefined : events.get(company.report)
  // The first of the two rows names the report; the second has only its own figure.
  const first = metric === 'revenue'
  const when = (published: string) => whenText(published, trade.day, market)
  const from = (figure: Figure): Line => [{ text: t('{report}，{when} 公布', { report: figure.label, when: when(figure.published) }) }, ...original(figure, figure.label)]
  const newer = company.newer.length ? events.get(company.newer[0]) : undefined
  const newerLine = first && newer && ([
    { text: t('之后还发过{label}（{day}），', { label: newer.label, day: dayWords(newer.published.slice(0, 10), trade.day) }) },
    { text: t('数字看原文'), url: sourceHref(newer.url), about: newer.title },
  ] satisfies Line)
  const unproven = lanes.company.cover.reason === 'not_connected' ? t('数字还没有接上')
    : lanes.company.cover.reason === 'waiting' ? t('当时公布的数还在核对，每天晚上核对一部分') : t('当时公布的数没有核对到')

  const left = (): Cell => {
    const figure = known && proven(known[metric])
    if (known && figure) {
      const [was, year, evening] = [before, yearAgo, beside].map((item) => item && proven(item[metric]))
      return cell(say(figure), [
        first && from(known),
        Boolean(evening) && say(t('同一晚还公布了 {report}：{growth}', { report: beside!.label, growth: evening })),
        Boolean(was) && say(t('上一期 {growth}', { growth: was })),
        Boolean(year) && say(t('去年同期 {growth}', { growth: year })),
        first && known.fresh && say(t('刚公布，还可能更正')),
        newerLine || null,
      ], true)
    }
    if (!first) return known ? cell(say(unproven)) : EMPTY
    const out = paper ? { name: nameOf(paper), published: paper.published, url: paper.url } : known && { name: known.label, published: known.published, url: known.url }
    if (!out) return cell(say(t('那天还没有取到它的财报')), [newerLine || null])
    return cell(say(t('那天最新的财报：{report}', { report: out.name })), [
      [{ text: t('{when} 公布', { when: when(out.published) }) }, ...original(out, out.name)], say(unproven), newerLine || null,
    ])
  }

  const right = (): Cell => {
    // What the source has made of the figure since is of today, so it stands on this side.
    const today = known && !proven(known[metric]) ? growthText(known[metric]) : null
    const since: (Line | false)[] = [
      Boolean(today) && say(t('{report}来源现在写 {growth}，可能和当时公布的不一样', { report: known!.label, growth: today })),
      Boolean(known?.[metric].now && proven(known[metric])) && say(t('{report}后来改成 {growth}', { report: known!.label, growth: growthText({ growth: known![metric].now!.growth, words: null }) })),
    ]
    if (!latest) {
      const cover = market === 'CN' ? lanes.company.cover : lanes.events.cover
      const later = lanes.events.items.filter((item) => item.kind === 'R' && item.at.session > trade.last_day).at(-1)
      if (first && later) return cell(say(nameOf(later)), [
        [{ text: when(later.published) }, ...original(later, nameOf(later))], say(unproven), ...since,
      ])
      if (cover.state !== 'ok' || !covered(cover, trade.last_day, facts.to)) {
        return cell(say(t('后续财报没有取全')), since)
      }
      return known || (first && paper) ? cell(say(t('还没有更新的财报')), since) : EMPTY
    }
    const figure = growthText(latest[metric])
    const { now } = latest[metric]
    return cell(figure ? say(figure) : [], [
      first && from(latest),
      first && company.same_day.includes(latest.id) && say(t('先后不明')),
      now !== null && latest[metric].grade !== 'later' && say(t('后来改成 {growth}', { growth: growthText({ growth: now.growth, words: null }) })),
      ...since,
    ], true)
  }
  return { left: left(), right: right() }
}

function eventCells(trade: Trade, facts: Timeline): { left: Cell; right: Cell } {
  const { cover, items, minor } = facts.lanes.events
  const { known, known_other: others, after, after_other: othersAfter } = trade.events
  const events = new Map(items.map((item) => [item.id, item]))
  const list: Level = minor ? 2 : 0
  const more = (count: number): Line => [{ text: t('另有 {count} 条其他公告', { count }) }, ...TITLES(list)]
  const unnamed = (count: number): Line => [{ text: t('按标题没有认出重要的，另有 {count} 条其他公告', { count }) }, ...TITLES(list)]
  const shown = known.slice(0, 3).map((id) => events.get(id)).filter((item) => item !== undefined)
  const start = minusDays(trade.day, facts.rules.window_days)

  const complete = covered(cover, start, trade.last_day)
  const left = known.length
    ? cell(say(t('{count} 件', { count: known.length })), [
      ...shown.map((item): Line => [{ text: `${item.published.slice(5, 10)} ` }, { text: nameOf(item), url: sourceHref(item.url), about: item.title }]),
      others ? more(others) : known.length > shown.length && [{ text: t('看标题'), titles: 1 as Level }],
      !complete && MISSING(),
    ], true)
    : others ? cell(unnamed(others), [!complete && MISSING()]) : cell(complete ? say(trade.events.same_day.length ? t('没有别的公告') : t('没有公告')) : MISSING())

  const upToNow = cover.reason !== 'gap' && covered(cover, trade.last_day, cover.to ?? '')
  const right = after ? cell([{ text: t('之后 {count} 件', { count: after }) }, ...TITLES(1)], [!upToNow && MISSING()])
    : othersAfter ? cell(unnamed(othersAfter), [!upToNow && MISSING()]) : cell(upToNow ? say(t('没有公告')) : MISSING())
  return { left, right }
}

// ---------------------------------------------------------------------------------------------
// Under the picture, over it, and in the list of all announcements

/** What the picture shows of the time and of the trades. */
export interface Shown {
  /** Its first and last day. */
  from: string
  to: string
  /** Trades older than the prices reach. */
  early: number
  /** Trades of days without a price. */
  bare: number
}

/** Why a lane is not there, or ends early, and what else is not drawn. One sentence after the other; what he held at the start on lines of its own. */
export function underLines(facts: Timeline, shown: Shown | null): Line[] {
  const { kind, market, lanes, to } = facts
  const day = (value: string) => dayWords(value, to)
  const undrawn = shown && [
    shown.early > 0 && t('更早的 {count} 笔不在这 3 年里，没有画。', { count: shown.early }), shown.bare > 0 && t('有 {count} 笔的日子没有价格，没有画。', { count: shown.bare }),
  ]
  const held = facts.openings.map((item) => say(t('你的记录从 {day}开始，那时已经持有 {shares} {unit}，不知道是哪天买的，所以没有画。', {
    day: dayWords(item.day, ''), shares: fmtQty(item.shares), unit: unitOf(facts),
  })))
  const rest = [...(undrawn && undrawn.some(Boolean) ? [say(joined(undrawn))] : []), ...held]
  if (kind === 'fund') return [say(t('基金没有公司业绩和公司公告，这里只有价格和你的买卖。')), ...rest]
  const { cover: reports, figures } = lanes.company
  const { cover: notices, items, minor, other } = lanes.events
  const sentences: Line = []
  const add = (...line: Line) => {
    if (sentences.length && space()) sentences.push({ text: space() })
    sentences.push(...line)
  }
  if (kind === 'maybe_fund') add({ text: t('没有找到业绩公告，可能是基金。') })
  if (reports.reason === 'not_connected') {
    if (market !== 'CN') add({ text: market === 'HK' ? t('港股的业绩数字还没有接上。') : t('美股的业绩数字还没有接上。') })
  } else if (reports.reason === 'not_applicable') {
    // Said above.
  } else if (reports.to === null) add({ text: t('还没有取到财报，空着不代表没有。') })
  else if (reports.reason === 'gap') add({ text: t('{day}之后没有取到财报，空着不代表没有。', { day: day(reports.to) }) })
  else if (!figures.length && kind !== 'maybe_fund') add({ text: t('没有找到财报。') })
  if (notices.to === null) add({ text: t('还没有取到公告，空着不代表没有事。') })
  else {
    if (notices.reason === 'gap') add({ text: t('{day}之后没有取到公告，空着不代表没有事。', { day: day(notices.to) }) })
    if (!items.length && notices.from) {
      const span = { from: day(notices.from), to: day(notices.to) }
      const count = minor + other
      if (count) add({ text: t('从 {from}到 {to}按标题没有认出重要公告，另有 {count} 条', { ...span, count }) }, ...TITLES(minor ? 2 : 0), { text: t('。') })
      else add({ text: t('从 {from}到 {to}没有公告。', span) })
    }
    if (items.length && shown && notices.from && notices.from > shown.from) add({ text: t('{day}之前的公告没有取过，空着不代表没有事。', { day: day(notices.from) }) })
  }
  return sentences.length ? [sentences, ...rest] : rest
}

/** "下次公布业绩：…": a booked report comes on the evening before its day, as the morning brief has it. Null when no day is known. */
export function nextText(next: NextResults | null, today: string): string | null {
  if (!next?.day) return null
  const day = (value: string) => dayWords(value, today)
  const before = next.before && day(next.before)
  if (next.sure !== 'booked') {
    const why = before ? t('公司已公告董事会日期，改过期，原来是 {day}', { day: before }) : t('公司已公告董事会日期')
    return t('下次公布业绩：{when}（{why}）', { when: day(next.day), why })
  }
  const report = next.report ? REPORT[next.report] : t('定期报告')
  const evening = minusDays(next.day, 1)
  // Not seen on the evening before: then it comes on the day itself.
  if (evening < today) return t('下次公布业绩：{when}（{why}）', { when: day(next.day), why: t('{report}，已预约', { report }) })
  const why = before ? t('{report}，改过期：预约披露日 {day}，原来是 {before}', { report, day: day(next.day), before })
    : t('{report}，预约披露日 {day}，可能改期', { report, day: day(next.day) })
  return t('下次公布业绩：{when}（{why}）', { when: t('{day}晚上前后', { day: day(evening) }), why })
}

/** Under the list of announcements. */
export function sourceText(facts: Pick<Timeline, 'market' | 'to'>, cover: Cover): string {
  return joined([
    t('分类是程序按标题判断的，可能有错。来源：东方财富公告。'), cover.checked_at && t('最近一次查看：{moment}。', { moment: momentWords(cover.checked_at, facts.to) }),
    cover.reason === 'gap' && cover.to && t('{day}之后没有取到公告，空着不代表没有事。', { day: dayWords(cover.to, facts.to) }),
    facts.market === 'US' && t('内部人买卖和票据募集书这类文件没有收进来（424B、FWP、3、4、5、144）。'),
  ])
}

/** The title as a third party's text: its language for a screen reader, where the interface has another one. */
export const titleLang = (title: string) => (language() === 'en' && /[\u3400-\u9fff]/.test(title) ? 'zh-CN' : undefined)

export const lineText = (line: Line) => line.map((piece) => piece.text).join('')
