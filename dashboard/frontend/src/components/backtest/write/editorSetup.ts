// The code editor: CodeMirror 6 with what Python, a strategy and a Chinese keyboard need. It is loaded when code is first shown (CodeEditor.tsx
// asks for it with import()), and every colour is a token, so both themes need nothing more than their variables.
//
// Keys: ⌘S and ⌘↵ belong to the page; ⌘F search, ⌘/ comment, Tab and Shift Tab indent, Esc and then Tab leaves the editor, F8 the next problem.
import { acceptCompletion, autocompletion, closeBrackets, closeBracketsKeymap, completionKeymap, snippetCompletion, startCompletion, type Completion, type CompletionContext } from '@codemirror/autocomplete'
import { defaultKeymap, history, historyKeymap, indentWithTab, redo, redoDepth, undo, undoDepth } from '@codemirror/commands'
import { python } from '@codemirror/lang-python'
import { HighlightStyle, bracketMatching, indentOnInput, indentUnit, syntaxHighlighting, syntaxTree } from '@codemirror/language'
import { forEachDiagnostic, lintGutter, nextDiagnostic, setDiagnostics, type Diagnostic } from '@codemirror/lint'
import { highlightSelectionMatches, openSearchPanel, search, searchKeymap } from '@codemirror/search'
import { Compartment, EditorState, Prec, RangeSetBuilder, StateEffect, StateField, type Extension } from '@codemirror/state'
import {
  Decoration, EditorView, ViewPlugin, WidgetType, drawSelection, dropCursor, highlightActiveLine, highlightActiveLineGutter, highlightSpecialChars, keymap, lineNumbers, tooltips,
  type DecorationSet, type ViewUpdate,
} from '@codemirror/view'
import { tags } from '@lezer/highlight'
import { t, tc } from '@/lib/i18n'
import type { Problem } from '@/features/backtest/contract'
import { CODE_FONT, placeText } from '../shared/ProblemNote'
import { difference, pasted, rangeOf } from './codeText'
import { onMoveFile } from './editorSetup.lazy'
import { offersAt, type Offer } from './completions'
import type { Entry } from './reference'

export { EditorView, EditorState }

const color = (name: string, opacity = 1) => (opacity === 1 ? `rgb(var(--${name}))` : `rgb(var(--${name}) / ${opacity})`)
/** The two further hues of the charts, drawn towards the text until they can be read as text (tests/backtestWrite.test.mjs measures them). */
export const INK = { words: ['chart-2', 72], texts: ['chart-3', 58] } as const
const ink = ([name, share]: readonly [string, number]) => `color-mix(in srgb, ${color(name)} ${share}%, ${color('text')})`

export const pythonColors = syntaxHighlighting(HighlightStyle.define([
  { tag: [tags.keyword, tags.operatorKeyword, tags.controlKeyword, tags.definitionKeyword, tags.moduleKeyword], color: ink(INK.words) },
  { tag: [tags.string, tags.special(tags.string)], color: ink(INK.texts) },
  { tag: [tags.number, tags.bool, tags.null], color: color('accent') },
  { tag: tags.comment, color: color('text-3') },
  { tag: [tags.definition(tags.variableName), tags.function(tags.definition(tags.variableName)), tags.className, tags.definition(tags.className)], fontWeight: '600' },
  { tag: tags.self, color: color('text-2') },
  { tag: tags.invalid, color: color('warn') },
]))

const theme = EditorView.theme({
  '&': { height: '100%', color: color('text'), backgroundColor: 'transparent', fontSize: '0.8125rem' },
  '&.cm-focused': { outline: 'none' },
  '.cm-scroller': { fontFamily: `${CODE_FONT}, "PingFang SC", "Noto Sans SC", sans-serif`, lineHeight: '1.25rem', overscrollBehavior: 'contain' },
  '.cm-content': { padding: '8px 0 40px', caretColor: color('text') },
  '.cm-line': { padding: '0 10px 0 8px' },
  '.cm-gutters': { backgroundColor: color('surface'), color: color('text-3'), border: 'none' },
  '.cm-lineNumbers .cm-gutterElement': { minWidth: '28px', padding: '0 4px 0 2px' },
  '.cm-gutter-lint': { width: '14px' },
  '.cm-gutter-lint .cm-gutterElement': { padding: '0' },
  '.cm-lint-marker': { width: '8px', height: '8px', margin: '6px 0 0 5px', borderRadius: '50%', content: '""' },
  '.cm-lint-marker-error': { backgroundColor: color('warn') },
  '.cm-lint-marker-warning': { border: `1.5px solid ${color('warn')}` },
  '.cm-activeLine': { backgroundColor: color('text', 0.035) },
  '.cm-activeLineGutter': { backgroundColor: 'transparent', color: color('text') },
  '.cm-cursor, .cm-dropCursor': { borderLeftColor: color('text') },
  '&.cm-focused > .cm-scroller > .cm-selectionLayer .cm-selectionBackground, .cm-selectionBackground': { background: `${color('accent', 0.2)} !important` },
  '.cm-selectionMatch': { backgroundColor: color('accent', 0.12) },
  '.cm-matchingBracket, &.cm-focused .cm-matchingBracket': { backgroundColor: color('text', 0.1), outline: 'none' },
  '.cm-nonmatchingBracket, &.cm-focused .cm-nonmatchingBracket': { color: color('warn'), backgroundColor: 'transparent' },
  '.cm-searchMatch': { backgroundColor: color('warn', 0.22) },
  '.cm-searchMatch-selected': { backgroundColor: color('warn', 0.45) },
  '.cm-lintRange-error, .cm-lintRange-warning': { backgroundImage: 'none', textDecoration: `underline wavy ${color('warn')}`, textDecorationThickness: '1px', textUnderlineOffset: '3px', textDecorationSkipInk: 'none' },
  '.cm-lintPoint:after': { borderBottomColor: `${color('warn')} !important` },
  '.cm-lintRange-warning': { textDecorationStyle: 'dotted', textDecorationThickness: '2px' },
  '.cm-tooltip': {
    border: `1px solid ${color('border')}`, borderRadius: '8px', backgroundColor: color('surface'), color: color('text'), boxShadow: 'var(--shadow-overlay)', overflow: 'hidden',
    fontFamily: 'inherit', zIndex: '40',
  },
  '.cm-tooltip.cm-tooltip-autocomplete': { overflow: 'visible' },
  '.cm-tooltip.cm-tooltip-autocomplete > ul': { fontFamily: 'inherit', maxHeight: '15rem', minWidth: '15rem', padding: '4px' },
  '.cm-tooltip.cm-tooltip-autocomplete > ul > li': { display: 'flex', alignItems: 'baseline', gap: '12px', padding: '3px 8px', borderRadius: '5px', lineHeight: '1.25rem' },
  '.cm-tooltip.cm-tooltip-autocomplete > ul > li[aria-selected]': { background: color('accent', 0.14), color: color('text') },
  '.cm-completionLabel': { fontFamily: CODE_FONT, fontSize: '0.8125rem' },
  '.cm-completionMatchedText': { textDecoration: 'none', fontWeight: '600', color: color('accent') },
  '.cm-completionDetail': { marginLeft: 'auto', fontStyle: 'normal', color: color('text-3'), fontSize: '0.75rem', whiteSpace: 'nowrap' },
  '.cm-tooltip.cm-completionInfo': { width: '17rem', maxWidth: '17rem', padding: '10px 12px', margin: '0 4px', fontSize: '0.8125rem', lineHeight: '1.25rem' },
  '.cm-tooltip-lint': { padding: '0' },
  '.cm-diagnostic': { padding: '8px 12px', border: 'none', margin: '0', maxWidth: '22rem', fontSize: '0.8125rem', lineHeight: '1.25rem' },
  '.cm-diagnostic + .cm-diagnostic': { borderTop: `1px solid ${color('border')}` },
  '.cm-write-hint': { color: color('text-2') },
  '.cm-write-code': { display: 'block', marginTop: '6px', padding: '4px 6px', borderRadius: '5px', backgroundColor: color('text', 0.05), fontFamily: CODE_FONT, fontSize: '0.75rem', lineHeight: '1.125rem', whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' },
  '.cm-wrong-line': { backgroundColor: color('warn', 0.1) },
  '.cm-wrong-note': {
    display: 'block', margin: '0', padding: '4px 12px 6px 8px', borderLeft: `2px solid ${color('warn')}`, backgroundColor: color('warn', 0.1), whiteSpace: 'normal', fontSize: '0.8125rem',
    fontFamily: 'var(--ui-font)', lineHeight: '1.25rem', color: color('text'), cursor: 'default',
  },
  '.cm-panels': { backgroundColor: color('surface-2'), color: color('text'), fontFamily: 'var(--ui-font)' },
  '.cm-panels.cm-panels-top': { borderBottom: `1px solid ${color('border')}` },
  '.cm-panel.cm-search': { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '6px', padding: '6px 28px 6px 12px', fontSize: '0.8125rem' },
  '.cm-panel.cm-search br': { display: 'block', flexBasis: '100%', height: '0', content: '""' },
  '.cm-panel.cm-search input.cm-textfield, .cm-panel.cm-search input.cm-textfield:focus': {
    height: '26px', width: '9rem', margin: '0', padding: '0 8px', borderRadius: '6px', border: `1px solid ${color('border-input')}`, backgroundColor: color('surface'), color: color('text'), fontSize: '0.8125rem',
  },
  '.cm-panel.cm-search input.cm-textfield:focus': { borderColor: color('accent'), outline: 'none' },
  '.cm-panel.cm-search .cm-button': {
    height: '26px', margin: '0', padding: '0 8px', borderRadius: '6px', border: `1px solid ${color('border-input', 0.4)}`, backgroundImage: 'none', backgroundColor: color('surface'), color: color('text'), fontSize: '0.75rem',
  },
  '.cm-panel.cm-search .cm-button:hover': { borderColor: color('border-input', 0.7) },
  '.cm-panel.cm-search label': { display: 'inline-flex', alignItems: 'center', gap: '4px', fontSize: '0.75rem', color: color('text-2'), margin: '0' },
  '.cm-panel.cm-search [name=close]': { position: 'absolute', top: '6px', right: '8px', width: '24px', height: '24px', fontSize: '16px', color: color('text-2'), cursor: 'pointer' },
})

/** The panel's own words, in the language of the page. */
const phrases = () => EditorState.phrases.of({
  Find: tc('search', '查找'), Replace: t('替换成'), next: t('下一个'), previous: t('上一个'), all: t('全部选中'), 'match case': t('分大小写'), regexp: t('正则'), 'by word': t('整个词'),
  replace: t('替换'), 'replace all': t('全部替换'), close: t('关闭'), 'current match': t('现在的一处'), 'replaced $ matches': t('替换了 $ 处'), 'replaced match on line $': t('替换了第 $ 行的一处'),
  'on line': t('在这一行'), 'No diagnostics': t('没有问题'), Completions: t('可以写的'), 'Control character': t('控制字符'), 'Selection deleted': t('删掉了选中的内容'),
})

// -------------------------------------------------------------------------------------------------
// Long lines

const hung = new Map<number, Decoration>()
function hang(columns: number): Decoration {
  // Half a level further in than the line itself, so the rest of a long line is not taken for a line of its own.
  const made = hung.get(columns) ?? Decoration.line({ attributes: { style: `padding-left: calc(8px + ${columns + 2}ch); text-indent: -${columns + 2}ch` } })
  hung.set(columns, made)
  return made
}

function hangings(view: EditorView): DecorationSet {
  const marks = new RangeSetBuilder<Decoration>()
  for (const { from, to } of view.visibleRanges) {
    for (let at = from; at <= to;) {
      const line = view.state.doc.lineAt(at)
      marks.add(line.from, line.from, hang(Math.min(/^ */.exec(line.text)![0].length, 24)))
      at = line.to + 1
    }
  }
  return marks.finish()
}

/** A line that is too long goes on underneath, behind its own indentation: nothing has to be moved sideways to be read. */
export const longLines: Extension = [EditorView.lineWrapping, ViewPlugin.define((view) => ({
  marks: hangings(view),
  update(update: ViewUpdate) { if (update.docChanged || update.viewportChanged) this.marks = hangings(update.view) },
}), { decorations: (plugin) => plugin.marks })]

// -------------------------------------------------------------------------------------------------
// Problems

const textNode = (text: string, className?: string): HTMLElement => {
  const node = document.createElement('div')
  node.textContent = text
  if (className) node.className = className
  return node
}

function said(problem: Problem): HTMLElement {
  const box = document.createElement('div')
  const place = problem.bar_date ? t('{title}：', { title: placeText({ line: null, bar_date: problem.bar_date }) }) : ''
  box.append(textNode(`${place}${problem.message}`))
  if (problem.hint) box.append(textNode(problem.hint, 'cm-write-hint'))
  return box
}

function marksOf(state: EditorState, problems: Problem[]): Diagnostic[] {
  const code = state.doc.toString()
  return problems.flatMap((problem): Diagnostic[] => {
    const range = rangeOf(code, problem.line, problem.column, problem.end_column)
    return range ? [{ ...range, severity: problem.level === 'error' ? 'error' : 'warning', message: problem.message, renderMessage: () => said(problem) }] : []
  })
}

/** What stopped the last save or run, under its line until the line is changed. */
const stopped = StateEffect.define<Problem | null>()

class Note extends WidgetType {
  constructor(readonly problem: Problem) { super() }
  eq(other: Note) { return other.problem === this.problem }
  toDOM() {
    const box = said(this.problem)
    box.className = 'cm-wrong-note'
    box.setAttribute('role', 'alert')
    return box
  }
  ignoreEvent() { return true }
}

const stoppedAt = StateField.define<{ problem: Problem; marks: DecorationSet } | null>({
  create: () => null,
  update(value, transaction) {
    for (const effect of transaction.effects) {
      if (!effect.is(stopped)) continue
      const { value: problem } = effect
      if (!problem?.line) return null
      const line = transaction.state.doc.line(Math.min(problem.line, transaction.state.doc.lines))
      return { problem, marks: Decoration.set([Decoration.line({ class: 'cm-wrong-line' }).range(line.from), Decoration.widget({ widget: new Note(problem), block: true, side: 1 }).range(line.to)]) }
    }
    if (!value || !transaction.docChanged) return value
    let own = false
    const at = value.marks.iter().from
    const { from, to } = transaction.startState.doc.lineAt(at)
    transaction.changes.iterChangedRanges((start, end) => { if (start <= to && end >= from) own = true })
    return own ? null : { ...value, marks: value.marks.map(transaction.changes) }
  },
  provide: (field) => EditorView.decorations.from(field, (value) => value?.marks ?? Decoration.none),
})

// -------------------------------------------------------------------------------------------------
// Completion

function infoOf({ entry }: Offer): Completion['info'] {
  if (!entry || !entry.says) return undefined
  return () => {
    const box = document.createElement('div')
    box.append(textNode(entry.says))
    if (entry.example) {
      const code = textNode(entry.example.trimEnd().replace(/^ {4}/gm, ''), 'cm-write-code')
      code.setAttribute('translate', 'no')
      box.append(code)
    }
    return box
  }
}

const ORDER: Record<Offer['kind'], number> = { part: 5, own: 3, value: 2, function: 2, word: 0 }

function completionOf(offer: Offer): Completion {
  const plain = { label: offer.label, detail: offer.detail, info: infoOf(offer), boost: ORDER[offer.kind] }
  // A dot at the end asks for what comes after it at once.
  if (offer.insert.endsWith('.')) {
    return { ...plain, apply: (view, _completion, from, to) => {
      view.dispatch({ changes: { from, to, insert: offer.insert }, selection: { anchor: from + offer.insert.length }, userEvent: 'input.complete' })
      startCompletion(view)
    } }
  }
  if (offer.insert.includes('${')) return snippetCompletion(offer.insert, plain)
  return offer.insert === offer.label ? plain : { ...plain, apply: offer.insert }
}

/** Inside a text or a comment nothing is offered and nothing is corrected. Right after the closing quote is outside. */
function inText(state: EditorState, at: number): boolean {
  const node = syntaxTree(state).resolveInner(at, -1)
  if (!/String/.test(node.name)) return /Comment/.test(node.name)
  const text = state.sliceDoc(node.from, node.to)
  const [before, quote] = /^\w*("""|'''|"|')/.exec(text) ?? ['', '']
  return !(at === node.to && text.length >= before.length + quote.length && text.endsWith(quote))
}

const complete = (entries: () => Entry[]) => (context: CompletionContext) => {
  if (inText(context.state, context.pos)) return null
  const line = context.state.doc.lineAt(context.pos)
  const found = offersAt(line.text.slice(0, context.pos - line.from), context.state.doc.toString(), entries(), context.explicit)
  if (!found) return null
  // A whole word of the language is not offered to itself.
  const typed = line.text.slice(context.pos - found.length - line.from, context.pos - line.from)
  if (typed && found.offers.some(({ kind, insert }) => kind === 'word' && insert === typed)) return null
  return { from: context.pos - found.length, options: found.offers.map((offer, index) => ({ ...completionOf(offer), sortText: String(index).padStart(3, '0') })), validFor: /^[\p{L}\p{N}_]*$/u }
}

// -------------------------------------------------------------------------------------------------
// A Chinese keyboard

const WIDE: Record<string, string> = { '，': ',', '（': '(', '）': ')', '：': ':', '；': ';', '“': '"', '”': '"', '‘': "'", '’': "'", '【': '[', '】': ']', '《': '<', '》': '>', '！': '!', '＝': '=', '　': ' ' } // zh-ok: what is typed

/** ” ends the text that began with ", unless a “ is open inside it. */
function ends(state: EditorState, at: number, typed: string): boolean {
  const node = syntaxTree(state).resolveInner(at, -1)
  if (!/String/.test(node.name) || !'”’'.includes(typed)) return false // zh-ok: what is typed
  const inside = state.sliceDoc(node.from, at)
  const [opened, closed] = typed === '”' ? [/“/g, /”/g] : [/‘/g, /’/g] // zh-ok: what is typed
  return inside.startsWith(WIDE[typed]) && (inside.match(opened)?.length ?? 0) <= (inside.match(closed)?.length ?? 0)
}

/** Chinese punctuation typed into code becomes what Python reads; in a text or a comment it stays. */
const narrow = EditorView.inputHandler.of((view, from, to, text) => {
  const plain = WIDE[text]
  if (!plain || view.composing || view.state.readOnly || (inText(view.state, from) && !ends(view.state, from, text))) return false
  const [open, close] = [{ '(': ')', '[': ']', '"': '"', "'": "'" }[plain], view.state.sliceDoc(to, to + 1)]
  // The closing half that the editor has put there already is stepped over.
  const over = close === plain && /[)\]"']/.test(plain)
  const pair = !over && open && !'”’'.includes(text) && from === to && /^[\s)\],:]?$/.test(close) ? open : ''
  view.dispatch({ changes: over ? [] : { from, to, insert: plain + pair }, selection: { anchor: from + 1 }, userEvent: 'input.type', scrollIntoView: true })
  return true
})

// -------------------------------------------------------------------------------------------------
// The editor

export interface EditorEvents {
  onChange: (code: string) => void
  onRun: () => void
  /** The code around the cursor, on its line, for the help that follows it. */
  onPlace: (before: string, after: string) => void
  onHistory: (undo: boolean, redo: boolean) => void
}

export interface EditorHandle {
  /** Shows another file with its own cursor and its own steps back; `text`: what it must say. */
  open: (id: string, text: string, readOnly: boolean, label: string) => void
  /** Replaces the text as one step that can be taken back. */
  replace: (text: string) => void
  problems: (list: Problem[]) => void
  /** What stopped a save or a run, written under its line; null takes it away. */
  stop: (problem: Problem | null) => void
  goTo: (line: number, column?: number | null) => void
  nextProblem: () => void
  insert: (text: string, lines: boolean) => void
  undo: () => void
  redo: () => void
  find: () => void
  focus: () => void
  destroy: () => void
}

/** The files that were open: their steps back live as long as the page of the application. */
const files = new Map<string, EditorState>()
/** The editors on the page: normally one. */
const editors = new Set<{ id: string | null }>()
onMoveFile((from, to) => {
  for (const editor of editors) if (editor.id === from) editor.id = to
  const state = files.get(from)
  if (state) files.set(to, state)
  files.delete(from)
})

export function createEditor(host: HTMLElement, events: () => EditorEvents, entries: () => Entry[]): EditorHandle {
  const access = new Compartment()
  const current: { id: string | null } = { id: null }
  editors.add(current)
  // The words between the lines of code are written in the font of the page.
  host.style.setProperty('--ui-font', getComputedStyle(host).fontFamily)
  const reading = (readOnly: boolean, label: string): Extension => [
    EditorState.readOnly.of(readOnly), EditorView.contentAttributes.of({ 'aria-label': label, ...(readOnly && { 'aria-readonly': 'true' }) }),
    readOnly ? [] : [highlightActiveLine(), highlightActiveLineGutter()],
  ]
  const extensions: Extension = [
    Prec.highest(keymap.of([{ key: 'Mod-Enter', run: () => { events().onRun(); return true } }, { key: 'F8', run: nextDiagnostic }])),
    lineNumbers(), highlightSpecialChars(), history(), drawSelection(), dropCursor(), EditorState.allowMultipleSelections.of(true), indentOnInput(), bracketMatching(), closeBrackets(),
    narrow, autocompletion({ override: [complete(entries)], icons: false, maxRenderedOptions: 60, activateOnTypingDelay: 60 }),
    highlightSelectionMatches({ minSelectionLength: 2 }), indentUnit.of('    '), EditorState.tabSize.of(4), python(), pythonColors, longLines, theme, phrases(),
    lintGutter(), stoppedAt, search({ top: true }), tooltips({ position: 'fixed' }),
    EditorView.contentAttributes.of({ spellcheck: 'false', autocorrect: 'off', autocapitalize: 'off', translate: 'no' }),
    EditorView.clipboardInputFilter.of(pasted),
    keymap.of([...closeBracketsKeymap, ...defaultKeymap, ...searchKeymap, ...historyKeymap, ...completionKeymap, { key: 'Tab', run: acceptCompletion }, indentWithTab]),
    EditorView.updateListener.of((update) => {
      if (update.docChanged) events().onChange(update.state.doc.toString())
      if (update.docChanged || update.selectionSet) {
        const { head } = update.state.selection.main
        const line = update.state.doc.lineAt(head)
        events().onPlace(line.text.slice(0, head - line.from), line.text.slice(head - line.from))
      }
      if (update.docChanged) events().onHistory(undoDepth(update.state) > 0, redoDepth(update.state) > 0)
    }),
  ]
  const fresh = (text: string, readOnly: boolean, label: string) => EditorState.create({ doc: text, extensions: [extensions, access.of(reading(readOnly, label))] })
  const view = new EditorView({ parent: host, state: fresh('', true, '') })
  const store = () => { if (current.id) files.set(current.id, view.state) }
  const change = (text: string) => {
    const only = difference(view.state.doc.toString(), text)
    if (only) view.dispatch({ changes: only, userEvent: 'input.replace' })
  }

  return {
    open: (id, text, readOnly, label) => {
      if (id !== current.id) {
        store()
        const kept = files.get(id)
        current.id = id
        view.setState(kept && !readOnly ? kept : fresh(text, readOnly, label))
        view.dispatch({ effects: access.reconfigure(reading(readOnly, label)) })
        events().onHistory(undoDepth(view.state) > 0, redoDepth(view.state) > 0)
      } else if (view.state.readOnly !== readOnly || view.contentDOM.getAttribute('aria-label') !== label) view.dispatch({ effects: access.reconfigure(reading(readOnly, label)) })
      change(text)
    },
    replace: change,
    problems: (list) => view.dispatch(setDiagnostics(view.state, marksOf(view.state, list))),
    stop: (problem) => { if (problem || view.state.field(stoppedAt)) view.dispatch({ effects: stopped.of(problem) }) },
    goTo: (line, column = null) => {
      const range = rangeOf(view.state.doc.toString(), line, column, null)
      if (!range) return
      view.dispatch({ selection: { anchor: range.from }, effects: EditorView.scrollIntoView(range.from, { y: 'center' }) })
      view.focus()
    },
    nextProblem: () => { nextDiagnostic(view); view.focus() },
    insert: (text, lines) => {
      const { state } = view
      if (state.readOnly) return
      if (!lines) {
        view.dispatch(state.replaceSelection(text), { userEvent: 'input.paste', scrollIntoView: true })
        return view.focus()
      }
      // Whole lines go under the line of the cursor (into it when it is empty), as far to the right as the code there.
      const line = state.doc.lineAt(state.selection.main.head)
      const bare = line.text.trim() === ''
      const above = bare ? state.doc.sliceString(0, line.from).trimEnd().split('\n').pop() ?? '' : line.text
      const own = /^\s*/.exec(text)![0].length
      const indent = own ? '' : `${/^\s*/.exec(bare && line.text ? line.text : above)![0]}${/:\s*(#.*)?$/.test(above) && !(bare && line.text) ? '    ' : ''}`
      const block = text.trimEnd().split('\n').map((row) => (row ? indent + row : row)).join('\n')
      const from = bare ? line.from : line.to
      const insert = bare ? block : `\n${block}`
      view.dispatch({ changes: { from, to: line.to, insert }, selection: { anchor: from + insert.length }, userEvent: 'input.paste', scrollIntoView: true })
      view.focus()
    },
    undo: () => { undo(view); view.focus() },
    redo: () => { redo(view); view.focus() },
    find: () => { openSearchPanel(view) },
    focus: () => view.focus(),
    destroy: () => { store(); editors.delete(current); view.destroy() },
  }
}

/** How many marks there are now, for a test. */
export const marksIn = (state: EditorState): number => {
  let count = 0
  forEachDiagnostic(state, () => { count += 1 })
  return count
}
