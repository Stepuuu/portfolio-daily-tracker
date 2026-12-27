"""The English of the backtester's texts, one file for each part of it, so that several people can add texts at the same time.

Each file has a dictionary ``ENGLISH`` like the one of ``core/texts_en.py``, which takes them all in. A text that two parts use
may stand in both files with the same English (tests/test_texts.py)."""
from core.texts_en_backtest import (author, cost, data, engine, evening_notice, facts_brief, facts_fetch, facts_model, facts_store, library, my_rule,
                                    my_rule_evening, portfolio_account, portfolio_proof, portfolio_service, proof, rule_check, rules, service)

PARTS = {"data": data, "rules": rules, "engine": engine, "author": author, "proof": proof, "service": service, "library": library,
         "rule_check": rule_check, "my_rule": my_rule, "my_rule_evening": my_rule_evening,
         "facts_model": facts_model, "facts_store": facts_store, "facts_fetch": facts_fetch, "facts_brief": facts_brief,
         "evening_notice": evening_notice,
         "cost": cost, "portfolio_account": portfolio_account, "portfolio_proof": portfolio_proof, "portfolio_service": portfolio_service}
ENGLISH = {text: english for part in PARTS.values() for text, english in part.ENGLISH.items()}
