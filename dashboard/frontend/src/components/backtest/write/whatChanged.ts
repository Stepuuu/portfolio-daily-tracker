// Why the figures are not those of the last try: what is different about the two runs, in a few words each. It is read out of what the service says
// the runs were made with, never out of what the page believes it sent. Pure TypeScript so node tests can load it.
import type { RunResult3, Setting } from '../../../features/backtest/contract.ts'
import { t } from '../../../lib/i18n.ts'
import { nameless } from './codeText.ts'

export type Compared = Pick<RunResult3, 'facts' | 'settings' | 'series' | 'source' | 'manifest'>

/** A longer value is not repeated: "股息税改了" is enough. */
const SHORT = 14

const textIn = ({ source }: Compared): string => (!source ? '' : source.kind === 'code' ? nameless(source.code).trim() : JSON.stringify({ ...source.rule, name: '' }))
/** A rule without its numbers and its name. */
const bones = ({ source }: Compared): string => JSON.stringify(source?.kind === 'rule' ? source.rule : null, (key, value: unknown) => (key === 'name' ? '' : typeof value === 'number' ? 0 : value))
const firstDay = ({ series }: Compared): string => series.dates[series.window] ?? series.dates[0] ?? ''
const lastDay = ({ series }: Compared): string => series.dates[series.dates.length - 1] ?? ''
const settingsOf = (result: Compared, group: (setting: Setting) => boolean) => new Map(result.settings.filter(group).map((setting) => [setting.key, setting]))

/** "亏损多少止损（0 表示不用）" is the name of a field; here the first half is enough. */ // zh-ok: an example
const difference = (label: string, before: string, now: string, name = label.replace(/\s*[（(].*[）)]$/, '')): string =>
  (now.length > SHORT || before.length > SHORT ? t('{name}改了', { name }) : t('{name} {before} → {now}', { name, before, now }))

function changedSettings(now: Map<string, Setting>, old: Map<string, Setting>): string[] {
  return [...now.values()].flatMap((setting) => {
    const before = old.get(setting.key)
    return before && before.text !== setting.text ? [difference(setting.label, before.text, setting.text)] : []
  })
}

/** The settings only one of the two has: a stop that was added says its number; a condition that came or went is one of the ways in or out. */
function cameAndWent(now: Map<string, Setting>, old: Map<string, Setting>): string[] {
  const out = new Set<string>()
  for (const [mine, theirs, here] of [[now, old, true], [old, now, false]] as const) {
    for (const { key, label, text } of mine.values()) {
      if (theirs.has(key)) continue
      if (key.startsWith('/entry/')) out.add(t('买入条件改过'))
      else if (key.startsWith('/exits/')) out.add(t('卖出条件改过'))
      else out.add(here ? difference(label, t('不用'), text) : difference(label, text, t('不用')))
    }
  }
  return [...out]
}

/** What is different about two runs of one strategy; [] when nothing is, null when they are about two stocks. */
export function whatChanged(now: Compared, old: Compared): string[] | null {
  if (now.facts.ticker !== old.facts.ticker) return null
  const out: string[] = []
  const strategy = ({ group }: Setting) => group === 'strategy'
  const [mine, theirs] = [settingsOf(now, strategy), settingsOf(old, strategy)]
  const numbers = changedSettings(mine, theirs)
  if (textIn(now) !== textIn(old)) {
    // Code can have changed anywhere; a rule is told by what is different about its numbers and conditions.
    if (now.source?.kind === 'code' || old.source?.kind === 'code') out.push(t('代码改过'))
    else {
      const moved = cameAndWent(mine, theirs)
      // 大于 for 小于, another indicator with the same number: no setting says it.
      out.push(...(moved.length || bones(now) === bones(old) ? moved : [t('规则改过')]))
    }
  }
  out.push(...numbers)
  out.push(...changedSettings(settingsOf(now, ({ group, key }) => group !== 'strategy' && group !== 'period' && key !== 'warmup'), settingsOf(old, () => true)))
  const [from, to, from0, to0] = [firstDay(now), lastDay(now), firstDay(old), lastDay(old)]
  const more = now.series.dates.filter((day) => day > to0).length
  if (from !== from0 && to !== to0 && more > 0 && periodOf(now) === periodOf(old)) out.push(t('区间往后挪了 {count} 个交易日，到 {day}', { count: more, day: to }))
  else if (from === from0 && more > 0) out.push(t('多了 {count} 个交易日的行情，到 {day}', { count: more, day: to }))
  else if (from !== from0 || to !== to0) out.push(t('区间换成 {from} 至 {to}', { from, to }))
  const [version, version0] = [now.manifest.engine_version, old.manifest.engine_version]
  if (version !== version0) out.push(t('程序从 {before} 换成 {now}', { before: version0, now: version }))
  // The fingerprint of the prices covers the days read before the start as well, so it says something only when all the rest is the same.
  if (!out.length && now.manifest.data_sha256 !== old.manifest.data_sha256) out.push(t('存着的行情换过，有几天的价格不一样'))
  return out
}

const periodOf = ({ settings }: Compared): string => String(settings.find(({ key }) => key === 'dates')?.value ?? '')

/** At most `most` of them, and how many more there are. */
export function inShort(parts: string[], most = 3): string {
  const said = parts.slice(0, most).join(t('；'))
  return parts.length > most ? t('{said}；还有 {count} 处', { said, count: parts.length - most }) : said
}
