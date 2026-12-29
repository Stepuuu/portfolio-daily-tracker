import { useQuery } from '@tanstack/react-query'
import { t } from '@/lib/i18n'
import { beijingToday } from '@/lib/days'
import { cx, numeric } from '@/components/ui'
import { toldText } from '@/features/myRule/reflect'
import { wakesText } from '@/features/myRule/rule'
import { fetchWhy, whyKey, type WhyPayload } from '@/services/myRule'
import type { BuyRow, RuleCheckPayload, SaleRow } from '@/services/ruleCheck'
import { rowName } from '@/components/trades/rule/Working'
import { LINK, Reasons } from './Reasons'
import { EditButton } from './useEdit'

function useWhy(data: RuleCheckPayload): WhyPayload | undefined {
  const mine = data.rule.kind === 'mine'
  const { data: why } = useQuery({ queryKey: whyKey(data.account), queryFn: ({ signal }) => fetchWhy(data.account, signal), enabled: mine })
  return mine ? why : undefined
}

/**
 * In a row of 按规则对账, under his own rule: what the evenings said of it, what he answered, and the way to the rule itself. 当时怎么想的 is asked
 * with the same words as on the evening, for what departs from the rule only; a sale in time has nothing to explain.
 */
export function RowReasons({ data, row }: { data: RuleCheckPayload; row: SaleRow | BuyRow }) {
  const asked = useWhy(data)?.[row.id]
  if (!asked) return null
  const departed = asked.options.length > 0
  const told = toldText(asked.told, departed && 'status' in row && (row.status === 'missed' || row.status === 'late'), beijingToday())
  return (
    <div className={cx('mt-2 flex min-w-0 flex-col gap-1.5 text-table', numeric)}>
      {told && <p data-told="" className="max-w-[64rem] text-fg-2">{told}</p>}
      {departed && (
        <Reasons
          subject={asked.subject} options={asked.options} answers={asked.answers} again={asked.again} wakes={asked.asks && wakesText(asked.asks)} lead={t('当时怎么想的？')}
          about={rowName(row, true)}
        />
      )}
      {departed && <div className="empty:hidden"><EditButton variant="ghost" className={cx('-ml-2', LINK)} /></div>}
    </div>
  )
}

/** The rows of 我的规则 whose request rests: he said 想好了, or the condition is not true now. */
export function useQuietRows(data: RuleCheckPayload): (id: string) => boolean {
  const why = useWhy(data)
  return (id) => Boolean(why?.[id]?.quiet)
}
