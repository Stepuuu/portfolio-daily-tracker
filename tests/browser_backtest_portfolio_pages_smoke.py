"""The pages of several stocks in a real browser, with the routes under /api/backtest/portfolios answered from the examples of the contract
(dashboard/frontend/tests/fixtures/backtestPortfolio.json): the smoke with the real service is browser_backtest_portfolio_smoke.

* Two clicks from 测策略 to a run: the list is filled from the holdings, the body holds what was chosen and nothing else.
* What the service says before a run and its buttons; shares that are too much; a run on its way, stopped, failed with a stock taken off, gone.
* Every tab at 390 and 1440 px, light and dark, in Chinese and English: nothing wider than the screen, no text left in Chinese by the page.
* 现在该拿什么: the shares of the person go into the body of one request and into nothing the browser keeps.
Set TRACKER_SCREENSHOT_DIR to keep screenshots.
"""
import copy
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
FRONTEND = ROOT / "dashboard/frontend"
WIDTHS = {1440: 900, 390: 844}
VIEWS = {"now": "现在该拿什么", "stocks": "每只股票", "rebalances": "每次调仓", "blocked": "没成交的", "costs": "成本", "years": "每年和回撤", "checks": "检查", "settings": "设定"}
SIDEWAYS = """(() => [document.documentElement, document.getElementById('main'), ...document.querySelectorAll('.h-\\\\[100dvh\\\\]')]
  .filter(Boolean).map((area) => area.scrollWidth - area.clientWidth).reduce((most, more) => Math.max(most, more), 0))()"""
RUN = "GET /portfolios/runs/{id}"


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


class PortfolioService:
    """The runs of the examples under their own ids. A run that is started here is ``then``: the state its address answers after ``steps`` reads."""

    def __init__(self):
        self.examples = json.loads((FRONTEND / "tests/fixtures/backtestPortfolio.json").read_text())
        self.runs = {answer["id"]: answer for route, answer in self.examples.items() if route.startswith(RUN)}
        self.mixed, self.mainland = self.examples[RUN], self.examples[f"{RUN}  (mainland)"]
        self.then, self.steps, self.notes, self.own = "completed", 1, [], None
        self.started, self.asked, self.reads, self.deleted = [], [], {}, []

    def install(self, page):
        page.route("**/api/backtest/portfolios/**", self.answer)
        # The stocks of the example account are no real ones: only the demo's own service takes them.
        page.route("**/api/backtest/defaults*", lambda route: route.fulfill(json={}))

    def run(self, run_id):
        if not run_id.startswith("new"):
            return self.runs.get(run_id)
        self.reads[run_id] = self.reads.get(run_id, 0) + 1
        request = self.started[int(run_id[3:])]
        if self.reads[run_id] <= self.steps:
            return {**self.examples[f"{RUN}  (running)"], "id": run_id, "request": request}
        source = {"completed": self.mainland, "failed": self.examples[f"{RUN}  (failed)"]}.get(self.then, self.examples[f"{RUN}  (running)"])
        return {**copy.deepcopy(source), "id": run_id, "request": request}

    def preflight(self, body):
        """As the service would: the capital it would take, and the notes a test asked for."""
        example = self.examples["POST /portfolios/preflight"]
        capital = body.get("capital")
        stocks = [{**example["stocks"][0], "ticker": stock["ticker"], "name": None} for stock in body["stocks"]]
        return {**example, "capital": capital or 2_000_000, "capital_auto": capital is None, "stocks": stocks, "notes": self.notes if capital else []}

    def answer(self, route):
        request = route.request
        path = request.url.split("?")[0].split("/api/backtest/portfolios")[1]
        body = request.post_data_json if request.method == "POST" and request.post_data else None
        found = re.fullmatch(r"/runs/([^/]+)(/cancel|/now)?", path)
        if path == "/preflight" and any(stock["ticker"].startswith("IDX:") for stock in body["stocks"]):
            return route.fulfill(status=422, json={"detail": "沪深300 是指数，不能买卖。", "errors": [{"field": "stocks", "message": "沪深300 是指数，不能买卖。"}]})
        if path == "/preflight":
            return route.fulfill(json=self.preflight(body))
        if path == "/runs" and request.method == "POST":
            self.started.append(body)
            return route.fulfill(status=202, json={"id": f"new{len(self.started) - 1}", "status": "queued", "poll": ""})
        if path == "/runs":
            return route.fulfill(json={"runs": [run for run in self.examples["GET /portfolios/runs"]["runs"] if run["id"] not in self.deleted]})
        if found and request.method == "DELETE":
            self.deleted.append(found[1])
            return route.fulfill(json={"id": found[1], "deleted": True})
        if found and found[2] == "/now":
            self.asked.append(body)
            return route.fulfill(json={**self.examples["POST /portfolios/runs/{id}/now  (answer)"], "own": self.own})
        if found and found[2] == "/cancel":
            return route.fulfill(json={**self.examples[f"{RUN}  (running)"], "id": found[1], "status": "cancelled", "stage_text": None, "progress": None})
        snapshot = self.run(found[1]) if found else None
        return route.fulfill(json=snapshot) if snapshot else route.fulfill(status=404, json={"detail": "没有这次回测"})


def go(page, url, path, theme="light"):
    page.emulate_media(color_scheme=theme)
    page.goto(url + path)
    expect(page.get_by_role("heading", level=1)).to_have_count(1, timeout=60000)


def fits(page, what):
    page.wait_for_timeout(250)
    assert page.evaluate(SIDEWAYS) == 0, f"{what}: wider than the screen"


def two_clicks(page, url, service, shot):
    page.set_viewport_size({"width": 1440, "height": 900})
    go(page, url, "/backtest/portfolio")
    chips = page.locator("[data-ask] li[data-stock]")
    expect(chips.nth(1)).to_be_visible(timeout=30000)
    count = chips.count()
    assert 2 <= count <= 10
    expect(page.locator("[data-auto-capital]")).to_have_text("会用 ¥2,000,000")
    shot("ask")
    page.get_by_role("button", name="开始回测").click()
    page.wait_for_url("**/backtest/portfolio/new0")
    expect(page.locator("[data-going]")).to_have_text("正在下载行情：第 5 只，一共 6 只")
    shot("going")
    expect(page.locator("[data-verdict]")).to_contain_text("调仓没有多赚", timeout=15000)
    [body] = service.started
    assert set(body) == {"stocks", "method", "schedule", "period", "costs"}, body
    assert len(body["stocks"]) == count and all(set(stock) == {"ticker", "weight"} and stock["weight"] is None for stock in body["stocks"])
    assert body["method"] == {"kind": "fixed"} and body["schedule"] == {"every": "month"} and body["period"] == "5y" and body["costs"] == {"cost_model": "size"}


def the_form(page, url, service, shot):
    service.notes = service.examples["POST /portfolios/preflight"]["notes"]
    go(page, url, "/backtest/portfolio")
    ask = page.locator("[data-ask]")
    chips = ask.locator("li[data-stock]")
    page.get_by_role("button", name="用自选股").click(timeout=30000)
    expect(chips.nth(2)).to_be_visible()
    first = chips.first.get_attribute("data-stock")
    service.notes = [{**service.notes[0], "tickers": [first]}]
    # What stands in the way, with the two ways out of it.
    ask.locator("[data-chip=capital]").click()
    amount = page.get_by_role("textbox", name="本金")
    amount.fill("4x")                                                          # not accepted: nothing is taken over and the field stays
    page.keyboard.press("Enter")
    expect(amount).to_be_visible()
    amount.fill("4万")
    page.keyboard.press("Enter")
    expect(amount).to_have_count(0)
    expect(ask.locator("[data-chip=capital]")).to_contain_text("40,000")
    note = ask.locator("[data-note=lot]")
    expect(note).to_contain_text("一手最贵时要 1.4 万")
    shot("ask-note")
    count = chips.count()
    note.get_by_role("button", name="去掉").click()
    expect(chips).to_have_count(count - 1)
    note.get_by_role("button", name="用自动的本金").click()
    expect(ask.locator("[data-note=lot]")).to_have_count(0)
    expect(ask.locator("[data-chip=capital]")).to_have_text("自动")
    # An index is no stock: said at once, with the way to take it off.
    field = page.get_by_role("combobox", name="加股票").or_(page.get_by_role("textbox", name="加股票")).first
    field.fill("IDX:000300")
    field.press("Enter")
    expect(ask.locator("[data-note=refused]")).to_contain_text("是指数，不能买卖")
    page.keyboard.press("Escape")                                              # the list of the search field
    shot("ask-index")
    ask.locator("[data-note=refused]").get_by_role("button", name=re.compile("^去掉")).click()
    expect(ask.locator("[data-note=refused]")).to_have_count(0)
    expect(chips).to_have_count(count - 1)
    # Shares: today's parts of the holdings, together 100; more than that is said while typing, and does not start.
    ask.get_by_role("radio", name="固定比例").click()
    fields = ask.locator("[data-weights] input")
    expect(fields).to_have_count(count - 1)
    assert sum(int(fields.nth(at).input_value()) for at in range(count - 1)) == 100
    expect(ask.get_by_role("combobox", name="什么时候调仓")).to_have_value("day")
    fields.first.fill("100")
    expect(ask.get_by_text(re.compile(r"^加起来是 .*%，不能超过 100%。$"))).to_be_visible()
    shot("ask-weights")
    ask.get_by_role("button", name="开始回测").click()
    page.wait_for_timeout(300)
    assert len(service.started) == 1, "nothing starts with shares above 100 %"
    ask.get_by_role("button", name="平均分").click()
    ask.get_by_role("textbox", name="偏离多少个百分点才调").fill("0")
    expect(ask.get_by_text("每天都调仓只会多付费用。请选每周、每月，或者设一个偏离范围。")).to_be_visible()
    ask.get_by_role("textbox", name="偏离多少个百分点才调").fill("")
    # The strongest few, by the keyboard, with the rest of the settings.
    ask.get_by_role("radio", name="固定比例").focus()
    page.keyboard.press("ArrowDown")
    expect(ask.get_by_role("radio", name="涨得最多的几只")).to_be_checked()
    ask.get_by_role("textbox", name="拿几只").fill("2")
    ask.get_by_role("button", name=re.compile("^更多设置")).click()
    shot("ask-more")
    ask.get_by_role("combobox", name="怎么算").select_option("none")
    ask.get_by_role("button", name="开始回测").click()
    page.wait_for_url("**/backtest/portfolio/new1")
    body = service.started[-1]
    assert body["method"] == {"kind": "top", "count": 2, "lookback": 60, "skip_falling": True} and body["schedule"] == {"every": "month"}
    assert body["costs"]["cost_model"] == "none" and all(stock["weight"] is None for stock in body["stocks"])
    # One stock alone is sent to the other page.
    go(page, url, "/backtest/portfolio")
    while chips.count() > 1:
        chips.last.get_by_role("button").click()
    ask.get_by_role("button", name="开始回测").click()
    expect(ask.get_by_text("只有一只股票，请用“一只股票”。")).to_be_visible()
    chips.last.get_by_role("button").click()
    ask.get_by_role("button", name="开始回测").click()
    expect(ask.get_by_text("先选股票，至少两只。")).to_be_visible()
    shot("ask-empty")
    page.get_by_role("radio", name="一只股票").click()
    page.wait_for_url("**/backtest")


def no_result(page, url, service, shot):
    go(page, url, "/backtest/portfolio")
    page.get_by_role("button", name="用我的持仓").click()
    service.then, service.steps = "running", 99
    page.get_by_role("button", name="开始回测").click()
    page.wait_for_url(re.compile("/new2$"))
    page.get_by_role("button", name="取消").click()
    expect(page.get_by_text("已经停止，没有结果。")).to_be_visible()
    shot("cancelled")
    go(page, url, "/backtest/portfolio/e81b6d02f39a")
    failed = page.locator("[data-failed=data]")
    expect(failed).to_contain_text("示例互联 的行情没有拿到。")
    shot("failed")
    service.then, service.steps = "completed", 0
    failed.get_by_role("button", name="去掉它").click()
    page.wait_for_url(re.compile("/new3$"))
    assert "HKG:09991" not in [stock["ticker"] for stock in service.started[-1]["stocks"]] and len(service.started[-1]["stocks"]) == 5
    go(page, url, "/backtest/portfolio/gone")
    expect(page.get_by_text("这次回测已经不在了")).to_be_visible()


def every_tab(page, url, service, shot):
    for theme in ("light", "dark"):
        for width, height in WIDTHS.items():
            page.set_viewport_size({"width": width, "height": height})
            go(page, url, "/backtest/portfolio", theme)
            expect(page.locator("[data-ask] li[data-stock]").first).to_be_visible(timeout=30000)
            expect(page.locator("[data-recent] li")).to_have_count(3)
            fits(page, f"start {width}")
            shot(f"start-{width}-{theme}", True)
            for run in (service.mixed["id"], service.mainland["id"]):
                go(page, url, f"/backtest/portfolio/{run}", theme)
                expect(page.locator("[data-time-chart=ready]")).to_be_visible(timeout=60000)
                fits(page, f"result {width}")
                shot(f"top-{run[:3]}-{width}-{theme}")
                for view, label in VIEWS.items():
                    page.get_by_role("tab", name=re.compile(f"^{label}")).click()
                    panel = page.locator(f"[role=tabpanel][data-view={view}]")
                    expect(panel).to_be_visible()
                    if view == "now":
                        expect(panel.get_by_text(re.compile("另外投入")).first).to_be_visible()
                    if view == "rebalances":
                        panel.locator("[data-rebalances] :is(tbody, li) button").nth(2).click()
                        expect(panel.locator("[data-opened]")).to_be_visible()
                        if run == service.mixed["id"]:
                            expect(panel.locator("[data-fills]")).to_have_count(1)
                        else:
                            expect(panel.get_by_text("这次没有买卖。")).to_be_visible()
                    fits(page, f"{view} {width}")
                    if run == service.mixed["id"] or view in ("now", "blocked", "stocks"):
                        panel.scroll_into_view_if_needed()
                        shot(f"{view}-{run[:3]}-{width}-{theme}", panel)
    page.set_viewport_size({"width": 1440, "height": 900})


def figures(page, url, service, shot):
    """What the tabs say agrees with the result; a fall and a month are shown on the chart; a line can be taken away."""
    result = service.mixed["result"]
    go(page, url, f"/backtest/portfolio/{result['id']}?view=stocks")
    verdict = page.locator("[data-verdict]")
    assert [verdict.locator("[data-honest]").nth(at).inner_text() for at in range(len(result["honest"]))] == result["honest"]
    expect(page.locator("[data-core-table]")).to_contain_text("这些股票本身")
    rows = page.locator("[data-view=stocks] tr[data-stock]")
    best = max(result["stocks"], key=lambda stock: stock["earned"])
    expect(rows.first).to_contain_text(best["name"])
    page.get_by_role("tab", name="每年和回撤").click()
    page.locator("[data-view=years]").get_by_role("button", name=re.compile("开始的这次回撤")).first.click()
    expect(page.locator("[data-stretch]")).to_contain_text("起跌")
    line = page.locator("[data-line=index]")
    expect(line).to_have_attribute("aria-pressed", "true")
    line.click()
    expect(line).to_have_attribute("aria-pressed", "false")
    chart = page.locator("[data-time-chart=ready]")
    chart.focus()
    before = page.locator("[data-net-day]").get_attribute("data-net-day")
    page.keyboard.press("ArrowLeft")
    page.wait_for_timeout(150)
    assert page.locator("[data-net-day]").get_attribute("data-net-day") < before
    shot("fall")
    # Back to the form with what this run was made with.
    page.get_by_role("button", name="改设定再测").click()
    page.wait_for_url("**/backtest/portfolio")
    expect(page.locator("[data-ask] li[data-stock]")).to_have_count(6)
    expect(page.get_by_role("radio", name="涨得最多的几只")).to_be_checked()
    expect(page.get_by_role("textbox", name="比最近多久涨的")).to_have_value("20")
    page.get_by_role("button", name=re.compile("^删掉“四只股票")).click()
    page.get_by_role("button", name="删掉", exact=True).click()
    expect(page.locator("[data-recent] li")).to_have_count(2)
    assert service.deleted == [service.mainland["id"]]


def held_stays_here(page, url, service, shot):
    """The shares go into the body and nowhere else."""
    stocks = [stock["ticker"] for stock in service.started[0]["stocks"]]
    service.asked.clear()
    run = copy.deepcopy(service.mainland)
    run["id"] = run["result"]["id"] = "held"
    run["result"]["stocks"] = [{**run["result"]["stocks"][0], "ticker": ticker} for ticker in stocks]
    service.runs["held"] = run
    go(page, url, "/backtest/portfolio/held")
    expect(page.locator("[data-now] li").first).to_be_visible(timeout=30000)
    page.get_by_role("textbox", name="另外投入").fill("5000")
    page.wait_for_timeout(900)
    sent = service.asked[-1]
    assert sent["money"] == 5000 and set(stocks) <= set(sent["held"]) and all(isinstance(count, int) and count > 0 for count in sent["held"].values()), sent
    shot("now", page.locator("[role=tabpanel]"))
    page.set_viewport_size({"width": 390, "height": 844})
    fits(page, "what to hold now")
    page.locator("[role=tabpanel]").scroll_into_view_if_needed()
    shot("now-390", page.locator("[role=tabpanel]"))
    kept = page.evaluate("JSON.stringify([location.href, {...localStorage}, {...sessionStorage}])")
    assert "held\\\":" not in kept and not any(f"{ticker}\\\":{count}" in kept for ticker, count in sent["held"].items()), kept


def what_to_do_first(page, url, service, shot):
    """Purchases and sales stand first, a stock that needs nothing is folded; a run with one's own money is one click."""
    service.own = {"capital": 15000, "text": "这次回测用的本金是 ¥1,000,000，所以买得起示例芯片；你的钱买不起一手，自己照着做，结果会不一样。可以用 ¥15,000 当本金再测一次，这个本金会和那次结果一起存下来。"}
    for width, height in WIDTHS.items():
        page.set_viewport_size({"width": width, "height": height})
        go(page, url, "/backtest/portfolio/held")
        rows = page.locator("[data-now] li[data-stock]")
        expect(rows).to_have_count(3, timeout=30000)
        assert all(rows.nth(at).get_attribute("data-change") != "0" for at in range(3))
        fits(page, f"what to do first {width}")
        page.locator("[role=tabpanel]").scroll_into_view_if_needed()
        shot(f"now-own-{width}", page.locator("[role=tabpanel]"))
        page.get_by_role("button", name="其余 1 只不用动").click()
        expect(rows).to_have_count(4)
    page.set_viewport_size({"width": 1440, "height": 900})
    count = len(service.started)
    page.get_by_role("button", name="用你的金额再测一次").click()
    page.wait_for_url(re.compile(f"/new{count}$"))
    assert service.started[-1]["capital"] == 15000 and "held" not in service.started[-1]
    service.own = None


def in_english(browser, url, service, shot, errors):
    page = browser.new_context(viewport={"width": 1440, "height": 900}, locale="en-US", color_scheme="light").new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(20000)
    service.install(page)
    page.goto(url + "/backtest/portfolio")
    expect(page.get_by_role("button", name="Start the backtest")).to_be_visible(timeout=60000)
    page.get_by_role("radio", name="The strongest few").click()
    page.get_by_role("button", name=re.compile("^More settings")).click()
    fits(page, "English form")
    shot("en-ask", page=page)
    page.goto(url + f"/backtest/portfolio/{service.mixed['id']}")
    expect(page.locator("[data-time-chart=ready]")).to_be_visible(timeout=60000)
    for label in ("What to hold now", "Each stock", "Each rebalance", "Not filled", "Costs", "Years and drawdowns", "Checks", "Settings"):
        page.get_by_role("tab", name=re.compile(f"^{label}")).click()
        fits(page, label)
        shot(f"en-{label.split()[-1]}", page=page)
    page.set_viewport_size({"width": 390, "height": 844})
    fits(page, "English on a phone")
    shot("en-phone", page=page)


if __name__ == "__main__":
    with ExitStack() as stack:
        out = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="backtest-portfolio-pages-")))
        portfolio = out / "portfolio"
        subprocess.run(create_demo_argv("--output", str(portfolio), "--ledger", "--today", "2026-12-24"), check=True, stdout=subprocess.DEVNULL)
        backend_port, frontend_port = port(), port()
        env = {**os.environ, "PORTFOLIO_DIR": str(portfolio), "TRACKER_CONFIG_FILE": str(out / "config.json"), "TRACKER_LAB_DIR": str(out / "lab"),
               "TRACKER_BACKTEST_DIR": str(out / "backtest"), "TRACKER_QUOTE_SOURCE": "fake", "TRACKER_NAME_LOOKUP": "0", "PYTHONPATH": str(ROOT / "dashboard"),
               "TRACKER_DEMO_MODE": "0", "TRACKER_LAB_ONLY": "0", "BACKEND_PORT": str(backend_port), "FRONTEND_PORT": str(frontend_port)}
        log = stack.enter_context((out / "preview.log").open("w"))
        capture = Path(os.environ["TRACKER_SCREENSHOT_DIR"]) if os.environ.get("TRACKER_SCREENSHOT_DIR") else None
        if capture:
            capture.mkdir(parents=True, exist_ok=True)
        backend = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.main:app", "--app-dir", str(ROOT / "dashboard"), "--host", "127.0.0.1",
                                    "--port", str(backend_port)], cwd=out, env=env, stdout=log, stderr=log)
        stack.callback(stop, backend)
        frontend = subprocess.Popen(["node", "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--strictPort"], cwd=FRONTEND, env=env, stdout=log, stderr=log)
        stack.callback(stop, frontend)
        ready(f"http://127.0.0.1:{backend_port}/health", backend)
        address = f"http://127.0.0.1:{frontend_port}"
        ready(address, frontend)
        problems = []

        with sync_playwright() as playwright:
            chromium = playwright.chromium.launch()
            main = chromium.new_context(viewport={"width": 1440, "height": 900}, locale="zh-CN", color_scheme="light").new_page()
            main.set_default_timeout(20000)
            main.on("pageerror", lambda error: problems.append(str(error)))
            main.on("console", lambda message: problems.append(message.text) if message.type == "error" and "Failed to load resource" not in message.text
                    and "API Error" not in message.text else None)

            def shot(name, area=None, page=main):
                if capture:
                    (area if hasattr(area, "screenshot") else page).screenshot(path=str(capture / f"{name}.png"), **({"full_page": True} if area is True else {}))

            answers = PortfolioService()
            answers.install(main)
            try:
                two_clicks(main, address, answers, shot)
                the_form(main, address, answers, shot)
                no_result(main, address, answers, shot)
                held_stays_here(main, address, answers, shot)
                what_to_do_first(main, address, answers, shot)
                every_tab(main, address, answers, shot)
                figures(main, address, answers, shot)
                in_english(chromium, address, answers, shot, problems)
            except BaseException:
                shot("broken")
                raise
            chromium.close()
        assert not problems, problems
    print("backtest portfolio pages smoke: ok")
