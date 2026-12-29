// 回看: was it the rule, or keeping it. What he did as the rule asked and what he did not, each with what came of it. Every count, every sentence
// and every reason leads to its cases, and a case to its row in the tables of the page.
import { useEffect, useRef, useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { ChevronRight } from 'lucide-react'
import { Button, MethodNote, Panel, Skeleton, cx, focusRing, numeric, touchArea } from '@/components/ui'
import {
  caseText, columnHeads, pickTitle, picked, reasonText, reflectionRows, saidOf, samePick, type Picked, type ReflectionCell, type ReflectionRow,
} from '@/features/myRule/reflect'
import { fmtAmount } from '@/lib/format'
import { beijingToday } from '@/lib/days'
import { t } from '@/lib/i18n'
import { httpStatus } from '@/services/api'
import { fetchReflection, reflectionKey, type Reflection as Answer } from '@/services/myRule'
import type { RuleCheckPayload } from '@/services/ruleCheck'

/** A text that leads somewhere, inside a table or a sentence. */
const LEADS = cx('rounded-sm text-left underline decoration-fg-3/60 decoration-dotted underline-offset-4 hover:text-accent aria-expanded:text-accent', touchArea, focusRing)
const LIST = 'reflection-cases'

/** `onRows`: shows these rows of the page's tables, opened. */
export function Reflection({ data, onRows }: { data: RuleCheckPayload; onRows: (rows: string[]) => void }) {
  const { range, account, total, to } = data
  const { parts } = total
  // Without a sale in time and without a departure there is nothing to look back on.
  const something = (['missed', 'late', 'early', 'bought', 'on_time'] as const).some((part) => parts[part].count > 0)
  const question = { range, account, skip: data.stocks.filter(({ skipped }) => skipped).map(({ ticker }) => ticker) }
  const query = useQuery({
    // Asked again whenever the rows under it have changed: the two are the same trades.
    queryKey: [...reflectionKey(question), to, total.departed_cny, ...data.rows.map(({ id }) => id)], queryFn: ({ signal }) => fetchReflection(question, signal),
    enabled: something, placeholderData: keepPreviousData,
  })
  const { data: answer, isError, error, refetch, isPlaceholderData: busy } = query
  if (!something || (isError && httpStatus(error) === 404) || (answer && !answer.cases.length)) return null
  return (
    <Panel
      data-reflection="" aria-busy={busy || undefined} title={t('回看：是规则的问题，还是纪律的问题')} className={cx('transition-opacity duration-[120ms]', busy && 'opacity-60')}
      actions={(
        <MethodNote align="end">
          <p>{t('照做的看卖了以后：比再拿 20 个交易日多还是少。没照做的看和规则的差额。')}</p>
          <p>{t('同一卖出要求涉及多笔买入时，合并计为一次。日期按规则发出要求的那天显示。')}</p>
          <p>{t('接手的股票从接手价算，以前的盈亏不算在规则头上。')}</p>
          <p>{t('还没定的，金额是到最近一个收盘价为止的，不算进结论。')}</p>
        </MethodNote>
      )}
    >
      {answer ? <Content answer={answer} several={data.accounts.length > 1 && account === null} onRows={onRows} />
        : isError ? <p className="flex flex-wrap items-center gap-2 text-table text-warn">{t('回看暂时读不到。')}<Button size="sm" onClick={() => void refetch()}>{t('重试')}</Button></p>
        : <div role="status" aria-label={t('正在加载')}><Skeleton lines={4} h={16} /></div>}
    </Panel>
  )
}

function Content({ answer, several, onRows }: { answer: Answer; several: boolean; onRows: (rows: string[]) => void }) {
  const [pick, setPick] = useState<Picked | null>(null)
  const list = useRef<HTMLDivElement>(null)
  // The list stands under the whole panel: on a phone the click alone would show nothing.
  useEffect(() => { if (pick) list.current?.scrollIntoView({ block: 'nearest' }) }, [pick])
  const toggle = (next: Picked) => setPick((now) => (samePick(now, next) ? null : next))
  const open = (one: Picked) => ({ 'aria-expanded': samePick(pick, one), 'aria-controls': LIST, onClick: () => toggle(one) })
  const cases = pick ? picked(answer, pick) : []
  const today = beijingToday()
  return (
    <div className={cx('flex min-w-0 flex-col gap-3 text-table', numeric)}>
      <table className="w-full max-sm:block sm:table-fixed">
        <thead className="max-sm:sr-only">
          <tr className="border-b border-line text-left text-caption text-fg-3">
            <td />{columnHeads().map((head) => <th key={head} scope="col" className="py-1.5 pr-4 font-normal">{head}</th>)}
          </tr>
        </thead>
        <tbody className="max-sm:block">{reflectionRows(answer).map((row) => <Row key={row.head} row={row} open={open} />)}</tbody>
      </table>
      <div className="order-first flex flex-col gap-1.5">
        {answer.say.map(({ code, text }) => {
          const about = saidOf(code)
          return (
            <p key={code} data-say={code} className="max-w-[72rem] text-body leading-6 text-fg">
              {text}{about && picked(answer, about).length > 0 && <button type="button" {...open(about)} className={cx(LEADS, 'ml-1.5 whitespace-nowrap text-table text-accent')}>{t('看是哪些')}</button>}
            </p>
          )
        })}
      </div>
      {answer.departed.open.count > 0 && answer.departed.open.cny !== null && (
        <p className="order-first text-fg-2">{t('其中 {count} 次尚未结算，当前差额 {amount}，未计入结论。', {
          count: answer.departed.open.count, amount: fmtAmount(answer.departed.open.cny, 'CNY', { signed: true }).text,
        })}</p>
      )}
      {answer.reasons.length > 0 && (
        <p data-said="" className="flex flex-wrap items-baseline gap-x-3 gap-y-1 text-fg-2">
          <span>{t('你当时说的：')}</span>
          {answer.reasons.map((reason) => (
            <button key={`${reason.kind}:${reason.code}`} type="button" {...open({ reason: { kind: reason.kind, code: reason.code, label: reason.label } })} className={LEADS}>{reasonText(reason)}</button>
          ))}
        </p>
      )}
      <div id={LIST} ref={list} className="scroll-mt-20 empty:hidden">
        {pick && cases.length > 0 && (
          <div data-cases="" className="flex flex-col gap-1.5 border-l-2 border-line pl-3">
            <h3 className="font-medium text-fg">{pickTitle(pick, cases.length, answer.sessions)}</h3>
            <ul className="flex flex-col">
              {cases.map((one, index) => {
                const { day, name, what, amount, answer: said } = caseText(one, several, today)
                return (
                  <li key={`${one.what}|${one.day}|${one.rows.join()}|${index}`} className="border-b border-line last:border-0">
                    <button type="button" onClick={() => onRows(one.rows)} className={cx('group flex w-full min-w-0 flex-wrap items-baseline gap-x-3 gap-y-0.5 rounded-sm py-1.5 text-left text-fg-2 hover:text-accent coarse:min-h-11', focusRing)}>
                      <span className="w-20 shrink-0 text-fg-3">{day}</span>
                      <span className="font-medium text-fg group-hover:text-accent">{name}</span>
                      <span>{what}</span>
                      {amount && <span className="text-fg">{amount}</span>}
                      {said && <span className="text-fg-3">{said}</span>}
                      <span className="ml-auto flex items-center text-fg-3"><span className="sr-only">{t('，到表格里看这一笔')}</span><ChevronRight size={14} aria-hidden /></span>
                    </button>
                  </li>
                )
              })}
            </ul>
          </div>
        )}
      </div>
      {answer.shadow && <p data-shadow="" title={answer.shadow.sentence} className="text-fg-3">{answer.shadow.text.join('')}</p>}

    </div>
  )
}

interface RowProps { row: ReflectionRow; open: (one: Picked) => { 'aria-expanded': boolean; 'aria-controls': string; onClick: () => void } }

/** On a phone the three columns are three lines under the head. */
function Row({ row, open }: RowProps) {
  const heads = columnHeads()
  const { followed, count, head, against, even } = row
  return (
    <tr data-kept={followed} className="border-b border-line align-top max-sm:block max-sm:py-2">
      <th scope="row" className="py-2 pr-4 text-left font-normal max-sm:block max-sm:py-0.5">
        {count ? <button type="button" {...open({ followed })} className={cx(LEADS, 'font-medium text-fg')}>{head}</button> : <span className="font-medium text-fg">{head}</span>}
        <span className="block text-caption text-fg-3 max-sm:ml-2 max-sm:inline">{against}</span>
        {even && <span className="block text-caption text-fg-3">{even}</span>}
      </th>
      {row.cells.map((cell, place) => (
        <td key={cell.state} className="py-2 pr-4 max-sm:flex max-sm:gap-3 max-sm:py-0.5">
          <span aria-hidden className="w-12 shrink-0 text-fg-3 sm:hidden">{heads[place]}</span>
          <Cell cell={cell} open={open({ followed, state: cell.state })} />
        </td>
      ))}
    </tr>
  )
}

/** The amounts have the ordinary colour of a text: less than by the rule is no loss, and more no gain. */
function Cell({ cell: { count, text, amount, note }, open }: { cell: ReflectionCell; open: ReturnType<RowProps['open']> }) {
  if (!count) return <span className="text-fg-3">{text}</span>
  return (
    <span className="min-w-0">
      <button type="button" {...open} className={cx(LEADS, 'text-fg')}>{text}{amount && <span className="whitespace-nowrap"> {amount}</span>}</button>
      {note && <span className="block text-caption text-fg-3">{note}</span>}
    </span>
  )
}
