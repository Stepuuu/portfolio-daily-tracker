// A strategy as a form that reads like a sentence: 当 收盘价 上穿 20 日均线, 并且 成交量 大于 …. Every word that can be another one opens a list, every number
// is typed in its place, and the sentence the service reads out of it stands underneath. Nothing has to be added before it can be seen: the four
// ways out are always there, empty until they are used.
import { Fragment, createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { MoreHorizontal, Plus, X } from 'lucide-react'
import { Button, DateInput, IconButton, Popover, cx, focusRing, numeric } from '@/components/ui'
import { focusRingInset } from '@/components/ui/cx'
import type { IndicatorId, Op, Problem } from '@/features/backtest/contract'
import {
  INDICATOR_NAMES, MAX_DEPTH, OPERAND_WORDS, OPS, alike, changed, comparable, conditionIds, doubled, familyOf, groupOf, nextCondition, numberUnit, placeKey, withArg, withLeft, withRight,
  type ConditionForm, type GroupForm, type Join, type NodeForm, type NumberKey, type OperandForm, type RuleForm as Rule, type Side, type Start, type Table, type Twin,
} from '@/features/backtest/rules3'
import { pieces, t, tc } from '@/lib/i18n'
import { ShortNumber, WordSelect } from './inline'

export interface RuleFormProps {
  rule: Rule
  onChange: (rule: Rule) => void
  table: Table
  /** What is wrong with a field, by its name (rules3 placeKey): what is missing here, then what the service says. */
  wrong: Map<string, string>
  problems: Map<string, Problem[]>
  /** On how many days each condition was true in the result on screen; null when it belongs to other rules. */
  days: { label: string; true_days: number; days: number }[] | null
  onEnter: () => void
  readOnly?: boolean
}

interface Shared extends Pick<RuleFormProps, 'table' | 'wrong' | 'problems' | 'onEnter'> {
  names: Map<string, string>
  days: Map<string, { true_days: number; days: number }>
  /** The number changed last, when the same one stands elsewhere: the offer to change it there too. */
  twin: { id: string; to: string; count: number; apply: () => void } | null
  onNumber: (twin: Twin) => void
}
const SharedContext = createContext<Shared | null>(null)
const useShared = () => useContext(SharedContext)!

const START: { value: Start; label: string }[] = [
  { value: 'when', label: t('条件成立时') }, { value: 'first', label: t('第一天就买') }, { value: 'date', label: t('到了指定的日期') },
]

export function RuleForm({ rule, onChange, table, wrong, problems, days, onEnter }: RuleFormProps) {
  const ids = conditionIds(rule)
  let [bought, sold] = [0, 0]
  const names = new Map(ids.map(({ id, buy }) => [id, buy ? t('买入条件 {number}', { number: (bought += 1) }) : t('卖出条件 {number}', { number: (sold += 1) })]))
  const counted = new Map(days && days.length === ids.length ? ids.map(({ id }, index) => [id, days[index]]) : [])
  const setExits = (exits: NodeForm[]) => onChange({ ...rule, exits })
  const setEntry = (items: NodeForm[]) => onChange({ ...rule, entry: { ...rule.entry, items } })
  const setNumber = (key: NumberKey, value: string) => onChange({ ...rule, numbers: { ...rule.numbers, [key]: value } })
  const [twin, setTwin] = useState<Twin | null>(null)
  const others = twin && /^\d/.test(twin.to) && twin.to !== twin.from ? alike(rule, twin) : null
  const adding = useFocusNew(ids.map(({ id }) => id))
  const number = (key: NumberKey, label: string, more: { step?: number; placeholder?: string } = {}) => (
    <ShortNumber value={rule.numbers[key]} onChange={(value) => setNumber(key, value)} label={label} field={`rule.${key}`} onEnter={onEnter} invalid={wrong.has(`rule.${key}`) || problems.has(`rule.${key}`)} placeholder={t('不用')} {...more} />
  )
  return (
    <SharedContext.Provider value={{
      table, wrong, problems, onEnter, names, days: counted, twin: twin && others?.count ? { id: twin.id, to: twin.to, count: others.count, apply: () => { setTwin(null); onChange(others.rule) } } : null,
      onNumber: (next) => setTwin((old) => ({ ...next, from: old && old.id === next.id && old.side === next.side && old.key === next.key ? old.from : next.from })),
    }}>
      <div role="group" aria-label={t('规则')} className="flex flex-col gap-4 px-4 py-3 text-table">
        <Part title={t('买入')}>
          <Line>
            <WordSelect value={rule.start} label={t('什么时候买入')} options={START} className="-ml-1.5" onChange={(start) => onChange({ ...rule, start: start as Start })} quiet={rule.start === 'when'}>
              {START.find(({ value }) => value === rule.start)!.label}
            </WordSelect>
            {rule.start === 'date' && (
              <span className="w-40"><DateInput size="sm" value={rule.date} aria-label={t('买入日期')} data-field="rule.entry_date" aria-invalid={wrong.has('rule.entry_date') || undefined} onChange={(event) => onChange({ ...rule, date: event.target.value })} /></span>
            )}
          </Line>
          {rule.start === 'when' && (
            <>
              <Nodes items={rule.entry.items} join={rule.entry.join} onItems={setEntry} onJoin={(join) => onChange({ ...rule, entry: { ...rule.entry, join } })} depth={1} />
              <Trouble at="rule.entry" />
              <Adders onCondition={() => { adding(); setEntry([...rule.entry.items, nextCondition(table, rule.entry.items)]) }} onGroup={() => { adding(); setEntry([...rule.entry.items, groupOf([nextCondition(table, rule.entry.items)], rule.entry.join === 'all' ? 'any' : 'all')]) }} />
            </>
          )}
          <Trouble at="rule.entry_date" />
        </Part>

        <Part title={t('卖出')}>
          <Nodes items={rule.exits} join="any" onItems={setExits} depth={1} selling />
          <Adders onCondition={() => { adding(); setExits([...rule.exits, nextCondition(table, rule.exits, true)]) }} onGroup={() => { adding(); setExits([...rule.exits, groupOf([nextCondition(table, rule.exits, true)], 'all')]) }} />
          <div className="mt-1 grid gap-x-6 gap-y-1 [grid-template-columns:repeat(auto-fit,minmax(11.5rem,1fr))]">
            <Used on={rule.numbers.stop_pct}><Sentence text={t('亏 {number} % 止损')} number={number('stop_pct', t('亏百分之几止损'), { step: 0.5 })} /></Used>
            <Used on={rule.numbers.target_pct}><Sentence text={t('赚 {number} % 止盈')} number={number('target_pct', t('赚百分之几止盈'))} /></Used>
            <Used on={rule.numbers.trailing_pct}><Sentence text={t('从高点回落 {number} % 卖出')} number={number('trailing_pct', t('从买入后的最高价回落百分之几卖出'), { step: 0.5 })} /></Used>
            <Used on={rule.numbers.max_hold_days}><Sentence text={t('拿满 {number} 个交易日卖出')} number={number('max_hold_days', t('拿满几个交易日卖出'))} /></Used>
          </div>
          {(['stop_pct', 'target_pct', 'trailing_pct', 'max_hold_days'] as const).map((key) => <Trouble key={key} at={`rule.${key}`} />)}
          <Trouble at="" only="/exits" />
        </Part>

        <Part title={tc('rule', '仓位')}>
          <div className="grid gap-x-6 gap-y-1 [grid-template-columns:repeat(auto-fit,minmax(11.5rem,1fr))]">
            <Used on="1"><Sentence text={t('每次用总资产的 {number} %')} number={number('position_pct', t('每次用总资产的百分之几'), { step: 5, placeholder: '100' })} /></Used>
            <Used on={rule.numbers.cooldown_days}><Sentence text={t('卖出后隔 {number} 天再买')} number={number('cooldown_days', t('卖出后隔几个交易日再买'))} /></Used>
          </div>
          <Trouble at="rule.position_pct" />
          <Trouble at="rule.cooldown_days" />
        </Part>
      </div>
    </SharedContext.Provider>
  )
}

/** After 加条件 the cursor goes to the new line, so that the keyboard can go on. */
function useFocusNew(ids: string[]): () => void {
  const wanted = useRef<Set<string> | null>(null)
  useEffect(() => {
    if (!wanted.current) return
    const fresh = ids.find((id) => !wanted.current!.has(id))
    if (!fresh) return
    wanted.current = null
    document.querySelector<HTMLElement>(`[data-condition="${fresh}"] [data-side=left] select`)?.focus()
  })
  return () => { wanted.current = new Set(ids) }
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="grid grid-cols-[minmax(0,1fr)] gap-x-2 border-t sm:grid-cols-[2.75rem_minmax(0,1fr)] border-line pt-3 first:border-t-0 first:pt-0">
      <h3 className="flex h-7 items-center text-table font-semibold text-fg coarse:h-10">{title}</h3>
      <div className="flex min-w-0 flex-col gap-1">{children}</div>
    </section>
  )
}

const Line = ({ children, className }: { children: ReactNode; className?: string }) => <div className={cx('flex min-w-0 flex-wrap items-center gap-x-1 gap-y-1', className)}>{children}</div>

/** A line that is only used once it has its number: until then it stands back. */
const Used = ({ on, children }: { on: string; children: ReactNode }) => <div className={cx('min-w-0 whitespace-nowrap', on.trim() ? 'text-fg' : 'text-fg-3')}>{children}</div>

/** A sentence with its number in the middle, in the order of the language. */
function Sentence({ text, number }: { text: string; number: ReactNode }) {
  return (
    <span className={cx('inline-flex min-h-7 items-center gap-1.5 coarse:min-h-10', numeric)}>
      {pieces(text).map((piece, index) => (typeof piece === 'string' ? <span key={index}>{piece.trim()}</span> : <Fragment key={index}>{number}</Fragment>))}
    </span>
  )
}

/** What is wrong with a field, under its line. `only`: problems about no field, of one part of the rule. */
function Trouble({ at, only }: { at: string; only?: string }) {
  const { wrong, problems } = useShared()
  const mine = wrong.get(at)
  const said = [...(mine ? [{ message: mine, hint: null as string | null }] : []), ...(problems.get(at) ?? []).filter(({ path }) => !only || path?.startsWith(only))]
  if (!said.length) return null
  return <>{said.map(({ message, hint }) => <p key={message} role="status" className="py-0.5 text-table text-warn">{message}{hint && <span className="text-fg-2"> {hint}</span>}</p>)}</>
}

function Adders({ onCondition, onGroup, small = false }: { onCondition: () => void; onGroup?: () => void; small?: boolean }) {
  return (
    <div className="-ml-1.5 flex items-center gap-1">
      <Button size="sm" variant="ghost" icon={Plus} onClick={onCondition}>{small ? t('加到这一组') : t('加条件')}</Button>
      {onGroup && <Button size="sm" variant="ghost" onClick={onGroup}>{t('加一组条件')}</Button>}
    </div>
  )
}

const JOINS: { value: Join; label: string }[] = [{ value: 'all', label: t('并且') }, { value: 'any', label: t('或者') }]

function Nodes({ items, join, onItems, onJoin, depth, selling = false }: { items: NodeForm[]; join: Join; onItems: (items: NodeForm[]) => void; onJoin?: (join: Join) => void; depth: number; selling?: boolean }) {
  const put = (id: string, next: NodeForm | null) => onItems(changed(items, id, () => next))
  const word = (index: number) => {
    if (index === 0) return <span className="inline-flex h-7 w-10 shrink-0 items-center text-fg-2 coarse:h-10">{t('当')}</span>
    if (!onJoin) return <span className="inline-flex h-7 w-10 shrink-0 items-center text-fg-2 coarse:h-10">{t('或者')}</span>
    return <WordSelect value={join} label={t('条件之间')} options={JOINS} onChange={(value) => onJoin(value as Join)} quiet className="-ml-1.5 w-[2.875rem] shrink-0">{JOINS.find(({ value }) => value === join)!.label}</WordSelect>
  }
  return (
    <>
      {items.map((item, index) => (item.kind === 'condition' ? (
        <ConditionRow key={item.id} item={item} selling={selling} word={word(index)} onChange={(next) => put(item.id, next)} onDouble={() => onItems(doubled(items, item.id))} />
      ) : (
        <div key={item.id} role="group" aria-label={t('一组条件')} className="flex min-w-0 items-start">
          {word(index)}
          <div className="flex min-w-0 flex-1 flex-col gap-1 border-l-2 border-line pl-1.5">
            <Nodes items={item.items} join={item.join} onItems={(inside) => put(item.id, inside.length ? { ...item, items: inside } : null)} onJoin={(next) => put(item.id, { ...item, join: next })} depth={depth + 1} selling={selling} />
            <GroupFoot item={item} depth={depth} selling={selling} onChange={(next) => put(item.id, next)} />
          </div>
        </div>
      )))}
    </>
  )
}

function GroupFoot({ item, depth, selling, onChange }: { item: GroupForm; depth: number; selling: boolean; onChange: (next: GroupForm | null) => void }) {
  const { table } = useShared()
  return (
    <div className="flex items-center justify-between gap-2">
      <Adders small onCondition={() => onChange({ ...item, items: [...item.items, nextCondition(table, item.items, selling)] })} onGroup={depth + 1 < MAX_DEPTH && item.items.some(({ kind }) => kind === 'group') ? () => onChange({ ...item, items: [...item.items, groupOf([nextCondition(table, item.items, selling)], 'any')] }) : undefined} />
      <Button size="sm" variant="ghost" onClick={() => onChange(null)}>{t('去掉这一组')}</Button>
    </div>
  )
}

const listed = (groups: { label: string; ids: IndicatorId[] }[]) => groups.map(({ label, ids }) => ({ label, options: ids.map((id) => ({ value: id, label: INDICATOR_NAMES[id] })) }))
const NUMBER = 'number'

function ConditionRow({ item, word, selling, onChange, onDouble }: { item: ConditionForm; word: ReactNode; selling: boolean; onChange: (next: ConditionForm | null) => void; onDouble: () => void }) {
  const { table, names, days, wrong, problems, twin } = useShared()
  const name = names.get(item.id) ?? ''
  const { id } = item
  const count = days.get(id)
  const set = (side: Side, changes: Partial<OperandForm>) => onChange({ ...item, [side]: { ...item[side], ...changes } })
  const keys = [id, ...(['left', 'right'] as const).flatMap((side) => [placeKey({ id, side }), ...['number', 'offset', 'times', ...Object.keys(item[side].args)].map((field) => placeKey({ id, side, field }))])]
  const lines = [...new Set(keys.flatMap((key) => [...(wrong.has(key) ? [`${wrong.get(key)}`] : []), ...(problems.get(key) ?? []).map(({ message, hint }) => [message, hint].filter(Boolean).join(' '))]))]
  return (
    <div data-condition={id} role="group" aria-label={name} className="group/row min-w-0">
      <div className="flex min-w-0 items-start">
        {word}
        <div className="flex min-w-0 flex-1 flex-wrap items-center gap-y-1">
          <Side_ item={item} side="left" name={name} onIndicator={(next) => next && onChange(withLeft(table, item, next, selling))} onChange={onChange} set={set} />
          <WordSelect value={item.op} label={t('{name}：怎么比', { name })} options={OPS} onChange={(op) => onChange({ ...item, op: op as Op })}>{OPS.find(({ value }) => value === item.op)!.label}</WordSelect>
          <Side_ item={item} side="right" name={name} onIndicator={(next) => onChange(withRight(table, item, next))} onChange={onChange} set={set} />
        </div>
        <span className="flex h-7 shrink-0 items-center coarse:h-10">
          {twin?.id === id ? <Button size="sm" onClick={twin.apply} className="mr-1">{t('另外 {count} 处也改成 {number}', { count: twin.count, number: twin.to })}</Button> : count && <span title={t('这段时间的 {days} 个交易日里，有 {count} 天成立', { days: count.days, count: count.true_days })} className={cx('mr-1 whitespace-nowrap text-caption', numeric, count.true_days === 0 ? 'text-warn' : 'text-fg-3')}>{t('{count} 天', { count: count.true_days })}</span>}
          <RowMenu item={item} name={name} set={set} onDouble={onDouble} onDrop={() => onChange(null)} />
          <IconButton icon={X} size="sm" label={t('去掉{name}', { name })} tipAlign="end" onClick={() => onChange(null)} className="h-6 w-6 text-fg-3 max-sm:hidden" />
        </span>
      </div>
      {lines.map((text) => <p key={text} role="status" className="pb-0.5 pl-[2.875rem] text-table text-warn">{text}</p>)}
    </div>
  )
}

interface SideProps {
  item: ConditionForm; side: Side; name: string; onIndicator: (id: IndicatorId | null) => void; onChange: (next: ConditionForm) => void
  set: (side: Side, changes: Partial<OperandForm>) => void
}

/** One side of a comparison: "3 天前的 | 20 日均线 | 的 1.5 倍", or a number. */
function Side_({ item, side, name, onIndicator, onChange, set }: SideProps) {
  const { table, wrong, problems, onEnter, onNumber } = useShared()
  const value = item[side]
  const which = side === 'left' ? t('左边') : t('右边')
  const key = (field?: string) => placeKey({ id: item.id, side, field })
  const bad = (field?: string) => wrong.has(key(field)) || problems.has(key(field))
  const groups = [...(side === 'right' ? [{ label: t('数字'), options: [{ value: NUMBER, label: t('一个数字') }] }] : []), ...listed(side === 'right' ? comparable(table, item.left.indicator) : comparable(table, null))]
  const select = (text: ReactNode, bare = false) => (
    <WordSelect value={value.indicator ?? NUMBER} label={t('{name}：{side}', { name, side: which })} groups={groups} field={side === 'left' ? undefined : key()} invalid={bad()} bare={bare} onChange={(id) => onIndicator(id === NUMBER ? null : (id as IndicatorId))}>{text}</WordSelect>
  )
  const field = (name_: string, label: string, more: { step?: number; allowNegative?: boolean; min?: number } = {}) => (
    <ShortNumber
      value={name_ === 'number' || name_ === 'offset' || name_ === 'times' ? value[name_] : value.args[name_] ?? ''} label={`${name} ${which} ${label}`} field={key(name_)} invalid={bad(name_)} onEnter={onEnter} {...more}
      onChange={(text) => {
        if (name_ === 'number' || name_ === 'offset' || name_ === 'times') return set(side, { [name_]: text })
        onNumber({ id: item.id, side, key: name_, from: value.args[name_] ?? '', to: text })
        onChange(withArg(item, side, name_, text))
      }}
    />
  )
  if (!value.indicator) {
    const unit = numberUnit(table, item.left.indicator)
    return <span className="inline-flex items-center gap-1 pl-1.5" data-side={side}>{field('number', t('数字'), { allowNegative: true })}{unit && <span className="text-fg-2">{unit}</span>}{select(null, true)}</span>
  }
  const args = table[value.indicator]?.args ?? []
  // DIF and DEA have their numbers in common: they are written once.
  const said = side === 'right' && familyOf(value.indicator) !== null && familyOf(value.indicator) === familyOf(item.left.indicator) && args.every(({ key: arg }) => value.args[arg] === item.left.args[arg])
  const parts = pieces(OPERAND_WORDS[value.indicator])
  const main = parts.reduce((best, part, index) => (typeof part === 'string' && (typeof parts[best] !== 'string' || part.length > (parts[best] as string).length) ? index : best), 0)
  return (
    <span className={cx('inline-flex min-w-0 flex-wrap items-center gap-y-1', (value.offset !== '' || typeof parts[0] !== 'string') && 'pl-1.5')} data-side={side}>
      {value.offset !== '' && <span className="pr-0.5"><Sentence text={t('{number} 天前的')} number={field('offset', t('几天前'), { min: 0 })} /></span>}
      {parts.map((part, index) => {
        if (typeof part === 'string') return index === main ? <Fragment key={index}>{select(part.trim())}</Fragment> : part.trim() && <span key={index} className="px-1 font-medium">{part.trim()}</span>
        if (part.name === 'args') return said ? null : <Numbers key={index} item={item} side={side} name={name} args={args} bad={args.some((arg) => bad(arg.key))} onChange={onChange} />
        const arg = args.find(({ key: found }) => found === part.name)
        return <Fragment key={index}>{field(part.name, arg?.label ?? t('天数'), { min: arg?.min ?? 1 })}</Fragment>
      })}
      {value.times !== '' && <Sentence text={t('的 {number} 倍')} number={field('times', tc('rule', '倍数'), { step: 0.1, min: 0 })} />}
    </span>
  )
}

/** Several numbers of one indicator (12/26/9): shown together, changed with their names beside them. */
function Numbers({ item, side, name, args, bad, onChange }: { item: ConditionForm; side: Side; name: string; args: Table[string]['args']; bad: boolean; onChange: (next: ConditionForm) => void }) {
  const { onEnter, onNumber } = useShared()
  const value = item[side]
  return (
    <Popover
      label={t('{name}的数字', { name: value.indicator ? INDICATOR_NAMES[value.indicator] : name })} className="w-max p-3"
      trigger={(
        <button type="button" data-field={placeKey({ id: item.id, side, field: args[0]?.key })} className={cx('inline-flex h-7 items-center whitespace-nowrap rounded-md border px-1.5 text-table coarse:h-10', bad ? 'border-warn text-warn' : 'border-line-input text-fg hover:border-fg-3', numeric, focusRing)}>
          {args.map((arg) => value.args[arg.key] || '…').join('/')}<span className="sr-only">{t('，点开修改')}</span>
        </button>
      )}
    >
      {(close) => (
        <div className="grid grid-cols-[auto_auto] items-center gap-x-4 gap-y-2 text-table">
          {args.map((arg, index) => (
            <Fragment key={arg.key}>
              <span className="text-fg-2">{arg.label}</span>
              <ShortNumber value={value.args[arg.key] ?? ''} label={arg.label} autoFocus={index === 0} min={arg.min} step={arg.key === 'width' ? 0.1 : 1} onEnter={() => { close(); onEnter() }} onChange={(text) => { onNumber({ id: item.id, side, key: arg.key, from: value.args[arg.key] ?? '', to: text }); onChange(withArg(item, side, arg.key, text)) }} />
            </Fragment>
          ))}
        </div>
      )}
    </Popover>
  )
}

const MENU = cx('flex h-8 w-full items-center rounded-md px-2 text-left text-table text-fg hover:bg-surface-2 coarse:h-11', focusRingInset)

/** What is seldom needed: a value of some days ago, a multiple, a copy. */
function RowMenu({ item, name, set, onDouble, onDrop }: { item: ConditionForm; name: string; set: SideProps['set']; onDouble: () => void; onDrop: () => void }) {
  const toggles: { side: Side; key: 'offset' | 'times'; on: string; off: string; value: string }[] = [
    { side: 'left', key: 'offset', on: t('左边：用几天前的值'), off: t('左边：用今天的值'), value: '1' },
    { side: 'right', key: 'offset', on: t('右边：用几天前的值'), off: t('右边：用今天的值'), value: '1' },
    { side: 'left', key: 'times', on: t('左边：乘上几倍'), off: t('左边：不乘倍数'), value: '1.5' },
    { side: 'right', key: 'times', on: t('右边：乘上几倍'), off: t('右边：不乘倍数'), value: '1.5' },
  ]
  return (
    <Popover align="end" label={t('{name}的更多选项', { name })} className="p-1" trigger={<IconButton icon={MoreHorizontal} size="sm" label={t('更多')} tipAlign="end" className="h-6 w-6 text-fg-3" />}>
      {(close) => (
        <>
          {toggles.filter(({ side }) => item[side].indicator !== null).map(({ side, key, on, off, value }) => (
            <button key={side + key} type="button" className={MENU} onClick={() => { close(); set(side, { [key]: item[side][key] === '' ? value : '' }) }}>{item[side][key] === '' ? on : off}</button>
          ))}
          <button type="button" className={MENU} onClick={() => { close(); onDouble() }}>{t('复制这一条')}</button>
          <button type="button" className={cx(MENU, 'sm:hidden')} onClick={() => { close(); onDrop() }}>{t('去掉这一条')}</button>
        </>
      )}
    </Popover>
  )
}
