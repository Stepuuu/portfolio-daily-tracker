// The alert dialog, mounted once for the whole app (by GlobalSearch, which the shell renders on every page). Its code
// loads the first time it opens.
import { Suspense, lazy, useEffect, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { useAlertDialog } from '@/components/alerts/alertDialogStore'
import { PageBoundary } from '@/components/shell/PageBoundary'
import { t } from '@/lib/i18n'

const AlertRuleDialog = lazy(() => import('@/components/alerts/AlertRuleDialog'))

/** True from the first time `wanted` is true: the overlay then stays mounted (closing, focus return). */
function useOnce(wanted: boolean): boolean {
  const [mounted, setMounted] = useState(wanted)
  useEffect(() => {
    if (wanted) setMounted(true)
  }, [wanted])
  return mounted || wanted
}

export function MarketOverlays() {
  const dialog = useOnce(useAlertDialog((state) => state.draft !== null))
  const { pathname } = useLocation()
  // Outside every page: without a boundary of its own a file that is gone would take the whole app down.
  return (
    <PageBoundary place={pathname} part={t('提醒表单')}>
      <Suspense fallback={null}>{dialog && <AlertRuleDialog />}</Suspense>
    </PageBoundary>
  )
}
