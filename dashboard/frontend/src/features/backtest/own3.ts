// A run knows the text it was made with, also when no strategy of that text is stored: it was only tried, or its file is gone since. The bar
// above such a run holds that text as its method, by the name it had, and 运行 sends the text itself. No other method ever runs in its place.
// Pure TypeScript so node tests can load it.
import { t } from '../../lib/i18n.ts'
import type { LibraryItem, Param, RunBody3, RunResult3, Setting, SourceBody } from './contract.ts'

/** The text of a run as a method of the bar. */
export interface OwnText {
  /** That of its strategy, or `draft:…` for a text that was never stored. */
  id: string
  name: string
  source: SourceBody
  /** The stored strategy the text was begun from; its file says something else. */
  file_id: string | null
  params: Param[]
}

const DRAFT = 'draft:'
export const isDraft = (id: string | null | undefined): boolean => id?.startsWith(DRAFT) ?? false

type Made = Pick<RunResult3, 'manifest' | 'facts' | 'settings' | 'source' | 'file_id' | 'source_sha256' | 'run_id'>
const madeWith = (result: Pick<RunResult3, 'manifest'>) => result.manifest?.spec?.strategy as { kind?: string; id?: string | null; name?: string | null; draft?: boolean } | undefined

/** What the bar calls the text of a run that is the saved text of no strategy: it never had a file, or it was a change of one that was not saved.
 *  Null when a file or a ready-made method says it, or no text was kept. */
export function draftId(result: Pick<RunResult3, 'manifest' | 'source' | 'source_sha256' | 'run_id'>): string | null {
  const made = madeWith(result)
  return result.source && (!made?.id || made.draft === true) ? `${DRAFT}${result.source_sha256 ?? result.run_id}` : null
}

/** The text a run was made with, by its name; null for a ready-made method and for records without a text. */
export function textOfRun(result: Made): OwnText | null {
  const { source, settings, file_id } = result
  const made = madeWith(result)
  if (!source || made?.kind === 'preset') return null
  const name = result.facts?.strategy?.name || made?.name || (source.kind === 'rule' ? source.rule.name : '')
  return { id: draftId(result) ?? made!.id!, name: name || t('没有名字的策略'), source, file_id, params: source.kind === 'code' ? paramsOf(settings) : [] }
}

/** The same for a run that has no result yet, or never got one: what it was asked with. */
export function textOfRequest(body: RunBody3, runId: string): OwnText | null {
  const source: SourceBody | null = body.code !== undefined ? { kind: 'code', code: body.code } : body.rule ? { kind: 'rule', rule: body.rule } : null
  if (!source) return null
  return { id: `${DRAFT}${runId}`, name: (source.kind === 'rule' ? source.rule.name : '') || t('没有名字的策略'), source, file_id: body.file_id ?? null, params: [] }
}

/** The parameters of a text as its run tells them: what can be typed as a number or switched. Dates and choices stay as they were. */
function paramsOf(settings: Setting[]): Param[] {
  return settings.filter(({ group }) => group === 'strategy').flatMap(({ key, label, value, text, default: usual }): Param[] => {
    if (typeof value !== 'number' && typeof value !== 'boolean') return []
    const unit = typeof value === 'number' ? /^[-\d.,]+\s*(\S+)$/.exec(text)?.[1] ?? null : null
    return [{ key, label, type: typeof value === 'boolean' ? 'boolean' : 'number', unit, default: usual ? value : null, min: null, max: null, step: null, choices: null }]
  })
}

/** The text as an entry of the list of methods. */
export const itemOf = ({ id, name, source, params, file_id }: OwnText): LibraryItem => ({
  id, kind: source.kind, builtin: false, name, summary: file_id ? t('这次运行用的文字，和保存的那一版不同') : t('这次运行用的文字，没有保存成策略'), params, problem: null, sha256: null, updated_at: null, versions: 0,
  last_run: null,
})

/** The methods with the text of the run on screen in front, when the list does not have it. */
export const withOwn = (library: LibraryItem[], own: OwnText | null): LibraryItem[] => (own && library.length && !library.some(({ id }) => id === own.id) ? [itemOf(own), ...library] : library)

/**
 * The body as the service can take it: a method that only the page knows is sent as its text. Such a run is only tried, as in 写策略: it goes
 * into the records when somebody asks for it.
 */
export function bodyWith(body: RunBody3, library: LibraryItem[], own: OwnText | null): RunBody3 {
  if (!own || body.strategy !== own.id || library.some(({ id }) => id === own.id)) return body
  const { strategy: _strategy, ...rest } = body
  return { ...rest, ...(own.source.kind === 'code' ? { code: own.source.code } : { rule: own.source.rule }), ...(own.file_id && { file_id: own.file_id }), save: false }
}
