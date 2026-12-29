// 设置 › 备份与导出: what each backup file holds and what neither does, as stated to the person: the ledger's
// tables (core/ledger.py, the journal in backend/api/ledger.py), the desk store's schemas (every
// `desk_store.register_schema`; tests/test_settings_memory_choices.py fails when a new one appears, so it gets
// a line here) and the files outside both.
import { t } from '../../lib/i18n.ts'

export const BACKUP_CONTENTS = {
  ledger: {
    file: 'ledger.sqlite3',
    items: [
      t('全部已确认的流水：期初、买卖、分红、入金出金、换汇、拆股和冲销'),
      t('还没确认的账本方案（记一笔、导入、助手提出的）'),
      t('研究笔记（计划与复盘 › 笔记）'),
    ],
  },
  desk: {
    file: 'desk.sqlite3',
    items: [
      t('价格提醒规则和触发记录'),
      t('交易计划及其与成交的关联'),
      t('我的规则：每次换规则、它要求卖过什么、你点过的原因'),
      t('自选列表'),
      t('助手提出的方案，包括你放弃过的教训和画像修改'),
      t('盘前、盘后简报和每日例行任务的运行记录'),
      t('持仓研判记录、引用资料与定时设置'),
      t('从公开来源读到的公司公告、财报数字和业绩日'),
      t('导入记录、列对应和代码别名'),
      t('各账户的费率'),
      t('站内通知和设置向导的完成状态'),
    ],
  },
} as const

export const NOT_IN_BACKUPS: string[] = [
  t('助手的记忆：交易画像、情绪触发点和教训（后端目录下的 data/memory.json）'),
  t('模型设置和 API 密钥（config.json、.env）'),
  t('研究工作台的实验、回测历史和日线缓存（各自单独的数据库）'),
  t('逐笔数据和模型（microstructure.sqlite3）、财务报表缓存及公开信息缓存'),
  t('旧版持仓文件和收盘快照（数据目录里的 JSON 和 CSV 文件）'),
]
