"""The public test set itself (cases.py): every answer is a whole record whose books balance, so the parts that are tested with it can trust it."""
import copy
from decimal import ROUND_HALF_UP, Decimal

import pytest

from backtesting.contracts import RecordError
from backtesting.portfolio.contracts import REASONS, STATUSES, validate_portfolio
from tests.backtesting.portfolio.cases import ANSWERS, MONTH_ENDS, PLACES, PUBLIC, RATES, RUNS, configs, holdings, record

exact = lambda value: Decimal(str(value))                                                                          # noqa: E731
cents = lambda value: value.quantize(Decimal("0.01"), ROUND_HALF_UP)                                               # noqa: E731


@pytest.mark.parametrize("name", RUNS)
def test_an_answer_is_a_record_and_its_books_balance(name):
    run, answer, made = RUNS[name], ANSWERS[name], record(name)
    validate_portfolio(made)
    currency = {stock.ticker: stock.currency for stock in holdings(run.codes)}
    rate = lambda ticker, at: exact(made["rates"][currency[ticker]][at]) if currency[ticker] in made["rates"] else Decimal(1)       # noqa: E731
    for at, day in enumerate(made["dates"]):
        worth = sum((cents(made["held"][ticker][at] * exact(made["marks"][ticker][at]) * rate(ticker, at)) for ticker in made["tickers"]
                     if made["held"][ticker][at]), Decimal(0))
        assert exact(made["cash"][at]) + exact(made["owed"][at]) + worth == exact(made["value"][at]), day
        assert made["cash"][at] >= 0
    assert sum(map(exact, made["earned"].values())) == exact(made["value"][-1]) - exact(run.capital)
    assert sum(map(exact, made["exchange"].values())) == exact(answer["exchange"])
    # The money of every fill, and with the dividends that arrived all the cash there is.
    cash = exact(run.capital)
    for fill, row in zip(made["fills"], answer["all_fills"]):
        fees, extra = sum(map(exact, fill["fees"].values())), exact(fill["spread_cost"]) + exact(fill["impact_cost"])
        assert (fees, extra) == (exact(row[4]), exact(row[5]))
        sign = 1 if fill["side"] == "buy" else -1
        money = cents(fill["shares"] * exact(fill["price"]) + sign * (fees + extra + exact(fill["dividend_tax"])))
        abroad = currency[fill["ticker"]] != made["home"]
        assert exact(fill["exchange"]) == (cents(money * exact(fill["rate"]) * exact(run.exchange_cost)) if abroad else 0)
        cash -= sign * cents(money * exact(fill["rate"])) + exact(fill["exchange"])
    for event in made["events"]:
        paid = next((day for day in made["dates"] if day >= event["due"]), None)
        money = exact(event["dividend"]) + exact(event["fraction_cash"]) - exact(event["withheld"])
        if paid is not None and money:
            value = money * RATES.on(currency[event["symbol"]], paid)
            cash += cents(value) - (cents(value * exact(run.exchange_cost)) if currency[event["symbol"]] != made["home"] else 0)
    assert cash == exact(made["cash"][-1])
    assert sum(exact(fill["dividend_tax"]) for fill in made["fills"]) == exact(answer.get("tax", 0))


def test_the_set_has_every_case_it_was_made_for():
    tries = [row["reason"] for name in RUNS for order in record(name)["orders"] for row in order["tries"]]
    assert set(REASONS) - set(tries) == {"limit_up", "lot_too_dear", "volume", "fees_unpaid"}, "these four have to be tested with bars of their own"
    seen = {order["status"] for name in RUNS for order in record(name)["orders"]}
    assert seen <= set(STATUSES) and {"filled", "partial", "expired", "not_sent"} <= seen
    assert len(RUNS) == 12 and len(MONTH_ENDS) == 12 and "2023-09-29" in MONTH_ENDS and "2023-09-29" not in PUBLIC["sessions"]["CN"]
    assert {stock.place for stock in holdings()} == set(PLACES)


def test_the_settings_of_a_run():
    page, plain = configs(RUNS["top_all"]), configs(RUNS["equal_mixed_plain"])
    assert [config.dividend_tax_rate for config in page.values()] == [0.0, 0.1, 0.1]
    assert {(config.cost_model, config.cost_times, config.rights) for config in page.values()} == {("size", 1.0, "skip")}
    assert {(config.cost_model, config.dividend_tax) for config in plain.values()} == {("none", "none")}


@pytest.mark.parametrize("path, change", [
    ("dates[0]", lambda made: made.update(base_date=made["dates"][1])), ("cash", lambda made: made["cash"].pop()),
    ("held", lambda made: made["held"].pop("SHA:519901")), ("rates", lambda made: made["rates"].update(CNY=made["cash"])),
    ("orders[1].id", lambda made: made["orders"][1].update(id="o1")), ("orders[0].status", lambda made: made["orders"][0].update(status="done")),
    ("orders[0].decided", lambda made: made["orders"][0].update(decided="2023-07-03")), ("orders[0].filled", lambda made: made["orders"][0].update(filled=1)),
    ("fills[0].order", lambda made: made["fills"][0].update(order="o99")), ("fills[0].date", lambda made: made["fills"][0].update(date=made["base_date"])),
    ("fills[0].price", lambda made: made["fills"][0].update(price=None)), ("spent", lambda made: made.pop("spent"))])
def test_a_wrong_record_is_named(path, change):
    made = copy.deepcopy(record("top_mixed"))
    change(made)
    with pytest.raises(RecordError) as caught:
        validate_portfolio(made)
    assert caught.value.path == path
