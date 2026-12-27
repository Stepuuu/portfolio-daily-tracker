// The strip under the toolbar of 按规则对账: his own rule, since when and over what, and how it is chosen, changed and stopped.
import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { ChevronRight } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { Button, cx, focusRing, numeric, toast, touchArea } from '@/components/ui'
import { useAppMode } from '@/components/shell/useAppMode'
import {
  MINE, blockRequests, checkedText, fileToEdit, mineText, startsWords, stoppedText, stripKind, unwatchedLines, versionText, writings,
} from '@/features/myRule/rule'
import type { RuleSpec } from '@/features/backtest/contract'
import { beijingToday } from '@/lib/days'
import { t, tc } from '@/lib/i18n'
import { getApiErrorMessage } from '@/services/api'
import { LIBRARY_KEY, createStrategy, fetchLibrary } from '@/services/backtest'
import type { MyRuleState, Version } from '@/services/myRule'
import { RULES_KEY, type ListedRule } from '@/services/ruleCheck'
import { ChooseDialog, StopDialog } from './ChooseDialog'
import { Quiet } from './TodayBlock'
import { useMyRule } from './useMyRule'

export interface StripProps {
  /** The rule that is looked at. */
  selected: ListedRule | undefined
  rules: ListedRule[]
  onRule: (rule: string) => void
  /** The file that is open in the editor now: the rule to look at when he comes back. */
  onEdited: (rule: string) => void
}

export function Strip({ selected, rules, onRule, onEdited }: StripProps) {
  const { readOnlyReason } = useAppMode()
  const { state, failed } = useMyRule()
  const [dialog, setDialog] = useState<'choose' | 'out' | 'stop' | null>(null)
  const [open, setOpen] = useState(false)
  const { edit, busy } = useEdit(rules, onEdited)
  if (failed) return <p className="text-table text-warn">{t('我的规则暂时读不到。')}</p>
  const kind = state && stripKind(state, selected)
  if (!state || !selected || !kind || (selected.reason !== null && kind !== 'mine' && kind !== 'stopped')) return null
  const today = beijingToday()
  const latest = state.next ?? state.rule
  const button = (text: string, onClick: () => void, more: { loading?: boolean } = {}) => <Button size="sm" disabledReason={readOnlyReason} onClick={onClick} {...more}>{text}</Button>
  const { rest } = blockRequests(state, today)
  const closed = [...state.quiet.filter((request) => !rest.includes(request)), ...rest]
  const history = writings(state.versions)
  const more = (kind === 'mine' || (kind === 'stopped' && history.length > 1)) && (
    <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className={cx('flex items-center gap-1 rounded-sm text-fg-3 hover:text-accent', touchArea, focusRing)}>
      <ChevronRight size={14} aria-hidden className={cx('-ml-1 shrink-0 transition-transform duration-[120ms]', open && 'rotate-90')} />{kind === 'mine' ? t('管理') : t('看以前的写法')}
    </button>
  )
  return (
    <div data-my-rule-strip={kind} className={cx('flex min-w-0 flex-col gap-1.5 text-table text-fg-2', numeric)}>
      <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1.5">
        {kind === 'offer' && <><p>{t('定一条自己的规则，以后每天收盘后替你看着：规则要求卖、你还拿着的，会告诉你。')}</p>{button(t('定为我的规则'), () => setDialog('choose'))}</>}
        {kind === 'change' && <><p>{t('这不是你现在的规则。')}</p>{button(t('换成这条'), () => setDialog('choose'))}</>}
        {kind === 'chosen' && (
          <>
            <p>{state.next ? t('这条就是你的规则，{starts}。', { starts: startsWords(state.next.starts, today) }) : t('这条就是你现在的规则。')}</p>
            {rules.some(({ id }) => id === MINE) && <Button size="sm" onClick={() => onRule(MINE)}>{t('看我的规则')}</Button>}
          </>
        )}
        {kind === 'mine' && <p>{mineText(state, today)}</p>}
        {kind === 'stopped' && <><p>{stoppedText(state, today)}</p><p>{t('要再定一条，先在上面选。')}</p></>}
        {more}
      </div>
      {more && open && (
        <div data-manage="" className="flex min-w-0 flex-col gap-2 border-l-2 border-line py-0.5 pl-3">
          {kind === 'mine' && (
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
              {button(t('改规则'), () => void edit(latest!), { loading: busy })}
              {button(t('不归它管的'), () => setDialog('out'))}
              {button(tc('rule', '停用'), () => setDialog('stop'))}
              {checkedText(state, today) && <span className="text-fg-3">{checkedText(state, today)}</span>}
            </div>
          )}
          {history.length > 1 && <History state={state} today={today} />}
        </div>
      )}
      {kind === 'mine' && unwatchedLines(state.unwatched).map((line) => <p key={line} className="text-warn">{line}</p>)}
      {kind === 'mine' && closed.length > 0 && <Quiet requests={closed} today={today} />}
      {dialog === 'choose' && <ChooseDialog rule={selected.id} leftOut={latest?.left_out} onChosen={() => onRule(MINE)} onClose={() => setDialog(null)} />}
      {dialog === 'out' && <ChooseDialog rule={MINE} leftOut={latest?.left_out} onClose={() => setDialog(null)} />}
      {dialog === 'stop' && <StopDialog state={state} onClose={() => setDialog(null)} />}
    </div>
  )
}

function History({ state, today }: { state: MyRuleState; today: string }) {
  const lines = writings(state.versions)
  return <ul className="flex flex-col gap-1">{lines.map((version, place) => <li key={version.id}>{versionText(version, lines[place + 1], today)}</li>)}</ul>
}

/** The address of the editor; `for`: what is saved there is offered as his rule (components/myRule/EditMine). */
const editorOf = (file: string) => `/backtest/write?file=${encodeURIComponent(file)}&for=${MINE}`

/** Which copy was made of which version: another click on 改规则 opens the same one. */
const COPIES = 'pdt.myRule.copies'
function copies(): Record<string, string> {
  try {
    return (JSON.parse(localStorage.getItem(COPIES) ?? '{}') ?? {}) as Record<string, string>
  } catch {
    return {}
  }
}
function keepCopy(version: number, file: string) {
  try {
    localStorage.setItem(COPIES, JSON.stringify({ [version]: file }))
  } catch {
    // Without storage a later click makes one more copy.
  }
}

/** 改规则: the editor with the rule filled in, from the file it came from; without one a copy is put into his library first. */
function useEdit(rules: ListedRule[], onEdited: (rule: string) => void) {
  const client = useQueryClient()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const open = (file: string) => {
    onEdited(file)
    navigate(editorOf(file))
  }
  const edit = async (version: Version) => {
    const { id, source, sentence, name } = version
    const file = fileToEdit(version, rules, copies()[id] ?? null)
    if (file) return open(file)
    setBusy(true)
    try {
      const rule = (version.rule as RuleSpec | null | undefined) ?? (source?.startsWith('template:')
        ? (await fetchLibrary()).templates?.find((item) => `template:${item.id}` === source)?.rule : null)
      if (!rule) {
        toast.warn(t('这条规则的原文已经不在你的文件里，没法直接打开。在编辑器里照着写一条就好：{sentence}', { sentence }))
        return navigate('/backtest/write')
      }
      const copy = await createStrategy({ kind: 'rule', rule: { ...rule, name }, name })
      keepCopy(id, copy.id)
      // The list of this page as well, before he leaves it: it would not know the copy when he comes back, and take 我的规则 instead.
      await Promise.all([LIBRARY_KEY, RULES_KEY].map((queryKey) => client.invalidateQueries({ queryKey })))
      open(copy.id)
    } catch (exc) {
      toast.warn(t('打不开编辑器：{message}', { message: getApiErrorMessage(exc) }))
    } finally {
      setBusy(false)
    }
  }
  return { edit, busy }
}
