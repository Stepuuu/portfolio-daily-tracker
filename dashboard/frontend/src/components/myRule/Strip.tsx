// The strip under the toolbar of 按规则对账: his own rule, since when and over what, and how it is chosen, changed and stopped.
import { useState } from 'react'
import { ChevronRight } from 'lucide-react'
import { Button, cx, focusRing, numeric, touchArea } from '@/components/ui'
import { useAppMode } from '@/components/shell/useAppMode'
import {
  MINE, blockRequests, checkedText, mineText, startsWords, stoppedText, stripKind, unwatchedLines, versionText, writings,
} from '@/features/myRule/rule'
import { beijingToday } from '@/lib/days'
import { t, tc } from '@/lib/i18n'
import type { MyRuleState } from '@/services/myRule'
import type { ListedRule } from '@/services/ruleCheck'
import { ChooseDialog, StopDialog } from './ChooseDialog'
import { Quiet } from './TodayBlock'
import { EditButton } from './useEdit'
import { useMyRule } from './useMyRule'

export interface StripProps {
  /** The rule that is looked at. */
  selected: ListedRule | undefined
  rules: ListedRule[]
  onRule: (rule: string) => void
}

export function Strip({ selected, rules, onRule }: StripProps) {
  const { readOnlyReason } = useAppMode()
  const { state, failed } = useMyRule()
  const [dialog, setDialog] = useState<'choose' | 'out' | 'stop' | null>(null)
  const [open, setOpen] = useState(false)
  if (failed) return <p className="text-table text-warn">{t('我的规则暂时读不到。')}</p>
  const kind = state && stripKind(state, selected)
  if (!state || !selected || !kind || (selected.reason !== null && kind !== 'mine' && kind !== 'stopped')) return null
  const today = beijingToday()
  const latest = state.next ?? state.rule
  const button = (text: string, onClick: () => void) => <Button size="sm" disabledReason={readOnlyReason} onClick={onClick}>{text}</Button>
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
        {kind === 'change' && <><p>{t('这不是你现在的规则。')}</p><Button size="sm" onClick={() => onRule(MINE)}>{t('看我的规则')}</Button>{button(t('换成这条'), () => setDialog('choose'))}</>}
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
              <EditButton />
              {button(t('不归它管的'), () => setDialog('out'))}
              {button(tc('rule', '停用'), () => setDialog('stop'))}
              {checkedText(state, today) && <span className="text-fg-3">{checkedText(state, today)}</span>}
            </div>
          )}
          {history.length > 1 && <History state={state} today={today} rules={rules} onRule={onRule} />}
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

function History({ state, today, rules, onRule }: Pick<StripProps, 'rules' | 'onRule'> & { state: MyRuleState; today: string }) {
  const lines = writings(state.versions)
  return (
    <ul className="flex flex-col gap-1">
      {lines.map((version, place) => {
        const saved = rules.find((item) => item.id !== MINE && !item.reason && item.sentence === version.sentence)
        return (
          <li key={version.id}>
            {versionText(version, lines[place + 1], today)}
            {saved && !version.stopped && version.sentence !== state.rule?.sentence && (
              <Button size="sm" variant="ghost" onClick={() => onRule(saved.id)}>{t('对比这个版本')}</Button>
            )}
          </li>
        )
      })}
    </ul>
  )
}
