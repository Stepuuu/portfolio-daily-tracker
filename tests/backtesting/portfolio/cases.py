"""The public test set of several stocks in one account: six invented stocks in three markets, and twelve runs that two programs agree on.

    RUNS[name], ANSWERS[name]     what was asked, and what came out: "all_fills" [date, code, shares (a sale below 0), price, fees, costs], "values" per
                                  day from "from" to "to", "decided" [evening, weights, target], "earned", "final" ...
    holdings(codes)               the stocks as Holding
    RATES.on(currency, day)       the exchange rates
    configs(run)                  a BrokerConfig per market
    record(name)                  the whole answer as a PortfolioRecord
    reference()                   the golden cases with real prices in the same format, from the folder PDT_REFERENCE; None without it. They are
                                  not in the repository

In public_cases.json there are a halt from the last day of a month on (688999), four days at the lower limit after a decision (605991), a stock
that lists later (605992), dividends, two splits. The prices are a random walk, the codes belong to nobody we know of. Its tables of fees
are for programs that have none of their own."""
import json
import os
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import pandas as pd

from backtesting.broker import BrokerConfig
from backtesting.contracts import CorporateAction, MarketData
from backtesting.portfolio.contracts import PLACES, PORTFOLIO_VERSION, Holding, PortfolioRecord

HERE = Path(__file__).resolve().parent
PUBLIC: Dict[str, Any] = json.loads((HERE / "public_cases.json").read_text("utf8"))
ANSWERS: Dict[str, Any] = json.loads((HERE / "public_answers.json").read_text("utf8"))
CODES = list(PUBLIC["stocks"])
MAINLAND = [code for code in CODES if PUBLIC["stocks"][code]["market"] == "CN"]
START, END, CAPITAL = "2023-06-30", "2024-06-27", 1_000_000.0
_OPEN = sorted(set().union(*PUBLIC["sessions"].values()))
#: The days of decision of every run that decides by the month: the last one on which any of the three markets was open, also for a list of
#: mainland stocks only. That is why ``equal_cn`` decides nothing in September 2023.
MONTH_ENDS = frozenset(day for day, after in zip(_OPEN, _OPEN[1:]) if day[:7] != after[:7] and day >= START)


def ticker_of(code: str, data: Mapping[str, Any] = PUBLIC) -> str:
    place = data["stocks"][code]["market"]
    return {"HK": "HKG:", "US": "NASDAQ:"}.get(place, "SHA:" if code[0] in "56" else "SHE:") + code


def reference() -> Optional[Dict[str, Any]]:
    folder = os.environ.get("PDT_REFERENCE")
    return _reference(folder) if folder else None


@lru_cache(maxsize=1)
def _reference(folder: str) -> Dict[str, Any]:
    return json.loads((Path(folder) / "cases.json").read_text("utf8"))


# ---- the stocks -------------------------------------------------------------------------------------------------------------------- #

def holdings(codes: Iterable[str] = CODES, data: Mapping[str, Any] = PUBLIC, *, gone: Mapping[str, Iterable[str]] = {}, first: Mapping[str, str] = {},
             bar_changes: Sequence[Mapping[str, Any]] = ()) -> List[Holding]:
    """``gone``: days of a halt by code; ``first``: a later first day; ``bar_changes``: as a case of cases.json has them."""
    return [_holding(code, data, set(gone.get(code, ())), first.get(code, ""), bar_changes) for code in codes]


def _holding(code, data, gone, first, bar_changes) -> Holding:
    rows = data["bars"][code]
    for change in bar_changes:
        if change["stock"] == code:
            other, out = {row[0]: row for row in change.get("bars", [])}, set(change.get("remove", []))
            rows = [other.get(row[0], row) for row in rows if row[0] not in out]
    rows, facts = [row for row in rows if row[0] not in gone and row[0] >= first], data["stocks"][code]
    frame = pd.DataFrame([[float(value) for value in row[1:]] for row in rows], columns=["open", "high", "low", "close", "volume"],
                         index=pd.DatetimeIndex([row[0] for row in rows]))
    actions = [CorporateAction(ex_date=row["ex"], cash=row["cash"], share_ratio=row["share_ratio"], reference_factor=row["reference_factor"],
                               pay_date=row["pay"]) for row in data["actions"].get(code, [])]
    market = MarketData.build(ticker_of(code, data), frame, actions, sessions=data["sessions"][facts["market"]])
    return Holding(ticker_of(code, data), facts.get("name") or code, PLACES[facts["market"]], facts["market"], market)


class Rates:
    """CNY for one unit of a currency on a day, as backtesting.portfolio.rates answers it."""

    def __init__(self, data: Mapping[str, Any] = PUBLIC) -> None:
        self.table = data["fx"]

    def on(self, currency: str, day: str) -> Decimal:
        return Decimal(1) if currency == "CNY" else Decimal(str(self.table[currency][day]))


RATES = Rates()


# ---- the runs ---------------------------------------------------------------------------------------------------------------------- #

@dataclass(frozen=True)
class Run:
    """``method``: {"kind": "fixed", "weights"} · {"kind": "band", "weights", "band"} · {"kind": "top", "count", "lookback", "skip_falling"} ·
    {"kind": "above", "days"} · {"kind": "given", "days": {evening: weights}} · {"kind": "hold", "weights"}: the hold line. fixed, top and above
    decide on START and on MONTH_ENDS. All weights by code."""
    codes: Tuple[str, ...]
    method: Dict[str, Any]
    capital: float = CAPITAL
    cost_times: float = 1.0                      # 0: the model ``none``
    exchange_cost: float = 0.002
    leave_small: float = 0.1
    dividend_tax: str = "rule"
    withheld: float = 0.0                        # of dividends in Hong Kong and New York
    retry: bool = True


_PLAIN = dict(cost_times=0.0, exchange_cost=0.0, leave_small=0.0, dividend_tax="none", retry=False)
_FOUR, _SIX = tuple(MAINLAND), tuple(CODES)
_EVEN4, _EVEN6 = ({code: 1 / len(codes) for code in codes} for codes in (_FOUR, _SIX))
_TYPED = {"519901": 0.4, "605991": 0.25, "605992": 0.15, "688999": 0.2}
_GIVEN = {"2023-06-30": {"605991": 0.6, "688999": 0.3}, "2023-10-30": {"605991": 0.5, "519901": 0.4}, "2024-01-30": {"688999": 0.3, "519901": 0.6},
          "2024-05-31": {"605991": 0.5, "ZZZA": 0.4}, "2024-06-04": {"605991": 0.9}}
RUNS: Dict[str, Run] = {
    "equal_cn": Run(_FOUR, {"kind": "fixed", "weights": _EVEN4}),
    "equal_mixed": Run(_SIX, {"kind": "fixed", "weights": _EVEN6}),
    "equal_mixed_plain": Run(_SIX, {"kind": "fixed", "weights": _EVEN6}, **_PLAIN),
    "band_cn": Run(_FOUR, {"kind": "band", "weights": _TYPED, "band": 0.03}, capital=200_000.0, leave_small=0.0),
    "band_mixed": Run(_SIX, {"kind": "band", "weights": _EVEN6, "band": 0.02}, capital=500_000.0, leave_small=0.0),
    "top_mixed": Run(_SIX, {"kind": "top", "count": 2, "lookback": 20, "skip_falling": True}),
    "top_all": Run(_SIX, {"kind": "top", "count": 3, "lookback": 40, "skip_falling": False}, withheld=0.1),
    "above_mixed": Run(_SIX, {"kind": "above", "days": 20}),
    "dated": Run(_SIX, {"kind": "given", "days": _GIVEN}),
    "dated_double": Run(_SIX, {"kind": "given", "days": _GIVEN}, cost_times=2.0, exchange_cost=0.005, leave_small=0.0),
    "hold_cn": Run(_FOUR, {"kind": "hold", "weights": _TYPED}),
    "hold_mixed": Run(_SIX, {"kind": "hold", "weights": _EVEN6})}


def by_ticker(weights: Mapping[str, float]) -> Dict[str, float]:
    return {ticker_of(code): weight for code, weight in weights.items()}


def configs(run: Run) -> Dict[str, BrokerConfig]:
    """The settings of every market: rights issues are not taken, a sale waits without an end."""
    model = dict(cost_model="size", cost_times=run.cost_times) if run.cost_times else dict(cost_model="none")
    return {place: BrokerConfig(slippage_pct=0.0, dividend_tax=run.dividend_tax, dividend_tax_rate=0.0 if place == "CN" else run.withheld,
                                rights="skip", sell_retry_bars=10 ** 6, **model) for place in PLACES}


# ---- an answer as a record --------------------------------------------------------------------------------------------------------- #

def _each_day(changes: Sequence[Sequence[Any]], dates: Sequence[str]) -> List[Any]:
    """[[day, value], ...], only the days on which it changed -> one value per date."""
    known, out = dict(changes), []
    for day in dates:
        out.append(known[day] if day in known else out[-1])
    return out


def _daily(stock: Holding, dates: Sequence[str], fills, events) -> Tuple[List[int], List[Optional[float]]]:
    """(shares held, mark) at every close. The mark is the last close; no event of this set lies in a halt, where it would lower it."""
    closes = dict(zip(stock.market.raw.index.strftime("%Y-%m-%d"), stock.market.raw["close"].tolist()))
    mark, shares, held, marks = next((close for day, close in reversed(closes.items()) if day <= dates[0]), None), 0, [], []
    for day in dates:
        shares = next((row["shares_after"] for row in reversed(events) if row["symbol"] == stock.ticker and row["date"] == day), shares)
        shares += sum(row["shares"] * (1 if row["side"] == "buy" else -1) for row in fills if row["ticker"] == stock.ticker and row["date"] == day)
        mark = closes.get(day, mark)
        held.append(shares)
        marks.append(mark)
    return held, marks


def record(name: str) -> PortfolioRecord:
    """The answer to RUNS[name], with everything a run gives back; a new one each time."""
    run, answer = RUNS[name], ANSWERS[name]
    stocks, tickers = holdings(run.codes), [ticker_of(code) for code in run.codes]
    open_days = set().union(*(stock.market.sessions.strftime("%Y-%m-%d") for stock in stocks))
    dates = sorted(day for day in open_days if answer["from"] <= day <= answer["to"])
    orders = [{"id": f"o{number}", "decided": decided, "ticker": ticker_of(code), "side": side, "shares": shares, "filled": filled, "status": status,
               "tries": [dict(zip(("date", "reason", "left", "lot", "share"), row)) for row in tries]}
              for number, (decided, code, side, shares, filled, status, tries) in enumerate(answer["orders"], 1)]
    fills = []
    for (day, code, shares, price, *_), (number, fees, spread, impact, tax, exchange) in zip(answer["all_fills"], answer["booked"]):
        order = orders[number - 1]
        fills.append({"date": day, "decided": order["decided"], "order": order["id"], "ticker": order["ticker"], "side": order["side"],
                      "shares": abs(shares), "price": float(price), "fees": dict(fees), "spread_cost": spread, "impact_cost": impact, "dividend_tax": tax,
                      "rate": float(RATES.on(PLACES[PUBLIC["stocks"][code]["market"]], day)), "exchange": exchange})
    actions = {(stock.ticker, action.ex_date): action for stock in stocks for action in stock.market.actions}
    events = []
    for day, ex_date, code, factor, before, after, dividend, fraction, withheld in answer["events"]:
        action = actions[ticker_of(code), ex_date]
        events.append({"date": day, "ex_date": ex_date, "symbol": ticker_of(code), "price_factor": factor, "shares_before": before, "shares_after": after,
                       "dividend": dividend, "fraction_cash": fraction, "due": action.due, "rights_offered": 0, "rights_taken": 0, "rights_paid": 0.0,
                       "value_lost": 0.0, "kinds": list(action.kinds), "cash_per_share": action.cash, "share_ratio": action.share_ratio, "note": action.note,
                       "withheld": withheld})
    values = [float(value) for value in answer["values"]]
    daily = [_daily(stock, dates, fills, events) for stock in stocks]
    return {
        "version": PORTFOLIO_VERSION, "engine_version": "3.1.0", "home": "CNY", "capital": run.capital, "tickers": tickers, "base_date": dates[0],
        "dates": dates, "cash": _each_day(answer["cash"], dates), "owed": _each_day(answer["owed"], dates), "value": values,
        "held": {ticker: held for ticker, (held, _) in zip(tickers, daily)}, "marks": {ticker: marks for ticker, (_, marks) in zip(tickers, daily)},
        "rates": {currency: [float(RATES.on(currency, day)) for day in dates] for currency in dict.fromkeys(stock.currency for stock in stocks) if currency != "CNY"},
        "decisions": [{"date": day, "value": values[dates.index(day)], "weights": by_ticker(weights), "target": by_ticker(target),
                       "left_alone": [ticker_of(code) for code in alone]}
                      for (day, weights, target), alone in zip(answer["decided"], answer["left_alone"])],
        "orders": orders, "fills": fills, "events": events, "earned": {ticker_of(code): float(answer["earned"][code]) for code in run.codes},
        "exchange": {ticker_of(code): answer["exchanged"][code] for code in run.codes}, "spent": answer.get("spent"), "notes": []}
