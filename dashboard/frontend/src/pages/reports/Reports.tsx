import { useDeferredValue, useMemo } from 'react'
import { Loader2, RefreshCw } from 'lucide-react'
import { Button, EmptyState, InlineAlert, Page, PageHeader, Panel, QueryState, TableSkeleton, numeric, cx } from '@/components/ui'
import { ReportFilters } from '@/components/reports/ReportFilters'
import { ReportsByCompany, ReportsByTime } from '@/components/reports/ReportTable'
import { useFilters } from '@/components/reports/useFilters'
import { useWideNav } from '@/components/shell/useNavModel'
import { beijingToday, useHeldTickers, useReportLibrary } from '@/components/reports/useReports'
import { NO_FILTERS, filterReports, industriesOf, libraryLine, narrowed } from '@/features/reports/library'
import { MAX_REPORTS, reportErrorText } from '@/services/reports'

const NOTHING: string[] = []

/** 公司研报: the library of company reports (only with the reports extension). */
export default function Reports() {
  const wide = useWideNav()
  const [filters, change] = useFilters()
  const { query, state, retryRest } = useReportLibrary()
  const held = useHeldTickers()
  const items = state.items
  const today = beijingToday()
  // Searching every report's text takes a moment with a long list: typing stays ahead of it.
  const asked = useDeferredValue(filters)
  const found = useMemo(() => filterReports(items ?? [], asked, { today, held: held.tickers }), [items, asked, today, held.tickers])
  const industries = useMemo(() => industriesOf(items ?? []), [items])
  const filtering = narrowed(filters)
  const Table = filters.order === 'company' ? ReportsByCompany : ReportsByTime
  const clear = () => change({ ...NO_FILTERS, order: filters.order })

  return (
    <Page>
      <PageHeader title="公司研报" titleShown={!wide} description="由模型根据公开资料生成，仅供研究。" />
      <QueryState
        query={query}
        what="研报"
        errorText={reportErrorText}
        isEmpty={items?.length === 0}
        empty={<Panel><EmptyState title="还没有研报" description="生成的研报会列在这里。" /></Panel>}
        skeleton={<Panel padding="none"><TableSkeleton rows={8} cols={5} label="正在读取研报" /></Panel>}
      >
        {() => (
          <div className="flex min-w-0 flex-col gap-4">
            <ReportFilters
              filters={filters}
              onChange={change}
              industries={industries}
              held={{ offered: held.offered, ready: held.tickers !== null }}
            />
            {filters.held && held.offered && held.tickers === null && (
              <InlineAlert tone={held.failed ? 'warn' : 'info'}>{held.failed ? '持仓没有读到，暂时列出全部研报。' : '正在读取持仓，读到后只列出持有的公司。'}</InlineAlert>
            )}
            <div aria-live="polite" className={cx('flex min-h-7 flex-wrap items-center gap-x-3 gap-y-1 text-table text-fg-2', numeric)}>
              <span>{libraryLine(state, found.length, filtering)}</span>
              {state.loadingRest && (
                <span className="inline-flex items-center gap-1.5 text-fg-3">
                  <Loader2 size={14} className="animate-spin motion-reduce:animate-none" aria-hidden />
                  正在加载其余研报…
                </span>
              )}
              {state.loadingRest && filtering && <span className="text-fg-3">筛选只覆盖已读到的部分</span>}
              {state.restFailed && (
                <>
                  <span className="text-warn">其余研报没有读到，{filtering ? '筛选只覆盖这些' : '这里只有最近的'}。</span>
                  <Button size="sm" icon={RefreshCw} onClick={retryRest}>重试</Button>
                </>
              )}
              {state.capped && <span className="text-fg-3">一次最多读取 {MAX_REPORTS} 份，更早的可能没有列出。</span>}
              {filtering && <Button size="sm" variant="ghost" onClick={clear}>清除筛选</Button>}
            </div>
            <Panel padding="none">
              <Table
                found={found}
                known={held.tickers ?? NOTHING}
                whole={state.complete && !filtering}
                empty={(
                  <EmptyState
                    title={state.complete ? '没有符合条件的研报' : `已读到的 ${items?.length ?? 0} 份里没有符合条件的`}
                    description={state.loadingRest ? '其余研报还在加载，读到后会自动继续找。' : undefined}
                    action={<Button size="sm" onClick={clear}>清除筛选</Button>}
                  />
                )}
              />
            </Panel>
          </div>
        )}
      </QueryState>
    </Page>
  )
}
