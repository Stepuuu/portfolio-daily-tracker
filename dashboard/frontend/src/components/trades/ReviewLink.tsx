import { Link } from 'react-router-dom'
import { cx, focusRing } from '@/components/ui'
import { stockHref } from '@/components/stock'

/** Where one stock's trades are reviewed: that part of its page. */
export const reviewHref = (ticker: string) => `${stockHref(ticker)}#trades`

/** A stock's name, leading to the review of its trades. */
export function ReviewLink({ ticker, name, className }: { ticker: string; name: string; className?: string }) {
  return (
    <Link
      to={reviewHref(ticker)}
      title={name}
      className={cx('block w-fit min-w-0 max-w-full truncate rounded-sm font-medium text-fg underline-offset-4 hover:text-accent hover:underline', focusRing, className)}
    >
      {name}
    </Link>
  )
}
