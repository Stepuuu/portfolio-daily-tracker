import { Fragment, useState } from 'react'
import { BarList, MethodNote, Panel, cx, type BarListItem } from '@/components/ui'
import { EstimateLines } from '@/components/EstimateLines'
import { DISPLAY_ZONE } from '@/features/today/session'
import { effectEstimates, effectRows, everyEffectEstimated, withheldGroups, type EffectRow } from '@/features/trades/model'
import { fmtAmount, fmtDateTime } from '@/lib/format'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'
import type { TradeSummaryPayload } from '@/services/trades'
import { ReviewLink, reviewHref } from './ReviewLink'

const signed = (amount: string) => fmtAmount(amount, 'CNY', { signed: true })
const bar = (amount: string) => Number(amount) // exact-ok: the length of a bar

/** What the trades did, stock by stock; a row opens that stock's own review. */
export function EffectPanel({ data }: { data: TradeSummaryPayload }) {
  const [all, setAll] = useState(false)
  const { rows, rest, restAmount, untouched } = effectRows(data)
  const withheld = withheldGroups(data.rows)

  const item = (row: EffectRow, indent = false): BarListItem => ({
    key: row.key, label: row.label, sub: row.sub, display: signed(row.amount), size: bar(row.amount), href: reviewHref(row.ticker), indent,
  })
  const items: BarListItem[] = [
    ...rows.map((row) => item(row)),
    ...(rest.length ? [{
      key: 'rest', label: all ? t('其余 {count} 只', { count: rest.length }) : t('展开全部（其余 {count} 只）', { count: rest.length }), display: signed(restAmount), size: bar(restAmount),
      onClick: () => setAll(!all), expanded: all, divider: true,
    }] : []),
    ...(all ? rest.map((row) => item(row, true)) : []),
  ]
  return (
    <Panel
      title={t('每只股票的买卖影响')}
      description={[
        t('按人民币计，和一直不动比'), data.price_time && t('现价取自 {time}', { time: fmtDateTime(data.price_time, { timeZone: DISPLAY_ZONE }) }),
        everyEffectEstimated(data.rows) && t('每只股票的金额都含估算'),
      ].filter(Boolean).join(' · ')}
      actions={(
        <MethodNote align="end">
          <p>{t('只比较股票部分，不含现金汇率和基金。')}</p>
          <p>{t('不动：起点那天的股数一直拿到现在，按现价和当时价格算差额。之后的买卖和分红另算。')}</p>
          <p>{t('分红：起点的股数应得的那部分不归到买卖；后来买入的股数收到的分红算在买入的影响里，卖出的股数没收到的算在卖出的影响里。')}</p>
          <p>{t('买入的影响：按「不买则留现金」比较，现价高于买入价就是正的。卖出的影响：按「不卖则一直拿着」比较，现价低于卖出价就是正的。手续费都已扣除。')}</p>
          <p>{t('外币按成交那天和现在的汇率折成人民币，所以含汇率变动。')}</p>
          <p>{t('点一只股票看它的每笔买卖。那里换了一种比法：只比较卖出，算上后来的买回，买入不和现金比，价格用最近一个收盘价，所以数字和这里不一样。')}</p>
          <p>{t('估算的成交用当日收盘价，没有手续费。账本开始之前没有成交记录，买卖从每日快照的数量变化看出来，日期可能差一个交易日。')}</p>
          <p>{t('已清仓的股票如果卖出后价格变化超过 2.5 倍，可能是拆分，会先不算；更小的拆分认不出来，看到不合理的数字请核对。')}</p>
        </MethodNote>
      )}
    >
      <div className="flex min-w-0 flex-col gap-3">
        {items.length > 0 && (
          <BarList
            caption={t('每只股票的买卖影响')} mode="signed" items={items}
            total={data.total.effect_cny === null ? undefined : { label: t('合计，等于买卖的影响'), display: signed(data.total.effect_cny) }}
          />
        )}
        {withheld.length > 0 && (
          <div className={cx('flex flex-col gap-1 text-table', items.length > 0 && 'border-t border-line pt-3')}>
            <h3 className="font-medium text-warn">{tx('没有算进来的 {count} 只', { count: data.withheld })}</h3>
            <p className="text-fg-3">{t('上面的笔数和金额都不含它们。点进去，有日线的可以看按最近收盘价算的卖出影响。')}</p>
            <ul className="flex flex-col gap-2">
              {withheld.map(({ reason, stocks }) => (
                <li key={reason} className="text-fg-2 [overflow-wrap:anywhere]">
                  <p>{reason}</p>
                  <p className="text-fg-3">
                    {stocks.map((stock, index) => (
                      <Fragment key={stock.ticker}>
                        {index > 0 && t('、')}
                        <ReviewLink ticker={stock.ticker} name={stock.name} className="inline overflow-visible whitespace-normal font-normal" />
                      </Fragment>
                    ))}
                  </p>
                </li>
              ))}
            </ul>
          </div>
        )}
        <EstimateLines
          label={t('这个列表的说明')} estimates={effectEstimates(data.rows)}
          before={untouched > 0 && <li>{tx('另有 {count} 只持有但没有买卖，影响为零，不列出。', { count: untouched })}</li>}
        />
      </div>
    </Panel>
  )
}
