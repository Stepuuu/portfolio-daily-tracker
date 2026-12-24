"""The English of the texts the backend makes with ``core.texts.msg``, by the file that uses a text first."""

ENGLISH = {
    # agents/trader/agent.py
    '已达到本轮研究工具调用上限，尚未完成全部核查。':
        'The limit of tool calls for this turn is reached and not everything has been checked.',
    '模型达到输出长度限制，本轮回复尚未完成': 'The model reached its output limit; this reply is not finished',
    '当前对话未配置可执行工具': 'No tools are set up for this conversation',
    '工具调用必须是列表': 'The tool calls must be a list',
    '已达到本轮研究工具调用上限，尚未完成全部核查；请缩小问题范围后继续。':
        'The limit of tool calls for this turn is reached and not everything has been checked. Ask a narrower '
        'question to go on.',
    '模型返回空回复，本轮未完成': 'The model sent an empty reply; this turn is not finished',
    '模型请求工具，但没有提供完整的工具调用': 'The model asked for a tool but sent no complete call',
    '模型返回了不完整或重复的工具调用': 'The model sent incomplete or repeated tool calls',
    '模型流返回了无法识别的数据': 'The model sent data that cannot be read',
    '模型回复超过本轮长度限制': 'The model’s reply is longer than one turn allows',
    # agents/trader/history.py
    '（你的消息有 {total} 个字，超出了一次能发给模型的长度：发送时保留了开头和结尾，省略了其余 {omitted} 个字。如果省略的部分很重要，请分几次发送。）':
        '(Your message has {total} characters, more than can be sent to the model at once: its beginning and end '
        'were sent and the other {omitted} characters left out. If the missing part matters, send it in several '
        'messages.)',
    # backend/api/accounts.py
    '日期格式应为 YYYY-MM-DD。': 'The date must look like YYYY-MM-DD.',
    '代码需带交易所前缀，例如 SHA:600519、HKG:0700、NASDAQ:AAPL。':
        'The code needs its exchange in front, e.g. SHA:600519, HKG:0700 or NASDAQ:AAPL.',
    '方向必须是 buy 或 sell。': 'The side must be buy or sell.',
    '数量': 'Quantity',
    '价格': 'Price',
    '请求内容必须是 JSON 对象。': 'The request must be a JSON object.',
    '{label}必须是大于 0 的数字。': '{label} must be a number greater than 0.',
    '请求内容不是有效的 JSON。': 'The request is not valid JSON.',
    # backend/api/alerts.py
    '系统正忙，暂时无法处理。请稍后重试。': 'The system is busy and cannot do this for now. Please try again later.',
    # backend/api/backtest.py
    'CSV 导入失败: 文件内容无法读取。请检查日期 (YYYY-MM-DD) 和数字的写法, 每行都要有 date, open, high, low, close, volume':
        'The CSV was not imported: the content of the file cannot be read. Check how the dates (YYYY-MM-DD) and '
        'the numbers are written; every row needs date, open, high, low, close, volume',
    '前复权': 'Forward-adjusted',
    '不复权': 'Unadjusted',
    '后复权': 'Backward-adjusted',
    '没有找到回测 {run_id}（只保留最近的运行；已保存的运行可在历史记录里打开）':
        'Backtest {run_id} was not found (only the latest runs are kept; saved runs can be opened from the '
        'history)',
    '没有找到这次参数搜索（结果只保留在内存里，服务重启后需要重新运行）':
        'This parameter search was not found (its result is only kept in memory; after a restart of the service '
        'it has to be run again)',
    '未知策略: {name}. 可用策略: {known}': 'Unknown strategy: {name}. Available strategies: {known}',
    '{days} 的行情在导入时还没有收盘确定, 是临时数据, 没有导入; 收盘后再导入这一天':
        'The prices of {days} were not final when the file was imported (the market had not closed), so they were '
        'left out; import this day again after the close',
    '策略文件不存在': 'The strategy file does not exist',
    '请求体不能为空，需要 JSON 对象': 'The request is empty; a JSON object is needed',
    '请求体不是有效的 JSON': 'The request is not valid JSON',
    '请求体嵌套太深': 'The request is nested too deeply',
    '回测已经完成，不能再取消': 'The backtest is already completed and can no longer be cancelled',
    '回测已经失败，不能再取消': 'The backtest has already failed and can no longer be cancelled',
    '回测已经取消，不能再取消': 'The backtest is already cancelled',
    'format 只能是 csv 或 json': 'format can only be csv or json',
    'part 只能是 {parts}': 'part can only be {parts}',
    '回测还没有完成，完成后才能导出': 'The backtest is not completed yet; it can be exported when it is',
    '请提供标的代码 ticker，例如 SHA:600519、0700.HK、AAPL':
        'Give the stock code (ticker), for example SHA:600519, 0700.HK or AAPL',
    'CSV 导入失败: 文件超过 {size} MB; 一次请只导入一个标的的日线':
        'The CSV was not imported: the file is larger than {size} MB; import the daily prices of one stock at a '
        'time',
    'CSV 表头有重复列名: {names}; 请删除或重命名重复的列':
        'the header of the CSV has the same column name twice: {names}; delete or rename the repeated column',
    'CSV 缺少必要列: {missing}': 'the CSV lacks columns it needs: {missing}',
    '策略不存在: {strategy_id}': 'The strategy does not exist: {strategy_id}',
    '# 源码不可用': '# The source is not available',
    '未找到回测记录': 'The backtest record was not found',
    '请求体只能是 {"save": true/false}': 'The request can only be {"save": true/false}',
    '未找到回测记录: {run_id}': 'The backtest record was not found: {run_id}',
    '数据下载失败: {e}': 'The prices were not downloaded: {e}',
    '数据下载失败：{why}': 'The prices were not downloaded: {why}',
    'CSV 导入失败: 文件不是 UTF-8 编码; 请另存为 UTF-8 (CSV UTF-8) 后再导入':
        'The CSV was not imported: the file is not encoded as UTF-8; save it as UTF-8 (CSV UTF-8) and import it '
        'again',
    'CSV 导入失败: {e}': 'The CSV was not imported: {e}',
    '预设方法列表暂时不可用': 'The list of preset methods is not available at the moment',
    '、': ', ',
    # backend/api/briefs.py
    '暂时无法读取简报，请稍后重试。': 'The brief cannot be read for now. Please try again later.',
    # backend/api/chat.py
    '聊天服务调用失败': 'The assistant could not be reached',
    '对话历史已清空': 'The conversation has been cleared',
    '对话已加载': 'The conversation has been loaded',
    '服务尚未初始化': 'The service has not started yet',
    '一次最多上传 {count} 张图片。': 'At most {count} {count:picture|pictures} can be sent at once.',
    '对话记录不存在': 'There is no conversation of that day',
    '图片不存在': 'There is no such picture',
    'Agent服务尚未初始化': 'The assistant has not started yet',
    '单张图片不能超过 {size} MB。': 'A picture may have at most {size} MB.',
    # backend/api/desk.py
    '还没有桌面数据：提醒、计划、自选、费率等第一次保存后才会生成这个文件。':
        'There is no such data yet: this file is made when alerts, plans, the watchlist, fee rates or the like '
        'are saved for the first time.',
    # backend/api/desk_errors.py
    '数据存储暂时不可用：{error}': 'The data store is unavailable for now: {error}',
    # backend/api/imports.py
    '未知的行状态：{status}': 'Unknown row status: {status}',
    '行的范围无效：起始行不能为负数，每页行数必须在 1 到 {max_rows} 之间。':
        'The range of rows is not valid: the first row cannot be negative, and the rows per page must be between '
        '1 and {max_rows}.',
    '请选择要导入的文件。': 'Choose the file to import.',
    '文件超过 5 MB。请缩短导出的日期范围后再试。': 'The file is larger than 5 MB. Export a shorter range of dates and try again.',
    '不能修改：{fields}': 'These cannot be changed: {fields}',
    'rows 必须是对象数组。': 'rows must be a list of objects.',
    'mapping 必须是对象。': 'mapping must be an object.',
    '账本无法处理：{exc}': 'The ledger cannot process this: {exc}',
    '导入数据的版本比程序新。请先更新程序。': 'The import data was written by a newer version of the app. Update the app first.',
    '文件无法解析。请确认它是券商导出的交割单、对账单或持仓文件。':
        'The file could not be read. Check that it is a settlement statement, account statement or holdings file '
        'exported by your broker.',
    # backend/api/instruments.py
    '{label}暂时读取不到（正在写入或读取较慢，超过了本次搜索的等待时间），本次结果中没有{label}':
        '{label} cannot be read for now (being written, or slower than this search can wait), so it is not part '
        'of these results',
    '{label}读取出错，本次结果中没有{label}': '{label} could not be read, so it is not part of these results',
    '{label}读取出错：{reason}。本次结果中没有{label}': '{label} could not be read: {reason}. It is not part of these results',
    '持仓': 'Holdings',
    '自选': 'Watchlist',
    '记住的代码选择': 'Remembered choices of codes',
    '请求内容必须是 JSON 对象：{"ticker": "NASDAQ:EXAMPLE", "symbol": "EXAMPLE"}':
        'The request must be a JSON object: {"ticker": "NASDAQ:EXAMPLE", "symbol": "EXAMPLE"}',
    '不支持的字段：{list}。': 'Fields not supported: {list}.',
    '请提供 ticker，例如 NASDAQ:EXAMPLE。': 'Please give a ticker, e.g. NASDAQ:EXAMPLE.',
    '请提供 symbol（美股代码）或 name（名称），说明要记住哪个选择。':
        'Please give a symbol (US code) or a name, to say which choice to remember.',
    '这个代码不能使用。': 'This code cannot be used.',
    'symbol 必须是美股代码，例如 AAPL。': 'symbol must be a US code, e.g. AAPL.',
    'symbol {symbol} 只能对应 NASDAQ:{symbol} 或 NYSE:{symbol}。':
        'symbol {symbol} can only stand for NASDAQ:{symbol} or NYSE:{symbol}.',
    'name 必须是文字。': 'name must be text.',
    'name 不能为空，最多 {max_alias_name} 个字。': 'name must not be empty and has at most {max_alias_name} characters.',
    # backend/api/lab.py
    'Value error, {problem}': '{problem}',
    '研究工作台尚未启动': 'The research lab has not started yet',
    '演示模式仅允许合成数据实验': 'Demo mode allows only experiments with synthetic data',
    '未注册的模型适配器': 'This type of model connection is not registered',
    '连接状态已检测': 'The connection was checked',
    '研究尚未完成': 'The run is not completed yet',
    '未找到研究、数据或模型连接': 'The run, the data or the model connection was not found',
    '行情获取超时': 'Downloading the prices took too long',
    '; ': '; ',
    # backend/api/ledger.py
    '交易计划检查暂时不可用，本次没有对照计划。入账不受影响。':
        'Trade plans cannot be checked for now, so this was not compared with a plan. Booking is not affected.',
    '这份预览超过 2 小时没有确认，已失效，没有入账。请重新预览。':
        'This preview was not confirmed within 2 hours and has lapsed; nothing was booked. Please preview again.',
    '这份方案已经入账，不能放弃；如需更正，请在流水中冲销。':
        'This proposal is already booked and cannot be dropped; to correct it, reverse it in the entries.',
    '方案不存在或已被放弃。请打开待确认方案列表。':
        'The proposal does not exist or was dropped. Please open the list of pending proposals.',
    '这份方案来自飞书卡片，请在飞书卡片上确认：卡片确认后会更新清单并生成日报。网页只能放弃它。':
        'This proposal comes from a Feishu card; please confirm it there: that also updates the list and makes '
        'the daily report. Here it can only be dropped.',
    '还没有账本，无需备份。': 'There is no ledger yet, so there is nothing to back up.',
    # backend/api/market.py
    '演示用的虚构日线，不是真实行情。': 'Fictional daily prices for the demo, not real quotes.',
    '模拟行情不联网，没有日线数据。': 'Simulated quotes do not use the network and have no daily prices.',
    '模拟日线': 'Simulated daily prices',
    '复权（雅虎）': 'Adjusted (Yahoo)',
    '指数点位': 'Index points',
    '指数点位，不含分红。': 'Index points, without dividends.',
    '搜索功能开发中': 'Search is not finished yet',
    '{indices_without_bars}目前没有可用的日线来源。': '{indices_without_bars} has no source of daily prices at present.',
    '日线暂不可用：数据源没有返回日线（{source}）': 'Daily prices are unavailable for now: the source sent none ({source})',
    '日线截至 {data_date}，最近交易日（{latest_expected}）的数据还没有。':
        'The daily prices go up to {data_date}; the latest trading day ({latest_expected}) is not there yet.',
    '未找到股票: {symbol}': 'Stock not found: {symbol}',
    '日线暂不可用：{scripted_label}的数据格式不正确（每一行都需要 YYYY-MM-DD 格式的日期）':
        'Daily prices are unavailable for now: {scripted_label} are not in the right form (every row needs a date '
        'like YYYY-MM-DD)',
    '代码格式不正确，请使用“交易所:代码”，例如 SHA:600519。':
        'The code is not in the right form. Use “exchange:code”, e.g. SHA:600519.',
    '（{source}）': ' ({source})',
    '日线暂不可用：{exc}{where}': 'Daily prices are unavailable for now: {exc}{where}',
    '未找到数据': 'No data found',
    # backend/api/notifications.py
    '只能使用 after 或 before 其中之一。': 'Use only one of after and before.',
    '通知不存在。请刷新通知列表。': 'The notification does not exist. Please refresh the list.',
    # backend/api/performance.py
    '每日记录或持仓快照这次没有读出来（磁盘读取失败），请稍后重试':
        'The daily records or the snapshots of holdings could not be read this time (the disk did not answer). '
        'Please try again later',
    '开始日期不能晚于结束日期': 'The start date cannot be after the end date',
    '每日快照里没有这个账户：{account}': 'The daily snapshots do not have this account: {account}',
    '日期必须为有效的 YYYY-MM-DD': 'The date must be a valid date like YYYY-MM-DD',
    # backend/api/plans.py
    '交易计划不存在。请刷新列表。': 'The trade plan does not exist. Please refresh the list.',
    '请求内容不是有效的 JSON。数字请直接写出，例如 {"stop_price": "9.5"}。':
        'The request is not valid JSON. Write numbers as they are, e.g. {"stop_price": "9.5"}.',
    '提醒规则暂时无法读取（不可用），不代表没有提醒。':
        'The alert rules cannot be read for now (unavailable); that does not mean there are none.',
    '关联成交暂时无法读取（不可用），不代表没有成交。':
        'The trades of this plan cannot be read for now (unavailable); that does not mean there are none.',
    'market 只能是 1 或 0。': 'market must be 1 or 0.',
    '请求内容必须是一个 JSON 对象，例如 {"reason": "已到目标价卖出"}。':
        'The request must be a JSON object, e.g. {"reason": "sold at the target price"}.',
    '请写明关闭原因，例如“已到目标价卖出”或“跌破止损已离场”。':
        'Please say why it ends, e.g. “sold at the target price” or “out after the stop was broken”.',
    '。': '.',
    '不支持的字段：': 'Fields not supported: ',
    # backend/api/portfolio_tracker.py
    '快照不存在: {date}': 'There is no snapshot for {date}',
    '没有快照数据': 'There are no snapshots',
    # backend/api/routines.py
    '已安排运行，稍后刷新状态查看结果。': 'Scheduled. Refresh in a moment to see the result.',
    '没有这个例行任务。': 'There is no such daily job.',
    '后台调度器未运行：例行任务只在后端运行期间执行，研究模式（TRACKER_LAB_ONLY=1）不运行。':
        'The scheduler is not running: daily jobs run only while the backend does, and not in research mode '
        '(TRACKER_LAB_ONLY=1).',
    '暂时无法读取或保存例行任务记录，请稍后重试。':
        'The records of the daily jobs cannot be read or saved for now. Please try again later.',
    # backend/api/settings.py
    'A 股': 'A-shares',
    '港股': 'Hong Kong',
    '美股': 'US',
    'Anthropic 官方': 'Anthropic, official',
    'OpenAI 官方': 'OpenAI, official',
    'Claude 官方 API': 'Claude, official API',
    'GPT 官方 API': 'GPT, official API',
    'DeepSeek 官方 API（OpenAI 兼容）': 'DeepSeek, official API (OpenAI compatible)',
    '任何 OpenAI 兼容接口（Ollama、vLLM、LiteLLM 或第三方聚合服务）':
        'Any OpenAI-compatible API (Ollama, vLLM, LiteLLM or an aggregator)',
    'Claude 官方模型': 'Official Claude model',
    'OpenAI 官方模型': 'Official OpenAI model',
    'Anthropic，适合较难的问题': 'Anthropic, for harder questions',
    'Anthropic，速度与能力均衡': 'Anthropic, balances speed and ability',
    'OpenAI，快且便宜': 'OpenAI, fast and low cost',
    'DeepSeek，性价比高': 'DeepSeek, good value for its price',
    '模型不可用': 'The model is unavailable',
    'API 组不存在': 'The API group does not exist',
    '暂时读不到交易日历，请稍后重试。': 'The trading calendar cannot be read for now. Please try again later.',
    # backend/api/setup.py
    '演示模式只读：不能保存设置。': 'Demo mode is read-only: settings cannot be saved.',
    '研究模式（TRACKER_LAB_ONLY=1）不使用账本。': 'Research mode (TRACKER_LAB_ONLY=1) does not use the ledger.',
    '没有发现旧版持仓文件。': 'No earlier holdings files were found.',
    '请求内容无效。': 'The request is not valid.',
    '无法写入配置文件（没有权限或磁盘已满）。': 'The settings file cannot be written (no permission, or the disk is full).',
    # backend/api/today.py
    '{ledger_unreadable}（{reason}）': '{ledger_unreadable} ({reason})',
    # backend/api/trades.py
    '代码写法不对，例如 SHA:600519、HKG:00700 或 NASDAQ:AAPL':
        'The code is not in the right form, e.g. SHA:600519, HKG:00700 or NASDAQ:AAPL',
    # backend/api/watchlist.py
    '请求内容必须是 JSON 对象：{"ticker": "SHE:000001", "note": "可选备注"}':
        'The request must be a JSON object: {"ticker": "SHE:000001", "note": "optional note"}',
    '不支持的字段：{list}。只能提供 ticker 和 note。': 'Fields not supported: {list}. Only ticker and note can be given.',
    # backend/services/agent_service.py
    '你在这条消息里表示不考虑这个板块，所以没有把它作为偏好板块提出。':
        'In this message you ruled this sector out, so it was not proposed as a preferred one.',
    '请分析这些图片中的持仓信息': 'Read the holdings in these pictures.',
    '{message} [附带 {count} 张图片]': '{message} [with {count} {count:picture|pictures}]',
    '图片识别结果尚未入账。请在交易账本核对账户、日期、现金币种和数量后确认期初余额或交易。':
        'What was read from the pictures is not booked. Check the account, date, currency of the cash and '
        'quantities in the ledger, then confirm the opening balance or the trades.',
    '抱歉，处理图片时出错，没有完成这次对话。请稍后重试。':
        'The pictures could not be processed and this turn is not finished. Try again later.',
    '暂时无法保存这条教训方案。': 'This proposed lesson cannot be saved for now.',
    '暂时无法保存这项画像修改方案。': 'This proposed change to your profile cannot be saved for now.',
    # backend/trusted_hosts.py
    '只接受本应用页面发来的请求。用其他地址打开时，请把那个域名或 IP 加入 TRACKER_ALLOWED_HOSTS。':
        'Only requests from the pages of this app are accepted. If you open it under another address, add that '
        'domain or IP to TRACKER_ALLOWED_HOSTS.',
    # backtesting/analyzer/caveats.py
    '一手超过可用资金': 'one lot costs more than the cash available',
    '资金不足': 'not enough cash',
    '涨停买不进': 'could not be bought at the upper price limit',
    '跌停卖不出': 'could not be sold at the lower price limit',
    '停牌或缺少当日行情': 'suspended, or no prices that day',
    'T+1 当日不能卖出': 'T+1: cannot be sold on the day of purchase',
    '超过当日成交量的 10%': "more than 10% of the day's volume",
    '涨跌停排队只成交一部分': 'filled only in part in the queue at the price limit',
    '数量不足一手': 'less than one lot',
    '没有可卖持仓': 'nothing held that can be sold',
    '限价未触及': 'limit price not reached',
    '数量不是整手': 'not a whole number of lots',
    '数据结束时仍未成交': 'still not filled when the data ended',
    '持仓已被同一根K线上更早的卖出卖完': 'the holding was already sold by an earlier sale on the same daily bar',
    '卖出数量不符合整手规则（不足一手的零股须一次性全部卖出，不能卖零碎股数）':
        'the quantity to sell does not fit the lot rule (an odd lot has to be sold in full at once, not in parts)',
    '期末仍持有 {symbols}，按最后一个交易日（{date}）的收盘价估值并扣除卖出费用，未计滑点；这笔估值盈亏 {pnl} 已计入总收益，但不计入胜率等交易统计。':
        'Still held at the end: {symbols}, valued at the close of the last trading day ({date}) less the fees of '
        'a sale, without slippage. This valued profit or loss of {pnl} counts in the total return, but not in the '
        'trade statistics such as the win rate.',
    '当日停牌或没有行情': 'was suspended or had no prices that day',
    'A股': 'A-shares',
    '当日一字跌停': 'was locked at the lower price limit all that day',
    '有 {quantity} 股是当日买入（A 股 T+1，当天不能卖出）':
        'had {quantity} shares bought that day (A-shares are T+1: they cannot be sold on the day of purchase)',
    '，': ', ',
    '{reason} {count} 次': '{reason} ({count} {count:time|times})',
    '有 {count} 个交易信号没有按时全部成交（{reasons}）：{outcomes}。买入信号未成交只保留 1 个交易日，卖出最多重试 20 个交易日；结果按实际能成交的情况计算，明细见未成交记录。':
        '{count} trading {count:signal was|signals were} not filled in full on time: {outcomes}. Reasons: '
        '{reasons}. A buy signal that is not filled is kept for only 1 trading day, a sale is tried again for up '
        'to 20 trading days. The result counts what could really be filled; the details are in the list of orders '
        'not filled in full.',
    '只有 {closed_trades} 笔完整交易（少于 {few_trades} 笔）：胜率、盈亏比、利润因子等交易统计偶然性很大，不足以判断这个方法好不好。':
        'Only {closed_trades} completed {closed_trades:trade|trades} (fewer than {few_trades}): the trade '
        'statistics, such as the win rate, the average win to average loss and the profit factor, depend largely '
        'on chance and are not enough to judge this method.',
    '当日买入（A 股 T+1，当天不能卖出）': 'was bought that day (A-shares are T+1: they cannot be sold on the day of purchase)',
    '有 {count} 个交易日的成交早于费率表收录的起始日期（最早 {first}，{markets}）：这些成交的税费按最早收录的费率估算（早期费率简化），与当时实际费率可能不同。':
        'The fills of {count} trading {count:day|days} are older than the fee table (the earliest on {first}, '
        '{markets}): their taxes and fees are estimated with the earliest rates in the table (the early rates are '
        'simplified) and may differ from the real rates of that time.',
    '有 {count} 次买入信号没有下单：一手（{lot} 股，约 {lot_cost}）超过该信号可用的资金（约 {budget}）。交易少或为零是资金不够一手，不是没有信号；可提高本金或仓位比例，或核对每手股数。':
        '{count} buy {count:signal|signals} placed no order: one lot ({lot} shares, about {lot_cost}) costs more '
        'than the cash available for the signal (about {budget}). Few trades or none here mean that the cash is '
        'not enough for one lot, not that there were no signals. Raise the capital or the position size, or check '
        'the lot size.',
    '{symbols}：{note}。': '{symbols}: {note}.',
    '。明细见未成交记录（carried_by 为转成的市价卖单）。':
        '. The details are in the list of orders not filled in full (carried_by is the market sell order it '
        'became).',
    '；': '; ',
    '{symbols} '
    '用的是不复权价格：分红、送转、拆合股都没有计入，除权日的价格下跳被当成亏损，分红现金也没有到账，收益被低估或扭曲。疑似除权日扫描只能发现大幅跳空，发现不了现金分红，没有发现不代表结果可靠；要得到可靠的收益请改用前复权。':
        '{symbols}: the prices are unadjusted. Dividends, bonus shares and splits are not counted: the price drop '
        'on an ex-date is taken for a loss and the cash of a dividend is never received, so the return is '
        'understated or distorted. The scan for ex-dates only finds large gaps and never cash dividends, so '
        'finding none does not make the result reliable. For a reliable return use forward-adjusted prices.',
    '{symbols} 是价格指数，不含成分股分红：按它计算的收益低于跟踪该指数的全收益投资。':
        '{symbols}: this is a price index without the dividends of its members, so a return worked out from it is '
        'lower than that of a total-return investment that tracks the index.',
    '有 {count} 个止损触发后当天没能全部卖出（{reasons}）：止损一旦触发就不再撤回，未卖出的部分转为市价卖单，从下一个交易日起按开盘价卖出（与普通卖单一样最多重试 {retry} '
    '个交易日），成交价可能明显低于止损价':
        'After {count} stop-loss {count:trigger|triggers} not everything could be sold the same day. Reasons: '
        '{reasons}. A stop-loss that has triggered is not withdrawn: the rest becomes a market sell order, filled '
        'at the open from the next trading day on (tried again for up to {retry} trading days, like any sale), '
        'and the fill price can be well below the stop price',
    '{symbol} 只有 {bars} 根K线，不超过预热期需要的 {needed} 根，策略一次也没有运行。':
        '{symbol} has only {bars} daily {bars:bar|bars}, not more than the {needed} the warm-up needs, so the '
        'strategy never ran.',
    '其中{detail}，实际无法按这个价格卖出，结果可能偏乐观。':
        'Of these, {detail}: it could not really be sold at this price, so the result may look better than it is.',
    '{market}费用没有完全建模：{text}': '{market}: the fees are not modeled in full. {text}',
    '{missed} 个最终没有成交': '{missed} never filled',
    '{late} 个推迟成交': '{late} filled late',
    '{partial} 个只成交了一部分': '{partial} filled only in part',
    '；其中 {missed} 个最终仍未卖出，之后这部分持仓没有止损保护':
        '; {missed} of them {missed:was|were} never sold, and that part of the holding had no stop-loss from then '
        'on',
    '{symbol} 开始日 {requested_start} 之前只有 {available} 根K线，少于预热期需要的 {needed} 根：策略从 {first_date} '
    '指标形成后才开始运行，此前不交易，也不计入收益和风险统计。':
        '{symbol} has only {available} daily {available:bar|bars} before the start date {requested_start}, fewer '
        'than the {needed} the warm-up needs: the strategy runs only from {first_date}, when its indicators are '
        'formed. Before that it does not trade, and those days do not count in the return and risk figures.',
    # backtesting/analyzer/stats.py
    '日收益只有 {count} 个, 少于 {least} 个, 不计算':
        'Only {count} daily {count:return|returns}, fewer than {least}: not worked out',
    '没有基准价格序列 (少于 2 个价格), 不计算基准收益':
        'No prices to compare with (fewer than 2): the return of the comparison is not worked out',
    '没有基准价格序列, 超额收益没有定义': 'No prices to compare with: the excess return is not defined',
    '没有盈利或亏损的完整交易, 胜率没有定义': 'No completed trade with a profit or a loss: the win rate is not defined',
    '没有盈利的完整交易': 'No completed trade with a profit',
    '没有亏损的完整交易': 'No completed trade with a loss',
    '需要至少一笔盈利和一笔亏损的完整交易, 盈亏比没有定义':
        'At least one completed trade with a profit and one with a loss are needed: the average win to average '
        'loss is not defined',
    '没有成交, 平均持仓天数没有定义': 'No fills: the average holding time is not defined',
    '没有与买入配对的卖出, 平均持仓天数没有定义': 'No sale that matches a purchase: the average holding time is not defined',
    '没有净值记录': 'No net values recorded',
    '{days} 个日历日的收益 {total_return} 折算成年化后超出可表示的范围, 年化收益没有意义':
        'The return of {total_return} in {days} calendar {days:day|days} is beyond any number when annualized: an '
        'annualized return means nothing here',
    '测算期不足一个日历日, 无法年化': 'The period is shorter than one calendar day and cannot be annualized',
    '少于 2 个净值点, 没有日收益': 'Fewer than 2 net values: there are no daily returns',
    '日超额收益的标准差为 0 (每天收益相同), 夏普比率没有定义, 不是 0':
        'The standard deviation of the daily excess returns is 0 (the same return every day): the Sharpe ratio is '
        'not defined, which is not the same as 0',
    '没有一天的收益低于无风险收益 (下行偏差为 0), 索提诺比率没有定义, 不是 0':
        'No day returned less than the risk-free rate (the downside deviation is 0): the Sortino ratio is not '
        'defined, which is not the same as 0',
    '期间没有回撤 (最大回撤为 0), 卡玛比率没有定义, 不是 0':
        'No drawdown in the period (the largest drawdown is 0): the Calmar ratio is not defined, which is not the '
        'same as 0',
    '没有亏损的完整交易 (总亏损为 0), 利润因子没有定义':
        'No completed trade with a loss (the losses add up to 0): the profit factor is not defined',
    '没有盈利或亏损的完整交易, 利润因子没有定义': 'No completed trade with a profit or a loss: the profit factor is not defined',
    # backtesting/broker/fees.py
    '中央结算交收费和券商平台费没有计入，可把它们算进佣金。':
        "The CCASS settlement fee and the broker's platform fee are not counted; you can include them in the "
        'commission.',
    '经手费和证管费不单独计算（通常已含在券商佣金里，若你的佣金不含请调高佣金率）；2015-08-01 之前沪市按股数收取的过户费没有建模，按 2015 年起的费率估算。':
        'The exchange handling fee and the regulatory fee are not counted separately (they are usually part of '
        "the broker's commission; if yours does not include them, raise the commission rate). The transfer fee "
        'that Shanghai charged by the number of shares before 2015-08-01 is not modeled; it is estimated with the '
        'rate in force since 2015.',
    '港股 ETF 自 2015-02-13 起免征印花税，这里没有建模：代码无法区分港股 ETF 和股票，所有港股都按股票收取买卖各约 0.1% 的印花税，交易 ETF '
    '时成本被高估、收益被低估；中央结算交收费和券商平台费也没有计入，可把它们算进佣金。':
        'Hong Kong ETFs have been free of stamp duty since 2015-02-13, which is not modeled: a code does not tell '
        'an ETF from a stock, so every Hong Kong stock is charged the stamp duty of a stock, about 0.1% on each '
        'purchase and sale. For an ETF the costs are overstated and the return is understated. The CCASS '
        "settlement fee and the broker's platform fee are not counted either; you can include them in the "
        'commission.',
    '卖出时的 FINRA 交易活动费（TAF，每笔最多几美元）没有计入；费率表最后一行之后的 SEC 费率假定不变（SEC 每个财年至少调整一次）。':
        'The FINRA trading activity fee on sales (TAF, a few dollars per sale at most) is not counted. After the '
        'last row of the fee table the SEC fee rate is assumed to stay the same (the SEC changes it at least once '
        'per fiscal year).',
    '{symbols} 的代码在港股 ETF（含杠杆及反向产品）的代码段内：港股 ETF 自 2015-02-13 起免征印花税，这里没有建模，仍按股票收取买卖各约 0.1% 的印花税，成本被高估、收益被低估；':
        'The code of {symbols} is in the range of Hong Kong ETFs (leveraged and inverse products included). Hong '
        'Kong ETFs have been free of stamp duty since 2015-02-13, which is not modeled: the stamp duty of a '
        'stock, about 0.1% on each purchase and sale, is still charged, so the costs are overstated and the '
        'return is understated.',
    # backtesting/broker/market_rules.py
    '港股每手股数因股票而异（100 至数千股），默认按 100 股，请按实际每手股数设置':
        'the lot size differs from one Hong Kong stock to the next (100 to several thousand shares); 100 is '
        'assumed, so please set the real one',
    '无法确定 {text} 属于哪个市场, 不能套用整手、涨跌停、T+1 和费用规则 ({exc})':
        'The market of {text} cannot be told, so the rules for lots, price limits, T+1 and fees cannot be applied '
        '({exc})',
    # backtesting/data/loader.py
    '{source} 没有返回 {ticker} 的数据': '{source} returned no data for {ticker}',
    '{source} 在 {start_date}~{end_date} 没有 {ticker} 的数据':
        '{source} has no data for {ticker} from {start_date} to {end_date}',
    'yfinance 不提供后复权 (hfq) 数据; 美股请用前复权 (qfq) 或不复权':
        'yfinance has no backward-adjusted (hfq) prices; for US stocks use forward-adjusted (qfq) or unadjusted '
        'prices',
    'yfinance 没拉取到数据: {symbol}': 'yfinance returned no data: {symbol}',
    'yfinance 在 {start_date}~{end_date} 没有 {symbol} 的数据':
        'yfinance has no data for {symbol} from {start_date} to {end_date}',
    '当前安装的 akshare 没有 {function} 接口, 无法下载 {symbol}; 请升级 akshare':
        'The installed akshare has no function {function}, so {symbol} cannot be downloaded; update akshare',
    '{function} 没有返回 {symbol} 在 {start_date}~{end_date} 的数据':
        '{function} returned no data for {symbol} from {start_date} to {end_date}',
    # backtesting/data/quality.py
    '数据质量检查失败 {symbol}: {details}': 'The data quality check failed for {symbol}: {details}',
    # backtesting/data/repository.py
    '未允许下载': 'downloading was not allowed',
    '不支持的复权方式 {adjust}; 可选 qfq (前复权) / hfq (后复权) / 空 (不复权)':
        'The price adjustment {adjust} is not supported; use qfq (forward-adjusted), hfq (backward-adjusted) or '
        'nothing (unadjusted)',
    '本地另有{adjusted}数据 ({key}, {first}~{last}, 来源 {sources}) 未使用; 要用它请选择{adjusted}':
        'There is also “{adjusted}” data here ({key}, {first} to {last}, source {sources}) that was not used; to '
        'use it choose “{adjusted}”.',
    '{ticker} {adjust} {first}~{last} 本地没有缓存数据, 且{reason}. 请联网重试, 或导入覆盖该区间的 CSV.':
        '{ticker} {adjust} from {first} to {last} is not in the local cache, and {reason}. Try again when you are '
        'connected, or import a CSV that covers this period.',
    '下载失败 ({why})': 'the download failed ({why})',
    ' ': ' ',
    '(不复权)': '(unadjusted)',
    # backtesting/data/symbols.py
    'SHA:600519、600519、0700.HK、HKG:00700、AAPL、NASDAQ:AAPL、ETF:510300 或 IDX:000300':
        'SHA:600519, 600519, 0700.HK, HKG:00700, AAPL, NASDAQ:AAPL, ETF:510300 or IDX:000300',
    '无法识别的代码格式 {text}; 请写成 {examples}': 'The form of the code {text} is not known; write it like {examples}',
    '无法识别的 A 股代码 {text}; 请写成 {examples}': 'The A-share code {text} is not known; write it like {examples}',
    '代码必须是文本, 例如 {examples}': 'The code must be text, for example {examples}',
    '代码不能为空; 请写成 {examples}': 'The code cannot be empty; write it like {examples}',
    '未收录的指数 {text}; 支持: {codes}': 'The index {text} is not included; supported: {codes}',
    '暂不支持该市场的代码 {text}; 目前支持 A 股、港股、美股: {examples}':
        'The market of the code {text} is not supported yet; A-shares, Hong Kong and US stocks are: {examples}',
    '暂不支持北交所代码 {text}': 'Codes of the Beijing Stock Exchange are not supported yet: {text}',
    '暂不支持 B 股代码 {text}': 'B-share codes are not supported yet: {text}',
    '暂不支持 LOF 或封闭式基金 {text}; 场内 ETF 请写 ETF:代码':
        'LOFs and closed-end funds are not supported yet: {text}; write a listed ETF as ETF:code',
    'A 股代码应为 6 位数字: {text}': 'An A-share code has 6 digits: {text}',
    '上交所': 'Shanghai',
    '深交所': 'Shenzhen',
    '{code} 是{market}代码, 不能写在 {exchange}: 下; 请写 {actual}:{code}':
        '{code} is a {market} code and cannot be written with {exchange}:; write {actual}:{code}',
    '{text} 不是支持的场内 ETF 代码 (沪市 51/56/58 开头, 深市 159 开头)':
        '{text} is not a supported code of a listed ETF (Shanghai: beginning with 51/56/58, Shenzhen: with 159)',
    '港股代码应为 1-5 位数字 (如 HKG:00700): {text}': 'A Hong Kong code has 1 to 5 digits (such as HKG:00700): {text}',
    '无法识别的美股代码 {text}; 例如 AAPL、NASDAQ:AAPL、BRK.B':
        'The US code {text} is not known; examples are AAPL, NASDAQ:AAPL and BRK.B',
    '不支持的交易所前缀 {prefix}: (输入 {text}); 请写成 {examples}':
        'The exchange prefix {prefix}: is not supported (entered: {text}); write it like {examples}',
    '{text} 是指数代码 (该交易所此代码段只有指数); 指数请写 IDX:{code}':
        '{text} is the code of an index (this range of the exchange has only indices); write an index as '
        'IDX:{code}',
    '未收录的指数代码 {text}; 支持: {codes}': 'The index code {text} is not included; supported: {codes}',
    ', 深市股票请写 SHE:{code}': ', and a Shenzhen stock as SHE:{code}',
    # backtesting/demo.py
    '演示模式没有 {ticker} 的行情': 'The demo has no prices of {ticker}',
    # backtesting/engine.py
    '{symbol} 有 {days} 个交易日（{first}~{last}）仍持有但没有当日行情（停牌、休市或数据缺失）：这些天按它此前最后一个收盘价估值，净值没有反映它在这些天的涨跌。':
        '{symbol} was held on {days} trading {days:day|days} ({first} to {last}) without prices (suspended, '
        'market closed or data missing): these days are valued at the last close before them, and the net value '
        'does not show its moves on these days.',
    '{symbol}：行情只到 {last}，而 {last_session} 已经收盘，取到的数据里没有这一天的日 K 线（数据源可能还没发布，也可能停牌）；结果截至 '
    '{last}，不含之后的交易日，稍后再运行会重新下载。':
        '{symbol}: the prices go only to {last}, although {last_session} has closed; the data received lacks the '
        'daily bar of that day (the source may not have published it yet, or the stock was suspended). The result '
        'ends on {last} without the later trading days; a later run downloads the prices again.',
    '{symbol}：{days} 的 K 线来自本地缓存里更早的一次下载，本次下载没有这些日期，无法核对复权锚点；数据在 {seams} 处由两次下载拼接而成，锚点不同就会在拼接处出现假的涨跌，结果可能失真。':
        '{symbol}: the daily bars of {days} come from an earlier download in the local cache. This download lacks '
        'these dates, so the base of the price adjustment cannot be checked. At {seams} the data joins two '
        'downloads; if their base differs, there is a false price move at the join and the result may be '
        'distorted.',
    '{symbol}：{days} 的 K 线是当天收盘前取得或存入的临时数据，不是当天最终的 K 线，没有用于回测，也没能重新下载；这些交易日没有行情，结果按缺少这些天计算。':
        '{symbol}: the daily bars of {days} were taken or stored before the close of the day and are not final. '
        'They were not used and could not be downloaded again; the result is worked out without prices on these '
        'trading days.',
    '{symbol}：本地缓存里 {day} 之前的 K 线来自另一次下载，没有和回测区间所在的那段数据核对过（复权锚点可能不同，中间也可能缺 K '
    '线），拼在一起可能出现假的涨跌，所以没有用作预热，也没能重新下载连贯的历史；预热期只用了 {day} 起的数据。':
        '{symbol}: the daily bars before {day} in the local cache come from another download and were never '
        'checked against the data of this period (the base of the price adjustment may differ, and bars may be '
        'missing in between). Joined, they could show false price moves, so they were not used for the warm-up, '
        'and a continuous history could not be downloaded again. The warm-up uses only the data from {day} on.',
    '{symbol}：请求区间包含今天，今天的日 K 线要等收盘后才是最终数据，没有用于回测，也没有存入缓存；结果截至最后一个已收盘的交易日 {last}。':
        '{symbol}: the period includes today, whose daily bar is final only after the close. It was neither used '
        'in the backtest nor stored in the cache; the result ends on the last trading day that has closed, {last}.',
    '{exc} (未启用本地缓存)': '{exc} (the local cache is not in use)',
    '（无）': '(none)',
    # backtesting/history/__init__.py
    'v3.2.1 或更早': 'v3.2.1 or earlier',
    '旧版本（{version}）': 'an older version ({version})',
    '这是{version}保存的回测，只保留了当时的汇总指标、抽样净值和成交明细；当时的费用、复权、预热和数据规则与现在不同，结果不能和现在的回测直接比较，也不能重跑。没有的部分：{missing}。':
        'This backtest was saved by {version}, which kept only the summary figures, samples of the net value and '
        'the fills. Its rules for fees, price adjustment, warm-up and data were not those of today, so the result '
        'cannot be compared directly with a backtest of today and cannot be run again. Missing: {missing}.',
    '{version}保存的回测，{period}': 'A backtest saved by {version}, {period}',
    '这条记录只保留了汇总指标、抽样净值和成交明细，没有“一直持有”和指数的对比。':
        'This record has only the summary figures, samples of the net value and the fills, and no comparison with '
        'holding the stock or an index.',
    '{version}保存的记录：这个指标算不出时记为 0，和真实的 0 分不开，这里不显示':
        'Saved by {version}, which wrote 0 for a figure it could not work out; that cannot be told from a real 0, '
        'so it is not shown here',
    '运行清单（设置、数据指纹、引擎和费用表版本）：不能按原设置重跑，也不能核对当时用的行情':
        'the run manifest (settings, data fingerprint, versions of the backtest engine and the fee table): it '
        'cannot be run again with the same settings, and the prices used cannot be checked',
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
    # backtesting/presets.py
    '买入日期不存在, 应为 YYYY-MM-DD, 收到 {value}': 'there is no date {value}',
    '买入日期应在 {low} 到 {high} 之间, 收到 {value}': '{value} is not between {low} and {high}',
    '一直持有（对照）': 'Holding (for comparison)',
    '第一个可交易日买入，一直拿到最后，用来和其他方法比较。':
        'Buys on the first day it can be traded and holds to the end, to compare the other methods with.',
    '均线趋势': 'Moving average',
    '收盘价站上 N 日均线就买入，跌破这条均线就卖出。':
        'Buys when the close rises above the N-day moving average and sells when it falls below it.',
    '超跌反弹': 'Rebound after a fall',
    'RSI(14) 低于 30 视为超跌买入；RSI 高于 70、持有满 20 日或亏 8% 就卖出。':
        'Buys when RSI(14) is below 30, which counts as fallen too far; sells when the RSI is above 70, after 20 '
        'days or at a loss of 8%.',
    '突破': 'Breakout',
    '收盘价创 N 日新高就买入，跌破 M 日最低价（收盘价）就卖出。':
        'Buys when the close is the highest of N days and sells when it falls below the lowest close of M days.',
    '止损止盈（持仓）': 'Stop and target (a holding)',
    '在指定日期买入，亏 8% 止损、赚 20% 止盈、或从高点回落 10% 就离场，三项都可以关掉。':
        'Buys on a date you choose and exits at a loss of 8%, at a profit of 20% or after a fall of 10% from the '
        'high; each of the three can be turned off.',
    '买入的 RSI 线 ({buy}) 应低于卖出的 RSI 线 ({sell})':
        'The RSI to buy at ({buy}) must be lower than the RSI to sell at ({sell})',
    '「{label}」应为数字, 收到 {value}': '“{label}” must be a number; received {value}',
    '「{label}」应在 {low} 到 {high} 之间, 收到 {value}': '“{label}” must be between {low} and {high}; received {value}',
    '没有这个方法: {preset}; 可选: {known}': 'There is no method {preset}; available: {known}',
    '方法的参数应是一个字典': 'The parameters of a method must be an object',
    '无': 'none',
    '方法「{name}」没有参数 {unknown}; 可用的参数: {allowed}':
        'The method “{name}” has no parameter {unknown}; its parameters: {allowed}',
    '均线天数': 'Moving average days',
    '日': 'days',
    'RSI 低于多少时买入': 'Buy when the RSI is below',
    '点': 'points',
    'RSI 高于多少时卖出': 'Sell when the RSI is above',
    '最长持有': 'Longest holding time',
    '亏损多少止损（0 表示不用）': 'Stop-loss at a loss of (0 = off)',
    '创几日新高买入': 'Buy at a new high of',
    '跌破几日最低卖出': 'Sell below the low of',
    '买入日期': 'Buy date',
    '盈利多少止盈（0 表示不用）': 'Target at a profit of (0 = off)',
    '从高点回落多少离场（0 表示不用）': 'Exit at a fall from the high of (0 = off)',
    '「{label}」应为整数, 收到 {value}': '“{label}” must be a whole number; received {value}',
    '（{why}）': ' ({why})',
    '「{label}」应为 YYYY-MM-DD 格式的日期, 收到 {value}{reason}':
        '“{label}” must be a date like YYYY-MM-DD; received {value}{reason}',
    # backtesting/reflection/llm_reflector.py
    'AI 解读': 'AI reading',
    '回测': 'Backtest',
    '## 策略分析: {name}\n': '## Reading of the strategy: {name}\n',
    '*规则分析 (未使用 LLM)*\n': '*Made by rules (no language model was used)*\n',
    '\n这些结论来自同一段历史，没有在别的时间段检验过；不要据此在同一段历史上调参。':
        '\nThese conclusions come from one stretch of history and were not checked on another; do not use them to '
        'tune the parameters on the same history.',
    '**整体评级**: 不可用 —— {reasons}，不按收益和风险评级':
        '**Overall rating**: not available — not rated by return and risk. {reasons}',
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
    '\n**主要事实**:': '\n**Main facts**:',
    '\n': '\n',
    '最大回撤达 {drawdown}，持有期间要能承受这样的下跌':
        'The largest drawdown was {drawdown}; you have to be able to bear such a fall while holding',
    '完整交易的胜率只有 {win_rate}': 'The win rate of the completed trades was only {win_rate}',
    '这段历史上总收益为负 ({total})': 'The total return over this history was negative ({total})',
    '利润因子小于 1：全部亏损多于全部盈利': 'Profit factor below 1: all losses together were larger than all profits',
    '**整体评级**: ⭐⭐⭐⭐ 优秀': '**Overall rating**: ⭐⭐⭐⭐ very good',
    '年化收益': 'Annualized return',
    '夏普比率': 'Sharpe ratio',
    '{figure}没有数值（{why}）': '{figure} has no value: {why}',
    '{figure}没有数值': '{figure} has no value',
    '**整体评级**: ⭐⭐⭐ 良好': '**Overall rating**: ⭐⭐⭐ good',
    '**整体评级**: ⭐⭐ 一般': '**Overall rating**: ⭐⭐ fair',
    '**整体评级**: ⭐ 较差': '**Overall rating**: ⭐ poor',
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
    '正在下载（首次约 5–20 秒）': 'downloading (about 5–20 seconds the first time)',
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
    '标的代码': 'Stock code',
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
    '对比基准': 'Comparison index',
    '预热期': 'Warm-up',
    '标签': 'Tags',
    '备注': 'Note',
    '保存到历史': 'Save to the history',
    '初始资金': 'Starting capital',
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
    '{ticker} 是指数，不能直接买卖；请回测跟踪它的 ETF（例如沪深300 可用 SHA:510300）':
        '{ticker} is an index and cannot be bought or sold itself; backtest an ETF that tracks it (SHA:510300 for '
        'the CSI 300, for example)',
    '请在预设方法 (preset) 和策略 (strategy) 中选一个': 'Choose either a preset method (preset) or a strategy (strategy)',
    '参数 (params) 必须是对象': 'The parameters (params) must be an object',
    '没有可用的策略列表': 'There is no list of strategies',
    '对比基准只能是 auto、none 或指数代码（如 IDX:000300）':
        'Comparison index can only be auto, none or the code of an index (such as IDX:000300)',
    '开始日期 {start} 必须早于结束日期 {end}': 'Start date {start} must be earlier than the end date {end}',
    '初始资金必须是大于 0 的数字': 'Starting capital must be a number above 0',
    '这条记录是旧版本保存的，缺少复现所需的设置（运行清单），无法重跑':
        'This record was saved by an older version without the settings needed to repeat it (the run manifest), '
        'so it cannot be run again',
    '演示数据的记录只能在演示模式下重跑，真实记录只能在正常模式下重跑':
        'A record with demo data can only be run again in the demo, and a real one only outside it',
    '类 {before} → {after}': 'class {before} → {after}',
    '源码 {before} → {after}': 'source {before} → {after}',
    '依赖的代码 {changes}': 'code it depends on: {changes}',
    '不复权价格在 {dates} 有疑似除权或拆合股的跳空，回测会把它当成真实涨跌；请改用前复权 (qfq)，或确认后设置 allow_unadjusted=true 再运行（结果会带上提醒）。':
        'The unadjusted prices have gaps on {dates} that look like ex-dates (split or dividend), and the backtest '
        'would take them for real price moves. Use forward-adjusted prices (qfq), or, if that is what you want, '
        'set allow_unadjusted=true and run it again (the result then carries a caveat).',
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
    '没有找到回测 {run_id}': 'Backtest {run_id} was not found',
    '它依赖的指标和策略代码（backtesting/factors、backtesting/strategies 下的模块）':
        'the indicator and strategy code it depends on (the modules in backtesting/factors and '
        'backtesting/strategies)',
    '新增 {path}': 'added {path}',
    '{label}必须是 0 到 1 之间的小数（0.0003 表示 0.03%），收到 {value}':
        '{label} must be a decimal between 0 and 1 (0.0003 is 0.03%); received {value}',
    '交易成本设置不正确': 'The settings of the trading costs are not right',
    '卖出 SEC 费按当时费率': 'SEC fee on sales at the rate of the day',
    '{fees}，滑点 {slippage}%，次日开盘成交，后复权，{compare}':
        "{fees}; slippage {slippage}%; filled at the next day's open; backward-adjusted prices; {compare}",
    '{fees}，滑点 {slippage}%，次日开盘成交，不复权，{compare}':
        "{fees}; slippage {slippage}%; filled at the next day's open; unadjusted prices; {compare}",
    '对比{index}': 'compared with {index}',
    '不对比指数': 'not compared with an index',
    '{label}不能小于 {ge}': '{label} cannot be less than {ge}',
    '请求参数不正确，请检查后重试': 'Something in the request is not right; check it and try again',
    '同时进行的回测已有 {count} 个，请等其中一个完成后再试':
        '{count} {count:backtest is|backtests are} already running; wait until one is completed and try again',
    '演示模式只能回测演示持仓里的标的：{allowed}': 'The demo can only backtest the stocks of its own portfolio: {allowed}',
    '对比基准: {exc}': 'Comparison index: {exc}',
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
    '预设方法 {name} 现在不可用，无法按保存的设置重跑':
        'The preset method {name} is not available now, so it cannot be run again with the saved settings',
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
    '期末估值（仍持有，按最后收盘价估值，不是真实卖出）': 'Valued at the end (still held, at the last close, not a real sale)',
    '元': 'CNY',
    '港元': 'HKD',
    '美元': 'USD',
    '信号': 'Signal',
    '止损': 'Stop-loss',
    '止盈': 'Target',
    '回落': 'Fall from the high',
    '到期': 'Longest holding time',
    '期末估值': 'Valued at the end (not sold)',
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
    '这个方法的总收益减去一直持有的收益。': 'The total return of this method less the return of holding the stock.',
    '{days} 天': '{days} {days:day|days}',
    '{first} 至 {last}（{span}），这个方法收益 {total}': '{first} to {last} ({span}): this method returned {total}',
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
    '佣金按{market}默认 0 估算（多数美股券商零佣金），与你券商的实际收费可能不同，可在高级设置里修改。':
        'The commission is estimated with the default for the market ({market}): 0 (most brokers for US stocks '
        'charge none). Your broker may charge something else; you can change it in the advanced settings.',
    '佣金按{market}默认 {rate}%（每笔最低 {least} {unit}）估算，与你券商的实际费率可能不同，可在高级设置里修改。':
        'The commission is estimated with the default for the market ({market}): {rate}% (at least {least} {unit} '
        'per order). The rate of your broker may differ; you can change it in the advanced settings.',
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
    '价格不复权：现金分红不计入收益，送转股会显示成股价下跌。':
        'The prices are unadjusted: cash dividends do not count in the return, and bonus shares show as a fall of '
        'the price.',
    '按前复权': 'forward-adjusted',
    '按后复权': 'backward-adjusted',
    # backtesting/sweep.py
    '总收益': 'Total return',
    '收益回撤比': 'Return-to-drawdown ratio',
    '「止损止盈（持仓）」只买入一次，不适合做参数搜索；请在快速回测里使用':
        '“Stop and target (a holding)” buys only once and is not suited to a parameter search; use it in a quick '
        'backtest',
    '样本外收益 {own}，同期一直持有 {hold}': 'Out of sample it returned {own}, holding the stock over the same time {hold}',
    '不可用': 'Unavailable',
    '另外，它在训练期只完成 {trades} 笔交易（少于 {few} 笔），排到第一本身就可能是碰巧。':
        'Also, it completed only {trades} {trades:trade|trades} in the training period (fewer than {few}), so its '
        'first place may itself be by chance.',
    '{compared}，跑赢了一直持有；这只是一段历史，不代表以后也会这样。':
        '{compared}: it did better than holding. This is only one stretch of history and does not mean that it '
        'will go on like this.',
    '预设方法尚未安装': 'The preset methods are not installed',
    '没有这个方法: {preset}': 'There is no method {preset}',
    '一共 {total} 组参数，最多 {most} 组；请减少候选值':
        '{total} sets of parameters in all, and at most {most} are possible; use fewer candidate values',
    '请至少填写一个标的': 'Enter at least one stock',
    '一次最多比较 {most} 个标的，现在有 {count} 个': 'At most {most} stocks can be compared at a time; there are {count}',
    '{stocks} 个标的 × {sets} 组参数 × 两段 = {runs} 次回测，最多 {most} 次；请减少标的或候选值':
        '{stocks} {stocks:stock|stocks} × {sets} {sets:set|sets} of parameters × two parts = {runs} backtests, '
        'and at most {most} are possible; use fewer stocks or candidate values',
    '训练期没有一组参数交易过，挑不出参数：排第一只是因为在搜索范围里列在最前，样本外的结果也说明不了它好不好。':
        'No set of parameters traded in the training period, so none can be picked: the first one is first only '
        'because it was listed first in the search, and the out-of-sample result does not tell whether it is any '
        'good.',
    '样本外一次都没有交易，无法检验这组参数。':
        'There was no trade at all out of sample, so this set of parameters cannot be checked.',
    '样本外缺少可比较的收益，无法判断。': 'There is no return to compare out of sample, so nothing can be said.',
    '样本外只完成 {trades} 笔交易（少于 {few} 笔）':
        'Only {trades} {trades:trade was|trades were} completed out of sample (fewer than {few})',
    '样本外买入后到最后还没有卖出，没有一笔完整交易':
        'Out of sample it bought and had not sold by the end, so there is no completed trade',
    '{done}，结果多半是运气，说明不了这组参数好不好。{compared}。':
        '{done}: the result is probably luck and does not tell whether this set of parameters is any good. '
        '{compared}.',
    '{compared}；训练期第一的参数在样本外只排第 {rank}/{count}，很可能是碰巧挑中的。':
        '{compared}. The best parameters of the training period were only number {rank} of {count} out of sample, '
        'so they were probably picked by chance.',
    '{compared}，没有跑赢一直持有。': '{compared}: it did not do better than holding.',
    '样本外只检验一次才有意义：看过结果再回头改参数，样本外也就变成了训练数据。':
        'The out-of-sample check means something only once: if you change the parameters after seeing the result, '
        'the out-of-sample period becomes training data too.',
    '结果已扣除佣金、税费和滑点；两段各自从全额本金、空仓开始。':
        'The results are after commission, taxes, fees and slippage; each of the two parts starts with the full '
        'capital and no holding.',
    '方法「{name}」没有参数 {key}': 'The method “{name}” has no parameter {key}',
    '「{label}」至少要有一个候选值': '“{label}” needs at least one candidate value',
    '「{label}」的候选值必须是数字': 'The candidate values of “{label}” must be numbers',
    '每个标的试了 {count} 组参数，试得越多，训练期第一名越可能只是运气，请以样本外为准。':
        '{count} sets of parameters were tried for each stock. The more are tried, the more likely it is that the '
        'best of the training period is only luck, so go by the out-of-sample result.',
    '有 {skipped} 组参数互相矛盾（例如买入线高于卖出线），已跳过。':
        '{skipped} {skipped:set|sets} of parameters contradicted {skipped:itself|themselves} (a level to buy at '
        'above the level to sell at, for example) and {skipped:was|were} skipped.',
    '只有 {days} 个交易日，切开后训练期 {train} 天、样本外 {test} 天；至少需要 {train_least} 天和 {test_least} 天，请选更长的区间':
        'There are only {days} trading days: {train} for the training period and {test} out of sample. At least '
        '{train_least} and {test_least} are needed; choose a longer period',
    '已有一个参数搜索在运行，请等它完成或取消后再试':
        'A parameter search is already running; wait until it is completed or cancel it, then try again',
    '请调大本金后再试。': 'Raise the capital and try again.',
    '{ticker}：{message}': '{ticker}: {message}',
    '参数搜索内部错误，详情见服务端日志': 'Internal error in the parameter search; see the server log',
    # core/account_profiles.py
    '账户名不能为空，且不超过 240 个字符。': 'An account name must not be empty and has at most 240 characters.',
    '{name}必须是数字字符串。': '{name} must be a number written as a string.',
    '{market}费率只能包含 rate、min、fixed。': '{market} rates can only have rate, min and fixed.',
    '{market}费率需要同时填写 rate、min、fixed（不收的项填 0）。':
        '{market} rates need rate, min and fixed together (0 for what is not charged).',
    '{market}费率': '{market} rate',
    '{market}最低收费': '{market} minimum',
    '{market}固定费用': '{market} fixed fee',
    '{market}费率模型格式不对。不设置该市场时请填 null。':
        'The {market} rates are not in the right form. Use null when this market is not set.',
    '费率设置必须是一个对象。': 'The fee settings must be an object.',
    '券商名称不超过 40 个字符。': "The broker's name has at most 40 characters.",
    'A 股费率只能包含 commission_rate、commission_min、waive_minimum。':
        'A-share rates can only have commission_rate, commission_min and waive_minimum.',
    '免五开关必须是 true 或 false。': 'waive_minimum must be true or false.',
    '{market}费率模型格式不对。': 'The {market} rates are not in the right form.',
    '{market}费率模型至少要设置买入或卖出一边。不设置该市场时请填 null。':
        'The {market} rates need at least one side, buying or selling. Use null when this market is not set.',
    '未知字段：': 'Unknown fields: ',
    # core/agent_tools/grounding.py
    '本轮附有图片，程序读不到图片里的数字：上面的数字如果读自你上传的图片，请对照原图核对；不是读自图片的，请当作未经核实的数字。':
        'This turn has pictures, and the app cannot read figures in them. If a figure above comes from your '
        'picture, compare it with the picture; if not, treat it as unverified.',
    '以下数字未在本轮数据中找到，请核对：{shown}{more}':
        'These figures are not in the data of this turn, so check them: {shown}{more}',
    ' 等{count}项': ' and others, {count} in all',
    # core/alerts/engine.py
    '目标价': 'Target price',
    '涨跌幅': 'Change',
    '仓位上限': 'Weight limit',
    '{input_label}时间早于上次更新这条规则时所用的（{stored}），可能换了数据源；追上之前不据此更新这条规则（最长到这份数据因过旧不再使用为止）':
        '{input_label} is older than the one this rule was last updated with ({stored}); the source may have '
        'changed. The rule is not updated from it until it catches up (or until this data is too old to be used)',
    '{subject} 的行情': 'The quote of {subject}',
    '{input_label}属于更早的交易日（上次更新这条规则时用的是 {stored} 的收盘价），可能换了数据源；追上之前不据此更新这条规则':
        '{input_label} is from an earlier trading day (this rule was last updated with the close of {stored}); '
        'the source may have changed. The rule is not updated from it until it catches up',
    '条件未成立': 'The condition is not met',
    '价格跌到 {text} 或以下': 'the price falls to {text} or below',
    '价格涨到 {text} 或以上': 'the price rises to {text} or above',
    '仓位占组合达到 {text}% 或以上': 'the weight in the portfolio reaches {text}% or more',
    '阈值超出支持的范围（绝对值不超过 1 亿、最多 8 位小数），这条规则不会被检查；请修改阈值或删除这条规则':
        'The threshold is outside the supported range (at most 100 million either way and 8 decimal places), so '
        'this rule is not checked. Change the threshold or delete the rule',
    '不在交易时段，不检查提醒': 'Outside trading hours, alerts are not checked',
    '没有行情': 'No quote',
    '行情不可用：{reason}': 'Quote unavailable: {reason}',
    '行情已过期：{reason}': 'Quote stale: {reason}',
    '行情缺少可信的交易所时间：{reason}': 'The quote has no exchange time that can be trusted: {reason}',
    '行情状态未知': 'The state of the quote is unknown',
    '未知的提醒类型': 'Unknown type of alert',
    '规则已停用': 'The rule is disabled',
    '无法确定行情所属交易日': 'The trading day of the quote cannot be told',
    '行情日期早于上次检查的交易日，本次不检查': 'The quote is from a trading day before the last check; not checked this time',
    '条件成立，发出提醒': 'The condition is met, alert sent',
    '刚回到阈值附近，尚未重新启用': 'Just back near the threshold, not ready to fire again yet',
    '账本没有已确认的持仓': 'The ledger has no confirmed holdings',
    '账本中没有这个账户': 'The ledger has no such account',
    '等 {count} 项': ' and others, {count} in all',
    '{subject}{more}：{reason}': '{subject}{more}: {reason}',
    '当日跌幅达到 {magnitude}%': "the day's loss reaches {magnitude}%",
    '当日涨幅达到 {magnitude}%': "the day's gain reaches {magnitude}%",
    '本交易日尚无成交（价格为昨收），不据此提醒':
        'No trade yet this trading day (the price is the previous close), so no alert is based on it',
    '日历显示休市，且行情的交易所时间不是最近的':
        'The calendar says the market is closed, and the exchange time of the quote is not recent',
    '{subject} 的汇率': 'The exchange rate of {subject}',
    '{subject} 的收盘价': 'The close of {subject}',
    '已提醒过，等待价格回到阈值以内后重新启用': 'Already fired; ready again once the price is back within the threshold',
    '今日已提醒 {max_fires_per_day} 次，达到每日上限': 'Already fired {max_fires_per_day} times today, the daily limit',
    '距上次提醒未满冷却时间': 'Too soon after the last alert',
    '已回到阈值以内，重新启用': 'Back within the threshold, ready to fire again',
    '组合总值不可用': 'The value of the portfolio is unavailable',
    '汇率 {currency}': '{currency} exchange rate',
    '部分持仓': 'Some holdings',
    '缺少昨收价，无法计算涨跌幅': 'The previous close is missing, so the change cannot be calculated',
    '仓位权重不可用：{weight_reason}': 'The weight is unavailable: {weight_reason}',
    '（{reasons}）': ' ({reasons})',
    '该持仓的市值不可用': 'The market value of this holding is unavailable',
    '{ticker}：{estimated_reason}': '{ticker}: {estimated_reason}',
    '没有有效价格': 'no valid price',
    '长时间未更新': 'not updated for a long time',
    '无法判断时效': 'its age cannot be told',
    '组合估值含未核实的价格或汇率，暂不按仓位提醒：{weight_reason}':
        'The valuation has prices or exchange rates that are not verified, so weights fire no alert for now: '
        '{weight_reason}',
    '未经核实': 'not verified',
    '估值不完整': 'the valuation is incomplete',
    '估值未经核实': 'the valuation is not verified',
    # core/alerts/holdings.py
    '账本正忙（正在确认记录），暂时无法读取': 'The ledger is busy (an entry is being confirmed) and cannot be read for now',
    '无法读取账本': 'The ledger cannot be read',
    # core/alerts/messages.py
    '这只是提醒，不是委托单，系统不会替你下单。': 'This is only an alert, not an order; nothing is traded for you.',
    '新增{kind}提醒：{ticker}{account}，{condition}时提醒（每个交易日最多 {max_fires_per_day} 次）{note}。只提醒，不会下单。':
        'New alert ({kind}): {ticker}{account}, when {condition} (at most {max_fires_per_day} times a trading '
        'day){note}. It only notifies; nothing is ordered.',
    '{count} 条仓位上限提醒（{tickers}）自 {since} '
    '起无法检查：{reason}。原因消除前（例如停牌的持仓复牌、行情或汇率恢复）不会按仓位提醒；其他提醒照常检查。这条通知每天最多一次，提醒页显示当前情况。':
        '{count} weight {count:limit|limits} ({tickers}) could not be checked since {since}: {reason}. They do '
        'not fire until the cause is gone (for example, a suspended holding trades again, or quotes or exchange '
        'rates are back). Other alerts are checked as usual. This notice comes at most once a day; the alerts '
        'page shows the present state.',
    '与提醒规则 #{kept} 重复（同一证券的不同写法，例如 HKG:700 与 HKG:00700），已自动停用，避免同一次触发提醒两次；它的提醒记录保留。':
        'Repeats alert rule #{kept} (the same security written differently, such as HKG:700 and HKG:00700), so it '
        'was disabled to keep it from alerting twice. Its past alerts are kept.',
    '未知': 'unknown',
    '{name}（{ticker}）': '{name} ({ticker})',
    '现价 {price}，已跌到止损价 {threshold} 或以下。': 'the price is {price}, at or below the stop {threshold}.',
    '现价 {price}，已涨到目标价 {threshold} 或以上。': 'the price is {price}, at or above the target {threshold}.',
    '今日{direction} {moved}%（现价 {price}，昨收 {prev}），已达到设定的 {threshold}%。':
        "today's {direction} is {moved}% (price {price}, previous close {prev}), reaching the {threshold}% you "
        'set.',
    '持仓约占组合 {value}%（现价 {price}），已达到或超过上限 {threshold}%。仓位按全部账户的人民币总资产（含现金和基金）计算。':
        'the holding makes up about {value}% of the portfolio (price {price}), at or above the limit of '
        '{threshold}%. Weights use the total assets of all accounts in CNY, cash and funds included.',
    '{kind}提醒：{name} {ticker}': '{kind} alert: {name} {ticker}',
    '{kind}提醒：{ticker}': '{kind} alert: {ticker}',
    '{label}{sentence}': '{label}: {sentence}',
    '这是该规则本交易日第 {fire_number} 次提醒（每条规则每个交易日最多 {max_fires_per_day} 次）。':
        'Alert number {fire_number} of this rule on this trading day (at most {max_fires_per_day} per rule and '
        'day).',
    '提醒汇总：{count} 条提醒未单独推送': 'Summary: {count} {count:alert|alerts} not sent one by one',
    '行情中断，提醒暂停': 'Quotes interrupted, alerts paused',
    '提醒监控已连续 {failures} '
    '次没有取得可用的行情（{reason}）。{since}在行情恢复之前价格提醒不会触发，请自行留意行情。可能的原因：数据源中断、网络问题，或当地休市而节假日表未收录。恢复后会再通知一次。':
        'The alert monitor got no usable quotes {failures} times in a row ({reason}). {since}Price alerts do not '
        'fire until quotes are back, so please watch the market yourself. Possible causes: the source is '
        'interrupted, a network problem, or a local holiday missing from the table of holidays. You are notified '
        'again when quotes are back.',
    '行情已恢复，提醒已恢复': 'Quotes are back, alerts are running again',
    '行情{since}中断，现已恢复，价格提醒继续检查。中断期间若价格越过阈值后又回到阈值以内，不会补发提醒；仍在阈值以外的规则会在本次检查中提醒。':
        'Quotes were interrupted{since} and are back; price alerts are checked again. If a price crossed a '
        'threshold and came back meanwhile, no alert follows; rules still beyond their threshold fire at this '
        'check.',
    '{name}交易日历与行情不一致': '{name}: the trading calendar and the quotes disagree',
    '节假日表显示 {name} {day} 休市，但行情的交易所时间仍在更新。为避免漏掉提醒，今天仍按交易时段检查提醒。请核对并更新节假日表（core/market/holidays.json）。':
        'By the table of holidays, {name} is closed on {day}, but the exchange time of the quotes keeps moving. '
        'To miss no alert, alerts are checked during trading hours today. Please check and update the table '
        '(core/market/holidays.json).',
    '，账户“{account}”': ', account “{account}”',
    '。备注：{note}': '. Note: {note}',
    '组合估值未经核实': 'the valuation of the portfolio is not verified',
    '仓位上限提醒暂停': 'Weight limits paused',
    '等 {count} 条': ' and others, {count} in all',
    '已停用重复的提醒规则': 'Repeated alert rules disabled',
    '以下提醒规则与另一条规则是同一证券的不同写法（例如 HKG:700 与 HKG:00700），条件相同，会对同一次触发重复提醒，已自动停用：{shown}{more}。保留的规则照常检查，停用规则的提醒记录保留。':
        'These alert rules are for the same security as another rule, written differently (such as HKG:700 and '
        'HKG:00700), with the same condition, and would alert twice. They were disabled: {shown}{more}. The rules '
        'kept are checked as usual, and past alerts of the disabled ones are kept.',
    '跌幅': 'fall',
    '涨幅': 'rise',
    '在账户“{account}”中的{weight}': 'in the account “{account}”, {weight}',
    '，{reason}': ', {reason}',
    '行情来源：{source}，交易所时间 {clock_text}（北京时间）{delayed}。':
        'Quote source: {source}, exchange time {clock_text} (Beijing time){delayed}.',
    '备注：{note}': 'Note: {note}',
    '{window_minutes} 分钟内提醒已超过 {cap} 条。为避免刷屏，以下 {count} 条提醒没有单独推送，只在这里汇总（提醒记录页可查看全部）':
        'More than {cap} alerts within {window_minutes} minutes. To spare you a flood, {count} {count:alert '
        'was|alerts were} not sent one by one and {count:is|are} listed here (the alert history has all of them)',
    '· {title}，{fired_at}': '· {title}, {fired_at}',
    '· 另有 {count} 条，请在提醒记录页查看。': '· {count} more, see the alert history.',
    '#{rule_id}（与 #{kept} 重复）': '#{rule_id} (repeats #{kept})',
    '，其中 {stops} 条止损，请优先查看：':
        '. {stops} of them {stops:is a stop-loss|are stop-losses}, please look at {stops:it|them} first:',
    '：': ':',
    '自 {since} 起，': 'This began at {since}.',
    '自 {since} 起': ' since {since}',
    # core/alerts/monitor.py
    '行情请求出错：{error}': 'The request for quotes failed: {error}',
    '估值出错，暂不按仓位提醒（详情见服务器日志）':
        'The valuation failed, so weights fire no alert for now (details in the server log)',
    '提醒检查出错（详情见服务器日志）': 'Checking the alerts failed (details in the server log)',
    '提醒只在本机后端运行、且相关市场处于交易时段时检查，依赖行情源及时更新；后端关闭或行情中断期间不会提醒。它不是止损委托，不会下单，也不保证一定送达。':
        'Alerts are checked only while the backend runs on this computer and the market in question is open, and '
        'they depend on timely quotes. There are no alerts while the backend is stopped or quotes are '
        'interrupted. An alert is not a stop-loss order, places no order, and is not certain to reach you.',
    '提醒监控记录的时间晚于本机当前时间，系统时钟可能被调回。监控不会因此停止：它会在下一次检查时恢复，失去续期的检查权最迟一个租约周期后被接管。':
        "The time recorded by the alert monitor is later than this computer's; the clock may have been set back. "
        'The monitor does not stop for that: it recovers at its next check, and a lease that is not renewed is '
        'taken over after one lease period at the latest.',
    '提醒正在运行。': 'Alerts are running.',
    '提醒监控已关闭（{env_enabled}=0）。': 'The alert monitor is switched off ({env_enabled}=0).',
    '演示模式只读：本进程不运行提醒监控，不检查提醒，也不会发出提醒。':
        'Demo mode is read-only: this process does not run the alert monitor, checks no alerts and sends none.',
    '本进程的提醒监控处于待命状态：另一个后端进程{holder}持有检查权，由它检查提醒；它停止或长时间没有续期后，本进程会自动接管。':
        'The alert monitor of this process is on standby: another backend process{holder} holds the lease and '
        'checks the alerts. When that one stops, or does not renew its lease for long, this process takes over by '
        'itself.',
    '提醒监控还没有运行过（后端未启动后台任务，或刚刚启动）。':
        'The alert monitor has not run yet (the backend has not started its background jobs, or has just started).',
    '提醒监控已停止（后端已关闭或正在关闭）。': 'The alert monitor has stopped (the backend is stopped or stopping).',
    '提醒监控的心跳时间晚于本机当前时间（系统时钟可能被调回），无法确认它仍在运行；在恢复之前不会提醒。正常运行的监控会在下一次检查时恢复心跳。':
        "The heartbeat of the alert monitor is later than this computer's time (the clock may have been set "
        'back), so it cannot be confirmed that it still runs. There are no alerts until it recovers. A monitor '
        'that runs normally renews its heartbeat at the next check.',
    '提醒监控长时间没有心跳，可能已停止或卡在行情请求上；在恢复之前不会提醒。':
        'The alert monitor has had no heartbeat for a long time; it may have stopped or be stuck on a request for '
        'quotes. There are no alerts until it recovers.',
    '没有启用的提醒规则。': 'No alert rule is enabled.',
    '行情中断，提醒暂停：{outage_reason}。{follow_up}':
        'Quotes are interrupted and alerts are paused: {outage_reason}. {follow_up}',
    '最近 {consecutive_failures} 次检查没有取得可用行情（{outage_reason}）；连续 {failures_before_pause} 次失败会发出中断通知。':
        'The last {consecutive_failures} checks got no usable quotes ({outage_reason}); after '
        '{failures_before_pause} failures in a row you are notified.',
    '提醒检查出错：{outage_reason}。': 'Checking the alerts failed: {outage_reason}.',
    '提醒正在运行，但有 {count} 条规则无法检查（{shown}），这些规则在修正前不会提醒；请查看规则的阈值和提示。':
        'Alerts are running, but {count} {count:rule|rules} cannot be checked ({shown}) and {count:does|do} not '
        'fire until corrected. Please look at the thresholds and notes of the rules.',
    '（pid {pid}）': ' (pid {pid})',
    '当前不在相关市场的交易时段，暂不检查提醒': 'None of the markets in question is open, so alerts are not checked for now',
    '恢复后会通知。': 'You are notified when they are back.',
    '30 分钟内已推送过一次中断通知，这次中断及其恢复不再单独推送。':
        'You were notified of an interruption within the last 30 minutes, so there is no message of its own for '
        'this one or its end.',
    '；下次开盘 {upcoming}。': '; next opening {upcoming}.',
    '等': ' and others',
    '未知原因': 'unknown reason',
    # core/alerts/proposal.py
    '已有相同的提醒规则（#{same}），无需再添加。': 'The same alert rule exists already (#{same}); there is no need to add it.',
    # core/alerts/rules.py
    '阈值必须是数字，例如 "9.5"。': 'The threshold must be a number, e.g. "9.5".',
    '阈值超出支持的范围：绝对值不超过 1 亿（{max_threshold}），最多 {max_threshold_places} 位小数。':
        'The threshold is outside the supported range: at most 100 million either way ({max_threshold}), with at '
        'most {max_threshold_places} decimal places.',
    '提醒类型必须是 stop_loss（止损）、target_price（目标价）、day_change_pct（涨跌幅）或 position_weight_max（仓位上限）。':
        'The type must be stop_loss, target_price, day_change_pct or position_weight_max.',
    '阈值过长：最多 {max_threshold_text} 个字符，例如 "9.5"。':
        'The threshold is too long: at most {max_threshold_text} characters, e.g. "9.5".',
    '止损价和目标价必须大于 0。': 'A stop or target price must be greater than 0.',
    '阈值超出支持的范围：止损价和目标价不能超过 1 亿（{max_threshold}）。':
        'The threshold is outside the supported range: a stop or target price can be at most 100 million '
        '({max_threshold}).',
    '涨跌幅阈值是带符号的百分数：负数表示下跌（-5 即跌幅达到 5%），正数表示上涨；不能为 0，且须在 -100 到 100 之间。':
        'The threshold for a change is a signed percentage: negative for a fall (-5 means down by 5%), positive '
        'for a rise. It cannot be 0 and must be between -100 and 100.',
    '仓位上限是占组合的百分比，必须大于 0 且不超过 100。':
        'A weight limit is a percentage of the portfolio and must be greater than 0 and at most 100.',
    '阈值最多保留 {max_threshold_places} 位小数。': 'The threshold has at most {max_threshold_places} decimal places.',
    '账户名称必须是文字。': 'The account name must be text.',
    '账户名称最多 {max_account} 个字符。': 'An account name has at most {max_account} characters.',
    '冷却时间必须是 0 到 {max_cooldown} 之间的整数秒。':
        'The cooldown must be a whole number of seconds from 0 to {max_cooldown}.',
    '备注必须是文字。': 'The note must be text.',
    '备注最多 {max_note} 个字符。': 'A note has at most {max_note} characters.',
    'enabled 必须是 true 或 false。': 'enabled must be true or false.',
    '提醒规则必须是一个 JSON 对象。': 'An alert rule must be a JSON object.',
    '不能为这个代码设置提醒：{unquotable}。': 'No alert can be set for this code: {unquotable}.',
    '指数不是持仓，不能设置仓位上限提醒。': 'An index is not a holding, so it cannot have a weight limit.',
    '提醒规则不存在或已被删除。请刷新列表。': 'The alert rule does not exist or was deleted. Please refresh the list.',
    '修改内容必须是一个 JSON 对象。': 'The change must be a JSON object.',
    '不能修改代码或提醒类型；请删除这条规则后重新创建。':
        'The code and type cannot be changed; please delete this rule and create a new one.',
    '没有要修改的内容。': 'There is nothing to change.',
    '代码格式不正确。请使用“交易所:代码”，例如 SHA:600000、SHE:000001、HKG:00700、NASDAQ:AAPL；指数用 IDX:000300。':
        'The code is not in the right form. Use “exchange:code”, e.g. SHA:600000, SHE:000001, HKG:00700 or '
        'NASDAQ:AAPL; for an index IDX:000300.',
    '提醒规则已达上限 {max_rules} 条，请先删除不需要的规则。':
        'The limit of {max_rules} alert rules is reached; please delete rules you do not need first.',
    '已有相同的提醒规则（#{same}）。': 'The same alert rule exists already (#{same}).',
    '请填写代码。': 'Please enter a code.',
    '请选择提醒类型。': 'Please choose a type of alert.',
    '请填写阈值。': 'Please enter the threshold.',
    # core/alerts/view.py
    '演示模式不检查提醒': 'Demo mode does not check alerts',
    '未请求行情': 'Quote not requested',
    # core/demo_seed.py
    '演示模式不联网查询公告与新闻': 'demo mode does not look up announcements and news on the network',
    # core/fees.py
    '主板股票': 'main board stock',
    '科创板股票': 'STAR Market stock',
    '科创板存托凭证': 'STAR Market depositary receipt',
    '基金（ETF、LOF）': 'fund (ETF, LOF)',
    '封闭式基金': 'closed-end fund',
    '可转债': 'convertible bond',
    'B股': 'B share',
    '国债回购': 'treasury repo',
    '创业板股票': 'ChiNext stock',
    '基金（ETF）': 'fund (ETF)',
    '基金（LOF）': 'fund (LOF)',
    '指数': 'index',
    '按默认费率估算': 'Estimated from the preset rates',
    '按账户费率估算': 'Estimated from the rates of the account',
    '无法识别交易所': 'Unknown exchange',
    '{label}不是有效数字。': '{label} is not a valid number.',
    '大于 0': 'above 0',
    '{label}必须在 {lower} 到 {maximum} 之间。': '{label} must be between {lower} and {maximum}.',
    '{label}最多保留 {scale} 位小数。': '{label} has at most {scale} decimal places.',
    '无法识别该代码的品种': 'Unknown kind of security',
    '无法识别该代码的品种，暂无费率模型，请按券商成交单填写':
        'Unknown kind of security, so there are no fee rates for it; please enter the fee from the trade '
        'confirmation',
    '该品种（{what}）暂无费率模型，请按券商成交单填写':
        'There are no fee rates for this kind of security ({what}); please enter the fee from the trade '
        'confirmation',
    '方向必须是 buy 或 sell': 'The side must be buy or sell',
    '{label}必须是数字。': '{label} must be a number.',
    '{label}的有效数字过多。': '{label} has too many digits.',
    '佣金': 'Commission',
    '未设置该市场费率': 'The fee rates of this market are not set',
    '未设置该市场{extra}方向的费率': 'The fee rates of this market are not set for this side ({extra})',
    '费率': 'Rate',
    '最低收费': 'Minimum',
    '固定费用': 'Fixed fee',
    '日期格式应为 YYYY-MM-DD': 'The date must look like YYYY-MM-DD',
    '交易日早于 2015-08-01，过户费规则不同，无法估算':
        'The trade is before 2015-08-01, when other rules applied to the transfer fee, so it cannot be estimated',
    '{label}过长，最多 {max_text} 个字符。': '{label} is too long, at most {max_text} characters.',
    '交易日早于 2008-09-19，印花税规则不同，无法估算':
        'The trade is before 2008-09-19, when other rules applied to the stamp duty, so it cannot be estimated',
    # core/importers/accounts.py
    '资金账号': 'Cash account number',
    '沪市股东代码': 'Shanghai shareholder code',
    '深市股东代码': 'Shenzhen shareholder code',
    '股东代码': 'Shareholder code',
    '这一行属于{label} {value}，不是为账户“{account}”选择的{label} {accepted}。它不会入账；如果它也属于这个账户，请在“账户识别”里选择它。':
        '{label} of this row: {value}. Chosen for the account “{account}”: {accepted}. The row will not be '
        'booked. If it belongs to this account too, choose it in “Account matching”.',
    '文件里有多个账户：{summary}。预览只导入行数最多的那一个，其余的行需处理。请确认哪些对应账户“{account}”（在“账户识别”里选择），确认后会记住。':
        'The file has several accounts: {summary}. The preview imports only the one with the most rows; the other '
        'rows need review. Confirm which of them belong to the account “{account}” (choose them in “Account '
        'matching”). Your choice is remembered.',
    '{label} {value} 以前导入账户“{account}”时被排除了（不属于这个账户）。它不会入账；如果它确实属于这个账户，请在“账户识别”里选择它。':
        '{label} {value} was excluded in an earlier import into the account “{account}” (it does not belong to '
        'this account). The row will not be booked. If it does belong to this account, choose it in “Account '
        'matching”.',
    '账户“{account}”以前导入的{label}是 {values}，这一行是 {value}。它不会入账；如果它也属于这个账户，请在“账户识别”里选择它。':
        '{label} in earlier imports into the account “{account}”: {values}. In this row: {value}. The row will '
        'not be booked. If it belongs to this account too, choose it in “Account matching”.',
    '（还没有选择）': '(nothing chosen yet)',
    '账户识别的选择必须是文件里的账户值列表。': 'The choice in “Account matching” must be a list of accounts from the file.',
    '只有“没有账户信息的行”': 'only “Rows without an account number”',
    '这一行的{names}没有被选为账户“{account}”的账户（已选择：{chosen}）。它不会入账；如果它也属于这个账户，请在“账户识别”里选择它。':
        '{names} of this row is not among those chosen for the account “{account}” (chosen: {chosen}). The row '
        'will not be booked. If it belongs to this account too, choose it in “Account matching”.',
    '这一行没有{what}，无法确认它属于为账户“{account}”选择的账户。它不会入账；如确属这个账户，请在“账户识别”里选择“没有账号的行”。':
        'Missing in this row: {what}. It cannot be confirmed that the row belongs to those chosen for the account '
        '“{account}”. It will not be booked. If it does belong to this account, choose “Rows without an account '
        'number” in “Account matching”.',
    '{label} {value}': '{label} {value}',
    '文件里没有账户“{value}”。请从“账户识别”列出的账户中选择。':
        'The file has no account “{value}”. Choose from the accounts listed in “Account matching”.',
    '资金账号或股东代码': 'Cash account number or shareholder code',
    '文件里有多个账户（{summary}），这一行没有资金账号或股东代码，无法判断属于哪一个。它不会入账；如确属这个账户，请在“账户识别”里选择“没有账号的行”。':
        'The file has several accounts ({summary}), and this row has no cash account number or shareholder code, '
        'so it is not known which one it belongs to. It will not be booked. If it does belong to this account, '
        'choose “Rows without an account number” in “Account matching”.',
    '{value}（{count} 行）': '{value} ({count} {count:row|rows})',
    # core/importers/codes.py
    'B 股：账本暂不支持 B 股（沪市 B 股以美元、深市 B 股以港币交易，账本按人民币记录沪深证券）。':
        'B share: the ledger does not support B shares yet (Shanghai B shares trade in USD and Shenzhen B shares '
        'in HKD, while the ledger records Shanghai and Shenzhen securities in CNY).',
    '北交所': 'Beijing',
    '文件标明 {symbol} 在 {explicit} 交易，但账本里是 {remembered}。请核对后选择交易所。':
        'The file says {symbol} trades on {explicit}, but the ledger has {remembered}. Check it and choose the '
        'exchange.',
    '文件标明 {symbol} 在 {explicit} 交易，但上次的选择里是 {remembered}。请核对后选择交易所。':
        'The file says {symbol} trades on {explicit}, but the last choice was {remembered}. Check it and choose '
        'the exchange.',
    '文件标明 {symbol} 在 {explicit} 交易，但交易市场列里是 {remembered}。请核对后选择交易所。':
        'The file says {symbol} trades on {explicit}, but the market column has {remembered}. Check it and choose '
        'the exchange.',
    '代码写的是 {raw}，但 {code} 属于{exchange}。请核对后选择正式代码。':
        'The code is written as {raw}, but {code} belongs to {exchange}. Check it and choose the official code.',
    '无法从代码 {code} 判断交易所。请选择正式代码。': 'The exchange cannot be told from the code {code}. Choose the official code.',
    '按文件标明的交易所': 'Exchange as stated in the file',
    '美股代码需要选择交易所（NASDAQ 或 NYSE），选择后会记住。':
        'For a US stock, choose the exchange (NASDAQ or NYSE). Your choice is remembered.',
    '代码写的是 {raw}（{stated}），但这一行的市场是{market}。请核对后选择正式代码。':
        'The code is written as {raw} ({stated}), but the market in this row is {market}. Check it and choose the '
        'official code.',
    '5 位以内的数字代码按港股处理': 'A numeric code of up to 5 digits is taken as a Hong Kong stock',
    '无法识别的代码：{cell}': 'Code not recognized: {cell}',
    '港股代码是 1 到 5 位数字': 'a Hong Kong code has 1 to 5 digits',
    '美股代码以字母开头': 'a US code starts with a letter',
    '逆回购': 'Reverse repo',
    '北交所证券：账本暂不支持北交所。': 'Beijing Stock Exchange: not supported by the ledger yet.',
    '{code} 是申购或配售代码，不是上市证券代码。请选择对应的正式代码。':
        '{code} is a subscription or placement code, not the code of a listed security. Choose the official code '
        'it belongs to.',
    '沿用账本中已有的交易所': 'Same exchange as already in the ledger',
    '按上次的选择': 'As chosen last time',
    '缺少证券代码。': 'The code of the security is missing.',
    '代码 {raw} 是美股代码，但这一行的市场是{market}。请核对后选择正式代码。':
        'The code {raw} is a US code, but the market in this row is {market}. Check it and choose the official '
        'code.',
    'A 股代码必须是 6 位数字': 'an A-share code must have 6 digits',
    '无法识别的代码：{symbol}': 'Code not recognized: {symbol}',
    '{raw}：美股代码以字母开头。请核对或选择正式代码。': '{raw}: a US code starts with a letter. Check it or choose the official code.',
    '代码 {raw} 是数字代码，但这一行的市场是 {hint}。请核对后选择正式代码。':
        'The code {raw} is numeric, but the market in this row is {hint}. Check it and choose the official code.',
    '代码 {raw} 的位数不对。': 'The code {raw} has the wrong number of digits.',
    '代码 {raw} 是港股代码的写法（5 位，带前导零），但这一行的市场是{market}。请核对后选择正式代码。':
        'The code {raw} is written like a Hong Kong code (5 digits with leading zeros), but the market in this '
        'row is {market}. Check it and choose the official code.',
    '代码补足前导零为 {padded}': 'Leading zeros added to the code: {padded}',
    '代码只有 {count} 位：可能是丢了前导零的 A 股代码 {padded}，也可能是港股。请选择。':
        'The code has only {count} {count:digit|digits}: it may be the A-share code {padded} without its leading '
        'zeros, or a Hong Kong stock. Choose one.',
    '无法使用这个代码': 'this code cannot be used',
    '代码 {code} 属于{exchange}，但这一行的市场是{market}。请核对。':
        'The code {code} belongs to {exchange}, but the market in this row is {market}. Check it.',
    '无法识别的代码：{raw}': 'Code not recognized: {raw}',
    '{raw}：A 股代码必须是 6 位数字。请核对或选择正式代码。':
        '{raw}: an A-share code must have 6 digits. Check it or choose the official code.',
    '{raw}：港股代码是 1 到 5 位数字。请核对或选择正式代码。':
        '{raw}: a Hong Kong code has 1 to 5 digits. Check it or choose the official code.',
    '代码 {raw} 是 6 位，但这一行看起来是港股。请核对。':
        'The code {raw} has 6 digits, but this row looks like a Hong Kong stock. Check it.',
    # core/importers/dedupe.py
    '与已入账的同一编号记录不同：{problems}。这一行不会导入；{what_next}':
        'Differs from the booked entry with the same number: {problems}. This row will not be imported. '
        '{what_next}',
    '手工': 'By hand',
    '演示': 'Demo',
    '旧持仓迁移': 'Old holdings files',
    '助手': 'Assistant',
    '公司行为': 'Corporate action',
    '截图': 'Screenshot',
    'CSV 导入': 'CSV import',
    '类型': 'Type',
    '日期': 'Date',
    '代码': 'Code',
    '币种': 'Currency',
    '费用': 'Fee',
    '金额': 'Amount',
    '到账金额': 'Amount received',
    '目标币种': 'To currency',
    '汇率': 'Exchange rate',
    '比例': 'Ratio',
    '允许融资': 'Allow margin',
    '账户': 'Account',
    '原记录已冲销，现有一笔更正记录（{named}），它与这一行仍有不同，请核对。':
        'The original entry was reversed. There is a correction ({named}), and it still differs from this row. '
        'Check it.',
    '交割单导入': 'Imported statement',
    '如需更正，请先冲销原记录。': 'To correct it, reverse the original entry first.',
    '原记录已冲销，账本里没有替代它的记录：需要的话请手工记一笔。':
        'The original entry was reversed and the ledger has nothing in its place. Record an entry by hand if you '
        'need one.',
    '原记录已冲销，现有一笔相同的更正记录（{named}），不用再记。':
        'The original entry was reversed. There is already a correction with the same figures ({named}), so '
        'nothing more is needed.',
    '{label} 已入账 {booked} / 文件 {file}': '{label}: booked {booked}, file {file}',
    '已经导入过（送转股）': 'Already imported (bonus shares)',
    '到账数量 已入账 {booked} / 文件 {file}': 'Shares received: booked {booked}, file {file}',
    '注意：这条记录已入账，但后来被冲销了': 'Note: this entry was booked, but reversed later',
    '与 {date} 的{source}记录相同（{what}），可能已经记过。确认不是同一笔再勾选。':
        'Same as an entry of {date} (source: {source}; {what}), so it may be booked already. Tick it only if you '
        'are sure it is a different one.',
    '与 {date} 的{source}送转股记录（{ticker} 到账 {quantity}）相同，可能已经记过。确认不是同一笔再勾选。':
        'Same as a bonus share entry of {date} (source: {source}; {ticker}, {quantity} received), so it may be '
        'booked already. Tick it only if you are sure it is a different one.',
    '账本里 {date} 已有 {ticker} 的{source}送转股记录（到账 {booked}），与这一行的 {file} '
    '不同。同一天不会有两次送转股：请核对到账数量；如果这一行与账本的记录是同一次，请把它设为跳过。':
        'The ledger already has a bonus share entry for {ticker} on {date} (source: {source}; {booked} received), '
        'which differs from the {file} of this row. There are never two bonus issues on one day: check the shares '
        'received. If this row and the ledger entry are the same issue, set the row to skip.',
    '只有部分记录已入账': 'only some of the entries are booked',
    '已经导入过（名称或备注不同，已忽略）': 'Already imported (a different name or note was ignored)',
    '已经导入过': 'Already imported',
    '账本里的这条记录是按旧规则推算的成交价或费用（成交价保留 10 位小数，或费用取费用列合计），现金可能与券商相差不到 1 分；不会重复入账。':
        'The price or fee of this ledger entry was worked out by an older rule (price kept to 10 decimal places, '
        'or fee taken as the total of the fee columns), so the cash may differ from the broker by less than 0.01. '
        'It will not be booked again.',
    '这一行以前已经导入（当时补充过信息）': 'This row was imported before (with details added by hand)',
    '无法确定': 'unknown',
    # core/importers/holdings.py
    '券商“参考/摊薄成本”含已实现盈亏，可能与本系统加权平均成本不同':
        'The “reference” or “diluted” cost of a broker includes realized profit, so it can differ from the '
        'weighted average cost of this app',
    '按现金＋持仓成本＋基金估值估算，只是参考：请改成实际累计转入的本金':
        'Estimated as cash + cost of the holdings + fund valuation, for reference only: replace it with the money '
        'you have actually put in, in total',
    '币种列“{currency}”': 'currency column “{currency}”',
    '持仓 {quantity}，成本价 {cost}': 'Holding {quantity}, cost price {cost}',
    '{where}带“$”符号，无法确定是美元还是港币。请核对币种。': 'The $ sign in the {where} can mean USD or HKD. Check the currency.',
    '币种不一致：{evidence}。请核对。': 'The currencies do not agree: {evidence}. Check them.',
    '你选择了跳过这一行': 'You chose to skip this row',
    '代码由你选择': 'Code chosen by you',
    '持仓数量：{problem}': 'Shares held: {problem}',
    '缺少持仓数量。': 'The number of shares held is missing.',
    '持仓数量为 0': 'The number of shares held is 0',
    '持仓数量为负数，请核对。': 'The number of shares held is negative. Check it.',
    '逆回购持仓不是证券持仓：这部分资金请计入期初现金。':
        'A reverse repo is not a holding of securities: count this money in the opening cash.',
    '持仓数量 {lots} 手 × {lot} = {shares} 股': 'Shares held: {lots} {lots:lot|lots} × {lot} = {shares} shares',
    '持仓数量 {quantity} 不是整数：{ticker} 以整股（张、份）持有，这个数字可能读错了。请核对。':
        'The shares held, {quantity}, are not a whole number: {ticker} is held in whole units, so the figure may '
        'have been read wrongly. Check it.',
    '{ticker} 以 {currency} 计价，但这一行的币种是 {stated}。如果代码选错了，请重新选择代码；否则这一行无法在这里修改，请核对文件，或把它排除。':
        '{ticker} is priced in {currency}, but the currency of this row is {stated}. If the code is wrong, choose '
        'it again. Otherwise this row cannot be changed here: check the file, or leave the row out.',
    '成本价：{problem}': 'Cost price: {problem}',
    '缺少成本价。请填写每股成本。': 'The cost price is missing. Enter the cost per share.',
    '成本价为负数（{money}）：券商的摊薄成本已扣除盈利，账本不接受负成本。请填写成本价。':
        'The cost price is negative ({money}): the diluted cost of the broker has profit deducted, and the ledger '
        'does not accept a negative cost. Enter the cost price.',
    '港股持仓的成本价可能是人民币，账本需要港币成本。请核对并填写港币成本价。':
        'The cost price of this Hong Kong holding may be in CNY, and the ledger needs it in HKD. Check it and '
        'enter the cost price in HKD.',
    '持仓数量': 'Shares held',
    '成本价': 'Cost price',
    '先填写期初现金，才能估算累计净投入': 'Enter the opening cash first; contributed capital can then be estimated',
    '有外币现金或持仓，无法按成本估算累计净投入，请直接填写':
        'There is cash or a holding in a foreign currency, so contributed capital cannot be estimated from cost. '
        'Enter it yourself',
    '一致': 'Match',
    '表头“{header}”': 'header “{header}”',
    '金额“{cell}”': 'amount “{cell}”',
    '合计 / 汇总行': 'Total or summary row',
    '{ticker} 在文件里出现了不止一次。请只保留一行（另一行设为跳过），或核对代码。':
        '{ticker} appears more than once in the file. Keep only one row (set the other to skip), or check the '
        'code.',
    '请选择正式代码。': 'Choose the official code.',
    '持仓数量的单位是“手”，但无法确定 {ticker} 每手多少股 / 张（只有 A 股股票和 ETF 确定是 100）。请填写以股或张为单位的数量。':
        'The shares held are given in lots, but the lot size of {ticker} is not known (only A-share stocks and '
        'ETFs are certain to have 100). Enter the quantity in single units.',
    '{label} {value} 超出可处理的范围（最大 {limit}）。请核对。': '{label} {value} is out of range (at most {limit}). Check it.',
    '这一行的成本价或币种需处理，只核对了数量：':
        'The cost price or currency of this row needs review, so only the quantity was compared:',
    '券商多 {quantity}': 'Broker has {quantity} more',
    '账本多 {quantity}': 'Ledger has {quantity} more',
    '{ticker} 在文件里出现了不止一次，未核对': '{ticker} appears more than once in the file, not compared',
    '文件第 {row} 行的持仓数量无法使用，未核对': 'The shares held in row {row} of the file cannot be used, not compared',
    '文件第 {row} 行的代码 {code} 还没有确定，可能就是这只证券，未核对':
        'The code {code} in row {row} of the file is not settled yet and may be this security, not compared',
    '表头“{header}”的单位“{unit}”无法用于这一列': 'The unit “{unit}” in the header “{header}” cannot be used for this column',
    '{where}的币种 {code} 不受支持（账本只支持人民币、港币和美元）':
        'The currency {code} of the {where} is not supported (the ledger supports only CNY, HKD and USD)',
    '{where}是 {code}': '{where} is {code}',
    # core/importers/mapping.py
    '预设未经你的券商文件验证': 'Preset not verified with a file from your broker',
    '编号': 'Number',
    '转入账户': 'To account',
    '通用表格': 'General table',
    '{columns} 都可以作为“{label}”，而且数值不同（例如第 {row} 行）。现在用的是第 {chosen} 列；请在列对应里确认或改选“{label}”的列。':
        '{columns} could each be “{label}”, and their figures differ (for example in row {row}). Column {chosen} '
        'is used now. Confirm the column for “{label}” in “Column mapping”, or choose another.',
    '时间': 'Time',
    '名称': 'Name',
    '业务': 'Transaction',
    '成交数量': 'Traded quantity',
    '成交价格': 'Trade price',
    '成交金额': 'Trade amount',
    '发生金额': 'Cash amount',
    '收入金额': 'Money in',
    '支出金额': 'Money out',
    '资金余额': 'Cash balance',
    '股份余额': 'Share balance',
    '成交编号': 'Trade number',
    '流水号': 'Serial number',
    '合同编号': 'Order number',
    '交易市场': 'Market',
    '可用数量': 'Available quantity',
    '市价': 'Market price',
    '市值': 'Market value',
    '浮动盈亏': 'Unrealized profit',
    '同花顺交割单': 'Tonghuashun settlement statement',
    '东方财富交割单': 'Eastmoney settlement statement',
    '通达信交割单': 'Tongdaxin settlement statement',
    '资金对账单': 'Cash statement',
    '同花顺持仓': 'Tonghuashun holdings',
    '通达信持仓': 'Tongdaxin holdings',
    '本系统模板': 'Template of this app',
    '费用列 {columns} 名称相同，合计时会重复计算。请在列对应里选择要计入的费用列。':
        'The fee columns {columns} have the same name and would be counted twice in the total. Choose the fee '
        'columns to count in “Column mapping”.',
    '表头“{header}”的单位是金额，不是数量': 'The unit in the header “{header}” is an amount of money, not a quantity',
    '表头“{header}”的单位是“{unit}”，不是金额': 'The unit in the header “{header}” is “{unit}”, not an amount of money',
    '表头“{header}”的单位“{unit}”无法用于汇率':
        'The unit “{unit}” in the header “{header}” cannot be used for an exchange rate',
    '表头“{header}”的单位是“{unit}”，换算后只精确到 {step} 股，可能是四舍五入后的数字':
        'The unit in the header “{header}” is “{unit}”, so the figure is exact only to {step} shares and may have '
        'been rounded',
    '表头“{header}”的单位是“{unit}”，换算后只精确到 {step} 元，可能是四舍五入后的数字':
        'The unit in the header “{header}” is “{unit}”, so the figure is exact only to {step} in currency units '
        'and may have been rounded',
    '表头“{header}”的单位是“{unit}”，换算后超出可处理的范围':
        'The unit in the header “{header}” is “{unit}”, and the converted figure is out of range',
    '列对应必须是一个对象': 'The column mapping must be an object',
    '“{header}”（第 {index} 列）': '“{header}” (column {index})',
    '表头“{header}”的单位是百分比，不是数量': 'The unit in the header “{header}” is a percentage, not a quantity',
    '表头“{header}”的单位是百分比，不是金额': 'The unit in the header “{header}” is a percentage, not an amount of money',
    '未知的字段：{field}': 'Unknown field: {field}',
    '字段 {field} 的列序号无效': 'The column number of the field {field} is not valid',
    '第 {index} 列被对应了两次': 'Column {index} is used twice',
    '费用（可多列，合计）': 'Fee (several columns are added up)',
    '费用列必须是列序号的数组': 'The fee columns must be a list of column numbers',
    '费用列序号 {index} 超出范围': 'The fee column number {index} is out of range',
    # core/importers/reconcile.py
    '账本无法接受这一行：{reason}。这一行无法在这里修改：请核对后在账本里手工记录，或把它设为跳过。':
        'The ledger cannot accept this row: {reason}. This row cannot be changed here: check it and record it in '
        'the ledger by hand, or set it to skip.',
    '现金不足：这笔买入需要 {unit} {need}，账本当时只有 {have}。可能缺少更早的银行转证券或卖出记录；如确为融资买入，可对这一行选择“允许融资”。':
        'Not enough cash: this buy needs {unit} {need}, and the ledger had only {have} then. An earlier transfer '
        'from the bank or a sale may be missing. If it was bought on margin, choose “Allow margin” for this row.',
    '卖出 {quantity} 股，但账本当时只持有 {held} 股。请核对数量；如果数量没错，请先在账本里补录期初持仓或更早的买入。':
        '{quantity} shares sold, but the ledger held only {held} then. Check the quantity. If it is right, first '
        'add the opening holding or the earlier buy to the ledger.',
    '送转股需要已有持仓，但账本当时没有这只证券。这一行无法在这里修改：请先在账本里补录这只证券的持仓或买入。':
        'Bonus shares need an existing holding, but the ledger did not have this security then. This row cannot '
        'be changed here: first add the holding or the buy of this security to the ledger.',
    '账户还没有期初余额。这一行无法在这里修改：请先建立期初。':
        'The account has no opening balance yet. This row cannot be changed here: set the opening balance first.',
    '送转股比例 = ({held} + {added}) / {held} = {ratio}': 'Bonus share ratio = ({held} + {added}) / {held} = {ratio}',
    '也可能是期初现金、更早的记录或手工录入的金额与券商不一致':
        'The opening cash, earlier entries or amounts entered by hand may also differ from the broker',
    '现金不足：这笔买入需要 {unit} {need}。可能缺少更早的银行转证券或卖出记录；如确为融资买入，可对这一行选择“允许融资”。':
        'Not enough cash: this buy needs {unit} {need}. An earlier transfer from the bank or a sale may be '
        'missing. If it was bought on margin, choose “Allow margin” for this row.',
    '卖出 {quantity} 股，但账本当时持仓不足。请核对数量；如果数量没错，请先在账本里补录期初持仓或更早的买入。':
        '{quantity} shares sold, but the ledger did not hold enough then. Check the quantity. If it is right, '
        'first add the opening holding or the earlier buy to the ledger.',
    '送转股：账本当时没有这只证券的持仓，无法计算比例。请核对。':
        'Bonus shares: the ledger did not hold this security then, so the ratio cannot be worked out. Check it.',
    '送转股：账本持有 {held} + 到账 {added} = {total}，但文件的股份余额是 {balance}。请核对到账数量。':
        'Bonus shares: {held} held in the ledger + {added} received = {total}, but the share balance in the file '
        'is {balance}. Check the shares received.',
    '送转股比例 {total}/{held} 不能用有限小数精确表示，账本按比例记送转股，会产生零碎股数。这一行无法在这里修改：请把它设为跳过，再在账本里手工调整这只证券的持仓。':
        'The bonus share ratio {total}/{held} is not an exact decimal. The ledger records bonus shares by their '
        'ratio, which would leave fractions of a share. This row cannot be changed here: set it to skip, then '
        'adjust the holding of this security in the ledger by hand.',
    '与账本里较晚的记录冲突。这一行无法在这里修改：请核对账本里日期更晚的记录':
        'Conflicts with a later entry in the ledger. This row cannot be changed here: check the entries with '
        'later dates in the ledger.',
    '文件没有资金余额或股份余额列，无法对账。':
        'The file has no column for the cash balance or the share balance, so there is nothing to reconcile with.',
    '账户还没有期初余额，或账本无法计算导入后的余额，暂时无法对账。':
        'The account has no opening balance yet, or the ledger cannot work out the balance after the import, so '
        'it cannot be reconciled for now.',
    '{status} {count} 行没有入账，资金变动合计 {money}':
        '{status}: {count} {count:row|rows} not booked, with cash changes of {money} in total',
    '账本里还有 {count} 笔日期晚于 {last_date} 的记录，文件余额不包含它们':
        'The ledger has {count} {count:entry|entries} dated after {last_date}, which the balances in the file do '
        'not include',
    '早于账户期初（{start}）：期初余额应已包含这一笔。':
        'Before the opening date of the account ({start}): the opening balance should already include it.',
    '与账户期初同一天（{start}）：如果期初余额已经包含这一笔，请取消勾选。':
        'On the opening date of the account ({start}): untick it if the opening balance already includes it.',
    '账本里已有日期在这一行之后的记录，导入无法确定送转股前的持股数量，也就算不出送转比例。这一行无法在这里修改：请把它设为跳过，再在账本里按比例记录这次送转股。':
        'The ledger already has entries dated after this row, so the import cannot tell how many shares were held '
        'before the bonus issue and cannot work out its ratio. This row cannot be changed here: set it to skip, '
        'then record this bonus issue in the ledger by its ratio.',
    '（账本里有日期更晚的记录，请核对）': '(The ledger has entries with later dates. Check them.)',
    '导入后 {currency} 现金 {ledger}，券商资金余额 {file}，{label}':
        '{currency} cash after the import {ledger}, cash balance at the broker {file}: {label}',
    '差额正好等于这些未入账行的资金变动合计': 'The difference is exactly the total cash change of these rows that are not booked',
    '与账本里较晚的记录交错，无法逐行校验。这一行无法在这里修改：请缩小导入的日期范围后重新导入。':
        'The rows overlap with later entries in the ledger, so they cannot be checked one by one. This row cannot '
        'be changed here: import again with a shorter range of dates.',
    '代码未确定，未核对': 'Code not settled, not compared',
    '股份余额 {agreed}/{count} 一致': 'Share balances: {agreed} of {count} match',
    '{ticker} 有 {count} 行没有入账（第 {rows} 行）':
        '{ticker}: {count} {count:row|rows} not booked ({count:row|rows} {rows})',
    '差 {unit} {amount}': 'Differs by {unit} {amount}',
    '未核对：还有 {count} 行没有入账': 'Not compared: {count} {count:row is|rows are} not booked',
    '差 {quantity} 股': 'Differs by {quantity} {quantity:share|shares}',
    # core/importers/session.py
    '导入记录不存在或已过期。请重新上传文件。': 'This import does not exist or has expired. Upload the file again.',
    '账本或导入内容在准备这批记录时发生了变化。请刷新预览后重试。':
        'The ledger or the import changed while this batch was being prepared. Refresh the preview and try again.',
    '交割单 / 对账单': 'Settlement or account statement',
    '工作簿里有 {count} 个工作表看起来都是数据（{quoted}），现在显示的是“{sheet}”。请选择要导入的工作表。':
        '{count} {count:sheet|sheets} of the workbook look like data ({quoted}); “{sheet}” is shown now. Choose '
        'the sheet to import.',
    '账本拒绝了这批记录：{reason}。': 'The ledger refused this batch: {reason}.',
    '导入的内容（或记住的美股交易所、账户识别）在生成这份入账预览之后修改过，或导入规则已随程序更新，这份入账预览已作废，不能确认。请重新生成入账预览。':
        'The import (or a remembered US exchange or account match) was changed after this preview was made, or '
        'the import rules changed with an update of the app. The preview is no longer valid and cannot be '
        'confirmed. Make a new preview.',
    '这个工作簿只有隐藏的工作表（{quoted}）包含数据，现在显示的是“{sheet}”。请确认要导入的工作表。':
        'Only hidden sheets of this workbook ({quoted}) have data; “{sheet}” is shown now. Confirm the sheet to '
        'import.',
    '现金不足：有买入超过了账本当时的现金。请检查需处理的行。':
        'Not enough cash: a buy exceeds the cash the ledger had then. Check the rows that need review.',
    '有卖出超过了账本当时的持仓。请检查需处理的行。': 'A sale exceeds what the ledger held then. Check the rows that need review.',
    '账户还没有期初余额。': 'The account has no opening balance yet.',
    '账户已经有期初余额。': 'The account already has an opening balance.',
    '期初中同一代码出现了两次。': 'The same code appears twice in the opening balance.',
    '第 {number}/{total} 批': 'Batch {number} of {total}',
    '这份入账预览来自的导入记录已删除或已过期（上传 30 天后删除），入账预览已作废，不能确认。请重新上传文件，再生成入账预览。':
        'The import behind this preview was deleted or has expired (imports are deleted 30 days after the '
        'upload). The preview is no longer valid and cannot be confirmed. Upload the file again and make a new '
        'preview.',
    '文件类型只能是 transactions、holdings、template 或 auto。':
        'The type of file can only be transactions, holdings, template or auto.',
    '账户“{account}”还没有期初余额。请先建立期初（可以导入这个账户的持仓文件），再导入交割单。':
        'The account “{account}” has no opening balance yet. Set it first (you can import a holdings file of this '
        'account), then import the settlement statement.',
    '逆回购按“借出 + 购回”配对后，只把净收益记为利息；跨文件的配对需要手工处理。':
        'Reverse repos are paired (lent and returned), and only the net gain is booked as interest. Pairs that '
        'are split over two files must be handled by hand.',
    '“{name}”': '“{name}”',
    '这个账户已经有期初余额：持仓文件只用于对账，不会生成交易。差异请用“记一笔”逐笔补录。':
        'This account already has an opening balance: the holdings file is only used to compare and creates no '
        'trades. Enter the differences one by one with “Record an entry”.',
    '还有 {count} 行需处理：请选择代码、填写成本价，或把它们排除。':
        '{count} {count:row needs|rows need} review: choose the code, enter the cost price, or leave '
        '{count:it|them} out.',
    '请填写期初日期、各币种现金和累计净投入（持仓文件里没有这些数字）。':
        'Enter the opening date, the cash in each currency and the contributed capital (the holdings file does '
        'not have these figures).',
    '之前保存的期初信息无法使用：{problem}（保存的是 {stored}）请重新填写期初信息。':
        'The opening details saved earlier cannot be used: {problem} (saved: {stored}). Enter the opening details '
        'again.',
    '期初信息必须是一个对象。': 'The opening details must be an object.',
    '累计净投入': 'Contributed capital',
    '基金市值': 'Fund value',
    '没有需要入账的新记录：全部已导入、未勾选或需处理。':
        'There is nothing new to book: every row is already imported, not ticked or needs review.',
    '期初没有持仓也没有现金。': 'The opening balance has neither holdings nor cash.',
    '预览有 {count} 条记录，账本收下的只有 {taken} 条，两者不一致。没有生成入账预览；请刷新预览后重试，或检查是否有重复的行。':
        'The preview has {count} {count:entry|entries}, but the ledger took only {taken}. No preview for booking '
        'was made. Refresh the preview and try again, or look for duplicate rows.',
    '这条导入记录刚刚被另一个请求修改了，没有删除。请刷新后重试。':
        'Another request has just changed this import, so it was not deleted. Refresh and try again.',
    '请选择账户（账户名不能为空，最多 240 个字符）。': 'Choose an account (its name cannot be empty and has at most 240 characters).',
    '没有这个工作表。可以选择：{sheets}': 'There is no such sheet. You can choose: {sheets}',
    '没有这个工作表。可以选择：（只有一个表格）': 'There is no such sheet: the file has only one table',
    '逆回购 {count} 行合并为利息 {money}': '{count} reverse repo {count:row|rows} combined into interest of {money}',
    '期初现金只能包含 CNY、HKD、USD。': 'The opening cash can only have CNY, HKD and USD.',
    '文件类型只能是交割单 / 对账单、持仓或导入模板。':
        'The type of file can only be settlement or account statement, holdings or import template.',
    '短代码只能按港股或 A 股读取，或不指定。': 'Short codes can only be read as Hong Kong stocks or A-shares, or left open.',
    '与已入账记录冲突：{exc}': 'Conflicts with a booked entry: {exc}',
    '期初日期的格式应为 2026-11-14。': 'The opening date must have the form 2026-11-14.',
    '{unit} 期初现金必须是数字字符串。': 'The opening cash in {unit} must be a number written as text.',
    '没有第 {row} 行。': 'There is no row {row}.',
    '这条导入记录刚刚被另一个请求修改了，本次修改没有保存。请刷新后重试。':
        'Another request has just changed this import, so your change was not saved. Refresh and try again.',
    # core/importers/sniff.py
    '服务器缺少 {library}，无法读取 {kind} 文件。请在券商软件里另存为 CSV 或文本后再导入。':
        'The server does not have {library} and cannot read {kind} files. Save the file as CSV or text in the '
        'software of your broker, then import it.',
    '没有找到表头：前 60 行里没有一行包含至少 3 个可识别的列名（例如 成交日期、证券代码、成交数量）。请确认这是交割单、对账单或持仓导出文件。':
        'No header row was found: none of the first 60 rows has at least 3 column names the app knows (such as '
        'the Chinese names for trade date, security code and traded quantity). Check that this is a settlement '
        'statement, account statement or holdings file.',
    '无法打开这个 .xlsx 文件：它可能已损坏、加密，或不是表格。':
        'This .xlsx file cannot be opened: it may be damaged, encrypted or not a spreadsheet.',
    'Excel 工作簿 (.xlsx)': 'Excel workbook (.xlsx)',
    'Excel 97-2003 工作簿 (.xls)': 'Excel 97-2003 workbook (.xls)',
    '网页表格（{encoding}）': 'Web page table ({encoding})',
    '{encoding} 制表符分隔文本': 'Tab-separated text ({encoding})',
    '{encoding} 逗号分隔文本': 'Comma-separated text ({encoding})',
    '{encoding} 分号分隔文本': 'Semicolon-separated text ({encoding})',
    '{encoding} 竖线分隔文本': 'Pipe-separated text ({encoding})',
    '{encoding} 空格分隔文本': 'Space-separated text ({encoding})',
    '{label}（扩展名是 {extension}）': '{label}, file extension {extension}',
    '表格 {number}': 'Table {number}',
    '这个 .xlsx 文件解压后过大（或压缩比异常），无法安全读取。请在 Excel 中另存为 CSV，或缩短导出的日期范围后再试。':
        'This .xlsx file is too large when unpacked (or its compression ratio is unusual), so it cannot be read '
        'safely. Save it as CSV in Excel, or export a shorter range of dates, and try again.',
    '这不是可识别的表格文件（含有二进制内容）。': 'This is not a table file the app can read (it has binary content).',
    '网页文件里没有表格。': 'The web page file has no table.',
    '这个 .xlsx 文件包含 {count} 个内部文件，不像券商导出的表格。请在 Excel 中另存为 CSV 后再导入。':
        'This .xlsx file has {count} internal files, which is unlike a table exported by a broker. Save it as CSV '
        'in Excel, then import it.',
    '无法安全读取这个 .xlsx 文件的工作表。请在 Excel 中另存为 CSV 后再导入。':
        'The sheets of this .xlsx file cannot be read safely. Save it as CSV in Excel, then import it.',
    '文件是空的。': 'The file is empty.',
    '无法识别文件编码：既不是 UTF-8，也不是 GBK/GB18030。':
        'The text encoding of the file is not known: it is neither UTF-8 nor GBK/GB18030.',
    '文本文件的格式无法解析（引号或字段过长）。': 'The text file cannot be read (a quoted text or a field is too long).',
    '网页格式的表格无法解析。': 'The table in web page format cannot be read.',
    '这个 .xlsx 文件使用了 Excel 不会使用的压缩方式，无法安全读取。请在 Excel 中重新保存或另存为 CSV 后再导入。':
        'This .xlsx file uses a kind of compression that Excel does not use, so it cannot be read safely. Save it '
        'again in Excel, or save it as CSV, then import it.',
    '读取 .xlsx 文件时出错：文件可能已损坏。': 'The .xlsx file could not be read to the end: it may be damaged.',
    '无法打开这个 .xls 文件：它可能已损坏，或不是 Excel 表格。':
        'This .xls file cannot be opened: it may be damaged or not an Excel spreadsheet.',
    '读取 .xls 文件时出错：文件可能已损坏。': 'The .xls file could not be read to the end: it may be damaged.',
    '文件以 UTF-16 标记开头，但内容无法解码。': 'The file starts with a UTF-16 mark, but its content cannot be decoded.',
    '这个 .xls 文件已加密，请先在 Excel 中取消密码。': 'This .xls file is encrypted. Remove its password in Excel first.',
    '表格超过 {max_rows} 行。请分段导出（例如按月）后分别导入。':
        'The table has more than {max_rows} rows. Export it in parts (for example by month) and import them one '
        'by one.',
    '这是 XML 格式的表格，暂不支持。请在 Excel 中另存为 .xlsx 或 CSV 后再导入。':
        'This table is in XML format, which is not supported yet. Save it as .xlsx or CSV in Excel, then import '
        'it.',
    # core/importers/transactions.py
    '这一行无法在这里修改（导入模板的行只能填写费用或设为跳过）。':
        'This row cannot be changed here (in rows of the import template only the fee can be entered, or the row '
        'set to skip).',
    '这一行是冲正 / 撤销记录（“{action}”），用来更正之前的一笔，不能当作普通买卖或资金变动入账。如果被更正的那一笔已经入账，请在账本里冲销它；如果它也在这个文件里，请把两行都设为跳过。':
        'This row is a reversal or cancellation (“{action}”) that corrects an earlier one, so it cannot be booked '
        'as an ordinary trade or cash movement. If the corrected one is booked, reverse it in the ledger. If it '
        'is in this file too, set both rows to skip.',
    '这一行的数字无法计算（数值过大、过小或小数位数过多）。请核对文件，或填写数量、价格和金额。':
        'The figures of this row cannot be calculated (too large, too small or too many decimal places). Check '
        'the file, or enter the quantity, price and amount.',
    '新': 'New',
    '已导入': 'Already imported',
    '与已入账记录不同': 'Differs from the booked entry',
    '可能重复': 'Possible duplicate',
    '需处理': 'Needs review',
    '跳过': 'Skipped',
    '不支持': 'Not supported',
    '已合并': 'Combined',
    '分红': 'Dividend',
    '红利税': 'Dividend tax',
    '银行转证券': 'Bank to broker',
    '证券转银行': 'Broker to bank',
    '利息': 'Interest',
    '送转股': 'Bonus shares',
    '新股入账': 'New shares',
    '中签缴款': 'New share payment',
    '配股': 'Rights issue',
    '基金/ETF 申赎': 'Fund order',
    '融资融券': 'Margin trading',
    '债转股': 'Bond conversion',
    '冲正 / 撤销': 'Reversal',
    '未知业务': 'Unknown transaction',
    '合计行': 'Total row',
    '模板行': 'Template row',
    '新股入账：请选择正式代码，按发行价记为买入并填写费用（通常为 0，需要手工填写）。如果中签缴款那一行已经记为买入，请把这一行设为跳过。':
        'New shares: choose the official code, record it as a buy at the issue price and enter the fee (usually '
        '0, but it must be entered by hand). If the row with the payment is already recorded as the buy, set this '
        'row to skip.',
    '中签缴款：资金已扣除，股份在“新股入账”那一行到账。建议在新股入账行记为买入，这一行设为跳过。':
        'New share payment: the cash has left, and the shares arrive in the row “New shares”. It is best to '
        'record that row as the buy and set this one to skip.',
    '配股：请核对配股价和数量，选择正式代码后记为买入。':
        'Rights issue: check the price and quantity, choose the official code, then record it as a buy.',
    'ETF / 基金申购赎回：账本按买卖或基金合计记账，需要手工选择类型并核对金额。':
        'ETF or fund subscription or redemption: the ledger records these as buys and sells or in the fund total. '
        'Choose the type by hand and check the amount.',
    '融资融券业务：请逐笔核对后手工处理（融资买入可记为买入并选择允许融资）。':
        'Margin trading: check each one and handle it by hand (a buy on margin can be recorded as a buy with '
        '“Allow margin”).',
    '债转股：请手工处理（卖出债券、买入股票）。': 'Bond conversion: handle it by hand (sell the bond, buy the stock).',
    '是否入账': 'Whether to book',
    '之前保存的修改无法使用：{problems}。请重新填写这几项，或撤销这一行的修改。':
        'The changes saved earlier cannot be used: {problems} Enter these again, or undo the changes to this row.',
    '文件里没有费用列，也无法用发生金额和成交金额推算费用。请填写费用（确实没有费用请填 0）。':
        'The file has no fee column, and the fee cannot be worked out from the cash amount and the trade amount. '
        'Enter the fee (0 if there really is none).',
    '文件的成交价格 {price} 是四舍五入后的价格，': 'The trade price {price} in the file is rounded.',
    '文件没有成交价格，': 'The file has no trade price.',
    '缺少成交价格和成交金额。': 'The trade price and the trade amount are missing.',
    '数字的小数位数超出了账本能记录的范围': 'a figure has more decimal places than the ledger can record',
    '数字超出了账本能记录的范围': 'a figure is larger than the ledger can record',
    '缺少数字': 'a figure is missing',
    '数字无法读取': 'a figure cannot be read',
    '数字的正负号不对': 'a figure has the wrong sign',
    '日期无效': 'the date is not valid',
    '币种只能是人民币、港币或美元': 'the currency can only be CNY, HKD or USD',
    '证券代码无效': 'the code of the security is not valid',
    '有一项文字为空或超过 240 个字': 'a text is empty or longer than 240 characters',
    '账本不支持这种记录': 'the ledger does not support this kind of entry',
    '这条记录太长': 'the entry is too long',
    '成交币种与证券所在的市场不符': 'the currency of the trade does not fit the market of the security',
    '现金不足': 'there is not enough cash',
    '卖出超过了持仓': 'more is sold than held',
    '送转股需要已有持仓': 'bonus shares need an existing holding',
    '账户还没有期初余额': 'the account has no opening balance yet',
    '账户已经有期初余额': 'the account already has an opening balance',
    '期初中同一代码出现了两次': 'the same code appears twice in the opening balance',
    '换汇需要两种不同的币种': 'a currency exchange needs two different currencies',
    '基金合计只能用人民币': 'the fund total can only be in CNY',
    '人民币现金不足，无法申购': 'there is not enough CNY cash for the subscription',
    '赎回金额超过了账本记录的基金市值': 'the redemption is larger than the fund value in the ledger',
    '转账需要另一个已有的账户': 'a transfer needs another existing account',
    '冲销的目标记录无效': 'the entry to reverse is not valid',
    '账本拒绝了这条记录': 'the ledger refused this entry',
    '“{action}”的成交数量是负数（{quantity}）：买入的股份应当增加，这一行可能是冲正或撤销。请核对；确认是买入时请填写正数数量。':
        'The traded quantity of “{action}” is negative ({quantity}): a buy should add shares, so this row may be '
        'a reversal or cancellation. Check it. If it is a buy, enter a positive quantity.',
    '发生金额 {money} 的方向与“{action}”相反（买入是资金减少，卖出是资金增加），这一行可能是冲正或撤销。请核对。':
        'The cash amount {money} goes the wrong way for “{action}” (a buy lowers cash, a sale raises it), so this '
        'row may be a reversal or cancellation. Check it.',
    '{what} {lots} 手 × {lot} = {shares} 股': '{what}: {lots} {lots:lot|lots} × {lot} = {shares} shares',
    '港股通的费用列标明的币种无法使用（{where}）：只能是人民币或港币。请填写这一笔的人民币费用。':
        'The currency given for the fee of this Stock Connect trade cannot be used ({where}): only CNY or HKD '
        'can. Enter the fee of this trade in CNY.',
    '港股通：人民币清算 ¥{settled}；费用 ¥{fee} 按汇率 {rate} 折合 HK${fee_hkd}，拆成换汇和港币成交两笔':
        'Stock Connect: settled in CNY with ¥{settled}; the fee of ¥{fee} is HK${fee_hkd} at the rate {rate}. '
        'Booked as two entries, a currency exchange and a trade in HKD',
    '逆回购这一行缺少发生金额，无法计算利息。': 'This reverse repo row has no cash amount, so the interest cannot be worked out.',
    '逆回购以人民币结算，但这一行的币种是 {other}。请核对币种。':
        'Reverse repos settle in CNY, but the currency of this row is {other}. Check the currency.',
    '逆回购借出，与第 {row} 行的购回合并为利息 {money}':
        'Reverse repo lent, combined with its return in row {row} into interest of {money}',
    '逆回购：第 {row} 行借出 {lent}，本行购回 {returned}，净收益 {net} 记为利息':
        'Reverse repo: {lent} lent in row {row}, {returned} returned in this row, net gain {net} booked as '
        'interest',
    '{ticker} 以 {market} 交易，但这一行的币种是 {unit}。请修改文件后重新导入。':
        '{ticker} trades in {market}, but the currency of this row is {unit}. Correct the file and import it '
        'again.',
    '{ticker} 是 A 股，分红和费用以人民币结算，但这一行的币种是 {unit}。请修改文件后重新导入。':
        '{ticker} is an A-share, and its dividends and fees settle in CNY, but the currency of this row is '
        '{unit}. Correct the file and import it again.',
    '模板行缺少币种：金额的币种不能默认为人民币。请修改文件后重新导入。':
        'The template row has no currency: an amount is not taken as CNY by default. Correct the file and import '
        'it again.',
    '第 {row} 行：{what}必须是数字字符串，例如 "5.00"。':
        'Row {row}: {what} must be a number written as text, for example “5.00”.',
    '第 {row} 行：{what}不能超过 {limit}。': 'Row {row}: {what} cannot be more than {limit}.',
    '第 {row} 行：修改必须是一个对象。': 'Row {row}: the change must be an object.',
    '指定交易': 'Designated trading (no cash or shares move)',
    '撤单 / 废单': 'Canceled or rejected order',
    '申购配号': 'Allotment numbers of a subscription',
    '转托管': 'Transfer between custodians',
    '资金冻结 / 解冻': 'Cash frozen or released',
    '中签通知': 'Notice of allotted new shares',
    '费用列“{columns}”出现了不止一次，可能重复计算': 'The fee column “{columns}” appears more than once and may be counted twice',
    '交易规费 {total} 不等于经手费和证管费之和 {parts}':
        'The transaction levies {total} are not the sum of the exchange fee and the regulator fee {parts}',
    '“手续费”和“佣金”同时出现，可能是同一笔费用的合计与明细':
        'The file has both a service fee and a commission, which may be the total and a part of the same fee',
    '费用列是负数（{negative}），无法判断是费用还是返还，文件里也没有发生金额可以核对。请填写这一笔的费用。':
        'The fee column is negative ({negative}). It is not clear whether that is a fee or a refund, and the file '
        'has no cash amount to check it with. Enter the fee of this trade.',
    '费用按 |发生金额| − 成交金额 推算': 'Fee worked out as |cash amount| − trade amount',
    '这一行的费用列都是空的，也无法用发生金额推算。请填写费用（确实没有费用请填 0）。':
        'The fee columns of this row are all empty, and the fee cannot be worked out from the cash amount. Enter '
        'the fee (0 if there really is none).',
    '成交金额 {money} ÷ 数量 {quantity} 除不尽，账本无法用一个价格精确记出这笔成交金额。请填写价格（现金将按 数量 × 价格 记）。':
        'The trade amount {money} ÷ quantity {quantity} does not come out even, so no single price in the ledger '
        'gives exactly this trade amount. Enter the price (the cash will be booked as quantity × price).',
    '{ticker} 是 B 股，以 {currency} 交易；账本按人民币记录沪深标的，暂不支持记入 B 股':
        '{ticker} is a B share traded in {currency}; the ledger records Shanghai and Shenzhen stocks in CNY and '
        'cannot book B shares yet',
    '买卖缺少费用：账本会把没有费用的买卖记为费用 0。请填写费用（确实没有费用请填 0）。':
        'The fee of this trade is missing: the ledger would record a trade without a fee as fee 0. Enter the fee '
        '(0 if there really is none).',
    '缺少成交数量。': 'The traded quantity is missing.',
    '成交数量 {quantity} 超出可处理的范围。': 'The traded quantity {quantity} is out of range.',
    '成交数量 {quantity} 不是整数：{ticker} 以整股（张、份）成交，这个数字可能读错了（单位或小数点）。请核对。':
        'The traded quantity {quantity} is not a whole number: {ticker} trades in whole units, so the figure may '
        'have been read wrongly (unit or decimal point). Check it.',
    '成交价格是负数（{price}）：价格不可能为负，这一行可能是冲正或对错了列。请核对，确认后填写价格。':
        'The trade price is negative ({price}), which a price cannot be: this row may be a reversal, or a column '
        'is mapped wrongly. Check it, then enter the price.',
    '成交价格 {price} 超出可处理的范围（数量的单位可能不对）。':
        'The trade price {price} is out of range (the unit of the quantity may be wrong).',
    '港股成交，但无法确定结算币种：如是港股通（人民币结算），请确认文件包含币种或“港股通”字样；如是港币账户，请在币种列标明港币。':
        'A Hong Kong trade whose settlement currency is not known. If it is a Stock Connect trade (settled in '
        'CNY), make sure the file has the currency or the Chinese words for Stock Connect. If the account is in '
        'HKD, put HKD in the currency column.',
    '{ticker} 以 {currency} 交易，但成交价格或成交金额标明的币种是 {trade_side}。如果代码选错了，请重新选择代码；否则这一行无法在这里修改，请核对文件，或把它设为跳过。':
        '{ticker} trades in {currency}, but the trade price or trade amount is marked as {trade_side}. If the '
        'code is wrong, choose it again. Otherwise this row cannot be changed here: check the file, or set it to '
        'skip.',
    '港股通以人民币结算，但这一行的币种是 {stated}。请核对。':
        'Stock Connect settles in CNY, but the currency of this row is {stated}. Check it.',
    '{ticker} 以 {currency} 交易，但这一行的币种是 {stated}。请核对代码，或填写这一行的币种。':
        '{ticker} trades in {currency}, but the currency of this row is {stated}. Check the code, or enter the '
        'currency of this row.',
    '{what}的单位是“手”，但无法确定 {ticker} 每手多少股 / 张（只有 A 股股票和 ETF 确定是 100；债券、基金、港股、美股各不相同）。请填写以股或张为单位的数量。':
        '{what} is given in lots, but the lot size of {ticker} is not known (only A-share stocks and ETFs are '
        'certain to have 100; bonds, funds, Hong Kong and US stocks differ). Enter the quantity in single units.',
    '港股通成交缺少人民币清算金额（发生金额），无法换算。请在列对应里选择发生金额列。':
        'This Stock Connect trade has no settlement amount in CNY (cash amount), so it cannot be converted. '
        'Choose the cash amount column in “Column mapping”.',
    '换算出的港币兑人民币汇率是 {rate}，不在合理范围内。请核对发生金额是否为人民币清算金额：填写人民币清算金额，或在币种里选择它实际的币种。':
        'The HKD to CNY rate works out as {rate}, which is not plausible. Check whether the cash amount is the '
        'settlement amount in CNY: enter the settlement amount in CNY, or choose its actual currency under '
        '“Currency”.',
    '{category}这一行有费用 {money}：无法判断发生金额是否已扣除它。请核对后填写实际到账的金额，或设为跳过。':
        '{category}: this row has a fee of {money}, and it is not clear whether the cash amount already has it '
        'deducted. Check it and enter the amount actually received, or set the row to skip.',
    '{category} {gross} − 扣除 {withheld} = 到账 {net}：按到账金额记':
        '{category} {gross} − {withheld} deducted = {net} received: booked as the amount received',
    '成交金额 {turnover} 与发生金额 {cash} 不一致，无法确定{category}的金额。请核对后填写金额。':
        '{category}: the trade amount {turnover} and the cash amount {cash} differ, so the amount is not certain. '
        'Check it and enter the amount.',
    '分红金额取自成交金额列': 'The dividend is taken from the trade amount column',
    '缺少发生金额。': 'The cash amount is missing.',
    '金额 {money} 的正负与业务“{action}”的方向不一致。请核对。':
        'The sign of the amount {money} does not fit the transaction “{action}”. Check it.',
    '这个文件里有以 {others} 标明的金额，这一行没有标明币种，不能当作人民币。请核对币种。':
        'This file has amounts marked as {others}, and this row has no currency, so it cannot be taken as CNY. '
        'Check the currency.',
    '{ticker} 是 A 股，{category}以人民币结算，但这一行的币种是 {unit}。请核对币种。':
        '{category}: {ticker} is an A-share and settles in CNY, but the currency of this row is {unit}. Check the '
        'currency.',
    '汇率是 {rate}，不是正数：文件里的汇率无法使用。请核对，或填写汇率。':
        'The exchange rate is {rate}, not a positive number: the rate in the file cannot be used. Check it, or '
        'enter the exchange rate.',
    '没有业务类型，按金额正负判断为{category}': 'No transaction type; judged by the sign of the amount: {category}',
    '逆回购“{action}”没有写明是借出还是购回，修改后的金额无法确定方向。请在类型里选择，或修改原文件。':
        'The reverse repo “{action}” does not say whether money was lent or returned, so the direction of the '
        'changed amount is not known. Choose it under “Type”, or correct the original file.',
    '“{action}”是逆回购借出，但发生金额 {money} 的方向相反（借出是资金减少，购回是资金增加）。这一行不参与配对，请核对金额。':
        '“{action}” is a reverse repo being lent, but the cash amount {money} goes the wrong way (lending lowers '
        'cash, the return raises it). This row is not paired. Check the amount.',
    '“{action}”是逆回购购回，但发生金额 {money} 的方向相反（借出是资金减少，购回是资金增加）。这一行不参与配对，请核对金额。':
        '“{action}” is the return of a reverse repo, but the cash amount {money} goes the wrong way (lending '
        'lowers cash, the return raises it). This row is not paired. Check the amount.',
    '逆回购净收益不是正数（{money}），请核对两行的发生金额。':
        'The net gain of the reverse repo is not positive ({money}). Check the cash amounts of both rows.',
    '与第 {row} 行配对的逆回购净收益不是正数，请核对两行的发生金额。':
        'The net gain of the reverse repo paired with row {row} is not positive. Check the cash amounts of both '
        'rows.',
    '代码 {ticker} 无效（{problem}）。请修改文件后重新导入。':
        'The code {ticker} is not valid ({problem}). Correct the file and import it again.',
    '{name}“{cell}”标明的币种是 {stated}，但这一行的{column}是 {expected}。请修改文件后重新导入。':
        '{name} “{cell}” is marked as {stated}, but {column} in this row is {expected}. Correct the file and '
        'import it again.',
    '第 {row} 行：{what} {problem}': 'Row {row}: {what}: {problem}',
    '第 {row} 行：{what}必须不小于 0。': 'Row {row}: {what} must be 0 or more.',
    '第 {row} 行：{what}必须大于 0。': 'Row {row}: {what} must be greater than 0.',
    '持仓文件': 'holdings file',
    '导入模板': 'import template',
    '第 {row} 行：{what}的行不能修改{field}（只能修改{fields}）。':
        'Row {row}: {field} cannot be changed in the rows of a {what} (only these can: {fields}).',
    '第 {row} 行：保存的修改格式不对': 'Row {row}: the saved change has the wrong form.',
    '{header}：{problem}': '{header}: {problem}',
    '{header} {amount}': '{header} {amount}',
    '币种不一致：{evidence}': 'The currencies do not agree: {evidence}',
    '。请核对币种。': '. Check the currency.',
    '新股申购（未扣款）': 'Subscription for new shares (no cash taken)',
    '手续费列（已含其他费用）': 'service fee column (other fees included)',
    '费用列合计 {total} 与按发生金额推算的 {derived} 不一致。请核对费用列，或直接填写这一笔的费用。':
        'The total of the fee columns, {total}, differs from the fee worked out from the cash amount, {derived}. '
        'Check the fee columns, or enter the fee of this trade yourself.',
    '{uncertain}；文件里没有发生金额可以核对。请填写这一笔的费用，或在列对应里只保留不重复的费用列。':
        '{uncertain}, and the file has no cash amount to check it with. Enter the fee of this trade, or keep only '
        'fee columns that do not overlap in “Column mapping”.',
    '按发生金额推算的费用是负数（{money}），请核对金额列或填写费用。':
        'The fee worked out from the cash amount is negative ({money}). Check the amount columns, or enter the '
        'fee.',
    '按发生金额推算的费用 {money} 过高，可能对错了金额列。请核对或填写费用。':
        'The fee worked out from the cash amount, {money}, is too high: an amount column may be mapped wrongly. '
        'Check it, or enter the fee.',
    '成交均价按 成交金额 ÷ 数量 = {price} 记，使现金与券商一致':
        'The price is booked as trade amount ÷ quantity = {price}, so that the cash matches the broker',
    '成交金额 ÷ 数量 除不尽：成交均价记为 {places} 位小数，使 数量 × 价格 恰好等于成交金额 {money}，现金与券商一致到分':
        'Trade amount ÷ quantity does not come out even: the price is booked with {places} decimal places, so '
        'that quantity × price is exactly the trade amount {money} and the cash matches the broker to the cent',
    '数量 × 价格 = {product}，与成交金额 {turnover} 不符（可能是“手”和“股/张”的单位不同，或对错了列）。请核对。':
        'Quantity × price = {product}, which is not the trade amount {turnover} (the quantity may be in lots '
        'instead of single units, or a column is mapped wrongly). Check it.',
    '账本无法接受这一行：{reason}。这一行无法在这里修改：请核对文件，或把它设为跳过。':
        'The ledger cannot accept this row: {reason}. This row cannot be changed here: check the file, or set it '
        'to skip.',
    '缺少成交价格。': 'The trade price is missing.',
    '港股通成交缺少费用列，无法用人民币金额推算费用。请填写人民币费用。':
        'This Stock Connect trade has no fee column, and the fee cannot be worked out from the CNY amount. Enter '
        'the fee in CNY.',
    '{uncertain}，没有结算汇率可以核对。请填写这一笔的人民币费用。':
        '{uncertain}, and there is no settlement rate to check it with. Enter the fee of this trade in CNY.',
    '港股通：成交金额 HK${turnover} × 汇率 {rate} ± 费用 ¥{fee} = ¥{expected}，与清算金额 ¥{settled} 不符。请核对汇率和费用。':
        'Stock Connect: trade amount HK${turnover} × rate {rate} ± fee ¥{fee} = ¥{expected}, which is not the '
        'settlement amount ¥{settled}. Check the exchange rate and the fee.',
    '港股通卖出金额不足以支付费用，请核对费用。': 'The proceeds of this Stock Connect sale do not cover the fee. Check the fee.',
    '币种不一致：成交金额是 {trade_side}，这一行的币种或发生金额是 {stated}。请核对币种。':
        'The currencies do not agree: the trade amount is in {trade_side}, the currency or cash amount of this '
        'row in {stated}. Check the currency.',
    '{ticker} 的{category}没有标明币种。请核对币种。': '{category} of {ticker}: no currency is given. Check the currency.',
    '{unit} 入金 / 出金需要汇率（每 1 {unit} 折合人民币）才能计入累计净投入。':
        'Money put in or taken out in {unit} needs an exchange rate (CNY for 1 {unit}) to count in contributed '
        'capital.',
    '第 {row} 行起是另一个表格（表头的列与第 {header_row} 行不同），不能按这里的列对应读取。这一行无法在这里修改：请把它另存为单独的文件后导入，或设为跳过。':
        'Another table starts at row {row} (its header has other columns than row {header_row}), so it cannot be '
        'read with this column mapping. This row cannot be changed here: save that table as a file of its own and '
        'import it, or set the row to skip.',
    '这一行比表头多出 {count} 列（“{extra}”）：可能是数字里的逗号或分隔符把单元格拆开了，各列的值已经错位。这一行无法在这里修改：请核对文件（数字加引号，或另存为制表符分隔）后重新导入，或设为跳过。':
        'This row has {count} {count:column|columns} more than the header (“{extra}”): a comma in a number or a '
        'separator may have split a cell, and the values are now in the wrong columns. This row cannot be changed '
        'here: check the file (put quotes around numbers, or save it tab-separated) and import it again, or set '
        'the row to skip.',
    '这一行有 {count} 列，表头有 {expected} 列（空格分隔的文本里名称可能含空格）。这一行无法在这里修改：请另存为制表符或 CSV 后重新导入，或设为跳过。':
        'This row has {count} {count:column|columns}, the header has {expected} (in space-separated text a name '
        'may contain a space). This row cannot be changed here: save the file tab-separated or as CSV and import '
        'it again, or set the row to skip.',
    '缺少成交日期。': 'The trade date is missing.',
    '日期 {date} 不在文件标题标明的期间（{start} 至 {end}）内：可能是另一份文件的行，或日期读错了。请核对后填写日期，或设为跳过。':
        'The date {date} is outside the period in the title of the file ({start} to {end}): the row may come from '
        'another file, or the date was read wrongly. Check it and enter the date, or set the row to skip.',
    '缺少业务类型（买入 / 卖出等），也无法从金额正负判断。请选择类型。':
        'The transaction type (buy, sell and so on) is missing and cannot be told from the sign of the amount. '
        'Choose the type.',
    '{name}（{label}）：{problem}': '{name} ({label}): {problem}',
    '第 {row} 行：{field}只能选择是或否。': 'Row {row}: {field} can only be yes or no.',
    '，不计手续费': ', without the service fee',
    '{label}必须不小于 0（这一行是 {value}）。请核对。': '{label} must be 0 or more (it is {value} in this row). Check it.',
    '{label}必须大于 0（这一行是 {value}）。请核对。': '{label} must be greater than 0 (it is {value} in this row). Check it.',
    '成交金额是负数（{turnover}），与“{action}”的方向对不上（卖出的资金应当增加），也没有发生金额能说明它是按资金流向记的符号。请核对，或填写价格。':
        'The trade amount is negative ({turnover}), which does not fit “{action}” (a sale should raise cash), and '
        'no cash amount shows that the sign follows the flow of cash. Check it, or enter the price.',
    '{field}无法读取（{problem}），已忽略': '{field} could not be read ({problem}) and is ignored',
    '股份余额的单位是“手”，无法确定每手股数，未用于对账':
        'The share balance is given in lots of unknown size, so it is not used to reconcile',
    '{label} {amount}': '{label} {amount}',
    '逆回购借出后没有找到到期购回的记录（可能在下一期的文件里）。这笔不入账；请在导入包含购回记录的文件后再核对。':
        'No return was found for this reverse repo (it may be in the file of the next period). It is not booked. '
        'Check it again after you import the file that has the return.',
    '逆回购配对不唯一：第 {rows} 行的借出和购回金额可以有不止一种对应方式，算出的利息不同。请核对后手工记为利息，或跳过。':
        'The reverse repos can be paired in more than one way: the amounts lent and returned in rows {rows} fit '
        'together differently, with different interest. Check them and record the interest by hand, or skip them.',
    '模板行缺少编号（external_id 列）：没有编号就无法识别重复导入。请修改文件后重新导入。':
        'The template row has no number (column external_id): without it, a repeated import cannot be recognized. '
        'Correct the file and import it again.',
    '编号（external_id）“{external_id}” 在文件里出现了 {seen} 次：同一个编号只能对应一条记录。请修改文件后重新导入，或把多余的行设为跳过。':
        'The number (external_id) “{external_id}” appears {seen} {seen:time|times} in the file: one number can '
        'stand for only one entry. Correct the file and import it again, or set the extra rows to skip.',
    '期初和冲销请在账本里用各自的预览记录，不能通过导入。':
        'Record opening balances and reversals in the ledger with their own previews; they cannot be imported.',
    '这一行的账户是“{account}”，与所选账户“{chosen}”不同。请修改文件，或在导入时选择那个账户。':
        'The account of this row is “{account}”, not the chosen account “{chosen}”. Correct the file, or choose '
        'that account when you import.',
    '费用列合计': 'total of the fee columns',
    '佣金（已含规费）': 'commission (levies included)',
    '文件同时有“佣金”和规费列，但没有“净佣金”：无法判断佣金是否已含规费':
        'The file has columns for commission and levies but none for net commission: it is not clear whether the '
        'commission already includes the levies',
    '费用取{description}，与发生金额一致': 'The fee used is {description}, which agrees with the cash amount',
    '费用列（{description}）是 {money}，按 |发生金额| − 成交金额 是 {fee}，相差不到 1 分：费用记 {fee}，使现金与券商一致':
        'The fee columns ({description}) give {money}, and |cash amount| − trade amount gives {fee}, less than '
        '0.01 apart: the fee is booked as {fee}, so that the cash matches the broker',
    '。这一行无法在这里修改：请核对文件后重新导入，或把它设为跳过。':
        '. This row cannot be changed here: check the file and import it again, or set the row to skip.',
    '送转股的到账数量是负数（{quantity}），这一行可能是冲正。请核对。':
        'The bonus shares received are negative ({quantity}), so this row may be a reversal. Check it.',
    '送转股这一行有资金变动（{amounts}）：送股和转增不会有资金变动，这一行可能同时含有分红或费用。请核对，分开记录。':
        'This bonus share row moves cash ({amounts}). Bonus shares never move cash, so the row may also contain a '
        'dividend or a fee. Check it and record them separately.',
    '送转股缺少到账数量。': 'The number of bonus shares received is missing.',
    '送转股的到账数量 {quantity} 不是整数：{ticker} 以整股计（零碎股按现金发放）。请核对。':
        'The bonus shares received, {quantity}, are not a whole number: {ticker} counts in whole shares '
        '(fractions are paid in cash). Check it.',
    '无法识别的业务“{action}”。请选择类型，或设为跳过。':
        'The transaction “{action}” is not known. Choose its type, or set the row to skip.',
    '与这一行代码相同的逆回购借出记录，按金额算出的净收益 {money} 不在合理范围内（相对本金和天数过高或为负），无法确认是同一笔。请核对后手工记为利息，或跳过。':
        'There is a reverse repo lent with the same code, but the net gain of {money} from the two amounts is not '
        'plausible (negative, or too high for the principal and the days), so it is not certain that they belong '
        'together. Check it and record the interest by hand, or skip it.',
    '没有找到对应的逆回购借出记录（可能在上一期的文件里）。请核对后手工记为利息，或跳过。':
        'The row that lent this reverse repo was not found (it may be in the file of the previous period). Check '
        'it and record the interest by hand, or skip it.',
    '$（美元还是港币？）': '$ (USD or HKD?)',
    '空': 'empty',
    '账本无法接受这一行：{reason}。': 'The ledger cannot accept this row: {reason}.',
    '这一项': 'This item',
    '第 {row} 行：代码无效（{problem}）。': 'Row {row}: the code is not valid ({problem}).',
    '第 {row} 行：类型只能是{kinds}。': 'Row {row}: the type can only be one of these: {kinds}.',
    '{where}带“$”符号，无法确定是美元还是港币': 'The $ sign in the {where} can mean USD or HKD',
    '佣金 + 规费': 'commission + levies',
    '佣金 {gross}、净佣金 {net} 对不上': 'The commission {gross} and the net commission {net} do not agree',
    '佣金 {gross}、净佣金 {net}和规费 {levies} 对不上':
        'The commission {gross}, the net commission {net} and the levies {levies} do not agree',
    '只有“净佣金”（不含规费），文件里没有规费列':
        'The file has only the net commission (without levies) and no column for the levies',
    '净佣金 + 规费': 'net commission + levies',
    '规费': 'levies',
    '费用列是负数（{negative}）': 'The fee column is negative ({negative})',
    '{field}：{problem}': '{field}: {problem}',
    '到账数量': 'Shares received',
    '第 {row} 行：币种只能是 CNY、HKD 或 USD。': 'Row {row}: the currency can only be CNY, HKD or USD.',
    '第 {row} 行：不能修改这一项（{field}）。': 'Row {row}: this item cannot be changed ({field}).',
    '第 {row} 行：日期的格式应为 2026-11-12。': 'Row {row}: the date must have the form 2026-11-12.',
    # core/importers/values.py
    '“{cell}”不是有效日期': '“{cell}” is not a valid date',
    '“{shown}”里的逗号无法确定是千位分隔符还是小数点（这个文件两种写法都有，或用分号分隔）':
        'the comma in “{shown}” may separate thousands or be the decimal point (this file has both styles, or is '
        'separated by semicolons)',
    '“{shown}”里的逗号不在千位分隔的位置，可能是小数点，无法确定数值':
        'the comma in “{shown}” is not where one separates thousands and may be the decimal point, so the value '
        'is not certain',
    '“{cell}”的数字中间有空格，无法确定是千位分隔还是两个数字':
        '“{cell}” has a space inside the number: it may separate thousands, or there are two numbers',
    '“{cell}”是缩写或百分比，不是精确金额': '“{cell}” is shortened or a percentage, not an exact amount',
    '“{cell}”是科学计数法，可能已被四舍五入，不是精确数字':
        '“{cell}” is in scientific notation and may have been rounded, so it is not an exact number',
    '“{cell}”不是数字': '“{cell}” is not a number',
    '“{cell}”超出可处理的范围': '“{cell}” is out of range',
    '“{cell}”的小数位数超过 {max_places} 位': '“{cell}” has more than {max_places} decimal places',
    '“{cell}”超出可处理的范围（最大 {limit}）': '“{cell}” is out of range (at most {limit})',
    '“{shown}”只有一个点，而这个文件用逗号作小数点：无法确定点是千位分隔还是小数点':
        '“{shown}” has one point, while this file uses a comma as the decimal point: the point may separate '
        'thousands or be the decimal point',
    '“{cell}”不是有效时间': '“{cell}” is not a valid time',
    '“{shown}”与这个文件的数字格式（逗号是小数点）不符，无法确定数值':
        '“{shown}” does not fit the number format of this file (a comma is the decimal point), so the value is '
        'not certain',
    # core/isolated_call.py
    '数据源繁忙：此前的请求仍未返回，请稍后再试':
        'The source is busy: earlier requests have not come back yet; please try again later',
    '数据源的多次请求一直没有返回，已无法再自动恢复：请重启应用后再试':
        'Several requests to the source never came back, and it cannot recover by itself: please restart the app '
        'and try again',
    # core/lab_compute.py
    '实验参数或数据不满足方法要求（例如样本太短、参数超出范围）':
        'The parameters or the data do not meet what the method needs (for example, too few samples or a '
        'parameter out of range)',
    '实验缺少必要的数据列或参数': 'The experiment lacks a data column or a parameter it needs',
    '实验的数据或参数类型不正确': 'The data or a parameter of the experiment has the wrong type',
    # core/lab_data.py
    '数据需要包含 1–{most} 行': 'The data must have 1–{most} rows',
    '需要 date,symbol,open,high,low,close,volume 列':
        'The columns date,symbol,open,high,low,close,volume are needed',
    '请仅导入标准行情列，避免附带无关个人信息':
        'Import only the standard price columns, so that no unrelated personal information comes along',
    '每份数据最多包含 {most} 只股票': 'A dataset can have at most {most} stocks',
    '股票代码格式无效': 'A stock code is not in a valid form',
    '日期需要使用 YYYY-MM-DD 格式': 'Dates must be written YYYY-MM-DD',
    '存在无效日期': 'There is a date that does not exist',
    '同一股票存在重复日期': 'A stock has the same date twice',
    '行情存在缺失值、非有限数或超出范围的数值': 'Some prices or volumes are missing, not finite or out of range',
    '价格必须为正，成交量不能为负': 'Prices must be above zero, and volume cannot be negative',
    '最高价/最低价与开收盘价格不一致': 'The high or low does not fit the open and close',
    'CSV 最大为 8 MB': 'A CSV can be at most 8 MB',
    '本地尚无行情缓存，请导入 CSV 或下载所选股票行情':
        'There is no local price cache yet; import a CSV or download the prices of these stocks',
    '每只股票的日期必须递增；请先检查原始数据': 'The dates of each stock must go up; check the original data first',
    '行情不能包含布尔值': 'Prices and volumes cannot be true or false',
    '无法读取 UTF-8 CSV，请使用标准行情模板': 'The file cannot be read as a UTF-8 CSV; use the example CSV as a template',
    '{first} 和 {second} 是同一只股票，请只填一个': '{first} and {second} are the same stock; enter only one of them',
    '所选区间缺少 {symbol} 的本地数据': 'There is no local data of {symbol} for the period chosen',
    # core/lab_fetch.py
    '行情下载或原始数据校验失败。请检查股票代码、数据源与所选日期；也可导入 CSV。':
        'The prices could not be downloaded, or the original data did not pass the check. Check the stock codes, '
        'the data source and the dates; you can also import a CSV.',
    # core/lab_models.py
    '至少保留 10% 的时间用于最终测试': 'Keep at least 10% of the time for the final test',
    '自动研究需要选择模型连接': 'Automatic research needs a model connection',
    'API 地址必须是 HTTP(S) 地址，不能包含凭据、查询或片段':
        'The API address must be an HTTP(S) address without credentials, a query or a fragment',
    'API 连接需要填写模型名称': 'An API connection needs the name of the model',
    '官方 CLI 连接使用客户端已有登录；第三方 API 请创建 API 连接':
        'A connection through an official CLI uses the sign-in of that client; for an API of another provider, '
        'create an API connection',
    '股票代码无效或重复': 'A stock code is not valid or appears twice',
    '请选择开始日期早于结束日期且不超过 20 年的数据区间':
        'Choose a period whose start is before its end and that is not longer than 20 years',
    # core/lab_service.py
    '实验计算失败（详细原因已记录在服务端日志）': 'The calculation of the experiment failed (the details are in the server log)',
    '研究计算进程失败，请检查数据和方法参数':
        'The calculation process of the run failed; check the data and the parameters of the method',
    '研究结果超过大小限制': 'The result of the run is larger than allowed',
    '研究达到时长上限，可查看已完成阶段或重试':
        'The run reached its time limit. You can look at the stages that were completed or try again',
    '研究已达到模型调用上限': 'The run reached its limit of model calls',
    '模型正在规划研究': 'The model is planning the research',
    '模型正在评价实验依据': 'The model is judging the evidence of the experiments',
    '合成股票 · 方法学习': 'Synthetic · for learning',
    '导入的股票行情': 'Imported stock prices',
    'Codex 官方客户端': 'Codex official client',
    'Claude Code 官方客户端': 'Claude Code official client',
    '实验的复权声明与所选数据版本不一致':
        'The price adjustment stated for the experiment differs from that of the data version chosen',
    '演示模式只允许使用合成数据进行手动实验': 'Demo mode allows only manual experiments with synthetic data',
    '此数据集没有可刷新的来源，请导入新的数据版本': 'This dataset has no source to refresh it from; import a new data version',
    '数据版本已固定，开始检查研究方案': 'The data version is fixed; checking the research plan',
    '研究方案已保存；后续修改只参考验证集': 'The research plan is saved; later changes look only at the validation set',
    '模型没有提供可执行的实验方案': 'The model gave no experiment that can be run',
    '正在运行实验 {number} / {most}': 'Running experiment {number} of {most}',
    '实验均未通过，已保存失败原因供修订数据或参数':
        'No experiment succeeded; the reasons are saved, so that you can change the data or the parameters',
    '方案已冻结；现在查看最终测试集，不再据此调参':
        'The setup is frozen; now the final test set is looked at, and nothing is tuned by it any more',
    '最终评价已保存': 'The final judgment is saved',
    '使用官方客户端现有登录': 'uses the present sign-in of the official client',
    '使用服务端配置的模型适配器': 'uses the model adapter set up on the server',
    '演示模式不能执行真实数据或模型任务': 'Demo mode cannot run tasks with real data or a model',
    '验证集评审已保存': 'The review on the validation set is saved',
    '模型选择了未注册的方法或更换了已固定的预测目标':
        'The model chose a method that is not registered, or changed the prediction target, which is fixed',
    '自动实验不能更换已选择的数据集': 'An automatic experiment cannot change the dataset chosen',
    '实验 {number} 的结果已保存': 'The result of experiment {number} is saved',
    '实验 {number} 失败：{error}': 'Experiment {number} failed: {error}',
    '没有实验提供有效的验证集误差，无法冻结或评价方案':
        'No experiment gave a valid validation error, so no setup can be frozen or judged',
    '自动实验不能修改已固定的预测期限、切分或成本假设':
        'An automatic experiment cannot change the horizon, the split or the cost assumptions, which are fixed',
    # core/lab_store.py
    '研究已加入队列': 'The run is in the queue',
    '从最近保存的阶段继续研究': 'Continuing the run from the last saved stage',
    '开始研究': 'The run starts',
    '研究完成，结果和方法已保存': 'The run is completed; its result and method are saved',
    '研究已取消': 'The run is cancelled',
    # core/ledger.py
    '{ticker} 是 B 股，以 {currency} 交易；账本按人民币记录沪深标的，暂不支持记入 B 股。':
        '{ticker} is a B share traded in {currency}; the ledger records Shanghai and Shenzhen stocks in CNY and '
        'does not support B shares yet.',
    '这份入账预览已作废（导入的内容在生成它之后修改、删除或过期，或账本已有变化），不能确认。请重新生成入账预览。':
        'This preview is void and cannot be confirmed (what was imported was changed, deleted or lapsed after it '
        'was made, or the ledger has changed). Please make the preview again.',
    '这份入账预览来自旧版本的交割单导入，没有和导入记录绑定，无法核对它是否仍与导入的内容一致，入账预览已作废，不能确认。请重新生成入账预览。':
        'This preview comes from the import of an earlier version and is not tied to an import record, so it '
        'cannot be checked against what was imported. It is void and cannot be confirmed. Please make the preview '
        'again.',
    '账本在生成这份入账预览之后有了变化，这份入账预览已作废，不能确认。请重新生成入账预览。':
        'The ledger has changed since this preview was made, so it is void and cannot be confirmed. Please make '
        'the preview again.',
    '这份入账预览是旧版本的 CSV 导入生成的，升级后已作废，不能确认。请重新导入：在“导入券商文件”里上传这个 CSV 文件，按新的导入规则生成入账预览。':
        'This preview was made by the CSV import of an earlier version. It is void after the upgrade and cannot '
        'be confirmed. Please import again: upload the CSV file on the import page to make a preview by the new '
        'rules.',
    '融资增加：': 'More margin debt: ',
    '账本上次写入中断，需要由应用以可写方式打开一次完成恢复（只读读取不会修复它）；在此之前读不到持仓':
        'The last write to the ledger was interrupted. The app must open it once for writing to recover it '
        '(reading alone does not repair it); until then the holdings cannot be read',
    '账本文件已损坏，无法读取；需要检查或从备份恢复，不能当作空账本':
        'The ledger file is damaged and cannot be read. It must be checked or restored from a backup, and must '
        'not be taken for an empty ledger',
    '账本文件无法打开': 'The ledger file cannot be opened',
    '账本文件无法读取': 'The ledger file cannot be read',
    '旧持仓文件没有记录部分账户的累计净投入（cost_basis）。请填写这些账户历年转入减转出的本金合计（人民币）后再预览；不会按 0 记账。':
        'The earlier holdings file has no contributed capital (cost_basis) for some accounts. Please enter all '
        'money put in less what was taken out, in CNY, for these accounts and preview again; it is not taken as 0.',
    '账本暂时无法读取': 'The ledger cannot be read for now',
    '账本正在写入或读取较慢，超过了本次读取的等待时间':
        'The ledger is being written, or reading it takes longer than this request can wait',
    '账本文件结构损坏（缺少必要的表或版本记录），需要检查或从备份恢复；不能当作空账本':
        'The ledger file is damaged (tables or version records are missing). It must be checked or restored from '
        'a backup, and must not be taken for an empty ledger',
    '这个提案来自本程序现在没有加载的功能，无法核对，不能确认。':
        'This proposal comes from a part of the app that is not loaded now, so it cannot be checked or confirmed.',
    '旧持仓文件 {name} 的格式不对：需要 groups 对象。':
        'The earlier holdings file {name} is not in the right form: it needs a groups object.',
    '暂时无法核对这个提案的来源，不能确认。请稍后重试。':
        'The origin of this proposal cannot be checked for now, so it cannot be confirmed. Please try again later.',
    '来源以 import: 开头的记录只能由交割单导入生成（并与导入记录绑定）。请换一个来源名称。':
        'Entries whose source starts with import: can only come from importing a statement (and are tied to its '
        'record). Please use another source name.',
    '旧持仓文件 {name} 不是有效的 JSON，请修正后再预览。':
        'The earlier holdings file {name} is not valid JSON; please correct it and preview again.',
    '{more_borrowed}{name} 的 {unit} 融资负债从 {signs}{was} 增加到 {signs}{now}':
        '{more_borrowed}{name} would owe {signs}{now} in {unit}, up from {signs}{was}',
    '确认期初余额将启用交易账本。请先停用自动修改旧持仓文件的定时任务。':
        'Confirming the opening balance starts the ledger. First stop any scheduled job that changes the earlier '
        'holdings files by itself.',
    '基金按人民币合计估值记账，不记录单只基金份额或自动更新净值。请使用已核对的基金合计金额。':
        'Funds are booked as one value in CNY; units of single funds are not recorded and net values are not '
        'updated. Please use a total you have checked.',
    # core/legacy_migration.py
    '旧版持仓页（data/portfolio.json）已经迁移到账本，不能再迁移一次：再迁移会把同样的资产记两遍。':
        'The earlier holdings page (data/portfolio.json) has already been moved to the ledger and cannot be moved '
        'again: that would record the same assets twice.',
    '累计净投入（CNY）': 'Contributed capital (CNY)',
    '基金估值（CNY）': 'Value of funds (CNY)',
    '现金': 'Cash',
    '这个提案指向的旧持仓文件无法识别，不能确认。':
        'The earlier holdings file this proposal points to is not recognized, so it cannot be confirmed.',
    '旧持仓文件在预览之后有变化，这个提案已作废。请回到设置向导重新预览。':
        'The earlier holdings file has changed since the preview, so this proposal is void. Please go back to the '
        'setup wizard and preview again.',
    '旧持仓文件的内容不是对象，无法读取。': 'The earlier holdings file does not contain an object and cannot be read.',
    '旧持仓文件已不存在，这个提案不能再确认。请重新预览。':
        'The earlier holdings file no longer exists, so this proposal cannot be confirmed. Please preview again.',
    '{what}无法读取：{raw}': '{what} cannot be read: {raw}',
    '{what}必须大于 0（原文件为 {value}）': '{what} must be greater than 0 (the file has {value})',
    '{what}不能为负数（原文件为 {value}）': '{what} cannot be negative (the file has {value})',
    '原文件没有数量': 'The file has no quantity',
    '原文件没有成本价': 'The file has no cost price',
    'CNY 现金': 'CNY cash',
    '原文件没有现金字段，按 0 计（旧版也这样读）': 'The file has no cash field; taken as 0 (as the earlier version did)',
    '旧持仓文件里没有账户分组（groups），无法迁移。':
        'The earlier holdings file has no account groups (groups), so it cannot be moved.',
    '旧持仓页文件的持仓列表无法读取，无法迁移。':
        "The list of holdings in the earlier page's file cannot be read, so it cannot be moved.",
    '没有这种旧版持仓文件。': 'There is no such earlier holdings file.',
    '请填写需要补充的每一项。': 'Please fill in every item that is missing.',
    '基金估值': 'Value of funds',
    '请选择要迁移的旧文件。': 'Please choose the earlier file to move.',
    '请填写期初日期。': 'Please enter the opening date.',
    '旧持仓文件在预览之后有变化。请重新预览后再生成入账预览。':
        'The earlier holdings file has changed since the preview. Please read it again before you make the '
        'preview.',
    '只能填写标为“需要填写”的项目；其余数值以旧文件为准。':
        'Only items marked “To be filled in” can be filled in; all other figures come from the file.',
    '只有需要补充的持仓行可以不迁移。': 'Only rows with something missing can be left out.',
    '还有 {count} 项需要填写：{list}{extra}。': '{count} {count:item|items} still to be filled in: {list}{extra}.',
    '没有可以迁移的账户：旧文件中的账户都已在账本中。':
        'There is no account to move: all accounts of the earlier file are in the ledger already.',
    '旧持仓文件超过 5 MB，无法读取。': 'The earlier holdings file is larger than 5 MB and cannot be read.',
    '旧持仓文件已不存在。请重新预览。': 'The earlier holdings file no longer exists. Please preview again.',
    '无法读取旧持仓文件（没有权限或文件损坏）。': 'The earlier holdings file cannot be read (no permission, or it is damaged).',
    '旧持仓文件不是 UTF-8 文本，无法读取。': 'The earlier holdings file is not UTF-8 text and cannot be read.',
    '旧持仓文件不是有效的 JSON（第 {lineno} 行附近），无法读取。':
        'The earlier holdings file is not valid JSON (near line {lineno}) and cannot be read.',
    '原文件没有代码': 'The file has no code',
    '代码无法读取：{raw}': 'The code cannot be read: {raw}',
    '账户的现金有账本不支持的币种（{list}）。账本只支持 CNY、HKD、USD，请先在旧文件中处理。':
        'The cash of an account has currencies the ledger does not support ({list}). The ledger supports only '
        'CNY, HKD and USD; please deal with them in the file first.',
    '{unit} 现金': '{unit} cash',
    'cash（{legacy}）与 cash_balances.CNY（{stated}）不一致，请填写实际的人民币现金':
        'cash ({legacy}) and cash_balances.CNY ({stated}) differ; please enter the real CNY cash',
    '账户 {name} 的内容无法读取，无法迁移。': 'The contents of the account {name} cannot be read, so it cannot be moved.',
    '累计净投入（cost_basis）': 'Contributed capital (cost_basis)',
    '原文件没有累计净投入（cost_basis）': 'The file has no contributed capital (cost_basis)',
    '账户 {name} 的持仓列表无法读取，无法迁移。':
        'The list of holdings of the account {name} cannot be read, so it cannot be moved.',
    '代码无法识别：{symbol}': 'Unknown code: {symbol}',
    '{currency} 现金': '{currency} cash',
    '第 {index} 行': 'Row {index}',
    '暂时读不到账本：{reason}。': 'The ledger cannot be read for now: {reason}.',
    '暂时读不到账本，请稍后重试。': 'The ledger cannot be read for now; please try again later.',
    '{as_of} 当天或之前没有旧持仓文件。请换一个期初日期。':
        'There is no earlier holdings file for {as_of} or before. Please choose another opening date.',
    '旧版持仓页文件没有记录日期，请填写期初日期。': "The earlier page's file has no date; please enter the opening date.",
    '账户名最多 240 个字符。': 'An account name has at most 240 characters.',
    '账本中已有账户 {name}，请换一个名称。': 'The ledger already has an account {name}; please choose another name.',
    '现金（cash_balances）无法读取：{balances}': 'The cash (cash_balances) cannot be read: {balances}',
    '数量为 0（已清仓），不迁移': 'Quantity 0 (sold out), not moved',
    '旧版持仓页没有记录累计净投入': 'The earlier holdings page did not record contributed capital',
    '旧版持仓页不记录基金': 'The earlier holdings page does not record funds',
    '{account} · {label}': '{account} · {label}',
    '{subject} {label}': '{subject} {label}',
    '期初日期格式应为 YYYY-MM-DD。': 'The opening date must look like YYYY-MM-DD.',
    '代码无法识别：{text}（需要带交易所前缀，如 SHA:600519）':
        'Unknown code: {text} (it needs its exchange in front, e.g. SHA:600519)',
    '{text} 不能入账：{exc}': '{text} cannot be booked: {exc}',
    '{ticker} 出现了两次。同一账户的同一标的只能有一行。': '{ticker} appears twice. Each stock can have only one row in an account.',
    '代码无法识别：{raw}（需要带交易所前缀，如 SHA:600519）':
        'Unknown code: {raw} (it needs its exchange in front, e.g. SHA:600519)',
    '与第 {seen} 行是同一标的 {ticker}：请改成另一只标的，或不迁移这一行':
        'The same stock as in row {seen} ({ticker}): please change it to another one, or do not move this row',
    # core/lessons.py
    '助手服务没有运行，暂时无法写入记忆。方案仍在待确认列表中，请稍后再确认。':
        'The assistant is not running, so nothing can be written to its memory for now. The proposal is still in '
        'the list of pending proposals; please confirm it later.',
    '失败教训': 'lesson from a failure',
    '成功经验': 'lesson from a success',
    '交易心得': 'trading insight',
    '记录一条{type}{about}：{lesson}{event}。日期 {date}。确认后写入助手的记忆，以后的对话会参考它。':
        "Record a {type}{about}: {lesson}{event}. Date {date}. Once confirmed it is written to the assistant's "
        'memory, and later conversations take it into account.',
    '把助手记忆中你的{label}改为「{value}」。确认后写入助手的记忆，以后的对话会参考它。':
        "Change your {label} in the assistant's memory to “{value}”. Once confirmed it is written there, and "
        'later conversations take it into account.',
    '经验等级': 'level of experience',
    '交易风格': 'trading style',
    '风险偏好': 'attitude to risk',
    '把「{value}」加入助手记忆中你的偏好板块。确认后写入助手的记忆，以后的对话会参考它。':
        "Add “{value}” to your preferred sectors in the assistant's memory. Once confirmed it is written there, "
        'and later conversations take it into account.',
    '科技': 'Technology',
    '新能源': 'New energy',
    '半导体': 'Semiconductors',
    '芯片': 'Chips',
    '医药': 'Healthcare',
    '消费': 'Consumer',
    '金融': 'Finance',
    '银行': 'Banks',
    '地产': 'Real estate',
    '汽车': 'Cars',
    '军工': 'Defense',
    '农业': 'Agriculture',
    '白酒': 'Baijiu (spirits)',
    '光伏': 'Solar',
    '锂电': 'Lithium batteries',
    '人工智能': 'Artificial intelligence',
    '机器人': 'Robotics',
    '传媒': 'Media',
    '游戏': 'Games',
    '（{symbol}）': ' ({symbol})',
    '（事件：{description}）': ' (what happened: {description})',
    # core/llm_setup.py
    '密钥无效或已失效（服务返回 401）。请检查 API 密钥。':
        'The key is wrong or no longer valid (the service answered 401). Please check the API key.',
    '密钥没有调用这个模型的权限（服务返回 403）。': 'The key may not use this model (the service answered 403).',
    '找不到接口或模型（服务返回 404）。请检查 API 地址和模型名称。':
        'The address or the model was not found (the service answered 404). Please check the API address and the '
        'name of the model.',
    '请求被拒绝：模型名称或参数可能不受支持（服务返回 400）。':
        'The request was refused: the name of the model or a parameter may not be supported (the service answered '
        '400).',
    '请求过多或额度不足（服务返回 429）。请稍后再试或检查账户余额。':
        'Too many requests, or no quota left (the service answered 429). Please try again later or check your '
        'balance.',
    '模型服务暂时不可用（服务返回 5xx）。请稍后再试。':
        'The model service is unavailable for now (it answered 5xx). Please try again later.',
    '模型服务拒绝了请求（HTTP 状态异常）。': 'The model service refused the request (unexpected HTTP status).',
    '模型服务在 {test_timeout_seconds} 秒内没有回应。':
        'The model service did not answer within {test_timeout_seconds} seconds.',
    '无法连接到模型服务。请检查 API 地址、网络或代理。':
        'The model service cannot be reached. Please check the API address, the network or the proxy.',
    '模型服务的回应无法解析。API 地址可能不是兼容的接口。':
        'The answer of the model service cannot be read. The API address may not be a compatible one.',
    '模型服务调用失败。': 'Calling the model service failed.',
    '还没有保存模型设置。': 'No model settings are saved yet.',
    '还没有保存 API 密钥。': 'No API key is saved yet.',
    'API 地址必须是 HTTP(S) 地址，不能包含用户名、密码、查询或片段。':
        'The API address must be an HTTP(S) address without a user name, password, query or fragment.',
    'API 地址或服务商与保存密钥时不同：请为新地址填写 API 密钥。已保存的密钥只会发往保存它时的地址。':
        'The API address or provider differs from when the key was saved: please enter the API key for the new '
        'address. A saved key is only sent to the address it was saved with.',
    '{group} / {model}': '{group} / {model}',
    '兼容接口': 'Compatible API',
    '{name}：还没有 API 密钥': '{name}: no API key yet',
    '连接成功：模型已回应。': 'Connected: the model answered.',
    '还没有模型设置': 'No model settings yet',
    '密钥来自环境变量 {env}': 'key from the environment variable {env}',
    '密钥已保存': 'key saved',
    '{name}（{where}）': '{name} ({where})',
    '{name}（本机服务，未设置密钥）': '{name} (service on this computer, no key set)',
    '请求里有不认识的字段。': 'The request has fields that are not known.',
    '请选择服务商。': 'Please choose a provider.',
    '请填写模型名称（字母、数字和 _ . / : + -）。': 'Please enter the name of the model (letters, digits and _ . / : + -).',
    'API 密钥里有空格或无法识别的字符，请检查是否复制完整。':
        'The API key contains spaces or characters that cannot be read; please check that it was copied '
        'completely.',
    '“支持图片”只能是或否。': '“Reads pictures” can only be yes or no.',
    '这个服务商的 API 地址是固定的；其他地址请选择“兼容接口”。':
        'The API address of this provider is fixed; for another address choose “Compatible API”.',
    '请填写 API 密钥。': 'Please enter the API key.',
    '模型名称无效。': 'The name of the model is not valid.',
    'API 密钥无效（最多 {max_key_length} 个字符）。': 'The API key is not valid (at most {max_key_length} characters).',
    # core/market/bars.py
    '虚构日线': 'Fictional daily prices',
    'akshare.stock_zh_a_hist（东方财富）': 'akshare.stock_zh_a_hist (Eastmoney)',
    'akshare.fund_etf_hist_em（东方财富场内ETF）': 'akshare.fund_etf_hist_em (Eastmoney, listed ETFs)',
    'akshare.stock_hk_hist（东方财富港股）': 'akshare.stock_hk_hist (Eastmoney, Hong Kong)',
    'akshare.stock_zh_a_hist_tx（腾讯财经）': 'akshare.stock_zh_a_hist_tx (Tencent Finance)',
    'akshare.index_zh_a_hist（东方财富指数）': 'akshare.index_zh_a_hist (Eastmoney, indices)',
    'tencent.newfqkline（腾讯财经）': 'tencent.newfqkline (Tencent Finance)',
    'akshare.index_zh_daily_sina（新浪财经指数）': 'akshare.index_zh_daily_sina (Sina Finance, indices)',
    'yfinance（雅虎财经）': 'yfinance (Yahoo Finance)',
    '份': 'units',
    '股': 'shares',
    '此数据目前只支持A股个股，代码格式如 SHA:600519 或 SHE:000001':
        'This data covers only single A-shares; write the code as SHA:600519 or SHE:000001',
    '{ticker} 不是有效的A股代码': '{ticker} is not a valid A-share code',
    '代码 {code} 与交易所 {exchange} 不匹配': 'Code {code} does not belong to the exchange {exchange}',
    'akshare（东方财富）': 'akshare (Eastmoney)',
    '备用数据源这次只给了 {after} 根日线，少于已有的 {before} 根':
        'The other source sent only {after} daily candles this time, fewer than the {before} there are',
    '指数日线暂不支持，请使用个股代码': 'Daily prices of indices are not supported yet; please use the code of a stock',
    '{indices_without_bars}目前没有可用的日线来源': '{indices_without_bars} has no source of daily prices at present',
    '{ticker} 无法映射到数据源代码': '{ticker} has no code at the source',
    '目前只提供前复权(qfq)日线': 'Only adjusted (qfq) daily prices are available at present',
    '数据源没有返回该代码的日线（代码错误、停牌或尚未上市）':
        'The source sent no daily prices for this code (wrong code, suspended or not listed yet)',
    '加载器未声明数据接口或成交量单位：接口按其代码段路由表推断，成交量按“股/份”处理。':
        'The loader did not name its source or the unit of volume: the source is derived from the range of the '
        'code, and volume is counted in shares or units.',
    '日线数据来源未识别': 'The source of the daily prices is not recognized',
    '日线成交量单位未识别': 'The unit of the daily volume is not recognized',
    '日线复权方式未识别': 'The adjustment of the daily prices is not recognized',
    '日线数据格式异常': 'The daily prices are not in the right form',
    '还没有返回': ' has not come back yet',
    '没有成功（{failed}）': ' did not succeed ({failed})',
    '最近一次更新{what}，以下是 {read} 取得的日线。': 'The last update{what}. These are the daily prices read at {read}.',
    '数据源这次只给到 {last}': 'The source sent prices only up to {last} this time',
    '数据源没有返回日线': 'The source sent no daily prices',
    '演示数据里没有这个代码的行情': 'The demo data has no quote for this code',
    '没有该代码的日线': 'No daily prices for this code',
    '数据源超时（{timeout} 秒）': 'The source took too long ({timeout} seconds)',
    '日线获取失败：{reason}': 'The daily prices could not be read: {reason}',
    '更早的日线这次没有取到（{failed}）。': 'Earlier daily prices were not received this time ({failed}).',
    '演示数据这次没有读出来，请稍后重试': 'The demo data could not be read this time; please try again later',
    '日线请求被中断，请重试': 'The request for daily prices was interrupted; please try again',
    # core/market/closes.py
    '不复权价格：分红、送转或拆股当天会跳空': 'Unadjusted prices: there is a gap on the day of a dividend, bonus issue or split',
    '收盘价已按拆股折算，未按分红调整': 'Closes are adjusted for splits, not for dividends',
    '指数点位，不含分红': 'Index points, without dividends',
    '演示用的虚构日线，不是真实行情': 'Fictional daily prices for the demo, not real quotes',
    '代码无法识别，写法如 SHA:600519、HKG:00700、NASDAQ:AAPL 或 IDX:000300':
        'Unknown code; write it as SHA:600519, HKG:00700, NASDAQ:AAPL or IDX:000300',
    '东方财富': 'Eastmoney',
    '腾讯财经': 'Tencent Finance',
    '雅虎财经': 'Yahoo Finance',
    '最近一次更新没有成功（{reason}），以下是 {fetched_at} 取得的日线':
        'The last update did not succeed ({reason}). These are the daily prices read at {fetched_at}',
    '{what}（{clock} 尝试）': '{what} (tried at {clock})',
    '{name}（虚构）': '{name} (fictional)',
    '{first} 至 {last}': '{first} to {last}',
    '{ticker} 没有可用的日线来源': '{ticker} has no source of daily prices',
    '{ticker} 在 {between} 没有日线': '{ticker} has no daily prices for {between}',
    '{source_names}：{err_timeout}': '{source_names}: {err_timeout}',
    '{source_names}：{restart_text}': '{source_names}: {restart_text}',
    '{source_names}：{busy_text}': '{source_names}: {busy_text}',
    '{source_names}：{log_failure}': '{source_names}: {log_failure}',
    '{covered} 之前的日线这次没有取到': 'Daily prices before {covered} were not received this time',
    '最早': 'the earliest',
    '最近': 'the latest',
    # core/market/demo_bars.py
    '演示数据（虚构）': 'Demo data (fictional)',
    # core/market/instruments.py
    '代码 {code} 在{exchange}属于指数编号段（{span}），不能按股票报价，请核对代码和交易所前缀{hint}':
        'In {exchange}, code {code} is in the range for indices ({span}) and has no stock quote. Please check the '
        'code and its exchange{hint}',
    'B 股以 {currency} 交易，账本却按 {booked} 记录沪深持仓，不能把 {currency} 价格当 {booked} 计入合计（账本暂不支持 B 股）':
        'A B share trades in {currency}, but the ledger records Shanghai and Shenzhen holdings in {booked}. '
        'Prices in {currency} cannot be added up as {booked} (the ledger does not support B shares yet)',
    '；如要查看指数请写作 IDX:{code}': '. To see the index, write IDX:{code}',
    # core/market/name_lists.py
    '数据源连接失败': 'The source cannot be reached',
    '数据源请求失败（{failure}）': 'The request to the source failed ({failure})',
    '深交所股票列表': 'The list of Shenzhen stocks',
    '新浪 ETF 列表': 'The Sina list of ETFs',
    '{label}只返回了 {count} 条，少于正常数量': '{label} has only {count} rows, fewer than usual',
    '上交所科创板列表': 'The list of STAR Market stocks',
    '上交所主板列表': 'The list of Shanghai main board stocks',
    '深交所股票列表的格式已变化': 'The list of Shenzhen stocks has a new format',
    '新浪 ETF 列表的格式已变化': 'The Sina list of ETFs has a new format',
    '上交所股票列表的格式已变化': 'The list of Shanghai stocks has a new format',
    # core/market/quotes.py
    '数据源返回的价格超出支持范围（0.0001 至 1 亿），视为无效':
        'The price sent by the source is outside the supported range (0.0001 to 100 million) and counts as invalid',
    '数据源返回的汇率超出支持范围（0.0001 至 10000），视为无效':
        'The exchange rate sent by the source is outside the supported range (0.0001 to 10000) and counts as '
        'invalid',
    '未收录该市场该年的节假日表，按最近一个工作日的收盘价处理，未经核实':
        'There is no table of holidays for this market and year; taken as the close of the last weekday, not '
        'verified',
    '收盘价尚未最终确定：交易所的官方收盘价在收盘后数分钟才发布，当地 {settled} 之前看到的价格按估算处理，之后再次读取时确认':
        'The close is not final yet: the exchange publishes its official close some minutes after the market '
        'closes. A price read before {settled} local time is treated as an estimate and confirmed when read again',
    '收盘前的最后一笔成交，未能核实为收盘价（行情时间为当地 {when}，收盘 {close}）':
        'The last trade before the close, not verified as the closing price (the quote is from {when} local time, '
        'the close is at {close})',
    '上午最后价格尚未确认：这是上午收市（当地 {final}）之前读到的价格，按估算处理，之后再次读取时确认':
        'The last price of the morning is not confirmed yet: it was read before the morning session closed '
        '({final} local time). It is treated as an estimate and confirmed when read again',
    '收盘价尚未确认：这是收盘价确定（当地 {final}）之前读到的价格，按估算处理，之后再次读取时确认':
        'The close is not confirmed yet: it was read before the close is final ({final} local time). It is '
        'treated as an estimate and confirmed when read again',
    '腾讯': 'Tencent',
    '雅虎': 'Yahoo',
    '模拟行情': 'Simulated quotes',
    '汇率已超过 {age} 分钟未更新': 'The exchange rate has not been updated for more than {age} minutes',
    '行情时间晚于本机时钟，无法判断时效': "The time of the quote is later than this computer's clock, so its age cannot be told",
    '行情停留在 {session}，此后没有更新（可能长期停牌或数据源未更新），价格为当时的昨收':
        'The quote stands at {session} and has not been updated since (a long suspension, or the source is '
        'behind); the price is the previous close of that time',
    '行情时间早于最近一个交易时段（可能停牌或数据源未更新）':
        'The quote is from before the latest trading session (perhaps suspended, or the source is behind)',
    '汇率时间晚于本机时钟，无法判断时效':
        "The time of the exchange rate is later than this computer's clock, so its age cannot be told",
    '汇率时间落后约 {age} 分钟': 'The exchange rate is about {age} minutes behind',
    '数据源未返回有效价格': 'The source sent no valid price',
    '数据源未提供交易所时间': 'The source gave no exchange time',
    '数据源未返回有效汇率': 'The source sent no valid exchange rate',
    '数据源未提供汇率时间': 'The source gave no time for the exchange rate',
    '无法识别代码所属市场': 'The market of the code is not known',
    '、当地休市': ', a local holiday',
    '交易时段内已超过 {age} 分钟未更新（可能无成交、停牌{hint}或数据源中断）':
        'Not updated for more than {age} minutes during the session (perhaps no trades, a suspension{hint}, or '
        'the source is interrupted)',
    '收盘竞价尚未结束，行情不属于本交易日（可能停牌或数据源未更新）':
        'The closing auction has not ended, and the quote is not from this trading day (perhaps suspended, or the '
        'source is behind)',
    '行情时间为当地 {when}，晚于收盘（{printed}）{latest} 分钟以上，可能是盘后交易的价格，数据源未说明是常规交易时段的收盘价，不能确认为收盘价':
        'The quote is from {when} local time, more than {latest} minutes after the close ({printed}). It may be '
        'an after-hours price; the source does not say that it is the close of the regular session, so it cannot '
        'be confirmed as the close',
    '行情停在当地时间 {stopped}，早于收盘竞价的成交（当地时间 {printed}），不能确认为收盘价（可能收盘价尚未发布、无成交、停牌或数据源中断）':
        'The quote stands at {stopped} local time, before the trades of the closing auction ({printed} local '
        'time), so it cannot be confirmed as the close (perhaps the close is not published yet, there were no '
        'trades, a suspension, or the source is interrupted)',
    '行情停在当地时间 {stopped}，早于午间休市前 {close_window} 分钟，不能确认为上午的最后价格（可能无成交、停牌或数据源中断）':
        'The quote stands at {stopped} local time, earlier than {close_window} minutes before the midday break, '
        'so it cannot be confirmed as the last price of the morning (perhaps no trades, a suspension, or the '
        'source is interrupted)',
    '{down}，{down2} 后重试': '{down}, next attempt after {down2}',
    '没有可用的行情源': 'No quote source is available',
    '本交易日尚无成交（或停牌），按昨收价估值': 'No trade yet this trading day (or suspended); valued at the previous close',
    '交易所时间落后约 {age} 分钟': 'The exchange time is about {age} minutes behind',
    '收盘竞价尚未结束，行情已超过 {age} 分钟未更新，不是收盘价（可能无成交、停牌或数据源中断）':
        'The closing auction has not ended, and the quote has not been updated for more than {age} minutes; it is '
        'not the close (perhaps no trades, a suspension, or the source is interrupted)',
    '开盘竞价时段内行情已超过 {age} 分钟未更新（可能数据源中断）':
        'The quote has not been updated for more than {age} minutes during the opening auction (the source may be '
        'interrupted)',
    '无法识别的代码：{exc}': 'Unknown code: {exc}',
    '{source_names}：{reason}': '{source_names}: {reason}',
    '{source_names}：{error}': '{source_names}: {error}',
    '没有可用的汇率源': 'No source of exchange rates is available',
    '无有效价格': 'no valid price',
    '未返回该代码': 'this code was not returned',
    '无有效汇率': 'no valid exchange rate',
    '未返回该币种': 'this currency was not returned',
    # core/market/search.py
    '下载多次没有返回，已无法自动恢复，需要重启应用后才能更新':
        'The download did not come back several times and can no longer recover by itself; restart the app to '
        'update it',
    '上一次下载超时后仍未返回，暂不重复下载；它运行满 {minutes} 分钟后会被放弃，之后的下一次更新会重新下载':
        'The last download timed out and has not come back, so it is not repeated for now. It is given up after '
        '{minutes} minutes, and the next update after that downloads again',
    '名称索引中没有这个代码，请核对后再使用。': 'This code is not in the index of names; please check it before you use it.',
    '名称索引无法读取': 'The index of names cannot be read',
    '代码格式不正确。请使用“交易所:代码”，例如 SHA:600519、SHE:000001、HKG:00700、NASDAQ:AAPL；指数用 IDX:000300。':
        'The code is not in the right form. Use “exchange:code”, e.g. SHA:600519, SHE:000001, HKG:00700 or '
        'NASDAQ:AAPL; for an index IDX:000300.',
    '逆回购代码不是上市证券，导入交割单时会自动处理。':
        'Reverse repo codes are not listed securities. They are handled automatically when you import a '
        'settlement statement.',
    '道琼斯工业平均指数': 'Dow Jones Industrial Average',
    '标普500指数': 'S&P 500 Index',
    '代码 {code} 在{exchange_name}属于指数编号段（{span}），不是可交易的证券{hint}':
        'In {exchange_name}, code {code} is in the range for indices ({span}), not a security you can trade{hint}',
    '尚未更新': 'not updated yet',
    '无法使用代码 {code}。': 'The code {code} cannot be used.',
    '代码 {code} 属于{exchange_names}，应写作 {choices}。':
        'Code {code} belongs to {exchange_names} and is written {choices}.',
    '美股代码应以字母开头，例如 NASDAQ:AAPL。': 'A US code starts with a letter, e.g. NASDAQ:AAPL.',
    '数据源返回了无法识别的数据': 'The source sent data that is not recognized',
    '数据源的列名已变化，无法读取代码和名称': 'The column names of the source have changed, so codes and names cannot be read',
    '已关闭（{env_switch}=0）': 'switched off ({env_switch}=0)',
    '演示模式和模拟行情不联网': 'demo mode and simulated quotes do not use the network',
    '更新失败：{failure}': 'the update failed: {failure}',
    '正在更新': 'being updated',
    'B 股：账本暂不支持 B 股（外币计价）。': 'B share: the ledger does not support B shares (priced in foreign currency) yet.',
    'A 股代码必须是 6 位数字。': 'An A-share code must have 6 digits.',
    '港股代码必须是 1 到 5 位数字。': 'A Hong Kong code must have 1 to 5 digits.',
    '当前 akshare 版本没有 {function}': 'This version of akshare has no {function}',
    '名称索引': 'The index of names',
    'ETF 列表': 'The list of ETFs',
    'akshare 未安装或无法导入': 'akshare is not installed or cannot be loaded',
    '数据源请求失败（{log_failure}）': 'The request to the source failed ({log_failure})',
    '名称索引暂不可用：{offline}': 'The index of names is unavailable for now: {offline}',
    '名称索引未更新：{offline}': 'The index of names is not updated: {offline}',
    '未知时间': 'an unknown time',
    '{label}停留在 {since}，{offline}': '{label} is as of {since}: {offline}',
    '{label}暂不可用：{restart_reason}': '{label} is unavailable for now: {restart_reason}',
    '数据源上一次的请求仍未返回，暂不重复请求': 'The last request to the source has not come back, so it is not repeated for now',
    '{label}暂不可用：{failure}': '{label} is unavailable for now: {failure}',
    '数据源只返回了 {count} 条，少于正常数量，未更新': 'The source sent only {count} rows, fewer than usual; not updated',
    '代码表无法保存到本地数据库': 'The list of codes cannot be saved in the local database',
    '未知的指数代码。可用：': 'Unknown index code. Available: ',
    '{label}正在下载，请稍后再搜索': '{label} is being downloaded; please search again later',
    '{label}暂不可用：尚未下载': '{label} is unavailable for now: not downloaded yet',
    # core/market/sources_eastmoney.py
    '数据源没有这只证券': 'The source does not have this security',
    '数据源未给出最新价（本交易日尚无成交或停牌）': 'The source gave no latest price (no trade yet this trading day, or suspended)',
    '数据源没有这个汇率': 'The source does not have this exchange rate',
    '数据源未给出最新价，但本交易日已有成交，无法确定当前价格':
        'The source gave no latest price although there were trades this trading day, so the current price is not '
        'known',
    '代码格式不属于该交易所': 'The code does not have the form of this exchange',
    # core/market/sources_fake.py
    '{file_name} 格式不正确': '{file_name} is not in the right form',
    '{file_name} 过大': '{file_name} is too large',
    '未找到 {file_name}': '{file_name} was not found',
    '{file_name} 无法读取': '{file_name} cannot be read',
    '模拟数据源中断': 'The simulated source is interrupted',
    '{file_name} 中没有该代码': '{file_name} does not have this code',
    '模拟行情不可用': 'The simulated quotes are unavailable',
    '模拟汇率不可用': 'The simulated exchange rates are unavailable',
    '{file_name} 中没有该币种': '{file_name} does not have this currency',
    # core/market/sources_yahoo.py
    '数据源返回的币种与该交易所不符': 'The currency sent by the source does not fit this exchange',
    '数据源返回的不是人民币汇率': 'What the source sent is not a rate to CNY',
    # core/market/tencent.py
    '数据源标记了未识别的交易状态，不采用其价格': 'The source gives a trading state that is not known, so its price is not used',
    '数据源标记停牌，本交易日没有成交，按昨收价估值':
        'The source marks it as suspended, with no trade this trading day; valued at the previous close',
    '数据源给出的最新价没有本交易日的开盘价和最高最低价，不能确认是成交价':
        'The latest price from the source comes without an open, high and low of this trading day, so it cannot '
        'be confirmed as a traded price',
    '数据源返回的数据与请求的代码不符': 'What the source sent does not fit the requested code',
    '数据源标记该证券已退市，不提供价格': 'The source marks this security as delisted and gives no price',
    '数据源标记该证券尚未上市，不提供价格': 'The source marks this security as not listed yet and gives no price',
    # core/market/today.py
    '账本还没有已确认的数据。请先在“交易账本”中确认期初余额，今日页才会显示持仓。':
        'The ledger has no confirmed data yet. Confirm the opening balance in the ledger first; then the Today '
        'page shows your holdings.',
    '账本正在写入，未能读到同一版本的持仓和流水。请稍后刷新。':
        'The ledger is being written, so holdings and entries of one state could not be read. Please refresh in a '
        'moment.',
    '账本无法回放，今日页暂不显示持仓': 'The ledger cannot be replayed, so the Today page shows no holdings for now',
    '账本中的记录都晚于今天，尚未生效，今日没有可显示的持仓。':
        'All entries of the ledger are dated after today and do not count yet, so there are no holdings to show '
        'today.',
    '行情缺少交易所时间，无法确定当日区间，当日盈亏不可用':
        'The quote has no exchange time, so the span of the day is not known and the day profit is unavailable',
    '无法重建该交易日之前的持仓，当日盈亏不可用':
        'The holdings before this trading day cannot be worked out, so the day profit is unavailable',
    '行情仍为昨收、尚未反映本交易日的成交，当日盈亏暂不可用':
        'The quote is still the previous close and does not reflect the trades of this trading day, so the day '
        'profit is unavailable for now',
    '行情不可用，缺少该交易日的参考价（昨收），当日盈亏不可用':
        'The quote is unavailable and the reference price of this trading day (previous close) is missing, so the '
        'day profit is unavailable',
    '行情尚未更新到最新交易日': 'The quote is not yet from the latest trading day',
    '美股交易按纽约当地日期记账：北京时间凌晨成交的美股，日期应记为纽约的前一天，否则会计入错误的交易日。':
        'US trades are booked by the date in New York: a US trade made after midnight Beijing time belongs to the '
        'day before in New York. Otherwise it counts for the wrong trading day.',
    'tickers 过长：一次最多查询 {max_quote_tickers} 个代码':
        'tickers is too long: at most {max_quote_tickers} codes can be asked for at once',
    '请用 tickers=代码1,代码2 指定要查询的代码，例如 tickers=SHA:600519,HKG:00700':
        'Name the codes with tickers=code1,code2, e.g. tickers=SHA:600519,HKG:00700',
    '一次最多查询 {max_quote_tickers} 个代码，收到 {count} 个':
        'At most {max_quote_tickers} codes can be asked for at once; there were {count}',
    '未请求汇率': 'Exchange rate not requested',
    '{ledger_unreadable}（{exc}）': '{ledger_unreadable} ({exc})',
    '有 {count} 笔未来日期的记录尚未生效': '{count} {count:entry|entries} with a future date {count:does|do} not count yet',
    '账户 {list} 按日期回放不成立，当前持仓已提前计入日期晚于今天的冲销记录':
        'The accounts {list} cannot be replayed by date; the current holdings already count reversals dated after '
        'today',
    # core/market/valuation.py
    '无法重建上一交易日的持仓，当日盈亏不可用':
        'The holdings of the previous trading day cannot be worked out, so the day profit is unavailable',
    '当日有拆股或合股，当日盈亏不可用': 'There was a split or reverse split that day, so the day profit is unavailable',
    '账户期初余额建于当日，当日盈亏从下一交易日开始计算':
        'The opening balance of the account was set that day; the day profit starts with the next trading day',
    '当日账本有买卖以外的持仓变动（期初、拆股或冲销），当日盈亏不可用':
        'The holdings changed that day by something other than trades (opening balance, split or reversal), so '
        'the day profit is unavailable',
    '行情缺少昨收价，当日盈亏不可用': 'The quote has no previous close, so the day profit is unavailable',
    '行情未经核实为最新价格': 'The quote is not verified as the latest price',
    '未收录该市场该年的节假日表，收盘价未经核实':
        'There is no table of holidays for this market and year, so the close is not verified',
    '汇率未经核实为最新': 'The exchange rate is not verified as the latest',
    '汇率不可用': 'Exchange rate unavailable',
    '行情以 {currency} 计价，账本按 {currency2} 记录该持仓，币种不一致，不能估值':
        'The quote is in {currency} but the ledger records this holding in {currency2}; the currencies differ, so '
        'it cannot be valued',
    '汇率 {currency}：{flagged_rate}': '{currency} exchange rate: {flagged_rate}',
    # core/memory/manager.py
    '演示模式只读：助手的记忆不会写入。': "Demo mode is read-only: nothing is written to the assistant's memory.",
    '这条教训的位置已经变了（可能在另一个页面删除过教训），没有删除任何内容。请刷新后再删除。':
        'This lesson is no longer in the same place (a lesson may have been deleted on another page), so nothing '
        'was deleted. Please refresh, then delete it.',
    '记忆文件 {name} 无法读取，而且没能另存一份核对无误的备份；为了不覆盖原文件，记忆暂时不能保存。请检查磁盘空间和文件权限，或者把这个文件移走后再试。':
        'The memory file {name} cannot be read, and no verified copy of it could be made. To keep the original '
        'file from being overwritten, the memory cannot be saved for now. Please check the disk space and the '
        'permissions of the file, or move the file away and try again.',
    # core/memory/models.py
    '新手（<1年）': 'Beginner (under 1 year)',
    '中级（1-5年）': 'Intermediate (1–5 years)',
    '专家（>5年）': 'Expert (over 5 years)',
    '日内交易': 'Day trading',
    '波段交易': 'Swing trading',
    '中线持股': 'Medium-term holding',
    '价值投资': 'Value investing',
    '保守（追求稳定）': 'Conservative (seeks stability)',
    '稳健（平衡收益与风险）': 'Moderate (balances return and risk)',
    '激进（追求高收益）': 'Aggressive (seeks high returns)',
    # core/performance.py
    '这段时间没有每日记录': 'There are no daily records in this period',
    '今年还没有每日记录': 'There are no daily records this year yet',
    '只有一天的记录，没有前一天可以比较': 'There is only one day on record, with no day before to compare with',
    '{day} 的前一日净资产不大于 0，当天的收益率算不出来，之后的累计收益率也接不上':
        'Net assets on the day before {day} were not above 0, so the return of {day} cannot be worked out, nor '
        'the total return after it',
    '区间不足 {days} 天，不折算成年化': 'The period is shorter than {days} days, so it is not turned into a yearly figure',
    '区间不足 {days} 天，不计算资金加权收益率':
        'The period is shorter than {days} days, so the money-weighted return is not calculated',
    '累计净投入不大于 0，比例没有意义': 'Contributed capital is not above 0, so a ratio to it means nothing',
    '累计收益率不高于 -100%，不能折算成年化': 'The total return is -100% or lower and cannot be turned into a yearly figure',
    '每日记录不足 {count} 个，不计算': 'Not calculated: there are fewer than {count} daily records',
    '区间内没有可用的每日收益率': 'The period has no usable daily returns',
    '每日收益率没有波动，不计算': 'Not calculated: the daily returns do not vary',
    '期初或期末净资产不大于 0，算不出资金加权收益率':
        'Net assets at the start or the end are not above 0, so the money-weighted return cannot be worked out',
    '按这段时间的出入金，资金加权收益率没有唯一的解':
        'With the deposits and withdrawals of this period, the money-weighted return has more than one solution '
        'or none',
    '这段时间没有持仓快照': 'There is no snapshot of holdings in this period',
    '净资产不大于 0，算不出杠杆': 'Net assets are not above 0, so leverage cannot be worked out',
    '快照里没有 {currency} 的汇率，融资负债算不出来':
        'The snapshot has no {currency} exchange rate, so margin debt cannot be worked out',
    '这一天的快照只有现金合计，没有分币种，融资负债不确定':
        'The snapshot of this day has only the total cash, not each currency, so margin debt is not certain',
    '，至少 ¥{amount}': ', at least ¥{amount}',
    '没有持仓，也没有基金': 'There are no holdings and no funds',
    '这一天以前没有持仓记录': 'There is no record of holdings before this day',
    '{day} 没有持仓快照，到下一次快照为止的盈亏分不到每只股票':
        'There is no snapshot of holdings for {day}, so the profit up to the next snapshot cannot be assigned to '
        'single stocks',
    '这段时间没有持仓快照，分不出每只股票的贡献':
        'There is no snapshot of holdings in this period, so the contribution of each stock cannot be told',
    '账本开始记账以前的买卖按快照价估算，不含手续费': 'Trades before the ledger began are estimated at snapshot prices, without fees',
    '有一笔买卖缺少价格或汇率，那天的盈亏没有算进来': 'A trade lacks its price or exchange rate; the profit of that day is left out',
    '有数量变化和账本的买卖对不上，待核对': 'A change in quantity does not match the trades in the ledger; to be checked',
    '快照的现金或持仓和账本对不上，有买卖算在哪一天无法确定':
        'Cash or holdings of the snapshots do not match the ledger, so the day of some trades is not certain',
    '{day} 起有账户「{account}」的记录：它当时的净资产 ¥{amount} 算作转入，不算那天的盈亏':
        'The records have the account “{account}” from {day}: its net assets then, ¥{amount}, count as money paid '
        'in, not as profit of that day',
    '{day} 起没有账户「{account}」的记录：它最后的净资产 ¥{amount} 算作转出，不算那天的盈亏':
        'The records no longer have the account “{account}” from {day}: its last net assets, ¥{amount}, count as '
        'money taken out, not as a loss of that day',
    '账本在 {day} 开账时，账户「{account}」的累计净投入从 ¥{before} 变为 ¥{after}，差额算作资金进出：如果当时没有转入或转出，那天的收益率不是真实的盈亏':
        'When the ledger was opened on {day}, the contributed capital of the account “{account}” went from '
        '¥{before} to ¥{after}. The difference counts as money in or out: if no money moved then, the return of '
        'that day is not a real gain or loss',
    '{days} 的前一日净资产不到累计净投入的 5%：这样算出的收益率没有参考意义，平均涨跌、盈亏比和波动率也受它影响':
        'On the day before {days}, net assets were below 5% of contributed capital: a return worked out from that '
        'means little, and it also affects the average gain and loss, the gain/loss ratio and the volatility',
    '{days} 的净资产变成负数，当天的收益率低于 -100%':
        'Net assets turned negative on {days}, so the return of the day is below -100%',
    '{days} 转入或转出的资金超过前一日净资产的 30%：当天的收益率按资金收盘后才进出计算，如果这笔钱当天就参与了买卖，算出的收益率会偏大或偏小':
        'On {days}, the money paid in or taken out was more than 30% of the net assets of the day before. The '
        'return of the day assumes that it moved after the close; if it was already traded with that day, the '
        'return shown is too high or too low',
    '指数日线从 {day} 开始，没有区间起点当天的点位':
        'The daily prices of the index begin on {day} and have no level for the start of the period',
    '区间内没有上涨的日子': 'The period has no day with a gain',
    '区间内没有下跌的日子': 'The period has no day with a loss',
    '区间起点的价格或汇率是估算：{reason}': 'The price or exchange rate at the start of the period is an estimate: {reason}',
    '区间终点的价格或汇率是估算：{reason}': 'The price or exchange rate at the end of the period is an estimate: {reason}',
    '区间起止日的价格取自保存快照时的行情，没有核对收盘价':
        'Prices on the first or last day of the period come from the quotes when the snapshot was saved and were '
        'not checked against the close',
    '区间起止日没有新的成交价，沿用更早的价格':
        'There was no new trade on the first or last day of the period, so an earlier price is used',
    '区间起止日的价格未经核实': 'Prices on the first or last day of the period are not verified',
    '区间起止日的汇率未经核实': 'Exchange rates on the first or last day of the period are not verified',
    '指数日线只到 {day}，早于区间起点': 'The daily prices of the index end on {day}, before the start of the period',
    # core/plans.py
    '代码格式不正确。请使用“交易所:代码”，例如 SHA:600000、SHE:000001、HKG:00700、NASDAQ:AAPL（交易计划只用于股票，不用于指数）。':
        'The code is not in the right form. Use “exchange:code”, e.g. SHA:600000, SHE:000001, HKG:00700 or '
        'NASDAQ:AAPL (trade plans are for stocks, not indices).',
    '交易计划只用于记录和提醒，不会下单。': 'A trade plan is a record and sets alerts; nothing is ordered.',
    '草稿': 'Draft',
    '启用中': 'Active',
    '已关闭': 'Ended',
    '已取消': 'Cancelled',
    '入场价下限': 'Lower entry price',
    '入场价上限': 'Upper entry price',
    '止损价': 'Stop price',
    '计划仓位比例': 'Planned weight',
    '计划股数': 'Planned shares',
    '{moment}（北京时间）': '{moment} (Beijing time)',
    '{label}必须是数字，例如 "10.5"。': '{label} must be a number, e.g. "10.5".',
    '建议买入前先写下交易计划（仓位、止损、目标），之后可以对照执行。':
        'Before you buy, write down a trade plan (position, stop, target) so that you can compare with it later.',
    '入场区间': 'entry range',
    '计划仓位比例是占整个组合的百分比，必须大于 0 且不超过 100。':
        'The planned weight is a percentage of the whole portfolio and must be greater than 0 and at most 100.',
    '{label}超出支持的范围：不能超过 {limit}。': '{label} is outside the supported range: at most {limit}.',
    '需要{missing}才能计算最大亏损{note}': 'The maximum loss needs: {missing}{note}',
    '({label} {entry} − 止损价 {stop}) × 计划股数 {quantity} = {native} {currency}':
        '({label} {entry} − stop {stop}) × {quantity} planned shares = {native} {currency}',
    '。不含手续费、滑点和跳空低开。': '. Fees, slippage and gaps below the stop are not included.',
    '全部账户': 'all accounts',
    '账户“{account}”': 'account “{account}”',
    '关闭原因': 'The reason',
    '计划 #{id} 于 {activated_at} 启用，晚于这笔交易的日期 {date}。':
        'Plan #{id} was started on {activated_at}, after the date of this trade ({date}).',
    '计划 #{id} 仍是草稿，尚未启用。': 'Plan #{id} is still a draft and has not been started.',
    '成交价 {price} 按 {booked} 记账，计划价格以 {ticker} 的交易币种 {wanted} 计；没有核实的成交汇率，未对照计划的{labels}（不可用）。':
        "The price {price} is booked in {booked}, but the plan's prices for {ticker} are in {wanted}. Without a "
        "verified rate for the trade, it was not compared with the plan's {labels} (unavailable).",
    '计划 {names} 与计划 #{id} 同时启用，都覆盖这笔交易；同一只股票在同一账户只能有一个启用中的计划。已按最近启用的计划 #{id} 对照，请关闭或取消多余的计划。':
        'The plans {names} and #{id} are active at the same time and all cover this trade; only one plan for the '
        'same stock and account can be active. It was compared with #{id}, started last. Please end or cancel the '
        'others.',
    '占组合 {planned_weight_pct}%': '{planned_weight_pct}% of the portfolio',
    '无法计算': 'cannot be calculated',
    '新建交易计划（草稿）：买入 {ticker}，{account}；入场区间 {entry_low}–{entry_high}；止损价 {stop_price}；目标价 {target_price}；计划仓位 '
    '{size}；最大亏损 {loss_text}；复查日期 {review_on}；买入理由：{thesis}；判断失效条件：{invalidation}。确认后保存为草稿，需要你在计划页启用后才会生成提醒。':
        'New trade plan (draft): buy {ticker}, {account}; entry range {entry_low}–{entry_high}; stop '
        '{stop_price}; target {target_price}; planned position {size}; maximum loss {loss_text}; review date '
        '{review_on}; why buy it: {thesis}; what would show it is wrong: {invalidation}. Once confirmed it is '
        'saved as a draft; alerts are made only after you start it on the plans page.',
    '{label}必须大于 0。': '{label} must be greater than 0.',
    '{label}最多 {limit} 个字符。': '{label} has at most {limit} characters.',
    '请填写代码，例如 SHA:600000。': 'Please enter a code, e.g. SHA:600000.',
    '计划状态不能直接修改，请使用“启用”“关闭”或“取消”。':
        'The state of a plan cannot be changed directly; use “Save and start”, “End” or “Cancel the plan”.',
    '最大亏损由入场价、止损价和计划股数计算得出，不能直接填写。':
        'The maximum loss is worked out from the entry price, the stop and the planned shares and cannot be '
        'entered.',
    '交易计划必须是一个 JSON 对象。': 'A trade plan must be a JSON object.',
    '目前只支持做多（买入）计划，direction 只能是 buy。': 'Only plans to buy are supported at present; direction must be buy.',
    '入场价下限 {low} 不能高于上限 {high}。': 'The lower entry price {low} cannot be above the upper one {high}.',
    '做多计划的止损价必须低于入场价：止损价 {stop}，入场价 {lowest_entry}。':
        'The stop of a plan to buy must be below the entry price: stop {stop}, entry {lowest_entry}.',
    '做多计划的目标价必须高于入场价：目标价 {target}，入场价 {highest_entry}。':
        'The target of a plan to buy must be above the entry price: target {target}, entry {highest_entry}.',
    '止损价 {stop} 必须低于目标价 {target}。': 'The stop {stop} must be below the target {target}.',
    '计划仓位请只填一项：占组合的比例（planned_weight_pct）或股数（planned_quantity）。':
        'Give the planned position in one way only: a share of the portfolio (planned_weight_pct) or a number of '
        'shares (planned_quantity).',
    '请写下买入理由（thesis）。': 'Please write down why you buy (thesis).',
    '买入理由': 'Why you buy',
    '请写下什么情况说明判断错了（invalidation）。': 'Please write down what would show that you are wrong (invalidation).',
    '判断失效条件': 'What would show it is wrong',
    '{ticker} 已有启用中的交易计划 #{id}（{account}）。同一只股票在同一账户只能有一个启用中的计划；请先关闭或取消计划 #{id}，再启用这个计划（{account2}）。':
        '{ticker} already has an active trade plan #{id} ({account}). Only one plan for the same stock and '
        'account can be active; please end or cancel plan #{id} first, then start this one ({account2}).',
    'if_version 必须是计划的 version（16 位十六进制）。': 'if_version must be the version of the plan (16 hexadecimal digits).',
    '取消原因必须是文字。': 'The reason must be text.',
    '取消原因': 'The reason',
    ' 等 {count} 项': ' and others, {count} in all',
    '账本中没有账户“{account}”': 'The ledger has no account “{account}”',
    '计划入场区间 {low}–{high}': 'the planned entry range {low}–{high}',
    '买入价 {price} 低于{where}。': 'The price {price} is below {where}.',
    '买入价 {price} 高于{where}。': 'The price {price} is above {where}.',
    '未填': 'not filled in',
    '{planned_quantity} 股': '{planned_quantity} shares',
    '复查日期必须是有效日期，格式为 YYYY-MM-DD。': 'The review date must be a valid date like YYYY-MM-DD.',
    '止损价 {stop} 不低于{label} {entry}：触及止损时不亏损，按计划股数 {quantity} 锁定盈利 ({stop} − {entry}) × {quantity} = {gain} '
    '{currency}。不含手续费、滑点和跳空低开。':
        'The stop {stop} is not below the {label} {entry}: reaching the stop costs nothing and, with {quantity} '
        'planned shares, locks in ({stop} − {entry}) × {quantity} = {gain} {currency}. Fees, slippage and gaps '
        'below the stop are not included.',
    '；× 汇率 {fx_rate} = {native} CNY': '; × exchange rate {fx_rate} = {native} CNY',
    '缺少 {currency} 兑人民币汇率，人民币金额不可用': 'the {currency} rate to CNY is missing, so the amount in CNY is unavailable',
    '未知的计划状态。可用：draft（草稿）、active（启用中）、closed（已关闭）、cancelled（已取消）或 all。':
        'Unknown state of a plan. Available: draft, active, closed, cancelled or all.',
    '计划已在别处修改（最近修改于 {updated_at}），这次修改没有保存。请重新打开计划，核对最新内容后再改。':
        'The plan was changed elsewhere (last on {updated_at}), so this change was not saved. Please open the '
        'plan again and check the latest version first.',
    '计划{status_labels}，不能再修改。需要时请新建计划。':
        'This plan can no longer be changed (state: {status_labels}). Make a new plan when you need one.',
    '计划{status_labels}，不能再启用。需要时请新建计划。':
        'This plan can no longer be started (state: {status_labels}). Make a new plan when you need one.',
    '计划{status}，不能再关闭。': 'This plan can no longer be ended (state: {status}).',
    '计划{status}，不能再取消。': 'This plan can no longer be cancelled (state: {status}).',
    '草稿计划还没有启用，不能关闭；不再需要时请“取消”。':
        'A draft has not been started, so it cannot be ended; if you do not need it any more, cancel it.',
    '未能为计划设置提醒，计划未修改：{exc}': 'The alerts of the plan could not be set, so the plan was not changed: {exc}',
    '已启用': 'enabled',
    '已停用，目前不会提醒': 'disabled, so it does not fire at present',
    '{label}提醒使用已有的相同规则 #{id}（{state}），没有重复创建。':
        '{label}: the same alert rule #{id} exists already ({state}) and is used; it was not created twice.',
    '{label}提醒缺失或已停用。再次点击“启用”可以修复。':
        '{label}: the alert is missing or disabled. Start the plan again to repair it.',
    '{currency} 汇率': '{currency} exchange rate',
    '{subject}：{reason}': '{subject}: {reason}',
    '行情不可用': 'Quote unavailable',
    '没有估值': 'No valuation',
    '计划入场价下限 {low}': 'the lower entry price {low} of the plan',
    '计划入场价上限 {high}': 'the upper entry price {high} of the plan',
    '买入价 {price} 不高于计划止损价 {stop}：按计划此时应止损，而不是买入。':
        "The price {price} is not above the plan's stop {stop}: by the plan this is where to sell, not to buy.",
    '买入后持有 {after} 股（{scope}），超过计划的 {planned_quantity} 股。':
        'After this purchase you hold {after} shares ({scope}), more than the {planned_quantity} of the plan.',
    '卖出价 {price} 低于计划止损价 {stop}。': "The price {price} is below the plan's stop {stop}.",
    '卖出价 {price} 低于计划目标价 {target}，在达到目标前卖出。':
        "The price {price} is below the plan's target {target}: sold before the target was reached.",
    '确认入账时不等待行情，也没有这次预览时取得的行情': 'Confirming does not wait for quotes, and none were received for this preview',
    '确认入账时不等待行情，预览时取得的行情已超过 {preview_quotes_max_age} 分钟':
        'Confirming does not wait for quotes, and those of the preview are more than {preview_quotes_max_age} '
        'minutes old',
    '确认入账时不等待行情，预览时没有取得 {list}{more} 的行情':
        'Confirming does not wait for quotes, and the preview had none for {list}{more}',
    '入场价': 'entry price',
    '（计划按仓位比例填写时不计算）': ' (not calculated when the plan gives a weight)',
    '（估算：{estimated_reason}）': ' (estimated: {estimated_reason})',
    '启用中的计划不能修改代码、账户或方向；请取消这个计划后重新建立。':
        'The code, account and direction of an active plan cannot be changed; please cancel it and make a new one.',
    '行情未经核实': 'The quote is not verified',
    '（{cause}）': ' ({cause})',
    '无法计算买入后的仓位比例（{reason}），未检查计划仓位 {planned}%。':
        'The weight after this purchase cannot be calculated ({reason}), so the planned {planned}% was not '
        'checked.',
    '（按未经核实的行情估算：{reason}）': ' (estimated from quotes that are not verified: {reason})',
    '{label}过长：最多 {max_number_text} 个字符，例如 "10.5"。':
        '{label} is too long: at most {max_number_text} characters, e.g. "10.5".',
    '{label}请直接写出数字，不支持科学计数法（例如 1e3），例如 "1000"。':
        '{label}: please write out the number, e.g. "1000"; scientific notation (such as 1e3) is not supported.',
    '行情或账本暂时不可用': 'The quotes or the ledger are unavailable for now',
    '暂时无法取得行情': 'No quotes can be received for now',
    '暂时无法计算组合市值': 'The value of the portfolio cannot be calculated for now',
    '按当前行情，买入后该持仓约占组合 {value}%（{scope}），超过计划的 {planned}%{note}。':
        'At current quotes this holding makes up about {value}% of the portfolio after the purchase ({scope}), '
        'more than the planned {planned}%{note}.',
    '（{close_reason}）': ' ({close_reason})',
    '计划 #{id} 已于 {ended_on} 关闭{reason}，之后仍买入 {ticker}。':
        'Plan #{id} ended on {ended_on}{reason}, and {ticker} was bought after that.',
    '计划 #{id} 已于 {ended_on} 取消{reason}，之后仍买入 {ticker}。':
        'Plan #{id} was cancelled on {ended_on}{reason}, and {ticker} was bought after that.',
    '买入 {ticker} 时没有启用中的交易计划。{hint}': 'There was no active trade plan when {ticker} was bought. {hint}',
    ' 等': ' and others',
    # core/portfolio_days.py
    '账本记账之前清仓：当日快照已没有该股价格，按前一次快照价估算，不含手续费':
        "Closed before the ledger began: that day's snapshot has no price for the stock, so the price of the "
        'snapshot before is used, without fees',
    '账本记账之前的变化：按当日快照价估算，不含手续费':
        "A change before the ledger began: estimated at that day's snapshot price, without fees",
    '账本记账之前的变化：没有快照价格，按期初成本价估算，不含手续费':
        'A change before the ledger began: no snapshot price, so estimated at the cost of the opening balance, '
        'without fees',
    '数量、成本和价格按同一比例变化，按拆股或送转处理':
        'Quantity, cost and price changed by the same ratio: treated as a split or bonus shares',
    '数量和成本的变化像拆股，但价格没有相应变化，待核对': 'Quantity and cost changed as in a split, but the price did not; to be checked',
    '数量有变化，但前后快照都没有该股价格，待核对':
        'The quantity changed, but neither snapshot has a price for the stock; to be checked',
    '快照数量变化了 {delta}，账本没有能对上的买卖记录，待核对':
        'The quantity in the snapshots changed by {delta}, and no trade in the ledger matches it; to be checked',
    '快照数量变化了 {delta}，与账本这段时间的买卖记录对不上，待核对':
        'The quantity in the snapshots changed by {delta}, which does not match the trades in the ledger for that '
        'time; to be checked',
    '账本有这笔记录，之后的快照没有相应的数量变化，待核对':
        'The ledger has this entry, but later snapshots show no such change in quantity; to be checked',
    '账本期初的数量与最后一次快照不同，待核对': 'The opening quantity in the ledger differs from the last snapshot; to be checked',
    '账本在 {day} 更正过这笔记录（原价格 {price}）：在那之前的快照，现金仍按更正前的金额':
        'The ledger corrected this entry on {day} (price before: {price}): in snapshots before that day, cash '
        'still has the old amount',
    '{what}这次没有读出来（磁盘读取失败），请稍后重试':
        '{what} could not be read this time (the disk did not answer). Please try again later',
    '{latest} 没有新的成交价（可能停牌或数据源未更新），按 {session} 的收盘价记入':
        'No new trade on {latest} (it may be suspended, or the source was not updated); recorded at the close of '
        '{session}',
    '收盘竞价后没有新的成交时间，按当日最后成交价记入':
        'No newer trade time after the closing auction; recorded at the last price of the day',
    '行情时间 {time}（北京时间）': 'Quote of {time} (Beijing time)',
    '沿用快照 {time}（北京时间）': 'Carried over from the snapshot of {time} (Beijing time)',
    '持仓来自旧版持仓文件，尚未迁移到账本':
        'The holdings come from the earlier holdings files and have not been moved to the ledger yet',
    '汇率 {currency}/CNY：{reason}': '{currency}/CNY exchange rate: {reason}',
    '汇率时间早于最近一个交易时段，按最后取得的汇率换算':
        'The exchange rate is older than the latest trading session; converted at the last rate received',
    '{ticker}：{reason}': '{ticker}: {reason}',
    '每日记录 history.csv ': 'The daily records (history.csv)',
    '快照目录 snapshots ': 'The snapshots folder',
    '{unread} 等快照': 'The snapshots of {unread} and other days',
    '{unread} 的快照': 'The snapshot of {unread}',
    # core/proposals.py
    '演示模式只读：助手的方案不会保存，也不能确认或放弃。':
        'Demo mode is read-only: proposals of the assistant are not saved and cannot be confirmed or dropped.',
    '只能删除已放弃的方案：待确认的请先确认或放弃，已确认的不能删除。':
        'Only dropped proposals can be deleted: confirm or drop pending ones first; confirmed ones cannot be '
        'deleted.',
    '只有已放弃的教训和偏好方案需要删除，其他方案会按期自动清理。':
        'Only dropped proposals of lessons and preferences need deleting; others are cleared by themselves after '
        'a while.',
    '方案不存在或已被清除。请刷新待确认列表。':
        'The proposal does not exist or was cleared. Please refresh the list of pending proposals.',
    '无法生成这项方案的说明，方案未保存。': 'This proposal could not be described, so it was not saved.',
    '这项方案正在应用中，不能在应用过程中再次确认。': 'This proposal is being applied and cannot be confirmed again meanwhile.',
    '未知的方案类型，系统无法处理这项方案。': 'Unknown kind of proposal; it cannot be handled.',
    '方案内容必须是一个对象。': 'The contents of a proposal must be an object.',
    '方案内容未通过校验。': 'The contents of the proposal are not valid.',
    '方案内容过大。': 'The contents of the proposal are too large.',
    '待确认的方案已有 {pending} 条。请先在页面上确认或放弃一部分，再提出新的方案。':
        'There are already {pending} pending proposals. Please confirm or drop some of them first.',
    '这项方案已被放弃，不能再确认。如仍需要，请重新提出。':
        'This proposal was dropped and can no longer be confirmed. If you still need it, please ask for it again.',
    '这项方案已过期，未做任何修改。如仍需要，请重新提出。':
        'This proposal has lapsed; nothing was changed. If you still need it, please ask for it again.',
    '这项方案已经应用，不能放弃。请在对应页面直接修改。':
        'This proposal has been applied and cannot be dropped. Please make the change on the page it belongs to.',
    '方案内容包含无法保存的数据。': 'The proposal contains data that cannot be saved.',
    '这项方案是由该功能的旧版本生成的，现在的版本可能会做不同的修改，因此不能确认。请放弃这项方案，需要时重新提出。':
        'This proposal was made by an earlier version, and the present one might change something else, so it '
        'cannot be confirmed. Please drop it and ask for it again if you need it.',
    '未知的方案状态。可用：pending、applied、rejected、expired。':
        'Unknown state of a proposal. Available: pending, applied, rejected, expired.',
    '未知的方案状态。可用：pending、applied、rejected、expired、all。':
        'Unknown state of a proposal. Available: pending, applied, rejected, expired, all.',
    '应用这项方案时出错，未做任何修改。方案仍在待确认列表中。':
        'Applying this proposal failed; nothing was changed. It is still in the list of pending proposals.',
    '这项方案未能应用。': 'This proposal could not be applied.',
    # core/provider_errors.py
    '数据源出错': 'The source reported an error',
    '数据源响应超时': 'The source did not answer in time',
    '数据源返回的数据无法解析': 'The answer of the source cannot be read',
    # core/routines/brief_commentary.py
    '{name}（{model}）': '{name} ({model})',
    '以下数字未在本轮数据中找到，请核对：{numbers} 等{count}项':
        'These numbers were not found in the data of this answer, please check them: {numbers} and others, '
        '{count} in all',
    '以下数字未在本轮数据中找到，请核对：{numbers}':
        'These numbers were not found in the data of this answer, please check them: {numbers}',
    '模型服务未初始化（助手未配置或未启动），没有生成点评。':
        'The model is not ready (the assistant is not set up or not started), so there is no comment.',
    '模型超过 {seconds} 秒没有回答，没有生成点评。': 'The model did not answer within {seconds} seconds, so there is no comment.',
    '模型调用失败，没有生成点评。': 'The call to the model failed, so there is no comment.',
    '数字核对没有完成，请以简报中的事实为准。': 'The check of the numbers was not completed. Go by the facts in the brief.',
    # core/routines/brief_inputs.py
    '账本': 'Ledger',
    '提醒记录': 'Alert history',
    '交易计划': 'Trade plans',
    '研究笔记': 'Research notes',
    '待确认方案': 'Pending proposals',
    '账本文件已损坏或结构不完整，无法读取': 'The ledger file is damaged or incomplete and cannot be read',
    '账本无法按日期回放': 'The ledger cannot be replayed by date',
    '研究笔记暂时无法读取': 'The research notes cannot be read for now',
    '香港': 'Hong Kong',
    '纽约': 'New York',
    '账本（版本 {revision}）': 'Ledger (revision {revision})',
    '提醒规则': 'Alert rule',
    '教训': 'Lesson',
    '没有价格': 'no price',
    '昨收价（今日尚无成交）': 'previous close, no trade yet today',
    '价格（时间未知）': 'price of unknown time',
    '{place}{session} 收盘价': '{place} {session} close',
    '{session} 收盘价': '{session} close',
    '{place}盘中价': '{place} intraday price',
    '盘中价': 'intraday price',
    '{price} {time}': '{price} {time}',
    '最后价格（{day} {time}，已过期）': 'last price of {day} {time}, stale',
    '最后价格（{time}，已过期）': 'last price of {time}, stale',
    '账本正在写入，未能读到同一版本': 'The ledger is being written, so one consistent state could not be read',
    '（尚未最终确定）': ', not final yet',
    '（延迟）': ', delayed',
    '计划 #{plan_id}': 'plan #{plan_id}',
    '提醒 #{rule_id}': 'alert #{rule_id}',
    # core/routines/briefs.py
    '盘前简报': 'Pre-market brief',
    '盘后简报': 'Post-market brief',
    '已生成：{sections} 个部分，{facts} 项；{quality}':
        'Made: {sections} {sections:section|sections}, {facts} {facts:item|items}; {quality}',
    '生成期间已过 {trading_date} 当日，结果未保存（简报只用当日的数据）':
        '{trading_date} ended while the brief was being made, so it was not saved (a brief uses only data of its '
        'own day)',
    '已生成': 'Made',
    '失败': 'Failed',
    '生成中': 'Being made',
    '等待运行': 'To run',
    '已跳过': 'Skipped',
    '尚未生成': 'Not made yet',
    '未生成': 'Not made',
    '非交易日': 'Not a trading day',
    '演示数据': 'Demo data',
    '{trading_date} 的{title}已生成，点击查看。': 'The brief for {trading_date} is ready ({title}). Click to read it.',
    '{variable} 应为 HH:MM（24 小时制），已按默认 {time} 运行':
        '{variable} must look like HH:MM (24-hour clock); the preset {time} is used',
    '{title}已关闭（{variable}=0），不能生成。': '{title}: switched off ({variable}=0), so it cannot be made.',
    '交易日历未核实（按工作日推算）：{year} 年的 A 股节假日表未收录，{trading_date} 按工作日当作交易日，可能是休市日。':
        'Trading calendar not verified (weekdays only): there is no table of A-share holidays for {year}. '
        '{trading_date} counts as a trading day because it is a weekday; the market may have been closed.',
    '所有数字都有来源且已核实': 'every figure has a source and is verified',
    '演示模式只读，不能生成简报。': 'Demo mode is read-only, so no brief can be made.',
    '{count} 项不可用': '{count} unavailable',
    '{count} 项为估算': '{count} estimated',
    '{count} 项为盘中价（非收盘价）': '{count} at an intraday price (not a close)',
    '演示模式': 'Demo mode',
    '已关闭（{variable}=0）': 'Switched off ({variable}=0)',
    '已过 {trading_date} 当日，不能再用当时的数据生成':
        '{trading_date} is over, so it can no longer be made from the data of that day',
    '{problems}。已保存当前结果': '{problems}. What could be made is saved',
    '没有这种简报。': 'There is no such brief.',
    '日期不存在。': 'This date does not exist.',
    '生成失败': 'It could not be made',
    '{reason}；将于 {when} 自动重试': '{reason}; it will be tried again automatically at {when}',
    '{reason}；不会再自动重试': '{reason}; it will not be tried again automatically',
    '后台调度器未运行，不能生成。': 'The scheduler is not running, so it cannot be made.',
    '{trading_date} 不是 A 股交易日，不生成{title}。':
        '{trading_date} is not an A-share trading day, so there is no brief ({title}).',
    '只能生成当天（交易日）的简报。': 'Only the brief of the current trading day can be made.',
    '演示模式不生成简报，只显示演示数据中已有的简报。': 'Demo mode makes no briefs; it shows only those in the demo data.',
    '{time} 之后才能生成。': 'It can be made only after {time}.',
    '{title}已关闭（{variable}=0）。': '{title}: switched off ({variable}=0).',
    '正在生成。': 'It is being made.',
    '{time} 自动生成。': 'Made automatically at {time}.',
    '今天的简报已经生成。': "Today's brief is made already.",
    '当日没有生成（后端当时可能未运行）。': 'None was made that day (the backend may not have been running).',
    '已到 {time}，等待后台调度器生成。': 'It is past {time}; waiting for the scheduler to make it.',
    '后台调度器未运行：例行任务只在后端运行期间自动执行。': 'The scheduler is not running: daily jobs run only while the backend does.',
    # core/routines/close_snapshot.py
    '收盘快照': 'Snapshot after the close',
    'docs/FULL_GUIDE_CN.md#收盘后自动快照': 'docs/FULL_GUIDE.md#automatic-snapshot-after-the-close',
    '等待{markets}收盘价确定，{time} 后记入': 'Waiting for the final close ({markets}); recorded after {time}',
    '含估算': 'with estimates',
    '含估算：{reason} 等 {count} 项': 'with estimates: {reason} and others, {count} in all',
    '含估算：{reason}': 'with estimates: {reason}',
    '次日 {time}': '{time} the next day',
    '等待{markets}收盘价确定，最晚 {time} 记入': 'Waiting for the final close ({markets}); recorded at {time} at the latest',
    '有 {groups} 组子进程、{processes} 个进程未能确认停止':
        '{groups} {groups:group|groups} of child processes and {processes} {processes:process|processes} may '
        'still be running',
    '引擎报告成功，但没有找到当日快照文件': 'The engine reported success, but the snapshot file of the day was not found',
    '引擎报告成功，但当日{stages}没有完成；重试时会补齐':
        'The engine reported success, but this is not done for the day: {stages}; the next attempt completes it',
    '快照已生成': 'Snapshot made',
    '日报已保存': 'daily report saved',
    '快照之后持仓有变化，未自动重做（可手动运行流水线）':
        'the holdings changed after the snapshot, and it was not made again by itself (you can run the pipeline '
        'by hand)',
    '日报已推送飞书': 'daily report sent to Feishu',
    '快照引擎说收盘价尚未确定，但没有给出有效的确定时间；未生成快照':
        'The snapshot engine says the closes are not final yet but gave no valid time for them; no snapshot was '
        'made',
    '收盘价要到补做期限（{deadline}）之后才确定，未生成快照':
        'The closes are final only after the last time to make up for it ({deadline}); no snapshot was made',
    '模拟行情模式（TRACKER_QUOTE_SOURCE=fake），不运行快照引擎':
        'Simulated quotes (TRACKER_QUOTE_SOURCE=fake): the snapshot engine is not run',
    '此安装不含快照引擎（engine/scripts），例如 Docker 后端镜像。见 {doc}':
        'This installation has no snapshot engine (engine/scripts), as in the Docker image of the backend. See '
        '{doc}',
    '还没有账本，也没有持仓文件，无需快照': 'There is no ledger and no holdings file yet, so no snapshot is needed',
    '{day} 没有生效的持仓：账本在该日及之前没有确认记录，持仓文件也都晚于该日；不会用之后日期的持仓计算':
        'There are no holdings for {day}: the ledger has no confirmed entry up to that day, and all holdings '
        'files are later; holdings of later dates are not used',
    '数据目录中没有引擎配置 config.json。见 {doc}': 'The data folder has no config.json for the engine. See {doc}',
    '快照引擎已结束，但{stray}；重试前请检查这些进程':
        'The snapshot engine has ended, but {stray}; please check these processes before trying again',
    '{day} 没有生效的持仓，未生成快照（不会用其他日期的持仓计算）':
        'There are no holdings for {day}, so no snapshot was made (holdings of other dates are not used)',
    '快照引擎失败（退出码 {code}）': 'The snapshot engine failed (exit code {code})',
    '当日快照已存在': 'The snapshot of the day exists already',
    '当日快照已存在，未重复生成': 'The snapshot of the day exists already and was not made again',
    '飞书推送结果未确认，不会自动重发': 'it is not certain that Feishu received the report; it is not sent again by itself',
    '无法启动快照引擎（详情见服务器日志）': 'The snapshot engine could not be started (details in the server log)',
    '超过 {minutes} 分钟未完成，已终止': 'Not done after {minutes} {minutes:minute|minutes}, so it was stopped',
    '部分持仓没有取得有效价格，未生成快照（不会按 0 计算）':
        'Some holdings have no valid price, so no snapshot was made (they are not counted as 0)',
    '历史记录（history.csv）': 'the history (history.csv)',
    '日报': 'the daily report',
    '已补写当日历史记录': 'the missing history of the day was added',
    '已补生成日报': 'the missing daily report was made',
    '和': ' and ',
    # core/routines/postmarket.py
    '期初余额': 'Opening balance',
    '入金': 'Deposit',
    '出金': 'Withdrawal',
    '账户转账': 'Transfer between accounts',
    '换汇': 'Currency exchange',
    '拆股': 'Split',
    '冲销': 'Reversal',
    '基金估值调整': 'Fund valuation',
    '基金申购': 'Fund purchase',
    '基金赎回': 'Fund redemption',
    '没有交易计划': 'No trade plan',
    '计划结束后仍买入': 'Bought after the plan ended',
    '超出计划入场区间': 'Outside the planned entry range',
    '在止损价以下买入': 'Bought below the stop',
    '超过计划股数': 'More shares than planned',
    '超过计划仓位': 'Larger position than planned',
    '仓位无法核对': 'Position could not be checked',
    '低于止损价卖出': 'Sold below the stop',
    '未到目标价卖出': 'Sold before the target',
    '成交价无法对照计划价格': 'Trade price cannot be compared with the plan',
    '多个计划同时启用': 'Several active plans at once',
    '建仓': 'opens a position',
    '加仓': 'adds to a position',
    '减仓': 'reduces a position',
    '清仓': 'closes a position',
    '无计划': 'no plan',
    '今日成交': 'Trades today',
    '计划核对': 'Check against plans',
    '成交 {count} 笔：偏离计划 {deviated} 笔，按计划 {followed} 笔':
        'Of {count} {count:trade|trades}, {deviated} off the plan and {followed} as planned',
    '今日贡献': "Today's contributions",
    '与今日页同一算法：价格变动和交易费用，不含分红、单独费用、汇率变动和基金估值。':
        'Worked out as on the Today page: price moves and trading fees, without dividends, fees recorded on their '
        'own, exchange rate moves and changes of fund values.',
    '今日触发的提醒': 'Alerts fired today',
    '最新的在前。看过通知不等于处理了提醒。': 'Newest first. Having read a notification does not mean the alert was dealt with.',
    '价格未经核实': 'price not verified',
    '{count} 笔（买入 {buys}，卖出 {sells}）': '{count} {count:trade|trades} ({buys} bought, {sells} sold)',
    '，没有计划的卖出 {count} 笔': ', {count} {count:sale|sales} without a plan',
    '，未核对 {count} 笔': ', {count} not checked',
    '{kind} {name} {quantity} 股 @ {price}': '{kind} {name}, {quantity} shares @ {price}',
    '不可用：{reason}': 'Unavailable: {reason}',
    '{market}在生成时（北京时间 {time}）仍在交易，这些行是盘中价，不是收盘价，合计因此为估算。':
        '{market}: still trading when this was made ({time} Beijing time). These rows use intraday prices, not '
        'closes, so the total is an estimate.',
    '{market}的收盘价在生成时尚未最终确定（{place} {days}，交易所在收盘后数分钟才发布官方收盘价），这些行按当时看到的价格计算，为估算。':
        '{market}: the closes were not final when this was made ({place} {days}; the exchange publishes the '
        'official close some minutes after the end of trading). These rows use the price seen at that time and '
        'are estimates.',
    '合计含未经核实的行情或汇率，为估算。': 'The total has quotes or exchange rates that are not verified, so it is an estimate.',
    '换算成人民币用的汇率写在每一行。': 'The exchange rate used for CNY is given in each row.',
    '价格已过期': 'price stale',
    '收盘价尚未最终确定': 'close not final yet',
    '越过止损或目标的持仓': 'Holdings past a stop or target',
    '越过止损或目标': 'Past a stop or target',
    '{names} 没有可用行情，无法判断': 'no usable quote for {names}, so it cannot be told',
    '待确认的教训': 'Lessons to confirm',
    '待确认教训': 'Lessons to confirm',
    '收盘快照：{status}（{summary}）': 'Snapshot after the close: {status} ({summary})',
    '收盘快照：{status}': 'Snapshot after the close: {status}',
    '止损和目标暂时无法读取': 'The stops and targets cannot be read for now',
    '提醒记录暂时无法读取': 'The alert history cannot be read for now',
    '待确认方案暂时无法读取': 'The pending proposals cannot be read for now',
    '今日没有已确认的成交': 'No confirmed trade today',
    '账本还没有已确认的数据': 'The ledger has no confirmed data yet',
    '账本（版本 {revision}）中日期为 {day}、已确认且当日仍有效的记录（日期更晚的记录和冲销不计入）；美股按纽约当地日期记账。':
        'Entries of the ledger (revision {revision}) dated {day}, confirmed and still valid that day (entries and '
        'reversals of later dates are left out). US trades are booked by the date in New York.',
    '账本不可用': 'The ledger is unavailable',
    '偏离计划的成交': 'Trades off the plan',
    '成交确认入账时与当时的交易计划对照的结果；偏离只是提醒，不影响账本。':
        'Each trade is compared with the plans of the time when it was booked. A difference is only pointed out; '
        'it does not affect the ledger.',
    '纽约时间 {time}': '{time} New York time',
    '纽约时间': 'New York time',
    '{price}，延迟，非收盘价': '{price}, delayed, not a close',
    '{price}，非收盘价': '{price}, not a close',
    '，{time} 收盘': ', the market closes at {time}',
    '{price}，已过期，非收盘价': '{price}, stale, not a close',
    '{place}昨收价，{day} 尚无成交': '{place} previous close, no trade yet on {day}',
    '{place}价格时间未知': '{place} price of unknown time',
    '账本在该日还没有已确认的持仓': 'The ledger has no confirmed holdings for that day',
    '部分持仓的当日盈亏不可用': 'The day profit of some holdings is unavailable',
    '{amount}（{percent}%）': '{amount} ({percent}%)',
    '{market}按{place} {days} 的收盘价计算。': '{market}: valued at the close of {days} in {place}.',
    '今日触发': 'Fired today',
    '不可用：{reason}；其余持仓中已越过 {count} 项':
        'Unavailable: {reason}; of the other holdings, {count} {count:level is|levels are} passed',
    '{count} 只持仓{problem}，未能核对': '{count} {count:holding|holdings} could not be checked, {problem}',
    '{count} 项（{reason}：{names}）': '{count} {count:item|items} ({reason}: {names})',
    '启用中的止损/目标提醒和交易计划，按上市品种和适用账户对应到持仓，按最新价判断。':
        'Enabled stop and target alerts and active trade plans, matched to holdings by listing and account and '
        'judged by the latest price.',
    '收盘快照：今天没有运行记录': 'Snapshot after the close: no run recorded today',
    '交易计划核对暂时无法读取': 'The check against the trade plans cannot be read for now',
    '{kind} {name}': '{kind} {name}',
    '其他账本记录': 'Other ledger entries',
    '{trade}：{deviation}': '{trade}: {deviation}',
    '{trade}：{relation}，计划 #{plan_id}': '{trade}: {relation}, plan #{plan_id}',
    '按计划执行': 'As planned',
    '没有计划的卖出': 'Sales without a plan',
    '卖出时这只股票没有启用中的交易计划（不算偏离，也不算按计划）':
        'The stock had no active trade plan when it was sold (neither off a plan nor as planned)',
    '未核对': 'Not checked',
    '确认这些成交时还没有任何交易计划，或计划检查没有运行':
        'There was no trade plan at all when these trades were confirmed, or the check did not run',
    '{name}（{account}）': '{name} ({account})',
    '含{markets}盘中价（非收盘价）': 'with intraday prices, not closes ({markets})',
    '，含盘中价，收盘后会变': ', with intraday prices; it changes until the close',
    '今日盈亏合计': 'Day profit in total',
    '{count} 条；{read}': '{count} {count:alert|alerts}; {read}',
    '今日没有触发提醒': 'No alert fired today',
    '{count} 项': '{count} {count:item|items}',
    '没有持仓越过止损或目标': 'No holding is past a stop or target',
    '收盘快照：状态暂时无法读取': 'Snapshot after the close: its state cannot be read for now',
    '今日估值暂时无法计算': "Today's valuation cannot be worked out for now",
    '{quantity} 股 × {price} = {amount}，费用 {fee}，{account}':
        '{quantity} shares × {price} = {amount}, fee {fee}, {account}',
    '{quantity} 股 × {price} = {amount}，费用 {fee}': '{quantity} shares × {price} = {amount}, fee {fee}',
    '今日没有成交，无需核对': 'No trades today, so nothing to check',
    '收盘': 'close',
    '汇率 {rate}': 'exchange rate {rate}',
    '今日盈亏': 'Day profit',
    '（今日清仓）': ' (sold out today)',
    '缺少 {currency} 汇率（{reason}）': 'the {currency} exchange rate is missing ({reason})',
    '当日盈亏不可用': 'Day profit unavailable',
    '{amount}；人民币金额不可用：{reason}': '{amount}; amount in CNY unavailable: {reason}',
    '{amount}（{detail}）': '{amount} ({detail})',
    '{count} 条等你核对': '{count} {count:lesson|lessons} waiting for your review',
    '没有': 'None',
    '{place}最后价格': '{place} last price',
    '本交易日': 'this trading day',
    '{price}，收盘后会变': '{price}; it changes until the close',
    # core/routines/premarket.py
    '模拟行情模式（TRACKER_QUOTE_SOURCE=fake）不联网查询公告与新闻':
        'simulated quotes (TRACKER_QUOTE_SOURCE=fake) do not look up announcements and news on the network',
    'A股指数': 'A-share indices',
    '港股指数': 'Hong Kong indices',
    '美股指数': 'US indices',
    '最近触发的提醒': 'Alerts fired recently',
    '上一交易日（{day}）以来触发的提醒（最新的在前，最多列 {most} 条），以及更早触发、规则仍处于触发状态（价格或仓位尚未回到止损、目标或上限之内）的提醒。看过通知不等于处理了提醒：每条都标明通知是否已读。':
        'Alerts fired since the last trading day ({day}), newest first and at most {most} of them, and earlier '
        'ones whose rule is still in its fired state (the price or weight is not back within the stop, target or '
        'limit). Having read a notification does not mean the alert was dealt with; each one says whether its '
        'notification was read.',
    '通知已读': 'notification read',
    '通知未读': 'notification unread',
    '通知已读状态未知': 'unknown whether read',
    '共 {total} 条，只列出最新的 {listed} 条。': 'There are {total}; only the newest {listed} are listed.',
    '公告与新闻': 'Announcements and news',
    'A 股持仓自上一交易日（{date}）收盘以来的公告和新闻标题；公告按发布日期（含 {day} 当天）。标题是第三方网站的原文，仅供查阅。数据源没有返回不代表没有发生相关事件。':
        'Headlines of announcements and news on A-share holdings since the close of the last trading day '
        '({date}); announcements by the date of publication, {day} included. Headlines are the original words of '
        'other websites, for reference only. That the source sent nothing does not mean that nothing happened.',
    '自选暂时无法读取': 'The watchlist cannot be read for now',
    '交易计划暂时无法读取': 'The trade plans cannot be read for now',
    '隔夜与上一交易日行情': 'Overnight and last session',
    '盘前的最新价是上一交易时段的收盘价。': 'Before the opening, the latest price is the close of the last session.',
    '来源：启用中的止损/目标提醒和启用中的交易计划，按上市品种（不论代码写法）和它们适用的账户对应到持仓，同一账户同一价格只列一次。百分比 = 价格到止损或目标的距离 ÷ 最新价；负数表示已越过。':
        'From enabled stop and target alerts and active trade plans, matched to holdings by listing (however the '
        'code is written) and by the account they apply to; the same price in the same account is listed once. '
        'Percentage = distance from the price to the stop or target ÷ latest price; a negative one means it is '
        'passed.',
    '止损与目标距离': 'Distance to stops and targets',
    '到期复查': 'Reviews due',
    '上一交易日以来没有触发提醒，也没有仍处于触发状态的提醒':
        'No alert fired since the last trading day, and none is still in its fired state',
    '其中 {unread} 条通知未读': '{unread} {unread:notification|notifications} unread',
    '通知都已读': 'all notifications read',
    '{name} {kind}': '{name}: {kind}',
    '待确认': 'To confirm',
    '公告与新闻数据源只支持 A 股': 'The source of announcements and news covers A-shares only',
    '数据源不可用：{reason}': 'Source unavailable: {reason}',
    '只查询了前 {count} 只持仓。': 'Only the first {count} holdings were looked up.',
    '账本待确认记录暂时无法读取': 'The pending ledger entries cannot be read for now',
    '账本的待确认记录暂时无法读取': 'The pending entries of the ledger cannot be read for now',
    '生成时市场已开盘，最新价是盘中价，不是收盘价。':
        'The markets were open when this was made: the latest prices are intraday prices, not closes.',
    '生成时部分市场已开盘：这些品种的最新价是盘中价，其余是上一交易时段的收盘价；每行写明价格的性质。':
        'Some markets were open when this was made: there the latest prices are intraday prices, elsewhere the '
        'closes of the last session. Each row says which.',
    '今天到期': 'due today',
    '已过 {days} 天': '{days} {days:day|days} overdue',
    '启用中或草稿状态的交易计划和研究笔记，复查日在最近 {days} 天内（含今天）。':
        'Active or draft trade plans and research notes whose review date is within the last {days} days, today '
        'included.',
    '{count} 条：上一交易日（{day}）以来触发 {fired} 条，更早触发、仍处于触发状态 {older} 条；{read}':
        '{count} {count:alert|alerts}: {fired} fired since the last trading day ({day}), {older} fired earlier '
        'and still in the fired state; {read}',
    '{count} 条：上一交易日（{day}）以来触发 {fired} 条；{read}':
        '{count} {count:alert|alerts}: {fired} fired since the last trading day ({day}); {read}',
    '{time} {text}': '{time} {text}',
    '{text}（{state}）': '{text} ({state})',
    '仍处于触发状态（{since} 触发；提醒记录中已没有这条触发记录）':
        'Still in its fired state (fired {since}; the alert history no longer has this alert)',
    '仍处于触发状态（触发；提醒记录中已没有这条触发记录）': 'Still in its fired state (the alert history no longer has this alert)',
    '只算生成时已经存在、仍可确认的方案（全部计入，包括账本还没有任何记录时的期初余额预览）。':
        'Only proposals that existed when this was made and can still be confirmed. All of them are counted, also '
        'the preview of an opening balance while the ledger has no entries.',
    '未查询公告与新闻': 'announcements and news were not looked up',
    '行情全部不可用': 'All quotes are unavailable',
    '{market} {day} 休市': '{market}: closed on {day}',
    '{close} 点 {change}（{phrase}）': '{close} points {change} ({phrase})',
    '{close} 点（{phrase}；缺少前收盘价，涨跌幅不可用）':
        '{close} points ({phrase}; the previous close is missing, so the change is unavailable)',
    '{name} 止损 {price}': '{name} stop {price}',
    '{name} 目标 {price}': '{name} target {price}',
    '（{origin}）': ' ({origin})',
    '未设止损或目标': 'No stop or target set',
    '持仓与自选': 'Holdings and watchlist',
    '没有持仓，也没有自选': 'No holdings and nothing in the watchlist',
    '计划 #{plan_id} {name}': 'Plan #{plan_id} {name}',
    '复查日 {day}（{due}，{status}）：{thesis}': 'Review date {day} ({due}, {status}): {thesis}',
    '研究笔记 {name}': 'Research note {name}',
    '复查日 {day}（{due}）：{thesis}': 'Review date {day} ({due}): {thesis}',
    '{kind} {count}': '{kind}: {count}',
    '待确认账本记录': 'Pending ledger entries',
    '港股、美股持仓': 'Hong Kong and US holdings',
    '未查询：{reason}（{names}）': 'Not looked up: {reason} ({names})',
    '{name} 公告': '{name}: announcements',
    '自 {day} 收盘以来数据源没有返回公告': 'The source sent no announcements since the close of {day}',
    '{name} 新闻': '{name}: news',
    '自 {day} 收盘以来数据源没有返回新闻': 'The source sent no news since the close of {day}',
    '{count} 条（自 {day} 收盘）': '{count} {count:headline|headlines} (since the close of {day})',
    '账本不可用：{reason}。持仓、成交和盈亏部分为不可用，稍后自动重试。':
        'The ledger is unavailable: {reason}. Holdings, trades and profit are unavailable here; another attempt '
        'follows automatically.',
    '账本在 {day} 还没有已确认的数据，持仓相关部分为空。':
        'The ledger has no confirmed data for {day}, so everything about holdings is empty.',
    '账户 {accounts} 按日期回放不成立，已提前计入日期较晚的冲销记录（与今日页相同）。':
        'Replayed by date, the entries of {accounts} do not add up, so reversals of a later date are counted '
        'already (as on the Today page).',
    '账本中有 {count} 笔日期晚于 {day} 的记录，本简报不计入。':
        'The ledger has {count} {count:entry|entries} dated after {day}; this brief leaves {count:it|them} out.',
    '；{day} 没有新的收盘价（可能休市或数据未更新）':
        '; no new close for {day} (the market may have been closed, or the data is not updated)',
    '{reason}（{indices}）': '{reason} ({indices})',
    '指数行情全部不可用': 'All index quotes are unavailable',
    '{phrase} {price}，已低于止损（{percent}%）{origin}':
        'At {price} ({phrase}), already below the stop ({percent}%){origin}',
    '{phrase} {price}，距止损还有 {percent}%{origin}': 'At {price} ({phrase}), {percent}% to the stop{origin}',
    '{phrase} {price}，已达到或高于目标（{percent}%）{origin}':
        'At {price} ({phrase}), at or above the target ({percent}%){origin}',
    '{phrase} {price}，距目标还有 {percent}%{origin}': 'At {price} ({phrase}), {percent}% to the target{origin}',
    '止损与目标': 'Stops and targets',
    '数据缺失': 'Missing data',
    '没有到期的复查': 'No review is due',
    '交易计划、研究笔记': 'Trade plans, research notes',
    '{count} 项（{kinds}）': '{count} {count:item|items} ({kinds})',
    '没有待确认的方案': 'No pending proposals',
    '{count} 个预览尚未确认入账': '{count} {count:preview|previews} not confirmed yet',
    '不可用：{reason}，不知道要查询哪些持仓': 'Unavailable: {reason}, so it is not known which holdings to look up',
    '没有持仓，不查询公告与新闻': 'No holdings, so no announcements and news were looked up',
    '{market}最近一个交易时段是{place} {latest}，{expected} 没有新数据（可能休市）':
        '{market}: the latest session is that of {latest} in {place}; no new data for {expected} (the market may '
        'have been closed)',
    '{market}最近一个交易时段是 {latest}，{expected} 没有新数据（可能休市）':
        '{market}: the latest session is that of {latest}; no new data for {expected} (the market may have been '
        'closed)',
    '{market}：{place}{latest} 交易时段': '{market}: session of {latest} in {place}',
    '{market}：{latest} 交易时段': '{market}: session of {latest}',
    '仍处于触发状态': 'still in its fired state',
    '数据源超时（{seconds} 秒）': 'The source did not answer within {seconds} seconds',
    # core/routines/scheduler.py
    '运行被中断：后端在运行期间停止': 'Interrupted: the backend stopped during the run',
    '已请求手动运行': 'A run was requested by hand',
    '等待中': 'Waiting',
    '运行中': 'Running',
    '已完成': 'Done',
    '演示模式：例行任务不运行，也不写入任何记录；页面显示的是演示数据。':
        'Demo mode: daily jobs do not run and nothing is recorded; the page shows demo data.',
    '已过补做期限（{deadline}），未再运行；上次结果：{before}':
        'Too late to make up for it ({deadline}), so it was not run again; last result: {before}',
    '已过补做期限（{deadline}），未再运行': 'Too late to make up for it ({deadline}), so it was not run again',
    '内部错误（运行结果无效）': 'Internal error (the run gave no valid result)',
    '已过自动补做的期限，不会再自动重试。': 'It is too late to make up for it, so it is not tried again automatically.',
    '不会再自动重试；问题解决后可手动重试。':
        'It is not tried again automatically; once the problem is solved, you can run it by hand.',
    '{title}未完成': '{title}: not completed',
    '{trading_date} 的{title}尝试 {attempts} 次后仍未完成：{summary}。{ending}':
        '{title} of {trading_date} was not completed after {attempts} {attempts:attempt|attempts}: {summary}. '
        '{ending}',
    '演示模式只读，例行任务不会运行。': 'Demo mode is read-only; daily jobs do not run.',
    '今天不运行{title}（非交易日）。': '{title}: does not run today (not a trading day).',
    '还没到{title}的运行时间（{time} 之后）。': '{title}: it is too early, this runs after {time}.',
    '后台调度器未运行：例行任务只在后端运行期间自动执行，研究模式（TRACKER_LAB_ONLY=1）不运行。':
        'The scheduler is not running: daily jobs run only while the backend does, and not in research mode '
        '(TRACKER_LAB_ONLY=1).',
    '内部错误：{error}': 'Internal error: {error}',
    '{summary}；但已过补做期限（{deadline}）': '{summary}; but it is too late to make up for it ({deadline})',
    '{title}正在运行，请稍后查看结果。': '{title}: running now, please look at the result in a moment.',
    '无法读取状态': 'State cannot be read',
    '结果未能保存': 'The result could not be saved',
    '今天的{title}已经完成，无需再次运行。': '{title}: done for today, there is no need to run it again.',
    # core/setup_checks.py
    '研究模式（TRACKER_LAB_ONLY=1）只有研究工作台和设置，不使用账本。':
        'Research mode (TRACKER_LAB_ONLY=1) has only the research lab and the settings and does not use the '
        'ledger.',
    '账户与期初余额': 'Accounts and opening balance',
    '旧版持仓文件': 'Earlier holdings files',
    '账户费率': 'Fee rates of the accounts',
    '依次使用{list}，前一个取不到价格时问下一个': 'asks {list} in this order, the next one when there is no price',
    '行情源': 'Quote sources',
    '价格提醒监控': 'Price alert monitor',
    '每日例行任务': 'Daily jobs',
    '通知渠道': 'Ways to notify you',
    'AI 助手（可选）': 'AI assistant (optional)',
    '对话助手、简报的模型点评和截图识别需要它；记账、行情和提醒不需要。':
        'The assistant, the comments in the brief and reading screenshots need it; the ledger, quotes and alerts '
        'do not.',
    '还没有期初余额：新建账户、导入券商文件或迁移旧版持仓后，今日页才会显示持仓。':
        'No opening balance yet: create an account, import a broker file or move earlier holdings, and the Today '
        'page shows your holdings.',
    '发现 {files}，还没有迁移到账本。': '{files} found, not moved to the ledger yet.',
    '还没有核对：{list}{extra}。未核对的账户按预设（佣金万2.5、最低 5 元）估算。':
        'Not checked yet: {list}{extra}. Accounts not checked are estimated with the preset (commission 0.025%, '
        'at least 5 CNY).',
    '只用{shown}': 'asks only {shown}',
    '行情源暂时取不到 {ticker} 的价格：{reason}。今日页会把缺价的持仓标为不可用（{order}）。':
        'The quote sources have no price for {ticker} for now: {reason}. The Today page marks holdings without a '
        'price as unavailable ({order}).',
    '没有运行：监控随后端启动，只在后端运行期间检查规则。':
        'Not running: the monitor starts with the backend and checks the rules only while it runs.',
    '收盘快照 {due_time} {extra}': 'snapshot after the close {due_time} {extra}',
    '调度器运行中。{summary}。': 'The scheduler is running. {summary}.',
    '站内通知（右上角铃铛）始终可用；没有配置外部推送（可选，飞书推送见 docs/FEISHU_WORKBENCH.md）。':
        'Notifications in the app (the bell at the top right) always work; no other channel is set up (optional; '
        'for Feishu see docs/FEISHU_WORKBENCH.md).',
    '{text}。{needs}': '{text}. {needs}',
    '已有期初余额：{names}（账本版本 {revision}）。': 'There is an opening balance: {names} (ledger revision {revision}).',
    '设置期初': 'Set the opening balance',
    '没有发现旧版持仓文件，无需迁移。': 'No earlier holdings files found; there is nothing to move.',
    '发现 {files}，其中的账户都已在账本中，无需迁移；原文件保持不变，不再读取。':
        '{files} found; all accounts in them are in the ledger already, so there is nothing to move. The files '
        'stay as they are and are not read again.',
    '还没有迁移：{rest}。账本已经启用，旧文件不会再被读取；需要时可以把这些账户迁移到账本。':
        'Not moved yet: {rest}. The ledger is in use and the earlier files are not read any more; you can move '
        'these accounts to the ledger if you need them.',
    '预览迁移': 'Preview the move',
    '建立账户后，核对它的费率：记一笔会按费率预填费用估算。':
        'Once you have an account, check its fee rates: the fee of a new entry is estimated from them.',
    '{count} 个账户的费率都已核对保存。': 'The fee rates of {count} {count:account are|accounts are all} checked and saved.',
    '核对费率': 'Check the fee rates',
    '演示模式使用虚构行情（fake_quotes.json），不连接真实行情源。':
        'Demo mode uses fictional quotes (fake_quotes.json) and does not connect to real sources.',
    '使用模拟行情（TRACKER_QUOTE_SOURCE=fake）：读取 fake_quotes.json，不连接真实行情源。':
        'Simulated quotes (TRACKER_QUOTE_SOURCE=fake): read from fake_quotes.json, without connecting to real '
        'sources.',
    '这次没有检查行情源。': 'The quote sources were not checked this time.',
    '{source}可用：{ticker} 的行情时间 {quote_time}（{order}）。':
        '{source} works: the quote of {ticker} is from {quote_time} ({order}).',
    '只用其中一个行情源时（eastmoney、tencent 或 yahoo，写一个）':
        'To use only one source (eastmoney, tencent or yahoo; write one)',
    '演示模式不运行提醒监控。': 'Demo mode does not run the alert monitor.',
    '已关闭（{env_enabled}=0）：提醒规则不会被检查。': 'Switched off ({env_enabled}=0): the alert rules are not checked.',
    '运行中：只在交易时段检查已启用的规则；后端关闭时不会提醒。':
        'Running: enabled rules are checked only in trading hours; there are no alerts when the backend is '
        'stopped.',
    '启动后端（make start）后自动运行': 'Starts with the backend (make start)',
    '{titles} {time} {extra}': '{titles} {time} {extra}',
    '演示模式不运行例行任务。设置：{summary}。': 'Demo mode does not run daily jobs. Settings: {summary}.',
    '后台调度器没有运行：例行任务只在后端运行期间执行。设置：{summary}。':
        'The scheduler is not running: daily jobs run only while the backend does. Settings: {summary}.',
    '修改时间或开关：写在仓库根目录的 .env，然后重启后端':
        'To change times or switches: write them into .env in the root folder of the repository, then restart the '
        'backend',
    '推送渠道 {list}': 'channel {list}',
    '收盘日报推送到飞书': 'the daily report after the close goes to Feishu',
    '站内通知（右上角铃铛）始终可用；另外已配置：{list}。':
        'Notifications in the app (the bell at the top right) always work; also set up: {list}.',
    '{text}。': '{text}.',
    '设置模型': 'Set the model',
    ' 等 {count} 个': ' and others, {count} in all',
    '查看账本': 'See the ledger',
    '发现 {files}，暂时读不到账本，无法确认是否已迁移。':
        '{files} found, but the ledger cannot be read for now, so it cannot be said whether they were moved.',
    '已迁移到账本（{accounts}，期初日期 {date}）；原文件保持不变，不再读取。':
        'Moved to the ledger ({accounts}, opening date {date}); the files stay as they are and are not read again.',
    '迁移旧版持仓': 'Move earlier holdings',
    '设置费率': 'Set the fee rates',
    '修改费率': 'Change the fee rates',
    '改用真实行情：去掉这一行后重启后端': 'To use real quotes: remove this line and restart the backend',
    '行情源在 {quote_probe_seconds} 秒内没有回应。检查网络或代理后刷新这一项。':
        'The quote sources did not answer within {quote_probe_seconds} seconds. Check the network or proxy, then '
        'refresh this item.',
    '行情源检查出错。请稍后刷新这一项。': 'Checking the quote sources failed. Please refresh this item later.',
    '打开监控：删掉这一行或改为 1，然后重启后端':
        'To switch the monitor on: delete this line or set it to 1, then restart the backend',
    '查看提醒': 'See the alerts',
    '启动后端（make start）；时间和开关写在仓库根目录的 .env':
        'Start the backend (make start); times and switches go into .env in the root folder of the repository',
    '修改模型': 'Change the model',
    '暂时无法检查这一项，请稍后刷新。': 'This cannot be checked for now; please refresh later.',
    '请稍后重试': 'please try again later',
    '（共 {count} 个日期）': ' ({count} dates)',
    '（{list}）': ' ({list})',
    '东方财富或腾讯只能经代理访问时，写入需要的那一行':
        'If Eastmoney or Tencent can only be reached through a proxy, write the line you need',
    '没有返回价格': 'no price was sent',
    '开': 'on',
    '关': 'off',
    # core/trade_review.py
    '可能有拆分，待核对': 'There may have been a split; to be checked',
    '买卖记录加起来和现在的持股数量对不上，待核对': 'The trades do not add up to the shares held now; to be checked',
    '起点那天的持仓后来在账本里更正过，数量对不上，待核对':
        'The holding of the first day was corrected in the ledger later, and the quantity does not add up; to be '
        'checked',
    '账户「{account}」在 {day} 之后没有记录，不知道后来的情况':
        'The account “{account}” has no records after {day}, so it is not known what happened next',
    '起点 {day} 的快照没有这只股票的价格': 'The snapshot of the first day ({day}) has no price for this stock',
    '起点 {day} 的快照没有 {currency} 汇率': 'The snapshot of the first day ({day}) has no {currency} exchange rate',
    '还没有每日快照，不知道期初那天的价格': 'There is no daily snapshot yet, so the price of the first day is not known',
    '第一份快照之前就有买卖，不知道期初那天的价格':
        'There were trades before the first snapshot, so the price of the first day is not known',
    '{day} 的成交没有那几天的 {currency} 汇率':
        'There is no {currency} exchange rate for the days around the trade of {day}',
    '快照的现金或持仓和账本对不上，有成交算在哪一天无法确定':
        'Cash or holdings of the snapshots do not match the ledger, so the day of some trades is not certain',
    '现价或汇率未经核实': 'The current price or exchange rate is not verified',
    '没有可用的现价：{reason}': 'No usable current price: {reason}',
    '没有可用的 {currency} 汇率': 'No usable {currency} exchange rate',
    '没有一只股票可以比较，原因见各股票': 'No stock can be compared; see the reason for each of them',
    '这段时间没有股票持仓，也没有买卖': 'There were no stock holdings or trades in this period',
    '还没有账本记录或每日快照': 'There are no ledger entries or daily snapshots yet',
    '你的记录里没有这只股票': 'Your records do not have this stock',
    '{day} 没有日线，无法核对那天的成交价':
        'There is no daily candle for {day}, so the price of the trade of that day cannot be checked',
    '{day} 的{what} {price} 不在当天日线的 {low} 至 {high} 之内':
        "The {what} of {day}, {price}, lies outside that day's range of {low} to {high}",
    '，这样的快照有 {count} 天': ', as on {count} such days',
    '。可能是日期或价格记错、日线的复权口径不同，或账本少了一次拆分，先不给出比较':
        '. The date or price may be wrong, the daily prices may be adjusted differently, or the ledger may lack a '
        'split; no comparison is given for now',
    '{day} 的日线有跳空，账本没有对应的拆分记录，先不给出比较':
        'The daily prices have a gap on {day} and the ledger has no split for it; no comparison is given for now',
    '账本在 {day} 记了 1 股变 {ratio} 股，那几天的日线没有相应的变化，先不给出比较':
        'The ledger has a split on {day} ({ratio} shares for each), but the daily prices of those days do not '
        'change to match; no comparison is given for now',
    '{day} 及之前没有日线，不知道起点那天的价格':
        'There are no daily prices for {day} and before, so the price of the first day is not known',
    '{day} 之前的日线这次没有取到，请稍后重试':
        'The daily prices before {day} were not received this time; please try again later',
    '成交日的收盘价还没有，暂不计入比较':
        'The close of the day of the trade is not there yet; it is not part of the comparison for now',
    '第一次买入在 {day}，那天的收盘价还没有': 'The first purchase was on {day}, and the close of that day is not there yet',
    '卖出和买回之间有拆分，买回部分按卖出时的股数和价格折算':
        'There was a split between selling and buying back; the part bought back is converted to the shares and '
        'price of the sale',
    '指数日线还在读取，稍后再看': 'The daily prices of the index are still being read; look again in a moment',
    '{day} 的成交按 {other} 的汇率折算': 'The trade of {day} is converted at the exchange rate of {other}',
    '有成交按别的日子的汇率折算': 'Some trades are converted at the exchange rate of another day',
    '第一次买入': 'the first purchase',
    '第一份持仓快照里已经有': 'already held in the first snapshot',
    '账本期初已经有': 'already held at the opening of the ledger',
    '没有名为「{account}」的账户': 'There is no account named “{account}”',
    '{day}：{reason}': '{day}: {reason}',
    '{seen} 到 {seen2} 的价格相差太大，{split_suspected}':
        'The prices of {seen} and {seen2} are too far apart. {split_suspected}',
    '{count} 笔成交按每日快照估算': '{count} {count:trade is|trades are} estimated from daily snapshots',
    '{unread} 等 {count} 天的快照这次没有读出来，请稍后重试':
        'The snapshots of {count} days ({unread} and others) could not be read this time; please try again later',
    '起点 {day} 的价格是估算': 'The price of the first day ({day}) is an estimate',
    '快照价格': 'snapshot price',
    '{reason}，请稍后重试': '{reason}; please try again later',
    '账本的记录无法重放，请先在流水页检查':
        'The entries of the ledger cannot be replayed; please check them on the entries page first',
    '估算成交价': 'estimated price',
    '成交价': 'price',
    '{guessed} 笔成交来自账本之前的每日快照：按快照价估算，没有手续费，日期可能差一个交易日':
        '{guessed} {guessed:trade comes|trades come} from the daily snapshots before the ledger: estimated at '
        'snapshot prices, without fees; the date may be off by one trading day',
    '{day} 时已经持有，之前何时买入、花了多少没有记录，所以从当天收盘价算起，和持仓页的总盈亏不会相等':
        'Already held on {day}. When it was bought before that, and for how much, is not recorded, so the count '
        "starts at that day's close and will not equal the total profit on the holdings page",
    '只有 {sells} 次卖出，样本太少，只供回看':
        'Only {sells} {sells:sale|sales}: too few to conclude anything, just for looking back',
    '假如没卖，卖掉的股份还会收到的分红没有计入「一直没卖」':
        '“Never sold” leaves out the dividends the shares sold would still have received',
    '其中 {trades} 笔估算成交用的是这样的价格': '{trades} estimated {trades:trade uses|trades use} such a price',
    '不影响买卖价格': 'the prices of the trades are not affected',
    '有 {offset} 天的旧快照价格来自前后一个交易日，{used}':
        '{offset} earlier {offset:snapshot has|snapshots have} prices from the trading day before or after; {used}',
    '{day} 的快照价格 {price} 和当天及前后一个交易日的日线都对不上，没有用它计算':
        "The snapshot price of {day}, {price}, matches neither that day's candle nor the ones before and after, "
        'so it was not used',
    '只有 {count} 个交易日，时间太短，结果随时会变':
        'Only {count} trading {count:day|days}: too short, and the result can change at any time',
    '{late} 笔成交在 {last_date} 之后，等当天收盘价有了再计入':
        '{late} {late:trade is|trades are} after {last_date} and {late:counts|count} once the close of the day is '
        'there',
    '指数为价格指数，不含股息': 'The index is a price index, without dividends',
    '没有指数的比较：{problem}': 'No comparison with the index: {problem}',
    '演示数据：日线为虚构': 'Demo data: the daily prices are fictional',
    '这笔成交和日线对不上': 'This trade does not fit the daily prices',
    '有的卖出金额超过了指数部分当时的市值，超出的部分没有从指数里取出':
        'Some sales were worth more than the index part at the time; the excess was not taken out of the index',
    '每日快照': 'Daily snapshots',
    '{unverified_now}：{estimated}': '{unverified_now}: {estimated}',
    '指数日线比股票的少几天': 'the index has fewer days than the stock',
    # core/watchlist.py
    '持仓暂时读不到（{reason}），“是否持有”不可用':
        'The holdings cannot be read for now ({reason}), so “held or not” is unavailable',
    '持仓暂时读不到（{reason}），无法核对代码的写法，请稍后再试。':
        'The holdings cannot be read for now ({reason}), so the spelling of the code cannot be checked; please '
        'try again later.',
    '把 {label} 加入自选': 'Add {label} to the watchlist',
    '账本无法回放': 'the ledger cannot be replayed',
    '自选中没有这个代码。请刷新列表。': 'This code is not in the watchlist. Please refresh the list.',
    '，备注：{note}': ', note: {note}',
    '。只是关注，不会下单。': '. Only to follow it; nothing is ordered.',
    '请填写代码，例如 SHA:600519、SHE:000001、HKG:00700、NASDAQ:AAPL 或 IDX:000300。':
        'Please enter a code, e.g. SHA:600519, SHE:000001, HKG:00700, NASDAQ:AAPL or IDX:000300.',
    '备注最多 {max_note} 个字。': 'A note has at most {max_note} characters.',
    '来源格式不正确。': 'The source is not in the right form.',
    '不能修改：{list}。只能修改 note（备注）和 order（顺序）。':
        'These cannot be changed: {list}. Only note and order can be changed.',
    'order 必须是不小于 0 的整数（在列表中的位置，从 0 开始）。':
        'order must be a whole number not below 0 (the place in the list, counted from 0).',
    '方案包含不支持的字段：{list}': 'The proposal has fields that are not supported: {list}',
    '这个代码不能加入自选。': 'This code cannot be added to the watchlist.',
    '{ticker} 已在自选中。': '{ticker} is already in the watchlist.',
    '自选最多 {max_items} 个，请先删除不需要的。':
        'The watchlist has at most {max_items} stocks; please delete ones you do not need first.',
    '{ticker} 已在自选中，无需再添加。': '{ticker} is already in the watchlist; there is no need to add it.',
    # providers/llm/error_utils.py
    '{provider} 调用失败：模型服务的回应无法处理': '{provider}: the answer of the model service cannot be read',
    '{provider} 请求超时，请稍后重试': '{provider} did not answer in time. Try again later',
    '{provider} 请求失败 ({status})。请检查请求配置':
        '{provider} rejected the request ({status}). Check the settings of the model',
    '{provider} 网络请求失败。请检查网络、代理和 API 地址':
        '{provider} cannot be reached. Check the network, the proxy and the API address',
    '{provider} 鉴权失败 (401)。请检查 API Key': '{provider} refused the API key (401). Check the key',
    '{provider} 无权限访问 (403)': '{provider} does not allow this access (403)',
    '{provider} 接口地址不存在 (404)': '{provider} has nothing at this API address (404)',
    '{provider} 请求超时 (408)': '{provider} timed out (408)',
    '{provider} 触发限流 (429)。请稍后重试': '{provider} limits the number of requests (429). Try again later',
    '{provider} 上游服务错误 ({status})。请稍后重试': '{provider} has a server error ({status}). Try again later',
    # providers/news/cn_news_provider.py
    '数据源返回了无法识别的结果': 'The source sent a result that is not understood',
    '数据源返回的列与预期不符（网站可能已改版）': 'The source sent other columns than expected (the website may have changed)',
    '数据源没有返回数据': 'The source sent no data',
    'akshare.stock_news_em（东方财富个股新闻）': 'akshare.stock_news_em (Eastmoney stock news)',
    'akshare.stock_individual_notice_report（东方财富个股公告）':
        'akshare.stock_individual_notice_report (Eastmoney announcements)',
}
