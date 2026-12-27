"""Bringing stored bars up to date in the background: a few instruments at a time, with progress, plain messages and a stop.

    updates = UpdateService()
    job = updates.start(["SHA:600519", "HKG:00700"])          # an UpdateJob of the pages contract, and again from get(id)
    updates.start(["SHA:600519"], again=True)                 # the whole series anew, whatever is stored
    updates.cancel(job["id"])

One ticker is one ``BarRepository.load_market`` from its first stored day (or ``start``, when that is earlier) up to today, so events, the
second source and the checks come with the bars. A stock of which only bars of an earlier version are there is fetched from their first day.

Sources correct their old prices. An update of a series that reaches the last session and was fetched longer than LOOK_AGAIN ago fetches all
of it once more; so does one whose prices jump without a known reason, or lack days that another source has. Dividends and splits that are in doubt
(actions.in_doubt) are asked for again however young they are: a source can be wrong for some minutes. What is running when a job is cancelled is finished, what waits is not
begun. Jobs live in memory; the bars that are there stay whatever happens to a job."""
from __future__ import annotations

import logging
import secrets
import threading
from collections import OrderedDict, deque
from datetime import timedelta
from typing import Any, Callable, Deque, Dict, List, Optional, Sequence, Tuple

import pandas as pd

from backtesting.contracts import BarsUnavailableError
from backtesting.data.actions import in_doubt
from backtesting.data.quality import DataQualityError
from backtesting.data.repository import ONLY_HIS, BarRepository
from backtesting.data.store import DataStore, _aware
from backtesting.data.find import find
from backtesting.data.symbols import SymbolError, resolve
from backtesting.storage import why_not_written
from core.provider_errors import log_failure
from core.texts import msg

logger = logging.getLogger(__name__)

WORKERS = 3                    # instruments at the same time, over all jobs: the providers drop connections that come too fast
DEFAULT_YEARS = 11             # a new instrument: ten years of runs and the bars their averages need before
JOBS_KEPT = 20
LOOK_AGAIN = timedelta(hours=20)


class _Job:
    def __init__(self, tickers: Sequence[str], start: Optional[str], again: bool = False):
        self.id, self.start, self.again, self.cancelled = secrets.token_hex(6), start, again, False
        self.items = [{"ticker": ticker, "status": "waiting", "added": 0, "last": None, "message": None} for ticker in tickers]

    @property
    def status(self) -> str:
        if any(item["status"] == "running" for item in self.items) or not self.cancelled and any(item["status"] == "waiting" for item in self.items):
            return "running"
        return "cancelled" if self.cancelled else "done"

    def to_dict(self) -> Dict[str, Any]:
        return {"id": self.id, "status": self.status, "done": sum(item["status"] in ("done", "failed") for item in self.items),
                "total": len(self.items), "items": [dict(item) for item in self.items]}


class UpdateService:
    """``repository``: makes the BarRepository of one download; ``now``: the clock."""

    def __init__(self, repository: Callable[[], BarRepository] = BarRepository, now: Callable[[], Any] = pd.Timestamp.now):
        self.repository, self.now = repository, now
        self._lock, self._queue, self._alive = threading.Condition(), deque(), 0       # type: Tuple[threading.Condition, Deque, int]
        self._jobs: "OrderedDict[str, _Job]" = OrderedDict()
        self._tickers: Dict[str, threading.Lock] = {}

    def start(self, tickers: Sequence[str], start: Optional[str] = None, again: bool = False) -> Dict[str, Any]:
        """Begin a job; the same ticker is taken once. ``again``: whole series anew, also over what is stored."""
        job = _Job(list(dict.fromkeys(tickers)), start, again)
        with self._lock:
            self._jobs[job.id] = job
            while len(self._jobs) > JOBS_KEPT:
                old = next((key for key, kept in self._jobs.items() if kept.status != "running"), None)
                if old is None:
                    break
                del self._jobs[old]
            self._queue.extend((job, item) for item in job.items)
            while self._alive < min(WORKERS, len(self._queue)):
                self._alive += 1
                threading.Thread(target=self._work, daemon=True, name="backtest-update").start()
            return job.to_dict()

    def get(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            job = self._jobs.get(job_id)
            return None if job is None else job.to_dict()

    def latest(self) -> Optional[Dict[str, Any]]:
        """The job begun last, for a page that is opened again."""
        with self._lock:
            return next(reversed(self._jobs.values())).to_dict() if self._jobs else None

    def cancel(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            waiting = [item for item in job.items if item["status"] == "waiting"]
            if waiting:
                job.cancelled = True
                for item in waiting:
                    item["message"] = msg("已取消，没有更新。")
                self._queue = deque(row for row in self._queue if row[0] is not job)
            self._lock.notify_all()
            return job.to_dict()

    def stop(self) -> None:
        """The application ends: nothing that waits is begun any more."""
        with self._lock:
            for job_id in list(self._jobs):
                self.cancel(job_id)

    def wait(self, job_id: str, timeout: float) -> Optional[Dict[str, Any]]:
        """The job when it has ended, or as it is after ``timeout`` seconds."""
        with self._lock:
            self._lock.wait_for(lambda: job_id not in self._jobs or self._jobs[job_id].status != "running", timeout)
        return self.get(job_id)

    # ------------------------------------------------------------------ #

    def _work(self) -> None:
        while True:
            with self._lock:
                if not self._queue:
                    self._alive -= 1
                    return
                job, item = self._queue.popleft()
                item["status"] = "running"
                own = self._tickers.setdefault(item["ticker"], threading.Lock())
            with own:
                found = self._update(item["ticker"], job.start, job.again)
            with self._lock:
                item.update(found)
                self._lock.notify_all()

    def _update(self, ticker: str, start: Optional[str], again: bool = False) -> Dict[str, Any]:
        """The end of one item. Never raises."""
        try:
            added, last, message = self._load(ticker, start, again)
            return {"status": "done", "added": added, "last": last, "message": message}
        except (BarsUnavailableError, DataQualityError, SymbolError) as exc:                   # the application's own words
            return {"status": "failed", "message": exc.args[0] if exc.args else str(exc)}
        except Exception as exc:                                                              # noqa: BLE001 (told in fixed words, logged)
            unwritten = why_not_written(exc)
            if unwritten:
                logger.error("[Backtest] the update of %s could not be stored", ticker, exc_info=True)
                return {"status": "failed", "message": msg("没有存下来：{why}。已经存的行情没有变。", why=unwritten)}
            return {"status": "failed", "message": msg("没有更新成功：{why}", why=log_failure(logger, f"the update of {ticker}", exc))}

    def _load(self, ticker: str, start: Optional[str], again: bool = False) -> Tuple[int, Optional[str], Optional[str]]:
        repo, sym, now = self.repository(), resolve(ticker), self.now()
        before = repo.available(sym).get("")
        today = DataStore.exchange_day(now, sym.market)
        usual = (today - pd.DateOffset(years=DEFAULT_YEARS)).strftime("%Y-%m-%d")
        old = [] if before else [row["first"] for row in repo.store.old_series(sym.store_keys)]
        first = min(day for day in (start, before and before["first"], None if start or before else usual, *old) if day)
        last = today.strftime("%Y-%m-%d")
        if before and repo.keeps_his(sym):       # no prices are asked for; dividends and what they are compared with are
            repo.load_market(sym.ticker, before["first"], before["last"], now=now, events_again=_events_in_doubt(repo, sym))
            return 0, before["last"], ONLY_HIS
        try:
            market = repo.load_market(sym.ticker, first, last, now=now, again=again)
        except BarsUnavailableError as exc:
            if repo.refused:
                raise BarsUnavailableError(repo.refused) from None
            if before:
                raise
            logger.info("[Backtest] no bars for %s: %s", ticker, exc)
            raise BarsUnavailableError(msg("没有下载到 {ticker} 的行情。先看看代码对不对；代码没错的话，是行情来源暂时没有回答，过几分钟再试。", ticker=ticker)) from None
        if repo.refused:
            raise BarsUnavailableError(repo.refused)
        if market.coverage.offline:
            raise BarsUnavailableError(msg("行情来源没有回答，没有更新；已经存的行情没有变。请稍后再试。"))
        changed = repo.corrected
        if market.coverage.cached and not again and self._worth_another_look(market, now):
            # A jump without a reason may be prices of two kinds beside each other: then what is stored is no measure of the new. Or a split
            # that no source knew when they were asked.
            jumps = _is_bad(market, "moves")
            try:
                if not jumps:
                    repo.fetch_whole(sym, first, last, now)
                market, changed = repo.load_market(sym.ticker, first, last, now=now, again=jumps), repo.corrected
            except BarsUnavailableError as exc:
                if repo.refused:
                    raise
                logger.info("[Backtest] %s was not fetched once more: %s", ticker, exc)
        if not again and not repo.events_asked and _events_in_doubt(repo, sym):
            market = repo.load_market(sym.ticker, first, last, now=now, events_again=True)
        after = repo.available(sym).get("") or {"rows": 0, "last": None}
        added = after["rows"] - (before["rows"] if before else 0)
        return max(added, 0), after["last"], _said(market, added, changed, renewed=repo.events_renewed, doubt=_events_in_doubt(repo, sym))

    @staticmethod
    def _worth_another_look(market, now) -> bool:
        if _is_bad(market, "moves", "sessions"):
            return True
        fetched = market.coverage.fetched_at
        return fetched is None or _aware(now) - _aware(fetched) > LOOK_AGAIN


def _is_bad(market, *names: str) -> bool:
    return any(check.id in names and check.status == "bad" for check in market.checks)


def _events_in_doubt(repo: BarRepository, sym) -> bool:
    """Asking for the stored dividends and splits once more can change something."""
    stored = repo.store.load_actions(sym.ticker) if sym.adjustable else None
    return stored is not None and in_doubt(stored["actions"], stored["notes"], stored["silent"])


def _said(market, added: int, changed: int = 0, renewed: bool = True, doubt: bool = False) -> Optional[str]:
    """What a person should know about an update that worked; None when there is nothing to say. ``renewed``: the dividends were got when they were
    asked for; ``doubt``: something about them is still open after that."""
    wrong = next((check for check in market.checks if check.status == "bad"), None)
    if wrong is not None:
        return wrong.text
    if changed:
        return msg("有 {count} 天的收盘价，来源后来改过，已经换成新的。用旧价格做的回测会注明。", count=changed)
    if market.coverage.ends_early:
        return msg("最近一个交易日的行情还没有发布，晚一点再更新。")
    if not renewed:
        return msg("行情更新了，分红和拆股这次没有问到，用的还是以前存的。过一会儿再更新一次。")
    if added > 0:
        return None
    if doubt:
        return msg("行情已经是最新的，分红和拆股又问了一次，还有疑问：{why}", why=next(check.text for check in market.checks if check.id == "events"))
    return msg("今天的行情要收盘以后才有。") if market.coverage.provisional_last_bar else msg("已经是最新的。")


def update_tickers(texts: Sequence[str]) -> List[str]:
    """Tickers as they are kept, from what a person typed; SymbolError names the one that is not understood."""
    return list(dict.fromkeys(find(text).ticker for text in texts))
