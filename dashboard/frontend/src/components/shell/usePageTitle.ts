import { useEffect } from 'react'
import { useShell } from './shellStore'

/**
 * Names the open page after what it shows (a stock, a report) in the browser tab and the header. Null, or
 * leaving the page, brings back the route's own label.
 */
export function usePageTitle(title: string | null): void {
  const setPageTitle = useShell((state) => state.setPageTitle)
  useEffect(() => {
    setPageTitle(title)
    return () => setPageTitle(null)
  }, [title, setPageTitle])
}
