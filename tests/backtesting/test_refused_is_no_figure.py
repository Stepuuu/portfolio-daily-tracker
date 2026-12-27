"""What a run refuses, no page shows as a fact (ruling 54, ev-3): 600518 was refused for every period with its reorganisation, and beside another stock
it had a return, without a word; so had its page and its row of the list."""
import pandas as pd
import pytest

from backtesting.contracts import CorporateAction, DataCheck, MarketData
from backtesting.data import holding
from backtesting.data.actions import Actions, Note
from backtesting.data.loader import DataLoader
from tests.backtesting.test_data_routes import client, ok, world  # noqa: F401  (fixtures)
from tests.backtesting.test_real_moves import DAY, jumped, say  # noqa: F401  (a fixture)
from tests.fake_market import TICKER, rows_of

BASE = "/api/backtest/data"
OTHER = "SHA:600519"
FIGURES = ("total_return", "annualized_return", "volatility", "max_drawdown")


@pytest.fixture
def beside(jumped):  # noqa: F811
    """The stock with a jump nobody explains, and one without."""
    jumped.market.tencent["sh600519"] = rows_of(list(jumped.closes), close=[30 + at % 5 / 10 for at in range(len(jumped.closes))], volume=1e5)
    jumped.repo.load_market(OTHER, "2024-01-02", "2024-06-28")
    return jumped


def test_a_stock_beside_others(client, beside):  # noqa: F811
    answer = ok(client.get(f"{BASE}/compare?tickers={TICKER},{OTHER}"))
    wrong, right = answer["lines"]
    assert all(wrong[name] is None for name in FIGURES) and DAY in wrong["problem"] and "收益没有算" in wrong["problem"]
    assert right["problem"] is None and right["total_return"] is not None
    assert any(TICKER in said and DAY in said for said in answer["warnings"]) and answer["correlation"] == [[None, None], [None, 1.0]]
    assert len(wrong["values"]) == len(answer["dates"]), "the line may be drawn"
    before = ok(client.get(f"{BASE}/compare?tickers={TICKER},{OTHER}&end=2024-04-30"))
    assert before["lines"][0]["problem"] is None and before["lines"][0]["total_return"] is not None and not before["warnings"], "a run over these days is made too"


def test_the_page_of_the_stock_and_its_row_in_the_list(client, beside):  # noqa: F811
    stats = ok(client.get(f"{BASE}/stats/{TICKER}"))
    assert DAY in stats["problem"] and all(row["total_return"] is None and row["sharpe"] is None and DAY in row["problem"] for row in stats["spans"])
    assert [(row["year"], row["total_return"], row["max_drawdown"]) for row in stats["yearly"] if row["problem"]] == [(2024, None, None)]
    quote = ok(client.get(f"{BASE}/quotes"))["quotes"][TICKER]
    assert (quote["year"], quote["change"] is None) == (None, False) and DAY in quote["problem"]
    assert ok(client.get(f"{BASE}/quotes"))["quotes"][OTHER]["problem"] is None


def test_the_figures_come_back_when_he_says_that_the_move_is_real(client, beside):  # noqa: F811
    assert ok(client.get(f"{BASE}/quotes"))["quotes"][TICKER]["problem"]
    ok(say(client))
    stats = ok(client.get(f"{BASE}/stats/{TICKER}"))
    assert stats["problem"] is None and all(row["total_return"] is not None and row["problem"] is None for row in stats["spans"] + stats["yearly"])
    assert ok(client.get(f"{BASE}/quotes"))["quotes"][TICKER]["problem"] is None, "the figure that was kept is not the answer any more"


def test_an_event_nobody_knows_the_shares_of(client, world, monkeypatch):  # noqa: F811
    """As 600518 on 2021-12-15: the notice says that the holders got shares, and not how many."""
    day = "2024-04-10"
    monkeypatch.setattr(DataLoader, "get_actions", lambda *_: Actions([CorporateAction(day, reference_factor=0.8, kinds=("unpaid",), sources=("company",))], answered=("tencent", "sina"),
                                                                      notes=[Note("no_amount", f"{day}：查不到确切的数。", day)]))
    world.load("2023-06-01", "2024-06-28")
    stats = ok(client.get(f"{BASE}/stats/{TICKER}"))
    assert "查不到确切的数" in stats["problem"] and [row["total_return"] is None for row in stats["yearly"]] == [False, True]
    assert (stats["dividends_12m"], stats["dividend_yield"]) == (None, None), "what was paid is not known either"
    assert ok(client.get(f"{BASE}/quotes"))["quotes"][TICKER]["year"] is None


def test_a_span_after_the_day_keeps_its_figure():
    index = pd.bdate_range("2020-01-01", "2024-06-28")
    bars = pd.DataFrame({name: 10.0 for name in ("open", "high", "low", "close")}, index=index).assign(volume=1e6)
    market = MarketData.build(TICKER, bars, sessions=index)
    market.checks = [DataCheck("moves", "bad", "", "wrong", count=1, dates=("2022-05-10",), detail={})]
    answer = holding.stats(TICKER, holding.Held(market, None, "CNY"))
    assert {row["key"]: row["total_return"] for row in answer["spans"]} == {"1y": 0.0, "3y": None, "all": None}
    assert {row["year"]: row["total_return"] is None for row in answer["yearly"]} == {2020: False, 2021: False, 2022: True, 2023: False, 2024: False}
