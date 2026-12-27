// The switch at the top of 测策略: one stock, or several in one account. Two addresses, so each keeps its own form and a link leads to the right one.
import { useNavigate } from 'react-router-dom'
import { SegmentedControl } from '@/components/ui'
import { t } from '@/lib/i18n'

type Many = 'one' | 'several'

export function OneOrSeveral({ value }: { value: Many }) {
  const navigate = useNavigate()
  return (
    <SegmentedControl<Many>
      ariaLabel={t('测一只还是几只')} value={value} onChange={(next) => { if (next !== value) navigate(next === 'one' ? '/backtest' : '/backtest/portfolio') }}
      options={[{ value: 'one', label: t('一只股票') }, { value: 'several', label: t('几只股票') }]}
    />
  )
}
