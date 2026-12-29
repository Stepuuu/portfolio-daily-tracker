// 按规则对账 in words and rows: the address, what this browser remembers, the sentence and the facts under it, the cells of the tables and
// how each amount was worked out. The amounts and their sums are the service's decimal strings. It compares with a rule the owner chose and
// wishes nothing: no text says what to do, and none blames him for a rule he did not have at the time. Pure TypeScript.
import { UNAVAILABLE, currencySymbol, fmtAmount, fmtNumber, fmtPct, fmtQty, fmtRate, type Shown } from '../../lib/format.ts'
import { stockName } from '../../lib/instrument.ts'
import { stockKey } from '../backtest/bars3.ts'
import { decAdd, decCmp, decMul, decSign, decSub } from '../ledger/decimal.ts'
import { CURRENCY_NAME, readView, writeView, type Part, type TradesView } from './model.ts'
import type {
  BuyRow, HeldOn, ListedRule, NotBoughtRow, NotJudged, PartName, RuleCheckPayload, RulesPayload, SaleRow, Side, Split, StockLine,
} from './ruleTypes.ts'
import { marketNames, spansText, startsWords } from '../myRule/rule.ts'
import type { MarketWord } from '../myRule/types.ts'
import { dayWords } from '../../lib/days.ts'
import { language, t, tc } from '../../lib/i18n.ts'

// ---------------------------------------------------------------------------------------------
// The address

/** The two halves of 交易复盘: against not trading at all, and against a rule. */
export type PageView = 'compare' | 'rule'

/** The half to show: the one of the address, else the one used last. */
export function pageView(params: URLSearchParams, last: PageView | null): PageView {
  const asked = params.get('view')
  return asked === 'rule' || asked === 'compare' ? asked : last ?? 'compare'
}

/** The address of the other half, with the period and the account as they are. It is always named, so that 后退 leads back to this one. */
export function switchView(params: URLSearchParams, view: PageView): URLSearchParams {
  const next = new URLSearchParams(params)
  next.set('view', view)
  return next
}

export interface RuleView extends TradesView {
  /** null: the one used last, or the one the service begins with. */
  rule: string | null
}

export const readRuleView = (params: URLSearchParams): RuleView => ({ ...readView(params), rule: params.get('rule') || null })

/** The address with these changes. The stocks he left out are never in it: an address is passed on, what he holds is not. */
export function writeRuleView(params: URLSearchParams, { rule, ...change }: Partial<RuleView>): URLSearchParams {
  const next = switchView(writeView(params, change), 'rule')
  if (rule) next.set('rule', rule)
  else if (rule === null) next.delete('rule')
  return next
}

// ---------------------------------------------------------------------------------------------
// What this browser remembers

type Store = Pick<Storage, 'getItem' | 'setItem'>

const VIEW_KEY = 'pdt.trades.view'
const RULE_KEY = 'pdt.trades.rule'

function browserStore(): Store | null {
  try {
    return globalThis.localStorage ?? null
  } catch {
    return null
  }
}

function kept(key: string, store: Store | null): string | null {
  try {
    return store?.getItem(key) ?? null
  } catch {
    return null
  }
}

function keep(key: string, value: string, store: Store | null) {
  try {
    store?.setItem(key, value)
  } catch {
    // Without storage the choice holds until the page is left.
  }
}

export function lastView(store: Store | null = browserStore()): PageView | null {
  const view = kept(VIEW_KEY, store)
  return view === 'rule' || view === 'compare' ? view : null
}

export const keepView = (view: PageView, store: Store | null = browserStore()) => keep(VIEW_KEY, view, store)

export interface RuleMemory {
  /** The rule used last. */
  rule: string | null
  /** The stocks he left out, for each rule. */
  skip: Record<string, string[]>
}

export function readMemory(store: Store | null = browserStore()): RuleMemory {
  try {
    const saved: unknown = JSON.parse(kept(RULE_KEY, store) ?? 'null')
    const { rule, skip } = (saved && typeof saved === 'object' ? saved : {}) as { rule?: unknown; skip?: unknown }
    const lists = skip && typeof skip === 'object' ? Object.entries(skip) : []
    return {
      rule: typeof rule === 'string' && rule ? rule : null,
      skip: Object.fromEntries(lists.flatMap(([id, tickers]) => (Array.isArray(tickers) && tickers.length ? [[id, tickers.filter((item) => typeof item === 'string')]] : []))),
    }
  } catch {
    return { rule: null, skip: {} }
  }
}

export const keepMemory = (memory: RuleMemory, store: Store | null = browserStore()) => keep(RULE_KEY, JSON.stringify(memory), store)

/** The memory with these stocks left out of one rule. */
export function leaveOut(memory: RuleMemory, rule: string, tickers: string[]): RuleMemory {
  const { [rule]: _, ...others } = memory.skip
  return { ...memory, skip: tickers.length ? { ...others, [rule]: [...tickers].sort() } : others }
}

/** The rule to compare with: the one of the address, whatever became of it; else the one used last, while it can be used; else the service's. */
export function ruleInUse(asked: string | null, last: string | null, answer: RulesPayload | undefined): string | null {
  if (asked || !answer) return asked
  return last !== null && answer.rules.some(({ id, reason }) => id === last && reason === null) ? last : answer.default
}

/**
 * What a rule is called in the list. 我的规则 has the days it held; the same rule laid over all trades is told apart from it, and his own from a
 * ready-made one of the same name, because the closed list shows no group.
 */
export function ruleName(rule: ListedRule, rules: ListedRule[], today: string): string {
  const { kind, name, sentence, until, spans } = rule
  if (kind === 'mine') {
    if (!spans?.length) return t('我的规则：{name}', { name })
    // One that was stopped stands under 用过的, with every time it was in use.
    return until ? t('{name}（{days}）', { name, days: spansText(spans, today) }) : t('我的规则：{name}（{days}）', { name, days: spansText(spans.slice(-1), today) })
  }
  if (rules.some((other) => other.kind === 'mine' && other.name === name && other.sentence === sentence)) return t('{name}（假如一直用它）', { name })
  return kind === 'own' && rules.some((other) => other.kind === 'ready' && other.name === name) ? t('{name}（我的）', { name }) : name
}

// ---------------------------------------------------------------------------------------------
// Prices on their way

/**
 * The stocks to download now: those the service names and this visit has not asked for yet, or only from a later day. One that failed is
 * left to the person (再试一次); `failed` has the names of the download, which knows American stocks as US:X. `asked` has the first day each was asked from; null is the download's own choice.
 */
export function stocksToFetch({ update }: Pick<RuleCheckPayload['quotes'], 'update'>, asked: ReadonlyMap<string, string | null>, failed: ReadonlySet<string>): string[] {
  if (!update) return []
  return update.tickers.filter((ticker) => {
    if (failed.has(stockKey(ticker))) return false
    if (!asked.has(ticker)) return true
    const from = asked.get(ticker)
    return update.start !== null && (from == null || update.start < from)
  })
}

/** Stocks with a figure, those left out aside. */
export const readyStocks = ({ stocks }: Pick<RuleCheckPayload, 'stocks'>) => stocks.filter(({ skipped, departed }) => !skipped && departed !== null).length

/** What could not be compared. While prices are on their way the stocks that wait for them are not refused, so they are not in it. */
export function notJudged({ not_judged, quotes }: Pick<RuleCheckPayload, 'not_judged' | 'quotes'>, coming: boolean): NotJudged[] {
  if (!coming) return not_judged
  const behind = new Set(quotes.behind.map(({ ticker }) => ticker))
  return not_judged.filter(({ ticker }) => !behind.has(ticker))
}

// ---------------------------------------------------------------------------------------------
// The answer

/**
 * What the page has to show: the answer; `waiting`: nothing is ready and prices are on their way; `unjudged`: nothing could be compared;
 * `skipped`: he left every stock out; `period`: no purchase in it; `nothing`: no trades at all; `begins`: his own rule has not seen a close yet.
 */
export type Stage = 'answer' | 'waiting' | 'unjudged' | 'skipped' | 'period' | 'nothing' | 'begins'

export function stageOf(data: RuleCheckPayload, coming: boolean): Stage {
  const { stocks, counts, quotes, range, rule } = data
  // 我的规则 before the close of its first session, or as long as he holds nothing: there is a rule, and nothing to compare yet.
  if (rule.kind === 'mine' && !stocks.length && !data.not_judged.length && !quotes.behind.length) return 'begins'
  if (!stocks.length && !data.not_judged.length && !quotes.behind.length) return range === 'all' ? 'nothing' : 'period'
  if (stocks.length && stocks.every(({ skipped }) => skipped)) return 'skipped'
  if (counts.judged) return 'answer'
  return coming && quotes.behind.length ? 'waiting' : 'unjudged'
}

/** Before the close of the first session of 我的规则: from when it counts, and what it looks after. */
export function beginsText({ rule, waiting }: Pick<RuleCheckPayload, 'rule' | 'waiting'>, today: string): { title: string; description: string } {
  const own = rule.spans?.at(-1)
  if (own?.until) return { title: t('规则停用了，没有可以核对的'), description: t('用过：{days}。', { days: spansText(rule.spans!, today) }) }
  const starts = waiting?.stocks ? startsWords(waiting.starts, today) : own ? spansText([own], today) : ''
  return {
    title: t('你的规则：{starts}算，那天收盘后来看', { starts }),
    description: waiting?.stocks ? t('现在拿着的 {count} 只从接手价算起。', { count: waiting.stocks }) : t('手里现在没有股票；以后买的，从买入价算起。'),
  }
}

/** How often he did not do what the rule asked. */
export const departures = ({ total: { parts } }: Pick<RuleCheckPayload, 'total'>) => parts.bought.count + parts.missed.count + parts.late.count + parts.early.count

/** The rule was not his when he traded: a ready-made one, or one saved after every departure. Then the page says 假如 and blames nobody. */
export const isHypothetical = (data: RuleCheckPayload) => data.rule.kind === 'ready' || (data.counts.before_rule > 0 && data.counts.before_rule === departures(data))

const MARK = '\u0000'

/** A sentence with amounts in it: `mark(0)` stands where the first one goes, so that each language has its own order. */
const mark = (place: number) => `${MARK}${place}${MARK}`

function told(sentence: string, amounts: { value: string; signed?: boolean }[] = []): Part[] {
  return sentence.split(MARK).flatMap((piece, index): Part[] => {
    if (index % 2 === 0) return piece ? [{ kind: 'text', text: piece }] : []
    const { value, signed = false } = amounts[Number(piece)] // exact-ok: a place in the list
    return [{ kind: 'amount', shown: fmtAmount(signed ? value : value.replace(/^-/, ''), 'CNY', { signed }), sign: decSign(value) ?? 0 }]
  })
}

const FULL_STOP = /[。.]$/
/** A reason inside a sentence that has its own full stop. */
const inside = (reason: string | null) => (reason ?? t('数据不全')).replace(FULL_STOP, '')

/** One sentence after the other, or null when there is none. */
const together = (...sentences: (string | null | false)[]) => sentences.filter(Boolean).join(language() === 'en' ? ' ' : '') || null

/** The rule is his and is younger than some of the departures, not all: only the others are something he did not keep to. */
const isMixed = (data: RuleCheckPayload) => !isHypothetical(data) && data.counts.before_rule > 0

/**
 * The one sentence: how often he departed from the rule, and what he has more or less than by following it from beginning to end. That is
 * the whole difference and never one of its parts: a rule that sells and is soon back loses by it what he, holding on, does not, and the
 * parts he can be asked about alone may have the other sign.
 */
export function answerSentence(data: RuleCheckPayload): Part[] {
  const { rule, to, total: { difference_cny: whole, reason }, counts: { before_rule: before } } = data
  const n = departures(data)
  const supposed = n > 0 && isHypothetical(data)
  const own = rule.kind === 'mine' ? inUse(rule, to) : null
  const what = supposed ? null : own ? (n ? t('{since}，你有 {n} 次没按规则做。', { since: own, n }) : t('{since}，{what}', { since: own, what: withoutDeparture(data) }))
    : !n ? withoutDeparture(data) : before ? t('规则存下以后，你有 {after} 次没按它做；存下之前还有 {before} 次和它不一样。', { after: n - before, before }) : t('你有 {n} 次没按规则做。', { n })
  if (!n && what) return told(what)
  const { departed_cny: departed, parts } = data.total
  if (n && !supposed && departed !== null && whole !== null && (parts.brief.count || parts.on_time.count || parts.due.count)) {
    const amounts = [{ value: departed, signed: true }]
    const lines = [t('偏离规则的买卖合计 {amount}。', { amount: mark(0) })]
    for (const kind of ['on_time', 'brief', 'due'] as const) {
      const part = parts[kind]
      if (!part.count || part.difference_cny === null) continue
      lines.push(t('{part}（{count}）差额 {amount}。', { part: partWord(kind), count: part.count, amount: mark(amounts.length) }))
      amounts.push({ value: part.difference_cny, signed: true })
    }
    lines.push(t('全部差额 {amount}。', { amount: mark(amounts.length) }))
    amounts.push({ value: whole, signed: true })
    return told(together(what, ...lines)!, amounts)
  }
  if (whole === null) return told(together(what, t('和完全照做差多少钱，现在算不出来：{reason}。', { reason: inside(reason) }))!)
  const sign = decSign(whole)
  const amount = mark(0)
  if (!sign) return told(together(what, n > 0 && (supposed ? t('和从头到尾都照这条规则做相比，你现在的结果一样。') : t('到现在，结果和完全照做一样。')))!)
  const less = sign < 0
  return told(together(what, supposed
    ? less ? t('和从头到尾都照这条规则做相比，你现在少拿了 {amount}。', { amount }) : t('和从头到尾都照这条规则做相比，你现在多拿了 {amount}。', { amount })
    : less ? t('到现在，你比完全照做少拿了 {amount}。', { amount }) : t('到现在，你比完全照做多拿了 {amount}。', { amount }))!, [{ value: whole }])
}

/** His standing rule counts from its first session, and says from which; begun again or stopped it names every time it was in use. */
function inUse({ spans, saved_at: saved }: RuleCheckPayload['rule'], to: string | null): string | null {
  const known = spans?.length ? spans : saved ? [{ from: saved, until: null }] : []
  if (!known.length) return null
  const today = to ?? known[0].from
  return known.length === 1 && known[0].until === null ? t('从 {since}定下规则起', { since: dayWords(known[0].from, today) }) : t('按规则的日子里（{days}）', { days: spansText(known, today) })
}

/** What there was instead. That the rule was out for a day or two while he held on is said: he did not do that as the rule did. */
function withoutDeparture({ rule, total: { parts: { on_time: onTime, brief, due } }, counts, purchases, within, to }: RuleCheckPayload): string {
  return together(
    brief.count > 0 && t('规则卖出过 {count} 次，都在 {within} 个交易日以内又买回，你一直拿着。', { count: brief.count, within }),
    (onTime.count > 0 || (purchases?.asked ?? 0) > 0) && (brief.count ? t('其他核对过的买卖都和规则一样。') : t('核对过的买卖都和规则一样。')),
    due.count > 0 && t('规则刚要求卖，还没过 {within} 个交易日。', { within }),
    // Without the older purchases the short sentence would not be true for all he holds.
  ) ?? (rule.kind === 'mine' ? t('规则还没有要求过你卖。') : counts.older ? t('到 {to} 为止，这段时间买的规则还没有要求你卖。', { to: to ?? '—' }) : t('到 {to} 为止，规则还没有要求你卖。', { to: to ?? '—' }))
}

const DEPARTURES: SaleRow['status'][] = ['early', 'late', 'missed']

/** The first departure in words, sales before purchases; of a rule that came later the first one since then. null when there is none. */
export function firstSentence(data: RuleCheckPayload): string | null {
  const { first, rows, bought, total: { parts } } = data
  if (!first) return null
  const mixed = isMixed(data)
  const row = mixed ? rows.find(({ status, counted, before_rule }) => counted && !before_rule && DEPARTURES.includes(status))
    : rows.find(({ id }) => first.kind === 'sale' && id === first.id)
  if (row) return isHypothetical(data) ? supposedSale(row) : firstSale(row, mixed)
  const buy = mixed ? bought.find(({ before_rule }) => !before_rule) : bought.find(({ id }) => id === first.id)
  if (!buy) return null
  const values = { count: parts.bought.count, day: buy.day, name: stockName(buy.name, buy.ticker), quantity: fmtQty(buy.quantity) }
  const held = rows.filter(({ counted, status }) => !counted && status === 'missed').length
  return together(
    mixed ? t('买入有 {count} 次和规则不同，规则存下以后的第一次是 {day} 买入{name} {quantity} 股。', values)
      : t('买入有 {count} 次和规则不同，最早是 {day} 买入{name} {quantity} 股。', values),
    held > 0 && t('其中 {held} 批规则后来已经要求卖，你还拿着，盈亏算在买入里。', { held }),
  )
}

function firstSale(row: SaleRow, mixed: boolean): string {
  const lead = mixed ? t('规则存下以后，第一次没按它卖：') : t('第一次没按规则卖：')
  const values = { lead, name: stockName(row.name, row.ticker), quantity: fmtQty(row.shares.actual), ruleDay: row.rule.day ?? row.day, day: row.actual.day ?? row.day }
  if (row.status === 'early') return t('{lead}{day} 卖出{name} {quantity} 股，规则那时还没有要求卖。', values)
  if (row.actual.day) return t('{lead}{name}，规则 {ruleDay} 要求卖，你 {day} 才卖。', values)
  return row.again ? t('{lead}{name}，规则 {ruleDay} 要求卖，有 {quantity} 股你一直拿着。', values) : t('{lead}{name}，规则 {ruleDay} 要求卖，有 {quantity} 股你还拿着。', values)
}

/** The same without a reproach, and as an example: the rule may have been out and back before. */
function supposedSale(row: SaleRow): string {
  const values = { name: stockName(row.name, row.ticker), quantity: fmtQty(row.shares.actual), ruleDay: row.rule.day ?? row.day, day: row.actual.day ?? row.day }
  if (row.status === 'early') return t('比如{name}：你 {day} 卖了 {quantity} 股，规则那时还不会卖。', values)
  if (row.actual.day) return t('比如{name}：规则会在 {ruleDay} 卖，你是 {day} 卖的。', values)
  return row.again ? t('比如{name}：规则会在 {ruleDay} 卖，有 {quantity} 股你一直拿着。', values) : t('比如{name}：规则会在 {ruleDay} 卖，有 {quantity} 股你还拿着。', values)
}

/** Over the sentence, when most of what he has could not be compared; null when it is the smaller half. */
export function mostlyUnjudged(data: RuleCheckPayload, coming: boolean): string | null {
  const count = notJudged(data, coming).length
  const { judged } = data.counts
  return count > judged ? t('能核对的只有 {judged} 批，另外 {count} 项没法核对，原因在最下面。', { judged, count }) : null
}

/** The one line under the sentence: how much was compared, up to when, and what was not. Everything else is in `answerNotes`. */
export function groundLine(data: RuleCheckPayload, coming: boolean): string {
  const { counts: { judged }, to, later, waiting } = data
  const refused = mostlyUnjudged(data, coming) ? 0 : notJudged(data, coming).length
  const doubted = pricesInDoubt(data).length
  const figures = answerFigures(data)
  const begins = waiting?.stocks ? Object.keys(waiting.starts) as MarketWord[] : []
  const pieces = [
    // One part alone needs no figures of its own: it is the whole difference.
    figures.length === 1 && decCmp(figures[0].value, data.total.difference_cny) === 0 && t('都来自「{part}」（{note}）', { part: figures[0].label, note: figures[0].note }),
    t('核对了 {judged} 批持股，到 {to} 收盘', { judged, to: to ?? '—' }),
    later.length > 0 && t('刚记的 {count} 笔买卖，等收盘价出来再核对', { count: later.length }),
    begins.length > 0 && t('{markets}还没开始算', { markets: marketNames(begins) }),
    refused > 0 && t('{count} 项没有核对', { count: refused }),
    doubted > 0 && t('{count} 只的行情有疑点', { count: doubted }),
  ]
  return t('{reason}。', { reason: pieces.filter(Boolean).join(t('；')) })
}

/** That he did not have this rule when he traded, or not for all of it: it stays in sight, because it changes how the sentence is read. */
export function notHisLine({ rule, counts: { before_rule: count } }: Pick<RuleCheckPayload, 'rule' | 'counts'>): string | null {
  if (rule.kind === 'ready') return t('这是现成的规则，不是你当时给自己定的，只能当参照。')
  return rule.kind === 'own' && count && rule.saved_at ? t('规则是 {day} 存下的，之前的 {count} 次只是往回看，不算你没守规则。', { day: rule.saved_at, count }) : null
}

/** 怎么算的: what the sentence and the figures rest on and what they leave out, one thing after the other, the first departure in front. */
export function answerNotes(data: RuleCheckPayload): Part[][] {
  const { rule, counts, from, to, to_oldest: oldest, stocks, within, funds, proof, total: { parts, difference_cny: whole } } = data
  const skipped = stocks.filter((stock) => stock.skipped).length
  const departed = departedLine(data)
  return [
    firstSentence(data),
    from && t('只看 {from} 起买入的；更早买、这段时间才卖的不在里面。', { from }),
    rule.kind === 'mine' && t('规则开始时就拿着的，从接手价（开始前最后一个收盘价）算起，不看原来的成本。规则改过的话，每一天都按那天的写法算。'),
    together(t('每买一次算一批持股。'), oldest !== null && oldest !== to && t('各只股票算到各自最近的收盘，最早的是 {oldest}。', { oldest })),
    counts.estimated > 0 && t('这些持股的买卖里，有 {estimated} 笔来自账本之前的每日快照，按当日收盘价估算，费用两边都没有算。', { estimated: counts.estimated }),
    skipped > 0 && t('只看了 {left} 只，你去掉了 {skipped} 只。', { left: stocks.length - skipped, skipped }),
    departed,
    parts.brief.count > 0 && t('「规则很快又买回」：规则卖了，{within} 个交易日以内又买回，你一直拿着。', { within }),
    parts.on_time.count > 0 && t('「按时卖」的差额，只来自成交的日子和价格。'),
    parts.due.count > 0 && t('「规则刚要求卖」：还没过 {within} 个交易日，不算你没卖。', { within }),
    counts.holding > 0 && t('还有 {holding} 批，你和规则现在都拿着。', { holding: counts.holding }),
    whole !== null && currencyLine(data),
    together(...otherPurchases(data)),
    counts.not_bought > 0 && t('规则要求买、你没买的有 {count} 次，不知道会买多少，没有算在里面。', { count: counts.not_bought }),
    rule.entry_reason && t('{reason}。', { reason: inside(rule.entry_reason) }),

    funds && FUNDS(),
    together(
      proof.checked > 0 && t('合计和每笔的说法都用另一套程序从账本重新算过一遍，结果一致。'),
      proof.withheld > 0 && t('{withheld} 只股票两种算法对不上，没有给出金额。', { withheld: proof.withheld }),
    ),
  ].flatMap((note) => (note ? [typeof note === 'string' ? told(note) : note] : []))
}

export const FUNDS = () => t('场外基金只记了总金额，没有每笔的价格，不在核对范围里。')

/** Stocks whose stored prices the data checks warn of. Their figures count, so what is wrong with them has to be said. */
export const pricesInDoubt = ({ stocks }: Pick<RuleCheckPayload, 'stocks'>) => stocks.filter(({ skipped, doubt }) => !skipped && doubt !== null)

export interface Figure {
  /** The part its rows are of. */
  part: PartName
  label: string
  value: string | null
  note: string
}

/** What a part is called, wherever it stands. */
export const partWord = (part: PartName): string => ({
  missed: t('没卖'), late: t('卖晚了'), early: t('卖早了'), bought: t('买入和规则不同'), brief: t('规则很快又买回'), on_time: t('按时卖'), due: t('规则刚要求卖'),
}[part])

const PARTS: PartName[] = ['missed', 'late', 'early', 'bought', 'brief', 'on_time', 'due']

/** The parts that come to something, or cannot be worked out. They add up to the difference of the sentence, which is told once. */
export function answerFigures({ total: { parts } }: Pick<RuleCheckPayload, 'total'>): Figure[] {
  return PARTS.filter((part) => (parts[part].difference_cny === null ? parts[part].count : decSign(parts[part].difference_cny))).map((part) => {
    const { count, difference_cny: value } = parts[part]
    // His own trades are counted as such, what only the rule did as times.
    return { part, label: partWord(part), value, note: ['missed', 'brief', 'due'].includes(part) ? tc('rule', '{count} 次', { count }) : t('{count} 笔', { count }) }
  })
}

/** What the departures alone come to, while the whole has more in it: the figure to look at for how well he kept to the rule. */
export function departedLine({ total: { departed_cny: departed, difference_cny: whole }, purchases }: RuleCheckPayload): Part[] | null {
  if (departed === null || whole === null || decCmp(departed, whole) === 0) return null
  const amount = mark(0)
  return told(purchases ? t('其中没卖、卖晚了、卖早了和买入不同，合起来是 {amount}。', { amount }) : t('其中没卖、卖晚了和卖早了，合起来是 {amount}。', { amount }), [{ value: departed, signed: true }])
}

/** The sums by currency, when they say more than the figures in CNY: several currencies, or one without a rate. */
export function currencyLine({ total, stocks }: RuleCheckPayload): string | null {
  const { by_currency: sums } = total
  const list = t('分币种：{list}', { list: sums.map(({ currency, difference }) => `${currency} ${fmtNumber(difference, { signed: true })}`).join(' · ') })
  if (total.difference_cny !== null) return sums.length > 1 ? list : null
  const missing = [...new Set(stocks.filter((stock) => !stock.skipped && stock.difference !== null && stock.difference_cny === null).map(({ currency }) => currency))]
  return [sums.length > 0 && list, missing.length > 0 && t('没有可用的 {currency} 汇率，合计先不给出。', { currency: missing.join(t('、')) })].filter(Boolean).join(t('；')) || null
}

export const stocksLabel = (stocks: number, skipped: number) => (skipped ? t('去掉了 {skipped} 只', { skipped }) : t('全部 {stocks} 只', { stocks }))

// ---------------------------------------------------------------------------------------------
// Rows

/** Asked for and not sold. */
const isOpen = ({ status, again }: SaleRow) => !again && (status === 'missed' || status === 'due')

/** Still held although the rule asks for a sale: the panel that answers before the page is read any further. What was asked for before the rule was stopped is not in it. */
export const heldRows = ({ rows }: Pick<RuleCheckPayload, 'rows'>) => rows.filter((row) => isOpen(row) && !row.ended)

export type SalePart = Exclude<PartName, 'bought'>
const SALE_PARTS: SalePart[] = ['missed', 'late', 'early', 'brief', 'on_time', 'due']

/** The parts of the sales that have rows: what the table can be narrowed to. */
export const saleParts = ({ total: { parts } }: Pick<RuleCheckPayload, 'total'>) => SALE_PARTS.filter((part) => parts[part].count > 0)

/** Sales unlike the rule's that are not in the table above; or, of one part, exactly the rows its figure is made of, wherever they stand else. */
export function saleRows({ rows }: Pick<RuleCheckPayload, 'rows'>, only: SalePart | null = null): SaleRow[] {
  if (only) return rows.filter(({ status, counted }) => counted && status === only)
  return rows.filter((row) => ['late', 'early', 'brief'].includes(row.status) || (row.status === 'missed' && row.again !== null) || (isOpen(row) && Boolean(row.ended)))
}

/** Which of the tables of the sales has this row, beside the one it shows now. */
export const partWith = (data: Pick<RuleCheckPayload, 'rows'>, row: SaleRow, only: SalePart | null): SalePart | null =>
  (saleRows(data, only).includes(row) ? only : saleRows(data).includes(row) ? null : row.status)

/** Over the rows of one part: why they may be more than its figure counts, and that they come to it. */
export function partSum(data: Pick<RuleCheckPayload, 'rows' | 'total'>, only: SalePart): Part[] {
  const { difference_cny: value } = data.total.parts[only]
  const rows = saleRows(data, only).length
  if (value === null) return told(t('每批买入一行，共 {rows} 行。', { rows }))
  return told(t('每批买入一行，共 {rows} 行，合计 {amount}。', { rows, amount: mark(0) }), [{ value, signed: true }])
}


const PLACES = 4

/** A price as it is recorded, with the sign of another currency than CNY; one that comes from a calculation keeps its digits one tap away. */
export function plainPrice(value: string | null, currency = 'CNY'): Shown {
  if (value === null) return { text: UNAVAILABLE }
  const sign = inOther(currency) ? currencySymbol(currency) : ''
  if ((value.split('.')[1] ?? '').length <= PLACES) return { text: sign + fmtQty(value) }
  return { text: sign + fmtRate(value).text.replace(/\.?0+$/, ''), full: sign + fmtQty(value) }
}

const inOther = (currency: string) => currency !== 'CNY'
const price = (value: string | null, currency?: string) => plainPrice(value, currency).text
const at = (day: string, value: string | null, currency: string) => `${day} @ ${price(value, currency)}`
const boughtBack = (again: { day: string; price: string }, currency: string) => t('{at} 又买回', { at: at(again.day, again.price, currency) })

/** Which of his purchases a row is about: three of one stock on one day look the same but for it. */
export const purchaseText = ({ buy: { day } }: Pick<SaleRow, 'buy'>) => (day ? t('{day} 买入', { day }) : t('记录开始时就有'))

export function statusWord({ status, again, sessions }: SaleRow): string {
  if (status === 'early' && again) return t('卖了又买回')
  return status === 'late' && sessions ? t('卖晚了 {sessions} 个交易日', { sessions }) : partWord(status)
}

/** What stands in 比照做: the difference in CNY, so that the rows add up to the figures over them, or in the stock's own currency while there is no rate. */
export function comparedAmount(own: string | null, cny: string | null, currency: string): { value: string; currency: string } | null {
  if (cny !== null) return { value: cny, currency: 'CNY' }
  return own === null ? null : { value: own, currency }
}

/** When and at what price the rule sells. */
export const askedText = ({ rule, day, currency }: SaleRow) => (rule.day ? at(rule.day, rule.price, currency) : t('{day} 起，还没有成交', { day: rule.decided ?? day }))

/** What the rule did, a line for each step. */
export function ruleCell(row: SaleRow): string[] {
  const { rule, again, currency } = row
  if (!rule.decided) return [again ? t('一直拿着') : t('还没有要求卖')]
  return [askedText(row), ...(again?.by === 'rule' ? [boughtBack(again, currency)] : [])]
}

/** What he did. Between the two sides the shares may have been split: then their prices cannot be compared as they stand. */
export function yourCell({ actual, shares, again, currency }: SaleRow): string[] {
  const quantity = fmtQty(shares.actual)
  const split = decCmp(shares.rule, shares.actual) === 0 ? [] : [t('中间拆过股或送过股')]
  if (!actual.day) return [again ? t('{quantity} 股一直拿着', { quantity }) : t('{quantity} 股还拿着', { quantity }), ...split]
  return [t('{day} · {quantity} 股 @ {price}', { day: actual.day, quantity, price: price(actual.price, currency) }), ...(again?.by === 'own' ? [boughtBack(again, currency)] : []), ...split]
}

/** How long ago the rule asked, counted to the last close. */
export function passedText({ status, sessions, rule }: SaleRow, within: number): string {
  if (!rule.day) return t('还没到，是下一个交易日')
  if (sessions === 0) return t('就是最近一个交易日')
  if (sessions === null) return UNAVAILABLE
  return status === 'due' ? t('{sessions} 个交易日，还在 {within} 个交易日以内', { sessions, within }) : t('{sessions} 个交易日', { sessions })
}

/** Of each open row, by its id, the shares he has sold since the last close: the figures do not know that yet. */
export function soldSince(data: Pick<RuleCheckPayload, 'later' | 'rows'>): Map<string, { quantity: string; day: string }> {
  const sold = new Map<string, { left: string; day: string }>()
  for (const { side, ticker, account, quantity, day } of data.later) {
    if (side !== 'sell') continue
    const known = sold.get(`${ticker}|${account}`)
    sold.set(`${ticker}|${account}`, { left: decAdd(known?.left ?? '0', quantity) ?? quantity, day })
  }
  const out = new Map<string, { quantity: string; day: string }>()
  // As the service deals a sale out: what is asked for in time first, the earliest day first.
  const rows = heldRows(data).sort((a, b) => Number(b.status === 'due') - Number(a.status === 'due') || (a.rule.day ?? '9999').localeCompare(b.rule.day ?? '9999')) // exact-ok: an order
  for (const { id, ticker, account, shares } of rows) {
    const trade = sold.get(`${ticker}|${account}`)
    if (!trade || decSign(trade.left) !== 1) continue
    const quantity = decCmp(trade.left, shares.actual) === -1 ? trade.left : shares.actual
    out.set(id, { quantity, day: trade.day })
    trade.left = decSub(trade.left, quantity) ?? '0'
  }
  return out
}

/** "200 股，10 月 27 日已记卖出，收盘后核对", or how many of them. */
export function heldText({ shares: { actual } }: SaleRow, sold: { quantity: string; day: string } | undefined): string[] {
  const all = t('{quantity} 股', { quantity: fmtQty(actual) })
  if (!sold) return [all]
  return [all, decCmp(sold.quantity, actual) === 0 ? t('{day} 已记卖出，收盘后核对', { day: sold.day }) : t('其中 {quantity} 股 {day} 已记卖出，收盘后核对', { quantity: fmtQty(sold.quantity), day: sold.day })]
}

export function whyBought({ why, last_signal: last, sessions, rule }: BuyRow): string {
  if (why === 'late') return t('规则 {day} 就要求买，你晚了 {sessions} 个交易日', { day: rule?.day ?? '—', sessions: sessions ?? '—' })
  if (why === 'adding') return t('规则手里还有货，不会再买')
  if (why === 'cooldown') return t('规则刚卖出，还在间隔期')
  if (why === 'sold_since') return last ? t('买入条件上一次成立是 {last}，那时规则手里还有货，后来才卖出', { last }) : t('规则手里本来就有货，后来卖出了，买入条件没有再成立过')
  return last && sessions !== null ? t('那几天买入条件都不成立；上一次成立是 {last}，在 {sessions} 个交易日之前', { last, sessions }) : t('那几天买入条件都不成立')
}

/** The purchases that are in no row of the table of those unlike the rule. */
export function otherPurchases({ purchases }: Pick<RuleCheckPayload, 'purchases'>): string[] {
  if (!purchases) return []
  const { asked, back, unknown } = purchases
  return [
    t('买入里，规则要求的有 {asked} 笔。', { asked }),
    ...(back ? [t('{back} 笔是把卖掉的买回来，算在卖出里。', { back })] : []),
    ...(unknown ? [t('{unknown} 笔说不准：期初那部分股票规则可能还拿着，先按规则要求的算。', { unknown })] : []),
  ]
}

export const notBoughtSale = ({ sold, sold_price: value, last_close: close, currency }: NotBoughtRow) => (sold ? at(sold, value, currency) : t('还拿着，收盘 {price}', { price: price(close, currency) }))
export const changeText = ({ change_pct: change }: NotBoughtRow) => fmtPct(change, { signed: true })

/** "示例地产 · 长期账户 · 300 股". */
export const notJudgedName = ({ name, ticker, account, quantity }: NotJudged) =>
  [stockName(name, ticker), account, quantity !== null && t('{quantity} 股', { quantity: fmtQty(quantity) })].filter(Boolean).join(' · ')

/** The mark for a trade from before the rule. Where every departure is one, the sentence and its warning have said so for all of them. */
export const marksOld = (data: RuleCheckPayload) => !isHypothetical(data)

// ---------------------------------------------------------------------------------------------
// How it was worked out

export interface WorkLine {
  /** Whose line it is; '' goes on with the one above. */
  who: string
  text: string
  /** "1,000 × 9.35 = 9,350.00 − 费用 9.77 =" and the result, which is the figure to look at. */
  steps?: string
  result?: string
  notes?: string[]
}

type StockClose = Pick<StockLine, 'last_day' | 'last_close'>

const money = (value: string | null) => fmtNumber(value)
const nothing = (value: string | null) => !decSign(value)

/** gross − fee + dividends − tax, without the parts that are zero or not known. `bought`: the fee was paid on top. */
function sum(shares: string, value: string | null, side: Omit<Side, 'price'>, bought = false): Pick<WorkLine, 'steps' | 'result'> {
  if (side.gross === null || side.net === null) return {}
  const terms = [
    !nothing(side.fee) && (bought ? t('+ 费用 {amount}', { amount: money(side.fee) }) : t('− 费用 {amount}', { amount: money(side.fee) })),
    !nothing(side.dividends) && t('+ 分红 {amount}', { amount: money(side.dividends) }),
    !nothing(side.tax) && t('− 红利税 {amount}', { amount: money(side.tax) }),
  ].filter(Boolean)
  const start = `${fmtQty(shares)} × ${price(value)} =`
  return { steps: terms.length ? `${start} ${money(side.gross)} ${terms.join(' ')} =` : start, result: money(side.net) }
}

/** shares × price + fee − dividends = cost. The product is left out when the shares changed on the way (a split) and it would not come out. */
function costSum(shares: string, value: string, fee: string | null, dividends: string | null, cost: string): Pick<WorkLine, 'steps' | 'result'> {
  const gross = decAdd(decSub(cost, fee ?? '0'), dividends ?? '0')
  const gap = decSub(decMul(shares, value), gross)
  const fits = gap !== null && decCmp(gap, '0.01') === -1 && decCmp(gap, '-0.01') === 1
  const terms = [!nothing(fee) && t('+ 费用 {amount}', { amount: money(fee) }), !nothing(dividends) && t('− 分红 {amount}', { amount: money(dividends) })].filter(Boolean)
  if (!fits) return { result: money(cost) }
  const start = `${fmtQty(shares)} × ${price(value)} =`
  return { steps: terms.length ? `${start} ${money(gross)} ${terms.join(' ')} =` : start, result: money(cost) }
}

const unitNote = (currency: string) => (inOther(currency) ? [t('以上金额单位是{currency}。', { currency: CURRENCY_NAME[currency] ?? currency })] : undefined)

/** The difference in the stock's own currency, and what it is in CNY. */
function resultLines(currency: string, steps: string, value: string | null, cny: string | null, reason: string | null): WorkLine[] {
  const known = inOther(currency)
  return [
    { who: t('差额'), text: '', steps, result: fmtNumber(value, { signed: true }), notes: unitNote(currency) },
    ...(known ? [{ who: '', text: cny === null ? t('还折不成人民币：{reason}。', { reason: inside(reason) }) : t('按现在的汇率折成人民币 {amount}', { amount: fmtAmount(cny, 'CNY', { signed: true }).text }) }] : []),
  ]
}

/** 我的规则: whether a sale in time was a good one. It is no part of the difference. `net`: what he has from the sale. */
function heldOnLines(held: HeldOn | null | undefined, net: string | null, inTime: boolean, currency: string): WorkLine[] {
  if (held === undefined || !inTime) return []
  if (held === null) return [{ who: '', text: t('按时卖的。卖了还不到 20 个交易日，还看不出卖得好不好。') }]
  return [{
    who: '', text: t('要是没卖，拿到 {day} 是 {amount}；你按时卖了，和那样比', { day: held.until, amount: money(held.net) }),
    steps: `${money(net)} − ${money(held.net)} =`, result: fmtNumber(held.difference, { signed: true }), notes: unitNote(currency),
  }]
}

const LEVELS = ['stop', 'target', 'trailing']

/** What the rule saw, and what it did: "2026-03-06 收盘 9.4，卖出条件 1：收盘价小于 9.5 → 2026-03-09 开盘 9.35 卖出". */
function decisionText({ rule }: SaleRow, close: string): string {
  const because = rule.because.join(t('；'))
  const { decided, day, reason } = rule
  const sold = day ? t('{day} 开盘 {price} 卖出', { day, price: price(rule.price) }) : t('还没有成交，{close}', { close })
  if (!LEVELS.includes(reason ?? '')) {
    const seen = [
      rule.close === null ? t('{day} 收盘', { day: decided }) : t('{day} 收盘 {price}', { day: decided, price: price(rule.close) }),
      ...rule.seen.map(({ label, value }) => t('{label} {value}', { label, value: price(value) })), because,
    ]
    return `${seen.join(t('，'))} → ${sold}`
  }
  const up = reason === 'target'
  if (day === decided) {
    const values = { day, price: price(rule.price), because }
    return up ? t('{day} 涨到 {price}，{because}，当天按这个价卖出', values) : t('{day} 跌到 {price}，{because}，当天按这个价卖出', values)
  }
  const values = { day: decided, price: price(rule.level ?? rule.close), because, sold }
  return up ? t('{day} 就涨到 {price}，{because}，当天卖不掉 → {sold}', values) : t('{day} 就跌到 {price}，{because}，一字跌停卖不掉 → {sold}', values)
}

const NO_FEE = () => t('这个账户里有估算的买卖，费用两边都没有算。')

/** What a stop, a target, a trailing line and a holding time count from, when that is not his purchase: without it the level fits no price on the page. */
function levelNote({ rule: { own, reason }, buy: { taken } }: SaleRow): string | null {
  if (!reason || reason === 'signal') return null
  if (!own) return !taken ? null : reason === 'max_hold' ? t('持有天数从规则开始那天算起。') : t('这个价位从接手价算起。')
  const values = { day: own.day, price: price(own.price) }
  return reason === 'max_hold' ? t('规则手里这些是它自己 {day} 按 {price} 买的，持有天数从那天算起。', values)
    : t('规则手里这些是它自己 {day} 按 {price} 买的，这个价位从那次算起。', values)
}

/** "2023-04-26 起 1 股变 1.8 股：规则那边的 100 股就是你这边的 180 股。" */
function splitNote(splits: Split[], shares?: { rule: string; actual: string }): string | null {
  if (!splits.length) return null
  const what = splits.map(({ day, ratio }) => t('{day} 起 1 股变 {ratio} 股', { day, ratio: fmtQty(ratio) })).join(t('，'))
  return shares && decCmp(shares.rule, shares.actual) !== 0
    ? t('{what}：规则那边的 {rule} 股就是你这边的 {actual} 股。', { what, rule: fmtQty(shares.rule), actual: fmtQty(shares.actual) }) : t('{reason}。', { reason: what })
}

/** The tax is at most a fifth of a dividend: more than that is tax on dividends that an earlier row has counted. */
const olderTax = ({ tax, dividends }: Omit<Side, 'price'>) =>
  (decCmp(decSub(decMul(tax, '5'), dividends), '0.05') === 1 ? [t('红利税按买入以来的全部分红算，前面几行已经算过的分红也在内。')] : [])

/** The day to which an open row counts, when 我的规则 ended there: the shares of that row are not followed any further. */
export const saleEnded = (row: SaleRow) => (row.ended && !row.again && (!row.actual.day || !row.rule.day) ? endedText(row.ended) : null)
export const buyEnded = (row: BuyRow) => (row.ended && row.parts.some(({ kind }) => kind === 'held') ? endedText(row.ended) : null)

/** "停用前：2026-03-02 到 2026-03-10", or only a stock that is left out since. */
function endedText({ day, from, until, stopped }: NonNullable<SaleRow['ended']>): string {
  if (!from || !until) return t('只算到 {day}', { day })
  return stopped ? t('停用前：{from} 到 {until}', { from, until }) : t('不归它管以前：{from} 到 {until}', { from, until })
}

/** A row of the sales, step by step: the purchase, the rule's side, his side, the difference. */
export function saleWorking(row: SaleRow, stock: StockClose | undefined): WorkLine[] {
  const { buy, rule, actual, again, shares, currency } = row
  const [lastDay, lastClose] = row.ended ? [row.ended.day, row.ended.close] : [stock?.last_day ?? '—', stock?.last_close ?? null]
  const estimated = rule.fee !== null || actual.fee !== null
  const valued = estimated ? t('按 {day} 收盘 {price} 算，费用是估算', { day: lastDay, price: price(lastClose) }) : t('按 {day} 收盘 {price} 算', { day: lastDay, price: price(lastClose) })
  const values = again && { day: again.day, price: price(again.price), fee: money(again.fee) }
  const whole = t('从那天起两边一样，所以只算到那天。')
  const ruleNotes = [
    ...(rule.decided && rule.decided === buy.day ? [t('买的那天卖出条件已经成立。')] : []),
    ...(values && again.by === 'rule' ? [(nothing(again.fee) ? t('规则 {day} 开盘 {price} 又买回，', values) : t('规则 {day} 开盘 {price} 又买回（费用 {fee} 已算在内），', values)) + whole] : []),
    ...(values && again.by === 'own' && row.counted ? [t('规则那边按 {price} 算。', values)] : []),
    ...[levelNote(row) ?? []].flat(), ...olderTax(rule),
  ]
  const ownNotes = [
    ...(values && again.by === 'own' ? [(nothing(again.fee) ? t('你 {day} 又按 {price} 买回，', values) : t('你 {day} 又按 {price} 买回（费用 {fee} 已算在内），', values)) + whole] : []),
    ...(values && again.by === 'rule' && row.counted ? [t('你这边按 {price} 算。', values)] : []),
    ...olderTax(actual),
  ]
  const split = splitNote(row.splits, shares)
  const quantity = fmtQty(shares.actual)
  const lines: WorkLine[] = [
    {
      who: tc('rule', '买入'),
      text: buy.taken ? t('规则开始时就拿着 {quantity} 股，按 {day} 收盘 {price} 接手', { quantity: fmtQty(buy.quantity), day: buy.taken.day, price: price(buy.taken.price) })
        : buy.day ? t('{day} 买入 {quantity} 股 @ {price}', { day: buy.day, quantity: fmtQty(buy.quantity), price: price(buy.price) })
        : t('记录开始时就有的 {quantity} 股，不知道哪天、多少钱买的', { quantity: fmtQty(buy.quantity) }),
    },
    {
      who: tc('rule', '规则'),
      text: rule.decided ? decisionText(row, valued) : again ? t('一直拿着') : t('还没有要求卖，{valued}', { valued }),
      ...sum(shares.rule, rule.price, rule), notes: ruleNotes,
    },
    {
      who: tc('rule', '你'),
      text: actual.day ? t('{day} 卖出 {quantity} 股 @ {price}', { day: actual.day, quantity, price: price(actual.price) })
        : again ? t('{quantity} 股一直拿着', { quantity }) : row.counted ? t('{quantity} 股还拿着，{valued}', { quantity, valued }) : t('{quantity} 股还拿着', { quantity }),
      ...sum(shares.actual, actual.price, actual), notes: ownNotes,
    },
  ]
  const grown = split ? [{ who: '', text: split }] : []
  if (!row.counted) return [...lines, ...grown, { who: '', text: t('规则没有要求过这笔买入，它赚的、亏的都算在「和规则不一样的买入」里，这里不再算一次。') }]
  const notes = [
    ...(rule.fee === null || actual.fee === null ? [NO_FEE()] : []),
    ...(rule.tax === null || actual.tax === null ? [t('不知道哪天买的，红利税两边都没有算。')] : []),
  ]
  return [
    ...lines, ...grown, ...notes.map((text) => ({ who: '', text })), ...resultLines(currency, `${money(actual.net)} − ${money(rule.net)} =`, row.difference, row.difference_cny, row.reason),
    ...heldOnLines(row.held_on, actual.net, row.status === 'on_time', currency),
  ]
}

/** A row of the purchases, step by step: what it cost, what became of it (or what the rule paid), the result. */
export function buyWorking(row: BuyRow): WorkLine[] {
  const { rule, shares, fee, cost, currency } = row
  const [quantity, whole, paid] = [fmtQty(shares), fmtQty(row.quantity), price(row.price)]
  const own: WorkLine = {
    who: tc('rule', '你'),
    text: decCmp(shares, row.quantity) === 0 ? t('{day} 买入 {quantity} 股 @ {price}', { day: row.day, quantity, price: paid })
      : t('{day} 买入 {whole} 股 @ {price}，其中 {quantity} 股算在这里，其余是把卖掉的买回来', { day: row.day, whole, quantity, price: paid }),
    ...costSum(shares, row.price, fee, null, cost),
  }
  const split = splitNote(row.splits)
  const unknown = [split, fee === null && NO_FEE()].flatMap((text) => (text ? [{ who: '', text }] : []))
  if (rule) {
    const text = t('{signal} 收盘{because} → {day} 开盘 {price} 买入', { signal: rule.signal, because: rule.because.length ? `${t('，')}${rule.because.join(t('；'))}` : '', day: rule.day, price: price(rule.price) })
    return [
      // Between the two purchases the shares may have been split: the rule's price goes with its own number of them.
      { who: tc('rule', '规则'), text, ...costSum(rule.quantity ?? shares, rule.price, rule.fee, rule.dividends, rule.cost) }, own, ...unknown,
      ...resultLines(currency, `${money(rule.cost)} − ${money(cost)} =`, row.result, row.result_cny, row.reason),
    ]
  }
  const parts = row.parts.map((part): WorkLine => {
    const values = { day: part.day, quantity: fmtQty(part.shares), price: price(part.price) }
    if (part.kind === 'rule') return { who: tc('rule', '规则'), text: t('{day} 才按 {price} 也买了 {quantity} 股，从那天起两边一样，所以只算到那天', values), ...sum(part.shares, part.price, part, true) }
    return {
      who: tc('rule', '你'),
      text: part.kind === 'sold' ? t('{day} 卖出 {quantity} 股 @ {price}', values)
        : part.fee === null ? t('{quantity} 股还拿着，按 {day} 收盘 {price} 算', values) : t('{quantity} 股还拿着，按 {day} 收盘 {price} 算，费用是估算', values),
      ...sum(part.shares, part.price, part),
    }
  })
  // Once the rule has bought these shares too, only what happened before is a difference.
  const later = row.parts.some(({ kind }) => kind === 'rule')
  return [
    own, { who: tc('rule', '规则'), text: later ? t('那天不会买') : t('没有买这一笔，所以它到现在赚的、亏的都算进来') }, ...parts, ...unknown,
    ...resultLines(currency, `${row.parts.map(({ net }) => money(net)).join(' + ')} − ${money(cost)} =`, row.result, row.result_cny, row.reason),
    // Only what is known: of the parts that were not sold in time there is nothing to say.
    ...row.parts.flatMap((part) => heldOnLines(part.held_on ?? undefined, part.net, true, currency)),
  ]
}
