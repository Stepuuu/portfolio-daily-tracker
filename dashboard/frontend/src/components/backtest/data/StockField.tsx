// The field for a stock: by code or name with the instrument search, by code alone where that cannot be asked (research-only mode).
import { useRef, useState, type KeyboardEvent } from 'react'
import { Input } from '@/components/ui'
import { TickerInput } from '@/components/inputs/TickerInput'
import { onEnter } from '../shared/RunFields'
import { inferredResults, usableResult } from '@/lib/instrument'
import { t } from '@/lib/i18n'

export interface StockFieldProps {
  desk: boolean
  onPick: (ticker: string, name: string | null) => void
  label: string
  placeholder?: string
  autoFocus?: boolean
  size?: 'sm' | 'md'
  className?: string
}

export function StockField({ desk, onPick, label, placeholder, autoFocus, size = 'sm', className }: StockFieldProps) {
  const [text, setText] = useState('')
  const picked = useRef(false)
  const pick = (ticker: string, name: string | null) => {
    picked.current = true
    setText('')
    onPick(ticker, name)
  }
  if (!desk) {
    const code = text.trim().toUpperCase()
    return (
      <Input
        value={text} size={size} autoFocus={autoFocus} aria-label={label} placeholder={placeholder ?? t('代码，如 600519、00700、AAPL')} spellCheck={false} autoComplete="off" className={className}
        onChange={(event) => setText(event.target.value)} onKeyDown={onEnter(() => { if (code) pick(code, null) })}
      />
    )
  }
  // Enter before the list has come: a code that can be only one stock needs no list.
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key !== 'Enter' || picked.current || event.nativeEvent.isComposing) return
    const found = inferredResults(text).filter(usableResult)
    if (found.length === 1 && found[0].ticker) pick(found[0].ticker, found[0].name)
  }
  return (
    <div className="contents" onKeyDownCapture={() => { picked.current = false }} onKeyDown={onKeyDown}>
      <TickerInput
        place="backtest" value={text} size={size} autoFocus={autoFocus} resolveOnBlur={false} aria-label={label} placeholder={placeholder} className={className} onChange={setText}
        onSelect={(choice) => { if (choice.ticker) pick(choice.ticker, choice.name) }}
      />
    </div>
  )
}
