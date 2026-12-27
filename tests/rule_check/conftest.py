"""The invented bars, rules and trades of the worked examples (design, section 4), and one account to check them in."""
from decimal import Decimal

import pandas as pd

from backtesting.broker.fees import compute_fees
from backtesting.contracts import CorporateAction, MarketData
from backtesting.data.instruments import facts
from core import fees
from core.rule_check.judge import check_stock
from core.rule_check.model import Buy, Paper, Sale

ACCOUNT = "长期账户"
PROFILE = {"a_share": {"commission_rate": "0.00025", "commission_min": "5", "waive_minimum": False}, "hk": None, "us": None}
MARKETS = {"SHA": ("a_share", "CNY"), "SHE": ("a_share", "CNY"), "HKG": ("hk", "HKD"), "US": ("us", "USD"), "NASDAQ": ("us", "USD")}

# -- bars: day, open, high, low, close ---------------------------------------------------------------------------------------
A = [("2026-03-02", 10, 10.2, 9.9, 10), ("2026-03-03", 10.1, 10.3, 10, 10.2), ("2026-03-04", 10.2, 10.4, 10.1, 10.3),
     ("2026-03-05", 10.2, 10.2, 9.7, 9.8), ("2026-03-06", 9.8, 9.9, 9.3, 9.4), ("2026-03-09", 9.35, 9.6, 9.2, 9.5),
     ("2026-03-10", 9.5, 9.6, 9.0, 9.1), ("2026-03-11", 9.1, 9.2, 8.8, 8.9), ("2026-03-12", 8.9, 9.1, 8.8, 9.0), ("2026-03-13", 9.0, 9.2, 8.9, 9.1)]
FEBRUARY = ["2026-02-23", "2026-02-24", "2026-02-25", "2026-02-26", "2026-02-27"]
BEFORE_A = [(day, 9.9, 10, 9.8, 9.9) for day in FEBRUARY] + A
A_PLUS = BEFORE_A + [
    ("2026-03-16", 9.3, 9.9, 9.2, 9.8), ("2026-03-17", 9.9, 10.4, 9.8, 10.3), ("2026-03-18", 10.35, 10.6, 10.2, 10.5),
    ("2026-03-19", 10.5, 10.7, 10.4, 10.6), ("2026-03-20", 10.6, 10.9, 10.5, 10.8), ("2026-03-23", 10.8, 11, 10.7, 10.9)]
A_LONG = A_PLUS + [("2026-03-24", 10.9, 11.2, 10.8, 11.1), ("2026-03-25", 11.1, 11.4, 11, 11.3)]
C = [("2026-04-01", 20, 20.4, 19.8, 20.2), ("2026-04-02", 20.2, 20.6, 20, 20.4), ("2026-04-03", 20.4, 20.9, 20.2, 20.5),
     ("2026-04-07", 20.6, 21.2, 20.4, 21), ("2026-04-08", 10.1, 10.4, 9.9, 10.3), ("2026-04-09", 10.3, 10.5, 10.1, 10.2),
     ("2026-04-10", 10.2, 10.6, 10.1, 10.5), ("2026-04-13", 10.5, 10.7, 10.4, 10.6), ("2026-04-14", 10.6, 10.9, 10.5, 10.8),
     ("2026-04-15", 10.8, 11, 10.6, 10.7), ("2026-04-16", 10.7, 10.9, 10.6, 10.8)]
ONE_FOR_ONE = [CorporateAction("2026-04-08", cash=1.0, share_ratio=1.0, record_date="2026-04-07")]
Y = [("2026-04-01", 20, 20.4, 19.8, 20.2), ("2026-04-02", 20.2, 20.6, 20, 20.4), ("2026-04-03", 19.4, 19.6, 19.2, 19.5),
     ("2026-04-07", 19.5, 19.7, 19.3, 19.4), ("2026-04-08", 19.4, 19.6, 19.2, 19.4), ("2026-04-09", 19.4, 19.5, 19.2, 19.3),
     ("2026-04-10", 19.3, 19.4, 19.1, 19.3)]
ONE_IN_CASH = [CorporateAction("2026-04-03", cash=1.0, record_date="2026-04-02")]
HONG_KONG = [("2026-03-02", 300, 304, 298, 302), ("2026-03-03", 302, 303, 290, 292), ("2026-03-04", 291, 292, 268, 275), ("2026-03-05", 275, 282, 274, 280)]
UPWARDS = [("2026-03-02", 10, 10.2, 9.9, 10.1), ("2026-03-03", 10.1, 10.6, 10.1, 10.4), ("2026-03-04", 10.4, 10.6, 10.1, 10.3),
           ("2026-03-05", 10.4, 11, 10.3, 10.9), ("2026-03-06", 11, 11.6, 10.9, 11.5)]
TWO_STOPS = [("2026-03-02", 8, 8.2, 7.9, 8.1), ("2026-03-03", 8.1, 8.8, 8.1, 8.7), ("2026-03-04", 8.8, 9.5, 8.8, 9.4),
             ("2026-03-05", 9.6, 10.1, 9.5, 10), ("2026-03-06", 10, 10.1, 9.6, 9.7), ("2026-03-09", 9.5, 9.6, 8.9, 9.1),
             ("2026-03-10", 9.1, 9.4, 9, 9.3), ("2026-03-11", 9.3, 9.6, 9.2, 9.5), ("2026-03-12", 9.5, 9.8, 9.4, 9.7), ("2026-03-13", 9.7, 9.9, 9.6, 9.8)]
VALLEY = [(day, 9.8, 9.9, 9.7, 9.8) for day in FEBRUARY] + [
    ("2026-03-02", 9.8, 9.9, 9.7, 9.8), ("2026-03-03", 9.8, 10, 9.8, 9.9), ("2026-03-04", 9.9, 10.1, 9.9, 10), ("2026-03-05", 10, 10.2, 9.9, 10.1),
    ("2026-03-06", 10, 10, 9.4, 9.5), ("2026-03-09", 9.35, 9.4, 9, 9.1), ("2026-03-10", 9, 9.1, 8.7, 8.8), ("2026-03-11", 8.8, 8.9, 8.5, 8.6),
    ("2026-03-12", 8.7, 9, 8.6, 8.9), ("2026-03-13", 8.95, 9.5, 8.9, 9.4), ("2026-03-16", 9.5, 10.2, 9.4, 10.1), ("2026-03-17", 10.2, 10.9, 10.1, 10.8),
    ("2026-03-18", 10.9, 11.6, 10.8, 11.5), ("2026-03-19", 11.5, 12.1, 11.4, 12)]
VALLEY_AND_BACK = VALLEY + [("2026-03-20", 11.9, 12, 10.5, 10.6), ("2026-03-23", 10.5, 10.7, 10.2, 10.3), ("2026-03-24", 10.3, 10.5, 10.1, 10.2)]
LIMIT_DOWN = [("2026-03-04", 10.2, 10.4, 10.1, 10.3), ("2026-03-05", 10.2, 10.2, 9.7, 9.8), ("2026-03-06", 8.82, 8.82, 8.82, 8.82),
              ("2026-03-09", 7.94, 7.94, 7.94, 7.94), ("2026-03-10", 7.6, 7.9, 7.4, 7.8)]


def market_of(rows, actions=(), ticker="SHA:600000", sessions=None, **more):
    table = pd.DataFrame([row[1:5] for row in rows], index=pd.DatetimeIndex([row[0] for row in rows]), columns=["open", "high", "low", "close"], dtype=float)
    table["volume"] = 1e6
    given = {"sessions": pd.DatetimeIndex(sessions)} if sessions else {}
    return MarketData.build(ticker, table, list(actions), facts=facts(ticker), **given, **more)


# -- rules -------------------------------------------------------------------------------------------------------------------

CLOSE = {"indicator": "close"}


def compare(left, op, right):
    return {"rule": "compare", "left": left, "op": op, "right": right}


def sma(period):
    return {"indicator": "sma", "period": period}


def rule(entry=None, *exits, **levels):
    return {"version": 2, "entry": entry or {"rule": "always"}, "exits": list(exits), **levels}


BELOW = compare(CLOSE, "<", 9.5)
ABOVE = compare(CLOSE, ">", 10.1)
R1 = rule(None, BELOW)
R2 = rule(ABOVE, BELOW)
OVER_THE_AVERAGE = rule(compare(CLOSE, ">", sma(3)), compare(CLOSE, "<=", sma(3)))


# -- trades ------------------------------------------------------------------------------------------------------------------

def usual_fee(side, quantity, price, day, ticker="SHA:600000"):
    """What the account's rates give, and where they say nothing the dated table."""
    quantity, price = Decimal(str(quantity)), Decimal(str(price))
    own = fees.estimate(PROFILE, ticker, side, quantity, price, day).total
    return own if own is not None else Decimal(repr(compute_fees(ticker, side, quantity, price, day).total))


def _trade(kind, side, name, day, quantity, price, fee, ticker, account):
    paid = usual_fee(side, quantity, price, day, ticker) if fee is None else None if fee == "unknown" else Decimal(fee)
    return kind(name, account, day, Decimal(str(quantity)), Decimal(str(price)), paid, fee == "unknown")


def bought(name, day, quantity, price, fee=None, ticker="SHA:600000", account=ACCOUNT):
    """``fee`` None: the usual one; "unknown": an estimated trade."""
    return _trade(Buy, "buy", name, day, quantity, price, fee, ticker, account)


def sold(name, day, quantity, price, fee=None, ticker="SHA:600000", account=ACCOUNT):
    return _trade(Sale, "sell", name, day, quantity, price, fee, ticker, account)


def beginning(day, quantity, account=ACCOUNT):
    return Buy(f"beginning:{account}", account, day, Decimal(quantity), None, None)


def paper_of(trades, ticker="SHA:600000", splits=(), **more):
    word, currency = MARKETS[ticker.partition(":")[0]]
    return Paper(ticker, ticker, "示例股份", currency, word, tuple(trade for trade in trades if isinstance(trade, Buy)),
                 tuple(trade for trade in trades if isinstance(trade, Sale)), tuple((day, Decimal(str(ratio))) for day, ratio in splits), **more)


def checked(market, spec, trades, splits=(), profiles=None, **more):
    """The answer about these trades; both ways have to agree on them."""
    result = check_stock(market, spec, paper_of(trades, market.ticker, splits), {ACCOUNT: PROFILE} if profiles is None else profiles, **more)
    assert result.problem is None, result.problem
    assert result.checked or result.refused or result.later
    return result


def departed(result):
    return sum((row.difference for row in result.rows if row.counted and row.status in ("early", "late", "missed")), Decimal(0)) + purchases(result)


def purchases(result):
    return sum((row.result for row in result.bought), Decimal(0))


def whole(result):
    return sum((row.difference for row in result.rows if row.counted), Decimal(0)) + purchases(result)


def shown(side):
    """A half as it is printed: gross, fee, dividends, tax, net."""
    return tuple(None if value is None else str(value) for value in (side.gross, side.fee, side.dividends, side.tax, side.net))


def statuses(result):
    return [row.status for row in result.rows]
