"""The stand-in service of 看数据 and 找参数: BacktestService with stored stocks, updates and searches.

Nine invented histories under public codes, the same for the same seed: dividends, a bonus issue, a ten-for-one split, a gap, a day two
sources disagree on, one that ends early, an index. Every figure of an answer is worked out from those bars, so the page's own sums can be compared
with it. What the page asked to change is kept in ``updates``, ``deleted`` and ``imported``, the searches in ``sweeps``.
"""
from datetime import date, timedelta
import json
import math
from pathlib import Path
import random
import re
import sys
from urllib.parse import parse_qs, unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))          # before tests/, which has a folder of the same name as the package

from backtesting.data.csv_import import look   # noqa: E402
from browser_backtest3_service import BacktestService, method, whole   # noqa: E402

LAST = "2026-12-24"
FIELDS = ("open", "high", "low", "close")


def trading_days(first, last=LAST):
    """Weekdays without the first weeks of October and May and a week around the lunar new year."""
    day, end, out = date.fromisoformat(first), date.fromisoformat(last), []
    while day <= end:
        off = (day.month == 10 and day.day <= 7) or (day.month == 5 and day.day <= 3) or (day.month, day.day) == (1, 1) or (day.month == 2 and 8 <= day.day <= 14)
        if day.weekday() < 5 and not off:
            out.append(day.isoformat())
        day += timedelta(days=1)
    return out


class Stock:
    """One history. ``events``: {day: (cash, share ratio, kind)}; ``gap``: (first, last) of days that are not stored."""

    def __init__(self, ticker, name, market, currency, price, seed, drift=0.08, swing=0.28, first="2016-12-26", last=LAST, events=(), gap=None,
                 kind="stock", doubts=(), status="ok", source="腾讯财经", up_to_date=True, runs=0):
        self.ticker, self.name, self.market, self.currency, self.kind = ticker, name, market, currency, kind
        self.status, self.source, self.up_to_date, self.runs, self.doubts = status, source, up_to_date, runs, list(doubts)
        draw, whole_days = random.Random(seed), trading_days(first, last)
        self.expected = len(whole_days)
        self.dates = [day for day in whole_days if not (gap and gap[0] <= day <= gap[1])]
        missing = [day for day in whole_days if gap and gap[0] <= day <= gap[1]]
        self.gaps = [{"from": missing[0], "to": missing[-1], "days": len(missing)}] if missing else []
        self.bars = {name: [] for name in FIELDS}
        self.volume, self.factor, self.share_factor, self.events = [], [], [], []
        events, growth, shares, close, mood = dict(events), 1.0, 1.0, price, 0.0
        for day in self.dates:
            if day in events:
                cash, ratio, kind_ = events[day]
                cash = round(close * cash, 2) if cash < 1 else cash
                reference = (close - cash) / (1 + ratio)
                self.events.append({"date": day, "kind": kind_, "text": self._said(cash, ratio), "cash_per_share": cash, "share_ratio": ratio,
                                    "price_factor": round(reference / close, 8), "paid_on": day, "checked": True})
                growth, shares, close = growth * close / reference, shares * (1 + ratio), reference
            mood = 0.94 * mood + 0.06 * draw.gauss(0, 1)
            move = drift / 243 + 0.004 * mood + draw.gauss(0, swing / math.sqrt(243))
            opened = close * (1 + draw.gauss(0, 0.004))
            close = max(0.05, close * math.exp(move))
            high, low = max(opened, close) * (1 + abs(draw.gauss(0, 0.006))), min(opened, close) * (1 - abs(draw.gauss(0, 0.006)))
            for name_, value in zip(FIELDS, (opened, high, low, close)):
                self.bars[name_].append(round(value, 3 if currency == "HKD" else 2))
            close = self.bars["close"][-1]
            self.volume.append(int(3e6 * shares * math.exp(draw.gauss(0, 0.35)) * (1 + 12 * abs(move))))
            self.factor.append(round(growth, 8))
            self.share_factor.append(shares)

    @staticmethod
    def _said(cash, ratio):
        parts = [f"每股分红 {cash:g} 元"] if cash else []
        if ratio == int(ratio) and ratio:
            parts.append(f"1 股拆成 {1 + ratio:g} 股")
        elif ratio:
            parts.append(f"每 10 股送 {10 * ratio:g} 股")
        return "，".join(parts)

    def grown(self, begin=0):
        """The closes with dividends and splits, from a day on."""
        return [close * factor for close, factor in zip(self.bars["close"][begin:], self.factor[begin:])]


STOCKS = [
    Stock("SHA:600519", "贵州茅台", "CN", "CNY", 340, 11, drift=0.17, events={f"{year}-06-2{4 if year % 2 else 5}": (0.018, 0, "cash") for year in range(2017, 2027)}, runs=14),
    Stock("SHE:300750", "宁德时代", "CN", "CNY", 60, 5, drift=0.24, swing=0.42, first="2018-06-11", events={"2023-04-26": (2.52, 0.8, "bonus"), "2024-04-30": (5.02, 0, "cash"), "2025-04-22": (4.55, 0, "cash"), "2026-04-22": (6.9, 0, "cash")}, runs=3),
    Stock("SHA:510300", "沪深300ETF", "CN", "CNY", 3.4, 7, drift=0.05, swing=0.18, kind="etf", events={f"{year}-01-18": (0.02, 0, "cash") for year in range(2018, 2027)}),
    Stock("SHA:601398", "工商银行", "CN", "CNY", 4.4, 23, drift=0.03, swing=0.16, last="2026-11-13", gap=("2019-07-01", "2019-07-18"), up_to_date=False, status="bad",
          events={f"{year}-07-1{year % 5}": (0.05, 0, "cash") for year in range(2017, 2027) if year != 2019}),
    Stock("HKG:00700", "腾讯控股", "HK", "HKD", 190, 31, drift=0.12, swing=0.36, gap=("2024-12-24", "2024-12-24"), status="warn", events={f"{year}-05-1{5 + year % 3}": (0.01, 0, "cash") for year in range(2017, 2027)}, runs=4),
    Stock("HKG:09988", "阿里巴巴-W", "HK", "HKD", 176, 43, drift=-0.02, swing=0.45, first="2019-11-26", up_to_date=False, last="2026-12-18", status="unknown"),
    Stock("NASDAQ:NVDA", "英伟达", "US", "USD", 108, 17, drift=0.5, swing=0.44, source="雅虎财经", events={"2021-07-20": (0, 3, "split"), "2024-06-10": (0, 9, "split")}),
    Stock("NASDAQ:AAPL", "苹果", "US", "USD", 90, 71, drift=0.2, swing=0.27, first="2015-01-05", source="雅虎财经", events={**{f"{year}-{month:02d}-1{2 if month != 8 else 1}": (0.2, 0, "cash") for year in range(2017, 2027) for month in (5, 8)}, "2020-08-31": (0, 3, "split")}),
    Stock("IDX:000300", "沪深300", "CN", "CNY", 3400, 13, drift=0.04, swing=0.18, kind="index", last="2020-12-31", up_to_date=False, status="unknown"),
]


def average(values, period):
    out, total = [], 0.0
    for at, value in enumerate(values):
        total += value - (values[at - period] if at >= period else 0)
        out.append(total / period if at >= period - 1 else None)
    return out


def smooth(values, weight):
    out, last = [], None
    for value in values:
        last = value if last is None else last + weight * (value - last)
        out.append(last)
    return out


def lines_of(stock, spec):
    """The indicators of a request, in the prices (and shares) of each day, as the service names them."""
    grown = stock.grown()
    high, low = ([value * factor for value, factor in zip(stock.bars[name], stock.factor)] for name in ("high", "low"))
    out = []

    def add(key, label, values, pane="price", group="price", scale="price", by=None):
        by = by or (stock.factor if scale == "price" else [1] * len(values))
        out.append({"key": key, "label": label, "pane": pane, "group": group, "scale": scale, "values": [None if value is None else round(value / part, 4) for value, part in zip(values, by)]})

    for item in filter(None, spec.split(",")):
        name, *numbers = item.split(":")
        first = int(float(numbers[0])) if numbers else 0
        if name == "sma":
            add(f"sma({first})", f"SMA {first}", average(grown, first))
        elif name == "ema":
            add(f"ema({first})", f"EMA {first}", smooth(grown, 2 / (first + 1)))
        elif name == "boll":
            middle, squares, width = average(grown, first), average([value * value for value in grown], first), float(numbers[1])
            spread = [None if a is None else math.sqrt(max(0, b - a * a)) for a, b in zip(middle, squares)]
            for key, label, side in (("upper", "BOLL+", 1), ("mid", "BOLL", 0), ("lower", "BOLL-", -1)):
                add(f"boll_{key}({first},{numbers[1]})", f"{label} {first}/{numbers[1]}", [None if a is None else a + side * width * b for a, b in zip(middle, spread)])
        elif name in ("highest", "lowest"):
            pick, source = (max, high) if name == "highest" else (min, low)
            add(f"{name}({first})", f"前 {first} 日最{'高' if name == 'highest' else '低'}价", [None if at < first else pick(source[at - first:at]) for at in range(len(source))])
        elif name == "volume_sma":
            add(f"volume_sma({first})", f"{first} 日均量", average([volume / part for volume, part in zip(stock.volume, stock.share_factor)], first), "own", "volume", "none",
                [1 / part for part in stock.share_factor])
        elif name == "rsi":
            moves = [0, *(b - a for a, b in zip(grown, grown[1:]))]
            up, down = smooth([max(move, 0) for move in moves], 1 / first), smooth([max(-move, 0) for move in moves], 1 / first)
            add(f"rsi({first})", f"RSI {first}", [None if at < first else 100 * a / ((a + b) or 1) for at, (a, b) in enumerate(zip(up, down))], "own", "rsi", "none")
        elif name == "macd":
            fast, slow, signal = (int(float(number)) for number in numbers)
            dif = [a - b for a, b in zip(smooth(grown, 2 / (fast + 1)), smooth(grown, 2 / (slow + 1)))]
            dea = smooth(dif, 2 / (signal + 1))
            tail = ",".join(numbers)
            add(f"macd_dif({tail})", f"DIF {fast}/{slow}", dif, "own", "macd")
            add(f"macd_dea({tail})", f"DEA {fast}/{slow}/{signal}", dea, "own", "macd")
            add(f"macd_hist({tail})", f"MACD {fast}/{slow}/{signal}", [a - b for a, b in zip(dif, dea)], "own", "macd")
        elif name == "kdj":
            raw = [50 if at < first else 100 * (grown[at] - min(low[at - first + 1:at + 1])) / ((max(high[at - first + 1:at + 1]) - min(low[at - first + 1:at + 1])) or 1) for at in range(len(grown))]
            k = smooth(raw, 1 / float(numbers[1]))
            add(f"kdj_k({','.join(numbers)})", f"K {first}/{numbers[1]}", k, "own", "kdj", "none")
            add(f"kdj_d({','.join(numbers)})", f"D {'/'.join(numbers)}", smooth(k, 1 / float(numbers[2])), "own", "kdj", "none")
        elif name == "atr":
            before = [grown[0], *grown]
            add(f"atr({first})", f"ATR {first}", smooth([max(a, c) - min(b, c) for a, b, c in zip(high, low, before)], 1 / first), "own", "atr")
    return out


def deepest(values):
    top, worst = values[0], 0.0
    for value in values:
        top = max(top, value)
        worst = min(worst, value / top - 1)
    return round(worst, 6)


def figures(values, days):
    total, years = values[-1] / values[0] - 1, days / 365.25
    moves = [b / a - 1 for a, b in zip(values, values[1:])]
    mean = sum(moves) / max(1, len(moves))
    swing = math.sqrt(sum((move - mean) ** 2 for move in moves) / max(1, len(moves) - 1)) * math.sqrt(243)
    return {"total_return": round(total, 6), "annualized_return": round((1 + total) ** (1 / years) - 1, 6) if years >= 0.99 else None,
            "volatility": round(swing, 6), "max_drawdown": deepest(values)}


def gone_days(first, last):
    return (date.fromisoformat(last) - date.fromisoformat(first)).days


# -- 找参数

def crossing(stock, fast, slow, begin, end):
    """Double averages on the days begin..end (positions): daily returns, those of the same exposure, closed trades."""
    grown = stock.grown()
    quick, calm = average(grown, fast), average(grown, slow)
    held, own, hold, trades, days = 0, [], [], 0, 0
    for at in range(begin, end + 1):
        move = grown[at] / grown[at - 1] - 1 if at > begin else 0.0
        wanted = int(quick[at - 1] is not None and calm[at - 1] is not None and quick[at - 1] > calm[at - 1]) if at > begin else 0
        trades += held and not wanted
        own.append(wanted * move - 0.0011 * abs(wanted - held))
        hold.append(move)
        held, days = wanted, days + wanted
    return own, [days / len(hold) * move for move in hold], hold, trades, days


def grow(moves):
    out, value = [], 1.0
    for move in moves:
        value *= 1 + move
        out.append(value)
    return out


def part_figures(stock, params, begin, end):
    own, same, _, trades, days = crossing(stock, params["fast"], params["slow"], begin, end)
    line = grow(own)
    row = figures(line, gone_days(stock.dates[begin], stock.dates[end]))
    yearly = row["annualized_return"] if row["annualized_return"] is not None else row["total_return"]
    return {"total_return": round(line[-1] - 1, 6), "annualized_return": row["annualized_return"], "max_drawdown": row["max_drawdown"],
            "sharpe_ratio": round(yearly / row["volatility"], 4) if row["volatility"] else None, "calmar_ratio": round(yearly / -row["max_drawdown"], 4) if row["max_drawdown"] else None,
            "closed_trades": trades, "fills": 2 * trades + (days > 0), "fees_total": 12.5 * trades, "same_exposure_return": round(grow(same)[-1] - 1, 6)}


SAID = {"ahead": "样本外收益 {own}，每天保持同样仓位是 {same}，一直持有是 {hold}。试了 {tries} 组，扣除碰巧挑中的成分后，它比同样仓位的持有更好的把握是 {sure}；这只是一段历史，不代表以后也会这样。",
        "no_evidence": "没有证据说明它比同样仓位的持有更好：试了 {tries} 组，扣除碰巧挑中的成分后，把握是 {sure}，要到 95% 才算数。样本外收益 {own}，每天保持同样仓位是 {same}，一直持有是 {hold}。",
        "behind": "样本外收益 {own}，每天保持同样仓位是 {same}，一直持有是 {hold}，没有跑赢同样仓位的持有。",
        "few_trades": "整段时间只完成 {trades} 笔交易（少于 10 笔），看不出这组参数好不好。样本外收益 {own}，每天保持同样仓位是 {same}，一直持有是 {hold}。",
        "no_trades": "样本外一次都没有交易，无法检验这组参数。", "unknown": "样本外缺少可比较的收益，无法判断。"}
YEARS = {"1y": 1, "3y": 3, "5y": 5, "10y": 10}


def searched(stock, body, finding=None):
    """One stock of a search: its rows in the order of the training part, the verdict and the walk-forward line."""
    begin = next(at for at, day in enumerate(stock.dates) if day >= f"{int(LAST[:4]) - YEARS[body['period']]}{LAST[4:]}")
    end = len(stock.dates) - 1
    cut = begin + int((end - begin + 1) * body["train_ratio"])
    grid = {"fast": [10], "slow": [30], **body["grid"]}
    combos = [{"fast": fast, "slow": slow} for fast in grid["fast"] for slow in grid["slow"] if fast < slow]
    rows = [{"params": params, "train": part_figures(stock, params, begin, cut - 1), "test": part_figures(stock, params, cut, end)} for params in combos]

    def order(part):
        return sorted(rows, key=lambda row: (part == "train" and not row[part]["fills"], -(row[part][body["metric"]] or 0)))
    for part in ("test", "train"):
        for place, row in enumerate(order(part), 1):
            row[f"{part}_rank"] = place
    rows = order("train")
    best, grown = rows[0], stock.grown()

    def span(first, last):
        return {"start": stock.dates[first], "end": stock.dates[last], "bars": last - first + 1, "hold_return": round(grown[last] / grown[first] - 1, 6)}
    train, test = span(begin, cut - 1), span(cut, end)
    own, same = best["test"]["total_return"], best["test"]["same_exposure_return"]
    code = finding or ("behind" if own <= same else "no_evidence")
    sure = {"ahead": 0.9612, "behind": 0.2841, "no_evidence": 0.6183}.get(code)

    def said(value):
        return f"{100 * value:+.1f}%"
    text = SAID[code].format(own=said(own), same=said(same), hold=said(test["hold_return"]), tries=len(rows), sure=f"{int(100 * (sure or 0))}%", trades=best["test"]["closed_trades"])
    walk = None
    if end - begin > 504 + 126:
        dates, net, equal, picks, a, b = [stock.dates[begin + 503]], [1.0], [1.0], [], 1.0, 1.0
        for first in range(begin + 504, end + 1, 126):
            last = min(first + 125, end)

            def ratio(params):
                moves = crossing(stock, params["fast"], params["slow"], first - 504, first - 1)[0]
                mean = sum(moves) / len(moves)
                return mean / (math.sqrt(sum((move - mean) ** 2 for move in moves)) or 1)
            params = max(combos, key=ratio)
            mine, equals, *_ = crossing(stock, params["fast"], params["slow"], first - 1, last)
            for at in range(1, len(mine)):
                a, b = a * (1 + mine[at]), b * (1 + equals[at])
                dates.append(stock.dates[first - 1 + at]), net.append(round(a, 6)), equal.append(round(b, 6))
            picks.append({"from": stock.dates[first], "to": stock.dates[last], "params": params, "text": f"快线 {params['fast']} · 慢线 {params['slow']}"})
        walk = {"dates": dates, "net": net, "same_exposure": equal, "total_return": round(a - 1, 6), "same_exposure_return": round(b - 1, 6), "picks": picks}
    return {"ticker": stock.ticker, "name": stock.name, "currency": stock.currency, "error": None, "warmup": 120, "train": train, "test": test, "metric_used": body["metric"], "rows": rows,
            "verdict": {"code": code, "text": text, "closed_trades": best["test"]["closed_trades"], "deflated_sharpe": sure, "tries": len(rows), "same_exposure_return": same}, "walk_forward": walk,
            "note": None, "failed": [], "best_run": {"run_id": "whole1", "trust": {"verdict": "warn", "title": "看不出好坏", "text": "", "checks": []}}}


def spread(stock, body, params):
    """One setting over the whole time: what the service answers for an empty grid."""
    begin = next(at for at, day in enumerate(stock.dates) if day >= f"{int(LAST[:4]) - YEARS[body['period']]}{LAST[4:]}")
    end, grown = len(stock.dates) - 1, stock.grown()
    found = part_figures(stock, params, begin, end)
    held = [value / grown[begin] for value in grown[begin:end + 1]]
    code = "few_trades" if found["closed_trades"] < 10 else "behind" if found["total_return"] <= found["same_exposure_return"] else "no_evidence"
    text = {"few_trades": f"整段时间只完成 {found['closed_trades']} 笔交易（少于 10 笔），看不出它好不好。", "behind": "没有跑赢同样仓位的持有。", "no_evidence": "没有证据说明它比同样仓位的持有更好。"}[code]
    return {"ticker": stock.ticker, "name": stock.name, "currency": stock.currency, "error": None, "warmup": 60, "note": "本金不够买一手的日子有 12 天，数字说明不了什么。" if stock.ticker == "SHA:600519" else None, "best_run": None,
            "whole": {"start": stock.dates[begin], "end": stock.dates[end], "bars": end - begin + 1, "exposure": 0.55, "hold_return": round(held[-1] - 1, 6), "hold_drawdown": figures(held, 1)["max_drawdown"], **found},
            "verdict": {"code": code, "text": text, "closed_trades": found["closed_trades"], "deflated_sharpe": 0.41, "tries": 3, "same_exposure_return": found["same_exposure_return"]}}


def spread_result(name, body, stocks):
    params = {"fast": 10, "slow": 30, **body.get("params", {})}
    rows = [spread(stocks[ticker], body, params) if ticker in stocks else {"ticker": ticker, "name": None, "currency": "CNY", "error": "没有取到行情：来源没有这个代码"} for ticker in body["tickers"]]
    known = [row["whole"] for row in rows if not row["error"]]
    over = [sum(row["total_return"] > row[key] for row in known) for key in ("same_exposure_return", "hold_return")]
    return {"sweep_id": name, "kind": "stocks", "preset": body.get("preset"), "strategy": body.get("strategy"), "preset_name": "双均线", "param_labels": {"fast": "快线", "slow": "慢线"}, "grid_keys": [], "grid": {},
            "params": body.get("params", {}), "start_date": None, "end_date": None, "metric": body["metric"], "metric_label": "夏普比率", "train_ratio": body["train_ratio"], "period": body["period"], "capital": body.get("capital"),
            "combos": 1, "skipped": 0, "demo": False, "tickers": rows, "summary": f"{len(known)} 只股票里，{over[0]} 只跑赢同样仓位的持有，{over[1]} 只跑赢一直持有。",
            "caveats": ["总有几只股票碰巧好看：看整体，不要只看最好的那一只。", "“同样仓位”是每天都拿着这只股票，拿的比例和这个方法平均的仓位一样，不买不卖，也不算费用。", "结果已扣除佣金、税费和滑点。"]}


def search_result(name, body, stocks, finding=None):
    if not body["grid"]:
        return spread_result(name, body, stocks)
    grid = {"fast": [10], "slow": [30], **body["grid"]}
    combos = [(fast, slow) for fast in grid["fast"] for slow in grid["slow"]]
    kept = [pair for pair in combos if pair[0] < pair[1]]
    return {"sweep_id": name, "kind": "settings", "summary": None, "preset": body.get("preset"), "strategy": body.get("strategy"), "preset_name": "双均线", "param_labels": {"fast": "快线", "slow": "慢线"}, "grid_keys": list(body["grid"]), "grid": body["grid"],
            "params": {}, "start_date": None, "end_date": None, "metric": body["metric"], "metric_label": "夏普比率", "train_ratio": body["train_ratio"], "period": body["period"], "capital": body.get("capital"),
            "combos": len(kept), "skipped": len(combos) - len(kept), "demo": False,
            "tickers": [searched(stocks[ticker], body, finding) if ticker in stocks else {"ticker": ticker, "name": None, "currency": "CNY", "error": "没有取到行情：来源没有这个代码"} for ticker in body["tickers"]],
            "caveats": [f"每个标的试了 {len(kept)} 组参数，试得越多，训练期第一名越可能只是运气，请以样本外为准。", "样本外只检验一次才有意义：看过结果再回头改参数，样本外也就变成了训练数据。",
                        "结果已扣除佣金、税费和滑点；两段各自从全额本金、空仓开始。"]}


#: What the events of a stock leave to say, what was not counted first.
REMARKS = [{"date": f"202{year}-05-1{year}", "text": f"202{year}-05-1{year}：每股分红 0.{year} 港元只有一处来源，没有计入。" if year < 2 else f"202{year}-05-1{year}：两处来源的数目差 0.01，取了新浪的。",
            "kind": "missing" if year < 2 else "remark"} for year in range(6)]
NOT_ALIKE = "你导入了 2023-01-03 到 2024-12-31 的 484 天，其中 12 天的收盘价和下载的不一样。选好用哪一份以前，这只股票不能回测。"
ADJUSTED_ONLY = "只有你导入的前复权价格，没有当时的真实价格，画不出图，也不能按真实价格回测。"


class DataService(BacktestService):
    """``slow``: reads an update takes per stock; ``failing``: codes whose update fails; ``kept`` False: the demo."""

    def __init__(self, run):
        super().__init__(run)
        self.stocks = {stock.ticker: stock for stock in STOCKS}
        self.updates, self.jobs, self.deleted, self.imported, self.asked = [], {}, [], [], []
        self.slow, self.failing, self.stored = 1, set(), True
        self.old, self.latest = [], None
        # The stocks whose imported prices do not agree with the download, and what was chosen for them.
        self.own, self.chosen = {}, []
        self.files = Path(".")                       # where the files lie that are chosen in the dialog
        # Stocks whose dividends nobody asked for yet; days that look like a split, {ticker: {day: change}}, and which of them the owner called real.
        self.unasked, self.jumps, self.real = set(), {}, set()
        self.sweeps, self.searches, self.finding, self.pace, self.cancelled = [], {}, None, 1, set()

    # -- 看数据

    def item(self, stock):
        return {"ticker": stock.ticker, "name": stock.name, "market": stock.market, "kind": stock.kind, "first": stock.dates[0], "last": stock.dates[-1], "bars": len(stock.dates),
                "expected": stock.expected, "missing": stock.expected - len(stock.dates), "up_to_date": stock.up_to_date, "status": stock.status, "problems": len([1 for check in self.checks(stock) if check["status"] in ("warn", "bad")]),
                "events": None if stock.ticker in self.unasked else len(stock.events), "source": stock.source, "fetched_at": "2026-12-25T18:00:00+08:00", "runs": stock.runs, "gaps": stock.gaps,
                "choose": self.own.get(stock.ticker) in ("ask", "false"), "unasked": stock.ticker in self.unasked, "word": "还没有问过分红" if stock.ticker in self.unasked else None}

    def checks(self, stock):
        jumps = [{"date": day, "change": change, "confirmed": (stock.ticker, day) in self.real, "can_confirm": (stock.ticker, day) not in self.real}
                 for day, change in self.jumps.get(stock.ticker, {}).items()]
        asks = [jump["date"] for jump in jumps if not jump["confirmed"]]
        def check(name, status, title, text, dates=()):
            return {"id": name, "status": status, "title": title, "text": text, "count": len(dates), "dates": list(dates)}
        lost = stock.expected - len(stock.dates)
        days = [day for day in trading_days(stock.gaps[0]["from"], stock.gaps[0]["to"])] if stock.gaps else []
        return [
            check("sessions", "bad", "交易日是否齐全", f"缺 {lost} 个交易日的 K 线：{days[0]} 等 {lost} 天。第二来源在这些天有成交。", days) if stock.status == "bad"
            else check("sessions", "warn", "交易日是否齐全", f"缺 {days[0]} 这一天的 K 线。", days) if lost else check("sessions", "ok", "交易日是否齐全", f"{len(stock.dates):,} 个交易日都有 K 线。"),
            {**(check("moves", "bad", "涨跌是否合理", f"{asks[0]} 的涨跌像是漏了一次拆股。", asks) if asks else check("moves", "ok", "涨跌是否合理", "有一天的大涨大跌是你确认过的。")), "days": jumps} if jumps else
            check("moves", "ok", "涨跌是否合理", "每天的开盘和收盘都在涨跌停价以内。" if stock.market == "CN" else "没有原因不明的大幅跳空。"),
            check("events", "unknown", "分红和拆合股", "还没有问过分红和拆股，所以这里的收益不含分红。更新这只股票就会问。") if stock.ticker in self.unasked
            else {**check("events", "warn", "分红和拆合股", f"{len(stock.events)} 次，有 {len(REMARKS)} 处要留意。"), "notes": REMARKS} if stock.ticker == "HKG:00700"
            else check("events", "ok", "分红和拆合股", f"{len(stock.events)} 次，两处来源一致。"),
            check("second_source", "unknown", "和第二来源核对", "没有第二处来源的价格可以核对。") if stock.status == "unknown"
            else check("second_source", "warn", "和第二来源核对", "收盘价有 3 天和雅虎财经不同：2025-03-20、2025-06-11、2026-02-26。", ["2025-03-20", "2025-06-11", "2026-02-26"]) if stock.status == "warn"
            else check("second_source", "ok", "和第二来源核对", "收盘价都和第二来源一致。"),
            check("half_days", "ok", "没有成交的日子", "每根 K 线都有成交。"), check("scale", "ok", "成交量的单位", "成交额和成交量对得上。"),
            check("fresh", "ok" if stock.up_to_date else "warn", "数据的截止日", f"数据到 {stock.dates[-1]}。" if stock.up_to_date else f"数据只到 {stock.dates[-1]}，{LAST} 已经收盘。")]

    def series(self, ticker, start=None, lines=""):
        stock = self.stocks.get(ticker)
        if self.own.get(ticker) == "adjusted":
            return {"ticker": ticker, "name": "中国平安", "currency": "CNY", "stored": None, "dates": [], **{name: [] for name in (*FIELDS, "volume", "factor", "share_factor")},
                    "events": [], "source": None, "provisional_last": False, "indicators": [], "adjusted_only": "qfq", "note": ADJUSTED_ONLY}
        if stock is None:
            return {"ticker": ticker, "name": None, "currency": "CNY", "stored": None, "dates": [], **{name: [] for name in (*FIELDS, "volume", "factor", "share_factor")},
                    "events": [], "source": None, "provisional_last": False, "indicators": []}
        begin = start or f"{int(stock.dates[-1][:4]) - 10}{stock.dates[-1][4:]}"
        at = next((index for index, day in enumerate(stock.dates) if day >= begin), 0)
        first, shares = stock.factor[at], stock.share_factor[at]
        return {"ticker": ticker, "name": stock.name, "currency": stock.currency, "stored": {"first": stock.dates[0], "last": stock.dates[-1]}, "dates": stock.dates[at:],
                **{name: stock.bars[name][at:] for name in FIELDS}, "volume": stock.volume[at:], "factor": [round(value / first, 8) for value in stock.factor[at:]],
                "share_factor": [value / shares for value in stock.share_factor[at:]], "events": [event for event in stock.events if event["date"] > stock.dates[at]], "events_known": ticker not in self.unasked,
                "source": stock.source, "provisional_last": False, "indicators": [{**line, "values": line["values"][at:]} for line in lines_of(stock, lines)]}

    def stats(self, stock):
        last, spans = stock.dates[-1], []
        for key, years in (("1y", 1), ("3y", 3), ("5y", 5), ("10y", 10), ("all", None)):
            begin = f"{int(last[:4]) - years}{last[4:]}" if years else stock.dates[0]
            if years and begin < stock.dates[0]:
                continue
            at = max(index for index, day in enumerate(stock.dates) if day <= begin) if years else 0
            row = figures(stock.grown(at), gone_days(stock.dates[at], last))
            spans.append({"key": key, "start": stock.dates[at], **row, "sharpe": round((row["annualized_return"] or 0) / row["volatility"], 2)})
        grown, yearly = stock.grown(), []
        for year in range(int(stock.dates[0][:4]) + (stock.dates[0][5:] > "12-20"), int(last[:4]) + 1):
            inside = [index for index, day in enumerate(stock.dates) if day.startswith(str(year))]
            values = grown[max(0, inside[0] - 1):inside[-1] + 1]
            yearly.append({"year": year, "partial": str(year) == last[:4] or inside[0] == 0, "total_return": round(values[-1] / values[0] - 1, 6), "max_drawdown": deepest(values)})
        paid = round(sum(event["cash_per_share"] for event in stock.events if gone_days(event["date"], last) < 365), 4)
        known = stock.ticker not in self.unasked
        if not known:
            paid, spans, yearly = None, [{**row, "dividends": False} for row in spans], [{**row, "dividends": False} for row in yearly]
        return {"ticker": stock.ticker, "currency": stock.currency, "last": last, "spans": spans, "yearly": yearly, "dividends": known,
                "dividends_note": None if known else "还没有问过分红，下面的收益不含分红。", "notes": [], "dividends_12m": paid, "dividend_yield": None if paid is None else round(paid / stock.bars["close"][-1], 6)}

    def quotes(self):
        """The last close, its change and the year behind it, with dividends, for every stock."""
        out = {}
        for stock in self.stocks.values():
            grown, last = stock.grown(), stock.dates[-1]
            begin = f"{int(last[:4]) - 1}{last[4:]}"
            at = max((index for index, day in enumerate(stock.dates) if day <= begin), default=0)
            year = grown[at:]
            out[stock.ticker] = {"last": last, "close": stock.bars["close"][-1], "change": round(grown[-1] / grown[-2] - 1, 6), "year": round(year[-1] / year[0] - 1, 6),
                                 "spark": [round(year[round(place * (len(year) - 1) / 39)] / year[0], 4) for place in range(40)], "dividends": stock.ticker not in self.unasked}
        return out

    def quality(self, stock):
        second = None if stock.status == "unknown" else {"name": "雅虎财经", "days": len(stock.dates), "same": 1.0, "differences": [], "more": 0}
        if stock.status == "warn":
            second.update(same=round(1 - 3 / len(stock.dates), 6), differences=[{"date": day, "field": "收盘价", "ours": close, "theirs": round(close - 0.5, 3)} for day, close in
                          ((day, stock.bars["close"][stock.dates.index(day)]) for day in ("2025-03-20", "2025-06-11", "2026-02-26"))])
        return {"ticker": stock.ticker, "status": "bad" if any(check["status"] == "bad" for check in self.checks(stock)) else stock.status, "checked_at": "2026-12-25T18:00:02+08:00", "checks": self.checks(stock), "second_source": second,
                "imported": {"days": 484, "first": "2023-01-03", "last": "2024-12-31", "status": "warn", "text": NOT_ALIKE, "keep": "import" if self.own[stock.ticker] == "import" else None,
                             "choose": self.own[stock.ticker] in ("ask", "false"), "can_keep": self.own[stock.ticker] != "false"} if stock.ticker in self.own else None}

    def compare(self, tickers, start):
        stocks = [self.stocks[ticker] for ticker in tickers if ticker in self.stocks]
        common = sorted(set.intersection(*({day for day in stock.dates if day >= (start or "")} for stock in stocks))) if stocks else []
        grown = [[value for day, value in zip(stock.dates, stock.grown()) if day in (inside := set(common))] for stock in stocks]
        moves = [[b / a - 1 for a, b in zip(values, values[1:])] for values in grown]

        def alike(one, other):
            a, b = sum(one) / len(one), sum(other) / len(other)
            return round(sum((x - a) * (y - b) for x, y in zip(one, other)) / math.sqrt(sum((x - a) ** 2 for x in one) * sum((y - b) ** 2 for y in other)), 4)
        return {"dates": common, "missing": [ticker for ticker in tickers if ticker not in self.stocks],
                "warnings": ["几只的币种不同，没有换算汇率。"] if len({stock.currency for stock in stocks}) > 1 else [],
                "lines": [{"ticker": stock.ticker, "name": stock.name, "currency": stock.currency, "values": [round(value / values[0], 6) for value in values], **figures(values, gone_days(common[0], common[-1]))} for stock, values in zip(stocks, grown)],
                "correlation": [[alike(one, other) for other in moves] for one in moves]}

    def begin(self, body):
        waiting = [item["ticker"] for item in self.old if not item.get("stored")]
        tickers = [*self.stocks, *(ticker for ticker in waiting if ticker not in self.stocks)] if body["tickers"] == "all" else waiting if body["tickers"] == "old" else body["tickers"]
        if body["tickers"] == "unasked":
            tickers = sorted(self.unasked)
        self.unasked -= set(tickers)
        job = f"u{len(self.updates)}"
        self.updates.append(body)
        self.jobs[job], self.latest = {"reads": 0, "tickers": tickers, "until": None}, job
        return self.job(job)

    def job(self, name):
        """One stock is done with every ``slow`` reads. ``until``: stopped, the stocks from there on are not begun."""
        state = self.jobs[name]
        done = min(len(state["tickers"]), state["reads"] // self.slow)
        until = len(state["tickers"]) if state["until"] is None else state["until"]
        done = min(done, until)
        state["reads"] += 1
        items = []
        for at, ticker in enumerate(state["tickers"]):
            status = ("failed" if ticker in self.failing else "done") if at < done else "running" if at == done and at < until else "waiting"
            if status == "done" and ticker not in self.stocks:
                self.stocks[ticker] = Stock(ticker, "中国平安" if ticker == "SHA:601318" else None, "CN", "CNY", 40, 99)
            stock = self.stocks.get(ticker)
            items.append({"ticker": ticker, "status": status, "added": {"HKG:09988": 4, "SHA:601398": 29}.get(ticker, 0 if stock else 2400) if status == "done" else 0,
                          "last": LAST if status == "done" else None, "message": "来源没有回答，请稍后再试" if status == "failed" else "腾讯财经" if status == "running" else "已取消，没有更新。" if at >= until else None})
            if status == "done" and stock:
                stock.up_to_date = True
                for item in self.old:
                    item["stored"] = item.get("stored") or item["ticker"] == ticker
        return {"id": name, "status": "running" if done < until else "done" if until == len(items) else "cancelled", "done": done, "total": len(items), "items": items}

    def search(self, name):
        """Running for three reads (``pace`` of them for a longer one)."""
        state = self.searches[name]
        state["reads"] += 1
        share = state["reads"] / (3 * self.pace + 1)
        ticker = state["body"]["tickers"][0]
        known = next((stock.name for stock in self.stocks.values() if stock.ticker == ticker), ticker) if isinstance(self.stocks, dict) else ticker
        blank = {"run_id": name, "stage_detail": ticker, "stage_text": f"正在试{known}", "progress": min(1, share), "error": None, "result": None}
        if name in self.cancelled:
            return {**blank, "status": "cancelled"}
        if share < 1:
            return {**blank, "status": "running"}
        if "result" not in state:
            state["result"] = search_result(name, state["body"], self.stocks, self.finding)
        return {**blank, "status": "completed", "progress": 1.0, "result": state["result"]}

    # -- the routes

    def answer(self, route):
        request, url = route.request, urlparse(route.request.url)
        path, query = url.path.removeprefix("/api/backtest"), {key: value[0] for key, value in parse_qs(url.query).items()}
        found = re.fullmatch(r"/data/(series|stats|quality|cache|update)/([^/]+)", path)
        name = unquote(found.group(2)) if found else ""
        kind = found.group(1) if found else ""
        if path == "/data/catalog":
            again, rows = len([item for item in self.old if not item.get("stored")]), sum(item["rows"] for item in self.old)
            text = f"{again} 只股票的行情是旧版本存的，新的回测不用它，要重新下载。" if again else f"旧版本留下的 {rows} 行行情，现在的程序不用它。"
            route.fulfill(json={"kept": True, "items": [self.item(stock) for stock in self.stocks.values()] if self.stored else [], "old": self.old,
                                "old_note": {"text": text, "again": again, "rows": rows} if self.old else None,
                                "unasked_note": {"text": f"{len(self.unasked)} 只股票还没有问过分红，收益不含分红。", "count": len(self.unasked)} if self.unasked else None})
        elif path == "/data/quotes":
            route.fulfill(json={"quotes": self.quotes()})
        elif path == "/data/look-csv":
            name_ = re.search(r'filename="([^"]+)"', request.post_data_buffer.decode("utf-8", "replace")).group(1)
            route.fulfill(json=look((self.files / name_).read_bytes()))            # a browser tells only the name of a file, not what is in it
        elif path == "/data/real-move":
            body = request.post_data_json
            (self.real.add if body["real"] else self.real.discard)((body["ticker"], body["day"]))
            route.fulfill(json=self.quality(self.stocks[body["ticker"]]))
        elif path == "/data/imported" and request.method == "POST":
            body = request.post_data_json
            self.chosen.append(body)
            if body["keep"] == "import":
                self.own[body["ticker"]] = "import"
            else:
                del self.own[body["ticker"]]
            route.fulfill(json={**body, "job": self.begin({"tickers": [body["ticker"]], "again": True}) if body["keep"] == "download" else None})
        elif kind == "series":
            self.asked.append(query.get("lines", ""))
            route.fulfill(json=self.series(name, query.get("start"), query.get("lines", "")))
        elif kind in ("stats", "quality") and name in self.stocks:
            route.fulfill(json=getattr(self, kind)(self.stocks[name]))
        elif path == "/sweeps" and request.method == "POST":
            self.sweeps.append(request.post_data_json)
            name_ = f"s{len(self.sweeps)}"
            self.searches[name_] = {"reads": 0, "body": self.sweeps[-1]}
            route.fulfill(status=202, json={"sweep_id": name_, "runs": 41})
        elif path.startswith("/sweeps/"):
            name_, _, cancel = path.removeprefix("/sweeps/").partition("/")
            if cancel:
                self.cancelled.add(name_)
            route.fulfill(json=self.search(name_)) if name_ in self.searches else route.fulfill(status=404, json={"detail": "没有这次搜索"})
        elif path == "/data/compare":
            route.fulfill(json=self.compare(query["tickers"].split(","), query.get("start")))
        elif path == "/data/update" and request.method == "POST":
            route.fulfill(status=202, json=self.begin(request.post_data_json))
        elif path == "/data/update":
            route.fulfill(json={"job": self.job(self.latest) if self.latest else None})
        elif path.startswith("/data/update/") and path.endswith("/cancel"):
            state = self.jobs[path.split("/")[3]]
            state["until"] = min(len(state["tickers"]), state["reads"] // self.slow + 1)
            route.fulfill(json=self.job(path.split("/")[3]))
        elif path == "/data/old" and request.method == "DELETE":
            rows, self.old = sum(item["rows"] for item in self.old), []
            route.fulfill(json={"deleted_rows": rows})
        elif kind == "update":
            route.fulfill(json=self.job(name)) if name in self.jobs else route.fulfill(status=404, json={"detail": "没有这次更新"})
        elif kind == "cache" and request.method == "DELETE":
            self.deleted.append(name)
            rows = len(self.stocks.pop(name).dates)
            route.fulfill(json={"deleted_rows": rows, "symbol": name})
        elif path == "/data/import-csv":
            self.imported.append(request.post_data_buffer.decode("utf-8", "replace"))
            route.fulfill(json={"symbol": "SHA:600519", "rows_imported": 3, "filename": "bars.csv", "adjust": ""})
        else:
            super().answer(route)
