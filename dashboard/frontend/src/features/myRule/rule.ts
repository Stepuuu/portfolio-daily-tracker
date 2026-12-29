// 我的规则 in words: what the rule asks for, what he did unlike it, and what he said about it. It repeats his own rule and wishes nothing:
// no text tells him to sell, and outside 按规则对账 none has an amount. A text may be read the next morning, so none says 今天. The figures
// are the service's decimal strings. Pure TypeScript.
import { dayWords, momentWords } from '../../lib/days.ts'
import { fmtQty } from '../../lib/format.ts'
import { language, t } from '../../lib/i18n.ts'
import { stockName } from '../../lib/instrument.ts'
import { currencyOf } from '../market/format.ts'
import { decMul, decSign } from '../ledger/decimal.ts'
import { plainPrice } from '../trades/rule.ts'
import type {
  Answerable, Deviation, GivenAnswer, LeftOut, MarketWord, MyRuleState, PreviewHolding, PurchaseCheck, QuietRequest, RulePreview, RuleRequest, Span, Starts, Unwatched, Version, VersionLine,
} from './types.ts'

/** Where every sentence leads that is about one trade: how it was worked out. */
export const MINE = 'mine'
export const MINE_HREF = `/trades?view=rule&rule=${MINE}`
/** Where the notification and the line on 今日 lead: the block with the reasons and 已经卖了，去记上, without any money. */
export const BLOCK_HREF = '/review'

const FULL_STOP = /[。.]$/
/** A reason inside a sentence that has its own full stop. */
const inside = (reason: string) => reason.replace(FULL_STOP, '')
/** One sentence after the other. */
export const sentences = (...parts: (string | null | false | undefined)[]) => parts.filter(Boolean).join(language() === 'en' ? ' ' : '')

interface Named { name: string; ticker: string }
const nameOf = ({ name, ticker }: Named) => stockName(name, ticker)
/** "示例电子、示例银行 等 4 只": the first ones, and how many there are. */
export const listed = (names: string[], most: number) =>
  (names.length > most ? t('{list} 等 {count} 只', { list: names.slice(0, most).join(t('、')), count: names.length }) : names.join(t('、')))
const priceOf = (value: string | null, { ticker }: Named) => plainPrice(value, currencyOf(ticker)).text

// ---------------------------------------------------------------------------------------------
// What the rule asks to sell

const LEVELS = ['stop', 'target', 'trailing']

/** A stock whose sale is asked for: one item, also with two accounts or two requests. */
export interface AskedStock { ticker: string; name: string; requests: RuleRequest[] }

export function askedStocks(requests: RuleRequest[]): AskedStock[] {
  const stocks = new Map<string, AskedStock>()
  for (const request of requests) {
    const stock = stocks.get(request.ticker)
    if (stock) stock.requests.push(request)
    else stocks.set(request.ticker, { ticker: request.ticker, name: request.name, requests: [request] })
  }
  return [...stocks.values()]
}

/** "长期账户，还有 600 股": what tells the requests of one stock apart. */
export function requestShares({ account, shares, sold_part: part }: RuleRequest): string {
  const values = { account, quantity: fmtQty(shares) }
  return part ? t('{account}，还有 {quantity} 股', values) : t('{account}，{quantity} 股', values)
}

/** The account and the shares belong to the title only while there is one request. */
export const requestTitle = (stock: AskedStock) => (stock.requests.length > 1 ? t('规则要求卖：{names}', { names: nameOf(stock) })
  : t('规则要求卖：{names}', { names: `${nameOf(stock)} · ${requestShares(stock.requests[0])}` }))

/** What was reached, on which day, and how long ago it was to be sold. */
function reachedText(request: RuleRequest, today: string): string {
  const { reason, level, because, sessions } = request
  const day = dayWords(request.decided, today)
  const values = { day, pct: level?.pct, line: priceOf(level?.line ?? null, request) }
  const what = level && reason === 'stop' ? t('{day}到了止损价 {line}', values) : level && reason === 'target' ? t('{day}到了止盈价 {line}', values)
    : level && reason === 'trailing' ? t('{day}从最高价回落 {pct}%，到了 {line}', values)
    : request.close === null || reason === 'max_hold' ? t('{day}收盘，{what}', { day, what: because.join(t('；')) })
    : t('{day}收盘 {close}，{what}', { day, what: because.join(t('；')), close: priceOf(request.close, request) })
  return sessions ? t('{what}，已经过了 {sessions} 个交易日。', { what, sessions }) : t('{reason}。', { reason: what })
}

/** Why it cannot be sold yet, or when it is to be; null once that day is there. */
function waitText({ wait, day, due_on: due }: RuleRequest, today: string): string | null {
  if (wait === 'limit') return t('一字跌停，那天卖不掉；能卖的那天开盘卖。')
  if (wait === 'halt') return t('停牌，卖不掉；复牌那天开盘卖。')
  if (wait === 'missing' && due) return t('{day}的收盘价还没有，可能停牌；能卖的那天开盘卖。', { day: dayWords(due, today) })
  if (day) return null
  return due ? t('按规则，{day}开盘卖。', { day: dayWords(due, today) }) : t('按规则，下一个交易日开盘卖。')
}

/** The shares of `decided` after the splits since then. */
const became = (request: RuleRequest) => (request.splits?.length ? request.splits.reduce((all, { ratio }) => decMul(all, ratio) ?? all, '1') : null)

/** Where the price is now against the line that was reached, and why it is said again after 想好了. */
function nowText(request: RuleRequest): string | null {
  const { now, reason, level, still, again } = request
  if (!now?.close) return null
  const pct = now.pct?.replace(/^-/, '') ?? null
  const side = decSign(now.pct ?? null)
  const split = became(request)
  const values = { close: priceOf(now.close, request), line: priceOf(level?.now ?? null, request), pct: again?.kind === 'fallen' ? again.pct : pct }
  const what = again?.kind === 'fallen' ? t('现在 {close}，从你上次说不按规则起又跌了 {pct}%', values)
    : again?.kind === 'later' ? t('现在 {close}，过了 20 个交易日，卖出条件还成立', values)
    : again ? t('现在 {close}，卖出条件又成立了', values)
    : pct === null && LEVELS.includes(reason) ? t('现在 {close}', values)
    : level && reason === 'stop' ? side === 0 ? t('现在 {close}，正在止损价上', values) : side === 1 ? t('现在 {close}，比止损价高 {pct}%', values) : t('现在 {close}，比止损价低 {pct}%', values)
    : level && reason === 'target' ? side === 0 ? t('现在 {close}，正在止盈价上', values) : side === 1 ? t('现在 {close}，比止盈价高 {pct}%', values) : t('现在 {close}，比止盈价低 {pct}%', values)
    : level && reason === 'trailing' ? side === 0 ? t('现在 {close}，正在回落线上', values) : side === 1 ? t('现在 {close}，比回落线高 {pct}%', values) : t('现在 {close}，比回落线低 {pct}%', values)
    : reason === 'max_hold' ? t('现在 {close}', values) : request.woken ? t('现在 {close}，卖出条件又成立了', values) : still ? t('现在 {close}，卖出条件还成立', values) : t('现在 {close}，卖出条件不成立了', values)
  if (!split) return t('{reason}。', { reason: what })
  const shares = level ? t('之后 1 股变成 {ratio} 股，那个价合现在的 {line}', { ...values, ratio: fmtQty(split) }) : t('之后 1 股变成 {ratio} 股', { ratio: fmtQty(split) })
  return t('{what}（{shares}）。', { what, shares })
}

/** The text of a request, two short sentences: what was reached and when, and where the price is now. All the rest is in `requestDetails`. */
export function requestLines(request: RuleRequest, today: string): string[] {
  const { problem } = request
  if (problem !== null) return [t('{day}规则要求卖，还没有了结。', { day: dayWords(request.decided, today) }), t('现在核对不了：{reason}。', { reason: inside(problem) })]
  return [reachedText(request, today), partsText(request, today) ?? waitText(request, today) ?? nowText(request)].filter((line): line is string => Boolean(line))
}

/** Shares that are not all to be sold on one day, while one of the days is still to come. */
function partsText({ parts, decided }: RuleRequest, today: string): string | null {
  if (!parts?.length || parts.every(({ day }) => day !== null)) return null
  return t('按规则，{parts}。', { parts: parts.map(({ day, shares }) => partText(day, shares, decided, today)).join(t('，')) })
}

function partText(day: string | null, shares: string, decided: string, today: string): string {
  const values = { quantity: fmtQty(shares), day: day ? dayWords(day, today) : '' }
  return !day ? t('{quantity} 股下一个交易日开盘卖', values) : day === decided ? t('{quantity} 股当天就该卖', values) : t('{quantity} 股 {day}开盘该卖', values)
}

/** When it was to be sold, and at what price. */
function dueText(request: RuleRequest, today: string): string | null {
  const { day, reason, decided } = request
  if (!day) return null
  const values = { day: dayWords(day, today), price: priceOf(request.price, request) }
  return day === decided && LEVELS.includes(reason) ? t('按规则，当天 {price} 就该卖。', values) : t('按规则，{day}开盘该卖（{price}）。', values)
}

/** 怎么算的 of a request: from which price its line counts, what the conditions read, when it was to be sold, and what is peculiar about it. */
export function requestDetails(request: RuleRequest, today: string): string[] {
  const { level, reason, seen, old_rule: old, bought_by_rule: asked, later_sale: later, parts, decided } = request
  const values = { pct: level?.pct, price: priceOf(level?.price ?? null, request) }
  return [
    level && (reason === 'trailing' ? t('从最高价 {price} 回落 {pct}% 算。', values)
      : reason === 'target' ? level.from === 'taken' ? t('止盈 {pct}%，从接手价 {price} 算。', values) : t('止盈 {pct}%，从买入价 {price} 算。', values)
      : level.from === 'taken' ? t('止损 {pct}%，从接手价 {price} 算。', values) : t('止损 {pct}%，从买入价 {price} 算。', values)),
    seen.length > 0 && t('{day}：{value}。', { day: dayWords(decided, today), value: seen.map(({ label, value }) => t('{label} {value}', { label, value: priceOf(value, request) })).join(t('，')) }),
    parts?.length ? t('不是同一天该卖：{parts}。', { parts: parts.map(({ day, shares }) => partText(day, shares, decided, today)).join(t('，')) }) : dueText(request, today),
    old && t('是 {day}以前的规则要求的。', { day: dayWords(old, today) }),
    !asked && t('这批买入规则本来就没有要求。'),
    later && t('之后又卖过，等收盘价出来再算。'),
  ].filter((line): line is string => Boolean(line))
}

/** Bought after the rule had asked for the sale: those shares are not in the request. */
export const addedText = ({ added }: RuleRequest, today: string) =>
  (added ? t('{day}又买的 {quantity} 股不在里面，从买入价另算。', { day: dayWords(added.day, today), quantity: fmtQty(added.shares) }) : null)

/** The same in one short piece: "3 月 6 日起，过了 1 个交易日". */
export function sinceText({ decided, day, sessions, wait, due_on: due }: RuleRequest, today: string): string {
  const values = { day: dayWords(decided, today), sessions }
  if (wait === 'limit') return t('{day}起，一字跌停卖不掉', values)
  if (wait === 'halt') return t('{day}起，停牌', values)
  if (wait === 'missing') return t('{day}起，可能停牌', values)
  if (!day && due) return t('{day}起，规则在 {due}开盘卖', { ...values, due: dayWords(due, today) })
  return sessions ? t('{day}起，过了 {sessions} 个交易日', values) : t('{day}起', values)
}

/** He has said 想好了 and nothing has woken it: it is not counted among what the rule asks for. */
const setAside = (request: RuleRequest) => !request.again && ends(request.id, standing(request))
/** New to him, or awake again, after 想好了 or after its condition was not true for a while: it stands first. */
const spelledOut = (request: RuleRequest) => request.new || Boolean(request.again) || Boolean(request.woken)

/** "规则要求卖 6 只：新的 4 只，以前的 2 只". */
export function requestsHead(stocks: AskedStock[]): string {
  const open = stocks.filter(({ requests }) => !requests.every(setAside))
  const count = open.length
  const fresh = open.filter(({ requests }) => requests.some(spelledOut)).length
  if (!fresh) return t('规则要求卖 {count} 只，都是以前的', { count })
  return fresh === count ? t('规则要求卖 {count} 只，都是新的', { count }) : t('规则要求卖 {count} 只：新的 {fresh} 只，以前的 {old} 只', { count, fresh, old: count - fresh })
}

// ---------------------------------------------------------------------------------------------
// What he said

/** The answer that counts. */
export const standing = ({ answers }: Pick<Answerable, 'answers'>): GivenAnswer | null => answers.at(-1) ?? null
/** "3 月 12 日：怕卖完又涨". */
export const answerText = ({ on, label }: GivenAnswer, today: string) => t('{day}：{label}', { day: dayWords(on, today), label })
/** 想好了 at a request: it is quiet for this time. The same word about a trade that is done ends nothing. */
export const ends = (subject: string, answer: GivenAnswer | null) => subject.startsWith('ask:') && answer?.code === 'on_purpose'

/** After 想好了: what makes the request speak again (core/my_rule/look.py). */
export function wakesText({ reason, level }: { reason: RuleRequest['reason']; level: { pct: string } | null }): string {
  if (level && (reason === 'stop' || reason === 'trailing')) return t('再跌 {pct}%，或者涨回去又跌破，会再说。', { pct: level.pct })
  if (reason === 'target') return t('跌回去又涨到，会再说。')
  return reason === 'max_hold' ? t('20 个交易日以后会再说。') : t('条件再次成立，或者过 20 个交易日还成立，会再说。')
}

// ---------------------------------------------------------------------------------------------
// The block of the evening

const order = (a: RuleRequest, b: RuleRequest) =>
  Number(spelledOut(b)) - Number(spelledOut(a)) || Number(b.in_time) - Number(a.in_time) || a.decided.localeCompare(b.decided) || a.ticker.localeCompare(b.ticker) || a.account.localeCompare(b.account) // exact-ok: an order

/**
 * The requests of the block: what is new or awake again, then those in time, then the longest open. One he has set aside with 想好了 stays
 * where it is until the next day, so that a wrong click can be taken back; `rest` are the others that are quiet.
 */
export function blockRequests({ requests, quiet }: Pick<MyRuleState, 'requests' | 'quiet'>, today: string): { shown: RuleRequest[]; rest: QuietRequest[] } {
  const now = (request: QuietRequest) => request.why === 'on_purpose' && standing(request)?.on === today
  return { shown: [...requests, ...quiet.filter(now)].sort(order), rest: quiet.filter((request) => !now(request)) }
}

/** Whether there is anything to say. What only rests makes no block. */
export function hasNews(state: Pick<MyRuleState, 'requests' | 'quiet' | 'news' | 'notes' | 'unwatched'>, today: string): boolean {
  return blockRequests(state, today).shown.length > 0 || state.news.length > 0 || state.notes.length > 0 || state.unwatched.some((stock) => stock.new)
}

const MARKETS: MarketWord[] = ['a_share', 'hk', 'us']
const MARKET: Record<MarketWord, string> = { a_share: t('A 股'), hk: t('港股'), us: t('美股') }
export const marketNames = (markets: MarketWord[]) => markets.map((market) => MARKET[market]).join(t('、'))

/** "到 3 月 13 日收盘", or each market with its own day. */
export function closesText(closes: MyRuleState['closes'], today: string): string | null {
  const known = closes.flatMap(({ market, to }) => (to ? [{ market, to }] : []))
  if (!known.length) return null
  if (new Set(known.map(({ to }) => to)).size === 1) return t('到 {day}收盘', { day: dayWords(known[0].to, today) })
  return t('到 {day}收盘', { day: known.map(({ market, to }) => `${MARKET[market]} ${dayWords(to, today)}`).join(t('、')) })
}

const because = (request: RuleRequest | null | undefined) => request?.because.join(t('；')) ?? ''

/** A trade unlike the rule, and the question. */
export function deviationText(trade: Deviation, today: string): string {
  const { code, sale, rule_day: ruleDay, last_signal: last } = trade
  const values = { day: dayWords(trade.day, today), name: nameOf(trade), quantity: fmtQty(trade.shares) }
  const what = trade.kind === 'sale' ? t('你 {day}卖了{name} {quantity} 股，规则还没有要求卖。', values)
    : trade.asks_sale ? because(sale) ? t('你 {day}买了{name} {quantity} 股，规则没有要求买，而且现在就满足卖出条件（{because}）。', { ...values, because: because(sale) })
      : t('你 {day}买了{name} {quantity} 股，规则没有要求买，而且现在就满足卖出条件。', values)
    : code === 'late' ? t('你 {day}买了{name} {quantity} 股，规则 {ruleDay}就买了，晚了 {sessions} 个交易日。', { ...values, ruleDay: ruleDay ? dayWords(ruleDay, today) : '—', sessions: trade.sessions })
    : code === 'adding' ? t('你 {day}买了{name} {quantity} 股，规则没有要求买：它手里还有货，不会再买。', values)
    : code === 'cooldown' ? t('你 {day}买了{name} {quantity} 股，规则没有要求买：它刚卖出，还在间隔期。', values)
    : code === 'sold_since' ? last ? t('你 {day}买了{name} {quantity} 股，规则没有要求买：买入条件上一次成立是 {last}，那时它手里还有货。', { ...values, last: dayWords(last, today) })
      : t('你 {day}买了{name} {quantity} 股，规则没有要求买：它手里本来就有货，后来卖出了，买入条件没有再成立过。', values)
    : t('你 {day}买了{name} {quantity} 股，规则没有要求买：那几天买入条件都不成立。', values)
  return sentences(what, t('当时怎么想的？'))
}

export const moreText = (count: number) => t('还有 {count} 笔和规则不一样，在按规则对账里看。', { count })
/** "示例地产、示例银行现在没法替你看着：…。", one line for each reason: before the first download that is every stock he holds. */
export function unwatchedLines(stocks: Pick<Unwatched, 'ticker' | 'name' | 'reason'>[]): string[] {
  const names = new Map<string, Set<string>>()
  for (const stock of stocks) names.set(stock.reason, (names.get(stock.reason) ?? new Set()).add(nameOf(stock)))
  return [...names].map(([reason, some]) => t('{name}现在没法替你看着：{reason}。', { name: listed([...some], 3), reason: inside(reason) }))
}
/** Under every list of requests: what it rests on, and that it decides nothing. */
export const restsOn = () => t('这是按账本里的持股看的，已经卖了的记上就好。规则是你自己定的，卖不卖由你决定。')

/** "示例电子 · 研究账户　1,000 股", and why it is quiet. */
export const requestName = (request: Named & { account: string }) => `${nameOf(request)} · ${request.account}`
export const quietText = (request: QuietRequest, today: string) => {
  const answer = standing(request)
  return request.why === 'on_purpose' && answer ? sentences(t('{reason}。', { reason: answerText(answer, today) }), wakesText(request))
    : t('{day}的卖出条件现在不成立，再成立会再说。', { day: dayWords(request.decided, today) })
}

// ---------------------------------------------------------------------------------------------
// The line on 今日

export interface AskLine { key: string; text: string; detail?: string }

/** One line for each stock whose sale is asked for; more than two are one line. */
export function askLines({ requests, news }: Pick<MyRuleState, 'requests' | 'news'>, today: string): AskLine[] {
  // What was just bought unlike the rule and is asked for already is named with the others.
  const stocks = new Map<string, { name: string; since: string }>()
  for (const { ticker, name, since } of [
    ...news.filter((trade) => trade.asks_sale).map((trade) => ({ ticker: trade.ticker, name: nameOf(trade), since: trade.sale ? sinceText(trade.sale, today) : t('{day}起', { day: dayWords(trade.day, today) }) })),
    ...[...requests].sort(order).map((request) => ({ ticker: request.ticker, name: nameOf(request), since: sinceText(request, today) })),
  ]) if (!stocks.has(ticker)) stocks.set(ticker, { name, since })
  if (stocks.size > 2) return [{ key: 'rule:asks', text: t('规则要求卖：{names}', { names: listed([...stocks.values()].map(({ name }) => name), 2) }) }]
  return [...stocks].map(([ticker, { name, since }]) => ({ key: `rule:${ticker}`, text: t('规则要求卖：{names}', { names: name }), detail: since }))
}

// ---------------------------------------------------------------------------------------------
// An answer, before the service has been asked again

/** The state with the answers of one subject. A request that speaks again leaves the quiet ones at once. */
export function withAnswers(state: MyRuleState, subject: string, answers: GivenAnswer[]): MyRuleState {
  const told = <T extends Answerable & { id: string }>(items: T[]) => items.map((item) => (item.id === subject ? { ...item, answers, ...('again' in item && { again: null }) } : item))
  const woken = ends(subject, standing({ answers })) ? [] : state.quiet.filter((request) => request.id === subject && request.why === 'on_purpose')
  return {
    ...state, news: told(state.news),
    requests: told([...state.requests, ...woken.map(({ why: _why, ...request }) => request)]),
    quiet: told(state.quiet.filter((request) => !woken.includes(request))),
  }
}

// ---------------------------------------------------------------------------------------------
// The strip on 按规则对账

/**
 * What the strip is about. offer: he has no rule yet; change: another rule is looked at than his own; chosen: that one is his already;
 * mine, stopped: his own is looked at.
 */
export type StripKind = 'offer' | 'change' | 'chosen' | 'mine' | 'stopped'

export function stripKind({ rule, next, versions }: Pick<MyRuleState, 'rule' | 'next' | 'versions'>, selected: { id: string; sentence: string } | undefined): StripKind | null {
  const latest = next ?? rule
  if (selected?.id === MINE) return latest ? 'mine' : versions.length ? 'stopped' : null
  if (!selected) return null
  if (!latest) return 'offer'
  return latest.sentence === selected.sentence ? 'chosen' : 'change'
}

/** The first day on which a version counts anywhere. */
export const firstDay = (starts: Starts) => Object.values(starts).sort()[0]

/**
 * The writings that ever held, newest first: without one that was replaced before its first session, and one line for a writing under which only
 * what is left out was changed.
 */
export function writings(versions: VersionLine[]): VersionLine[] {
  const held = versions.filter((line, place) => !place || MARKETS.some((market) => line.starts[market] < versions[place - 1].starts[market]))
  return held.filter((line, place) => {
    const older = held[place + 1]
    return !older || line.stopped || older.stopped || line.sentence !== older.sentence
  })
}

/** "3 月 2 日起", or each time it was in use: "11 月 16 日到 12 月 2 日，12 月 3 日起". */
export const spansText = (spans: Span[], today: string) => spans.map(({ from, until }) => {
  const values = { from: dayWords(from, today), until: until ? dayWords(until, today) : '' }
  return until === null ? t('{from}起', values) : until === from ? t('{from}一天', values) : t('{from}到 {until}', values)
}).join(t('，'))

/** "我的规则 3 月 2 日起，管着 2 只。", from when it was begun, whatever was changed since, and what comes after it. */
export function mineText({ rule, next, spans, holdings }: Pick<MyRuleState, 'rule' | 'next' | 'spans' | 'holdings'>, today: string): string {
  const latest = rule ?? next
  if (!latest) return ''
  // Only what is left out may have changed: the dialog of that shows it.
  const other = rule && next && next.sentence !== rule.sentence
  const values = { spans: spansText(spans?.length ? spans : [{ from: firstDay(latest.starts), until: null }], today), count: holdings.under }
  return sentences(
    (spans?.length ?? 0) > 1 ? t('我的规则：{spans}。管着 {count} 只。', values) : t('我的规则 {spans}，管着 {count} 只。', values),
    other && t('{starts}换成：{sentence}', { starts: startsWords(next.starts, today), sentence: next.sentence }),
  )
}

export const checkedText = ({ checked_at: checked }: Pick<MyRuleState, 'checked_at'>, today: string) =>
  (checked ? t('上次看是 {moment}。', { moment: momentWords(checked, today) }) : null)

export const stoppedText = ({ spans }: Pick<MyRuleState, 'spans'>, today: string) =>
  (spans?.length ? t('我的规则已经停用，用过：{spans}。', { spans: spansText(spans, today) }) : t('我的规则已经停用。'))

/**
 * 改规则: the file to open. The one the rule came from, also when he has changed it since without taking it; else the copy that was made for this
 * version before (`copy`), or one that says the same. null: a copy has to be made.
 */
export function fileToEdit({ source, sentence, name }: Pick<Version, 'source' | 'sentence' | 'name'>, rules: { id: string; kind: string; name: string; sentence: string }[], copy: string | null): string | null {
  const own = rules.filter(({ kind }) => kind === 'own')
  const numbered = (other: string) => other.startsWith(`${name} `) && /^\d+$/.test(other.slice(name.length + 1))
  return (own.find(({ id }) => id === source) ?? own.find(({ id }) => id === copy)
    ?? own.find((rule) => rule.sentence === sentence && (rule.name === name || numbered(rule.name))))?.id ?? null
}

/** A line of the history: the day on which he chose, changed or stopped it, and what it asked. `older`: the line before it. */
export function versionText({ confirmed_at: at, sentence, stopped }: VersionLine, older: VersionLine | undefined, today: string): string {
  const day = dayWords(at.slice(0, 10), today)
  return stopped ? t('{day}停用', { day }) : older && !older.stopped ? t('{day}换成：{sentence}', { day, sentence }) : t('{day}定下：{sentence}', { day, sentence })
}

/** The stocks whose sale the rule asks for now, said or resting: what stopping it leaves open. */
export function openAsks({ requests, quiet, news }: Pick<MyRuleState, 'requests' | 'quiet' | 'news'>): { count: number; fresh: number } {
  const all = [...news.flatMap(({ asks_sale: asks, sale, ticker }) => (asks ? [{ ticker, in_time: sale?.in_time ?? true }] : [])), ...requests, ...quiet]
  return { count: new Set(all.map(({ ticker }) => ticker)).size, fresh: new Set(all.filter(({ in_time: soon }) => soon).map(({ ticker }) => ticker)).size }
}

export function stopText(state: Pick<MyRuleState, 'requests' | 'quiet' | 'news'>): string {
  const { count, fresh } = openAsks(state)
  return sentences(
    t('停用以后不再提醒，以前的记录都还在。'), count > 0 && t('规则要求过、你还拿着的 {count} 只，也留在按规则对账里。', { count }),
    fresh > 0 && t('其中 {count} 只刚要求不久，3 个交易日以内卖掉算按时。', { count: fresh }),
    t('以后再定规则，从那时的收盘价重新算。'),
  )
}

// ---------------------------------------------------------------------------------------------
// The dialog

/**
 * "3 月 16 日起", and only when the markets begin on different days "下个交易日起（A 股、港股 3 月 16 日，美股 3 月 13 日晚上）". New York opens in the
 * evening here, so its day is said to be one.
 */
export function startsWords(starts: Partial<Starts>, today: string): string {
  const known = MARKETS.filter((market) => starts[market])
  const days = [...new Set(known.map((market) => starts[market]!))]
  if (days.length === 1) return t('{day}起', { day: dayWords(days[0], today) })
  const groups = days.map((day) => {
    const markets = known.filter((market) => starts[market] === day)
    const values = { markets: marketNames(markets), day: dayWords(day, today) }
    return markets.length === 1 && markets[0] === 'us' ? t('{markets} {day}晚上', values) : t('{markets} {day}', values)
  })
  return t('下个交易日起（{days}）', { days: groups.join(t('，')) })
}
export const startsText = (starts: Starts, today: string) => t('{reason}。', { reason: startsWords(starts, today) })

/** What goes on counting from before a change, of what the new rule still has; null when it has nothing of the kind. */
export function goesOnText(levels: NonNullable<RulePreview['rule']['levels']>): string | null {
  const has = (level: (typeof levels)[number]) => levels.includes(level)
  const parts = [
    has('stop') || has('target') ? t('{levels}还从原来的买入价或接手价算', { levels: [has('stop') && t('止损'), has('target') && t('止盈')].filter(Boolean).join(t('、')) }) : null,
    has('trailing') ? t('回落还从原来的最高价算') : null, has('max_hold') ? t('持有天数接着算') : null,
  ].filter(Boolean)
  return parts.length ? t('手里的股票：{parts}。', { parts: parts.join(t('，')) }) : null
}

/** Stocks, not rows: one that is held in two accounts is one. */
export const stocksUnder = (holdings: Pick<PreviewHolding, 'ticker' | 'under'>[]) => new Set(holdings.filter(({ under }) => under).map(({ ticker }) => ticker)).size

/** The head of the column of prices: with their day, when it is the same for all and known. */
export function takenHead(holdings: Pick<PreviewHolding, 'price' | 'day' | 'settled'>[], today: string): string {
  const taken = holdings.filter(({ price }) => price !== null)
  const days = new Set(taken.map(({ day }) => day))
  const [day] = days
  return days.size === 1 && day && taken.every(({ settled }) => settled) ? t('接手价（{day}收盘）', { day: dayWords(day, today) }) : t('接手价')
}

/** Closes that are not there yet: which day's will count. */
export function unsettledText(holdings: Pick<PreviewHolding, 'price' | 'day' | 'settled'>[], today: string): string | null {
  const days = [...new Set(holdings.flatMap(({ price, day, settled }) => (price !== null && day && settled === false ? [day] : [])))].sort()
  return days.length ? t('接手价以 {days}收盘价为准，现在写的是最近一个收盘价。', { days: days.map((day) => dayWords(day, today)).join(t('、')) }) : null
}

export const wouldAskText = ({ sessions, of, asked }: NonNullable<RulePreview['would_ask']>) =>
  t('假如 {sessions} 个交易日前就定了它，你现在拿着的 {of} 只里，它会要求卖 {asked} 只。', { sessions, of, asked })

/** The list with one of its entries put in or taken out. */
export const toggled = (list: string[], entry: string) => (list.includes(entry) ? list.filter((item) => item !== entry) : [...list, entry].sort())
export const sameLeftOut = (a: LeftOut, b: LeftOut) => [...a.accounts].sort().join('\n') === [...b.accounts].sort().join('\n') && [...a.tickers].sort().join('\n') === [...b.tickers].sort().join('\n')

/** The accounts to choose from: those that hold something, and those left out before. */
export const accountsOf = (holdings: Pick<PreviewHolding, 'account'>[], out: LeftOut) => [...new Set([...holdings.map(({ account }) => account), ...out.accounts])].sort()

// ---------------------------------------------------------------------------------------------
// Under the preview of a booking

/** The lines of the service, at most three, then how many more; and the stocks it has no prices for. */
export function beforeBuyLines({ lines, more, missing }: PurchaseCheck, events: { ticker?: string; name?: string }[]): string[] {
  const shown = lines.slice(0, 3).map(({ text }) => text)
  const left = more + lines.length - shown.length
  const names = missing.map((ticker) => stockName(events.find((event) => event.ticker === ticker)?.name, ticker))
  return [...shown, ...(left > 0 ? [t('还有 {count} 笔，规则也没有要求买。', { count: left })] : []), ...[...new Set(names)].map((name) => t('还没有{name}的行情，先看不了规则。', { name }))]
}
