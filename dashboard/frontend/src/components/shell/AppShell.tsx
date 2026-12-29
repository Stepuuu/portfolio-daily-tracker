// The application frame around every page: navigation (sidebar, icon rail with tabs, or bottom bar), the header,
// the demo and connection banners, the page itself in the one scrolling <main>, and the assistant dock.
// It also owns the overlays any page can open (记一笔, 待确认, 快捷键), the keyboard shortcuts and the one
// <Toaster/>. Legacy pages render inside unchanged.
import { Suspense, useEffect, useRef, type CSSProperties, type ReactNode } from 'react'
import { Navigate, Outlet, useLocation, useSearchParams } from 'react-router-dom'
import { Toaster } from '@/components/ui'
import { EntryDialog } from '@/components/ledger/EntryDialog'
import { LedgerProposalReview } from '@/components/ledger/ProposalReview'
import { allowedIn, documentTitle, homePath } from '@/lib/navigation'
import { searchShortcut } from '@/features/market/searchShortcut'
import { hiddenRoutes, sections, type PageRoute } from '@/routes'
import { AssistantDock } from './AssistantDock'
import { ConnectionBanner } from './ConnectionBanner'
import { DemoBanner } from './DemoBanner'
import { focusSearch } from './GlobalSearch'
import { Header } from './Header'
import { EnglishNote } from './LanguageSwitch'
import { MobileNav } from './MobileNav'
import { PageBoundary } from './PageBoundary'
import { idleMoment, mayPrefetch, prefetchPages, type Connection } from './pagePrefetch'
import { PendingTray } from './PendingTray'
import { SectionTabs } from './SectionTabs'
import { ShortcutsDialog } from './ShortcutsDialog'
import { Sidebar } from './Sidebar'
import { useScrollMemory } from './scrollMemory'
import { useShell } from './shellStore'
import { useAppMode, useModeFollowsBackend } from './useAppMode'
import { useNavModel } from './useNavModel'
import { t } from '@/lib/i18n'

export function PageLoading() {
  return <div className="animate-delayed-in p-6 text-body text-fg-3" aria-busy="true">{t('正在加载…')}</div>
}

/**
 * A page of the route table, sent to the mode's first page when the mode does not show it or its optional
 * part is not installed. While that is not known the page waits: a bookmark must survive a slow or failed
 * status read.
 */
export function RoutePage({ route, children }: { route: PageRoute; children: ReactNode }) {
  const { mode, features } = useAppMode()
  const { pathname, search } = useLocation()
  if (mode && !allowedIn(route, mode)) return <Navigate to={homePath(sections, mode)} replace />
  const feature = route.feature && features[route.feature]
  if (mode && feature === 'absent') return <Navigate to={homePath(sections, mode)} replace />
  if (feature && feature !== 'present') return <PageLoading />
  // A page that cannot be loaded or drawn is replaced by a message; the frame around it goes on. Each page has a
  // Suspense of its own (the key): going to a page whose file is still on its way marks it in the navigation and says
  // 正在加载… at once, where one shared Suspense would keep the old page and its mark until the file has arrived.
  return (
    <PageBoundary place={`${pathname}${search}`}>
      <Suspense key={route.path} fallback={<PageLoading />}>{children}</Suspense>
    </PageBoundary>
  )
}

/** How long the first page has the network to itself. */
const PREFETCH_AFTER_MS = 4_000

/** The other pages' files, read while the browser is idle (pagePrefetch.ts); the dev server makes them on demand. */
function usePagePrefetch(pages: PageRoute[]) {
  const loads = useRef<PageRoute[]>([])
  loads.current = pages
  const ready = pages.length > 0
  useEffect(() => {
    if (!import.meta.env.PROD || !ready || !mayPrefetch((navigator as { connection?: Connection }).connection)) return
    let on = true
    const timer = window.setTimeout(() => {
      const stock = hiddenRoutes.filter((route) => route.path === '/stock')
      void prefetchPages([...loads.current, ...stock].map((page) => page.element.load), () => idleMoment().then(() => on))
    }, PREFETCH_AFTER_MS)
    return () => {
      on = false
      window.clearTimeout(timer)
    }
  }, [ready])
}

function typing(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false
  return target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName)
}

function useShortcuts() {
  const { mode, lab, readOnly } = useAppMode()
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.defaultPrevented || document.querySelector('dialog[open]')) return
      // ⌘K and /: never while typing in a field or composing (features/market/searchShortcut.ts).
      const search = searchShortcut(event)
      if (search !== 'ignore') {
        event.preventDefault()
        if (search === 'focus') focusSearch()
        return
      }
      const command = event.metaKey || event.ctrlKey
      if (command || event.altKey || event.isComposing || typing(event.target)) return
      if (event.key === '?') {
        useShell.getState().setShortcutsOpen(true)
      } else if ((event.key === 'n' || event.key === 'N') && mode && !lab && !readOnly) {
        event.preventDefault()
        useShell.getState().openEntry()
      }
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [mode, lab, readOnly])
}

export function AppShell() {
  const { pathname } = useLocation()
  const [params] = useSearchParams()
  const { current, sections: shownSections } = useNavModel()
  const pageTitle = useShell((state) => state.pageTitle)
  const { lab } = useAppMode()
  const entry = useShell((state) => state.entry)
  const closeEntry = useShell((state) => state.closeEntry)
  const trayOpen = useShell((state) => state.trayOpen)
  const setTrayOpen = useShell((state) => state.setTrayOpen)
  useShortcuts()
  usePagePrefetch(shownSections.flatMap((section) => section.pages))
  // The backend may come back in another mode (demo → full or the reverse): read it again then.
  useModeFollowsBackend()

  useEffect(() => {
    document.title = documentTitle(current && pageTitle ? { ...current, page: { ...current.page, label: pageTitle } } : current)
  }, [current, pageTitle])

  // A new page starts at its top; so does another stock, which differs in the query only; going back returns to
  // where the page was left. When the link that led here went away with the old page, the keyboard goes on in the
  // new one instead of starting over at the sidebar.
  const place = pathname === '/stock' ? `${pathname}?${params.get('ticker')}` : pathname
  const main = useRef<HTMLElement>(null)
  useScrollMemory(main, place)
  const shown = useRef(place)
  useEffect(() => {
    if (shown.current === place) return
    shown.current = place
    if (document.activeElement === document.body) main.current?.focus({ preventScroll: true })
  }, [place])

  // Sticky table headers stick to the top of <main>, the page's scroll container.
  const mainStyle = { '--sticky-top': '0px' } as CSSProperties

  return (
    <div className="relative flex h-[100dvh] overflow-hidden bg-bg font-sans">
      <button
        type="button"
        onClick={() => main.current?.focus()}
        className="sr-only z-50 rounded-md bg-accent text-body font-medium text-accent-fg shadow-overlay outline-none focus-visible:not-sr-only focus-visible:absolute focus-visible:left-2 focus-visible:top-2 focus-visible:px-3 focus-visible:py-1.5"
      >
        {t('跳到正文')}
      </button>
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <Header />
        <DemoBanner />
        <EnglishNote />
        {!lab && <ConnectionBanner />}
        <div className="relative flex min-h-0 flex-1">
          <main
            ref={main}
            id="main"
            // Focused by the shell only, so it shows no ring; its name tells a screen reader which page opened.
            tabIndex={-1}
            aria-label={pageTitle ?? current?.page.label}
            style={mainStyle}
            // relative: the texts for screen readers inside it scroll with it. Placed against the shell they made that scroll too, and a jump to a row
            // moved the bar at the top out of sight.
            className="relative min-w-0 flex-1 overflow-auto outline-none"
          >
            <SectionTabs />
            <div className="p-4 md:p-6">
              <Outlet />
            </div>
          </main>
          {!lab && <AssistantDock />}
        </div>
        <MobileNav />
      </div>
      {!lab && (
        <>
          <EntryDialog open={entry !== null} onClose={closeEntry} draft={entry} />
          <PendingTray open={trayOpen} onClose={() => setTrayOpen(false)} ledgerReview={LedgerProposalReview} />
        </>
      )}
      <ShortcutsDialog />
      <Toaster />
    </div>
  )
}
