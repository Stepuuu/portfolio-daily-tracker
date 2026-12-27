"""Whether the choice of a method was better than a random one: the same weights on the same evenings, handed to random stocks of the list.

Close to close from decision to decision, without costs, for the method as for the draws. Only stocks that had a price that evening can be drawn."""
from __future__ import annotations

from typing import Any, Mapping, Optional, Sequence

import numpy as np

DRAWS = 1000
_NEAR = 1e-12


def better_than(decisions: Sequence[Mapping[str, Any]], tickers: Sequence[str], closes: np.ndarray, dates: Sequence[str], *, draws: int = DRAWS,
                seed: int = 0) -> Optional[float]:
    """The part of ``draws`` random choices that did worse than the method's (half of the equal ones). ``closes``: [stock, day] in home money, dividends
    put back in. None when nothing was ever chosen."""
    dice, place, row = np.random.default_rng(seed), {day: at for at, day in enumerate(dates)}, {ticker: at for at, ticker in enumerate(tickers)}
    own, many, chosen = 1.0, np.ones(draws), False
    ends = [place[decision["date"]] for decision in decisions] + [len(dates) - 1]
    for decision, start, end in zip(decisions, ends, ends[1:]):
        weights = {ticker: float(weight) for ticker, weight in decision["weights"].items() if weight}
        if not weights or end <= start:
            continue
        there = np.flatnonzero(np.isfinite(closes[:, start]))
        with np.errstate(invalid="ignore"):
            grown = closes[:, end] / closes[:, start] - 1
        own *= 1 + sum(weight * grown[row[ticker]] for ticker, weight in weights.items() if np.isfinite(grown[row[ticker]]))
        picked, chosen = dice.random((draws, len(there))).argsort(axis=1)[:, :len(weights)], True
        many *= 1 + (grown[there][picked] * np.array(list(weights.values()))[:picked.shape[1]]).sum(axis=1)
    return float(np.mean(many < own - _NEAR) + np.mean(np.abs(many - own) <= _NEAR) / 2) if chosen else None
