// Under the text: what is wrong, what the strategy wrote, what it traded, what was checked, and what one can use. It opens on what matters after a
// failure and otherwise stays where the person put it; it folds to its row of names.
import { useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { AlertTriangle, ChevronDown, ChevronUp } from 'lucide-react'
import { Badge, IconButton, Input, cx, focusRing, numeric } from '@/components/ui'
import { focusRingInset } from '@/components/ui/cx'
import { fmtMoney, toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import type { LogLine, Problem, RunResult3, Trade } from '@/features/backtest/contract'
import { EMPTY_WORDS, STATUS_WORD } from '@/features/backtest/words3'
import { t, tc } from '@/lib/i18n'
import { changeText, digitsOf, priceText } from '../shared/chartWords'
import { ProblemNote, placeText } from '../shared/ProblemNote'
import { useSpace } from '../shared/space'
import { StatusIcon } from '../shared/TrustPanel'
import type { PanelId } from './drafts'
import { ReferencePanel, type ReferencePanelProps } from './ReferencePanel'

export interface BottomPanelProps extends ReferencePanelProps {
  panel: PanelId
  folded: boolean
  onPanel: (panel: PanelId) => void
  onFold: (folded: boolean) => void
  /** Fills its place on a phone and cannot be folded. */
  whole?: boolean
  /** What the check says about the text as it is, and what stopped the last save or run. */
  problems: Problem[]
  stopped: Problem | null
  /** The log of the run that failed, or of the one on screen. */
  logs: LogLine[]
  dropped: number
  result: RunResult3 | null
  selected: number | null
  onSelect: (no: number | null) => void
  onProblem: (problem: Problem) => void
  onLine: ((line: number) => void) | null
}

export function BottomPanel(props: BottomPanelProps) {
  const { panel, folded, onPanel, onFold, whole = false, problems, stopped, logs, result } = props
  const wrong = problems.filter(({ level }) => level === 'error').length + (stopped && !problems.some((item) => sameProblem(item, stopped)) ? 1 : 0)
  const doubts = problems.filter(({ level }) => level === 'warning').length
  const checks = result?.trust.checks ?? []
  // As the sentence over the result counts them: those that were made, whatever they found.
  const made = checks.filter(({ status }) => status === 'ok' || status === 'warn' || status === 'bad').length
  const doubtful = checks.some(({ status }) => status === 'warn' || status === 'bad')
  const tabs: { id: PanelId; label: string; count?: string; warn?: boolean }[] = [
    { id: 'problems', label: t('问题'), count: wrong + doubts ? String(wrong + doubts) : undefined, warn: wrong > 0 },
    { id: 'log', label: t('日志'), count: logs.length ? String(logs.length) : undefined },
    { id: 'trades', label: tc('tab', '成交'), count: result ? String(result.trades.length) : undefined },
    { id: 'checks', label: tc('tab', '检查'), count: checks.length ? `${made}/${checks.length}` : undefined, warn: doubtful },
    { id: 'help', label: t('说明') },
  ]
  const refs = useRef<(HTMLButtonElement | null)[]>([])
  const onKey = (event: KeyboardEvent, index: number) => {
    const next = { ArrowRight: (index + 1) % tabs.length, ArrowLeft: (index + tabs.length - 1) % tabs.length, Home: 0, End: tabs.length - 1 }[event.key]
    if (next === undefined) return
    event.preventDefault()
    onPanel(tabs[next].id)
    refs.current[next]?.focus()
  }
  const shut = folded && !whole
  return (
    <section aria-label={t('问题、日志、成交、检查和说明')} className="flex h-full min-h-0 min-w-0 flex-col bg-surface">
      <div className="flex h-9 shrink-0 items-center gap-1 pl-2 pr-1.5 coarse:h-11">
        <div role="tablist" aria-label={t('下面看什么')} className="flex min-w-0 flex-1 items-center overflow-x-auto [scrollbar-width:none]">
          {tabs.map(({ id, label, count, warn }, index) => {
            const on = id === panel && !shut
            return (
              <button
                key={id} ref={(element) => { refs.current[index] = element }} type="button" role="tab" id={`write-tab-${id}`} aria-selected={on} aria-controls="write-panel" tabIndex={id === panel ? 0 : -1} onKeyDown={(event) => onKey(event, index)}
                onClick={() => { onPanel(id); onFold(false) }}
                className={cx('inline-flex h-7 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-md px-2 text-table transition-colors duration-[120ms] coarse:h-9', on ? 'bg-fg/[.08] font-medium text-fg' : 'text-fg-2 hover:text-fg', focusRingInset)}
              >
                {label}{count && <span className={cx('text-caption', numeric, warn ? 'font-medium text-warn' : 'text-fg-3')}>{count}</span>}
              </button>
            )
          })}
        </div>
        {!whole && <IconButton icon={shut ? ChevronUp : ChevronDown} size="sm" label={shut ? t('打开下面的面板') : t('收起下面的面板')} tipAlign="end" onClick={() => onFold(!folded)} />}
      </div>
      {!shut && (
        <div id="write-panel" role="tabpanel" aria-labelledby={`write-tab-${panel}`} className="min-h-0 flex-1 overflow-auto border-t border-line [overscroll-behavior:contain]">
          {panel === 'problems' && <Problems {...props} />}
          {panel === 'log' && <Log {...props} />}
          {panel === 'trades' && <Trades {...props} />}
          {panel === 'checks' && <Checks result={result} />}
          {panel === 'help' && <ReferencePanel {...props} />}
        </div>
      )}
    </section>
  )
}

const sameProblem = (a: Problem, b: Problem) => a.message === b.message && a.line === b.line && a.path === b.path
const Nothing = ({ children }: { children: ReactNode }) => <p className="px-4 py-3 text-table text-fg-3">{children}</p>

function Problems({ problems, stopped, logs, onProblem, onLine }: BottomPanelProps) {
  // A failure of a run says more than a line: the day, the calls that led there and the log before it.
  const failed = stopped && (stopped.bar_date !== null || stopped.frames.length > 1) ? stopped : null
  const list = [...(stopped && !failed && !problems.some((item) => sameProblem(item, stopped)) ? [stopped] : []), ...problems]
  if (!failed && !list.length) return <Nothing>{t('没有发现问题。写的时候会随时检查，保存和试跑时再检查一遍。')}</Nothing>
  return (
    <>
      {failed && <ProblemNote problem={failed} logs={logs} onLine={onLine ?? undefined} className="px-4 py-3" />}
      <ul className={cx(failed && list.length > 0 && 'border-t border-line')}>
        {list.map((problem, index) => (
          <li key={index}>
            <button type="button" onClick={() => onProblem(problem)} className={cx('flex w-full min-w-0 items-start gap-2 px-4 py-1.5 text-left text-table hover:bg-surface-2', focusRingInset)}>
              <AlertTriangle size={14} aria-hidden className={cx('mt-[3px] shrink-0', problem.level === 'error' ? 'text-warn' : 'text-fg-3')} />
              <span className="min-w-0 flex-1">
                <span className="text-fg">{problem.message}</span>{problem.hint && <span className="text-fg-2"> {problem.hint}</span>}
              </span>
              <span className={cx('shrink-0 text-caption text-fg-3', numeric)}>{problem.level === 'warning' && `${t('提醒')}${problem.line === null ? '' : ' · '}`}{placeText(problem)}</span>
            </button>
          </li>
        ))}
      </ul>
    </>
  )
}

const MOST = 400

function Log({ logs, dropped, onLine }: BottomPanelProps) {
  const [query, setQuery] = useState('')
  if (!logs.length) return <Nothing>{EMPTY_WORDS.log}</Nothing>
  const wanted = query.trim().toLowerCase()
  const found = wanted ? logs.filter(({ text, date }) => text.toLowerCase().includes(wanted) || date?.includes(wanted)) : logs
  return (
    <>
      <div className="sticky top-0 z-[1] flex items-center gap-3 bg-surface px-4 py-1.5 text-caption text-fg-3">
        <Input size="sm" type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder={t('找日志或日期')} aria-label={t('找日志或日期')} className="w-44" />
        {wanted !== '' && <span className={numeric}>{t('{count} 行', { count: found.length })}</span>}
        {dropped > 0 && <span className="truncate">{t('还有 {count} 行太多，没有留下', { count: dropped })}</span>}
      </div>
      <ul className={cx('pb-2 text-table', numeric)}>
        {found.slice(0, MOST).map((item, index) => (
          <li key={index} className="flex min-w-0 items-baseline gap-3 px-4 py-0.5 hover:bg-surface-2">
            <span className="w-20 shrink-0 text-fg-3">{item.date ?? '—'}</span>
            <span className={cx('min-w-0 flex-1 [overflow-wrap:anywhere]', item.level === 'warn' ? 'text-warn' : 'text-fg')}>{item.text}</span>
            {item.line !== null && (onLine
              ? <button type="button" onClick={() => onLine(item.line!)} className={cx('shrink-0 rounded-sm text-caption text-fg-3 hover:text-fg hover:underline', focusRing)}>{t('第 {line} 行', { line: item.line })}</button>
              : <span className="shrink-0 text-caption text-fg-3">{t('第 {line} 行', { line: item.line })}</span>)}
          </li>
        ))}
      </ul>
      {found.length > MOST && <Nothing>{t('只列出前 {most} 行，用上面的查找缩小范围。', { most: MOST })}</Nothing>}
    </>
  )
}

/** `least`: the least room in which the column is shown. */
const COLUMNS: { id: string; head: string; left?: boolean; least: 'phone' | 'mid' | 'wide'; cell: (trade: Trade, currency: string) => ReactNode; className?: string }[] = [
  { id: 'buy', head: tc('trades', '买入'), left: true, least: 'phone', cell: (trade) => trade.buy_date },
  { id: 'buy_price', head: tc('trades', '买价'), least: 'mid', className: 'text-fg-2', cell: (trade, currency) => priceText(trade.buy_price, digitsOf(currency, undefined)) },
  { id: 'sell', head: tc('trades', '卖出'), left: true, least: 'phone', cell: (trade) => trade.sell_date ?? <Badge>{t('还拿着')}</Badge> },
  { id: 'sell_price', head: tc('trades', '卖价'), least: 'mid', className: 'text-fg-2', cell: (trade, currency) => priceText(trade.sell_price, digitsOf(currency, undefined)) },
  { id: 'days', head: tc('trades', '天数'), least: 'phone', className: 'text-fg-2', cell: (trade) => trade.days },
  { id: 'return', head: tc('core', '收益'), least: 'phone', cell: (trade) => <Gain text={changeText(trade.return)} /> },
  { id: 'pnl', head: tc('trades', '盈亏'), least: 'wide', cell: (trade, currency) => <Gain text={fmtMoney(trade.pnl, currency, { digits: 0, signed: true })} /> }, // exact-ok: whole units for reading; the full result has every digit
  { id: 'why', head: tc('trades', '为什么卖'), left: true, least: 'phone', className: 'text-fg-2', cell: (trade) => trade.exit_reason_zh },
]
const Gain = ({ text }: { text: string }) => <span className={pnlTextClass(toneOf(text))}>{text}</span>

function Trades({ result, selected, onSelect }: BottomPanelProps) {
  const space = useSpace()
  if (!result) return <Nothing>{t('试跑以后，这里列出每一笔买卖。')}</Nothing>
  const { trades, currency } = result
  if (!trades.length) return <Nothing>{t('一次都没有买入')}</Nothing>
  const columns = COLUMNS.filter(({ least }) => least === 'phone' || space === 'wide' || (space === 'mid' && least === 'mid'))
  const place = (index: number, left?: boolean) => cx('pl-3', left ? 'text-left' : 'text-right', index === columns.length - 1 && 'w-full pl-4 pr-4')
  return (
    <table className={cx('w-full whitespace-nowrap text-table', numeric)}>
      <caption className="sr-only">{t('每一笔交易，点一行在图上看')}</caption>
      <thead>
        <tr className="h-7 text-caption text-fg-3">
          <th scope="col" className="sticky top-0 z-[1] bg-surface pl-4 text-left font-normal">#</th>
          {columns.map(({ id, head, left }, index) => <th key={id} scope="col" className={cx('sticky top-0 z-[1] bg-surface font-normal', place(index, left))}>{head}</th>)}
        </tr>
      </thead>
      <tbody>
        {trades.map((trade) => {
          const on = trade.no === selected
          return (
            <tr key={trade.no} aria-selected={on} onClick={() => onSelect(on ? null : trade.no)} className={cx('h-7 cursor-pointer border-t border-line hover:bg-surface-2 coarse:h-11', on && 'bg-accent/10 hover:bg-accent/10')}>
              <th scope="row" className="pl-4 text-left font-normal text-fg-3">
                <button type="button" aria-label={t('在图上看第 {no} 笔', { no: trade.no })} onClick={(event) => { event.stopPropagation(); onSelect(on ? null : trade.no) }} className={cx('rounded-sm', focusRing)}>{trade.no}</button>
              </th>
              {columns.map(({ id, left, cell, className }, index) => <td key={id} className={cx(place(index, left), className)}>{cell(trade, currency)}</td>)}
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}

function Checks({ result }: { result: RunResult3 | null }) {
  if (!result) return <Nothing>{t('试跑以后，这里会列出每一项检查：行情有没有缺、账对不对得上、有没有用到以后的数据。')}</Nothing>
  return (
    <ul className={cx('text-table', numeric)}>
      {result.trust.checks.map(({ id, status, title, text, evidence }) => (
        <li key={id} data-check={id} data-status={status} className="grid grid-cols-[16px_4.5rem_minmax(0,1fr)] items-start gap-x-2 border-t border-line px-4 py-1.5 first:border-t-0">
          <span className="mt-[3px]"><StatusIcon status={status} /><span className="sr-only">{STATUS_WORD[status]}</span></span>
          <span className="font-medium text-fg">{title}</span>
          <span className="text-fg-2">
            {text}
            {evidence.length > 0 && <span className="block text-caption text-fg-3">{evidence.slice(0, 3).map(({ date, text: said }) => [date, said].filter(Boolean).join(' ')).join(t('；'))}</span>}
          </span>
        </li>
      ))}
    </ul>
  )
}
