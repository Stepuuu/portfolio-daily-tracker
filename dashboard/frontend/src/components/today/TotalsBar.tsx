// The figures the page leads with: 总资产, then 今日盈亏 and 总盈亏, then a short list with 持仓盈亏, 现金,
// 累计净投入 and, when money is borrowed, 融资负债 with 杠杆 in amber (borrowed cash is never listed as cash).
// Every figure comes from `totals`; a null one says 不可用 and how many inputs are missing; every known figure of
// estimated totals carries its own amber qualifier with the inputs behind it (total assets may be 不可用 while
// the profits are known); a known figure whose percentage could not be computed shows 不可用 for it.
import type { ReactNode } from 'react'
import { LongValue, MethodNote, Skeleton, Stat, cx, numeric } from '@/components/ui'
import { UNAVAILABLE, fmtAmount, fmtPct } from '@/lib/format'
import { accountDebt, cashSplit } from '@/features/today/parts'
import { leverageText, totalsView, type EstimateItem, type Figure } from '@/features/today/totals'
import { decSign, decSum } from '@/features/ledger/decimal'
import type { TodayPayload } from '@/services/today'
import { EstimateNote } from './EstimateNote'
import { Unavailable, signed } from './cells'
import { t } from '@/lib/i18n'

const PCT_UNAVAILABLE = t('百分比无法计算：缺少所需数据，或基数不为正')
const NO_CONVERSION = t('缺少汇率或行情，算不出来')

/** The amber 估算 on one figure: a button listing the inputs, or plain text when the list is empty. */
function EstimateMark({ items, what }: { items: EstimateItem[]; what: string }) {
  if (items.length) return <EstimateNote items={items} what={what} />
  return <span className="text-table text-warn" title={t('部分行情或汇率未经核实，按最近数据估算')}>{t('估算')}</span>
}

/** A figure's percentage (signed, coloured), 不可用 when the backend could not compute it, else nothing. */
function Pct({ figure }: { figure: Figure }) {
  if (figure.pct !== null) return <>{signed(fmtPct(figure.pct, { signed: true }), figure.pct)}</>
  if (figure.pctUnavailable) return <Unavailable title={PCT_UNAVAILABLE} />
  return null
}

function Result({ label, figure, estimates }: { label: string; figure: Figure; estimates: EstimateItem[] }) {
  const sub = figure.pct !== null || figure.pctUnavailable || figure.estimated
    ? (
      <span className="inline-flex flex-wrap items-baseline gap-x-2">
        <Pct figure={figure} />
        {figure.estimated && <EstimateMark items={estimates} what={label} />}
      </span>
    )
    : undefined
  return (
    <Stat
      size="lg"
      label={label}
      tone="auto"
      value={figure.value === null ? null : fmtAmount(figure.value, 'CNY', { signed: true })}
      unavailableReason={figure.missing ?? undefined}
      sub={sub}
    />
  )
}

function Line({ label, warn = false, children }: { label: ReactNode; warn?: boolean; children: ReactNode }) {
  return (
    <div className="flex min-w-0 items-baseline justify-between gap-x-4 py-0.5">
      <dt className={cx('shrink-0', warn ? 'text-warn' : 'text-fg-2')}>{label}</dt>
      <dd className={cx('flex min-w-0 flex-wrap items-baseline justify-end gap-x-2 text-right', warn ? 'font-medium text-warn' : 'text-fg', numeric)}>{children}</dd>
    </div>
  )
}

/** The label of the leading figure, with how all of them are worked out. */
function TotalLabel() {
  return (
    <span className="flex items-baseline justify-between gap-3">
      <span>{t('总资产')}</span>
      <MethodNote align="end">
        <p>{t('总资产：持仓、基金和现金按当前汇率折算成人民币，减去融资负债。')}</p>
        <p>{t('今日盈亏：按各标的所属交易日计算的价格变动和当日交易费用；不含分红、单独记录的费用和汇率变动。')}</p>
        <p>{t('总盈亏：总资产减去账本记录的累计净投入，含已实现盈亏、分红和费用，与收益与回撤里的总盈亏一致。')}</p>
        <p>{t('总盈亏% 相对累计净投入；收益与回撤里的收益率去掉了入金出金的影响，两者不同。')}</p>
        <p>{t('持仓盈亏：未实现盈亏，当前持仓按平均成本计算，不含已卖出的部分。')}</p>
        <p>{t('杠杆：持仓加基金，除以总资产。')}</p>
      </MethodNote>
    </span>
  )
}

/** The same lines without their figures, each as high and about as wide as it will be. */
export function TotalsSkeleton() {
  return (
    <div aria-busy="true" className="flex flex-col gap-4">
      <dl>
        <dt className="text-table text-fg-2"><TotalLabel /></dt>
        <dd className="flex h-10 items-center"><Skeleton w={220} h={28} /></dd>
      </dl>
      <div className="flex flex-wrap gap-x-8 gap-y-3">
        {[t('今日盈亏'), t('总盈亏')].map((label) => (
          <dl key={label}>
            <dt className="text-table text-fg-2">{label}</dt>
            <dd className="flex h-8 items-center"><Skeleton w={190} h={22} /></dd>
          </dl>
        ))}
      </div>
      <dl className="flex flex-col border-t border-line pt-3 text-table">
        {[t('持仓盈亏'), t('现金'), t('累计净投入')].map((label) => <Line key={label} label={label}><Skeleton w={96} /></Line>)}
      </dl>
    </div>
  )
}

export function TotalsBar({ data }: { data: TodayPayload }) {
  const view = totalsView(data)
  const { cash, debt: owed } = cashSplit(data.accounts)
  const { contributed_cny: contributed, leverage } = data.totals
  // Without the backend's total: worked out where no rate is needed, else each currency as it is owed.
  const debt = data.totals.margin_debt_cny ?? decSum(data.accounts.map(accountDebt))
  const holding = view.holding
  const times = leverageText(leverage)
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <Stat
        size="display"
        label={<TotalLabel />}
        value={view.total.value === null ? null : fmtAmount(view.total.value, 'CNY')}
        unavailableReason={view.total.missing ?? undefined}
        sub={view.total.estimated ? <EstimateMark items={view.estimates} what={t('总资产')} /> : undefined}
      />
      <div className="flex flex-wrap gap-x-8 gap-y-3">
        <Result label={t('今日盈亏')} figure={view.day} estimates={view.estimates} />
        <Result label={t('总盈亏')} figure={view.cumulative} estimates={view.estimates} />
      </div>
      <dl className="flex flex-col border-t border-line pt-3 text-table">
        <Line label={t('持仓盈亏')}>
          {holding.value === null
            ? <span className="text-fg-3">{UNAVAILABLE}{holding.missing ? t('（{missing}）', { missing: holding.missing }) : ''}</span>
            : signed(<LongValue value={fmtAmount(holding.value, 'CNY', { signed: true })} />, holding.value)}
          <Pct figure={holding} />
          {holding.estimated && <EstimateMark items={view.estimates} what={t('持仓盈亏')} />}
        </Line>
        {cash.length > 0 && (
          <Line label={t('现金')}>
            {cash.map(([currency, amount]) => <LongValue key={currency} value={fmtAmount(amount, currency)} />)}
          </Line>
        )}
        {contributed !== null && <Line label={t('累计净投入')}><LongValue value={fmtAmount(contributed, 'CNY')} /></Line>}
        {(decSign(debt) === 1 || (debt === null && owed.length > 0)) && (
          <>
            <Line label={t('融资负债')} warn>
              {debt !== null
                ? <LongValue value={fmtAmount(debt, 'CNY')} />
                : <>{owed.map(([currency, amount]) => <LongValue key={currency} value={fmtAmount(amount, currency)} />)}<span title={NO_CONVERSION}>{t('（折合人民币不可用）')}</span></>}
            </Line>
            <Line label={t('杠杆')} warn>
              {times ? <LongValue value={times} /> : <Unavailable title={decSign(data.totals.total_cny) === 1 ? NO_CONVERSION : t('总资产不可用或不为正，算不出杠杆')} />}
            </Line>
          </>
        )}
      </dl>
    </div>
  )
}
