import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Button, cx, numeric } from '@/components/ui'
import { useAppMode } from '@/components/shell/useAppMode'
import { answerText, ends, sentences, standing } from '@/features/myRule/rule'
import { beijingToday, dayWords } from '@/lib/days'
import { t } from '@/lib/i18n'
import { getApiErrorMessage } from '@/services/api'
import type { Answerable, AnswerCode, RuleRequest } from '@/services/myRule'
import { useAnswer } from './useMyRule'

/** A quiet button that still looks like one beside plain text. */
export const LINK = 'text-accent hover:text-accent'

export interface ReasonsProps extends Answerable {
  subject: string
  /** What the words answer: 还拿着，是因为：. */
  lead?: string
  /** What it is about, for a screen reader: the buttons are the same for every trade. */
  about: string
  /** Another way out, beside the words. */
  more?: ReactNode
  /** Of a request that is open: what makes it speak again after 想好了. */
  wakes?: string | null
  /** It has done so: what he said then is told, and he is asked anew. */
  again?: RuleRequest['again']
  className?: string
}

/** 当时怎么想的: one click says it, another takes it back. Never asked for twice, and never a form. */
export function Reasons({ subject, options, answers, lead, about, more, wakes, again, className }: ReasonsProps) {
  const { readOnlyReason } = useAppMode()
  const { mutate, isPending, variables, error } = useAnswer()
  const [open, setOpen] = useState(false)
  // Said just now: the button that takes it back is where the words were, and the keyboard stays there.
  const [said, setSaid] = useState(false)
  const back = useRef<HTMLButtonElement>(null)
  const today = beijingToday()
  const before = again ? standing({ answers }) : null
  const last = before ? null : standing({ answers })
  useEffect(() => { if (said && last) back.current?.focus({ preventScroll: true }) }, [said, last?.code])
  const say = (code: AnswerCode | null) => mutate({ subject, code }, { onSuccess: () => { setOpen(false); setSaid(code !== null) } })
  const choosing = !last || open
  const quiet = Boolean(wakes) && ends(subject, last)
  const told = answers.map((answer) => answerText(answer, today)).join(t('；'))
  return (
    <div role="group" aria-label={t('{about}：当时怎么想的', { about })} data-reasons={subject} className={cx('flex min-w-0 flex-col gap-1 text-table', className)}>
      {before && <p data-said-before="" className={cx('text-fg-3', numeric)}>{t('上次（{day}）：{label}。', { day: dayWords(before.on, today), label: before.label })}</p>}
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5">
        {last && !choosing && (
          <>
            <span role="status" className={cx('text-fg-2', numeric)}>
              {quiet ? sentences(t('{reason}。', { reason: told }), wakes) : told}
            </span>
            {quiet ? <Button ref={back} size="sm" variant="ghost" className={LINK} loading={isPending} disabledReason={readOnlyReason} onClick={() => say(null)}>{t('继续提醒')}</Button>
              : said ? <Button ref={back} size="sm" variant="ghost" className={LINK} loading={isPending} disabledReason={readOnlyReason} onClick={() => say(null)}>{t('撤销')}</Button>
              : <Button size="sm" variant="ghost" className={LINK} disabledReason={readOnlyReason} onClick={() => setOpen(true)}>{t('改')}</Button>}
          </>
        )}
        {choosing && (
          <>
            {lead && options.length > 1 && <span className="text-fg-2">{lead}</span>}
            {options.map(({ code, label }) => (
              <Button
                key={code} size="sm" aria-pressed={last ? last.code === code : undefined} className={cx(last?.code === code && 'border-accent text-accent')}
                loading={isPending && variables.code === code} disabled={isPending} disabledReason={readOnlyReason} onClick={() => (last?.code === code ? setOpen(false) : say(code))}
              >
                {label}
              </Button>
            ))}
            {last && <Button size="sm" variant="ghost" className={LINK} disabled={isPending} disabledReason={readOnlyReason} onClick={() => say(null)}>{t('撤销')}</Button>}
          </>
        )}
        {more}
      </div>
      {error && <p role="alert" className="text-warn">{t('没有记下：{message}', { message: getApiErrorMessage(error) })}</p>}
    </div>
  )
}
