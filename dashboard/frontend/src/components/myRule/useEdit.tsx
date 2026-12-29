// 改规则, from wherever it is offered: the editor with his rule filled in. And the same rule as a file of his library, to run it on other quotes.
import { createContext, useContext, useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { Button, toast, type ButtonProps } from '@/components/ui'
import { useAppMode } from '@/components/shell/useAppMode'
import { MINE, fileToEdit } from '@/features/myRule/rule'
import { fileOfText } from '@/features/myRule/reflect'
import type { RuleSpec } from '@/features/backtest/contract'
import { t } from '@/lib/i18n'
import { getApiErrorMessage } from '@/services/api'
import { LIBRARY_KEY, createStrategy, fetchLibrary } from '@/services/backtest'
import type { Version } from '@/services/myRule'
import { RULES_KEY, type ListedRule } from '@/services/ruleCheck'
import { useMyRule } from './useMyRule'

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
const copyOf = ({ id }: Version) => copies()[id] ?? null

/** Puts a copy of a version into his library and gives its id; null when the text of the rule is not there any more. */
function useCopy() {
  const client = useQueryClient()
  return async ({ id, source, name, rule: kept }: Version): Promise<string | null> => {
    const rule = (kept as RuleSpec | null | undefined) ?? (source?.startsWith('template:')
      ? (await fetchLibrary()).templates?.find((item) => `template:${item.id}` === source)?.rule : null)
    if (!rule) return null
    const copy = await createStrategy({ kind: 'rule', rule: { ...rule, name }, name })
    keepCopy(id, copy.id)
    // The list of this page as well, before he leaves it: it would not know the copy when he comes back, and take 我的规则 instead.
    await Promise.all([LIBRARY_KEY, RULES_KEY].map((queryKey) => client.invalidateQueries({ queryKey })))
    return copy.id
  }
}

/** The version as a file with exactly its text: the one there is, or a new copy. */
export function useFileOf(rules: ListedRule[]) {
  const copy = useCopy()
  return async (version: Version) => fileOfText(version, rules, copyOf(version)) ?? copy(version)
}

interface Edit { edit: () => void; busy: boolean; ready: boolean }
const Context = createContext<Edit | null>(null)

/** The latest of his rules in the editor, from the file it came from; without one a copy is put into his library first. */
export function EditRule({ rules, onEdited, children }: { rules: ListedRule[]; /** The file that is open in the editor now. */ onEdited: (rule: string) => void; children: ReactNode }) {
  const navigate = useNavigate()
  const copy = useCopy()
  const { state } = useMyRule()
  const [busy, setBusy] = useState(false)
  const version = state?.next ?? state?.rule ?? null
  const open = (file: string) => {
    onEdited(file)
    navigate(editorOf(file))
  }
  const edit = async () => {
    if (!version) return
    const file = fileToEdit(version, rules, copyOf(version))
    if (file) return open(file)
    setBusy(true)
    try {
      const made = await copy(version)
      if (made) return open(made)
      toast.warn(t('这条规则的原文已经不在你的文件里，没法直接打开。在编辑器里照着写一条就好：{sentence}', { sentence: version.sentence }))
      navigate('/backtest/write')
    } catch (exc) {
      toast.warn(t('打不开编辑器：{message}', { message: getApiErrorMessage(exc) }))
    } finally {
      setBusy(false)
    }
  }
  return <Context.Provider value={{ edit: () => void edit(), busy, ready: version !== null }}>{children}</Context.Provider>
}

/** [改规则]. Not there while no rule is in force. */
export function EditButton(props: Pick<ButtonProps, 'size' | 'variant' | 'className'>) {
  const { readOnlyReason } = useAppMode()
  const edit = useContext(Context)
  if (!edit?.ready) return null
  return <Button size="sm" {...props} loading={edit.busy} disabledReason={readOnlyReason} onClick={edit.edit}>{t('改规则')}</Button>
}
