"""The English of what stands around the runs: the data page, strategies as files, searches, the self-check (backend/api/backtest_data.py,
backtest_strategies.py, backtest_sweeps.py; backtesting/data/{lines,holding,updates,csv_import}.py, sweep.py, selfcheck.py)."""

ENGLISH = {
    # backend/api/backtest_data.py
    '演示模式只有 {tickers}': 'The demo has only {tickers}',
    '要比较 {least} 到 {most} 只，这里有 {count} 只': 'Compare {least} to {most} stocks; here are {count}',
    '还没有存 {ticker} 的行情，先更新再导出': 'No prices of {ticker} are stored yet: update them first, then export',
    '请求体要写成 {"tickers": ["SHA:600519"]}，全部更新写 {"tickers": "all"}':
        'The request must be {"tickers": ["SHA:600519"]}, or {"tickers": "all"} for everything',
    '开始日期要在 1990-01-01 和今天之间': 'The first day must lie between 1990-01-01 and today',
    '还没有存过行情，没有可以更新的。': 'No prices are stored yet, so there is nothing to update.',
    '请写上要更新的代码': 'Name the codes to update',
    '一次最多更新 {most} 只，这里有 {count} 只': 'At most {most} stocks can be updated at once; here are {count}',
    '没有找到这次更新（服务重启以后就看不到以前的了）': 'This update was not found (earlier ones are gone after a restart of the service)',
    '行情来源没有回答，没有更新；已经存的行情没有变。请稍后再试。':
        'The price source did not answer, so nothing was updated; the stored prices are as they were. Try again later.',
    # backtesting/data/catalogue.py
    '演示行情（虚构）': 'Demo prices (made up)',
    # backtesting/data/lines.py
    '一次最多画 {most} 种指标，这里有 {count} 种': 'At most {most} indicators can be drawn at once; here are {count}',
    '不认识指标 {name}；可以画的有 {known}': 'There is no indicator {name}; these can be drawn: {known}',
    '{name} 最多有 {count} 个数字：{labels}': '{name} takes at most {count} {count:number|numbers}: {labels}',
    '{name} 的{label}要写数字，例如 {example}': '{name}: {label} must be a number, for example {example}',
    '{name} 的{label}要在 {low} 到 {high} 之间': '{name}: {label} must be between {low} and {high}',
    # backtesting/data/holding.py
    '它们没有共同的交易日，放不到一张图里。': 'They have no trading day in common, so they cannot be drawn together.',
    '只能从 {day} 开始比：{name} 存着的行情从这时才有。': 'The comparison can only begin on {day}: the stored prices of {name} begin there.',
    '只能比到 {day}：{name} 存着的行情到这时为止，可以先更新。':
        'The comparison ends on {day}: the stored prices of {name} end there. You can update them first.',
    '它们用不同的货币报价，这里没有换算汇率。': 'They are quoted in different currencies; exchange rates are not taken into account.',
    '{names} 是价格指数，不含分红；股票的线含分红。': '{names}: a price index without dividends, while the lines of the stocks include them.',
    '价格指数不含分红。': 'A price index is without dividends.',
    '{names} 的分红还没有问过，或者没有问全：它的线不含分红，会偏低。先更新再比。':
        'The dividends of {names} were not asked for, or not for all days: its line is without them and too low. Update it before you compare.',
    '日期 {text} 看不懂，请写成 2024-01-31 这样': 'The date {text} is not understood; write it like 2024-01-31',
    '开始和结束日期都要写，例如 2024-01-31': 'Give both a start and an end date, e.g. 2024-01-31',
    '开始日期不能晚于结束日期': 'The start date cannot be after the end date',
    # backtesting/data/updates.py
    '已取消，没有更新。': 'Cancelled, not updated.',
    '没有更新成功：{why}': 'The update did not work: {why}',
    '最近一个交易日的行情还没有发布，晚一点再更新。': 'The prices of the last trading day are not published yet; update again later.',
    '今天的行情要收盘以后才有。': "Today's prices come after the close.",
    '已经是最新的。': 'Up to date already.',
    # backtesting/data/csv_import.py
    '换手率': 'Turnover rate',
    '星期六': 'a Saturday',
    '星期日': 'a Sunday',
    '（空）': '(empty)',
    '文件是空的。': 'The file is empty.',
    '文件里只有列名，没有行情。': 'The file has column names but no prices.',
    '这是 Excel 文件。请在 Excel 里另存为 CSV，再导入。': 'This is an Excel file. Save it as CSV in Excel, then import that.',
    '文件里的文字读不出来。请另存为 UTF-8 编码的 CSV，再导入。': 'The text of the file cannot be read. Save it as CSV in UTF-8, then import that.',
    '第 {line} 行读不出来，看看有没有多出来的引号。': 'Line {line} cannot be read; look for a quotation mark too many.',
    '第一行要写列名，例如 date,open,high,low,close,volume。':
        'The first line must name the columns, for example date,open,high,low,close,volume.',
    'CSV 缺少必要列: {missing}。第一行要有这些列名：{needed}。':
        'The CSV lacks columns: {missing}. The first line must have these names: {needed}.',
    '{label}（{name}）': '{label} ({name})',
    '第 {line} 行：{message}': 'Line {line}: {message}',
    '；另外还有 {count} 处。': '; and {count} more.',
    '只有 {count} 格，比列名少': 'only {count} {count:cell|cells}, fewer than there are column names',
    '{label}是 {value}，价格要大于 0': '{label} is {value}; a price must be above 0',
    '成交量是负数': 'the volume is negative',
    '最高价 {high} 低于最低价 {low}': 'the high {high} is below the low {low}',
    '{label} {value} 不在最低价 {low} 和最高价 {high} 之间': '{label} {value} does not lie between the low {low} and the high {high}',
    '{day} 是{weekday}，没有交易；看看日期是不是差了一天': '{day} is {weekday}, a day without trading; check whether the dates are off by one',
    '{day} 还没有到': '{day} lies in the future',
    '没有{label}': 'no value for {label}',
    '{label} {text} 不是数字': '{label}: {text} is not a number',
    '同一天有很多行，像是分钟行情；这里只收日线，一天一行。':
        'Many lines have the same day, as in a file of minutes; only daily prices are taken, one line a day.',
    '{day} 重复了，第 {other} 行已经有这一天': '{day} comes twice; line {other} has it already',
    '成交量像是按“手”写的：成交额除以成交量大约是价格的 100 倍。请换算成股数，或者把列名写成 成交量(手)。':
        'The volume seems to be in lots: the turnover divided by it is about 100 times the price. Change it to shares.',
    '成交量大了 100 倍：成交额除以成交量只有价格的百分之一。请写成股数。':
        'The volume is 100 times too large: the turnover divided by it is a hundredth of the price. Give the number of shares.',
    '成交量这一列看起来已经是股数，不是手数。请把列名写成 成交量。': 'The volume seems to be in shares already, not in lots. Name the column volume.',
    '和已经存的行情对不上：两边都有的 {common} 天里，{count} 天的收盘价不一样，例如 {day} 文件里是 {theirs}，已存的是 {ours}。'
    '先看看代码和复权方式选得对不对；要换成这份文件，就先删除已存的行情，再导入。':
        'It contradicts the stored prices: of {common} days that both have, {count} have another close, for example {day}: {theirs} in the file, '
        '{ours} stored. Check the code and the price adjustment; to use this file instead, delete the stored prices first, then import it.',
    # backend/api/backtest_strategies.py
    '策略文件名只允许字母、数字和下划线': 'The name of a strategy file may have only letters, digits and underscores',
    '内容太长了': 'This is too long',
    '里面有读不出来的字符，请重新输入那一行': 'It contains a character that cannot be read; type that line again',
    '名字': 'Name',
    '修改前的版本（base_sha256）': 'The version before the change (base_sha256)',
    '现在同时运行的代码太多，请等几秒再试': 'Too much code is running at the moment; try again in a few seconds',
    # backtesting/strategies/listing.py
    '每次用多少可用资金': 'Part of the free cash used each time',
    '开始：短均线 {fast} 日，长均线 {slow} 日': 'Start: short average {fast} days, long average {slow} days',
    '短均线 {fast} 上穿长均线 {slow}，买入': 'The short average {fast} crossed above the long one {slow}: buy',
    '短均线 {fast} 下穿长均线 {slow}，卖出': 'The short average {fast} crossed below the long one {slow}: sell',
    '收盘价 {close} 低于止损线（买入时 {entry}），卖出': 'The close {close} is below the stop (bought at {entry}): sell',
    'RSI 到了 {rsi}，卖出': 'RSI reached {rsi}: sell',
    'RSI 跌到 {rsi}，收盘价 {close}，买入': 'RSI fell to {rsi}, close {close}: buy',
    '收盘价 {close} 碰到止损线 {stop}，卖出': 'The close {close} reached the stop {stop}: sell',
    '短均线 {fast} 在长均线 {slow} 上面，买入，止损线 {stop}': 'The short average {fast} is above the long one {slow}: buy, stop at {stop}',
    '短均线上穿长均线时买入，下穿时卖出。': 'Buys when the short average crosses above the long one, sells when it crosses below.',
    '价格在长期均线上方而 RSI 跌到低位时买入；RSI 到高位或亏到止损线时卖出。':
        'Buys when the price is above its long average and the RSI has fallen low; sells when the RSI is high or the loss reaches the stop.',
    '短均线上穿长均线时买入，下穿时卖出；止损线跟着价格往上走，距离是波动幅度（ATR）的几倍。':
        'Buys when the short average crosses above the long one, sells when it crosses below; a stop follows the price up, a few average true ranges '
        '(ATR) below it.',
    '短均线天数': 'Days of the short average',
    '长均线天数': 'Days of the long average',
    '长期均线天数': 'Days of the long-term average',
    '亏损多少止损': 'Loss at which to sell',
    '止损线离价格几倍 ATR': 'Distance of the stop from the price, in ATR',
    # backtesting/selfcheck.py
    '手算的例子': 'Examples worked out by hand',
    '两套程序对账': 'Two programs compared',
    '能不能抓到偷看明天的策略': 'Strategies that look at tomorrow are caught',
    '正在核对，要一两分钟。': 'The check is running; it takes a minute or two.',
    '演示里不核对。': 'The demo does not check itself.',
    '这个版本还没有核对过。': 'This version has not been checked yet.',
    '核对到一半程序出错了。这个版本的回测结果先不要相信，详情见服务端日志。':
        'The check broke off with an error. Do not trust the results of this version for now; the log of the service has the details.',
    '{example}（{day}）': '{example} ({day})',
    '{count} 个手算的例子里有 {wrong} 个算得不一样：{names}。这个版本的回测结果先不要相信。':
        'Of {count} examples worked out by hand, {wrong} came out differently: {names}. Do not trust the results of this version for now.',
    '{count} 个手算的账户（分红、送转、配股、停牌、股息税、利息）逐日比较，股数和金额完全一样。':
        '{count} accounts worked out by hand (dividends, bonus shares, rights issues, halts, dividend tax, interest) were '
        'compared day by day: shares and money are exactly the same.',
    '{count} 组随机行情里有 {wrong} 组，两套程序算出的账户不一样。这个版本的回测结果先不要相信，详情见服务端日志。':
        'On {wrong} of {count} random price series the two programs disagree about the account. Do not trust the results of this version for now; '
        'the log of the service has the details.',
    '{count} 组随机行情，{fills} 笔成交，由另一套独立写的程序逐笔重算，两套程序的账户每天都一致。':
        '{count} random price series with {fills} trades were worked out again by a second program written independently: both accounts agree every day.',
    '3 个偷看明天价格的策略里有 {count} 个没有被认出来。结果里“没有偷看未来”这一项先不要相信。':
        'Of 3 strategies that look at tomorrow’s prices, {count} {count:was|were} not caught. Do not trust the check for looking ahead in the results '
        'for now.',
    '一个老实的策略被错当成偷看明天。结果里“没有偷看未来”这一项先不要相信。':
        'An honest strategy was taken for one that looks at tomorrow. Do not trust the check for looking ahead in the results for now.',
    '3 个故意偷看明天价格的策略都被认出来了，老实的策略没有被冤枉。':
        'All 3 strategies that look at tomorrow’s prices on purpose were caught, and an honest one was not accused.',
    '没有下载到 {ticker} 的行情。先看看代码对不对；代码没错的话，是行情来源暂时没有回答，过几分钟再试。':
        'No prices of {ticker} could be downloaded. Look whether the ticker is right; if it is, the source did not answer: try again in a few minutes.',
    # backtesting/sweep.py
    '「{label}」没有 {value} 这一项': '“{label}” has no choice {value}',
    '「{label}」的候选值只能是“是”和“否”': 'The values to try for “{label}” can only be yes and no',
    '「{label}」是日期，不能用来找参数': '“{label}” is a date, which a parameter search cannot vary',
    '「{name}」只买一次，没有东西可找；请到“测策略”里用。':
        '“{name}” buys only once, so there is nothing to search; use it under Test.',
    '是': 'yes',
    '否': 'no',
    '{label} {value}%': '{label} {value}%',
    '{label} {value} {unit}': '{label} {value} {unit}',
    '{start} 到 {end} 一直停牌，没有成交，什么都买不进。请换一段有成交的时间再找。':
        'The stock was halted from {start} to {end} and did not trade, so nothing could be bought. Please search over a time in which it traded.',
    '请换一段时间再试。': 'Please try another time.',
    '留出来检验的 {start} 到 {end} 一直停牌，没有成交，所以没有样本外的结果，这里只有训练期的，说明不了这组参数好不好。{help}':
        'The part kept for the test, {start} to {end}, was halted from its first day to its last: there is no out-of-sample result, only that of the training part, which '
        'does not tell whether the setting is any good. {help}',
    '把结束日期改到 {last}（停牌前最后一个交易日）再找，就有一段可以检验。': 'With {last} as the end date (the last session before the halt) there is a part to test on.',
    '{last} 是停牌前最后一个交易日：把结束日期改到那天，再把开始日期提早一些，才有一段可以检验。':
        '{last} was the last session before the halt: with that as the end date and an earlier start there is a part to test on.',
    '收益 {own}，每天保持同样仓位是 {same}，{price}是 {hold}':
        'Return {own}; the same exposure held every day {same}; “{price}” {hold}',
    '收益 {own}，每天保持同样仓位是 {same}，一直持有是 {hold}': 'Return {own}; the same exposure held every day {same}; simply holding {hold}',
    '缺少可比较的收益，无法判断。': 'There is no return to compare with, so nothing can be said.',
    '只完成 {trades} 笔交易（少于 {few} 笔），看不出好坏。{compared}。':
        'Only {trades} finished {trades:trade|trades} (fewer than {few}): that says neither good nor bad. {compared}.',
    '这段时间上试过 {tries} 组设定': '{tries} {tries:setting has|settings have} been tried on this period',
    '这段时间上试过 {tries} 组设定，这一组还在另外 {stocks} 只股票上试过':
        '{tries} {tries:setting has|settings have} been tried on this period, this one on {stocks} other {stocks:stock|stocks} too',
    '{compared}：亏得比同样仓位的持有少，但还是亏了钱，不能算更好。':
        '{compared}: it lost less than the same exposure, but it still lost money, which is not better.',
    '{compared}。数字更高，但{among}，扣除碰巧的成分后把握是 {chance}，要到 95% 才算数。':
        '{compared}. The number is higher, but {among}; less what '
        'luck explains, the confidence is {chance}, and it has to reach 95%.',
    '{compared}。{among}，扣除碰巧的成分后，它比同样仓位的持有更好的把握是 {chance}；这只是一段历史，不代表以后也会这样。':
        '{compared}. {among}; less what luck explains, the '
        'confidence that it is better than holding the same exposure is {chance}. This is one stretch of the past and no '
        'promise.',
    '没有一只股票有可以比较的结果。': 'No stock has a result that can be compared.',
    '{count} 只股票里，{same} 只跑赢同样仓位的持有，{hold} 只跑赢一直持有。':
        'Of {count} {count:stock|stocks}, {same} did better than holding the same exposure and {hold} better than simply holding.',
    '{count} 只股票里，没有一只跑赢同样仓位的持有，也没有一只跑赢一直持有。':
        'Of {count} {count:stock|stocks}, none did better than holding the same exposure, and none better than simply holding.',
    '总有几只股票碰巧好看：看整体，不要只看最好的那一只。': 'A few stocks always look good by chance: judge the whole, not the best one.',
    '“同样仓位”是每天都拿着这只股票，拿的比例和这个方法平均的仓位一样，不买不卖，也不算费用。':
        '“The same exposure” holds the stock every day, for the share this method had invested on average, without trades or costs.',
    '结果已扣除佣金、税费和滑点。': 'Commission, taxes and slippage are deducted.',
    '本金 {capital} 买不起一手': 'The capital of {capital} does not pay for one lot',
    '{start} 到 {end}': '{start} to {end}',
    '{name} 等 {count} 只': '{name} and others, {count} in all',
    '{names} 的行情后来更新过，现在重新找一次，数字会和这里不一样。':
        'The prices of {names} were updated since; a new search gives other figures.',
    '这是旧版程序（{version}）做的，现在重新找一次，数字可能不一样。':
        'Made with an older version ({version}); a new search may give other figures.',
    '这次找参数还没有做完，先取消它': 'This search is still going on; cancel it first',
    '比同样仓位的持有更好': 'Better than the same exposure',
    '没有跑赢同样仓位的持有': 'Behind the same exposure',
    '没有证据说明它更好': 'No evidence that it is better',
    '样本外不稳定': 'Unstable out of sample',
    '交易太少，看不出好坏': 'Too few trades to tell',
    '没有交易': 'No trades',
    '没有结论': 'No answer',
    '{count} 只里 {ahead} 只有证据说明它更好': 'Evidence for it on {ahead} of {count} stocks',
    '{start} 到 {end} 一直没有买进的机会。{why}': 'From {start} to {end} nothing could ever be bought. {why}',
    '有 {days} 个交易日一手（{shares} 股）比本金 {capital} 还贵，那些日子买不进；最贵的一天约 {most}。把本金调到 {enough} 再比，结果才有意义。':
        'On {days} trading {days:day|days} one lot ({shares} {shares:share|shares}) costs more than the capital of {capital} and nothing can be bought; the '
        'dearest day about {most}. Compare again with a capital of {enough}: only then does the result mean something.',
    '有没有用到后来的行情，只在第一只有成交的股票上检查过。': 'Whether later prices were used was checked only on the first stock with a trade.',

    '有 {count} 次模拟的账和另一套程序算得不一样，已经从结果里去掉；原因写进了服务端日志。':
        'In {count} {count:run|runs} the account differs from that of the second program; they are left out, and the log of the service has the reason.',
    '这次模拟的账和另一套程序算得不一样，没有采用。': 'The account of this run differs from that of the second program, so it was not used.',
    '检查没有通过：{why}': 'It did not pass the checks: {why}',
    '数字很好，但没能检查完它有没有用到后来的行情，先不下结论。':
        'The numbers are very good, but whether it used later prices could not be checked to the end, so no conclusion is drawn yet.',
    '这个策略没有通过检查，下面的数字都不能用。': 'This strategy did not pass the checks: none of the numbers below can be used.',
    '真实价格': 'Traded prices',
}
