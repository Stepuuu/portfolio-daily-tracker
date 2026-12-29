import { useState } from 'react'
import { Play } from 'lucide-react'
import { Button, Field, Input, Panel, SegmentedControl } from '@/components/ui'
import { useAppMode } from '@/components/shell/useAppMode'
import { draftOf, limits, modelName, parameters, parsed, type ModelParams, type Parameter } from '@/features/microstructure'
import { t } from '@/lib/i18n'

const titles: Record<Parameter, string> = {
  window: t('回看事件数'), horizon: t('预测步长'), threshold_bps: t('涨跌阈值'), epochs: t('每个模型的轮数'),
  fee_bps: t('单边手续费'), slippage_bps: t('单边滑点'), seed: t('随机种子'), confidence: t('做多概率门槛'),
}

export function Training({ initial, pending, submit }: {
  initial?: ModelParams; pending: boolean; submit: (params: ModelParams) => void
}) {
  const { readOnlyReason } = useAppMode()
  const [draft, setDraft] = useState(() => draftOf(initial))
  const { params, errors } = parsed(draft)
  const valid = Object.keys(errors).length === 0
  return (
    <Panel title={t('训练设置')} actions={<Button size="sm" variant="ghost" onClick={() => setDraft(draftOf())}>{t('恢复默认')}</Button>}>
      <form className="flex min-w-0 flex-col gap-3" onSubmit={(event) => {
        event.preventDefault()
        if (valid && !pending && !readOnlyReason) submit(params)
      }}>
        <SegmentedControl value={draft.model} ariaLabel={t('模型类型')}
          options={(['sequence', 'linear'] as const).map((value) => ({ value, label: modelName(value) }))}
          onChange={(model) => setDraft({ ...draft, model })} />
        <p className="text-caption text-fg-2">{draft.model === 'sequence'
          ? t('用嵌入向量和因果卷积学习事件顺序，同时训练线性模型做对照。')
          : t('用窗口均值和最后一笔的特征训练三分类逻辑回归。')}</p>
        <div className="grid min-w-0 grid-cols-2 gap-3 sm:grid-cols-4 xl:grid-cols-2">
          {parameters.map((key) => (
            <Field key={key} label={titles[key]} error={errors[key]}>
              <Input value={draft[key]} inputMode={limits[key][2] ? 'numeric' : 'decimal'} suffix={key.endsWith('_bps') ? 'bp' : undefined}
                onChange={(event) => setDraft({ ...draft, [key]: event.target.value })} />
            </Field>
          ))}
        </div>
        <p className="text-caption text-fg-2">{t('1 bp 等于 0.01%。若未来中间价的变动在正负阈值以内，标为持平。')}</p>
        <Button type="submit" variant="primary" icon={Play} disabled={!valid} loading={pending} disabledReason={readOnlyReason}>{t('开始训练')}</Button>
      </form>
    </Panel>
  )
}
