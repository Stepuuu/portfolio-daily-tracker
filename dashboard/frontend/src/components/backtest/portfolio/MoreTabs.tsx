// The smaller tabs of a result: orders that were not filled at once, what everything cost, years and falls, what was checked, and what it was made with.
import { useState } from 'react'
import { ChevronRight } from 'lucide-react'
import { ScrollBox, cx, focusRing, numeric } from '@/components/ui'
import type { Setting, Trust } from '@/features/backtest/contract'
import type { PortfolioResult } from '@/features/backtest/portfolio/contract'
import { asOneStock, blockedRows, blockedText, measuredBy, namesOf } from '@/features/backtest/portfolio/words'
import { settingGroups } from '@/features/backtest/result3'
import { STATUS_WORD } from '@/features/backtest/words3'
import { fmtMoney, fmtPct } from '@/lib/format'
import { t, tc } from '@/lib/i18n'
import { Drawdowns } from '../result/Drawdowns'
import { YearTable } from '../result/YearTable'
import type { Jump } from '../result/jump'
import { Missing, Part } from '../result/parts'
import { Dated } from '../shared/Dated'
import { useSpace } from '../shared/space'
import { StatusIcon } from '../shared/TrustPanel'

/** 没成交的: the day, the stock, and in one sentence what was wanted, why it did not work and what became of it. */
export function Blocked({ result }: { result: PortfolioResult }) {
  const phone = useSpace() === 'phone'
  const names = namesOf(result)
  const rows = blockedRows(result.blocked)
  if (!rows.length) return <Part title={t('没成交的')}><Missing>{t('每一笔都按想要的数量成交了。')}</Missing></Part>
  return (
    <Part title={t('没成交的')} note={t('第一次没有买够或卖够的单子，最近的在前。')}>
      <ul data-blocked="" className={cx('divide-y divide-line border-t border-line text-table', numeric)}>
        {rows.map((row) => (
          <li key={`${row.date}${row.ticker}${row.side}`} className={cx('min-w-0 py-2', phone ? 'flex flex-col gap-0.5' : 'grid grid-cols-[11.5rem_9rem_minmax(0,1fr)] gap-x-4')}>
            <span className={phone ? 'text-caption text-fg-3' : 'text-fg-2'}>{row.times > 1 ? t('{from} 至 {to}', { from: row.date, to: row.last }) : row.date}{phone && ` · ${names[row.ticker]}`}</span>
            {!phone && <span className="truncate font-medium text-fg">{names[row.ticker]}</span>}
            <span className="min-w-0 text-fg">{blockedText(row)}</span>
          </li>
        ))}
      </ul>
    </Part>
  )
}

/** 成本: what it is made of. How it would be with other costs is not worked out for several stocks. */
export function CostParts({ result: { costs, home } }: { result: PortfolioResult }) {
  if (!costs.parts.length) return <Part title={t('钱花在哪里')}><Missing>{t('没有买卖，就没有成本。')}</Missing></Part>
  const money = (value: number) => fmtMoney(value, home, { digits: 2, exact: true })
  const most = Math.max(...costs.parts.map(({ amount }) => amount))
  const guessed = costs.parts.some(({ key }) => key === 'spread' || key === 'impact')
  return (
    <Part title={t('钱花在哪里')}>
      <p className={cx('text-body text-fg', numeric)}>{t('代价一共 {money}，占本金 {share}', { money: money(costs.total), share: fmtPct(costs.share, { ratio: true, digits: 1 }) })}</p>{/* exact-ok: a share read at a glance */}
      <table data-costs="" className={cx('w-full max-w-3xl text-table', numeric)}>
        <caption className="sr-only">{t('钱花在哪里')}</caption>
        <tbody>
          {costs.parts.map(({ key, label, amount }) => (
            <tr key={key} className="h-7 border-t border-line">
              <th scope="row" className="w-px whitespace-nowrap pr-4 text-left font-normal text-fg-2">{label}</th>
              <td aria-hidden className="align-middle"><span className="block h-1.5 rounded-sm bg-line-input/60" style={{ width: `${(amount / most) * 100}%` }} /></td>
              <td className="w-px whitespace-nowrap pl-4 text-right text-fg">{money(amount)}</td>
            </tr>
          ))}
          <tr className="h-7 border-t border-line-input/60 font-medium text-fg"><th scope="row" colSpan={2} className="text-left font-medium">{t('一共')}</th><td className="text-right">{money(costs.total)}</td></tr>
        </tbody>
      </table>
      <p className="text-caption text-fg-3">{t('收益里已经扣掉这些钱。')}{guessed && t('点差和冲击是估计，另外记在费用旁边，成交价就是当天真的有过的价格。')}</p>
    </Part>
  )
}

export function Years({ result, jump }: { result: PortfolioResult; jump: Jump }) {
  const { fills, drawdowns, series, core } = result
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <YearTable result={{ ...asOneStock(result), trades: fills }} jump={jump} words={{ own: core.strategy.label, other: core[measuredBy(core)].label, trades: { head: tc('core', '成交'), says: t('这一年里买和卖一共成交了几笔。') } }} />
      <Drawdowns result={{ drawdowns, era: 'current', series, trades: fills }} jump={jump} />
    </div>
  )
}

/** 检查: what each check looked at and found; its evidence opens under it. */
export function Checks({ trust, jump }: { trust: Trust; jump: Jump }) {
  const [open, setOpen] = useState<string | null>(null)
  return (
    <Part title={t('做过的检查')}>
      <ul data-checks="" className="border-t border-line">
        {trust.checks.map(({ id, status, title, text, evidence }) => (
          <li key={id} className="border-b border-line py-2">
            <div className="flex items-start gap-2 text-table">
              <span className="mt-[3px]"><StatusIcon status={status} /></span>
              <p className="min-w-0 flex-1 text-fg-2"><span className="font-medium text-fg">{title}</span><span className="mx-1.5 text-fg-3">{STATUS_WORD[status]}</span><Dated text={text} onDay={(day) => jump.days({ from: day, to: day, label: `${day} · ${title}` })} /></p>
              {evidence.length > 0 && (
                <button type="button" aria-expanded={open === id} onClick={() => setOpen(open === id ? null : id)} className={cx('inline-flex shrink-0 items-center gap-0.5 rounded-sm text-fg-2 hover:text-fg', focusRing)}>
                  {t('{count} 条依据', { count: evidence.length })}<ChevronRight size={13} aria-hidden className={cx('transition-transform motion-reduce:transition-none', open === id && 'rotate-90')} />
                </button>
              )}
            </div>
            {open === id && (
              <ScrollBox label={title} className="ml-[22px] mt-1.5 max-h-72">
                <ul className={cx('flex flex-col gap-1 text-caption text-fg-2', numeric)}>
                  {evidence.map((item, index) => <li key={index} className="flex gap-3">{item.date && <span className="shrink-0 text-fg-3">{item.date}</span>}<span className="min-w-0">{item.text}</span></li>)}
                </ul>
              </ScrollBox>
            )}
          </li>
        ))}
      </ul>
    </Part>
  )
}

/** 设定: what it was made with, what of it nobody chose, and what has to be known to read the figures. */
export function MadeWith({ settings, notes }: { settings: Setting[]; notes: PortfolioResult['notes'] }) {
  const own = settings.filter((item) => !item.default).length
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <Part title={t('这次用的设定')} note={t('自己选的 {own} 项，其余 {rest} 项是默认', { own, rest: settings.length - own })}>
        <div data-settings="" className="gap-x-10 sm:columns-2">
          {settingGroups(settings).map(({ id, title, items }) => (
            <div key={id} className="mb-4 break-inside-avoid">
              <h3 className="flex h-7 items-center text-caption text-fg-3">{title}</h3>
              <dl className={cx('text-table', numeric)}>
                {items.map((item) => (
                  <div key={item.key} className="flex min-h-7 items-baseline justify-between gap-4 border-t border-line py-1">
                    <dt className="shrink-0 text-fg-2">{item.label}</dt>
                    <dd className={cx('min-w-0 text-right', item.default ? 'text-fg-2' : 'font-medium text-fg')}>{item.text}{item.default && <span className="ml-1.5 text-caption text-fg-3">{t('默认')}</span>}</dd>
                  </div>
                ))}
              </dl>
            </div>
          ))}
        </div>
      </Part>
      {notes.length > 0 && (
        <Part title={t('还要知道的')}>
          <ul data-result-notes="" className="border-t border-line text-table text-fg-2">{notes.map(({ id, text, ticker }) => <li key={`${id}${ticker ?? ''}`} className="border-b border-line py-1.5">{text}</li>)}</ul>
        </Part>
      )}
    </div>
  )
}
