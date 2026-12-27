// Under the first screen of a result: the same run in detail, one tab at a time (?view=, so a tab can be linked to). The tabs stay in view
// while a long one scrolls. Whatever is about certain days shows them on the chart (jump.ts).
import { useEffect, useRef } from 'react'
import { Download } from 'lucide-react'
import { useLocation, useNavigationType, useSearchParams } from 'react-router-dom'
import { Popover, Tabs, buttonClass, cx } from '@/components/ui'
import { focusRingInset } from '@/components/ui/cx'
import type { LibraryItem, RunResult3, RunSnapshot3 } from '@/features/backtest/contract'
import { exportUrl } from '@/services/backtest'
import { t, tc } from '@/lib/i18n'
import type { Stretch } from '../shared/LinkedChart'
import { useSpace } from '../shared/space'
import { Assumptions } from './Assumptions'
import { Code } from './Code'
import { Costs } from './Costs'
import type { Jump } from './jump'
import { Log } from './Log'
import { Overview } from './Overview'
import { Robust } from './Robust'
import { Trades } from './Trades'

type ViewId = 'overview' | 'trades' | 'costs' | 'robust' | 'data' | 'code' | 'log'
const VIEWS: { id: ViewId; label: string }[] = [
  { id: 'overview', label: t('概览') }, { id: 'trades', label: tc('view', '交易') }, { id: 'costs', label: tc('view', '成本') }, { id: 'robust', label: t('是不是碰巧') },
  { id: 'data', label: t('假设与数据') }, { id: 'code', label: t('代码') }, { id: 'log', label: tc('view', '日志') },
]

export interface DetailsProps {
  result: RunResult3
  /** The trade marked on the chart, by its number. */
  selected: number | null
  onSelect: (no: number | null) => void
  onDays?: (stretch: Stretch) => void
  /** The run as the service has it: for its AI reading. */
  snapshot?: RunSnapshot3 | null
  /** Its later checks are still being made. */
  checking?: boolean
  method?: LibraryItem | null
}

export function Details({ result, selected, onSelect, onDays, snapshot, checking = false, method = null }: DetailsProps) {
  const [params, setParams] = useSearchParams()
  const phone = useSpace() === 'phone'
  const view = VIEWS.find(({ id }) => id === params.get('view'))?.id ?? 'overview'
  const line = parseInt(params.get('line') ?? '', 10)
  const open = (id: string, at?: number) => setParams((old) => {
    const next = new URLSearchParams(old)
    next.delete('line')
    if (id === 'overview') next.delete('view')
    else next.set('view', id)
    if (at) next.set('line', String(at))
    return next
  }, { replace: true })
  const strip = useRef<HTMLDivElement>(null)
  const panel = useRef<HTMLDivElement>(null)
  // The panel is never shorter than the room under the tabs, so that they can stand at the top whatever is in it.
  // An address with a tab is about that tab, so the page opens at it. Whoever comes back to a page finds it where it was left (scrollMemory.ts).
  const section = useRef<HTMLElement>(null)
  const { key } = useLocation()
  const cameBack = useNavigationType() === 'POP' && key !== 'default'
  useEffect(() => { if (view !== 'overview' && !cameBack && !document.getElementById('main')?.scrollTop) section.current?.scrollIntoView({ block: 'start' }) }, [])
  const before = useRef(view)
  useEffect(() => {
    // The chosen tab is in view in a strip too narrow for all, and another tab starts at its beginning.
    const [tab, row] = [strip.current?.querySelector<HTMLElement>('[aria-selected=true]'), strip.current?.querySelector<HTMLElement>('[role=tablist]')]
    if (tab && row) {
      const [one, all] = [tab.getBoundingClientRect(), row.getBoundingClientRect()]
      if (one.left < all.left || one.right > all.right) row.scrollLeft += one.left < all.left ? one.left - all.left - 24 : one.right - all.right + 24
    }
    const hidden = (strip.current?.getBoundingClientRect().bottom ?? 0) - (panel.current?.getBoundingClientRect().top ?? 0)
    if (before.current !== view && hidden > 0) document.getElementById('main')?.scrollBy(0, -hidden)
    before.current = view
  }, [view])
  const jump: Jump = { trade: onSelect, days: (stretch) => onDays?.(stretch) }
  const count = result.trades.length
  return (
    <section ref={section} aria-label={t('结果的细节')} className={cx('min-w-0', phone ? 'scroll-mt-14' : 'scroll-mt-11')}>
      <div ref={strip} className={cx('sticky z-10 -mx-4 flex items-stretch bg-bg px-4 shadow-[inset_0_-1px_0_rgb(var(--border))] md:-mx-6 md:px-6', phone ? 'top-14' : 'top-11')}>
        <Tabs
          items={VIEWS.map((item) => ({ ...item, count: item.id === 'trades' && count ? count : undefined }))} value={view} onChange={(id) => open(id)} ariaLabel={t('结果的细节')}
          className="flex-1 shadow-none"
        />
        <div className="flex shrink-0 items-center pl-3"><Export id={result.run_id} phone={phone} /></div>
      </div>
      <div ref={panel} role="tabpanel" aria-label={VIEWS.find(({ id }) => id === view)!.label} data-view={view} className={cx('min-w-0 pb-6 pt-4', phone ? 'min-h-[calc(100dvh-12.75rem)]' : 'min-h-[calc(100dvh-8.5rem)]')}>
        {view === 'overview' && <Overview result={result} jump={jump} snapshot={snapshot} />}
        {view === 'trades' && <Trades key={result.run_id} result={result} jump={jump} selected={selected} />}
        {view === 'costs' && <Costs result={result} checking={checking} />}
        {view === 'robust' && <Robust result={result} checking={checking} />}
        {view === 'data' && <Assumptions result={result} jump={jump} />}
        {view === 'code' && <Code result={result} method={method} line={line > 0 ? line : null} />}
        {view === 'log' && <Log result={result} jump={jump} onLine={(at) => open('code', at)} />}
      </div>
    </section>
  )
}

const ITEM = cx('flex min-h-11 flex-col justify-center rounded-md px-2 py-1 hover:bg-surface-2', focusRingInset)

/** The files the service makes of a run: every table, or everything. */
function Export({ id, phone }: { id: string; phone: boolean }) {
  return (
    <Popover
      align="end" label={t('导出这次结果')} className="w-60 p-1"
      trigger={<button type="button" aria-label={t('导出这次结果')} className={cx(buttonClass({ size: 'sm', variant: 'ghost' }), 'coarse:h-9')}><Download size={14} aria-hidden />{!phone && tc('verb', '导出')}</button>}
    >
      {(close) => (
        <>
          <a href={exportUrl(id, 'csv')} download onClick={close} className={ITEM}><span className="text-table font-medium text-fg">{t('表格（CSV）')}</span><span className="text-caption text-fg-3">{t('每笔交易、成交、分红、每天的净值和这次的设定，用 Excel 打开')}</span></a>
          <a href={exportUrl(id, 'json')} download onClick={close} className={ITEM}><span className="text-table font-medium text-fg">{t('全部内容（JSON）')}</span><span className="text-caption text-fg-3">{t('设定、行情、检查和每个数字，给程序用')}</span></a>
        </>
      )}
    </Popover>
  )
}
