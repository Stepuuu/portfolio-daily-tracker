import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import { EmptyState, InlineAlert, Page, QueryState, Skeleton, buttonClass, cx } from '@/components/ui'
import { UpdateStrip } from '@/components/backtest/data/UpdateStrip'
import { Answer, Figures } from '@/components/trades/rule/Answer'
import { NotBought } from '@/components/trades/rule/NotBought'
import { NotJudged } from '@/components/trades/rule/NotJudged'
import { Purchases } from '@/components/trades/rule/Purchases'
import { Sales } from '@/components/trades/rule/Sales'
import { useMissingPrices, usePriceUpdate } from '@/components/trades/rule/prices'
import { StillHeld } from '@/components/trades/rule/StillHeld'
import { FirstVisit, Toolbar } from '@/components/trades/rule/Toolbar'
import { ViewSwitch } from '@/components/trades/rule/ViewSwitch'
import { goToRow, type Wanted } from '@/components/trades/rule/Working'
import { Reflection } from '@/components/myRule/Reflection'
import { Strip } from '@/components/myRule/Strip'
import { EditRule } from '@/components/myRule/useEdit'
import { Versus } from '@/components/myRule/Versus'
import { sentenceText } from '@/features/trades/model'
import { stockKey } from '@/features/backtest/bars3'
import {
  answerSentence, beginsText, heldRows, keepMemory, leaveOut, partWith, readMemory, readRuleView, ruleInUse, stageOf, writeRuleView, type RuleMemory, type RuleView, type SalePart,
} from '@/features/trades/rule'
import { beijingToday } from '@/lib/days'
import { t } from '@/lib/i18n'
import { stockName } from '@/lib/instrument'
import { getApiErrorMessage, httpStatus } from '@/services/api'
import { RULES_KEY, fetchRuleCheck, fetchRules, ruleCheckKey, type ListedRule, type PartName, type RuleCheckPayload } from '@/services/ruleCheck'

const NONE: string[] = []
/** How often the page asks again while prices are on their way. */
const AGAIN = 15_000

/** 按规则对账: the owner's own purchases and sales beside one saved rule. It compares and says why; it never says what to do. */
export default function RuleCheck() {
  const [params, setParams] = useSearchParams()
  const view = useMemo(() => readRuleView(params), [params])
  const change = useCallback((next: Partial<RuleView>, replace = false) => setParams((current) => writeRuleView(current, next), { replace }), [setParams])
  const [memory, setMemory] = useState(readMemory)
  const remember = (next: RuleMemory) => {
    setMemory(next)
    keepMemory(next)
  }
  // Always asked again on a visit: he may come back from changing the rule.
  const rules = useQuery({ queryKey: RULES_KEY, queryFn: ({ signal }) => fetchRules(signal), staleTime: 0 })
  const rule = ruleInUse(view.rule, memory.rule, rules.data)
  const skip = (rule !== null && memory.skip[rule]) || NONE
  const prices = usePriceUpdate()
  const query = useQuery({
    queryKey: ruleCheckKey({ rule, range: view.range, account: view.account, skip }),
    queryFn: ({ signal }) => fetchRuleCheck({ rule: rule!, range: view.range, account: view.account, skip }, signal),
    enabled: rule !== null,
    staleTime: 0,
    // The answer to the question before stays on the page, dimmed, while the next one is on its way.
    placeholderData: keepPreviousData,
    // One asked for while another is on its way is that other one: there are never two.
    refetchInterval: prices.running ? AGAIN : false,
  })
  const { data, isPlaceholderData: busy, isPending, isError, isFetching, fetchStatus, error, refetch } = query
  const answered = busy ? undefined : data
  const { coming, started } = useMissingPrices(prices, answered?.quotes, isFetching, refetch)

  // The rule that has given an answer is the one the next visit begins with. It goes into the address too, or 后退 from another rule would not find it.
  const used = answered?.rule.id
  useEffect(() => {
    if (!used) return
    if (used !== memory.rule) remember({ ...memory, rule: used })
    if (!view.rule) change({ rule: used }, true)
  }, [used, view.rule])
  const [accounts, setAccounts] = useState<string[]>([])
  useEffect(() => {
    if (data?.accounts) setAccounts(data.accounts)
  }, [data])

  const listed = rules.data?.rules ?? []
  const names = new Map(data?.stocks.map(({ ticker, name }) => [stockKey(ticker), stockName(name, ticker)]))
  const behind = coming ? new Set(data?.quotes.behind.map(({ ticker }) => ticker)) : new Set<string>()
  const selected = listed.find(({ id }) => id === rule)
  return (
    <Page>
      {/* The bar above and the tabs name the page; this is its heading for screen readers. */}
      <h1 className="sr-only">{t('交易复盘')}</h1>
      <ViewSwitch view="rule" />
      <QueryState query={rules} what={t('规则列表')} skeleton={<Loading />}>
        {() => (rule === null ? rules.data?.booked === false ? <NothingBooked /> : <FirstVisit rules={listed} onPick={(id) => change({ rule: id }, true)} /> : (
          <EditRule rules={listed} onEdited={(id) => remember({ ...memory, rule: id })}>
            <div className="flex min-w-0 flex-col gap-3">
              <Toolbar
                view={view} rule={rule} rules={listed} accounts={data?.accounts ?? accounts} stocks={data?.stocks ?? []} coming={behind} skip={skip}
                onChange={change} onSkip={(tickers) => remember(leaveOut(memory, rule, tickers))}
              />
              {selected && (
                <p data-rule-sentence="" className="max-w-[72rem] text-table text-fg-2">
                  {selected.sentence}{selected.kind === 'ready' && <span className="text-fg-3"> {t('数字是常见的写法，不是推荐。')}</span>}
                </p>
              )}
              <Strip selected={selected} rules={listed} onRule={(id) => change({ rule: id })} />
            </div>
            {(started || prices.running) && <UpdateStrip job={prices.job} names={names} readOnlyReason={prices.readOnlyReason} />}
            {busy && fetchStatus === 'paused' && (
              <InlineAlert tone="warn" title={t('网络已断开')}>{t('下面还是之前选的内容，网络恢复后会自动换成新的。')}</InlineAlert>
            )}
            {isError && httpStatus(error) === 404 && !listed.some(({ id }) => id === rule)
              ? <EmptyState title={t('没有这条规则了')} description={t('可能已经删掉。换一条规则再看。')} />
              // Asking again would bring the same answer: the rule is what is in the way.
              : isError && httpStatus(error) === 422 ? <EmptyState title={t('这条规则不能用来对账')} description={t('{reason}。换一条规则再看。', { reason: getApiErrorMessage(error).replace(/[。.]$/, '') })} />
              : (
                <QueryState query={{ isPending, isError, fetchStatus, error, refetch, data }} what={t('按规则对账')} skeleton={<Loading />}>
                  {() => <Outcome data={data!} rules={listed} busy={busy} coming={coming} onAll={() => change({ range: 'all' })} />}
                </QueryState>
              )}
          </EditRule>
        ))}
      </QueryState>
    </Page>
  )
}


const ledgerLink = <Link to="/ledger" className={buttonClass({ size: 'sm' })}>{t('去看流水')}</Link>

const NothingBooked = () => <EmptyState title={t('还没有可以核对的买卖')} description={t('在流水里记下买入和卖出以后，就能和你的规则对账。')} action={ledgerLink} />

/** Where a figure leads to: focus brings it into sight below the bar at the top. */
const TARGET = 'min-w-0 scroll-mt-20 rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-accent'

interface OutcomeProps {
  data: RuleCheckPayload
  rules: ListedRule[]
  busy: boolean
  coming: boolean
  onAll: () => void
}

function Outcome({ data, rules, busy, coming, onAll }: OutcomeProps) {
  const stage = stageOf(data, coming)
  const [only, setOnly] = useState<SalePart | null>(null)
  const sales = useRef<HTMLDivElement>(null)
  const purchases = useRef<HTMLDivElement>(null)
  /** From a figure to its rows: the keyboard and the screen reader come along. */
  const showPart = (part: PartName) => {
    if (part !== 'bought') setOnly(part)
    requestAnimationFrame(() => (part === 'bought' ? purchases : sales).current?.focus())
  }
  const [wanted, setWanted] = useState<Wanted | null>(null)
  /** From 回看 to the rows of a case, opened, in whichever table has them. */
  const showRows = (rows: string[]) => {
    const row = data.rows.find(({ id }) => rows.includes(id))
    if (row && !heldRows(data).includes(row)) setOnly(partWith(data, row, only))
    setWanted({ rows })
  }
  useEffect(() => (wanted ? goToRow(wanted) : undefined), [wanted])
  if (stage === 'nothing') return <NothingBooked />
  if (stage === 'begins') return <EmptyState {...beginsText(data, beijingToday())} />
  if (stage === 'waiting') {
    return (
      <EmptyState
        title={t('正在取行情')}
        description={t('第一次要先取你买过的 {left} 只股票的日线，通常不到一分钟。取好会自动出结果，可以先去看别的页面。', { left: data.quotes.behind.length })}
      />
    )
  }
  const parts = {
    period: () => <EmptyState title={t('这段时间没有买入')} description={t('换一个更长的时间范围，或者去流水看看有没有漏记。')} action={ledgerLink} />,
    skipped: () => <EmptyState title={t('股票都去掉了')} description={t('在上面选上要看的股票，就会重新核对。')} />,
    unjudged: () => <p role="status" className="text-body leading-6 text-warn">{data.total.reason ?? t('没有能核对的买卖，原因在下面。')}</p>,
    answer: () => <Answer data={data} coming={coming} />,
  }
  // Keep the reflection or comparison above the open positions on a phone.
  const after = 'max-sm:order-1'
  return (
    <div aria-busy={busy || undefined} className={cx('flex min-w-0 flex-col gap-6 transition-opacity duration-[120ms]', busy && 'opacity-60')}>
      {stage === 'answer' && <p role="status" className="sr-only">{!busy && sentenceText(answerSentence(data))}</p>}
      {parts[stage]()}
      {stage === 'answer' && <div className={cx('empty:hidden', after)}><Figures data={data} onPart={showPart} /></div>}
      {stage === 'answer' && (
        <div className="empty:hidden">
          {data.rule.kind === 'mine' ? <Reflection data={data} onRows={showRows} /> : <Versus data={data} rules={rules} selected={rules.find(({ id }) => id === data.rule.id)} />}
        </div>
      )}
      {wanted && data.rule.kind === 'mine' && (
        <button type="button" className="self-start text-table text-accent" onClick={() => document.querySelector('[data-reflection]')?.scrollIntoView({ block: 'center' })}>{t('回到回看')}</button>
      )}
      {stage !== 'skipped' && <StillHeld data={data} wanted={wanted} onAll={onAll} />}
      <div className={cx('flex min-w-0 flex-col gap-6 empty:hidden', after)}>
        {stage === 'answer' && (
          <>
            <div ref={sales} tabIndex={-1} className={cx(TARGET, 'empty:hidden')}><Sales data={data} only={only} wanted={wanted} onOnly={setOnly} /></div>
            {data.bought.length > 0 && <div ref={purchases} tabIndex={-1} className={TARGET}><Purchases data={data} wanted={wanted} /></div>}
            <NotBought data={data} />
          </>
        )}
        <NotJudged data={data} coming={coming} answered={stage === 'answer'} />
      </div>
    </div>
  )
}

/** The shape of the first screen while the trades are being compared. */
function Loading() {
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-2.5 py-1">
        <Skeleton w="50%" h={14} />
        <p className="animate-delayed-in text-caption text-fg-3">{t('正在逐笔核对…')}</p>
      </div>
      <div className="grid h-[98px] grid-cols-2 gap-px overflow-hidden rounded-lg border border-line bg-surface p-4 max-sm:h-[210px] sm:grid-cols-6">
        {Array.from({ length: 6 }, (_, item) => <Skeleton key={item} w="60%" h={14} />)}
      </div>
      <div className="rounded-lg border border-line bg-surface p-4"><Skeleton lines={8} h={20} /></div>
    </div>
  )
}
