// What the compared runs were made with where it is not the same, a column to each run. What nobody chose (it follows from the stock or the
// method) and what is the same in all of them are a line each that opens.
import type { ReactNode } from 'react'
import { ScrollBox, cx, focusRing, numeric } from '@/components/ui'
import type { Overlay } from '@/features/backtest/contract'
import { sharedSettings, splitDifferences } from '@/features/backtest/records'
import { t } from '@/lib/i18n'
import { SHEET } from '../shared/edge'
import { LookKey } from '../shared/ChartReadout'
import { NONE } from './figures'
import { lookOf } from './OverlayChart'

export function DifferenceTable({ overlay, names }: { overlay: Overlay; names: string[] }) {
  const shared = sharedSettings(overlay.runs)
  const { chosen, follows } = splitDifferences(overlay)
  return (
    <section aria-label={t('哪里不一样')} className={SHEET}>
      <h2 className="text-title text-fg">{t('哪里不一样')}</h2>
      {chosen.length === 0 ? <p className="mt-1 text-table text-fg-2">{t('选的设定都一样。')}</p> : <Rows runs={overlay.runs} names={names} differences={chosen} />}
      {follows.length > 0 && (
        <Folded title={t('另外 {count} 项跟着股票或方法变', { count: follows.length })}><Rows runs={overlay.runs} names={names} differences={follows} /></Folded>
      )}
      {shared.length > 0 && (
        <Folded title={t('另外 {count} 项设定都一样', { count: shared.length })}>
          <dl className={cx('mt-2 grid gap-x-8 gap-y-1 text-table [grid-template-columns:repeat(auto-fill,minmax(15rem,1fr))]', numeric)}>
            {shared.map(({ label, text }, at) => <div key={at} className="flex justify-between gap-3 border-b border-line py-1"><dt className="shrink-0 text-fg-3">{label}</dt><dd className="text-right text-fg">{text}</dd></div>)}
          </dl>
        </Folded>
      )}
    </section>
  )
}

/** A date is not broken at its hyphens. */
const whole = (text: string): ReactNode => text.split(/(\d{4}-\d{2}-\d{2})/).map((part, index) => (index % 2 ? <span key={index} className="whitespace-nowrap">{part}</span> : part))

function Folded({ title, children }: { title: string; children: ReactNode }) {
  return (
    <details className="mt-2">
      <summary className={cx('w-fit cursor-pointer rounded-sm text-table text-fg-3 hover:text-fg-2', focusRing)}>{title}</summary>
      {children}
    </details>
  )
}

function Rows({ runs, names, differences }: { runs: Overlay['runs']; names: string[]; differences: Overlay['differences'] }) {
  return (
    <ScrollBox label={t('哪里不一样')} className="mt-1">
      <table data-differences="" className={cx('text-table', numeric)}>
        <thead>
          <tr className="h-7 align-bottom text-caption">
            <th scope="col" className="min-w-[6rem] pr-6 text-left font-normal text-fg-3 max-sm:min-w-[3.5rem] max-sm:pr-3">{t('设定')}</th>
            {runs.map((run, index) => (
              <th key={run.run_id} scope="col" className="min-w-[7rem] max-w-[14rem] pr-6 text-left font-normal text-fg-2 max-sm:min-w-0 max-sm:max-w-[6.5rem] max-sm:pr-3"><span className="flex items-center gap-1.5 max-sm:flex-col max-sm:items-start max-sm:gap-0.5"><LookKey look={lookOf(index)} /><span className="max-w-full sm:truncate" title={names[index]}>{names[index]}</span></span></th>
            ))}
          </tr>
        </thead>
        <tbody>
          {differences.map(({ label, values }, at) => (
            <tr key={at} className="border-t border-line align-top">
              <th scope="row" className="py-1.5 pr-6 text-left font-normal text-fg-2 max-sm:pr-3 sm:whitespace-nowrap">{label}</th>
              {runs.map((run, index) => <td key={run.run_id} className={cx('max-w-[14rem] break-words py-1.5 pr-6 max-sm:pr-3', values[index] === null ? 'text-fg-3' : 'text-fg')}>{whole(values[index] ?? NONE)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </ScrollBox>
  )
}
