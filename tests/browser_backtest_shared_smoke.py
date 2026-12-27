"""The shared parts of the backtest pages in a real browser.

* The gallery (/__ui/backtest, no API calls): every state in both themes without an error, nothing wider than the
  screen at 1440, 1100 and 390 px; the linked chart by mouse, by keyboard, by touch and as a table, a stretch measured.
* The pages in the app, with the routes of schema 3 answered in the browser (browser_backtest3_service): one row of
  tabs, a change of a parameter run with Enter, the result before kept on screen until the new one is there, the
  checks that arrive later, the same chart from one run to the next, a remedy accepted, another cost model chosen, a run that is gone asked for once.
Set TRACKER_SCREENSHOT_DIR to keep screenshots.
"""
from contextlib import ExitStack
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

from browser_backtest3_service import BacktestService, generated_run
from runner_date import create_demo_argv

ROOT = Path(__file__).resolve().parents[1]
WIDTHS = {1440: 900, 1100: 800, 390: 844}
PARTS = ["page", "ten", "checking", "previous", "rsi", "short", "none", "legacy", "changed", "bar", "trust", "core", "costs", "data", "running",
         "failed", "problem", "states"]
DAY = re.compile(r"\d{4}-\d{2}-\d{2} 周[一二三四五]")
# Wider than it shows: the window, or an area that scrolls the page.
SIDEWAYS = """(() => [document.documentElement, document.getElementById('main'), ...document.querySelectorAll('.h-\\\\[100dvh\\\\]')]
  .filter(Boolean).map((area) => area.scrollWidth - area.clientWidth).reduce((most, more) => Math.max(most, more), 0))()"""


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


def eventually(check, what, page, seconds=10):
    deadline = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < deadline, what
        page.wait_for_timeout(50)


def day_of(page):
    return DAY.search(page.locator("[data-chart-day]").first.inner_text()).group(0)[:10]


def gallery(page, url, shot):
    for theme in ("light", "dark"):
        for width, height in WIDTHS.items():
            page.set_viewport_size({"width": width, "height": height})
            page.goto(f"{url}/__ui/backtest?theme={theme}")
            expect(page.locator("main section[aria-labelledby]")).to_have_count(len(PARTS), timeout=60000)
            expect(page.locator("[data-linked-chart=loading], [data-linked-chart=failed]")).to_have_count(0, timeout=60000)
            assert page.evaluate("document.documentElement.dataset.theme") == theme
            assert page.evaluate(SIDEWAYS) == 0, (theme, width)
        shot(f"gallery-{theme}")


def chart_by_mouse_keyboard_and_table(page, url, shot):
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto(f"{url}/__ui/backtest?part=page&bare&theme=light")
    chart = page.locator("[data-linked-chart=ready]")
    expect(chart).to_be_visible(timeout=60000)
    page.wait_for_timeout(300)
    box = chart.bounding_box()

    # Mouse: the day under the pointer in every pane at once; back to the last day when it leaves.
    last = day_of(page)
    page.mouse.move(box["x"] + 200, box["y"] + 100)
    page.wait_for_timeout(150)
    early = day_of(page)
    page.mouse.move(box["x"] + 200, box["y"] + 330)
    page.wait_for_timeout(150)
    assert day_of(page) == early < last, "one day in the price and in the net value"
    page.mouse.move(box["x"] + 200, box["y"] - 60)
    page.wait_for_timeout(150)
    assert day_of(page) == last

    # Keyboard: a day, ten days, the trade before; Esc ends it.
    chart.focus()
    page.keyboard.press("ArrowLeft")
    page.wait_for_timeout(100)
    one = day_of(page)
    page.keyboard.press("Shift+ArrowLeft")
    page.wait_for_timeout(100)
    ten = day_of(page)
    assert ten < one < last, (ten, one, last)
    page.keyboard.press("[")
    expect(page.get_by_text(re.compile(r"^第 \d+ 笔 · "))).to_be_visible()
    shot("chart-trade")
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    page.wait_for_timeout(100)
    assert day_of(page) == last

    # Measuring: from the keyboard, and dragged with the tool on; the periods and 真实价格 move the same chart.
    measured = page.locator("[data-chart-measure]")
    page.keyboard.press("m")
    page.keyboard.press("Shift+ArrowLeft")
    page.keyboard.press("Shift+ArrowLeft")
    expect(measured).to_contain_text("20 个交易日")
    for line in ("价格（含分红）", "这个策略", "一直持有"):
        expect(measured).to_contain_text(line)
    page.keyboard.press("Escape")
    expect(measured).to_have_count(0)
    page.get_by_role("button", name="测量", exact=True).click()
    page.mouse.move(box["x"] + 300, box["y"] + 120)
    page.mouse.down()
    page.mouse.move(box["x"] + 500, box["y"] + 120, steps=8)
    page.mouse.up()
    expect(measured).to_be_visible()
    shot("chart-measured")
    page.get_by_role("button", name="结束测量").click()
    canvas = chart.locator("canvas").first.element_handle()
    page.get_by_role("radio", name="1年", exact=True).click()
    page.get_by_role("radio", name="真实价格", exact=True).click()
    page.wait_for_timeout(200)
    assert canvas.evaluate("node => node.isConnected"), "the chart is moved, not built again"

    # The same days as a table: what a screen reader and a spreadsheet read.
    page.get_by_role("button", name="看表格").click()
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_role("columnheader", name="日期")).to_be_visible()
    expect(dialog.locator("tbody tr").first).to_contain_text(last)
    shot("chart-table")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)


def chart_by_touch(browser, url, errors):
    """A phone: the page scrolls when the finger starts on the chart, a tap shows its day, a held finger reads day by day."""
    context = browser.new_context(viewport={"width": 390, "height": 844}, locale="zh-CN", has_touch=True, is_mobile=True)
    page = context.new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"{url}/__ui/backtest?part=page&bare&theme=light")
    chart = page.locator("[data-linked-chart=ready]")
    expect(chart).to_be_visible(timeout=60000)
    page.wait_for_timeout(300)
    touch = context.new_cdp_session(page)

    def finger(kind, x=None, y=None):
        touch.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [] if x is None else [{"x": x, "y": y}]})
        page.wait_for_timeout(16)

    start = chart.bounding_box()["y"]
    finger("touchStart", 150, start + 160)
    for step in range(12):
        finger("touchMove", 150, start + 160 - 20 * step)
    finger("touchEnd")
    page.wait_for_timeout(400)
    top = chart.bounding_box()["y"]
    assert top < start - 100, ("the page scrolls under the finger", start, top)

    last = day_of(page)
    page.touchscreen.tap(120, top + 60)
    page.wait_for_timeout(300)
    tapped = day_of(page)
    assert tapped < last, "a tap shows its day"
    page.wait_for_timeout(500)
    # Lower than the label of the trade that the tap may have marked.
    finger("touchStart", 120, top + 130)
    page.wait_for_timeout(500)
    for step in range(12):
        finger("touchMove", 120 + 8 * step, top + 130)
    finger("touchEnd")
    page.wait_for_timeout(200)
    assert tapped < day_of(page) < last, (tapped, day_of(page), last)
    context.close()


def a_change_and_a_run(page, url, service, shot):
    """The one gesture the pages are made for: change a number, press Enter, compare."""
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto(url + "/backtest/runs/first")
    chart = page.locator("[data-linked-chart=ready]")
    expect(chart).to_be_visible(timeout=60000)
    expect(page.get_by_role("navigation", name="回测的五个地方")).to_have_count(1)
    expect(page.get_by_role("navigation", name="回测的五个地方").get_by_role("link")).to_have_count(5)
    page.wait_for_timeout(300)
    assert chart.bounding_box()["y"] < 380, "the chart starts in the first screen"
    shot("result")
    # An empty setting shows the number the service takes there.
    page.locator("[data-chip=settings]").click()
    expect(page.get_by_role("dialog").get_by_label("买入佣金")).to_have_attribute("placeholder", "0.025")
    page.keyboard.press("Escape")
    page.get_by_role("radio", name="1年", exact=True).click()
    canvas = chart.locator("canvas").first.element_handle()

    page.locator("[data-chip='param:fast']").click()
    page.get_by_role("spinbutton", name="快线").or_(page.get_by_role("textbox", name="快线")).fill("20")
    page.keyboard.press("Enter")
    # Until the new figures are there the ones before stay, said to be the ones before.
    expect(page.get_by_role("status", name="回测进度")).to_be_visible()
    expect(page.locator("[data-before]")).to_have_attribute("aria-busy", "true")
    page.wait_for_url("**/backtest/runs/new1")
    assert service.bodies == [{"ticker": "SHA:600519", "preset": "sma_cross", "params": {"fast": 20}, "period": "3y", "capital": 500000, "cost_model": "fixed", "replaces": "first"}], service.bodies
    expect(page.locator("[data-verdict=running]")).to_be_visible()
    expect(page.locator("[data-check=lookahead]")).to_have_attribute("data-status", "running")
    expect(page.locator("[data-before]")).to_have_count(0)
    expect(page.get_by_role("banner").get_by_text("贵州茅台 · 双均线 20/30")).to_be_visible()
    expect(page.locator("[data-verdict=running]")).to_have_count(0, timeout=15000)
    polls = service.polls["new1"]
    reads = service.reads["new1"]
    page.wait_for_timeout(1600)
    assert (service.polls["new1"], service.reads["new1"]) == (polls, reads), "nothing is asked for once the checks are done"
    assert canvas.evaluate("node => node.isConnected"), "the chart of the run before is the chart of this one"
    expect(page.get_by_role("radio", name="1年", exact=True)).to_be_checked()
    # The run before can be laid over this one.
    page.get_by_role("button", name=re.compile("^上一次 ")).click()
    expect(page.locator("[data-linked-chart=ready]")).to_be_visible()
    shot("result-with-the-last-run")
    page.get_by_role("button", name="收藏", exact=True).click()
    expect(page.get_by_role("button", name="取消收藏")).to_be_visible()


def a_remedy_and_a_failure(page, url, service, shot):
    """Too little capital is said before the run, with a remedy; a strategy that fails says where."""
    page.locator("[data-chip=capital]").click()
    page.get_by_role("textbox", name="本金").or_(page.get_by_role("spinbutton", name="本金")).fill("100000")
    page.keyboard.press("Escape")
    expect(page.get_by_role("button", name="改成 ¥500,000")).to_be_visible()
    shot("too-little")
    page.get_by_role("button", name="改成 ¥500,000").click()
    expect(page.locator("[data-chip=capital]")).to_contain_text("¥500,000")
    failed = service.examples["GET /runs/{id}  (failed)"]
    service.failure = {key: failed[key] for key in ("error", "problem", "logs")}
    before = len(service.bodies)
    page.get_by_role("button", name=re.compile("^运行")).click()
    alert = page.locator("[data-run-failed]")
    expect(alert).to_be_visible(timeout=15000)
    expect(alert).to_contain_text("第 12 行，算到 2024-03-07 时")
    assert len(service.bodies) == before + 1
    shot("failed")
    service.failure = None


def the_cost_of_trading(page, url, service, shot):
    """A run from before the models keeps its fixed rate; another one is chosen with the keyboard and run, and the setting fits a phone."""
    page.goto(url + "/backtest/runs/first?view=data")
    expect(page.locator("[data-view=data]")).to_contain_text("固定比例，每边 0.05%", timeout=60000)
    page.locator("[data-chip=settings]").click()
    dialog = page.get_by_role("dialog", name="回测设定")
    model, slippage = dialog.get_by_label("买卖的代价"), dialog.get_by_label("滑点", exact=True)
    expect(model).to_have_value("fixed")
    expect(slippage).to_have_attribute("placeholder", "0.05")
    model.select_option("none")
    expect(slippage).to_have_count(0)
    model.select_option("size")
    much = dialog.get_by_role("radiogroup", name="估多少")
    much.get_by_role("radio", name="照估计").focus()
    page.keyboard.press("ArrowRight")
    expect(much.get_by_role("radio", name="两倍")).to_be_checked()
    shot("cost-setting")
    dialog.get_by_role("button", name="运行", exact=True).click()
    page.wait_for_url("**/backtest/runs/new*")
    asked = service.bodies[-1]
    assert (asked["cost_model"], asked["cost_times"], "slippage_pct" in asked) == ("size", 2, False), asked
    expect(page.locator("[data-verdict=running]")).to_have_count(0, timeout=15000)
    expect(page.locator("[data-chip=settings]")).not_to_contain_text("已改")
    # On a phone every setting is in one sheet; it shows what the run was made with.
    page.set_viewport_size({"width": 390, "height": 844})
    page.get_by_role("button", name="改", exact=True).click()
    dialog.get_by_text("其他设定（改过 1 项）").click()
    expect(dialog.get_by_label("买卖的代价")).to_have_value("size")
    expect(much.get_by_role("radio", name="两倍")).to_be_checked()
    much.scroll_into_view_if_needed()
    assert page.evaluate(SIDEWAYS) == 0 and dialog.evaluate("node => node.scrollWidth <= node.clientWidth")
    shot("cost-setting-phone")
    page.keyboard.press("Escape")
    page.set_viewport_size({"width": 1440, "height": 900})


def every_place(page, url, service, shot):
    for width, height in WIDTHS.items():
        page.set_viewport_size({"width": width, "height": height})
        for path in ("/backtest", "/backtest/write", "/backtest/data", "/backtest/search", "/backtest/runs", "/backtest/compare", "/backtest/runs/first"):
            page.goto(url + path)
            expect(page.get_by_role("navigation", name="回测的五个地方")).to_be_visible(timeout=60000)
            expect(page.get_by_role("heading", level=1)).to_have_count(1)
            page.wait_for_timeout(400)
            assert page.evaluate(SIDEWAYS) == 0, (path, width)
        shot(f"result-{width}")
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto(url + "/backtest/runs/gone?ticker=SHA:600519&preset=sma_cross")
    expect(page.get_by_text("这次回测已经不在了")).to_be_visible()
    page.wait_for_timeout(1500)
    assert service.reads["gone"] == 1, "a run the service does not have is asked for once"
    page.get_by_role("button", name="按同样的设定再做一次").click()
    page.wait_for_url("**/backtest?ticker=SHA*preset=sma_cross")


with ExitStack() as stack:
    out = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="backtest-shared-browser-")))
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
    frontend = subprocess.Popen(["node", "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--strictPort"], cwd=ROOT / "dashboard/frontend", env=env,
                                stdout=log, stderr=log)
    stack.callback(stop, frontend)
    ready(f"http://127.0.0.1:{backend_port}/health", backend)
    url = f"http://127.0.0.1:{frontend_port}"
    ready(url, frontend)
    errors = []

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_context(viewport={"width": 1440, "height": 900}, locale="zh-CN", color_scheme="dark").new_page()
        page.set_default_timeout(20000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: errors.append(message.text) if message.type == "error" and "Failed to load resource" not in message.text
                and "API Error" not in message.text else None)

        def shot(name):
            if capture:
                page.screenshot(path=str(capture / f"{name}.png"))

        gallery(page, url, shot)
        chart_by_mouse_keyboard_and_table(page, url, shot)
        chart_by_touch(browser, url, errors)
        service = BacktestService(generated_run())
        service.install(page)
        a_change_and_a_run(page, url, service, shot)
        a_remedy_and_a_failure(page, url, service, shot)
        the_cost_of_trading(page, url, service, shot)
        every_place(page, url, service, shot)
        browser.close()
    assert not errors, errors
print("backtest shared browser smoke: ok")
