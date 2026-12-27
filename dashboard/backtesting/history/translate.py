"""Saved runs as the pages read them: ``as_schema3(saved)`` is the one translation.

A run of this version is read as it was saved, its older tables made again from ``series``. A run of an engine before 3 has fewer parts:
what the record holds is filled in, the rest is null, no check was made on it, and its verdict is "bad" (era "legacy"): its prices were
those a data vendor had adjusted, or no second program had read it. Nothing is written and nothing is worked out again from bars."""
from __future__ import annotations

import math
import types
from typing import Any, Dict, List, Mapping, Optional, Sequence

from backtesting.analyzer import measures, trust
from backtesting.contracts import mode_name
from core.texts import msg

NOT_KEPT = msg("旧记录里没有这一项")
_CORE = ("total_return", "annualized_return", "max_drawdown", "volatility", "sharpe", "sharpe_low", "sharpe_high", "exposure", "closed_trades",
         "win_rate", "win_low", "win_high", "fees", "slippage", "costs", "dividends", "final_value")


def as_schema3(saved: Mapping[str, Any]) -> Dict[str, Any]:
    """The result of a saved run (history.get_run) in the present shape, with the older tables."""
    from backtesting import page_result
    from backtesting.history import legacy_result
    from backtesting.run_result import monthly_returns
    result = saved.get("result")
    if result and result.get("schema") == page_result.SCHEMA:
        whole = page_result.old_tables(result)
        whole["monthly_returns"] = result.get("monthly_returns") or monthly_returns(whole["equity"], result["series"]["capital"])
        return whole
    result = dict(result) if result else legacy_result(dict(saved))
    return {**result, **_older(result, saved)}


def _older(result: Mapping[str, Any], saved: Mapping[str, Any]) -> Dict[str, Any]:
    """The parts of schema 3 for a run of an earlier engine."""
    facts, manifest = result.get("facts") or {}, result.get("manifest") or saved.get("manifest") or {}
    spec = manifest.get("spec") or {}
    currency = facts.get("currency") or spec.get("currency") or "CNY"
    capital = facts.get("capital") or saved.get("initial_cash") or None
    series = _series(result, capital)
    trades = _trades(result, series)
    lines = {name: _curve(series, name, capital, currency) for name in ("equity", "hold", "index")}
    definition = spec.get("strategy_definition") or {}
    code = definition.get("source") if isinstance(definition.get("source"), str) else None
    rule = definition.get("rule_spec") if isinstance(definition.get("rule_spec"), dict) else None
    identity = str((spec.get("strategy") or {}).get("id") or "")
    return {
        "schema": 3, "era": "legacy", "price_mode": mode_name(spec.get("adjust") or "qfq") if spec.get("adjust") != "" else "none", "currency": currency,
        "settings": _settings(spec, facts), "trust": trust.legacy_trust(), "core": _core(result, series, lines), "series": series, "events": [], "trades": trades,
        "trade_stats": _trade_stats(result, trades),
        "yearly": measures.yearly(lines["equity"], lines["hold"], lines["index"], trades) if lines["equity"] is not None else [],
        "drawdowns": measures.drawdowns(lines["equity"]) if lines["equity"] is not None else [], "rolling": None, "costs": _costs(result), "robust": None,
        "logs": [], "logs_dropped": 0, "conditions": [], "source": {"kind": "code", "code": code} if code else {
            "kind": "rule", "rule": {**rule, "name": (facts.get("strategy") or {}).get("name") or rule.get("name")}} if rule else None,
        "file_id": ":".join(identity.split(":")[:2]) if identity.startswith("custom:") else None,
        "source_sha256": definition.get("source_sha256") if code else None}


def _number(value: Any) -> Optional[float]:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


def _series(result: Mapping[str, Any], capital: Optional[float]) -> Dict[str, Any]:
    """The daily tables as arrays. There is no base day: the first day is already a day's result."""
    equity, prices = result.get("equity") or [], {row["date"]: row for row in result.get("prices") or []}
    dates = sorted({row["date"] for row in equity} | set(prices))
    of_day = {row["date"]: row for row in equity}
    money = lambda value: None if _number(value) is None else round(float(value), 2)               # noqa: E731

    def line(name: str) -> List[Optional[float]]:
        part = (result.get("benchmark") or {}).get(name) or {}
        known = {row["date"]: row["value"] for row in part.get("curve") or []}
        return [None if day not in known or capital is None else round(known[day] * capital, 2) for day in dates]

    values = [money(of_day[day].get("total_value")) if day in of_day else None for day in dates]
    hold, index = line("same_stock"), line("index")
    position = []
    for day in dates:
        row = of_day.get(day) or {}
        total, held = _number(row.get("total_value")), _number(row.get("market_value"))
        position.append(None if held is None or not total else round(held / total, 6))
    return {
        "dates": dates, "window": 0, "capital": capital,
        **{name: [_number((prices.get(day) or {}).get(name)) for day in dates] for name in ("open", "high", "low", "close")},
        "volume": [None] * len(dates), "factor": [1.0] * len(dates), "share_factor": [1.0] * len(dates), "equity": values,
        "hold": hold, "same_exposure": None, "index": index if any(value is not None for value in index) else None,
        "drawdown": [_number((of_day.get(day) or {}).get("drawdown")) for day in dates], "hold_drawdown": _falls(hold), "position": position,
        "indicators": [], "indicators_dropped": 0, "end_note": None}


def _falls(values: Sequence[Optional[float]]) -> List[Optional[float]]:
    top, out = 0.0, []
    for value in values:
        top = max(top, value or 0.0)
        out.append(None if value is None or not top else round(value / top - 1, 6))
    return out


def _curve(series: Mapping[str, Any], name: str, capital: Optional[float], currency: str) -> Optional[measures.Curve]:
    """A line with the capital in front of its first day, as measures wants it; None when the record has none."""
    from datetime import date, timedelta

    import numpy as np

    from backtesting.broker.cash_rates import cash_rate
    known, last, days = [], None, []
    for day, value in zip(series["dates"], series[name] or ()):
        last = value if value is not None else last
        if last is not None:
            days.append(day)
            known.append(last)
    if len(known) < 2 or not capital:
        return None
    days = [(date.fromisoformat(days[0]) - timedelta(days=1)).isoformat(), *days]
    try:
        hurdle = measures.riskless(days, lambda day: cash_rate(currency, day))
    except ValueError:
        hurdle = np.zeros(len(days) - 1)
    return measures.Curve(days, np.array([capital, *known], dtype=float), hurdle)


def _row(label: str, **known: Any) -> Dict[str, Any]:
    row = {**dict.fromkeys(_CORE), **known}
    return {"label": label, **row, "missing": {key: NOT_KEPT for key, value in row.items() if value is None}}


def _core(result: Mapping[str, Any], series: Mapping[str, Any], lines: Mapping[str, Any]) -> Dict[str, Any]:
    facts, metrics, benchmark = result.get("facts") or {}, result.get("metrics") or {}, result.get("benchmark") or {}
    own = _row(msg("这个策略"), total_return=facts.get("total_return"), annualized_return=facts.get("annualized_return"),
               max_drawdown=facts.get("max_drawdown"), volatility=metrics.get("volatility"), sharpe=metrics.get("sharpe_ratio"),
               closed_trades=facts.get("closed_trades"), win_rate=metrics.get("win_rate"), fees=facts.get("fees_total"), final_value=facts.get("final_value"))

    def other(label: str, part: Optional[Mapping[str, Any]], name: str) -> Optional[Dict[str, Any]]:
        if not part or part.get("total_return") is None:
            return None
        falls = [value for value in _falls(series[name] or ()) if value is not None]
        return _row(label, total_return=part["total_return"], max_drawdown=min(falls) if falls else None, fees=part.get("fees_total"))

    index = benchmark.get("index")
    return {"strategy": own, "hold": other(msg("一直持有"), benchmark.get("same_stock"), "hold"), "same_exposure": None,
            "index": other((index or {}).get("name") or msg("指数"), index, "index")}


def _trades(result: Mapping[str, Any], series: Mapping[str, Any]) -> List[Dict[str, Any]]:
    from backtesting.analyzer.trades import EXIT_REASONS
    places = {day: at for at, day in enumerate(series["dates"])}
    out, running = [], 0.0
    for trip in result.get("round_trips") or []:
        still = bool(trip.get("end_mark"))
        pnl, share, quantity = _number(trip.get("pnl")) or 0.0, _number(trip.get("return_pct")), trip.get("quantity")
        cost = round((trip.get("entry_price") or 0) * (quantity or 0), 2) if not share else round(pnl / share, 2)
        running += 0.0 if still else pnl
        first, last = places.get(trip.get("entry_date")), places.get(trip.get("exit_date"))
        reason = "end_mark" if still else trip.get("exit_reason") or "signal"
        out.append({
            "no": len(out) + 1, "signal_date": None, "buy_date": trip.get("entry_date"), "buy_price": trip.get("entry_price"), "buy_quantity": quantity,
            "sell_date": None if still else trip.get("exit_date"), "sell_price": trip.get("exit_price"), "sell_quantity": quantity, "open": still,
            "fills": trip.get("fills"), "days": last - first if first is not None and last is not None else trip.get("holding_days"), "cost": cost, "pnl": pnl,
            "return": share, "dividends": None, "dividend_tax": None, "fees": None, "slippage": None, "mae": None, "mfe": None, "ambiguous": False,
            "exit_reason": reason, "exit_reason_zh": EXIT_REASONS.get(reason, reason), "running_total": None if still else round(running, 2)})
    return out


def _trade_stats(result: Mapping[str, Any], trades: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    metrics = result.get("metrics") or {}
    returns = sorted(trade["return"] for trade in trades if not trade["open"] and trade["return"] is not None)
    mean = lambda values: round(sum(values) / len(values), 6) if values else None                   # noqa: E731
    middle = len(returns) // 2
    return {
        "average": mean(returns), "median": None if not returns else round(returns[middle] if len(returns) % 2 else (returns[middle - 1] + returns[middle]) / 2, 6),
        "average_win": mean([value for value in returns if value > 0]), "average_loss": mean([value for value in returns if value < 0]),
        "payoff": metrics.get("payoff_ratio"), "profit_factor": metrics.get("profit_factor"),
        "average_days": mean([trade["days"] for trade in trades if not trade["open"] and trade["days"] is not None]),
        "without_best_1": None, "without_best_3": None, "bins": []}


def _costs(result: Mapping[str, Any]) -> Dict[str, Any]:
    """What the fills say about their fees; the rest was not kept."""
    totals = {"commission": 0.0, "stamp_duty": 0.0, "other_fees": 0.0}
    detailed = [fill["fees"] for fill in result.get("fills") or [] if isinstance(fill.get("fees"), dict)]
    for fees in detailed:
        for name, amount in fees.items():
            totals[name if name in totals else "other_fees"] += _number(amount) or 0.0
    known = bool(detailed)
    total = (result.get("facts") or {}).get("fees_total")
    return {**{name: round(value, 2) if known else None for name, value in totals.items()}, "dividend_tax": None, "slippage": None, "total": total,
            "dividends": None, "interest": None, "share_of_gross": None, "by_slippage": None, "break_even_slippage": None, "break_even_text": None,
            "parts": None, "text": None, "slippage_paid": None, "slippage_text": None}


def _settings(spec: Mapping[str, Any], facts: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """The settings of an older run in words; the prices are left to the service when the run is made again."""
    from backtesting.index_line import INDEX_NAMES
    from backtesting.run_costs import MARKET_CODES
    from backtesting.run_settings import settings_of
    from backtesting.strategies import listing
    if not spec.get("market") or not spec.get("ticker"):
        return []
    from backtesting.data.symbols import SymbolError, resolve
    try:
        symbol = resolve(spec["ticker"])
    except SymbolError:                          # a ticker of the demo
        symbol = types.SimpleNamespace(ticker=spec["ticker"], market=spec["market"], currency=spec.get("currency"), kind=spec.get("kind"))
    strategy, definition, period = spec.get("strategy") or {}, spec.get("strategy_definition") or {}, spec.get("period") or {}
    preset = strategy.get("kind") == "preset"
    values = definition.get("resolved_params") or listing.to_people(strategy.get("id"), strategy.get("params") or {})
    index = facts.get("index_ticker")
    plan = types.SimpleNamespace(
        symbol=symbol, market_code=MARKET_CODES[spec["market"]], broker={key: spec.get(key) for key in (
            "commission_buy", "commission_sell", "min_commission", "slippage_pct", "lot_size")},
        chosen={"period", "capital", "slippage_pct", "benchmark"} | (set() if spec.get("adjust", "qfq") == "qfq" else {"adjust"}), facts=None,
        params_form=listing.params_of(preset=strategy.get("id")) or [] if preset else listing.params_of(strategy=strategy.get("id") or "") or [],
        param_values={key: value for key, value in values.items() if key != "spec"}, strategy_info={"params": strategy.get("params") or {}},
        period_preset=period.get("preset") or "custom", start=period.get("start"), end=period.get("end"), warmup=spec.get("warmup") or 0,
        warmup_auto=bool(spec.get("warmup_auto")), capital=spec.get("capital") or 0.0, adjust=spec.get("adjust", "qfq"), remembers=False, benchmark=index,
        benchmark_label=INDEX_NAMES.get(index, index))
    return settings_of(plan)
