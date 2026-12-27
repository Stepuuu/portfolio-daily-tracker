"""Nine methods to begin an own strategy from, each as a rule and as code that makes the same trades (tests/backtesting/test_templates.py).

    listed()        [{id, name, text, rule, code}] for "新建策略"; ``rule`` is None where rules cannot say it (定投)

They are starting points to read and to change, not recommendations: ``text`` says in two sentences what a method does and when it does badly.
均线趋势, 突破 and 超跌反弹 are the methods of presets.py with the same names: a method is called the same and trades the same wherever it is chosen.
The others leave with "not above" where the entry is "above", so that code of the form "held while a > b" is exactly the same method.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List

from backtesting.strategies.spec import normalize_spec
from core.texts import msg


def _i(indicator: str, period: int = 0, **more: Any) -> Dict[str, Any]:
    return {"indicator": indicator, **({"period": period} if period else {}), **more}


def _if(left: Any, op: str, right: Any) -> Dict[str, Any]:
    return {"rule": "compare", "left": left, "op": op, "right": right}


def _rule(name: str, entry: Dict[str, Any], *exits: Dict[str, Any], **more: Any) -> Dict[str, Any]:
    return {"version": 2, "name": name, "entry": entry, "exits": list(exits), "position_pct": 100, **more}


_HOLD = '''from backtesting.write import *


class AlwaysHold(Strategy):
    名称 = "{name}"

    def next(self):
        if not self.bought:
            self.buy(not_before=self.today)          # {until}
'''

_SMA = '''from backtesting.write import *

名称 = "{name}"


def position(bars, days=Param(20, 2, 250, "{days}")):
    ma = sma(bars.close, days)
    return hold(bars.close > ma, bars.close < ma)      # {hold}
'''

_TWO_SMA = '''from backtesting.write import *

名称 = "{name}"


def position(bars, fast=Param(10, 2, 60, "{fast}"), slow=Param(30, 5, 250, "{slow}")):
    return sma(bars.close, fast) > sma(bars.close, slow)
'''

_CHANNEL = '''from backtesting.write import *

名称 = "{name}"


def position(bars, high_days=Param(20, 2, 250, "{high}"), low_days=Param(10, 2, 250, "{low}")):
    enter = bars.close > highest(bars.close, high_days)
    leave = bars.close < lowest(bars.close, low_days)
    return hold(enter, leave)      # {hold}
'''

_BOLL = '''from backtesting.write import *

名称 = "{name}"


def position(bars, days=Param(20, 5, 120, "{days}"), width=Param(2.0, 0.5, 4, "{width}", step=0.5)):
    upper, middle, lower = boll(bars.close, days, width)
    return hold(bars.close < lower, bars.close >= middle)
'''

_RSI = '''from backtesting.write import *


class RsiRebound(Strategy):
    名称 = "{name}"
    days = Param(14, 2, 60, "{days}")
    low = Param(30.0, 5, 50, "{low}")
    high = Param(70.0, 50, 95, "{high}")
    stop_pct = Param(8.0, 0, 50, "{stop}", step=0.5)
    max_days = Param(20, 1, 250, "{most}")

    def init(self):
        self.rsi = self.I.rsi(self.days)

    def next(self):
        if self.position:
            if self.rsi > self.high:
                self.close()
            elif self.position.days >= self.max_days:
                self.close("max_hold")
        elif self.rsi < self.low:
            self.buy(stop_pct=self.stop_pct)
'''

_MACD = '''from backtesting.write import *

名称 = "{name}"


def position(bars, fast=Param(12, 2, 60, "{fast}"), slow=Param(26, 5, 250, "{slow}"), signal=Param(9, 2, 60, "{signal}")):
    dif, dea, hist = macd(bars.close, fast, slow, signal)
    return dif > dea
'''

_VOLUME = '''from backtesting.write import *

名称 = "{name}"


def position(bars, days=Param(20, 2, 250, "{days}"), times=Param(2.0, 1, 10, "{times}", step=0.5)):
    enter = (bars.close > highest(bars.high, days)) & (bars.volume > times * sma(bars.volume, days))
    leave = bars.close < sma(bars.close, days)
    return hold(enter, leave)
'''

_MONTHLY = '''from backtesting.write import *


class MonthlyBuy(Strategy):
    名称 = "{name}"
    money = Param(5000, 100, 1000000, "{money}", step=100)

    def init(self):
        self.month = ""
        self.saved = 0             # {saved}

    def next(self):
        if self.today[:7] != self.month:
            self.month = self.today[:7]
            self.saved += self.money
            self.buy(amount=self.saved, add=True)

    def on_trade(self, trade):
        self.saved -= trade.quantity * trade.price
'''


def _all() -> List[Dict[str, Any]]:
    close, always = _i("close"), {"rule": "always"}
    until = msg("买入条件成立后一直持有，到卖出条件成立为止")
    return [
        {"id": "hold", "name": msg("一直持有"), "rule": _rule(msg("一直持有"), always), "code": _HOLD, "words": {"until": msg("从第一个能买的开盘买起，一天买不完接着买")},
         "text": msg("第一个能成交的交易日买入，一直拿到最后。它是其他方法的对照：比它差的方法，不如不动。")},
        {"id": "sma", "name": msg("均线趋势"), "rule": _rule(msg("均线趋势"), _if(close, ">", _i("sma", 20)), _if(close, "<", _i("sma", 20))),
         "code": _SMA, "words": {"days": msg("均线天数"), "hold": until},
         "text": msg("收盘价站上 20 日均线时买入，跌破时卖出。价格来回震荡时会反复买卖，手续费和滑点吃掉不少。")},
        {"id": "two_sma", "name": msg("双均线"), "rule": _rule(msg("双均线"), _if(_i("sma", 10), ">", _i("sma", 30)), _if(_i("sma", 10), "<=", _i("sma", 30))),
         "code": _TWO_SMA, "words": {"fast": msg("快线天数"), "slow": msg("慢线天数")},
         "text": msg("10 日均线在 30 日均线上方时持有。买卖比只看一条均线少，但进场和离场都更晚，急涨急跌时跟不上。")},
        {"id": "channel", "name": msg("突破"),
         "rule": _rule(msg("突破"), _if(close, ">", _i("highest_close", 20)), _if(close, "<", _i("lowest_close", 10))),
         "code": _CHANNEL, "words": {"high": msg("创几日新高买入"), "low": msg("跌破几日最低卖出"), "hold": until},
         "text": msg("收盘价超过前 20 日的最高收盘价时买入，跌破前 10 日的最低收盘价时卖出。多数突破会失败，靠少数几次大涨赚回来。")},
        {"id": "boll", "name": msg("布林带回归"),
         "rule": _rule(msg("布林带回归"), _if(close, "<", _i("boll_lower", args={"period": 20, "width": 2})),
                       _if(close, ">=", _i("boll_mid", args={"period": 20, "width": 2}))),
         "code": _BOLL, "words": {"days": msg("布林带天数"), "width": msg("几倍标准差")},
         "text": msg("收盘价跌破布林带下轨时买入，回到中轨时卖出。小赚的次数多，遇到一路下跌时会一直拿着亏损。")},
        {"id": "rsi", "name": msg("超跌反弹"),
         "rule": _rule(msg("超跌反弹"), _if(_i("rsi", 14), "<", 30), _if(_i("rsi", 14), ">", 70), stop_pct=8, max_hold_days=20),
         "code": _RSI, "words": {"days": msg("RSI 天数"), "low": msg("RSI 低于多少时买入"), "high": msg("RSI 高于多少时卖出"),
                                 "stop": msg("亏损多少止损（0 表示不用）"), "most": msg("最长持有几个交易日")},
         "text": msg("14 日 RSI 低于 30 时买入；高于 70、亏 8% 或者拿满 20 个交易日就卖出。下跌还没完时会连着止损几次。")},
        {"id": "macd", "name": "MACD",
         "rule": _rule("MACD", _if(_i("macd_dif", args={"fast": 12, "slow": 26, "signal": 9}), ">", _i("macd_dea", args={"fast": 12, "slow": 26, "signal": 9})),
                       _if(_i("macd_dif", args={"fast": 12, "slow": 26, "signal": 9}), "<=", _i("macd_dea", args={"fast": 12, "slow": 26, "signal": 9}))),
         "code": _MACD, "words": {"fast": msg("快线天数"), "slow": msg("慢线天数"), "signal": msg("信号线天数")},
         "text": msg("MACD 的 DIF 在 DEA 上方时持有。和双均线是同一类方法，反应快一些，来回买卖也多一些。")},
        {"id": "volume", "name": msg("放量突破"),
         "rule": _rule(msg("放量突破"), {"all": [_if(close, ">", _i("highest", 20)), _if(_i("volume"), ">", _i("volume_sma", 20, times=2))]},
                       _if(close, "<", _i("sma", 20))),
         "code": _VOLUME, "words": {"days": msg("看几天"), "times": msg("成交量是均量的几倍")},
         "text": msg("收盘价超过前 20 日最高价，并且成交量超过 20 日均量的 2 倍时买入，跌破 20 日均线时卖出。符合条件的日子少，交易次数常常不够下结论。")},
        {"id": "monthly", "name": msg("定投"), "rule": None, "code": _MONTHLY,
         "words": {"money": msg("每月投入多少钱"), "saved": msg("还没花掉的钱，不够买一手就攒到下个月")},
         "text": msg("每个月第一个交易日收盘后决定，用固定的钱在下一个交易日买入，不卖出。钱是分批投进去的，和一次买入的收益率不能直接比。")},
    ]


def listed(say: Callable[[str], str] = str) -> List[Dict[str, Any]]:
    """Every template: ``code`` has its names and labels as ``say`` gives them (core.texts.english for an English page)."""
    out = []
    for item in _all():
        words = {key: say(text) for key, text in {"name": item["name"], **item["words"]}.items()}
        out.append({"id": item["id"], "name": item["name"], "text": item["text"], "rule": item["rule"] and normalize_spec(item["rule"]),
                    "code": item["code"].format(**words)})
    return out


def template(template_id: str, say: Callable[[str], str] = str) -> Dict[str, Any]:
    """One of them; KeyError for an unknown id."""
    return {item["id"]: item for item in listed(say)}[template_id]
