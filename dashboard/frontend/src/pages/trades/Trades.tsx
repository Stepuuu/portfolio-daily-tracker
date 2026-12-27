import { useCallback, useEffect, useMemo, useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import { Button, EmptyState, InlineAlert, Page, QueryState, SegmentedControl, Select, Skeleton, buttonClass, cx } from '@/components/ui'
import { Facts, Sentence } from '@/components/trades/Sentence'
import { EffectPanel } from '@/components/trades/EffectPanel'
import { RealizedPanel } from '@/components/trades/RealizedPanel'
import { SellsPanel } from '@/components/trades/SellsPanel'
import { SummaryFigures } from '@/components/trades/SummaryFigures'
import { ViewSwitch } from '@/components/trades/rule/ViewSwitch'
import { RANGES, readView, sentenceText, summaryFacts, summarySentence, writeView, type TradesView } from '@/features/trades/model'
import { keepView, lastView, pageView, switchView } from '@/features/trades/rule'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'
import { httpStatus } from '@/services/api'
import { fetchTradeSummary, tradeSummaryKey, type TradeSummaryPayload } from '@/services/trades'
import RuleCheck from './RuleCheck'

const ALL = ''

/** The period and the account. Everything below follows them. */
function Toolbar({ view, accounts, onChange }: { view: TradesView; accounts: string[]; onChange: (change: Partial<TradesView>) => void }) {
  // An account from the address stays in the list even when the server does not know it.
  const names = view.account && !accounts.includes(view.account) ? [...accounts, view.account] : accounts
  return (
    <div role="group" aria-label={t('显示范围')} className="flex flex-wrap items-center gap-x-4 gap-y-3">
      <SegmentedControl ariaLabel={t('时间范围')} options={RANGES} value={view.range} onChange={(range) => onChange({ range })} />
      {(names.length > 1 || view.account) && (
        <Select
          aria-label={t('账户')}
          className="w-36"
          value={view.account ?? ALL}
          options={[{ value: ALL, label: t('全部账户') }, ...names.map((name) => ({ value: name, label: name }))]}
          onChange={(event) => onChange({ account: event.target.value || null })}
        />
      )}
    </div>
  )
}

const ledgerLink = <Link to="/ledger" className={buttonClass({ size: 'sm' })}>{t('去看流水')}</Link>

/** 交易复盘: the owner's own trades against not trading at all, or against a rule; without a word in the address the half used last. */
export default function Trades() {
  const [params, setParams] = useSearchParams()
  const view = pageView(params, lastView())
  useEffect(() => {
    keepView(view)
    // Named in the address, or 后退 would open the half used last instead of the one that stood there.
    if (!params.has('view')) setParams((current) => switchView(current, view), { replace: true })
  }, [params, view])
  return view === 'rule' ? <RuleCheck /> : <Compare />
}

/** 和不动比: did the owner's own buying and selling help, over all stocks. One stock's trades are on its own page. */
function Compare() {
  const [params, setParams] = useSearchParams()
  const view = useMemo(() => readView(params), [params])
  const change = useCallback((next: Partial<TradesView>) => setParams((current) => writeView(current, next)), [setParams])
  const query = useQuery({
    queryKey: tradeSummaryKey(view.range, view.account ?? undefined),
    queryFn: ({ signal }) => fetchTradeSummary(view.range, view.account ?? undefined, signal),
    // The answer to the question before stays on the page, dimmed, while the next one is on its way.
    placeholderData: keepPreviousData,
    // An account nobody recorded stays unknown; a failed read is tried once more.
    retry: (count, error) => count < 1 && (httpStatus(error) ?? 500) >= 500,
  })
  const data = query.data
  const [accounts, setAccounts] = useState<string[]>([])
  useEffect(() => {
    if (data?.accounts) setAccounts(data.accounts)
  }, [data])
  const busy = query.isPlaceholderData
  // While the next answer is on its way the sentence still tells about the one before.
  const [asked, setAsked] = useState(view.account)
  if (!busy && asked !== view.account) setAsked(view.account)
  const told = busy ? asked : view.account
  const { isPending, isError, fetchStatus, error, refetch } = query
  return (
    <Page>
      {/* The bar above and the tabs name the page; this is its heading for screen readers. */}
      <h1 className="sr-only">{t('交易复盘')}</h1>
      <ViewSwitch view="compare" />
      <Toolbar view={view} accounts={data?.accounts ?? accounts} onChange={change} />
      {busy && fetchStatus === 'paused' && (
        <InlineAlert tone="warn" title={t('网络已断开')}>{t('下面还是之前选的内容，网络恢复后会自动换成新的。')}</InlineAlert>
      )}
      {/* Without isPlaceholderData: this page dims its own content, so what was opened in it stays open. */}
      <QueryState query={{ isPending, isError, fetchStatus, error, refetch, data }} what={t('交易复盘')} skeleton={<Loading />}>
        {() => <Overview data={data!} account={told} busy={busy} everything={view.range === 'all'} onRetry={() => void refetch()} />}
      </QueryState>
    </Page>
  )
}

interface OverviewProps {
  data: TradeSummaryPayload
  account: string | null
  busy: boolean
  /** The period is the whole history: there is no longer one to try. */
  everything: boolean
  onRetry: () => void
}

function Overview({ data, account, busy, everything, onRetry }: OverviewProps) {
  const sentence = summarySentence(data, account)
  if (data.reason !== null) {
    return (
      <EmptyState
        title={t('还没有可以回看的买卖')}
        description={t('在流水里记下买入和卖出，或者积累几天每日快照以后，这里会比较你的买卖和一直不动的结果。')}
        action={ledgerLink}
      />
    )
  }
  if (!data.total.trades) {
    return (
      <EmptyState
        title={data.from ? t('从 {from} 到现在没有买卖', { from: data.from }) : t('这段时间没有买卖')}
        description={everything
          ? t('没有买卖就没有可以比较的。去流水看看有没有漏记。')
          : t('没有买卖就没有可以比较的。可以换一个更长的时间范围，或者去流水看看有没有漏记。')}
        action={ledgerLink}
      />
    )
  }
  return (
    <div aria-busy={busy || undefined} className={cx('flex min-w-0 flex-col gap-6 transition-opacity duration-[120ms]', busy && 'opacity-60')}>
      <p role="status" className="sr-only">{!busy && (sentence ? sentenceText(sentence) : data.total.reason)}</p>
      <div className="flex min-w-0 flex-col gap-1.5">
        {sentence
          ? <Sentence parts={sentence} />
          : (
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <p className="text-body leading-6 text-warn">{tx('现在算不出你的买卖有没有帮助：{reason}。', { reason: data.total.reason ?? t('数据不全') })}</p>
              <Button size="sm" onClick={onRetry}>{t('重试')}</Button>
            </div>
          )}
        <Facts facts={summaryFacts(data)} />
      </div>
      <SummaryFigures data={data} />
      <EffectPanel data={data} />
      <RealizedPanel data={data} />
      <SellsPanel data={data} />
    </div>
  )
}

/** The shape of the first screen while quotes are being read. */
function Loading() {
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-2.5 py-1">
        <Skeleton w="50%" h={14} />
        <p className="animate-delayed-in text-caption text-fg-3">{t('正在读取每笔买卖和现在的行情…')}</p>
      </div>
      <div className="grid h-[98px] grid-cols-2 gap-px overflow-hidden rounded-lg border border-line bg-surface p-4 max-sm:h-[210px] sm:grid-cols-6">
        {Array.from({ length: 6 }, (_, item) => <Skeleton key={item} w="60%" h={14} />)}
      </div>
      <div className="rounded-lg border border-line bg-surface p-4"><Skeleton lines={8} h={20} /></div>
    </div>
  )
}
