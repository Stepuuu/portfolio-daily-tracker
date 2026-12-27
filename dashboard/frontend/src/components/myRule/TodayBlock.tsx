// 我的规则 on the brief page: what his own rule asks to sell and he still holds, and trades unlike it, each asked about once. It repeats the
// rule and wishes nothing. With nothing to say it is not there at all. The first answer after a start of the backend takes some seconds: while
// something is expected, its place is kept, so that the briefs below do not move when it comes.
import { useState, type CSSProperties, type ReactNode } from 'react'
import { ChevronRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Button, MethodNote, Panel, Skeleton, cx, focusRing, numeric, touchArea } from '@/components/ui'
import { useAppMode } from '@/components/shell/useAppMode'
import { useShell } from '@/components/shell/shellStore'
import {
  MINE_HREF, addedText, askedStocks, blockRequests, closesText, deviationText, ends, hasNews, moreText, quietText, requestDetails, requestLines, requestName, requestShares, requestTitle,
  requestsHead, restsOn, sentences, sinceText, standing, unwatchedLines, wakesText, type AskedStock,
} from '@/features/myRule/rule'
import type { BriefDay } from '@/features/briefs/types'
import { beijingToday } from '@/lib/days'
import { t, tc } from '@/lib/i18n'
import { stockName } from '@/lib/instrument'
import type { QuietRequest, RuleRequest } from '@/services/myRule'
import { LINK, Reasons } from './Reasons'
import { useAnswer, useMyRule } from './useMyRule'

/** Up to so many stocks stand open; of more, one line each. */
const OPEN = 2

type Expected = NonNullable<BriefDay['rule_block']>

/** `expected`: of how many stocks and trades it will probably speak. */
export function TodayBlock({ expected }: { expected?: Expected | null }) {
  const { state, failed, isPending } = useMyRule()
  if (isPending && expected && expected.stocks + expected.trades > 0) return <Place {...expected} />
  if (failed) return <p data-my-rule="" className="text-table text-warn">{t('我的规则暂时读不到，规则要求卖的这里可能没有写出来。')}</p>
  const today = beijingToday()
  if (!state || !hasNews(state, today)) return null
  const { shown, rest } = blockRequests(state, today)
  const stocks = askedStocks(shown)
  const several = stocks.length > OPEN
  return (
    <Panel data-my-rule="" title={tc('mine', '我的规则')} description={closesText(state.closes, today) ?? undefined}>
      <div className={cx('flex min-w-0 flex-col gap-4 text-table', numeric)}>
        {several && <p className="text-body font-medium text-fg">{requestsHead(stocks)}</p>}
        {stocks.length > 0 && (
          <ul className={cx('flex min-w-0 flex-col', several ? '-mt-2 divide-y divide-line' : 'gap-4')}>
            {stocks.map((stock) => <li key={stock.ticker}>{several ? <FoldedStock stock={stock} today={today} /> : <OpenStock stock={stock} today={today} titled />}</li>)}
          </ul>
        )}
        {(state.news.length > 0 || state.news_more > 0) && (
          <ul className="flex min-w-0 flex-col gap-3">
            {state.news.map((trade) => (
              <li key={trade.id} data-trade={trade.id}>
                <p className="max-w-[72rem] text-fg">{deviationText(trade, today)}</p>
                <Reasons className="mt-1.5" subject={trade.id} options={trade.options} answers={trade.answers} about={stockName(trade.name, trade.ticker)} />
              </li>
            ))}
            {state.news_more > 0 && <li className="text-fg-2"><Away>{moreText(state.news_more)}</Away></li>}
          </ul>
        )}
        {state.notes.map((note) => <p key={`${note.code}:${note.ticker}:${note.account}`} className="max-w-[72rem] text-fg-2">{note.text}</p>)}
        {unwatchedLines(state.unwatched.filter((stock) => stock.new)).map((line) => <p key={line} className="max-w-[72rem] text-fg-2">{line}</p>)}
        {rest.length > 0 && <Quiet requests={rest} today={today} />}
        <p className="max-w-[72rem] text-fg-3">{shown.length > 0 && <>{restsOn()} </>}<Away>{t('看每一笔怎么算的')}</Away></p>
      </div>
    </Panel>
  )
}

/** As high as the block mostly is, with the stocks standing open or, of several, a line for each. */
function Place({ stocks, trades }: Expected) {
  return (
    <Panel
      data-my-rule-place=""
      title={tc('mine', '我的规则')}
      description={t('正在按收盘价看一遍…')}
      style={{ '--stocks': stocks, '--trades': trades } as CSSProperties}
      className={stocks > OPEN
        ? 'min-h-[calc(10rem+var(--stocks)*4rem+var(--trades)*9rem)] sm:min-h-[calc(8.25rem+var(--stocks)*2.35rem+var(--trades)*4.4rem)]'
        : 'min-h-[calc(9.5rem+var(--stocks)*16rem+var(--trades)*9rem)] sm:min-h-[calc(6.9rem+var(--stocks)*6.25rem+var(--trades)*4.4rem)]'}
    >
      <div role="status" aria-label={t('正在看我的规则')}><Skeleton lines={3} /></div>
    </Panel>
  )
}

const Away = ({ children }: { children: ReactNode }) => (
  <Link to={MINE_HREF} className={cx('rounded-sm text-accent underline-offset-4 hover:underline', touchArea, focusRing)}>{children}</Link>
)

/** One stock: its requests, of more than one each with its account. */
function OpenStock({ stock, today, titled = false }: { stock: AskedStock; today: string; titled?: boolean }) {
  const { requests } = stock
  return (
    <div data-stock={stock.ticker} className="flex min-w-0 flex-col gap-2">
      {titled && <h3 className="-mb-1 text-body font-medium text-fg">{requestTitle(stock)}</h3>}
      {requests.map((request) => <OpenRequest key={request.id} request={request} today={today} named={requests.length > 1} />)}
    </div>
  )
}

function OpenRequest({ request, today, named }: { request: RuleRequest; today: string; named: boolean }) {
  const openEntry = useShell((store) => store.openEntry)
  const { readOnlyReason } = useAppMode()
  const { id, ticker, name, account, options, answers, day, again } = request
  // While the shares could not be sold yet he has kept nothing, and there is nothing to be booked.
  const sold = day !== null && (again || !ends(id, standing(request))) && (
    <Button size="sm" variant="ghost" className={cx(LINK, 'sm:ml-2')} disabledReason={readOnlyReason} onClick={() => openEntry({ kind: 'sell', ticker, name, account })}>{t('已经卖了，去记上')}</Button>
  )
  const details = requestDetails(request, today)
  const added = addedText(request, today)
  return (
    <div data-request={id} className="flex min-w-0 flex-col gap-1">
      {named && <h4 className="text-fg">{requestShares(request)}</h4>}
      <div className="flex max-w-[72rem] flex-wrap items-baseline gap-x-2 text-fg-2">
        <p data-asked="" className="min-w-0">{sentences(...requestLines(request, today))}</p>
        {request.problem === null && details.length > 0 && (
          <MethodNote label={t('怎么算的')}><ul className={cx('flex flex-col gap-1.5', numeric)}>{details.map((line) => <li key={line}>{line}</li>)}</ul></MethodNote>
        )}
      </div>
      {added && <p className="max-w-[72rem] text-fg-2">{added}</p>}
      <Reasons
        className="mt-0.5" subject={id} options={options} answers={answers} again={again} wakes={wakesText(request)} lead={t('还拿着，是因为：')} about={requestName(request)} more={sold}
      />
    </div>
  )
}

function FoldedStock({ stock, today }: { stock: AskedStock; today: string }) {
  const [open, setOpen] = useState(false)
  const { requests } = stock
  const [first] = requests
  const said = requests.every((request) => !request.again && standing(request)) ? standing(first) : null
  return (
    <div className="py-2">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className={cx('flex w-full min-w-0 items-start gap-1 rounded-sm text-left hover:text-accent', touchArea, focusRing)}>
        <ChevronRight size={14} aria-hidden className={cx('mt-[3px] shrink-0 text-fg-3 transition-transform duration-[120ms]', open && 'rotate-90')} />
        <span className="flex min-w-0 flex-1 flex-wrap gap-x-4 gap-y-0.5">
          <span className="text-fg">{stockName(stock.name, stock.ticker)}</span>
          <span className="text-fg-2">{requests.map(requestShares).join(t('；'))}</span>
          <span className="text-fg-2">{sinceText(first, today)}</span>
          {said && <span className="text-fg-3">{said.label}</span>}
        </span>
      </button>
      {open && <div className="pl-[18px] pt-1.5"><OpenStock stock={stock} today={today} /></div>}
    </div>
  )
}

/** 先不提醒的: closed, because he has said so, or because the condition is no longer true. */
export function Quiet({ requests, today }: { requests: QuietRequest[]; today: string }) {
  const [open, setOpen] = useState(false)
  const { readOnlyReason } = useAppMode()
  const { mutate, isPending, variables } = useAnswer()
  return (
    <div data-quiet="" className="min-w-0">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className={cx('flex items-center gap-1 rounded-sm text-left text-fg-3 hover:text-accent', touchArea, focusRing)}>
        <ChevronRight size={14} aria-hidden className={cx('shrink-0 transition-transform duration-[120ms]', open && 'rotate-90')} />
        {t('先不提醒的 {count} 只', { count: askedStocks(requests).length })}
      </button>
      {open && (
        <ul className="flex flex-col gap-2 pl-[18px] pt-2">
          {requests.map((request) => (
            <li key={request.id} className="flex flex-wrap items-center gap-x-3 gap-y-0.5">
              <span className="text-fg">{requestName(request)}</span>
              <span className="text-fg-2">{quietText(request, today)}</span>
              {request.why === 'on_purpose' && (
                <Button size="sm" variant="ghost" className={LINK} loading={isPending && variables.subject === request.id} disabledReason={readOnlyReason} onClick={() => mutate({ subject: request.id, code: null })}>{t('继续提醒')}</Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
