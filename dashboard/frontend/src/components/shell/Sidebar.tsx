// Desktop navigation. From 1280 px a 224 px sidebar with every section and its pages; from 768 px a 56 px
// icon rail with tooltips, and the section's pages in the tab row under the header (SectionTabs).
import { useEffect, useRef } from 'react'
import { Link } from 'react-router-dom'
import { TrendingUp } from 'lucide-react'
import { cx, focusRing } from '@/components/ui'
import { listedPages } from '@/lib/navigation'
import type { NavSection } from '@/routes'
import { useAppMode } from './useAppMode'
import { useNavModel, useWideNav, type NavModel } from './useNavModel'
import { t, tc } from '@/lib/i18n'

const MARKED = 'bg-accent/10 font-medium text-accent'
const PLAIN = 'text-fg-2 hover:bg-fg/[.06] hover:text-fg'
/** The padding under the list's last row (`pb-12`). */
const FOOT_ROOM = 48

function SectionItem({ section, home, current, wide }: { section: NavSection; home: string; current: NavModel['current']; wide: boolean }) {
  const Icon = section.icon
  const inside = current?.section.id === section.id
  const pages = wide ? listedPages(section) : []
  // One mark at a time: the open page when it is listed below, else its section's link.
  const listed = inside && pages.some((page) => page.path === current.entry)
  const marked = inside && !listed
  return (
    <li className="group/tip relative">
      <Link
        to={home}
        aria-current={marked ? 'page' : undefined}
        className={cx(
          'flex h-9 items-center gap-3 rounded-md px-2.5 text-body transition-colors duration-[120ms] max-xl:justify-center max-xl:px-0',
          marked ? MARKED : listed ? 'font-medium text-fg hover:bg-fg/[.06]' : PLAIN,
          focusRing,
        )}
      >
        <Icon size={18} aria-hidden className="shrink-0" />
        <span className="truncate max-xl:sr-only">{section.label}</span>
      </Link>
      {pages.length > 0 && (
        <nav aria-label={section.label}>
          <ul>
            {pages.map((page) => {
              const open = inside && page.path === current.entry
              return (
                <li key={page.path}>
                  <Link
                    to={page.path}
                    // 'true' for a page below this entry that the navigation does not list (one stock, one report).
                    aria-current={open ? (current.page.path === page.path ? 'page' : 'true') : undefined}
                    className={cx(
                      // The label starts where the section's does: 10 px + the 18 px icon + 12 px.
                      'flex h-7 items-center rounded-md pl-10 pr-2.5 text-table transition-colors duration-[120ms] coarse:h-9',
                      open ? MARKED : PLAIN,
                      focusRing,
                    )}
                  >
                    <span className="truncate">{page.label}</span>
                  </Link>
                </li>
              )
            })}
          </ul>
        </nav>
      )}
      {/* The icon rail names each entry on hover and keyboard focus. */}
      <span
        aria-hidden
        className="pointer-events-none absolute left-full top-1/2 z-50 ml-2 hidden w-max -translate-y-1/2 rounded-md bg-fg px-2 py-1 text-caption text-bg shadow-overlay group-hover/tip:block group-has-[:focus-visible]/tip:block xl:!hidden"
      >
        {section.label}
      </span>
    </li>
  )
}

export function Sidebar() {
  const { sections, current, home, ready } = useNavModel()
  const wide = useWideNav()
  const { lab, demo, unknown } = useAppMode()
  const list = useRef<HTMLDivElement>(null)
  // On a low window the open page's entry may be below the fold of the list. Not scrollIntoView: it also moves the
  // place the next Tab starts from, so the keyboard would skip the links before the entry.
  const entry = current?.entry
  useEffect(() => {
    const box = list.current
    const open = wide && ready ? box?.querySelector('[aria-current]') : null
    if (!box || !open) return
    const frame = box.getBoundingClientRect()
    const mark = open.getBoundingClientRect()
    const above = mark.top - frame.top
    const below = mark.bottom + FOOT_ROOM - frame.bottom
    if (above < 0) box.scrollTop += above
    else if (below > 0) box.scrollTop += below
  }, [entry, wide, ready])
  const main = sections.filter((section) => section.id !== 'settings')
  const settings = sections.find((section) => section.id === 'settings')
  const modeLabel = lab ? tc('sidebar', '研究模式') : demo ? t('演示模式') : unknown ? tc('sidebar', '运行模式未确认') : null
  const item = (section: NavSection) => <SectionItem key={section.id} section={section} home={home(section)} current={current} wide={wide} />
  return (
    <aside className="hidden w-14 shrink-0 flex-col border-r border-line bg-surface text-fg md:flex xl:w-56">
      <div className="flex h-12 shrink-0 items-center gap-2 border-b border-line px-4 max-xl:justify-center max-xl:px-0">
        <TrendingUp size={20} aria-hidden className="shrink-0 text-accent" />
        <span className="text-title max-xl:sr-only">{tc('sidebar', '交易助手')}</span>
      </div>
      <nav aria-label={t('主导航')} className="flex min-h-0 flex-1 flex-col">
        {/* On a low window the list scrolls. The room below its last row keeps that row clear of whatever a
            host page draws above the foot (its own account button). The rail has six icons and never scrolls,
            so that its tooltips can stand outside it. */}
        <div ref={list} className="min-h-0 flex-1 p-2 pb-12 xl:overflow-y-auto">
          <ul className="flex flex-col gap-0.5">{ready && main.map(item)}</ul>
        </div>
        {/* One line whatever the mode: a second one would push 设置 under the host page's button. */}
        <div className="mx-2 flex shrink-0 items-center border-t border-line py-2">
          {settings && <ul className="min-w-0 flex-1">{item(settings)}</ul>}
          {modeLabel && <p className="shrink-0 pl-2 pr-2.5 text-caption text-fg-3 max-xl:sr-only">{modeLabel}</p>}
        </div>
      </nav>
    </aside>
  )
}
