"""What the parts of a run with several stocks hand to each other: the stocks, an evening, the record of a run.

    Holding, Schedule        what is tested, and when it decides
    Evening, Decide          what a method knows on an evening, and what it answers
    PortfolioRecord          everything one run gives back, as plain JSON; ``validate_portfolio`` checks it

Words: home money = the currency of the account (``home``). Session = a day on which a market was open. Evening = the close of a
day, when decisions are made. A rate = home money for one unit of a currency. ``ticker`` is the canonical one everywhere, also as a key.

It imports the standard library, numpy and backtesting.contracts only, so that the second program can use it."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Callable, Dict, FrozenSet, List, Mapping, Optional, TypedDict

import numpy as np

from backtesting.contracts import MarketData, RecordError, _not_ascending, _require

PORTFOLIO_VERSION = 1
#: Markets, as ``Holding.place`` and the settings per market name them, and the currency of each.
PLACES = {"CN": "CNY", "HK": "HKD", "US": "USD"}
EVERY = ("day", "week", "month", "quarter", "once")

#: Why an order did not fill in full on a day (DESIGN 2.8). cash_waiting: short of money, and a sale of the same decision still waits, so it
#: is tried again. cash: short of money, and it was the last try. volume: the part of the day's turnover that may be traded was used up.
REASONS = ("limit_down", "limit_up", "suspended", "cash_waiting", "cash", "lot_too_dear", "volume", "not_listed", "fees_unpaid")
#: What became of an order in the end.
#:   filled       in full
#:   partial      some of it; the rest lapsed, or the next decision took its place
#:   expired      nothing of it: a purchase that a halt, a limit, the volume or the cash stopped
#:   cancelled    nothing of it: the next decision took its place
#:   open_at_end  it still waited when the data ended, whatever was filled before
#:   not_sent     there never was an order: a weight above 0 that pays no lot (lot_too_dear), or of a stock without any price yet (not_listed)
STATUSES = ("filled", "partial", "expired", "cancelled", "open_at_end", "not_sent")


@dataclass(frozen=True)
class Holding:
    """A stock of the list, in the order of the list."""
    ticker: str
    name: str
    currency: str                                # CNY HKD USD
    place: str                                   # CN HK US
    market: MarketData


@dataclass(frozen=True)
class Schedule:
    every: str = "month"                         # of EVERY; "day" only together with a band
    band: float = 0.0                            # 0.05: decide when a stock is more than 5 points away from its weight; 0: no band


@dataclass(frozen=True)
class Evening:
    """What a method may know at the close of ``day``. Everything keyed by ticker; ``value`` and ``worth`` in home money."""
    day: str
    value: Decimal
    first: bool                                  # the base day
    since: int                                   # days of the account since the last decision, 1 on the evening after it
    worth: Mapping[str, Decimal]                 # of every stock of the list, 0 when none is held
    held: Mapping[str, int]                      # the same in shares
    fresh: FrozenSet[str]                        # stocks with a bar today
    halted: FrozenSet[str]                       # the last session of their market up to today has no bar of them
    whole: Callable[[str, float], int]           # whole(ticker, weight): the target in valid shares that a weight is worth this evening; 0
    #                                              without a price
    signal: Callable[[str], np.ndarray]          # signal(ticker): close x growth factor, one per session of its market since its first bar,
    #                                              up to today; in a halt the last one stands. Empty before the first bar


#: The weights a method wants, a fraction of the account by ticker (a stock that is not named: 0), or None: leave everything as it is.
Decide = Callable[[Evening], Optional[Mapping[str, float]]]


class PortfolioFill(TypedDict):
    """A fill at the open of ``date``. price, fees, both costs and the tax in the currency of the stock; exchange in home money."""
    date: str
    decided: str                                 # the evening of its decision; hold line: the base day
    order: str                                   # PortfolioOrder.id
    ticker: str
    side: str                                    # buy sell
    shares: int
    price: float                                 # the open; a run with the model ``fixed``: with its slippage
    fees: Dict[str, float]                       # by name as in contracts.FillRow, each in cents, without the two costs
    spread_cost: float                           # trade_costs.amounts; 0 with the models ``fixed`` and ``none``
    impact_cost: float
    dividend_tax: float                          # taken with a sale
    rate: float                                  # of the day; 1 when the stock has the currency of the account
    exchange: float                              # the exchange cost


class PortfolioOrder(TypedDict):
    """One purchase or sale that a decision wanted. A purchase that is tried again for the rest stays the same order. In the order they
    were sent, those that never were (``not_sent``) after the others of their decision. The hold line has one per stock."""
    id: str
    decided: str
    ticker: str
    side: str
    shares: int                                  # wanted, in the shares of ``decided``. not_sent: one lot (lot_too_dear), 0 (not_listed)
    filled: int                                  # the sum of its fills
    status: str                                  # of STATUSES
    tries: List[Dict[str, Any]]                  # every open at which it did not fill in full: {date, reason, left}. reason: of REASONS; left:
    #                                              shares still missing. not_sent: one, on the evening itself; lot_too_dear also has lot and share,
    #                                              what one lot costs and what the stock got, in home money. The hold line: the first day of each reason


class PortfolioDecision(TypedDict):
    date: str
    value: float                                 # of the account that evening
    weights: Dict[str, float]                    # what the method answered
    target: Dict[str, int]                       # shares, of every stock that has a price
    left_alone: List[str]                        # held stocks off by less than ``leave_small`` of their target


class PortfolioRecord(TypedDict):
    """Plain JSON; money to the cent, prices as traded. ``dates`` begins with the base day; every list of numbers has one per date, at the close.

        value = cash + owed + the sum over the stocks of (held x mark x rate, to the cent)
        the sum of ``earned`` = value[-1] - capital"""
    version: int                                 # PORTFOLIO_VERSION
    engine_version: str
    home: str
    capital: float
    tickers: List[str]                           # the order of the list
    base_date: str
    dates: List[str]                             # dates[0] is the base day
    cash: List[float]
    owed: List[float]                            # dividends with an ex-date behind them that are not paid yet, at the rate of the day
    value: List[float]
    held: Dict[str, List[int]]                   # by ticker, as everything here but ``rates``
    marks: Dict[str, List[Optional[float]]]      # the last close, lowered by later events; None before the first price. In the stock's currency
    rates: Dict[str, List[float]]                # by currency, those of the list that are not the home currency
    decisions: List[PortfolioDecision]           # the first one on the base day; the hold line has none
    orders: List[PortfolioOrder]
    fills: List[PortfolioFill]                   # in the order they were booked
    events: List[Dict[str, Any]]                 # contracts.EventRow with the ticker as ``symbol``, and ``withheld``: the tax kept back from the
    #                                              dividend, in the stock's currency
    earned: Dict[str, float]                     # home money that each stock made or lost: price, dividends, fees, costs, taxes, rates, exchange
    exchange: Dict[str, float]                   # the exchange cost in it, of fills and of dividends
    spent: Optional[float]                       # hold line only (DESIGN 3): of the parts whose stock had a bar by the 20th day after the base
    #                                              day, the share that was spent by then; None for a method
    notes: List[Dict[str, Any]]                  # sentences for people: {id, text}, with ``ticker`` when it is about one stock


def validate_portfolio(record: Any) -> None:
    """RecordError naming the first field that is missing, unknown, of a wrong type or out of place; None when all is well. The arithmetic
    is not checked: the second program does that."""
    _require(record, PortfolioRecord, "")
    wrong = next(_out_of_place(record), None)
    if wrong:
        raise RecordError(*wrong)


def _out_of_place(record: PortfolioRecord):
    dates, tickers = record["dates"], record["tickers"]
    yield from _not_ascending(dates, "dates", strictly=True)
    if record["version"] != PORTFOLIO_VERSION:
        yield "version", f"expected {PORTFOLIO_VERSION}, got {record['version']}"
    if dates[:1] != [record["base_date"]]:
        yield "dates[0]", "is not the base day"
    for name in ("cash", "owed", "value"):
        if len(record[name]) != len(dates):
            yield name, f"{len(record[name])} numbers for {len(dates)} days"
    for name in ("held", "marks", "earned", "exchange"):
        if list(record[name]) != tickers:
            yield name, "has other stocks than ``tickers``, or another order"
    for name in ("held", "marks", "rates"):
        for key, values in record[name].items():
            if len(values) != len(dates):
                yield f"{name}.{key}", f"{len(values)} numbers for {len(dates)} days"
    if record["home"] in record["rates"]:
        yield "rates", "the home currency has no rate"
    known, days, evenings = {}, set(dates), [row["date"] for row in record["decisions"]]
    yield from _not_ascending(evenings, "decisions", strictly=True, field_name=".date")
    for at, order in enumerate(record["orders"]):
        place = f"orders[{at}]"
        if order["id"] in known:
            yield f"{place}.id", f"{order['id']!r} is used twice"
        known[order["id"]] = order
        if order["ticker"] not in tickers:
            yield f"{place}.ticker", f"{order['ticker']} is not in the list"
        if order["side"] not in ("buy", "sell"):
            yield f"{place}.side", "is buy or sell"
        if order["status"] not in STATUSES:
            yield f"{place}.status", f"{order['status']!r} is none of {', '.join(STATUSES)}"
        if order["decided"] not in (evenings or [record["base_date"]]):
            yield f"{place}.decided", f"nothing was decided on {order['decided']}"
        for number, tried in enumerate(order["tries"]):
            if tried.get("reason") not in REASONS or tried.get("date") not in days or type(tried.get("left")) is not int:
                yield f"{place}.tries[{number}]", "has a date of the run, a reason of REASONS and the shares left"
    yield from _not_ascending([row["date"] for row in record["fills"]], "fills", field_name=".date")
    filled = dict.fromkeys(known, 0)
    for at, fill in enumerate(record["fills"]):
        order = known.get(fill["order"])
        if order is None:
            yield f"fills[{at}].order", f"{fill['order']!r} is no order of this run"
        elif any(fill[name] != order[name] for name in ("ticker", "side", "decided")):
            yield f"fills[{at}].order", f"{fill['order']} is an order of another stock, side or evening"
        elif fill["date"] not in days or fill["date"] <= fill["decided"]:
            yield f"fills[{at}].date", "is a day of the run after the evening of the decision"
        elif fill["shares"] <= 0:
            yield f"fills[{at}].shares", "must be above 0"
        else:
            filled[fill["order"]] += fill["shares"]
    for at, order in enumerate(record["orders"]):
        if filled[order["id"]] != order["filled"]:
            yield f"orders[{at}].filled", f"says {order['filled']}, the fills {filled[order['id']]}"
