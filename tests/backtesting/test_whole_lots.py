"""An order is a whole number of lots, whoever writes the strategy: position(bars) reduces and adds in lots that the exchange takes, and nothing the
help panel or a template shows sends an order that is refused (DECISIONS 56)."""
import re
from pathlib import Path

import pytest

from backtesting.analyzer import referee
from backtesting.contracts import CorporateAction, InstrumentFacts
from backtesting.strategies import templates
from tests.backtesting.strategy_runs import fills, market, prices, run
from tests.backtesting.test_spec_code import compiled

HEAD = "from backtesting.write import *\n\n\n"
#: ticker -> (first price, what the exchange says about it). A lot in Hong Kong is what the company chose; on the STAR board it is 200 shares, then one by one.
PLACES = {"SHA:600000": (10.0, None), "HKG:00941": (20.0, InstrumentFacts(lot=500, lot_source="exchange")), "US:KO": (60.0, None), "SHA:688981": (30.0, None)}
REFERENCE = Path(__file__).parents[2] / "dashboard/frontend/src/components/backtest/write/reference.ts"


def bars_of(ticker, seed=5, days=420):
    """A stock with a dividend and new shares, which leave a holding that is no whole number of lots."""
    price, facts = PLACES[ticker]
    bars = prices(days, seed, base=price, sigma=0.022)
    dates = [day.strftime("%Y-%m-%d") for day in bars.index]
    bars.iloc[250:, :4] = (bars.iloc[250:, :4] / 1.3).round(2)
    actions = [CorporateAction(dates[140], cash=round(price * 0.02, 2)), CorporateAction(dates[250], share_ratio=0.3, kinds=("bonus",))]
    return market(bars, actions, ticker=ticker, **({"facts": facts} if facts else {})), dates


def made(source, ticker, capital=100_000, **more):
    data, dates = bars_of(ticker)
    record, _ = run(compiled(source), data, start=dates[70], capital=capital, rules="auto", **more)
    return record, data


def refused(record):
    return [(row["signal_date"], row["direction"], row["quantity"], row["reason"]) for row in record["unfilled"] if row["outcome"] in ("rejected", "not_submitted")] + \
        [(row["decided_on"], row["side"], row["quantity"], row["reason"]) for row in record["orders"] if row["status"] == "rejected"]


# ------------------------------------------------------------------ #
#  From 1.0 to 0.5
# ------------------------------------------------------------------ #

HALF = HEAD + "def position(bars):\n    out = pd.Series(1.0, index=bars.dates)\n    out[bars.dates >= '{day}'] = 0.5\n    return out\n"


@pytest.mark.parametrize("ticker, step", [("SHA:600000", 100), ("HKG:00941", 500), ("US:KO", 1), ("SHA:688981", 1)])
def test_half_of_a_position_is_sold_in_whole_lots(ticker, step):
    data, dates = bars_of(ticker)
    record, _ = run(compiled("import pandas as pd\n" + HALF.format(day=dates[100])), data, start=dates[70], rules="auto")
    [bought, sold] = fills(record)[:2]
    row = next(row for row in record["equity"] if row["date"] == dates[100])
    price = float(data.raw["close"].iloc[100])
    wished = int(row["total"] * 0.5 / price)
    assert sold[1] == "sell" and sold[2] % step == 0 and bought[2] - wished - step < sold[2] <= bought[2] - wished
    assert refused(record) == [] and referee.check(record, data).problems == []


def test_an_odd_holding_is_reduced_too():
    """After three new shares for ten there are 1.3 times as many: the odd rest goes whole, with lots or by itself."""
    data, dates = bars_of("SHA:600000")
    record, _ = run(compiled("import pandas as pd\n" + HALF.format(day=dates[300])), data, start=dates[70], capital=99_000, rules="auto")
    held = next(row for row in record["equity"] if row["date"] == dates[300])["shares"]["SHA:600000"]
    sold = fills(record)[1]
    assert held % 100 and sold[2] % 100 in (0, held % 100) and 0.45 < 1 - sold[2] / held < 0.56 and refused(record) == []


@pytest.mark.parametrize("ticker, least", [("SHA:600000", 100), ("HKG:00941", 500)])
def test_less_than_one_lot_away_is_no_order(ticker, least):
    """An account of three lots: a tenth more or less of it is not one of them, and nobody is told that an order was not possible."""
    source = HEAD + "def position(bars):\n    return 0.5 + 0.1 * (bars.close > sma(bars.close, 5))\n"
    record, data = made(source, ticker, capital=PLACES[ticker][0] * least * 3)
    assert len([row for row in record["orders"] if row["side"] == "sell"]) <= 3 and refused(record) == []
    assert referee.check(record, data).problems == []


# ------------------------------------------------------------------ #
#  What the program itself shows
# ------------------------------------------------------------------ #

def rows(name):
    """(group, what is shown, example, whether it is whole lines) of one list of the help panel."""
    text = REFERENCE.read_text(encoding="utf-8")
    block = text.split(f"const {name}: Row[] = [\n", 1)[1].split("\n]\n", 1)[0]
    out = []
    for row in re.split(r"\n(?=  \[')", block):
        texts = [item.encode().decode("unicode_escape").encode("latin-1").decode() if "\\" in item and item.isascii() else item.replace("\\n", "\n")
                 for item in re.findall(r"'((?:[^'\\]|\\.)*)'", row)]
        out.append((texts[0], texts[3], texts[-1], row.rstrip().rstrip(",").endswith("true]")))
    return out


def indented(text, by):
    return "\n".join(" " * by + line if line else line for line in text.rstrip().split("\n"))


def function_sources():
    for group, shown, example, lines in rows("FUNCTION"):
        if lines:
            yield shown, HEAD + example
        elif group in ("recipes", "signals"):
            yield shown, f"{HEAD}def position(bars):\n    return {example}\n"


def class_sources():
    """The example of the class form where it belongs: a purchase when nothing is held, everything else every fifth day of a holding."""
    head = HEAD + "class A(Strategy):\n    def init(self):\n        self.ma = self.I.sma(20)\n\n    def next(self):\n"
    for group, shown, example, lines in rows("CLASS"):
        if group not in ("orders", "recipes") or "quantity=" in example:
            continue                                     # a number of shares he writes himself stays as it is
        if "self.buy(" in example and "add=True" not in example:
            yield shown, f"{head}        if not self.position:\n{indented(example, 12)}\n        elif self.position.days >= 15:\n            self.close()\n"
        elif "add=True" in example and not lines:        # once: afterwards the money is spent
            yield shown, f"{head}        if not self.position:\n            self.buy(weight=0.6)\n        elif self.position.days == 4:\n{indented(example, 12)}\n"
        elif "if not self.position" in example or "return" in example:
            yield shown, f"{head}{indented(example, 8)}\n        if self.position.days >= 40:\n            self.close()\n        elif not self.position:\n            self.buy(weight=0.3)\n"
        else:
            yield shown, f"{head}        if not self.position:\n            self.buy(weight=0.6)\n        elif self.position.days % 5 == 4:\n{indented(example, 12)}\n"


SHOWN = [*function_sources(), *class_sources(), *((item["name"], item["code"]) for item in templates.listed())]


def test_the_lists_are_read():
    names = [name for name, _ in SHOWN]
    assert "0.5 * (…)" in names and "分两档仓位" in str(names) and "self.sell(0.5)" in names and "定投" in names and len(SHOWN) >= 35, names


@pytest.mark.parametrize("ticker", PLACES)
@pytest.mark.parametrize("at", range(len(SHOWN)), ids=[re.sub(r"[^\w.=]+", "_", name) for name, _ in SHOWN])
def test_nothing_that_the_program_shows_sends_a_refused_order(at, ticker):
    record, data = made(SHOWN[at][1], ticker)
    # 定投 puts 5,000 aside every month and buys as soon as that pays for a lot: until then the page says how much is missing.
    said = [row for row in refused(record) if not (SHOWN[at][0] == "定投" and row[3] == "lot_unaffordable")]
    assert said == [] and record["orders"], SHOWN[at]
    assert referee.check(record, data).problems == []
    if SHOWN[at][0] == "分两档仓位":
        assert sum(row["side"] == "sell" and row["quantity"] is not None for row in record["orders"]) > 10


@pytest.mark.parametrize("mode", ["qfq", "hfq", "none"])
def test_two_steps_on_adjusted_prices(mode):
    source = next(source for name, source in SHOWN if name == "分两档仓位")
    record, data = made(source, "SHA:600000", mode="" if mode == "none" else mode)
    assert refused(record) == [] and len(record["fills"]) > 10 and referee.check(record, data).problems == []


# ------------------------------------------------------------------ #
#  Every reason has words
# ------------------------------------------------------------------ #

def test_every_reason_for_an_unfilled_order_has_words():
    """What the broker writes as the reason of an order that did not fill, read from its source; the list of the page shows no code word."""
    from backtesting.broker import simulated
    from backtesting.run_result import UNFILLED_REASON_ZH
    source = Path(simulated.__file__).read_text(encoding="utf-8")
    used = {name for name in referee._REASONS if f'"{name}"' in source} | {"odd_lot", "end_of_data"}
    assert len(used) > 12 and used <= set(UNFILLED_REASON_ZH)
    assert all(re.search("[\u4e00-\u9fff]", str(text)) for text in UNFILLED_REASON_ZH.values())
