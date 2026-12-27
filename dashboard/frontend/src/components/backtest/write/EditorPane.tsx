// The middle of the page: one strategy, as a form or as code. The row over it says which of the two it is and holds its tools; under a form stands
// the sentence the service reads out of it, so that one can check in plain words what was put together.
import { useMemo, useRef, useState } from 'react'
import { Copy, Redo2, Search, Undo2 } from 'lucide-react'
import { Button, IconButton, SegmentedControl, Skeleton, cx, numeric, toast } from '@/components/ui'
import type { Problem } from '@/features/backtest/contract'
import { conditionIds, type RuleForm as Rule } from '@/features/backtest/rules3'
import { t, tc } from '@/lib/i18n'
import { copyText } from '@/components/reports/copyText'
import { CodeEditor } from './CodeEditor'
import { useWrite, type Way } from './drafts'
import type { EditorHandle } from './editorSetup'
import type { Entry } from './reference'
import { RuleForm } from './RuleForm'
import { fieldProblems, type Writer } from './useWriter'
import { savedTime } from './words'

/** What a rule was before: steps back and forward for each strategy, as long as the page of the application lives. */
const steps = new Map<string, { past: Rule[]; future: Rule[]; at: number }>()
const MOST_STEPS = 200
/** Typing in one go is one step. */
const ONE_STEP = 700

export function useRuleSteps(writer: Writer) {
  const [, redraw] = useState(0)
  const { work, setRule } = writer
  const id = work?.id ?? ''
  const mine = () => {
    const found = steps.get(id) ?? { past: [], future: [], at: 0 }
    steps.set(id, found)
    return found
  }
  const change = (next: Rule) => {
    if (!work?.rule) return
    const kept = mine()
    const now = Date.now()
    if (now - kept.at > ONE_STEP || !kept.past.length) kept.past = [...kept.past.slice(-MOST_STEPS), work.rule]
    kept.at = now
    kept.future = []
    setRule(next)
  }
  const go = (from: 'past' | 'future', to: 'past' | 'future') => {
    const kept = mine()
    const next = kept[from].pop()
    if (!next || !work?.rule) return
    kept[to].push(work.rule)
    kept.at = 0
    setRule(next)
    redraw((count) => count + 1)
  }
  return { change, undo: () => go('past', 'future'), redo: () => go('future', 'past'), canUndo: (steps.get(id)?.past.length ?? 0) > 0, canRedo: (steps.get(id)?.future.length ?? 0) > 0 }
}

export interface EditorPaneProps {
  writer: Writer
  entries: Entry[]
  problems: Problem[]
  /** What stopped the last save or run. */
  stopped: Problem | null
  handle: (editor: EditorHandle | null) => void
  editor: EditorHandle | null
  onPlace: (before: string, after: string) => void
  /** The rule is looked at as code. */
  asCode: boolean
  onAsCode: (on: boolean) => void
}

export function EditorPane({ writer, entries, problems, stopped, handle, editor, onPlace, asCode, onAsCode }: EditorPaneProps) {
  const { work, check, read, codeAllowed, codeReason, codeRights, shown, stale, control } = writer
  const { rightsRead, set: remember } = useWrite()
  const [undoable, setUndoable] = useState<[boolean, boolean]>([false, false])
  const rule = useRuleSteps(writer)
  const wrong = useMemo(() => fieldProblems(writer), [writer.problems, writer.read])
  const box = useRef<HTMLDivElement>(null)
  if (writer.openProblem) return <Broken writer={writer} />
  if (!work) return <div role="status" aria-label={t('正在打开策略')} className="p-4"><Skeleton lines={8} h={14} /></div>

  const way: Way = work.kind === 'code' || asCode ? 'code' : 'rule'
  const fromTemplate = work.kind === 'code' && !work.touched && writer.templates.some(({ id, rule: own }) => id === work.template && own !== null)
  const choose = (next: Way) => {
    if (next === way) return
    if (work.kind === 'rule') {
      // A template nobody has changed is the same strategy either way: it is simply opened as code.
      if (next === 'code' && !work.touched && work.template && codeAllowed) writer.toCode()
      else onAsCode(next === 'code')
    } else if (fromTemplate) writer.openTemplate(work.template!, 'rule')
    else toast.info(t('代码不能变回规则。要用规则，请在左边新建一个。'))
  }
  const locked = work.kind === 'rule' || !codeAllowed
  const text = work.kind === 'code' ? work.code : check?.python ?? ''
  const [undo, redo] = way === 'code' ? [() => editor?.undo(), () => editor?.redo()] : [rule.undo, rule.redo]
  const [canUndo, canRedo] = way === 'code' ? undoable : [rule.canUndo, rule.canRedo]
  const missing = read && !read.spec ? read.wrong.size : 0
  // A rule that is filled in and still cannot run has no sentence: what is wrong with it stands in its place.
  const trouble = check && !check.sentence ? problems.find(({ level }) => level === 'error')?.message ?? t('这条规则现在不能运行，原因在“问题”里。') : null
  const days = shown && !stale && work.kind === 'rule' && work.rule && shown.conditions.length === conditionIds(work.rule).length ? shown.conditions : null
  const copy = (words: string) => void copyText(words).then((copied) => (copied ? toast.success(t('已复制')) : toast.warn(t('浏览器不允许复制，请手动选择文字'))))

  return (
    <section aria-label={t('策略的内容')} className="flex h-full min-h-0 min-w-0 flex-1 flex-col bg-surface">
      <div className="flex h-9 shrink-0 items-center gap-1 border-b border-line pl-3 pr-1.5 coarse:h-11">
        <SegmentedControl<Way> size="sm" ariaLabel={t('怎么写')} value={way} onChange={choose} options={[{ value: 'rule', label: tc('way', '规则') }, { value: 'code', label: tc('way', '代码') }]} />
        <span className="flex-1" />
        {!(way === 'code' && locked) && (
          <>
            <IconButton icon={Undo2} size="sm" label={t('撤销')} disabled={!canUndo} onClick={undo} tipSide="bottom" />
            <IconButton icon={Redo2} size="sm" label={t('重做')} disabled={!canRedo} onClick={redo} tipSide="bottom" />
          </>
        )}
        {way === 'code' && text && <IconButton icon={Copy} size="sm" label={t('复制全部代码')} onClick={() => copy(text)} tipSide="bottom" />}
        {way === 'code' && <IconButton icon={Search} size="sm" label={t('查找和替换')} onClick={() => editor?.find()} tipSide="bottom" tipAlign="end" />}
      </div>

      {writer.leftOver && (
        <Strip action={<Button size="sm" disabledReason={writer.readOnlyReason} tipAlign="end" onClick={writer.discard}>{t('丢掉，用存好的')}</Button>}>
          <span className={numeric}>{t('这份内容 {time} 没有存成：{problem}。存好的还是 {saved} 那一版。', { time: savedTime(writer.leftOver.saved_at), problem: writer.leftOver.problem.message.replace(/[。.]$/, ''), saved: work.base ? savedTime(work.base.updated_at) : '' })}</span>
        </Strip>
      )}
      {way === 'code' && codeAllowed && work.kind === 'rule' && (
        <Strip action={<Button size="sm" disabledReason={check?.python ? undefined : t('先把规则填好')} tipAlign="end" onClick={() => { onAsCode(false); writer.toCode() }}>{t('转成代码')}</Button>}>
          {t('这是同样的规则写成的代码，只能看。转成代码后可以随便改，原来的规则会留着。')}
        </Strip>
      )}
      {way === 'code' && codeAllowed && work.kind === 'code' && codeRights && !rightsRead && (
        <Strip action={<Button size="sm" onClick={() => remember({ rightsRead: true })}>{t('知道了')}</Button>}>{codeRights}</Strip>
      )}
      {way === 'code' && !codeAllowed && (
        <Strip action={<Button size="sm" onClick={() => copy(SWITCH)}>{t('复制设置')}</Button>}>{codeReason ?? t('这台机器上没有开自己写的代码，现在只能看。')}</Strip>
      )}

      {way === 'code' ? (
        text || work.kind === 'code' ? (
          <CodeEditor
            id={work.kind === 'code' ? work.id : `${work.id}|rule`} code={text} readOnly={locked} label={t('{name} 的代码', { name: work.name })} className="flex-1" entries={entries} problems={work.kind === 'code' ? problems : NONE}
            stopped={work.kind === 'code' ? stopped : null} onReady={handle} onChange={(code) => writer.edit({ code })} onRun={control.run} onPlace={onPlace} onHistory={(back, forward) => setUndoable((old) => (old[0] === back && old[1] === forward ? old : [back, forward]))}
          />
        ) : <p className="p-4 text-table text-fg-2">{t('填好规则以后，这里会显示同样意思的代码。')}</p>
      ) : (
        <div
          ref={box} className="flex min-h-0 flex-1 flex-col"
          onKeyDown={(event) => {
            if (!(event.metaKey || event.ctrlKey) || event.key.toLowerCase() !== 'z' || event.nativeEvent.isComposing) return
            event.preventDefault()
            if (event.shiftKey) rule.redo()
            else rule.undo()
          }}
        >
          <div className="min-h-0 flex-1 overflow-y-auto [overscroll-behavior:contain]">
            {work.rule && <RuleForm key={work.id} rule={work.rule} onChange={rule.change} table={writer.table} wrong={read?.wrong ?? NO_WRONG} problems={wrong} days={days} onEnter={control.run} />}
          </div>
          <p aria-live="polite" data-sentence="" className={cx('max-h-[6.25rem] shrink-0 overflow-y-auto border-t border-line px-4 py-2 text-table', missing || trouble ? 'text-warn' : 'text-fg-2')}>
            {missing ? t('还有 {count} 处要填，填好就能试跑。', { count: missing }) : trouble ?? check?.sentence ?? t('正在读这条规则…')}
          </p>
        </div>
      )}
    </section>
  )
}

/** What switches own code on, for the start file of the service. */
const SWITCH = 'TRACKER_ALLOW_CUSTOM_STRATEGIES=1'
const NONE: Problem[] = []
const NO_WRONG = new Map<string, string>()

/** One plain sentence over the text, and what one can do about it. */
function Strip({ children, action }: { children: React.ReactNode; action: React.ReactNode }) {
  return <div role="note" className="flex shrink-0 items-center gap-3 border-b border-line bg-surface-2 py-1.5 pl-4 pr-2 text-table text-fg-2"><p className="min-w-0 flex-1">{children}</p><span className="shrink-0">{action}</span></div>
}

/** The file could not be read: it may have been deleted in another tab. */
function Broken({ writer }: { writer: Writer }) {
  const { openProblem, retryOpen, open, own } = writer
  return (
    <div className="flex h-full flex-1 flex-col items-center justify-center gap-3 px-4 text-center">
      <p className="text-body font-medium text-fg">{openProblem?.status === 404 ? t('这个策略已经不在了') : t('读不到这个策略')}</p>
      <p className="text-table text-fg-3">{openProblem?.status === 404 ? t('可能在别处删除了。它做过的回测还在“记录”里。') : openProblem?.message}</p>
      {openProblem?.status !== 404 ? <Button onClick={retryOpen}>{t('重试')}</Button> : own[0] && <Button onClick={() => open(own[0].id)}>{t('打开「{name}」', { name: own[0].name })}</Button>}
    </div>
  )
}
