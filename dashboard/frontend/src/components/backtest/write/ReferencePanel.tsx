// 说明: everything a strategy can use, found by a word in either language, with one example that can be put into the code. It follows the cursor: the
// name one stands on is the one that is explained. For a rule it explains the indicators, and adds one as a condition.
import { useEffect, useMemo, useRef, useState } from 'react'
import { CornerDownLeft, Search } from 'lucide-react'
import { Button, Input, SegmentedControl, cx } from '@/components/ui'
import { focusRingInset } from '@/components/ui/cx'
import type { IndicatorId, Library } from '@/features/backtest/contract'
import { t, tc } from '@/lib/i18n'
import { CODE_FONT } from '../shared/ProblemNote'
import { SpaceBox, useSpace } from '../shared/space'
import type { Form } from './codeText'
import { GROUPS, entryAt, reference, ruleReference, searched, type Entry } from './reference'

export interface ReferencePanelProps {
  indicators: Library['indicators']
  /** rule: the indicators for the form. Else the way the code is written. */
  form: Form | 'rule'
  /** The code around the cursor, on its line. */
  place: { before: string; after: string } | null
  /** Puts an example into the code; null: the code cannot be changed. */
  onInsert: ((text: string, lines: boolean) => void) | null
  /** Adds the indicator to the rule as a condition. */
  onCondition: (id: IndicatorId) => void
}

interface Item { id: string; group: string | null; name: string; label: string; says: string; entry: Entry | null; indicator: IndicatorId | null }

/** Two columns where there is room for them: it is the width of the panel that counts, which the reader can change. */
export function ReferencePanel(props: ReferencePanelProps) {
  return <SpaceBox className="h-full"><Reference {...props} /></SpaceBox>
}

function Reference({ indicators, form, place, onInsert, onCondition }: ReferencePanelProps) {
  const [query, setQuery] = useState('')
  const [chosen, setChosen] = useState<string | null>(null)
  const [other, setOther] = useState<Form | null>(null)
  const list = useRef<HTMLDivElement>(null)
  const space = useSpace()
  const narrow = space === 'phone'
  const shownForm = form === 'rule' ? 'rule' : other ?? form
  useEffect(() => { setOther(null); setChosen(null) }, [form])
  const entries = useMemo(() => (shownForm === 'rule' ? [] : reference(indicators, shownForm)), [indicators, shownForm])
  const items = useMemo((): Item[] => {
    if (shownForm === 'rule') return searched(ruleReference(indicators), query).map(({ id, label, says }) => ({ id, group: null, name: label, label: '', says, entry: null, indicator: id }))
    return searched(entries, query).map((entry) => ({ id: entry.id, group: query.trim() ? null : entry.group, name: entry.shown, label: entry.label, says: entry.says, entry, indicator: null }))
  }, [shownForm, indicators, entries, query])

  // The help follows the cursor until something is looked for or chosen here.
  const at = place && !query && !other ? entryAt(entries, place.before, place.after) : null
  useEffect(() => { if (at) setChosen(at.id) }, [at?.id])
  const current = items.find(({ id }) => id === chosen) ?? items[0] ?? null
  useEffect(() => { list.current?.querySelector('[aria-selected=true]')?.scrollIntoView({ block: 'nearest' }) }, [current?.id])

  const move = (step: number) => {
    const next = items[Math.max(0, Math.min(items.length - 1, items.findIndex(({ id }) => id === current?.id) + step))]
    if (next) setChosen(next.id)
  }
  const use = (item: Item) => {
    if (item.indicator) onCondition(item.indicator)
    else if (item.entry && onInsert) onInsert(item.entry.example, item.entry.lines === true)
  }
  const button = (item: Item) => (item.indicator ? <Button size="sm" onClick={() => use(item)}>{t('加成买入条件')}</Button>
    : onInsert && <Button size="sm" icon={CornerDownLeft} onClick={() => use(item)}>{t('插入')}</Button>)

  return (
    <div className={cx('text-table', narrow ? 'flex flex-col' : 'grid h-full grid-cols-[minmax(13rem,2fr)_3fr] [&>*]:min-h-0')}>
      <div className={cx('flex min-w-0 flex-col', !narrow && 'border-r border-line')}>
        <div className="sticky top-0 z-[1] flex items-center gap-2 bg-surface px-3 py-1.5">
          <Input
            size="sm" type="search" value={query} prefix={<Search size={13} aria-hidden />} placeholder={shownForm === 'rule' ? t('找一个指标') : t('找止损、均线…')} aria-label={t('在说明里找')}
            onChange={(event) => { setQuery(event.target.value); setChosen(null) }}
            onKeyDown={(event) => {
              if (event.nativeEvent.isComposing) return
              if (event.key === 'ArrowDown' || event.key === 'ArrowUp') { event.preventDefault(); move(event.key === 'ArrowDown' ? 1 : -1) }
              if (event.key === 'Enter' && current) { event.preventDefault(); use(current) }
            }}
          />
          {form !== 'rule' && (
            <SegmentedControl<Form> size="sm" ariaLabel={t('哪一种写法')} value={shownForm as Form} onChange={(next) => { setOther(next === form ? null : next); setChosen(null) }} options={[{ value: 'function', label: tc('form', '函数') }, { value: 'class', label: tc('form', '类') }]} className="shrink-0" />
          )}
        </div>
        <div ref={list} role="listbox" aria-label={t('可以写的')} className={cx('min-w-0 pb-2', !narrow && 'flex-1 overflow-y-auto [overscroll-behavior:contain]')}>
          {items.map((item, index) => {
            const first = item.group !== null && item.group !== items[index - 1]?.group
            const on = item.id === current?.id
            return (
              <div key={item.id} role="presentation">
                {first && <p role="presentation" className="px-3 pb-0.5 pt-2 text-caption text-fg-3">{GROUPS.find(({ id }) => id === item.group)?.label}</p>}
                <button
                  type="button" role="option" aria-selected={on} title={item.label || undefined} onClick={() => setChosen(item.id)} onDoubleClick={() => use(item)}
                  className={cx('flex min-h-[26px] w-full min-w-0 items-baseline justify-between gap-3 px-3 py-[3px] text-left hover:bg-surface-2 coarse:min-h-10 coarse:items-center', on && 'bg-fg/[.08] hover:bg-fg/[.08]', focusRingInset)}
                >
                  <span className={cx('truncate text-fg', item.label ? 'max-w-[62%] shrink-0' : 'min-w-0')} translate="no" style={item.entry ? { fontFamily: CODE_FONT, fontSize: '0.75rem' } : undefined}>{item.name}</span>
                  {item.label && <span className="min-w-0 truncate text-caption text-fg-3">{item.label}</span>}
                </button>
                {narrow && on && <div className="border-y border-line bg-surface-2 px-3 py-2"><Detail item={item} action={button(item)} /></div>}
              </div>
            )
          })}
          {!items.length && <p className="px-3 py-2 text-fg-3">{t('没有找到。换一个词，比如“止损”或 sma。')}</p>}
        </div>
      </div>
      {!narrow && <div aria-live="polite" className="min-w-0 overflow-y-auto px-4 py-2.5 [overscroll-behavior:contain]">{current && <Detail item={current} action={button(current)} />}</div>}
    </div>
  )
}

function Detail({ item, action }: { item: Item; action: React.ReactNode }) {
  return (
    <>
      <div className="flex min-h-7 items-center justify-between gap-3">
        <p className="min-w-0 font-medium text-fg [overflow-wrap:anywhere]">{item.label || item.name}</p>
        {action}
      </div>
      <p className="mt-0.5 text-fg-2">{item.says}</p>
      {item.entry && item.entry.example && (
        <pre translate="no" style={{ fontFamily: CODE_FONT }} className="mt-2 whitespace-pre-wrap rounded-md bg-fg/[.05] px-3 py-2 text-caption leading-[1.125rem] text-fg [overflow-wrap:anywhere]">{item.entry.example.trimEnd().replace(/^ {4}/gm, item.entry.group === 'forms' ? '' : '    ')}</pre>
      )}
    </>
  )
}
