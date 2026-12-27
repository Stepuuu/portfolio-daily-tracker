import { useQuery } from '@tanstack/react-query'
import { t } from '@/lib/i18n'
import { wakesText } from '@/features/myRule/rule'
import { fetchWhy, whyKey, type WhyPayload } from '@/services/myRule'
import type { RuleCheckPayload } from '@/services/ruleCheck'
import { rowName } from '@/components/trades/rule/Working'
import type { BuyRow, SaleRow } from '@/services/ruleCheck'
import { Reasons } from './Reasons'

function useWhy(data: RuleCheckPayload): WhyPayload | undefined {
  const mine = data.rule.kind === 'mine'
  const { data: why } = useQuery({ queryKey: whyKey(data.account), queryFn: ({ signal }) => fetchWhy(data.account, signal), enabled: mine })
  return mine ? why : undefined
}

/** 当时怎么想的 in a row of 按规则对账, for what departs from his own rule: the same words, and the same answer, as on the evening it was asked. */
export function RowReasons({ data, row }: { data: RuleCheckPayload; row: SaleRow | BuyRow }) {
  const asked = useWhy(data)?.[row.id]
  if (!asked) return null
  return (
    <Reasons
      className="mt-2" subject={asked.subject} options={asked.options} answers={asked.answers} again={asked.again} wakes={asked.asks && wakesText(asked.asks)} lead={t('当时怎么想的？')}
      about={rowName(row, true)}
    />
  )
}

/** The rows of 我的规则 whose request rests: he said 想好了, or the condition is not true now. */
export function useQuietRows(data: RuleCheckPayload): (id: string) => boolean {
  const why = useWhy(data)
  return (id) => Boolean(why?.[id]?.quiet)
}
