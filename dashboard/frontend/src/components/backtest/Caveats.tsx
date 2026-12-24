// How far a result can be trusted, in full and never behind a click: the warnings in amber where the result begins,
// everything else as one numbered list after the first chart.
import { InlineAlert, Panel, cx, numeric } from '@/components/ui'
import type { Caveat } from '@/features/backtest/types'
import { t, tc } from '@/lib/i18n'

export function Warnings({ caveats }: { caveats: Caveat[] }) {
  if (!caveats.length) return null
  return (
    <section aria-label={t('需要注意')} className="min-w-0">
      <ul className="flex flex-col gap-2">
        {caveats.map((item, index) => (
          <li key={`${item.code}-${index}`} data-caveat={item.code}><InlineAlert tone="warn">{item.text}</InlineAlert></li>
        ))}
      </ul>
    </section>
  )
}

export function CaveatPanel({ caveats, warnings }: { caveats: Caveat[]; warnings: number }) {
  return (
    <Panel
      aria-label={t('可信度提醒')}
      title={t('可信度提醒')}
      description={caveats.length > 0 && <span className={numeric}>{warnings > 0 ? t('{count} 条；另有 {warnings} 条需要注意，写在最上面', { count: caveats.length, warnings }) : tc('caveats', '{count} 条', { count: caveats.length })}</span>}
    >
      {caveats.length === 0 ? <p className="text-table text-fg-3">{warnings > 0 ? t('除了最上面的 {warnings} 条，没有别的提醒。', { warnings }) : t('这次结果没有提醒。')}</p> : (
        <ol className={cx('grid min-w-0 gap-x-8 gap-y-2 text-table text-fg-2', numeric)}>
          {caveats.map((item, index) => (
            <li key={`${item.code}-${index}`} data-caveat={item.code} className="flex min-w-0 gap-2">
              <span aria-hidden className="w-5 shrink-0 text-right text-fg-3">{index + 1}.</span>
              <span className="min-w-0 break-words">{item.text}</span>
            </li>
          ))}
        </ol>
      )}
    </Panel>
  )
}
