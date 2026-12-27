// The editor on the page: it is loaded when it is first shown, keeps one state for each file, and is told what to mark. The page holds the text;
// the editor reports every change and takes over what the page puts in its place.
import { useEffect, useRef, useState } from 'react'
import { Button, Skeleton, cx } from '@/components/ui'
import { useLatest } from '@/components/ui/hooks'
import type { Problem } from '@/features/backtest/contract'
import { t } from '@/lib/i18n'
import type { EditorEvents, EditorHandle } from './editorSetup'
import type { Entry } from './reference'

export interface CodeEditorProps extends EditorEvents {
  /** The file: another one brings its own cursor and its own steps back. */
  id: string
  code: string
  readOnly?: boolean
  label: string
  problems: Problem[]
  /** What stopped the last save or run: written under its line. */
  stopped: Problem | null
  entries: Entry[]
  /** The editor, once it is there. */
  onReady: (handle: EditorHandle | null) => void
  className?: string
}

export function CodeEditor({ id, code, readOnly = false, label, problems, stopped, entries, onReady, className, ...events }: CodeEditorProps) {
  const host = useRef<HTMLDivElement>(null)
  const handle = useRef<EditorHandle | null>(null)
  const latest = useLatest({ events, entries, onReady })
  const [state, setState] = useState<'loading' | 'ready' | 'failed'>('loading')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let on = true
    setState('loading')
    import('./editorSetup').then(({ createEditor }) => {
      if (!on || !host.current) return
      handle.current = createEditor(host.current, () => latest.current.events, () => latest.current.entries)
      latest.current.onReady(handle.current)
      setState('ready')
    }, () => on && setState('failed'))
    return () => {
      on = false
      latest.current.onReady(null)
      handle.current?.destroy()
      handle.current = null
    }
  }, [attempt, latest])

  useEffect(() => { if (state === 'ready') handle.current?.open(id, code, readOnly, label) }, [state, id, code, readOnly, label])
  useEffect(() => { if (state === 'ready') handle.current?.problems(problems) }, [state, id, problems])
  useEffect(() => { if (state === 'ready') handle.current?.stop(stopped) }, [state, id, stopped])

  return (
    <div className={cx('relative min-h-0 min-w-0', className)} data-code-editor={state}>
      <div ref={host} className="absolute inset-0 [&_.cm-editor]:h-full max-sm:[&_.cm-content]:text-title max-sm:[&_.cm-content]:font-normal" />
      {state === 'loading' && <div role="status" aria-label={t('正在打开编辑器')} className="absolute inset-0 p-4"><Skeleton lines={8} h={12} /></div>}
      {state === 'failed' && (
        <div role="alert" className="absolute inset-0 grid place-items-center text-table text-fg-2">
          <span className="flex items-center gap-3">{t('编辑器没有打开。')}<Button size="sm" onClick={() => setAttempt((count) => count + 1)}>{t('重试')}</Button></span>
        </div>
      )}
    </div>
  )
}
