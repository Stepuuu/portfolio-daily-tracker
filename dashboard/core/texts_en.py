"""The English of the texts the backend makes with ``core.texts.msg``, by the file that uses a text first."""

ENGLISH = {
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
    '、': ', ',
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
    '前复权': 'Adjusted (qfq)',
    '复权（雅虎）': 'Adjusted (Yahoo)',
    '不复权': 'Not adjusted',
    '指数点位': 'Index points',
    '指数点位，不含分红。': 'Index points, without dividends.',
    '搜索功能开发中': 'Search is not finished yet',
    '{indices_without_bars}目前没有可用的日线来源。': '{indices_without_bars} has no source of daily prices at present.',
    '日线暂不可用：数据源没有返回日线（{source}）': 'Daily prices are unavailable for now: the source sent none ({source})',
    '日线截至 {data_date}，最近交易日（{latest_expected}）的数据还没有。':
        'The daily prices go up to {data_date}; the latest trading day ({latest_expected}) is not there yet.',
    '服务尚未初始化': 'The service has not started yet',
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
    # backend/api/setup.py
    '演示模式只读：不能保存设置。': 'Demo mode is read-only: settings cannot be saved.',
    '研究模式（TRACKER_LAB_ONLY=1）不使用账本。': 'Research mode (TRACKER_LAB_ONLY=1) does not use the ledger.',
    '没有发现旧版持仓文件。': 'No earlier holdings files were found.',
    '请求内容无效。': 'The request is not valid.',
    '无法写入配置文件（没有权限或磁盘已满）。': 'The settings file cannot be written (no permission, or the disk is full).',
    # backend/api/today.py
    '{ledger_unreadable}（{reason}）': '{ledger_unreadable} ({reason})',
    # backend/api/watchlist.py
    '请求内容必须是 JSON 对象：{"ticker": "SHE:000001", "note": "可选备注"}':
        'The request must be a JSON object: {"ticker": "SHE:000001", "note": "optional note"}',
    '不支持的字段：{list}。只能提供 ticker 和 note。': 'Fields not supported: {list}. Only ticker and note can be given.',
    # backend/trusted_hosts.py
    '只接受本应用页面发来的请求。用其他地址打开时，请把那个域名或 IP 加入 TRACKER_ALLOWED_HOSTS。':
        'Only requests from the pages of this app are accepted. If you open it under another address, add that '
        'domain or IP to TRACKER_ALLOWED_HOSTS.',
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
    '港股': 'Hong Kong',
    '美股': 'US',
    '{market}费率模型格式不对。': 'The {market} rates are not in the right form.',
    '{market}费率模型至少要设置买入或卖出一边。不设置该市场时请填 null。':
        'The {market} rates need at least one side, buying or selling. Use null when this market is not set.',
    '未知字段：': 'Unknown fields: ',
    '佣金率': 'Commission rate',
    '最低佣金': 'Minimum commission',
    # core/alerts/engine.py
    '止损': 'Stop-loss',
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
    'A 股': 'A-shares',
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
    '\n': '\n',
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
    '过户费': 'Transfer fee',
    '{label}过长，最多 {max_text} 个字符。': '{label} is too long, at most {max_text} characters.',
    '交易日早于 2008-09-19，印花税规则不同，无法估算':
        'The trade is before 2008-09-19, when other rules applied to the stamp duty, so it cannot be estimated',
    '印花税': 'Stamp duty',
    '买入': 'Buy',
    '卖出': 'Sell',
    # core/importers/codes.py
    '上交所': 'Shanghai',
    '深交所': 'Shenzhen',
    '北交所': 'Beijing',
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
    '代码': 'Code',
    '成本价': 'Cost price',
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
    '累计净投入': 'Contributed capital',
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
    'DeepSeek 官方 API（OpenAI 兼容）': 'DeepSeek, official API (OpenAI compatible)',
    'OpenAI 官方': 'OpenAI, official',
    'GPT 官方 API': 'GPT, official API',
    'Anthropic 官方': 'Anthropic, official',
    'Claude 官方 API': 'Claude, official API',
    '兼容接口': 'Compatible API',
    '任何 OpenAI 兼容接口（Ollama、vLLM、LiteLLM 或第三方聚合服务）':
        'Any OpenAI-compatible API (Ollama, vLLM, LiteLLM or an aggregator)',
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
    '恒生科技指数': 'Hang Seng TECH Index',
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
    '沪深300': 'CSI 300',
    '恒生指数': 'Hang Seng Index',
    '标普500': 'S&P 500',
    '最近一次更新没有成功（{reason}），以下是 {fetched_at} 取得的日线':
        'The last update did not succeed ({reason}). These are the daily prices read at {fetched_at}',
    '{what}（{clock} 尝试）': '{what} (tried at {clock})',
    '{name}（虚构）': '{name} (fictional)',
    '{first} 至 {last}': '{first} to {last}',
    '{ticker} 没有可用的日线来源': '{ticker} has no source of daily prices',
    '；': '; ',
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
    '上证指数': 'SSE Composite Index',
    '上证50': 'SSE 50',
    '科创50': 'STAR 50',
    '中证1000': 'CSI 1000',
    '中证500': 'CSI 500',
    '深证成指': 'SZSE Component Index',
    '创业板指': 'ChiNext Index',
    '纳斯达克综合指数': 'Nasdaq Composite Index',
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
    '北交所证券：账本暂不支持北交所。': 'Beijing Stock Exchange: not supported by the ledger yet.',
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
    # core/routines/briefs.py
    '盘前简报': 'Pre-market brief',
    '盘后简报': 'Post-market brief',
    '{trading_date} 的{title}已生成，点击查看。': 'The brief for {trading_date} is ready ({title}). Click to read it.',
    # core/routines/close_snapshot.py
    '收盘快照': 'Snapshot after the close',
    # core/routines/scheduler.py
    '等待中': 'Waiting',
    '等待运行': 'To run',
    '运行中': 'Running',
    '已完成': 'Done',
    '失败': 'Failed',
    '已跳过': 'Skipped',
    '不可用': 'Unavailable',
    '演示模式：例行任务不运行，也不写入任何记录；页面显示的是演示数据。':
        'Demo mode: daily jobs do not run and nothing is recorded; the page shows demo data.',
    '已过自动补做的期限，不会再自动重试。': 'It is too late to make up for it, so it is not tried again automatically.',
    '不会再自动重试；问题解决后可手动重试。':
        'It is not tried again automatically; once the problem is solved, you can run it by hand.',
    '{title}未完成': '{title}: not completed',
    '{trading_date} 的{title}尝试 {attempts} 次后仍未完成：{summary}。{ending}':
        '{title} of {trading_date} was not completed after {attempts} {attempts:attempt|attempts}: {summary}. '
        '{ending}',
    '后台调度器未运行：例行任务只在后端运行期间自动执行，研究模式（TRACKER_LAB_ONLY=1）不运行。':
        'The scheduler is not running: daily jobs run only while the backend does, and not in research mode '
        '(TRACKER_LAB_ONLY=1).',
    '后台调度器未运行：例行任务只在后端运行期间自动执行。': 'The scheduler is not running: daily jobs run only while the backend does.',
    '无法读取状态': 'State cannot be read',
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
    ' · ': ' · ',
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
}
