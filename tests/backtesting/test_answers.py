"""Total returns from saved answers of the sources, through the real loader and its HTTP readers: the acceptance table (offline).

The files hold public prices, cut to the bars around each event and at both ends of the periods; what a holder got between two of
those bars does not depend on the bars left out. Expected: percent since the first bar on or after 2023-12-25, 2021-12-27 and
2016-12-26, dividends reinvested, close to close.
"""
import pandas as pd
import pytest

from backtesting.contracts import growth_factors
from backtesting.data import sources, spin_offs
from backtesting.data.loader import EVENTS_MEMORY, DataLoader
from tests.fake_market import ANSWERS, FakeMarket, clock

STARTS, LIMITS = ("2023-12-25", "2021-12-27", "2016-12-26"), (0.5, 1.0, None)
NAMES = sorted(path.stem for path in ANSWERS.glob("*.json"))
EVENTS = {"SHA_600519": 15, "SHE_000651": 15, "SHA_600030": 13, "SHA_510500": 5, "SHA_513100": 1, "HKG_00700": 12, "HKG_00293": 11,
          "HKG_02800": 20, "US_AAPL": 41, "US_GE": 44, "US_T": 41}


@pytest.fixture
def market(monkeypatch):
    """With Yahoo, which shows spin-offs by itself: without the table of the companies' notices."""
    monkeypatch.setattr(spin_offs, "of", lambda code, market="US": None if market == "US" else {})
    return FakeMarket(monkeypatch)


@pytest.mark.parametrize("name, away", [("US_GE", 3), ("US_T", 1)])
def test_the_table_of_notices_gives_the_return_without_yahoo(monkeypatch, name, away):
    market = FakeMarket(monkeypatch)
    monkeypatch.setattr(sources, "YAHOO_ASKED", False)
    saved, _, raw, actions = load(market, name)
    assert sum("spin_off" in action.kinds for action in actions) == away and not any(request[0] == "yahoo" for request in market.asked)
    for wanted, found in zip(saved["expected"].split("/"), returns(raw, growth_factors(raw, actions)[0])):
        assert abs(found - float(wanted)) <= 0.02 * (100 + float(wanted)), (name, wanted, found)


def returns(frame, factor):
    grown = frame["close"] * factor
    return [100 * (grown.iloc[-1] / grown[grown.index >= start].iloc[0] - 1) for start in STARTS]


def load(market, name, **options):
    saved = market.replay(name)
    loader = DataLoader(now=clock(**options))
    raw = loader.get_daily(saved["ticker"], "2016-12-01", saved["end"], "")
    return saved, loader, raw, loader.get_actions(saved["ticker"], "2016-12-01", saved["end"])


def assert_table(saved, got):
    for wanted, found, limit in zip(saved["expected"].split("/"), got, LIMITS):
        if wanted != "-":
            limit = limit or 1.5 * (1 + float(wanted) / 100)        # ten years: 1.5 % of the final value
            assert abs(found - float(wanted)) <= limit, (saved["ticker"], wanted, found)


@pytest.mark.parametrize("name", NAMES)
def test_the_total_return_of_the_acceptance_table(market, name):
    saved, loader, raw, actions = load(market, name)
    assert_table(saved, returns(raw, growth_factors(raw, actions)[0]))
    assert len(actions) == EVENTS[name] and not actions.silent
    unsure = [action.ex_date for action in actions if not action.checked]
    assert unsure == {"US_GE": ["2019-02-26", "2023-01-04", "2024-04-02"], "US_T": ["2022-04-11"]}.get(name, []), "spin-offs only"
    hfq = loader.get_daily(saved["ticker"], "2016-12-01", saved["end"], "hfq")
    assert_table(saved, returns(hfq, 1.0))


def test_the_files_are_all_used():
    assert set(NAMES) == set(EVENTS)


def test_a_special_dividend_is_the_second_amount_of_one_text(market):
    _, _, _, actions = load(market, "SHA_600519")
    paid = {action.ex_date: action.cash for action in actions}
    assert paid["2022-12-27"] == 21.91 and paid["2023-12-20"] == 19.106 and paid["2023-06-30"] == 25.911
    assert all(action.reference_factor is not None for action in actions)


def test_a_company_that_holds_its_own_shares_pays_more_than_the_reference_price_falls(market):
    _, _, raw, actions = load(market, "SHE_000651")
    action = next(item for item in actions if item.ex_date == "2021-08-05" or item.ex_date.startswith("2021-08"))
    before = float(raw["close"][raw.index < action.ex_date].iloc[-1])
    assert action.checked and before * (1 - action.limit_factor(before)) < action.cash - 0.05, "the exchange's price"
    assert before * (1 - action.price_factor(before)) == pytest.approx(action.cash), "the holder's return"


def test_a_rights_issue_has_its_ratio_and_price_from_the_table(market):
    _, _, _, actions = load(market, "SHA_600030")
    issue = next(item for item in actions if item.rights_ratio)
    assert (issue.ex_date, issue.rights_ratio, issue.rights_price, issue.checked) == ("2022-01-27", 0.15, 14.43, True)


def test_a_fund_split_counts_from_the_session_after_the_day_of_conversion(market):
    _, _, _, actions = load(market, "SHA_510500")
    split = next(item for item in actions if item.share_ratio)
    assert split.ex_date == "2022-08-29" and split.share_ratio == pytest.approx(0.1454, abs=2e-4), "Sina says 2022-08-26"
    assert split.reference_factor is None and split.kinds == ("split",)


def test_hong_kong_rights_and_shares_in_kind(market):
    _, _, _, actions = load(market, "HKG_00293")
    issue = next(item for item in actions if item.rights_ratio)
    assert issue.rights_ratio == pytest.approx(7 / 11) and issue.rights_price == 4.68 and issue.checked
    _, _, _, actions = load(market, "HKG_00700")
    in_kind = [item for item in actions if "in_kind" in item.kinds]
    assert [item.ex_date for item in in_kind] == ["2022-01-20", "2023-01-05"] and all(item.cash > 0 and item.checked for item in in_kind)


def test_dollars_per_share_are_those_of_the_day_they_were_paid(market):
    _, _, raw, actions = load(market, "US_AAPL")
    paid = {action.ex_date: action.cash for action in actions if action.cash}
    split = next(item for item in actions if item.share_ratio)
    assert paid["2020-08-07"] == 0.82 and paid["2020-11-06"] == 0.205, "Yahoo lists 0.205 for both"
    assert (split.ex_date, split.share_ratio) == ("2020-08-31", 3.0)
    assert raw["close"][raw.index < "2020-08-31"].iloc[-1] == 499.23, "as traded, not divided by the split"


def test_a_split_that_is_none_is_a_spin_off(market):
    _, _, raw, actions = load(market, "US_GE")
    assert [item.ex_date for item in actions if item.share_ratio] == ["2021-08-02"]
    away = {item.ex_date: item for item in actions if "spin_off" in item.kinds}
    assert list(away) == ["2019-02-26", "2023-01-04", "2024-04-02"] and away["2024-04-02"].cash == pytest.approx(35.4, abs=0.1)
    assert sum(note.kind == "spin_off" for note in actions.notes) == 3


# -- a source that does not answer ----------------------------------------------------------------------

@pytest.mark.parametrize("name, silent", [
    ("SHA_600519", {"sina"}), ("SHA_600519", {"eastmoney"}), ("SHA_510500", {"sina"}), ("HKG_00700", {"sina"}), ("HKG_00293", {"sina"}),
    ("HKG_00293", {"eastmoney"}), ("HKG_00700", {"yahoo"}),
    ("HKG_02800", {"yahoo"}), ("US_AAPL", {"sina"}), ("US_AAPL", {"eastmoney"}), ("US_AAPL", {"yahoo"}), ("US_AAPL", {"tencent"}),
    ("US_GE", {"eastmoney"}), ("US_GE", {"tencent"})])
def test_the_table_holds_with_one_source_silent_and_it_is_named(market, name, silent):
    market.silent |= silent
    saved, _, raw, actions = load(market, name)
    assert_table(saved, returns(raw, growth_factors(raw, actions)[0]))
    # Of a fund Tencent's adjusted prices are asked for too when one is silent; the saved answers do not hold them.
    assert set(actions.silent) == silent | ({"tencent"} if name == "SHA_510500" else set())


def test_without_yahoo_spin_offs_cannot_be_seen_and_that_is_said(market):
    market.silent.add("yahoo")
    _, _, raw, actions = load(market, "US_GE")
    assert raw.attrs["source"] == "tencent.newfqkline" and any(note.kind == "blind" for note in actions.notes)
    assert not any("spin_off" in action.kinds for action in actions)


def test_the_value_of_shares_in_kind_is_yahoos_step_when_sina_is_silent_and_nobodys_without_both(market):
    market.silent.add("sina")
    _, _, _, actions = load(market, "HKG_00700")
    in_kind = {item.ex_date: item for item in actions if "in_kind" in item.kinds}
    assert in_kind["2022-01-20"].cash == pytest.approx(13.4, abs=0.001) and in_kind["2022-01-20"].sources == ("yahoo",)
    assert not in_kind["2022-01-20"].checked and in_kind["2023-01-05"].checked, "Eastmoney has the second one"
    assert not any(note.kind == "no_amount" for note in actions.notes), "1 share for 3,900 is too little to be seen"
    market.silent.add("yahoo")
    loader = DataLoader(now=clock())
    EVENTS_MEMORY.clear()
    actions = loader.get_actions("HKG:00700", "2016-12-01", "2026-12-24")
    missing = [note for note in actions.notes if note.kind == "no_amount"]
    assert [note.day for note in missing] == ["2018-12-28", "2022-01-20"], "a run on such data is refused"
    assert "新浪财经这次没有回答" in missing[0].text


def test_the_loader_computes_qfq_with_the_last_bar_as_traded(market):
    saved = market.replay("SHA_600519")
    loader = DataLoader(now=clock())
    raw, qfq = (loader.get_daily("600519", "2016-12-01", saved["end"], mode) for mode in ("", "qfq"))
    assert qfq["close"].iloc[-1] == raw["close"].iloc[-1] and qfq["close"].iloc[0] < raw["close"].iloc[0]
    assert qfq.attrs["adjust"] == "qfq" and "adjust" not in raw.attrs and qfq.attrs["source"] == raw.attrs["source"] == "tencent.newfqkline"
    assert qfq.attrs["factor_sources"] == ["腾讯财经", "新浪财经", "东方财富"]
    pd.testing.assert_series_equal(qfq["amount"], raw["amount"])
