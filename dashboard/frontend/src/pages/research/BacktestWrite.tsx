// 研究 › 回测 › 写策略 (/backtest/write): the strategies one has on the left, one of them as a form or as code in the middle, what it earned on the right,
// and under the text what is wrong, what it logged and what one can use. The page fills the window; each part scrolls by itself.
//   ?file=custom:s_…   opens a strategy        &line=12   at a line
//   ?template=sma      begins with a template
//   &for=mine          opened from 改规则: after saving it asks whether that is to be his rule
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { SegmentedControl, Skeleton, cx } from '@/components/ui'
import { useLatest } from '@/components/ui/hooks'
import { BacktestFrame } from '@/components/backtest/shared/BacktestFrame'
import { Unreachable } from '@/components/backtest/shared/PageStates'
import { isWorking } from '@/components/backtest/shared/RunState'
import { useSpace } from '@/components/backtest/shared/space'
import { BottomPanel } from '@/components/backtest/write/BottomPanel'
import { formIn } from '@/components/backtest/write/codeText'
import { ConflictDialog, VersionsDialog } from '@/components/backtest/write/Comparison'
import { isNew, runsOf, useWrite, type PanelId } from '@/components/backtest/write/drafts'
import type { EditorHandle } from '@/components/backtest/write/editorSetup'
import { EditorPane } from '@/components/backtest/write/EditorPane'
import { LibraryList } from '@/components/backtest/write/LibraryList'
import { reference } from '@/components/backtest/write/reference'
import { ResultPane } from '@/components/backtest/write/ResultPane'
import { Split } from '@/components/backtest/write/Split'
import { useWriter, type Writer } from '@/components/backtest/write/useWriter'
import { WriteBar } from '@/components/backtest/write/WriteBar'
import { EditMine } from '@/components/myRule/EditMine'
import { codeOf } from '@/features/backtest/bars3'
import { MINE } from '@/features/myRule/rule'
import type { Problem, RunSnapshot3 } from '@/features/backtest/contract'
import { formFromRun, periodText } from '@/features/backtest/form3'
import { conditionOn, placeKey } from '@/features/backtest/rules3'
import { runPageKey } from '@/services/backtest'
import { t, tc } from '@/lib/i18n'

export default function BacktestWrite() {
  const [address, setAddress] = useSearchParams()
  const mine = address.get('for') === MINE ? address.get('file') : null
  const onOpen = useCallback((id: string | null) => {
    const work = id ? useWrite.getState().works[id] : null
    // A template nobody has touched is not kept, so its address is the template's.
    const next = !id ? {} : work && isNew(work) && !work.touched && work.template ? { template: work.template } : id === mine ? { file: id, for: MINE } : { file: id }
    setAddress(next as Record<string, string>, { replace: true })
  }, [setAddress, mine])
  const writer = useWriter({ file: address.get('file'), template: address.get('template') }, onOpen)
  const { work, run, control } = writer
  const working = control.starting || isWorking(run)
  const [versions, setVersions] = useState(false)
  useEffect(() => { if (work && isNew(work) && work.touched && !address.get('file')) onOpen(work.id) }, [work?.id, work?.touched])

  const keys = useLatest((event: KeyboardEvent) => {
    if (!(event.metaKey || event.ctrlKey) || event.altKey || event.isComposing) return
    const save = event.key.toLowerCase() === 's' && !event.shiftKey
    if (!save && event.key !== 'Enter') return
    // The editor has its own ⌘↵; a dialog has its own Enter.
    if (event.defaultPrevented || versions || writer.conflict) return save ? event.preventDefault() : undefined
    event.preventDefault()
    if (save) writer.saveAndTry()
    else control.run()
  })
  useEffect(() => {
    const listen = (event: KeyboardEvent) => keys.current(event)
    document.addEventListener('keydown', listen)
    return () => document.removeEventListener('keydown', listen)
  }, [keys])

  const openVersions = (id?: string) => {
    if (id && id !== work?.id) writer.open(id)
    setVersions(true)
  }
  if (writer.libraryProblem) {
    return <BacktestFrame place="write"><h1 className="sr-only">{t('写策略')}</h1><Unreachable what={t('读不到策略')} error={writer.libraryProblem} onRetry={writer.retryLibrary} /></BacktestFrame>
  }
  const list = (close?: () => void) => <Strategies writer={writer} onDone={close} onVersions={openVersions} />
  return (
    <BacktestFrame place="write" className="gap-0 pt-0" bar={<Bar writer={writer} working={working} list={list} onVersions={() => openVersions()} />}>
      {mine && <EditMine key={mine} file={mine} saved={work?.id === mine ? work.base?.sha256 ?? null : null} dirty={work?.id === mine && writer.dirty} />}
      <Workspace writer={writer} working={working} list={list} line={address.get('line')} />
      <VersionsDialog writer={writer} open={versions} onClose={() => setVersions(false)} />
      <ConflictDialog writer={writer} />
    </BacktestFrame>
  )
}

function Bar({ writer, working, list, onVersions }: { writer: Writer; working: boolean; list: (close?: () => void) => React.ReactNode; onVersions: () => void }) {
  return <WriteBar writer={writer} working={working} library={useSpace() === 'wide' ? null : list} onVersions={onVersions} />
}

function Strategies({ writer, onDone, onVersions }: { writer: Writer; onDone?: () => void; onVersions: (id: string) => void }) {
  const client = useQueryClient()
  const runs = useWrite((state) => state.runs)
  const lastOf = (id: string) => {
    // The figure belongs to the text that was run: once something is changed it is that of another strategy.
    const good = writer.asRun(id) ? runsOf(runs, id).good : null
    const result = good ? client.getQueryData<RunSnapshot3>(runPageKey(good))?.result : null
    const gain = result?.core.strategy.total_return ?? null
    return result && gain !== null ? { stock: result.facts.name ?? codeOf(result.facts.ticker), period: periodText(formFromRun(result)), total_return: gain } : null
  }
  if (!writer.library) return <div role="status" aria-label={t('正在读取策略')} className="p-4"><Skeleton lines={7} h={16} /></div>
  return <LibraryList writer={writer} lastOf={lastOf} onDone={onDone} onVersions={onVersions} />
}

const LEAST = 420
const FOLDED = 36

/** The height left under the bar, so that the page itself does not scroll. */
function useRoom() {
  const box = useRef<HTMLDivElement>(null)
  const [size, setSize] = useState({ height: 0, width: 0 })
  useEffect(() => {
    const [element, main] = [box.current, document.getElementById('main')]
    if (!element || !main) return
    const read = () => {
      const above = element.getBoundingClientRect().top - main.getBoundingClientRect().top + main.scrollTop
      setSize({ height: Math.max(LEAST, main.clientHeight - above), width: element.clientWidth })
    }
    read()
    const observer = new ResizeObserver(read)
    observer.observe(main)
    observer.observe(element)
    // Something over the workspace that comes later moves it down: then what holds both grows.
    if (element.parentElement) observer.observe(element.parentElement)
    return () => observer.disconnect()
  }, [])
  return { box, ...size }
}

type Side = 'text' | 'result' | 'more'

function Workspace({ writer, working, list, line }: { writer: Writer; working: boolean; list: () => React.ReactNode; line: string | null }) {
  const space = useSpace()
  const { box, height, width } = useRoom()
  const { panel: chosen, folded, split, panelHeight, set } = useWrite()
  const { work, run, shown, control } = writer
  const panel: PanelId = chosen ?? (work?.kind === 'code' || !shown ? 'help' : 'trades')
  const [editor, setEditor] = useState<EditorHandle | null>(null)
  const [place, setPlace] = useState<{ before: string; after: string } | null>(null)
  const [selected, setSelected] = useState<number | null>(null)
  const [asCode, setAsCode] = useState(false)
  const [side, setSide] = useState<Side>('text')
  const taken = useRef(0)
  const narrow = space === 'phone' || space === 'slim'

  useEffect(() => { setSelected(null) }, [shown?.run_id])
  useEffect(() => { setAsCode(false); setPlace(null); setSide('text') }, [work?.id.replace(/^new:.*/, 'new'), work?.template])

  const code = work?.kind === 'code' ? work.code : null
  const form = code === null ? 'rule' : formIn(code)
  const indicators = writer.library?.indicators
  const entries = useMemo(() => reference(indicators ?? [], form === 'rule' ? 'function' : form), [indicators, form])
  const stopped = writer.refused ?? writer.runProblem

  // A text that is no strategy at all: pasted from elsewhere, or a sentence.
  const foreign = code !== null && writer.problems.some(({ kind, level }) => level === 'error' && (kind === 'load' || kind === 'import'))
  // After a failure the reason is in view; the next good run puts back what was open. The run of an earlier text that ends meanwhile does not.
  const before = useRef<{ panel: PanelId | null; folded: boolean } | null>(null)
  useEffect(() => {
    if (stopped) {
      if (narrow) setSide('more')
      before.current ??= { panel: chosen, folded }
      set({ panel: 'problems', folded: false })
    } else if (before.current && writer.live && !foreign) {
      if (useWrite.getState().panel === 'problems') set(before.current)
      before.current = null
    }
  }, [stopped, writer.live])
  // What to do with such a text is told at once, without a click.
  useEffect(() => {
    if (foreign) {
      before.current ??= { panel: chosen, folded }
      set({ panel: 'problems', folded: false })
    } else if (before.current && !stopped) {
      if (useWrite.getState().panel === 'problems') set(before.current)
      before.current = null
    }
  }, [foreign])
  // On a phone what one asked for comes to the front.
  useEffect(() => { if (narrow && writer.asked) setSide('result') }, [writer.asked])

  const goToLine = useCallback((to: number, column: number | null = null) => {
    setSide('text')
    window.setTimeout(() => editor?.goTo(to, column), 0)
  }, [editor])
  const goTo = (problem: Problem) => {
    if (code !== null) return problem.line !== null && goToLine(problem.line, problem.column)
    setSide('text')
    setAsCode(false)
    const at = problem.path && writer.read?.places.get(problem.path)
    window.setTimeout(() => { if (at) document.querySelector<HTMLElement>(`[data-field="${placeKey(at)}"]`)?.focus() }, 0)
  }
  const asked = useRef(line)
  useEffect(() => {
    if (!editor || !asked.current || !work) return
    const number = parseInt(asked.current, 10)
    asked.current = null
    if (number > 0) editor.goTo(number)
  }, [editor, work?.id])

  const failed = run.phase === 'failed' ? run.snapshot : null
  const logs = failed ? failed.logs : shown?.logs ?? []
  const panelProps = {
    panel, folded, problems: writer.problems, stopped, logs, dropped: (failed ?? shown)?.logs_dropped ?? 0, result: shown, selected, form, indicators: indicators ?? [], place,
    onPanel: (id: PanelId) => { before.current = null; set({ panel: id }) }, onFold: (on: boolean) => set({ folded: on }), onSelect: (no: number | null) => { setSelected(no); if (narrow && no !== null) setSide('result') },
    onProblem: goTo, onLine: code !== null ? goToLine : null,
    onInsert: code !== null && writer.codeAllowed ? (text: string, lines: boolean) => { setSide('text'); window.setTimeout(() => editor?.insert(text, lines), 0) } : null,
    onCondition: (id: Parameters<typeof conditionOn>[1]) => {
      if (!work?.rule) return
      setSide('text')
      writer.setRule({ ...work.rule, start: 'when', entry: { ...work.rule.entry, items: [...work.rule.entry.items, conditionOn(writer.table, id)] } })
    },
  } as const
  const pane = (
    <EditorPane writer={writer} entries={entries} problems={writer.problems} stopped={stopped} handle={setEditor} editor={editor} asCode={asCode} onAsCode={setAsCode} onPlace={(a, b) => setPlace({ before: a, after: b })} />
  )
  const result = (
    <ResultPane
      writer={writer} working={working} phone={narrow && width < 560} selected={selected} onSelect={setSelected} onLine={goToLine}
      onChecks={() => { set({ panel: 'checks', folded: false }); setSide('more') }} onProblems={() => { set({ panel: 'problems', folded: false }); setSide('more') }}
    />
  )
  const bleed = '-mx-4 -mb-4 md:-mx-6 md:-mb-6'

  if (narrow) {
    const wrong = writer.problems.filter(({ level }) => level === 'error').length + (stopped ? 1 : 0)
    return (
      <div ref={box} style={{ height: height || undefined }} className={cx('flex min-w-0 flex-col bg-surface', bleed)}>
        <div className="flex h-11 shrink-0 items-center border-b border-line px-4">
          <SegmentedControl<Side>
            size="sm" ariaLabel={t('看哪一部分')} value={side} onChange={setSide} className="w-full [&>*]:flex-1"
            options={[{ value: 'text', label: tc('part', '写') }, { value: 'result', label: tc('part', '结果') }, { value: 'more', label: wrong ? t('问题 {count}', { count: wrong }) : t('日志和说明') }]}
          />
        </div>
        {/* The text stays in place while another part is looked at, with its cursor and its steps back. */}
        <div className={cx('min-h-0 flex-1', side !== 'text' && 'hidden')}>{pane}</div>
        {side === 'result' && <div className="min-h-0 flex-1 overflow-y-auto [overscroll-behavior:contain]">{result}</div>}
        {side === 'more' && <div className="min-h-0 flex-1"><BottomPanel {...panelProps} whole /></div>}
      </div>
    )
  }

  const listWidth = space === 'wide' ? 208 : 0
  const left = listWidth + Math.max(320, Math.min((width - listWidth) * split, width - listWidth - 380))
  const under = folded ? FOLDED : Math.min(panelHeight, height - 220)
  return (
    <div ref={box} style={{ height: height || undefined }} className={cx('flex min-w-0 bg-surface', bleed)}>
      {width > 0 && (
        <>
          <div style={{ width: left }} className="flex min-h-0 shrink-0 flex-col">
            <div className="flex min-h-0 flex-1">
              {listWidth > 0 && <aside style={{ width: listWidth }} className="shrink-0 overflow-y-auto border-r border-line bg-surface [overscroll-behavior:contain]">{list()}</aside>}
              {pane}
            </div>
            {folded ? <div className="h-px shrink-0 bg-line" /> : (
              <Split
                label={t('下面的面板有多高')} value={(under / Math.max(height, 1)) * 100} onTake={() => { taken.current = under }} onReset={() => set({ panelHeight: 220 })}
                onMove={(by) => set({ panelHeight: Math.max(120, Math.min(height - 220, taken.current - by)) })}
              />
            )}
            <div style={{ height: under }} className="shrink-0"><BottomPanel {...panelProps} /></div>
          </div>
          <Split
            upright label={t('编辑器和结果各占多宽')} value={split * 100} onTake={() => { taken.current = left - listWidth }} onReset={() => set({ split: 0.54 })}
            onMove={(by) => set({ split: Math.max(0.3, Math.min(0.7, (taken.current + by) / (width - listWidth))) })}
          />
          <div className="min-h-0 min-w-0 flex-1 overflow-y-auto [overscroll-behavior:contain]">{result}</div>
        </>
      )}
      {control.errors.ticker && <span className="sr-only" role="alert">{control.errors.ticker}</span>}
    </div>
  )
}
