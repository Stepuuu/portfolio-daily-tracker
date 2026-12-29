// Choosing the rule, changing it, and what it does not look after: what it would mean is said before he confirms, and nothing of it stands in
// his way. The first sessions are part of what he confirms: when they pass while the dialog is open, the service refuses and he sees the new ones.
import { useState } from 'react'
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, ChevronRight } from 'lucide-react'
import { Button, Checkbox, Dialog, InlineAlert, Skeleton, cx, focusRing, numeric, toast, touchArea } from '@/components/ui'
import { useAppMode } from '@/components/shell/useAppMode'
import {
  MINE, accountsOf, goesOnText, requestName, sameLeftOut, sentences, startsText, startsWords, stocksUnder, stopText, takenHead, toggled, unsettledText, wouldAskText,
} from '@/features/myRule/rule'
import { useMissingPrices, usePriceUpdate } from '@/components/trades/rule/prices'
import { currencyOf } from '@/features/market/format'
import { plainPrice } from '@/features/trades/rule'
import { beijingToday } from '@/lib/days'
import { t, tc } from '@/lib/i18n'
import { stockName } from '@/lib/instrument'
import { getApiErrorMessage, httpStatus } from '@/services/api'
import {
  MY_RULE_STATE_KEY, chooseRule, previewKey, previewRule, stopRule, type LeftOut, type MyRuleState, type PreviewHolding, type RulePreview,
} from '@/services/myRule'
import { TRADES_KEY } from '@/services/trades'
import { LINK } from './Reasons'

const NOTHING: LeftOut = { accounts: [], tickers: [] }

/** The state the service gives after a change, and everything that rests on the rule asked again. */
function useNewState() {
  const client = useQueryClient()
  return (state: MyRuleState) => {
    client.setQueryData(MY_RULE_STATE_KEY, state)
    void client.invalidateQueries({ queryKey: TRADES_KEY })
  }
}

export interface ChooseDialogProps {
  /** The rule to take; `mine`: the one in force stays, only what it does not look after changes. */
  rule: string
  /** What is left out now. */
  leftOut: LeftOut | undefined
  /** Another heading for a change. */
  title?: string
  /** Shows both rules on his own trades first. */
  onCompare?: () => void
  /** The rule is his now. */
  onChosen?: () => void
  onClose: () => void
}

export function ChooseDialog({ rule, leftOut = NOTHING, title: asked, onCompare, onChosen, onClose }: ChooseDialogProps) {
  const { readOnlyReason } = useAppMode()
  const client = useQueryClient()
  const accept = useNewState()
  const [out, setOut] = useState(leftOut)
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const [moved, setMoved] = useState(false)
  const query = useQuery({ queryKey: previewKey(rule, out), queryFn: ({ signal }) => previewRule(rule, out, signal), staleTime: 0, gcTime: 0, placeholderData: keepPreviousData, retry: false })
  const { data, isPlaceholderData: waiting, isFetching, error } = query
  // What the first evening would say needs the prices of all he holds, further back when the new rule looks further.
  const { coming } = useMissingPrices(usePriceUpdate(), waiting ? undefined : data, isFetching, query.refetch)
  const today = beijingToday()
  const onlyOut = rule === MINE
  const unchanged = data !== undefined && (onlyOut || data.same) && sameLeftOut(out, data.old?.left_out ?? leftOut)
  const change = (next: LeftOut) => { setOut(next); setProblem(null) }
  const confirm = async () => {
    if (!data || waiting || busy) return
    setBusy(true)
    setProblem(null)
    try {
      const state = await chooseRule(rule, out, data.token)
      accept(state)
      const starts = startsWords(data.starts, today)
      toast.success(onlyOut ? t('记下了，{starts}算。', { starts }) : data.first ? t('定好了，{starts}每天收盘后替你看着。', { starts }) : t('换好了，{starts}按新的算。', { starts }))
      onClose()
      onChosen?.()
    } catch (exc) {
      setProblem(getApiErrorMessage(exc))
      // Something it rests on has changed: the new days are shown, and he can confirm again.
      if (httpStatus(exc) === 409) {
        setMoved(true)
        await client.invalidateQueries({ queryKey: previewKey(rule, out) })
      }
    } finally {
      setBusy(false)
    }
  }
  const title = onlyOut ? t('哪些归规则管') : asked ?? (!data || data.first ? t('以后就按这条规则') : t('换成这条规则'))
  return (
    <Dialog
      open onClose={onClose} title={title}
      footer={(
        <>
          <Button data-autofocus="" onClick={onClose}>{onlyOut ? t('不改') : !data || data.first ? t('先不定') : t('先不换')}</Button>
          <Button
            variant="primary" loading={busy} disabled={!data || waiting || isFetching || unchanged || error !== null} disabledReason={readOnlyReason} tipAlign="end" onClick={() => void confirm()}
          >
            {onlyOut ? t('就这样') : !data || data.first ? t('就按这条') : t('下个交易日起换')}
          </Button>
        </>
      )}
    >
      <div aria-busy={waiting || undefined} className={cx('flex min-w-0 flex-col gap-4 text-body text-fg', numeric)}>
        {error ? <InlineAlert tone="warn" action={<Button size="sm" onClick={() => void query.refetch()}>{t('重试')}</Button>}>{getApiErrorMessage(error)}</InlineAlert>
          : !data ? <div role="status" aria-label={t('正在加载')}><Skeleton lines={6} h={16} /></div>
          : <Meaning data={data} out={out} onOut={change} onlyOut={onlyOut} coming={coming} today={today} />}
        {onCompare && data && !data.first && !data.same && <Button size="sm" variant="ghost" className={cx('-ml-2 self-start', LINK)} onClick={onCompare}>{t('先看两条规则在你的买卖上差多少')}</Button>}
        {unchanged && !onlyOut && <p className="text-table text-fg-2">{t('和现在的规则一样，不用换。')}</p>}
        {problem && <InlineAlert tone="warn" title={moved ? t('刚才有了变化') : t('没有定下来')}>{sentences(problem, moved && t('上面已经是新的，可以再确认一次。'))}</InlineAlert>}
      </div>
    </Dialog>
  )
}

interface MeaningProps { data: RulePreview; out: LeftOut; onOut: (out: LeftOut) => void; onlyOut: boolean; coming: boolean; today: string }

function Meaning({ data, out, onOut, onlyOut, coming, today }: MeaningProps) {
  const { rule, starts, first, old, holdings, would_ask: would, first_evening: evening, warnings } = data
  const [open, setOpen] = useState(first || onlyOut)
  const count = stocksUnder(holdings)
  const goesOn = !first && !onlyOut && holdings.some(({ under, price }) => under && price === null) ? goesOnText(rule.levels) : null
  const lines = first || !old || onlyOut ? <p>{onlyOut ? rule.sentence : t('{label}：{value}', { label: rule.name, value: rule.sentence })}</p> : (
    <dl className="grid grid-cols-[max-content_minmax(0,1fr)] gap-x-3 gap-y-1">
      <dt className="text-fg-3">{t('现在')}</dt><dd>{old.sentence}</dd>
      <dt className="text-fg-3">{t('换成')}</dt><dd>{rule.sentence}</dd>
    </dl>
  )
  return (
    <>
      <div className="flex flex-col gap-1.5">
        {lines}
        {!onlyOut && old && rule.kind === 'own' && old.name === rule.name && old.sentence !== rule.sentence && (
          <p className="text-table text-warn">{t('条件已变，名称仍是“{name}”。如需改名，请先在编辑器里双击名称。', { name: rule.name })}</p>
        )}
        <p className="text-fg-2">{sentences(startsText(starts, today), !onlyOut && !warnings.some(({ code }) => code === 'before' || code === 'restart') && (first ? t('以前的买卖不算。') : t('以前的不会重算。')))}</p>
        {rule.kind === 'ready' && <p className="text-table text-fg-3">{t('数字是常见的写法，不是推荐。')}</p>}
      </div>
      {holdings.length > 0 && (coming ? <p role="status" className="text-table text-fg-3">{t('正在取行情，取好再说第一个晚上会要求卖哪些。')}</p>
        : evening && <p data-first-evening="" className={cx('text-table', evening.names.length ? 'font-medium text-fg' : 'text-fg-2')}>{evening.text}</p>)}
      {warnings.length > 0 && (
        <ul className="flex flex-col gap-1.5 text-table text-warn">
          {warnings.map(({ code, text }) => <li key={`${code}:${text}`} data-warning={code} className="flex items-start gap-1.5"><AlertTriangle size={14} aria-hidden className="mt-[3px] shrink-0" /><span className="min-w-0">{text}</span></li>)}
        </ul>
      )}
      {goesOn && <p className="text-table text-fg-2">{goesOn}</p>}
      {holdings.length === 0 ? <p className="text-table text-fg-2">{t('手里现在没有股票。以后买的，都归它管。')}</p> : (
        <div className="flex min-w-0 flex-col gap-2">
          {first ? <h3 className="font-medium">{t('已经拿着的 {count} 只，从接手价算起，不看原来的成本', { count })}</h3> : !onlyOut && (
            <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className={cx('flex w-fit items-center gap-1 rounded-sm text-table text-fg-2 hover:text-accent', touchArea, focusRing)}>
              <ChevronRight size={14} aria-hidden className={cx('-ml-1 shrink-0 text-fg-3 transition-transform duration-[120ms]', open && 'rotate-90')} />{t('归它管的 {count} 只', { count })}
            </button>
          )}
          {open && <Holdings holdings={holdings} out={out} onOut={onOut} today={today} />}
        </div>
      )}
      {first && (
        <div className="flex flex-col gap-1 text-table text-fg-2">
          {would && <p>{wouldAskText(would)}</p>}
          <p>{t('每天收盘后，规则要求卖而你还拿着的，会告诉你。不会替你下单，也不会拦着你。')}</p>
        </div>
      )}
    </>
  )
}

/** What the rule looks after: a tick for a stock is one for all accounts, and an account is ticked as a whole. */
function Holdings({ holdings, out, onOut, today }: { holdings: PreviewHolding[]; out: LeftOut; onOut: (out: LeftOut) => void; today: string }) {
  const accounts = accountsOf(holdings, out)
  const taken = holdings.some(({ price }) => price !== null)
  const stops = holdings.some(({ stop }) => stop !== null)
  const unsettled = unsettledText(holdings, today)
  const price = (value: string, ticker: string) => plainPrice(value, currencyOf(ticker)).text
  const head = 'pb-1 text-left text-caption font-normal text-fg-3'
  return (
    <>
      {accounts.length > 1 && (
        <div role="group" aria-label={t('账户')} className="flex flex-wrap gap-x-5 gap-y-1 text-table">
          {accounts.map((account) => <Checkbox key={account} label={account} checked={!out.accounts.includes(account)} onChange={() => onOut({ ...out, accounts: toggled(out.accounts, account) })} />)}
        </div>
      )}
      <table className="w-full text-table">
        <thead>
          <tr className="border-b border-line">
            <th scope="col" className={head}>{t('归它管')}</th>
            {taken && <th scope="col" className={cx(head, 'pl-3 text-right')}>{takenHead(holdings, today)}</th>}
            {stops && <th scope="col" className={cx(head, 'whitespace-nowrap pl-3 text-right')}>{t('止损价')}</th>}
          </tr>
        </thead>
        <tbody>
          {holdings.map((row) => (
            <tr key={`${row.ticker}|${row.account}`} className="border-b border-line align-top last:border-0">
              <td className="py-1.5">
                <Checkbox
                  label={<span className="text-table">{requestName(row)}</span>} checked={row.under} disabled={out.accounts.includes(row.account)}
                  aria-label={t('{name}归规则管', { name: `${stockName(row.name, row.ticker)} · ${row.account}` })}
                  onChange={() => onOut({ ...out, tickers: toggled(out.tickers, row.ticker) })}
                />
                {row.text && <p className={cx('pl-6', row.state === 'condition' ? 'text-warn' : 'text-fg-3')}>{row.text}</p>}
              </td>
              {taken && <td className="whitespace-nowrap py-1.5 pl-3 text-right leading-[22px]">{row.price === null ? <span className="text-fg-3">{row.under ? t('接着原来的算') : ''}</span> : price(row.price, row.ticker)}</td>}
              {stops && <td className="whitespace-nowrap py-1.5 pl-3 text-right leading-[22px]">{row.stop !== null && price(row.stop, row.ticker)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
      {unsettled && <p className="text-table text-fg-3">{unsettled}</p>}
    </>
  )
}

/** 停用: what that ends, and what it does not. */
export function StopDialog({ state, onClose }: { state: MyRuleState; onClose: () => void }) {
  const { readOnlyReason } = useAppMode()
  const accept = useNewState()
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const latest = state.next ?? state.rule
  const stop = async () => {
    if (!latest) return
    setBusy(true)
    setProblem(null)
    try {
      // The version he sees is the one that is stopped: the service refuses when there is a newer one.
      accept(await stopRule(String(latest.id)))
      toast.info(t('停用了。以前的记录都还在。'))
      onClose()
    } catch (exc) {
      setProblem(getApiErrorMessage(exc))
      setBusy(false)
    }
  }
  return (
    <Dialog
      open size="sm" onClose={onClose} title={t('停用我的规则')}
      footer={(
        <>
          <Button data-autofocus="" onClick={onClose}>{t('不停')}</Button>
          <Button variant="warn-outline" loading={busy} disabledReason={readOnlyReason} tipAlign="end" onClick={() => void stop()}>{tc('rule', '停用')}</Button>
        </>
      )}
    >
      <div className="flex flex-col gap-3 text-body text-fg">
        <p>{stopText(state)}</p>
        {problem && <InlineAlert tone="warn">{problem}</InlineAlert>}
      </div>
    </Dialog>
  )
}
