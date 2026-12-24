import { useState } from 'react'
import { Button, InlineAlert } from '@/components/ui'
import { dismissRenameNote, renameNoteShown } from '@/features/performance/renamed'
import { t } from '@/lib/i18n'

/** Said once, to people who knew the page under its old name. */
export function RenamedNote() {
  const [shown, setShown] = useState(() => renameNoteShown())
  if (!shown) return null
  const dismiss = () => {
    dismissRenameNote()
    setShown(false)
  }
  const button = <Button size="sm" variant="ghost" onClick={dismiss}>{t('知道了')}</Button>
  return <InlineAlert action={button}>{t('组合走势已改名为收益与回撤，移到「今日」下。')}</InlineAlert>
}
