// The 48 px bar above every page: the page's name (the section's below 1280 px where the tab row under the
// header names the page; a page with a row of its own is named at every width), market session, compact totals (not on 今日), search,
// 记一笔, 待确认, notifications and the assistant. Research-only mode keeps the title and search only.
import { useLocation } from 'react-router-dom'
import { MessageSquare, Plus } from 'lucide-react'
import { Button, cx, numeric } from '@/components/ui'
import { fmtAmount, toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import { sessionChip } from '@/features/today/session'
import { GlobalSearch } from './GlobalSearch'
import { LanguageSwitch } from './LanguageSwitch'
import { NotificationBell } from './NotificationBell'
import { useShell } from './shellStore'
import { useAppMode } from './useAppMode'
import { useNavModel, useWideNav } from './useNavModel'
import { usePending } from './usePending'
import { useTodayFeed } from './useTodayFeed'
import { TIP_BELOW } from './tips'
import { t, tc } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

function SessionChip() {
  const today = useTodayFeed()
  const chip = sessionChip(today.data)
  if (!chip) return null
  return (
    // The one part of the bar that gives way when it is full (three markets, large totals, a long stock name). Without
    // room for a few words it drops to a second line, which the bar cuts off: a lone dot says nothing.
    <span title={chip.text} className="hidden h-12 min-w-0 grow basis-[4.5rem] items-center gap-1.5 whitespace-nowrap text-table text-fg-2 sm:inline-flex">
      <span aria-hidden className={cx('h-1.5 w-1.5 shrink-0 rounded-full', chip.moving ? 'bg-accent' : 'bg-fg-3')} />
      <span className="truncate">{chip.text}</span>
      {chip.qualifier && (
        <span className="shrink-0 text-caption text-warn" title={chip.title ?? undefined}>
          {chip.qualifier}
          <span className="sr-only">{tx('：{title}', { title: chip.title })}</span>
        </span>
      )}
    </span>
  )
}

/** "总资产 ¥151,234.00 · 今日 +¥400.00", rounded, for every page but 今日 (which has the full values). */
function HeaderTotals() {
  const { data } = useTodayFeed()
  if (!data || data.accounts.length === 0) return null
  const { total_cny: total, day_pnl_cny: day, quality } = data.totals
  const totalShown = fmtAmount(total, 'CNY')
  const dayShown = fmtAmount(day, 'CNY', { signed: true })
  return (
    <dl className={cx('ml-auto mr-2 hidden h-12 items-center gap-x-2 whitespace-nowrap text-table xl:flex', numeric)}>
      <dt className="text-fg-3">{tc('header', '总资产')}</dt>
      <dd title={totalShown.full} className={total === null ? 'text-fg-3' : 'text-fg'}>{totalShown.text}</dd>
      <dt className="ml-3 text-fg-3">{t('今日')}</dt>
      <dd title={dayShown.full} className={day === null ? 'text-fg-3' : pnlTextClass(toneOf(day))}>{dayShown.text}</dd>
      {quality === 'estimated' && <dd className="text-caption text-warn" title={t('部分行情或汇率未经核实，按最近数据估算')}>{t('估算')}</dd>}
    </dl>
  )
}

function PendingChip() {
  const { count } = usePending()
  const openTray = useShell((state) => state.setTrayOpen)
  if (!count) return null
  return (
    <Button size="sm" onClick={() => openTray(true)} aria-label={t('待确认 {count} 项', { count })} className="gap-1.5">
      {t('待确认')}
      <span className={cx('rounded-full bg-accent px-1.5 text-caption font-medium leading-4 text-accent-fg', numeric)}>{count}</span>
    </Button>
  )
}

export function Header() {
  const { pathname } = useLocation()
  const { current } = useNavModel()
  const wide = useWideNav()
  const pageTitle = useShell((state) => state.pageTitle)
  const { mode, lab, readOnlyReason } = useAppMode()
  const openEntry = useShell((state) => state.openEntry)
  const assistantOpen = useShell((state) => state.assistantOpen)
  const toggleAssistant = useShell((state) => state.toggleAssistant)
  const desk = mode !== undefined && !lab
  const home = pathname === '/'
  const title = current ? (wide || current.page.ownTabs ? pageTitle ?? current.page.label : current.section.label) : ''
  return (
    <header className="flex h-12 shrink-0 items-center gap-4 border-b border-line bg-bg px-4 text-body text-fg md:px-6">
      <div className="flex h-12 min-w-0 flex-1 flex-wrap items-center gap-x-4 overflow-hidden">
        <p className={cx('min-w-0 truncate text-title leading-[3rem] text-fg', !current?.page.ownTabs && 'max-w-64')} title={title}>{title}</p>
        {desk && !home && <SessionChip />}
        {desk && !home && <HeaderTotals />}
      </div>
      <div className="flex shrink-0 items-center gap-2">
        <GlobalSearch />
        {desk && (
          <>
            <span className={cx('hidden md:inline-flex', TIP_BELOW)}>
              <Button
                size="sm"
                variant="primary"
                icon={Plus}
                onClick={() => openEntry()}
                disabledReason={readOnlyReason}
                tipAlign="end"
                aria-keyshortcuts="N"
              >
                {t('记一笔')}
              </Button>
            </span>
            <PendingChip />
            <NotificationBell />
            <LanguageSwitch className="max-[1439px]:hidden" />
            <span className="hidden md:inline-flex">
              <Button
                size="sm"
                variant="ghost"
                icon={MessageSquare}
                aria-pressed={assistantOpen}
                onClick={toggleAssistant}
                className={cx(assistantOpen && 'bg-fg/[.06] text-fg')}
              >
                {t('助手')}
              </Button>
            </span>
          </>
        )}
        {!desk && <LanguageSwitch />}
      </div>
    </header>
  )
}
