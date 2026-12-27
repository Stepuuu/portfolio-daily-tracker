"""The English of the texts of the market rules and fees: backtesting/broker/market_rules.py, fees.py."""

ENGLISH = {
    # backtesting/broker/fees.py
    '中央结算交收费和券商平台费没有计入，可把它们算进佣金。':
        "The CCASS settlement fee and the broker's platform fee are not counted; you can include them in the "
        'commission.',
    '港股的中央结算交收费和券商平台费没有计入，可以把它们算进佣金。':
        'The settlement fee of the Hong Kong clearing house and the platform fee of the broker are not counted; you can include '
        'them in the commission.',
    '经手费和证管费不单独计算（通常已含在券商佣金里，若你的佣金不含请调高佣金率）；2015-08-01 之前沪市按股数收取的过户费没有建模，按 2015 年起的费率估算。':
        'The exchange handling fee and the regulatory fee are not counted separately (they are usually part of '
        "the broker's commission; if yours does not include them, raise the commission rate). The transfer fee "
        'that Shanghai charged by the number of shares before 2015-08-01 is not modeled; it is estimated with the '
        'rate in force since 2015.',
    'A 股的经手费和证管费没有另算，多数券商已经包在佣金里；没有包的话，请把佣金调高。':
        "The exchange's handling fees are not charged apart: most brokers include them in the commission. If yours does not, "
        'enter a higher commission.',
    '卖出时的 FINRA 交易活动费（TAF，每笔最多几美元）没有计入；费率表最后一行之后的 SEC 费率假定不变（SEC 每个财年至少调整一次）。':
        'The FINRA trading activity fee on sales (TAF, a few dollars per sale at most) is not counted. After the '
        'last row of the fee table the SEC fee rate is assumed to stay the same (the SEC changes it at least once '
        'per fiscal year).',
    '美股卖出时的 FINRA 交易活动费（TAF，每笔最多几美元）没有计入；费率表最后一行之后的 SEC 费率假定不变（SEC '
    '每个财年至少调整一次）。':
        'The FINRA trading activity fee on sales of US stocks (TAF, a few dollars per order at most) is not counted; after the '
        'last row of the fee table the SEC rate is assumed to stay the same (the SEC changes it at least once per fiscal year).',
    # backtesting/broker/market_rules.py
    '港股每手股数因股票而异（100 至数千股），没有查到，先按 100 股，请填上实际的每手股数':
        'the lot size differs from one Hong Kong stock to the next (100 to several thousand shares); it was not found, so 100 '
        'is assumed: please enter the real one',
    '每手 {lot} 股，来自腾讯财经 {day} 的报价；每手股数会调整，更早或更晚的日期可能不同':
        'one lot is {lot} shares, from the quote of Tencent Finance on {day}; lot sizes change, so '
        'earlier or later dates may have had another one',
    '无法确定 {text} 属于哪个市场, 不能套用整手、涨跌停、T+1 和费用规则 ({exc})':
        'The market of {text} cannot be told, so the rules for lots, price limits, T+1 and fees cannot be applied '
        '({exc})',
    # only in saved runs (saved_texts.RETIRED): the exemptions are in the fee schedule now
    '港股每手股数因股票而异（100 至数千股），默认按 100 股，请按实际每手股数设置':
        'the lot size differs from one Hong Kong stock to the next (100 to several thousand shares); 100 is assumed, '
        'so please set the real one',
    '港股 ETF 自 2015-02-13 起免征印花税，这里没有建模：代码无法区分港股 ETF 和股票，所有港股都按股票收取买卖各约 0.1% 的印花税，交易 ETF '
    '时成本被高估、收益被低估；中央结算交收费和券商平台费也没有计入，可把它们算进佣金。':
        'Hong Kong ETFs have been free of stamp duty since 2015-02-13, which is not modeled: a code does not tell '
        'an ETF from a stock, so every Hong Kong stock is charged the stamp duty of a stock, about 0.1% on each '
        'purchase and sale. For an ETF the costs are overstated and the return is understated. The CCASS '
        "settlement fee and the broker's platform fee are not counted either; you can include them in the "
        'commission.',
    '{symbols} 的代码在港股 ETF（含杠杆及反向产品）的代码段内：港股 ETF 自 2015-02-13 起免征印花税，这里没有建模，仍按股票收取买卖各约 0.1% 的印花税，成本被高估、收益被低估；':
        'The code of {symbols} is in the range of Hong Kong ETFs (leveraged and inverse products included). Hong '
        'Kong ETFs have been free of stamp duty since 2015-02-13, which is not modeled: the stamp duty of a '
        'stock, about 0.1% on each purchase and sale, is still charged, so the costs are overstated and the '
        'return is understated.',
    '2015-08-01 以前沪市的过户费是按股数收的，这里按后来的费率估算。':
        'Until 2015-08-01 Shanghai took the transfer fee by the number of shares; it is estimated here with the later rate.',
}
