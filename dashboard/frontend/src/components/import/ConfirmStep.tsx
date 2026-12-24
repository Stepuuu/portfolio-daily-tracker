// 4 确认: the batch's ledger proposal in the shared ProposalReview (the same review as every ledger change),
// confirmed or discarded here. After confirmation: the receipt, the next batch if any, and at the end what
// this import booked with links to 流水 and 持仓与成本.
import { useLayoutEffect, useRef } from 'react'
import { Link } from 'react-router-dom'
import { ArrowLeft, CheckCircle2, FileCheck2, FileUp } from 'lucide-react'
import { Button, InlineAlert, Panel, Skeleton, buttonClass, cx, numeric } from '@/components/ui'
import { language, t } from '@/lib/i18n'
import { confirmedEvents, proposeState } from '@/features/import/flow'
import type { Failure } from '@/features/import/errors'
import type { ImportSession } from '@/features/import/types'
import type { Proposal, Receipt } from '@/features/ledger/types'
import { NO_PROPOSAL, ProposalReview, ProposalReviewActions } from '@/components/ledger/ProposalReview'
import { FailureAlert } from './Notices'
import { useImportReview, type FlowFailure } from './useImport'

export interface ConfirmStepProps {
  session: ImportSession
  /** The batch's proposal; null while it loads or when nothing is waiting. */
  proposal: Proposal | null
  loadingProposal: boolean
  /** "第 1/3 批". */
  batchLabel: string | null
  onConfirmed: (receipt: Receipt) => void
  onWithdrawn: (failure: Failure) => void
  onDiscarded: () => void
  onBack: () => void
  onNextBatch: () => void
  proposing: boolean
  proposeFailure: FlowFailure | null
  onReload: () => void
  onRestart: () => void
}

function Summary({ session, onRestart }: { session: ImportSession; onRestart: () => void }) {
  const counts = session.counts
  const parts = [
    t('已导入 {count} 行', { count: counts.imported ?? 0 }),
    counts.skipped ? t('跳过 {count} 行', { count: counts.skipped }) : null,
    counts.review ? t('需处理 {count} 行（没有入账）', { count: counts.review }) : null,
    counts.possible_duplicate ? t('可能重复 {count} 行（没有勾选）', { count: counts.possible_duplicate }) : null,
  ].filter(Boolean)
  return (
    <section aria-label={t('导入结果')} className="flex flex-col gap-3 rounded-md border border-line px-4 py-4">
      <p className="flex items-center gap-2 text-title text-fg">
        <CheckCircle2 size={20} aria-hidden className="text-accent" />
        {t('导入完成')}
      </p>
      <p className={cx('text-body text-fg-2', numeric)}>
        {t('这次导入共入账 {events} 笔（{batches} 批）。{rows}。', { events: confirmedEvents(session), batches: session.batches.confirmed, rows: parts.join(' · ') })}
      </p>
      <div className="flex flex-wrap gap-2">
        <Link to="/ledger" className={buttonClass({ variant: 'primary' })}>{t('查看流水')}</Link>
        <Link to="/ledger/positions" className={buttonClass()}>{t('持仓与成本')}</Link>
        <Button variant="ghost" icon={FileUp} onClick={onRestart}>{t('导入另一个文件')}</Button>
      </div>
    </section>
  )
}

export function ConfirmStep({
  session, proposal, loadingProposal, batchLabel, onConfirmed, onWithdrawn, onDiscarded, onBack, onNextBatch, proposing,
  proposeFailure, onReload, onRestart,
}: ConfirmStepProps) {
  const review = useImportReview(proposal ?? NO_PROPOSAL, session.id, { onConfirmed, onWithdrawn, onDiscarded })
  const confirmRef = useRef<HTMLButtonElement>(null)
  const ready = proposal !== null && !review.done
  useLayoutEffect(() => {
    if (ready) confirmRef.current?.focus()
  }, [ready, proposal?.id])
  const next = session.batches.next
  const nextState = proposeState(session)
  // Right after 确认入账 the session is read again; until then it still lists this proposal as pending.
  const settled = !proposal || session.batches.pending?.proposal_id !== proposal.id
  const over = settled && (review.done || !proposal)
  const finished = over && next === null && session.batches.confirmed > 0

  return (
    <Panel
      title={review.done ? t('已入账') : t('确认入账')}
      description={batchLabel ? (review.done ? batchLabel
        : t('{batch} · 确认后才写入账本；之后的批次在这一批确认后准备。', { batch: batchLabel })) : undefined}
      actions={!review.done && <Button size="sm" variant="ghost" icon={ArrowLeft} onClick={onBack}>{t('回到预览')}</Button>}
    >
      <div className="flex flex-col gap-4">
        {proposal ? (
          <>
            <ProposalReview proposal={review.proposal} review={review} />
            {!review.done && (
              <div className="flex flex-wrap justify-end gap-2">
                <ProposalReviewActions ref={confirmRef} review={review} discardLabel={t('放弃这份预览')} />
              </div>
            )}
          </>
        ) : loadingProposal ? (
          <div role="status" aria-label={t('正在读取入账预览')} className="flex flex-col gap-3">
            <Skeleton lines={2} />
            <Skeleton h={120} />
          </div>
        ) : !finished && next === null ? (
          <InlineAlert tone="info" title={t('没有等待确认的入账预览')} action={<Button size="sm" onClick={onBack}>{t('回到预览')}</Button>}>
            {t('在“预览与去重”里生成下一批的入账预览。')}
          </InlineAlert>
        ) : null}

        {over && !loadingProposal && next !== null && (
          <InlineAlert
            tone="info"
            className={language() === 'en' ? 'flex-wrap' : undefined}   // the English button is wide: below the text on a phone
            title={t('还有 {count} 批没有入账', { count: session.batches.remaining_batches })}
            action={(
              <Button size="sm" variant="primary" icon={FileCheck2} loading={proposing}
                disabled={!nextState.allowed} title={nextState.reason ?? undefined} onClick={onNextBatch}>
                {nextState.label}
              </Button>
            )}
          >
            {nextState.reason ?? t('上一批已入账，下一批按日期顺序继续。')}
          </InlineAlert>
        )}
        {proposeFailure && <FailureAlert failure={proposeFailure} onAgain={onNextBatch} onReload={onReload} />}
        {finished && <Summary session={session} onRestart={onRestart} />}
      </div>
    </Panel>
  )
}
