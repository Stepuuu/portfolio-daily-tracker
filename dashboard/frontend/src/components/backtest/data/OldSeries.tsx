// Prices that an earlier version of the program stored in another way. Nothing reads them any more, so their stocks are missing from the list:
// said above it, with one button that downloads them again and one that deletes the old rows. Nothing is deleted without being asked for.
import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Button, Dialog, InlineAlert, cx, numeric, toast } from '@/components/ui'
import type { Catalog } from '@/features/backtest/contract'
import { codeOf } from '@/features/backtest/bars3'
import { fmtQty } from '@/lib/format'
import { t } from '@/lib/i18n'
import { CATALOG_KEY, deleteOldSeries, refusal } from '@/services/backtest'
import { useUpdates } from './updates'

/** Names shown beside the line; the dialog has all of them. */
const NAMED = 8

export function OldSeries({ note, old, blocked, readOnlyReason }: {
  note: NonNullable<Catalog['old_note']>
  old: NonNullable<Catalog['old']>
  /** Why nothing can be downloaded now. */
  blocked?: string
  readOnlyReason?: string
}) {
  const client = useQueryClient()
  const { start } = useUpdates()
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  const remove = async () => {
    setBusy(true)
    try {
      await deleteOldSeries()
      await client.invalidateQueries({ queryKey: CATALOG_KEY })
      setAsking(false)
      toast.success(t('已经删掉旧版本的行情'))
    } catch (exc) {
      toast.warn(t('没有删掉：{problem}', { problem: refusal(exc).message }))
    } finally {
      setBusy(false)
    }
  }
  const waiting = old.filter(({ stored }) => !stored)
  const names = waiting.slice(0, NAMED).map(({ ticker, name }) => name ?? codeOf(ticker)).join(t('、'))
  return (
    <div data-old="">
      <InlineAlert
        tone={note.again > 0 ? 'warn' : 'info'}
        action={(
          <>
            <Button size="sm" variant="ghost" disabledReason={readOnlyReason} tipAlign="end" onClick={() => setAsking(true)}>{t('删除旧行情')}</Button>
            {note.again > 0 && <Button size="sm" disabledReason={blocked} tipAlign="end" onClick={() => void start('old')}>{t('重新下载')}</Button>}
          </>
        )}
      >
        <p>{note.text}</p>
        {names && <p className="text-table text-fg-3">{waiting.length > NAMED ? t('{list} 等 {count} 只', { list: names, count: waiting.length }) : names}</p>}
      </InlineAlert>
      <Dialog
        open={asking} onClose={() => setAsking(false)} size="sm" title={t('删掉旧版本的行情？')}
        footer={<><Button data-autofocus onClick={() => setAsking(false)}>{t('取消')}</Button><Button variant="warn-outline" loading={busy} onClick={() => void remove()}>{t('删掉')}</Button></>}
      >
        <p className="text-body text-fg-2">{t('这 {rows} 根日线是旧版本留下的，没有页面再读它。删掉以后不能恢复；列表里的行情、你导入的行情和保存过的回测都不受影响。', { rows: fmtQty(note.rows) })}</p>
        <ul className={cx('mt-3 max-h-56 overflow-y-auto border-t border-line text-table', numeric)}>
          {old.map(({ ticker, name, first, last }) => (
            <li key={ticker} className="flex min-w-0 items-baseline justify-between gap-3 border-b border-line py-1">
              <span className="min-w-0 truncate text-fg">{name ?? codeOf(ticker)}{name && <span className="ml-2 text-fg-3">{codeOf(ticker)}</span>}</span>
              <span className="shrink-0 text-fg-3">{t('{from} 至 {to}', { from: first, to: last })}</span>
            </li>
          ))}
        </ul>
      </Dialog>
    </div>
  )
}
