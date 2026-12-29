// 现在该拿什么: the shares the person has today beside those the method would hold if it decided on the last evening there is. His shares are read from
// the holdings the app shows elsewhere and sent in the body of one request; nothing of them goes into the address, the form or the stored run, and the
// answer is dropped from memory when the tab is left. The sentences are the service's.
import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ChevronRight } from 'lucide-react'
import { Button, Field, InlineAlert, MoneyInput, Select, Skeleton, cx, focusRing, numeric } from '@/components/ui'
import { useAppMode } from '@/components/shell/useAppMode'
import { askNow, portfolioKey } from '@/features/backtest/portfolio/api'
import type { NowAnswer, NowBody, PortfolioResult } from '@/features/backtest/portfolio/contract'
import { heldFor, nowRows, stockWord } from '@/features/backtest/portfolio/words'
import { holdingsOf } from '@/features/backtest/holdings'
import { fmtMoney } from '@/lib/format'
import { t } from '@/lib/i18n'
import { refusal } from '@/services/backtest'
import { todayQuery } from '@/services/today'
import { useDebounced } from '../hooks'
import { Part } from '../result/parts'
import { usePortfolioForm } from './store'
import { useSpace } from '../shared/space'

export function NowTab({ result, onAgain, again }: { result: PortfolioResult; onAgain: (capital?: number) => void; again: boolean }) {
  const { mode } = useAppMode()
  const desk = mode === 'full' || mode === 'demo'
  const phone = useSpace() === 'phone'
  const today = useQuery({ ...todayQuery, enabled: desk })
  const [account, setAccount] = useState(() => usePortfolioForm.getState().account)
  const accounts = desk ? today.data?.accounts ?? [] : []
  const tickers = result.stocks.map(({ ticker }) => ticker)
  const { held, mine, cut } = useMemo(() => heldFor(holdingsOf({ accounts: account ? accounts.filter((item) => item.name === account) : accounts }), tickers), [account, desk, today.data, result.id])
  const [typed, setTyped] = useState('')
  const [all, setAll] = useState(false)
  const money = useDebounced(typed.trim() === '' ? null : Number(typed), 400) // exact-ok: typed input to the request's number
  const known = !desk || !today.isPending
  const nothing = mine === 0 && !money
  const body: NowBody = { held, money }
  const query = useQuery({
    queryKey: [...portfolioKey(result.id), 'now', body], queryFn: ({ signal }) => askNow(result.id, body, signal), enabled: known && !nothing, gcTime: 0, staleTime: 0, retry: 1,
  })
  const answer = nothing ? undefined : query.data
  const [lead, ...rest] = answer?.texts ?? []
  const error = query.isError && !answer ? refusal(query.error) : null
  const names = new Map(result.stocks.map(({ ticker, name }) => [ticker, name]))
  const { shown, folded } = nowRows(answer?.rows ?? [])
  const line = ({ ticker, name, text, change, quiet }: NowAnswer['rows'][number]) => (
    <li key={ticker} data-stock={ticker} data-change={change} className={cx('min-w-0 py-2', phone ? 'flex flex-col' : 'grid grid-cols-[10rem_minmax(0,1fr)] gap-x-4')}>
      <span className="truncate font-medium text-fg">{stockWord(ticker, name ?? names.get(ticker))}</span>
      {/* What has to be done stands out from what can be left. */}
      <span className={quiet ? 'text-fg-3' : change === 0 ? 'text-fg-2' : 'text-fg'}>{text}</span>
    </li>
  )
  return (
    <Part title={t('现在该拿什么')} className="gap-3">
      {answer?.newer_bars && (
        <InlineAlert title={t('{day} 之后又有了新行情。', { day: answer.day })} action={<Button size="sm" loading={again} onClick={() => onAgain()}>{t('用最新行情再测一次')}</Button>} />
      )}
      <div className="flex min-w-0 flex-wrap items-end gap-x-6 gap-y-3">
        {accounts.length > 1 && (
          <Field label={t('对照持仓')} className="w-44">
            <Select size="sm" value={account} onChange={(event) => { setAccount(event.target.value); setAll(false); setTyped('') }}
                    options={[{ value: '', label: t('全部账户') }, ...accounts.map(({ name }) => ({ value: name, label: name }))]} />
          </Field>
        )}
        <Field label={t('另外投入')} hint={t('空着就是 0')} className="w-44"><MoneyInput size="sm" wan currency={result.home} value={typed} onValueChange={setTyped} step={10000} placeholder="0" /></Field>
        <div className={cx('min-w-0 flex-1 basis-72 pb-0.5 text-table text-fg-2', numeric)}>
          {answer && <p>{t('名单里你有的，加上另外投入，一共 {total}。', { total: fmtMoney(answer.total, result.home, { digits: 0 }) })}</p>}{/* exact-ok: whole units for reading */}
          <p className="text-fg-3">{t('你的股数只用来算这一次，不会存下来。')}{cut && t('不到一股的零头没有算。')}</p>
        </div>
      </div>
      {today.isError && !today.data && <p className="text-table text-warn">{t('读不到持仓：{problem}', { problem: refusal(today.error).message })}</p>}
      {!known ? <Skeleton lines={4} h={14} /> : nothing ? (
        <p className="text-body text-fg-2">{result.now.unchanged
          ? t('本次策略维持现有仓位。')
          : t('你现在没有拿着名单里的股票。在“另外投入”里填一笔钱，就能算出该买多少。')}</p>
      ) : error ? (
        <InlineAlert tone="warn" title={t('没有算出来')} action={<Button size="sm" onClick={() => void query.refetch()}>{t('重试')}</Button>}>{error.message}</InlineAlert>
      ) : !answer ? <Skeleton lines={4} h={14} /> : (
        <div aria-busy={query.isPlaceholderData || undefined} className={cx('flex min-w-0 flex-col gap-2', query.isPlaceholderData && 'opacity-60')}>
          <p className="text-body font-medium text-fg">{lead}</p>
          <ul data-now="" className={cx('divide-y divide-line border-y border-line text-body', numeric)}>
            {shown.map(line)}
            {folded.length > 0 && (
              <li>
                <button type="button" data-folded={folded.length} aria-expanded={all} onClick={() => setAll(!all)} className={cx('flex min-h-9 w-full items-center gap-1.5 rounded-sm text-left text-table text-fg-2 hover:text-fg coarse:min-h-11', focusRing)}>
                  <ChevronRight size={14} aria-hidden className={cx('shrink-0 transition-transform motion-reduce:transition-none', all && 'rotate-90')} />{t('其余 {count} 只不用动', { count: folded.length })}
                </button>
              </li>
            )}
            {all && folded.map(line)}
          </ul>
          {rest.map((text) => <p key={text} className={cx('text-table text-fg-2', numeric)}>{text}</p>)}
          {answer.own && (
            <div data-own="" className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-2 rounded-md bg-surface-2 px-3 py-2 text-table text-fg-2">
              <p className={cx('min-w-0 flex-1 basis-72', numeric)}>{answer.own.text}</p>
              <Button size="sm" loading={again} onClick={() => onAgain(answer.own!.capital)}>{t('用你的金额再测一次')}</Button>
            </div>
          )}
        </div>
      )}
    </Part>
  )
}
