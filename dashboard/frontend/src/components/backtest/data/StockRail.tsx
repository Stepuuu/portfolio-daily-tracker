// The stored stocks beside the chart with what each did on its last day: one click or ↑ ↓ and the next one is there, with the same span and lines.
import { useEffect, useRef, type KeyboardEvent } from 'react'
import { Link } from 'react-router-dom'
import { cx, numeric } from '@/components/ui'
import { focusRingInset } from '@/components/ui/cx'
import { codeOf, nameOf, type StockItem } from '@/features/backtest/bars3'
import { t } from '@/lib/i18n'
import { Gain } from '../result/parts'
import { StatusIcon } from '../shared/TrustPanel'
import { stateText } from './StateWord'
import { LIST_PATH, stockPath } from './paths'
import { useQuotes } from './useQuotes'

export function StockRail({ items, ticker, onStock }: { items: StockItem[]; ticker: string; onStock: (step: 1 | -1) => void }) {
  const quotes = useQuotes(items)
  const list = useRef<HTMLUListElement>(null)
  useEffect(() => {
    const row = list.current?.querySelector<HTMLElement>('[aria-current]')
    row?.scrollIntoView({ block: 'nearest' })
    if (row && list.current?.contains(document.activeElement)) row.focus()
  }, [ticker])
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return
    event.preventDefault()
    onStock(event.key === 'ArrowDown' ? 1 : -1)
  }
  return (
    <nav aria-label={t('存过的股票')} className="sticky top-14 flex max-h-[calc(100dvh-128px)] w-44 shrink-0 flex-col self-start">
      <Link to={LIST_PATH} className={cx('mb-1 flex h-7 items-center justify-between rounded-md px-2 text-caption text-fg-3 hover:text-fg', numeric, focusRingInset)}>
        <span>{t('存过的 {count} 只', { count: items.length })}</span><span className="text-accent">{t('全部')}</span>
      </Link>
      <ul ref={list} onKeyDown={onKeyDown} className="min-h-0 overflow-y-auto [scrollbar-width:thin]">
        {items.map((item) => {
          const here = item.ticker === ticker
          const doubtful = item.status === 'warn' || item.status === 'bad'
          return (
            <li key={item.ticker}>
              <Link
                to={stockPath(item.ticker)} aria-current={here ? 'page' : undefined} tabIndex={here ? 0 : -1} title={[nameOf(item), item.name && codeOf(item.ticker), item.last].filter(Boolean).join(' · ')}
                className={cx('flex h-8 min-w-0 items-center gap-2 rounded-md px-2 text-table hover:bg-fg/[.05]', here && 'bg-surface-3 hover:bg-surface-3', focusRingInset)}
              >
                <span className={cx('min-w-0 truncate', here ? 'font-medium text-fg' : 'text-fg-2')}>{nameOf(item)}</span>
                {doubtful && <span className="relative shrink-0" title={stateText(item)}><StatusIcon status={item.status} size={13} /><span className="sr-only">{stateText(item)}</span></span>}
                <span className={cx('ml-auto shrink-0 text-caption', numeric)}><Gain value={quotes.get(item.ticker)?.change} /></span>
              </Link>
            </li>
          )
        })}
      </ul>
    </nav>
  )
}
