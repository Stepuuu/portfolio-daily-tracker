// The route table: six destinations, their pages, redirects and hidden routes (plan 2.2). App.tsx builds
// the router from it and the sidebar, icon rail and bottom bar draw the navigation from it.
//
// Adding a page is one line in its section's `pages` (a page appears in the navigation only once its file
// exists), e.g. in `market`:
//   { path: '/alerts', label: '提醒', element: lazy(() => import('./pages/Alerts')), modes: DESK },
// A moved page adds one line to `redirects`. Keep this file free of JSX: tests/routes.test.mjs loads it.
import { lazy as reactLazy, type ComponentType, type LazyExoticComponent } from 'react'
import { BookOpen, CalendarCheck, CandlestickChart, FlaskConical, Home, Settings, type LucideIcon } from 'lucide-react'
import type { Mode } from './lib/navigation'
import type { FeatureName } from './services/app'
import { t } from '@/lib/i18n'

export type { Mode }

type PageLoad = () => Promise<{ default: ComponentType }>

/** A page read when it is opened, or before that by `load` (components/shell/pagePrefetch.ts). */
const lazy = (load: PageLoad) => Object.assign(reactLazy(load), { load })

export interface PageRoute {
  /** Absolute path; `/*` at the end lets the page own the paths below it. */
  path: string
  /** Tab and title text. */
  label: string
  element: LazyExoticComponent<ComponentType> & { load: PageLoad }
  /** Modes that show the page; every mode when omitted. Elsewhere the URL goes to the mode's first page. */
  modes?: Mode[]
  /** Only when the backend has this optional part (`useFeature`); without it the URL goes to the first page. */
  feature?: FeatureName
  /** Hidden pages: the navigation entry they are marked under (`lab`: in research-only mode). */
  under?: { default: string; lab?: string }
  /** Rendered without the app shell (full-screen pages such as the UI gallery or a setup wizard). */
  bare?: boolean
  /** The page draws a row of places of its own under the header: the shell adds no second row of tabs above it. */
  ownTabs?: boolean
}

export interface NavSection {
  id: 'today' | 'market' | 'ledger' | 'review' | 'research' | 'settings'
  label: string
  icon: LucideIcon
  /** The section's own link opens the first one the mode shows. */
  pages: PageRoute[]
  /** Modes in which the section's link opens another of its pages. */
  home?: Partial<Record<Mode, string>>
  /** Phones: an entry of its own in the bottom bar, or under 更多. */
  mobile: 'primary' | 'more'
}

/** The daily desk: everything that reads or writes the portfolio. Not in research-only mode. */
const DESK: Mode[] = ['full', 'demo']

export const sections: NavSection[] = [
  {
    id: 'today', label: t('今日'), icon: Home, mobile: 'primary', pages: [
      { path: '/', label: t('今日'), element: lazy(() => import('./pages/Today')), modes: DESK },
      { path: '/tracker', label: t('收益与回撤'), element: lazy(() => import('./pages/PortfolioTracker')), modes: DESK },
    ],
  },
  {
    id: 'market', label: t('行情'), icon: CandlestickChart, mobile: 'primary', pages: [
      { path: '/market', label: t('自选'), element: lazy(() => import('./pages/market/Watchlist')), modes: DESK },
      { path: '/financials', label: t('财务报表'), element: lazy(() => import('./pages/Financials')), modes: DESK },
      { path: '/alerts', label: t('提醒'), element: lazy(() => import('./pages/market/Alerts')), modes: DESK },
    ],
  },
  {
    id: 'ledger', label: t('账本'), icon: BookOpen, mobile: 'more', pages: [
      { path: '/ledger', label: t('流水'), element: lazy(() => import('./pages/Ledger')), modes: DESK },
      { path: '/ledger/positions', label: t('持仓与成本'), element: lazy(() => import('./pages/ledger/Positions')), modes: DESK },
      { path: '/ledger/import', label: t('导入'), element: lazy(() => import('./pages/ledger/Import')), modes: DESK },
    ],
  },
  {
    id: 'review', label: t('计划与复盘'), icon: CalendarCheck, mobile: 'more', pages: [
      { path: '/review', label: t('今日简报'), element: lazy(() => import('./pages/review/Brief')), modes: DESK },
      { path: '/plans', label: t('计划'), element: lazy(() => import('./pages/review/Plans')), modes: DESK },
      { path: '/notes', label: t('笔记'), element: lazy(() => import('./pages/review/Notes')), modes: DESK },
    ],
  },
  {
    id: 'research', label: t('研究'), icon: FlaskConical, mobile: 'more', home: { lab: '/lab' }, pages: [
      { path: '/backtest', label: t('回测'), element: lazy(() => import('./pages/research/Backtest')), ownTabs: true },
      { path: '/portfolio-research', label: t('持仓研判'), element: lazy(() => import('./pages/PortfolioResearch')), modes: DESK },
      { path: '/trades', label: t('交易复盘'), element: lazy(() => import('./pages/trades/Trades')), modes: DESK },
      { path: '/reports', label: t('公司研报'), element: lazy(() => import('./pages/reports/Reports')), feature: 'research_reports' },
      { path: '/microstructure', label: t('逐笔实验'), element: lazy(() => import('./pages/Microstructure')), modes: DESK },
      { path: '/lab', label: t('工作台'), element: lazy(() => import('./pages/ResearchLab')) },
    ],
  },
  {
    id: 'settings', label: t('设置'), icon: Settings, mobile: 'more', pages: [
      // `/settings` opens the mode's first section; the sections themselves are the hidden route below.
      { path: '/settings', label: t('设置'), element: lazy(() => import('./pages/settings/Settings')) },
    ],
  },
]

/** Old paths (v3.2 pages and links) and where they live now; the query and hash travel with them. */
export const redirects: { from: string; to: string }[] = [
  { from: '/portfolio', to: '/ledger' },
  { from: '/dashboard', to: '/' },
  { from: '/memory', to: '/settings/preferences' },
  { from: '/help', to: '/settings/about' },
  { from: '/settings/cash', to: '/ledger' },
  { from: '/settings/help', to: '/settings/about' },
  { from: '/settings/memory', to: '/settings/preferences' },
]

/** Routes outside the navigation. The UI gallery exists in development builds only. */
export const hiddenRoutes: PageRoute[] = [
  // `/stock?ticker=EXCH:CODE` (components/stock `stockHref`): where every stock name leads, in every mode.
  { path: '/stock', label: t('股票'), element: lazy(() => import('./pages/market/Stock')), under: { default: '/market', lab: '/backtest' } },
  { path: '/reports/:id', label: t('研报'), element: lazy(() => import('./pages/reports/Report')), feature: 'research_reports', under: { default: '/reports' } },
  // The places of 回测 beside /backtest itself, and one result (features/backtest/model.ts `runPath`, components/backtest/shared/PlacesNav).
  { path: '/backtest/write', label: t('写策略'), element: lazy(() => import('./pages/research/BacktestWrite')), under: { default: '/backtest' }, ownTabs: true },
  { path: '/backtest/data', label: t('看数据'), element: lazy(() => import('./pages/research/BacktestData')), under: { default: '/backtest' }, ownTabs: true },
  { path: '/backtest/search', label: t('找参数'), element: lazy(() => import('./pages/research/BacktestSearch')), under: { default: '/backtest' }, ownTabs: true },
  { path: '/backtest/runs', label: t('回测记录'), element: lazy(() => import('./pages/research/BacktestRuns')), under: { default: '/backtest' }, ownTabs: true },
  { path: '/backtest/runs/:id', label: t('回测结果'), element: lazy(() => import('./pages/research/BacktestResult')), under: { default: '/backtest' }, ownTabs: true },
  // 几只股票, under 测策略, and one result (features/backtest/portfolio/contract.ts).
  { path: '/backtest/portfolio', label: t('几只股票'), element: lazy(() => import('./pages/research/BacktestPortfolio')), under: { default: '/backtest' }, ownTabs: true },
  { path: '/backtest/portfolio/:id', label: t('几只股票的结果'), element: lazy(() => import('./pages/research/BacktestPortfolioResult')), under: { default: '/backtest' }, ownTabs: true },
  { path: '/backtest/compare', label: t('回测对比'), element: lazy(() => import('./pages/research/BacktestCompare')), under: { default: '/backtest' }, ownTabs: true },
  { path: '/setup', label: t('设置向导'), element: lazy(() => import('./pages/setup/Setup')), under: { default: '/settings' } },
  // A section of 设置 (features/settings/sections.ts); the navigation's entry is `/settings`.
  { path: '/settings/:section', label: t('设置'), element: lazy(() => import('./pages/settings/Settings')), under: { default: '/settings' } },
  ...(import.meta.env.DEV
    ? [
      { path: '/__ui/*', label: t('组件库'), element: lazy(() => import('./pages/dev/UiGallery')), bare: true },
      { path: '/__ui/backtest/*', label: t('组件库'), element: lazy(() => import('./pages/dev/BacktestGallery')), bare: true },
    ]
    : []),
]

/** Every page in the navigation, in order. */
export const navPages: PageRoute[] = sections.flatMap((section) => section.pages)
