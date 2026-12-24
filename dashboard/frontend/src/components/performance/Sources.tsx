import { useState } from 'react'
import { BarList, EmptyState, MethodNote, Panel, QueryState, SegmentedControl, Skeleton, type BarListItem, type QueryLike } from '@/components/ui'
import { EstimateLines } from '@/components/EstimateLines'
import { stockHref } from '@/components/stock'
import { fmtAmount } from '@/lib/format'
import { language, t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'
import {
  UNEXPLAINED, allEstimatedText, sourceEstimates, sourceRows, unexplainedPart, type Late, type SourceGrouping,
} from '@/features/performance/sources'
import { NO_ESTIMATES } from '@/features/performance/estimates'
import type { ContributionPayload } from '@/services/performance'

const GROUPINGS: { value: SourceGrouping; label: string }[] = [
  { value: 'holding', label: t('按持仓') }, { value: 'account', label: t('按账户') }, { value: 'market', label: t('按市场') },
]

const signed = (amount: string) => fmtAmount(amount, 'CNY', { signed: true })
/** A line of English may break after the minus of an amount: a word joiner keeps the two together. */
const unbroken = (text: string | undefined) => (language() === 'en' ? text?.replace(/-(?=\D)/g, '-\u2060') : text)

/** Where the period's result came from. Its rows add up to 收益金额, with the parts no stock can be named for. */
export function Sources({ query, data, account, late }: {
  query: QueryLike
  data: ContributionPayload | undefined
  account: string | null
  /** The days at the end of the period without a holdings snapshot. */
  late: Late | null
}) {
  const [by, setBy] = useState<SourceGrouping>('holding')
  const [all, setAll] = useState(false)
  const [other, setOther] = useState(false)
  // With one account there is nothing to tell apart.
  const options = GROUPINGS.filter((item) => item.value !== 'account' || !account)
  const grouping = options.some((item) => item.value === by) ? by : 'holding'
  const rows = data ? sourceRows(data, { by: grouping, all, other, oneAccount: account !== null, late }) : []
  const items: BarListItem[] = rows.map((row) => ({
    key: row.key, label: row.label, sub: unbroken(row.sub), display: signed(row.amount), indent: row.indent, divider: row.divider,
    size: Number(row.amount), // exact-ok: the length of a bar
    ...(row.ticker ? { href: stockHref(row.ticker) } : {}),
    ...(row.opens === 'rest' ? { onClick: () => setAll(!all), expanded: all } : {}),
    ...(row.opens === 'other' ? { onClick: () => setOther(!other), expanded: other } : {}),
  }))
  const estimates = data && grouping === 'holding' ? sourceEstimates(data) : NO_ESTIMATES
  const unexplained = data !== undefined && data.reason === null && unexplainedPart(data, late) !== null
  return (
    <Panel
      title={t('盈亏来源')}
      description={[t('含分红和汇率变动，按人民币计'), data && allEstimatedText(data)].filter(Boolean).join(' · ')}
      actions={(
        <>
          <MethodNote align="end">
            <p>{t('每只股票：期末市值减期初市值，减去这段时间净买入的金额，加上收到的分红。几个账户都有的股票合成一行，下面写着各账户的金额。')}</p>
            <p>{t('账本开始记账之前没有成交记录，买卖按快照的数量变化和当天价格估算，标为「含估算」；每只都是估算时，只在标题下面说一次。')}</p>
            <p>{t('「其他」里的未能解释，是前后两天快照对不上的差额，照实列出。没有保存持仓快照的日子，盈亏分不到每只股票，单独成一行。')}</p>
            <p>{t('这里含汇率变动，今日页的今日盈亏不含，所以单日的数字会有差别。')}</p>
          </MethodNote>
          <SegmentedControl size="sm" ariaLabel={t('盈亏来源的分组')} options={options} value={grouping} onChange={setBy} />
        </>
      )}
    >
      <QueryState
        query={query} what={t('盈亏来源')} skeleton={<Skeleton lines={8} h={20} />} isEmpty={data !== undefined && items.length === 0}
        empty={<EmptyState inline title={data?.reason ?? t('这段时间没有盈亏来源')} />}
      >
        {() => (
          <div className="flex min-w-0 flex-col gap-3">
            <BarList
              caption={t('盈亏来源')} mode="signed" items={items}
              total={{ label: t('合计，等于收益金额'), display: data!.total === null ? t('不可用') : signed(data!.total) }}
            />
            {unexplained && <p className="text-caption text-fg-3">{tx('{text}。', { text: UNEXPLAINED })}</p>}
            <EstimateLines label={t('含估算的原因')} estimates={estimates} />
          </div>
        )}
      </QueryState>
    </Panel>
  )
}
