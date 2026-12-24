"""The English of what the demo's fictional owner wrote: account and stock names, notes, plans.

The generators (``core/demo_seed.py``, ``engine/scripts/create_demo.py`` and ``create_large_demo.py``) hold these texts in
Chinese; with ``--language en`` each goes through ``english`` before it is written. What the application itself says is
not here (``core/texts.py``): it is stored in Chinese, as in a real portfolio.
"""
from __future__ import annotations

from typing import Any, Mapping

LANGUAGES = ('zh', 'en')
NOTE = '演示数据：'

ENGLISH = {
    # accounts
    '长期账户': 'Long term', '研究账户': 'Research', '长持账户': 'Core holdings', '波段账户': 'Swing trades',
    # stocks of the small demo
    '示例宽基': 'Sample Broad Index', '示例研究标的': 'Sample Research Co', '示例成长股': 'Sample Growth Co',
    '示例价值股': 'Sample Value Co', '示例消费股': 'Sample Consumer Co', '示例周期股': 'Sample Cyclical Co',
    '示例新股': 'Sample New Listing', '示例新能源': 'Sample New Energy Co',
    # stocks of the large demo
    '示例霁川精密装备制造': 'Sample Clearbrook Precision Equipment', '示例澄屿新能源材料科技': 'Sample Isle Battery Materials',
    '示例远泊港口物流集团': 'Sample Farhaven Port Logistics', '示例红利低波动交易型开放式指数基金': 'Sample Dividend Low Volatility ETF',
    '示例朔岚智能传感': 'Sample Northmist Smart Sensors', '示例青砚生物医药研究开发': 'Sample Inkstone Biomedical Research',
    '示例云台半导体设备与材料股份': 'Sample Cloudterrace Semiconductor Equipment', '示例南汀互动娱乐-W': 'Sample Southbank Interactive-W',
    '示例屿光生命科学控股': 'Sample Islelight Life Sciences', '示例长汀国际金融租赁': 'Sample Longshore Financial Leasing',
    '示例岚桥家居用品': 'Sample Mistbridge Home Goods', '示例鹭洲航空设备': 'Sample Heron Aviation Equipment',
    '示例砺石建材': 'Sample Whetstone Building Materials', '示例沐野食品饮料': 'Sample Meadow Food & Drinks',
    '示例栖梧软件服务': 'Sample Plane Tree Software', '示例汀洲汽车-S': 'Sample Sandbar Motors-S',
    '示例望潮消费品控股': 'Sample Tidewatch Consumer',
    # notes of the ledger's entries
    NOTE: 'Demo data: ', '虚构的期初余额': 'fictional opening balance',
    '按计划在入场区间内买入': 'bought within the entry range, as planned', '回撤后按计划加仓': 'added after a pullback, as planned',
    '示例宽基每份分红 0.3 元，共 1200 份': 'dividend of 0.3 per unit on 1200 units of Sample Broad Index',
    '到达目标价，全部卖出': 'target reached, sold all', '虚构的账户服务费': 'fictional account fee',
    '虚构的逆回购利息': 'fictional interest on reverse repo',
    '降低杠杆': 'less leverage', '腾出现金': 'to raise cash', '每股分红': 'dividend per share',
    '收盘后补记的买入': 'purchase recorded after the close', '分批卖出': 'sold in parts', '按基金净值更新': 'updated to the net value of the funds',
    '回落后买回': 'bought back after a fall', '融资利息': 'margin interest', '全部卖出': 'sold all', '冲高减仓': 'reduced into strength',
    '买回': 'bought back', '账户服务费': 'account fee', '追加资金': 'more money put in', '回落后加仓': 'added after a fall',
    '申购': 'fund purchase', '减仓': 'reduced', '止损一半': 'stopped out of half', '买回一部分': 'bought back a part',
    '逆回购利息': 'interest on reverse repo', '买回一半': 'bought back half', '价格录错': 'price typed wrong',
    '每 10 股转增 10 股': 'ten bonus shares for every ten', '更正价格': 'price corrected', '加仓': 'added', '转出': 'withdrawal',
    '调拨到另一账户': 'moved to the other account', '换汇还融资': 'exchanged to repay the margin loan', '赎回': 'fund redemption',
    '每份分红': 'dividend per unit', '价格录错，冲销': 'price typed wrong, reversed',
    # quotes
    '停牌，没有报价': 'Suspended, no quote',
    # watchlist, plans and alerts
    '等回调到 45 附近再看，先观察两周。': 'Look again near 45; watch it for two weeks first.',
    '估值偏低，写了一份草稿计划，等价格进入区间。': 'Looks cheap; drafted a plan and waiting for the price to enter the range.',
    '数据源暂时没有它的报价，先记在这里。': 'The source has no quote for it yet; noted here for later.',
    '和持仓里的示例宽基对照着看。': 'To compare with Sample Broad Index, which I hold.',
    '示例周期股的业绩预告好于预期，博一段波段，到目标价就卖，不做长期持有。':
        'The earnings forecast of Sample Cyclical Co beat expectations. A swing trade: sell at the target, no long-term holding.',
    '股价跌破 11.2，或者正式业绩低于预告。': 'The price falls below 11.2, or the reported earnings miss the forecast.',
    '示例宽基回撤企稳后，在 58 到 61 之间把持仓加到 1200 份，长期持有，不追高。':
        'Once Sample Broad Index steadies after its pullback, add up to 1200 units between 58 and 61. Hold for the long term, no chasing.',
    '收盘跌破 54 且两周内没有收回，说明这不是短期波动，按计划离场后重新评估。':
        'A close below 54 that is not recovered within two weeks: more than a short swing. Exit as planned, then think again.',
    '价格到达目标价 13.5，按计划在 13.6 全部卖出，计划完成。': 'The target of 13.5 was reached and all was sold at 13.6, as planned. Done.',
    '示例价值股的估值处于历史低位，等回到 30 到 32 之间再分批买入，先用小仓位试探。':
        'Sample Value Co is valued near its historical low. Buy in parts between 30 and 32, starting small.',
    '下一季财报收入连续下滑，或者估值修复的逻辑被证伪。': 'Revenue falls again next quarter, or there is no sign of a rerating.',
    '单日大跌时提醒我复查，不自动处理。': 'Tells me to look again after a large fall in one day; nothing happens by itself.',
    '单一持仓不超过组合的一半。': 'No holding above half of the portfolio.',
    '助手建议：和示例成长股对照观察': "The assistant's suggestion: watch it next to Sample Growth Co",
}


def english(value: Any) -> Any:
    """``value`` with every string of the demo in English, also inside tuples, lists and mappings (and their keys)."""
    if isinstance(value, str):
        if value.startswith(NOTE) and value != NOTE:
            return ENGLISH[NOTE] + english(value[len(NOTE):])
        return ENGLISH.get(value, value)
    if isinstance(value, Mapping):
        return {english(key): english(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return type(value)(*map(english, value)) if hasattr(value, '_fields') else tuple(map(english, value))
    if isinstance(value, list):
        return [english(item) for item in value]
    return value


def words(language: str):
    """The function a generator puts its texts through."""
    if language not in LANGUAGES:
        raise ValueError(f'unknown language {language!r}: one of {", ".join(LANGUAGES)}')
    return english if language == 'en' else lambda value: value
