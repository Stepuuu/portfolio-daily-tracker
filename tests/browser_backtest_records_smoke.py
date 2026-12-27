"""记录 and 对比 in a real browser, with the routes of schema 3 answered inside it.

* Thousands of records: only the rows in view exist, the page scrolls to any of them, finding, filters and order are in the
  address and come back with Back.
* A record by mouse and by keyboard: star, note (kept when it cannot be saved), delete and take back, tick, compare.
* Records of the old method: said in one sentence, run again one after another, the new figures under the old ones.
* A comparison: the better value has a word, one day under the crosshair in every line, what differs, code line by line; and
  no value is called better when the runs may not be compared.
* Nothing kept yet, runs that are gone, every width in both themes, and a phone by touch.
Set TRACKER_SCREENSHOT_DIR to keep screenshots.
"""
import copy
from contextlib import ExitStack
from datetime import date, datetime, timedelta, timezone
import os
from pathlib import Path
import random
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from urllib.parse import parse_qs, unquote, urlparse

from playwright.sync_api import expect, sync_playwright

from browser_backtest3_service import BacktestService, generated_run
from runner_date import create_demo_argv

ROOT = Path(__file__).resolve().parents[1]
WIDTHS = {1440: 900, 1100: 800, 390: 844}
SIDEWAYS = """(() => [document.documentElement, document.getElementById('main')].map((area) => area.scrollWidth - area.clientWidth)
  .reduce((most, more) => Math.max(most, more), 0))()"""
TODAY = datetime.now(timezone(timedelta(hours=8))).replace(tzinfo=None)

STOCKS = [("SHA:600519", "贵州茅台", "CNY"), ("SHE:300750", "宁德时代", "CNY"), ("HKG:00700", "腾讯控股", "HKD"), ("NASDAQ:AAPL", "苹果", "USD"),
          ("SHA:510300", "沪深300ETF", "CNY"), ("HKG:09988", "阿里巴巴-W", "HKD"), ("NASDAQ:NVDA", "英伟达", "USD")]
METHODS = [("sma_cross", "双均线", lambda r: f"快线 {r.choice([5, 10, 20])} · 慢线 {r.choice([30, 60, 120])}"),
           ("buy_and_hold", "一直持有", lambda r: ""), ("breakout", "突破", lambda r: f"看 {r.choice([20, 55])} 天 · 止损 {r.choice([5, 8, 10])}%"),
           ("custom:s_5e1c91ab", "放量突破加均线过滤", lambda r: f"量比 {r.choice([1.5, 2, 3])} · 均线 {r.choice([20, 60])} 日")]
NOTES = ["止损改成 8% 以后回撤小很多", "2024 年 9 月那一段全靠它", "再试一次更长的区间", "不如一直拿着"]
OLD_CODE = """名称 = "放量突破"

def position(bars, fast=参数(20, 5, 60, "均线"), times=参数(2, 1, 5, "量比")):
    line = sma(bars.close, fast)
    busy = bars.volume > times * sma(bars.volume, 20)
    return (bars.close > line) & busy
"""
NEW_CODE = """名称 = "放量突破"

def position(bars, fast=参数(60, 5, 120, "均线"), times=参数(2, 1, 5, "量比")):
    line = sma(bars.close, fast)
    busy = bars.volume > times * sma(bars.volume, 20)
    # 跌破均线才卖，不再要求放量
    inside = bars.close > line
    return inside & (busy | held)
"""

RULE = {"version": 2, "name": "站上均线", "position_pct": 100, "exits": [],
        "entry": {"all": [{"left": {"kind": "close"}, "op": "cross_up", "right": {"kind": "sma", "period": 20}}]}}


def make_records(count, seed=7):
    """Invented records, the newest first: every eleventh of the first forty is of the old method."""
    dice, rows = random.Random(seed), []
    for number in range(count):
        ticker, name, currency = STOCKS[dice.randrange(len(STOCKS))]
        method_id, method, params = METHODS[dice.randrange(len(METHODS))]
        words = params(dice)
        numbers = "/".join(re.findall(r"[\d.]+", words))
        moment = TODAY - timedelta(minutes=37 * number + (number // 6) * 700 + 25)
        value, spark = 1.0, [1.0]
        for _ in range(39):
            value *= 1 + dice.gauss(0.004, 0.035)
            spark.append(round(value, 6))
        peak, fall = 1.0, 0.0
        for value in spark:
            peak = max(peak, value)
            fall = min(fall, value / peak - 1)
        legacy, years = number % 11 == 9 and number < 40, dice.choice([1, 3, 3, 5, 10])
        rows.append({
            "run_id": f"r{number}", "run_date": moment.strftime("%Y-%m-%d %H:%M:%S"), "ticker": ticker, "currency": currency, "name": name, "method": method,
            "strategy_name": method, "preset": method_id, "title": f"{name} · {method} {numbers}".strip(), "params_text": words, "total_return": round(spark[-1] - 1, 6),
            "excess": round(dice.gauss(0, 0.12), 6), "max_drawdown": round(fall, 6), "sharpe": round(dice.gauss(0.5, 0.6), 4), "closed_trades": dice.randrange(1, 60),
            "first_date": f"{2026 - years}-12-24", "last_date": "2026-12-24", "starred": number % 9 == 2, "notes": NOTES[number % 4] if number % 5 == 1 else None,
            "trust": "bad" if legacy or number % 17 == 5 else "ok" if number % 3 else "warn", "era": "legacy" if legacy else "current",
            "engine_version": "2.2.0" if legacy else "3.0.0", "source_sha256": None, "spark": None if legacy and number % 2 else spark,
        })
    return rows


class RecordsService(BacktestService):
    """The records, their changes, and the comparison of generated runs."""

    def __init__(self, run, runs, count=3000):
        super().__init__(run)
        self.rows, self.runs, self.asked, self.deleted, self.again, self.refuse_notes = make_records(count), runs, [], [], [], False
        self.facets, self.kept_records = True, True
        # rule: the runs were made from rules. broken: nothing is answered. fail_again: a re-run ends without a result, for this reason. three: three texts.
        self.rule, self.broken, self.fail_again, self.three = False, False, "", False

    def listed(self, query):
        one = {key: values[0] for key, values in query.items()}
        rows = [row for row in self.rows if one.get("q", "").lower() in " ".join(str(row[key] or "") for key in ("title", "ticker", "params_text", "notes")).lower()
                and one.get("ticker", row["ticker"]) == row["ticker"] and one.get("strategy", row["preset"]) == row["preset"]
                and (not one.get("starred") or row["starred"]) and one.get("era", row["era"]) == row["era"]]
        sort = one.get("sort", "-created")
        key = {"-return": "total_return", "-excess": "excess", "-sharpe": "sharpe", "drawdown": "max_drawdown"}.get(sort)
        if key:
            rows = sorted(rows, key=lambda row: -(row[key] if row[key] is not None else -9))
        start, limit = int(one.get("offset", 0)), int(one.get("limit", 50))
        counts = lambda field: sorted(((value, sum(row[field] == value for row in self.rows)) for value in {row[field] for row in self.rows}), key=lambda item: -item[1])
        names = {row["ticker"]: row["name"] for row in self.rows}
        methods = {row["preset"]: row["method"] for row in self.rows}
        facets = {"tickers": [{"ticker": value, "name": names[value], "runs": runs} for value, runs in counts("ticker")],
                  "strategies": [{"id": value, "name": methods[value], "runs": runs} for value, runs in counts("preset")],
                  "starred": sum(row["starred"] for row in self.rows), "legacy": sum(row["era"] == "legacy" for row in self.rows)}
        return {"runs": rows[start:start + limit], "total": len(rows), "stats": {"total_runs": len(self.rows), "kept": self.kept_records}, **({"facets": facets} if self.facets else {})}

    def overlay(self, ids):
        runs = []
        for place, run_id in enumerate(ids):
            row = next((row for row in self.rows if row["run_id"] == run_id), None)
            if not row and not run_id.startswith(("a", "again")):
                continue
            result = copy.deepcopy(self.runs[place % len(self.runs)]["result"])
            series, base = result["series"], max(0, result["series"]["window"] - 1)
            core = result["core"]["strategy"]
            excess = round(core["total_return"] - self.runs[0]["result"]["core"]["hold"]["total_return"], 6)
            if row and row["era"] == "legacy":
                core.update(total_return=row["total_return"], max_drawdown=row["max_drawdown"], sharpe=row["sharpe"])
                excess = row["excess"]
            fast, slow = [(10, 30), (20, 60), (5, 120), (60, 250), (13, 34)][place % 5]
            for setting in result["settings"]:
                if setting["key"] in ("fast", "slow"):
                    value = fast if setting["key"] == "fast" else slow
                    setting.update(value=value, text=f"{value} 日")
            texts = [OLD_CODE, NEW_CODE] + ([OLD_CODE.replace("20, 5, 60", "30, 5, 60")] if self.three else [])
            source = {"kind": "rule", "rule": {**RULE, "stop_pct": 8 + place % 2 * 4}} if self.rule else {"kind": "code", "code": texts[place % len(texts)]}
            runs.append({"run_id": run_id, "title": f"双均线 {fast}/{slow}", "ticker": "SHA:600519", "name": "贵州茅台", "currency": "CNY",
                         "era": row["era"] if row else "current", "settings": result["settings"], "core": core, "trust": row["trust"] if row else "warn",
                         "dates": series["dates"][base:], "net": [None if value is None else round(value / series["capital"], 6) for value in series["equity"][base:]],
                         "source_sha256": f"sha{place % len(texts)}", "source": source, "data_sha256": "aa31", "excess": excess})
        keys = [setting["key"] for setting in runs[0]["settings"]] if runs else []
        differences = []
        for key in keys:
            values = [next((s for s in run["settings"] if s["key"] == key), None) for run in runs]
            texts = [value and value["text"] for value in values]
            if len(set(texts)) > 1:
                differences.append({"key": key, "label": next(value["label"] for value in values if value), "values": texts})
        spans = {(run["dates"][0], run["dates"][-1]) for run in runs}
        warnings = ([] if len(spans) == 1 else ["它们的区间不同，收益不能直接比。"]) + (["其中有旧算法的记录，收益不可靠。"] if any(run["era"] == "legacy" for run in runs) else [])
        return {"runs": runs, "differences": differences, "warnings": warnings, "missing": [run_id for run_id in ids if run_id not in {run["run_id"] for run in runs}]}

    def answer(self, route):
        request, url = route.request, urlparse(route.request.url)
        path, query = url.path.removeprefix("/api/backtest"), parse_qs(url.query)
        one = re.fullmatch(r"/history/([^/]+)(/star|/notes|/rerun)?", path)
        row = next((row for row in self.rows if one and row["run_id"] == one.group(1)), None)
        if self.broken:
            route.fulfill(status=500, json={"detail": "读取记录时出错，请看后端日志。"})
        elif path == "/strategies/check":
            stop = request.post_data_json["rule"]["stop_pct"]
            text = f"收盘价上穿 20 日均线时买入；收盘价下穿 20 日均线时卖出；亏 {stop}% 止损。"
            route.fulfill(json={"ok": True, "problems": [], "params": [], "sentence": text, "python": f"名称 = \"站上均线\"\n止损 = {stop}\n\ndef position(bars):\n    return bars.close > sma(bars.close, 20)\n"})
        elif self.fail_again and re.fullmatch(r"/runs/again\d+", path):
            route.fulfill(json={"run_id": path.split("/")[-1], "status": "failed", "error": {"status": 422, "code": self.fail_again, "fix": None, "message": "这段时间的行情取不到，请稍后再试。" if self.fail_again == "data" else "本金 ¥100,000 买不起一手。"}})
        elif path == "/history" and request.method == "GET":
            self.asked.append(url.query)
            route.fulfill(json=self.listed(query))
        elif path == "/history/overlay":
            route.fulfill(json=self.overlay(query["ids"][0].split(",")))
        elif one and one.group(2) == "/star" and row:
            row["starred"] = not row["starred"]
            route.fulfill(json={"run_id": row["run_id"], "starred": row["starred"]})
        elif one and one.group(2) == "/notes" and row:
            if self.refuse_notes:
                route.fulfill(status=503, json={"detail": "数据库正忙"})
            else:
                row["notes"] = request.post_data_json["notes"]
                route.fulfill(json={"run_id": row["run_id"], "updated": True})
        elif one and one.group(2) == "/rerun" and row:
            self.again.append((row["run_id"], request.post_data_json))
            run_id = f"again{len(self.again)}"
            self.kept[run_id] = {}
            route.fulfill(status=202, json={"run_id": run_id, "rerun_of": row["run_id"], "status": "queued"})
        elif one and not one.group(2) and request.method == "DELETE" and row:
            self.deleted.append(row["run_id"])
            self.rows.remove(row)
            route.fulfill(json={"deleted": row["run_id"]})
        else:
            super().answer(route)


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def stop(process):
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def ready(url, process, seconds=120):
    deadline = time.monotonic() + seconds
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"{url}: process exited")
        try:
            opener.open(url, timeout=1).close()
            return
        except OSError:
            time.sleep(.1)
    raise RuntimeError(f"{url} did not become ready")


def start_app(stack, out, env=None):
    """The application with an invented portfolio; its address."""
    portfolio = out / "portfolio"
    subprocess.run(create_demo_argv("--output", str(portfolio), "--ledger", "--today", "2026-12-24"), check=True, stdout=subprocess.DEVNULL)
    backend_port, frontend_port = port(), port()
    env = {**os.environ, "PORTFOLIO_DIR": str(portfolio), "TRACKER_CONFIG_FILE": str(out / "config.json"), "TRACKER_LAB_DIR": str(out / "lab"),
           "TRACKER_BACKTEST_DIR": str(out / "backtest"), "TRACKER_QUOTE_SOURCE": "fake", "TRACKER_NAME_LOOKUP": "0", "PYTHONPATH": str(ROOT / "dashboard"),
           "TRACKER_DEMO_MODE": "0", "TRACKER_LAB_ONLY": "0", "BACKEND_PORT": str(backend_port), "FRONTEND_PORT": str(frontend_port), **(env or {})}
    log = stack.enter_context((out / "preview.log").open("w"))
    backend = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.main:app", "--app-dir", str(ROOT / "dashboard"), "--host", "127.0.0.1",
                                "--port", str(backend_port)], cwd=out, env=env, stdout=log, stderr=log)
    stack.callback(stop, backend)
    frontend = subprocess.Popen(["node", "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--strictPort"], cwd=ROOT / "dashboard/frontend", env=env,
                                stdout=log, stderr=log)
    stack.callback(stop, frontend)
    ready(f"http://127.0.0.1:{backend_port}/health", backend)
    url = f"http://127.0.0.1:{frontend_port}"
    ready(url, frontend)
    return url


def eventually(check, what, page, seconds=10):
    deadline = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < deadline, what
        page.wait_for_timeout(50)


def rows(page):
    return page.locator("tr[data-run]")


def row_of(page, run_id):
    return page.locator(f'tr[data-run="{run_id}"]')


def not_sideways(page, what):
    assert page.evaluate(SIDEWAYS) == 0, f"{what}: wider than the screen"


def thousands_of_records(page, url, service, shot):
    page.goto(f"{url}/backtest/runs")
    expect(rows(page).first).to_be_visible()
    expect(page.get_by_text("3,000 条", exact=True)).to_be_visible()
    assert rows(page).count() < 60, "only the rows in view exist"
    shot("records")
    # To the end and into the middle: the rows come, and few of them.
    page.evaluate("document.getElementById('main').scrollTo(0, 1e9)")
    expect(row_of(page, "r2999")).to_be_visible()
    assert rows(page).count() < 60
    page.evaluate("document.getElementById('main').scrollTo(0, 54000)")
    expect(row_of(page, "r1500")).to_be_visible()
    # A result opened from there and Back: the same place.
    row_of(page, "r1500").locator("[data-row-link]").click()
    expect(page).to_have_url(re.compile(r"/backtest/runs/r1500$"))
    page.go_back()
    expect(row_of(page, "r1500")).to_be_visible()
    expect(row_of(page, "r1500")).to_be_in_viewport()


def finding_and_order(page, url, service, shot):
    page.goto(f"{url}/backtest/runs")
    expect(rows(page).first).to_be_visible()
    page.keyboard.press("f")
    page.keyboard.type("茅台")
    expect(page).to_have_url(re.compile("q="))
    expect(page.get_by_text(re.compile(r"^\d+ / 3,000 条$"))).to_be_visible()
    eventually(lambda: all("贵州茅台" in text for text in rows(page).all_inner_texts()), "only that stock is left", page)
    page.get_by_role("combobox", name="只看一个方法").select_option("breakout")
    eventually(lambda: all("贵州茅台" in text and "突破" in text for text in rows(page).all_inner_texts()), "both filters hold", page)
    page.get_by_role("button", name="收益", exact=True).click()
    expect(page.locator("th[aria-sort=descending]")).to_have_text("收益")

    def returns():
        return [float(value) for value in re.findall(r"[+-]\d+\.\d+(?=%)", " ".join(rows(page).nth(index).locator("td").nth(6).inner_text() for index in range(12)))]

    eventually(lambda: len(returns()) == 12 and returns() == sorted(returns(), reverse=True), "the best first", page)
    address = page.url
    page.reload()
    expect(rows(page).first).to_be_visible()
    assert page.url == address and page.get_by_role("searchbox", name="在记录里找").input_value() == "茅台"
    page.get_by_role("searchbox", name="在记录里找").fill("没有这样的")
    expect(page.get_by_text("没有符合条件的记录。")).to_be_visible()
    shot("records-nothing-found")
    page.get_by_role("button", name="清除筛选").last.click()
    expect(page.get_by_text("3,000 条", exact=True)).to_be_visible()
    assert page.get_by_role("searchbox", name="在记录里找").input_value() == ""


def a_record_by_hand(page, url, service, shot):
    page.goto(f"{url}/backtest/runs")
    first = row_of(page, "r0")
    first.get_by_role("button", name=re.compile("^收藏")).click()
    expect(first.get_by_role("button", name=re.compile("^取消收藏"))).to_be_visible()
    assert service.rows[0]["starred"] is True
    # A note: a refused one stays in the field, Enter saves it.
    first.hover()
    first.get_by_role("button", name=re.compile("写备注")).click()
    service.refuse_notes = True
    page.keyboard.type("看一眼换手率")
    page.keyboard.press("Enter")
    expect(page.get_by_role("alert").filter(has_text="没有存上")).to_be_visible()
    expect(first.get_by_role("textbox")).to_have_value("看一眼换手率")
    service.refuse_notes = False
    page.keyboard.press("Enter")
    expect(first.get_by_text("看一眼换手率")).to_be_visible()
    assert service.rows[0]["notes"] == "看一眼换手率"
    # Scrolled away in the middle of a word: kept.
    second = row_of(page, "r2")
    second.hover()
    second.get_by_role("button", name=re.compile("备注")).click()
    page.keyboard.type("没按回车")
    page.evaluate("document.getElementById('main').scrollTo(0, 20000)")
    eventually(lambda: service.rows[2]["notes"] == "没按回车", "a note scrolled away is saved", page)
    page.evaluate("document.getElementById('main').scrollTo(0, 0)")
    # Deleted and taken back, then deleted.
    third = row_of(page, "r3")
    third.hover()
    third.get_by_role("button", name=re.compile("^删除：")).click()
    expect(third).to_have_count(0)
    page.get_by_role("button", name="撤销").click()
    expect(third).to_be_visible()
    assert "r3" not in service.deleted
    third.hover()
    third.get_by_role("button", name=re.compile("^删除：")).click()
    expect(page.get_by_text("2,999 条", exact=True)).to_be_visible()
    page.get_by_role("button", name="关闭通知").last.click()
    eventually(lambda: service.deleted == ["r3"], "gone when its message is gone", page)


def by_keyboard(page, url, service, shot):
    page.goto(f"{url}/backtest/runs")
    expect(rows(page).first).to_be_visible()
    order = [row.get_attribute("data-run") for row in rows(page).all()[:6]]
    page.keyboard.press("j")
    expect(row_of(page, order[0]).locator("[data-row-link]")).to_be_focused()
    page.keyboard.press("ArrowDown")
    page.keyboard.press("j")
    expect(row_of(page, order[2]).locator("[data-row-link]")).to_be_focused()
    page.keyboard.press("k")
    expect(row_of(page, order[1]).locator("[data-row-link]")).to_be_focused()
    page.keyboard.press("x")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Shift+X")
    expect(page.locator("[data-select-bar]")).to_contain_text("勾选了 3 条")
    shot("records-ticked")
    page.keyboard.press("Escape")
    expect(page.locator("[data-select-bar]")).to_have_count(0)
    page.keyboard.press("e")
    expect(row_of(page, order[3]).get_by_role("textbox")).to_be_focused()
    page.keyboard.press("Escape")
    expect(row_of(page, order[3]).locator("[data-row-link]")).to_be_focused()
    starred = next(row for row in service.rows if row["run_id"] == order[3])["starred"]
    page.keyboard.press("s")
    eventually(lambda: next(row for row in service.rows if row["run_id"] == order[3])["starred"] != starred, "S stars", page)
    # Far down by keys alone: the row stays in sight.
    for _ in range(60):
        page.keyboard.press("ArrowDown")
    expect(page.locator("[data-row-link]:focus")).to_be_in_viewport()
    page.keyboard.press("Enter")
    expect(page).to_have_url(re.compile(r"/backtest/runs/r"))
    page.go_back()


def old_records_again(page, url, service, shot):
    page.goto(f"{url}/backtest/runs")
    note = page.locator("[data-rerun-note]")
    old = [row["run_id"] for row in service.rows if row["era"] == "legacy"]
    expect(note).to_contain_text(f"{len(old)} 条记录是旧算法")
    # One of them.
    first = row_of(page, old[0])
    expect(first).to_contain_text("旧算法")
    first.hover()
    first.get_by_role("button", name=re.compile("^重新运行：")).click()
    under = page.locator(f'tr[data-rerun="{old[0]}"]')
    expect(under).to_have_attribute("data-state", "done", timeout=20000)
    expect(under).to_contain_text("重新运行的结果")
    expect(under).to_contain_text("+60.32%")
    assert service.again[-1] == (old[0], {"save": True, "prices": "real"}), service.again
    under.get_by_role("button", name="收起重新运行的结果").click()
    expect(under).to_have_count(0)
    # One that no second try can help leads to its settings.
    service.fail_again = "lot"
    first.hover()
    first.get_by_role("button", name=re.compile("^重新运行：")).click()
    expect(under).to_contain_text("买不起一手")
    expect(under.get_by_role("link", name="改设定再跑")).to_have_attribute("href", re.compile("/backtest/runs/again"))
    expect(under.get_by_role("button", name="重试")).to_have_count(0)
    # All of them, none of which ends with a result; then once more, one after another.
    service.fail_again = "data"
    note.get_by_role("button", name="全部用现在的程序重新运行").click()
    expect(note).to_contain_text(f"{len(old)} 个都没有跑完", timeout=60000)
    expect(page.locator(f'tr[data-rerun="{old[0]}"]')).to_contain_text("这段时间的行情取不到")
    service.fail_again = ""
    note.get_by_role("button", name="没跑完的再试一次").click()
    expect(note).to_contain_text(re.compile("正在重新运行第 1 个"))
    expect(note).to_contain_text(f"重新运行了 {len(old)} 个", timeout=60000)
    assert [run_id for run_id, _ in service.again[-len(old):]] == old, "in the order of the list"
    for run_id in old:
        expect(page.locator(f'tr[data-rerun="{run_id}"]')).to_have_attribute("data-state", "done")
    shot("records-old-and-new")
    note.get_by_role("button", name=f"删掉旧的 {len(old)} 条").click()
    page.get_by_role("button", name="撤销").click()
    expect(row_of(page, old[0])).to_be_visible()


def a_comparison(page, url, service, shot):
    page.goto(f"{url}/backtest/runs")
    for index in range(2):
        rows(page).nth(index).get_by_role("checkbox").click()
    page.keyboard.press("c")
    expect(page).to_have_url(re.compile(r"/backtest/compare\?ids="))
    page.wait_for_selector("[data-overlay-chart=ready]")
    figures = page.locator("[data-figures]")
    expect(figures.get_by_text("更高").first).to_be_visible()
    expect(page.get_by_text("这几个不能直接比")).to_have_count(0)
    shot("compare")
    # One day under the pointer, in every line; the arrow keys go on from day to day.
    chart = page.locator("[data-overlay-chart]")
    box = chart.bounding_box()
    page.mouse.move(box["x"] + box["width"] * .4, box["y"] + 120)
    read = page.locator("[data-overlay-day]")
    last = read.get_attribute("data-overlay-day")
    eventually(lambda: read.get_attribute("data-overlay-day") < "2026", "the day under the pointer", page)
    page.mouse.move(5, 5)
    eventually(lambda: read.get_attribute("data-overlay-day") >= last, "the last day again", page)
    chart.focus()
    page.keyboard.press("ArrowLeft")
    before = read.get_attribute("data-overlay-day")
    page.keyboard.press("ArrowLeft")
    assert read.get_attribute("data-overlay-day") < before
    # What differs, and the code.
    expect(page.locator("[data-differences]")).to_contain_text("快线")
    code = page.locator("[data-diff]")
    expect(code.locator("[data-line=gone] mark").first).to_have_text("20")
    expect(code.locator("[data-line=new] mark").first).to_have_text("60")
    # A third one, by finding it; then without it.
    page.get_by_role("button", name="再加一个").click()
    page.get_by_role("searchbox", name="在记录里找").fill("AAPL")
    page.get_by_role("dialog").locator("li button").first.click()
    expect(page.get_by_role("heading", name="对比 3 次")).to_be_visible()
    expect(figures.get_by_text("最高").first).to_be_visible()
    figures.locator("tbody tr").last.get_by_role("button", name=re.compile("^不比")).click()
    expect(page.get_by_role("heading", name="对比 2 次")).to_be_visible()


def one_to_begin_with(page, url, service, shot):
    """From a result the comparison opens with that run only: the other one is chosen on the spot, its own stock first."""
    first = next(row for row in service.rows if row["era"] != "legacy")
    page.goto(f"{url}/backtest/compare?ids={first['run_id']}")
    choice = page.locator(f"[data-pick-other={first['run_id']}]")
    expect(choice.get_by_role("heading")).to_contain_text("和哪一次比？")
    offered = choice.get_by_role("listitem")
    expect(offered.first).to_be_visible()
    assert first["name"] in offered.first.inner_text(), offered.first.inner_text()
    shot("compare-first")
    offered.first.get_by_role("button").click()
    expect(page).to_have_url(re.compile(rf"ids={first['run_id']},"))
    page.go_back()
    expect(choice).to_be_visible()


def not_comparable(page, url, service, shot):
    old = next(row["run_id"] for row in service.rows if row["era"] == "legacy")
    runs, service.runs = service.runs, [service.runs[0], generated_run(1, 16), service.runs[2]]
    page.goto(f"{url}/backtest/compare?ids=a0,{old},a2")
    page.wait_for_selector("[data-overlay-chart=ready]")
    expect(page.get_by_text("这几个不能直接比")).to_be_visible()
    for word in ("最高", "最浅", "最小"):
        expect(page.locator("[data-figures]").get_by_text(word)).to_have_count(0)
    shared = page.locator("[data-overlay-chart]").get_attribute("aria-label")
    page.get_by_text("各自从头算").click()
    eventually(lambda: page.locator("[data-overlay-chart]").get_attribute("aria-label") != shared, "each from its own first day", page)
    shot("compare-not-comparable")
    service.runs = runs


def marks(page, url, service, shot):
    """A record says when it was not made at the real prices, and when the stored days have changed since: before it is opened, in the list."""
    service.rows[0].update(adjust="qfq", data_changed=True)
    service.rows[1].update(adjust="real", data_changed=False)
    page.goto(f"{url}/backtest/runs")
    expect(row_of(page, "r0").locator("[data-mark]")).to_have_text(["前复权", "行情变过"])
    expect(row_of(page, "r1").locator("[data-mark]")).to_have_count(0)
    shot("records-marks")
    # Own code on adjusted prices, tried often: the prices are said once, and the name is whole before any mark or number has room.
    kept = dict(service.rows[0])
    service.rows[0].update(adjust="qfq", data_changed=None, many_tries=True, method="记住最高价止损", title=f"{kept['name']} · 记住最高价止损", params_text="前复权")
    for width, height in WIDTHS.items():
        page.set_viewport_size({"width": width, "height": height})
        page.goto(f"{url}/backtest/runs")
        record = page.locator('[data-run="r0"]')
        name = record.get_by_text("记住最高价止损", exact=True)
        expect(name).to_be_visible()
        assert name.evaluate("(node) => node.scrollWidth - node.clientWidth") <= 0, f"the name is cut at {width}"
        assert record.inner_text().count("前复权") == 1, (width, record.inner_text())
        # A mark is there whole or not at all.
        assert record.locator("[data-mark]").evaluate_all("""(marks) => marks.every((mark) => { const [own, room] = [mark, mark.parentElement].map((node) => node.getBoundingClientRect());
          return own.top >= room.bottom - 1 || own.right <= room.right + 1 })"""), width
        shot(f"records-own-code-{width}")
    page.set_viewport_size({"width": 1440, "height": 900})
    service.rows[0].clear()
    service.rows[0].update(kept, adjust="real", data_changed=None)


def three_texts_and_rules(page, url, service, shot):
    service.three = True
    page.goto(f"{url}/backtest/compare?ids=a0,a1,a2")
    page.wait_for_selector("[data-overlay-chart=ready]")
    page.get_by_role("combobox", name="和哪一个比").select_option(index=2)
    expect(page.locator("[data-diff] [data-line=new] mark")).to_have_text(["30"])
    service.three, service.rule = False, True
    page.goto(f"{url}/backtest/compare?ids=a0,a1")
    expect(page.get_by_text("亏 12% 止损。")).to_be_visible()
    page.get_by_text("写成代码，逐行比").click()
    expect(page.locator("[data-diff] [data-line=new] mark")).to_have_text(["12"])
    service.rule = False


def every_width(page, url, service, shot):
    for width, height in WIDTHS.items():
        page.set_viewport_size({"width": width, "height": height})
        for theme in ("light", "dark"):
            page.emulate_media(color_scheme=theme)
            page.goto(f"{url}/backtest/runs")
            page.wait_for_selector("[data-run]")
            not_sideways(page, f"records at {width}")
            shot(f"records-{width}-{theme}")
            page.goto(f"{url}/backtest/compare?ids=a0,a1,a2,a3,a4")
            page.wait_for_selector("[data-overlay-chart=ready]")
            not_sideways(page, f"comparison at {width}")
            shot(f"compare-{width}-{theme}")
    page.set_viewport_size({"width": 1440, "height": 900})


def on_a_phone(browser, url, service, errors, shot_to):
    context = browser.new_context(viewport={"width": 390, "height": 844}, locale="zh-CN", has_touch=True, is_mobile=True)
    page = context.new_page()
    page.set_default_timeout(20000)
    page.on("pageerror", lambda error: errors.append(str(error)))
    service.install(page)
    page.goto(f"{url}/backtest/runs")
    cards = page.locator("li[data-run]")
    expect(cards.first).to_be_visible()
    assert cards.count() < 60
    page.get_by_role("button", name="筛选和排序").tap()
    page.get_by_role("combobox", name="排序").select_option("-return")
    page.keyboard.press("Escape")
    expect(page).to_have_url(re.compile("sort=-return"))
    for index in range(2):
        cards.nth(index).get_by_role("checkbox").tap()
    page.locator("[data-select-bar]").get_by_role("link", name=re.compile("对比 2 次")).or_(page.locator("[data-select-bar]").get_by_role("button", name=re.compile("对比 2 次"))).tap()
    page.wait_for_selector("[data-overlay-chart=ready]")
    not_sideways(page, "comparison on a phone")
    context.close()


def nothing_there(page, url, service, shot):
    kept, service.rows = service.rows, []
    page.goto(f"{url}/backtest/runs")
    expect(page.locator("main")).to_contain_text("还没有")
    expect(page.get_by_role("searchbox", name="在记录里找")).to_have_count(0)
    shot("records-none")
    service.rows = kept
    page.goto(f"{url}/backtest/compare")
    expect(page.get_by_role("link", name="去记录里选")).to_be_visible()
    page.goto(f"{url}/backtest/compare?ids=a0,gone")
    expect(page.get_by_text("有 1 次回测已经不在了")).to_be_visible()
    expect(page.get_by_text("对比 2 次")).to_have_count(0)
    # The one that is left is set against another on the spot.
    expect(page.locator("[data-pick-other=a0]")).to_be_visible()
    page.goto(f"{url}/backtest/compare?ids=gone,gone2")
    expect(page.get_by_text("这几次回测已经不在了")).to_be_visible()
    expect(page.get_by_role("link", name="去记录里选")).to_be_visible()
    expect(page.get_by_text("读不到")).to_have_count(0)
    service.broken = True
    page.goto(f"{url}/backtest/runs")
    expect(page.get_by_text("读不到记录")).to_be_visible(timeout=20000)
    service.broken = False
    page.get_by_role("button", name="重试").click()
    expect(rows(page).first).to_be_visible()


def old_links(page, url, service, shot):
    """Addresses of the old page. They lead on once Backtest.tsx asks `newAddress`; until then they open the old page."""
    if "newAddress(" not in (ROOT / "dashboard/frontend/src/pages/research/Backtest.tsx").read_text(encoding="utf-8"):
        print("  old links: not switched on in this state, not checked", flush=True)
        return
    for old, now in {"?tab=history": "/backtest/runs", "?tab=data": "/backtest/data", "?tab=strategies": "/backtest/write", "?run=new1": "/backtest/runs/new1",
                     "?tab=sweep&tickers=SHA:600519": "/backtest/search?tickers=SHA:600519", "?methods=1&tickers=SHA:600519": "/backtest/search?tickers=SHA:600519&mode=methods"}.items():
        page.goto(f"{url}/backtest{old}")
        eventually(lambda: unquote(page.url).removeprefix(url) == now, f"{old} leads to {now}", page)
    ran = len(service.bodies)
    page.goto(f"{url}/backtest?ticker=SHA:600519&preset=stop_target&stop_pct=8&from=holding")
    page.wait_for_timeout(1500)
    assert urlparse(page.url).path == "/backtest" and len(service.bodies) == ran, "a link fills the form and never runs"


def main():
    with ExitStack() as stack:
        out = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="backtest-records-smoke-")))
        capture = Path(os.environ["TRACKER_SCREENSHOT_DIR"]) if os.environ.get("TRACKER_SCREENSHOT_DIR") else None
        if capture:
            capture.mkdir(parents=True, exist_ok=True)
        url = start_app(stack, out)
        runs = [generated_run(3, seed) for seed in (53, 16, 7, 21, 88)]
        errors = []
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_context(viewport={"width": 1440, "height": 900}, locale="zh-CN", color_scheme="light").new_page()
            page.set_default_timeout(20000)
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("console", lambda message: errors.append(message.text) if message.type == "error" and "Failed to load resource" not in message.text
                    and "API Error" not in message.text else None)

            def shot(name):
                if capture:
                    page.screenshot(path=str(capture / f"{name}.png"))

            service = RecordsService(runs[0], runs)
            service.install(page)
            steps = [thousands_of_records, finding_and_order, a_record_by_hand, by_keyboard, old_records_again, a_comparison, one_to_begin_with,
                     not_comparable, marks, three_texts_and_rules, every_width, nothing_there, old_links]
            for step in steps:
                began = time.monotonic()
                step(page, url, service, shot)
                print(f"  {getattr(step, '__name__', 'step')}: {time.monotonic() - began:.1f} s", flush=True)
            on_a_phone(browser, url, service, errors, shot)
            browser.close()
        assert not errors, errors
    print("backtest records browser smoke: ok")


if __name__ == "__main__":
    main()
