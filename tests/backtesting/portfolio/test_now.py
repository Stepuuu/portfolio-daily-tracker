"""现在该拿什么 (portfolio/now.py): the shares of today against what the method would hold, by the example of the contract, by the golden case and by hand."""
import json
from decimal import Decimal
from pathlib import Path

import pytest

from backtesting.portfolio.now import answer
from backtesting.portfolio.spec import parse_now
from tests.backtesting.portfolio import cases

EXAMPLES = json.loads((Path(__file__).resolve().parents[3] / "dashboard/frontend/tests/fixtures/backtestPortfolio.json").read_text("utf8"))


def made(rows, weights, band=0.0, small=0.1, day="2024-06-27", next_day="2024-06-28", halted=(), **more):
    """``rows``: {ticker: (name, last close, least lot, step)}, all in the money of the account. ``halted``: {ticker: the day of its last price}."""
    return {"day": day, "next": next_day, "home": "CNY", "weights": weights, "leave_small": small, "band": band, "once": False, "capital": 1_000_000.0,
            "stocks": [{"ticker": ticker, "name": name, "mark": mark, "rate": 1.0, "lot": [least, step], "halted": dict(halted).get(ticker), "had": True}
                       for ticker, (name, mark, least, step) in rows.items()], **more}


def by_ticker(found):
    return {row["ticker"]: row for row in found["rows"]}


def test_the_example_of_the_contract_comes_out():
    result = EXAMPLES["GET /portfolios/runs/{id}  (mainland)"]["result"]
    last = {stock.ticker: float(stock.market.raw["close"].loc["2024-06-27"]) for stock in cases.holdings(cases.MAINLAND)}
    kept = made({stock["ticker"]: (stock["name"], last[stock["ticker"]], *((200, 1) if stock["ticker"][4:7] == "688" else (100, 100))) for stock in result["stocks"]},
                result["now"]["weights"])
    assert answer(kept, *parse_now(EXAMPLES["POST /portfolios/runs/{id}/now"]), newer=False) == EXAMPLES["POST /portfolios/runs/{id}/now  (answer)"]


ROWS = {"SHA:600001": ("甲", 10.0, 100, 100), "SHA:688001": ("乙", 50.0, 200, 1), "SHA:600002": ("丙", 1500.0, 100, 100)}


def test_what_is_bought_sold_left_alone_and_out_of_reach():
    third = {ticker: 0.3 for ticker in ROWS}
    found = answer(made(ROWS, third), {"600001": 5000, "688001": 0, "600002": 0, "AAPL": 7, "601991": 0}, Decimal(40_000), newer=True)
    rows = by_ticker(found)
    assert found["total"] == 90_000 and found["newer_bars"] and not found["inside_band"]
    assert (rows["SHA:600001"]["target"], rows["SHA:600001"]["change"], rows["SHA:600001"]["change_worth"]) == (2700, -2300, -23_000)
    assert (rows["SHA:688001"]["target"], rows["SHA:688001"]["text"]) == (540, "现在 0 股，该拿 540 股：买 540 股，约 ¥27,000")
    assert (rows["SHA:600002"]["target"], rows["SHA:600002"]["text"]) == (0, "一手 ¥150,000，比分到的 ¥27,000 贵，按这个方法拿不了。")
    assert "另外 1 只不在这份名单里，没有算进来。" in found["texts"]                                                        # not the one with no shares
    held = answer(made(ROWS, third), {"600001": 3300, "600002": 100}, Decimal(0), newer=False)
    assert by_ticker(held)["SHA:600002"]["text"] == "现在 100 股，该拿 0 股：卖 100 股，约 ¥150,000。一手 ¥150,000，比分到的 ¥54,900 贵，按这个方法拿不了。"


def test_a_small_change_can_stay_and_a_rest_below_a_lot_is_sold_only_with_all_of_it():
    found = by_ticker(answer(made(ROWS, {"SHA:600001": 1.0}), {"600001": 1050, "688001": 150}, Decimal(0), newer=False))
    assert (found["SHA:600001"]["target"], found["SHA:600001"]["change"]) == (1800, 700)                                    # 1,050 + 700: whole lots are bought
    assert (found["SHA:688001"]["target"], found["SHA:688001"]["change"]) == (0, -150)                                      # a rest below 200 goes in one order
    close = by_ticker(answer(made(ROWS, {"SHA:600001": 1.0}), {"600001": 10_000}, Decimal(5000), newer=False))["SHA:600001"]
    assert (close["target"], close["change"], close["leave"]) == (10_500, 0, True) and close["text"] == "现在 10,000 股，该拿 10,500 股：相差不到 10%，可以不动"
    exact = by_ticker(answer(made(ROWS, {"SHA:600001": 1.0}), {"600001": 10_000}, Decimal(0), newer=False))["SHA:600001"]
    assert (exact["change"], exact["leave"], exact["text"]) == (0, False, "现在 10,000 股，该拿 10,000 股：不用动")


def test_inside_the_band_nothing_is_changed():
    parts = {"SHA:600001": 0.5, "SHA:688001": 0.5}
    inside = answer(made(ROWS, parts, band=0.05, small=0.0), {"600001": 5200, "688001": 960}, Decimal(0), newer=False)
    assert inside["inside_band"] and all(row["change"] == 0 and row["leave"] for row in inside["rows"]) and "都在范围内，现在不用动。" in inside["texts"]
    assert [row["text"] for row in inside["rows"]] == ["现在占 52.0%，目标 50%，不用动", "现在占 48.0%，目标 50%，不用动", "现在占 0.0%，目标 0%，不用动"], "no other number of shares"
    outside = answer(made(ROWS, parts, band=0.05, small=0.0), {"600001": 6000, "688001": 800}, Decimal(0), newer=False)
    assert not outside["inside_band"] and by_ticker(outside)["SHA:600001"]["change"] == -1000


def test_nothing_held_and_no_money_is_an_answer_too():
    found = answer(made(ROWS, {"SHA:600001": 1.0}, next_day=None), {}, Decimal(0), newer=False)
    assert found["total"] == 0 and all(row["change"] == 0 for row in found["rows"]) and found["next"] is None
    assert found["texts"] == ["按 2024-06-27 的收盘价，如果现在调仓：", "这里只是算给你看，没有下单。"]


def test_a_stock_without_a_price_today_is_neither_bought_nor_sold():
    halted = {"SHA:600001": "2024-05-20"}
    found = answer(made(ROWS, {"SHA:600001": 0.5, "SHA:688001": 0.5}, halted=halted), {"688001": 800}, Decimal(60_000), newer=False)
    first, second = by_ticker(found)["SHA:600001"], by_ticker(found)["SHA:688001"]
    assert (first["change"], first["leave"], first["quiet"], first["text"]) == (0, True, False, "现在 0 股：停牌，现在买卖不了，最后的价格是 2024-05-20 的。")
    assert second["change"] == 200, "the others are said as ever"
    sold = by_ticker(answer(made(ROWS, {}, halted=halted), {"600001": 500}, Decimal(0), newer=False))["SHA:600001"]
    assert (sold["change"], sold["text"]) == (0, "现在 500 股：停牌，现在买卖不了，最后的价格是 2024-05-20 的。")
    away = by_ticker(answer(made(ROWS, {}, halted=halted), {}, Decimal(100), newer=False))["SHA:600001"]
    assert away["quiet"] and away["text"] == "现在 0 股，该拿 0 股：不用动", "neither held nor wanted"
    # Out of the band only because of what cannot be traded: nothing to do.
    band = answer(made(ROWS, {"SHA:600001": 0.5, "SHA:688001": 0.5}, band=0.05, small=0.0, halted={"SHA:600001": "2024-05-20"}), {"600001": 5000, "688001": 1000}, Decimal(0), newer=False)
    assert all(row["change"] == 0 for row in band["rows"])


def test_the_run_knows_which_stocks_had_no_price_at_its_end():
    from types import SimpleNamespace
    from backtesting.portfolio.now import _halted
    from tests.backtesting.portfolio.own import stock, weekdays
    days = weekdays("2024-01-01", 10)
    whole, short = stock("SHA:600001", dict.fromkeys(days, 5.0)), stock("SHA:600002", dict.fromkeys(days[:7], 5.0), sessions=days)
    assert (_halted(whole, days[-1]), _halted(short, days[-1]), _halted(short, days[6])) == (None, days[6], None)
    closed = SimpleNamespace(market=SimpleNamespace(sessions=whole.market.sessions[:8], raw=whole.market.raw.iloc[:8]))
    assert _halted(closed, days[-1]) is None, "its market was closed: that is no halt"


def test_a_method_that_buys_once_tells_nobody_to_trade():
    found = answer(made(ROWS, {"SHA:600001": 0.5, "SHA:688001": 0.5}, once=True), {"600001": 5000}, Decimal(50_000), newer=False)
    rows = by_ticker(found)
    assert found["texts"][0] == "这个方法买了就不再动。下面是从今天开始用它的话，按 2024-06-27 的收盘价该拿多少："
    assert all(row["change"] == 0 and row["leave"] for row in found["rows"])
    assert rows["SHA:688001"]["text"] == "从今天开始的话是 1,000 股，约 ¥50,000；现在 0 股"


def test_a_method_that_wants_nothing_says_so():
    found = answer(made(ROWS, {}), {"600001": 100}, Decimal(1000), newer=False)
    assert found["texts"][0] == "现在没有一只符合条件，按这个方法全部留作现金。按 2024-06-27 的收盘价，如果现在调仓："
    assert by_ticker(found)["SHA:600001"]["change"] == -100 and [row["quiet"] for row in found["rows"]] == [False, True, True]


def test_what_the_run_could_buy_and_his_money_cannot_is_said_with_a_run_of_his_own():
    parts = {"SHA:600001": 0.5, "SHA:600002": 0.5}
    found = answer(made(ROWS, parts), {"600001": 1234}, Decimal(3333), newer=False)
    assert found["own"]["capital"] == 15_000 and found["own"]["text"] == (
        "这次回测用的本金是 ¥1,000,000，所以买得起丙；你的钱买不起一手，自己照着做，结果会不一样。可以用 ¥15,000 当本金再测一次，这个本金会和那次结果一起存下来。")
    kept = made(ROWS, parts)
    for row in kept["stocks"]:
        row["had"] = False
    assert answer(kept, {"600001": 1234}, Decimal(3333), newer=False)["own"] is None, "the run never held it either"
    assert answer(made(ROWS, parts), {"600001": 1234}, Decimal(500_000), newer=False)["own"] is None and answer(made(ROWS, parts), {}, Decimal(0), newer=False)["own"] is None
    old = {key: value for key, value in made(ROWS, parts).items() if key not in ("once", "capital")}
    old["stocks"] = [{key: value for key, value in row.items() if key not in ("halted", "had")} for row in old["stocks"]]
    assert answer(old, {"600001": 1234}, Decimal(3333), newer=False)["own"] is None, "a run kept before these were written down"


@pytest.mark.skipif(cases.reference() is None, reason="PDT_REFERENCE: the golden cases with real prices are not in the repository")
def test_the_golden_list_with_shares_of_the_owner():
    data, codes = cases.reference(), ("600519", "688981", "000002", "002594", "300750")
    rows = {stock.ticker: (stock.name, float(stock.market.raw["close"].iloc[-1]), *((200, 1) if stock.ticker[4:7] == "688" else (100, 100)))
            for stock in cases.holdings(codes, data)}
    held = {"600519": 100, "300750": 900, "002594": 300}
    found = answer(made(rows, {ticker: 0.2 for ticker in rows}), held, Decimal(50_000), newer=False)
    assert found["total"] == 410_716.00
    assert {row["ticker"][4:]: row["target"] for row in found["rows"]} == {"600519": 0, "688981": 723, "000002": 30_100, "002594": 1100, "300750": 300}
    assert f"¥{100 * rows['SHA:600519'][1]:,.0f}" in by_ticker(found)["SHA:600519"]["text"] and "¥82,143" in by_ticker(found)["SHA:600519"]["text"]
    top = by_ticker(answer(made(rows, {"SHA:600519": 0.5}), held, Decimal(50_000), newer=False))
    assert (top["SHA:600519"]["target"], top["SHA:600519"]["change"], top["SHE:300750"]["change"], top["SHE:002594"]["change"]) == (100, 0, -900, -300)
    assert found["own"]["capital"] == 410_000
