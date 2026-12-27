// Prices from a file of one's own. The service reads the file first, with the names and encodings the import itself knows, and stores nothing:
// which columns it found, how many days, the newest three as they were understood, or what is wrong with it.
import { useRef, useState, type DragEvent } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { FileUp } from 'lucide-react'
import { Button, Dialog, Field, InlineAlert, Input, SegmentedControl, Skeleton, cx, focusRing, numeric } from '@/components/ui'
import { codeInName, columnsRead, inShares } from '@/features/backtest/bars3'
import type { CsvLook } from '@/features/backtest/contract'
import { BACKTEST_KEY, importBarsCsv, lookAtCsv, refusal, type CsvImportAnswer } from '@/services/backtest'
import { fmtQty } from '@/lib/format'
import { t } from '@/lib/i18n'

type Prices = 'none' | 'qfq' | 'hfq'
type Unit = 'shares' | 'lots'
const PRICES: { value: Prices; label: string }[] = [{ value: 'none', label: t('真实价格（不复权）') }, { value: 'qfq', label: t('前复权') }, { value: 'hfq', label: t('后复权') }]
const UNITS: { value: Unit; label: string }[] = [{ value: 'shares', label: t('股') }, { value: 'lots', label: t('手（100 股）') }]
const HEAD = [t('日期'), t('开盘'), t('最高'), t('最低'), t('收盘'), t('成交量（股）')]

export function ImportDialog({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: (ticker: string) => void }) {
  return (
    <Dialog open={open} onClose={onClose} title={t('导入 CSV')} closeOnBackdrop={false}
      description={t('一个文件放一只股票的日线，第一行写列名：日期、开盘、最高、最低、收盘、成交量，中文英文都认。Excel 里另存为 CSV 就行。')}>
      <ImportForm onClose={onClose} onDone={onDone} />
    </Dialog>
  )
}

/** What the service read in the file, or why it cannot take it. */
export function FileLook({ look, unit }: { look: CsvLook; unit: Unit }) {
  if (look.problem) return <InlineAlert tone="warn" title={t('这个文件还不能导入')}>{look.problem}</InlineAlert>
  return (
    <div className="flex flex-col gap-2">
      <div className="scroll-x">
        <table className={cx('w-full whitespace-nowrap text-table', numeric)}>
          <caption className="pb-1 text-left text-caption text-fg-3">{t('最近几天读成这样，和你的文件对一下：')}</caption>
          <thead><tr className="text-caption text-fg-3">{HEAD.map((name, at) => <th key={name} scope="col" className={cx('h-7 font-normal', at ? 'pl-3 text-right' : 'text-left')}>{name}</th>)}</tr></thead>
          <tbody>{inShares(look.sample, unit === 'lots' && !look.lots).map((row) => <tr key={row[0]} className="h-7 border-t border-line text-fg">{row.map((value, at) => <td key={HEAD[at]} className={at ? 'pl-3 text-right' : 'text-left'}>{at === 5 ? fmtQty(+value) : value}</td>)}</tr>)}</tbody>
        </table>
      </div>
      {columnsRead(look).map((text) => <p key={text} className="text-caption text-fg-3">{text}</p>)}
    </div>
  )
}

function ImportForm({ onClose, onDone }: { onClose: () => void; onDone: (ticker: string) => void }) {
  const client = useQueryClient()
  const input = useRef<HTMLInputElement>(null)
  const latest = useRef<File | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const [look, setLook] = useState<CsvLook | null>(null)
  const [reading, setReading] = useState(false)
  const [code, setCode] = useState('')
  const [prices, setPrices] = useState<Prices>('none')
  const [unit, setUnit] = useState<Unit>('shares')
  const [over, setOver] = useState(false)
  const [busy, setBusy] = useState(false)
  const [asked, setAsked] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const [answer, setAnswer] = useState<CsvImportAnswer | null>(null)

  const take = async (next: File | undefined) => {
    if (!next) return
    latest.current = next
    setFile(next)
    setProblem(null)
    setAnswer(null)
    setLook(null)
    setReading(true)
    setCode((old) => old || codeInName(next.name))
    try {
      const seen = await lookAtCsv(next)
      if (latest.current === next) setLook(seen)
    } catch (exc) {
      if (latest.current === next) setProblem(refusal(exc).message)
    } finally {
      if (latest.current === next) setReading(false)
    }
  }
  const drop = (event: DragEvent) => {
    event.preventDefault()
    setOver(false)
    void take(event.dataTransfer.files[0])
  }
  const send = async () => {
    setAsked(true)
    if (!file || !code.trim() || look?.problem) return
    setBusy(true)
    setProblem(null)
    try {
      const got = await importBarsCsv(file, code.trim().toUpperCase(), prices, unit === 'lots' && !look?.lots ? 'lots' : '')
      void client.invalidateQueries({ queryKey: BACKTEST_KEY })
      if (got.provisional_note) setAnswer(got)
      else onDone(got.symbol)
    } catch (exc) {
      setProblem(refusal(exc).message)
    } finally {
      setBusy(false)
    }
  }
  if (answer) {
    return (
      <div className="flex flex-col gap-4">
        <InlineAlert title={t('导入了 {rows} 天', { rows: fmtQty(answer.rows_imported) })}>{answer.provisional_note}</InlineAlert>
        <div className="flex justify-end"><Button variant="primary" onClick={() => onDone(answer.symbol)}>{t('看这只股票')}</Button></div>
      </div>
    )
  }
  const blocked = look?.problem ? t('文件有问题，先改好再选一次') : reading ? t('正在读文件') : undefined
  return (
    <div className="flex flex-col gap-4">
      {/* The value is taken away after each choice, so that the corrected file of the same name can be chosen again. */}
      <input ref={input} type="file" accept=".csv,.txt,text/csv" className="sr-only" tabIndex={-1} aria-hidden onChange={(event) => { void take(event.target.files?.[0]); event.target.value = '' }} />
      <button
        type="button" data-autofocus onClick={() => input.current?.click()} onDragOver={(event) => { event.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)} onDrop={drop}
        className={cx('flex min-h-24 flex-col items-center justify-center gap-1 rounded-lg border border-dashed border-line-input/60 px-4 py-4 text-center hover:border-line-input hover:bg-surface-2', over && 'border-accent bg-accent/10', focusRing)}
      >
        <FileUp size={18} aria-hidden className="text-fg-3" />
        <span className="max-w-full truncate text-body text-fg">{file ? file.name : t('把文件拖到这里，或点一下选择')}</span>
        {look && !look.problem && <span className={cx('text-table text-fg-2', numeric)}>{t('{rows} 天，{first} 至 {last}', { rows: fmtQty(look.rows), first: look.first, last: look.last })}</span>}
        {asked && !file && <span role="alert" className="text-table text-warn">{t('先选一个文件')}</span>}
      </button>
      {reading && <Skeleton className="h-28" />}
      {look && <FileLook look={look} unit={unit} />}
      <Field label={t('是哪只股票')} error={asked && !code.trim() ? t('填代码，例如 600519 或 AAPL') : undefined}>
        <Input value={code} onChange={(event) => setCode(event.target.value)} placeholder="600519" autoComplete="off" spellCheck={false} />
      </Field>
      <Field label={t('文件里的价格是')} hint={prices === 'none' ? t('分红和拆股另外下载，按真实价格回测。') : t('复权过的价格只能用来按同一种复权回测，不能按真实价格回测。')}>
        <SegmentedControl<Prices> value={prices} onChange={setPrices} options={PRICES} />
      </Field>
      {look && !look.problem && !look.lots && (
        <Field label={t('成交量的单位')} hint={t('国内软件导出的常常是手。上面的表按股显示。')}>
          <SegmentedControl<Unit> value={unit} onChange={setUnit} options={UNITS} />
        </Field>
      )}
      {problem && <InlineAlert tone="warn" title={t('没有导入')}>{problem}</InlineAlert>}
      <div className="flex justify-end gap-2"><Button onClick={onClose}>{t('取消')}</Button><Button variant="primary" loading={busy} disabledReason={blocked} tipAlign="end" onClick={() => void send()}>{t('导入')}</Button></div>
    </div>
  )
}
