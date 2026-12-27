// One method on several stocks: what each of them says. The more stocks are tried, the likelier one of them looks good, and that is said above.
import { DataTable, cx, numeric, type Column } from '@/components/ui'
import type { Param } from '@/features/backtest/contract'
import { codeOf } from '@/features/backtest/bars3'
import { FINDINGS, SURE, idle, isFull, settingText, type SearchResult, type SearchedStock } from '@/features/backtest/search3'
import { fmtPct } from '@/lib/format'
import { t } from '@/lib/i18n'
import { StatusIcon } from '../shared/TrustPanel'
import { useSpace } from '../shared/space'
import { Held, NONE, Return, RowNote } from './figures'
import { EDGE, SHEET } from '../shared/edge'

export function StocksTable({ result, params, chosen, onChoose }: { result: SearchResult; params: Param[]; chosen: string; onChoose: (ticker: string) => void }) {
  const sure = result.tickers.filter(({ verdict }) => verdict?.code === 'ahead').length
  const phone = useSpace() === 'phone'
  const why = (item: SearchedStock) => (isFull(item) ? null : item.error ?? t('没有返回结果'))
  const finding = (item: SearchedStock) => {
    if (!isFull(item)) return <span className="whitespace-nowrap text-fg-3">{t('没有结果')}</span>
    const { short, status } = FINDINGS[item.verdict.code]
    return <span className="inline-flex items-center gap-1.5 whitespace-nowrap"><StatusIcon status={status} />{short}</span>
  }
  const chance = (item: SearchedStock) => item.verdict?.deflated_sharpe ?? null
  const name = (item: SearchedStock) => (
    <button type="button" onClick={() => onChoose(item.ticker)} aria-pressed={item.ticker === chosen} className="inline-flex max-w-full items-baseline gap-2 text-left">
      <span className="truncate font-medium text-fg">{item.name ?? codeOf(item.ticker)}</span>{item.name && <span className={cx('text-fg-3', numeric)}>{codeOf(item.ticker)}</span>}
    </button>
  )
  const columns: Column<SearchedStock>[] = [
    { key: 'stock', header: t('股票'), width: '20%', render: name },
    { key: 'finding', header: t('结论'), render: finding },
    { key: 'setting', header: t('训练期第一'), render: (item) => (isFull(item) ? <span className={numeric}>{settingText(result, item.rows[0], params)}</span> : NONE) },
    { key: 'own', header: t('样本外收益'), numeric: true, render: (item) => <Return value={isFull(item) && !idle(item.rows[0].test) ? item.rows[0].test.total_return : null} className="font-medium" />, sortValue: (item) => (isFull(item) ? item.rows[0].test.total_return : null) },
    { key: 'same', header: t('同样仓位'), numeric: true, render: (item) => <Return value={isFull(item) ? item.rows[0].test.same_exposure_return ?? item.verdict.same_exposure_return : null} /> },
    { key: 'hold', header: t('一直持有'), numeric: true, hideUnder: 860, render: (item) => <Held of={item.test} /> },
    { key: 'sure', header: t('把握'), numeric: true, sortValue: chance, render: (item) => (chance(item) === null ? NONE : fmtPct(Math.floor(chance(item)! * 100), { digits: 0 })) }, // exact-ok: rounded down on purpose
  ]
  return (
    <section aria-label={t('每只股票的结论')} data-stocks="" className={cx(SHEET, 'flex flex-col gap-3')}>
      <p className={cx('text-body text-fg', numeric)}>
        {sure === 0 ? t('{count} 只股票里，没有一只的把握到了 {sure}%。', { count: result.tickers.length, sure: 100 * SURE }) : t('{count} 只股票里，有 {found} 只的把握到了 {sure}%。', { count: result.tickers.length, found: sure, sure: 100 * SURE })}
        <span className="text-fg-3"> {t('试的股票越多，越容易碰巧有一只看着好。')}</span>
      </p>
      <div className={EDGE}>
        <DataTable
          caption={t('每只股票的结论')} columns={columns} rows={result.tickers} rowKey={(item) => item.ticker} mobile="cards" onRowClick={(item) => onChoose(item.ticker)} rowClassName={(item) => (item.ticker === chosen ? 'bg-accent/10' : undefined)}
          card={(item) => (
            <div className="flex min-w-0 flex-col gap-1 text-table">
              <div className="flex items-baseline justify-between gap-3">{name(item)}{finding(item)}</div>
              {isFull(item) ? <p className={cx('flex flex-wrap gap-x-4 text-fg-2', numeric)}><span>{settingText(result, item.rows[0], params)}</span><span>{t('样本外')} <Return value={item.rows[0].test.total_return} /></span></p> : <p className="text-fg-2">{why(item)}</p>}
            </div>
          )}
          renderRowExtra={(item) => (why(item) && !phone ? <RowNote status="unknown">{why(item)}</RowNote> : null)}
        />
      </div>
    </section>
  )
}
