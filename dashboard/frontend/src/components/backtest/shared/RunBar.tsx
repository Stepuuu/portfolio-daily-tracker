// The bar over every result: what the run is made with on the left, what can be done with it on the right, 运行 always at the same place.
// ⌘↵ or Ctrl+Enter runs from anywhere on the page. On a phone it is two lines of text with 改 and 运行, and 改 opens every control.
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { AlertTriangle, GitCompareArrows, MoreHorizontal, Play, Square, Star } from 'lucide-react'
import { Button, Dialog, Field, IconButton, Popover, Select, buttonClass, cx, focusRing, numeric } from '@/components/ui'
import { useLatest } from '@/components/ui/hooks'
import { focusRingInset } from '@/components/ui/cx'
import { toneOf } from '@/lib/format'
import { pnlTextClass } from '@/lib/pnlColor'
import type { RunSnapshot3 } from '@/features/backtest/contract'
import type { RunMark } from '@/features/backtest/draft'
import { amountText, changedSettings3, paramShown, periodText } from '@/features/backtest/form3'
import { t, tc } from '@/lib/i18n'
import { FrameBar } from './BacktestFrame'
import { CapitalChip, MethodChips, PeriodChip, SettingsChip, StockChip, methodWord } from './chips'
import { changeText } from './chartWords'
import { AccountFields, CapitalField, ParamField, PeriodField, StockField, chooseMethod } from './RunFields'
import { RunLine } from './RunState'
import { useSpace } from './space'
import { barNote, type RunControl } from './useRunControl'

export interface RunBarProps {
  control: RunControl
  /** Why the page's run failed, which the page says itself: not said twice. */
  said?: string | null
  /** A run is being made: 运行 becomes 停止, and how far it is (its snapshot; null while it starts) stands beside it. */
  running?: boolean
  snapshot?: RunSnapshot3 | null
  onStop?: () => void
  /** The run before the one on screen, and whether its line is on the chart. */
  previous?: { mark: RunMark | null; on: boolean; toggle: () => void } | null
  /** Where 对比 leads; left out when there is no result to compare. */
  compareHref?: string | null
  star?: { on: boolean; toggle: () => void; disabledReason?: string } | null
}

/** Not on an Apple keyboard: Ctrl. */
const COMMAND = typeof navigator !== 'undefined' && /mac|iphone|ipad/i.test(navigator.platform) ? '⌘' : 'Ctrl+'

function RunButton({ control, running, onStop, short = false }: Pick<RunBarProps, 'control' | 'running' | 'onStop'> & { short?: boolean }) {
  if (running) return <Button icon={short ? undefined : Square} onClick={onStop} className={short ? undefined : 'min-w-[5.25rem]'}>{t('停止')}</Button>
  return (
    <Button
      variant="primary" icon={short ? undefined : Play} loading={control.starting} onClick={() => control.run()} disabledReason={control.blocked ?? undefined} tipAlign="end"
      title={control.blocked ? undefined : t('运行（{keys}）', { keys: `${COMMAND}↵` })} className={short ? undefined : 'min-w-[5.25rem]'}
    >
      {t('运行')}
    </Button>
  )
}

function Previous({ mark, on, toggle }: { mark: RunMark; on: boolean; toggle: () => void }) {
  const gain = changeText(mark.total_return)
  return (
    <button
      type="button" aria-pressed={on} onClick={toggle} title={t('{title}。点一下把它的净值画到图上。', { title: mark.title })}
      className={cx('inline-flex h-7 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-md px-2 text-table text-fg-2 hover:bg-fg/[.06] hover:text-fg coarse:h-9', on && 'bg-surface-3 text-fg ring-1 ring-inset ring-line-input', numeric, focusRing)}
    >
      <svg aria-hidden width={12} height={8}><line x1={0} x2={12} y1={4} y2={4} strokeWidth={2} className="stroke-chart-2" /></svg>
      {t('上一次')}<span className={pnlTextClass(toneOf(gain))}>{gain}</span>
    </button>
  )
}

function StarButton({ on, toggle, disabledReason }: NonNullable<RunBarProps['star']>) {
  return <IconButton icon={Star} size="sm" label={on ? t('取消收藏') : t('收藏')} aria-pressed={on} disabledReason={disabledReason} tipSide="bottom" onClick={toggle} className={cx(on && 'text-accent [&_svg]:fill-current')} />
}

const MENU = cx('flex h-8 w-full items-center gap-2 rounded-md px-2 text-left text-body text-fg hover:bg-surface-2 disabled:text-fg-3 coarse:h-11', focusRingInset)

/** 对比 and 收藏 where there is no room for them in the bar. */
function MoreMenu({ compareHref, star }: Pick<RunBarProps, 'compareHref' | 'star'>) {
  if (!compareHref && !star) return null
  return (
    <Popover align="end" label={t('更多操作')} className="p-1" trigger={<IconButton icon={MoreHorizontal} label={t('更多操作')} size="sm" tipSide="bottom" />}>
      {(close) => (
        <>
          {compareHref && <Link to={compareHref} className={MENU}><GitCompareArrows size={14} aria-hidden />{tc('verb', '对比')}</Link>}
          {star && (
            <button type="button" disabled={Boolean(star.disabledReason)} className={MENU} onClick={() => { star.toggle(); close() }}>
              <Star size={14} aria-hidden className={cx(star.on && 'fill-current text-accent')} />{star.on ? t('取消收藏') : t('收藏')}
            </button>
          )}
          {star?.disabledReason && <p className="max-w-56 px-2 pb-1 text-caption text-fg-3">{star.disabledReason}</p>}
        </>
      )}
    </Popover>
  )
}

export function RunBar({ control, said = null, running = false, snapshot = null, onStop, previous, compareHref, star }: RunBarProps) {
  const space = useSpace()
  const [editing, setEditing] = useState(false)
  const act = useLatest(() => { if (!running && !control.blocked) control.run() })
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Enter' || !(event.metaKey || event.ctrlKey) || event.defaultPrevented || event.isComposing) return
      event.preventDefault()
      act.current()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [act])

  const label = t('回测的设定和操作')
  if (space === 'phone') {
    return (
      <>
        <FrameBar label={label} className="h-14">
          {running ? <div className="min-w-0 flex-1"><RunLine snapshot={snapshot} /></div> : <PhoneSummary control={control} />}
          {!running && <MoreMenu compareHref={compareHref} star={star} />}
          <Button onClick={() => setEditing(true)}>{t('改')}</Button>
          <RunButton control={control} running={running} onStop={onStop} short />
        </FrameBar>
        <BarNote control={control} said={said} />
        <PhoneDialog control={control} open={editing} onClose={() => setEditing(false)} />
      </>
    )
  }
  const wide = space === 'wide'
  return (
    <>
      <FrameBar label={label}>
        {/* What does not fit fades at the right edge, so the row is seen to go on. */}
        <div className="relative flex min-w-0 flex-1 items-center gap-2 overflow-x-auto py-1 pr-6 [mask-image:linear-gradient(to_right,#000_calc(100%-24px),transparent)] [scrollbar-width:none]">
          <StockChip control={control} />
          <MethodChips control={control} room={(wide ? 36 : 28) - (previous?.mark ? 11 : 0) - (running ? 8 : 0)} />
          <PeriodChip control={control} />
          <CapitalChip control={control} />
          <SettingsChip control={control} />
        </div>
        {running && <RunLine snapshot={snapshot} />}
        {!running && previous?.mark && <Previous mark={previous.mark} on={previous.on} toggle={previous.toggle} />}
        {running ? null : wide ? (
          <>
            {compareHref && <Link to={compareHref} className={buttonClass({ variant: 'ghost', size: 'sm' })}><GitCompareArrows size={14} aria-hidden />{tc('verb', '对比')}</Link>}
            {star && <StarButton {...star} />}
          </>
        ) : <MoreMenu compareHref={compareHref} star={star} />}
        <RunButton control={control} running={running} onStop={onStop} />
      </FrameBar>
      <BarNote control={control} said={said} />
    </>
  )
}

/** What has to be known before running, on one line under the bar, with the remedy the service offers. */
export function BarNote({ control, said = null }: { control: RunControl; said?: string | null }) {
  const found = barNote(control)
  if (!found || found.text === said) return null
  const { text, note, fixed } = found
  return (
    <div role="alert" className="-mx-4 border-b border-line bg-surface md:-mx-6">
      <div className="flex min-h-9 items-center gap-2 bg-warn/10 px-4 py-1 text-table text-fg md:px-6">
        <AlertTriangle size={14} aria-hidden className="shrink-0 text-warn" />
        <span className="min-w-0">{text}</span>
        {note?.fix && fixed && <Button size="sm" onClick={() => control.set(fixed)}>{note.fix.label}</Button>}
      </div>
    </div>
  )
}

function PhoneSummary({ control }: { control: RunControl }) {
  const { form, method, currency, changed, usual } = control
  const code = form.ticker.split(':')[1] ?? form.ticker
  const numbers = (method?.params ?? []).map((param) => paramShown(param, form.params)).filter(Boolean).slice(0, 4).join('/')
  return (
    <div className="min-w-0 flex-1">
      <p className="flex items-baseline gap-1.5 whitespace-nowrap text-body">
        <span className="truncate font-medium text-fg">{form.ticker ? form.name ?? code : t('还没有选股票')}</span>
        {form.name && <span className={cx('text-table text-fg-3', numeric)}>{code}</span>}
        {changed.size > 0 && <span className="rounded bg-accent/10 px-1 text-caption text-fg">{t('已改')}</span>}
      </p>
      {/* A part there is no room for is left out whole: the second line of this row is not shown. */}
      <p className={cx('flex h-4 flex-wrap overflow-hidden text-caption text-fg-2', numeric)}>
        {[[methodWord(control), numbers].filter(Boolean).join(' '), periodText(form), amountText(form, currency, usual)].map((part, at) => <span key={at} className="max-w-full truncate whitespace-pre">{at > 0 && ' · '}{part}</span>)}
      </p>
    </div>
  )
}

/** Every control at once, on a phone. */
function PhoneDialog({ control, open, onClose }: { control: RunControl; open: boolean; onClose: () => void }) {
  const navigate = useNavigate()
  const { form, library, method, errors } = control
  const own = changedSettings3(form)
  const go = () => { onClose(); control.run() }
  return (
    <Dialog
      open={open} onClose={onClose} title={t('回测设定')}
      footer={(
        <>
          <Button onClick={onClose}>{t('好了')}</Button>
          <Button variant="primary" icon={Play} disabledReason={control.blocked ?? undefined} tipAlign="end" onClick={go}>{t('运行')}</Button>
        </>
      )}
    >
      <div className="flex flex-col gap-4">
        <Field label={t('股票')} error={errors.ticker}><StockField control={control} /></Field>
        <Field label={t('方法')} hint={method?.summary} error={errors.method ?? control.libraryProblem}>
          <Select value={form.method?.id ?? ''} placeholder={t('选一个方法')} onChange={(event) => { const item = library.find(({ id }) => id === event.target.value); if (item) chooseMethod(control, item) }}>
            {library.map((item) => <option key={item.id} value={item.id} disabled={item.problem !== null}>{item.name}</option>)}
          </Select>
        </Field>
        {method && method.params.length > 0 && (
          <div className="grid grid-cols-2 gap-x-3 gap-y-4">
            {method.params.map((param) => <ParamField key={param.key} param={param} form={form} setParam={control.setParam} error={errors[`param:${param.key}`]} onRun={go} />)}
          </div>
        )}
        <div>
          <p className="mb-1 text-table font-medium text-fg-2">{t('区间')}</p>
          <PeriodField form={form} set={control.set} errors={errors} />
        </div>
        <CapitalField {...control} onRun={go} />
        <details className="border-t border-line pt-3">
          <summary className={cx('cursor-pointer rounded-sm text-table font-medium text-fg-2', focusRing)}>{own.length ? t('其他设定（改过 {count} 项）', { count: own.length }) : t('其他设定')}</summary>
          <div className="pt-4"><AccountFields {...control} /></div>
        </details>
        <Button variant="ghost" className="-ml-3 self-start" onClick={() => navigate('/backtest/write')}>{t('写自己的策略')}</Button>
      </div>
    </Dialog>
  )
}
