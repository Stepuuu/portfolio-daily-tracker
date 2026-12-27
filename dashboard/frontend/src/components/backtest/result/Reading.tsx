// A model's reading of the figures, asked for with a button and never made by itself. It is labelled as an opinion, and its text is shown as
// plain text, never as markup.
import { useEffect } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Sparkles } from 'lucide-react'
import { Button, InlineAlert } from '@/components/ui'
import type { RunSnapshot3 } from '@/features/backtest/contract'
import { plainReading } from '@/features/backtest/result'
import { runPageKey } from '@/services/backtest'
import { t } from '@/lib/i18n'
import { useReflection, type ReflectionView } from '../hooks'
import { Part } from './parts'

export function Reading({ snapshot }: { snapshot: RunSnapshot3 }) {
  const id = snapshot.run_id
  const client = useQueryClient()
  const { view, starting, start } = useReflection(id, snapshot.reflection)
  const { status, result } = view
  // Kept with the result, so that opening the run again shows it.
  useEffect(() => {
    if (status !== 'completed' || !result) return
    client.setQueryData<RunSnapshot3>(runPageKey(id), (old) => old && { ...old, reflection: { status, result, message: null } })
  }, [client, id, status, result])
  return <ReadingPart view={view} starting={starting} onStart={start} />
}

export function ReadingPart({ view: { status, result, message }, starting, onStart }: { view: ReflectionView; starting: boolean; onStart: () => void }) {
  const failed = status === 'failed' || status === 'timeout'
  return (
    <Part
      title={t('AI 解读')} note={result?.source === 'rules' ? t('按规则生成（没有用模型）') : t('模型的看法，不是事实')}
      actions={status !== 'completed' && (
        <Button size="sm" icon={Sparkles} loading={starting || status === 'pending'} onClick={onStart}>{failed ? t('再生成一次') : t('生成 AI 解读')}</Button>
      )}
    >
      {status === 'none' && <p className="text-table text-fg-2">{t('让模型把上面的数字写成几句话，再说说还能检验什么。')}</p>}
      {status === 'pending' && <p role="status" className="text-table text-fg-2">{t('正在写，大约半分钟。可以先看别的。')}</p>}
      {failed && <InlineAlert tone="warn">{message ?? t('解读没有生成')}</InlineAlert>}
      {status === 'completed' && result && (
        <div className="grid gap-x-10 gap-y-4 text-body text-fg-2 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
          {result.analysis && <p className="max-w-prose whitespace-pre-wrap [overflow-wrap:anywhere]">{plainReading(result.analysis)}</p>}
          <div className="flex min-w-0 flex-col gap-4">
            <Points title={t('要点')} items={result.lessons} />
            <Points title={t('可以再检验的地方')} items={result.improvements} />
          </div>
        </div>
      )}
    </Part>
  )
}

function Points({ title, items = [] }: { title: string; items?: string[] }) {
  return items.length === 0 ? null : (
    <div>
      <h3 className="text-table font-medium text-fg">{title}</h3>
      <ul className="mt-1 list-disc pl-4 text-table [overflow-wrap:anywhere]">{items.map((item, index) => <li key={index}>{plainReading(item)}</li>)}</ul>
    </div>
  )
}
