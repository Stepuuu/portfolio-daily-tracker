"""按规则对账: the shapes that the parts of ``core.rule_check`` hand to each other. Numbers, days and codes only, no texts for the reader.

Amounts are in the stock's own currency, days are ``YYYY-MM-DD`` of its exchange, shares are counted as they were on the day named beside
them. ``None`` is unknown, never 0. The definitions are those of the design, section 3.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Mapping, Optional, Tuple

#: What a row says. The first three are departures from the rule, the others are not.
STATUSES = ("early", "late", "missed", "on_time", "brief", "due")
DEPARTURES = ("early", "late", "missed")
#: What a purchase was for the rule. "none": the rule has no entry condition.
VERDICTS = ("asked", "late", "not_asked", "back", "unknown", "none")


@dataclass(frozen=True)
class Step:
    """One version of a standing rule while it is in force."""
    first: str                           # its first session in this market
    rule: Mapping


@dataclass(frozen=True)
class Stretch:
    """The versions of a standing rule from its beginning, oldest first."""
    steps: Tuple[Step, ...]
    until: Optional[str] = None          # the last session it counts for; None: it goes on


@dataclass(frozen=True)
class Buy:
    """A booked purchase, or the shares that were there when the records begin (``price`` None)."""
    id: str                              # the ledger's event id; "snapshot:<account>:<day>:<n>"; "beginning:<account>"
    account: str
    day: str                             # of a beginning: the last session up to the day the records begin
    quantity: Decimal
    price: Optional[Decimal]
    fee: Optional[Decimal]               # None: not recorded
    estimated: bool = False
    taken: bool = False                  # held when the standing rule began: price None, judged from the close of ``day``
    bought: Optional[str] = None         # taken: the day of the real purchase, for the dividend tax


@dataclass(frozen=True)
class Sale:
    id: str
    account: str
    day: str
    quantity: Decimal
    price: Decimal
    fee: Optional[Decimal]
    estimated: bool = False


@dataclass(frozen=True)
class Problem:
    """Why something is not judged: a code of the design, section 3.9, and what its text needs."""
    code: str
    values: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Paper:
    """One stock over all accounts, as it was booked."""
    key: str
    ticker: str
    name: str
    currency: str
    market: str                          # a_share, hk, us: for the broker and the referee, so that invented codes work too
    buys: Tuple[Buy, ...]                # in the order of the ledger
    sales: Tuple[Sale, ...]
    splits: Tuple[Tuple[str, Decimal], ...]      # (day, one share became so many)
    problem: Optional[Problem] = None    # "records", "moved"


@dataclass(frozen=True)
class Asked:
    """The first sale a rule asks for of one purchase."""
    decided: str
    day: Optional[str]                   # None: decided, and still to be carried out at the next open
    price: Optional[Decimal]
    reason: str                          # signal, stop, target, trailing, max_hold
    close: Decimal                       # of ``decided``
    conditions: Tuple[int, ...] = ()     # signal: places in spec.conditions(rule) that were true at ``decided``
    seen: Tuple[Tuple[str, Decimal], ...] = ()   # signal: the indicators the exits read, as they stood at ``decided``
    anchor: Optional[Decimal] = None     # stop, target, trailing: the price it counts from (purchase, taking over, highest price), in prices of ``decided``
    closes: Tuple[Tuple[str, Decimal, bool], ...] = ()     # open rows of a standing rule: (day, close in prices of the last bar, still asked for)


@dataclass(frozen=True)
class Side:
    """net = gross - fee + dividends - tax, each part rounded to the cent."""
    day: Optional[str]                   # of its sale; None: this side goes on holding, or is valued at the last close
    shares: Decimal
    price: Decimal
    gross: Decimal
    fee: Optional[Decimal]               # None: left out on both sides
    dividends: Decimal
    tax: Optional[Decimal]               # None: left out on both sides (a beginning)
    net: Decimal


@dataclass(frozen=True)
class Again:
    """The purchase by which the side that was out came back."""
    by: str                              # own, rule
    event_id: Optional[str]
    day: str
    price: Decimal
    fee: Optional[Decimal]               # inside the fee of that side


@dataclass(frozen=True)
class SaleRow:
    """A stretch in which one of the two held shares of this purchase and the other did not."""
    buy: Buy
    number: int                          # 1, 2, ... of the rows of this purchase
    status: str
    counted: bool                        # False: the purchase was not asked for; no money here, it is in its BuyRow
    day: str                             # early: his sale; else the rule's day, or its decision while the day is still to come
    sessions: Optional[int]              # his day, the day of ``again`` or the last bar, less the rule's day
    asked: Optional[Asked]               # None: the row ended before the rule asked
    sale_id: Optional[str]
    rule: Optional[Side]
    actual: Optional[Side]
    again: Optional[Again]
    difference: Optional[Decimal]
    own: Optional[Tuple[str, Decimal]] = None      # day and price of the rule's own last purchase, from which its levels count; None: his
    splits: Tuple[Tuple[str, Decimal], ...] = ()   # (day, what one share became) after the purchase, up to the end of the row
    step: int = 0                        # which version of a standing rule decided
    held_on: Optional[Decimal] = None    # on_time: money of the same shares held on for 20 sessions; None: still open
    held_until: Optional[str] = None


@dataclass(frozen=True)
class Part:
    """What became of shares the rule had not asked for."""
    kind: str                            # sold, rule (the rule bought them too: net = gross + fee + dividends), held
    event_id: Optional[str]
    day: str
    side: Side
    asked: Optional[Asked] = None        # the exit the rule asked for, also after he sold these shares
    held_on: Optional[Decimal] = None    # sold in time: as in SaleRow
    held_until: Optional[str] = None


@dataclass(frozen=True)
class RuleBuy:
    """The rule's own purchase, which he followed late."""
    signal: str
    conditions: Tuple[int, ...]
    day: str
    price: Decimal
    fee: Optional[Decimal]
    dividends: Decimal                   # until his own day
    cost: Decimal                        # shares x price + fee - dividends
    quantity: Optional[Decimal] = None   # the shares as they were counted on ``day``; None: not worked out


@dataclass(frozen=True)
class BuyRow:
    """A purchase that departs from the rule."""
    buy: Buy
    why: str                             # late, no_signal, adding, cooldown, sold_since (at the signal it held some, on his day none)
    shares: Decimal                      # without those that replaced shares sold before
    fee: Optional[Decimal]
    cost: Decimal
    last_signal: Optional[str]           # no_signal, sold_since: the last day on which the entry condition was true
    sessions: Optional[int]              # late: after the rule; no_signal, sold_since: after last_signal
    rule: Optional[RuleBuy]              # late
    parts: Tuple[Part, ...]              # not late
    result: Decimal
    splits: Tuple[Tuple[str, Decimal], ...] = ()   # as in a SaleRow, from the earlier of the two purchases to the last part


@dataclass(frozen=True)
class NotBought:
    account: str
    signal: str
    conditions: Tuple[int, ...]
    day: str
    price: Decimal
    sold: Optional[str]
    sold_price: Optional[Decimal]
    change: Decimal                      # 0.0435 is 4.35 %; dividends inside, fees not


@dataclass(frozen=True)
class StockResult:
    """Everything about one stock, all accounts, the whole history. Period and account only choose from it."""
    paper: Paper
    problem: Optional[Problem]           # the whole stock is withheld: the rest is empty
    last_day: Optional[str] = None
    last_close: Optional[Decimal] = None
    rows: Tuple[SaleRow, ...] = ()
    bought: Tuple[BuyRow, ...] = ()
    not_bought: Tuple[NotBought, ...] = ()
    verdicts: Mapping[str, str] = field(default_factory=dict)      # purchase id -> VERDICTS
    holding: Tuple[str, ...] = ()        # purchases of which both still hold shares and the rule has not asked
    refused: Tuple[Tuple[Buy, Problem], ...] = ()                  # beginnings that cannot be judged
    later: Tuple[Tuple[str, object], ...] = ()                     # ("buy" | "sell", Buy | Sale) after the last bar
    without_fees: Tuple[str, ...] = ()   # accounts with a trade whose fee is not recorded
    checked: int = 0                     # accounts worked out by both ways
    standing: Mapping[str, object] = field(default_factory=dict)   # account -> what ``course.before_purchase`` needs; only course.py reads it
