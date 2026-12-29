// 今日 (/): the first screen says what the portfolio is worth, what moved and what needs action; then the
// confirmed ledger's holdings at live prices, with honest data-quality labels, today's result and the net
// assets taken apart, and today's due items and alerts. Data: GET /api/today (contract in
// core/market/today.py), polled by the shell every 5 s in session and every 60 s otherwise.
import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import { BookOpen, FileUp, RefreshCw } from 'lucide-react'
import { Button, EmptyState, InlineAlert, Page, Panel, buttonClass, cx } from '@/components/ui'
import { identityKey } from '@/lib/instrument'
import { allocation, dayParts } from '@/features/today/parts'
import { snapshotDate } from '@/features/today/session'
import { getApiErrorMessage } from '@/services/api'
import { useRefreshToday, useTodayFeed } from '@/components/shell/useTodayFeed'
import { Allocation, DayContribution } from '@/components/today/Breakdown'
import { Hero } from '@/components/today/Hero'
import { useHistory } from '@/components/today/HistoryCurve'
import { HoldingsTable } from '@/components/today/HoldingsTable'
import { PendingProposals } from '@/components/today/PendingProposals'
import { SessionBar } from '@/components/today/SessionBar'
import { TodayAgenda, useAgenda } from '@/components/today/TodayAgenda'
import { TodayAlerts, useAlertsFeed } from '@/components/today/TodayAlerts'
import { PlanHost } from '@/components/plans/PlanHost'
import { renderRowExtra } from '@/components/today/rowExtras'
import { SetupHint } from '@/components/setup/SetupHint'
import { t } from '@/lib/i18n'

function Empty({ notice }: { notice?: string }) {
  return (
    <Panel>
      <EmptyState
        icon={BookOpen}
        title={t('还没有已确认的持仓')}
        description={notice ?? t('在账本中确认期初余额后，这里会按实时行情显示持仓。')}
        action={(
          <>
            <Link to="/setup" className={buttonClass({ variant: 'primary' })}>{t('开始设置')}</Link>
            <Link to="/ledger" className={buttonClass({ variant: 'secondary' })}>
              {t('去账本设置期初余额')}
            </Link>
            <Link to="/ledger/import" className={buttonClass()}>
              <FileUp size={16} aria-hidden className="shrink-0" />
              {t('导入券商文件')}
            </Link>
          </>
        )}
      />
    </Panel>
  )
}

export default function Today() {
  const today = useTodayFeed()
  const { refresh, refreshing, error: refreshError } = useRefreshToday()
  const data = today.data
  // Null until /today answers with a readable time: nothing is "today's" before that.
  const date = snapshotDate(data)
  const agenda = useAgenda(date)
  const alerts = useAlertsFeed()
  const history = useHistory(date, true)
  const empty = data !== undefined && data.accounts.length === 0
  // A read that could not see one consistent ledger version says so; it is not an empty portfolio.
  const unreadable = empty && data.ledger_revision === null
  const day = useMemo(() => dayParts(data), [data])
  const shares = useMemo(() => allocation(data), [data])
  const firedToday = alerts.list(date).fired
  const fired = new Set(firedToday.map((event) => identityKey(event.ticker) ?? event.ticker))
  // An empty portfolio only lists what is really due or fired.
  const due = agenda.due.length > 0 || agenda.unavailable !== null || agenda.plans.length > 0 || agenda.plansUnavailable !== null
  const agendaShown = !empty || due
  const alertsShown = alerts.shown(date, empty)

  return (
    <Page className="text-body text-fg">
      <h1 className="sr-only">{t('今日')}</h1>
      <div className="-mb-2 flex items-start justify-between gap-x-6">
        <SessionBar data={data} />
        <Button size="sm" icon={RefreshCw} loading={refreshing} onClick={() => void refresh()} title={t('立即重新取价（跳过行情缓存）')}>
          {t('刷新')}
        </Button>
      </div>

      {(refreshError || (today.isError && !data)) && (
        <InlineAlert
          tone="warn"
          title={data ? t('刷新失败') : t('无法读取今日数据')}
          action={<Button size="sm" variant="secondary" onClick={() => void refresh()}>{t('重试')}</Button>}
        >
          {refreshError ?? getApiErrorMessage(today.error)}
        </InlineAlert>
      )}

      {!empty && (data || !today.isError) && <Hero data={data} today={date} day={day} agenda={agenda} alerts={alerts} history={history} />}

      {/* Without the hero (nothing held yet, or nothing read) what waits for confirmation still shows. */}
      {(empty || (!data && today.isError)) && <PendingProposals />}

      {data?.notices.map((notice) => (
        <InlineAlert key={notice.kind} tone="info">{notice.message}</InlineAlert>
      ))}

      {unreadable ? (
        <InlineAlert tone="warn" title={t('暂时读不到账本')} action={<Button size="sm" variant="secondary" onClick={() => void refresh()}>{t('重试')}</Button>}>
          {data.notice}
        </InlineAlert>
      ) : empty ? (
        <>
          <SetupHint />
          <Empty notice={data.notice} />
        </>
      ) : (
        // On the very first visit the height of what stands above is a guess: the holdings come with their figures.
        (data || (!today.isError && !history.first)) && <HoldingsTable data={data} renderRowExtra={renderRowExtra} fired={fired} />
      )}

      {data && !empty && (
        <div className="grid items-start gap-6 xl:grid-cols-2">
          <div role="group" aria-label={t('研究')} className="flex flex-wrap items-center gap-2 xl:col-span-2">
            <Link to="/portfolio-research" className={buttonClass({ size: 'sm' })}>{t('持仓研判')}</Link>
            <Link to="/financials" className={buttonClass({ size: 'sm', variant: 'secondary' })}>{t('财务报表')}</Link>
            <Link to="/backtest/portfolio?holdings=1&method=score" className={buttonClass({ size: 'sm', variant: 'secondary' })}>{t('用持仓测策略')}</Link>
          </div>
          <DayContribution day={day} data={data} />
          <Allocation shares={shares} total={data.totals.total_cny} />
        </div>
      )}

      {/* Not before the holdings, which would push them down by the length of the list. */}
      {(data || today.isError) && (agendaShown || alertsShown) && (
        <div className={cx('grid items-start gap-6', agendaShown && alertsShown && 'xl:grid-cols-2')}>
          {agendaShown && <TodayAgenda agenda={agenda} />}
          <TodayAlerts feed={alerts} today={date} quiet={empty} />
        </div>
      )}
      <PlanHost />
    </Page>
  )
}
