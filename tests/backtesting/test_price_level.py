"""Prices adjusted to today stand at a level that later splits and dividends made. A method that compares them with a fixed number knew something nobody knew,
whether it is code or a rule of the page (DECISIONS 42); sales come before purchases at one opening on such prices too (43)."""
import pytest

from backtesting.analyzer import trust
from backtesting.analyzer.lookahead import level_changes
from backtesting.broker.simulated import BrokerConfig
from backtesting.contracts import CorporateAction
from backtesting.engine import BacktestEngine
from tests.backtesting.strategy_runs import children, market, prices  # noqa: F401 - a fixture
from tests.backtesting.test_own_code import HEAD, accused, job, method, split_market
from tests.backtesting.test_run_sums import finished, loader, service  # noqa: F401  (fixtures)
from tests.backtesting.test_spec_code import compiled

CLOSE, MA = {"indicator": "close"}, {"indicator": "sma", "period": 20}
ABOVE = {"rule": "compare", "left": CLOSE, "op": ">", "right": MA}
BELOW = {"rule": "compare", "left": CLOSE, "op": "<", "right": MA}


def looked(service, rule, adjust, **more):  # noqa: F811
    task = finished(service, {"ticker": "AAPL", "rule": {"version": 2, "name": "x", "position_pct": 100, **rule}, "period": "10y", "adjust": adjust,
                              "benchmark": "none", **more})
    return task.result["trust"], next(row for row in task.result["trust"]["checks"] if row["id"] == "lookahead"), task


def cheap(loader):  # noqa: F811
    """A price that the stock stood below only in prices adjusted to today: 4 for 1 in 2020."""
    raw = loader.stocks["US:AAPL"][0]["close"]
    return round(float(raw.loc["2016-12-01":"2020-08-28"].min()) * 0.9, 2)


def test_a_rule_with_a_fixed_price_gets_the_same_word_as_code(service, loader):  # noqa: F811
    rule = {"entry": {"all": [{"rule": "compare", "left": CLOSE, "op": "<", "right": cheap(loader)}, ABOVE]}, "exits": [BELOW]}
    trust, check, task = looked(service, rule, "qfq")
    assert check["status"] == "bad" and "规则里拿价格和固定的数比" in check["text"] and check["evidence"] and trust["title"] == "不能用"
    assert check["fix"] == {"label": "改用真实价格", "set": {"adjust": "real"}} and (task.checks is None or task.checks["done"] == task.checks["total"])
    trust, check, _ = looked(service, rule, "real")
    assert check["status"] == "skipped" and trust["title"] != "不能用", "at the prices of the day the number is a price somebody could see"


def test_a_rule_without_one_passes_and_says_what_was_done(service):  # noqa: F811
    rule = {"entry": ABOVE, "exits": [BELOW], "stop_pct": 8}
    trust, check, _ = looked(service, rule, "qfq")
    assert check["status"] == "ok" and "重跑，下单一样；规则里只能写当天和以前的数据" in check["text"] and trust["verdict"] != "bad"
    # An amount compared with a number is money, whatever the level of the prices.
    rich = {"entry": {"all": [{"rule": "compare", "left": {"indicator": "amount"}, "op": ">", "right": 1e8}, ABOVE]}, "exits": [BELOW]}
    assert looked(service, rich, "qfq")[1]["status"] == "ok"


WEEKLY = method(["self.paid = []"], "if self.data.last_of_week:", "    self.buy(amount=20000)", "    self.paid.append(self.data.close)",
                "if self.position and self.position.profit_pct > 3:", "    self.close()", "    self.paid = []")


@pytest.mark.parametrize("ticker", ["600519", "AAPL"])
@pytest.mark.parametrize("adjust", [None, "real", "qfq", "hfq"])
def test_a_purchase_and_a_sale_of_everything_at_one_close(service, ticker, adjust):  # noqa: F811
    """Money put in on a fixed day and everything sold once enough is won: where both fell on one day the second program refused the run."""
    body = {"ticker": ticker, "code": WEEKLY, "period": "10y", "benchmark": "none"}
    task = finished(service, body if adjust is None else {**body, "adjust": adjust})
    fills, found = [row for row in task.result["fills"] if row["reason"] != "end_mark"], {row["id"]: row for row in task.result["trust"]["checks"]}
    both = [(one, other) for one, other in zip(fills, fills[1:]) if one["date"] == other["date"]]
    assert both and all((one["direction"], other["direction"]) == ("sell", "buy") for one, other in both), "the example has such days, and sells first"
    assert found["rules"]["status"] == "ok" and found["books"]["status"] == "ok", found["rules"]["text"]


FIXED = {
    "a fixed price": method(["self.entry = 0"], "c = self.data.close", "if not self.position and c < LEVEL:", "    self.buy(); self.entry = c",
                            "elif self.position and c > self.entry * 1.1: self.close()"),
    "a fixed price in a stop of money": method(["self.entry = 0", "self.ma = self.I.sma(20)"], "c = self.data.close",
                                               "if self.position and (c - self.entry) * self.position.quantity < -3000: self.close()",
                                               "elif not self.position and c > self.ma and c < LEVEL:", "    self.buy(); self.entry = c"),
    "a stop so many dollars below": method(["self.entry = 0", "self.ma = self.I.sma(10)"], "c = self.data.close",
                                           "if self.position and c < self.entry - LEVEL * 0.05: self.close()",
                                           "elif not self.position and c > self.ma:", "    self.buy(); self.entry = c"),
    "a round number": HEAD + "def position(bars):\n    return hold(cross_above(bars.close, LEVEL), bars.close < sma(bars.close, 20))\n",
}


@pytest.mark.parametrize("name", FIXED)
def test_a_fixed_price_among_adjusted_ones_is_still_found(children, name):  # noqa: F811
    """What is let through for money is not let through for a price."""
    raw, data, days = split_market(5)
    level = round(float(raw["close"].iloc[-1]) * 1.05, 2)
    changed = accused(children.run_job("run", job(FIXED[name].replace("LEVEL", str(level)), data, days, price_mode="qfq")))[1]
    assert changed, name


# ------------------------------------------------------------------ #
#  Rounding to a cent is no knowledge of a level (DECISIONS 62)
# ------------------------------------------------------------------ #

def level_of(source, seed):
    """lookahead.level_changes for a cheap stock: a cent is a thousandth of its price, in prices adjusted to today half of that."""
    raw = prices(700, seed=seed, base=9.0, sigma=0.018)
    after = raw.index >= raw.index[500]
    raw.loc[after, ["open", "high", "low", "close"]] = (raw.loc[after, ["open", "high", "low", "close"]] / 1.4).round(2)
    days = [day.strftime("%Y-%m-%d") for day in raw.index]
    data = market(raw, [CorporateAction(days[500], share_ratio=0.4), CorporateAction(days[300], cash=0.2)])
    cls = compiled(source.replace("LEVEL", f"{float(data.frame('qfq')['close'].iloc[120:].median()):.2f}"))

    def run(bars, capital, **settings):
        config = BrokerConfig(market="us")
        for name, value in settings.items():
            setattr(config, name, value)
        engine = BacktestEngine(capital, config, use_cache=False, loader=object(), first_decision="before_start")
        engine.add_data("US:TEST", days[120], days[-1], adjust="qfq", market=bars, warmup=120)
        engine.add_strategy(cls)
        return engine.run().record()
    return level_changes(run, data, days[120], 100_000)


ROUNDS = {
    "the price paid": method(["self.ma = self.I.sma(20)", "self.paid = 0"], "c = float(self.data.close)", "if not self.position:",
                             "    if c > self.ma: self.buy(0.9); self.paid = round(c, 2)", "elif c > self.paid * 1.1 or c < self.paid * 0.95: self.close()"),
    "a grid": method(["self.ref = None"], "c = float(self.data.close)", "if self.ref is None: self.buy(0.3); self.ref = round(c, 2); return",
                     "if c <= round(self.ref * 0.95, 2): self.buy(0.2, add=True); self.ref = round(c, 2)",
                     "elif c >= round(self.ref * 1.05, 2) and self.position: self.sell(0.5); self.ref = round(c, 2)"),
    "one cent above the high": method(["self.paid = 0"], "c = float(self.data.close); h = max(self.data.high(k) for k in range(1, 21))", "if not self.position:",
                                      "    if c >= h + 0.01: self.buy(0.9); self.paid = c", "elif c > self.paid * 1.15 or c < self.paid * 0.93: self.close()"),
}
PRICES = {
    "buys below a price": method(["self.paid = None"], "c = float(self.data.close)", "if not self.position and c < LEVEL: self.buy(quantity=100); self.paid = c",
                                 "elif self.position and c > self.paid * 1.08: self.close()"),
    "a stop so much below": method(["self.ma = self.I.sma(20)", "self.paid = 0"], "c = float(self.data.close)", "if not self.position and c > self.ma: self.buy(); self.paid = c",
                                   "elif self.position and (c < self.paid - LEVEL * 0.04 or c > self.paid + LEVEL * 0.08): self.close()"),
    "above the average by an amount": method(["self.ma = self.I.sma(20)", "self.paid = 0"], "c = float(self.data.close)",
                                             "if not self.position and c > self.ma + LEVEL * 0.02: self.buy(); self.paid = c",
                                             "elif self.position and c < min(self.ma - LEVEL * 0.01, self.paid): self.close()"),
    "held below a price": HEAD + "def position(bars):\n    return bars.close < LEVEL\n",
}


@pytest.mark.parametrize("name", ROUNDS)
def test_rounding_to_a_cent_is_a_remark(name):
    """One trade moves by a cent and the ones after it follow: many orders change, but at a level where a cent is nothing they are the same again."""
    found = [level_of(ROUNDS[name], seed) for seed in range(8)]
    moved = [row for row in found if row["changed"]]
    assert moved and sum(row["rounding"] for row in moved) >= 0.8 * len(moved), found
    assert any(row["changed"] > 0.05 * row["orders"] for row in moved), "it was more than a few: 不能用 until now"


@pytest.mark.parametrize("name", PRICES)
def test_a_fixed_price_is_not_let_through_as_rounding(name):
    """Orders at two very high levels are equal here too: a price of 5 lies below everything there. Such a method does not trade as it did."""
    found = [level_of(PRICES[name], seed) for seed in range(8)]
    assert sum(row["changed"] > 0 for row in found) >= 6 and not any(row["rounding"] for row in found), found


def test_the_check_says_remark_when_only_rounding_is_left():
    level = [{"only": "before", "date": "2024-05-02", "side": "buy", "quantity": 100}]
    check = trust.lookahead_check(trust.LookAhead(12, 12, times=2.0, level=level, few=True), built_in=False, repeats=True)
    assert check["status"] == "warn" and "四舍五入到分" in check["text"] and "不能用" not in check["text"]


# ------------------------------------------------------------------ #
#  The button that is offered
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("what", ["rule", "code"])
def test_the_mend_that_is_offered_leads_to_real_prices(service, loader, what):  # noqa: F811
    """The request of the run with ``fix.set`` on top, as the page sends it: own code that remembers a price runs on adjusted prices only until somebody
    says otherwise."""
    level = cheap(loader)
    given = {"rule": {"version": 2, "name": "x", "position_pct": 100, "entry": {"all": [{"rule": "compare", "left": CLOSE, "op": "<", "right": level}, ABOVE]}, "exits": [BELOW]},
             "adjust": "qfq"} if what == "rule" else {"code": FIXED["a fixed price"].replace("LEVEL", str(level))}
    body = {"ticker": "AAPL", "period": "10y", "benchmark": "none", **given}
    first = finished(service, body).result
    check = next(row for row in first["trust"]["checks"] if row["id"] == "lookahead")
    assert first["price_mode"] == "qfq" and check["status"] == "bad"
    second = finished(service, {**body, **check["fix"]["set"]}).result
    check = next(row for row in second["trust"]["checks"] if row["id"] == "lookahead")
    assert second["price_mode"] == "real" and check["status"] != "bad" and "fix" not in check and second["trust"]["title"] != "不能用"
