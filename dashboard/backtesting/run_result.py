"""The finished result of a run: what the pages read (``RunResult3`` of the pages contract) with the fields earlier versions had.

    result = build_result(plan, found, index, checks)       everything, from one Simulation
    kept   = stored(result)                                 what the history keeps: the tables only once, in ``series``
    whole  = page_result.old_tables(kept)                   the tables again
    legacy = legacy_response(plan, found.result, result)    the answer of the oldest routes

Each number exists once: the figures of the headline, the metrics and the old tables are those of ``core`` and ``series``."""
from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Tuple

import pandas as pd

from backtesting import page_result, summary
from backtesting.analyzer import measures
from backtesting.analyzer.caveats import REASON_TEXT, interest_caveats, money_fund_caveats
from backtesting.broker import market_rules
from backtesting.broker.fees import default_schedule
from backtesting.checks import Checks
from backtesting.contracts import mode_name
from backtesting.data.repository import bars_sha256
from backtesting.engine import ENGINE_VERSION
from backtesting.index_line import INDEX_NAMES, IndexLine
from backtesting.provenance import jsonable
from backtesting.reruns import DATA_HASH_VERSION, combined_sha256, rerun_caveats, rerun_summary, resolved_settings, settings_caveats
from backtesting.run_costs import assumptions_line, model_of
from backtesting.run_plan import Plan
from backtesting.run_settings import settings_of
from backtesting.run_task import now_text
from backtesting.simulation import Simulation
from core.texts import msg

#: Why an order did not (fully) fill, in the list of them as in the notes.
UNFILLED_REASON_ZH = REASON_TEXT

#: metrics key -> key of the strategy's CoreRow: the same figure under its older name.
_CORE_NAMES = {"total_return": "total_return", "annualized_return": "annualized_return", "max_drawdown": "max_drawdown", "volatility": "volatility",
               "sharpe_ratio": "sharpe", "win_rate": "win_rate", "final_value": "final_value"}


def measured(found: Simulation, core: Mapping[str, Any]) -> Dict[str, Any]:
    """The older statistics (BacktestStats.to_dict), each figure that the comparison table shows too taken from there."""
    out = found.result.stats.to_dict()
    row = core["strategy"]
    for name, key in _CORE_NAMES.items():
        if row.get(key) is not None:
            out[name] = row[key]
            out["undefined"].pop(name, None)
        elif found.bought and key in row["missing"]:              # the table says why there is none
            out[name] = None
            out["undefined"][name] = row["missing"][key]
    dates = found.curve.dates
    if not found.bought and measures.annualized(0.0, dates[0], dates[-1]) is None:
        out["annualized_return"], out["undefined"]["annualized_return"] = None, measures.TOO_SHORT
    fall, yearly = out.get("max_drawdown"), out.get("annualized_return")
    if yearly is None and "annualized_return" in out["undefined"]:
        out["calmar_ratio"], out["undefined"]["calmar_ratio"] = None, out["undefined"]["annualized_return"]
    elif out.get("calmar_ratio") is not None and fall and yearly is not None:
        out["calmar_ratio"] = round(yearly / abs(fall), 4)
    return out


def deepest_fall(series: Mapping[str, Any]) -> Tuple[Optional[str], Optional[str]]:
    """(day of the peak, day of the trough) of the deepest fall; (None, None) without one."""
    falls = [(value, at) for at, value in enumerate(series["drawdown"]) if value is not None]
    if not falls or min(falls)[0] >= 0:
        return None, None
    trough = min(falls)[1]
    values = [(value, at) for at, value in enumerate(series["equity"][:trough + 1]) if value is not None]
    top = max(value for value, _ in values)
    return series["dates"][max(at for value, at in values if value == top)], series["dates"][trough]


def same_stock_part(plan: Plan, found: Simulation) -> Dict[str, Any]:
    """Holding the same stock, simulated like the run itself: the same bars, capital, costs, lots and execution. When it never buys, or there
    was nothing to trade, total_return is None and ``reason`` says why; never 0."""
    hold = found.hold
    stock = found.stock.total if found.stock is not None else None
    part = {"ticker": plan.symbol.ticker, "total_return": None, "basis": "executable", "fills": 0, "fees_total": 0.0, "entry": None,
            "reason": found.hold_reason, **found.held, "stock_return": None if stock is None else round(stock, 6)}
    if hold is None:
        return part
    first = next(fill for fill in hold.record["fills"] if fill["side"] == "buy")
    return {**part, "total_return": round(hold.total, 6), "fills": sum(fill["phase"] != "end" for fill in hold.record["fills"]),
            "fees_total": round(sum(sum(fill["fees"].values()) for fill in hold.record["fills"]), 2),
            "entry": {"date": first["date"], "price": round(float(first["price"]), 4), "quantity": first["quantity"]}}


def index_part(index: Optional[IndexLine]) -> Optional[Dict[str, Any]]:
    if index is None or index.curve is None:
        return None
    return {"ticker": index.ticker, "name": index.name, "label": index.label, "series": index.series, "dividends": index.dividends,
            "total_return": round(index.total, 6), "source": index.source, "offline": index.offline, "closed_dates": list(index.closed)}


def features_sha256(plan: Plan, found: Simulation) -> Optional[str]:
    """The fingerprint of the bars as a strategy class of the application read them, the engine's own columns included: they come from code.
    None for a rule and for own Python: the code they read indicators from is in their definition."""
    if plan.method.cls is None or plan.method.rule is not None or found.engine is None:
        return None
    return bars_sha256(found.engine.loaded_frame(plan.label))


def facts_of(plan: Plan, found: Simulation, core: Mapping[str, Any], statistics: Mapping[str, Any], series: Mapping[str, Any], same: Mapping[str, Any],
             index: Optional[IndexLine], trips: List[Dict[str, Any]], marks: Mapping[str, Any]) -> Dict[str, Any]:
    """The numbers the headline is made of, plus the resolved settings. A figure without a value is null, never a stand-in 0."""
    result, stats, period = found.result, found.result.stats, found.result.period
    first, last = period["first_date"], period["last_date"]
    peak, trough = deepest_fall(series)
    closed = [trip for trip in trips if not trip["end_mark"]]
    lot = market_rules.lot_rule(plan.symbol.ticker, plan.market_code, plan.broker.get("lot_size"), plan.facts)
    default_rate, default_min = default_schedule().commission_default(plan.market_code)
    coverage = found.market.coverage
    return {
        "ticker": plan.symbol.ticker, "label": plan.label, "name": plan.known_name,
        "market": plan.symbol.market, "market_label": summary.MARKET_LABELS[plan.symbol.market],
        "currency": plan.symbol.currency, "kind": plan.symbol.kind, "source": coverage.source if coverage is not None else None,
        "demo": plan.demo, "dividends_known": found.dividends_known,
        "strategy": plan.strategy_named(),
        "period": {"preset": plan.period_preset, "requested_start": plan.start,
                   "requested_end": plan.requested_end or plan.end, "first_date": first, "last_date": last,
                   "calendar_days": period["calendar_days"], "bars": period["bars"],
                   "span_label": summary.span_label(first, last) if first and last else None},
        "first_date": first, "last_date": last, "base_date": found.record["base_date"],
        "capital": plan.capital, "final_value": statistics["final_value"],
        "total_return": statistics["total_return"], "annualized_return": statistics["annualized_return"],
        # None when that account did not really hold the stock: what counts then is the stock by itself.
        "same_stock_return": same["total_return"] if same["usable"] else None, "same_stock_reason": same.get("note") or same["reason"],
        "stock_return": same["stock_return"],
        "index_ticker": plan.benchmark, "index_name": INDEX_NAMES.get(plan.benchmark) if plan.benchmark else None,
        "index_label": index.label if index is not None else None,
        "index_return": None if index is None or index.curve is None else round(index.total, 6),
        "index_reason": index.reason if index is not None and index.curve is None else None,
        "max_drawdown": statistics["max_drawdown"], "max_drawdown_peak": peak, "max_drawdown_trough": trough,
        "closed_trades": len(closed), "winning_trades": stats.winning_trades,
        "losing_trades": stats.losing_trades, "open_at_end": sum(1 for trip in trips if trip["end_mark"]),
        "fills": sum(trade.reason != "end_mark" for trade in result.trades), "fees_total": core["strategy"]["fees"] if core["strategy"]["fees"] is not None else result.fees_total,
        # The hypothetical end-of-data liquidation (not a sale), with why it could not
        # really happen: positions[].blocked / blocked_quantity / blocked_zh.
        "end_mark": ({**result.end_mark, "positions": list(marks.values())} if result.end_mark else None),
        "adjust": plan.adjust, "warmup_bars": plan.warmup, "warmup_auto": plan.warmup_auto,
        "lot": {"minimum": lot.minimum, "step": lot.step, "assumed": lot.assumed,
                "override": plan.broker.get("lot_size")},
        "commission": {"buy": plan.broker.get("commission_buy"), "sell": plan.broker.get("commission_sell"),
                       "min": plan.broker.get("min_commission"), "default_rate": float(default_rate),
                       "default_min": float(default_min), "defaulted": plan.commission_defaulted,
                       "sell_rate_includes": plan.broker.get("sell_rate_includes") or []},
        "slippage_pct": plan.broker.get("slippage_pct"), **model_of(plan.broker),
        # How many days stand in the code of the method: from six on it is never called ahead (DECISIONS 45).
        "typed_days": plan.method.typed_days,
    }


def manifest_of(plan: Plan, found: Simulation, index: Optional[IndexLine], last: Optional[str]) -> Dict[str, Any]:
    """What a rerun needs, and the fingerprints it compares."""
    coverage = [{**found.market.coverage.to_dict(), "features_sha256": features_sha256(plan, found)}] if found.market.coverage is not None else []
    if index is not None and index.coverage:
        coverage.append({**index.coverage, "features_sha256": None})
    manifest = {
        "engine_version": ENGINE_VERSION, "spec": plan.spec_record(), "coverage": coverage, "fee_schedule_version": default_schedule().version,
        "data_sha256": combined_sha256(coverage), "data_hash_version": DATA_HASH_VERSION, "created_at": now_text(), "demo": plan.demo,
        "rerun_of": plan.rerun_of, "resolved": resolved_settings(plan, index.series if index is not None else None),
    }
    # A rerun reproduces the bars actually used: the end is the last bar, not "today"
    # (today's bar is not complete when the run is made, and would be later).
    if last:
        manifest["spec"]["period"]["end"] = last
    return manifest


def caveats_of(plan: Plan, found: Simulation, manifest: Mapping[str, Any], missing: List[Dict[str, str]]) -> List[Dict[str, str]]:
    out = list(found.result.caveats) + missing + interest_caveats(found.record, found.currency) + money_fund_caveats(found.market.checks)
    if plan.method.twice:
        out.append(summary.caveat("written_twice", summary.WARNING, msg("").join(plan.method.twice)))
    if not plan.method.single:
        # Plain buy and hold has no parameter to tune on this history: nothing to act on.
        out.append(summary.in_sample_caveat())
    if plan.legacy_fees:
        out.append(summary.legacy_fees_caveat(plan.legacy_fees))
    if plan.commission_defaulted:
        rate, minimum = default_schedule().commission_default(plan.market_code)
        out.append(summary.commission_caveat(plan.symbol.market, float(rate), float(minimum), plan.symbol.currency))
    if plan.original is not None:
        before = plan.original.get("manifest") or {}
        out += rerun_caveats(plan.original, manifest) + list(plan.rerun_notes)
        if not any(item["code"] == "not_comparable" for item in out):
            out += settings_caveats(before.get("resolved"), manifest["resolved"], before_manifest=before,
                                    unverified=plan.original.get("unverified_settings") or ())
    return [{**item, "text": plan.said(item["text"])} for item in summary.sort_caveats(out)]


def method_label(plan: Plan) -> str:
    """What the method is called in the table of comparisons: its name, or 这个策略 when it has none."""
    return plan.strategy_info.get("name") or msg("这个策略")


def build_result(plan: Plan, found: Simulation, index: Optional[IndexLine], checks: Checks, parts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """``parts``: page_result.page_parts of the run, when they are worked out already."""
    result = found.result
    parts = parts or page_result.page_parts(found, index=index, label=method_label(plan))
    core, series = parts["core"], parts["series"]
    statistics = measured(found, core)
    first, last = result.period["first_date"], result.period["last_date"]
    same = same_stock_part(plan, found)
    marks = end_mark_positions(result)
    trips = [with_end_mark(trip, marks) for trip in result.round_trips]
    facts = facts_of(plan, found, core, statistics, series, same, index, trips, marks)
    facts["costs_total"] = parts["costs"]["total"]
    headline, missing = summary.headline(facts)
    manifest = manifest_of(plan, found, index, last)
    settings = settings_of(plan, last)
    metrics = with_executable_benchmark(statistics, same)
    if plan.method.cls is not None and plan.method.rule is None:
        from backtesting.strategies import listing
        parts = {**parts, "logs": [{**row, "text": listing.log_text(plan.strategy_info.get("id"), row["text"])} for row in parts["logs"]]}
    out = {
        "schema": page_result.SCHEMA, "price_mode": mode_name(plan.adjust), "currency": plan.symbol.currency, "era": "current",
        "run_id": plan.run_id, "created_at": manifest["created_at"], "facts": facts, "headline_zh": headline,
        "caveats": caveats_of(plan, found, manifest, missing), "metrics": metrics, "metric_notes": summary.METRIC_NOTES,
        "settings": settings, **parts, **checks.parts(),
        "benchmark": {"same_stock": same, "index": index_part(index)},
        "round_trips": [{**trip, "exit_reason_zh": summary.EXIT_REASON_ZH.get(trip.get("exit_reason"), trip.get("exit_reason"))}
                        for trip in trips],
        "fills": fill_rows(result, marks),
        "unfilled": [{**entry, "reason_zh": UNFILLED_REASON_ZH.get(entry.get("reason"), entry.get("reason"))} for entry in result.unfilled],
        "warmup": {**(result.warmup_info.get(plan.label) or {}), "auto": plan.warmup_auto},
        "assumptions": {**result.to_dict()["assumptions"], "slippage_pct": plan.broker.get("slippage_pct"), **model_of(plan.broker),
                        "line_zh": assumptions_line(plan, first or plan.start, last or plan.end)},
        "rerun": {**rerun_summary(plan.original, manifest, metrics), "same_strategy": plan.same_strategy} if plan.original else None,
        "manifest": manifest, "source": plan.method.source, "file_id": plan.method.file_id, "source_sha256": plan.method.sha256,
    }
    whole = page_result.old_tables(jsonable(out))
    whole["ledger"] = out["ledger"]
    whole["monthly_returns"] = monthly_returns(whole["equity"], plan.capital)
    return whole


def stored(result: Mapping[str, Any]) -> Dict[str, Any]:
    """A result as the history keeps it: the tables that ``series`` repeats are left out."""
    if "series" not in result or not result["series"]:
        return dict(result)
    benchmark = {name: part and {key: value for key, value in part.items() if key != "curve"} for name, part in (result.get("benchmark") or {}).items()}
    return {**{key: value for key, value in result.items() if key not in page_result.OLD_TABLES}, "benchmark": benchmark}


def monthly_returns(equity: List[Dict[str, Any]], capital: float) -> List[Dict[str, Any]]:
    if not equity:
        return []
    values = pd.Series([row["total_value"] for row in equity],
                       index=pd.DatetimeIndex([row["date"] for row in equity]))
    month_end = values.groupby([values.index.year, values.index.month]).last()
    out, previous = [], float(capital)
    for (year, month), value in month_end.items():
        out.append({"year": int(year), "month": int(month), "return": round(float(value) / previous - 1, 6)})
        previous = float(value)
    return out


def end_mark_positions(result) -> Dict[str, Dict[str, Any]]:
    """{symbol: the engine's end_mark position with blocked_zh}: why the end-of-data
    valuation could not really be a sale (summary.end_mark_blocked_text), or None."""
    out = {}
    for mark in (result.end_mark or {}).get("positions") or []:
        blocked = mark.get("blocked")
        out[mark.get("symbol")] = {**mark, "blocked": blocked, "blocked_quantity": mark.get("blocked_quantity") or 0,
                                   "blocked_zh": summary.end_mark_blocked_text(blocked, mark.get("quantity"),
                                                                               mark.get("blocked_quantity"))}
    return out


def end_mark_fields(trade_reason, symbol, marks: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """end_mark, blocked, blocked_quantity, blocked_zh of one fill or round trip."""
    if trade_reason != "end_mark":
        return {"end_mark": False, "blocked": None, "blocked_quantity": 0, "blocked_zh": None}
    mark = marks.get(symbol) or {}
    return {"end_mark": True, "blocked": mark.get("blocked"), "blocked_quantity": mark.get("blocked_quantity") or 0,
            "blocked_zh": mark.get("blocked_zh")}


def with_end_mark(trip: Dict[str, Any], marks: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    fields = end_mark_fields("end_mark" if trip.get("end_mark") else None, trip.get("symbol"), marks)
    return {**trip, **{key: value for key, value in fields.items() if key != "end_mark"}}


def fill_rows(result, marks: Optional[Dict[str, Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """Every fill. The end-of-data valuation is reason "end_mark" with end_mark true and,
    when it could not really be sold, blocked (suspended / limit_down / t_plus_one),
    blocked_quantity and the Chinese blocked_zh."""
    marks = end_mark_positions(result) if marks is None else marks
    # The trade still held has one profit, dividends and tax in, wherever it is shown (DECISIONS 49).
    profit = lambda trade: marks[trade.symbol]["pnl"] if trade.reason == "end_mark" and trade.symbol in marks else trade.pnl     # noqa: E731
    return [{
        "date": pd.Timestamp(trade.timestamp).strftime("%Y-%m-%d"),
        "symbol": trade.symbol, "direction": trade.direction, "quantity": trade.quantity,
        "price": round(float(trade.price), 4), "commission": round(float(trade.commission), 2),
        "fees": dict(trade.fees or {}), "pnl": round(float(profit(trade)), 2),
        "reason": trade.reason, "reason_zh": summary.EXIT_REASON_ZH.get(trade.reason, trade.reason)
        if trade.direction == "sell" else None,
        **end_mark_fields(trade.reason, trade.symbol, marks),
        **({"spread_cost": round(trade.spread_cost, 2), "impact_cost": round(trade.impact_cost, 2)} if trade.spread_cost is not None else {}),
    } for trade in result.trades]


def legacy_response(plan: Plan, result, run_result: Dict[str, Any]) -> Dict[str, Any]:
    """The legacy /run-sync body: the old keys unchanged, new keys added."""
    data = result.to_dict()
    data["summary"] = result.summary()
    data["start_date"] = plan.start
    data["end_date"] = plan.end
    data["strategy_class"] = plan.strategy_info["class"]
    data["equity_curve"] = [{"date": row["date"], "net_value": round(row["net_value"], 4),
                             "drawdown": round(row["drawdown"], 4)} for row in run_result["equity"]]
    # The old trade table showed the end-of-data valuation as an ordinary sale: each row now
    # says what it is (reason, reason_zh, end_mark) and why it could not really be sold.
    marks = end_mark_positions(result)

    def reason_zh(trade, fields):
        if fields["end_mark"]:
            return summary.END_MARK_ZH + (f"：{fields['blocked_zh']}" if fields["blocked_zh"] else "")
        return summary.EXIT_REASON_ZH.get(trade.reason, trade.reason) if trade.direction == "sell" else None

    # The days without trade are no rows of the bars any more: they are counted against the calendar.
    raw = found_market.raw.index if (found_market := result.markets.get(plan.label)) is not None else []
    if len(raw) and plan.label in data["data_quality"]:
        inside = [day for day in found_market.sessions if raw[0] <= day <= raw[-1]]
        data["data_quality"][plan.label]["metrics"]["suspended_bar_count"] = len(inside) - len(raw)
    data["trade_records"] = []
    for t in result.trades:
        fields = end_mark_fields(t.reason, t.symbol, marks)
        data["trade_records"].append({
            "date": str(t.timestamp), "symbol": t.symbol, "direction": t.direction, "quantity": t.quantity,
            "price": round(t.price, 2), "pnl": round(marks[t.symbol]["pnl"] if fields["end_mark"] and t.symbol in marks else t.pnl, 2),
            "commission": round(t.commission, 2),
            "reason": t.reason, "reason_zh": reason_zh(t, fields), **fields,
        })
    if data.get("end_mark"):
        data["end_mark"] = {**data["end_mark"], "positions": list(marks.values())}
    # The comparison with holding the stock is the executable one (same capital, fees,
    # slippage, lots, next-open fills), as in the RunResult; so is the summary text.
    metrics = run_result["metrics"]
    data["benchmark_return"], data["alpha"] = metrics.get("benchmark_return"), metrics.get("alpha")
    held = (run_result["benchmark"].get("same_stock") or {}).get("usable", True)
    data["summary"] = _summary_with_benchmark(data["summary"], data["benchmark_return"], data["alpha"],
                                              "同样本金和费用一直持有" if held else "价格, 含分红" if run_result["facts"]["dividends_known"] else "价格, 不含分红")
    data["reflection"] = None
    data["reflection_status"] = "none"
    # Additive fields.
    data["caveats"] = run_result["caveats"]
    data["ticker"] = plan.symbol.ticker
    data["headline_zh"] = run_result["headline_zh"]
    data["benchmark"] = run_result["benchmark"]
    data["manifest"] = run_result["manifest"]
    return jsonable(data)


def _summary_with_benchmark(text: str, benchmark, alpha, against: str = "同样本金和费用一直持有") -> str:
    def line(label, value, note=""):
        shown = f"{value:>14.2%}" if isinstance(value, (int, float)) else f"{'不可用':>12}"
        return f"{label}: {shown}{note}"

    out = []
    for row in str(text).split("\n"):
        if row.startswith("基准收益:"):
            row = line("基准收益", benchmark, f"  ({against})")
        elif row.startswith("超额收益:"):
            row = line("超额收益", alpha)
        out.append(row)
    return "\n".join(out)


def never_bought(plan: "Plan", unfilled: List[Dict[str, Any]]) -> str:
    """Why holding the stock bought nothing."""
    reasons = [UNFILLED_REASON_ZH.get(entry.get("reason"), entry.get("reason")) for entry in unfilled if entry.get("direction") == "buy"]
    why = msg("（{why}）", why=reasons[0]) if reasons else ""
    unit = summary.CURRENCY_UNITS.get(plan.symbol.currency, plan.symbol.currency)
    return msg("按同样的本金 {capital} {unit}、每手股数和费用，一直持有 {ticker} 也买不进{why}，没有“一直持有”的对照收益；这一栏是不可用，不是 0。",
               capital=f"{plan.capital:,.2f}", unit=unit, ticker=plan.symbol.ticker, why=why)


def with_executable_benchmark(metrics: Dict[str, Any], same_part: Dict[str, Any]) -> Dict[str, Any]:
    """metrics with benchmark_return and alpha from the executable same-stock run (the engine's own are closes divided by the first
    close, without costs), or from the stock by itself when that run did not really hold it."""
    out = dict(metrics)
    undefined = dict(out.get("undefined") or {})
    same = same_part.get("total_return") if same_part.get("usable", True) else same_part.get("stock_return")
    if same is None:
        out["benchmark_return"] = out["alpha"] = None
        reason = same_part.get("reason") or msg("没有“一直持有”的对照收益")
        undefined["benchmark_return"] = undefined["alpha"] = reason
    else:
        out["benchmark_return"] = round(same, 6)
        total = out.get("total_return")
        out["alpha"] = round(total - same, 6) if isinstance(total, (int, float)) else None
        undefined.pop("benchmark_return", None)
        undefined.pop("alpha", None)
    out["undefined"] = undefined
    return out
