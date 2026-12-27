"""The English of the texts of the data layer: backtesting/data, demo.py, storage.py, and what the charts, the closes and the lab say about
its prices."""

ENGLISH = {
    # backtesting/data/loader.py
    '没有取到 {ticker} 的分红和拆合股：{why}。没有它们就算不出真实收益，请稍后再试。':
        'The dividends and splits of {ticker} could not be fetched: {why}. Without them the real return '
        'cannot be worked out; try again later.',
    '{who}都没有回答': '{who} did not answer',
    '{who}没有回答': '{who} did not answer',
    '{ticker} 在这段时间配过股，而{source}没有回答配股的价格。请稍后再试。':
        '{ticker} had a rights issue in this period, and {source} did not answer with its price. Try again later.',
    '没有取到 {ticker} 的分红和拆合股：日线{reason}。请稍后再试。':
        'The dividends and splits of {ticker} could not be fetched; the daily bars: {reason}. Try again later.',
    '{ticker} 的分红和拆合股各处对不上，算不出真实收益。请稍后再试。':
        'The sources contradict each other about the dividends and splits of {ticker}, so the real return cannot be '
        'worked out. Try again later.',
    '这是货币基金：收益每天按份额发给持有人，不在价格里，所以这里算出的收益接近 0%，不是它真实的收益。':
        'This is a money market fund: it pays its income every day in units, not through the price, so the return shown here is close to 0% and is '
        'not what it really earned.',
    '{said}按公布的每万份收益，{first} 到 {last} 合计约 {income}%。':
        '{said} By the daily income it published, it earned about {income}% from {first} to {last}.',
    '{ticker} 在 {day} 除权，要看股本变动记录才知道持有人有没有收到股份，而{source}没有回答。请稍后再试。':
        '{ticker} had an ex-date on {day}. Only the record of its share capital tells whether the holders got shares, and {source} did not answer. '
        'Try again later.',
    '{source}在 {start_date} 到 {end_date} 没有 {ticker} 的行情':
        '{source} has no prices of {ticker} from {start_date} to {end_date}',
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
    '导入的复权价，无法核对': 'Imported adjusted prices; they cannot be checked',
    '{ticker} 新下载的价格是已存价格的 {ratio} 倍，多半是刚拆合股、来源还没有更新完，没有保存。请过几小时再试。':
        'The prices of {ticker} just downloaded are {ratio} times the stored ones; there was probably a split and the '
        'source is not up to date yet. Nothing was saved; try again in a few hours.',
    '{source}没有给出价格，还没有核对。': '{source} gave no prices; they have not been compared yet.',
    '{ticker} 在 {first} 到 {last} 没有行情。请换一段日期。':
        '{ticker} has no prices from {first} to {last}. Choose another period.',
    '{ticker} 的价格和{source}有 {count} 天相差超过 1%，没有保存。请稍后再试。':
        'The prices of {ticker} are more than 1% away from {source} on {count} {count:day|days}. Nothing was saved; try '
        'again later.',
    '本地没有 {ticker} 在 {first}~{last} 的分红和拆合股，且未允许下载。请联网重试；不复权可以直接运行，但会把分红当成亏损。':
        'The dividends and splits of {ticker} from {first} to {last} are not stored here, and downloading was not '
        'allowed. Try again when you are connected; unadjusted prices can be used right away, but they show every '
        'dividend as a loss.',
    '没有取到 {ticker} 的分红和拆合股：{why}。请稍后再试。': 'The dividends and splits of {ticker} could not be fetched: {why}. Try again later.',
    '分红和拆合股没有更新成功，用的是 {fetched_at} 取得的。':
        'The dividends and splits could not be updated; those fetched at {fetched_at} are used.',
    '未允许下载': 'downloading was not allowed',
    '不支持的复权方式 {adjust}; 可选 qfq (前复权) / hfq (后复权) / 空 (不复权)':
        'The price adjustment {adjust} is not supported; use qfq (forward-adjusted), hfq (backward-adjusted) or '
        'nothing (unadjusted)',
    '本地另有{adjusted}数据 ({key}, {first}~{last}, 来源 {sources}) 未使用; 要用它请选择{adjusted}':
        'There is also “{adjusted}” data here ({key}, {first} to {last}, source {sources}) that was not used; to '
        'use it choose “{adjusted}”.',
    '{ticker} 从 {first} 到 {last} 的行情还没有存下，{reason}。请联网重试，或者导入包含这段时间的 CSV。':
        'The prices of {ticker} from {first} to {last} are not stored here, and {reason}. Try again when you are connected, or '
        'import a CSV that covers this period.',
    '下载失败（{why}）': 'the download failed ({why})',
    '下载的行情没有采用（{why}）': 'the downloaded prices were not taken ({why})',
    ' ': ' ',
    # backtesting/data/symbols.py
    '沪深300全收益': 'CSI 300 Total Return',
    '标普500全收益': 'S&P 500 Total Return',
    '00700、600519、AAPL': '00700, 600519 or AAPL',
    '没有认出 {text}。写全代码，例如 {examples}。': '{text} is not known. Write the whole code, for example {examples}.',
    '代码要写成文字，例如 {examples}。': 'The code must be text, for example {examples}.',
    '还没有填代码。写全代码，例如 {examples}。': 'There is no code yet. Write the whole code, for example {examples}.',
    '没有收录指数 {text}。可以用：{codes}。': 'The index {text} is not included. These are: {codes}.',
    '{text} 所在的市场还不能回测。可以用 A 股、港股和美股，例如 {examples}。':
        'The market of {text} cannot be tested yet. A-shares, Hong Kong and US stocks can, for example {examples}.',
    '{text} 是北交所的，还不能回测。': '{text} is listed in Beijing, which cannot be tested yet.',
    '{text} 是 B 股，还不能回测。': '{text} is a B-share, which cannot be tested yet.',
    '{text} 是 LOF 或封闭式基金，还不能回测。场内 ETF 可以，例如 510300。':
        '{text} is a LOF or a closed-end fund, which cannot be tested yet. Listed ETFs can, for example 510300.',
    'A 股代码是 6 位数字，{text} 不是。例如 600519。': 'An A-share code has 6 digits, {text} does not. For example 600519.',
    '“{text}”对得上好几只：{names}。写全名或代码。': '“{text}” fits several: {names}. Write the full name or the code.',
    '没有找到“{text}”。写全代码，例如 {examples}。': '“{text}” was not found. Write the whole code, for example {examples}.',
    '上交所': 'Shanghai',
    '深交所': 'Shenzhen',
    '{code} 是{market}的代码。直接写 {code} 就行，不用写交易所。': '{code} is a {market} code. Write just {code}, without the exchange.',
    '{text} 不是场内 ETF 的代码。例如 510300、159915。': '{text} is not the code of a listed ETF. For example 510300 or 159915.',
    '港股代码是 1 到 5 位数字，{text} 不是。例如 00700。': 'A Hong Kong code has 1 to 5 digits, {text} does not. For example 00700.',
    '没有认出美股 {text}。例如 AAPL、BRK.B。': 'The US stock {text} is not known. For example AAPL or BRK.B.',
    '{text} 是指数，不能买卖。可以回测跟踪它的 ETF，例如 510300。':
        '{text} is an index and cannot be bought. Test an ETF that follows it, for example 510300.',
    '{text} 是上海的指数，不能买卖。要深圳的股票，直接写 {code}。':
        '{text} is an index in Shanghai and cannot be bought. For the stock in Shenzhen write just {code}.',
    '{name}（{text}）没有允许程序查询的来源，不能用。可以用不含分红的 IDX:SPX，或者直接回测标普500的基金 SPY。':
        'No source that allows programs has {name} ({text}), so it cannot be used. Use IDX:SPX, which is without dividends, or test SPY, a fund '
        'on the S&P 500.',
    # backtesting/demo.py
    '演示模式没有 {ticker} 的行情': 'The demo has no prices of {ticker}',
    # backtesting/data/actions.py
    '新浪财经': 'Sina Finance',
    '公布的金额给出除权价 {mine}，{source}给出 {theirs}': 'the announced amounts give a reference price of {mine}, {source} gives {theirs}',
    '除权，没有金额': 'ex-date without an amount',
    '{day}：有一笔分红（{text}），没有来源给出港元金额。': '{day}: a dividend ({text}) for which no source gives an amount in Hong Kong dollars.',
    '{source} {figure}': '{source} {figure}',
    '分拆：每股约值 {cash} {money}': 'Spin-off: worth about {cash} {money} per share',
    '配股：每 10 股可买 {count} 股，每股 {price} {money}（新股晚几天才上市，这里从除权日起就能卖）':
        'Rights issue: {count} new shares for every 10 held, at {price} {money} each (they are listed some days later; here they can be sold from the ex-date on)',
    '{source}没有回答': '{source} did not answer',
    '{source}没有这一次': '{source} does not have this one',
    '{day}：{figures}，两处不一致。持有人收到的按公布的金额算。':
        '{day}: {figures}; the two do not agree. What a holder got follows the announced amounts.',
    '{day}：股东可以优先认购另一家公司的股票（{text}）。这项权利没有计入。':
        '{day}: shareholders could subscribe first to shares of another company ({text}). This right is not counted.',
    '{day}：派发了实物（{text}），给出价值的{source}这次没有回答，请稍后再试。':
        '{day}: something else than cash was handed out ({text}), and {source}, which gives its value, did not answer '
        'this time; try again later.',
    '{day}：派发了实物（{text}），没有来源给出价值，没有计入。':
        '{day}: something else than cash was handed out ({text}); no source gives its value, and it is not counted.',
    '{day}：派发了实物（{text}），价值不到股价的 {share}，没有计入。':
        '{day}: something else than cash was handed out ({text}), worth less than {share} of the share price; it is not counted.',
    '派发实物：每股约值 {cash} {money}': 'Distribution in kind: worth about {cash} {money} per share',
    '合并：{count} 股变 1 股': 'Consolidation: {count} shares became 1',
    '{day}：{source}写的分红 {cash} 元比股价还高，没有采用。':
        '{day}: the dividend of {cash} yuan that {source} states is higher than the share price; it was not used.',
    '{day}：除权价按公布的金额算（{why}），公司持有自己股票时会差一点。':
        '{day}: the reference price is worked out from the announced amounts ({why}); it is slightly off when the company'
        ' holds its own shares.',
    '{day}：{figures}；后者和当天的价格对不上，用前者。':
        '{day}: {figures}; the latter does not fit the prices of that day, so the former is used.',
    '分红和拆分是从价格里推算的（{silent}都没有给出能用的回答），没有核对过。':
        'The dividends and splits were derived from prices ({silent} did not answer) and have not been checked.',
    '分红和拆分是从{source}的前复权价格里推算的：{against}列出的和它对不上，{silent}没有回答，没有核对过。':
        'The dividends and splits were derived from the forward-adjusted prices of {source}: what {against} lists does not fit them and '
        '{silent} did not answer. They have not been checked.',
    '{day}：{source}写着这一天拆分（{what}），但当天的价格没有变，要到下一个交易日才算，这里没有计入。':
        '{day}: {source} lists a split ({what}), but the price of that day had not changed. It counts from the next session and is left out here.',
    '{day}：{source}的前复权价格在这一天变了（像是{what}），别的来源还没有，先没有计入，过几天会再核对。':
        '{day}: the forward-adjusted prices of {source} change on this day (it looks like {what}), and no other source has it yet. It is not '
        'counted for now and will be checked again in a few days.',
    '{day}：{source}列出了分红，但这次没有来源给出金额，没有计入。':
        '{day}: {source} lists a dividend, but this time no source gave the amount. It is not counted.',
    '{day}：同一笔分红有来源写成 {other}，只计一次。': '{day}: a source dates the same dividend {other}; it is counted once.',
    '公司公告': "the company's notice",
    '{day}：1 股变 {count} 股，但价格没有跟着变。来源已经把这一天以前的价格折算过，那些不是当时的成交价。请从这一天以后开始回测。':
        '{day}: one share became {count}, but the price did not change with it. The source has converted the prices before this day, so '
        'they are not the ones traded then. Start the backtest after this day.',
    '公司分拆按公司公告整理的表计算（{count} 家公司，整理于 {day}），表里没有的分拆会被当成下跌。':
        "Spin-offs come from a table made from the companies' notices ({count} companies, as of {day}); one that is not in it counts "
        'as a fall in the price.',
    '现在没有能看到公司分拆的来源；如果这段时间有分拆，会被当成下跌。':
        'No source here shows spin-offs now; one in this period would count as a fall in the price.',
    '{source}这次没有回答，看不到公司分拆；如果这段时间有分拆，会被当成下跌。':
        '{source} did not answer this time, so spin-offs cannot be seen; one in this period would look like a fall in the'
        ' price.',
    '每股分红 {cash} {money}': 'Dividend of {cash} {money} per share',
    '拆分：1 股变 {count} 股': 'Split: 1 share became {count}',
    '每 10 股多得 {count} 股': 'Bonus: {count} more shares for every 10 held',
    '价格参考上调，持有人的股数没有变': 'Reference price raised; the number of shares held did not change',
    '{day}：{what}，来自{source}的股本变动记录（{detail}），和{other}的除权价一致。':
        '{day}: {what}, from the share capital record of {source} ({detail}); it fits the reference price of {other}.',
    '{day}：股权分置改革（{detail}），持有人得到的不只是股份，按除权价折成现金 {cash} 元。':
        '{day}: share reform ({detail}); holders got more than shares, counted by the reference price as {cash} yuan in cash.',
    '{day}：只有{source}有这次除权，价格变动 {share}，没有来源说明原因。按持有人没有收到股份或现金计算（多见于破产重整）；如果其实是分红或送股，这里会少算收益。':
        '{day}: only {source} has this ex-date, a step of {share}, and no source gives the reason. Holders are counted as having got nothing (typical of a '
        'bankruptcy reorganisation); if it was a dividend or bonus shares, the return here is too low.',
    '{day}：只有{source}有这次除权。股本那几天没有变化，所以不是重整或送股，按除权价折成每股分红 {cash} 元。':
        '{day}: only {source} has this ex-date. The share capital did not change in those days, so it was neither a reorganisation nor bonus shares; '
        'the reference price is counted as a dividend of {cash} yuan per share.',
    '{day}：没有分红送股的记录，按{source}的除权价和股本的变化推算：{what}。':
        '{day}: no source lists a dividend or bonus shares; by the reference price of {source} and the change of the share capital: {what}.',
    '{day}：{source}的记录里只有每股 {listed} 元，除权价少了 {cash} 元，按后者计入（多半还有一笔特别分红）。':
        '{day}: the record of {source} has only {listed} yuan per share, but the reference price is lower by {cash} yuan; the latter is counted '
        '(most likely there was a special dividend too).',
    '{source}没有回答，而当天的价格': '{source} did not answer, and the price of that day',
    '当天的价格': 'the price of that day',
    '{source}的除权价 {price}': 'the reference price of {source} ({price})',
    '{day}：只有{source}有一笔分红（每股 {cash} {money}），{others}没有这一次，当天的价格也没有相应下跌，没有计入。':
        '{day}: only {source} has a dividend ({cash} {money} per share). {others} does not have it, and the price did '
        'not fall by it that day, so it is not counted.',
    '{day}：只有{source}有一笔分红（每股 {cash} {money}，是股价的 {share}），{others}都没有这一次，当天的价格却跌了差不多这么多。这么大的一笔有没有发，分不清，所以没有采用。':
        '{day}: only {source} has a dividend ({cash} {money} a share, {share} of the price); {others} do not have it, and yet the price fell by about'
        ' as much that day. Whether so large a payment was made cannot be told, so it was not used.',
    '{day}：只有{source}有一笔分红（每股 {cash} {money}），{others}都没有这一次，没有计入。':
        '{day}: only {source} has a dividend ({cash} {money} per share); {others} do not have it, so it is not counted.',
    '{day}：只有{source}有这一次（{what}），{others}都没有，没有计入。': '{day}: only {source} has this ({what}); {others} do not have it, so it is not counted.',
    '{source}的分红页这次和{other}对不上（例如 {day}），先按{other}的算，过一会儿再问。':
        "This time {source}'s dividend page does not agree with {other} (for example {day}). {other} is used for now, and the page is asked for again later.",
    '{head}：只有{sources}回答了，{silent}这次没有给出能用的回答，所以没有核对过。':
        '{head}: only {sources} answered and {silent} gave no usable answer this time, so this is not checked.',
    '没有取到 {ticker} 的行情，{reason}。看看代码有没有写错；没写错就过一会儿再试，或者导入 CSV。':
        'No prices for {ticker}: {reason}. Check the code for a typing mistake; if it is right, try again later or import a CSV.',
    '{silent}这次没有给出能用的回答，所以不知道有没有分红。': '{silent} gave no usable answer this time, so we do not know whether there were dividends.',
    '{source}的分红页这次和{others}都对不上（例如 {day}），没有用它，过一会儿再问。':
        'This time the page of dividends at {source} did not agree with {others} (on {day}, for example). It was not used and will be asked again later.',
    '{day}：只有{source}有这次分红或拆分（{what}），没有第二处来源核对。':
        '{day}: only {source} has this dividend or split ({what}); there is no second source to check it with.',
    '{day}：查到的分红（{figures}）比股价还高，没有采用。': '{day}: the dividend found ({figures}) is higher than the share price; it was not used.',
    '{day}：{what}，只有一处来源或各处不一致（{figures}）。': '{day}: {what}; there is only one source, or the sources do not agree ({figures}).',
    '{day}：只有{source}有一笔分红（每股 {cash} 港元），没有计入。':
        '{day}: only {source} has a dividend ({cash} Hong Kong dollars per share); it is not counted.',
    '{day}：公司分拆了一块业务，当天股价因此少了约 {value} 美元（{share}）。按收到同样价值的现金计算，分拆出的股票之后的涨跌不在内。':
        '{day}: the company spun off a business, which took about {value} dollars ({share}) off the share price. It is '
        'counted as cash of the same value; what the new shares did afterwards is not included.',
    '{day}：{first}把这笔分红记在 {other}，按股价下跌的那天或较晚的一天计入。':
        '{day}: {first} dates this dividend {other}; it is counted on the day the price fell, or else on the later one.',
    '{day}：每股 {cash} 美元的分红只有{source}有（{why}），已计入，没有核对。':
        '{day}: only {source} has the dividend of {cash} dollars per share ({why}); it is counted, unchecked.',
    '{source}这次没有回答': '{source} did not answer this time',
    '{source}也有这一天，但不写金额': '{source} has this day too, without the amount',
    '股价当天跌了差不多同样多': 'the price fell by about as much that day',
    '其他来源没有这只股票的分红记录': 'the others have no dividends of this stock',
    '其他来源没有这么早的记录': 'the records of the others do not go back that far',
    '其他来源还没有这一次': 'the others do not have this one yet',
    '{day}：每股分红的金额各处写得不一样（{figures}），按 {cash} 美元计入，没有把握。':
        '{day}: the sources state different amounts of this dividend ({figures}); {cash} dollars per share is counted, which is not certain.',
    '{day}：没有完全读懂除权说明“{text}”。': '{day}: the note on this ex-date was not fully understood: “{text}”.',
    '{day}：有除权但没有说明，也没有查到配股。': '{day}: an ex-date without an explanation, and no rights issue was found.',
    '{day}：1 股变 {count} 股，只有{source}有这次拆合股。': '{day}: 1 share became {count}; only {source} has this split.',
    # backtesting/data/holding.py, updates.py, repository.py and the routes: dividends that nobody was asked for
    '只问过 {first} 到 {last} 的分红和拆股，别的日子的收益不含分红。更新这只股票就会问。':
        'Dividends and splits were only asked for from {first} to {last}; the returns of other days are without dividends. Updating the stock '
        'asks for them.',
    '还没有问过分红': 'dividends not asked for yet',
    '有些日子没有问过分红': 'dividends not asked for on some days',
    '只核对了一部分': 'only partly compared',
    '价格只有一处来源': 'prices from one source only',
    '{count} 只股票还没有问过（或没有问全）分红和拆股，它们的收益不含分红。':
        'For {count} {count:stock|stocks} nobody was asked for the dividends and splits yet, or not for all days: {count:its|their} returns are '
        'without dividends.',
    '每只股票的分红和拆股都已经问过了。': 'Dividends and splits have been asked for, for every stock.',
    '存着的股票你都选了用自己导入的价格，没有要下载的。': 'For every stored stock you chose your own imported prices; there is nothing to download.',
    '一部分': 'a part',
    '开盘价超出了当天的涨跌停，停牌前后股本增加了 {growth}': 'the day opened outside its price limits, and the share capital grew by {growth} around the halt',
    '除权价下调 {share}，股本同时增加了 {growth}': 'the reference price was lowered by {share} while the share capital grew by {growth}',
    '{day}：公司公告说分拆了 {child}，每股约值 {value} {money}，但当天的价格没有相应的落差，没有计入。行情来源可能已经把它扣掉了。':
        '{day}: the company announced the spin-off of {child}, worth about {value} {money} a share, but the price of the day did not fall '
        'accordingly, so it is not counted. The source may have taken it out of its prices already.',
    '{day}：只有{source}有一笔分红（每股 {cash} {money}，是股价的 {share}），{others}没有这一次，当天的价格也没有相应下跌。这么大的一笔有没有发，分不清，所以没有采用。':
        '{day}: only {source} has a dividend ({cash} {money} a share, {share} of the price); {others} does not have it, and the'
        ' price did not fall accordingly. Whether so large a payment was made cannot be told, so it was not used.',
    '价格参考下调，持有人没有收到股份或现金（公司重整，按公司公告）': 'Reference price lowered; holders got neither shares nor cash (a reorganisation, by the company’s notice)',
    '价格参考下调，没有查到持有人收到了什么，按没有收到计算（多见于破产重整）':
        'Reference price lowered; what holders got was not found, counted as nothing (typical of a bankruptcy reorganisation)',
    '{day}：公司重整，除权价下调 {share}。公司公告说新股全部给了债权人和投资人，所以按持有人没有收到股份或现金计算。':
        '{day}: a reorganisation of the company; the reference price was lowered by {share}. By the company’s notice all new shares went to '
        'creditors and investors, so holders are counted as having got neither shares nor cash.',
    '{day}：{what}，却没有分红送股的记录：多半是破产重整。有的方案会分一部分新股给小股东；这一次没有查到，按没有收到计算，没有核对。':
        '{day}: {what}, and no source lists a dividend or bonus shares: most likely a bankruptcy reorganisation. Some plans give small holders a'
        ' part of the new shares; nothing was found about this one, so holders are counted as having got none. This is not checked.',
    '{day}：{what}，却没有分红送股的记录：多半是破产重整。新股一般给债权人和投资人，有的方案也分一部分给小股东。整理过的 {count} 次重整公告（查到 {read}）里没有这一次，分不清持有人有没有收到，所以没有采用。':
        '{day}: {what}, and no source lists a dividend or bonus shares: most likely a bankruptcy reorganisation. The new shares usually go to '
        'creditors and investors, and some plans give small holders a part. This one is not among the {count} reorganisations whose notices were'
        ' read (up to {read}), so it cannot be told whether holders got any, and it was not used.',
    '{day}：除权说明是“{text}”，但{seen}和每个持有人都得到新股（{mine}）对不上：多半是破产重整，新股给了债权人和投资人。有的方案会分一部分给小股东；这一次没有查到，按没有收到计算，没有核对。':
        '{day}: the note on this ex-date says “{text}”, but {seen} does not fit new shares for every holder ({mine}): most likely a bankruptcy '
        'reorganisation, with the new shares going to creditors and investors. Some plans give small holders a part; nothing was found about '
        'this one, so holders are counted as having got none. This is not checked.',
    '{day}：除权说明是“{text}”，但{seen}和每个持有人都得到新股（{mine}）对不上：多半是破产重整。新股一般给债权人和投资人，有的方案也分一部分给小股东。整理过的 {count} 次重整公告（查到 {read}）里没有这一次，分不清持有人有没有收到，所以没有采用。':
        '{day}: the note on this ex-date says “{text}”, but {seen} does not fit new shares for every holder ({mine}): most likely a bankruptcy '
        'reorganisation. The new shares usually go to creditors and investors, and some plans give small holders a part. This one is not among '
        'the {count} reorganisations whose notices were read (up to {read}), so it cannot be told whether holders got any, and it was not used.',
    ' + ': ' + ',
    '{amount} {money}': '{amount} {money}',
    '{day}：公司分拆了 {child}，每股约值 {value} {money}（{share}），取自公司公告。按收到同样价值的现金计算，分拆出的股票之后的涨跌不在内。':
        '{day}: the company spun off {child}, worth about {value} {money} a share ({share}) by its own notice. It counts as cash of the same '
        'value; what the new shares did afterwards is not included.',
    '{day}：公司分拆了 {child}，每股约值 {value} {money}（{share}）：比例取自公司公告，价格是它第一天的成交价。按收到同样价值的现金计算，分拆出的股票之后的涨跌不在内。':
        '{day}: the company spun off {child}, worth about {value} {money} a share ({share}): the ratio is from its notice, the price is that of '
        'the first day of trading. It counts as cash of the same value; what the new shares did afterwards is not included.',
    '英镑': 'GBP',
    '欧元': 'EUR',
    '加拿大元': 'CAD',
    '澳元': 'AUD',
    '新加坡元': 'SGD',
    '日元': 'JPY',
    '元人民币': 'CNY',
    '{day}：公司重整，公告说大股东以外的持有人分到了新股，但没有写每股分到多少。查不到确切的数，所以没有采用。':
        '{day}: a reorganisation of the company. By its notice the holders outside the largest ones got new shares, but not how many for each '
        'share. Without the exact number it was not used.',
    '{day}：公司重整时新增了股份，普通持有人每 10 股分到 {count} 股（取自公司公告），已计入。控股股东等公告里另作安排的人不在内。':
        '{day}: new shares were made in a reorganisation of the company; an ordinary holder got {count} for every 10 held (from the company’s '
        'notice), and they are counted. Controlling and other holders for whom the notice says otherwise are not meant.',
    '{day}：只有{source}有这次除权，价格变动 {share}，没有来源说明原因。可能是破产重整（持有人多半什么也没有收到），也可能是送股或股权分置改革（持有人得到新股）；两种算法差得很多，没有采用。':
        '{day}: only {source} has this ex-date, a step of {share}, and no source gives the reason. It can be a bankruptcy reorganisation '
        '(holders mostly got nothing) or bonus shares or a share reform (holders got new shares). The two give very different returns, so '
        'neither was used.',
    '{day}：{source}有一笔每股 {cash} 港元的分红，公司公告说条件没有达成，没有发，所以没有计入。':
        '{day}: {source} has a dividend of HK${cash} a share; by the company’s notice its condition was not met and it was not paid, so it is '
        'not counted.',
    '{day}：每股 {amount}，没有来源给出港元金额，按当时的汇率折成 {cash} 港元计入，没有核对。':
        '{day}: {amount} a share; no source gives the amount in Hong Kong dollars. It is counted as HK${cash} at the exchange rate of the time, '
        'not checked.',
    '{day}：{what}，取自公司公告。': '{day}: {what}, from the company’s notice.',
    # backtesting/data/catalogue.py
    '自己导入的 CSV': 'your own CSV',
    '来源没有记录': 'source not recorded',
    '每日涨跌（%）': 'daily change (%)',
    '收盘价': 'close',
    # backtesting/data/checks.py
    '交易日是否齐全': 'Trading days complete',
    '涨跌是否合理': 'Price moves plausible',
    '分红和拆合股': 'Dividends and splits',
    '和第二来源核对': 'Compared with a second source',
    '没有成交的日子': 'Days without a trade',
    '成交量的单位': 'Unit of the volume',
    '数据的截止日': 'Last day of the data',
    '{first} 到 {last} 的{what}有 {count} 天和{source}不同：{days}。共比了 {compared} 天。':
        '{first} to {last}: on {count} {count:day|days} the {what} differs from {source}: {days}. {compared} {compared:day was|days were} compared.',
    '每日涨跌': 'daily change',
    '（{day} 之前不知道交易所哪些天开市）': ' (the exchange’s trading days before {day} are not known)',
    '{count} 个交易日没有行情：{days}。{guess}{since}。':
        'No prices on {count} trading {count:day|days}: {days}. {guess}{since}.',
    '没有第二处来源可以确认': 'there is no second source to confirm it',
    '{source}的价格只有 {first} 到 {last}，这些天不在里面，不能确认':
        '{source} only has prices from {first} to {last}, so it cannot confirm these days',
    '{text}另有 {count} 天停牌，两处来源都没有成交。':
        '{text} Trading was suspended on {count} more {count:day|days}: neither source has a trade.',
    '每天都有成交。': 'There are trades on every day.',
    '数据到 {last}。': 'The data reaches {last}.',
    '{days}，价格超出了当天的涨跌停：': 'The prices of {days} lie outside that day’s price limit: ',
    '{days}，一天涨跌超过 40%，而且没有拆合股的记录': 'The price moved more than 40% in one day ({days}) without a recorded split',
    '没有原因不明的大幅跳空。': 'No large gap without an explanation.',
    '成交额和成交量对得上，查了 {count} 天。': 'Turnover and volume fit together on the {count} {count:day|days} looked at.',
    '{text}另外 {count} 天没有成交额，或者成交太少，没有查。': '{text} {count} more {count:day has|days have} no turnover, or too little of it, and {count:was|were} not checked.',
    '你导入的成交量不是股数，要先换算。有成交额的 {count} 天，成交额和成交量对得上。':
        'Your imported volumes are not in shares and have to be converted first. On the {count} {count:day|days} with a turnover, turnover and volume fit together.',
    '{count} 次分红、拆合股或配股': '{count} {count:dividend, split or rights issue|dividends, splits or rights issues}',
    '这段时间没有分红、拆合股或配股': 'No dividend, split or rights issue in this period',
    '{head}，有 {doubts} 处要留意。{first}': '{head}; {doubts} {doubts:point needs|points need} attention. {first}',
    '{head}，每次都至少有两处来源一致（{sources}）。': '{head}, each with at least two sources that agree ({sources}).',
    '{head}（{sources}）。': '{head} ({sources}).',
    '{text}{silent}这次没有给出能用的回答。': '{text} {silent} gave no usable answer this time.',
    '演示数据，不核对': 'Demo data, not checked',
    '{source}只有 {first} 到 {last} 的价格，和这段时间没有重合。': '{source} only has prices from {first} to {last}, none of them in this period.',
    '{first} 到 {last} 的{what}都和{source}一致，共比了 {count} 天。':
        '{first} to {last}: the {what} agrees with {source} on all {count} {count:day|days} compared.',
    '这段时间的价格还没有和第二来源核对，下次运行或更新会再问。':
        'The prices of this period have not been compared with a second source yet; the next run or update asks again.',
    '另一处来源（{names}）': 'another source ({names})',
    '{text}{more}': '{text} {more}',
    '另外 {count} 天{source}没有，没有核对。': '{source} does not have {count} more {count:day|days}; {count:it was|they were} not compared.',
    '另外 {count} 天的价格就是{source}的，没有别的来源可以核对。':
        'The prices of {count} more {count:day|days} are {source}’s own; there is no other source to compare them with.',
    '另外 {count} 天还没有核对，下次运行或更新会再问。':
        '{count} more {count:day has|days have} not been compared yet; the next run or update asks again.',
    '只核对了一部分：{days} 天里比了 {count} 天。{text}': 'Only a part was compared: {count} of {days} days. {text}',
    '{text}相差都不到 1%。': '{text} All differences are below 1%.',
    '{text}多半不是同一只，或者其中一处的单位不对。':
        '{text} It is probably not the same stock, or one of the two uses another unit.',
    '不知道这段时间交易所哪些天开市，没有检查缺不缺日子。':
        'The exchange’s trading days in this period are not known, so missing days were not looked for.',
    '{count} 个交易日都有行情{since}。': 'Prices for all {count} trading days{since}.',
    '缺 {count} 个交易日的行情：{days}。{source}在这些天有成交。':
        'Prices are missing on {count} trading {count:day|days}: {days}. {source} has trades on them.',
    '{days} 个交易日里 {count} 天停牌，两处来源那些天都没有成交；其余的都有行情{since}。':
        'Trading was suspended on {count} of {days} trading days: neither source has a trade. There are prices for all the '
        'others{since}.',
    '{count} 天的行情缺失或没有成交，改用{source}的：{days}。':
        'The prices of {count} {count:day|days} were missing or had no trades and were taken from {source}: {days}.',
    '{count} 天没有成交，按停牌处理：{days}。': '{count} {count:day|days} without a trade, treated as suspended: {days}.',
    '没有行情。': 'There are no prices.',
    '数据只到 {last}，{session} 已经收盘。来源可能还没有发布，也可能停牌。':
        'The data stops at {last}, but {session} has closed. The source may not have published it yet, or trading was '
        'suspended.',
    '行情太少，没有检查涨跌。': 'Too few prices to check the moves.',
    '指数没有除权，也没有涨跌幅限制。': 'An index has no ex-dates and no price limit.',
    '没有成交额，没有检查成交量的单位。': 'There is no turnover, so the unit of the volume was not checked.',
    '成交额除以成交量是收盘价的 {ratio} 倍：成交量或成交额的单位不对。':
        'Turnover divided by volume is {ratio} times the close: the unit of one of them is wrong.',
    '有 {count} 天的成交均价不在当天的最高价和最低价之间：{days}。':
        'On {count} {count:day|days} the average price paid is not between the high and the low: {days}.',
    '这个数据来源不提供分红和拆合股，按没有计算。': 'This data source has no dividends and splits; the calculation assumes there were none.',
    '{head}，其中只有一处来源的：{days}。': '{head}; with one source only: {days}.',
    '没有第二处来源的价格可以核对。': 'There are no prices of a second source to compare with.',
    '有 {count} 天交易所休市却有行情：{days}。':
        'There are prices on {count} {count:day|days} when the exchange was closed: {days}.',
    '每天的开盘和收盘都在涨跌停价以内。': 'Every open and close lies within the day’s price limit.',
    '{text}可能漏了分红或拆分，也可能是价格有错。': '{text}a dividend or split may be missing, or a price is wrong.',
    '{text}两处来源的价格相同，可能是复牌或退市整理的日子。':
        '{text}both sources have the same prices; trading may have resumed after a suspension, or the stock was being delisted.',
    '{text}可能是新上市、复牌，也可能漏了分红或拆分。': '{text}a new listing, the first day after a suspension, or a missing dividend or split.',
    '{text}，幅度又接近整数倍。可能漏了一次拆合股，按它算的收益会错。':
        '{text}, and the size is close to a whole ratio. A split may be missing, which would make every return wrong.',
    '{text}，两处来源的价格也不一样。按它算的收益会错。': '{text}, and the two sources have different prices. Every return worked out with them would be wrong.',
    '{days}，开盘比前一天的收盘低 10% 以上，多半是消息引起的大跌；如果是表里没有的公司分拆，这里会少算收益。':
        'On {days} the open was more than 10% below the close before, most likely after bad news; if it was a spin-off that is '
        'not in the table, the return shown here is too low.',
    '其中 {count} 次没有计入，共每股 {cash} {money}。': '{count} of them {count:is|are} not counted, {cash} {money} a share in all.',
    '其中 {count} 次没有计入。': '{count} of them {count:is|are} not counted.',
    '{head}，每次都有两处来源一致，或者写在公司公告里（{sources}）。': '{head}, each with two sources that agree or in a notice of the company ({sources}).',
    '{text}{days}，是你确认过的真实涨跌，照你说的计算。': '{text} You confirmed that the move of {days} was real, and it is used as you said.',
    '{text}要是你查过、确定是真实的涨跌，可以在“看数据”里这只股票下面确认。':
        '{text} If you have looked it up and the move was real, you can confirm it under this stock on the data page.',
    '{days}，一天涨跌超过 40%，没有查到拆合股。幅度不接近整数倍，或者成交比平时大很多，按真实的涨跌计算。':
        'The price moved more than 40% in one day ({days}), and no split was found. The size is not close to a whole ratio, or far more than '
        'usual was traded, so it is taken as real.',
    '{days}，是停牌一个月以上之后的第一天，和停牌前相差超过 40%，按真实的涨跌计算；停牌期间要是有过来源没有记的拆合股，收益会算错。':
        'After a halt of more than a month the price was more than 40% away from the one before ({days}). It is taken as real; if there was a '
        'split during the halt that no source lists, the return is wrong.',
    '{days}，开盘就跌了约三分之一：可能是消息引起的大跌，也可能是来源漏了一次拆股（例如每 2 股变 3 股）；要是拆股，这里会少算收益。':
        'The price opened about a third lower ({days}): it can be a fall on news, or a split (3 for 2, for example) that the sources lack. If it was a '
        'split, the return shown here is too low.',
    '还没有问过分红和拆股，所以这里的收益不含分红。更新这只股票就会问。':
        'Nobody was asked about dividends and splits yet, so the returns here are without dividends. An update of this stock asks.',
    '{text}从 {day} 之后开始回测，就不会碰到这样的日子；方法要先看前面几十天的价格时，再往后挪同样多的天数。':
        '{text} A test that starts after {day} does not meet such a day; when the strategy needs the prices of some weeks before its start, move'
        ' it later by as many days.',
    '{text}还有 {more} 处，在“看数据”里这只股票下面都能看到。': '{text} There {more:is|are} {more} more; all of them are shown under this stock on the data page.',
    '{count} 天的行情和邻近的另一天一模一样：来源把一天的行情写了两次，这些天没有采用，也不成交：{days}。':
        'The prices of {count} {count:day is|days are} exactly those of another day nearby: the source wrote the prices of one day twice. They were not '
        'used, and nothing is traded then: {days}.',
    '{count} 天的行情和邻近的另一天一模一样，是来源重复了，改用{source}的：{days}。':
        'The prices of {count} {count:day is|days are} exactly those of another day nearby: the source repeated them. Those of {source} were used '
        'instead: {days}.',
    # core/lab_data.py
    '{symbol} 的行情是旧版本存的，价格口径不同，不能用；请在“看数据”里重新下载':
        'The prices of {symbol} were stored by an older version in another form and cannot be used; download them again under Data',
    '{symbol} 的本地数据没有这段时间的分红和拆合股，不能复权；请重新下载，或选择不复权':
        'The stored data of {symbol} has no dividends and splits for this period, so its prices cannot be adjusted; '
        'download it again, or choose unadjusted prices',
    '{symbol} 的分红和拆合股是按以前的规则整理的，不能复权；请重新下载，或选择不复权':
        'The stored dividends and splits of {symbol} were worked out by earlier rules, so its prices cannot be adjusted; download it again, or choose '
        'unadjusted prices',
    # core/market/bars.py
    'sina.us_daily（新浪财经美股）': 'sina.us_daily (Sina Finance, US stocks)',
    'yfinance.unsplit（雅虎财经，已还原拆股）': 'yfinance.unsplit (Yahoo Finance, splits undone)',
    'csindex.perf（中证指数公司）': 'csindex.perf (China Securities Index Co.)',
    '分红和拆合股这次没有取到，以下是不复权的成交价：除权那天会有跳空。':
        'The dividends and splits could not be fetched this time; these are the traded prices, which jump on an ex-date.',
    '分红和拆合股这次没有取到': 'the dividends and splits could not be fetched this time',
    # core/market/closes.py
    '中证指数公司': 'China Securities Index Co.',
    '可能是停牌，也可能是来源缺了这些天；{reach}': 'Trading may have been suspended, or the source lacks these days; {reach}',
    '可能是停牌，也可能是导入的文件里缺了这些天': 'Trading may have been suspended, or the imported file lacks these days',
    '自己导入的复权价，没有别的来源可以核对。': 'Adjusted prices you imported yourself; there is no other source to compare them with.',
    '另外存着的真实价格': 'the real prices stored beside it',
    '{why}。看看代码有没有写错，或者换一段日期。': '{why}. Check the code, or choose other dates.',
    # q-store: the owner's own prices, old rows, prices that change
    '请求体要写成 {"ticker": "SHA:600519", "keep": "import"}；换成下载的写 "download"':
        'The body has to be {"ticker": "SHA:600519", "keep": "import"}; write "download" for the downloaded prices',
    '演示模式里没有自己导入的行情': 'The demo has no imported prices',
    '{ticker} 没有自己导入的行情': '{ticker} has no imported prices',
    '旧版本存的股票都已经重新下载过了。': 'All stocks stored by the old version have been downloaded again.',
    '没有存下来：{why}。已经存的行情没有变。': 'Not stored: {why}. The prices that were stored have not changed.',
    '现在用不了存下来的数据：{why}。': 'The stored data cannot be used now: {why}.',
    '{count} 只股票是旧版本存的，价格口径不同，要重新下载才能用。':
        '{count} {count:stock was|stocks were} stored by an old version with another kind of prices, and must be downloaded again before use.',
    '{count} 只股票的旧行情已经用不到了，可以删除。': 'The old prices of {count} {count:stock|stocks} are no longer used and can be deleted.',
    '只有自己导入的前复权价格；图和回测的“真实价格”需要不复权的行情。':
        'Only imported forward-adjusted prices are stored; the chart and "actual prices" need unadjusted ones.',
    '只有自己导入的后复权价格；图和回测的“真实价格”需要不复权的行情。':
        'Only imported backward-adjusted prices are stored; the chart and "actual prices" need unadjusted ones.',
    '自己导入的行情': 'Imported prices',
    '例如 {day} 你的收盘价是 {his}，{source}是 {theirs}': 'for example on {day} your close is {his} and that of {source} is {theirs}',
    '这些价格里 {first} 到 {last} 的是复权价，不是当时的成交价：和{source}的收盘价差的是分红或拆股，例如 {day} 文件里是 {his}，{source}是 {theirs}。':
        'These prices are adjusted from {first} to {last}, not the prices of the day: they differ from the closes of {source} by dividends or '
        'splits, e.g. {his} in the file on {day} and {theirs} from {source}. ',
    '{text}别的日子是成交价，两种混在一起。': '{text}On other days they are traded prices: the two kinds are mixed. ',
    '{said}请换一份不复权的文件。': '{said}Please use a file with unadjusted prices.',
    '{said}请换一份不复权的文件；要用这一份，复权方式就选{mode}。':
        '{said}Please use a file with unadjusted prices; to use this one, choose "{mode}".',
    '{said}分红和拆股会算两遍，所以不能用。请换成下载的。':
        '{said}Dividends and splits would be counted twice, so they cannot be used. Please replace them with the downloaded ones.',
    '{said}分红和拆股会算两遍，所以不能用。请换成下载的；要用这份文件，就重新导入，复权方式选{mode}。':
        '{said}Dividends and splits would be counted twice, so they cannot be used. Please replace them with the downloaded ones; to use this file, '
        'import it again and choose "{mode}".',
    '你导入的价格每天都是{source}的 {ratio} 倍，像是按后来的拆股或分红改过，{example}。分红却是按当时的股价发的，算出来的收益不对，所以不能用。请换成下载的。':
        'Every day your imported prices are {ratio} times those of {source}, as if changed for a later split or dividend, {example}. Dividends were paid on '
        'the prices of the day, so the returns would be wrong and these prices cannot be used. Please replace them with the downloaded ones.',
    '你导入的价格在除权日没有下跌（{days}），像是复权价，不是当时的成交价：那样分红和拆股会算两遍。还没有和下载的价格比过，不能确定；联网更新一次就会比。':
        'Your imported prices do not fall on ex-dates ({days}), as adjusted prices do not: dividends and splits would then be counted twice. They have not '
        'been compared with downloaded prices yet, so this is not certain; one online update compares them.',
    '两边都有的 {count} 天里，你导入的收盘价有 {off} 天和下载的不同，都没有超过 1%，{example}。用的是你导入的。':
        'On {off} of the {count} days that both have, your imported close differs from the downloaded one, never by more than 1%, {example}. Your imported '
        'prices are used.',
    '{text}别的日子没有核对过。': '{text} The other days were not compared.',
    '你导入的成交量大约是{source}的 1/{factor}，像是按{unit}：回测会以为市场上几乎没有成交，单子只能成交一小部分。请先换算成股。':
        'Your imported volumes are about 1/{factor} of those of {source}, as if counted {unit}: a backtest would find almost no trading in '
        'the market and fill only a small part of an order. Please convert them to shares first.',
    '手记的（一手 100 股）': 'in lots of 100 shares', '千股记的': 'in thousands of shares', '万股记的': 'in ten thousands of shares',
    '成交量的单位只能写 shares（股）或 lots（手）；空着就按列名': 'The unit of the volume can only be shares or lots; leave it empty to go by the column name',
    '请求体要写成 {"ticker": "SHA:600519"}': 'The body has to be {"ticker": "SHA:600519"}',
    '请求体要写成 {"ticker": "US:SAVA", "day": "2024-11-25", "real": true}；取消确认写 false':
        'The body has to be {"ticker": "US:SAVA", "day": "2024-11-25", "real": true}; send false to take it back',
    '演示模式的行情是虚构的，不用确认': 'The prices of the demo are invented; there is nothing to confirm',
    '{day} 没有要确认的涨跌': 'There is no move to confirm on {day}',
    '{day} 没有确认过': '{day} was not confirmed',
    '这只股票导入的成交量已经是股数，不用换算。': 'The imported volumes of this stock are in shares already.',
    '你导入的价格和下载的不是一回事：两边都有的 {count} 天里，{far} 天相差超过 1%，{example}。':
        'The imported prices are not the downloaded ones: of {count} common {count:day|days}, {far} differ by more than 1%, {example}. ',
    '{text}请选一份：用导入的，还是换成下载的。': '{text}Choose one: keep the imported prices, or replace them with the downloaded ones.',
    '{text}建议换成下载的；确定自己的文件没有错，才用导入的。':
        '{text}Better take the downloaded ones; keep the imported prices only when you are sure of your file.',
    '多半是另一只股票的文件，或者单位不对。{text}': 'This is probably the file of another stock, or its unit is wrong. {text}',
    '{days}，价格大幅跳空，而这只股票的分红和拆合股还没有问到，分不清是真实的涨跌还是除权。':
        '{days}: the price jumps, and nobody has been asked about the dividends and splits of this stock yet, so a real move cannot be told from an ex-date.',
    '这段时间的收益没有算，因为行情有问题，回测也不会用它：{why}':
        'The return over these days is not worked out, because something is wrong with the prices, and no backtest would use them: {why}',
    '{days}，行情或分红有问题，回测不会用，所以这一年的涨跌没有算。打开这只股票能看到原因。':
        '{days}: something is wrong with the prices or the dividends and no backtest would use them, so the change over this year is not worked out. Open '
        'the stock to see the reason.',
    '行情更新了，分红和拆股这次没有问到，用的还是以前存的。过一会儿再更新一次。':
        'The prices are up to date, but nobody answered about dividends and splits, so the stored ones are still used. Update again in a while.',
    '行情已经是最新的，分红和拆股又问了一次，还有疑问：{why}':
        'The prices are up to date. Dividends and splits were asked for once more and are still in doubt: {why}',
    '你导入的价格有 {far} 天和下载的相差超过 1%，{example}。用的是你导入的。':
        'On {far} {far:day|days} the imported prices differ from the downloaded ones by more than 1%, {example}. The imported ones are used. ',
    '{text}你选了只用导入的，不再下载。': '{text}You chose to use only the imported prices; nothing more is downloaded.',
    '你导入的 {count} 天没有被改动；和{source}两边都有的 {both} 天，收盘价一致。':
        'The {count} imported {count:day is|days are} untouched; the closes agree with {source} on {both} common {both:day|days}. ',
    '你导入的 {count} 天还没有和下载的价格比过，联网更新一次就会比。':
        'The {count} imported {count:day has|days have} not been compared with downloaded prices yet; an update does it. ',
    '你选了只用自己导入的价格，没有下载别的。要改，就在“看数据”里打开这只股票，换成下载的。':
        'You chose to use only your imported prices, so nothing was downloaded. To change that, open the stock under Data and take the downloaded ones.',
    '有 {count} 个交易日还没有下载过（{first} 到 {last} 之间）。更新这只股票就会补上。':
        '{count} trading {count:day has|days have} never been downloaded (between {first} and {last}). An update of the stock fills them in.',
    '{source}这次给的收盘价和已经存的有 {count} 天不同（例如 {day}：原来 {before}，现在 {after}），没有别的来源能证明新的才对，所以没有保存。'
    '过一会儿再更新；要是确定新的才对，就在“看数据”里删掉这只股票，再下载一次。':
        'The closes {source} sent now differ from the stored ones on {count} {count:day|days} (for example {day}: {before} before, {after} now), and no '
        'other source confirms the new ones, so they were not stored. Update again later; if you are sure that the new ones are right, delete the '
        'stock under Data and download it again.',
    '{text}另外{more}': '{text} Also: {more}',
    '行情后来更新过，新的还没有和第二来源核对。': 'The prices were updated since, and the new ones have not been compared with a second source yet.',
    '你导入的价格和下载的不是一回事，下载的没有接在后面。请在“看数据”里打开这只股票，选一份：用导入的，还是换成下载的。':
        'The imported prices and the downloaded ones do not belong together, so the downloaded ones were not added. Open the stock under Data and '
        'choose one: keep the imported prices, or replace them with the downloaded ones.',
    '没有重新下载成功，已经存的行情没有变：{why}。请稍后再试。': 'The new download did not work, and the stored prices have not changed: {why}. Try again later.',
    '有 {count} 天的收盘价，来源后来改过，已经换成新的。用旧价格做的回测会注明。':
        'The source has corrected {count} {count:close|closes} since; the new ones are stored. Backtests made with the old prices say so.',
    '存着的分红和拆合股是按以前的规则整理的，可能不对。联网更新这只股票，就会重新整理。':
        'The stored dividends and splits were worked out by earlier rules and may be wrong. Update the stock with a network, and they are worked out anew.',
    '磁盘可能满了': 'the disk may be full',
    '数据文件夹不能写入': 'the data folder cannot be written to',
    '数据文件正被另一个程序占用': 'another program is using the data file',
    '数据文件损坏了': 'the data file is damaged',
}
