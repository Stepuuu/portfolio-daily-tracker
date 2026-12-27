"""Export a RunResult as CSV or JSON.

CSV without ``part`` is made to be read in a spreadsheet: one UTF-8 file (with a BOM, so that the program reads the Chinese), headings in the
language of the page, and nothing in it that the page shows otherwise. Its tables stand one after another, each under its title in brackets
and with an empty row between them:

    [结果]             the comparison at the top of the page, a row for each way of holding, and the verdict of the checks
    [每笔交易]         the trades of the page: shares bought and sold, both prices, dividends, tax, every fee in a column of its own, slippage
    [成交]             every purchase and sale, and the valuation at the end, which is no sale
    [没有成交的委托]
    [分红和拆股]
    [每天]             the account beside holding, the price with its dividends, the same exposure and the index; money of one capital
    [设定]             every setting with the value that was used, chosen or not
    [还要知道的]       the notes of the run
    [核对用]           hashes, versions and sources; what a program needs to compare two runs

Percentages are numbers under a heading with %: 7.54 is +7.54 %. With ``part`` one table for a program: no title row, the names of the fields
as headings, ratios as ratios. JSON without ``part`` is the whole RunResult, with ``part`` that piece. A run saved by an earlier version
exports what its record holds (history.legacy_result, history.translate); its [核对用] then has legacy_saved_by, legacy_unavailable and the
saved metrics.

Spreadsheet formulas: a spreadsheet program runs a cell that starts with =, +, -, @, a tab or a carriage return as a formula, and names,
tickers, strategy names and reasons can come from the user's ledger or custom strategies. Every text cell that starts with one of those
characters, title rows included, is written with a leading apostrophe ('=1+1); numbers are written as numbers (-12.5 stays numeric). A line
break inside a text cell is written as LF, so the cell is quoted and stays one cell. JSON is not changed."""
from __future__ import annotations

import csv
import io
import json
import numbers
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from backtesting.analyzer.trades import FEE_NAMES
from core.texts import current, msg, spoken

FILL_COLUMNS = ("date", "symbol", "direction", "quantity", "price", "commission", "pnl", "reason", "fees",
                "end_mark", "blocked", "blocked_quantity", "blocked_zh")
#: The trades of the page (analyzer.trades). A split between the purchase and the sale changes the number of shares, so both stand here.
TRIP_COLUMNS = ("no", "signal_date", "buy_date", "buy_price", "buy_quantity", "sell_date", "sell_price", "sell_quantity", "open", "fills", "days",
                "cost", "pnl", "return", "dividends", "dividend_tax", "fees", "slippage", "mae", "mfe", "exit_reason", "exit_reason_zh")
#: Of the cost model "size", beside the others where the run has them; ``slippage`` is their sum there.
SIZE_COLUMNS = ("spread_cost", "impact_cost")
UNFILLED_COLUMNS = ("signal_date", "symbol", "direction", "order_type", "quantity", "reason", "reason_zh",
                    "outcome")
EQUITY_COLUMNS = ("date", "total_value", "cash", "market_value", "net_value", "drawdown",
                  "same_stock", "index")
EVENT_COLUMNS = ("date", "kind", "text", "child", "cash_per_share", "share_ratio", "reference_factor", "shares_held", "received", "shares_added", "paid_on")
SETTING_COLUMNS = ("group", "key", "label", "value", "text", "default")
#: Tables a program can ask for one at a time.
PARTS = ("manifest", "settings", "fills", "round_trips", "unfilled", "events", "equity")

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
Row = List[Any]
Table = Tuple[str, List[Row]]


def _text(text: str) -> str:
    """A text cell a spreadsheet will not run as a formula. Line breaks become LF: the
    writer quotes a cell holding its line terminator, but not a bare CR."""
    if text.startswith(FORMULA_PREFIXES):
        text = "'" + text
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _cell(value) -> Any:
    if isinstance(value, bool):
        return value
    if isinstance(value, (dict, list, tuple)):
        return _text(json.dumps(value, ensure_ascii=False, sort_keys=True, default=str))
    if value is None:
        return ""
    if isinstance(value, numbers.Real):              # numbers (numpy ones too) stay numeric
        return value
    return _text(str(value))


# ------------------------------------------------------------------ #
#  What a run was made with
# ------------------------------------------------------------------ #

def manifest_rows(result: Dict[str, Any]) -> List[Row]:
    manifest = result.get("manifest") or {}
    spec = manifest.get("spec") or {}
    facts = result.get("facts") or {}
    period = spec.get("period") or {}
    strategy = spec.get("strategy") or {}
    used = {item.get("key"): item.get("value") for item in result.get("settings") or []}
    # A fee nobody typed is in the settings with the value that was used.
    fee = lambda name: spec.get(name) if spec.get(name) is not None else used.get(name)            # noqa: E731
    rows = [
        ["run_id", result.get("run_id")],
        ["created_at", result.get("created_at")],
        ["ticker", spec.get("ticker")],
        ["name", facts.get("name")],
        ["market", spec.get("market")],
        ["currency", spec.get("currency")],
        ["strategy_kind", strategy.get("kind")],
        ["strategy_id", strategy.get("id")],
        ["strategy_name", strategy.get("name")],
        ["params", strategy.get("params")],
        ["period", period.get("preset")],
        ["start", period.get("start")],
        ["end", period.get("end")],
        ["first_date", facts.get("first_date")],
        ["last_date", facts.get("last_date")],
        ["capital", spec.get("capital")],
        ["adjust", spec.get("adjust")],
        ["warmup", spec.get("warmup")],
        ["commission_buy", fee("commission_buy")],
        ["commission_sell", fee("commission_sell")],
        ["min_commission", fee("min_commission")],
        ["slippage_pct", fee("slippage_pct")],
        *([name, spec[name]] for name in ("cost_model", "cost_times") if spec.get(name) is not None),
        ["lot_size", fee("lot_size")],
        *([name, used[name]] for name in ("dividend_tax", "reinvest_dividends", "rights", "cash_rate") if name in used),
        ["benchmark", spec.get("benchmark")],
        ["engine_version", manifest.get("engine_version")],
        ["fee_schedule_version", manifest.get("fee_schedule_version")],
        ["data_sha256", manifest.get("data_sha256")],
        ["data_hash_version", manifest.get("data_hash_version")],
        ["strategy_dependencies_sha256", (spec.get("strategy_definition") or {}).get("dependencies_sha256")],
        ["legacy_fees", spec.get("legacy_fees")],
        ["headline_zh", result.get("headline_zh")],
    ]
    legacy = result.get("legacy")
    if isinstance(legacy, dict):
        # A run saved by v3.2.1 or earlier (history.legacy_result): what it does not have.
        rows.append(["legacy_saved_by", legacy.get("saved_by")])
        rows.append(["legacy_unavailable", [item.get("key") for item in legacy.get("unavailable") or []]])
        rows += [[f"legacy_saved_metrics.{key}", value] for key, value in (legacy.get("saved_metrics") or {}).items()]
    for coverage in manifest.get("coverage") or []:
        prefix = f"coverage.{coverage.get('ticker')}"
        for key in ("adjust", "source", "first", "last", "rows", "complete", "offline", "fetched_at", "sha256",
                    "features_sha256"):
            rows.append([f"{prefix}.{key}", coverage.get(key)])
    return rows


def equity_rows(result: Dict[str, Any]) -> List[Dict[str, Any]]:
    benchmark = result.get("benchmark") or {}
    same = {p["date"]: p["value"] for p in ((benchmark.get("same_stock") or {}).get("curve") or [])}
    index = {p["date"]: p["value"] for p in ((benchmark.get("index") or {}).get("curve") or [])}
    return [{**row, "same_stock": same.get(row["date"]), "index": index.get(row["date"])}
            for row in result.get("equity") or []]


# ------------------------------------------------------------------ #
#  One table for a program
# ------------------------------------------------------------------ #

def _table(rows: Iterable[Mapping[str, Any]], columns: Sequence[str]) -> List[Row]:
    return [[_cell(column) for column in columns]] + [[_cell(row.get(column)) for column in columns] for row in rows]


def part_table(result: Dict[str, Any], part: str) -> List[Row]:
    if part == "manifest":
        return [["key", "value"]] + [[_cell(key), _cell(value)] for key, value in manifest_rows(result)]
    if part == "round_trips":
        return _table(result.get("trades") or [], _with_size(TRIP_COLUMNS, result.get("trades")))
    if part == "equity":
        return _table(equity_rows(result), EQUITY_COLUMNS)
    columns = {"settings": SETTING_COLUMNS, "fills": FILL_COLUMNS, "unfilled": UNFILLED_COLUMNS, "events": EVENT_COLUMNS}[part]
    return _table(result.get(part) or [], _with_size(columns, result.get("fills")) if part == "fills" else columns)


def _with_size(columns: Tuple[str, ...], rows: Optional[Sequence[Mapping[str, Any]]]) -> Tuple[str, ...]:
    return columns + SIZE_COLUMNS if rows and SIZE_COLUMNS[0] in rows[0] else columns


# ------------------------------------------------------------------ #
#  The whole file, to be read
# ------------------------------------------------------------------ #

def _percent(ratio: Any) -> Any:
    return None if ratio is None else round(ratio * 100, 4)


def _yes(value: Any) -> str:
    return msg("是") if value else ""


SIDES = {"buy": msg("买入"), "sell": msg("卖出")}
OUTCOMES = {"not_submitted": msg("没有报出去"), "expired": msg("过期了"), "partial": msg("成交了一部分"), "filled_late": msg("后来成交了"), "rejected": msg("没有成交"),
            "open_at_end": msg("数据结束时还在等"), "cancelled": msg("撤掉了")}
GROUPS = {"strategy": msg("方法"), "period": msg("时间"), "account": msg("账户"), "price": msg("价格"), "cost": msg("费用")}


def fees_by_trade(trades: Sequence[Mapping[str, Any]], fills: Sequence[Mapping[str, Any]]) -> Tuple[List[str], List[Dict[str, float]]]:
    """(the fees there were, for each trade {fee: amount}). The fills are walked in their order: a trade is over when its shares are bought and
    sold. Where a record does not add up to the fees of its trade (an old one), that trade gets no parts rather than wrong ones."""
    parts: List[Dict[str, float]] = [{} for _ in trades]
    at, bought, sold = 0, 0.0, 0.0
    for fill in fills:
        if at < len(trades) and bought >= trades[at]["buy_quantity"] and sold >= trades[at]["sell_quantity"]:
            at, bought, sold = at + 1, 0.0, 0.0
        if at >= len(trades):
            break
        for name, amount in (fill.get("fees") or {}).items():
            parts[at][name] = parts[at].get(name, 0.0) + amount
        if fill.get("direction") == "buy":
            bought += fill["quantity"]
        else:
            sold += fill["quantity"]
    for place, (trade, fees) in enumerate(zip(trades, parts)):
        if abs(sum(fees.values()) - (trade.get("fees") or 0)) > 0.02:
            parts[place] = {}
    names = {name for fees in parts for name, amount in fees.items() if amount}
    return sorted(names, key=lambda name: ["commission", *FEE_NAMES].index(name) if name in ("commission", *FEE_NAMES) else 99), parts


def _fee_heads(names: Sequence[str]) -> List[str]:
    return [msg("佣金") if name == "commission" else FEE_NAMES.get(name, name) for name in names]


def _result(result: Mapping[str, Any]) -> List[Row]:
    facts, trust, core = result.get("facts") or {}, result.get("trust") or {}, result.get("core") or {}
    rows: List[Row] = [
        [msg("股票"), facts.get("name"), facts.get("ticker")], [msg("方法"), (facts.get("strategy") or {}).get("name")],
        [msg("时间"), facts.get("first_date"), facts.get("last_date")], [msg("本金"), facts.get("capital"), result.get("currency") or facts.get("currency")]]
    if trust.get("title"):
        rows.append([msg("检查的结论"), trust["title"], trust.get("text")])
    rows += [[], [msg("比较的对象"), msg("收益 %"), msg("年化 %"), msg("最大回撤 %"), msg("波动 %"), msg("夏普"), msg("平均仓位 %"), msg("做完的笔数"), msg("胜率 %"), msg("费用合计"),
                  msg("滑点"), msg("分红"), msg("最后的净值")]]
    for name in ("strategy", "hold", "stock", "same_exposure", "index"):
        row = core.get(name)
        if row:
            rows.append([row.get("label"), *(_percent(row.get(key)) for key in ("total_return", "annualized_return", "max_drawdown", "volatility")), row.get("sharpe"),
                         _percent(row.get("exposure")), row.get("closed_trades"), _percent(row.get("win_rate")), row.get("fees"), row.get("slippage"),
                         row.get("dividends"), row.get("final_value")])
    return rows


def _trades(result: Mapping[str, Any]) -> List[Row]:
    trades = result.get("trades") or []
    names, parts = fees_by_trade(trades, result.get("fills") or [])
    size = SIZE_COLUMNS if trades and SIZE_COLUMNS[0] in trades[0] else ()
    slippage = [msg("点差"), msg("冲击"), msg("滑点")] if size else [msg("滑点（已在成交价里）")]
    rows: List[Row] = [[msg("第几笔"), msg("买入日"), msg("买入价"), msg("买入股数"), msg("卖出日"), msg("卖出价"), msg("卖出股数"), msg("还拿着"), msg("交易日数"), msg("成本"),
                        msg("收益 %"), msg("盈亏"), msg("分红"), msg("股息税"), *_fee_heads(names), msg("费用合计"), *slippage, msg("最差 %"), msg("最好 %"),
                        msg("为什么卖")]]
    for trade, fees in zip(trades, parts):
        rows.append([trade.get("no"), trade.get("buy_date"), trade.get("buy_price"), trade.get("buy_quantity"), trade.get("sell_date"), trade.get("sell_price"),
                     trade.get("sell_quantity"), _yes(trade.get("open")), trade.get("days"), trade.get("cost"), _percent(trade.get("return")), trade.get("pnl"),
                     trade.get("dividends"), trade.get("dividend_tax"), *(round(fees.get(name, 0.0), 2) if fees else None for name in names), trade.get("fees"),
                     *(trade.get(name) for name in size), trade.get("slippage"), _percent(trade.get("mae")), _percent(trade.get("mfe")),
                     trade.get("exit_reason_zh")])
    return rows


#: What a purchase was made for; a sale has its words in ``reason_zh``.
BOUGHT_FOR = {"signal": msg("条件买入"), "reinvest": msg("分红再买入")}


def _fills(result: Mapping[str, Any]) -> List[Row]:
    fills = result.get("fills") or []
    names = [name for name in ("commission", *FEE_NAMES) if any((fill.get("fees") or {}).get(name) for fill in fills)]
    size = SIZE_COLUMNS if fills and SIZE_COLUMNS[0] in fills[0] else ()
    rows: List[Row] = [[msg("日期"), msg("买卖"), msg("股数"), msg("成交价"), msg("成交额"), *_fee_heads(names), msg("费用合计"),
                        *([msg("点差"), msg("冲击")] if size else []), msg("说明")]]
    for fill in fills:
        fees, amount = fill.get("fees") or {}, (fill.get("quantity") or 0) * (fill.get("price") or 0)
        ended = bool(fill.get("end_mark"))
        why = msg("期末按收盘价算，没有真的卖出") if ended else fill.get("reason_zh") or BOUGHT_FOR.get(fill.get("reason"), fill.get("reason"))
        rows.append([fill.get("date"), msg("期末估值") if ended else SIDES.get(fill.get("direction"), fill.get("direction")), fill.get("quantity"), fill.get("price"),
                     round(amount, 2), *(round(fees.get(name, 0.0), 2) for name in names), round(sum(fees.values()), 2) if fees else fill.get("commission"),
                     *(fill.get(name) for name in size), why])
    return rows


def _unfilled(result: Mapping[str, Any]) -> List[Row]:
    return [[msg("信号日"), msg("买卖"), msg("股数"), msg("原因"), msg("后来")]] + [
        [item.get("signal_date"), SIDES.get(item.get("direction"), item.get("direction")), item.get("quantity"), item.get("reason_zh") or item.get("reason"),
         OUTCOMES.get(item.get("outcome"), item.get("outcome"))] for item in result.get("unfilled") or []]


def _events(result: Mapping[str, Any]) -> List[Row]:
    return [[msg("除权日"), msg("发生了什么"), msg("每股现金"), msg("每股多出的股数"), msg("参考价是前收盘的几倍"), msg("当时拿着的股数"), msg("账上多了钱"), msg("账上多了股"),
             msg("到账日")]] + [
        [event.get("date"), msg("{text}（{child}）", text=event["text"], child=event["child"]) if event.get("child") else event.get("text"), event.get("cash_per_share"),
         event.get("share_ratio"), event.get("reference_factor") or event.get("price_factor"), event.get("shares_held"), event.get("received"), event.get("shares_added"),
         event.get("paid_on")] for event in result.get("events") or []]


def price_line(series: Mapping[str, Any]) -> List[Optional[float]]:
    """The capital put on the price with its dividends, day by day: what the page draws where holding could not be filled."""
    begin, last, worth = max(series["window"] - 1, 0), None, []
    for close, factor in zip(series["close"], series["factor"]):
        last = close * factor if close is not None else last
        worth.append(last)
    first = next((value for value in worth[begin:] if value), None)
    if not first or not series.get("capital"):
        return [None] * len(worth)
    return [None if at < begin else round(series["capital"] * (value if value is not None else first) / first, 2) for at, value in enumerate(worth)]


def cash_by_day(result: Mapping[str, Any]) -> Dict[str, Optional[float]]:
    """The cash of the account at each close. The older tables have the last day after the valuation, all of it as cash; ``ledger`` as it was."""
    days, cash = result["series"]["dates"], (result.get("ledger") or {}).get("cash") or []
    if cash:
        return dict(zip(days[len(days) - len(cash):], cash))
    return {row["date"]: row.get("cash") for row in result.get("equity") or []}


def _days(result: Mapping[str, Any]) -> List[Row]:
    """The days of the run, as many as the page counts: the evening before the first one is not among them."""
    series, core = result.get("series") or {}, result.get("core") or {}
    if not series.get("dates"):
        return [[msg("日期")]]
    label = lambda name, usual: (core.get(name) or {}).get("label") or usual                       # noqa: E731
    lines = [(label("hold", msg("一直持有")), series.get("hold")), (label("stock", msg("价格（含分红）")), price_line(series)),
             (label("same_exposure", msg("同样仓位")), series.get("same_exposure")), (label("index", msg("指数")), series.get("index"))]
    lines = [(head, values) for head, values in lines if values and any(value is not None for value in values)]
    cash, capital = cash_by_day(result), series.get("capital")
    rows: List[Row] = [[msg("日期"), msg("收盘价"), msg("净值"), msg("其中现金"), msg("累计收益 %"), msg("回撤 %"), msg("仓位 %"), *(head for head, _ in lines)]]
    for at in range(series["window"], len(series["dates"])):
        day, value = series["dates"][at], series["equity"][at]
        rows.append([day, series["close"][at], value, cash.get(day), _percent(value / capital - 1) if value is not None and capital else None,
                     _percent(series["drawdown"][at]), _percent(series["position"][at]), *(values[at] for _, values in lines)])
    return rows


def _settings(result: Mapping[str, Any]) -> List[Row]:
    """What was used. The slippage says what it really was on average, where the run knows it."""
    paid = (result.get("costs") or {}).get("slippage_text")
    return [[msg("哪一类"), msg("设定"), msg("用的是"), msg("数值"), msg("谁定的")]] + [
        [GROUPS.get(item.get("group"), item.get("group")), item.get("label"), paid if paid and item.get("key") == "slippage_pct" else item.get("text"),
         item.get("value"), msg("默认") if item.get("default") else msg("自己选的")]
        for item in result.get("settings") or []]


def tables(result: Dict[str, Any]) -> List[Table]:
    """(title, rows with their headings) of the whole file, in its order."""
    notes = [[item.get("text")] for item in result.get("caveats") or [] if item.get("text")]
    return [
        (msg("结果"), _result(result)), (msg("每笔交易"), _trades(result)), (msg("成交"), _fills(result)), (msg("没有成交的委托"), _unfilled(result)),
        (msg("分红和拆股"), _events(result)), (msg("每天"), _days(result)), (msg("设定"), _settings(result)), *([(msg("还要知道的"), notes)] if notes else []),
        (msg("核对用"), [["key", "value"], *manifest_rows(result)])]


def to_csv(result: Dict[str, Any], part: Optional[str] = None, language: Optional[str] = None) -> str:
    """``language``: "zh" or "en"; left out, that of the request."""
    token = current.set(language) if language else None
    try:
        out = io.StringIO()
        writer = csv.writer(out, lineterminator="\n")
        if part is not None:
            writer.writerows(part_table(result, part))
        else:
            for place, (title, rows) in enumerate(tables(result)):
                if place:
                    writer.writerow([])
                head = spoken(title)                # some of these words stand inside a sentence elsewhere, in small letters
                writer.writerow([_cell(spoken(msg("[{title}]", title=head[:1].upper() + head[1:])))])
                writer.writerows([_cell(spoken(value)) for value in row] for row in rows)
        return "﻿" + out.getvalue()
    finally:
        if token is not None:
            current.reset(token)


def to_json(result: Dict[str, Any], part: Optional[str] = None) -> str:
    if part == "equity":
        payload: Any = equity_rows(result)
    elif part == "manifest":
        payload = result.get("manifest")
    elif part == "round_trips":
        payload = result.get("round_trips")
    elif part is not None:
        payload = result.get(part)
    else:
        payload = result
    return json.dumps(payload, ensure_ascii=False, indent=1)
