// How far a result can be believed, in the service's words: one bold sentence, one line of facts, and a chip for each check that opens
// what was looked at. A doubt is amber and never red: red and green mean money here. What was not checked is said, not left out.
import { Link } from 'react-router-dom'
import { AlertTriangle, ArrowRight, Check, Loader2, Minus, type LucideIcon } from 'lucide-react'
import { Button, Popover, cx, focusRing, numeric } from '@/components/ui'
import type { Status, Trust } from '@/features/backtest/contract'
import { EMPTY_FORM3, withFix } from '@/features/backtest/form3'
import { STATUS_WORD } from '@/features/backtest/words3'
import { t } from '@/lib/i18n'
import { Dated } from './Dated'
import { useSpace } from './space'

const LOOK: Record<Status, { icon: LucideIcon; icon_: string; chip: string }> = {
  ok: { icon: Check, icon_: 'text-fg-2', chip: 'border-line text-fg-2' },
  warn: { icon: AlertTriangle, icon_: 'text-warn', chip: 'border-warn/50 text-fg' },
  bad: { icon: AlertTriangle, icon_: 'text-warn', chip: 'border-warn/50 bg-warn/10 font-medium text-fg' },
  unknown: { icon: Minus, icon_: 'text-fg-3', chip: 'border-line text-fg-3' },
  skipped: { icon: Minus, icon_: 'text-fg-3', chip: 'border-line text-fg-3' },
  running: { icon: Loader2, icon_: 'animate-spin text-fg-2 motion-reduce:animate-none', chip: 'border-line text-fg-2' },
}

export function StatusIcon({ status, size = 14 }: { status: Status; size?: number }) {
  const { icon: Icon, icon_ } = LOOK[status]
  return <Icon size={size} aria-hidden className={cx('shrink-0', icon_)} />
}

type CheckLine = Trust['checks'][number]
/** Evidence shown before the rest is counted. */
const SEEN = 8

export function TrustChip({ check, large = false }: { check: CheckLine; large?: boolean }) {
  const { title, status, text, evidence } = check
  return (
    <Popover
      label={title} className="w-[min(20rem,calc(100vw-16px))] p-4"
      trigger={(
        <button
          type="button" data-check={check.id} data-status={status}
          className={cx('inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-md border text-caption transition-colors duration-[120ms] hover:border-line-input', large ? 'h-9 px-3' : 'h-6 px-1.5', LOOK[status].chip, focusRing)}
        >
          <StatusIcon status={status} size={12} />
          {title}
          <span className={status === 'bad' ? undefined : 'sr-only'}>{status === 'bad' ? STATUS_WORD.bad : t('，{state}', { state: STATUS_WORD[status] })}</span>
        </button>
      )}
    >
      <div className="flex items-center justify-between gap-3">
        <p className="font-medium">{title}</p>
        <span className="inline-flex items-center gap-1 text-table text-fg-2"><StatusIcon status={status} />{STATUS_WORD[status]}</span>
      </div>
      <p className="mt-2 max-h-[40vh] overflow-auto text-table text-fg-2"><Dated text={text} /></p>
      {evidence.length > 0 && (
        <ul className={cx('mt-3 flex max-h-56 flex-col gap-1.5 overflow-auto border-t border-line pt-3 text-caption', numeric)}>
          {evidence.slice(0, SEEN).map((item, index) => (
            <li key={index} className="flex gap-3">
              {item.date && <span className="shrink-0 text-fg-3">{item.date}</span>}
              <span className="text-fg-2">{item.text}</span>
            </li>
          ))}
          {evidence.length > SEEN && <li className="text-fg-3">{t('还有 {count} 条', { count: evidence.length - SEEN })}</li>}
        </ul>
      )}
    </Popover>
  )
}

export interface TrustPanelProps {
  trust: Trust
  /** What would answer a check that was left out: a link after the sentence. */
  next?: { label: string; to: string } | null
  /** Makes up the checks of a record that were cut short. Nothing does it by itself: a record that is opened stays as it is. */
  onChecks?: { act: () => void; busy: boolean; disabledReason?: string } | null
  /** Runs it again with the change a check offers. */
  onFix?: (set: NonNullable<NonNullable<CheckLine['fix']>['set']>) => void
  className?: string
}

export function TrustPanel({ trust, next, onChecks, onFix, className }: TrustPanelProps) {
  const space = useSpace()
  const phone = space === 'phone'
  const bad = trust.verdict === 'bad'
  // A change the form cannot hold has no button: it would lead back to the same result.
  const fix = onFix ? trust.checks.find((check) => check.fix && withFix(EMPTY_FORM3, check.fix.set))?.fix ?? null : null
  return (
    <section aria-label={t('检查结果')} data-verdict={trust.verdict} className={cx('min-w-0', className)}>
      <div aria-live="polite" className={numeric}>
        <p className="flex items-center gap-1.5 text-title font-medium text-fg">
          {(bad || trust.verdict === 'warn') && <AlertTriangle size={16} aria-hidden className="shrink-0 text-warn" />}
          {trust.verdict === 'running' && <Loader2 size={16} aria-hidden className="shrink-0 animate-spin text-fg-2 motion-reduce:animate-none" />}
          {trust.title}
        </p>
        <p className="mt-0.5 text-table text-fg-2">
          {trust.text}
          {next && ' '}{next && <Link to={next.to} className={cx('inline-flex items-center gap-0.5 whitespace-nowrap rounded-sm text-accent hover:underline', focusRing)}>{next.label}<ArrowRight size={13} aria-hidden /></Link>}
        </p>
        {fix && <Button size="sm" className="mt-2" onClick={() => onFix?.(fix.set)}>{fix.label}</Button>}
        {onChecks && <Button size="sm" className="mt-2" loading={onChecks.busy} disabledReason={onChecks.disabledReason} tipAlign="start" onClick={onChecks.act}>{t('把检查做完')}</Button>}
      </div>
      <div
        role="group" aria-label={t('每一项检查')}
        // `relative`: the hidden words of the chips stay inside the strip that scrolls, or they widen the whole page.
        className={cx('relative mt-2 flex gap-1', phone ? '-mx-4 overflow-x-auto px-4 [scrollbar-width:none]' : 'flex-wrap')}
      >
        {trust.checks.map((check) => <TrustChip key={check.id} check={check} large={phone} />)}
      </div>
    </section>
  )
}
