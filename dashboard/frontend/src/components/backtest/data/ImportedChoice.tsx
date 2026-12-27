// The person's own prices of a stock and the download do not say the same. The download never takes the place of what he imported; until he
// has said which of the two counts, no backtest of the stock runs. His choice can be changed later (the menu of the stock).
import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Button, Dialog, InlineAlert, toast } from '@/components/ui'
import type { DataQuality } from '@/features/backtest/contract'
import { spaced } from '@/features/backtest/bars3'
import { t } from '@/lib/i18n'
import { BACKTEST_KEY, chooseImported, refusal, scaleVolume, type ImportedAnswer } from '@/services/backtest'
import { useUpdates } from './updates'

/** Tells the service, reads the stock again, and follows the download that begins when the imported rows go. */
export function useImportedChoice(ticker: string): { busy: ImportedAnswer['keep'] | null; choose: (keep: ImportedAnswer['keep']) => Promise<void> } {
  const client = useQueryClient()
  const { follow } = useUpdates()
  const [busy, setBusy] = useState<ImportedAnswer['keep'] | null>(null)
  const choose = async (keep: ImportedAnswer['keep']) => {
    setBusy(keep)
    try {
      const { job } = await chooseImported(ticker, keep)
      if (job) follow(job)
      await client.invalidateQueries({ queryKey: BACKTEST_KEY })
    } catch (exc) {
      toast.warn(t('没有换成：{problem}', { problem: refusal(exc).message }))
    } finally {
      setBusy(null)
    }
  }
  return { busy, choose }
}

export function ImportedChoice({ ticker, name, imported, readOnlyReason }: { ticker: string; name: string; imported: NonNullable<DataQuality['imported']>; readOnlyReason?: string }) {
  const { busy, choose } = useImportedChoice(ticker)
  const [asking, setAsking] = useState(false)
  // What the service advises is the main button, and stands last.
  const keeps = imported.can_keep !== false
  const advice = !keeps ? 'download' : imported.advice === undefined ? 'import' : imported.advice
  const buttons = [
    <Button key="download" size="sm" variant={advice === 'download' ? 'primary' : undefined} loading={busy === 'download'} disabledReason={readOnlyReason} tipAlign="end" onClick={() => setAsking(true)}>{t('换成下载的')}</Button>,
    keeps && <Button key="import" size="sm" variant={advice === 'import' ? 'primary' : undefined} loading={busy === 'import'} disabledReason={readOnlyReason} tipAlign="end" onClick={() => void choose('import')}>{t('用导入的')}</Button>,
  ]
  return (
    <div data-imported-choice="">
      <InlineAlert
        tone="warn" title={imported.can_keep === false ? t('你导入的行情不能当真实价格用') : t('你导入的行情和下载的不一样，要你选一份')}
        action={<>{advice === 'download' ? buttons.reverse() : buttons}</>}
      >
        {imported.text}
      </InlineAlert>
      <DownloadedInstead name={name} open={asking} busy={busy === 'download'} onClose={() => setAsking(false)} onDo={() => void choose('download').then(() => setAsking(false))} />
    </div>
  )
}

/** Asked before the imported rows go: they cannot be brought back but by importing them again. */
export function DownloadedInstead({ name, open, busy, onClose, onDo }: { name: string; open: boolean; busy: boolean; onClose: () => void; onDo: () => void }) {
  return (
    <Dialog
      open={open} onClose={onClose} size="sm" title={t('把{name}换成下载的行情？', { name: spaced(name) })}
      footer={<><Button data-autofocus onClick={onClose}>{t('取消')}</Button><Button variant="warn-outline" loading={busy} onClick={onDo}>{t('换成下载的')}</Button></>}
    >
      <p className="text-body text-fg-2">{t('你导入的这只股票的行情会删掉，再重新下载。以后想用回自己的，要再导入一次。')}</p>
    </Dialog>
  )
}

/** His volumes are a hundredth of the downloaded ones: lots, where the program counts shares. One click puts them right. */
export function VolumeUnit({ ticker, text, readOnlyReason }: { ticker: string; text: string; readOnlyReason?: string }) {
  const client = useQueryClient()
  const [busy, setBusy] = useState(false)
  const scale = async () => {
    setBusy(true)
    try {
      await scaleVolume(ticker)
      await client.invalidateQueries({ queryKey: BACKTEST_KEY })
      toast.success(t('成交量已经换算'))
    } catch (exc) {
      toast.warn(t('没有换成：{problem}', { problem: refusal(exc).message }))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div data-imported-volume="">
      <InlineAlert tone="warn" title={t('导入的成交量单位不对')} action={<Button size="sm" variant="primary" loading={busy} disabledReason={readOnlyReason} tipAlign="end" onClick={() => void scale()}>{t('换算成股')}</Button>}>{text}</InlineAlert>
    </div>
  )
}
