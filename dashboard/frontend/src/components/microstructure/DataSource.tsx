import { useRef, useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { Download, FileUp } from 'lucide-react'
import { Badge, Button, Dialog, Field, InlineAlert, Panel, ScrollBox, Select, buttonClass, cx, numeric } from '@/components/ui'
import { useAppMode } from '@/components/shell/useAppMode'
import { LIMIT, eventWarning, mappingProblem, optional, readColumns, required } from '@/features/microstructure'
import { fmtNumber, fmtQty } from '@/lib/format'
import { t } from '@/lib/i18n'
import { getApiErrorMessage } from '@/services/api'
import { templateUrl, upload, type Dataset } from '@/services/microstructure'

const labels: Record<string, string> = {
  ticker: t('证券代码'), timestamp: t('事件时间'), event: t('事件类型'), side: t('方向'), price: t('价格'), size: t('数量'),
  bid: t('买一价'), ask: t('卖一价'), sequence: t('事件序号'), bid_size: t('买一量'), ask_size: t('卖一量'),
}

export function ImportDialog({ onClose, onImported }: { onClose: () => void; onImported: (data: Dataset) => void }) {
  const { readOnlyReason } = useAppMode()
  const [file, setFile] = useState<File>()
  const [error, setError] = useState('')
  const [columns, setColumns] = useState<string[]>([])
  const [mapping, setMapping] = useState<Record<string, string>>({})
  const sequence = useRef(0)
  const mutation = useMutation({
    mutationFn: (source: File) => upload(source, mapping),
    onSuccess: onImported,
  })
  const issue = file && mappingProblem(mapping)
  async function inspect(source?: File) {
    const token = ++sequence.current
    setFile(undefined)
    setColumns([])
    setError('')
    mutation.reset()
    if (!source) return
    if (source.size > LIMIT || !source.size) return setError(t('请选择非空且不超过 16 MiB 的 CSV。'))
    try {
      const bytes = new Uint8Array(await source.slice(0, 32768).arrayBuffer())
      const first = bytes.subarray(0, bytes.indexOf(10) < 0 ? bytes.length : bytes.indexOf(10))
      const utf8 = new TextDecoder().decode(first)
      const header = readColumns(utf8.includes('\uFFFD') ? new TextDecoder('gb18030', { fatal: true }).decode(first) : utf8)
      if (token !== sequence.current) return
      if (!header.length) return setError(t('表头为空、格式错误或列名重复。'))
      setColumns(header)
      setMapping(Object.fromEntries([...required, ...optional].map((key) => [key, header.find((name) => name.toLowerCase() === key) ?? ''])))
      setFile(source)
    } catch {
      if (token === sequence.current) setError(t('读不到文件，请重新选择。'))
    }
  }
  return (
    <Dialog open onClose={() => !mutation.isPending && onClose()} title={t('导入逐笔数据')} size="lg"
      footer={<>
        <Button onClick={onClose} disabled={mutation.isPending}>{t('取消')}</Button>
        <Button variant="primary" onClick={() => { if (file && !readOnlyReason && !issue) mutation.mutate(file) }}
          disabled={!file || !!issue} loading={mutation.isPending} disabledReason={readOnlyReason}>{t('确认导入')}</Button>
      </>}>
      <div className="flex min-w-0 flex-col gap-4">
        <p className="text-table text-fg-2">{t('每份文件只含一只证券，按事件先后排列。使用交易所当地时间，盘口取该事件发生后的买一和卖一。相同时间的事件需提供递增序号。')}</p>
        <div className="flex flex-wrap items-center gap-3">
          <a className={buttonClass({ size: 'sm' })} href={templateUrl} download="events.csv"><Download size={15} />{t('下载模板')}</a>
          <span className="text-caption text-fg-3">{t('UTF-8 或 GB18030 编码，最多 10 万行、16 MiB。仅上传行情数据，请去掉账户和个人信息。')}</span>
        </div>
        <Field label={t('逐笔 CSV 文件')}>
          <input type="file" accept=".csv,text/csv" disabled={!!readOnlyReason || mutation.isPending} onChange={(e) => void inspect(e.target.files?.[0])}
            className="block w-full min-w-0 rounded-md border border-line-input p-2 text-table file:mr-2 file:rounded file:border-0 file:bg-surface-2 file:px-2 file:py-1.5 file:text-fg" />
        </Field>
        <p className="text-caption text-fg-2">{t('事件填 add、trade、cancel，方向填 buy、sell，成交方向按主动方。时间示例 2026-01-05 09:30:00.001。')}</p>
        {file && (
          <fieldset className="grid min-w-0 grid-cols-2 gap-3 sm:grid-cols-3" disabled={mutation.isPending}>
            <legend className="mb-2 font-medium">{t('匹配文件列')}</legend>
            {[...required, ...optional].map((key) => (
              <Field key={key} label={labels[key]} required={required.includes(key)}>
                <Select value={mapping[key]} onChange={(e) => setMapping({ ...mapping, [key]: e.target.value })}
                  options={[{ value: '', label: required.includes(key) ? t('请选择') : t('忽略此列') }, ...columns.map((name) => ({ label: name, value: name }))]} />
              </Field>
            ))}
          </fieldset>
        )}
        {(issue || error || mutation.isError) && <InlineAlert tone="warn">{issue || error || getApiErrorMessage(mutation.error)}</InlineAlert>}
      </div>
    </Dialog>
  )
}

const kind = { add: t('申报'), trade: t('成交'), cancel: t('撤单') }
export function Source({ data }: { data: Dataset }) {
  return (
    <Panel title={data.ticker} data-micro-tape="" actions={<Badge tone={data.synthetic ? 'warn' : 'neutral'}>{data.synthetic ? t('合成示例') : t('已导入')}</Badge>}>
      <div className="flex min-w-0 flex-col gap-3 text-table">
        <p className={cx(numeric, 'break-words text-fg-2')}>{data.start} — {data.end}</p>
        <div className="flex flex-wrap gap-x-5 gap-y-2">
          {(['add', 'trade', 'cancel'] as const).map((event) => (
            <span key={event} className="text-fg-2">{kind[event]} <b className={cx(numeric, 'font-medium text-fg')}>{fmtQty(data.types[event])}</b></span>
          ))}
          <span>{t('{count} 个交易时段', { count: fmtQty(data.sessions) })}</span>
        </div>
        {data.warnings.map((warning) => <InlineAlert key={warning} tone="warn">{eventWarning(warning)}</InlineAlert>)}
        <details>
          <summary className="cursor-pointer py-1 text-accent">{t('查看事件与 Token 编码')}</summary>
          <p className="my-2 text-caption text-fg-2">{t('每行对应一笔事件。模型读取按时间排序的编码和数值特征，预测之后的买卖中间价方向。')}</p>
          <ScrollBox label={t('逐笔预览')} className="max-h-64">
            <table className={cx(numeric, 'w-full whitespace-nowrap text-right text-caption')}>
              <thead><tr className="border-b border-line text-fg-3">
                {['timestamp', 'event', 'side', 'price', 'size', 'bid', 'ask', 'token'].map((key) =>
                  <th key={key} className="px-1.5 py-2 font-normal first:pl-0 first:text-left">{labels[key] ?? 'Token'}</th>)}
              </tr></thead>
              <tbody>{data.preview.map((row, index) => (
                <tr key={index} className="border-b border-line [&>td]:px-1.5 [&>td]:py-2">
                  <td className="!pl-0 text-left">{row.timestamp}</td><td>{kind[row.event]}</td><td>{row.side === 'buy' ? t('买') : t('卖')}</td>
                  <td>{fmtNumber(row.price, { exact: true })}</td><td>{fmtQty(row.size)}</td><td>{fmtQty(row.bid)}</td><td>{fmtQty(row.ask)}</td>
                  <td>{row.token} · {row.token_id}</td>
                </tr>
              ))}</tbody>
            </table>
          </ScrollBox>
        </details>
      </div>
    </Panel>
  )
}

export function UploadButton({ open }: { open: () => void }) {
  const { readOnlyReason } = useAppMode()
  return <Button size="sm" icon={FileUp} onClick={open} disabledReason={readOnlyReason}>{t('导入 CSV')}</Button>
}
