"""写策略 without the service: the strategies are the real ones, the runs are made up.

Texts are checked, saved and compared by the real ``strategies/library.py`` in a folder of its own, so what the page
shows about a rule or a line of code is what the service says about it. A run is a generated one that adds up
(``generated_run``): another text gives another run, and ``broken`` makes the next ones fail where a strategy fails.
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import re
from urllib.parse import unquote, urlparse

from backtesting.strategies import indicators, library, spec
from browser_backtest3_service import PRESETS, BacktestService, generated_run

SWITCH = "TRACKER_ALLOW_CUSTOM_STRATEGIES"
RIGHTS = "自己写的代码在这台电脑上运行，有这个程序的全部权限。"
NAMES = {"SHA:600519": "贵州茅台", "SHA:510300": "沪深300ETF", "HKG:00700": "腾讯控股", "NASDAQ:AAPL": "苹果"}


def pool(seeds=(53, 7, 21, 88, 35)):
    """Finished runs of one stock, as different as the seeds."""
    return [generated_run(3, seed) for seed in seeds]


class WriteService(BacktestService):
    """``folder``: where the strategies lie. ``missing``: stocks without stored bars. ``away``: the service does not answer."""

    def __init__(self, runs, folder: Path):
        super().__init__(runs[0])
        self.runs, self.folder = runs, folder
        self.missing, self.away, self.broken, self.empty = set(), False, None, False
        self.calls, self.texts = [], {}
        self.last, self.stale = {}, False                 # {strategy: its last run}; the stored bars end some days ago until a run fetches the rest
        self.recorded = set()

    @property
    def library(self):
        return library.Library(self.folder / "files", self.folder / "library.db")

    @staticmethod
    def allow(on):
        os.environ[SWITCH] = "1" if on else "0"

    # -- runs

    def text_of(self, body):
        """The text a run is made of, as it was when the run began."""
        run_id = next((key for key, kept in self.kept.items() if kept is body), None)
        if run_id not in self.texts:
            self.texts[run_id] = self._text_of(body)
        return self.texts[run_id]

    def _text_of(self, body):
        if "rule" in body:
            return {"kind": "rule", "rule": body["rule"]}
        if "code" in body:
            return {"kind": "code", "code": body["code"]}
        if body.get("strategy"):
            return self.library.source(body["strategy"])
        return None

    def number_of(self, body):
        """Which run a text gives: its name says nothing, its numbers do."""
        said = {key: value for key, value in (self.text_of(body) or {}).items() if key in ("code", "rule")}
        if "rule" in said:
            said["rule"] = {**said["rule"], "name": ""}
        said = json.dumps([said, body.get("params"), body.get("ticker"), body.get("period")], sort_keys=True, ensure_ascii=False)
        return int(hashlib.sha256(re.sub(r'(名称|name) = \S+', "", said).encode()).hexdigest(), 16) % len(self.runs)

    def snapshot(self, run_id):
        body = self.kept.get(run_id)
        self.run = self.runs[self.number_of(body)] if body else self.runs[0]
        snapshot = super().snapshot(run_id)
        if not body:
            return snapshot
        snapshot["saved_to_history"] = run_id in self.recorded or ("strategy" in body and body.get("save") is not False)       # as the service decides
        result, text = snapshot["result"], self.text_of(body)
        ticker = body["ticker"]
        result["facts"].update(ticker=ticker, name=NAMES.get(ticker, ticker.split(":")[-1]))
        result["source"], result["file_id"] = text, body.get("strategy") or body.get("file_id")
        result["manifest"]["spec"]["ticker"] = ticker
        if body.get("strategy"):
            result["source_sha256"] = (text or {}).get("sha256")
        label = body.get("label") or "这个策略"
        result["core"]["strategy"]["label"] = label
        if text and text["kind"] == "rule":
            days = len(result["series"]["dates"]) - result["series"]["window"]
            checked, _ = spec.check_spec(text["rule"])
            result["conditions"] = [{"label": name, "true_days": (len(name) * 37 + 53 * place) % 260, "days": days}
                                    for place, (_, name, _) in enumerate(spec.conditions(checked))] if checked else []
            result["logs"] = []
        elif text:
            result["conditions"] = []
            result["logs"] = [{"date": trade["buy_date"], "level": "info", "text": f"买入，收盘 {trade['buy_price']:.2f}", "line": 9} for trade in result["trades"]] if "self.log" in text["code"] else []
        if self.empty:
            result["trades"], result["logs"] = [], []
            result["core"]["strategy"].update(total_return=None, max_drawdown=None, sharpe=None, win_rate=None, closed_trades=0, exposure=0)
            result["conditions"] = [{**item, "true_days": 0 if not place else item["true_days"]} for place, item in enumerate(result["conditions"])]
        return snapshot

    def started(self, run_id):
        self.failure = None
        if self.broken and run_id in self.kept:
            self.failure = self.broken(self.text_of(self.kept[run_id]) or {})
        return super().started(run_id)

    # -- answers

    def answer(self, route):
        request, url = route.request, urlparse(route.request.url)
        path = unquote(url.path.removeprefix("/api/backtest"))
        self.calls.append(f"{request.method} {path}")
        if self.away:
            return route.fulfill(status=503, json={"detail": "后端暂时没有响应"})
        if path == "/runs/preflight":
            return route.fulfill(json=self.preflight(request.post_data_json))
        if request.method == "POST" and re.fullmatch(r"/runs/new\d+/save", path):
            self.recorded.add(path.split("/")[2])
            return route.fulfill(json={"run_id": path.split("/")[2], "saved": True})
        if path.startswith("/data/update"):
            return route.fulfill(json=self.update(request))
        if not path.startswith("/strategies/"):
            super().answer(route)
            if path == "/runs":
                self.stale = False
                self.text_of(self.bodies[-1])
            return None
        try:
            route.fulfill(json=self.strategies(request.method, path, request.post_data_json if request.method in ("POST", "PUT") else None))
        except library.LibraryError as error:
            more = {}
            if isinstance(error, library.Conflict):
                more["current"] = error.current
            if isinstance(error, library.Refused):
                more.update(problem=error.problem, problems=error.problems)
            route.fulfill(status=error.status, json={"detail": str(error), **more})

    def preflight(self, body):
        known = self.examples["POST /runs/preflight"]
        missing = body["ticker"] in self.missing
        return {**known, "ready": True, "notes": [], "currency": "CNY" if body["ticker"][:3] in ("SHA", "SHE", "BJS") else "HKD" if body["ticker"].startswith("HKG") else "USD",
                "data": {**known["data"], "state": "missing" if missing else "stale" if self.stale else "ready"}}

    def update(self, request):
        if request.method == "POST":
            self.missing -= set(request.post_data_json.get("tickers", []))
        example = copy.deepcopy(self.examples["POST /data/update"])
        return {**example, "status": "done", "done": 1, "total": 1, "items": [{**example["items"][0], "status": "done"}]}

    def strategies(self, method, path, body):
        store = self.library
        if path == "/strategies/library":
            return {"items": PRESETS + [{**item, "last_run": self.last.get(item["id"])} for item in store.items()], "code": {**library.code_switch(), "rights": RIGHTS}, "indicators": indicators.listed(), "templates": library.template_items()}
        if path == "/strategies/check":
            assert set(body) <= {"kind", "code", "rule", "load"}, body.keys()                      # the service takes no others
            return library.check(body, load=bool(body.pop("load", False)))
        if path == "/strategies/files":
            return store.create(body.pop("name"), body, body.pop("note", "") or "")
        if method == "DELETE" and path.endswith("/draft"):
            store.forget_draft(path.split("/")[3])
            return store.read(path.split("/")[3])
        found = re.fullmatch(r"/strategies/files/([^/]+)(?:/versions(?:/(\w+))?)?", path)
        name, sha = found.groups()
        if path.endswith("/versions"):
            return store.versions(name)
        if sha:
            return store.version(name, sha)
        if method == "GET":
            return store.read(name)
        if method == "PUT":
            return store.save(name, body, body.pop("base_sha256"), body.pop("note", "") or "")
        store.delete(name)
        return {"deleted": name}
