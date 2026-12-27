"""Price series in which no method can have an edge, and what a search over twelve moving averages says about them.

A series is a random walk of 1215 trading days with the volatility of a single stock and a drift that gives it a yearly Sharpe ratio of
0, 0.5 or 1.0. Buying above the moving average and selling below it cannot beat holding the same average amount there: whatever the best of
twelve lengths shows is luck. ``trend`` adds a slow hidden drift that such a rule can follow, to see that a real edge is still found.
There are no costs, which would only help the verdict to say no.

``refined`` is what a person does with such a series: search, search again around the winner, look at the winner over the whole time.

Used by tests/backtesting/test_sweep_verdict.py (200 series each), test_luck.py and by tools/backtest_proof.py (as many as asked for)."""
import math
from collections import Counter

import numpy as np

from backtesting.analyzer import robust, sweep_stats

LENGTHS = (5, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100, 120)
DAYS, WARMUP, TRAIN = 1215, 130, 0.7
VOLATILITY = 0.28 / math.sqrt(252)


def series(seed, count, sharpe, trend=0.0):
    """Daily returns, one row per series, warm-up included."""
    dice = np.random.default_rng([seed, round(sharpe * 10), round(trend * 1000)])
    steps = dice.standard_normal((count, WARMUP + DAYS)) * VOLATILITY + sharpe * VOLATILITY / math.sqrt(252)
    if trend:
        hidden = np.zeros(count)
        for day in range(1, WARMUP + DAYS):
            hidden = 0.985 * hidden + math.sqrt(1 - 0.985 ** 2) * dice.standard_normal(count)
            steps[:, day] += trend * VOLATILITY * hidden
    return np.expm1(steps)


def held(returns, lengths=LENGTHS):
    """[length, series, day]: 1 where the rule holds the stock, decided at the close before."""
    prices = np.cumprod(1 + returns, axis=1)
    sums = np.concatenate([np.zeros((len(prices), 1)), np.cumsum(prices, axis=1)], axis=1)
    out = np.zeros((len(lengths), *prices.shape))
    for row, length in enumerate(lengths):
        average = (sums[:, length:] - sums[:, :-length]) / length
        out[row, :, length:] = prices[:, length - 1:-1] > average[:, :-1]
    return out


def _part(own, stock, place):
    """What the search keeps of one run in one part of the time."""
    changes = np.diff(np.concatenate([[0.0], place]))
    return {"total_return": float(np.prod(1 + own) - 1), "sharpe": robust.yearly_sharpe(own), "fills": int(np.abs(changes).sum()),
            "closed_trades": int((changes < 0).sum()), "same_exposure_return": float(np.prod(1 + place.mean() * stock) - 1)}


def verdicts(seed, count, sharpe, trend=0.0):
    """Counter of the codes that the search gives its best row on ``count`` series."""
    returns, cut, found = series(seed, count, sharpe, trend), int(DAYS * TRAIN), Counter()
    places = held(returns)[:, :, WARMUP:]
    returns = returns[:, WARMUP:]
    for number in range(count):
        stock, rows = returns[number], []
        for place in places[:, number]:
            own = place * stock
            rows.append({"train": _part(own[:cut], stock[:cut], place[:cut]), "test": _part(own[cut:], stock[cut:], place[cut:]),
                         "active": own - place.mean() * stock, "around": robust.sharpe_range(own)})
        hold = {"hold_return": float(np.prod(1 + stock[cut:]) - 1)}
        found[sweep_stats.summarise(rows, {}, hold, "sharpe")["verdict"]["code"]] += 1
    return found


def _searched(stock, places, first, tried):
    """The verdict on the best of the lengths in ``places`` ({length: where it holds the stock}) from day ``first`` on. ``tried(lengths, ratios, days)``
    writes them down and gives (settings, stocks, spread) as history.attempts.tried does."""
    stock, cut = stock[first:], first + int((len(stock) - first) * TRAIN)
    rows = []
    for length, place in places.items():
        place = place[first:]
        own, at = place * stock, cut - first
        rows.append({"params": length, "train": _part(own[:at], stock[:at], place[:at]), "test": _part(own[at:], stock[at:], place[at:]),
                     "active": own - place.mean() * stock, "around": robust.sharpe_range(own)})
    known = tried(list(places), [robust.daily_sharpe(row["active"]) for row in rows], len(stock))
    out = sweep_stats.summarise(rows, {}, {"hold_return": float(np.prod(1 + stock[cut - first:]) - 1)}, "sharpe", *known)
    return out["verdict"]["code"], out["rows"][0]["params"]


def refined(seed, count, sharpe, tried, trend=0.0):
    """On how many of ``count`` series a person is told "ahead" who searches the second half with six lengths, searches again with the lengths around
    the winner, and then looks at that winner over the whole time. ``tried(number, first, lengths, ratios, days)`` as in _searched."""
    returns, half, ahead = series(seed, count, sharpe, trend), DAYS // 2, 0
    lengths = sorted({*range(2, 131)})
    places = held(returns, lengths)[:, :, WARMUP:]
    for number in range(count):
        stock = returns[number, WARMUP:]
        own = {length: places[row, number] for row, length in enumerate(lengths)}
        ask = lambda first, chosen: _searched(stock, {length: own[length] for length in chosen}, first, lambda *rest: tried(number, first, *rest))    # noqa: E731,B023
        code, best = ask(half, (10, 20, 30, 40, 50, 60))
        finer, winner = ask(half, [length for length in range(best - 6, best + 7) if length >= 2])
        ahead += "ahead" in (code, finer, ask(0, [winner])[0])
    return ahead
