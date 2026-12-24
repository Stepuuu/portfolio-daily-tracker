// The language: a button that names the other one in its own words (the header, 更多 on a phone, the demo's line), and
// two lines under the header, for a page that has no English yet and for somebody who has read the app in Chinese so far.
import { useState } from 'react'
import { X } from 'lucide-react'
import { Button, IconButton } from '@/components/ui'
import { dismissLanguageNote, language, languageNoteShown, saveLanguagePreference, t, type LanguagePreference } from '@/lib/i18n'
import { writing } from './PageBoundary'

/** Saves the choice and opens the page again in it. Text being written would be lost, so the person is asked first. */
export function changeLanguage(preference: LanguagePreference): boolean {
  if (writing() && !window.confirm(t('切换语言会重新载入页面，正在填写的内容会丢失。继续吗？'))) return false
  if (!saveLanguagePreference(preference)) return false
  window.location.reload()
  return true
}

export function LanguageSwitch({ full = false, className }: { /** The language's whole name, where there is room. */ full?: boolean; className?: string }) {
  const english = language() === 'en'
  const name = english ? '中文' : full ? 'English' : 'EN' // zh-ok: the language's own name
  const says = english ? '切换到中文' : 'Switch to English' // zh-ok: read by somebody who reads Chinese
  return (
    <Button size="sm" variant="ghost" lang={english ? 'zh-CN' : 'en'} aria-label={says} title={says} className={className} onClick={() => changeLanguage(english ? 'zh' : 'en')}>
      {name}
    </Button>
  )
}

const LINE = 'flex min-h-7 flex-wrap items-center justify-center gap-x-2 border-b border-line bg-surface-2 px-4 text-caption text-fg-2'

/** English pages only: the open page, or what the words name, is not translated yet. */
export function ChineseOnlyNote({ children = 'This page is in Chinese only for now.' }: { children?: string }) {
  return <p lang="en" className={LINE}>{children}</p>
}

/** Chinese pages only, once: the browser asks for English, and the app has it now (index.html decides who is told). */
export function EnglishNote() {
  const [shown, setShown] = useState(() => language() === 'zh' && languageNoteShown())
  if (!shown) return null
  return (
    <section lang="en" aria-label="Language" className={LINE}>
      <span>The interface is now available in English.</span>
      <Button size="sm" variant="ghost" className="h-6 coarse:h-8" onClick={() => changeLanguage('en')}>Switch to English</Button>
      <IconButton
        icon={X}
        size="sm"
        label="Keep Chinese"
        onClick={() => {
          dismissLanguageNote()
          setShown(false)
        }}
      />
    </section>
  )
}
