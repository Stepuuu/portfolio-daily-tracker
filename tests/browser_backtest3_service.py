"""The backtest service of schema 3, answered inside the browser for the smokes of the backtest pages.

The answers are the examples of the contract (dashboard/frontend/tests/fixtures/backtest3.json) and a generated
run that adds up (tests/exportBacktest3.mjs --run), so a page can be tested before its route exists. What the
page sent is kept in ``bodies``, how often it asked for a run in ``reads`` and for its checks in ``polls``.
"""
import copy
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import parse_qs, unquote, urlparse

FRONTEND = Path(__file__).resolve().parents[1] / "dashboard/frontend"
#: The capital the service takes for the run's stock when nobody typed one: it pays a lot.
USUAL = 500000


def whole(key, label, default, low, high):
    return {"key": key, "label": label, "type": "integer", "unit": "日", "default": default, "min": low, "max": high, "step": 1, "choices": None}


def method(name, title, summary, params=()):
    return {"id": name, "kind": "preset", "builtin": True, "name": title, "summary": summary, "problem": None, "sha256": None,
            "updated_at": None, "versions": 0, "last_run": None, "params": list(params)}


PRESETS = [method("sma_cross", "双均线", "快线上穿慢线时买入，下穿时卖出。", [whole("fast", "快线", 10, 2, 60), whole("slow", "慢线", 30, 5, 250)]),
           method("buy_and_hold", "一直持有", "第一天买入，不再卖出。")]


def generated_run(years=3, seed=53):
    """A finished run made by the seeded generator of the gallery."""
    made = subprocess.run(["node", "--experimental-strip-types", "tests/exportBacktest3.mjs", "--run", str(years), str(seed)],
                          cwd=FRONTEND, check=True, capture_output=True, text=True)
    return json.loads(made.stdout)


class BacktestService:
    """Answers /api/backtest of one page: a run started here is running for ``steps`` reads and its checks end at the
    fourth; ``gone`` is a run it does not have; ``failure`` (fields of a snapshot) makes the next runs fail."""

    def __init__(self, run):
        self.examples = json.loads((FRONTEND / "tests/fixtures/backtest3.json").read_text())
        self.run, self.steps, self.failure = run, 2, None
        self.bodies, self.kept, self.reads, self.polls, self.starred = [], {}, {}, {}, set()

    def install(self, page):
        page.route("**/api/backtest/**", self.answer)

    def snapshot(self, run_id):
        snapshot = copy.deepcopy(self.run)
        snapshot["run_id"] = snapshot["result"]["run_id"] = run_id
        body = self.kept.get(run_id)
        if body:
            result, params = snapshot["result"], body.get("params", {})
            strategy = {"kind": "strategy" if body.get("strategy") else "preset", "id": body.get("strategy") or body.get("preset"), "params": params}
            result["manifest"]["spec"].update(capital=body.get("capital", USUAL), period={"preset": body.get("period", "3y")}, strategy=strategy)
            result["facts"]["strategy"]["params"].update(params)
            # A record says what its costs were worked out with; a body without it asked for the fixed rate.
            model = body.get("cost_model", "fixed")
            result["manifest"]["spec"].update(cost_model=model, cost_times=body.get("cost_times", 1))
            if model != "fixed":
                named = {"key": "cost_model", "label": "买卖的代价", "value": model, "text": "按单子大小估（往高里估的）" if model == "size" else "不计", "default": False, "group": "cost"}
                result["settings"] = [named if setting["key"] == "slippage_pct" else setting for setting in result["settings"]]
            for setting in result["settings"]:
                if setting["key"] == "capital":
                    setting.update(value=body.get("capital", USUAL), text=f"¥{body.get('capital', USUAL):,.0f}", default="capital" not in body)
                if setting["key"] in params:
                    setting.update(value=params[setting["key"]], text=f"{params[setting['key']]} 日", default=False)
        return snapshot

    def checking(self, trust, done):
        trust = copy.deepcopy(trust)
        trust.update(verdict="running", title="还在检查", text=f"数字已经算好，还在检查有没有用到未来数据（{done}/12），先别下结论。")
        for check in trust["checks"]:
            if check["id"] == "lookahead":
                check.update(status="running", text=f"正在截断行情重跑（{done}/12）。")
        return trust

    def started(self, run_id):
        """The states of a run started here, one per read."""
        snapshot = self.snapshot(run_id)
        self.reads[run_id] = self.reads.get(run_id, 0) + 1
        if run_id in self.kept and self.reads[run_id] <= self.steps:
            return {**snapshot, "status": "running", "stage": "simulate", "stage_label": "模拟交易", "progress": 0.4, "result": None, "finished_at": None}
        if run_id in self.kept and self.failure:
            return {**snapshot, **self.failure, "status": "failed", "result": None}
        return {**snapshot, "result": None}

    def answer(self, route):
        request, url = route.request, urlparse(route.request.url)
        path, query = url.path.removeprefix("/api/backtest"), parse_qs(url.query)
        found = re.fullmatch(r"/runs/([^/]+)(/trust)?", path)
        star = re.fullmatch(r"/history/([^/]+)/star", path)
        known = self.examples.get(f"{request.method} {path}")
        if path == "/runs" and request.method == "POST":
            self.bodies.append(request.post_data_json)
            run_id = f"new{len(self.bodies)}"
            self.kept[run_id] = self.bodies[-1]
            route.fulfill(status=202, json={"run_id": run_id, "status": "queued"})
        elif path == "/runs/preflight":
            # A capital that was left out is one that buys a lot; a typed one stays.
            capital = request.post_data_json.get("capital")
            poor = capital is not None and capital < 200000
            notes = [note for note in known["notes"] if note["id"] == "lot"] if poor else []
            amount = {"value": capital or USUAL, "text": f"¥{capital or USUAL:,.0f}", "default": capital is None}
            settings = [{**setting, **amount} if setting["key"] == "capital" else setting for setting in known["settings"]]
            ticker = request.post_data_json["ticker"]
            other = {} if ticker == known["ticker"] else {"ticker": ticker, "name": None, "currency": {"HKG": "HKD", "SHA": "CNY", "SHE": "CNY"}.get(ticker.split(":")[0], "USD")}
            route.fulfill(json={**known, **other, "ready": not poor, "notes": notes, "settings": settings})
        elif path == "/strategies/library":
            route.fulfill(json={**known, "items": PRESETS + known["items"]})
        elif found and found.group(1) == "replaced":
            route.fulfill(status=404, json={"detail": "用同样的设置后来又回测过一次，记录换成了新的那次。", "errors": [], "replaced_by": "first"})
        elif found and found.group(1) == "gone":
            self.reads["gone"] = self.reads.get("gone", 0) + 1
            route.fulfill(status=404, json={"detail": "没有这次回测"})
        elif found and found.group(2):
            run_id = found.group(1)
            self.polls[run_id] = self.polls.get(run_id, 0) + 1
            done, result = min(12, 3 * self.polls[run_id]), self.run["result"]
            trust = result["trust"] if done == 12 else self.checking(result["trust"], done)
            route.fulfill(json={"checks": {"state": "done" if done == 12 else "running", "done": done, "total": 12}, "trust": trust,
                                "costs": result["costs"], "robust": result["robust"]})
        elif found and "include_result" in query:
            route.fulfill(json=self.started(found.group(1)))
        elif found:
            snapshot = self.snapshot(found.group(1))
            if found.group(1) in self.kept:
                snapshot["checks"] = {"state": "running", "done": 0, "total": 12}
                snapshot["result"]["trust"] = self.checking(snapshot["result"]["trust"], 0)
            route.fulfill(json={**snapshot, "starred": found.group(1) in self.starred})
        elif star:
            self.starred ^= {star.group(1)}
            route.fulfill(json={"run_id": star.group(1), "starred": star.group(1) in self.starred})
        elif path.startswith("/data/series/"):
            route.fulfill(json=self.series(unquote(path.rsplit("/", 1)[1])))
        elif known is not None:
            route.fulfill(json=known)
        else:
            route.continue_()

    def series(self, ticker):
        """Stored bars of the run's stock; every other stock has none."""
        result = self.run["result"]
        stored = ticker == result["facts"]["ticker"]
        bars = {key: result["series"][key] if stored else [] for key in ("dates", "open", "high", "low", "close", "volume", "factor", "share_factor")}
        return {"ticker": ticker, "name": result["facts"]["name"] if stored else None, "currency": "CNY",
                "stored": {"first": bars["dates"][0], "last": bars["dates"][-1]} if stored else None, **bars,
                "events": result["events"] if stored else [], "source": "腾讯财经", "provisional_last": False}
