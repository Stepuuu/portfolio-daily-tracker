// The chips of the bar: what a run is made with, each opened by a click and changed by typing. Enter in a chip runs at once, closing it
// keeps the change; a chip whose value is not that of the result on screen is tinted, so the figures are never read as the new settings'.
import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ChevronDown, Search, Settings2 } from 'lucide-react'
import { Button, Dialog, Popover, cx, focusRing, numeric } from '@/components/ui'
import { focusRingInset } from '@/components/ui/cx'
import { EMPTY_FORM3, aroundNumber, capitalText, changedSettings3, paramShown, periodText, plainLabel, type ChipKey, type Form3 } from '@/features/backtest/form3'
import { roomOf } from '@/features/backtest/records'
import type { Param } from '@/features/backtest/contract'
import { isDraft } from '@/features/backtest/own3'
import { t } from '@/lib/i18n'
import { AccountFields, CapitalField, MethodList, ParamField, PeriodField, StockField, chooseMethod, settingsError } from './RunFields'
import type { RunControl } from './useRunControl'

const CHIP = 'inline-flex h-7 max-w-[15rem] shrink-0 items-center gap-1.5 whitespace-nowrap px-2 text-table transition-colors duration-[120ms] coarse:h-9'
const ALONE = 'rounded-md border border-line-input/40 bg-surface hover:border-line-input/70 hover:bg-surface-2'

/** Tinted: another value than the result's. Amber edge: it cannot be sent as it is. */
const state = (changed: boolean, wrong: boolean) => cx(changed && 'bg-accent/10 hover:bg-accent/15', wrong && 'border-warn/50 text-warn')

function Differs({ on }: { on: boolean }) {
  return on ? <span className="sr-only">{t('（已改，还没有运行）')}</span> : null
}

type ChipProps = { control: RunControl }
const has = (control: RunControl, key: ChipKey) => control.changed.has(key)

/** The button at the foot of a chip's panel: Enter does the same. */
function RunNow({ control, close }: ChipProps & { close: () => void }) {
  return (
    <Button size="sm" variant="primary" onClick={() => { close(); control.run() }} disabledReason={control.blocked ?? undefined} tipAlign="end">
      {t('运行')}<kbd className="font-sans text-caption" aria-hidden>↵</kbd>
    </Button>
  )
}

/** Name and code; a click turns it into the search field. */
export function StockChip({ control }: ChipProps) {
  const { form, errors } = control
  const [editing, setEditing] = useState(false)
  if (editing || !form.ticker) {
    return (
      <div
        className="w-56 shrink-0"
        data-chip={form.ticker ? undefined : 'ticker'}
        onBlur={() => window.setTimeout(() => setEditing(false), 150)}
        onKeyDown={(event) => { if (event.key === 'Escape') setEditing(false) }}
      >
        <StockField control={control} size="sm" autoFocus={editing} onPicked={() => setEditing(false)} />
      </div>
    )
  }
  const code = form.ticker.split(':')[1] ?? form.ticker
  return (
    <button type="button" title={t('换一只股票')} data-chip="ticker" onClick={() => setEditing(true)} className={cx(CHIP, ALONE, state(has(control, 'ticker'), Boolean(errors.ticker)), focusRing)}>
      <Search size={13} aria-hidden className="shrink-0 text-fg-3" />
      <span className="truncate font-medium text-fg">{form.name ?? code}</span>
      {form.name && <span className={cx('text-fg-3', numeric)}>{code}</span>}
      <Differs on={has(control, 'ticker')} />
    </button>
  )
}

function ParamPanel({ param, control, close }: { param: Param; control: RunControl; close: () => void }) {
  const own = control.form.params[param.key]
  return (
    <div className="flex flex-col gap-3">
      <ParamField param={param} form={control.form} setParam={control.setParam} error={control.errors[`param:${param.key}`]} autoFocus onRun={() => { close(); control.run() }} />
      <div className="flex justify-end gap-2">
        {own !== undefined && own !== '' && param.default !== null && <Button size="sm" variant="ghost" onClick={() => control.setParam(param.key, '')}>{t('用默认值')}</Button>}
        <RunNow control={control} close={close} />
      </div>
    </div>
  )
}

/** How many of the numbers a row has room for, in letters of full width; the last chip, for the rest, takes some itself. */
function fitting(params: Param[], form: RunControl['form'], room: number): number {
  const ends = params.map((param) => 2 + roomOf(plainLabel(param.label)) + roomOf(paramShown(param, form.params))).map((_, at, all) => all.slice(0, at + 1).reduce((sum, own) => sum + own, 0))
  return (ends[ends.length - 1] ?? 0) <= room ? params.length : ends.filter((end) => end <= room - 5).length
}

/** The chosen method; one that is not in the list is gone only once there is a list. */
export const methodWord = ({ form, method, library, libraryProblem }: RunControl): string =>
  method?.name ?? (!form.method || libraryProblem ? t('选一个方法') : library.length ? t('这个方法不在了') : '…')

/** The method and its numbers, in one frame: they belong together. Numbers there is no `room` for are behind the last chip. */
export function MethodChips({ control, room = 36 }: ChipProps & { room?: number }) {
  const { form, method, library, errors } = control
  const params = method?.params ?? []
  const shown = params.slice(0, fitting(params, form, room))
  const rest = params.slice(shown.length)
  const inner = cx(CHIP, 'h-[26px] hover:bg-surface-2 coarse:h-[34px]', focusRingInset)
  return (
    <div className={cx('inline-flex shrink-0 divide-x divide-line overflow-hidden rounded-md border bg-surface [&>span:first-child>button]:rounded-l-[5px] [&>span:last-child>button]:rounded-r-[5px]', errors.method ? 'border-warn/50' : 'border-line-input/40')}>
      <Popover
        label={t('选一个方法')} className="w-[min(22rem,calc(100vw-16px))] p-2"
        trigger={(
          <button type="button" data-chip="method" title={method?.name} className={cx(inner, state(has(control, 'method'), Boolean(errors.method)))}>
            <span className="truncate font-medium text-fg">{methodWord(control)}</span>
            {isDraft(form.method?.id) && method && <span className="text-fg-3">{t('没保存')}</span>}
            <ChevronDown size={13} aria-hidden className="shrink-0 text-fg-3" />
            <Differs on={has(control, 'method')} />
          </button>
        )}
      >
        {(close) => (
          <>
            {control.libraryProblem ? (
              <p className="p-2 text-table text-fg-2">{control.libraryProblem} <Button size="sm" onClick={control.retryLibrary} className="ml-2">{t('重试')}</Button></p>
            ) : (
              <MethodList library={library} chosen={form.method?.id ?? null} onChoose={(item) => { chooseMethod(control, item); close() }} className="max-h-[min(420px,60vh)] overflow-auto" />
            )}
            <Link to="/backtest/write" className={cx('mt-1 flex h-8 items-center rounded-md px-2 text-table text-accent hover:bg-surface-2', focusRing)}>{t('写自己的策略')}</Link>
          </>
        )}
      </Popover>
      {shown.map((param) => {
        const key: ChipKey = `param:${param.key}`
        const wrong = Boolean(errors[key])
        const [before, number, after] = aroundNumber(param.label, paramShown(param, form.params))
        return (
          <Popover
            key={param.key} label={param.label} className="w-64"
            trigger={(
              <button type="button" data-chip={key} className={cx(inner, state(has(control, key), wrong))}>
                <span className={wrong ? undefined : 'text-fg-3'}>{before}</span>
                <span className={cx('truncate', !wrong && 'text-fg', numeric)}>{number}</span>
                {after && <span className={wrong ? undefined : 'text-fg-3'}>{after}</span>}
                <Differs on={has(control, key)} />
              </button>
            )}
          >
            {(close) => <ParamPanel param={param} control={control} close={close} />}
          </Popover>
        )
      })}
      {rest.length > 0 && (
        <Popover
          label={t('其他参数')} className="w-72"
          trigger={(
            <button type="button" data-chip="more" className={cx(inner, 'text-fg-2', state(rest.some((param) => has(control, `param:${param.key}`)), rest.some((param) => errors[`param:${param.key}`])))}>
              {shown.length ? t('另 {count} 项', { count: rest.length }) : t('{count} 个参数', { count: rest.length })}
            </button>
          )}
        >
          {(close) => (
            <div className="flex flex-col gap-3">
              {rest.map((param) => (
                <ParamField key={param.key} param={param} form={form} setParam={control.setParam} error={errors[`param:${param.key}`]} onRun={() => { close(); control.run() }} />
              ))}
              <div className="flex justify-end"><RunNow control={control} close={close} /></div>
            </div>
          )}
        </Popover>
      )}
    </div>
  )
}

function PlainChip({ control, name, wrong, label, title, tip = title, className, children }: ChipProps & { name: ChipKey; wrong: boolean; label: string; title: string; tip?: string; className?: string; children: (close: () => void) => ReactNode }) {
  return (
    <Popover
      label={title} className={className}
      trigger={<button type="button" title={tip} data-chip={name} className={cx(CHIP, ALONE, 'text-fg', numeric, state(has(control, name), wrong), focusRing)}><span className="truncate">{label}</span><Differs on={has(control, name)} /></button>}
    >
      {(close) => <div className="flex flex-col gap-3">{children(close)}<div className="flex justify-end"><RunNow control={control} close={close} /></div></div>}
    </Popover>
  )
}

export function PeriodChip({ control }: ChipProps) {
  const { form, errors } = control
  return (
    <PlainChip control={control} name="period" wrong={Boolean(errors.start || errors.end)} label={periodText(form)} title={t('回测的区间')} className="w-max">
      {(close) => <PeriodField form={form} set={control.set} errors={errors} onRun={() => { close(); control.run() }} />}
    </PlainChip>
  )
}

export function CapitalChip({ control }: ChipProps) {
  const { form, errors, currency, usual } = control
  const auto = form.capital.trim() === '' ? usual.find(({ key }) => key === 'capital')?.text : undefined
  return (
    <PlainChip control={control} name="capital" wrong={Boolean(errors.capital)} label={errors.capital ? form.capital : capitalText(form, currency, usual)} title={t('本金')} tip={auto && t('本金：{amount}', { amount: auto })} className="w-72">
      {(close) => <CapitalField {...control} autoFocus onRun={() => { close(); control.run() }} />}
    </PlainChip>
  )
}

const PLAIN_SETTINGS: Partial<Form3> = {
  commissionBuy: '', commissionSell: '', minCommission: '', slippage: '', lotSize: '', warmup: '', dividendTax: '', dividendRate: '', reinvest: false, rights: 'subscribe',
  cashRate: '', cashYearly: '', adjust: '', benchmark: EMPTY_FORM3.benchmark, benchmarkCode: '', costModel: EMPTY_FORM3.costModel, costTimes: EMPTY_FORM3.costTimes,
}

/** Everything else, with the number of settings that are not the usual ones. */
export function SettingsChip({ control }: ChipProps) {
  const [open, setOpen] = useState(false)
  const own = changedSettings3(control.form)
  return (
    <>
      <button
        type="button" data-chip="settings" aria-haspopup="dialog" title={own.length ? own.join(t('；')) : t('费用、分红、价格和对比：都按默认')} onClick={() => setOpen(true)}
        className={cx(CHIP, ALONE, 'text-fg-2', state(has(control, 'settings'), settingsError(control.errors)), focusRing)}
      >
        <Settings2 size={13} aria-hidden className="shrink-0" />
        {t('设定')}
        {own.length > 0 && <span className={cx('rounded-full bg-fg/[.08] px-1.5 text-caption text-fg', numeric)}>{own.length}<span className="sr-only">{t(' 项改过')}</span></span>}
        <Differs on={has(control, 'settings')} />
      </button>
      <SettingsDialog control={control} open={open} onClose={() => setOpen(false)} />
    </>
  )
}

export function SettingsDialog({ control, open, onClose }: ChipProps & { open: boolean; onClose: () => void }) {
  const own = changedSettings3(control.form)
  return (
    <Dialog
      open={open} onClose={onClose} title={t('回测设定')} description={t('空着的按灰字来。')}
      footer={(
        <>
          {own.length > 0 && <Button variant="ghost" className="mr-auto" onClick={() => control.set(PLAIN_SETTINGS)}>{t('全部恢复默认')}</Button>}
          <Button onClick={onClose}>{t('好了')}</Button>
          <Button variant="primary" disabledReason={control.blocked ?? undefined} tipAlign="end" onClick={() => { onClose(); control.run() }}>{t('运行')}</Button>
        </>
      )}
    >
      <AccountFields {...control} />
    </Dialog>
  )
}
