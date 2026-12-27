import { Tabs } from '@/components/ui'
import { useNavModel, useWideNav } from './useNavModel'

/**
 * Tabs for the pages of the current section (研究: 回测 · 交易复盘 · 工作台), when it has more than one.
 * Only below 1280 px: from there the sidebar lists the same pages. A page with a row of its own (`ownTabs`) links to the
 * others itself: two rows of tabs would push its content off a small screen.
 */
export function SectionTabs() {
  const { current } = useNavModel()
  const wide = useWideNav()
  const section = current?.section
  if (wide || !section || section.pages.length < 2 || current.page.ownTabs) return null
  return (
    <div className="px-4 pt-2 text-body md:px-6">
      <Tabs
        ariaLabel={section.label}
        items={section.pages.map((page) => ({
          id: page.path, label: page.label, href: page.path,
          // Exact when another tab lives below this one (/ledger and /ledger/positions), else sub-paths count too.
          end: page.path === '/' || section.pages.some((other) => other.path.startsWith(`${page.path}/`)),
        }))}
      />
    </div>
  )
}
