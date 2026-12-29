import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { Download, ScanLine } from 'lucide-react'
import { useAppMode } from '@/components/shell/useAppMode'
import { Button, ChartFrame, Field, InlineAlert, Panel, ScrollBox, Select, StatStrip, TimeSeries, buttonClass, cx, numeric, type SeriesLine } from '@/components/ui'
import { datasetName, modelName } from '@/features/microstructure'
import { axisNumber, fmtNumber, fmtPct, fmtQty } from '@/lib/format'
import { t } from '@/lib/i18n'
import { getApiErrorMessage } from '@/services/api'
import { exportUrl, predict, type Dataset, type Metrics, type Report, type Run } from '@/services/microstructure'

const directions = [t('下跌'), t('持平'), t('上涨')]
const ratio = (value: number) => fmtPct(value, { ratio: true, digits: 1 })
const table = cx(numeric, 'w-full text-table whitespace-nowrap text-right [&_tr]:border-b [&_tr]:border-line [&_th]:font-normal [&_th]:text-fg-2 [&_th]:py-2 [&_td]:py-2 [&_td]:pl-3 [&_th]:pl-3 [&_tr>*:first-child]:pl-0 [&_tr>*:first-child]:text-left')

function Evaluation({ report }: { report: Report }) {
  const chosen = report.sequence ?? report.linear
  const rows: [string, Metrics, number?][] = [
    [t('多数类基准'), report.majority],
    [modelName('linear'), report.linear.test, report.linear.best_epoch],
  ]
  if (report.sequence) rows.push([modelName('sequence'), report.sequence.test, report.sequence.best_epoch])
  const lines: SeriesLine[] = [
    { id: 'train', label: t('训练集'), values: chosen.history.map((row) => row.train_loss), tone: 'own' },
    { id: 'validation', label: t('验证集'), values: chosen.history.map((row) => row.validation_loss), tone: 'benchmark' },
  ]
  return (
    <Panel title={t('测试集对比')} description={t('最优轮次由验证集损失决定。测试集保留到最后，作为独立检验。')}>
      <ScrollBox label={t('测试集对比')}>
        <table className={table}>
          <thead><tr><th>{t('模型')}</th><th>{t('准确率')}</th><th>{t('宏平均 F1')}</th><th>{t('对数损失')}</th><th>{t('最优轮次')}</th></tr></thead>
          <tbody>{rows.map(([name, metrics, epoch]) => (
            <tr key={name} className={epoch && name === modelName(report.model) ? 'bg-surface-2 font-medium' : undefined}>
              <td>{name}</td><td>{ratio(metrics.accuracy)}</td><td>{fmtNumber(metrics.macro_f1, { digits: 3 })}</td>
              <td>{fmtNumber(metrics.log_loss, { digits: 3 })}</td><td>{epoch ?? '—'}</td>
            </tr>
          ))}</tbody>
        </table>
      </ScrollBox>
      <p className="mt-2 text-caption text-fg-2">{t('多数类基准始终预测训练集最常见的方向。宏平均 F1 对三个方向等权，对数损失越小越好。')}</p>
      <details className="mt-3">
        <summary className="cursor-pointer text-table text-accent">{t('查看时序划分、损失和混淆矩阵')}</summary>
        <p className="my-3 text-table text-fg-2">{t('事件按时间分为 60% 训练、20% 验证、20% 测试。在 {total} 个样本中，移除了 {count} 个跨边界样本。', {
          total: fmtQty(report.samples), count: fmtQty(report.purged),
        })}</p>
        {(['train', 'validation', 'test'] as const).map((key, index) => {
          const part = report.split[key]
          return <div key={key} className="mb-3 flex flex-wrap justify-between gap-x-3 text-table">
            <span>{[t('训练集'), t('验证集'), t('测试集')][index]} · {fmtQty(part.count)}</span>
            <span className="text-fg-2">{part.labels.map((count, i) => directions[i] + ' ' + fmtQty(count)).join(' · ')}</span>
            <span className={cx(numeric, 'w-full break-words text-caption text-fg-3')}>{part.from} — {part.to}</span>
          </div>
        })}
        <ChartFrame title={t('每轮损失')} legend={lines} height={150} readoutFigures={2}>
          <TimeSeries label={t('每轮损失')} dates={chosen.history.map((row) => String(row.epoch))} formatStep={(s) => s}
            lines={lines} formatAxis={(value) => fmtNumber(value, { digits: 3 })} />
        </ChartFrame>
        <h3 className="mt-3 text-table font-medium">{modelName(report.model)} · {t('测试集混淆矩阵')}</h3>
        <ScrollBox label={t('测试集混淆矩阵')}>
          <table className={table}>
            <thead><tr><th>{t('实际 / 预测')}</th>{directions.map((label) => <th key={label}>{label}</th>)}</tr></thead>
            <tbody>{chosen.test.confusion.map((row, i) => (
              <tr key={i}><th>{directions[i]}</th>{row.map((count, j) => <td key={j} className={i === j ? 'font-medium text-accent' : ''}>{fmtQty(count)}</td>)}</tr>
            ))}</tbody>
          </table>
        </ScrollBox>
      </details>
    </Panel>
  )
}

function Simulation({ report }: { report: Report }) {
  const { simulation: sim, params } = report
  const lines: SeriesLine[] = [{ id: 'net', label: t('扣费后收益'), values: sim.curve.map((row) => row.return_pct), tone: 'own' }]
  return (
    <Panel title={t('测试集做多模拟')} description={t('预测方向为上涨且概率至少为 {confidence} 时，按下一笔的卖一价买入，按第 {horizon} 笔的买一价卖出。交易不重叠。', {
      confidence: ratio(params.confidence), horizon: params.horizon,
    })}>
      {sim.trades ? <>
        <StatStrip items={[
          { label: t('扣费后收益'), value: fmtPct(sim.return_pct, { signed: true }), tone: 'auto' },
          { label: t('扣费前收益'), value: fmtPct(sim.gross_return_pct, { signed: true }) },
          { label: t('平仓最大回撤'), value: fmtPct(sim.max_drawdown_pct) },
          { label: t('交易次数'), value: fmtQty(sim.trades), note: sim.win_rate == null ? undefined : t('胜率 {rate}', { rate: ratio(sim.win_rate) }) },
        ]} />
        <ChartFrame title={t('平仓累计收益')} legend={lines} height={150} readoutFigures={1}>
          <TimeSeries label={t('平仓累计收益')} dates={sim.curve.map((row) => row.time)} formatStep={(s) => s} markStep={(s) => s.slice(11, 19)}
            lines={lines} formatAxis={(value) => axisNumber(value) + '%'} />
        </ChartFrame>
      </> : <p className="my-2 text-table">{t('测试集没有满足入场条件的信号，未发生模拟交易。')}</p>}
      <p className="mt-2 text-caption text-fg-2">{t('已计入买卖价差，买卖各扣手续费 {fee} bp、滑点 {slip} bp。未模拟排队成交、可用数量及交易制度限制。', {
        fee: params.fee_bps, slip: params.slippage_bps,
      })}</p>
    </Panel>
  )
}

export function Results({ run, report, datasets }: { run: Run; report: Report; datasets: Dataset[] }) {
  const { readOnlyReason } = useAppMode()
  const [target, setTarget] = useState(run.dataset_id)
  const choices = datasets.filter((item) => item.ticker === run.ticker && item.synthetic === run.synthetic)
  const prediction = useMutation({ mutationFn: (id: string) => predict(run.id, id) })
  const result = prediction.data ?? (target === run.dataset_id && !prediction.isError ? report.latest : null)
  return (
    <>
      <Evaluation report={report} />
      <Simulation report={report} />
      <Panel title={t('用已训练模型预测')} description={t('选取同一证券，使用文件末尾的完整窗口。时间以文件为准。')}
        actions={!readOnlyReason && <a className={buttonClass({ size: 'sm' })} href={exportUrl(run.id)} download><Download size={15} />{t('导出模型')}</a>}>
        <div className="flex min-w-0 flex-wrap items-end gap-2">
          <div className="min-w-0 flex-auto">
            <Field label={t('预测数据')}>
              <Select value={target} disabled={prediction.isPending} onChange={(e) => { prediction.reset(); setTarget(e.target.value) }}
                options={choices.map((item) => ({ value: item.id, label: datasetName(item) }))} />
            </Field>
          </div>
          <Button icon={ScanLine} disabledReason={readOnlyReason} loading={prediction.isPending} onClick={() => prediction.mutate(target)}>{t('预测最新一笔')}</Button>
        </div>
        {prediction.isError && <InlineAlert tone="warn">{getApiErrorMessage(prediction.error)}</InlineAlert>}
        {result ? <div className="mt-4" aria-live="polite">
          <p className="mb-2 text-table text-fg-2">{result.time} · {t('第 {horizon} 笔预测为{direction}', { horizon: result.horizon, direction: directions[result.direction] })}</p>
          <StatStrip items={directions.map((label, index) => ({ label, value: ratio(result.probabilities[index]) }))} />
        </div> : target === run.dataset_id && !prediction.isError && <p className="mt-2 text-table text-fg-2">{t('最后一个时段不足一个窗口，请选择更长的序列。')}</p>}
      </Panel>
    </>
  )
}
