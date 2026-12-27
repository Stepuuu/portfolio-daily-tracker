"""Lists of stocks on which no method can have an edge, and what the verdict says about the best of twelve settings.

Ten stocks of a kind, five years, decisions at the end of every month: which of them rose most says nothing about the next month. Three tenths of every
move are the market's, the volatility is 35 % and ``drift`` the yearly Sharpe ratio of a stock; 0.25 (about 8 % a year) is the market in which the rule was
chosen. ``edge``: the stocks that rose most go on doing better, to see that a real one is still found. No costs, which would only help the verdict to say
no. The dates and money are plain numbers: no account, no lots.

How often one of twelve settings is called ahead depends on the market. Of 2,000 lists each: 1.6 % without drift, 3.0 % at 0.25, 5.4 % at 0.5, 7.5 % at 1.0.
In a market that only rises nobody loses money and every range of the Sharpe ratio is above 0, so the comparison with the same exposure is alone.

Used by test_trust.py."""
import math
from collections import Counter

import numpy as np
import pandas as pd

from backtesting.analyzer import measures, robust
from backtesting.history.attempts import list_attempt, note_attempts, tried_lists
from backtesting.portfolio import trust
from backtesting.portfolio.compare import HOLD, SAME, _basket
from backtesting.portfolio.contracts import Schedule

STOCKS, DAYS, WARMUP, MONTH = 10, 1215, 121, 21
SETTINGS = [(3, 60), (1, 60), (2, 60), (5, 60), (3, 20), (3, 120), (1, 20), (2, 120), (1, 120), (2, 20), (5, 120), (5, 20)]            # the default first
VOLATILITY, TOGETHER = 0.35 / math.sqrt(252), 0.3            # three tenths of every move are the market's
DATES = pd.bdate_range("2021-01-04", periods=DAYS + 1).strftime("%Y-%m-%d").tolist()
ENDS = list(range(0, DAYS, MONTH))


def closes_of(dice, edge, drift):
    """[stock, day], warm-up included."""
    moves = math.sqrt(TOGETHER) * dice.standard_normal(WARMUP + DAYS) + math.sqrt(1 - TOGETHER) * dice.standard_normal((STOCKS, WARMUP + DAYS))
    steps = moves * VOLATILITY + drift * VOLATILITY / math.sqrt(252) - VOLATILITY ** 2 / 2
    if edge:                                     # every stock has slow good and bad times, which the last months show
        slow = np.zeros(STOCKS)
        for day in range(WARMUP + DAYS):
            slow = 0.99 * slow + math.sqrt(1 - 0.99 ** 2) * dice.standard_normal(STOCKS)
            steps[:, day] += edge * VOLATILITY * slow
    return np.exp(np.concatenate([np.zeros((STOCKS, 1)), np.cumsum(steps, axis=1)], axis=1))


def followed(closes, choose):
    """(value, part invested) at every close from the base day on, decided at the closes of ENDS; closes[:, WARMUP] is the base day."""
    value, part = np.ones(DAYS + 1), np.zeros(DAYS + 1)
    for start, end in zip(ENDS, [*ENDS[1:], DAYS]):
        weights = choose(closes[:, :WARMUP + start + 1])
        worth = weights @ (closes[:, WARMUP + start:WARMUP + end + 1] / closes[:, WARMUP + start, None])
        cash = 1 - weights.sum()
        value[start:end + 1] = value[start] * (cash + worth)
        part[start + 1:end + 1] = (worth / (cash + worth))[1:]
    return value, part


def best(count, back):
    def choose(seen):
        growth = seen[:, -1] / seen[:, -1 - back] - 1
        order = [stock for stock in np.argsort(-growth) if growth[stock] > 0][:count]
        weights = np.zeros(len(growth))
        weights[order] = 1 / count
        return weights
    return choose


def titles(seed, edge=0.0, drift=0.25):
    """What the verdict says about each of the twelve settings on one list, tried one after the other: each knows of those before it, as on the page."""
    closes, tickers = closes_of(np.random.default_rng([seed, round(edge * 1000), round(drift * 10)]), edge, drift), [f"{edge}-{drift}-{seed}-{number}" for number in range(STOCKS)]
    curve = lambda values: measures.Curve(DATES, np.asarray(values), np.zeros(DAYS))                             # noqa: E731
    parts, inside = np.full(STOCKS, 1 / STOCKS), closes[:, WARMUP:]
    back = _basket(inside, parts)
    hold = {**measures.core_row(HOLD, curve(parts @ (inside / inside[:, :1]))), "usable": True}
    out = []
    for number, setting in enumerate(SETTINGS, 1):
        value, part = followed(closes, best(*setting))
        share = float(part[1:].mean())
        same = curve(np.concatenate([[1.0], np.cumprod(1 + share * back)]))
        core = {"strategy": measures.core_row("", curve(value), invested=share), "hold": hold, "stock": hold, "same_exposure": measures.core_row(SAME, same)}
        active = (curve(value).returns - same.returns).tolist()
        note_attempts([list_attempt(tickers, DATES[0], DATES[-1], "top", list(setting), robust.daily_sharpe(active), len(active))])
        known = tried_lists(tickers, DATES[0], DATES[-1])
        assert known.settings == number
        chance = robust.chance_of(active, known.count, known.spread)
        out.append(trust._sentence([], core, "top", Schedule("month"), len(ENDS), len(ENDS), True, chance, known)[0])
    return out


def leading(lists, edge=0.0, drift=0.25, first=0):
    """On how many of ``lists`` lists at least one setting is called ahead, and all titles counted."""
    found = [titles(seed, edge, drift) for seed in range(first, first + lists)]
    return sum(trust.LEADS in row for row in found), Counter(title for row in found for title in row)
