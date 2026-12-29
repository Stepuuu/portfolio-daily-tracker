// 研究 › 回测 › 测策略 › 几只股票的结果 (/backtest/portfolio/<id>): a run while it is made, why it has no result, or the result with its tabs (?view=).
// 改设定 goes back to the page that asks, filled with what this run was asked with.
import { useNavigate, useParams } from 'react-router-dom'
import { SlidersHorizontal } from 'lucide-react'
import { Button, InlineAlert, cx, numeric } from '@/components/ui'
import { usePageTitle } from '@/components/shell/usePageTitle'
import { BacktestFrame, FrameBar } from '@/components/backtest/shared/BacktestFrame'
import { Unreachable } from '@/components/backtest/shared/PageStates'
import { ResultSkeleton } from '@/components/backtest/shared/RunState'
import { Failed, Going } from '@/components/backtest/portfolio/NoResult'
import { Result } from '@/components/backtest/portfolio/Result'
import { usePortfolioForm, usePortfolioRun, useStartPortfolio } from '@/components/backtest/portfolio/store'
import type { PortfolioBody } from '@/features/backtest/portfolio/contract'
import { bodyWith, bodyWithout, formOf, without } from '@/features/backtest/portfolio/form'
import { askedWith, isGoing, namesOf, stockWord } from '@/features/backtest/portfolio/words'
import { t } from '@/lib/i18n'

const ASK = '/backtest/portfolio'

export default function BacktestPortfolioResult() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const run = usePortfolioRun(id)
  const { start, busy, refused } = useStartPortfolio()
  const { form, replace } = usePortfolioForm()
  const { snapshot } = run
  const result = snapshot?.result ?? null
  const names = { ...form.names, ...(result && namesOf(result)) }
  const name = (ticker: string) => stockWord(ticker, names[ticker])
  const title = snapshot?.title ?? ''
  usePageTitle(title || null)
  // The title is in the header of the program; here is what it leaves out.
  const about = snapshot ? askedWith(snapshot.request, result) : ''

  const again = (body: PortfolioBody) => { if (!busy) void start(body) }
  const change = () => { if (snapshot) replace(formOf(snapshot.request, names)); navigate(ASK) }
  const drop = (tickers: string[]) => {
    if (!snapshot) return
    const body = bodyWithout(snapshot.request, tickers)
    // Off the list on the page before too: the next start from there would fail again.
    if (body) { replace(without(form, tickers)); return again(body) }
    // One stock alone is no list: the rest is chosen on the page before.
    replace(without(formOf(snapshot.request, names), tickers))
    navigate(ASK)
  }
  return (
    <BacktestFrame
      place="run"
      bar={(
        <FrameBar label={t('这次回测')}>
          <p className={cx('min-w-0 flex-1 truncate text-table text-fg-2', numeric)}>{about}</p>
          <Button size="sm" icon={SlidersHorizontal} onClick={change}>{snapshot ? t('改设定再测') : t('去选股票')}</Button>
        </FrameBar>
      )}
    >
      <h1 className="sr-only">{title || t('几只股票的结果')}</h1>
      {refused && <InlineAlert tone="warn" title={t('没有开始')}>{refused.message}</InlineAlert>}
      {run.loading && <ResultSkeleton />}
      {run.gone && <InlineAlert title={t('这次回测已经不在了')} action={<Button size="sm" onClick={() => navigate(ASK)}>{t('去选股票')}</Button>}>{t('只留最近 50 次；也可能是删掉了。')}</InlineAlert>}
      {run.error && !run.gone && <Unreachable error={run.error} what={t('读不到这次回测')} onRetry={run.retry} />}
      {isGoing(snapshot) && <Going snapshot={snapshot!} onStop={() => void run.stop()} stopping={run.stopping} />}
      {snapshot && (snapshot.status === 'failed' || snapshot.status === 'cancelled') && (
        <Failed snapshot={snapshot} name={name} busy={busy} onAgain={() => again(snapshot.request)} onFix={(set) => again(bodyWith(snapshot.request, set))} onDrop={drop} />
      )}
      {result && <Result key={result.id} result={result} method={snapshot!.request.method} onAgain={(capital) => again(capital ? bodyWith(snapshot!.request, { capital }) : snapshot!.request)} again={busy} />}
    </BacktestFrame>
  )
}
