"""What a trade costs beside its fees in the model ``size``: half the spread, and the push of the order's own size. Daily bars.

    rate  = the larger of tick / price / 2 and FLOOR       half the spread: for most shares the spread is one tick
          + IMPACT * s * sqrt(order / V)                   s = usual daily move, V = usual turnover of a day
    money = shares * price * rate                          booked beside the fees; the fill price stays a price that traded

s = root mean square of the daily returns (close / the exchange's reference price - 1), V = median turnover in money, both over
the last WINDOW traded days BEFORE the day of the fill: nothing of the day of the fill is used (``UsualDays``). A stop pays the
same, no more; a limit order or a target pays nothing here: it is filled at its price or not at all.

A careful estimate, rather too high for orders up to about 3 million, above that it may be too low. Decimals throughout, so that
two implementations agree to the cent. It imports the standard library and contracts.py."""
from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_DOWN, ROUND_HALF_UP, Context, Decimal
from typing import Dict, Optional, Sequence, Tuple, Union

from backtesting.contracts import MarketData

Number = Union[int, float, str, Decimal]

#: fixed: the slippage of ``BrokerConfig.slippage_pct``, inside the fill price. size: this file. none: neither.
MODELS = ("fixed", "size", "none")

FLOOR = Decimal("0.0001")      # half a spread is never below 0.01 %: one tick of a share at 1,500 yuan says nothing
IMPACT = Decimal("1")          # times s * sqrt(order / V)
WINDOW = 20                    # traded days
ENOUGH = 5                     # with fewer days s and V are not known
OLDEST = 30                    # calendar days: nor are they when the newest of the days lies further back than that
UNKNOWN = Decimal("0.0010")    # the impact when they are not known: 0.10 %, the figure in zipline's base class for assets without history

_X = Context(prec=34)
_STEP, _CENT = Decimal("0.000001"), Decimal("0.01")


def number(value: Number) -> Decimal:
    """A float as it is printed: 7.1 is 7.1, not 7.0999999999999996."""
    return value if isinstance(value, Decimal) else Decimal(str(value))


@dataclass(frozen=True)
class Usual:
    """What is usual for a stock on the evening before the fill. ``move`` a fraction (0.021 = 2.1 %), ``turnover`` money a day."""
    move: Decimal
    turnover: Decimal
    days: int


@dataclass(frozen=True)
class Cost:
    spread: Decimal            # rates, fractions of the price, six decimals (0.000001 = 0.0001 %)
    impact: Decimal
    rate: Decimal              # what is charged: the sum, never beyond the day's price limit
    money: Decimal             # shares * price * rate in cents


def usual(closes: Sequence[Number], references: Sequence[Number], turnovers: Sequence[Number]) -> Optional[Usual]:
    """From traded days before the day of the fill, the last one last (more than WINDOW are cut; halted days are left out by the
    caller). ``references``: what the exchange compares each close with: the close before, on an ex-day the lowered price.
    None with fewer than ENOUGH days."""
    if not len(closes) == len(references) == len(turnovers):
        raise ValueError("one reference price and one turnover for each close")
    days = [(number(c), number(r), number(v)) for c, r, v in zip(closes, references, turnovers)][-WINDOW:]
    if any(c <= 0 or r <= 0 or v <= 0 for c, r, v in days):
        raise ValueError("prices and turnover of a traded day are above zero")
    if len(days) < ENOUGH:
        return None
    squares = sum((_X.power(_X.subtract(_X.divide(c, r), 1), 2) for c, r, _ in days), Decimal(0))
    move = _X.sqrt(_X.divide(squares, len(days))).quantize(_STEP, ROUND_HALF_UP)
    money = sorted(v for _, _, v in days)
    half = len(money) // 2
    return Usual(move, money[half] if len(money) % 2 else (money[half - 1] + money[half]) / 2, len(days))


class UsualDays:
    """``usual`` on the evening before any day, from the stored bars of one stock; it remembers its answers, so make one per stock.

    From traded prices in every price mode. The first stored bar has no close before it and is not one of the days. Turnover is
    ``amount`` when that is above 0, else close * volume; a day of which neither is known is left out."""

    def __init__(self, market: MarketData) -> None:
        raw = market.raw
        self._days = raw.index.strftime("%Y-%m-%d").tolist()
        self._bars = list(zip(raw["close"].tolist(), market.reference.tolist(), raw["amount"].tolist(), raw["volume"].tolist()))
        self._known: Dict[str, Optional[Usual]] = {}

    def on(self, day: str) -> Optional[Usual]:
        """What is usual for a fill on ``day`` (YYYY-MM-DD), from the days before it. None: not known, with fewer than ENOUGH days
        or when the newest of them lies more than OLDEST calendar days before ``day``."""
        if day not in self._known:
            self._known[day] = self._before(day)
        return self._known[day]

    def _before(self, day: str) -> Optional[Usual]:
        end, days = bisect_left(self._days, day), []
        for at in range(max(end - WINDOW, 1), end):
            close, reference, amount, volume = self._bars[at]
            turnover = number(amount) if amount > 0 else number(close) * number(volume) if volume > 0 else None      # NaN is above nothing
            if turnover is not None:
                days.append((self._days[at], close, reference, turnover))
        if not days or (date.fromisoformat(day) - date.fromisoformat(days[-1][0])).days > OLDEST:
            return None
        _, closes, references, turnovers = zip(*days)
        return usual(closes, references, turnovers)


def cost(side: str, shares: int, price: Number, tick: Number, known: Optional[Usual], *, already: int = 0,
         limit: Optional[Number] = None, times: Number = 1) -> Cost:
    """The cost of a fill of ``shares`` at ``price`` (the open, or the level of a stop): a market order or a stop.

    ``already``  shares of the same stock and side this run has filled earlier on the same day: ten small orders are one large one.
    ``limit``    the day's upper price limit for a purchase, the lower one for a sale: no order trades beyond it.
    ``times``    all costs times this number (the page shows 0.5 and 2; 0 is a run without them)."""
    if side not in ("buy", "sell") or shares <= 0 or already < 0:
        raise ValueError("side is buy or sell, shares above zero")
    price, tick, times = number(price), number(tick), number(times)
    spread = max(_X.divide(tick, price * 2), FLOOR)

    def pushed(count: int) -> Decimal:
        """Shares times the impact rate of an order of ``count`` shares."""
        if known is None:
            return count * UNKNOWN
        return count * IMPACT * known.move * _X.sqrt(_X.divide(count * price, known.turnover))

    impact = _X.divide(pushed(already + shares) - (pushed(already) if already else 0), shares)
    spread, impact = ((part * times).quantize(_STEP, ROUND_HALF_UP) for part in (spread, impact))
    rate = spread + impact
    if limit is not None:
        room = _X.divide(number(limit) - price if side == "buy" else price - number(limit), price)
        rate = min(rate, max(room, Decimal(0)).quantize(_STEP, ROUND_DOWN))
    return Cost(spread, impact, rate, (shares * price * rate).quantize(_CENT, ROUND_HALF_UP))


def amounts(found: Cost, shares: int, price: Number) -> Tuple[Decimal, Decimal]:
    """(``spread_cost``, ``impact_cost``) of a fill, in cents; together they are ``found.money``. Where the price limit cut the rate, the
    spread is paid first."""
    spread = (shares * number(price) * min(found.spread, found.rate)).quantize(_CENT, ROUND_HALF_UP)
    return spread, found.money - spread


def largest(capital: Number, free: Number, usual_return: Number, goal: Number, spread_money: Number,
            impact_money: Number) -> Optional[Decimal]:
    """From about which capital on a method no longer beats ``goal`` (the return of holding, or 0). From two runs with ``capital``:
    ``free`` its return without these costs, ``usual_return`` with them; ``spread_money`` and ``impact_money`` as the second run
    paid them. In logarithms every trade loses the same share again; the impact part of the loss grows with the root of the
    capital, the rest does not. An estimate, and past the volume cap no order fills in a day anyhow. None: not even a small account
    beats the goal; Infinity: the size does not matter."""
    aim, high, low = (_X.ln(1 + number(value)) for value in (goal, free, usual_return))
    lost, paid = high - low, number(spread_money) + number(impact_money)
    if high <= aim:
        return None
    if lost <= 0 or number(impact_money) <= 0:
        return Decimal("Infinity")
    impact = _X.divide(lost * number(impact_money), paid)
    left = high - aim - (lost - impact)
    return number(capital) * _X.power(_X.divide(left, impact), 2) if left > 0 else None
