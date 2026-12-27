// The row over the workspace: which strategy this is and whether it is saved on the left, what it is tried on in the middle, and the one button
// everything here leads to. A phone gets two lines of text and the same button.
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { ChevronDown, Loader2, PanelLeft, Play, Save, Square } from 'lucide-react'
import { Button, Dialog, Field, IconButton, Input, Popover, cx, focusRing, numeric } from '@/components/ui'
import { focusRingInset } from '@/components/ui/cx'
import type { Param } from '@/features/backtest/contract'
import { capitalText, paramShown, periodText } from '@/features/backtest/form3'
import { savedTime } from './words'
import { t, tc } from '@/lib/i18n'
import { FrameBar } from '../shared/BacktestFrame'
import { CapitalChip, PeriodChip, SettingsChip, StockChip } from '../shared/chips'
import { AccountFields, CapitalField, ParamField, PeriodField, StockField } from '../shared/RunFields'
import { RunLine } from '../shared/RunState'
import { useSpace } from '../shared/space'
import { withDefault } from './codeText'
import { isNew, nameOf } from './drafts'
import type { Writer } from './useWriter'

export const COMMAND = typeof navigator !== 'undefined' && /mac|iphone|ipad/i.test(navigator.platform) ? '⌘' : 'Ctrl+'

export interface WriteBarProps {
  writer: Writer
  working: boolean
  /** The list of strategies, where it has no place of its own. */
  library: ((close: () => void) => ReactNode) | null
  onVersions: () => void
}

export function WriteBar({ writer, working, library, onVersions }: WriteBarProps) {
  const space = useSpace()
  const [editing, setEditing] = useState(false)
  const { control, run, work } = writer
  const phone = space === 'phone'
  const label = t('策略和试跑的设定')
  const menu = library && (
    <Popover label={t('策略列表')} className="w-[min(20rem,calc(100vw-16px))] p-0" trigger={<IconButton icon={PanelLeft} label={t('打开策略列表')} tipAlign="start" tipSide="bottom" className="-ml-1.5" />}>
      {(close) => <div className="max-h-[min(560px,70dvh)] overflow-y-auto">{library(close)}</div>}
    </Popover>
  )
  if (phone) {
    return (
      <>
        <FrameBar label={label} className="h-14">
          {menu}
          <div className="min-w-0 flex-1">
            <div className="flex min-w-0 items-center"><Title writer={writer} onVersions={onVersions} /></div>
            <p className={cx('truncate pl-1.5 text-caption text-fg-2 coarse:-mt-1', numeric)}>
              {working ? t('正在试跑…') : [control.form.name ?? (control.form.ticker.split(':')[1] || t('还没有选股票')), periodText(control.form)].join(' · ')}<SaveState writer={writer} short />
            </p>
          </div>
          <Button onClick={() => setEditing(true)}>{t('改')}</Button>
          <TryButton writer={writer} working={working} short />
        </FrameBar>
        <PhoneSettings writer={writer} open={editing} onClose={() => setEditing(false)} />
      </>
    )
  }
  return (
    <FrameBar label={label}>
      {menu}
      <div className={cx('flex min-w-0 shrink-0 items-center gap-1.5', space === 'wide' ? 'max-w-[24rem]' : 'max-w-[17rem]')}>
        <Title writer={writer} onVersions={onVersions} />
        <SaveState writer={writer} />
      </div>
      <span aria-hidden className="h-5 w-px shrink-0 bg-line" />
      <div className="relative flex min-w-0 flex-1 items-center gap-2 overflow-x-auto py-1 pr-6 [mask-image:linear-gradient(to_right,#000_calc(100%-24px),transparent)] [scrollbar-width:none]">
        <StockChip control={control} />
        <PeriodChip control={control} />
        <CapitalChip control={control} />
        <SettingsChip control={control} />
        {work?.kind === 'code' && <ParamChips writer={writer} />}
      </div>
      {working && <RunLine snapshot={run.snapshot} />}
      <TryButton writer={writer} working={working} />
    </FrameBar>
  )
}

function TryButton({ writer, working, short = false }: { writer: Writer; working: boolean; short?: boolean }) {
  const { run, control, saveAndTry, saving, readOnlyReason, work, codeAllowed, codeReason, read } = writer
  if (working) return <Button icon={short ? undefined : Square} onClick={() => void run.stop()} className={short ? undefined : 'min-w-[7.5rem]'}>{t('停止')}</Button>
  const keeps = !readOnlyReason && !(work?.kind === 'code' && !codeAllowed)
  const why = work?.kind === 'code' && !codeAllowed ? codeReason ?? undefined : read && !read.spec ? t('先把标出来的地方填好') : undefined
  return (
    <Button
      variant="primary" icon={short ? undefined : keeps ? Save : Play} loading={saving || control.starting} disabledReason={why} tipAlign="end" onClick={saveAndTry} className={short ? undefined : 'min-w-[7.5rem]'}
      title={why ? undefined : keeps ? t('保存并试跑（{save}）；只试跑不保存（{run}）', { save: `${COMMAND}S`, run: `${COMMAND}↵` }) : t('试跑（{run}）。{reason}', { run: `${COMMAND}↵`, reason: readOnlyReason ?? '' })}
    >
      {keeps ? (short ? t('保存') : t('保存并试跑')) : t('试跑')}
    </Button>
  )
}

/** Whether the text is safe in its file, in a few words. */
function SaveState({ writer, short = false }: { writer: Writer; short?: boolean }) {
  const { work, dirty, saving, refused, readOnlyReason } = writer
  if (!work) return null
  const [text, warn] = saving ? [t('正在保存…'), false] : refused ? [t('没有保存'), true] : readOnlyReason ? [t('不保存'), false]
    : isNew(work) ? [work.template && !work.touched ? tc('state', '模板') : t('还没保存'), false] : dirty ? [t('改动没保存'), false] : [t('已保存 {time}', { time: savedTime(work.base!.updated_at) }), false]
  if (short) return <span className={warn ? 'text-warn' : undefined}> · {text}</span>
  const open = !saving && !readOnlyReason && (dirty || refused !== null)
  return (
    <span role="status" title={refused?.message ?? (open ? t('内容已经留在这个浏览器里，刷新也不会丢；保存后才写进策略。') : undefined)} className={cx('inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap text-caption', warn ? 'text-warn' : 'text-fg-3', numeric)}>
      {saving ? <Loader2 size={12} aria-hidden className="animate-spin motion-reduce:animate-none" /> : open && <span aria-hidden className={cx('h-1.5 w-1.5 rounded-full', warn ? 'bg-warn' : 'bg-accent')} />}
      {text}
    </span>
  )
}

const MENU = cx('flex h-8 w-full items-center gap-2 rounded-md px-2 text-left text-table text-fg hover:bg-surface-2 disabled:text-fg-3 disabled:hover:bg-transparent coarse:h-11', focusRingInset)

/** The name opens what can be done with the strategy; a double click, or 改名, turns it into a field. */
function Title({ writer, onVersions }: { writer: Writer; onVersions: () => void }) {
  const { work, rename, copy, remove, discard, dirty, readOnlyReason, codeAllowed } = writer
  const [naming, setNaming] = useState(false)
  const name = work ? nameOf(work) : ''
  useEffect(() => setNaming(false), [work?.id])
  if (!work) return <h1 className="px-1.5 text-body font-semibold text-fg">{t('写策略')}</h1>
  const canName = !readOnlyReason && (work.kind === 'rule' || codeAllowed)
  if (naming) return <NameField name={name} onDone={(next) => { setNaming(false); if (next !== null) void rename(work.id, next) }} />
  return (
    <h1 className="min-w-0">
      <Popover
        label={t('这个策略')} className="p-1"
        trigger={(
          <button type="button" title={name} onDoubleClick={() => canName && setNaming(true)} className={cx('inline-flex h-7 max-w-full min-w-0 items-center gap-1 rounded-md px-1.5 text-body font-semibold text-fg hover:bg-fg/[.06] coarse:h-9', focusRing)}>
            <span className="truncate">{name}</span><ChevronDown size={14} aria-hidden className="shrink-0 text-fg-3" />
          </button>
        )}
      >
        {(close) => (
          <>
            <button type="button" className={MENU} disabled={!canName} onClick={() => { close(); setNaming(true) }}>{t('改名')}</button>
            <button type="button" className={MENU} onClick={() => { close(); void copy(work.id) }}>{t('复制一份')}</button>
            <button type="button" className={MENU} disabled={isNew(work)} onClick={() => { close(); onVersions() }}>{t('以前的版本')}</button>
            {dirty && <button type="button" className={MENU} onClick={() => { close(); discard() }}>{t('放弃没保存的改动')}</button>}
            {!isNew(work) && <button type="button" className={MENU} disabled={Boolean(readOnlyReason)} onClick={() => { close(); remove(work.id) }}>{t('删除')}</button>}
          </>
        )}
      </Popover>
    </h1>
  )
}

export function NameField({ name, onDone, className }: { name: string; onDone: (name: string | null) => void; className?: string }) {
  const [text, setText] = useState(name)
  const done = useRef(false)
  const end = (value: string | null) => {
    if (done.current) return
    done.current = true
    onDone(value)
  }
  return (
    <Input
      size="sm" autoFocus value={text} maxLength={60} aria-label={t('策略的名字')} className={cx('w-44', className)} onFocus={(event) => event.target.select()} onChange={(event) => setText(event.target.value)} onBlur={() => end(text)}
      onKeyDown={(event) => {
        if (event.nativeEvent.isComposing) return
        if (event.key === 'Enter') { event.preventDefault(); end(text) }
        if (event.key === 'Escape') { event.stopPropagation(); end(null) }
      }}
    />
  )
}

const CHIP = 'inline-flex h-[26px] shrink-0 items-center gap-1.5 whitespace-nowrap px-2 text-table transition-colors duration-[120ms] hover:bg-surface-2 coarse:h-[34px]'

/** The numbers the code offers (Param): changed here they are tried without touching the code, and written into it with one click. */
function ParamChips({ writer }: { writer: Writer }) {
  const { params, work } = writer
  if (!work || !params.length) return null
  return (
    <div className="inline-flex shrink-0 divide-x divide-line overflow-hidden rounded-md border border-line-input/40 bg-surface">
      {params.map((param) => {
        const own = (work.params[param.key] ?? '').trim() !== '' && work.params[param.key] !== String(param.default)
        return (
          <Popover
            key={param.key} label={param.label} className="w-64"
            trigger={(
              <button type="button" data-param={param.key} className={cx(CHIP, own && 'bg-accent/10', focusRingInset)}>
                <span className="text-fg-3">{param.label}</span><span className={cx('text-fg', numeric)}>{paramShown(param, work.params)}</span>
                {own && <span className="sr-only">{t('（和代码里的不同）')}</span>}
              </button>
            )}
          >
            {(close) => <ParamPanel writer={writer} param={param} own={own} close={close} />}
          </Popover>
        )
      })}
    </div>
  )
}

function ParamPanel({ writer, param, own, close }: { writer: Writer; param: Param; own: boolean; close: () => void }) {
  const { control, work, edit } = writer
  const typed = work?.params[param.key]?.trim() ?? ''
  const written = own && work ? withDefault(work.code, param.key, param.type === 'choice' || param.type === 'date' ? JSON.stringify(typed) : typed) : null
  const clear = () => control.setParam(param.key, '')
  return (
    <div className="flex flex-col gap-3">
      <ParamField param={param} form={control.form} setParam={control.setParam} error={control.errors[`param:${param.key}`]} autoFocus onRun={() => { close(); control.run() }} />
      <div className="flex flex-wrap justify-end gap-2">
        {own && <Button size="sm" variant="ghost" onClick={clear}>{t('用代码里的')}</Button>}
        {written !== null && <Button size="sm" onClick={() => { close(); edit({ code: written, params: { ...work!.params, [param.key]: '' } }) }}>{t('写进代码')}</Button>}
        <Button size="sm" variant="primary" onClick={() => { close(); control.run() }} disabledReason={control.blocked ?? undefined} tipAlign="end">{t('试跑')}<kbd className="font-sans text-caption" aria-hidden>↵</kbd></Button>
      </div>
    </div>
  )
}

/** Every setting of the try at once, on a phone. */
function PhoneSettings({ writer, open, onClose }: { writer: Writer; open: boolean; onClose: () => void }) {
  const { control, params, work } = writer
  const go = () => { onClose(); control.run() }
  return (
    <Dialog open={open} onClose={onClose} title={t('用什么试跑')} footer={<><Button onClick={onClose}>{t('好了')}</Button><Button variant="primary" disabledReason={control.blocked ?? undefined} tipAlign="end" onClick={go}>{t('试跑')}</Button></>}>
      <div className="flex flex-col gap-4">
        <Field label={t('股票')} error={control.errors.ticker}><StockField control={control} /></Field>
        <div><p className="mb-1 text-table font-medium text-fg-2">{t('区间')}</p><PeriodField form={control.form} set={control.set} errors={control.errors} /></div>
        <CapitalField {...control} onRun={go} />
        {work?.kind === 'code' && params.length > 0 && (
          <div className="grid grid-cols-2 gap-x-3 gap-y-4">{params.map((param) => <ParamField key={param.key} param={param} form={control.form} setParam={control.setParam} error={control.errors[`param:${param.key}`]} onRun={go} />)}</div>
        )}
        <details className="border-t border-line pt-3">
          <summary className={cx('cursor-pointer rounded-sm text-table font-medium text-fg-2', focusRing)}>{t('其他设定')}</summary>
          <div className="pt-4"><AccountFields {...control} /></div>
        </details>
      </div>
    </Dialog>
  )
}

/** "¥100,000 · 近3年", for a sentence about a run. */
export const settingsLine = ({ control }: Writer): string => [periodText(control.form), capitalText(control.form, control.currency)].join(' · ')
