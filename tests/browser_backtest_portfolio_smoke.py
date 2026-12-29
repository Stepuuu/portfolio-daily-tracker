"""Several stocks in one account from the form to the result, in a real browser on the real service (browser_backtest_app: invented bars and rates, no network).
The pages with every state of the contract are in browser_backtest_portfolio_pages_smoke; here the page and the service meet.

* The demo: two clicks from 测策略 to a result over the holdings, and 现在该拿什么 with them: what the page shows is what the service answers.
* A mixed list in the research mode: nothing stored, a capital that does not pay a lot, a stop in the middle of a download, a stock without prices taken
  off, a result, all its tabs, the English page and the narrow one.
* The service is started again: the run is in the list and opens as it was; one stock and several do not see each other's runs.
Set TRACKER_SCREENSHOT_DIR to keep pictures.
"""
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from contextlib import ExitStack
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from runner_date import create_demo_argv

ROOT = Path(__file__).resolve().parents[1]
WAIT = 90_000
SIDEWAYS = """(() => [document.documentElement, document.getElementById('main')].filter(Boolean).map((area) => area.scrollWidth - area.clientWidth)
  .reduce((most, more) => Math.max(most, more), 0))()"""
CHINESE = re.compile("[\\u4e00-\\u9fff]")
NAMES = re.compile("贵州茅台|腾讯控股|沪深300ETF|沪深300|苹果|微软|平安银行|中文")
VIEWS = ("每只股票", "每次调仓", "成本", "每年和回撤", "检查", "设定")
ENGLISH_VIEWS = ("What to hold now", "Each stock", "Each rebalance", "Costs", "Years and drawdowns", "Checks", "Settings")
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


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
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"{url}: process exited")
        try:
            opener.open(url, timeout=1).close()
            return
        except OSError:
            time.sleep(.1)
    raise RuntimeError(f"{url} did not become ready")


class Visit:
    """One person at one browser."""

    def __init__(self, browser, url, capture, *, language="zh", width=1440, height=900):
        self.context = browser.new_context(viewport={"width": width, "height": height}, locale="zh-CN", timezone_id="Asia/Shanghai", color_scheme="light")
        self.context.add_init_script(f"localStorage.setItem('pdt.language', '{language}')")
        self.page = self.context.new_page()
        self.page.set_default_timeout(20000)
        self.url, self.capture, self.errors, self.bodies = url, capture, [], []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on("console", lambda said: self.errors.append(said.text) if said.type == "error" and "Failed to load resource" not in said.text
                     and "API Error" not in said.text else None)
        self.page.on("request", lambda asked: self.bodies.append((asked.url.split("/api/")[1], json.loads(asked.post_data)))
                     if asked.method == "POST" and "/portfolios/" in asked.url and asked.post_data else None)

    def go(self, path):
        self.page.goto(self.url + path)
        expect(self.page.get_by_role("heading", level=1)).to_have_count(1, timeout=WAIT)

    def shot(self, name, area=None):
        if self.capture:
            self.page.wait_for_timeout(250)
            (area or self.page).screenshot(path=str(self.capture / f"{name}.png"))

    def snapshot(self):
        answer = self.page.request.get(f"{self.url}/api/backtest/portfolios/runs/{self.page.url.split('?')[0].rsplit('/', 1)[1]}")
        assert answer.ok, answer.status
        return answer.json()

    def started(self):
        return [body for path, body in self.bodies if path == "backtest/portfolios/runs"]

    def start(self):
        before = self.page.url
        self.page.get_by_role("button", name="开始回测").click()
        self.page.wait_for_url(lambda url: url != before and re.search("/backtest/portfolio/[0-9a-f]+$", url), timeout=WAIT)

    def result(self):
        """The finished run on the screen: one return, one cost and one title, here and in the answer."""
        expect(self.page.locator("[data-verdict]")).to_be_visible(timeout=WAIT)
        expect(self.page.locator("[data-time-chart=ready]")).to_be_visible(timeout=WAIT)
        found = self.snapshot()["result"]
        row = self.page.locator("tr[data-core=strategy] td")
        expect(row.first).to_have_text(f"{found['core']['strategy']['total_return'] * 100:+.2f}%")
        assert found["series"]["equity"][-1] == found["core"]["strategy"]["final_value"]
        assert abs(sum(part["amount"] for part in found["costs"]["parts"]) - found["costs"]["total"]) < .005
        assert abs(sum(stock["earned"] for stock in found["stocks"]) - (found["series"]["equity"][-1] - found["series"]["capital"])) < .02
        return found

    def add(self, text):
        field = self.page.get_by_role("combobox", name="加股票").or_(self.page.get_by_role("textbox", name="加股票")).first
        count = self.page.locator("[data-ask] li[data-stock]").count()
        field.fill(text)
        field.press("Enter")
        expect(self.page.locator("[data-ask] li[data-stock]")).to_have_count(count + 1)

    def fits(self, what):
        self.page.wait_for_timeout(200)
        assert self.page.evaluate(SIDEWAYS) == 0, f"{what}: wider than the screen"

    def tab(self, name):
        self.page.get_by_role("tab", name=re.compile(f"^{name}")).click()

    def well(self):
        assert not self.errors, self.errors
        self.context.close()


def the_demo(visit):
    page = visit.page
    visit.go("/backtest")
    page.get_by_role("radio", name="几只股票").click()                       # one
    page.wait_for_url("**/backtest/portfolio")
    chips = page.locator("[data-ask] li[data-stock]")
    expect(chips.nth(1)).to_be_visible(timeout=WAIT)
    said = page.locator("[data-auto-capital]")
    expect(said).to_be_visible()
    visit.shot("demo-form")
    listed = [chips.nth(at).get_attribute("data-stock") for at in range(chips.count())]
    capital = said.inner_text()
    visit.start()                                                              # two
    found = visit.result()
    assert [stock["ticker"] for stock in found["stocks"]] == listed and f"{found['core']['strategy']['total_return'] * 100:+.2f}%"
    amount = next(row for row in found["settings"] if row["key"] == "capital")
    assert re.sub(r"[^\d]", "", capital) == f"{amount['value']:.0f}" and amount["default"], (capital, amount)
    visit.shot("demo-result")
    # 现在该拿什么: with the holdings of the page, asked once, and nowhere afterwards.
    expect(page.locator("[data-now] li[data-stock]").first).to_be_visible()
    path, body = visit.bodies[-1]
    assert path.endswith("/now") and set(body["held"]) <= set(listed) and body["held"], visit.bodies[-1]
    answer = page.request.post(f"{visit.url}/api/{path}", data=body).json()
    quiet = [row["ticker"] for row in answer["rows"] if row["quiet"]]
    if 0 < len(quiet) < len(listed):                                           # what needs nothing is one line until somebody opens it
        expect(page.locator("[data-now] li[data-stock]")).to_have_count(len(listed) - len(quiet))
        page.locator("[data-now] [data-folded]").click()
    assert [row["ticker"] for row in answer["rows"]] == listed
    for row in answer["rows"]:
        expect(page.locator(f"[data-now] li[data-stock='{row['ticker']}']")).to_contain_text(row["text"])
    page.get_by_role("textbox", name="另外投入").fill("100000")
    expect(page.get_by_text(re.compile("^名单里你有的，加上另外投入，一共"))).to_be_visible()
    page.wait_for_timeout(900)
    assert visit.bodies[-1][1]["money"] == 100000
    visit.shot("demo-now")
    shares = json.dumps(body["held"])
    assert shares not in page.content() and "held" not in json.dumps(visit.snapshot())


def score_on_holdings(visit):
    """The research shortcut uses the holdings, even after a different method was tried."""
    page = visit.page
    visit.go("/backtest/portfolio?holdings=1&method=score")
    expect(page.locator("[data-way=score] input")).to_be_checked()
    expect(page.locator("[data-ask] li[data-stock]").nth(1)).to_be_visible()
    page.locator("[data-way=code]").click()
    expect(page.get_by_role("button", name="开始回测")).to_be_disabled()
    page.get_by_role("button", name="改用多因子回测").click()
    page.get_by_role("button", name="侧重控制回撤").click()
    page.get_by_label("单只上限", exact=True).fill("30")
    visit.fits("score settings")
    visit.start()
    found = visit.result()
    method = visit.started()[-1]["method"]
    assert method["kind"] == "score" and method["cap"] == .30 and method["exposure"] == .75
    assert method["drawdown"] == 1 and method["momentum"] == .5
    assert visit.snapshot()["request"]["method"] == method
    assert len(found["stocks"]) > 1
    visit.fits("score result")


def a_mixed_list(visit):
    page = visit.page
    visit.go("/backtest/portfolio")
    for text in ("600519", "510300", "00700", "MSFT"):
        visit.add(text)
    listed = ["SHA:600519", "SHA:510300", "HKG:00700"]
    unknown = page.locator("[data-note=missing]")
    expect(unknown).to_contain_text("行情还没下载，先不知道一手要多少钱。", timeout=WAIT)
    expect(page.locator("[data-auto-capital]")).to_have_count(0)
    visit.shot("mixed-form")
    # Stopped while the last stock is on its way: at once, and nothing is left of it.
    visit.start()
    expect(page.locator("[data-going]")).to_contain_text("第 4 只，一共 4 只", timeout=WAIT)
    visit.shot("mixed-going")
    page.get_by_role("button", name="取消").click()
    expect(page.get_by_text("已经停止，没有结果。")).to_be_visible(timeout=3000)
    snapshot = visit.snapshot()
    assert snapshot["status"] == "cancelled" and snapshot["result"] is None
    # The prices of three are stored now: a capital that does not pay a lot is said before the run. Two of them are too dear: without both no list is left, so
    # only the other way out is offered.
    visit.go("/backtest/portfolio")
    if page.locator("[data-ask] li[data-stock]").count() == 4:
        page.locator("[data-ask] li[data-stock]").last.get_by_role("button").click()
    page.locator("[data-chip=capital]").click()
    page.get_by_role("textbox", name="本金").fill("30000")
    page.keyboard.press("Enter")
    poor = page.locator("[data-note=lot]")
    expect(poor).to_contain_text(re.compile("买不起一手|买不到"), timeout=WAIT)
    expect(poor.get_by_role("button", name=re.compile("^去掉"))).to_have_count(0)
    expect(page.locator("[data-ask] li[data-stock]").first).to_contain_text("贵州茅台")          # typed as a code, known by now
    visit.shot("mixed-too-dear")
    poor.get_by_role("button", name="用自动的本金").click()
    expect(poor).to_have_count(0)
    expect(page.locator("[data-auto-capital]")).to_be_visible(timeout=WAIT)
    # A stock nobody has prices of: named, and taken off with one click, which starts again.
    visit.add("600999")
    visit.start()
    failed = page.locator("[data-failed=data]")
    expect(failed).to_contain_text("的行情没有拿到。", timeout=WAIT)
    visit.shot("mixed-failed")
    before = page.url
    failed.get_by_role("button", name="去掉它").click()
    page.wait_for_url(lambda url: url != before, timeout=WAIT)
    assert len(visit.started()[-1]["stocks"]) == 3, visit.started()[-1]
    found = visit.result()
    assert [stock["ticker"] for stock in found["stocks"]] == listed
    assert found["mixed"] and found["home"] == "CNY" and {row["key"] for row in found["settings"]} >= {"exchange_cost", "cost_model"}
    assert {check["id"]: check["status"] for check in found["trust"]["checks"]}.items() >= {"books": "ok", "rules": "ok"}.items(), found["trust"]["checks"]
    visit.shot("mixed-result")
    for name in VIEWS:
        visit.tab(name)
        visit.fits(name)
    # Shares of one's own cannot be read here: a sum to put in is enough.
    visit.tab("现在该拿什么")
    page.get_by_role("textbox", name="另外投入").fill("2000000")
    expect(page.locator("[data-now] li")).to_have_count(3)
    expect(page.locator("[data-now] li").first).to_contain_text("该拿")
    run_id = page.url.split("?")[0].rsplit("/", 1)[1]
    visit.go("/backtest/portfolio")                                            # the stock without prices is off the form too: the next start does not fail again
    expect(page.locator("[data-ask] li[data-stock]")).to_have_count(3)
    expect(page.locator("[data-ask]")).not_to_contain_text("600999")
    return run_id, found


def after_a_restart(browser, url, capture, run_id, before):
    visit = Visit(browser, url, capture)
    page = visit.page
    visit.go("/backtest/portfolio")
    recent = page.locator("[data-recent] li")
    expect(recent).to_have_count(1, timeout=WAIT)
    expect(recent.first).to_contain_text(re.compile("每月末调仓.*2026-\\d\\d-\\d\\d \\d\\d:\\d\\d", re.S))
                                # the one with a result: the stopped and the failed one went with the process
    recent.get_by_role("link").first.click()
    page.wait_for_url(f"**/{run_id}")
    assert visit.result() == before
    alone = page.request.get(f"{url}/api/backtest/runs/{run_id}")
    assert alone.status == 404 and run_id not in page.request.get(f"{url}/api/backtest/runs").text()
    visit.well()
    for width, height in ((1440, 900), (390, 844)):
        visit = Visit(browser, url, capture, language="en", width=width, height=height)
        page = visit.page
        visit.go(f"/backtest/portfolio/{run_id}")
        expect(page.locator("[data-time-chart=ready]")).to_be_visible(timeout=WAIT)
        for name in ENGLISH_VIEWS:
            visit.tab(name)
            visit.fits(f"{name} at {width}")
            text = NAMES.sub("", page.locator("#main").inner_text())
            assert not CHINESE.search(text), (name, [line for line in text.splitlines() if CHINESE.search(line)][:5])
        visit.shot(f"english-{width}")
        visit.well()


if __name__ == "__main__":
    with ExitStack() as stack:
        out = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="backtest-portfolio-")))
        (out / "empty").mkdir()
        backend_port, frontend_port = port(), port()
        base = {**os.environ, "PORTFOLIO_DIR": str(out / "empty"), "TRACKER_CONFIG_FILE": str(out / "config.json"), "TRACKER_LAB_DIR": str(out / "lab"),
                "TRACKER_BACKTEST_DIR": str(out / "backtest"), "TRACKER_STRATEGY_DIR": str(out / "strategies"), "TRACKER_QUOTE_SOURCE": "fake", "TRACKER_NAME_LOOKUP": "0",
                "TRACKER_DEMO_MODE": "0", "TRACKER_LAB_ONLY": "1", "BACKTEST_FIXTURE_SLOW_SECONDS": "12",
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
        frontend = subprocess.Popen(["node", "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--strictPort"], cwd=ROOT / "dashboard/frontend", env=base,
                                    stdout=log, stderr=log)
        stack.callback(stop, frontend)
        url = f"http://127.0.0.1:{frontend_port}"
        ready(url, frontend)
        with sync_playwright() as playwright:
            chromium = playwright.chromium.launch(executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE"), headless=True, args=["--no-sandbox"])
            visit = Visit(chromium, url, capture)
            try:
                run_id, found = a_mixed_list(visit)
                visit.well()
                stop(server)
                server = backend()
                after_a_restart(chromium, url, capture, run_id, found)
                stop(server)
                demo = out / "demo"
                subprocess.run(create_demo_argv("--output", str(demo), "--ledger", "--refresh", "--today", "2026-12-24"), check=True, stdout=subprocess.DEVNULL)
                server = backend(TRACKER_DEMO_MODE="1", TRACKER_LAB_ONLY="0", PORTFOLIO_DIR=str(demo), TRACKER_BACKTEST_DIR=str(out / "demo-backtest"))
                visit = Visit(chromium, url, capture)
                the_demo(visit)
                score_on_holdings(visit)
                visit.well()
            except BaseException:
                if capture and not visit.page.is_closed():
                    visit.page.screenshot(path=str(capture / "broken.png"))
                log.flush()
                print((out / "server.log").read_text()[-3000:])
                raise
            chromium.close()
    print("backtest portfolio smoke: ok")
