// How an amount was worked out, opened in place under its row; and the small parts that every table of 按规则对账 shares.
import { Fragment, useEffect, useState, type ReactNode } from 'react'
import { ChevronRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Badge, LongValue, cx, focusRing, numeric, touchArea } from '@/components/ui'
import { reviewHref } from '@/components/trades/ReviewLink'
import { comparedAmount, purchaseText, statusWord, type WorkLine } from '@/features/trades/rule'
import { fmtAmount, fmtQty, toneOf } from '@/lib/format'
import { stockName } from '@/lib/instrument'
import { t } from '@/lib/i18n'
import { pnlTextClass } from '@/lib/pnlColor'
import type { BuyRow, SaleRow } from '@/services/ruleCheck'

/** Rows that another part of the page leads to. */
export interface Wanted { rows: string[] }

/** Which rows are open: those that were clicked, and those that are wanted. */
export function useOpenRows(wanted: Wanted | null = null) {
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set())
  useEffect(() => { if (wanted) setOpen((current) => new Set([...current, ...wanted.rows])) }, [wanted])
  const toggle = (id: string) => setOpen((current) => {
    const next = new Set(current)
    if (!next.delete(id)) next.add(id)
    return next
  })
  return { isOpen: (id: string) => open.has(id), toggle }
}

const shares = (quantity: string) => t('{quantity} 股', { quantity: fmtQty(quantity) })
/** What tells a row from another of the same stock. */
export const rowDetail = (row: SaleRow | BuyRow): string =>
  ('status' in row ? [purchaseText(row), statusWord(row), shares(row.shares.actual)] : [shares(row.quantity)]).join(t('，'))

/** What a row is called where only its button is read out, without the cells beside it. */
export const rowName = (row: SaleRow | BuyRow, account: boolean): string =>
  [stockName(row.name, row.ticker), ...(account ? [row.account] : []), rowDetail(row)].join(t('，'))

/** Goes to the first of the wanted rows that is there, once its table has opened it: what opens after a jump moves the row away again. Returns what calls it off. */
export function goToRow({ rows }: Wanted) {
  let frame = 0
  const look = (left: number) => {
    const button = [...document.querySelectorAll<HTMLElement>('[data-opens]')].find((one) => rows.includes(one.dataset.opens!) && one.offsetParent !== null)
    if (left > 0 && button?.getAttribute('aria-expanded') !== 'true') {
      frame = requestAnimationFrame(() => look(left - 1))
      return
    }
    button?.focus({ preventScroll: true })
    button?.scrollIntoView({ block: 'center' })
  }
  frame = requestAnimationFrame(() => look(20))
  return () => cancelAnimationFrame(frame)
}

/** The first cell of a row that opens: a click anywhere on the row does the same, this is how the keyboard gets there. `about`: which row it is, where the cell alone does not say so to a screen reader. */
export function OpenButton({ id, open, onClick, children, about, className }: { id: string; open: boolean; onClick: () => void; children: ReactNode; about?: string; className?: string }) {
  return (
    <button type="button" data-opens={id} aria-expanded={open} onClick={onClick} className={cx('flex w-fit min-w-0 max-w-full items-center gap-1 rounded-sm text-left hover:text-accent', touchArea, focusRing, className)}>
      <ChevronRight size={14} aria-hidden className={cx('-ml-1 shrink-0 text-fg-3 transition-transform duration-[120ms]', open && 'rotate-90')} />
      <span className="min-w-0 truncate">{children}</span>
      <span className="sr-only">{about && `${t('，')}${about}`}{t('，怎么算的')}</span>
    </button>
  )
}

/**
 * "示例银行 · 长期账户": the account only while there are several in the table. `under`: below the name, where the columns beside it need the
 * room; a text says which purchase it is, for rows that look the same but for it.
 */
export function StockCell({ row, account, under = false }: { row: { name: string; ticker: string; account: string }; account: boolean; under?: boolean | string }) {
  const name = stockName(row.name, row.ticker)
  if (!under) return <>{name}{account && <span className="font-normal text-fg-3"> · {row.account}</span>}</>
  return (
    <div className={cx('max-w-[11rem]', (account || under !== true) && 'sm:py-1')}>
      <div title={name} className="truncate font-medium">{name}</div>
      {account && <div className="truncate text-caption text-fg-3">{row.account}</div>}
      {under !== true && <div className={cx('truncate text-caption text-fg-3', numeric)}>{under}</div>}
    </div>
  )
}

interface ComparedRow { difference: string | null; difference_cny: string | null; currency: string; reason: string | null }

/** 比照做, in the colour of its direction. Without an amount it says why: 算在买入里 is neither zero nor a dash. */
export function Compared({ row, strong = false }: { row: ComparedRow; strong?: boolean }) {
  const amount = comparedAmount(row.difference, row.difference_cny, row.currency)
  if (!amount) return <span className="text-fg-3">{row.reason ?? t('不可用')}</span>
  const shown = fmtAmount(amount.value, amount.currency, { signed: true })
  return <span className={cx(numeric, pnlTextClass(toneOf(shown.text)), strong && 'font-medium')}><LongValue value={shown} /></span>
}

/** One step under the other: "2026-03-09 @ 9.35" and then "2026-03-18 @ 10.35 又买回". A price stays with its @. */
export function Steps({ lines }: { lines: string[] }) {
  return (
    <div className={cx(lines.length > 1 && 'py-1.5', numeric)}>
      {lines.map((line, index) => <div key={index} className={index ? 'text-caption text-fg-3' : undefined}>{line.replaceAll('@ ', '@\u00a0')}</div>)}
    </div>
  )
}

/** `ended`: from when to when 我的规则 looked after the shares of a row it left open. `quiet`: its request rests. */
export function Marks({ row, old, ended = null, quiet = false }: { row: { before_rule: boolean; estimated: boolean }; old: boolean; ended?: string | null; quiet?: boolean }) {
  return (
    <>
      {old && row.before_rule && <Badge title={t('这条规则现在的写法是在这之后存下的')}>{t('规则存下之前')}</Badge>}
      {ended && <Badge title={t('那天以后规则停用了，或者不再管这只股票，差额只算到那天')}>{ended}</Badge>}
      {quiet && <Badge>{t('先不提醒')}</Badge>}
      {row.estimated && <Badge tone="warn" title={t('从账本之前的每日快照看出来：按当日收盘价估算，没有手续费')}>{t('估算')}</Badge>}
    </>
  )
}

/** `children`: anything more about the row, under its sums. */
export function Working({ lines, ticker, children }: { lines: WorkLine[]; ticker: string; children?: ReactNode }) {
  return (
    <div data-row-ignore="" data-working="" className={cx('cursor-auto py-2 text-table max-sm:mt-2 max-sm:border-t max-sm:border-line', numeric)}>
      <p className="mb-1 text-caption text-fg-3">{t('怎么算的')}</p>
      <dl className="grid max-w-[64rem] grid-cols-[max-content_minmax(0,1fr)] gap-x-4 gap-y-1.5">
        {lines.map(({ who, text, steps, result, notes }, index) => (
          <Fragment key={index}>
            <dt className="text-fg-3">{who}</dt>
            <dd className="min-w-0 text-fg-2 [overflow-wrap:anywhere]">
              {text && <p>{text}</p>}
              {result !== undefined && <p>{steps && `${steps} `}<span className="whitespace-nowrap font-medium text-fg">{result}</span></p>}
              {notes?.map((note) => <p key={note} className="text-fg-3">{note}</p>)}
            </dd>
          </Fragment>
        ))}
      </dl>
      {children}
      <Link to={reviewHref(ticker)} className={cx('mt-2 inline-block rounded-sm text-accent underline-offset-4 hover:underline', touchArea, focusRing)}>{t('看这只股票的买卖')}</Link>
    </div>
  )
}
