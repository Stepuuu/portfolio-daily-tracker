// AI 解读: optional, asked for with a button, written in the background (POST /runs/{id}/reflect, then
// pollReflection on GET /runs/{id}?include_result=false every 2 s, bounded). It is the model's reading of
// the numbers above, labelled as such; its text is shown as plain text, never as markup.
import { Sparkles } from 'lucide-react'
import { Badge, Button, InlineAlert, Panel } from '@/components/ui'
import { plainReading } from '@/features/backtest/result'
import type { ReflectionView } from './hooks'
import { t } from '@/lib/i18n'

export interface ReflectionProps {
  view: ReflectionView
  starting: boolean
  onStart: () => void
}

export function Reflection({ view, starting, onStart }: ReflectionProps) {
  const result = view.result
  const pending = view.status === 'pending'
  return (
    <Panel
      aria-label={t('AI 解读')}
      title={(
        <span className="flex flex-wrap items-center gap-2">
          {t('AI 解读')}
          <Badge tone="warn">{t('模型的看法，不是事实')}</Badge>
          {result?.source === 'rules' && <Badge>{t('按规则生成（没有用模型）')}</Badge>}
        </span>
      )}
      actions={view.status !== 'completed' && (
        <Button size="sm" icon={Sparkles} loading={starting || pending} onClick={onStart}>
          {view.status === 'failed' || view.status === 'timeout' ? t('再生成一次') : t('生成 AI 解读')}
        </Button>
      )}
    >
     <div className="flex min-w-0 flex-col gap-3">
      <p className="text-table text-fg-3">{t('只根据上面的结果数字写成，可能说错；判断以上面的数字和提醒为准。不会自动生成。')}</p>
      {pending && <p role="status" className="text-body text-fg-2">{t('解读生成中，可以先看上面的结果…')}</p>}
      {(view.status === 'failed' || view.status === 'timeout') && <InlineAlert tone="warn">{view.message ?? t('解读没有生成')}</InlineAlert>}
      {view.status === 'completed' && result && (
        <div className="flex min-w-0 flex-col gap-3">
          {result.analysis && <p className="whitespace-pre-wrap break-words text-body text-fg-2">{plainReading(result.analysis)}</p>}
          {(result.lessons ?? []).length > 0 && (
            <div>
              <h3 className="text-table font-medium text-fg-2">{t('要点')}</h3>
              <ul className="mt-1 list-disc pl-5 text-body text-fg-2">
                {(result.lessons ?? []).map((item, index) => <li key={index} className="break-words">{plainReading(item)}</li>)}
              </ul>
            </div>
          )}
          {(result.improvements ?? []).length > 0 && (
            <div>
              <h3 className="text-table font-medium text-fg-2">{t('可以再检验的地方')}</h3>
              <ul className="mt-1 list-disc pl-5 text-body text-fg-2">
                {(result.improvements ?? []).map((item, index) => <li key={index} className="break-words">{plainReading(item)}</li>)}
              </ul>
            </div>
          )}
        </div>
      )}
     </div>
    </Panel>
  )
}
