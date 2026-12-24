// 今日主要涨跌: the holdings with the largest results today either way, and one line for the others. A holding in
// two accounts is one line. The full list is 今日贡献 further down.
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Skeleton, cx, focusRing, numeric } from '@/components/ui'
import { fmtAmount, fmtPct } from '@/lib/format'
import { HOLDINGS_ID } from '@/features/today/attention'
import { keepOf, lastOf } from '@/features/today/firstScreen'
import { movers, type DayPart, type DayParts } from '@/features/today/parts'
import { stockHref } from '@/components/stock'
import { signed } from './cells'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

const listClass = 'grid grid-cols-[minmax(0,1fr)_auto_auto] gap-x-3 text-table'
const rowClass = 'relative -mx-2 grid min-h-7 grid-cols-subgrid col-span-full items-center rounded-md px-2 coarse:min-h-11'

function Row({ part }: { part: DayPart }) {
  return (
    <li className={cx(rowClass, 'transition-colors duration-[120ms] focus-within:bg-surface-2 hover:bg-surface-2')}>
      <Link
        to={stockHref(part.ticker)}
        title={part.name}
        className={cx('min-w-0 truncate rounded-sm text-fg after:absolute after:inset-0 after:content-[""]', focusRing)}
      >
        {part.name}
      </Link>
      <span className={cx('text-right', numeric)}>{part.closed ? <span className="text-fg-3">{t('已清仓')}</span> : signed(fmtPct(part.changePct, { signed: true }), part.changePct)}</span>
      <span className={cx('text-right font-medium', numeric)}>{signed(fmtAmount(part.pnl, 'CNY', { signed: true }).text, part.pnl)}</span>
    </li>
  )
}

/** Three gains, three losses, the others, the unknown ones. */
const MOST = 8
/** Before the first visit: between the two lines of a small portfolio and the seven of a large one. */
const FIRST = 4

/** The list before the figures are there: lines of the same height, as many as last time. */
function Placeholder() {
  const [lines] = useState(() => lastOf('movers', MOST) || FIRST)
  return (
    <ul aria-hidden className={listClass}>
      {Array.from({ length: lines }, (_, index) => (
        <li key={index} className={rowClass}><Skeleton w={index % 2 ? '45%' : '65%'} /><Skeleton w={44} /><Skeleton w={72} /></li>
      ))}
    </ul>
  )
}

export function Movers({ day, loading }: { day: DayParts; loading: boolean }) {
  const { gains, losses, rest, missing } = movers(day.parts)
  const named = gains.length + losses.length
  const others = named > 0 && rest.count > 0
  const lines = Math.max(1, named + (others ? 1 : 0) + (missing.length > 0 ? 1 : 0))
  useEffect(() => {
    if (!loading) keepOf('movers', lines)
  }, [loading, lines])
  return (
    <section aria-label={t('今日主要涨跌')} className="flex min-w-0 flex-col gap-1.5">
      <h2 className="text-table font-medium text-fg-2">{t('今日主要涨跌')}</h2>
      {loading ? <Placeholder /> : (
        <ul className={listClass}>
          {[...gains, ...losses].map((part) => <Row key={part.key} part={part} />)}
          {named === 0 && missing.length === 0 && <li className="col-span-full text-fg-3">{t('持仓今天还没有盈亏变动。')}</li>}
          {others && (
            <li className={cx(rowClass, 'text-fg-3')}>
              <span className="col-span-2">{tx('其余 {count} 项', { count: rest.count })}</span>
              <span className={cx('text-right', numeric)}>{signed(fmtAmount(rest.pnl, 'CNY', { signed: true }).text, rest.pnl)}</span>
            </li>
          )}
          {missing.length > 0 && (
            <li className="col-span-full flex min-h-7 items-center text-warn">
              <a href={`#${HOLDINGS_ID}`} className={cx('rounded-sm underline-offset-4 hover:underline', focusRing)}>
                {missing.length === 1 ? t('{name} 的今日盈亏不可用', { name: missing[0].name }) : t('{count} 项的今日盈亏不可用', { count: missing.length })}
              </a>
            </li>
          )}
        </ul>
      )}
    </section>
  )
}
