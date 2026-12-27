"""The runs of a search: many settings of a method on the same prices, worked out in a few processes beside the application.

    with Runners() as runners:
        for number, kept in runners.run(job, tasks, should_stop): ...

    job     {"market": MarketData, "label", "symbol" (data.symbols.Symbol), "currency", "capital", "broker" (keywords of run_costs.make_broker_config), "mode",
             "warmup", "methods": [(class, keywords)]}
    tasks   [(number of the method, first day, last day)]
    kept    what a search needs of one run: see ``kept_of``

A process gets one task at a time, so none waits while another is behind. What the application itself brings (rules, presets, examples) can run
there; a class from elsewhere, few tasks, or a process that does not start: the same runs are made in this one, with the same numbers.

``python -m backtesting.sweep_runs`` is such a process: jobs and tasks come as lines of JSON, each answer is one."""
from __future__ import annotations

import dataclasses
import importlib
import json
import logging
import math
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple

from backtesting.analyzer import measures, referee
from backtesting.broker.simulated import Terms
from backtesting.broker.trade_costs import UsualDays
from backtesting.contracts import MarketData, round_to_tick
from backtesting.data.symbols import Symbol
from backtesting.engine import RunCancelled
from backtesting.run_costs import make_broker_config
from backtesting.simulation import account_settings, in_process

logger = logging.getLogger(__name__)

MOST = 3                               # processes of one search
FEW = 4                                # so few runs are over before a process has started
Task = Tuple[int, str, str]


# ------------------------------------------------------------------ #
#  One run
# ------------------------------------------------------------------ #

def _six(value: Optional[float]) -> Optional[float]:
    return None if value is None or not math.isfinite(value) else round(value, 6) + 0.0


def kept_of(found, config=None, capital: Optional[float] = None) -> Dict[str, Any]:
    """{figures, dates, returns, same, leaving, books, unfilled, held} of a simulation.Simulation; ``config`` (BrokerConfig) and ``capital`` as they were
    asked for.

    figures   total_return, annualized_return, max_drawdown, sharpe_ratio, calmar_ratio, closed_trades, fills, fees_total, exposure,
              same_exposure_return
    dates     the base day and every session; ``returns`` of the run and ``same`` of the same exposure have one value for each session. Without a
              trade both are those of the cash; ``same`` is None when it cannot be worked out
    leaving   the part of the account at the end that really selling everything at the last close would have taken from it besides: the
              slippage, or its cost by size. The fees and the tax of that sale are in the last value already, as in every total return (measures.curve_of)
    books     None, or where the second program (analyzer/referee.py) worked out another account
    held      of a run that holds all the time: whether it really held the stock (measures.holding_state), and with ``total_return`` and
              ``max_drawdown`` of the stock by itself, which counts when it did not. None for every other run"""
    record, curve = found.record, found.curve
    fills = [fill for fill in record["fills"] if fill["phase"] != "end"]
    same = found.same if fills else curve
    row = measures.core_row("", curve)
    yearly, deepest = row["annualized_return"], row["max_drawdown"]
    report = referee.check(record, found.market, config=None if config is None else account_settings(config), capital=capital)
    if not report.ok:
        logger.error("[Backtest] a run of a search does not add up: %s", report.problems[:2])
    return {
        "figures": {
            "total_return": row["total_return"], "annualized_return": yearly, "max_drawdown": deepest, "sharpe_ratio": row["sharpe"],
            "calmar_ratio": _six(yearly / -deepest) if yearly is not None and deepest else None,
            "closed_trades": sum(not trade["open"] for trade in found.trades), "fills": len(fills),
            "fees_total": round(sum(sum(fill["fees"].values()) for fill in fills), 2) + 0.0, "exposure": _six(found.share),
            "same_exposure_return": None if same is None else _six(same.total)},
        "dates": list(curve.dates), "returns": curve.returns.tolist(), "same": None if same is None else same.returns.tolist(),
        "leaving": leaving(record, found.market.facts, config, found.market),
        "books": None if report.ok else {key: report.problems[0].get(key) for key in ("date", "code")},
        "unfilled": record["unfilled"][:3] if not fills else [], "held": _held(found)}


def _held(found) -> Optional[Dict[str, Any]]:
    if found.stock is None or not any(order["type"] == "hold" for order in found.record["orders"]):
        return None
    row = measures.core_row("", found.stock)
    return {**measures.holding_state(found.record, found.price_label), "total_return": row["total_return"], "max_drawdown": row["max_drawdown"]}


def leaving(record, facts, config, market=None) -> float:
    """What a real sale of everything at the last close would have brought less than the end valuation counts, as a part of ``final_value``; 0
    without ``config``. The end valuation has taken off the fees of that sale: what is left are the slippage, on the tick against the seller as in
    every fill, and the little less that the fees of the lower price are. Where orders pay by their size (``market``: the bars this needs) it is that
    cost, and nothing where they pay nothing."""
    last = record["equity"][-1] if record["equity"] else None
    if config is None or last is None or record["final_value"] <= 0 or config.cost_model == "none":
        return 0.0
    cost = 0.0
    for symbol, shares in last["shares"].items():
        if shares > 0:
            config.know(symbol, facts)
            terms, mark, day = Terms(symbol, config, record["price_mode"] == "real"), last["mark"][symbol], last["date"]
            if config.cost_model == "size":
                closes = market.frame(record["price_mode"])["close"][:day], market.raw["close"][:day]
                cost += float(terms.size_cost("sell", shares, mark, day, UsualDays(market).on(day),
                                              scale=1.0 if terms.real else float(closes[0].iloc[-1] / closes[1].iloc[-1])).money)
                continue
            price = mark * (1 - config.slippage_pct)
            if terms.real:
                price = round_to_tick(price, terms.tick(day, price), "sell")
            fees = [config.fees_for(symbol, "sell", shares, at, day).total for at in (price, mark)]
            cost += shares * (mark - price) + fees[0] - fees[1]
    return cost / record["final_value"]


def one_run(job: Mapping[str, Any], method: Tuple[type, Mapping[str, Any]], start: str, end: str, should_stop=None) -> Dict[str, Any]:
    """kept_of a run of ``method`` on the prices and with the account of ``job``, in this process."""
    settings = lambda: make_broker_config(dict(job["broker"]))                   # noqa: E731  (a run changes its own)
    return kept_of(in_process(method[0], method[1], job["market"], start=start, end=end, capital=job["capital"], config=settings(), mode=job["mode"],
                              label=job["label"], symbol=job["symbol"], currency=job["currency"], warmup=job["warmup"], should_stop=should_stop),
                   settings(), job["capital"])


# ------------------------------------------------------------------ #
#  The processes
# ------------------------------------------------------------------ #

def _portable(methods: Sequence[Tuple[type, Mapping[str, Any]]]) -> Optional[List[List[Any]]]:
    """The methods as JSON for another process, or None when one of them cannot be found or written there."""
    out = []
    for cls, keywords in methods:
        if not cls.__module__.startswith("backtesting.") or getattr(sys.modules.get(cls.__module__), cls.__name__, None) is not cls:
            return None
        try:
            if json.loads(json.dumps(keywords)) != keywords:
                return None
        except (TypeError, ValueError):
            return None
        out.append([cls.__module__, cls.__name__, keywords])
    return out


def _processors() -> int:
    try:
        return len(os.sched_getaffinity(0))
    except AttributeError:
        return os.cpu_count() or 1


class _Runner:
    """One process and the thread that gives it its tasks."""

    def __init__(self):
        dashboard = str(Path(__file__).resolve().parents[1])
        environment = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [dashboard, os.environ.get("PYTHONPATH")])),
                       **{name: "1" for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")}}
        self.process = subprocess.Popen([sys.executable, "-m", "backtesting.sweep_runs"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                        text=True, encoding="utf-8", env=environment, cwd=dashboard)
        self.said: List[str] = []
        threading.Thread(target=self._listen, daemon=True, name="search-log").start()

    def _listen(self) -> None:
        for line in self.process.stderr:
            self.said = [*self.said[-40:], line.rstrip()]

    def ask(self, message: Mapping[str, Any]) -> Dict[str, Any]:
        """The answer to one line. OSError when the process is gone."""
        self.process.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
        self.process.stdin.flush()
        line = self.process.stdout.readline()
        if not line:
            raise OSError(f"a process of the search ended: {' | '.join(self.said[-5:])}")
        return json.loads(line)

    def end(self) -> None:
        if self.process.poll() is None:
            self.process.kill()
        self.process.wait()
        for stream in (self.process.stdin, self.process.stdout):
            try:
                stream.close()
            except OSError:
                pass


class Runners:
    """The processes of one search: started with the first job that is worth them, ended with the search."""

    def __init__(self, most: Optional[int] = None):
        self.most = max(min(MOST, _processors() - 1), 1) if most is None else most
        self._runners: List[_Runner] = []

    def __enter__(self) -> "Runners":
        return self

    def __exit__(self, *_) -> None:
        for runner in self._runners:
            runner.end()
        self._runners = []

    def run(self, job: Mapping[str, Any], tasks: Sequence[Task], should_stop: Callable[[], bool] = lambda: False,
            expected: Optional[int] = None) -> Iterator[Tuple[int, Dict[str, Any]]]:
        """(place in ``tasks``, kept_of the run), in the order they are done. ``expected``: how many runs the whole search has. RunCancelled when
        ``should_stop`` says so; what a run raised is raised."""
        methods = _portable(job["methods"]) if self.most and (expected or len(tasks)) > FEW else None
        left = set(range(len(tasks)))
        if methods is not None:
            try:
                for place, kept in self._beside(job, methods, tasks, should_stop):
                    left.discard(place)
                    yield place, kept
            except OSError:
                logger.exception("[Backtest] a process of the search failed; the rest is worked out in the application")
        for place in sorted(left):
            if should_stop():
                raise RunCancelled("stopped")
            number, start, end = tasks[place]
            yield place, one_run(job, job["methods"][number], start, end, should_stop)

    def _beside(self, job, methods, tasks, should_stop) -> Iterator[Tuple[int, Dict[str, Any]]]:
        while len(self._runners) < min(self.most, len(tasks)):
            self._runners.append(_Runner())
        told = {"job": {**{key: job[key] for key in ("label", "currency", "capital", "broker", "mode", "warmup")},
                        "symbol": dataclasses.asdict(job["symbol"]), "market": job["market"].to_json(), "methods": methods}}
        waiting: "queue.Queue[int]" = queue.Queue()
        for place in range(len(tasks)):
            waiting.put(place)
        done: "queue.Queue[Tuple[Optional[int], Any]]" = queue.Queue()

        def work(runner: _Runner) -> None:
            try:
                runner.ask(told)
                while True:
                    place = waiting.get_nowait()
                    done.put((place, runner.ask({"task": list(tasks[place])})))
            except queue.Empty:
                done.put((None, None))
            except BaseException as wrong:
                done.put((None, wrong))
        runners = self._runners[:len(tasks)]
        for runner in runners:
            threading.Thread(target=work, args=(runner,), daemon=True, name="search-runner").start()
        working = len(runners)
        try:
            while working:
                if should_stop():
                    raise RunCancelled("stopped")
                try:
                    place, answer = done.get(timeout=0.1)
                except queue.Empty:
                    continue
                if place is None:
                    working -= 1
                    if answer is not None:
                        raise answer if isinstance(answer, OSError) else OSError(repr(answer))
                elif "failed" in answer:
                    raise RuntimeError(f"a run of a search failed: {answer['failed']}")
                else:
                    yield place, answer
        except BaseException:
            self.__exit__()                    # what still runs belongs to nobody any more
            raise


def main() -> None:
    """Such a process: a line in, a line out, until the other end closes."""
    out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)                              # whatever prints does not reach the answers
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr)
    if hasattr(os, "nice"):
        os.nice(5)                             # the pages come first
    job: Dict[str, Any] = {}

    for line in sys.stdin:
        message = json.loads(line)
        try:
            if "job" in message:
                given = message["job"]
                job = {**given, "market": MarketData.from_json(given["market"]), "symbol": Symbol(**{**given["symbol"], "legacy_keys": tuple(given["symbol"]["legacy_keys"])}),
                       "methods": [(getattr(importlib.import_module(module), name), keywords) for module, name, keywords in given["methods"]]}
                answer: Dict[str, Any] = {"ready": True}
            else:
                number, start, end = message["task"]
                answer = one_run(job, job["methods"][number], start, end)
        except Exception as wrong:
            logger.exception("a run of the search failed")
            answer = {"failed": type(wrong).__name__}
        out.write(json.dumps(answer, ensure_ascii=False, allow_nan=False) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
