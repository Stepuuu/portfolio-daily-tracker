"""The English of the backtester's texts, one file for each part of it, so that several people can add texts at the same time.

Each file has a dictionary ``ENGLISH`` like the one of ``core/texts_en.py``, which takes them all in. A text that two parts use
may stand in both files with the same English (tests/test_texts.py)."""
from core.texts_en_backtest import author, data, engine, library, proof, rules, service

PARTS = {"data": data, "rules": rules, "engine": engine, "author": author, "proof": proof, "service": service, "library": library}
ENGLISH = {text: english for part in PARTS.values() for text, english in part.ENGLISH.items()}
