import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { cx, focusRing } from '@/components/ui'
import { codeOf } from '@/lib/instrument'
import { stockHref } from './href'

export interface StockLinkProps {
  /** `EXCH:CODE`, or `IDX:` for an index. */
  ticker: string
  /** The display name; the code stands in when it is not known. */
  name?: string | null
  /** A quiet second line (the code, the account, marks). It is not part of the link. */
  sub?: ReactNode
  className?: string
}

/** A stock's name, leading to its page. Every table and list that names a stock uses this one. */
export function StockLink({ ticker, name, sub, className }: StockLinkProps) {
  const text = name?.trim() || codeOf(ticker) || ticker
  const link = (
    <Link
      to={stockHref(ticker)}
      title={text}
      // A row that opens something else on click must not also act on this one.
      onClick={(event) => event.stopPropagation()}
      className={cx('block w-fit min-w-0 max-w-full truncate rounded-sm font-medium text-fg underline-offset-4 hover:text-accent hover:underline', focusRing, className)}
    >
      {text}
    </Link>
  )
  if (sub === undefined || sub === null) return link
  return (
    // Two lines need air of their own in a table: a cell has none above and below (see DataTable).
    <div className="min-w-0 py-1.5">
      {link}
      <div className="min-w-0 text-caption text-fg-3">{sub}</div>
    </div>
  )
}
