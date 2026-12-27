// The bar of 记录: find, narrow down, and how many are left. What is typed is looked for after a moment's rest; every choice is in the
// address, so Back, a reload and a bookmark bring the same list.
import { useEffect, useRef, useState, type RefObject } from 'react'
import { Keyboard, Search, SlidersHorizontal, Star, X } from 'lucide-react'
import { Button, Checkbox, Field, IconButton, Input, Popover, Select, cx, focusRing, numeric } from '@/components/ui'
import type { HistoryList3 } from '@/features/backtest/contract'
import { SORTS, isFiltered, type RecordFilter } from '@/features/backtest/records'
import { fmtNumber } from '@/lib/format'
import type { HistorySort } from '@/services/backtest'
import { t, tc } from '@/lib/i18n'
import { FrameBar } from '../shared/BacktestFrame'
import { useSpace } from '../shared/space'
import { useDebounced } from '../hooks'
import { KEYS } from './RunsTable'

export type Facets = NonNullable<HistoryList3['facets']>

export interface RecordsBarProps {
  filter: RecordFilter
  onFilter: (changes: Partial<RecordFilter>) => void
  onClear: () => void
  /** What the lists offer; null: not known. */
  facets: Pick<Facets, 'tickers' | 'strategies'> | null
  /** Records that fit, and all there are; null while they are read. */
  found: number | null
  total: number | null
  search: RefObject<HTMLInputElement>
}

const named = (name: string, runs: number) => (runs > 0 ? t('{name}（{count}）', { name, count: runs }) : name)

function useOptions(facets: RecordsBarProps['facets'], filter: RecordFilter) {
  const code = (ticker: string) => ticker.split(':')[1] ?? ticker
  const tickers = (facets?.tickers ?? []).map(({ ticker, name, runs }) => ({ value: ticker, label: named([name, code(ticker)].filter(Boolean).join(' '), runs) }))
  const strategies = (facets?.strategies ?? []).map(({ id, name, runs }) => ({ value: id, label: named(name, runs) }))
  // An address can name one the lists do not have (any more).
  const withOwn = (list: { value: string; label: string }[], own: string, label: string) => (own && !list.some(({ value }) => value === own) ? [{ value: own, label }, ...list] : list)
  return {
    tickers: [{ value: '', label: t('全部股票') }, ...withOwn(tickers, filter.ticker, code(filter.ticker))],
    strategies: [{ value: '', label: t('全部方法') }, ...withOwn(strategies, filter.strategy, t('这个方法'))],
  }
}

function SearchField({ filter, onFilter, search, className }: Pick<RecordsBarProps, 'filter' | 'onFilter' | 'search'> & { className?: string }) {
  const [text, setText] = useState(filter.q)
  const settled = useDebounced(text, 200)
  const sent = useRef(filter.q)
  useEffect(() => {
    if (settled.trim() === sent.current) return
    sent.current = settled.trim()
    onFilter({ q: sent.current })
  }, [settled])
  // The filter changed from elsewhere (Back, 清除筛选).
  useEffect(() => {
    if (filter.q === sent.current) return
    sent.current = filter.q
    setText(filter.q)
  }, [filter.q])
  return (
    <div className={cx('relative min-w-0', className)}>
      <Input
        ref={search} size="sm" type="text" role="searchbox" enterKeyHint="search" value={text} aria-label={t('在记录里找')} placeholder={t('股票、方法、备注')} prefix={<Search size={13} aria-hidden />}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => { if (event.key === 'Escape' && text) { event.preventDefault(); event.stopPropagation(); setText('') } }}
      />
      {text && <button type="button" aria-label={t('清空')} onClick={() => { setText(''); search.current?.focus() }} className={cx('absolute right-1 top-1/2 grid h-5 w-5 -translate-y-1/2 place-items-center rounded text-fg-3 hover:text-fg', focusRing)}><X size={13} aria-hidden /></button>}
    </div>
  )
}

const ON = 'bg-surface-3 text-fg ring-1 ring-inset ring-line-input hover:bg-surface-3'

export function RecordsBar({ filter, onFilter, onClear, facets, found, total, search }: RecordsBarProps) {
  const space = useSpace()
  const options = useOptions(facets, filter)
  const filtered = isFiltered(filter)
  const plain = (value: number) => fmtNumber(value, { digits: 0 }) // exact-ok: how many
  const count = found === null ? null : filtered && total !== null ? t('{found} / {total} 条', { found: plain(found), total: plain(total) }) : t('{count} 条', { count: plain(found) })
  const stock = <Select size="sm" aria-label={t('只看一只股票')} value={filter.ticker} onChange={(event) => onFilter({ ticker: event.target.value })} options={options.tickers} />
  const method = <Select size="sm" aria-label={t('只看一个方法')} value={filter.strategy} onChange={(event) => onFilter({ strategy: event.target.value })} options={options.strategies} />
  if (space === 'phone') {
    const chosen = [filter.ticker, filter.strategy, filter.starred, filter.legacy].filter(Boolean).length
    return (
      <FrameBar label={t('记录的筛选')} className="h-14">
        <SearchField filter={filter} onFilter={onFilter} search={search} className="flex-1" />
        <Popover
          align="end" label={t('筛选和排序')} className="w-72"
          trigger={<Button icon={SlidersHorizontal} aria-label={t('筛选和排序')} className={cx(chosen > 0 && 'text-accent')}>{chosen > 0 ? chosen : tc('records', '筛选')}</Button>}
        >
          <div className="flex flex-col gap-4">
            <Field label={t('股票')}>{stock}</Field>
            <Field label={t('方法')}>{method}</Field>
            <Field label={t('排序')}><Select size="sm" value={filter.sort} onChange={(event) => onFilter({ sort: event.target.value as HistorySort })} options={SORTS.map(({ id, label }) => ({ value: id, label }))} /></Field>
            <Checkbox label={t('只看收藏')} checked={filter.starred} onChange={(event) => onFilter({ starred: event.target.checked })} />
            <div className="flex items-center justify-between text-table text-fg-3"><span className={numeric}>{count}</span>{filtered && <Button size="sm" variant="ghost" onClick={onClear}>{t('清除筛选')}</Button>}</div>
          </div>
        </Popover>
      </FrameBar>
    )
  }
  return (
    <FrameBar label={t('记录的筛选')}>
      <SearchField filter={filter} onFilter={onFilter} search={search} className={space === 'wide' ? 'w-64' : 'w-48'} />
      <div className="w-40 min-w-0">{stock}</div>
      <div className="w-40 min-w-0">{method}</div>
      <Button size="sm" variant="ghost" icon={Star} aria-pressed={filter.starred} onClick={() => onFilter({ starred: !filter.starred })} className={cx(filter.starred && ON)}>{t('只看收藏')}</Button>
      {filtered && <Button size="sm" variant="ghost" icon={X} onClick={onClear}>{t('清除筛选')}</Button>}
      <span className="flex-1" />
      <span role="status" className={cx('whitespace-nowrap text-table text-fg-3', numeric)}>{count}</span>
      <Popover align="end" label={t('记录的快捷键')} trigger={<IconButton icon={Keyboard} label={t('记录的快捷键')} size="sm" tipSide="bottom" tipAlign="end" />}>
        <dl className="grid grid-cols-[max-content_1fr] items-center gap-x-4 gap-y-1.5 text-table">
          {KEYS.map(([keys, does]) => (
            <div key={keys} className="contents"><dt><kbd className="rounded border border-line bg-surface-2 px-1.5 py-0.5 font-sans text-caption text-fg">{keys}</kbd></dt><dd className="text-fg-2">{does}</dd></div>
          ))}
        </dl>
      </Popover>
    </FrameBar>
  )
}
