import { ArrowRight, ChevronDown } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Button, Checkbox, LongValue, Panel, Popover, ScrollBox, SegmentedControl, Select, buttonClass, cx, numeric } from '@/components/ui'
import { focusRingInset } from '@/components/ui/cx'
import { RANGES } from '@/features/trades/model'
import { comparedAmount, ruleName, stocksLabel, type RuleView } from '@/features/trades/rule'
import { beijingToday } from '@/lib/days'
import { fmtAmount, toneOf } from '@/lib/format'
import { t, tc } from '@/lib/i18n'
import { stockName } from '@/lib/instrument'
import { pnlTextClass } from '@/lib/pnlColor'
import type { ListedRule, RulesPayload, StockLine } from '@/services/ruleCheck'

const ALL = ''

export interface ToolbarProps {
  view: RuleView
  /** The rule in use, whether or not the address names it. */
  rule: string
  rules: ListedRule[]
  accounts: string[]
  stocks: StockLine[]
  /** Stocks whose prices are on their way. */
  coming: ReadonlySet<string>
  skip: string[]
  onChange: (change: Partial<RuleView>) => void
  onSkip: (tickers: string[]) => void
}

/** The rule, the period in which he bought, the account and the stocks. Everything below follows them. */
export function Toolbar({ view, rule, rules, accounts, stocks, coming, skip, onChange, onSkip }: ToolbarProps) {
  // An account from the address stays in the list even when the service does not know it.
  const names = view.account && !accounts.includes(view.account) ? [...accounts, view.account] : accounts
  const known = rules.some(({ id }) => id === rule)
  return (
    <div role="group" aria-label={t('显示范围')} className="flex flex-wrap items-center gap-x-4 gap-y-3">
      <Select
        aria-label={tc('rule', '规则')} className="w-80 max-sm:w-full" value={known ? rule : ''} placeholder={known ? undefined : t('换一条规则')}
        onChange={(event) => onChange({ rule: event.target.value })}
      >
        {/* A rule that was stopped is told apart from those he has now. A copy the editor made of a ready-made one says nothing new. */}
        <RuleOptions label={t('我的规则')} rules={rules} only={({ id, kind, name, sentence, until }) => (kind === 'mine' && !until)
          || (kind === 'own' && (id === rule || !rules.some((other) => other.kind === 'ready' && other.name === name && other.sentence === sentence)))} />
        <RuleOptions label={t('用过的')} rules={rules} only={({ kind, until }) => kind === 'mine' && Boolean(until)} />
        <RuleOptions label={t('现成的规则')} rules={rules} only={({ kind }) => kind === 'ready'} />
      </Select>
      {/* The period chooses purchases, not everything that happened in it: 和不动比 has the same buttons for all trades. */}
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span aria-hidden className="text-table text-fg-2">{tc('rule', '买入时间')}</span>
        <SegmentedControl ariaLabel={tc('rule', '买入时间')} options={RANGES} value={view.range} onChange={(range) => onChange({ range })} />
      </div>
      {(names.length > 1 || view.account) && (
        <Select
          aria-label={t('账户')} className="w-36" value={view.account ?? ALL}
          options={[{ value: ALL, label: t('全部账户') }, ...names.map((name) => ({ value: name, label: name }))]}
          onChange={(event) => onChange({ account: event.target.value || null })}
        />
      )}
      {stocks.length > 0 && <StocksMenu stocks={stocks} coming={coming} skip={skip} onSkip={onSkip} />}
    </div>
  )
}

/** A group of the list, in the order of the service: 我的规则 first. */
function RuleOptions({ label, rules, only }: { label: string; rules: ListedRule[]; only: (rule: ListedRule) => boolean }) {
  const some = rules.filter(only)
  if (!some.length) return null
  const today = beijingToday()
  return (
    <optgroup label={label}>
      {some.map((rule) => {
        const name = ruleName(rule, rules, today)
        return <option key={rule.id} value={rule.id} disabled={rule.reason !== null}>{rule.reason === null ? name : t('{name}（{reason}）', { name, reason: rule.reason })}</option>
      })}
    </optgroup>
  )
}

/** The difference stock by stock, and which of them count. */
function StocksMenu({ stocks, coming, skip, onSkip }: Pick<ToolbarProps, 'stocks' | 'coming' | 'skip' | 'onSkip'>) {
  const left = new Set(skip)
  const out = stocks.filter(({ ticker }) => left.has(ticker)).length
  const toggle = (ticker: string) => onSkip(left.has(ticker) ? skip.filter((item) => item !== ticker) : [...skip, ticker])
  return (
    <Popover
      label={t('算哪些股票')} className="w-80 p-2"
      trigger={<Button>{stocksLabel(stocks.length, out)}<ChevronDown size={14} aria-hidden className="text-fg-3" /></Button>}
    >
      <div className="flex items-center gap-1 pb-1">
        <Button size="sm" variant="ghost" onClick={() => onSkip([])}>{t('全选')}</Button>
        <Button size="sm" variant="ghost" onClick={() => onSkip(stocks.map(({ ticker }) => ticker))}>{t('全不选')}</Button>
        <span className="ml-auto pr-2 text-caption text-fg-3">{t('和完全照做的差额')}</span>
      </div>
      <ScrollBox label={t('算哪些股票')} className="max-h-80">
        <ul>
          {stocks.map((stock) => (
            <li key={stock.ticker} className="flex min-w-0 items-center gap-3 rounded-md px-2 hover:bg-surface-2">
              <Checkbox className="flex min-w-0 flex-1 py-1 coarse:py-2.5" label={stockName(stock.name, stock.ticker)} checked={!left.has(stock.ticker)} onChange={() => toggle(stock.ticker)} />
              <StockAmount stock={stock} coming={coming.has(stock.ticker)} />
            </li>
          ))}
        </ul>
      </ScrollBox>
    </Popover>
  )
}

function StockAmount({ stock, coming }: { stock: StockLine; coming: boolean }) {
  const amount = comparedAmount(stock.difference, stock.difference_cny, stock.currency)
  if (!amount) return <span className="shrink-0 text-table text-fg-3">{coming ? t('在取行情') : t('没有核对')}</span>
  const shown = fmtAmount(amount.value, amount.currency, { signed: true })
  return <span className={cx('shrink-0 text-table', numeric, pnlTextClass(toneOf(shown.text)))}><LongValue value={shown} plain /></span>
}

/** Nobody has chosen a rule in this browser and none of his own can be used: it says what the page is for, and a ready-made rule is one click away. */
export function FirstVisit({ rules, onPick }: { rules: RulesPayload['rules']; onPick: (rule: string) => void }) {
  const ready = rules.filter(({ kind, reason }) => kind === 'ready' && reason === null)
  const own = rules.some(({ kind }) => kind === 'own')
  return (
    <Panel
      padding="none" title={t('选一条规则，看看如果照它买卖，和你实际做的差多少钱')}
      description={!ready.length ? t('写下你自己的，再回到这里。') : own ? t('你自己的规则里还没有能用来核对的，先拿一条现成的试试。第一次要先取行情，通常不到一分钟。')
        : t('你还没有自己的规则，先拿一条现成的试试。第一次要先取行情，通常不到一分钟。')}
    >
      {ready.length > 0 && (
        <ul className="divide-y divide-line border-t border-line">
          {ready.map(({ id, name, sentence }) => (
            <li key={id}>
              <button type="button" data-rule={id} onClick={() => onPick(id)} className={cx('group flex w-full min-w-0 items-center gap-3 px-4 py-2.5 text-left hover:bg-surface-2', focusRingInset)}>
                <span className="min-w-0 flex-1">
                  <span className="block text-body font-medium text-fg group-hover:text-accent">{name}</span>
                  <span className="block text-table text-fg-2">{sentence}</span>
                </span>
                <ArrowRight size={16} aria-hidden className="shrink-0 text-fg-3" />
              </button>
            </li>
          ))}
        </ul>
      )}
      {ready.length > 0 && <p className="border-t border-line px-4 pt-3 text-table text-fg-3">{t('数字是常见的写法，不是推荐。先选一条，看它在你自己的买卖上会怎样。')}</p>}
      <div className={cx('flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-3', !ready.length && 'border-t border-line')}>
        <Link to="/backtest/write" className={buttonClass()}>{t('写我自己的规则')}</Link>
        <p className="text-table text-fg-3">{t('存好以后回到这里，会自动用你最近存的那一条。')}</p>
      </div>
    </Panel>
  )
}
