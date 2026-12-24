// One line per account, no cards: 长期账户 · 现金 ¥20,000.00 · 融资负债 $949.00 · 净投入 ¥81,000.00 · 1 项持仓.
// Confirmed ledger figures at cost, two places with the exact value one tap away; live values are on 今日. A
// balance below zero is borrowed: it reads 融资负债 $949.00, in amber. A long account name wraps instead of
// widening the page.
import type { ReactNode } from 'react'
import { DotLine, LongValue, cx, numeric } from '@/components/ui'
import { fmtAmount } from '@/lib/format'
import type { LedgerAccount } from '@/features/ledger/types'
import { cashParts } from '@/features/today/rows'
import { t } from '@/lib/i18n'
import { tx } from '@/lib/i18nRich'

export function AccountLine({ name, account }: { name: string; account: LedgerAccount }) {
  const parts: { key: string; node: ReactNode }[] = [
    ...cashParts({ cash: account.cash_balances, fund_cny: account.fund_cny }).map((part) => ({
      key: `${part.key}${part.debt ? ':debt' : ''}`,
      node: <span className={part.debt ? 'font-medium text-warn' : undefined}>{part.label && `${part.label} `}<LongValue value={part.amount} /></span>,
    })),
    { key: 'contributed', node: <>{t('净投入')}{' '}<LongValue value={fmtAmount(account.contributed_cny, 'CNY')} /></> },
    { key: 'positions', node: <>{tx('{count} 项持仓', { count: Object.keys(account.positions).length })}</> },
  ]
  return (
    <p className={cx('min-w-0 text-table text-fg-2', numeric)}>
      <DotLine
        items={[
          { key: 'name', node: name, className: 'break-all font-medium text-fg' },
          ...parts.map((part) => ({ ...part, className: 'whitespace-nowrap' })),
        ]}
      />
    </p>
  )
}

export function AccountLines({ accounts, className }: { accounts: Record<string, LedgerAccount>; className?: string }) {
  return (
    <div aria-label={t('账户概况')} role="group" className={cx('flex min-w-0 flex-col gap-1', className)}>
      {Object.entries(accounts).map(([name, account]) => <AccountLine key={name} name={name} account={account} />)}
    </div>
  )
}
