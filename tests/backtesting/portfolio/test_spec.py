"""What a run with several stocks is asked for (portfolio/spec.py), and the plan made of it (plan.py): the sentences, the parts, the capital."""
from datetime import date
from types import SimpleNamespace

import pytest

from backtesting.portfolio import plan as planned
from backtesting.portfolio.contracts import Holding
from backtesting.portfolio.spec import MOST, parse, parse_now
from backtesting.run_spec import UserError
from tests.backtesting.portfolio import cases
from tests.backtesting.portfolio.own import stock, weekdays
from tests.backtesting.test_service import frames, loader, svc  # noqa: F401  (fixtures)

TWO = [{"ticker": "600519"}, {"ticker": "300750"}]
EVEN = {"stocks": TWO, "method": {"kind": "fixed"}}
DAYS = weekdays("2023-03-01", 40)


def refused(call, *args, **more):
    with pytest.raises(UserError) as excinfo:
        call(*args, **more)
    return excinfo.value


@pytest.mark.parametrize("change, sentence, field", [
    ({"stocks": TWO[:1]}, "只有一只股票，请用“一只股票”。", "stocks"),
    ({"stocks": []}, "先选股票，至少两只。", "stocks"),
    ({"stocks": [{"ticker": f"SHA:{600000 + number}"} for number in range(MOST + 1)]}, "最多 50 只，现在有 51 只。", "stocks"),
    ({"stocks": [{"ticker": "600519", "weight": 0.7}, {"ticker": "300750", "weight": 0.4}]}, "加起来是 110%，不能超过 100%。", "stocks"),
    ({"stocks": [{"ticker": "600519", "weight": 0.7}, {"ticker": "300750"}]}, "还有 1 只没有填占多少。", "stocks"),
    ({"stocks": [{"ticker": "600519", "weight": 0}, {"ticker": "300750", "weight": 0}]}, "比例都是 0，什么也不会买。", "stocks"),
    ({"stocks": [{"ticker": "600519", "weight": 0.5}, {"ticker": "300750", "weight": 0.5}], "method": {"kind": "above"}}, "只有“固定比例”才填每只占多少。", "stocks"),
    ({"method": {"kind": "top", "count": 3}}, "名单里只有 2 只。", "method"),
    ({"method": {"kind": "code", "code": "x"}}, "自己写的代码现在只能测一只股票。", "method"),
    ({"schedule": {"every": "day"}}, "每天都调仓只会多付费用。请选每周、每月，或者设一个偏离范围。", "schedule"),
    ({"schedule": {"every": "day", "band": 0.05}, "method": {"kind": "above"}}, "偏离范围只能和“各买一样多”或者“固定比例”一起用。", "schedule"),
    ({"schedule": {"every": "month", "band": 0.05}}, "设了偏离范围就是每天收盘后看，不能再选每周、每月。", "schedule")])
def test_what_does_not_go_together_is_said_with_the_field(change, sentence, field):
    error = refused(parse, {**EVEN, **change})
    assert (error.message, error.status, error.errors[0]["field"]) == (sentence, 422, field)


@pytest.mark.parametrize("change, field, words", [
    ({"capital": -5}, "capital", "本金"), ({"schedule": {"every": "never"}}, "schedule", "调仓"), ({"costs": {"by_market": {"CN": {"commission_buy": 0.5}}}}, "costs", "买入佣金率"),
    ({"method": {"kind": "best"}}, "method", "怎么分"), ({"method": {"kind": "top", "lookback": 0}}, "method", "天数"), ({"leave": 1}, "leave", "leave"),
    ({"stocks": [{"ticker": "600519", "weight": 2}, {"ticker": "300750", "weight": 0}]}, "stocks", "比例"), ({"start_date": "2024-13-01"}, "start_date", "2024-13-01")])
def test_a_field_that_is_wrong_is_named_in_words(change, field, words):
    error = refused(parse, {**EVEN, **change})
    assert error.errors[0]["field"] == field and words in error.message and error.status == 422


def test_the_weights_are_added_as_they_are_written():
    """Ten times 0.1 is 100% and not a little more."""
    stocks = [{"ticker": f"SHA:{600000 + number}", "weight": 0.1} for number in range(10)]
    assert len(parse({**EVEN, "stocks": stocks}).stocks) == 10


@pytest.mark.parametrize("body, sentence", [
    ({"held": {"600519": 1.5}}, "持股要写成整数的股数。"), ({"held": {"600519": -100}}, "持股要写成整数的股数。"), ({"held": {"600519": True}}, "持股要写成整数的股数。"),
    ({"held": {}, "money": -1}, "另外投入要是 0 或者更大的数。"), ({"held": {}, "money": "much"}, "另外投入要是 0 或者更大的数。"),
    ({"owner": 1}, "请求体只能有 held（每只股票的股数）和 money（另外投入）")])
def test_shares_that_cannot_be_are_refused_without_repeating_them(body, sentence):
    assert refused(parse_now, body).message == sentence


# ---- the plan ------------------------------------------------------------------------------------------------------------------------------- #

def test_a_plan_has_the_parts_the_markets_and_the_days(svc):  # noqa: F811
    plan = planned.plan_of(svc, parse({"stocks": [{"ticker": "600519"}, {"ticker": "0700.HK"}, {"ticker": "AAPL"}, {"ticker": "510300"}], "method": {"kind": "top", "count": 2},
                                      "costs": {"cost_model": "size", "by_market": {"CN": {"commission_buy": 0.0001, "dividend_tax": "none"}, "HK": {"dividend_tax": 0.1}}}}))
    assert plan.tickers == ["SHA:600519", "HKG:00700", "US:AAPL", "SHA:510300"] and plan.home == "CNY" and plan.mixed and plan.places == ["CN", "HK", "US"]
    assert (plan.start, plan.end, plan.open_end) == ("2021-11-17", "2026-11-17", True)
    assert plan.method == {"kind": "top", "count": 2, "lookback": 60, "skip_falling": True} and plan.slot("US:AAPL") == 0.5 and plan.warmup == 61
    configs = plan.configs()
    assert {config.cost_model for config in configs.values()} == {"size"} and {config.rights for config in configs.values()} == {"skip"}
    assert (configs["CN"].dividend_tax, configs["HK"].dividend_tax_rate, configs["US"].dividend_tax_rate) == ("none", 0.1, 0.0)
    assert (configs["CN"].commission_buy, configs["CN"].commission_sell, configs["HK"].commission_buy) == (0.0001, None, None)


def test_a_band_looks_every_day_and_leaves_no_change_alone(svc):  # noqa: F811
    plan = planned.plan_of(svc, parse({**EVEN, "schedule": {"every": "day", "band": 0.05}}))
    assert plan.schedule.band == 0.05 and plan.leave_small == 0 and plan.weights == {"SHA:600519": 0.5, "SHE:300750": 0.5} and plan.warmup == planned.COST_BARS


@pytest.mark.parametrize("stocks, sentence", [
    ([{"ticker": "600519"}, {"ticker": "SHA:600519"}], "在名单里有两次，留一次就够了。"), ([{"ticker": "600519"}, {"ticker": "没有这家公司"}], "没有这家公司"),
    ([{"ticker": "600519"}, {"ticker": "IDX:000300"}], "指数")])
def test_double_unknown_and_untradable_stocks_are_said(svc, stocks, sentence):  # noqa: F811
    error = refused(planned.plan_of, svc, parse({**EVEN, "stocks": stocks}))
    assert sentence in error.message and error.errors[0]["field"] == "stocks"


def test_a_period_that_cannot_be_is_said(svc):  # noqa: F811
    assert "必须早于" in refused(planned.plan_of, svc, parse({**EVEN, "period": "custom", "start_date": "2026-01-02", "end_date": "2025-01-02"})).message
    assert "custom" in refused(planned.plan_of, svc, parse({**EVEN, "start_date": "2025-01-02"})).message
    assert "开始日期" in refused(planned.plan_of, svc, parse({**EVEN, "period": "custom"})).message


# ---- the capital ---------------------------------------------------------------------------------------------------------------------------- #

def lots_of(svc, codes, data=cases.PUBLIC, start="2023-07-03", end="2024-06-27", **body):  # noqa: F811
    """(plan, its dearest lots) over the stocks of the cases, which no exchange knows of all."""
    plan = planned.plan_of(svc, parse({"method": {"kind": "fixed"}, "period": "custom", "start_date": start, "end_date": end, **body,
                                       "stocks": [{"ticker": cases.ticker_of(code, data) if code[:1].isdigit() else code, "weight": weight}
                                                  for code, weight in (codes.items() if isinstance(codes, dict) else ((code, None) for code in codes))]}))
    stocks = [Holding(listed.ticker, stock.name, stock.currency, stock.place, stock.market)
              for listed, stock in zip(plan.stocks, cases.holdings(list(codes), data))]
    rates = SimpleNamespace(on=cases.Rates(data).on, dates=["2000-01-01", "2100-01-01"])
    return plan, planned.dearest_lots(plan, stocks, rates)


def test_the_automatic_capital_pays_two_of_the_dearest_lots_of_every_stock(svc):  # noqa: F811
    plan, lots = lots_of(svc, cases.MAINLAND)
    assert float(lots["SHA:688999"].money) == 13_824 and lots["SHA:688999"].day == "2023-12-05"                    # 200 shares are the least there
    assert planned.capital_for(plan, lots) == 200_000                                                              # 13,824 x 2 x 4 = 110,592
    dearer = planned.plan_of(svc, parse({"stocks": [{"ticker": f"SHA:{code}"} for code in cases.MAINLAND], "method": {"kind": "top", "count": 1}}))
    assert planned.capital_for(dearer, lots) == planned.LEAST_CAPITAL == 100_000                                   # two lots there cost 27,648: the usual amount
    assert planned.capital_for(plan, {"SHA:688999": planned.DearLot(lots["SHA:688999"].money * 1000, "2023-12-05")}) == planned.MOST_CAPITAL
    assert planned.capital_for(plan, {}) == planned.LEAST_CAPITAL


def test_the_automatic_capital_is_one_with_which_holding_can_be_compared(svc):  # noqa: F811
    """Two lots of the dearest stock are enough for the method; the parts of 买入后不动 are smaller, and of 1.9 lots one is bought."""
    from backtesting.portfolio import compare, engine
    asked = {"method": {"kind": "top", "count": 1}, "start": DAYS[1], "end": DAYS[-1]}
    codes = ("SHA:600001", "SHA:600002", "SHA:600003")
    plan = planned.plan_of(svc, parse({"stocks": [{"ticker": ticker} for ticker in codes], "method": asked["method"], "period": "custom", "start_date": DAYS[1], "end_date": DAYS[-1]}))
    stocks = [stock(ticker, dict.fromkeys(DAYS, price)) for ticker, price in zip(codes, (175.0, 176.0, 177.0))]
    lots = planned.dearest_lots(plan, stocks, None)
    assert planned._spent(plan, lots, 100_000) == pytest.approx(0.53, abs=0.01), "one lot of about 17,600 in each part of 33,333"
    capital = planned.capital_for(plan, lots)
    held = engine.hold(stocks, plan.weights, capital=capital, costs=plan.configs(), exchange_cost=0.0, start=DAYS[0], end=DAYS[-1], rates=cases.RATES)
    assert capital == 500_000 and compare.hold_state(held, plan.weights)["usable"]
    poor = engine.hold(stocks, plan.weights, capital=100_000.0, costs=plan.configs(), exchange_cost=0.0, start=DAYS[0], end=DAYS[-1], rates=cases.RATES)
    assert compare.hold_state(poor, plan.weights)["note"].startswith("按整手买，剩下的零钱不够再买一手，20 个交易日后只有 53% 的钱买成了股票")


@pytest.mark.skipif(cases.reference() is None, reason="PDT_REFERENCE: the golden cases with real prices are not in the repository")
@pytest.mark.parametrize("codes, body, capital", [
    (("600519", "688981", "000002", "002594", "300750"), {}, 2_000_000), (("600519", "688981", "000002", "002594", "300750"), {"method": {"kind": "top", "count": 2}}, 1_000_000),
    ({"510300": 0.6, "002594": 0.4}, {"schedule": {"every": "day", "band": 0.05}}, 500_000), (("510300", "300750", "00700", "NVDA"), {}, 1_000_000)])
def test_the_capital_of_the_golden_lists(svc, codes, body, capital):  # noqa: F811
    plan, lots = lots_of(svc, codes, cases.reference(), "2022-08-31", "2026-12-24", **body)
    assert planned.capital_for(plan, lots) == capital


def test_a_stock_that_is_too_dear_is_said_before_the_run(svc):  # noqa: F811
    plan, lots = lots_of(svc, cases.MAINLAND, capital=40_000)
    names = {ticker: ticker[4:] for ticker in lots}
    found = planned._too_dear(plan, 40_000, lots, names)
    assert found["text"] == "按 ¥40,000 本金，688999一手最贵时要 ¥13,824（2023-12-05），分到的只有 ¥10,000，有些日子会买不到。" and found["tickers"] == ["SHA:688999"]
    assert found["fix"] == {"label": "用自动的本金", "set": {"capital": None}} and found["status"] == "warn"
    both = planned._too_dear(plan, 20_000, lots, names)
    assert both["tickers"] == ["SHA:605992", "SHA:688999"] and both["text"].startswith("按 ¥20,000 本金，有 2 只在最贵的时候买不起一手：605992、688999。最贵的是688999，")
    assert planned._too_dear(plan, 200_000, lots, names) is None
    never = planned._too_dear(plan, 20_000, {"SHA:688999": lots["SHA:688999"]}, names)["text"]
    assert never == "按 ¥20,000 本金，688999一手最便宜时也要 ¥6,918（2024-03-22），分到的只有 ¥5,000，多半一直买不到。"


def test_the_clock_of_the_plan_is_the_service(svc):  # noqa: F811
    assert planned.plan_of(svc, parse({**EVEN, "period": "1y"})).end == svc.today().isoformat() == date(2026, 11, 17).isoformat()
