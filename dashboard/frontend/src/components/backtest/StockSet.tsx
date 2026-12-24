// The stocks of a comparison or a search: up to six, picked from the person's own holdings with one button or added
// by code or name. Holdings the service cannot backtest are listed with its reason, never left out silently.
import { useId, useState } from 'react'
import { Plus, WalletCards, X } from 'lucide-react'
import { Button, Checkbox, Field, IconButton, Input, Popover, cx, numeric } from '@/components/ui'
import { TickerInput } from '@/components/inputs/TickerInput'
import { MAX_TICKERS, parseTickers } from '@/features/backtest/sweep'
import type { Holdings } from './hooks'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

function RefusedList({ holdings }: { holdings: Holdings }) {
  if (!holdings.refused.length) return null
  return (
    <div className="border-t border-line pt-2">
      <p className="text-caption text-fg-3">{t('不能回测的持仓')}</p>
      <ul className="mt-1 flex flex-col gap-1 text-caption text-fg-2">
        {holdings.refused.map((item) => (
          <li key={item.ticker} className="break-words">
            {tx('{name} {code}：{reason}', { name: <span className="text-fg">{item.name}</span>, code: <span className={numeric}>{item.ticker}</span>, reason: item.refused })}
          </li>
        ))}
      </ul>
    </div>
  )
}

/** Six at most, the largest ticked to begin with; the person decides which. */
function Picker({ holdings, chosen, onPick }: { holdings: Holdings; chosen: string[]; onPick: (tickers: string[]) => void }) {
  const all = holdings.usable.map((item) => item.ticker)
  const [ticked, setTicked] = useState(() => {
    const kept = chosen.filter((ticker) => all.includes(ticker))
    return kept.length > 1 ? kept : all.slice(0, MAX_TICKERS)
  })
  const full = ticked.length >= MAX_TICKERS
  return (
    <div className="flex w-72 max-w-full flex-col gap-3">
      <div className="flex items-baseline justify-between gap-3">
        <p className="text-body font-medium text-fg">{t('从持仓里选')}</p>
        <p className={cx('text-caption', full ? 'text-fg-2' : 'text-fg-3', numeric)}>{t('已选 {count} / {most}', { count: ticked.length, most: MAX_TICKERS })}</p>
      </div>
      <ul className="flex max-h-72 flex-col gap-1.5 overflow-y-auto">
        {holdings.usable.map((item) => (
          <li key={item.ticker}>
            <Checkbox
              checked={ticked.includes(item.ticker)}
              disabled={full && !ticked.includes(item.ticker)}
              onChange={(event) => setTicked(event.target.checked ? [...ticked, item.ticker] : ticked.filter((ticker) => ticker !== item.ticker))}
              label={<span className="text-table">{item.name}</span>}
              description={<span className={cx('text-caption', numeric)}>{item.ticker}</span>}
            />
          </li>
        ))}
      </ul>
      <RefusedList holdings={holdings} />
      <Button variant="primary" disabled={!ticked.length} onClick={() => onPick(all.filter((ticker) => ticked.includes(ticker)))}>{t('用这 {count} 只', { count: ticked.length })}</Button>
    </div>
  )
}

export interface StockSetProps {
  tickers: string[]
  onChange: (tickers: string[]) => void
  holdings: Holdings
  /** The holdings and the instrument search can be asked (not in research-only mode). */
  desk: boolean
  error?: string
  hint?: string
}

export function StockSet({ tickers, onChange, holdings, desk, error, hint }: StockSetProps) {
  const label = useId()
  const [text, setText] = useState('')
  const add = (typed: string) => {
    const more = parseTickers(typed)
    if (more.length) onChange([...new Set([...tickers, ...more])])
    setText('')
  }
  const own = holdings.usable
  const fill = <Button size="sm" icon={WalletCards} loading={holdings.loading}>{t('填入我的持仓')}</Button>
  return (
    <div role="group" aria-labelledby={label} className="flex min-w-0 flex-col gap-2">
      <div className="flex min-h-7 flex-wrap items-center justify-between gap-2">
        <span id={label} className={cx('text-table font-medium text-fg-2', numeric)}>{t('标的（{count} / {most}）', { count: tickers.length, most: MAX_TICKERS })}</span>
        {desk && (own.length > MAX_TICKERS || (own.length > 0 && holdings.refused.length > 0)
          ? <Popover label={t('从持仓里选')} align="end" trigger={fill}>{(close) => <Picker holdings={holdings} chosen={tickers} onPick={(picked) => { onChange(picked); close() }} />}</Popover>
          : own.length > 0 || holdings.loading ? <Button size="sm" icon={WalletCards} loading={holdings.loading} onClick={() => onChange(own.map((item) => item.ticker))}>{t('填入我的持仓')}</Button> : null)}
      </div>
      {tickers.length > 0 && (
        <ul className="divide-y divide-line rounded-md border border-line">
          {tickers.map((ticker) => (
            <li key={ticker} className="flex min-h-9 items-center gap-2 py-1 pl-3 pr-1">
              <span className="min-w-0 flex-1 truncate text-table text-fg" title={holdings.names.get(ticker) ?? ticker}>{holdings.names.get(ticker) ?? ticker}</span>
              {holdings.names.has(ticker) && <span className={cx('shrink-0 text-caption text-fg-3', numeric)}>{ticker}</span>}
              <IconButton icon={X} size="sm" label={t('去掉 {name}', { name: holdings.names.get(ticker) ?? ticker })} onClick={() => onChange(tickers.filter((item) => item !== ticker))} />
            </li>
          ))}
        </ul>
      )}
      <Field label={t('添加标的')} labelHidden error={error} hint={hint}>
        {desk ? (
          <TickerInput value={text} onChange={setText} onSelect={(choice) => { if (choice.ticker) add(choice.ticker) }} placeholder={t('加一只：代码或名称')} />
        ) : (
          <Input
            value={text}
            onChange={(event) => setText(event.target.value)}
            onKeyDown={(event) => {
              if (event.key !== 'Enter') return
              event.preventDefault()
              add(text)
            }}
            onBlur={() => add(text)}
            placeholder={t('SHA:600519，可以一次填多个')}
            autoComplete="off"
            spellCheck={false}
          />
        )}
      </Field>
      {desk && text.trim() && parseTickers(text).length > 0 && /[:\d]/.test(text) && (
        <Button size="sm" variant="ghost" icon={Plus} className="self-start" onClick={() => add(text)}>{t('加入 {list}', { list: parseTickers(text).join(t('、')) })}</Button>
      )}
    </div>
  )
}
