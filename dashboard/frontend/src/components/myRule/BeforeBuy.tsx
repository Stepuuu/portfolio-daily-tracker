// 对照我的规则, under the plan check of a booking: one line for a purchase the rule does not ask for. Most bookings are written after the
// trade, so it is a mirror and no brake: it never blocks, and it says nothing when the rule asks for the purchase or there is no rule.
import { useQuery } from '@tanstack/react-query'
import { Info } from 'lucide-react'
import { cx, numeric } from '@/components/ui'
import { useMissingPrices, usePriceUpdate } from '@/components/trades/rule/prices'
import type { Proposal } from '@/features/ledger/types'
import { beforeBuyLines } from '@/features/myRule/rule'
import { t } from '@/lib/i18n'
import { httpStatus } from '@/services/api'
import { fetchPurchaseCheck, purchaseKey } from '@/services/myRule'
import { useMyRule } from './useMyRule'

export function BeforeBuy({ proposal }: { proposal: Proposal }) {
  const { state } = useMyRule()
  const asked = Boolean(state?.rule ?? state?.next) && !proposal.receipt && proposal.events.some(({ kind }) => kind === 'buy')
  return asked ? <Against proposal={proposal} /> : null
}

function Against({ proposal }: { proposal: Proposal }) {
  const { data, error, isFetching, refetch } = useQuery({
    queryKey: purchaseKey(proposal.id), queryFn: ({ signal }) => fetchPurchaseCheck(proposal.id, signal), staleTime: 0, refetchOnWindowFocus: false,
  })
  // A stock he has never held may have no prices here: they are fetched once, and then it is asked again.
  useMissingPrices(usePriceUpdate(), data, isFetching, refetch)
  const lines = data ? beforeBuyLines(data, proposal.events) : error && httpStatus(error) !== 404 ? [t('暂时对照不了你的规则。')] : []
  if (!lines.length) return null
  return (
    <section aria-label={t('对照我的规则')} data-before-buy="" className="flex flex-col gap-2">
      <h3 className="text-table font-medium text-fg-2">{t('对照我的规则')}</h3>
      <ul className={cx('flex flex-col gap-1 text-table text-fg-2', numeric)}>
        {lines.map((line, index) => <li key={`${index}:${line}`} className="flex items-start gap-1.5"><Info size={14} aria-hidden className="mt-[3px] shrink-0 text-fg-3" /><span className="min-w-0 break-words">{line}</span></li>)}
      </ul>
    </section>
  )
}
