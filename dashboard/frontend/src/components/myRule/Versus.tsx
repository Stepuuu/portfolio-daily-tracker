// 和我的规则比: the rule that is looked at beside the one in force, on his own trades and, one step further, on quotes from before them.
import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { Button, InlineAlert, Panel, Skeleton, cx, numeric, toast } from '@/components/ui'
import { useMissingPrices, usePriceUpdate } from '@/components/trades/rule/prices'
import { useAppMode } from '@/components/shell/useAppMode'
import { EMPTY_METHODS, methodsPath } from '@/features/backtest/methods3'
import { earlierHead, earlierRow, earlierText, leftLines, versusRows, versusTrades } from '@/features/myRule/reflect'
import { sentences, stripKind } from '@/features/myRule/rule'
import { beijingToday } from '@/lib/days'
import { t } from '@/lib/i18n'
import { getApiErrorMessage, httpStatus } from '@/services/api'
import { compareKey, earlierKey, fetchCompare, fetchEarlier, type Comparison } from '@/services/myRule'
import type { ListedRule, RuleCheckPayload } from '@/services/ruleCheck'
import { useFileOf } from './useEdit'
import { useMyRule } from './useMyRule'

const HEAD = 'py-1.5 pl-4 text-right text-caption font-normal text-fg-3 max-sm:pl-3'
const SIDE = 'py-1.5 pl-4 text-right align-top max-sm:pl-3'

/** Only while a rule of his is in force, and another one than that is looked at. */
export function Versus({ data, rules, selected }: { data: RuleCheckPayload; rules: ListedRule[]; selected: ListedRule | undefined }) {
  const { state } = useMyRule()
  const other = state !== undefined && selected?.id === data.rule.id && stripKind(state, selected) === 'change'
  const question = useQuery({
    queryKey: [...compareKey(data.rule.id), data.to, data.rule.sentence], queryFn: ({ signal }) => fetchCompare(data.rule.id, signal), enabled: other,
  })
  const { data: answer, isError, error, refetch } = question
  useEffect(() => {
    if (other && answer && window.location.hash === '#compare') {
      document.querySelector('[data-versus]')?.scrollIntoView({ block: 'center' })
    }
  }, [other, answer])
  if (!other || (isError && httpStatus(error) === 404) || answer?.stocks === 0) return null
  const narrowed = data.range !== 'all' || data.account !== null || data.stocks.some(({ skipped }) => skipped)
  return (
    <Panel data-versus="" title={t('和我的规则比')} description={answer && versusTrades(answer, narrowed, beijingToday())}>
      {answer ? <Content answer={answer} rules={rules} />
        : isError ? <p className="flex flex-wrap items-center gap-2 text-table text-warn">{getApiErrorMessage(error)}<Button size="sm" onClick={() => void refetch()}>{t('重试')}</Button></p>
        : <div role="status" aria-label={t('正在加载')}><Skeleton lines={5} h={16} /></div>}
    </Panel>
  )
}

function Content({ answer, rules }: { answer: Comparison; rules: ListedRule[] }) {
  return (
    <div className={cx('flex min-w-0 flex-col gap-3 text-table text-fg-2', numeric)}>
      <div data-versus-says="" className="flex max-w-[72rem] flex-col gap-1 text-body leading-6 text-fg">{answer.text.map((text) => <p key={text}>{text}</p>)}</div>
      <p>{t('两条规则都从第一笔买卖起模拟。回看则从规则实际生效时算起。')}</p>
      <table className={cx('w-full table-fixed', !answer.clear && 'text-caption')}>
        <thead>
          <tr className="border-b border-line">
            <td className="w-[34%] sm:w-[30%]" /><th scope="col" className={HEAD}>{t('现在的')}</th><th scope="col" className={HEAD}>{t('换成这条')}</th>
          </tr>
        </thead>
        <tbody>
          <tr data-texts="" className="border-b border-line">
            <th scope="row" className="py-1.5 text-left align-top font-normal">{t('怎么写的')}</th>
            <td className={cx(SIDE, 'text-fg')}>{answer.old.sentence}</td><td className={cx(SIDE, 'text-fg')}>{answer.new.sentence}</td>
          </tr>
          {versusRows(answer).map(({ label, old, new: other }) => (
            <tr key={label} className="border-b border-line">
              <th scope="row" className="py-1.5 text-left align-top font-normal">{label}</th><td className={cx(SIDE, 'text-fg')}>{old}</td><td className={cx(SIDE, 'text-fg')}>{other}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {leftLines(answer.left).map((line) => <p key={line} className="max-w-[72rem] text-warn">{line}</p>)}
      {answer.earlier && answer.earlier.tickers.length > 0 && <Before answer={answer} rules={rules} />}
    </div>
  )
}

/** On quotes he had not seen when he thought of the rule: the page of the backtester that compares, or, for rules that only sell, purchases assumed month by month. */
function Before({ answer, rules }: { answer: Comparison; rules: ListedRule[] }) {
  const { readOnlyReason } = useAppMode()
  const { state } = useMyRule()
  const fileOf = useFileOf(rules)
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const { kind, tickers, start, end } = answer.earlier!
  const mine = state?.next ?? state?.rule ?? null
  const compare = async () => {
    if (!mine) return
    setBusy(true)
    try {
      const old = await fileOf(mine)
      if (!old) return void toast.warn(t('你现在这条规则的原文已经不在你的文件里，没法拿去比。'))
      navigate(methodsPath({ ...EMPTY_METHODS, tickers, methods: [old, answer.new.id], period: 'custom', start: start ?? '', end: end ?? '' }))
    } catch (exc) {
      toast.warn(t('没法拿去比：{message}', { message: getApiErrorMessage(exc) }))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="flex min-w-0 flex-col gap-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
        {kind === 'methods' ? <Button size="sm" loading={busy} disabledReason={readOnlyReason} tipAlign="start" onClick={() => void compare()}>{t('放到更早的行情里比')}</Button>
          : <Button size="sm" aria-expanded={open} onClick={() => setOpen(!open)}>{t('放到更早的行情里比')}</Button>}
        <p className="min-w-0 flex-1 basis-80 text-fg-3">
          {sentences(kind === 'methods' ? t('用你第一笔买卖之前的三年，两条规则各跑一遍，旁边有一直拿着的结果。') : t('用你第一笔买卖之前的三年，假定每个月买一次，看两条规则各卖得怎样，旁边有一直拿着的结果。'), t('要是改规则时已经拿那段试过，就换别的股票。'))}
        </p>
      </div>
      {open && <Months rule={answer.new.id} />}
    </div>
  )
}

function Months({ rule }: { rule: string }) {
  const query = useQuery({ queryKey: earlierKey(rule), queryFn: ({ signal }) => fetchEarlier(rule, signal), staleTime: 0 })
  const { data, isFetching, error, refetch } = query
  const { coming } = useMissingPrices(usePriceUpdate(), data, isFetching, refetch)
  if (error && !data) return <InlineAlert tone="warn" action={<Button size="sm" onClick={() => void refetch()}>{t('重试')}</Button>}>{getApiErrorMessage(error)}</InlineAlert>
  if (!data) return <div role="status" aria-label={t('正在加载')}><Skeleton lines={3} h={16} /></div>
  const without = data.stocks.filter(({ reason }) => reason !== null) as { ticker: string; name: string; reason: string }[]
  const [old, other, hold] = earlierRow(data)
  return (
    <div data-earlier="" className="flex min-w-0 flex-col gap-2">
      {coming && <p role="status" className="text-fg-3">{t('还有股票的行情正在取，取好会自动算进来。')}</p>}
      {data.reason && !coming && <p className="text-warn">{data.reason}</p>}
      {data.purchases > 0 && (
        <>
          <table className="w-full table-fixed">
            <thead>
              <tr className="border-b border-line">
                <th scope="col" className="w-[34%] py-1.5 text-left align-bottom text-caption font-normal text-fg-3 sm:w-[30%]">{earlierHead(data)}</th>
                {[t('现在的'), t('换成这条'), t('一直拿着')].map((head) => <th key={head} scope="col" className={cx(HEAD, 'align-bottom')}>{head}</th>)}
              </tr>
            </thead>
            <tbody>
              <tr className="border-b border-line">
                <th scope="row" className="py-1.5 text-left align-top font-normal">{t('{sessions} 个交易日以后，平均', { sessions: data.sessions })}</th>
                {[old, other, hold].map((value, place) => <td key={place} className={cx(SIDE, 'text-fg')}>{value}</td>)}
              </tr>
            </tbody>
          </table>
          <p className="text-fg">{earlierText(data)}</p>
        </>
      )}
      {!coming && leftLines(without).map((line) => <p key={line} className="text-fg-3">{line}</p>)}
    </div>
  )
}
