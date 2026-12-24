// 策略文件: the Python strategies the service lists (GET /strategies): the built-in examples and, where the
// owner enabled them, custom files. Read-only: the source is shown as text, and 用它回测 opens 快速回测 with
// the strategy as the method. Adding one is a file on the server (described here), never an upload.
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Code2, Play } from 'lucide-react'
import { Badge, Button, Dialog, EmptyState, InlineAlert, MethodNote, Panel, ScrollBox, Skeleton, cx, numeric } from '@/components/ui'
import { fetchStrategySource, refusal, type StrategyInfo } from '@/services/backtest'
import { useStrategies } from './hooks'
import { t, tc } from '@/lib/i18n'

function params(info: StrategyInfo): string {
  const entries = Object.entries(info.parameters ?? {})
  if (!entries.length) return t('没有参数')
  return entries.map(([key, value]) => `${key} = ${typeof value === 'object' ? JSON.stringify(value) : String(value)}`).join(t('，'))
}

/** Built-in examples registered under two ids (rsi / rsi_mean_reversion) are listed once. */
function distinct(list: StrategyInfo[]): StrategyInfo[] {
  const seen = new Set<string>()
  return list.filter((item) => {
    const key = item.builtin ? `builtin:${item.class}` : `custom:${item.id}`
    if (seen.has(key)) return false
    seen.add(key)
    return true
  })
}

function SourceDialog({ id, onClose }: { id: string | null; onClose: () => void }) {
  const source = useQuery({ queryKey: ['backtest', 'strategy-source', id], queryFn: () => fetchStrategySource(id!), enabled: id !== null, retry: false })
  return (
    <Dialog open={id !== null} onClose={onClose} size="lg" title={source.data ? t('{name} 的源码', { name: source.data.name }) : t('策略源码')} description={t('只读；要修改请编辑服务器上的文件')}>
      {source.isPending ? <Skeleton lines={8} h={14} />
        : source.isError ? <InlineAlert tone="warn">{refusal(source.error).message}</InlineAlert>
        : (
          <ScrollBox label={t('源码，可滚动')} className="max-h-[60vh] rounded-md bg-surface-2 p-3">
            <pre className={cx('w-fit whitespace-pre text-table text-fg', numeric)}>{source.data?.source_code}</pre>
          </ScrollBox>
        )}
    </Dialog>
  )
}

function StrategyList({ items, onUse, onSource }: { items: StrategyInfo[]; onUse: (id: string) => void; onSource: (id: string) => void }) {
  return (
    <ul className="flex flex-col divide-y divide-line border-t border-line">
      {items.map((item) => (
        <li key={item.id} className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-body font-medium text-fg">{item.name}</span>
              <span className="text-table text-fg-3">{item.id}</span>
              {!item.builtin && <Badge>{tc('badge', '自定义')}</Badge>}
            </div>
            {item.description && <p className="mt-1 whitespace-pre-line break-words text-table text-fg-2">{item.description.split('\n').slice(0, 3).join('\n')}</p>}
            <p className={cx('mt-1 break-words text-table text-fg-3', numeric)}>{t('默认参数：{params}', { params: params(item) })}</p>
            {item.file && <p className="mt-1 break-all text-caption text-fg-3">{item.file}</p>}
          </div>
          <div className="flex shrink-0 flex-wrap gap-2">
            <Button size="sm" variant="ghost" icon={Code2} onClick={() => onSource(item.id)} aria-label={t('查看 {name} 的源码', { name: item.name })}>{t('源码')}</Button>
            <Button size="sm" icon={Play} onClick={() => onUse(item.id)} aria-label={t('用 {name} 回测', { name: item.name })}>{t('用它回测')}</Button>
          </div>
        </li>
      ))}
    </ul>
  )
}

export function StrategiesTab({ onUse }: { onUse: (id: string) => void }) {
  const strategies = useStrategies()
  const [viewing, setViewing] = useState<string | null>(null)
  const list = distinct(strategies.data?.strategies ?? [])
  const custom = list.filter((item) => !item.builtin)
  const builtin = list.filter((item) => item.builtin)
  return (
    <div className="flex min-w-0 flex-col gap-6">
      {strategies.isError && <InlineAlert tone="warn" title={t('读不到策略列表')}>{refusal(strategies.error).message}</InlineAlert>}
      {strategies.isPending && <Skeleton lines={4} h={14} />}
      {strategies.isSuccess && (
        <>
          <Panel
            aria-label={t('自定义策略文件')}
            padding="none"
            title={t('自定义策略文件')}
            description={t('策略文件会执行 Python 代码，只在你信任的本机环境开启。')}
            actions={(
              <MethodNote align="end" label={t('怎样加一个')}>
                <p>{t('把继承 Strategy 的 Python 类写成一个 .py 文件，放进服务器的 dashboard/backtesting/strategies/custom/ 目录，并用 TRACKER_ALLOW_CUSTOM_STRATEGIES=1 启动服务。')}</p>
                <p>{t('刷新后它会出现在这里，点“用它回测”在快速回测里运行；参数按策略里的名字填写。')}</p>
              </MethodNote>
            )}
          >
            {custom.length ? <StrategyList items={custom} onUse={onUse} onSource={setViewing} /> : (
              <EmptyState inline className="px-4 pb-4" title={t('没有自定义策略文件')} description={t('目录里没有文件，或者服务没有开启 TRACKER_ALLOW_CUSTOM_STRATEGIES。')} />
            )}
          </Panel>
          <Panel aria-label={t('内置示例策略')} padding="none" title={t('内置示例策略')} description={t('写在代码里的示例，参数是英文名；日常检验用快速回测里的方法就够。')}>
            <StrategyList items={builtin} onUse={onUse} onSource={setViewing} />
          </Panel>
        </>
      )}
      <SourceDialog id={viewing} onClose={() => setViewing(null)} />
    </div>
  )
}
