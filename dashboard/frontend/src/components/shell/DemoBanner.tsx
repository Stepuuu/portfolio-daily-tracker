import { Button } from '@/components/ui'
import { language, t } from '@/lib/i18n'
import { LanguageSwitch } from './LanguageSwitch'
import { useAppMode } from './useAppMode'

/**
 * A thin line under the header: in demo mode the data is invented and nothing can be saved, with the way to English
 * for a visitor who does not read Chinese; while the backend's mode cannot be read, a neutral notice that writing is paused (it may
 * be a read-only demo).
 */
export function DemoBanner() {
  const { demo, unknown, retry } = useAppMode()
  if (unknown) {
    return (
      <section aria-label={t('运行模式')} className="shrink-0 border-b border-line bg-surface-2">
        <p role="status" className="flex min-h-7 flex-wrap items-center justify-center gap-x-2 px-4 text-caption text-fg-2">
          <span className="font-medium text-fg">{t('无法确认运行模式')}</span>
          <span aria-hidden className="text-fg-3">·</span>
          {t('修改操作已暂停，可以继续查看')}
          <Button size="sm" variant="ghost" className="h-6 coarse:h-8" onClick={retry}>{t('重试')}</Button>
        </p>
      </section>
    )
  }
  if (!demo) return null
  return (
    <section aria-label={t('运行模式')} className="shrink-0 border-b border-line bg-surface-2">
      <p className="flex h-7 items-center justify-center gap-2 px-4 text-caption text-fg-2">
        <span className="font-medium text-fg">{t('演示模式')}</span>
        <span aria-hidden className="text-fg-3">·</span>
        {t('数据为虚构，只读')}
        {language() === 'zh' && <LanguageSwitch full className="h-6 px-1.5 text-accent coarse:h-7" />}
      </p>
    </section>
  )
}
