// The alert chip on a Today holding: `提醒 2` (enabled rules for the listing, matched by the rules'
// `identity` from the backend: NYSE:BRK-B held and a rule on NYSE:BRK.B are one listing; and for the
// row's account or every account, as the plan chip). It leads to the stock's page, which lists the
// rules. Neutral, and amber once a rule fired today. All chips read one shared, cheap query (rules without quotes).
import { Link } from 'react-router-dom'
import { cx, focusRing, numeric } from '@/components/ui'
import { holdingRules } from '@/features/alerts/rules'
import { useAlertRules } from '@/components/market/hooks'
import { stockHref } from '@/components/stock'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

export function AlertChip({ ticker, account }: { ticker: string; account?: string | null }) {
  const rules = useAlertRules(false)
  // Today's row extras pass the ticker: its identity is the same rule as the backend's (lib/instrument.ts).
  const watching = holdingRules(rules.data?.items, ticker, account)
  const count = watching.length
  if (!count) return null
  const fired = watching.filter((rule) => rule.state.fire_count_today > 0).length
  return (
    <Link
      to={stockHref(ticker)}
      title={fired ? t('今天有 {fired} 条提醒触发过，点开查看', { fired }) : t('{count} 条启用的提醒，点开查看', { count })}
      className={cx(
        'inline-flex h-5 items-center whitespace-nowrap rounded-full px-2 text-caption font-medium transition-colors duration-[120ms]', numeric, focusRing,
        fired ? 'bg-warn/10 text-warn hover:bg-warn/15' : 'bg-fg/[.08] text-fg-2 hover:bg-fg/[.12] hover:text-fg',
      )}
    >
      {tx('提醒 {count}{fired}', { count, fired: fired > 0 && t(' · 已触发') })}
    </Link>
  )
}

/** For components/today/rowExtras.tsx: `(ticker, account?)`. */
export const renderAlertChip = (ticker: string, account?: string) => <AlertChip ticker={ticker} account={account} />
