// Two texts beside each other, with what differs marked: the versions of a strategy, and the text of another tab. Loaded with its own import(),
// only when a comparison is opened.
import { MergeView, unifiedMergeView } from '@codemirror/merge'
import { python } from '@codemirror/lang-python'
import { EditorState, type Extension } from '@codemirror/state'
import { EditorView, lineNumbers } from '@codemirror/view'
import { t } from '@/lib/i18n'
import { CODE_FONT } from '../shared/ProblemNote'
import { longLines, pythonColors } from './editorSetup'

const color = (name: string, opacity = 1) => (opacity === 1 ? `rgb(var(--${name}))` : `rgb(var(--${name}) / ${opacity})`)

// Taken away and put in are told apart by the side they stand on and by a line through the old text, not by red and green: those mean money here.
const theme = EditorView.theme({
  '&': { color: color('text'), backgroundColor: 'transparent', fontSize: '0.8125rem' },
  '&.cm-focused': { outline: `2px solid ${color('accent')}`, outlineOffset: '-2px' },
  '.cm-scroller': { fontFamily: `${CODE_FONT}, "PingFang SC", "Noto Sans SC", sans-serif`, lineHeight: '1.25rem' },
  '.cm-content': { padding: '6px 0' },
  '.cm-gutters': { backgroundColor: color('surface'), color: color('text-3'), border: 'none' },
  '.cm-lineNumbers .cm-gutterElement': { minWidth: '30px', padding: '0 6px 0 8px' },
  '&.cm-merge-a .cm-changedLine, .cm-deletedChunk': { backgroundColor: color('text', 0.05) },
  '&.cm-merge-b .cm-changedLine, .cm-changedLine': { backgroundColor: color('accent', 0.08) },
  '&.cm-merge-a .cm-changedText, .cm-deletedChunk .cm-deletedText': { background: color('text', 0.12), textDecoration: 'line-through', textDecorationColor: color('text-3') },
  '&.cm-merge-b .cm-changedText, .cm-changedText': { background: color('accent', 0.24) },
  '.cm-deletedChunk .cm-changedText': { background: color('text', 0.12), textDecoration: 'line-through', textDecorationColor: color('text-3') },
  '.cm-deletedChunk': { paddingLeft: '8px' },
  '.cm-changeGutter': { width: '3px', paddingLeft: '0' },
  '&.cm-merge-b .cm-changedLineGutter, .cm-changedLineGutter': { background: color('accent') },
  '&.cm-merge-a .cm-changedLineGutter, .cm-deletedLineGutter': { background: color('text-3') },
  '.cm-collapsedLines': { color: color('text-3'), background: color('text', 0.04), fontFamily: 'var(--ui-font)', fontSize: '0.75rem', padding: '3px 12px' },
  '.cm-collapsedLines:before, .cm-collapsedLines:after': { content: '""', margin: '0' },
})

export interface Compared { before: string; after: string; kind: 'code' | 'words'; labels: [string, string]; narrow: boolean }

/** Draws the comparison into `host`; the answer takes it away. */
export function drawComparison(host: HTMLElement, { before, after, kind, labels, narrow }: Compared): () => void {
  host.style.setProperty('--ui-font', getComputedStyle(host).fontFamily)
  const shared = (label: string): Extension => [
    EditorState.readOnly.of(true), EditorView.editable.of(false), EditorView.contentAttributes.of({ 'aria-label': label, tabindex: '0', translate: 'no' }), theme,
    EditorState.phrases.of({ '$ unchanged lines': t('$ 行没有变') }), kind === 'code' ? [lineNumbers(), python(), pythonColors, longLines] : EditorView.lineWrapping,
  ]
  const collapse = kind === 'code' ? { margin: 3, minSize: 6 } : undefined
  if (narrow) {
    const view = new EditorView({
      parent: host, state: EditorState.create({ doc: after, extensions: [shared(labels[1]), unifiedMergeView({ original: before, mergeControls: false, collapseUnchanged: collapse, gutter: true })] }),
    })
    return () => view.destroy()
  }
  const view = new MergeView({ parent: host, a: { doc: before, extensions: shared(labels[0]) }, b: { doc: after, extensions: shared(labels[1]) }, collapseUnchanged: collapse, gutter: true })
  return () => view.destroy()
}
