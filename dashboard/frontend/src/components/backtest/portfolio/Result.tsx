// A finished result of several stocks: the verdict with its sentences and checks, the figures beside what else the money could have done, the lines of the
// net value, and the details under them, one tab at a time (?view=, so that a tab can be linked to). A row about certain days shows them on the chart.
import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Button, Tabs, cx } from '@/components/ui'
import type { PortfolioMethod, PortfolioResult } from '@/features/backtest/portfolio/contract'
import { blockedRows } from '@/features/backtest/portfolio/words'
import { t, tc } from '@/lib/i18n'
import { useChartInView, type Jump } from '../result/jump'
import { CARD } from '../shared/edge'
import type { Stretch } from '../shared/LinkedChart'
import { Figures } from './Figures'
import { Blocked, Checks, CostParts, MadeWith, Years } from './MoreTabs'
import { NetChart } from './NetChart'
import { NowTab } from './NowTab'
import { Rebalances } from './Rebalances'
import { StocksTab } from './StocksTab'
import { Verdict } from './Verdict'

type ViewId = 'now' | 'stocks' | 'rebalances' | 'blocked' | 'costs' | 'years' | 'checks' | 'settings'

export function Result({ result, method, onAgain, again }: { result: PortfolioResult; method: PortfolioMethod; onAgain: (capital?: number) => void; again: boolean }) {
  const [params, setParams] = useSearchParams()
  const [stretch, setStretch] = useState<Stretch | null>(null)
  const { show, back } = useChartInView()
  const views: { id: ViewId; label: string; count?: number }[] = [
    ...(result.now.open_end ? [{ id: 'now' as const, label: t('现在该拿什么') }] : []),
    { id: 'stocks', label: t('每只股票') }, { id: 'rebalances', label: t('每次调仓'), count: result.rebalances.length }, { id: 'blocked', label: t('没成交的'), count: blockedRows(result.blocked).length || undefined },
    { id: 'costs', label: tc('view', '成本') }, { id: 'years', label: t('每年和回撤') }, { id: 'checks', label: t('检查') }, { id: 'settings', label: tc('view', '设定') },
  ]
  const view = views.find(({ id }) => id === params.get('view'))?.id ?? views[0].id
  const open = (id: string) => setParams((old) => {
    const next = new URLSearchParams(old)
    if (id === views[0].id) next.delete('view')
    else next.set('view', id)
    return next
  }, { replace: true })
  const jump: Jump = { trade: () => {}, days: (days) => { setStretch(days); show() } }
  const strip = useRef<HTMLDivElement>(null)
  useEffect(() => {
    // The chosen tab is in view in a strip too narrow for all.
    const [tab, row] = [strip.current?.querySelector<HTMLElement>('[aria-selected=true]'), strip.current?.querySelector<HTMLElement>('[role=tablist]')]
    if (!tab || !row) return
    const [one, all] = [tab.getBoundingClientRect(), row.getBoundingClientRect()]
    if (one.left < all.left || one.right > all.right) row.scrollLeft += one.left < all.left ? one.left - all.left - 24 : one.right - all.right + 24
  }, [view])
  return (
    <>
      <div className={CARD}>
        <Verdict trust={result.trust} honest={result.honest} />
        <div className="border-t border-line px-4 pb-2 pt-1"><Figures core={result.core} home={result.home} /></div>
      </div>
      <NetChart key={result.id} result={result} stretch={stretch} onStretchEnd={() => setStretch(null)} />
      {stretch && back && <Button size="sm" className="self-start" onClick={back}>{t('回到下面')}</Button>}
      <section aria-label={t('结果的细节')} className="min-w-0 scroll-mt-11">
        <div ref={strip} className="sticky top-11 z-10 -mx-4 bg-bg px-4 md:-mx-6 md:px-6"><Tabs items={views} value={view} onChange={open} ariaLabel={t('结果的细节')} /></div>
        {/* Never shorter than the room under the tabs, so that the page does not jump from one to the next. */}
        <div role="tabpanel" aria-label={views.find(({ id }) => id === view)!.label} data-view={view} className={cx('min-h-[calc(100dvh-8.5rem)] min-w-0 pb-6 pt-4')}>
          {view === 'now' && <NowTab result={result} onAgain={onAgain} again={again} />}
          {view === 'stocks' && <StocksTab result={result} />}
          {view === 'rebalances' && <Rebalances result={result} />}
          {view === 'blocked' && <Blocked result={result} />}
          {view === 'costs' && <CostParts result={result} />}
          {view === 'years' && <Years result={result} jump={jump} />}
          {view === 'checks' && <Checks trust={result.trust} jump={jump} />}
          {view === 'checks' && result.code_check && (
            <div className="mt-3 min-w-0 rounded-md border border-line p-3 text-table">
              <p>{t('已复核 {count} 个调仓日的权重。', { count: result.code_check.checked })}</p>
              {result.code_check.logs.length > 0 && <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap break-words text-fg-2">{result.code_check.logs.join('\n')}</pre>}
              {result.code_check.dropped > 0 && <p>{t('另有 {count} 条输出已省略。', { count: result.code_check.dropped })}</p>}
            </div>
          )}
          {view === 'settings' && method.kind === 'code' && (
            <details className="mb-4 min-w-0 rounded-md border border-line p-3 text-table">
              <summary className="cursor-pointer font-medium">{t('这次运行的代码与参数')}</summary>
              <p className="mt-2 break-words text-fg-2">{Object.entries(method.params ?? {}).map(([key, value]) => `${key}=${value}`).join(', ') || t('使用函数默认值')}</p>
              <pre className="mt-2 max-h-80 overflow-auto bg-surface-2 p-3">{method.source}</pre>
            </details>
          )}
          {view === 'settings' && <MadeWith settings={result.settings} notes={result.notes} />}
        </div>
      </section>
    </>
  )
}
