"""The English of the texts of the service and its routes: backtesting/service.py, sweep.py, summary.py, export.py, saved_texts.py, history,
reflection, and backend/api/backtest.py."""

ENGLISH = {
    # backend/api/backtest.py
    'CSV 导入失败: 文件内容无法读取。请检查日期 (YYYY-MM-DD) 和数字的写法, 每行都要有 date, open, high, low, close, volume':
        'The CSV was not imported: the content of the file cannot be read. Check how the dates (YYYY-MM-DD) and '
        'the numbers are written; every row needs date, open, high, low, close, volume',
    '前复权': 'Forward-adjusted',
    '不复权': 'Unadjusted',
    '后复权': 'Backward-adjusted',
    '没有找到这次回测。它可能没有保存，程序重启后就没有了；也可能记录已经删除，或者换成了后来用同样设置跑的一次。留着的都在“记录”里。':
        'This backtest was not found. It may not have been saved and was gone when the program restarted; or its record was deleted, or replaced by a '
        'later run with the same settings. What is kept is under Records.',
    '这次回测的记录已经删除了。': 'The record of this backtest has been deleted.',
    '用同样的设置后来又回测过一次，记录换成了新的那次。': 'The same settings were run again later, and the record is now that run.',
    '没有找到这次找参数的结果。只留最近 {count} 次，再早的请重新找一次。':
        'This parameter search was not found. The last {count} are kept; search again for an earlier one.',
    '找参数': 'Parameter search',
    '未知策略: {name}. 可用策略: {known}': 'Unknown strategy: {name}. Available strategies: {known}',
    '{days} 的行情在导入时还没有收盘确定, 是临时数据, 没有导入; 收盘后再导入这一天':
        'The prices of {days} were not final when the file was imported (the market had not closed), so they were '
        'left out; import this day again after the close',
    '请求体不能为空，需要 JSON 对象': 'The request is empty; a JSON object is needed',
    '请求体不是有效的 JSON': 'The request is not valid JSON',
    '请求体嵌套太深': 'The request is nested too deeply',
    '回测已经完成，不能再取消': 'The backtest is already completed and can no longer be cancelled',
    '回测已经失败，不能再取消': 'The backtest has already failed and can no longer be cancelled',
    '回测已经取消，不能再取消': 'The backtest is already cancelled',
    'format 只能是 csv 或 json': 'format can only be csv or json',
    'part 只能是 {parts}': 'part can only be {parts}',
    '回测还没有完成，完成后才能导出': 'The backtest is not completed yet; it can be exported when it is',
    '请给出股票代码，例如 600519、00700、AAPL': 'Give the code of the stock, for example 600519, 00700 or AAPL',
    'CSV 导入失败: 文件超过 {size} MB; 一次请只导入一只股票的日线':
        'The CSV was not imported: the file is larger than {size} MB; import the daily prices of one stock at a time',
    'CSV 表头有重复列名: {names}; 请删除或重命名重复的列':
        'the header of the CSV has the same column name twice: {names}; delete or rename the repeated column',
    '策略不存在: {strategy_id}': 'The strategy does not exist: {strategy_id}',
    '未找到回测记录': 'The backtest record was not found',
    '数据下载失败: {e}': 'The prices were not downloaded: {e}',
    '数据下载失败：{why}': 'The prices were not downloaded: {why}',
    'CSV 导入失败: {e}': 'The CSV was not imported: {e}',
    '预设方法列表暂时不可用': 'The list of preset methods is not available at the moment',
    '、': ', ',
    # backtesting/history/__init__.py
    'v3.2.1 或更早': 'v3.2.1 or earlier',
    '旧版本（{version}）': 'an older version ({version})',
    '用{version}做的回测，只留下了当时的主要数字、大概的走势和成交；算法和现在不同，不能和新的比较，也不能重跑。没有的部分：{missi'
    'ng}。':
        'Made with {version}, which kept only the main figures, a rough curve and the fills. The method was another one: it '
        'cannot be compared with new runs or run again. Missing: {missing}.',
    '{version}保存的回测，{period}': 'A backtest saved by {version}, {period}',
    '这条记录只保留了汇总指标、抽样净值和成交明细，没有“一直持有”和指数的对比。':
        'This record has only the summary figures, samples of the net value and the fills, and no comparison with '
        'holding the stock or an index.',
    '{version}保存的记录：这个指标算不出时记为 0，和真实的 0 分不开，这里不显示':
        'Saved by {version}, which wrote 0 for a figure it could not work out; that cannot be told from a real 0, '
        'so it is not shown here',
    '运行清单（设定、数据指纹、引擎和费用表版本）：不能按原来的设定重跑，也不能核对当时用的行情':
        'the run manifest (settings, data fingerprint, versions of the backtest engine and the fee table): it cannot be run '
        'again with the same settings, and the prices used cannot be checked',
    '运行清单': 'run manifest',
    '“一直持有”和指数的对比': 'the comparison with holding the stock and with an index',
    '对照收益': 'returns to compare with',
    '每一笔完整交易（买入到卖出）的明细': 'the details of every completed trade (from purchase to sale)',
    '完整交易明细': 'details of the completed trades',
    '没有成交的信号': 'signals that were not filled',
    '未成交信号': 'signals not filled',
    '期末仍持有的仓位按最后收盘价估值的标记': 'the mark on a position still held at the end and valued at the last close',
    '期末估值标记': 'mark of the valuation at the end',
    '回测用的 K 线': 'the daily bars used',
    'K 线': 'daily bars',
    '月度收益': 'monthly returns',
    '每日净值：旧版本只保存了最多约 300 个抽样点': 'the daily net value: the older version saved at most about 300 samples',
    '每日净值': 'daily net value',
    '夏普比率、胜率等其余指标：旧版本算不出时记为 0，和真实的 0 分不开，这里不显示（保存的原值在 legacy.saved_metrics）':
        'the other figures, such as the Sharpe ratio and the win rate: the older version wrote 0 for one it could '
        'not work out, which cannot be told from a real 0, so they are not shown here (the values as saved are in '
        'legacy.saved_metrics)',
    '其余指标': 'other figures',
    '每笔成交的费用明细和成交原因': 'the fees and the reason of every fill',
    '成交的费用明细和原因': 'fees and reasons of the fills',
    '{version}保存的记录没有“一直持有”的对照。': 'A record saved by {version} has no comparison with holding the stock.',
    '{version}保存的记录没有指数对比。': 'A record saved by {version} has no comparison with an index.',
    '{first} 至 {last}（{span}）': '{first} to {last} ({span})',
    '区间不详': 'period unknown',
    '，这个方法收益 {total}': ': this method returned {total}',
    '，收益不可用': ': the return is not available',
    '，共 {count} 笔成交。': ', {count} {count:fill|fills}.',
    '，没有成交记录。': ', no fills recorded.',
    '，最大回撤 {drawdown}': ', largest drawdown {drawdown}',
    '，最大回撤不到 0.0001%': ', largest drawdown below 0.0001%',
    '{version}保存的记录里没有可用的值': 'The record saved by {version} has no usable value',
    '按{version}当时的费用和成交规则计算': 'Worked out with the fees and fill rules of {version}',
    '净值曲线': 'the net value curve',
    # backtesting/reflection/llm_reflector.py

    '做完的交易里，亏的比赚的多': 'In the finished trades more was lost than won',
    'AI 解读': 'AI reading',
    '回测': 'Backtest',
    '## 策略分析: {name}\n': '## Reading of the strategy: {name}\n',
    '*规则分析 (未使用 LLM)*\n': '*Made by rules (no language model was used)*\n',
    '\n这些结论来自同一段历史，没有在别的时间段检验过；不要据此在同一段历史上调参。':
        '\nThese conclusions come from one stretch of history and were not checked on another; do not use them to '
        'tune the parameters on the same history.',
    '最大回撤 {drawdown}：用这个方法持有，要能承受这样的下跌':
        'Largest drawdown {drawdown}: holding with this method means being able to bear such a fall',
    '完整交易的胜率 {win_rate}，多数交易是亏的': 'Win rate of the completed trades {win_rate}: most trades lost money',
    '只有 {closed} 笔完整交易，交易统计的偶然性很大':
        'Only {closed} completed {closed:trade|trades}: the trade statistics depend largely on chance',
    '完整交易 {closed} 笔，交易频繁，费用和滑点占收益的比重大':
        '{closed} completed {closed:trade|trades}: it trades often, and fees and slippage take a large share of '
        'the return',
    '夏普比率为负：扣除无风险收益后，承担的波动没有换来回报':
        'Negative Sharpe ratio: after the risk-free return, the volatility taken on was not rewarded',
    '总收益 {total} 低于同期一直持有的 {same}':
        'Total return {total}, less than the {same} of holding the stock over the same time',
    '总收益 {total} 低于同期的{price} {same}': 'Total return {total}, less than the {same} of “{price}” over the same time',
    '\n**主要事实**:': '\n**Main facts**:',
    '\n': '\n',
    '最大回撤达 {drawdown}，持有期间要能承受这样的下跌':
        'The largest drawdown was {drawdown}; you have to be able to bear such a fall while holding',
    '完整交易的胜率只有 {win_rate}': 'The win rate of the completed trades was only {win_rate}',
    '这段历史上总收益为负 ({total})': 'The total return over this history was negative ({total})',
    '利润因子小于 1：全部亏损多于全部盈利': 'Profit factor below 1: all losses together were larger than all profits',
    '年化收益': 'Annualized return',
    '夏普比率': 'Sharpe ratio',
    '{figure}没有数值（{why}）': '{figure} has no value: {why}',
    '{figure}没有数值': '{figure} has no value',
    # backtesting/export.py
    '没有报出去': 'never sent',
    '过期了': 'expired',
    '成交了一部分': 'filled in part',
    '后来成交了': 'filled later',
    '没有成交': 'not filled',
    '数据结束时还在等': 'still waiting when the data ended',
    '撤掉了': 'withdrawn',
    '比较的对象': 'Compared',
    '收益 %': 'Return %',
    '年化 %': 'Per year %',
    '最大回撤 %': 'Max drawdown %',
    '波动 %': 'Volatility %',
    '夏普': 'Sharpe',
    '平均仓位 %': 'Average share invested %',
    '做完的笔数': 'Finished trades',
    '胜率 %': 'Winners %',
    '最后的净值': 'Final value',
    '第几笔': 'No.',
    '买入日': 'Bought on',
    '买入价': 'Bought at',
    '买入股数': 'Shares bought',
    '卖出日': 'Sold on',
    '卖出价': 'Sold at',
    '卖出股数': 'Shares sold',
    '交易日数': 'Trading days',
    '成本': 'Cost',
    '盈亏': 'Profit',
    '费用合计': 'Fees in all',
    '滑点（已在成交价里）': 'Slippage (already in the prices)',
    '最差 %': 'Worst %',
    '最好 %': 'Best %',
    '为什么卖': 'Why it was sold',
    '买卖': 'Side',
    '股数': 'Shares',
    '说明': 'Remark',
    '期末按收盘价算，没有真的卖出': 'valued at the last close, not really sold',
    '其中现金': 'Cash in it',
    '累计收益 %': 'Return so far %',
    '回撤 %': 'Drawdown %',
    '仓位 %': 'Share invested %',
    '结果': 'Result',
    '每笔交易': 'Trades',
    '没有成交的委托': 'Orders that were not filled',
    '每天': 'Every day',
    '设定': 'Settings',
    '核对用': 'For checking',
    '检查的结论': 'Verdict of the checks',
    '信号日': 'Day of the signal',
    '原因': 'Reason',
    '后来': 'What became of it',
    '除权日': 'Ex-date',
    '发生了什么': 'What happened',
    '每股现金': 'Cash per share',
    '每股多出的股数': 'New shares per share',
    '参考价是前收盘的几倍': 'Reference price / close before',
    '当时拿着的股数': 'Shares held then',
    '账上多了钱': 'Money received',
    '账上多了股': 'Shares received',
    '到账日': 'Paid on',
    '价格（含分红）': 'Price with dividends',
    '价格（不含分红）': 'Price without dividends',
    '没有这段时间的分红数据，这里的收益都不含分红。': 'There are no data on the dividends of this time: no return here has them in it. ',
    '哪一类': 'Group',
    '用的是': 'Used',
    '数值': 'Value',
    '谁定的': 'Chosen by',
    '默认': 'default',
    '自己选的': 'you',
    '还要知道的': 'Good to know',
    '{text}（{child}）': '{text} ({child})',
    '[{title}]': '[{title}]',
    # backtesting/page_result.py: what the last close decided
    '按 {day} 的收盘，这个方法下一个交易日要{what}。这是照规则算出来的，不是买卖建议。':
        'After the close of {day} this method will {what} on the next trading day. That is what its rules say, not advice to trade.',
    '在跌到 {level} 时卖出': 'sell when the price falls to {level}',
    '开盘买入 {count} 股': 'buy {count} {count:share|shares} at the open',
    '开盘卖出 {count} 股': 'sell {count} {count:share|shares} at the open',
    '限价 {level} 买入 {count} 股': 'buy {count} {count:share|shares} at {level} or lower',
    '限价 {level} 卖出 {count} 股': 'sell {count} {count:share|shares} at {level} or higher',
    '开盘全部买入': 'buy with all the money at the open',
    '开盘全部卖出': 'sell everything at the open',
    # backtesting/saved_texts.py
    'SMA金叉策略': 'SMA crossover',
    'SMA 双均线金叉策略': 'Buys and sells at the crossing of two simple moving averages (SMA)',
    'RSI均值回归策略': 'RSI mean reversion',
    'RSI 均值回归策略': 'Buys after a fall and sells after a rise, both told by the RSI',
    '双均线ATR止损策略': 'Two moving averages with an ATR stop',
    '双均线 + ATR 止损策略': 'Two moving averages, with a stop-loss set by the ATR',
    '': '',
    # backtesting/service.py
    '预设方法尚未安装（缺少 backtesting/presets.py），请改用策略 id 或升级':
        'The preset methods are not installed (backtesting/presets.py is missing); use a strategy id or update',
    '完成': 'Done',
    '本地缓存': 'from the local cache',
    '下载中，第一次要 5 到 20 秒': 'downloading, 5 to 20 seconds the first time',
    '正在排队': 'Waiting for its turn',
    '正在试 {name}': 'Trying {name}',
    '正在下载 {name} 的行情，第一次要 5 到 20 秒': 'Downloading the prices of {name}, 5 to 20 seconds the first time',
    '正在读行情': 'Reading the prices',
    '正在下载行情，第一次要 5 到 20 秒': 'Downloading the prices, 5 to 20 seconds the first time',
    '正在生成演示行情': 'Making the prices of the demo',
    '正在准备行情': 'Getting the prices',
    '正在逐日模拟交易': 'Trading day by day',
    '正在算结果': 'Working out the results',
    '演示数据（本地生成）': 'demo data (made on this computer)',
    '上证指数': 'SSE Composite Index',
    '上证50': 'SSE 50',
    '沪深300': 'CSI 300',
    '科创50': 'STAR 50',
    '中证1000': 'CSI 1000',
    '中证500': 'CSI 500',
    '深证成指': 'SZSE Component Index',
    '创业板指': 'ChiNext Index',
    '恒生指数': 'Hang Seng Index',
    '恒生科技指数': 'Hang Seng TECH Index',
    '纳斯达克综合指数': 'Nasdaq Composite Index',
    '道琼斯工业平均': 'Dow Jones Industrial Average',
    '标普500': 'S&P 500',
    '印花税': 'Stamp duty',
    '过户费': 'Transfer fee',
    '交易费': 'Trading fee',
    '证监会征费': 'SFC levy',
    '会财局征费': 'AFRC levy',
    'SEC 费': 'SEC fee',
    '过户费 {rate}': 'transfer fee {rate}',
    '交易费 {rate}': 'trading fee {rate}',
    '证监会征费 {rate}': 'SFC levy {rate}',
    '会财局征费 {rate}': 'AFRC levy {rate}',
    '卖出': 'Sell',
    '买入': 'Buy',
    '双边': 'Buy and sell',
    '股票代码': 'Stock code',
    '方法': 'Method',
    '策略': 'Strategy',
    '参数': 'Parameters',
    '区间': 'Period',
    '开始日期': 'Start date',
    '结束日期': 'End date',
    '本金': 'Capital',
    '佣金率': 'Commission rate',
    '买入佣金率': 'Commission rate for purchases',
    '卖出佣金率': 'Commission rate for sales',
    '最低佣金': 'Minimum commission',
    '滑点': 'Slippage',
    '每手股数': 'Lot size',
    '复权方式': 'Price adjustment',
    '允许不复权': 'Allow unadjusted prices',
    '标签': 'Tags',
    '备注': 'Note',
    '存进记录': 'Keep in the records',
    '生成解读': 'Make an AI reading',
    '不支持的 spec 版本 {version} (当前 {current})':
        'version {version} of the rule is not supported (this program uses {current})',
    '每手股数规则': 'the rule for the lot size',
    '佣金（含市场默认值）': 'the commission (with the defaults of the market)',
    '撮合规则（涨跌停、T+1、成交量上限等）': 'the fill rules (price limits, T+1, share of the volume and so on)',
    '税费表': 'the fee table',
    '“一直持有”对照的规则': 'the rules of the comparison with holding',
    '每手 {minimum} 股': 'lots of {minimum} shares',
    '{market}费率（{fees}）': 'Fees ({market}): {fees}',
    '准备数据': 'Prepare data',
    '模拟交易': 'Simulate trades',
    '统计': 'Work out figures',
    '{label}不能为空': '{label} cannot be empty',
    '这段区间没有可以交易的日子，算不出“一直持有”的对照收益。':
        'There is no day to trade on in this period, so the return of holding the stock cannot be worked out.',
    '每手按 {minimum} 股（请核对）': 'lots of {minimum} shares assumed (please check)',
    '按 1 股交易': 'traded by the single share',
    '最少 {minimum} 股，之后 1 股递增': 'at least {minimum} shares, then one by one',
    '{when} 起 {rate}%': '{rate}% from {when}',
    '{rate}（{changes}）': '{rate} ({changes})',
    '佣金 {rate} 最低 {least} {unit}': 'commission {rate} (at least {least} {unit})',
    '{fees}，滑点 {slippage}%，次日开盘成交，前复权，{compare}':
        "{fees}; slippage {slippage}%; filled at the next day's open; forward-adjusted prices; {compare}",
    '{fees}，滑点 {slippage}%，下一个交易日开盘成交，前复权，{compare}':
        '{fees}, slippage {slippage}%, filled at the next open, forward-adjusted prices, {compare}',
    '日期应写成 YYYY-MM-DD, 收到 {value}': 'a date is written YYYY-MM-DD; received {value}',
    '日期不能早于 {earliest_date}': 'the date cannot be earlier than {earliest_date}',
    '请求': 'Request',
    '不认识的字段 {name}': 'Unknown field {name}',
    '请求格式不正确': 'The request is not in the right form',
    '请求体必须是 JSON 对象': 'The request must be a JSON object',
    '解读没有生成（内部错误）': 'The reading was not made (internal error)',
    '最低佣金不能为负数，收到 {value}': 'Minimum commission cannot be negative; received {value}',
    '滑点必须是 0 到 1 之间的小数（0.0005 表示 0.05%），收到 {value}':
        'Slippage must be a decimal between 0 and 1 (0.0005 is 0.05%); received {value}',
    '按同样的本金 {capital} {unit}、每手股数和费用，一直持有 {ticker} 也买不进{why}，没有“一直持有”的对照收益；这一栏是不可用，不是 0。':
        'With the same capital of {capital} {unit}, lot size and fees, {ticker} could not be bought to hold '
        'either{why}, so there is no return of holding to compare with. The figure is not available, which is not '
        'the same as 0.',
    '“一直持有”的对照没有算出来（内部错误，详情见服务端日志）；这一栏是不可用，不是 0。':
        'The comparison with holding the stock could not be worked out (internal error, see the server log). The '
        'figure is not available, which is not the same as 0.',
    '没有“一直持有”的对照收益': 'There is no return of holding the stock to compare with',
    ' · ': ' · ',
    '佣金 0': 'no commission',
    '不存在的日期 {value}': 'there is no date {value}',
    '{label}必须大于 {gt}': '{label} must be more than {gt}',
    '预设方法内部出错，详情见服务端日志': 'Internal error in the preset method; see the server log',
    '买入日期：{exc}': 'Buy date: {exc}',
    '{amount}，买得起一手的整数本金': '{amount}, a round capital that pays for one lot',
    '有些日子本金 {capital} 买不起一手：最贵时 {shares} 股要 {cost}（{day}）。':
        'On some days the capital of {capital} does not pay for one lot: {shares} {shares:share|shares} cost {cost} at the dearest ({day}).',
    '{name} 是指数，不能买卖。可以回测跟踪它的 ETF，例如沪深300 用 510300。':
        '{name} is an index and cannot be bought. Test an ETF that follows it, 510300 for the CSI 300 for example.',
    '请在预设方法 (preset) 和策略 (strategy) 中选一个': 'Choose either a preset method (preset) or a strategy (strategy)',
    '参数 (params) 必须是对象': 'The parameters (params) must be an object',
    '没有可用的策略列表': 'There is no list of strategies',
    '对比指数只能是 auto、none 或指数的代码（例如 IDX:000300）':
        'The index can only be auto, none or the code of an index (such as IDX:000300)',
    '开始日期 {start} 必须早于结束日期 {end}': 'Start date {start} must be earlier than the end date {end}',
    '本金必须是大于 0 的数字': 'The capital must be a number above 0',
    '这条记录是旧版本保存的，缺少当时的设定，无法重跑':
        'This record was saved by an older version without its settings, so it cannot be run again',
    '演示数据的记录只能在演示模式下重跑，真实记录只能在正常模式下重跑':
        'A record with demo data can only be run again in the demo, and a real one only outside it',
    '类 {before} → {after}': 'class {before} → {after}',
    '源码 {before} → {after}': 'source {before} → {after}',
    '依赖的代码 {changes}': 'code it depends on: {changes}',
    '演示模式没有指数行情，没有和大盘指数比较。': 'The demo has no index prices, so there is no comparison with a market index.',
    '{days} 等 {count} 天': '{days} and more ({count} days in all)',
    '{name} 的行情在 {days} 处由本地缓存里两次下载拼接而成，无法核对复权锚点，拼接处可能有假的涨跌；没有和指数比较。指数一栏显示为不可用，不是 0。':
        'The prices of {name} join two downloads of the local cache at {days}. The base of the price adjustment '
        'cannot be checked and there may be false price moves at the join, so there is no comparison with the '
        'index: its figure is shown as not available, not as 0.',
    '{name} 在 {days} 的 K 线是收盘前取得的临时数据，已去掉，也没能重新下载；这些天没有指数的最终行情，没有和指数比较。指数一栏显示为不可用，不是 0。':
        'The daily bars of {name} for {days} were taken before the close; they were removed and could not be '
        'downloaded again. Without the final prices of these days there is no comparison with the index: its '
        'figure is shown as not available, not as 0.',
    '（这些是回测期间的交易日；{years} 年没有{name}所在市场的休市表，无法确认这些天休市）':
        ' (these are trading days of the backtest; there is no holiday table for {years} of the market of {name}, '
        'so it cannot be confirmed that it was closed)',
    '（这些是回测期间的交易日，不是{name}所在市场的休市日）':
        ' (these are trading days of the backtest, and the market of {name} was not closed)',
    '{name} 在 {days} 没有行情{why}，本地有 {first}~{last}；不能用前一天的收盘价代替，没有和指数比较。指数一栏显示为不可用，不是 0。':
        'There are no prices of {name} for {days}{why}; stored here are {first} to {last}. The close of the day '
        'before cannot stand in for them, so there is no comparison with the index: its figure is shown as not '
        'available, not as 0.',
    '{name} 在 {days} 有行情，但按休市表那几天{name}所在市场休市；指数数据与交易日历矛盾，没有和指数比较。指数一栏显示为不可用，不是 0。':
        'There are prices of {name} for {days}, but by the holiday table the market of {name} was closed on those '
        'days. The index data contradicts the trading calendar, so there is no comparison with the index: its '
        'figure is shown as not available, not as 0.',
    '它依赖的指标和策略代码（backtesting/factors、backtesting/strategies 下的模块）':
        'the indicator and strategy code it depends on (the modules in backtesting/factors and '
        'backtesting/strategies)',
    '新增 {path}': 'added {path}',
    '{label}必须是 0 到 1 之间的小数（0.0003 表示 0.03%），收到 {value}':
        '{label} must be a decimal between 0 and 1 (0.0003 is 0.03%); received {value}',
    '交易成本的设定不正确': 'The settings of the trading costs are not right',
    '卖出 SEC 费按当时费率': 'SEC fee on sales at the rate of the day',
    '{fees}，滑点 {slippage}%，次日开盘成交，后复权，{compare}':
        "{fees}; slippage {slippage}%; filled at the next day's open; backward-adjusted prices; {compare}",
    '{fees}，滑点 {slippage}%，下一个交易日开盘成交，后复权，{compare}':
        '{fees}, slippage {slippage}%, filled at the next open, backward-adjusted prices, {compare}',
    '{fees}，滑点 {slippage}%，次日开盘成交，不复权，{compare}':
        "{fees}; slippage {slippage}%; filled at the next day's open; unadjusted prices; {compare}",
    '{fees}，滑点 {slippage}%，下一个交易日开盘成交，不复权，{compare}':
        '{fees}, slippage {slippage}%, filled at the next open, unadjusted prices, {compare}',
    '对比{index}': 'compared with {index}',
    '不对比指数': 'not compared with an index',
    '{label}不能小于 {ge}': '{label} cannot be less than {ge}',
    '请求参数不正确，请检查后重试': 'Something in the request is not right; check it and try again',
    '同时进行的回测已有 {count} 个，请等其中一个完成后再试':
        '{count} {count:backtest is|backtests are} already running; wait until one is completed and try again',
    '演示模式只能回测演示持仓里的股票：{allowed}': 'The demo can only backtest the stocks of its own portfolio: {allowed}',
    '对比指数：{exc}': 'Index: {exc}',
    '自定义区间需要开始日期 (start_date)': 'A custom period needs a start date (start_date)',
    '区间 {period} 按今天自动计算；要指定日期请把 period 设为 custom':
        'Period {period} is counted back from today; to choose the dates set period to custom',
    '买入日期 {entry_day} 晚于回测结束日期 {end}': 'Buy date {entry_day} is after the end date of the backtest, {end}',
    '参数 {changes}': 'parameters: {changes}',
    '服务器暂时不能开始新的回测，请稍后再试': 'The server cannot start another backtest at the moment; try again later',
    '{name} 行情无法获取（本地没有，下载也没有成功），没有和指数比较；指数一栏显示为不可用，不是 0。':
        'The prices of {name} are not available (none are stored here and the download failed), so there is no '
        'comparison with the index: its figure is shown as not available, not as 0.',
    '回测还没有完成，完成后才能生成解读': 'The backtest is not completed yet; the reading can be made when it is',
    '解读没有生成（{kind}）': 'The reading was not made ({kind})',
    '不再使用 {path}': 'no longer uses {path}',
    '策略 {name} 没有参数 {key}；可用参数：{known}': 'The strategy {name} has no parameter {key}; its parameters: {known}',
    '参数 {key} 必须是有限的数字，收到 {value}': 'The parameter {key} must be a finite number; received {value}',
    '参数 {key} 必须是 true 或 false，收到 {value}': 'The parameter {key} must be true or false; received {value}',
    '{label}必须小于 {lt}': '{label} must be less than {lt}',
    '买入日期 {entry_day} 早于回测开始日期 {start}；请把开始日期提前':
        'Buy date {entry_day} is before the start date of the backtest, {start}; choose an earlier start date',
    '对比指数（“auto”现在是 {index}）': 'the comparison index (“auto” now means {index})',
    '预设方法 {name} 现在不可用，无法按当时的设定重跑':
        'The preset method {name} is not available now, so it cannot be run again with its settings',
    '策略 {name} 现在不可用，无法重跑：{exc}': 'The strategy {name} is not available now and cannot be run again: {exc}',
    '没有取到行情：{exc}': 'No prices were received: {exc}',
    '回测内部错误，详情见服务端日志': 'Internal error in the backtest; see the server log',
    '解读没有启动（服务器忙）': 'The reading was not started (the server is busy)',
    '运行环境的版本': 'the versions of the software it runs on',
    '买入印花税按当时税率，卖出印花税含在卖出佣金里':
        'stamp duty on purchases at the rate of the day, on sales included in the commission',
    '卖出印花税含在卖出佣金里': 'stamp duty on sales included in the commission',
    '{label}不能大于 {le}': '{label} cannot be more than {le}',
    '保存的规则无法在这个版本重放：{exc}': 'The saved rule cannot be repeated in this version: {exc}',
    '未记录': 'not recorded',
    '读不到': 'not readable',
    '印花税按当时税率（双边）': 'stamp duty on purchases and sales at the rate of the day',
    '卖出印花税按当时税率': 'stamp duty on sales at the rate of the day',
    '{label}必须是整数': '{label} must be a whole number',
    '回测内部错误（未知），详情见服务端日志': 'Internal error in the backtest (unknown); see the server log',
    '{label}必须是有限的数字': '{label} must be a finite number',
    '不比较': 'no comparison',
    '{label}必须是 true 或 false': '{label} must be true or false',
    '{label}必须是文本': '{label} must be text',
    '去掉了 {names}': 'without {names}',
    '新增 {names}': 'added {names}',
    '{label}必须是对象': '{label} must be an object',
    '{label}必须是列表': '{label} must be a list',
    '{label}太长': '{label} is too long',
    '{label}只能是 {expected}': '{label} can only be {expected}',
    '{label}格式不正确': '{label} is not in the right form',
    ' 或 ': ' or ',
    # backtesting/summary.py
    '把总收益按实际日历天数折算成每年的复合收益；不到 360 天不计算。':
        'The total return as a compound rate per year, by calendar days; not worked out below 360 days.',
    '年化收益除以最大回撤的绝对值；不到 360 天不计算。': 'The annualized return divided by the size of the largest drawdown; not worked out below 360 days.',
    '回测区间只有 {days} 天，不到一年：折算成每年的收益会夸大，所以年化收益和收益回撤比没有算。':
        'The period has only {days} {days:day|days}, less than a year: a return per year would exaggerate, so there is no annualized return and no ratio '
        'of return to drawdown.',
    '期末估值（仍持有，按最后收盘价估值，不是真实卖出）': 'Valued at the end (still held, at the last close, not a real sale)',
    '元': 'CNY',
    '港元': 'HKD',
    '美元': 'USD',
    '信号': 'Signal',
    '条件买入': 'Condition',
    '条件卖出': 'Condition',
    '止损': 'Stop-loss',
    '止盈': 'Target',
    '回落': 'Fall from the high',
    '从高点回落': 'Trailing stop',
    '到期': 'Longest holding time',
    '拿满天数': 'Held long enough',
    '期末估值': 'Valued at the end (not sold)',
    '还拿着': 'Still held',
    '期末还拿着的股票按最后收盘价算，已经扣掉卖出要付的费用和税；图上的最后一点和表里的收益是同一个数。':
        'Shares still held at the end count at the last close, less the fees and the tax of selling them, so the last point of a line and '
        'the return in the table are the same number.',
    '其他费用': 'Other fees',
    '没有付过费用。': 'Nothing was paid.',
    '{label} {amount}': '{label} {amount}',
    '一共 {total}：{parts}。': '{total} in all: {parts}.',
    '最后一天实际卖不出（{blocked}），不能按这个价格成交':
        'It could not really be sold on the last day ({blocked}), and not at this price',
    '期末资产相对本金的涨跌，已扣除全部费用和滑点。': 'The change of the final value against the capital, after all fees and slippage.',
    '把总收益按实际日历天数折算成每年的复合收益；不足一年时偶然性很大。':
        'The total return as a compound return per year, by the actual number of calendar days; for less than a '
        'year it depends largely on chance.',
    '净值从此前最高点下跌的最大幅度。': 'The largest fall of the net value from an earlier high.',
    '净值低于此前最高点的最长连续交易日数。': 'The longest run of trading days with the net value below an earlier high.',
    '日收益的标准差乘以 √252，衡量净值波动有多大。':
        'The standard deviation of the daily returns times √252; it measures how much the net value moves.',
    '每承担一份波动换来多少超额收益（无风险利率按 3%）；少于 60 个交易日不计算。':
        'The excess return for each unit of volatility taken on (with a risk-free rate of 3%); not worked out for '
        'fewer than 60 trading days.',
    '与夏普相同，但只把下跌的波动算作风险；少于 60 个交易日不计算。':
        'Like the Sharpe ratio, but only moves downward count as risk; not worked out for fewer than 60 trading '
        'days.',
    '年化收益除以最大回撤的绝对值。': 'The annualized return divided by the size of the largest drawdown.',
    '历史上最差的 5% 交易日里，单日亏损至少有这么多（日收益的 5% 分位数）。':
        'On the worst 5% of the trading days the loss of the day was at least this large (the 5% quantile of the '
        'daily returns).',
    '完整交易（买入到全部卖出）中盈利的比例；持平和期末仍持有的不计。':
        'The share of completed trades (from the purchase to the sale of everything) with a profit; trades that '
        'broke even or are still held at the end do not count.',
    '平均每笔盈利除以平均每笔亏损（盈亏比）。': 'The average profit per trade divided by the average loss per trade.',
    '全部盈利之和除以全部亏损之和（利润因子），大于 1 才是整体赚钱。':
        'The sum of all profits divided by the sum of all losses; only above 1 did the trades make money as a '
        'whole.',
    '每股从买入到卖出平均持有的日历天数。': 'The average number of calendar days a share was held from purchase to sale.',
    '已经完成的交易笔数（从空仓买入到全部卖出算一笔）。':
        'The number of completed trades (from the first purchase to the sale of everything is one trade).',
    '交易笔数，含期末仍持有、按收盘价估值的一笔。': 'The number of trades, with the one still held at the end and valued at the close.',
    '同一只股票按同样的本金、费用、滑点、整手和次日开盘成交一直持有的收益；买不进时不可用。':
        'The return of holding the same stock the whole time, with the same capital, fees, slippage and whole '
        "lots, filled at the next day's open; not available when it could not be bought.",
    '同一只股票按同样的本金、费用、滑点、整手一直持有的收益，从第一个能买的开盘买起，一天买不完的接着买；没买够时换成这只股票价格本身的涨跌。':
        'The return of holding the same stock the whole time with the same capital, fees, slippage and whole lots, bought from the first '
        'open that sells any, over several days when one is not enough; when it could not buy enough, the change of the price of the stock by itself.',
    '这个方法的总收益减去一直持有的收益。': 'The total return of this method less the return of holding the stock.',
    '这个方法的总收益减去一直持有的收益；一直持有没买够时，减去这只股票价格本身的涨跌。':
        'The total return of this method less the return of holding the stock, or less the change of the price of the stock by itself when holding '
        'could not buy enough.',
    '整个账户每天的收益减去当时的无风险利率，平均值除以波动，折算成一年；没投出去的现金也算在内。少于 60 个交易日不计算。':
        'The daily return of the whole account less the risk-free rate of the time: its average over its volatility, for a year. Cash that is not '
        'invested counts too. Not worked out for fewer than 60 trading days.',
    '价格（含分红）{change}': 'the price with dividends {change}',
    '价格（不含分红）{change}': 'the price without dividends {change}',
    '{days} 天': '{days} {days:day|days}',
    '{first} 至 {last}（{span}），这个方法收益 {total}': '{first} to {last} ({span}): this method returned {total}',
    '下载到的没有通过核对，没有采用': 'the downloaded ones did not pass the checks and were not taken',
    '未能下载': 'nothing could be downloaded',
    '{ticker} 的行情比请求的 {start}~{end} 短：{why}。收益和年化按实际有数据的区间计算。':
        'The prices of {ticker} do not cover all of {start} to {end}: {why}. The return and the annualized return '
        'are worked out for the period with data.',
    '只含开高低收、成交量和成交额，不含涨跌幅、换手率和引擎算出的指标列':
        'only open, high, low, close, volume and turnover value, without the change, the turnover rate and the '
        'indicators worked out by the engine',
    '含全部 K 线列，但不含引擎由 K 线算出的指标列（均线、RSI 等）':
        'all columns of the daily bars, without the indicators the engine works out from them (moving averages, '
        'RSI and so on)',
    '最后一天停牌或没有行情，实际卖不出，不能按这个价格成交':
        'Suspended or without prices on the last day: it could not really be sold, and not at this price',
    '最后一天一字跌停，实际卖不出，不能按这个价格成交':
        'Locked at the lower price limit all day on the last day: it could not really be sold, and not at this '
        'price',
    '其中 {quantity} 股是最后一天买入的（A 股 T+1，当天不能卖出），实际卖不出，不能按这个价格成交':
        '{quantity} of these shares were bought on the last day (A-shares are T+1: they cannot be sold on the day '
        'of purchase). They could not really be sold, and not at this price',
    '{years} 年': '{years} {years:year|years}',
    '约 {years} 年': 'about {years} years',
    '约 {months} 个月': 'about {months} months',
    '{said}（年化 {annual}）': '{said} ({annual} annualized)',
    '一直持有 {hold}': 'holding {hold}',
    '{index} {change}': '{index} {change}',
    '{said}；同期{compared}': '{said}; over the same time: {compared}',
    '下载失败': 'the download failed',
    '参数是在这同一段历史上看的结果，没有在别的时间段或别的股票上检验；在同一段历史上反复调参，结果会越来越好看，但不代表未来。':
        'The result was seen on this one stretch of history and not checked on another period or another stock. '
        'Tuning the parameters on the same history again and again makes the result look better and better, but '
        'says nothing about the future.',
    '这个结果只来自一段历史、一只股票。在同一段历史上反复改数字，结果会越来越好看，但不代表以后。':
        'This comes from one stretch of history and one stock. Changing the numbers on it again and again makes the result look '
        'better, and says nothing about later.',
    '佣金按{market}默认 0 估算（多数美股券商零佣金），与你券商的实际收费可能不同，可在高级设置里修改。':
        'The commission is estimated with the default for the market ({market}): 0 (most brokers for US stocks '
        'charge none). Your broker may charge something else; you can change it in the advanced settings.',
    '佣金按{market}默认 0 估算（多数美股券商零佣金），与你券商的实际收费可能不同，可以在“设定”里改成你自己的。':
        'The commission is estimated with the default for the market ({market}): 0 (most brokers for US stocks charge none). '
        'Your broker may charge something else; enter your own in the settings of the backtest.',
    '佣金按{market}默认 {rate}%（每笔最低 {least} {unit}）估算，与你券商的实际费率可能不同，可在高级设置里修改。':
        'The commission is estimated with the default for the market ({market}): {rate}% (at least {least} {unit} '
        'per order). The rate of your broker may differ; you can change it in the advanced settings.',
    '佣金按{market}默认 {rate}%（每笔最低 {least} '
    '{unit}）估算，与你券商的实际费率可能不同，可以在“设定”里改成你自己的。':
        'The commission is estimated with the default for the market ({market}): {rate}% (at least {least} {unit} per order). '
        'The rate of your broker may differ; enter your own in the settings of the backtest.',
    'v3.2 没有计算的{fees}按成交日的费率另计。':
        'What v3.2 did not count ({fees}) is charged on top at the rates of the day of the fill.',
    '旧版请求（没有 fee_basis）的卖出佣金率 {sent}% 按 v3.2 的含义理解为已含{fees}：卖出时按 {sent}% '
    '收取，不再另收{fees}；{on_top}要让卖出佣金只是佣金、{fees}另计，请求里加 fee_basis: "commission_only"。':
        'The commission rate for sales of {sent}% in a request of the older form (without fee_basis) is taken as '
        'v3.2 meant it, with this included: {fees}. A sale is charged {sent}% and nothing more for it. {on_top} '
        'To make it the commission alone, with this charged on top, add fee_basis: "commission_only" to the '
        'request.',
    'K 线相同，是计算均线、RSI 等指标的代码改过':
        'the daily bars are the same, but the code that works out indicators such as moving averages and RSI has '
        'changed',
    '策略这次拿到的数据与保存时不同（{detail}），{why}；这次结果与原记录不能直接比较。':
        'The strategy received other data than when the record was saved ({detail}): {why}. This result cannot be '
        'compared directly with the original record.',
    '规则不明': 'rule not known',
    '保存这条记录时的数据哈希按旧规则计算（第 {before} 版，{rule}），与现在的哈希（第 {after} 版）不能比较；无法确认这次策略拿到的数据与原记录相同。':
        'The data fingerprint of this record was made by an older rule (version {before}: {rule}) and cannot be '
        'compared with the one of today (version {after}), so it cannot be confirmed that the strategy received '
        'the same data this time.',
    '方法「{name}」现在的定义与保存时不同；这次按保存时的规则和参数原样重放，结果可以和原记录比较，但用现在的方法新跑一次会不同。':
        'The method “{name}” is defined differently now than when the record was saved. This run repeats the '
        'saved rule and parameters as they were, so the result can be compared with the original record; a new '
        'run with the method of today would differ.',
    '这条记录是旧版本保存的，没有记下策略「{name}」的完整定义（参数默认值、规则或源码）；这次按现在的定义重跑，如果方法或策略代码之后改过，结果会与原记录不同，无法核对。':
        'This record was saved by an older version without the full definition of the strategy “{name}” (default '
        'parameters, rule or source). It was run again with the definition of today; if the method or the code of '
        'the strategy has changed since, the result differs from the original record, and this cannot be checked.',
    '这次重跑时{settings}与保存时不同（例如市场默认值或规则更新了），即使行情相同，结果也可能不同。':
        'For this rerun these settings are not the same as when the record was saved: {settings} (the defaults or '
        'rules of the market may have been updated, for example). The result may differ even with the same prices.',
    '这条记录保存时没有记下设置的解析结果，这次按现在的规则解析：{settings}无法与保存时核对，即使行情相同，结果也可能不同。':
        'This record was saved without the settings that were worked out for it; this time they follow the rules '
        'of today. These cannot be checked against the saved ones: {settings}. The result may differ even with '
        'the same prices.',
    '这条记录保存时没有记下全部设定，这次按现在的规则来定：{settings}无法与保存时核对，即使行情相同，结果也可能不同。':
        'This record was saved without all of its settings; this time they follow the rules of today. These cannot be checked '
        'against the saved ones: {settings}. The result may differ even with the same prices.',
    '运行环境的版本不同（保存时 {before}；现在 {after}），数值可能有细微差别。':
        'The software versions differ (when saved: {before}; now: {after}); the numbers may differ slightly.',
    '回测引擎版本不同（保存时 {before}，现在 {after}），即使行情相同，结果也可能不同。':
        'The version of the backtest engine differs (when saved: {before}; now: {after}); the result may differ '
        'even with the same prices.',
    '这些股票是最后一天买入的（A 股 T+1，当天不能卖出），实际卖不出，不能按这个价格成交':
        'These shares were bought on the last day (A-shares are T+1: they cannot be sold on the day of purchase). '
        'They could not really be sold, and not at this price',
    '所选区间内没有可以交易的日子，策略没有运行，没有结果。':
        'There is no day to trade on in the period you chose, so the strategy did not run and there is no result.',
    '{hold}，{index}': '{hold}, {index}',
    '最大回撤 {pct}': 'Largest drawdown {pct}',
    '最大回撤不到 0.0001%': 'Largest drawdown below 0.0001%',
    '{said}（{peak}→{trough}）': '{said} ({peak} → {trough})',
    '期间没有成交。': 'There was no fill in this period.',
    '完成 {closed} 笔交易，盈利 {won} 笔': '{closed} completed {closed:trade|trades}, {won} with a profit',
    '没有完成的交易': 'No completed trade',
    '{said}，费用合计 {fees}': '{said}, fees {fees} in total',
    '{first} 之前没有数据（上市较晚或数据缺失）': 'no data before {first} (listed later, or data missing)',
    '{last} 之后没有数据（停牌、退市或数据未更新）': 'no data after {last} (suspended, delisted, or data not updated)',
    '旧版请求的卖出佣金率 {sent}% 按“含印花税”理解：卖出佣金按 {used}% 计算，印花税、过户费等按成交日的法定费率另计。':
        'The commission rate for sales of {sent}% in a request of the older form is taken to include stamp duty: '
        'the commission on sales is {used}%, and stamp duty, transfer fee and the like are charged on top at the '
        'official rates of the day of the fill.',
    '{ticker} 由行情算出的指标列 {before}→{after}（K 线相同）':
        '{ticker}: the indicators worked out from the prices {before} → {after} (the same daily bars)',
    '{ticker} 新增': '{ticker} added',
    '{ticker} 缺失': '{ticker} missing',
    '可能是复权锚点变化、数据补齐或修正，也有计算指标的代码改过':
        'perhaps the base of the price adjustment changed, or data was added or corrected; code that works out '
        'indicators has changed too',
    '可能是复权锚点变化、数据补齐或修正': 'perhaps the base of the price adjustment changed, or data was added or corrected',
    '策略「{name}」与保存时不同（{changes}）：这次运行的是现在的代码，结果与原记录不能直接比较。':
        'The strategy “{name}” is not the same as when the record was saved ({changes}). This run used the code '
        'of today, so the result cannot be compared directly with the original record.',
    '保存这条记录时没有记下（或现在读不到）策略「{name}」所依赖的{code}的指纹；这次用现在的代码重跑，如果这些代码之后改过，结果会与原记录不同，无法核对。':
        'The record holds no fingerprint (or it cannot be made now) of code that the strategy “{name}” depends '
        'on: {code}. It was run again with the code of today; if that code has changed since, the result differs '
        'from the original record, and this cannot be checked.',
    '期间净值没有回撤。': 'The net value had no drawdown in this period.',
    '{said}，期末仍持有 {held} 笔（按最后收盘价估值，其中 {blocked} 笔最后一天实际卖不出）':
        '{said}, {held} still held at the end (valued at the last close; {blocked} of them could not really be '
        'sold on the last day)',
    '{said}，期末仍持有 {held} 笔（按最后收盘价估值）': '{said}, {held} still held at the end (valued at the last close)',
    '演示数据：{ticker} 的 K 线由程序按固定种子生成，不是真实行情，结果只用于演示。':
        'Demo data: the daily bars of {ticker} are made by the program from a fixed seed and are not real prices; '
        'the result is only for the demo.',
    '未能取得完整行情（{why}），只用了本地缓存的 {first}~{last}（请求 {start}~{end}）；结果按实际有数据的区间计算，没有补齐或外推。':
        'The prices could not be received in full ({why}). Only {first} to {last} from the local cache was used '
        '(asked for: {start} to {end}); the result is worked out for the period with data, with nothing filled in '
        'or extended.',
    '价格{adjusted}计算：分红、送转视为再投入，买卖股数按复权价换算，与当时实际成交的价格和股数不同；用绝对价位（如“跌破 10 元”）判断的规则会受影响。':
        'The prices are {adjusted}: dividends and bonus shares count as reinvested, and the number of shares '
        'follows the adjusted price, so prices and quantities differ from those really traded at the time. Rules '
        'that look at an absolute price (such as “falls below 10”) are affected.',
    '未计分红的税：复权把分红按税前全额再投入，实际到账要扣税（税率因市场和持有时间而异），结果会略偏高。':
        'The tax on dividends is not counted: the adjustment reinvests dividends in full before tax, while in '
        'fact tax is taken off (the rate depends on the market and the holding time), so the result is slightly '
        'too high.',
    '回测区间只有 {days} 天，不足一年；折算成年化会放大偶然性，摘要里没有给出年化收益（指标表里仍有）。':
        'The backtest covers only {days} {days:day|days}, less than a year. Annualizing would magnify chance, so '
        'the summary leaves the annualized return out (the table of figures still has it).',
    '这段区间不足两个交易日的收盘价，算不出“一直持有”的对照收益。':
        'This period has the closes of fewer than two trading days, so the return of holding the stock cannot be '
        'worked out.',
    '不复权价格在 {days} 出现疑似除权或拆合股的跳空，回测把它当成了真实涨跌，结果可能严重失真；建议改用前复权。':
        'The unadjusted prices have gaps on {days} that look like ex-dates (split or dividend). The backtest took '
        'them for real price moves, and the result may be badly distorted; forward-adjusted prices are the better '
        'choice.',
    '不复权价格在 {days} 出现疑似除权或拆合股的跳空，回测把它当成了真实涨跌，结果可能严重失真；请把价格改成“真实价格”。':
        'The unadjusted prices have gaps on {days} that look like ex-dates (split or dividend); the backtest took them for real '
        'price moves, so the result may be badly wrong. Choose real prices.',
    '价格不复权：现金分红不计入收益，送转股会显示成股价下跌。':
        'The prices are unadjusted: cash dividends do not count in the return, and bonus shares show as a fall of '
        'the price.',
    '按前复权': 'forward-adjusted',
    '按后复权': 'backward-adjusted',
    # backtesting/sweep.py
    '这次找参数还没有做完，做完以后才能保存': 'This search is not finished yet; it can be saved when it is',
    '演示模式不保存。': 'The demo saves nothing.',
    '这次找参数没有存下来：{why}。程序重启后就没有了。': 'This search was not saved: {why}. It is gone when the application restarts.',
    '这次找参数没有存下来，原因写进了服务的日志。程序重启后就没有了。':
        'This search was not saved; the reason is in the log of the service. It is gone when the application restarts.',
    # backtesting/sweep_stock.py
    '换一组数的那天，先按收盘价把手里的全部卖出，再用新的一组从现金开始；没有换就一直用下去。卖出和再买入的费用、税和滑点都已经扣掉。':
        'On a day with other settings everything held is sold at the close first, and the new settings begin with cash; without a change it just goes on. The fees, the tax '
        'and the slippage of selling and of buying again are already taken off.',
    '样本外的数字很好，但同一组参数从头到尾跑一遍，结论是“{title}”：{why}':
        'The figures out of sample are good, but run from beginning to end the same settings come to “{title}”: {why}',
    '{first} 才有行情，这个方法要先看 {count} 个交易日，所以从 {day} 开始算；一直持有也从这一天算起。':
        'The prices begin on {first} and this method has to see {count} trading days first, so everything is counted from {day}; always holding too.',
    '{first} 才有行情，最慢的一组设定要先看 {count} 个交易日，所以全部设定和一直持有都从 {day} 开始算，这样才能互相比较。':
        'The prices begin on {first} and the slowest setting has to see {count} trading days first, so all settings and always holding are counted from '
        '{day}: only then can they be compared.',
    '这一组设定在一部分日子里没有结果，没法和别的比较。': 'This setting has no result on some of the days and cannot be compared with the others.',
    '{day} 才有行情，从这一天开始算。': 'The prices begin on {day}, so everything is counted from there.',
    '总收益': 'Total return',
    '收益回撤比': 'Return-to-drawdown ratio',
    '一共 {total} 组参数，最多 {most} 组；请减少候选值':
        '{total} sets of parameters in all, and at most {most} are possible; use fewer candidate values',
    '请至少选一只股票': 'Choose at least one stock',
    '一次最多比较 {most} 只股票，现在有 {count} 只': 'At most {most} stocks can be compared at a time; there are {count}',
    '{stocks} 只股票 × {sets} 组参数 × 两段 = {runs} 次回测，最多 {most} 次；请减少股票或候选值':
        '{stocks} {stocks:stock|stocks} × {sets} {sets:set|sets} of parameters × two parts = {runs} backtests, and at most '
        '{most} are possible; use fewer stocks or candidate values',
    '样本外只检验一次才有意义：看过结果再回头改参数，样本外也就变成了训练数据。':
        'The out-of-sample check means something only once: if you change the parameters after seeing the result, '
        'the out-of-sample period becomes training data too.',
    '结果已扣除佣金、税费和滑点；两段各自从全额本金、空仓开始。':
        'The results are after commission, taxes, fees and slippage; each of the two parts starts with the full '
        'capital and no holding.',
    '方法「{name}」没有参数 {key}': 'The method “{name}” has no parameter {key}',
    '「{label}」至少要有一个候选值': '“{label}” needs at least one candidate value',
    '「{label}」的候选值必须是数字': 'The candidate values of “{label}” must be numbers',
    '每只股票试了 {count} 组参数，试得越多，训练期第一名越可能只是运气，请以样本外为准。':
        '{count} sets of parameters were tried for each stock. The more are tried, the more likely it is that the best of the '
        'training period is only luck, so go by the out-of-sample result.',
    '有 {skipped} 组参数互相矛盾（例如买入线高于卖出线），已跳过。':
        '{skipped} {skipped:set|sets} of parameters contradicted {skipped:itself|themselves} (a level to buy at '
        'above the level to sell at, for example) and {skipped:was|were} skipped.',
    '只有 {days} 个交易日，切开后训练期 {train} 天、样本外 {test} 天；至少需要 {train_least} 天和 {test_least} 天，请选更长的区间':
        'There are only {days} trading days: {train} for the training period and {test} out of sample. At least '
        '{train_least} and {test_least} are needed; choose a longer period',
    '已经有一次找参数在运行，请等它完成，或先取消它':
        'A parameter search is already running; wait until it is completed, or cancel it first',
    '请调大本金后再试。': 'Raise the capital and try again.',
    '{ticker}：{message}': '{ticker}: {message}',
    '找参数时程序出错了，详情见服务端日志': 'The parameter search ended with an error of the program; see the server log',
    '{ticker} 的行情有问题，没有回测：{why}请在“看数据”里更新这只股票，或者换一段日期。':
        'The prices of {ticker} have a problem, so nothing was run: {why} Update this stock under “Data”, or choose another period.',
    # backend/api/backtest.py (checks, records)
    '回测还没有完成，完成后才有检查的结果': 'The backtest is not finished yet; its checks have a result once it is',
    '请选 2 到 5 次回测': 'Choose 2 to 5 backtests',
    '请求体只能有 save（true 或 false）和 prices（"same" 或 "real"）': 'The request can only hold save (true or false) and prices ("same" or "real")',
    # backtesting/checks.py
    '没有 {day} 之后的行情，策略就运行不下去：{why}': 'Without the prices after {day} the strategy cannot run: {why}',
    # backtesting/history/translate.py
    '{label} {text}': '{label} {text}',
    '旧记录里没有这一项': 'The older record does not have this',
    '这个策略': 'This strategy',
    # backtesting/index_line.py
    '{name}（含分红）': '{name} (with dividends)',
    '{name}（不含分红）': '{name} (without dividends)',
    # backtesting/overlay.py
    '股票': 'Stock',
    '策略内容': 'Strategy text',
    '几次回测的日期不一样，收益不能直接比较。': 'These backtests cover different dates, so their returns cannot be compared directly.',
    '几次回测的货币不一样，没有换算汇率。': 'These backtests are in different currencies; nothing was converted.',
    '同一只股票用的行情不一样：两次之间行情更新过。': 'The same stock with different prices: they were updated between the runs.',
    '其中有旧版本的结果，当时的价格口径不同，不能和新的比较。': 'One of them was made by an older version on other prices and cannot be compared with the new ones.',
    '这些都是旧版本的结果，收益不可靠。': 'All of these were made by an older version; their returns are not reliable.',
    # backtesting/preflight.py
    '改成 {money}': 'Use {money}',
    '还没有行情，不知道一手要多少钱。': 'No prices are stored yet, so the cost of one lot is not known.',
    '本金 {capital} 买不起一手：{shares} 股最便宜的一天也要约 {cost}（{day} 收盘价）。':
        '{capital} cannot pay for one lot: {shares} {shares:share costs|shares cost} about {cost} even on the cheapest day (close of {day}).',
    '按最近的收盘价，本金 {capital} 买不起一手：{shares} 股约 {cost}（{day}）。早些日子买得起。':
        'At the latest close {capital} cannot pay for one lot: {shares} {shares:share costs|shares cost} about {cost} ({day}). Earlier it could.',
    '没有查到每手股数，先按 {shares} 股算；可以在设定里填实际的。': 'The lot size was not found, so {shares} shares are assumed; you can enter the real one in the settings.',
    '还没有这只股票的行情，运行时先下载，第一次要 5 到 20 秒。':
        'No prices of this stock are stored yet. They are downloaded first, which takes 5 to 20 seconds.',
    '行情存到 {last}，运行时会先更新。': 'The stored prices end on {last}; they are updated before the run.',
    '行情有问题：{why}请先在“看数据”里更新。': 'Something is wrong with the prices: {why} Please update them under Data first.',
    '这个策略自己记住价格，按前复权运行：分红算作立刻再买入，不扣税；成交价和股数不是当时的。':
        'This strategy remembers prices, so it runs on forward-adjusted ones: dividends count as reinvested at once, without '
        'tax; prices and shares are not those of the time.',
    '行情从 {first} 才开始，早于这一天的部分测不了。': 'The prices begin on {first}; what is before that day cannot be tested.',
    # backtesting/reruns.py
    '对比指数的数据': 'the series of the index',
    '利率表': 'the table of interest rates',
    '证券分类表': 'the lists of stock and fund classes',
    # backtesting/run_costs.py (real prices)
    '{fees}，滑点 {slippage}%，下一个交易日开盘成交，真实价格，{compare}':
        '{fees}, slippage {slippage}%, filled at the next open, real prices, {compare}',
    # backtesting/run_method.py
    '没有名字的规则': 'Unnamed rule',
    '没有名字的代码': 'Unnamed code',
    '没有参数 {key}': 'There is no parameter {key}',
    # backtesting/run_plan.py
    'A 股的股息税按持有时间计算，不能填一个固定税率；可以选“按规则”或“不扣”':
        'The dividend tax of mainland shares depends on how long they were held, so it cannot be one fixed rate; choose the rule or no tax',
    'A 股不能填固定税率': 'No fixed rate for mainland shares',
    '预设方法、策略、代码和规则只能给一个': 'Give only one of preset, strategy, code and rule',
    # backtesting/run_settings.py
    '按今天的每手 {count} 股，以前可能不同': '{count} shares, the lot of today; it may have been another one before',
    '前复权：分红算作立刻再买入，成交价和股数不是当时的': 'Forward-adjusted: dividends count as bought back at once; prices and share counts are not those of the time',
    '后复权：分红算作立刻再买入，成交价和股数不是当时的': 'Backward-adjusted: dividends count as bought back at once; prices and share counts are not those of the time',
    '不复权：分红和拆股都没有计入': 'Unadjusted: neither dividends nor splits are counted',
    '前复权：这个策略自己记住价格，按前复权运行': 'Forward-adjusted: this strategy remembers prices itself, so it runs on forward-adjusted prices',
    '近 1 年': 'Last year',
    '近 3 年': 'Last 3 years',
    '近 5 年': 'Last 5 years',
    '近 10 年': 'Last 10 years',
    '自选日期': 'Chosen dates',
    '真实价格，分红和拆股记进账户': 'Real prices; dividends and splits are booked in the account',
    '{value} {unit}': '{value} {unit}',
    '不算': 'None',
    '每次分红扣 {rate}': '{rate} of every dividend',
    '没有扣（可以填自己的税率）': 'None taken off (you can enter your own rate)',
    '基金分红不扣税': 'Dividends of funds are not taxed',
    '按持有时间扣：一个月内 20%，一年内 10%，更久不扣': 'By holding time: 20% up to a month, 10% up to a year, none after that',
    '{said}；2013 年到 2015-09-07 的分红，拿满一年以上扣 5%': '{said}; of dividends from 2013 to 2015-09-07 5% when the shares were held for more than a year',
    '{said}；2013 年以前的分红到账时先扣 10%': '{said}; from dividends before 2013 10% is taken when they are paid',
    '{period}（{start} 至 {end}）': '{period} ({start} to {end})',
    '提前读的天数': 'Days read before the start',
    '{count} 个交易日': '{count} trading {count:day|days}',
    '买入佣金': 'Commission on purchases',
    '卖出佣金': 'Commission on sales',
    '每笔最低佣金': 'Lowest commission per trade',
    '每边 {rate}': '{rate} per side',
    '收盘后下单，下一个交易日开盘成交': 'Ordered after the close, filled at the next open',
    '对比指数': 'Index to compare with',
    '股息税': 'Dividend tax',
    '分红再买入': 'Reinvest dividends',
    '现金利息': 'Interest on cash',
    '不对比': 'None',
    '（没有查到，先按这个算）': ' (not found, assumed)',
    '到账后买回同一只股票': 'Buys the same shares when paid',
    '留作现金': 'Kept as cash',
    '钱够就参加': 'Take part if the cash allows',
    '不参加': 'Not taken up',
    '按当时的市场利率': 'At the market rate of the time',
    '每年 {rate}': '{rate} a year',
    # backtesting/run_spec.py
    '策略文件': 'Strategy file',
    '代替的回测': 'Backtest it replaces',
    '只能是 rule、none 或 0 到 0.9 之间的税率': 'must be rule, none or a rate from 0 to 0.9',
    '只能是 market 或 0 到 0.5 之间的年利率': 'must be market or a yearly rate from 0 to 0.5',
    # backtesting/service.py (runs of version 3)
    '不复权价格在 {dates} 有大幅跳空，而这只股票的分红和拆合股还没有问到，分不清是真实的涨跌还是除权，所以没有回测。请先在“看数据”里联网更新这只股票；'
    '要是你查过、确定是真实的涨跌，也可以在那里确认。':
        'The unadjusted prices jump on {dates}, and nobody has been asked about the dividends and splits of this stock yet, so a real move cannot be told '
        'from an ex-date and no backtest was made. First update the stock online under Data; if you looked it up and the move was real, '
        'you can also confirm it there.',
    '不复权价格在 {dates} 有疑似除权或拆合股的跳空，回测会把它当成真实涨跌。请把价格改成“真实价格”。':
        'The unadjusted prices have gaps on {dates} that look like ex-dates (split or dividend), and the backtest would take '
        'them for real price moves. Choose real prices.',
    '改用真实价格': 'Use real prices',
    '回测还没有完成，完成后才能保存': 'The backtest is not finished yet; it can be saved once it is',
    '演示模式不保存回测。': 'The demo saves no backtests.',
    # backtesting/summary.py (version 3)
    '按数据商调整过的 K 线计算，不含当天的真实价格、分红和拆股':
        'made from bars the data vendor had adjusted, without the traded prices, the dividends and the splits',
    '原来的记录是旧版本按数据商调整过的价格算的，分红没有算对；这次按现在的算法重算，两次的数字不能比较，以这次为准。':
        'The original run was made by an older version on prices the data vendor had adjusted, with the dividends counted wrongly. This one uses the present method; the two cannot be compared, and this one counts.',
    '账目对不上，所以没有给出结果。这是程序的错误，不是设定的问题；详情见服务端日志。':
        'The books do not balance, so there is no result. This is an error of the program, not of the settings; see the server '
        'log.',
    '不计': 'None counted',
    '导入的{ticker}复权价有问题，没有回测：{why}请重新导入完整的文件，或者把价格改成“真实价格”。':
        'The adjusted prices you imported for {ticker} are not in order, so nothing was run: {why} Import a complete file, or '
        'choose real prices.',
    '{said}，成本一共 {costs}': '{said}, costs {costs} in all',
    '每边滑点到 {rate} 时，就和一直持有打平。': 'At {rate} slippage per side it only equals holding.',
    '每边滑点到 {rate} 时，就和{price}打平。': 'At {rate} slippage per side it only equals “{price}”.',
    '没有滑点时也没有跑赢{price}，所以没有打平的那一点。': 'Even without slippage it does not beat “{price}”, so there is no such point.',
    '没有滑点时也没有跑赢一直持有，所以没有打平的那一点。': 'Even without slippage it does not beat holding, so there is no such point.',
    '买卖很少，滑点再大也几乎不改变结果。': 'It trades so little that slippage hardly changes the result.',
    # q-store: runs that were not kept, checks that are made up, odd requests
    '备注要写成文字': 'A note has to be a text',
    '这个数字不能用，请填一个普通的数字': 'This number cannot be used; enter an ordinary one',
    '**结论**：{title}。{text}': '**Conclusion**: {title}. {text}',
    '{ticker} 的行情有问题，没有回测：{why}在“看数据”里打开这只股票就能选。':
        'Something is wrong with the prices of {ticker}, so there was no backtest: {why} Open the stock under Data to choose.',
    '检查没有补做：这次回测是旧版程序做的。重新运行一次，就会检查。':
        'The checks were not made up: an older version made this backtest. Run it again and it will be checked.',
    '检查没有补做：这段时间的行情和当时不一样了。重新运行一次，就会检查新的结果。':
        'The checks were not made up: the prices of this period are no longer the same. Run it again and the new result will be checked.',
    '先不算分红和拆股': 'Leave dividends and splits out for now',
    '行情没有存下来，所以没有回测：{why}。': 'The prices could not be stored, so there was no backtest: {why}.',
    '这次回测没有存下来：{why}。程序重启后就没有了。': 'This backtest was not saved: {why}. It is gone once the program restarts.',
    '这次回测没有存下来，原因写进了服务的日志。程序重启后就没有了。': 'This backtest was not saved; the reason is in the server log. It is gone once the program restarts.',
}
