"""Exchange rates (portfolio/rates.py): the table, the days between, and how newer ones come. No request leaves the machine."""
import json
from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from backtesting.portfolio import rates
from backtesting.portfolio.rates import KEPT_FILE, RateMissing, Rates, load, read_csv

SMALL = {"dates": ["2024-01-04", "2024-01-05", "2024-01-08"], "USD": [7.16, 7.1623, 7.17], "HKD": [0.9164, 0.917, 0.9177]}
HEAD = "KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE,OBS_STATUS\n"


def line(day, currency, value):
    return f"EXR.D.{currency}.EUR.SP00.A,D,{currency},EUR,SP00,A,{day},{value},A\n"


def test_the_shipped_table():
    table = json.loads(rates.SHIPPED.read_text("utf8"))
    assert "ECB" in table["source"]
    assert table["dates"] == sorted(set(table["dates"])) and table["dates"][0] == "2005-01-03" and table["dates"][-1] >= "2026-12-24"
    assert len(table["dates"]) == len(table["USD"]) == len(table["HKD"])
    assert all(6 < rate < 8.3 for rate in table["USD"]) and all(0.76 < rate < 1.08 for rate in table["HKD"])
    assert all(7.68 < usd / hkd < 7.86 for usd, hkd in zip(table["USD"], table["HKD"])), "the Hong Kong dollar is tied to the other one"
    gaps = [(datetime.fromisoformat(b) - datetime.fromisoformat(a)).days for a, b in zip(table["dates"], table["dates"][1:])]
    assert max(gaps) <= rates.OLDEST


def test_a_day_without_a_rate_takes_the_last_one_before():
    found = Rates(SMALL)
    assert found.on("USD", "2024-01-05") == found.on("USD", "2024-01-07") == Decimal("7.1623")
    assert found.on("HKD", "2024-01-08") == Decimal("0.9177") and found.on("CNY", "1999-01-01") == 1
    assert found.on("USD", "2024-01-18") == Decimal("7.17"), "ten days"
    with pytest.raises(ValueError):
        found.on("EUR", "2024-01-08")


def test_a_day_that_no_rate_reaches_is_refused_in_a_sentence():
    for day in ("2024-01-03", "2024-01-19"):
        with pytest.raises(RateMissing) as caught:
            Rates(SMALL).on("USD", day)
        assert str(caught.value) == f"没有 {day} 的汇率，暂时不能把不同货币的股票放在一起测。请稍后再试，或者只选一种货币的股票。"
        assert (caught.value.currency, caught.value.day) == ("USD", day)


def test_the_table_of_the_bank():
    text = HEAD + "".join(line(*row) for row in [
        ("2026-12-28", "CNY", "7.8650"), ("2026-12-29", "CNY", "7.8700"), ("2026-12-30", "CNY", "7.9"), ("2026-12-24", "CNY", "7.8"),
        ("2026-12-28", "HKD", "9.2301"), ("2026-12-29", "HKD", "9.2400"), ("2026-12-24", "HKD", "9.1"),
        ("2026-12-28", "USD", "1.1776"), ("2026-12-29", "USD", "NaN"), ("2026-12-30", "USD", "1.18"), ("2026-12-24", "USD", "1.17")])
    found = read_csv(text, "2026-12-24")
    assert found == {"dates": ["2026-12-28"], "USD": [6.6788], "HKD": [0.8521]}, "a day counts when all three have a value"
    assert read_csv("", "2026-12-24") == {"dates": [], "USD": [], "HKD": []}
    with pytest.raises(ValueError):
        read_csv("<html>busy</html>\n")


class Bank:
    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def __call__(self, after):
        self.asked.append(after)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture
def small(monkeypatch):
    monkeypatch.setattr(rates, "_shipped", lambda: SMALL)
    monkeypatch.setattr(rates, "_failed", {})
    monkeypatch.delenv("TRACKER_DEMO_MODE", raising=False)


NEW = {"dates": ["2024-01-09", "2024-01-10"], "USD": [7.18, 7.19], "HKD": [0.918, 0.919]}
NONE = {"dates": [], "USD": [], "HKD": []}
NOON = datetime(2024, 1, 11, 12)


def test_newer_ones_are_asked_for_once_a_day_and_kept(small, tmp_path):
    bank = Bank(NEW, NONE)
    assert load(directory=tmp_path, fetch=bank).dates == SMALL["dates"] and bank.asked == [], "nobody said that they are needed"
    assert load("2024-01-08", directory=tmp_path, fetch=bank, now=NOON).dates == SMALL["dates"] and bank.asked == [], "the table reaches far enough"
    found = load("2024-01-11", directory=tmp_path, fetch=bank, now=NOON)
    assert found.on("USD", "2024-01-11") == Decimal("7.19") and bank.asked == ["2024-01-08"]
    assert load("2024-01-11", directory=tmp_path, fetch=bank, now=NOON + timedelta(hours=8)).on("HKD", "2024-01-09") == Decimal("0.918")
    assert bank.asked == ["2024-01-08"], "not twice on one day"
    load("2024-01-12", directory=tmp_path, fetch=bank, now=NOON + timedelta(days=1))
    assert bank.asked == ["2024-01-08", "2024-01-10"], "only what is missing"
    assert load(directory=tmp_path).dates == SMALL["dates"] + NEW["dates"], "an empty answer loses nothing"
    kept = json.loads((tmp_path / KEPT_FILE).read_text("utf8"))
    assert kept == {**NEW, "asked": "2024-01-12"} and [path.name for path in tmp_path.iterdir()] == [KEPT_FILE]


def test_without_an_answer_the_old_ones_stay_and_it_asks_again_after_an_hour(small, tmp_path):
    bank = Bank(OSError("no way there"), ValueError("a page"), NEW)
    for minutes, asked in ((0, 1), (30, 1), (61, 2), (130, 3)):
        found = load("2024-01-11", directory=tmp_path, fetch=bank, now=NOON + timedelta(minutes=minutes))
        assert len(bank.asked) == asked
    assert found.dates == SMALL["dates"] + NEW["dates"]


def test_the_demo_asks_nobody(small, tmp_path, monkeypatch):
    monkeypatch.setenv("TRACKER_DEMO_MODE", "1")
    bank = Bank()
    assert load("2024-01-11", directory=tmp_path, fetch=bank, now=NOON).dates == SMALL["dates"]


@pytest.mark.parametrize("content", ["{", "[]", '{"dates": ["2024-01-09"], "USD": [], "HKD": [1], "asked": ""}', '{"dates": ["2024-01-09"], "USD": [0], "HKD": [1], "asked": ""}'])
def test_a_damaged_file_is_none(small, tmp_path, content):
    (tmp_path / KEPT_FILE).write_text(content, "utf8")
    bank = Bank(NEW)
    assert load("2024-01-11", directory=tmp_path, fetch=bank, now=NOON).dates == SMALL["dates"] + NEW["dates"]


def test_a_newer_release_brings_the_kept_days_itself(small, tmp_path):
    (tmp_path / KEPT_FILE).write_text(json.dumps({"dates": ["2024-01-05", "2024-01-08", "2024-01-09"], "USD": [1, 1, 7.18], "HKD": [1, 1, 0.918], "asked": ""}), "utf8")
    found = load(directory=tmp_path)
    assert found.dates == [*SMALL["dates"], "2024-01-09"] and found.on("USD", "2024-01-08") == Decimal("7.17")


def test_what_is_asked_of_the_bank(monkeypatch):
    import httpx
    from core.market import http
    seen, answers = [], [httpx.Response(200, text=HEAD + line("2026-12-28", "CNY", "7.8650") + line("2026-12-28", "HKD", "9.2301") + line("2026-12-28", "USD", "1.1776")),
                         httpx.Response(404, text="No results found."), httpx.Response(503), httpx.Response(503)]

    def answer(request):
        seen.append(request)
        return answers.pop(0)

    monkeypatch.setattr(http, "open_client", lambda *, timeout, headers, use_env_proxy: httpx.Client(transport=httpx.MockTransport(answer), headers=headers))
    assert rates.from_ecb("2026-12-24") == {"dates": ["2026-12-28"], "USD": [6.6788], "HKD": [0.8521]}
    assert seen[0].url.host == "data-api.ecb.europa.eu" and dict(seen[0].url.params) == {"startPeriod": "2026-12-25", "format": "csvdata"}
    assert rates.from_ecb("2026-12-28") == NONE, "nothing in that period"
    with pytest.raises(httpx.HTTPStatusError):
        rates.from_ecb("2026-12-28")
