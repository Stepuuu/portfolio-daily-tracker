// What the search found, said before any map: the verdict in one sentence, the picked setting against holding the stock, and how sure one can
// be after so many tries. Nothing here is coloured as good news; the only colours are those of the money itself.
import { ArrowRight } from 'lucide-react'
import { Button, cx, numeric } from '@/components/ui'
import type { Param } from '@/features/backtest/contract'
import { FINDINGS, SURE, idle, settingText, type FullStock, type SearchResult } from '@/features/backtest/search3'
import { fmtPct } from '@/lib/format'
import { t } from '@/lib/i18n'
import { StatusIcon } from '../shared/TrustPanel'
import { useSpace } from '../shared/space'
import { Says } from '../result/parts'
import { Return } from './figures'

/** 0.947 is not shown as 95 %: it did not reach it. */
const sureText = (value: number): string => fmtPct(Math.floor(value * 100), { digits: 0 }) // exact-ok: rounded down on purpose

function Sureness({ value, tries, others, earlier }: { value: number; tries: number; /** More stocks in the same list: each is another chance to be lucky. */ others: number; /** Searches before this one were counted in. */ earlier: boolean }) {
  return (
    <div className="flex w-[17rem] max-w-full flex-col gap-1" data-sure="">
      <p className="text-table text-fg-2"><Says name={t('不是碰巧的把握')} says={t('试得多了，总有一组好看。扣掉这一点以后，它好过每天同样仓位的把握有多大。只说明这段历史。')} /> <span className={cx('font-medium text-fg', numeric)}>{sureText(value)}</span></p>
      <div role="img" aria-label={t('把握 {value}，要到 95%', { value: sureText(value) })} className="relative h-2 rounded-sm bg-fg/[.08]">
        <span className="absolute inset-y-0 left-0 rounded-sm bg-fg-3" style={{ width: `${Math.max(0, Math.min(1, value)) * 100}%` }} />
        <span className="absolute inset-y-[-3px] w-0.5 bg-fg" style={{ left: `${SURE * 100}%` }} />
      </div>
      <p className={cx('text-caption text-fg-3', numeric)}>{t('要到 95% 才算数')} · {[earlier ? t('连同以前一共试过 {tries} 组', { tries }) : t('一共试过 {tries} 组', { tries }), ...(others ? [t('另外还有 {count} 只股票', { count: others })] : [])].join(t('，'))}</p>
    </div>
  )
}

export function Finding({ stock, result, params, onOpen, opening }: { stock: FullStock; result: SearchResult; params: Param[]; onOpen: () => void; opening: boolean }) {
  const phone = useSpace() === 'phone'
  const { verdict, train, test } = stock
  const picked = stock.rows[0]
  const said = FINDINGS[verdict.code]
  const rows = [
    { name: t('挑出来的这组'), train: picked.train.total_return, test: idle(picked.test) ? null : picked.test.total_return, strong: true },
    { name: t('每天同样仓位'), train: picked.train.same_exposure_return ?? null, test: picked.test.same_exposure_return ?? verdict.same_exposure_return ?? null, strong: false },
    { name: !test.hold_note ? t('一直持有') : stock.dividends_known === false ? t('价格（不含分红）') : t('价格（含分红）'), says: test.hold_note, train: train.hold_return, test: test.hold_return, strong: false },
  ]
  const cell = phone ? 'pl-3 text-right' : 'pl-5 text-right'
  return (
    <section data-finding={verdict.code} aria-label={t('结论')} className="flex min-w-0 flex-col gap-3">
      <div className="flex min-w-0 gap-2">
        <span className="pt-[5px]"><StatusIcon status={said.status} size={16} /></span>
        <div className="min-w-0">
          <h2 className="text-title font-semibold text-fg">{said.title}</h2>
          <p className="max-w-[60rem] text-body text-fg-2">{verdict.text}</p>
        </div>
      </div>
      <div className={cx('flex min-w-0 gap-x-12 gap-y-4', phone ? 'flex-col' : 'flex-wrap items-start pl-6')}>
        <div className="flex min-w-0 flex-col items-start gap-1">
          <p className="text-table text-fg-2">{t('训练期第一')}</p>
          <p className={cx('text-body font-medium text-fg', numeric)}>{settingText(result, picked, params)}</p>
          <Button size="sm" loading={opening} onClick={onOpen}>{t('打开这组的回测')}<ArrowRight size={14} aria-hidden /></Button>
        </div>
        <table className={cx('whitespace-nowrap text-table', phone && 'w-full', numeric)}>
          <caption className="sr-only">{t('两段时间各自的收益')}</caption>
          <thead>
            <tr className={cx('h-[26px] text-caption text-fg-3', phone && 'whitespace-normal align-bottom')}>
              <td className="pr-4" /><th scope="col" className={cx(cell, 'font-normal')}>{t('训练期（挑）')}</th><th scope="col" className={cx(cell, 'font-normal')}>{t('样本外（检验）')}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.name} className="h-[26px] border-t border-line">
                <th scope="row" title={row.says ?? undefined} className={cx('text-left font-normal', row.strong ? 'text-fg' : 'text-fg-2')}>{row.name}</th>
                {/* What was picked for being the best there says nothing: the first part stands back. */}
                <td className={cx(cell, 'opacity-60')}><Return value={row.train} /></td>
                <td className={cell}><Return value={row.test} className={row.strong ? 'font-semibold' : undefined} /></td>
              </tr>
            ))}
          </tbody>
        </table>
        {verdict.deflated_sharpe !== null && verdict.deflated_sharpe !== undefined && <Sureness value={verdict.deflated_sharpe} tries={verdict.tries ?? stock.rows.length} others={verdict.other_stocks ?? 0} earlier={(verdict.tries ?? 0) > stock.rows.length + (stock.failed?.length ?? 0)} />}
      </div>
    </section>
  )
}
