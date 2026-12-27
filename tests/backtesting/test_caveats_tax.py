"""What a result says about dividend tax that was not taken (analyzer/caveats.py)."""
from types import SimpleNamespace

import pytest

from backtesting.analyzer.caveats import build_caveats, tax_caveats
from backtesting.broker.simulated import BrokerConfig
from core.texts import english


def config(tax="none", rate=0.0):
    markets = {"SHA:600519": "a_share", "HKG:00700": "hk", "US:AAPL": "us"}
    return SimpleNamespace(dividend_tax=tax, dividend_tax_rate=rate, market_for=markets.__getitem__)


def event(symbol, dividend=0.0, ratio=0.0, held=100, day="2024-06-19"):
    return {"symbol": symbol, "ex_date": day, "shares_before": held, "dividend": dividend, "share_ratio": ratio,
            "kinds": ["cash"] * bool(dividend) + (["bonus"] if 0 < ratio < 1 else ["split"] if ratio else [])}


@pytest.mark.parametrize("settings, events, codes", [
    (config("rule"), [event("SHA:600519", 3087.6)], []),
    (config("none"), [event("SHA:600519", 3087.6)], ["dividend_tax_not_taken"]),
    (config("rule"), [event("HKG:00700", 340.0)], ["dividend_tax_not_taken"]),
    (config("rule", 0.2), [event("HKG:00700", 340.0)], []),
    (config("none", 0.2), [event("US:AAPL", 24.0)], ["dividend_tax_not_taken"]),
    (config("none"), [event("US:AAPL", 24.0), event("SHA:600519", 3087.6)], ["dividend_tax_not_taken"] * 2),
    (config("none"), [event("US:AAPL", 24.0, held=0)], []),                          # nothing was held
    (config("none"), [event("US:AAPL", ratio=3.0)], []),                              # a split pays nothing
    (config("rule"), [event("SHA:600519", 10.0, ratio=0.1)], ["bonus_tax_not_modelled"]),
    (config("none"), [event("SHA:600519", ratio=0.1)], []),                           # no tax was asked for
    (config("rule"), [event("SHA:600519", ratio=1.0)], [])])                          # 10 for 10 is a split of reserves
def test_when_it_is_said(settings, events, codes):
    assert [item["code"] for item in tax_caveats(events, settings)] == codes


def test_the_words():
    mainland, abroad = tax_caveats([event("SHA:600519", 3087.6), event("HKG:00700", 340.0), event("HKG:00700", 170.0, day="2024-09-02")], config())
    assert "SHA:600519的分红 ¥3,088 没有扣股息税" in mainland["text"] and "HKG:00700的分红 HK$510 没有扣股息税" in abroad["text"]
    assert mainland["level"] == abroad["level"] == "info" and english(abroad["text"]).startswith("No tax was taken from the dividends of HKG:00700 (HK$510)")


@pytest.mark.parametrize("kind", ["spin_off", "in_kind"])
def test_the_value_of_shares_that_were_handed_out_is_no_dividend(kind):
    """GE: 28,256 was said, of which 22,287 were the shares of three companies."""
    given = {**event("US:AAPL", 22_287.0, day="2023-01-04"), "kinds": [kind]}
    [said] = tax_caveats([event("US:AAPL", 6034.0), given], config())
    assert "US:AAPL的分红 $6,034 没有扣股息税" in said["text"] and tax_caveats([given], config()) == []


def test_a_run_says_it_among_its_other_notes():
    out = build_caveats(unfilled=[], symbols=["HKG:00700"], config=BrokerConfig(), events=[event("HKG:00700", 340.0)])
    assert "dividend_tax_not_taken" in [item["code"] for item in out]
    assert "dividend_tax_not_taken" not in [item["code"] for item in build_caveats(unfilled=[], symbols=["HKG:00700"], config=BrokerConfig())]
