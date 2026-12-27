// A strategy as rules, the way the form of 写策略 holds it: every number as it was typed, so that a half-typed one is never lost, and the
// conditions in groups that say 并且 or 或者 between them. `specOf` makes the RuleSpec that is checked, run and saved, together with the place
// of every part in it, because the service names what is wrong by its JSON pointer. Pure TypeScript so node tests can load it.
import { t, tc } from '../../lib/i18n.ts'
import type { Condition, IndicatorId, Library, Op, Operand, Problem, RuleNode, RuleSpec } from './contract.ts'

export type IndicatorInfo = Library['indicators'][number]
export type Side = 'left' | 'right'
/** Between the parts of a group: 并且 or 或者. */
export type Join = 'all' | 'any'

export interface OperandForm {
  /** null: a plain number, in `number`. */
  indicator: IndicatorId | null
  number: string
  /** The numbers of the indicator by the keys of its `args` (`period` for one number). */
  args: Record<string, string>
  /** '': today's value, and the value itself. */
  offset: string
  times: string
}
export interface ConditionForm { id: string; kind: 'condition'; left: OperandForm; op: Op; right: OperandForm }
export interface GroupForm { id: string; kind: 'group'; join: Join; items: NodeForm[] }
export type NodeForm = ConditionForm | GroupForm

/** when: once the conditions hold. first: at once. date: on a day. */
export type Start = 'when' | 'first' | 'date'
export const NUMBERS = ['position_pct', 'stop_pct', 'target_pct', 'trailing_pct', 'max_hold_days', 'cooldown_days'] as const
export type NumberKey = (typeof NUMBERS)[number]

export interface RuleForm {
  name: string
  start: Start
  date: string
  entry: GroupForm
  /** Any one of them sells. */
  exits: NodeForm[]
  numbers: Record<NumberKey, string>
}

/** The service takes groups inside groups up to this depth; the form offers one level, and shows what a file brings. */
export const MAX_DEPTH = 3

let made = 0
/** A name for a part of the form while it is on the page: React's key, and what focus and problems point at. */
export const newId = (): string => `r${(made += 1)}`

// -------------------------------------------------------------------------------------------------
// What can stand in a condition

const PLAIN: IndicatorId[] = ['close', 'open', 'high', 'low', 'volume', 'amount']
/** Differences of prices, around 0: they are not compared with a price. */
const DIFFERENCES = new Set<IndicatorId>(['macd_dif', 'macd_dea', 'macd_hist', 'atr'])
const ABOUT: Record<string, string[]> = { macd: ['macd_dif', 'macd_dea', 'macd_hist'], boll: ['boll_upper', 'boll_mid', 'boll_lower'], kdj: ['kdj_k', 'kdj_d'] }

/** The lines that share their numbers: DIF and DEA of one MACD. */
export const familyOf = (id: IndicatorId | null): string | null => Object.keys(ABOUT).find((name) => id && ABOUT[name].includes(id)) ?? null

/** Words of an operand; the slots are its fields. {args}: several numbers, shown together. */
export const OPERAND_WORDS: Record<IndicatorId, string> = {
  close: t('收盘价'), open: t('开盘价'), high: t('最高价'), low: t('最低价'), volume: t('成交量'), amount: t('成交额'),
  sma: t('{period} 日均线'), ema: t('{period} 日指数均线'), rsi: t('{period} 日 RSI'),
  macd_dif: t('MACD 的 DIF {args}'), macd_dea: t('MACD 的 DEA {args}'), macd_hist: t('MACD 柱 {args}'),
  boll_upper: t('布林带上轨 {args}'), boll_mid: t('布林带中轨 {args}'), boll_lower: t('布林带下轨 {args}'),
  atr: t('{period} 日平均波幅'), highest_close: t('前 {period} 日最高收盘价'), lowest_close: t('前 {period} 日最低收盘价'),
  highest: t('前 {period} 日最高价'), lowest: t('前 {period} 日最低价'), volume_sma: t('{period} 日均量'),
  change_pct: t('{period} 日涨跌幅'), volatility: t('{period} 日波动率'), kdj_k: t('KDJ 的 K {args}'), kdj_d: t('KDJ 的 D {args}'),
}

/** The list one picks from, in the groups of a chart program. */
export const INDICATOR_GROUPS: { label: string; ids: IndicatorId[] }[] = [
  { label: t('价格'), ids: ['close', 'open', 'high', 'low'] },
  { label: t('均线和通道'), ids: ['sma', 'ema', 'highest', 'lowest', 'highest_close', 'lowest_close', 'boll_upper', 'boll_mid', 'boll_lower'] },
  { label: t('强弱'), ids: ['rsi', 'macd_dif', 'macd_dea', 'macd_hist', 'kdj_k', 'kdj_d', 'change_pct'] },
  { label: t('成交'), ids: ['volume', 'volume_sma', 'amount'] },
  { label: t('波动'), ids: ['atr', 'volatility'] },
]
/** Names for the list, where no number stands in them. */
export const INDICATOR_NAMES: Record<IndicatorId, string> = {
  close: t('收盘价'), open: t('开盘价'), high: t('最高价'), low: t('最低价'), volume: t('成交量'), amount: t('成交额'),
  sma: t('均线'), ema: tc('rule', '指数均线'), rsi: 'RSI', macd_dif: 'MACD DIF', macd_dea: 'MACD DEA', macd_hist: t('MACD 柱'),
  boll_upper: t('布林带上轨'), boll_mid: t('布林带中轨'), boll_lower: t('布林带下轨'), atr: t('平均波幅 ATR'),
  highest_close: t('前几日最高收盘价'), lowest_close: t('前几日最低收盘价'), highest: t('前几日最高价'), lowest: t('前几日最低价'),
  volume_sma: t('均量'), change_pct: t('涨跌幅'), volatility: t('波动率'), kdj_k: 'KDJ K', kdj_d: 'KDJ D',
}

export const OPS: { value: Op; label: string }[] = [
  { value: 'cross_above', label: t('上穿') }, { value: 'cross_below', label: t('下穿') }, { value: '>', label: t('大于') }, { value: '<', label: t('小于') },
  { value: '>=', label: t('不低于') }, { value: '<=', label: t('不高于') },
]

const USUAL_ARGS: Partial<Record<IndicatorId, Record<string, number>>> = {
  rsi: { period: 14 }, atr: { period: 14 }, change_pct: { period: 1 }, macd_dif: { fast: 12, slow: 26, signal: 9 }, macd_dea: { fast: 12, slow: 26, signal: 9 },
  macd_hist: { fast: 12, slow: 26, signal: 9 }, boll_upper: { period: 20, width: 2 }, boll_mid: { period: 20, width: 2 }, boll_lower: { period: 20, width: 2 },
  kdj_k: { n: 9, k: 3, d: 3 }, kdj_d: { n: 9, k: 3, d: 3 },
}
const UNITS: Partial<Record<IndicatorId, IndicatorInfo['unit']>> = {
  volume: 'shares', volume_sma: 'shares', amount: 'money', rsi: 'index', kdj_k: 'index', kdj_d: 'index', change_pct: 'percent', volatility: 'percent',
}

/** Indicators by id: the service's list, and what this page knows for one it leaves out (or before it has answered). */
export function indicatorTable(listed: IndicatorInfo[]): Record<string, IndicatorInfo> {
  const own = (Object.keys(OPERAND_WORDS) as IndicatorId[]).map((id): IndicatorInfo => ({
    id, label: INDICATOR_NAMES[id], unit: UNITS[id] ?? 'price',
    args: PLAIN.includes(id) ? [] : Object.entries(USUAL_ARGS[id] ?? { period: 20 }).map(([key, value]) => ({ key, label: t('天数'), default: value, min: 1, max: 1000 })),
  }))
  return Object.fromEntries([...own, ...listed.filter(({ id }) => id in OPERAND_WORDS)].map((item) => [item.id, item]))
}
export type Table = ReturnType<typeof indicatorTable>

/** Indicators of one kind can be compared with each other: prices with prices, volumes with volumes. */
export const kindOf = (table: Table, id: IndicatorId): string => (DIFFERENCES.has(id) ? (id === 'atr' ? 'atr' : 'difference') : id.startsWith('rsi') ? 'rsi' : table[id]?.unit ?? 'price')

/** The groups of the list for the right side: only what the left side can be compared with. */
export function comparable(table: Table, left: IndicatorId | null): { label: string; ids: IndicatorId[] }[] {
  if (!left) return INDICATOR_GROUPS
  const kind = kindOf(table, left)
  return INDICATOR_GROUPS.map(({ label, ids }) => ({ label, ids: ids.filter((id) => kindOf(table, id) === kind) })).filter(({ ids }) => ids.length > 0)
}

/** What a number means beside this indicator. */
export function numberUnit(table: Table, id: IndicatorId | null): string | null {
  const unit = id ? table[id]?.unit : null
  return unit === 'percent' ? '%' : unit === 'shares' ? t('股') : null
}

// -------------------------------------------------------------------------------------------------
// Making parts

export const operand = (table: Table, id: IndicatorId, args: Record<string, number> = {}, more: { offset?: number; times?: number } = {}): OperandForm => ({
  indicator: id, number: '', args: Object.fromEntries((table[id]?.args ?? []).map((arg) => [arg.key, String(args[arg.key] ?? arg.default)])),
  offset: more.offset ? String(more.offset) : '', times: more.times === undefined ? '' : String(more.times),
})
export const plainNumber = (value: string): OperandForm => ({ indicator: null, number: value, args: {}, offset: '', times: '' })

/** What such an indicator is usually compared with, so that a new condition means something before it is changed. */
function usual(table: Table, id: IndicatorId): Pick<ConditionForm, 'op' | 'right'> {
  const own = (other: IndicatorId, args = {}, more = {}) => operand(table, other, args, more)
  switch (id) {
    case 'close': case 'open': case 'high': case 'low': return { op: 'cross_above', right: own('sma') }
    case 'sma': case 'ema': return { op: 'cross_above', right: own(id, { period: 60 }) }
    case 'highest': case 'highest_close': case 'boll_upper': return { op: '<', right: own('close') }
    case 'lowest': case 'lowest_close': case 'boll_lower': case 'boll_mid': return { op: '>', right: own('close') }
    case 'rsi': return { op: '<', right: plainNumber('30') }
    case 'macd_dif': return { op: 'cross_above', right: own('macd_dea') }
    case 'macd_dea': case 'macd_hist': return { op: '>', right: plainNumber('0') }
    case 'kdj_k': return { op: 'cross_above', right: own('kdj_d') }
    case 'kdj_d': return { op: '<', right: plainNumber('20') }
    case 'change_pct': return { op: '>', right: plainNumber('5') }
    case 'volume': return { op: '>', right: own('volume_sma', {}, { times: 1.5 }) }
    case 'volume_sma': return { op: '>', right: own('volume_sma', { period: 60 }) }
    case 'amount': return { op: '>', right: plainNumber('100000000') }
    case 'volatility': return { op: '<', right: plainNumber('30') }
    default: return { op: '>', right: plainNumber('1') }
  }
}

export const conditionOn = (table: Table, id: IndicatorId, selling = false): ConditionForm => ({ id: newId(), kind: 'condition', left: operand(table, id), ...usualFor(table, id, selling) })

/** The same for a sale: the other direction, and the other end of a scale from 0 to 100. */
function usualFor(table: Table, id: IndicatorId, selling: boolean): Pick<ConditionForm, 'op' | 'right'> {
  const found = usual(table, id)
  if (!selling || UNITS[id] === 'shares' || UNITS[id] === 'money') return found
  const [op, { number }] = [FLIPPED[found.op], found.right]
  if (UNITS[id] === 'index' && found.right.indicator === null) return { op, right: plainNumber(id === 'rsi' ? '70' : '80') }
  return { op, right: id === 'change_pct' ? plainNumber(`-${number}`) : found.right }
}

/** The next condition of a list: the close against its average first, then what is not there yet. */
export function nextCondition(table: Table, items: NodeForm[], selling = false): ConditionForm {
  const there = new Set(items.flatMap(function read(item): (string | null)[] { return item.kind === 'group' ? item.items.flatMap(read) : [item.left.indicator] }))
  const order: IndicatorId[] = selling ? ['close', 'rsi', 'macd_dif', 'change_pct'] : ['close', 'volume', 'rsi', 'macd_dif', 'change_pct']
  return conditionOn(table, order.find((id) => !there.has(id)) ?? 'close', selling)
}

export const groupOf = (items: NodeForm[], join: Join = 'all'): GroupForm => ({ id: newId(), kind: 'group', join, items })

/** The condition after its left side became another indicator: the right side stays when the two can still be compared. */
export function withLeft(table: Table, item: ConditionForm, id: IndicatorId, selling = false): ConditionForm {
  const old = item.left.indicator
  const left = operand(table, id)
  const same = familyOf(id) !== null && familyOf(id) === familyOf(old)
  if (same || (table[id]?.args.length === 1 && table[old ?? id]?.args.length === 1 && kindOf(table, id) === kindOf(table, old ?? id))) left.args = { ...left.args, ...item.left.args }
  const { indicator } = item.right
  const fits = indicator ? kindOf(table, indicator) === kindOf(table, id) && indicator !== id : old !== null && kindOf(table, old) === kindOf(table, id)
  return fits ? { ...item, left: { ...left, offset: item.left.offset } } : { ...item, left, ...usualFor(table, id, selling) }
}

/** The condition after its right side became another indicator, or a number (null). */
export function withRight(table: Table, item: ConditionForm, id: IndicatorId | null): ConditionForm {
  if (id === null) {
    const sample = item.left.indicator ? usual(table, item.left.indicator).right : plainNumber('0')
    return { ...item, right: plainNumber(sample.indicator === null ? sample.number : item.right.number || '0') }
  }
  const right = operand(table, id)
  const like = [item.right, item.left].find((side) => side.indicator && familyOf(side.indicator) !== null && familyOf(side.indicator) === familyOf(id))
  if (like) right.args = { ...right.args, ...like.args }
  return { ...item, right }
}

/** A number of one side. DIF and DEA (and the lines of one band) keep the same numbers: a MACD of two settings means nothing. */
export function withArg(item: ConditionForm, side: Side, key: string, value: string): ConditionForm {
  const other: Side = side === 'left' ? 'right' : 'left'
  const next = { ...item, [side]: { ...item[side], args: { ...item[side].args, [key]: value } } }
  const family = familyOf(item[side].indicator)
  if (family && family === familyOf(item[other].indicator)) next[other] = { ...item[other], args: { ...item[other].args, [key]: value } }
  return next
}

/** A number of an indicator was changed somewhere, and stands elsewhere as it was: 均线趋势 buys above and sells below the same average. */
export interface Twin { id: string; side: Side; key: string; from: string; to: string }

/** The rule with the other places changed too, and how many they are. */
export function alike(rule: RuleForm, twin: Twin): { rule: RuleForm; count: number } {
  let count = 0
  const sides: Side[] = ['left', 'right']
  const all = (items: NodeForm[]): NodeForm[] => items.map((item) => {
    if (item.kind === 'group') return { ...item, items: all(item.items) }
    return sides.reduce((next, side) => {
      const mine = item.id === twin.id && (side === twin.side || familyOf(item[side].indicator) !== null)
      if (mine || !indicator || item[side].args[twin.key] !== twin.from || !sameKind(item[side].indicator, indicator)) return next
      count += 1
      return { ...next, [side]: { ...next[side], args: { ...next[side].args, [twin.key]: twin.to } } }
    }, item)
  })
  let indicator: IndicatorId | null = null
  const find = (items: NodeForm[]) => items.forEach((item) => { if (item.kind === 'group') find(item.items); else if (item.id === twin.id) indicator = item[twin.side].indicator })
  find([...rule.entry.items, ...rule.exits])
  const next = { ...rule, entry: { ...rule.entry, items: all(rule.entry.items) }, exits: all(rule.exits) }
  return { rule: count ? next : rule, count }
}
const sameKind = (a: IndicatorId | null, b: IndicatorId) => a === b || (familyOf(a) !== null && familyOf(a) === familyOf(b))

export function emptyRule(table: Table, name: string): RuleForm {
  const enter = conditionOn(table, 'close')
  return {
    name, start: 'when', date: '', entry: groupOf([enter]), exits: [nextCondition(table, [], true)],
    numbers: { position_pct: '100', stop_pct: '', target_pct: '', trailing_pct: '', max_hold_days: '', cooldown_days: '' },
  }
}

// -------------------------------------------------------------------------------------------------
// Changing the tree

type Change = (item: NodeForm) => NodeForm | null

/** The list with one part changed, or taken out (null). A group without parts goes with its last one. */
export function changed(items: NodeForm[], id: string, change: Change): NodeForm[] {
  return items.flatMap((item): NodeForm[] => {
    if (item.id === id) {
      const next = change(item)
      return next ? [next] : []
    }
    if (item.kind === 'condition') return [item]
    const inside = changed(item.items, id, change)
    return inside.length ? [{ ...item, items: inside }] : []
  })
}

export const copied = <T extends NodeForm>(item: T): T =>
  (item.kind === 'group' ? { ...item, id: newId(), items: item.items.map(copied) } : { ...item, id: newId() }) as T

/** The list with a copy right after the part. */
export function doubled(items: NodeForm[], id: string): NodeForm[] {
  return items.flatMap((item): NodeForm[] => (item.id === id ? [item, copied(item)] : item.kind === 'group' ? [{ ...item, items: doubled(item.items, id) }] : [item]))
}

// -------------------------------------------------------------------------------------------------
// From a specification and back

const FLIPPED: Record<Op, Op> = { '>': '<', '<': '>', '>=': '<=', '<=': '>=', cross_above: 'cross_below', cross_below: 'cross_above' }

function readOperand(table: Table, value: Operand | number): OperandForm {
  if (typeof value === 'number') return plainNumber(String(value))
  const given: Record<string, number> = value.args ?? (value.period === undefined ? {} : { period: value.period })
  return operand(table, value.indicator, given, { offset: value.offset, times: value.times })
}

function readNode(table: Table, node: RuleNode): NodeForm {
  if ('all' in node) return groupOf(node.all.map((item) => readNode(table, item)), 'all')
  if ('any' in node) return groupOf(node.any.map((item) => readNode(table, item)), 'any')
  // A file may have its number on the left: the same said the other way round.
  if (typeof node.left === 'number') return { id: newId(), kind: 'condition', left: readOperand(table, node.right), op: FLIPPED[node.op], right: readOperand(table, node.left) }
  return { id: newId(), kind: 'condition', left: readOperand(table, node.left), op: node.op, right: readOperand(table, node.right) }
}

export function formOf(spec: RuleSpec, table: Table): RuleForm {
  const always = !spec.entry || 'rule' in spec.entry && spec.entry.rule === 'always'
  const entry = always ? null : readNode(table, spec.entry as RuleNode)
  const text = (value: number | null | undefined) => (value === null || value === undefined || value === 0 ? '' : String(value))
  return {
    name: spec.name ?? '', start: spec.entry_date ? 'date' : always ? 'first' : 'when', date: spec.entry_date ?? '',
    entry: entry === null ? groupOf([conditionOn(table, 'close')]) : entry.kind === 'group' ? entry : groupOf([entry]),
    exits: (spec.exits ?? []).map((item) => readNode(table, item)),
    numbers: { ...Object.fromEntries(NUMBERS.map((key) => [key, text(spec[key])])) as Record<NumberKey, string>, position_pct: text(spec.position_pct) || '100' },
  }
}

/** A field of the form: of a part (`id`), of one side of it, or of the rule as a whole. */
export interface Place { id: string; side?: Side; field?: string }
/** The place's name: how a field says which one it is, and how a problem finds it. */
export const placeKey = ({ id, side, field }: Place): string => [id, side, field].filter(Boolean).join('.')

export interface RuleRead {
  /** null while a number is missing or unreadable: `wrong` says which. */
  spec: RuleSpec | null
  /** Where every part of the specification stands in the form, by JSON pointer. */
  places: Map<string, Place>
  wrong: Map<string, string>
}

const NUMBER = /^-?\d+(\.\d+)?$/

export function specOf(form: RuleForm, table: Table): RuleRead {
  const places = new Map<string, Place>()
  const wrong = new Map<string, string>()
  const number = (text: string, place: Place, whole = false): number => {
    const value = text.trim()
    if (!NUMBER.test(value) || (whole && value.includes('.'))) wrong.set(placeKey(place), value === '' ? t('还缺一个数字') : whole ? t('要填整数') : t('这不是一个完整的数字'))
    return Number(value) // exact-ok: typed input to the request's number
  }
  const side = (value: OperandForm, id: string, which: Side, path: string): Operand | number => {
    places.set(path, { id, side: which })
    if (!value.indicator) return number(value.number, { id, side: which, field: 'number' })
    const args = table[value.indicator]?.args ?? []
    const out: Operand = { indicator: value.indicator }
    const single = args.length === 1 && args[0].key === 'period'
    const numbers = args.map((arg): [string, number] => {
      const place = { id, side: which, field: arg.key }
      places.set(`${path}/${single ? 'period' : `args/${arg.key}`}`, place)
      return [arg.key, number(value.args[arg.key] ?? '', place, arg.key !== 'width')]
    })
    if (single) out.period = numbers[0][1]
    else if (numbers.length) out.args = Object.fromEntries(numbers)
    for (const key of ['offset', 'times'] as const) {
      if (value[key].trim() === '') continue
      places.set(`${path}/${key}`, { id, side: which, field: key })
      const found = number(value[key], { id, side: which, field: key }, key === 'offset')
      if (!(key === 'offset' && found === 0) && !(key === 'times' && found === 1)) out[key] = found
    }
    return out
  }
  const node = (item: NodeForm, path: string): RuleNode => {
    places.set(path, { id: item.id })
    if (item.kind === 'group') {
      if (item.items.length === 1) return node(item.items[0], path)
      const parts = item.items.map((part, index) => node(part, `${path}/${item.join}/${index}`))
      return item.join === 'all' ? { all: parts } : { any: parts }
    }
    return { rule: 'compare', left: side(item.left, item.id, 'left', `${path}/left`) as Operand, op: item.op, right: side(item.right, item.id, 'right', `${path}/right`) } satisfies Condition
  }

  const spec: RuleSpec = { version: 2, name: form.name.trim(), entry: { rule: 'always' }, exits: form.exits.map((item, index) => node(item, `/exits/${index}`)), position_pct: 100 }
  if (form.start === 'when') {
    if (form.entry.items.length === 0) wrong.set(placeKey({ id: 'rule', field: 'entry' }), t('还没有买入条件'))
    else spec.entry = node(form.entry, '/entry')
  } else if (form.start === 'date') {
    places.set('/entry_date', { id: 'rule', field: 'entry_date' })
    if (/^\d{4}-\d{2}-\d{2}$/.test(form.date)) spec.entry_date = form.date
    else wrong.set(placeKey({ id: 'rule', field: 'entry_date' }), t('选一个日期'))
  }
  for (const key of NUMBERS) {
    const place = { id: 'rule', field: key }
    places.set(`/${key}`, place)
    const text = form.numbers[key].trim()
    if (text === '' && key !== 'position_pct') continue
    const value = number(text, place, key.endsWith('_days'))
    if (key === 'position_pct' || value !== 0) spec[key] = value
  }
  return { spec: wrong.size ? null : spec, places, wrong }
}

/** The field a problem of the service is about: the longest pointer above it that the form has. */
export function placeOf(places: Map<string, Place>, path: string | null): Place | null {
  let at = path ?? ''
  while (at) {
    const found = places.get(at)
    if (found) return found
    at = at.slice(0, at.lastIndexOf('/'))
  }
  return null
}

/** Problems by the field they are about; '' holds those about none. */
export function problemsByPlace(problems: Problem[], places: Map<string, Place>): Map<string, Problem[]> {
  const out = new Map<string, Problem[]>()
  for (const problem of problems) {
    const place = placeOf(places, problem.path)
    const key = place ? placeKey(place) : ''
    out.set(key, [...(out.get(key) ?? []), problem])
  }
  return out
}

/** The conditions in reading order, as the service counts them: 买入条件 1…, then 卖出条件 1…. */
export function conditionIds(form: RuleForm): { id: string; buy: boolean }[] {
  const read = (item: NodeForm): string[] => (item.kind === 'group' ? item.items.flatMap(read) : [item.id])
  return [...(form.start === 'when' ? read(form.entry) : []).map((id) => ({ id, buy: true })), ...form.exits.flatMap(read).map((id) => ({ id, buy: false }))]
}

/** The form without its ids: two forms with the same text say the same. */
export function formText(form: RuleForm): string {
  const { entry, ...rest } = form
  return JSON.stringify({ ...rest, entry: form.start === 'when' ? entry : null }, (key, value: unknown) => (key === 'id' ? undefined : value))
}

/** Kept in the browser as it is; read again with new ids. Anything else is null. */
export function formFromText(text: string): RuleForm | null {
  try {
    const kept = JSON.parse(text) as RuleForm
    if (!kept || typeof kept !== 'object' || !Array.isArray(kept.exits) || !kept.numbers) return null
    const again = (item: NodeForm): NodeForm => (item.kind === 'group' ? { ...item, id: newId(), items: item.items.map(again) } : { ...item, id: newId() })
    return { ...kept, entry: kept.entry ? again(kept.entry) as GroupForm : groupOf([]), exits: kept.exits.map(again) }
  } catch {
    return null
  }
}
