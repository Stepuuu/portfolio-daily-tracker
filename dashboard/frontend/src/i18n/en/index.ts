// The English texts by area. A text shared by several areas is in the first one of them.
import common from './common'
import shell from './shell'
import today from './today'
import market from './market'
import alerts from './alerts'
import plans from './plans'
import trades from './trades'
import ledger from './ledger'
import setup from './setup'

export default { ...common, ...shell, ...today, ...market, ...alerts, ...plans, ...trades, ...ledger, ...setup } as Record<string, string>
