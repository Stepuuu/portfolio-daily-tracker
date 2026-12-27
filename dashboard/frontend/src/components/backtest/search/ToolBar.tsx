// The two questions of the page: which numbers for one method, and which of several methods.
import type { ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { SegmentedControl, cx, numeric } from '@/components/ui'
import type { LibraryItem } from '@/features/backtest/contract'
import { t } from '@/lib/i18n'
import { FrameBar } from '../shared/BacktestFrame'
import { useSpace } from '../shared/space'
import type { Stocks } from './StockSet'

export interface PageProps { library: LibraryItem[]; libraryProblem: string | null; retryLibrary: () => void; stocks: Stocks; desk: boolean }

type Mode = 'search' | 'methods'

export function ModeSwitch({ mode }: { mode: Mode }) {
  const navigate = useNavigate()
  return (
    <SegmentedControl<Mode>
      size="sm" ariaLabel={t('比什么')} value={mode} onChange={(next) => navigate(next === 'methods' ? '/backtest/search?mode=methods' : '/backtest/search')}
      options={[{ value: 'search', label: t('比参数') }, { value: 'methods', label: t('比方法') }]}
    />
  )
}

/** The chips on a phone, under the bar, and what a click there would do. */
export function PhoneChips({ says, children }: { says: ReactNode; children: ReactNode }) {
  return useSpace() !== 'phone' ? null : <div className="flex min-w-0 flex-wrap items-center gap-2">{children}{says && <p className={cx('text-table text-fg-3', numeric)}>{says}</p>}</div>
}

/** The bar of both: on a phone the chips stand under it, where there is room for them. */
export function ToolBar({ label, mode, chips, says, more, go }: { label: string; mode: Mode; chips: ReactNode; says: ReactNode; more?: ReactNode; go: ReactNode }) {
  const space = useSpace()
  const phone = space === 'phone'
  return (
    <FrameBar label={label} className={phone ? 'h-14' : undefined}>
      <ModeSwitch mode={mode} />
      {phone ? <span className="flex-1" /> : <div className="flex min-w-0 flex-1 items-center gap-2 overflow-x-auto py-1 [scrollbar-width:none]">{chips}</div>}
      {says && space !== 'slim' && !phone && <p className={cx('shrink-0 text-table text-fg-3', numeric)}>{says}</p>}
      {more}
      {go}
    </FrameBar>
  )
}
