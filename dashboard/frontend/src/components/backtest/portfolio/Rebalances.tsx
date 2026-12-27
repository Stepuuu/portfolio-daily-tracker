// 每次调仓: every evening of decision, the newest first, with what was moved and what that cost. Opened, it says for every stock how many shares were
// wanted and how many there were in the end, and lists every single fill, so that anybody can add it up.
import { Fragment, useState } from 'react'
import { ChevronRight } from 'lucide-react'
import { Button, ScrollBox, cx, focusRing, numeric } from '@/components/ui'
import type { PortfolioFill, PortfolioResult, Rebalance } from '@/features/backtest/portfolio/contract'
import { feesOf, namesOf, newestFirst, stockWord, tradedOnes } from '@/features/backtest/portfolio/words'
import { currencyFor } from '@/features/backtest/form3'
import { fmtTickerPrice } from '@/features/market/format'
import { fmtMoney, fmtNumber, fmtPct, fmtQty } from '@/lib/format'
import { t } from '@/lib/i18n'
import { CELL, HEAD, Missing, Part, Th } from '../result/parts'
import { useSpace } from '../shared/space'

/** Shown before the rest is asked for. */
const FIRST = 24

const side = (fill: PortfolioFill) => (fill.side === 'buy' ? t('买 {shares} 股', { shares: fmtQty(fill.shares) }) : t('卖 {shares} 股', { shares: fmtQty(fill.shares) }))

export function Rebalances({ result }: { result: PortfolioResult }) {
  const phone = useSpace() === 'phone'
  const [open, setOpen] = useState<string | null>(null)
  const [all, setAll] = useState(false)
  const { rebalances, home } = result
  const rows = newestFirst(rebalances)
  const shown = all || rows.length <= FIRST + 6 ? rows : rows.slice(0, FIRST)
  const money = (value: number) => fmtMoney(value, home, { digits: 0 }) // exact-ok: whole units for reading; the fills have every cent
  const off = ({ off: value }: Rebalance) => fmtPct(value, { ratio: true, digits: 1 }) // exact-ok: how far it is off, at a glance
  if (!rows.length) return <Part title={t('每次调仓')}><Missing>{t('一次都没有调过。')}</Missing></Part>
  const toggle = (date: string) => (
    <button type="button" aria-expanded={open === date} onClick={(event) => { event.stopPropagation(); setOpen(open === date ? null : date) }} className={cx('inline-flex items-center gap-1 rounded-sm font-medium text-fg', focusRing)}>
      <ChevronRight size={14} aria-hidden className={cx('shrink-0 text-fg-3 transition-transform motion-reduce:transition-none', open === date && 'rotate-90')} />{date}
    </button>
  )
  const more = shown.length < rows.length && <Button size="sm" variant="ghost" className="self-start" onClick={() => setAll(true)}>{t('列出全部 {count} 次', { count: rows.length })}</Button>
  const note = t('决定了 {count} 次，其中 {traded} 次有买卖。点开看每只股票和每一笔。', { count: rows.length, traded: tradedOnes(rebalances) })
  if (phone) {
    return (
      <Part title={t('每次调仓')}>
        <p className="text-table text-fg-3">{note}</p>
        <ul data-rebalances="" className={cx('divide-y divide-line border-t border-line text-table', numeric)}>
          {shown.map((row) => (
            <li key={row.date} className="min-w-0 py-2" onClick={() => setOpen(open === row.date ? null : row.date)}>
              <div className="flex min-h-7 items-center justify-between gap-3">{toggle(row.date)}<span className="text-fg">{row.done_on ? t('买卖 {amount}', { amount: money(row.traded) }) : <span className="text-fg-3">{t('没有买卖')}</span>}</span></div>
              <p className="pl-[18px] text-caption text-fg-3">{[...(row.done_on ? [t('成本 {amount}', { amount: money(row.costs) })] : []), t('离目标还差 {share}', { share: off(row) })].join(' · ')}</p>
              {open === row.date && <div className="mt-2" onClick={(event) => event.stopPropagation()}><Opened row={row} result={result} phone /></div>}
            </li>
          ))}
        </ul>
        {more}
      </Part>
    )
  }
  return (
    <Part title={t('每次调仓')} note={note}>
      <table data-rebalances="" className={cx('w-full whitespace-nowrap text-table', numeric)}>
        <caption className="sr-only">{t('每次调仓')}</caption>
        <thead>
          <tr className={HEAD}>
            <Th left says={t('那天收盘后决定，下一次开盘去买卖。')}>{t('哪天决定')}</Th><Th>{t('账户那天值')}</Th><Th says={t('买和卖加在一起。')}>{t('买卖了多少钱')}</Th><Th>{t('花掉的成本')}</Th>
            <Th says={t('买卖做完后，手上的和想要的比例还差多少，占账户的多少。只能买整手，所以总会差一点；差得多的，原因点开看。')}>{t('离目标还差')}</Th><Th>{t('做完那天')}</Th>
          </tr>
        </thead>
        <tbody>
          {shown.map((row) => (
            <Fragment key={row.date}>
              <tr onClick={() => setOpen(open === row.date ? null : row.date)} className="h-8 cursor-pointer border-t border-line hover:bg-surface-2">
                <td className="text-left">{toggle(row.date)}</td><td className={cx(CELL, 'text-fg-2')}>{money(row.value)}</td>
                <td className={cx(CELL, row.done_on ? 'text-fg' : 'text-fg-3')}>{row.done_on ? money(row.traded) : t('没有买卖')}</td><td className={cx(CELL, 'text-fg-2')}>{row.done_on ? money(row.costs) : '—'}</td>
                <td className={cx(CELL, 'text-fg-2')}>{off(row)}</td><td className={cx(CELL, 'text-fg-3')}>{row.done_on ?? '—'}</td>
              </tr>
              {open === row.date && <tr><td colSpan={6} className="whitespace-normal pb-3 pl-[18px]"><Opened row={row} result={result} phone={false} /></td></tr>}
            </Fragment>
          ))}
        </tbody>
      </table>
      {more}
    </Part>
  )
}

const LITTLE = 'w-full whitespace-nowrap text-table'

function Opened({ row, result, phone }: { row: Rebalance; result: PortfolioResult; phone: boolean }) {
  const names = namesOf(result)
  const word = (ticker: string) => names[ticker] ?? stockWord(ticker)
  const fills = result.fills.filter(({ decided }) => decided === row.date)
  const cell = cx(CELL, 'py-1 text-fg-2')
  return (
    <div data-opened={row.date} className={cx('flex min-w-0 flex-col gap-3 rounded-md bg-surface-2 px-3 py-2', numeric)}>
      <ScrollBox label={t('每只股票想要多少、最后多少')} className="min-w-0">
        <table className={LITTLE}>
          <caption className="sr-only">{t('每只股票想要多少、最后多少')}</caption>
          <thead><tr className={HEAD}><Th left>{t('股票')}</Th><Th>{t('之前')}</Th><Th>{t('目标')}</Th><Th>{t('之后')}</Th>{!phone && <th scope="col" className="pl-6 text-left font-normal">{t('没到目标的原因')}</th>}</tr></thead>
          <tbody>
            {row.rows.map(({ ticker, target, before, after, text }) => (
              <tr key={ticker} className="border-t border-line align-top">
                <td className={cx('py-1 text-left text-fg', phone ? 'whitespace-normal' : 'whitespace-nowrap')}>{word(ticker)}{phone && text && <span className="block text-caption text-fg-3">{text}</span>}</td>
                <td className={cell}>{fmtQty(before)}</td><td className={cell}>{fmtQty(target)}</td><td className={cx(cell, '!text-fg')}>{fmtQty(after)}</td>
                {!phone && <td className="w-full py-1 pl-6 text-left text-fg-3">{text}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </ScrollBox>
      {fills.length === 0 ? <p className="text-table text-fg-3">{t('这次没有买卖。')}</p> : phone ? <FillList fills={fills} word={word} result={result} /> : <FillTable fills={fills} word={word} result={result} />}
    </div>
  )
}

interface FillsProps { fills: PortfolioFill[]; word: (ticker: string) => string; result: PortfolioResult }

/** What a list has to say of every fill: a column of nothing but zeros says nothing. */
const saysOf = ({ result: { fills, mixed } }: FillsProps) => ({ size: fills.some((fill) => fill.spread_cost + fill.impact_cost > 0), tax: fills.some(({ dividend_tax: tax }) => tax > 0), mixed })
const amount = (value: number, ticker: string) => fmtMoney(value, currencyFor(ticker), { digits: 2, exact: true })
const priceOf = ({ price, ticker }: PortfolioFill) => fmtTickerPrice(String(price), ticker, currencyFor(ticker), { symbol: true })
const rateText = (value: number) => fmtNumber(value, { digits: 4 }) // exact-ok: a rate as it is quoted

function FillTable(props: FillsProps) {
  const { fills, word, result } = props
  const { size, tax, mixed } = saysOf(props)
  const cell = cx(CELL, 'py-1 text-fg-2')
  return (
    <ScrollBox label={t('每一笔成交')} className="min-w-0">
      <table data-fills="" className={LITTLE}>
        <caption className="sr-only">{t('每一笔成交')}</caption>
        <thead>
          <tr className={HEAD}>
            <Th left>{t('成交那天')}</Th><Th left>{t('股票')}</Th><Th>{t('买卖')}</Th><Th>{t('成交价')}</Th><Th>{t('费用')}</Th>{size && <><Th>{t('点差')}</Th><Th>{t('冲击')}</Th></>}{tax && <Th>{t('股息税')}</Th>}
            {mixed && <><Th says={t('一块钱外币那天值多少人民币。')}>{t('汇率')}</Th><Th>{t('换汇')}</Th></>}
          </tr>
        </thead>
        <tbody>
          {fills.map((fill) => (
            <tr key={`${fill.date}${fill.ticker}${fill.side}`} className="border-t border-line">
              <td className="py-1 text-left text-fg-2">{fill.date}</td><td className="py-1 pr-4 text-left text-fg">{word(fill.ticker)}</td><td className={cx(cell, '!text-fg')}>{side(fill)}</td>
              <td className={cell}>{priceOf(fill)}</td><td className={cell}>{amount(feesOf(fill), fill.ticker)}</td>
              {size && <><td className={cell}>{amount(fill.spread_cost, fill.ticker)}</td><td className={cell}>{amount(fill.impact_cost, fill.ticker)}</td></>}{tax && <td className={cell}>{amount(fill.dividend_tax, fill.ticker)}</td>}
              {mixed && <><td className={cell}>{fill.rate === 1 ? '—' : rateText(fill.rate)}</td><td className={cell}>{fill.exchange ? fmtMoney(fill.exchange, result.home, { digits: 2, exact: true }) : '—'}</td></>}
            </tr>
          ))}
        </tbody>
      </table>
    </ScrollBox>
  )
}

/** The same on a phone, two lines each. */
function FillList(props: FillsProps) {
  const { fills, word, result } = props
  const { size } = saysOf(props)
  return (
    <ul data-fills="" aria-label={t('每一笔成交')} className="divide-y divide-line border-t border-line text-table">
      {fills.map((fill) => (
        <li key={`${fill.date}${fill.ticker}${fill.side}`} className="py-1.5">
          <p className="text-fg">{t('{day} {name}：{what}，每股 {price}', { day: fill.date.slice(5), name: word(fill.ticker), what: side(fill), price: priceOf(fill) })}</p>
          <p className="text-caption text-fg-3">
            {[
              `${t('费用')} ${amount(feesOf(fill), fill.ticker)}`, ...(size ? [`${t('点差')} ${amount(fill.spread_cost, fill.ticker)}`, `${t('冲击')} ${amount(fill.impact_cost, fill.ticker)}`] : []),
              ...(fill.dividend_tax ? [`${t('股息税')} ${amount(fill.dividend_tax, fill.ticker)}`] : []),
              ...(fill.rate === 1 ? [] : [`${t('汇率')} ${rateText(fill.rate)}`, `${t('换汇')} ${fmtMoney(fill.exchange, result.home, { digits: 2, exact: true })}`]),
            ].join(' · ')}
          </p>
        </li>
      ))}
    </ul>
  )
}
