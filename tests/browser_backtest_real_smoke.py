"""写策略 and 看数据 with the real service, from the first visit to the next day.

The prices are invented, written to CSV files and brought in through the page. There is no network, and the stock paid no dividends
(browser_backtest_offline_app); everything else on the pages is the service's own answer.

* 看数据 is empty; a file is imported, its figures stand on the page and in the list.
* The files are what people have: one in Chinese, in the encoding of Excel, in lots, the newest day first; one in English.
* A template is tried on that stock, one number changed, saved: the page says what is saved, what ran and what was changed, and its figures are
  the service's.
* Own code with a mistake: said at its line before it runs, not saved; one that fails on a day: said with the day. Both are repaired and run.
* A text that was never saved: its full result names it, and 运行 there runs that text again and no ready-made method.
* The service is started again and the browser knows nothing: both strategies, their last figures and their runs are found again. Opening them
  runs nothing. An older version is compared and brought back.
* The file is imported again with three other prices: the page says that the result was made with others, and after another run why it changed.
Set TRACKER_SCREENSHOT_DIR to keep screenshots.
"""
from contextlib import ExitStack
from datetime import datetime
import json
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
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dashboard"))          # before tests/, which has a folder of the same name as the package

from playwright.sync_api import expect, sync_playwright   # noqa: E402

from backtesting.data.repository import last_settled_session   # noqa: E402
from backtesting.data.sessions import expected_sessions   # noqa: E402
from runner_date import create_demo_argv   # noqa: E402

CODE = "600000"
TICKER = f"SHA:{CODE}"
MISTAKE = '''from backtesting.write import *


class Trend(Strategy):
    名称 = "站上均线"
    days = Param(15, 5, 120, "天数")

    def init(self):
        self.ma = self.I.sma(self.days)

    def next(self):
        if self.data.close > self.average:
            self.buy()
        elif self.position and self.data.close < self.ma:
            self.close()
'''
FAILS = MISTAKE.replace("self.average", "self.ma").replace("            self.buy()\n", "            self.buy()\n        if len(str(self.today)) and self.data.close / (self.position.days - 3) > 1e9:\n            self.log(\"很大\")\n")
RIGHT = MISTAKE.replace("self.average", "self.ma")
SIDEWAYS = """(() => [document.documentElement, document.getElementById('main')].filter(Boolean)
  .map((area) => area.scrollWidth - area.clientWidth).reduce((most, more) => Math.max(most, more), 0))()"""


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


def ask(url):
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=30) as answer:
        return answer.read()


def ready(url, process, seconds=120):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"{url}: process exited")
        try:
            ask(url)
            return
        except OSError:
            time.sleep(.1)
    raise RuntimeError(f"{url} did not become ready")


def invented(years=4, seed=11):
    """[day, open, high, low, close, volume] of a stock that does not exist, on the days the exchange was open, to the last one that is settled."""
    now = datetime.now(ZoneInfo("Asia/Shanghai"))
    last = last_settled_session("CN", now.date(), now)
    days = expected_sessions("CN", last.replace(year=last.year - years, day=min(last.day, 28)), last)
    dice, close, rows = random.Random(seed), 10.0, []
    for at, day in enumerate(days):
        drift = 0.0012 if at // 90 % 2 else -0.0008
        before, moves = close, [max(-0.06, min(0.06, dice.gauss(drift, 0.016))) for _ in range(2)]
        opened, close = round(before * (1 + moves[0] / 3), 2), round(before * (1 + moves[1]), 2)
        high, low = round(max(opened, close) * (1 + dice.random() * 0.01), 2), round(min(opened, close) * (1 - dice.random() * 0.01), 2)
        rows.append([f"{day:%Y-%m-%d}", opened, high, low, close, 100 * dice.randint(20000, 90000)])
    return rows


def write_csv(path, rows):
    path.write_text("\n".join(["date,open,high,low,close,volume", *(",".join(map(str, row)) for row in rows)]) + "\n", encoding="utf-8")
    return path


def write_chinese_csv(path, rows):
    """The same prices as programs in China write them."""
    lines = [f"{day.replace('-', '/')},{opened},{high},{low},{close},{volume // 100},{close * volume:.0f}" for day, opened, high, low, close, volume in reversed(rows)]
    path.write_bytes("\r\n".join(["日期,开盘,最高,最低,收盘,成交量(手),成交额", *lines, ""]).encode("gbk"))
    return path


def percent(value):
    return f"{value * 100:+.2f}%"


class Desk:
    """A browser that knows nothing yet, in front of the service."""

    def __init__(self, browser, url, api, errors, capture):
        self.url, self.api, self.capture = url, api, capture
        self.context = browser.new_context(viewport={"width": 1440, "height": 900}, locale="zh-CN", color_scheme="light")
        self.context.grant_permissions(["clipboard-read", "clipboard-write"])
        self.page = self.context.new_page()
        self.page.set_default_timeout(30000)
        self.page.on("pageerror", lambda error: errors.append(str(error)))
        self.page.on("console", lambda message: errors.append(message.text) if message.type == "error" and "Failed to load resource" not in message.text
                     and "API Error" not in message.text else None)

    def go(self, path):
        self.page.goto(self.url + path)
        expect(self.page.get_by_role("navigation", name="回测的五个地方")).to_be_visible(timeout=90000)
        return self.page

    def get(self, path):
        return json.loads(ask(f"{self.api}/api/backtest{path}"))

    def button(self, name, exact=True):
        return self.page.get_by_role("button", name=name, exact=exact)

    def shot(self, name):
        self.page.wait_for_timeout(300)
        assert self.page.evaluate(SIDEWAYS) == 0, name
        if self.capture:
            self.page.screenshot(path=str(self.capture / f"{name}.png"))

    def status(self, text):
        expect(self.page.get_by_role("status").filter(has_text=text).first).to_be_visible()

    def paste(self, text):
        self.page.evaluate("(text) => navigator.clipboard.writeText(text)", text)
        self.page.locator(".cm-content").first.click()
        self.page.keyboard.press("ControlOrMeta+a")
        self.page.keyboard.press("ControlOrMeta+v")

    def newest(self):
        return self.get("/history?limit=1")["runs"][0]

    def figures(self, total):
        """The result of the text as it is stands on the page, with this return."""
        expect(self.page.locator("[data-linked-chart=ready]")).to_be_visible(timeout=60000)
        expect(self.page.locator("[data-core=strategy]")).to_contain_text(percent(total), timeout=60000)


def import_file(desk, path, rows):
    page = desk.go("/backtest/data")
    desk.button("导入 CSV").first.click()
    dialog = page.get_by_role("dialog")
    dialog.locator("input[type=file]").set_input_files(str(path))
    expect(dialog).to_contain_text(re.compile(rf"{len(rows):,}|{len(rows)}"))
    expect(dialog).to_contain_text(f"{rows[0][0]} 至 {rows[-1][0]}")
    dialog.get_by_role("button", name="导入", exact=True).click()
    page.wait_for_url(f"**/backtest/data?ticker=SHA*{CODE}")


def the_data(desk, path, rows):
    page = desk.go("/backtest/data")
    assert desk.get("/data/catalog")["items"] == []
    desk.shot("nothing-stored")
    import_file(desk, path, rows)
    expect(page.locator("#main")).to_contain_text(f"行情到 {rows[-1][0]}")
    expect(page.locator("#main")).to_contain_text(f"{rows[-1][4]:.2f}")
    year = next(item for item in desk.get(f"/data/stats/{TICKER}")["spans"] if item["key"] == "1y")["total_return"]
    expect(page.locator("#main")).to_contain_text(percent(year))
    desk.shot("stock")
    desk.go("/backtest/data")
    row = page.get_by_role("row").filter(has=page.locator(f"[data-stock='{TICKER}']"))
    expect(row).to_contain_text(rows[-1][0])
    expect(row).to_contain_text(f"{len(rows):,}")
    desk.shot("list")


def a_rule(desk):
    """均线趋势 with 30 days for 20: tried as a draft, then saved."""
    page = desk.go("/backtest/write")
    desk.button(re.compile(CODE), exact=False).first.click()
    expect(page.locator("[data-linked-chart=ready]")).to_be_visible(timeout=60000)
    assert desk.get("/history")["runs"] == [], "a template that is only looked at is not kept"
    expect(desk.button("存进记录")).to_be_visible()
    first = page.locator("[data-core=strategy] td").first.inner_text()
    page.locator("[data-condition]").first.locator("input").fill("30")
    desk.button("另外 1 处也改成 30").click()
    desk.status("还没保存")
    expect(page.locator("[data-changes]")).to_contain_text("20 日 → 30 日", timeout=60000)
    desk.button("保存并试跑").click()
    desk.status("已保存")
    expect(page.locator("[data-kept]")).to_have_text("已存进记录", timeout=60000)
    run = desk.newest()
    desk.figures(run["total_return"])
    assert percent(run["total_return"]) != first, "30 days are not 20"
    desk.shot("rule")
    return run


def own_code(desk):
    page = desk.page
    desk.button("新建").click()
    desk.button(re.compile("^用代码"), exact=False).click()
    expect(page.locator("[data-code-editor=ready]")).to_be_visible()
    desk.paste(MISTAKE)
    line = MISTAKE[:MISTAKE.index("self.average")].count("\n") + 1
    problems = page.locator("#write-tab-problems")
    problems.click()
    panel = page.locator("#write-panel")
    expect(panel).to_contain_text("self 里没有 average")
    expect(panel).to_contain_text(f"第 {line} 行")
    desk.button("保存并试跑").click()
    desk.status("没有保存")
    desk.shot("mistake")
    # Reads well and fails on a day: the page says on which, and where.
    desk.paste(FAILS)
    desk.button("保存并试跑").click()
    expect(page.locator("[data-run-stopped]")).to_contain_text(re.compile(r"算到 \d{4}-\d\d-\d\d 时"), timeout=60000)
    expect(panel).to_contain_text(f"第 {FAILS[:FAILS.index('self.position.days')].count(chr(10)) + 1} 行")
    desk.shot("fails")
    desk.paste(RIGHT)
    desk.button("保存并试跑").click()
    expect(page.locator("[data-kept]")).to_have_text("已存进记录", timeout=60000)
    run = desk.newest()
    desk.figures(run["total_return"])
    page.locator("#write-tab-trades").click()
    trades = desk.get(f"/runs/{run['run_id']}?view=page")["result"]["trades"]
    expect(panel.locator("tbody tr").first).to_contain_text(trades[0]["buy_date"])
    desk.shot("code")
    return run


def an_unsaved_text(desk):
    """The full result of a text that is not what its file says: the bar is about that text, and 运行 with another period runs it, neither the saved
    version nor a ready-made method."""
    page = desk.go("/backtest/write?template=channel")
    page.get_by_role("radio", name="规则", exact=True).click()
    desk.button(re.compile("试跑"), exact=False).first.click()
    expect(page.locator("[data-linked-chart=ready]")).to_be_visible(timeout=60000)
    page.locator("[data-condition]").first.locator("input").fill("25")
    expect(page.locator("[data-changes]")).to_contain_text("20 日 → 25 日", timeout=60000)
    page.get_by_role("link", name="完整结果").click()
    page.wait_for_url(re.compile(r"/backtest/runs/"))
    expect(page.locator("[data-chip=method]")).to_contain_text("突破")
    expect(page.locator("[data-chip=method]")).to_contain_text("没保存")
    first = page.url.rsplit("/", 1)[1]
    page.locator("[data-chip=period]").click()
    page.get_by_role("radio", name="近1年").click()
    page.keyboard.press("Escape")
    desk.button("运行").click()
    page.wait_for_url(lambda address: "/backtest/runs/" in address and not address.endswith(first))
    expect(page.locator("[data-linked-chart=ready]")).to_be_visible(timeout=60000)
    one, other = (desk.get(f"/runs/{run}")["request"] for run in (first, page.url.rsplit("/", 1)[1]))
    assert not {"preset", "strategy"} & set(other) and other["period"] == "1y" and [other["rule"][part] for part in ("entry", "exits")] == [one["rule"][part] for part in ("entry", "exits")], other
    expect(page.locator("[data-chip=method]")).to_contain_text("突破")
    desk.shot("unsaved")
    # The text that ran, to go on with it.
    page.get_by_role("tab", name="代码").click()
    expect(page.get_by_text("这段文字没有保存，和存着的那一版不同")).to_be_visible()
    desk.button("放进写策略里改").click()
    expect(page.locator("[data-condition]").first.locator("input")).to_have_value("25")


def the_next_day(desk, rule, code):
    """Another browser and a service that was started again."""
    page = desk.go("/backtest/write")
    mine = page.locator("[data-strategy]")
    expect(mine).to_have_count(3)
    for name, run in (("均线趋势", rule), ("站上均线", code)):
        expect(mine.filter(has_text=name)).to_contain_text(percent(run["total_return"]))
    tried = desk.get("/history?limit=20")["runs"]
    mine.filter(has_text="站上均线").click()
    expect(page.locator(".cm-content").first).to_contain_text("self.data.close > self.ma")
    expect(desk.button(re.compile(CODE), exact=False).first).to_be_visible()
    desk.shot("next-day")
    mine.filter(has_text="均线趋势").click()
    desk.figures(rule["total_return"])
    page.wait_for_timeout(2500)                          # longer than a change waits before it is tried
    assert desk.get("/history?limit=20")["runs"] == tried, "a strategy that is opened shows what is stored"
    # An earlier version of a rule stands beside the present one.
    page.locator("[data-field='rule.stop_pct']").fill("5")
    page.keyboard.press("Enter")
    page.keyboard.press("ControlOrMeta+s")
    expect(page.locator("[data-sentence]")).to_contain_text("亏 5% 止损")
    desk.status("已保存")
    page.get_by_role("heading", level=1).get_by_role("button").click()
    desk.button("以前的版本").click()
    dialog = page.get_by_role("dialog", name="以前的版本")
    expect(dialog.locator("[data-comparison=words]")).to_contain_text("亏 5% 止损")
    desk.shot("versions")
    dialog.get_by_role("button", name="恢复这一版").click()
    expect(page.locator("[data-sentence]")).not_to_contain_text("止损")
    desk.status("已保存")
    desk.figures(rule["total_return"])
    records = desk.go("/backtest/runs")
    expect(records.locator("#main")).to_contain_text("站上均线")
    expect(records.locator("#main")).to_contain_text("均线趋势")
    desk.shot("records")


def other_prices(desk, path, rows):
    """The file again, with three closes that were wrong before."""
    page = desk.go("/backtest/write")
    page.locator("[data-strategy]").filter(has_text="站上均线").click()
    if desk.button("保存并试跑").is_enabled():
        desk.button("保存并试跑").click()
    expect(page.locator("[data-kept]")).to_be_visible(timeout=60000)
    # Its newest run, not the newest of all: on a busy machine the page still shows the run before when this one has only begun.
    before = next(run for run in desk.get("/history?limit=20")["runs"] if "站上均线" in run["title"])["total_return"]
    changed = [list(row) for row in rows]
    for at in (-200, -120, -40):
        row = changed[at]
        row[4] = round(row[4] * 1.04, 2)
        row[2] = max(row[2], row[4])
    import_file(desk, write_csv(path, changed), changed)
    desk.go("/backtest/write")
    expect(page.locator("#main")).to_contain_text("有 3 天和当时用的不一样", timeout=60000)
    desk.shot("other-prices")
    desk.button("再跑一次").click()
    # Said by the new run only, so this waits for it.
    expect(page.locator("[data-changes]")).to_contain_text("行情换过", timeout=60000)
    expect(page.locator("[data-core=before]")).to_contain_text(percent(before))
    expect(page.locator("#main")).not_to_contain_text("和当时用的不一样")
    expect(page.locator("[data-kept]")).to_be_visible()
    after = desk.newest()["total_return"]
    assert after != before, "three closes of a stock that is held half of the time"
    desk.figures(after)
    desk.shot("run-again")


with ExitStack() as stack:
    out = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="backtest-real-browser-")))
    portfolio = out / "portfolio"
    subprocess.run(create_demo_argv("--output", str(portfolio), "--ledger", "--today", "2026-12-24"), check=True, stdout=subprocess.DEVNULL)
    backend_port, frontend_port = port(), port()
    env = {**os.environ, "PORTFOLIO_DIR": str(portfolio), "TRACKER_CONFIG_FILE": str(out / "config.json"), "TRACKER_LAB_DIR": str(out / "lab"),
           "TRACKER_BACKTEST_DIR": str(out / "backtest"), "TRACKER_STRATEGY_DIR": str(out / "strategies"), "TRACKER_QUOTE_SOURCE": "fake", "TRACKER_NAME_LOOKUP": "0",
           "TRACKER_ALLOW_CUSTOM_STRATEGIES": "1", "TRACKER_DEMO_MODE": "0", "TRACKER_LAB_ONLY": "0", "PYTHONPATH": str(ROOT / "dashboard"),
           "BACKEND_PORT": str(backend_port), "FRONTEND_PORT": str(frontend_port)}
    log = stack.enter_context((out / "preview.log").open("w"))
    capture = Path(os.environ["TRACKER_SCREENSHOT_DIR"]) if os.environ.get("TRACKER_SCREENSHOT_DIR") else None
    if capture:
        capture.mkdir(parents=True, exist_ok=True)
        stack.callback(lambda: (capture / "preview.log").write_text((out / "preview.log").read_text()))
    api, url = f"http://127.0.0.1:{backend_port}", f"http://127.0.0.1:{frontend_port}"

    def serve():
        process = subprocess.Popen([sys.executable, "-m", "uvicorn", "browser_backtest_offline_app:app", "--app-dir", str(ROOT / "tests"), "--host", "127.0.0.1",
                                    "--port", str(backend_port)], cwd=out, env=env, stdout=log, stderr=log)
        ready(f"{api}/health", process)
        return process

    running = [serve()]
    stack.callback(lambda: stop(running[-1]))
    frontend = subprocess.Popen(["node", "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--strictPort"], cwd=ROOT / "dashboard/frontend", env=env,
                                stdout=log, stderr=log)
    stack.callback(stop, frontend)
    ready(url, frontend)
    prices, errors = invented(), []
    file = write_chinese_csv(out / f"SHA_{CODE}.csv", prices)

    with sync_playwright() as playwright, ExitStack() as watch:
        browser = playwright.chromium.launch()
        desks = []

        def desk():
            desks.append(Desk(browser, url, api, errors, capture))
            return desks[-1]

        def picture_of_the_failure(kind, *_):
            if kind and capture and desks:
                desks[-1].page.screenshot(path=str(capture / "FAILED.png"))
            return False                                     # anything true would swallow the failure

        watch.push(picture_of_the_failure)
        today = desk()
        print("the data", flush=True)
        the_data(today, file, prices)
        print("a rule", flush=True)
        rule_run = a_rule(today)
        print("own code", flush=True)
        code_run = own_code(today)
        print("a text without a file", flush=True)
        an_unsaved_text(today)
        today.context.close()
        stop(running[-1])
        running.append(serve())
        print("the next day", flush=True)
        tomorrow = desk()
        the_next_day(tomorrow, rule_run, code_run)
        print("other prices", flush=True)
        other_prices(tomorrow, file, prices)
        browser.close()
    assert not errors, errors
print("backtest real browser smoke: ok")
