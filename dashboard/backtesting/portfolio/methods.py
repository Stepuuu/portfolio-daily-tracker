"""The methods without code: what each stock should be worth, a fraction of the account by ticker, on an evening (contracts.Decide).

``days`` are the evenings of decision (calendar.decision_days); the base day is one in every case. On any other evening the answer is
None. What a method knows is in ``Evening``: nothing of a later day. Ties go by the order of the list."""
from __future__ import annotations

import math
from decimal import Decimal
from typing import Container, Dict, Mapping, Optional

from backtesting.portfolio.contracts import Decide, Evening

#: Evenings between two decisions of a band.
REST = 5
#: Places behind the point of a growth that count. Beyond them there is only the noise of floats: equal growths are a tie, and a close equal to its
#: average is not above it.
NOISE = 12


def fixed(weights: Mapping[str, float], days: Container[str]) -> Decide:
    """The same parts again on every evening of decision; what is missing to 1 stays cash."""
    weights = dict(weights)
    return lambda evening: weights if evening.first or evening.day in days else None


def band(weights: Mapping[str, float], away: float) -> Decide:
    """The same parts, put back when one stock is more than ``away`` (0.05: five points of the account) from its part. Looked at every evening from
    the REST-th after the last decision on, and only for the sake of a stock that traded today and whose target is another number of shares that
    lies nearer to its part: one lot too many or too few is no reason to decide every week."""
    weights, limit = dict(weights), Decimal(str(away))

    def off(evening: Evening, ticker: str) -> bool:
        part = Decimal(repr(float(weights.get(ticker, 0.0))))
        worth, held, target = evening.worth[ticker], evening.held[ticker], evening.whole(ticker, float(part))
        distance = abs(worth / evening.value - part)
        if distance <= limit or target == held:
            return False
        # Without shares, and with fewer than the target, the target is nearer: it is rounded down, so it never passes the part.
        return target > held or abs(worth / held * target / evening.value - part) < distance

    def decide(evening: Evening) -> Optional[Mapping[str, float]]:
        if evening.first:
            return weights
        if evening.since < REST:
            return None
        return weights if any(off(evening, ticker) for ticker in evening.held if ticker in evening.fresh) else None

    return decide


def _choosable(evening: Evening, ticker: str) -> bool:
    """A halted stock is not newly chosen; one that is held keeps its rank."""
    return ticker not in evening.halted or evening.held[ticker] > 0


def top(count: int, lookback: int, days: Container[str], skip_falling: bool = True) -> Decide:
    """The best ``count`` by their growth over the last ``lookback`` sessions of their own market, dividends in, 1/``count`` each. Places that
    nobody takes stay cash. ``skip_falling``: a stock that did not rise takes none."""
    if count < 1 or lookback < 1:
        raise ValueError("count and lookback must be at least 1")

    def decide(evening: Evening) -> Optional[Dict[str, float]]:
        if not evening.first and evening.day not in days:
            return None
        growth = {}
        for ticker in evening.held:
            line = evening.signal(ticker)
            if len(line) > lookback and _choosable(evening, ticker):
                growth[ticker] = round(float(line[-1] / line[-1 - lookback]) - 1, NOISE)
        ranked = sorted((ticker for ticker in growth if growth[ticker] > 0 or not skip_falling), key=lambda ticker: -growth[ticker])
        return {ticker: 1 / count for ticker in ranked[:count]}

    return decide


def above(length: int, days: Container[str]) -> Decide:
    """Every stock has a place of 1/n, filled while its close is above the average of the last ``length`` sessions of its market, today's among
    them, dividends in."""
    if length < 1:
        raise ValueError("length must be at least 1")

    def decide(evening: Evening) -> Optional[Dict[str, float]]:
        if not evening.first and evening.day not in days:
            return None
        out = {}
        for ticker in evening.held:
            line = evening.signal(ticker)[-length:]
            if len(line) == length and _choosable(evening, ticker) and round(float(line[-1]) * length / math.fsum(line.tolist()) - 1, NOISE) > 0:
                out[ticker] = 1 / len(evening.held)
        return out

    return decide


def score(days: Container[str], *, count: int, lookback: int, trend: int, momentum: float, volatility: float,
          drawdown: float, cap: float, exposure: float, skip_falling: bool) -> Decide:
    """Rank trailing total returns net of annualized sample volatility and peak-to-trough drawdown."""
    import numpy as np
    weight = min(cap, exposure / count)

    def decide(evening: Evening) -> Optional[Dict[str, float]]:
        if not evening.first and evening.day not in days:
            return None
        ranked = {}
        for ticker in evening.held:
            signal = evening.signal(ticker)
            if len(signal) < max(lookback + 1, trend) or not _choosable(evening, ticker):
                continue
            if trend and round(float(signal[-1] - signal[-trend:].mean()), NOISE) <= 0:
                continue
            prices = signal[-lookback - 1:]
            gain = round(float(prices[-1] / prices[0] - 1), NOISE)
            if skip_falling and gain <= 0:
                continue
            risk = float(np.std(prices[1:] / prices[:-1] - 1, ddof=1)) * math.sqrt(252)
            loss = float(np.max(1 - prices / np.maximum.accumulate(prices)))
            ranked[ticker] = round(momentum * gain - volatility * risk - drawdown * loss, NOISE)
        return {ticker: weight for ticker in sorted(ranked, key=ranked.get, reverse=True)[:count]}

    return decide
