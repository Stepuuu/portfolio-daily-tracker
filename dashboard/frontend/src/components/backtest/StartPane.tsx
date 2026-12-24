// What stands next to the form before a run: the questions the page can answer about one of the person's own
// holdings, each a filled form one click away, and the runs saved last. Nothing here runs by itself. In
// research-only mode nothing is read about holdings: the questions are about the code typed in the form.
import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeftRight, ChevronRight, LayoutGrid, ShieldAlert, SlidersHorizontal, TrendingUp, type LucideIcon } from 'lucide-react'
import { EmptyState, InlineAlert, Panel, Select, Skeleton, buttonClass, cx, focusRing, numeric } from '@/components/ui'
import { focusRingInset } from '@/components/ui/cx'
import { pnlTextClass } from '@/lib/pnlColor'
import { questionsFor, type HoldingChoice, type Question } from '@/features/backtest/holdings'
import { backtestHref } from '@/features/backtest/model'
import { historyRows, historyView } from '@/features/backtest/result'
import { HISTORY_KEY, fetchHistory } from '@/services/backtest'
import type { Holdings } from './hooks'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

const ICON: Record<Question['id'], LucideIcon> = {
  methods: ArrowLeftRight, timing: TrendingUp, stop: ShieldAlert, period: SlidersHorizontal, portfolio: LayoutGrid,
}

const RECENT = 5

function QuestionRow({ question }: { question: Question }) {
  const Icon = ICON[question.id]
  return (
    <li>
      <Link to={question.href} data-question={question.id} className={cx('group flex min-w-0 items-center gap-3 px-4 py-2.5 hover:bg-surface-2', focusRingInset)}>
        <Icon size={18} aria-hidden className="shrink-0 text-fg-3 group-hover:text-accent" />
        <span className="min-w-0 flex-1">
          <span className="block text-body font-medium text-fg">{question.title}</span>
          <span className="block text-table text-fg-2">{question.text}</span>
        </span>
        <ChevronRight size={16} aria-hidden className="shrink-0 text-fg-3" />
      </Link>
    </li>
  )
}

function Questions({ holdings, desk, typed }: { holdings: Holdings; desk: boolean; typed: string }) {
  const [picked, setPicked] = useState<string | null>(null)
  // Without holdings (none yet, or research-only mode) the code in the form is what the questions are about.
  const stand: HoldingChoice[] = holdings.usable.length || holdings.loading || !typed.trim()
    ? holdings.usable
    : [{ ticker: typed.trim().toUpperCase(), name: typed.trim().toUpperCase(), currency: '', value: null, price: null, lot: null, refused: null }]
  const chosen = stand.find((item) => item.ticker === picked) ?? stand[0]
  const several = stand.length > 1
  let body: ReactNode
  if (!chosen && holdings.loading) body = <div role="status" aria-label={t('正在读取持仓')} className="px-4 pb-4"><Skeleton lines={5} h={16} /></div>
  else if (!chosen) {
    body = (
      <EmptyState
        inline
        className="px-4 pb-4"
        title={holdings.refused.length ? t('持仓里没有能回测的股票。') : desk && !holdings.problem ? t('还没有持仓。') : t('还没有选标的。')}
        description={t('在表单里填一个代码，下面就会列出可以拿它来问的问题。')}
      />
    )
  } else {
    body = (
      <ul aria-label={t('关于{name}的问题', { name: chosen.name })} className="divide-y divide-line border-t border-line">
        {questionsFor(chosen, stand).map((question) => <QuestionRow key={question.id} question={question} />)}
      </ul>
    )
  }
  return (
    <Panel
      padding="none"
      title={desk ? t('拿你的持仓问一个问题') : t('可以问的问题')}
      description={t('点开只是填好表单，看过设定再运行。')}
      actions={several ? (
        <Select
          aria-label={t('拿哪只持仓来问')}
          size="sm"
          title={`${chosen.name} · ${chosen.ticker}`}
          className="w-80 max-w-full [&>select]:text-ellipsis"
          value={chosen.ticker}
          onChange={(event) => setPicked(event.target.value)}
          options={stand.map((item) => ({ value: item.ticker, label: `${item.name} · ${item.ticker}` }))}
        />
      ) : chosen && <span className={cx('text-table text-fg-2', numeric)}>{chosen.name}</span>}
    >
      {holdings.problem && <InlineAlert tone="warn" className="mx-4 mb-3">{t('读不到持仓：{problem}', { problem: holdings.problem })}</InlineAlert>}
      {body}
      {holdings.refused.length > 0 && (
        <p className="border-t border-line px-4 py-2 text-caption text-fg-3">
          {t('不能回测的持仓：{list}', { list: holdings.refused.map((item) => t('{name}（{value}）', { name: item.name, value: item.refused })).join(t('；')) })}
        </p>
      )}
    </Panel>
  )
}

function RecentRuns({ previous }: { previous: string | null }) {
  const history = useQuery({ queryKey: [...HISTORY_KEY, 'recent'], queryFn: () => fetchHistory(RECENT), staleTime: 0 })
  const rows = historyRows(history.data ? [history.data] : undefined).map(historyView)
  if (!rows.length) {
    // The demo keeps no history; the last run of this visit can still be opened.
    return previous ? (
      <p className="text-table text-fg-3">
        {tx('这次打开页面后跑过一次回测。{link}', {
          link: <Link to={backtestHref({ run: previous })} className={cx('rounded-sm text-accent hover:underline', focusRing)}>{t('打开上一次回测')}</Link>,
        })}
      </p>
    ) : null
  }
  return (
    <Panel padding="none" title={t('最近的回测')} actions={<Link to={backtestHref({ tab: 'history' })} className={buttonClass({ size: 'sm', variant: 'ghost' })}>{t('全部历史')}</Link>}>
      <ul aria-label={t('最近的回测')} className="divide-y divide-line border-t border-line">
        {rows.map((row) => (
          <li key={row.id}>
            <Link to={backtestHref({ run: row.id })} className={cx('flex min-w-0 flex-wrap items-baseline gap-x-3 gap-y-0.5 px-4 py-2 text-table hover:bg-surface-2', focusRingInset)}>
              <span className={cx('font-medium text-fg', numeric)}>{row.instrument}</span>
              <span className="text-fg-2">{row.strategy}</span>
              <span className={cx('text-fg-3', numeric)}>{row.period}</span>
              <span className={cx('ml-auto', numeric, row.result === null ? 'text-fg-3' : pnlTextClass(row.resultTone))}>{row.result ?? t('不可用')}</span>
            </Link>
          </li>
        ))}
      </ul>
    </Panel>
  )
}

export function StartPane({ holdings, desk, typed, previous }: {
  holdings: Holdings
  desk: boolean
  /** The code in the form. */
  typed: string
  /** The last run of this visit. */
  previous: string | null
}) {
  return (
    <div className="flex min-w-0 flex-col gap-6">
      <Questions holdings={holdings} desk={desk} typed={typed} />
      <RecentRuns previous={previous} />
    </div>
  )
}
