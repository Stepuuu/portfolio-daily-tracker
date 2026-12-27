import { InlineAlert, MethodNote, ScrollBox, StatStrip, cx, focusRing, numeric, touchArea } from '@/components/ui'
import { Sentence } from '@/components/trades/Sentence'
import { answerFigures, answerNotes, answerSentence, currencyLine, groundLine, mostlyUnjudged, notHisLine, readyStocks } from '@/features/trades/rule'
import { fmtAmount } from '@/lib/format'
import { t } from '@/lib/i18n'
import type { PartName, RuleCheckPayload } from '@/services/ruleCheck'
import { Method } from './Method'

/** The sentence with the amount, and one line on what it rests on. `coming`: prices are on their way and the figures will change. */
export function Answer({ data, coming }: { data: RuleCheckPayload; coming: boolean }) {
  const { quotes } = data
  const few = mostlyUnjudged(data, coming)
  const notHis = notHisLine(data)
  return (
    <>
      {coming && quotes.behind.length > 0 && (
        <InlineAlert tone="warn">{t('先算了 {ready} 只，还有 {left} 只在取行情；取好会自动重算，下面的数字还会变。', { ready: readyStocks(data), left: quotes.behind.length })}</InlineAlert>
      )}
      {few && <InlineAlert tone="warn">{few}</InlineAlert>}
      <div className="flex min-w-0 flex-col gap-1.5">
        <Sentence parts={answerSentence(data)} />
        <div className="flex flex-wrap items-baseline gap-x-2">
          <p data-ground="" className={cx('text-table text-fg-3', numeric)}>{groundLine(data, coming)}</p>
          <MethodNote label={t('怎么算的')}>
            <ScrollBox label={t('怎么算的')} className="max-h-[min(28rem,60vh)]">
              <ul className="flex flex-col gap-2">{answerNotes(data).map((note, index) => <li key={index}><Sentence parts={note} className="text-table leading-normal text-fg-2" /></li>)}</ul>
            </ScrollBox>
          </MethodNote>
          <Method within={data.within} mine={data.rule.kind === 'mine'} />
        </div>
        {notHis && <p data-not-his="" className={cx('text-table text-warn', numeric)}>{notHis}</p>}
      </div>
    </>
  )
}

/** The parts the amount of the sentence is made of, when there are several. */
export function Figures({ data, onPart }: { data: RuleCheckPayload; /** Shows the rows a part is made of. */ onPart: (part: PartName) => void }) {
  const figures = answerFigures(data)
  // Without a total the sums by currency are the figures there are; with one they are in the notes.
  const currencies = data.total.difference_cny === null ? currencyLine(data) : null
  if (figures.length < 2 && !currencies) return null
  return (
    <div className="flex min-w-0 flex-col gap-2">
      {figures.length > 1 && (
        <StatStrip
          ariaLabel={t('和完全照做的差额的几部分')}
          items={figures.map(({ part, label, value, note }) => ({
            label: <PartButton label={label} onClick={() => onPart(part)} />, note, tone: 'auto', value: fmtAmount(value, 'CNY', { signed: true }),
          }))}
        />
      )}
      {currencies && <p className="text-table text-fg-3">{currencies}</p>}
    </div>
  )
}

/** The name of a figure leads to the rows it is made of. */
function PartButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} className={cx('rounded-sm text-left underline decoration-fg-3/60 decoration-dotted underline-offset-4 hover:text-accent', touchArea, focusRing)}>
      {label}<span className="sr-only">{t('，看是哪些')}</span>
    </button>
  )
}
