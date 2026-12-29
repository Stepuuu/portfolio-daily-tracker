// Over the editor when it was opened from 改规则: saving a text does not change his rule. After the first save it asks once whether the rule is
// to be this one; whoever leaves without that is told that nothing has changed.
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button, toast } from '@/components/ui'
import { useAppMode } from '@/components/shell/useAppMode'
import { MINE_HREF, sentences } from '@/features/myRule/rule'
import { t } from '@/lib/i18n'
import { ChooseDialog } from './ChooseDialog'
import { LINK } from './Reasons'
import { useMyRule } from './useMyRule'

export interface EditMineProps {
  file: string
  /** The hash of the file as it is saved; null while it is being read. */
  saved: string | null
  /** There is something that is not saved. */
  dirty: boolean
}

export function EditMine({ file, saved, dirty }: EditMineProps) {
  const { readOnlyReason } = useAppMode()
  const navigate = useNavigate()
  const { state } = useMyRule()
  const latest = state?.next ?? state?.rule ?? null
  const [asking, setAsking] = useState(false)
  // The text it had when it was opened. Another one is his work here.
  const first = useRef<string | null>(null)
  first.current ??= saved
  const changed = saved !== null && saved !== first.current
  const asked = useRef(false)
  useEffect(() => {
    if (!changed || asked.current) return
    asked.current = true
    setAsking(true)
  }, [changed])
  const chosen = useRef(false)
  const last = useRef<string | null>(null)
  last.current = latest && (changed || dirty) ? latest.sentence : null
  useEffect(() => () => {
    if (last.current && !chosen.current) toast.info(t('你的规则没有变，还是：{sentence}', { sentence: last.current }))
  }, [])
  /** Old and new on his own trades, side by side (Versus); there the rule can be changed as well. */
  const compare = () => navigate(`/trades?view=rule&rule=${encodeURIComponent(file)}#compare`)
  if (!latest) return null
  return (
    <div data-edit-mine="" className="flex flex-wrap items-center gap-x-3 gap-y-1.5 border-b border-line bg-surface-2 px-4 py-2 text-table text-fg-2 -mx-4 md:-mx-6 md:px-6">
      <p className="min-w-0">{sentences(t('你现在的规则：{sentence}', { sentence: latest.sentence }), changed ? t('还没有换成下面这条。') : t('改好保存，会问你要不要换；没换以前不变。'))}</p>
      {changed && <Button size="sm" disabledReason={readOnlyReason} disabled={dirty} onClick={() => setAsking(true)}>{t('换成这条')}</Button>}
      {changed && <Button size="sm" variant="ghost" className={LINK} disabled={dirty} onClick={compare}>{t('和现在的比一比')}</Button>}
      {asking && (
        <ChooseDialog
          rule={file} leftOut={latest.left_out} title={t('从下个交易日起换成这条？')} onCompare={compare} onClose={() => setAsking(false)}
          onChosen={() => { chosen.current = true; navigate(MINE_HREF) }}
        />
      )}
    </div>
  )
}
