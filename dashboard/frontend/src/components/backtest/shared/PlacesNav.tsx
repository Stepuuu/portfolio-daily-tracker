// The five places of 回测, under the header on every backtest page. Below 1280 px, where the sidebar lists no pages, the other pages of
// 研究 are behind 更多研究 at the end: these pages show no second row of tabs (PageRoute.ownTabs).
import { Link } from 'react-router-dom'
import { ChevronDown } from 'lucide-react'
import { Popover, cx, focusRing } from '@/components/ui'
import { focusRingInset } from '@/components/ui/cx'
import { useNavModel, useWideNav } from '@/components/shell/useNavModel'
import { useDraft } from '@/features/backtest/draft'
import { runPath } from '@/features/backtest/model'
import { PLACES, type PlaceId } from '@/features/backtest/words3'
import { t } from '@/lib/i18n'

const TAB = 'relative inline-flex h-10 shrink-0 items-center whitespace-nowrap border-b-2 text-body transition-colors duration-[120ms]'

export function PlacesNav({ place }: { place: PlaceId | null }) {
  const wide = useWideNav()
  const { current } = useNavModel()
  // Back from 看数据 or 写策略, 测策略 is the result one was working on; from the result itself, a fresh start.
  const last = useDraft((state) => state.last)
  const others = wide ? [] : current?.section?.pages.filter((page) => page.path !== '/backtest') ?? []
  return (
    <div className="relative flex shrink-0 gap-6 overflow-x-auto bg-surface px-4 shadow-[inset_0_-1px_0_rgb(var(--border))] [scrollbar-width:none] md:px-6">
      <nav aria-label={t('回测的五个地方')} className="flex gap-6">
        {PLACES.map(({ id, label, href }) => (
          <Link
            key={id} to={id === 'run' && place !== 'run' && last ? runPath(last.id) : href} aria-current={id === place ? 'page' : undefined}
            className={cx(TAB, id === place ? 'border-accent font-medium text-fg' : 'border-transparent text-fg-2 hover:border-line-input/60 hover:text-fg', focusRingInset)}
          >
            {label}
          </Link>
        ))}
      </nav>
      {others.length > 0 && (
        <div className="ml-auto flex items-center">
          <Popover
            align="end" label={t('更多研究')} className="p-1"
            trigger={(
              <button type="button" className={cx('inline-flex h-8 shrink-0 items-center gap-1 whitespace-nowrap rounded-md text-table text-fg-3 hover:text-fg', focusRing)}>
                {t('更多研究')}<ChevronDown size={14} aria-hidden />
              </button>
            )}
          >
            {others.map((page) => (
              <Link key={page.path} to={page.path} className={cx('flex h-8 items-center rounded-md px-2 text-body text-fg hover:bg-surface-2 coarse:h-11', focusRingInset)}>{page.label}</Link>
            ))}
          </Popover>
        </div>
      )}
    </div>
  )
}
