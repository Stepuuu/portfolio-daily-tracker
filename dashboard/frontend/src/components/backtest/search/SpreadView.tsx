// One setting on many stocks. Nothing was picked, so there are no two parts: each stock has one run over the whole time beside holding it and
// holding the same share of it every day. What counts is how it did on all of them, said first; one stock that did well says nothing.
import { Button, DataTable, cx, numeric, type Column } from '@/components/ui'
import type { Param } from '@/features/backtest/contract'
import { codeOf } from '@/features/backtest/bars3'
import { periodText } from '@/features/backtest/form3'
import { FINDINGS, SPREAD_SAYS, formOfResult, idle, isSpread, median, paramsText, type SearchResult, type SearchedStock } from '@/features/backtest/search3'
import { fmtPct } from '@/lib/format'
import { t, tc } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'
import { StatusIcon } from '../shared/TrustPanel'
import { useSpace } from '../shared/space'
import { Held, NONE, Points, Return, RowNote } from './figures'
import { EDGE, SHEET } from '../shared/edge'

/** What the method made beyond the same share of the stock held every day; null when it never bought or that cannot be worked out. */
const beyond = (item: SearchedStock): number | null => {
  const whole = isSpread(item) ? item.whole : null
  return !whole || idle(whole) || whole.total_return === null || whole.same_exposure_return === null || whole.same_exposure_return === undefined ? null : whole.total_return - whole.same_exposure_return
}

/** The difference as a bar from the middle line, all on one scale: the eye sees whether it leans to one side. */
function Lean({ value, most }: { value: number; most: number }) {
  const wide = !most ? 0 : (Math.abs(value) / most) * 50
  return (
    <span aria-hidden className="relative block h-4 w-full min-w-24">
      <span className="absolute inset-y-0 left-1/2 w-px bg-line-input" />
      <span className="absolute inset-y-1 rounded-[1px] bg-fg-3" style={value < 0 ? { right: '50%', width: `${wide}%` } : { left: '50%', width: `${wide}%` }} />
    </span>
  )
}

/** What has to be known about the figures of a stock: why there are none, that they begin later than asked, and the remarks of its run. */
const remarks = (item: SearchedStock): string[] => [item.error ?? item.note, item.counts_text, ...item.notes ?? []].flatMap((text) => (text ? [text.replace(/[。.]$/, '')] : []))

export function SpreadView({ result, params, opening, onOpen }: { result: SearchResult; params: Param[]; opening: string | null; onOpen: (stock: SearchedStock) => void }) {
  const phone = useSpace() === 'phone'
  const leans = result.tickers.map(beyond).filter((value): value is number => value !== null)
  const most = Math.max(0, ...leans.map(Math.abs))
  const middle = median(leans)
  const setting = paramsText(result, params)
  const whole = (item: SearchedStock) => (isSpread(item) && !idle(item.whole) ? item.whole : null)
  const failed = (item: SearchedStock) => <span className="text-fg-2">{item.error ?? t('没有返回结果')}</span>
  const says = (item: SearchedStock) => (isSpread(item) ? <span title={item.verdict.text} className="inline-flex items-center gap-1.5 whitespace-nowrap"><StatusIcon status={FINDINGS[item.verdict.code].status} />{SPREAD_SAYS[item.verdict.code]}</span> : <span className="whitespace-nowrap text-fg-3">{t('没有结果')}</span>)
  const open = (item: SearchedStock) => (isSpread(item)
    ? <Button size="sm" variant="ghost" className="text-accent" loading={opening === item.ticker} disabled={opening !== null && opening !== item.ticker} aria-label={t('打开{setting}的回测', { setting: item.name ?? codeOf(item.ticker) })} onClick={() => onOpen(item)}>{t('打开')}</Button> : null)
  const name = (item: SearchedStock) => <span className="inline-flex max-w-full items-baseline gap-2"><span className="truncate font-medium text-fg">{item.name ?? codeOf(item.ticker)}</span>{item.name && <span className={cx('text-fg-3', numeric)}>{codeOf(item.ticker)}</span>}</span>
  const columns: Column<SearchedStock>[] = [
    { key: 'stock', header: t('股票'), width: '18%', render: name },
    { key: 'own', header: t('收益'), numeric: true, render: (item) => <Return value={whole(item)?.total_return} className="font-medium" />, sortValue: (item) => whole(item)?.total_return ?? null },
    { key: 'same', header: t('同样仓位'), numeric: true, render: (item) => <Return value={whole(item)?.same_exposure_return} />, sortValue: (item) => whole(item)?.same_exposure_return ?? null },
    { key: 'beyond', header: tc('spread', '多赚（百分点）'), numeric: true, render: (item) => <Points value={beyond(item)} />, sortValue: beyond },
    { key: 'lean', header: <span className="sr-only">{t('多赚或少赚')}</span>, label: t('多赚或少赚'), hideUnder: 1080, width: 140, render: (item) => beyond(item) !== null && <Lean value={beyond(item)!} most={most} /> },
    { key: 'hold', header: t('一直持有'), numeric: true, render: (item) => <Held of={item.whole} />, sortValue: (item) => item.whole?.hold_return ?? null },
    { key: 'depth', header: tc('spans', '最大回撤'), numeric: true, hideUnder: 860, render: (item) => { const value = whole(item)?.max_drawdown ?? null; return value === null ? NONE : fmtPct(value, { ratio: true, digits: 1 }) }, sortValue: (item) => whole(item)?.max_drawdown ?? null }, // exact-ok: one place for reading
    { key: 'trades', header: t('交易'), numeric: true, hideUnder: 760, render: (item) => (isSpread(item) ? item.whole.closed_trades : NONE), sortValue: (item) => item.whole?.closed_trades ?? null },
    { key: 'says', header: t('结论'), render: says },
    { key: 'open', header: <span className="sr-only">{t('打开')}</span>, label: t('打开'), width: 72, align: 'right', render: open },
  ]
  return (
    <div data-search={result.sweep_id} className={cx(SHEET, 'flex flex-col gap-4 pt-4')}>
      <div className="min-w-0">
        <p className={cx('mb-3 min-w-0 truncate text-table text-fg-2', numeric)}><span className="font-medium text-fg">{result.preset_name}</span>{setting && ` · ${setting}`} · {periodText(formOfResult(result))}</p>
        <h2 data-summary="" className="text-title font-semibold text-fg">{result.summary}</h2>
        {middle !== null && leans.length > 1 && <p className={cx('text-body text-fg-2', numeric)}>{tx('比每天同样仓位多赚的，中间数是 {middle} 个百分点。', { middle: <Points value={middle} /> })}</p>}
      </div>
      <div data-spread="" className={EDGE}>
        <DataTable
          caption={t('每只股票的结果')} columns={columns} rows={result.tickers} rowKey={(item) => item.ticker} mobile="cards"
          card={(item) => (
            <div className="flex min-w-0 flex-col gap-1 text-table">
              <div className="flex items-center justify-between gap-3">{name(item)}{open(item)}</div>
              {isSpread(item) ? <><p className={cx('flex flex-wrap gap-x-4 text-fg-2', numeric)}><span>{t('收益')} <Return value={whole(item)?.total_return} /></span><span>{t('同样仓位')} <Return value={whole(item)?.same_exposure_return} /></span><span>{t('一直持有')} <Held of={item.whole} /></span></p><p>{says(item)}</p>{item.note && <p className="text-caption">{item.note}</p>}</> : failed(item)}
            </div>
          )}
          renderRowExtra={(item) => (remarks(item).length > 0 && !phone ? <RowNote status={item.error ? 'unknown' : item.note ? 'warn' : 'skipped'}>{remarks(item).join(t('；'))}</RowNote> : null)}
        />
      </div>
    </div>
  )
}
