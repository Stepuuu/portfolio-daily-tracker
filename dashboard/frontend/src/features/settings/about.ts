// 设置 › 关于与帮助: the text of the help (the v3.2 帮助 page, rewritten for the ledger-based app: nothing is
// edited by hand in a file) and the documentation links, fixed addresses in the project's repository.
import type { Mode } from '../../lib/navigation.ts'
import { REPO } from '../../lib/repo.ts'
import { language, t } from '../../lib/i18n.ts'

export const MODE_LABEL: Record<Mode, string> = {
  full: t('完整模式'),
  lab: t('研究模式（只有研究和设置）'),
  demo: t('演示模式（虚构数据，只读）'),
}

/** The chat box's keys (components/ChatPanel.tsx). */
export const ASSISTANT_KEYS: [string, string][] = [
  ['Enter', t('发送消息')],
  ['Ctrl + V', t('粘贴图片')],
  [t('拖入'), t('把图片拖到对话框上传')],
]

export const ABOUT_TIPS: string[] = [
  t('持仓和现金只来自账本：记一笔、导入券商文件，或确认助手提出的方案；确认前都会先预览变化。'),
  t('行情可能延迟或中断：每个价格都标着来源和时间，取不到时显示不可用，成交价以券商的成交回报为准。'),
  t('价格提醒和每日例行任务只在后端运行时工作，关掉后端就不会提醒。'),
  t('助手可以查看持仓和行情，提出记账、提醒、计划和教训的方案；它不会直接修改任何数据，方案要你确认后才生效。'),
  t('助手的回答只供参考，不构成投资建议。'),
]

/** Work of others that asks to be named where it is used (NOTICE in the repository). */
export const CREDITS: { label: string; href: string; description: string }[] = [
  { label: 'TradingView Lightweight Charts\u2122', href: 'https://www.tradingview.com/', description: t('回测页面的走势图用它绘制（Copyright (c) 2026 TradingView, Inc.，Apache License 2.0）') },
]

/** A document that exists in both languages opens in that of the page. */
const inLanguage = (chinese: string, english: string): string => `${REPO}/${language() === 'en' ? english : chinese}`

export const DOC_LINKS: { label: string; href: string; description: string }[] = [
  { label: t('中文说明'), href: inLanguage('README_CN.md', 'README.md'), description: t('安装、启动和日常使用') },
  { label: t('完整使用指南'), href: inLanguage('docs/FULL_GUIDE_CN.md', 'docs/FULL_GUIDE.md'), description: t('各页面的用法') },
  { label: t('账本'), href: `${REPO}/docs/LEDGER.md`, description: t('流水、方案和确认') },
  { label: t('研究工作台'), href: inLanguage('docs/RESEARCH_CN.md', 'docs/RESEARCH.md'), description: t('实验、数据和模型连接') },
  { label: t('飞书工作台'), href: `${REPO}/docs/FEISHU_WORKBENCH.md`, description: t('推送和卡片') },
  { label: t('安全说明'), href: `${REPO}/docs/SECURITY.md`, description: t('密钥、访问和数据') },
]
