"""How much of a result can be luck: ranges, probabilities and comparisons with chance.

Sharpe ratios inside the formulas are per day and not annualised (``daily_sharpe``); only ``sharpe_range`` and the figures that
people read are yearly. All of them want *excess* returns: a day's return less what the same money earns without risk
(measures.py says which rate counts on which part).

    sharpe_range    Lo (2002): 95 % range of a yearly Sharpe ratio
    wilson          Wilson range of a win rate
    probability     Bailey and Lopez de Prado (2012): chance that the true Sharpe ratio is above a benchmark (PSR)
    expected_best   the best Sharpe ratio to be expected of N tries without any skill
    deflated        PSR against that (Bailey and Lopez de Prado 2014, "The Deflated Sharpe Ratio")
    min_returns     how many daily returns are needed before the chance reaches 95 %
    random_entries  the same number of trades of the same lengths on random days

Numbers without a value are None, and ``robust`` says why in ``missing``."""
from __future__ import annotations

import math
from statistics import NormalDist
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

import numpy as np

from core.texts import msg

SESSIONS_PER_YEAR = 252
MIN_RETURNS_FOR_RATIOS = 60                      # fewer daily returns: no Sharpe ratio and nothing that is made of it
MIN_TRADES_FOR_RANDOM = 10
DRAWS = 1000
CONFIDENCE = 0.95
EULER = 0.5772156649015329
_NORMAL = NormalDist()


# ------------------------------------------------------------------ #
#  Ranges
# ------------------------------------------------------------------ #

def daily_sharpe(excess: Sequence[float]) -> Optional[float]:
    """Mean / sample standard deviation; None below two values or when they are all the same."""
    values = np.asarray(excess, dtype=float)
    if len(values) < 2:
        return None
    spread = float(values.std(ddof=1))
    return float(values.mean()) / spread if spread > 1e-12 else None


def yearly_sharpe(excess: Sequence[float]) -> Optional[float]:
    """The figure people read; None below MIN_RETURNS_FOR_RATIOS values too."""
    sharpe = daily_sharpe(excess) if len(excess) >= MIN_RETURNS_FOR_RATIOS else None
    return None if sharpe is None else sharpe * math.sqrt(SESSIONS_PER_YEAR)


def sharpe_range(excess: Sequence[float], confidence: float = CONFIDENCE) -> Optional[Tuple[float, float]]:
    """(low, high) around the yearly Sharpe ratio: +- z x sqrt((1 + S^2 / 2) / n) x sqrt(252), S per day."""
    sharpe = daily_sharpe(excess) if len(excess) >= MIN_RETURNS_FOR_RATIOS else None
    if sharpe is None:
        return None
    away = _NORMAL.inv_cdf((1 + confidence) / 2) * math.sqrt((1 + sharpe ** 2 / 2) / len(excess))
    return tuple((sharpe + step) * math.sqrt(SESSIONS_PER_YEAR) for step in (-away, away))          # type: ignore[return-value]


def wilson(wins: int, count: int, confidence: float = CONFIDENCE) -> Optional[Tuple[float, float]]:
    """The range of the true rate behind ``wins`` of ``count``."""
    if count <= 0:
        return None
    z, rate = _NORMAL.inv_cdf((1 + confidence) / 2), wins / count
    middle = rate + z * z / (2 * count)
    away = z * math.sqrt(rate * (1 - rate) / count + z * z / (4 * count * count))
    low, high = ((middle + step) / (1 + z * z / count) for step in (-away, away))
    return max(low, 0.0), min(high, 1.0)


# ------------------------------------------------------------------ #
#  Probabilities
# ------------------------------------------------------------------ #

def moments(values: Sequence[float]) -> Tuple[float, float]:
    """(skewness, kurtosis) with 3 for a normal curve; (0, 3) when the values do not vary."""
    centred = np.asarray(values, dtype=float) - np.mean(values)
    square = float(np.mean(centred ** 2))
    if square <= 1e-24:
        return 0.0, 3.0
    return float(np.mean(centred ** 3)) / square ** 1.5, float(np.mean(centred ** 4)) / square ** 2


def probability_of(sharpe: float, count: int, skew: float, kurtosis: float, benchmark: float = 0.0) -> Optional[float]:
    """PSR of the numbers themselves: Phi[(S - b) sqrt(n - 1) / sqrt(1 - g3 S + (g4 - 1) / 4 S^2)], S and b per day."""
    spread = 1 - skew * sharpe + (kurtosis - 1) / 4 * sharpe ** 2
    if count < 2 or spread <= 0:
        return None
    return _NORMAL.cdf((sharpe - benchmark) * math.sqrt(count - 1) / math.sqrt(spread))


def probability(excess: Sequence[float], benchmark: float = 0.0) -> Optional[float]:
    """The chance that the true daily Sharpe ratio is above ``benchmark``; None when there is no ratio."""
    sharpe = daily_sharpe(excess) if len(excess) >= MIN_RETURNS_FOR_RATIOS else None
    return None if sharpe is None else probability_of(sharpe, len(excess), *moments(excess), benchmark)


def expected_best(tries: int, variance: float) -> float:
    """The daily Sharpe ratio that the best of ``tries`` useless methods can be expected to show; ``variance`` of their ratios."""
    if tries <= 1 or variance <= 0:
        return 0.0
    return math.sqrt(variance) * ((1 - EULER) * _NORMAL.inv_cdf(1 - 1 / tries) + EULER * _NORMAL.inv_cdf(1 - 1 / (tries * math.e)))


def deflated(excess: Sequence[float], tries: int, variance: Optional[float] = None) -> Optional[float]:
    """The chance that the ratio is more than the luck of the best of ``tries``. ``variance``: of the daily Sharpe ratios of the
    tries; None when they were not kept: then that of a ratio without skill, 1 / (n - 1)."""
    if len(excess) < 2:
        return None
    return probability(excess, expected_best(tries, 1 / (len(excess) - 1) if variance is None else variance))


def chance_of(active: Sequence[float], tries: int, spread: Optional[float] = None) -> Optional[float]:
    """The chance that a method beats the same exposure at all, after the luck of the best of ``tries``: the deflated Sharpe ratio of its
    ``active`` returns (those beyond the same exposure); None when it has none.

    ``spread``: how far the results of the tries lie apart, as a multiple of what chance alone puts between methods without skill
    (history.attempts.Tried). Less than 1 counts as 1. Neighbouring settings resemble each other, but whoever tries around the winner of an
    earlier search has not tried less for that: useless methods are as far apart as chance puts them."""
    if len(active) < 2:
        return None
    return deflated(active, max(tries, 1), max(spread or 1.0, 1.0) / (len(active) - 1))


def min_returns(excess: Sequence[float], benchmark: float = 0.0, confidence: float = CONFIDENCE) -> Optional[float]:
    """The minimum track record: with how many daily returns like these the chance reaches ``confidence``. None when the ratio is not
    above the benchmark: more of the same would never be enough."""
    sharpe = daily_sharpe(excess) if len(excess) >= MIN_RETURNS_FOR_RATIOS else None
    if sharpe is None or sharpe <= benchmark:
        return None
    skew, kurtosis = moments(excess)
    return 1 + (1 - skew * sharpe + (kurtosis - 1) / 4 * sharpe ** 2) * (_NORMAL.inv_cdf(confidence) / (sharpe - benchmark)) ** 2


# ------------------------------------------------------------------ #
#  Random entries
# ------------------------------------------------------------------ #

def random_entries(trades: Sequence[Mapping[str, Any]], days: Sequence[str], opens: Sequence[float], shares: Sequence[float], *,
                   seed: int = 0, draws: int = DRAWS) -> Optional[Dict[str, Any]]:
    """{draws, percentile, median_return}: the trades of a run against the same trades on random days.

    trades   rows of trades.trades_of: buy_date, sell_date (None: still open, to the last day), return after all costs, and what
             it bought (cost and pnl)
    days     the traded days on which a fill was possible, and ``opens`` their opening prices times F, so dividends count
    shares   for each trade the part of the account it was bought with

    Each draw keeps the number of trades, how many days each lasted and its part of the account; only the days are drawn, without
    overlap. A drawn trade pays the average costs of the real ones. ``percentile``: the share of draws that did worse than the run
    (half of the equal ones). None when the trades do not fit into the period."""
    place = {day: at for at, day in enumerate(days)}
    known = [(trade, part) for trade, part in zip(trades, shares) if trade["buy_date"] in place]
    price = np.asarray(opens, dtype=float)
    last = len(days) - 1
    spans = [(place[trade["buy_date"]], place.get(trade["sell_date"], last) if trade["sell_date"] else last) for trade, _ in known]
    if not known or last < 1:
        return None
    lengths = np.array([max(end - start, 1) for start, end in spans])
    room = last - int(lengths.sum())
    if room < 0:
        return None
    parts = np.array([part for _, part in known], dtype=float)
    own = np.array([float(trade["return"]) for trade, _ in known])
    costs = float(np.mean([_costs(trade) for trade, _ in known]))
    chance = np.random.default_rng(seed)
    count = len(known)
    order = chance.permuted(np.tile(np.arange(count), (draws, 1)), axis=1)
    length, part = lengths[order], parts[order]
    # ``count`` starting points among the free days, in order; the trades before each of them push it to the right.
    gaps = np.sort(chance.integers(0, room + 1, size=(draws, count)), axis=1)
    start = gaps + np.cumsum(length, axis=1) - length
    result = np.prod(1 + part * (price[start + length] / price[start] * (1 - costs) - 1), axis=1) - 1
    mine = float(np.prod(1 + parts * own) - 1)
    near = 1e-12
    return {"draws": draws, "percentile": float(np.mean(result < mine - near) + np.mean(np.abs(result - mine) <= near) / 2),
            "median_return": float(np.median(result))}


def _costs(trade: Mapping[str, Any]) -> float:
    """Fees, slippage and dividend tax of a trade as a share of what it cost."""
    paid = float(trade["cost"])
    return (float(trade["fees"]) + float(trade["slippage"]) + float(trade["dividend_tax"])) / paid if paid > 0 else 0.0


# ------------------------------------------------------------------ #
#  Slippage
# ------------------------------------------------------------------ #

def break_even_slippage(reruns: Sequence[Tuple[float, float]], hold: Optional[float]) -> Optional[float]:
    """The slippage per side at which the method only equals holding, from ``reruns`` [(slippage, total return)].

    Every trade loses the same share again, so the logarithm of the final value falls nearly on a line: between two reruns it is read
    from that line, beyond the last one the line goes on. None when it is behind already without slippage, when slippage changes nothing
    (it hardly trades), or when there is nothing to compare."""
    points = sorted({float(slip): float(result) for slip, result in reruns if result is not None and result > -1}.items())
    if hold is None or hold <= -1 or len(points) < 2 or points[0][0] > 0:
        return None
    aim, level = math.log1p(hold), [(slip, math.log1p(result)) for slip, result in points]
    if level[0][1] <= aim:
        return None
    for (one, high), (other, low) in zip(level, level[1:]):
        if low <= aim < high:
            return one + (high - aim) / (high - low) * (other - one)
    (one, high), (other, low) = level[0], level[-1]
    slope = (high - low) / (other - one)
    return other + (low - aim) / slope if slope > 1e-9 else None


# ------------------------------------------------------------------ #
#  All of it for one run
# ------------------------------------------------------------------ #

def robust(excess: Sequence[float], trades: Sequence[Mapping[str, Any]], days: Sequence[str], opens: Sequence[float],
           shares: Sequence[float], *, tries: int = 1, stocks: int = 0, chance: Optional[float] = None, seed: int = 0, single: bool = False) -> Dict[str, Any]:
    """The Robust record of the pages contract. ``trades`` with the open one; ``shares`` as in random_entries (``trades.shares_at_entry``);
    ``tries``: different settings tried on this stock and period, ``stocks``: on how many others this one was; ``chance``: chance_of for them,
    the same figure that the title of the trust panel goes by; ``single``: the method buys once by design (holding).

    psr is the chance that the method earns more than the riskless rate at all, dsr the one that it does better than the same exposure."""
    missing: Dict[str, str] = {}
    earns = probability(excess)
    if earns is None:
        few = len(excess) < MIN_RETURNS_FOR_RATIOS
        missing["psr"] = missing["dsr"] = msg("日收益只有 {count} 个, 少于 {least} 个, 不计算", count=len(excess), least=MIN_RETURNS_FOR_RATIOS) if few \
            else msg("扣除无风险利息后每天的收益都一样，算不出来。")
    elif chance is None:
        missing["dsr"] = msg("每天的收益和同样仓位没有差别，算不出它比同样仓位好的把握。")
    needed = min_returns(excess)
    if needed is None:
        missing["min_years"] = missing.get("psr") or msg("这段时间没有跑赢无风险利息，再多数据也说明不了它赚钱。")
    closed = sum(not trade["open"] for trade in trades)
    entry = None
    if single:
        missing["random_entry"] = msg("一直持有只买一次，不做随机对照。")
    elif closed < MIN_TRADES_FOR_RANDOM:
        missing["random_entry"] = msg("交易少于 {least} 笔，不做随机对照。", least=MIN_TRADES_FOR_RANDOM)
    else:
        entry = random_entries(trades, days, opens, shares, seed=seed)
        if entry is None:
            missing["random_entry"] = msg("持有的日子几乎占满整段时间，没有别的日子可以随机挑。")
    return {
        "random_entry": entry and {"draws": entry["draws"], "percentile": round(entry["percentile"], 6), "median_return": round(entry["median_return"], 6)},
        "psr": _six(earns), "dsr": _six(chance) if earns is not None else None, "tries": int(tries), "other_stocks": int(stocks),
        "min_years": None if needed is None else round(needed / SESSIONS_PER_YEAR, 2), "missing": missing}


def _six(value: Optional[float]) -> Optional[float]:
    return None if value is None or not math.isfinite(value) else round(value, 6)
