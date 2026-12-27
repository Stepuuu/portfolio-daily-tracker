"""Over which days the settings of a search are compared: all over the same ones, also where the prices begin late or the stock was halted, and what a
change of the setting costs (offline)."""
import itertools
import json
import math

import pytest

from backtesting import sandbox, sweep_runs, sweep_stock
from backtesting.service import parse_spec
from tests.backtesting.test_search import CODE, search, service  # noqa: F401  (fixture)
from tests.backtesting.test_service import frames, loader, svc, wave  # noqa: F401  (fixtures)

GRIDS = [("ma_trend", {"period": [10, 60, 120]}, 120), ("breakout", {"high_days": [10, 55], "low_days": [10]}, 56)]       # 55 days before today


def alone(service, preset, params, start, end):                                              # noqa: F811
    """The setting as a plain run over the same days."""
    return service.simulate(service.plan(parse_spec({"ticker": "600519", "preset": preset, "params": params, "period": "custom", "start_date": start, "end_date": end})))


@pytest.mark.parametrize("listed, period, rolls", [("2021-03-01", "10y", True), ("2022-03-01", "5y", True), ("2024-12-02", "5y", False)])
@pytest.mark.parametrize("preset, grid, slowest", GRIDS)
def test_a_stock_listed_inside_the_period_is_compared_over_the_same_days(service, frames, listed, period, rolls, preset, grid, slowest):      # noqa: F811
    """a1-1, s1-1: the search ended in an internal error above 630 sessions, and compared different days below."""
    frames["SHA:600519"] = bars = wave(start=listed)
    item = search(service, preset=preset, grid=grid, period=period)["tickers"][0]
    assert item["error"] is None, item
    begins, last = bars.index[slowest].strftime("%Y-%m-%d"), bars.index[-1].strftime("%Y-%m-%d")
    assert item["counts_from"] == item["train"]["start"] == begins and item["test"]["end"] == last
    assert item["counts_text"] == f"{listed} 才有行情，最慢的一组设定要先看 {slowest} 个交易日，所以全部设定和一直持有都从 {begins} 开始算，这样才能互相比较。"
    assert item["train"]["bars"] + item["test"]["bars"] == len(bars) - slowest and len(item["rows"]) == len(next(iter(grid.values())))
    for row in item["rows"]:                                         # each figure is that of a plain run over these days, begun with all the prices before them
        found = alone(service, preset, row["params"], item["train"]["start"], item["train"]["end"])
        assert found.record["dates"][0] == begins and row["train"]["total_return"] == pytest.approx(found.total, abs=1e-6)
        assert item["train"]["hold_return"] == pytest.approx(found.hold.total, abs=1e-6)
    walk = item["walk_forward"]
    assert (walk is not None) is rolls
    if rolls:
        assert len(walk["dates"]) == len(walk["net"]) == len(walk["same_exposure"]) and walk["dates"][-1] == last
    # Opened as a run it covers the days of the search, not those that this one setting could have had.
    asked = item["best_run"]["request"]
    assert (asked["period"], asked["start_date"], asked["end_date"]) == ("custom", begins, "2026-11-17")
    opened = service.registry.get(item["best_run"]["run_id"]).result
    assert opened["facts"]["first_date"] == begins and opened["facts"]["last_date"] == last
    again = service.simulate(service.plan(parse_spec({key: value for key, value in asked.items() if key != "sweep_id"})))
    assert again.total == pytest.approx(opened["facts"]["total_return"], abs=1e-6)


def test_own_code_on_a_young_stock_too(service, frames, monkeypatch):                         # noqa: F811
    monkeypatch.setenv("TRACKER_ALLOW_CUSTOM_STRATEGIES", "1")
    frames["SHA:600519"] = bars = wave(start="2022-03-01")
    try:
        item = search(service, code=CODE, grid={"fast": [5, 10], "slow": [30, 100]}, period="10y")["tickers"][0]
    finally:
        sandbox.shutdown()
    assert item["error"] is None and len(item["rows"]) == 4 and item["walk_forward"] is not None
    assert bars.index[98].strftime("%Y-%m-%d") <= item["counts_from"] <= bars.index[100].strftime("%Y-%m-%d")


def test_a_list_counts_a_young_stock_from_where_its_method_can_begin(service, frames):       # noqa: F811
    frames["SHE:000001"] = bars = wave(start="2024-05-06", seed=9, base=12.0)
    old, young = search(service, preset="ma_trend", params={"period": 60}, grid={}, tickers=["600519", "000001"])["tickers"]
    assert old["counts_from"] is None and old["counts_text"] is None
    begins = bars.index[60].strftime("%Y-%m-%d")
    assert young["counts_from"] == young["whole"]["start"] == begins and young["counts_text"].endswith(f"所以从 {begins} 开始算；一直持有也从这一天算起。")
    found = service.simulate(service.plan(parse_spec({"ticker": "000001", "preset": "ma_trend", "params": {"period": 60}, "period": "custom", "start_date": begins})))
    assert young["whole"]["total_return"] == pytest.approx(found.total, abs=1e-6) and young["whole"]["hold_return"] == pytest.approx(found.hold.total, abs=1e-6)


@pytest.mark.parametrize("before, count", [(5, 13), (0, 40), (12, 12)])
def test_a_halt_at_a_change_of_the_setting_leaves_one_value_per_day(service, frames, before, count):      # noqa: F811
    """n2-4: a stretch that began within a halt was counted from the last trade before it, and its sessions stood twice in the line."""
    whole = wave(start="2019-01-02")
    change = whole.index.searchsorted("2021-11-17") + sweep_stock.CHOOSE + sweep_stock.USE          # the first session of the second pick
    frames["SHA:600519"] = whole.drop(whole.index[change - before:change - before + count])         # the exchange was open, the stock not traded
    item = search(service, preset="ma_trend", grid={"period": [10, 20, 60]}, period="5y", capital=1_000_000)["tickers"][0]
    walk = item["walk_forward"]
    assert len(walk["dates"]) == len(set(walk["dates"])) == len(walk["net"]) == len(walk["same_exposure"])
    assert walk["dates"] == sorted(walk["dates"]) and walk["dates"][-1] == item["test"]["end"] and walk["picks"][1]["from"] in walk["dates"]


# ------------------------------------------------------------------ the sale at a change

@pytest.mark.parametrize("ticker", ["600519", "000001"])
def test_the_sale_at_a_change_is_paid_once(service, frames, ticker):                          # noqa: F811
    """n2-5: the last value of a run has the fees of a sale in it already; ``leaving`` takes the slippage off, so that what is left is what a sale brings."""
    frames["SHE:000001"] = wave(seed=9, base=12.0)
    plan = service.plan(parse_spec({"ticker": ticker, "preset": "buy_and_hold", "period": "1y", "capital": 1_000_000}))
    found, config = service.simulate(plan), sweep_runs.make_broker_config(plan.broker)
    record, last = found.record, found.record["equity"][-1]
    shares, mark = last["shares"][record["symbol"]], last["mark"][record["symbol"]]
    price = math.floor(mark * (1 - 0.0005) * 100) / 100              # on the cent, against the seller
    costs = max(shares * price * 0.00025, 5) + shares * price * (0.0005 + 0.00001)
    brought = last["total"] - shares * (mark - price) - costs
    assert record["final_value"] * (1 - sweep_runs.leaving(record, found.market.facts, config)) == pytest.approx(brought, abs=0.05)
    assert sweep_runs.leaving(record, found.market.facts, None) == 0


def test_the_line_is_the_product_of_its_runs(service, frames):                                # noqa: F811
    frames["SHA:600519"] = wave(start="2019-01-02")
    item = search(service, preset="ma_trend", grid={"period": [10, 20, 60]}, period="5y", capital=1_000_000)["tickers"][0]
    walk, worth, place = item["walk_forward"], 1.0, 0
    stretches = [list(group) for _, group in itertools.groupby(walk["picks"], key=lambda pick: pick["params"]["period"])]
    held = 0
    for number, picks in enumerate(stretches):
        plan = service.plan(parse_spec({"ticker": "600519", "preset": "ma_trend", "params": picks[0]["params"], "period": "custom", "capital": 1_000_000,
                                        "start_date": picks[0]["from"], "end_date": picks[-1]["to"]}))
        run, sold = service.simulate(plan), number < len(stretches) - 1
        place += len(run.record["dates"])
        held += sold and bool(run.record["equity"][-1]["shares"].get(run.record["symbol"]))
        worth *= (1 + run.total) * (1 - (sweep_runs.leaving(run.record, run.market.facts, sweep_runs.make_broker_config(plan.broker)) if sold else 0))
        assert walk["net"][place] == pytest.approx(worth, abs=2e-6 * (number + 1))
    assert place == len(walk["net"]) - 1 and held, "the example sells at a change"
    assert walk["text"].startswith("换一组数的那天，先按收盘价把手里的全部卖出") and "都已经扣掉" in walk["text"]


def test_a_line_that_does_not_fit_its_days_is_not_shown():
    days = [f"2024-01-{day:02d}" for day in range(1, 11)]
    picks = [{"first": 2, "last": 5, "index": 0}, {"first": 6, "last": 9, "index": 1}]
    run = lambda dates: {"dates": dates, "returns": [0.01] * (len(dates) - 1), "same": [0.0] * (len(dates) - 1), "leaving": 0.001}      # noqa: E731
    texts, combos = ["a", "b"], [{"n": 1}, {"n": 2}]
    good = sweep_stock.rolling(picks, [run(days[1:6]), run(days[5:10])], days, combos, texts)
    assert good["dates"] == days[1:] and len(good["net"]) == len(good["same_exposure"]) == 9
    early = sweep_stock.rolling(picks, [run(days[1:6]), run(days[2:10])], days, combos, texts)       # the second began three sessions too early
    assert early["net"] == good["net"] and early["dates"] == good["dates"]
    assert sweep_stock.rolling(picks, [run(days[1:6]), run(days[5:9])], days, combos, texts) is None
    assert sweep_stock.half_years([([0.1] * 700, [0.0] * 700), ([0.1] * 690, [0.0] * 690)], 700) == []


# ------------------------------------------------------------------ what makes the figures others than they seem

def test_a_list_says_what_interest_and_a_typed_lot_do(service, frames):                       # noqa: F811
    """A11, A12: a run said it, a list and a search did not."""
    frames["SHE:000001"] = wave(seed=9, base=12.0)
    asked = {"preset": "rsi_rebound", "tickers": ["600519", "000001"]}
    quiet = search(service, grid={}, **asked)
    assert all(row["notes"] == [] for row in quiet["tickers"]) and "计息" not in quiet["summary"]
    rich = search(service, grid={}, cash_rate=0.5, **asked)
    assert all(row["notes"][0].startswith("现金按你设的每年 50% 计息，当时的市场利率最高约") and "不是方法赚的" in row["notes"][0] for row in rich["tickers"])
    assert rich["summary"].startswith("现金按你设的每年 50% 计息") and "只跑赢一直持有" in rich["summary"]
    grid = search(service, preset="rsi_rebound", grid={"stop_pct": [5, 8]}, cash_rate=0.5)
    assert grid["tickers"][0]["notes"] and any("计息" in note for note in grid["caveats"])
    for lot, said in ((1, "交易所规定一手 100 股"), (150, "交易所规定买入要是 100 股的整数倍"), (200, None)):
        found = search(service, grid={}, lot_size=lot, **asked)["tickers"]
        assert [bool(row["notes"]) for row in found] == [said is not None] * 2 and (said is None or found[0]["notes"][0].startswith(said))
    json.dumps(rich)
