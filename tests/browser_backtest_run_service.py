"""What the start page and the result page ask beyond ``browser_backtest3_service.py``: stored prices with lines, what holding was like,
the list of stored stocks, records, downloads, a rule as a sentence, own code, and the AI reading.

``stored`` are the stocks with bars (the run's own stock has them); the others have none until they are downloaded here. ``holdings`` are
invented positions of public stocks, laid over the account the app is running with.
"""
import copy
import json
import re
import subprocess
from urllib.parse import parse_qs, unquote, urlparse

from browser_backtest3_service import FRONTEND, PRESETS, BacktestService, method, whole

CODE = '''"""快线在慢线上方时拿着，跌破就卖。"""
from backtesting.write import *

名称 = "双均线"
快线 = 参数("快线", 10, 最小=2, 最大=60, 单位="日")
慢线 = 参数("慢线", 30, 最小=5, 最大=250, 单位="日")


def 每天(天):
    快 = 天.均线(快线)
    慢 = 天.均线(慢线)
    if 快 > 慢 and not 天.持有:
        天.买入()
        天.记("快线在慢线上方，准备买入")    # 按明天的开盘价成交
    if 快 < 慢 and 天.持有:
        天.卖出()
        天.记("快线跌破慢线，准备卖出")
'''
RULE = {"version": 2, "name": "站上均线且放量",
        "entry": {"all": [{"rule": "compare", "left": {"indicator": "close"}, "op": "cross_above", "right": {"indicator": "sma", "period": 20}},
                          {"rule": "compare", "left": {"indicator": "volume"}, "op": ">", "right": {"indicator": "volume_sma", "period": 20, "times": 1.5}}]},
        "exits": [{"rule": "compare", "left": {"indicator": "close"}, "op": "cross_below", "right": {"indicator": "sma", "period": 20}}], "stop_pct": 0.08}
METHODS = PRESETS + [
    method("ma_trend", "均线趋势", "收盘价站上 N 日均线就买入，跌破这条均线就卖出。", [whole("period", "均线天数", 20, 2, 250)]),
    method("rsi_rebound", "超跌反弹", "RSI(14) 低于 30 视为超跌买入；高于 70、拿满 20 日或亏 8% 就卖出。", [
        whole("buy_below", "RSI 低于多少时买入", 30, 5, 50), whole("sell_above", "RSI 高于多少时卖出", 70, 50, 95), whole("max_hold_days", "最长持有", 20, 1, 250)]),
    method("breakout", "突破", "收盘价创 N 日新高就买入，跌破 M 日最低价就卖出。", [whole("high_days", "创几日新高买入", 20, 2, 250), whole("low_days", "跌破几日最低卖出", 10, 2, 250)])]
OWN = {"id": "custom:s_c0de77a2", "kind": "rule", "builtin": False, "name": "站上均线且放量", "summary": "站上 20 日均线并且放量时买入，跌破均线卖出。", "params": [],
       "problem": None, "sha256": "91ab", "updated_at": "2026-12-20T20:00:00+08:00", "versions": 2, "last_run": None}
HOLDINGS = [("SHA:600519", "贵州茅台", "CNY", "100", "1490.26"), ("HKG:00700", "腾讯控股", "HKD", "300", "520.5"), ("NASDAQ:AAPL", "苹果", "USD", "40", "245.1")]
SEEN = [("SHA:510300", "沪深300ETF", "etf"), ("SHE:300750", "宁德时代", "stock"), ("NASDAQ:NVDA", "英伟达", "stock")]
READING = {"status": "completed", "source": "llm", "analysis": "策略比一直持有多赚一些，但全靠一笔大赚。\n\n去掉这一笔，三年几乎不赚钱。",
           "lessons": ["十二笔交易里只有一笔超过两成。", "夏普的范围跨过 0。"], "improvements": ["换一段时间再跑一次。", "看看别的股票上是不是也这样。"]}


def average(values, days):
    out, total = [], 0.0
    for at, value in enumerate(values):
        total += value - (values[at - days] if at >= days else 0)
        out.append(round(total / days, 4) if at >= days - 1 else None)
    return out


def strength(values, days):
    out, up, down = [None], 0.0, 0.0
    for at in range(1, len(values)):
        change = values[at] - values[at - 1]
        if at <= days:
            up, down = up + max(change, 0) / days, down + max(-change, 0) / days
        else:
            up, down = (up * (days - 1) + max(change, 0)) / days, (down * (days - 1) + max(-change, 0)) / days
        out.append(round(100 * up / (up + down), 2) if at >= days and up + down else None)
    return out


class RunPageService(BacktestService):
    """``source``: None (a ready-made method), "code" or "rule". ``records`` are the rows of the history."""

    def __init__(self, run, holdings=True, source=None, records=6):
        super().__init__(run)
        self.holdings, self.source = HOLDINGS if holdings else [], source
        self.downloaded, self.updates, self.asked, self.readings = set(), {}, [], {}
        # cut: records whose checks were cut short. finished: for which they were asked. unsaved: why the results could not be kept.
        self.cut, self.finished, self.refuse_checks, self.unsaved, self.saved = set(), [], False, None, []
        self.records = [self.record(index) for index in range(records)]
        self.catalog = [(self.stock, self.run["result"]["facts"]["name"], "stock")] + SEEN if holdings else []

    @property
    def stock(self):
        return self.run["result"]["facts"]["ticker"]

    def install(self, page):
        page.route("**/api/backtest/**", self.answer)
        page.route("**/api/today", self.today)

    def today(self, route):
        payload = route.fetch().json()
        pattern = payload["accounts"][0]["positions"][0]
        payload["accounts"][0]["positions"] = [
            {**pattern, "ticker": ticker, "identity": ticker, "name": name, "currency": currency, "quantity": quantity, "price": price, "market_value_cny": str(900000 - 100000 * place)}
            for place, (ticker, name, currency, quantity, price) in enumerate(self.holdings)]
        for account in payload["accounts"][1:]:
            account["positions"] = []
        route.fulfill(json=payload)

    def record(self, index):
        base, result = self.examples["GET /history"]["runs"][0], self.run["result"]
        value = [point for point in result["series"]["equity"] if point is not None]
        spark = [value[int(at * (len(value) - 1) / 59)] / value[0] for at in range(60)]
        names = [("贵州茅台 · 双均线", "快线 10 · 慢线 30", "SHA:600519"), ("贵州茅台 · 双均线", "快线 20 · 慢线 60", "SHA:600519"), ("腾讯控股 · 均线趋势", "快线 20", "HKG:00700"),
                 ("苹果 · 站上均线且放量", "均线天数 20 · 倍数 1.5", "NASDAQ:AAPL"), ("沪深300ETF · 一直持有", "", "SHA:510300"), ("贵州茅台 · 均线趋势", "快线 20", "SHA:600519")]
        title, params, ticker = names[index % len(names)]
        total, excess = [(0.2038, 0.0578), (0.0912, -0.0548), (0.3121, 0.1207), (-0.0833, -0.4110), (0.1460, None), (0.0304, None)][index % 6]
        trust = ["warn", "ok", "warn", "bad", "unknown", None][index % 6]
        return {**base, "run_id": f"kept{index}", "title": title, "params_text": params, "ticker": ticker, "total_return": total, "excess": excess, "trust": trust,
                "era": "legacy" if trust is None else "current", "max_drawdown": [-0.1892, -0.2214, -0.1533, -0.3310, -0.1248, -0.2020][index % 6],
                "sharpe": [0.39, 0.21, 0.88, -0.22, 0.6, None][index % 6], "run_date": f"2026-12-{25 - index:02d} 21:{10 + index}:00",
                "first_date": result["facts"]["first_date"], "last_date": result["facts"]["last_date"], "spark": spark if index % 3 else spark[::-1]}

    def snapshot(self, run_id):
        snapshot = super().snapshot(run_id)
        result = snapshot["result"]
        if self.source:
            result["source"] = {"kind": "code", "code": CODE} if self.source == "code" else {"kind": "rule", "rule": RULE}
            result["file_id"], result["source_sha256"] = "custom:s_c0de77a2", "91ab"
        if run_id in self.cut:
            snapshot["checks"] = {"state": "stopped", "done": 3, "total": 12}
        if self.unsaved and run_id not in self.saved:
            snapshot.update(saved_to_history=False, save_note=self.unsaved)
        result["costs"].update(break_even_slippage=0.0031, break_even_text="每边滑点到 0.31% 时，就和一直持有打平。")
        result["manifest"].setdefault("coverage", [{
            "ticker": self.stock, "adjust": "real", "rows": len(result["series"]["dates"]), "first": result["series"]["dates"][0], "last": result["series"]["dates"][-1],
            "source": "腾讯财经", "fetched_at": "2026-12-25T18:00:00+08:00"}])
        if run_id in self.kept and self.kept[run_id].get("params"):
            # Another setting gives other figures: enough to see a comparison.
            own = result["core"]["strategy"]
            own.update(total_return=0.1131, max_drawdown=-0.2204, sharpe=0.27)
        return snapshot

    def answer(self, route):
        request, url = route.request, urlparse(route.request.url)
        path, query = url.path.removeprefix("/api/backtest"), {key: value[0] for key, value in parse_qs(url.query).items()}
        ticker = unquote(path.rsplit("/", 1)[1])
        self.asked.append((request.method, path, query))
        if path.startswith("/data/series/"):
            route.fulfill(json=self.bars(ticker, query))
        elif path.startswith("/data/stats/"):
            route.fulfill(json=self.holding(ticker)) if self.has(ticker) else route.fulfill(status=404, json={"detail": "还没有这只股票的行情"})
        elif path == "/data/catalog":
            one = self.examples["GET /data/catalog"]["items"][0]
            items = [{**one, "ticker": code, "name": name, "kind": kind, "status": "ok", "problems": 0, "gaps": [], "fetched_at": f"2026-12-{25 - at:02d}T18:00:00+08:00"}
                     for at, (code, name, kind) in enumerate(self.catalog)]
            route.fulfill(json={"kept": True, "items": items})
        elif path == "/data/update":
            wanted = request.post_data_json["tickers"][0]
            self.updates["u1"] = [wanted, 0]
            route.fulfill(status=202, json=self.job(wanted, False))
        elif path.startswith("/data/update/"):
            wanted = self.updates[ticker]
            wanted[1] += 1
            if wanted[1] > 1:
                self.downloaded.add(wanted[0])
            route.fulfill(json=self.job(wanted[0], wanted[1] > 1))
        elif path == "/history":
            route.fulfill(json={"total": len(self.records), "stats": {"total_runs": len(self.records), "kept": True}, "runs": self.records[:int(query.get("limit", 50))]})
        elif path == "/strategies/library":
            known = self.examples["GET /strategies/library"]
            route.fulfill(json={**known, "items": [OWN, *(item for item in known["items"] if not item["builtin"]), *METHODS]})
        elif path == "/strategies/check":
            route.fulfill(json={**self.examples["POST /strategies/check"], "python": CODE})
        elif path.startswith("/strategies/files/"):
            route.fulfill(json={"kind": "code", "code": CODE, "sha256": "91ab"})
        elif path.endswith("/reflect"):
            run_id = path.split("/")[2]
            self.readings[run_id] = 0
            route.fulfill(status=202, json={"run_id": run_id, "reflection": {"status": "pending", "result": None, "message": None}})
        elif re.fullmatch(r"/runs/[^/]+/checks", path):
            run_id = path.split("/")[2]
            self.finished.append(run_id)
            if self.refuse_checks:
                route.fulfill(status=409, json={"detail": "这次回测用的行情已经变了，剩下的检查没法补做。"})
            else:
                route.fulfill(status=202, json={**self.snapshot(run_id), "result": None, "checks": {"state": "waiting", "done": 0, "total": 12}})
        elif re.fullmatch(r"/runs/[^/]+/save", path):
            self.saved.append(path.split("/")[2])
            route.fulfill(json={"run_id": self.saved[-1], "saved": True})
        elif path.endswith("/rerun"):
            self.kept["again"] = {}
            route.fulfill(status=202, json={"run_id": "again", "status": "queued"})
        else:
            super().answer(route)

    def started(self, run_id):
        snapshot = super().started(run_id)
        if run_id in self.readings:
            self.readings[run_id] += 1
            snapshot["reflection"] = {"status": "completed", "result": READING, "message": None} if self.readings[run_id] > 1 else {"status": "pending", "result": None, "message": None}
        return snapshot

    def job(self, ticker, done):
        item = {"ticker": ticker, "status": "done" if done else "running", "added": 733 if done else 0, "last": "2026-12-24" if done else None, "message": None}
        return {"id": "u1", "status": "done" if done else "running", "done": int(done), "total": 1, "items": [item]}

    def has(self, ticker):
        return ticker == self.stock or ticker in self.downloaded

    def bars(self, ticker, query):
        whole = self.series(self.stock) if self.has(ticker) else self.series("none")
        whole.update(ticker=ticker, name=dict((code, name) for code, name, *_ in HOLDINGS + SEEN).get(ticker), indicators=[])
        close, colours = whole["close"], []
        for spec in filter(None, query.get("lines", "").split(",") if close else []):
            kind, days = spec.split(":")[:2]
            known = [at for at, price in enumerate(close) if price is not None]
            values = (average if kind == "sma" else strength)([close[at] for at in known], int(days))
            worked = [None] * len(close)
            for at, value in zip(known, values):
                worked[at] = value
            colours.append({"key": spec, "label": f"{kind.upper()} {days}", "pane": "price" if kind == "sma" else "own", "group": kind if kind != "sma" else "price",
                            "scale": "price" if kind == "sma" else "none", "values": worked})
        first = next((at for at, day in enumerate(whole["dates"]) if day >= query.get("start", "")), 0)
        for key in ("dates", "open", "high", "low", "close", "volume", "factor", "share_factor"):
            whole[key] = whole[key][first:]
        whole["indicators"] = [{**line, "values": line["values"][first:]} for line in colours]
        whole["events"] = [event for event in whole["events"] if whole["dates"] and event["date"] >= whole["dates"][0]]
        return whole

    def holding(self, ticker):
        core = self.run["result"]["core"]["hold"]
        one = {"total_return": core["total_return"], "annualized_return": core["annualized_return"], "volatility": core["volatility"], "max_drawdown": core["max_drawdown"], "sharpe": core["sharpe"]}
        spans = [{"key": key, "start": "2023-12-25", **one} for key in ("1y", "3y", "all")]
        return {**self.examples["GET /data/stats/{ticker}"], "ticker": ticker, "spans": spans}



def with_rsi(run, low, high):
    """The run as one of a rule that buys below one number of the RSI and sells above another."""
    run = copy.deepcopy(run)
    result, compare = run["result"], lambda op, number: {"rule": "compare", "left": {"indicator": "rsi", "period": 14}, "op": op, "right": number}
    close = result["series"]["close"]
    known = [at for at, price in enumerate(close) if price is not None]
    values = [None] * len(close)
    for at, value in zip(known, strength([close[at] for at in known], 14)):
        values[at] = value
    result["series"]["indicators"] = [{"key": "rsi_14", "label": "RSI 14", "pane": "own", "group": "rsi", "scale": "none", "values": values}]
    result["source"] = {"kind": "rule", "rule": {"version": 2, "name": "RSI 反弹", "position_pct": 100, "entry": compare("<", low), "exits": [compare(">", high)]}}
    return run


def busy_run(years=10, seed=11):
    """A finished run of the gallery's generator that trades so often that its marks run into each other."""
    script = (f"const made = await import('./src/pages/dev/backtest3Run.ts'); const run = made.makeRun({{ years: {years}, seed: {seed}, fast: 3, slow: 9 }}); "
              "process.stdout.write(JSON.stringify(made.snapshotOf(run)))")
    printed = subprocess.run(["node", "--experimental-strip-types", "--input-type=module", "-e", script], cwd=FRONTEND, check=True, capture_output=True, text=True)
    return json.loads(printed.stdout)


def run_of(kind, years=3, seed=53):
    """A finished run of the gallery's generator in one of its states: "none" (no trades), "legacy" (an old record), "checking"."""
    change = {"none": "made.withoutTrades(run)", "legacy": "made.legacyRun(run)", "checking": "made.stillChecking(run, 3, 12)"}[kind]
    script = (f"const made = await import('./src/pages/dev/backtest3Run.ts'); const run = made.makeRun({{ years: {years}, seed: {seed} }}); "
              f"process.stdout.write(JSON.stringify(made.snapshotOf({change})))")
    printed = subprocess.run(["node", "--experimental-strip-types", "--input-type=module", "-e", script], cwd=FRONTEND, check=True, capture_output=True, text=True)
    return json.loads(printed.stdout)
