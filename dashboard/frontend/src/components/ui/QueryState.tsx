import type { ReactNode } from 'react'
import { RefreshCw, WifiOff } from 'lucide-react'
import { getApiErrorMessage } from '@/services/api'
import { Button } from './Button'
import { EmptyState, InlineAlert, Skeleton } from './feedback'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

/** What QueryState reads of a react-query result; pass the query itself. */
export interface QueryLike {
  isPending: boolean
  isError: boolean
  /** 'paused': the browser is offline and the request waits. */
  fetchStatus: string
  error: unknown
  refetch: () => unknown
  data?: unknown
  /** The answer shown belongs to an earlier question (`placeholderData: keepPreviousData`). */
  isPlaceholderData?: boolean
}

export interface QueryStateProps {
  query: QueryLike
  /** The answer arrived and there is nothing in it. */
  isEmpty?: boolean
  /** Shown when `isEmpty`; an EmptyState with the next step. */
  empty?: ReactNode
  /** The first load. Default: three grey lines. */
  skeleton?: ReactNode
  /** The query is switched off (`enabled: false`) and has no answer: nothing is on its way. Default: nothing. */
  idle?: ReactNode
  /** What could not be read, for the error's title: "研报" gives "研报读取失败". */
  what?: string
  /** The error in words, when the page knows better than the request. */
  errorText?: (error: unknown) => string
  /** The content; give a function when it reads the answer, so it runs only once there is one. */
  children: ReactNode | (() => ReactNode)
}

/**
 * Loading, offline, failed, empty or the content. It never says that something does not exist when it was not
 * read. When a refresh fails, the last answer stays and says so; while the answer to a new question is on its
 * way, the old one stays, dimmed.
 */
export function QueryState({
  query, isEmpty = false, empty, skeleton, idle = null, what, errorText = getApiErrorMessage, children,
}: QueryStateProps) {
  const answer = () => (isEmpty ? empty ?? <EmptyState title={t('暂无记录')} /> : typeof children === 'function' ? children() : children)
  const content = () => (query.isPlaceholderData
    ? <div aria-busy="true" className="min-w-0 opacity-60 transition-opacity duration-[120ms]">{answer()}</div>
    : answer())
  const retry = <Button size="sm" icon={RefreshCw} onClick={() => void query.refetch()}>{t('重试')}</Button>

  if (query.isPending) {
    if (query.fetchStatus === 'idle') return <>{idle}</>
    if (query.fetchStatus === 'paused') {
      return (
        <div role="status">
          <EmptyState icon={WifiOff} title={t('网络已断开')} description={t('{what}还没有读到，网络恢复后会自动继续。', { what: what ?? t('这部分内容') })} />
        </div>
      )
    }
    return (
      <div role="status" aria-busy="true" className="min-w-0">
        <span className="sr-only">{tx('正在读取{what}', { what: what ?? '' })}</span>
        {skeleton ?? <Skeleton lines={3} />}
      </div>
    )
  }
  if (query.isError && query.data === undefined) {
    return <InlineAlert tone="warn" title={t('{what}读取失败', { what: what ?? '' })} action={retry}>{errorText(query.error)}</InlineAlert>
  }
  if (query.isError) {
    return (
      <div className="flex min-w-0 flex-col gap-3">
        <InlineAlert tone="warn" title={t('刷新失败，下面是上次读到的内容')} action={retry}>{errorText(query.error)}</InlineAlert>
        {content()}
      </div>
    )
  }
  return <>{content()}</>
}
