"""One figure, one name: the profit of the trade that is still held, what the slippage really was, and which settings somebody chose (DECISIONS 47, 49)."""
import re

import pytest

from backtesting.analyzer import trades, trust
from backtesting.contracts import CorporateAction
from backtesting.run_settings import method_line, settings_of
from backtesting.service import parse_spec
from core.texts import english
from tests.backtesting.test_run_sums import Market, finished, loader, service  # noqa: F401  (fixtures)




@pytest.mark.parametrize("ticker, tax", [("600519", {}), ("AAPL", {"dividend_tax": 0.1}), ("00700", {})])
def test_the_trade_still_held_has_one_profit(service, ticker, tax):  # noqa: F811
    """600519 over three years: 79,614.40 in the table of trades and 71,934.40 in the fills and in the note, less by the dividends."""
    task = finished(service, {"ticker": ticker, "preset": "buy_and_hold", "period": "3y", "benchmark": "none", **tax})
    result = task.result
    held = result["trades"][-1]
    assert held["open"] and held["dividends"] > 0, "the example has dividends"
    facts, end = result["facts"], next(row for row in result["fills"] if row["reason"] == "end_mark")
    assert facts["end_mark"]["pnl"] == facts["end_mark"]["positions"][0]["pnl"] == end["pnl"] == result["metrics"]["end_mark_pnl"] == held["pnl"]
    note = next(item["text"] for item in result["caveats"] if item["code"] == "end_mark")
    sign = {"600519": "¥", "00700": "HK$", "AAPL": "$"}[ticker]
    assert f"这笔 {'-' if held['pnl'] < 0 else '+'}{sign}{abs(held['pnl']):,.2f} 算在" in note
    trip = result["round_trips"][-1]
    assert trip["pnl"] == held["pnl"] and result["final_value" if "final_value" in result else "facts"] is not None
    # The money adds up with that figure, and only with it.
    interest = result["costs"]["interest"]
    assert facts["capital"] + sum(row["pnl"] for row in result["trades"]) + interest == pytest.approx(facts["final_value"], abs=0.05)


def test_what_the_slippage_really_was(service):  # noqa: F811
    """A tick is much for a cheap stock: 0.05 % was set and 0.17 % paid (601398 over five years)."""
    result = finished(service, {"ticker": "600519", "preset": "ma_trend", "period": "3y", "benchmark": "none"}).result
    costs, fills = result["costs"], [row for row in result["fills"] if row["reason"] != "end_mark"]
    assert costs["slippage_paid"] == pytest.approx(costs["slippage"] / sum(row["quantity"] * row["price"] for row in fills), rel=0.01)
    assert costs["slippage_paid"] >= 0.0005 - 1e-9 and costs["slippage_text"].startswith("每边 0.05%，至少一个最小报价单位；这次实际平均 0.")
    assert english(costs["slippage_text"]).startswith("0.05% per side, and at least one tick; in this run it was 0.")
    none = finished(service, {"ticker": "600519", "preset": "ma_trend", "period": "3y", "benchmark": "none", "slippage_pct": 0}).result["costs"]
    assert none["slippage_paid"] == 0 and none["slippage_text"] is None
    adjusted = finished(service, {"ticker": "600519", "preset": "ma_trend", "period": "3y", "benchmark": "none", "adjust": "qfq"}).result["costs"]
    assert adjusted["slippage_text"] == "每边 0.05%；这次实际平均 0.05%", "adjusted prices have no tick"


def record_of(*fills, mode="real", rate=0.0005):
    rows = [{"order_id": f"o{at}", "phase": phase, "quantity": quantity, "basis": basis, "price": price} for at, (phase, quantity, basis, price, _) in enumerate(fills)]
    return {"config": {"slippage_pct": rate}, "price_mode": mode, "fills": rows, "orders": [{"id": f"o{at}", "type": kind} for at, (*_, kind) in enumerate(fills)]}


def test_only_what_pays_slippage_counts_for_the_average():
    """A limit order is filled at its price, and the value at the end is no trade."""
    paid, said = trades.slippage_paid(record_of(("open", 1000, 4.0, 4.01, "market"), ("open", 1000, 4.0, 3.99, "stop"), ("day", 1000, 4.0, 4.0, "limit"),
                                                ("end", 1000, 4.0, 4.0, "market")))
    assert paid == pytest.approx(0.0025) and said == "每边 0.05%，至少一个最小报价单位；这次实际平均 0.25%"
    assert trades.slippage_paid(record_of()) == (None, None) == trades.slippage_paid(record_of(("day", 100, 4.0, 4.0, "limit")))


def test_less_than_was_set_says_why():
    """600519: "at least 0.05 %, 0.04 % in this run". Who buys at an open that is the high of its day pays no slippage (lu-8)."""
    why = "。成交价不会超出当天的最高价和最低价，所以可以更少"
    some = [("open", 100, 1000.0, 1000.5, "market"), ("open", 100, 1000.0, 1000.3, "market")]
    assert trades.slippage_paid(record_of(*some))[1] == "每边 0.05%，至少一个最小报价单位；这次实际平均 0.04%" + why
    assert trades.slippage_paid(record_of(*some, mode="qfq"))[1] == "每边 0.05%；这次实际平均 0.04%" + why
    assert english(trades.slippage_paid(record_of(*some))[1]).endswith("A fill never goes beyond the high or the low of its day, so it can be less")
    assert why not in trades.slippage_paid(record_of(some[0]))[1] and why not in trades.slippage_paid(record_of(some[0], ("open", 1, 1000.0, 1000.499, "market")))[1]


@pytest.mark.parametrize("ticker, start, words, without", [
    ("601088", "2016-01-04", ["一个月内 20%，一年内 10%，更久不扣"], ["2015-09-07", "2013 年以前"]),
    ("601088", "2015-09-08", ["更久不扣"], ["2015-09-07"]), ("601088", "2015-09-07", ["2013 年到 2015-09-07 的分红，拿满一年以上扣 5%"], ["2013 年以前"]),
    ("601088", "2014-01-02", ["2013 年到 2015-09-07 的分红，拿满一年以上扣 5%"], ["2013 年以前"]),
    ("601088", "2011-01-04", ["2013 年到 2015-09-07 的分红，拿满一年以上扣 5%", "2013 年以前的分红到账时先扣 10%"], []), ("510300", "2014-01-02", ["基金分红不扣税"], ["5%"])])
def test_the_setting_names_every_tax_that_the_account_can_take(service, ticker, start, words, without):  # noqa: F811
    """601088 held from 2014 to 2019: 5,214.00 were taken, 5 % of two dividends, and the settings said "none after a year" (al-5)."""
    from backtesting.run_settings import settings_of
    from backtesting.run_spec import parse_spec
    plan = service.plan(parse_spec({"ticker": ticker, "preset": "buy_and_hold", "period": "custom", "start_date": start, "end_date": "2019-12-31", "benchmark": "none"}))
    said = next(row["text"] for row in settings_of(plan) if row["key"] == "dividend_tax")
    assert all(word in said for word in words) and not any(word in said for word in without) and not re.search("[一-鿿]", english(said)), said


def test_a_date_that_nobody_chose_is_not_in_the_list(service):  # noqa: F811
    """The records said: 止损止盈（持仓） 买入日期 没有 · …"""
    from backtesting.run_settings import params_text, settings_of
    from backtesting.run_spec import parse_spec
    texts = []
    for more in ({}, {"entry_date": "2024-01-17"}):
        plan = service.plan(parse_spec({"ticker": "600519", "preset": "stop_target", "params": more, "period": "3y", "benchmark": "none"}))
        settings = settings_of(plan)
        texts.append((params_text(settings), next(row["text"] for row in settings if row["key"] == "entry_date")))
    assert "买入日期" not in texts[0][0] and "止损" in texts[0][0] and texts[0][1] == "不限"
    assert "买入日期 2024-01-17" in texts[1][0]


def test_the_reading_made_by_rules_says_nothing_twice(service):  # noqa: F811
    """Who holds has no finished trade by design; and what the conclusion says is not said again below it."""
    from backtesting.reflection.llm_reflector import BacktestReflector
    from backtesting.service import reflection_payload
    held = finished(service, {"ticker": "600519", "preset": "buy_and_hold", "period": "3y", "benchmark": "none"}).result
    few = finished(service, {"ticker": "600519", "preset": "ma_trend", "params": {"period": 250}, "period": "1y", "benchmark": "none"}).result
    for result, count in ((held, 0), (few, few["facts"]["closed_trades"])):
        text = BacktestReflector._rule_based_analysis(reflection_payload(result))
        assert count < 10 and f"只有 {count} 笔完整交易" not in text and "没有用 AI" not in text and "**结论**" in text


def test_the_days_in_the_code_come_with_the_result(service):  # noqa: F811
    """A rule for six days of the calendar: whatever it earned, the page does not call it ahead, and says why (DECISIONS 45)."""
    days = '["2024-03-15", "2024-06-14", "2024-09-20", "2024-12-20", "2025-03-21", "2025-06-20"]'
    code = f"from backtesting.write import *\nclass Mine(Strategy):\n    def next(self):\n        if self.today in {days}: self.buy()\n        elif self.position.days > 20: self.close()\n"
    result = finished(service, {"ticker": "600519", "code": code, "period": "3y", "benchmark": "none"}).result
    found = next(row for row in result["trust"]["checks"] if row["id"] == "lookahead")
    assert result["facts"]["typed_days"] == 6 and found["status"] == "warn" and found["remark"] == "typed_days" and "代码里写了 6 个日期" in found["text"]
    assert result["trust"]["title"] != "这段历史里领先" and "做了" in result["trust"]["text"] and result["trust"]["reason"] in result["trust"]["text"]
    assert finished(service, {"ticker": "600519", "preset": "ma_trend", "period": "3y", "benchmark": "none"}).result["facts"]["typed_days"] == 0


def chosen(service, **body):  # noqa: F811
    plan = service.plan(parse_spec({"ticker": "600519", "preset": "ma_trend", "period": "3y", **body}))
    return sorted(row["key"] for row in settings_of(plan) if not row["default"]), plan


def test_a_value_that_equals_the_default_was_not_chosen(service):  # noqa: F811
    """A run opened from a search names every setting; the page said that three had been changed."""
    usual, plan = chosen(service)
    assert usual == []
    named = {row["key"]: row["value"] for row in settings_of(plan)}
    same = {"params": {"period": named["period"]}, "warmup": plan.warmup, "capital": 100_000, "slippage_pct": 0.0005, "lot_size": 100,
            "commission_buy": named["commission_buy"], "commission_sell": named["commission_sell"], "min_commission": named["min_commission"]}
    assert chosen(service, **same)[0] == []
    other = {"params": {"period": named["period"] + 1}, "warmup": plan.warmup + 1, "capital": 100_001, "slippage_pct": 0.001, "lot_size": 200,
             "commission_buy": 0.001, "commission_sell": 0.001, "min_commission": 1}
    assert chosen(service, **other)[0] == ["capital", "commission_buy", "commission_sell", "lot_size", "min_commission", "period", "slippage_pct", "warmup"]


def test_the_lot_of_a_stock_in_hong_kong_is_the_one_of_today(service):  # noqa: F811
    text = lambda **body: next(row["text"] for row in settings_of(service.plan(parse_spec({"ticker": "00700", "preset": "ma_trend", **body}))) if row["key"] == "lot_size")   # noqa: E731
    assert text(lot_size=500) == "500 股" and text() in ("100 股（没有查到，先按这个算）", "按今天的每手 100 股，以前可能不同")


@pytest.mark.parametrize("sources", [("yahoo", "tencent"), ("company",)])
def test_a_dividend_from_a_notice_of_the_company_is_told_as_such(service, monkeypatch, sources):  # noqa: F811
    """The check of the data said that two sources agree on every event, also on one that only the company's notice has."""
    real, build, told = Market.get_actions, trust.build_trust, []
    monkeypatch.setattr(trust, "build_trust", lambda **known: told.append((known["events"], known["announced"])) or build(**known))

    def from_there(self, symbol, start_date, end_date):
        found = real(self, symbol, start_date, end_date)
        return type(found)([CorporateAction(**{**action.to_dict(), "sources": sources}) for action in found], answered=found.answered)
    monkeypatch.setattr(Market, "get_actions", from_there)
    finished(service, {"ticker": "AAPL", "preset": "buy_and_hold", "period": "1y", "benchmark": "none"})
    assert told[-1] == (3, sources == ("company",))


@pytest.mark.parametrize("preset, numbers", [("ma_trend", "20"), ("breakout", "20/10"), ("buy_and_hold", ""), ("rsi_rebound", ""), ("stop_target", "")])
def test_a_title_has_numbers_only_where_they_explain_themselves(service, preset, numbers):  # noqa: F811
    """止损止盈 8/20/10 and 放量站上均线 20/1.2 did not say what the numbers are (f3-17)."""
    plan = service.plan(parse_spec({"ticker": "600519", "period": "3y", "preset": preset}))
    name = plan.strategy_info["name"]
    assert method_line(name, settings_of(plan)) == (f"{name} {numbers}" if numbers else name)
