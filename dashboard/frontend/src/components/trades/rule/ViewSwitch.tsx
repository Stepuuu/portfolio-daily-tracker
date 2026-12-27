import { useSearchParams } from 'react-router-dom'
import { SegmentedControl } from '@/components/ui'
import { switchView, type PageView } from '@/features/trades/rule'
import { t } from '@/lib/i18n'

/** The two halves of 交易复盘. The period and the account stay. */
export function ViewSwitch({ view }: { view: PageView }) {
  const [, setParams] = useSearchParams()
  return (
    <SegmentedControl
      ariaLabel={t('和什么比')} value={view} onChange={(next: PageView) => setParams((current) => switchView(current, next))}
      options={[{ value: 'compare', label: t('和不动比') }, { value: 'rule', label: t('按规则对账') }]}
    />
  )
}
