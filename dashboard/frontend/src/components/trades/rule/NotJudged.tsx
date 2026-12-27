import { useState } from 'react'
import { Panel, cx, numeric } from '@/components/ui'
import { FUNDS, mostlyUnjudged, notJudged, notJudgedName, pricesInDoubt } from '@/features/trades/rule'
import { t } from '@/lib/i18n'
import { stockName } from '@/lib/instrument'
import type { RuleCheckPayload } from '@/services/ruleCheck'

/** What could not be compared, each with its reason, and what is doubtful about the prices. Closed while there is an answer that rests on more than is missing. */
export function NotJudged({ data, coming, answered }: { data: RuleCheckPayload; coming: boolean; answered: boolean }) {
  const items = notJudged(data, coming)
  const doubted = pricesInDoubt(data)
  const [open, setOpen] = useState<boolean | null>(null)
  const shown = open ?? (!answered || mostlyUnjudged(data, coming) !== null)
  return (
    <>
      {(items.length > 0 || (data.funds && !answered)) && (
        <Panel title={t('没有核对的')} fold={{ open: shown, onToggle: () => setOpen(!shown), summary: t('{count} 项', { count: items.length }) }}>
          <ul className={cx('flex flex-col gap-2 text-table', numeric)}>
            {items.map((item, index) => (
              <li key={index} className="flex flex-wrap gap-x-3 [overflow-wrap:anywhere]">
                <span className="text-fg">{notJudgedName(item)}</span><span className="min-w-0 text-fg-2">{item.reason}</span>
              </li>
            ))}
            {data.funds && <li className="text-fg-2">{FUNDS()}</li>}
          </ul>
        </Panel>
      )}
      {doubted.length > 0 && (
        <Panel title={t('行情有疑点的')} description={t('金额照存下的行情算，没有 K 线的日子按停牌算。')}>
          <ul className={cx('flex flex-col gap-2 text-table', numeric)}>
            {doubted.map(({ ticker, name, doubt }) => (
              <li key={ticker} className="flex flex-wrap gap-x-3 [overflow-wrap:anywhere]">
                <span className="text-fg">{stockName(name, ticker)}</span><span className="min-w-0 text-fg-2">{doubt}</span>
              </li>
            ))}
          </ul>
        </Panel>
      )}
    </>
  )
}
