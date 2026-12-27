"""An empty registry of proposal kinds for one test."""
from core import proposals


def forget_kinds(monkeypatch):
    """Take every registered kind away until the test ends.

    The modules that register a kind are imported first: one imported for the first time during the test would
    register in the temporary registry only, and its kind would be unknown to every later test of the process.
    """
    import core.lessons, core.my_rule.proposal, core.plans, core.watchlist  # noqa: E401,F401
    monkeypatch.setattr(proposals, '_kinds', {})
