// 设置 › 关于与帮助: version and mode, the theme (a preference of this browser), the setup wizard again, the
// keyboard shortcuts, how the app works in a few sentences (the old 帮助 page, rewritten for the ledger-based
// app) and links to the documentation in the repository.
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ExternalLink, RotateCcw } from 'lucide-react'
import { Field, Panel, SegmentedControl, buttonClass, cx, focusRing } from '@/components/ui'
import { SHORTCUTS } from '@/components/shell/ShortcutsDialog'
import { useAppMode } from '@/components/shell/useAppMode'
import { readThemePreference, setThemePreference, type ThemePreference } from '@/lib/theme'
import { ABOUT_TIPS, ASSISTANT_KEYS, CREDITS, DOC_LINKS, MODE_LABEL } from '@/features/settings/about'
import { readLanguagePreference, t, tc, type LanguagePreference } from '@/lib/i18n'
import { changeLanguage } from '@/components/shell/LanguageSwitch'

function Keys({ rows }: { rows: [string, string][] }) {
  return (
    <dl className="grid grid-cols-[7rem_minmax(0,1fr)] gap-x-4 gap-y-2 text-body">
      {rows.map(([keys, action]) => (
        <div key={keys} className="contents">
          <dt><kbd className="rounded border border-line bg-surface-2 px-1.5 py-0.5 font-sans text-table text-fg">{keys}</kbd></dt>
          <dd className="text-fg-2">{action}</dd>
        </div>
      ))}
    </dl>
  )
}

export function AboutSection() {
  const { mode, status, lab } = useAppMode()
  const [spoken, setSpoken] = useState<LanguagePreference>(() => readLanguagePreference())
  const [theme, setTheme] = useState<ThemePreference>(() => readThemePreference())
  return (
    <>
      <Panel title={t('关于')}>
        <dl className="grid grid-cols-[max-content_1fr] gap-x-6 gap-y-2 text-body">
          <dt className="text-fg-3">{tc('app', '版本')}</dt>
          <dd className="tabular-nums text-fg">{status?.version ?? t('不可用')}</dd>
          <dt className="text-fg-3">{t('运行模式')}</dt>
          <dd className="text-fg">{mode ? MODE_LABEL[mode] : t('不可用')}</dd>
        </dl>
      </Panel>
      <Panel title={t('外观')} description={t('只保存在这个浏览器里。')}>
        <div className="flex flex-col gap-4">
          <Field label={t('语言')} hint={t('切换后页面会重新载入一次。')}>
            <SegmentedControl
              value={spoken}
              onChange={(next) => changeLanguage(next) && setSpoken(next)}
              options={[
                { value: 'browser', label: t('跟随浏览器') },
                { value: 'zh', label: <span lang="zh-CN">中文</span> }, // zh-ok: the language's own name
                { value: 'en', label: 'English' },
              ]}
            />
          </Field>
          <Field label={t('主题')}>
            <SegmentedControl
              value={theme}
              onChange={(next) => {
                setTheme(next)
                setThemePreference(next)
              }}
              options={[
                { value: 'system', label: t('跟随系统') },
                { value: 'light', label: t('浅色') },
                { value: 'dark', label: t('深色') },
              ]}
            />
          </Field>
        </div>
      </Panel>
      <Panel title={t('设置向导')} description={t('重新检查账户、费率、行情、提醒和模型；已经保存的内容不会丢失。')}>
        <Link to="/setup" className={buttonClass()}>
          <RotateCcw size={16} aria-hidden />
          {t('重新运行设置向导')}
        </Link>
      </Panel>
      <Panel title={t('快捷键')}>
        <div className="flex flex-col gap-4">
          <Keys rows={SHORTCUTS.filter(([keys]) => keys !== 'N' || !lab)} />
          <div className="flex flex-col gap-2 border-t border-line pt-4">
            <h3 className="text-table font-medium text-fg-2">{t('助手')}</h3>
            <Keys rows={ASSISTANT_KEYS} />
          </div>
        </div>
      </Panel>
      <Panel title={t('使用说明')}>
        <ul className="flex list-disc flex-col gap-2 pl-5 text-body text-fg-2 marker:text-fg-3">
          {ABOUT_TIPS.map((tip) => <li key={tip}>{tip}</li>)}
        </ul>
      </Panel>
      <Panel title={t('文档')} description={t('在项目仓库中打开（新标签页）。')}><Links items={DOC_LINKS} /></Panel>
      <Panel title={t('用到的开源作品')}><Links items={CREDITS} /></Panel>
    </>
  )
}

function Links({ items }: { items: typeof DOC_LINKS }) {
  return (
    <ul className="flex flex-col gap-2">
      {items.map((item) => (
        <li key={item.href}>
          <a
            href={item.href}
            target="_blank"
            rel="noopener noreferrer"
            className={cx('inline-flex items-center gap-1 rounded-sm text-body text-accent underline-offset-4 hover:underline', focusRing)}
          >
            {item.label}
            <ExternalLink size={14} aria-hidden />
          </a>
          <span className="ml-2 text-table text-fg-3">{item.description}</span>
        </li>
      ))}
    </ul>
  )
}

export default AboutSection
