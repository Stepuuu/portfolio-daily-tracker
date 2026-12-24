import { useMemo } from 'react'
import { useLocation } from 'react-router-dom'
import { useMediaQuery } from '@/components/ui'
import { placeOf, sectionHome, visibleSections, type Place } from '@/lib/navigation'
import { hiddenRoutes, sections, type NavSection, type PageRoute } from '@/routes'
import { useAppMode } from './useAppMode'

export interface NavModel {
  /** The sections and pages the mode shows; none until the mode is known. */
  sections: NavSection[]
  /** The open page, its section and the navigation entry to mark. */
  current: Place<PageRoute, NavSection> | null
  /** Where a section's own link leads. */
  home: (section: NavSection) => string
  ready: boolean
}

/**
 * The sections the current mode shows and the page the URL is on. Until the mode is known, nothing is
 * shown, so research-only mode never flashes the desk's sections.
 */
export function useNavModel(): NavModel {
  const { mode, features } = useAppMode()
  const { pathname } = useLocation()
  return useMemo(() => {
    const visible = mode ? visibleSections<PageRoute, NavSection>(sections, mode, features) : []
    return {
      sections: visible,
      current: placeOf<PageRoute, NavSection>(mode ? visible : sections, hiddenRoutes, pathname, mode ?? 'full'),
      home: (section) => sectionHome(section, mode ?? 'full'),
      ready: Boolean(mode),
    }
  }, [mode, features, pathname])
}

/**
 * From 1280 px (Tailwind's `xl`) the sidebar lists every page under its section, and the tab row under the
 * header is not rendered: one navigation per section at any width.
 */
export function useWideNav(): boolean {
  return useMediaQuery('(min-width: 1280px)')
}
