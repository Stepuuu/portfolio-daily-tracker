"""The backtest from an empty folder to the next day, in a real browser on the real service (browser_backtest_app: invented bars, no network).

The other backtest smokes answer the routes themselves, so that every figure is known; here the page and the service meet, and what is shown is
compared with what the service answers.
* Research-only mode, nothing stored: a code is typed, the capital is the service's to choose, the first run downloads and becomes a result;
  the return, the end of the line and the cost are one number wherever they stand. A number is changed and the two runs are compared.
* 700 becomes 腾讯控股, a code nobody knows is said at once, another stock is never set against the one before.
* A run that fails keeps the bar about its stock; one on its way is left and found again; the reading is asked for, written, and still there.
* A strategy of one's own and a search are made, the service is started again: the run is in the records, the strategy opens with its text, the
  search opens from the list with the same finding, and nothing runs by itself.
* Both languages, 1440 and 390: every page of these, nothing wider than the screen, no Chinese in English but names. No desk route is asked.
* The demo: from a holding to a result, which is not kept.
Set TRACKER_SCREENSHOT_DIR to keep pictures.
"""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

from playwright.sync_api import expect, sync_playwright

from runner_date import create_demo_argv

ROOT = Path(__file__).resolve().parents[1]
DESK_ROUTES = ("/api/instruments", "/api/today", "/api/ledger", "/api/plans", "/api/watchlist", "/api/alerts")
#: How far the page is wider than its window, or can push the whole shell out of view (a text for screen readers placed by the shell does that).
LOOSE = """(() => { const main = document.getElementById("main"), shell = main.parentElement
  return Math.max(...[document.documentElement, main].map((area) => area.scrollWidth - area.clientWidth), shell.scrollHeight - shell.clientHeight) })()"""
#: Names stay as they are in English; the strategy below has a Chinese one on purpose.
OWN = "放量站上均线"
NAMES = re.compile("贵州茅台|腾讯控股|沪深300ETF|苹果|微软|中文|" + OWN)
OWN_CODE = """from backtesting.write import *


def position(bars, days=Param(30, 2, 250)):
    return (bars.close > sma(bars.close, days)) & (bars.volume > sma(bars.volume, 20))
"""
BEFORE = re.compile("^上一次")
WAIT = 90_000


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


def percent(value):
    """A return as the page writes it."""
    return f"{value * 100:+.2f}%"


class Visit:
    """One person at one browser, and what the service was asked."""

    def __init__(self, browser, url, capture, *, language="zh", width=1440, height=900, theme="light"):
        touch = {"has_touch": True, "is_mobile": True} if width < 500 else {}
        self.context = browser.new_context(viewport={"width": width, "height": height}, locale="zh-CN", timezone_id="Asia/Shanghai", color_scheme=theme, **touch)
        self.context.add_init_script(f"localStorage.setItem('pdt.language', '{language}'); localStorage.setItem('pdt.theme', '{theme}')")
        self.page = self.context.new_page()
        self.page.set_default_timeout(20000)
        self.url, self.capture, self.where = url, capture, f"{language}-{width}"
        self.errors, self.runs, self.searches, self.desk = [], [], [], []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on("console", lambda said: self.errors.append(said.text) if said.type == "error" and "Failed to load resource" not in said.text
                     and "API Error" not in said.text else None)
        self.page.on("request", self.noted)

    def noted(self, request):
        path = request.url.split("?")[0]
        if any(route in path for route in DESK_ROUTES):
            self.desk.append(path)
        if request.method == "POST" and path.endswith("/api/backtest/runs"):
            self.runs.append(json.loads(request.post_data))
        if request.method == "POST" and path.endswith("/api/backtest/sweeps"):
            self.searches.append(json.loads(request.post_data))

    def go(self, path):
        self.page.goto(self.url + path)

    def shot(self, name):
        if self.capture:
            self.page.wait_for_timeout(300)
            self.page.screenshot(path=str(self.capture / f"{name}-{self.where}.png"))

    def get(self, path):
        answer = self.page.request.get(f"{self.url}/api/backtest{path}")
        assert answer.ok, (path, answer.status)
        return answer.json()

    def chip(self, name):
        return self.page.locator(f"[data-chip='{name}']")

    def button(self, name):
        return self.page.get_by_role("button", name=name, exact=True)

    @property
    def run_id(self):
        return self.page.url.split("?")[0].rsplit("/", 1)[1]

    def type_stock(self, text):
        """Into the bar, with Enter, as somebody who knows the code."""
        if self.page.locator("button[data-chip=ticker]").count():
            self.chip("ticker").click()
        field = self.page.get_by_role("textbox", name="股票代码")
        field.fill(text)
        field.press("Enter")

    def result(self):
        """The finished result on screen, as the service has it."""
        self.page.wait_for_url(re.compile("/backtest/runs/[0-9a-f]+"), timeout=WAIT)
        until = time.monotonic() + WAIT / 1000
        while not (answer := self.get(f"/runs/{self.run_id}?view=page")["result"]):
            assert time.monotonic() < until, "no result"
            time.sleep(.2)
        expect(self.page.locator("[data-linked-chart=ready]")).to_be_visible(timeout=WAIT)
        expect(self.page.locator("tr[data-core=strategy] td").first).to_have_text(percent(answer["core"]["strategy"]["total_return"]))
        return answer

    def run(self):
        before = self.page.url
        self.button("运行").first.click()
        self.page.wait_for_url(lambda url: url != before and re.search("/backtest/runs/[0-9a-f]+", url))

    def well(self):
        assert not self.errors, self.errors
        assert not self.desk, self.desk


def the_first_run(visit):
    page = visit.page
    visit.go("/backtest")
    expect(page.get_by_text("从一只股票开始")).to_be_visible(timeout=WAIT)
    visit.shot("empty")
    visit.type_stock("600519")
    # Nobody chose a capital: the service does, once it knows what a lot costs.
    expect(visit.chip("capital")).to_contain_text("自动")
    expect(visit.chip("method")).to_contain_text("均线趋势")
    visit.run()
    visit.shot("on-its-way")
    found = visit.result()
    assert "capital" not in visit.runs[-1], visit.runs[-1]
    dearest = max(price for price in found["series"]["high"][found["series"]["window"]:] if price)
    assert found["facts"]["capital"] >= 100 * dearest, "one lot can be bought on every day"
    expect(visit.chip("capital")).to_have_text(re.compile("自动 ¥" + f"{found['facts']['capital']:,.0f}"))
    expect(visit.chip("ticker")).to_contain_text("贵州茅台600519")
    expect(page.locator("header p").first).to_have_text(re.compile("贵州茅台 · 均线趋势"))
    # One return and one cost, wherever they stand.
    assert found["core"]["strategy"]["final_value"] == [value for value in found["series"]["equity"] if value is not None][-1]
    expect(page.locator("#main").get_by_text("这个策略").nth(1).locator("xpath=..")).to_contain_text(percent(found["core"]["strategy"]["total_return"]))
    expect(page.locator("tr[data-core=strategy] td").last).to_have_text(f"¥{found['costs']['total']:,.0f}")
    page.get_by_role("tab", name="成本").click()
    expect(page.get_by_role("row", name=re.compile("^一共"))).to_contain_text(f"¥{found['costs']['total']:,.2f}")
    assert abs(sum(part["amount"] for part in found["costs"]["parts"]) - found["costs"]["total"]) < .005
    visit.shot("result")
    return visit.run_id


def a_changed_number(visit, first):
    page = visit.page
    visit.chip("param:period").click()
    field = page.get_by_role("spinbutton", name="均线天数").or_(page.get_by_role("textbox", name="均线天数"))
    field.fill("60")
    field.press("Enter")
    page.wait_for_url(lambda url: first not in url)
    found = visit.result()
    assert found["manifest"]["spec"]["strategy"]["params"]["period"] == 60
    # The run before is laid over it, and one click compares the two.
    expect(page.get_by_role("button", name=BEFORE)).to_be_visible()
    visit.shot("second-run")
    page.get_by_role("link", name="对比").click()
    page.wait_for_url(f"**/backtest/compare?ids={first}*")
    rows = page.locator("[data-figures] [data-run]")
    expect(rows).to_have_count(2, timeout=WAIT)
    for run in visit.get(f"/history/overlay?ids={first},{found['run_id']}")["runs"]:
        expect(page.locator(f"[data-figures] [data-run='{run['run_id']}'] td").first).to_contain_text(percent(run["core"]["total_return"]))
    expect(page.locator("[data-overlay-chart=ready]")).to_be_visible(timeout=WAIT)
    expect(page.locator("#main")).to_contain_text("均线天数")
    visit.shot("comparison")
    page.go_back()
    visit.result()
    return found["run_id"]


def another_stock(visit):
    page = visit.page
    # A code nobody knows is said at once, without the forms the program uses inside, and nothing runs.
    started = len(visit.runs)
    visit.type_stock("70X")
    wrong = page.get_by_role("alert").filter(has_text="70X")
    expect(wrong).to_be_visible()
    assert "SHA:" not in wrong.inner_text(), wrong.inner_text()
    visit.shot("unknown-code")
    # Short codes are how people write them.
    visit.type_stock("700")
    expect(visit.chip("ticker")).to_contain_text("00700")
    expect(wrong).to_have_count(0)
    assert len(visit.runs) == started
    visit.run()
    found = visit.result()
    assert found["facts"]["ticker"] == "HKG:00700"
    expect(visit.chip("capital")).to_contain_text("自动 HK$")
    expect(visit.chip("ticker")).to_contain_text("腾讯控股")
    # Nothing to compare it with: another stock is no comparison, and 对比 asks.
    expect(page.get_by_role("button", name=BEFORE)).to_have_count(0)
    page.get_by_role("link", name="对比").click()
    expect(page.locator(f"[data-pick-other='{found['run_id']}']")).to_be_visible()
    page.go_back()
    visit.result()
    return found["run_id"]


def a_run_that_fails(visit, other):
    page = visit.page
    visit.type_stock("600999")
    visit.run()
    failed = page.locator("[data-run-failed]")
    expect(failed).to_be_visible(timeout=WAIT)
    address = page.url
    visit.shot("failed")
    # Somewhere else and back: the bar is about the stock of this page again, and so is the button.
    visit.go(f"/backtest/runs/{other}")
    visit.result()
    expect(visit.chip("ticker")).to_contain_text("00700")
    page.goto(address)
    expect(failed).to_be_visible()
    expect(visit.chip("ticker")).to_contain_text("600999")
    started = len(visit.runs)
    failed.get_by_role("button", name=re.compile("再试|重试|重新")).first.click()
    page.wait_for_url(lambda url: url != address)
    assert [body["ticker"].split(":")[-1] for body in visit.runs[started:]] == ["600999"], visit.runs[started:]


def a_run_that_is_left(visit):
    page = visit.page
    visit.type_stock("MSFT")
    expect(visit.chip("capital")).to_contain_text("自动")
    visit.run()
    expect(page.locator("[data-run-line]").first).to_be_visible()
    running = visit.run_id
    page.get_by_role("link", name="记录", exact=True).click()
    page.get_by_role("link", name="测策略", exact=True).click()
    way = page.get_by_role("status").filter(has_text="有一个回测还在跑")
    expect(way).to_be_visible()
    way.get_by_role("link").click()
    page.wait_for_url(f"**/runs/{running}")
    assert visit.result()["facts"]["currency"] == "USD"


def the_reading(visit):
    page = visit.page
    page.get_by_role("tab", name="概览").click()
    visit.button("生成 AI 解读").click()
    expect(page.get_by_text("正在写，大约半分钟")).to_be_visible()
    expect(page.get_by_text("按规则生成（没有用模型）")).to_be_visible(timeout=WAIT)
    # Opened again from the records it is still there.
    address = visit.run_id
    page.get_by_role("link", name="记录", exact=True).click()
    page.locator(f"[data-run='{address}'] [data-row-link]").click()
    visit.result()
    expect(page.get_by_text("按规则生成（没有用模型）")).to_be_visible()


def one_of_ones_own(visit):
    """Saved through the service as the editor does it (browser_backtest_write_smoke has the editor itself), run from the bar."""
    page = visit.page
    made = page.request.post(f"{visit.url}/api/backtest/strategies/files", data={"kind": "code", "name": OWN, "code": OWN_CODE})
    assert made.ok, made.text()
    visit.go("/backtest/write")
    expect(page.locator(f"[data-strategy='{OWN}']").or_(page.get_by_text(OWN)).first).to_be_visible(timeout=WAIT)
    visit.go("/backtest?ticker=SHA:600519&strategy=" + made.json()["id"])
    expect(visit.chip("method")).to_contain_text(OWN, timeout=WAIT)
    visit.run()
    found = visit.result()
    assert visit.runs[-1]["strategy"] == made.json()["id"], visit.runs[-1]
    # Text nobody has tried before is run again for the later checks, and they arrive on the page that is open.
    for check in ("未来数据", "可重复"):
        expect(page.get_by_role("group", name="每一项检查").get_by_role("button", name=re.compile(f"^{check} ，没有发现问题"))).to_be_visible(timeout=WAIT)
    visit.shot("own-strategy")
    return found


def a_search(visit):
    page = visit.page
    visit.go("/backtest/search?tickers=SHA:600519&preset=ma_trend&period=5y&grid.period=10-60/10")
    visit.button("开始找").click()
    finding = page.locator("[data-finding]")
    expect(finding).to_be_visible(timeout=WAIT)
    assert "capital" not in visit.searches[-1], visit.searches[-1]
    assert page.locator("[data-tries] tbody tr").count() >= 6
    visit.shot("search")
    # Its best setting opens as a run with the same return over the whole time.
    said = finding.get_by_role("heading").inner_text()
    visit.button("打开这组的回测").click()
    visit.result()
    page.go_back()
    expect(finding).to_be_visible(timeout=WAIT)
    # Two stocks: the list stands as wide as the page, one line each.
    visit.go("/backtest/search?tickers=SHA:600519,HKG:00700,SHA:600999&preset=ma_trend&period=3y&grid.period=20,60")
    visit.button("开始找").click()
    rows = page.locator("[data-stocks] tbody tr")
    expect(rows.filter(has_text="腾讯控股")).to_be_visible(timeout=WAIT)
    expect(rows.filter(has_text="600999").first).to_contain_text("没有结果")
    list_box, main = page.locator("[data-stocks] table").bounding_box(), page.locator("#main").bounding_box()
    assert list_box["width"] >= main["width"] - 60, (list_box, main)
    visit.shot("search-stocks")
    return said


def several_methods(visit):
    page = visit.page
    visit.go("/backtest/search?mode=methods&tickers=SHA:600519&with=ma_trend,rsi_rebound&period=3y")
    visit.button("开始比").click()
    table = page.locator("[data-methods]")
    expect(table.get_by_role("link", name=re.compile("^打开"))).to_have_count(2, timeout=WAIT)
    # The last line is what the methods are measured against: holding, or the price where the capital could not buy enough. The run knows which.
    core = visit.get(f"/runs/{table.get_by_role('link').first.get_attribute('href').rsplit('/', 1)[1]}?view=page")["result"]["core"]
    against = core["hold"] if core["hold"].get("usable") is not False else core["stock"]
    row = table.locator("tbody tr").last
    expect(row).to_contain_text(against["label"])
    expect(row).to_contain_text(percent(against["total_return"]))


def the_next_day(visit, own, said):
    """The service was started again; the browser is another one."""
    page = visit.page
    visit.go("/backtest/runs")
    line = page.locator(f"[data-run='{own['run_id']}']")
    expect(line).to_contain_text(OWN, timeout=WAIT)
    visit.shot("records")
    line.locator("[data-row-link]").click()
    assert visit.result()["core"] == own["core"]
    visit.go("/backtest/write")
    expect(page.get_by_text(OWN).first).to_be_visible(timeout=WAIT)
    # The searches made yesterday are listed; one opens with its finding and its settings.
    visit.go("/backtest/search")
    earlier = page.locator("[data-earlier] a")
    expect(earlier).to_have_count(2, timeout=WAIT)
    visit.shot("earlier-searches")
    earlier.last.click()
    expect(page.locator("[data-finding]").get_by_role("heading")).to_have_text(said, timeout=WAIT)
    expect(page.get_by_role("textbox", name=re.compile("均线天数"))).to_have_value(re.compile("10.*60"))
    page.wait_for_url(re.compile("grid.period="))
    visit.shot("search-again")
    assert not visit.runs and not visit.searches, "nothing runs by itself"


def every_page(visit, first, second, english):
    """In one language at one width: each page is drawn, fits the screen, and speaks one language."""
    page = visit.page
    addresses = {"start": "/backtest", "result": f"/backtest/runs/{first}", "costs": f"/backtest/runs/{second}?view=costs", "records": "/backtest/runs",
                 "comparison": f"/backtest/compare?ids={first},{second}", "ask": f"/backtest/compare?ids={first}", "search": "/backtest/search", "methods": "/backtest/search?mode=methods"}
    for name, path in addresses.items():
        visit.go(path)
        expect(page.get_by_role("heading", level=1)).to_have_count(1, timeout=WAIT)
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(300)
        assert page.evaluate(LOOSE) == 0, (name, visit.where)
        visit.shot(name)
        if english:
            left = [line for line in NAMES.sub("", page.locator("body").inner_text()).splitlines() if re.search("[\u4e00-\u9fff]", line)]
            assert not left, (name, left[:5])
    # The search opened from the list says its title in the language of the page.
    visit.go("/backtest/search")
    title = page.locator("[data-earlier] a").first
    expect(title).to_contain_text("Moving average" if english else "均线趋势")
    title.click()
    expect(page.locator("[data-search]")).to_be_visible(timeout=WAIT)
    page.wait_for_timeout(300)
    assert page.evaluate(LOOSE) == 0, ("opened search", visit.where)
    visit.shot("search-opened")


def the_demo(visit):
    page = visit.page
    visit.go("/")
    row = page.get_by_role("table", name="持仓").locator("tbody tr").filter(has_text="SHA:DEMO").first
    expect(row).to_be_visible(timeout=WAIT)
    row.hover()
    row.get_by_role("link", name="回测这只持仓：示例宽基").click()
    expect(visit.chip("ticker")).to_contain_text("示例宽基", timeout=WAIT)
    expect(page.get_by_text("行情是程序编的", exact=False)).to_be_visible()
    visit.run()
    visit.result()
    visit.shot("demo")
    page.get_by_role("link", name="记录", exact=True).click()
    expect(page.get_by_text("演示模式不保存回测")).to_be_visible()


with ExitStack() as stack:
    out = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="backtest-browser-")))
    (out / "empty").mkdir()
    backend_port, frontend_port = port(), port()
    base = {**os.environ, "PORTFOLIO_DIR": str(out / "empty"), "TRACKER_CONFIG_FILE": str(out / "config.json"), "TRACKER_LAB_DIR": str(out / "lab"),
            "TRACKER_BACKTEST_DIR": str(out / "backtest"), "TRACKER_STRATEGY_DIR": str(out / "strategies"), "TRACKER_QUOTE_SOURCE": "fake", "TRACKER_NAME_LOOKUP": "0",
            "TRACKER_DEMO_MODE": "0", "TRACKER_LAB_ONLY": "1", "TRACKER_ALLOW_CUSTOM_STRATEGIES": "1", "BACKTEST_FIXTURE_REFLECT_SECONDS": "2", "BACKTEST_FIXTURE_SLOW_SECONDS": "5",
            "PYTHONPATH": os.pathsep.join([str(ROOT / "dashboard"), str(ROOT / "tests")]), "BACKEND_PORT": str(backend_port), "FRONTEND_PORT": str(frontend_port)}
    log = stack.enter_context((out / "server.log").open("w"))
    capture = Path(os.environ["TRACKER_SCREENSHOT_DIR"]) if os.environ.get("TRACKER_SCREENSHOT_DIR") else None
    if capture:
        capture.mkdir(parents=True, exist_ok=True)

    def backend(**more):
        process = subprocess.Popen([sys.executable, "-m", "uvicorn", "browser_backtest_app:app", "--host", "127.0.0.1", "--port", str(backend_port)],
                                   cwd=out, env={**base, **more}, stdout=log, stderr=log)
        stack.callback(stop, process)
        ready(f"http://127.0.0.1:{backend_port}/health", process)
        return process

    server = backend()
    frontend = subprocess.Popen(["node", "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--strictPort"], cwd=ROOT / "dashboard/frontend", env=base, stdout=log, stderr=log)
    stack.callback(stop, frontend)
    url = f"http://127.0.0.1:{frontend_port}"
    ready(url, frontend)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE"), headless=True, args=["--no-sandbox"])
        visit = Visit(browser, url, capture)
        try:
            first = the_first_run(visit)
            second = a_changed_number(visit, first)
            tencent = another_stock(visit)
            a_run_that_fails(visit, tencent)
            a_run_that_is_left(visit)
            the_reading(visit)
            own = one_of_ones_own(visit)
            said = a_search(visit)
            several_methods(visit)
            visit.well()
            visit.context.close()

            stop(server)
            server = backend()
            visit = Visit(browser, url, capture)
            the_next_day(visit, own, said)
            visit.well()
            visit.context.close()
            for language, width, height, theme in (("zh", 1440, 900, "dark"), ("zh", 390, 844, "light"), ("en", 1440, 900, "light"), ("en", 390, 844, "dark")):
                visit = Visit(browser, url, capture, language=language, width=width, height=height, theme=theme)
                every_page(visit, first, second, language == "en")
                visit.well()
                visit.context.close()

            stop(server)
            demo = out / "demo"
            subprocess.run(create_demo_argv("--output", str(demo), "--ledger", "--refresh", "--today", "2026-12-24"), check=True, stdout=subprocess.DEVNULL)
            server = backend(TRACKER_DEMO_MODE="1", TRACKER_LAB_ONLY="0", PORTFOLIO_DIR=str(demo), TRACKER_BACKTEST_DIR=str(out / "demo-backtest"))
            visit = Visit(browser, url, capture)
            the_demo(visit)
            assert not visit.errors, visit.errors
        except Exception:
            if capture:
                visit.page.screenshot(path=str(capture / "failure.png"))
            log.flush()
            print((out / "server.log").read_text()[-3000:])
            raise
        browser.close()
print("backtest browser smoke: ok")
