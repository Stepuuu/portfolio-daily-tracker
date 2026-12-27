// The first thing on a result: what came out in one line, what that rests on, what must not be read into it, and what was looked at. The sentences are
// the service's; a doubt is amber and never red.
import { AlertTriangle } from 'lucide-react'
import { cx, numeric } from '@/components/ui'
import type { Trust } from '@/features/backtest/contract'
import { t } from '@/lib/i18n'
import { TrustChip } from '../shared/TrustPanel'
import { useSpace } from '../shared/space'

export function Verdict({ trust, honest }: { trust: Trust; honest: string[] }) {
  const phone = useSpace() === 'phone'
  return (
    <section aria-label={t('结论')} data-verdict={trust.verdict} className="min-w-0 px-4 py-3">
      <div className={cx('max-w-[62rem]', numeric)}>
        <p className="flex items-center gap-2 text-page font-semibold text-fg">
          {(trust.verdict === 'bad' || trust.verdict === 'warn') && <AlertTriangle size={18} aria-hidden className="shrink-0 text-warn" />}
          {trust.title}
        </p>
        <p className="mt-1 text-body text-fg">{trust.text}</p>
        {honest.map((sentence) => <p key={sentence} data-honest="" className="mt-1 text-table text-fg-2">{sentence}</p>)}
      </div>
      <div role="group" aria-label={t('每一项检查')} className={cx('relative mt-2.5 flex gap-1', phone ? '-mx-4 overflow-x-auto px-4 [scrollbar-width:none]' : 'flex-wrap')}>
        {trust.checks.map((check) => <TrustChip key={check.id} check={check} large={phone} />)}
      </div>
    </section>
  )
}
