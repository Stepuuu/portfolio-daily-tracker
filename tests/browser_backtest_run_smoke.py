"""测策略 in a real browser: the start page, a run, its result with every detail, and a second run beside the first.

The routes of schema 3 are answered in the browser (browser_backtest_run_service), so nothing is fetched and every figure is known.
* The start page: the largest holding is there with its chart and the method's line, another stock is one click, a number moves the line,
  a stock without prices is downloaded in place, a link fills the bar once, Ctrl+Enter runs.
* The result: every tab; a month, a fall, a trade, an unfilled order, a dividend and a line of the log are found on the chart, and the way back;
  the table sorts and is filtered by the histogram and by the keyboard; the reading; the export; the code at the line of the log.
* A changed number: the run before as a thin line with what changed, until it is closed.
* A record whose checks were cut short gets them made up; one that could not be kept says so; the chart begins with all days.
* An address opens with the run's own method in the bar; the tabs are on the first screen, and an address with a tab opens at it.
* Another stock: what is typed takes the place of the code that is there, in the bar and in the sheet of a phone; a second click puts the caret.
* The pane of an indicator has a line at each number the method acts on; many trades on a few pixels are thin lines, and triangles again when zoomed in.
* Three widths, two themes, both languages: nothing wider than the screen, no error.
Set TRACKER_SCREENSHOT_DIR to keep pictures.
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

from browser_backtest3_service import generated_run
from browser_backtest_run_service import RunPageService, busy_run, run_of, with_rsi
from runner_date import create_demo_argv

ROOT = Path(__file__).resolve().parents[1]
WIDTHS = {1440: 900, 1100: 800, 390: 844}
VIEWS = ["overview", "trades", "costs", "robust", "data", "code", "log"]
SIDEWAYS = """(() => [document.documentElement, document.getElementById('main')].filter(Boolean)
  .map((area) => area.scrollWidth - area.clientWidth).reduce((most, more) => Math.max(most, more), 0))()"""
# Text cut off without the mark that says so (an ellipsis or an own scroll area).
CUT = """(() => [...document.querySelectorAll('#main p, #main td, #main th, #main dd, #main dt, #main h2, #main button, #main span')].filter((node) => {
  const look = getComputedStyle(node);
  return node.clientWidth > 1 && node.scrollWidth > node.clientWidth + 1 && look.overflowX === 'hidden' && look.textOverflow !== 'ellipsis' && !node.closest('.sr-only, [aria-hidden]');
}).map((node) => node.textContent.trim().slice(0, 40)))()"""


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


def chart_in_view(page):
    """The price of the chart can be seen: its top is under the bar and above the middle of the window."""
    box = page.locator("[data-linked-chart=ready]").bounding_box()
    return 90 <= box["y"] <= page.viewport_size["height"] * .6


def the_start_page(page, url, service, shot):
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto(url + "/backtest")
    chart = page.locator("[data-linked-chart=ready]")
    expect(chart).to_be_visible(timeout=60000)
    # The largest holding, the usual method, a capital that buys a lot and that nobody typed: one click runs.
    expect(page.get_by_role("heading", name=re.compile("贵州茅台 600519"))).to_be_visible()
    expect(page.locator("[data-chip=capital]")).to_have_text("自动 ¥500,000")
    expect(page.get_by_role("radio", name=re.compile("^均线趋势"))).to_be_checked()
    expect(page.get_by_text("近3年价格（含分红）")).to_be_visible()
    expect(page.locator("#main").get_by_text("SMA 20")).to_be_visible()
    assert not service.bodies, "nothing runs by itself"
    shot("start")
    # A number moves the line of the chart.
    page.locator("[data-chip='param:period']").click()
    page.get_by_role("spinbutton", name="均线天数").or_(page.get_by_role("textbox", name="均线天数")).fill("60")
    page.keyboard.press("Escape")
    expect(page.locator("#main").get_by_text("SMA 60")).to_be_visible()
    # Another stock with one click: it has no prices yet, and gets them without a run.
    holdings = page.get_by_role("group", name="持仓")
    holdings.get_by_role("button", name="腾讯控股").click()
    expect(page.get_by_text("还没有腾讯控股的行情。")).to_be_visible()
    shot("start-without-prices")
    page.get_by_role("button", name="只下载行情").click()
    expect(chart).to_be_visible(timeout=15000)
    expect(page.get_by_role("heading", name=re.compile("腾讯控股 00700"))).to_be_visible()
    assert [entry[1] for entry in service.asked if entry[0] == "POST" and "/runs" == entry[1]] == []
    # The kept runs lead to their results.
    recent = page.get_by_role("region", name="最近的回测").or_(page.locator("section[aria-label=最近的回测]"))
    expect(recent.get_by_role("row")).to_have_count(7)
    recent.get_by_role("link", name="腾讯控股 · 均线趋势").click()
    page.wait_for_url("**/backtest/runs/kept2")


def a_link_into_the_bar(page, url, service):
    """A link fills the bar once: what is typed afterwards is not taken back by going away and coming back."""
    page.goto(url + "/backtest?ticker=SHA:600519&preset=breakout&high_days=55&from=holding&capital=800000")
    expect(page.locator("[data-chip=capital]")).to_have_text("¥800,000", timeout=60000)
    expect(page.locator("[data-chip='param:high_days']")).to_contain_text("55")
    expect(page.get_by_text("来自持仓")).to_be_visible()
    page.wait_for_url("**/backtest")
    page.locator("[data-chip='param:high_days']").click()
    page.get_by_role("spinbutton", name="创几日新高买入").or_(page.get_by_role("textbox", name="创几日新高买入")).fill("40")
    page.keyboard.press("Escape")
    page.goto(url + "/backtest/runs")
    page.go_back()
    expect(page.locator("[data-chip='param:high_days']")).to_contain_text("40")
    # Addresses of the page before this one lead to where their part went.
    page.goto(url + "/backtest?tab=data&ticker=HKG:00700")
    page.wait_for_url("**/backtest/data*")
    page.goto(url + "/backtest?run=first")
    page.wait_for_url("**/backtest/runs/first")
    # A method that is gone is said, and nothing takes its place.
    page.goto(url + "/backtest?ticker=SHA:600519&strategy=my_old")
    expect(page.get_by_text("链接里的方法 my_old 现在没有了，请另选一个。").first).to_be_visible(timeout=60000)
    page.get_by_role("radio", name=re.compile("^双均线")).check(force=True)
    expect(page.get_by_text("链接里的方法 my_old 现在没有了，请另选一个。")).to_have_count(0)
    count = len(service.bodies)
    page.keyboard.press("Control+Enter")
    page.wait_for_url(re.compile(r"/backtest/runs/new\d+$"))
    assert service.bodies[count]["preset"] == "sma_cross" and "replaces" not in service.bodies[count], service.bodies[count]


def every_detail(page, url, service, shot):
    page.goto(url + "/backtest/runs/first")
    chart = page.locator("[data-linked-chart=ready]")
    expect(chart).to_be_visible(timeout=60000)
    panel = page.get_by_role("tabpanel")
    tabs = page.get_by_role("tablist", name="结果的细节")
    main = page.locator("#main")
    # A month: found on the chart, and the way back to it.
    month = panel.get_by_role("button", name="+11.1%")
    month.scroll_into_view_if_needed()
    main.evaluate("(node) => node.scrollBy(0, 250)")
    was = main.evaluate("(node) => node.scrollTop")
    month.click()
    expect(chart.locator("..").get_by_text("2025 年 12月 · 策略 +11.12%").or_(page.get_by_text(re.compile("^2025 年 12月 · 策略")))).to_be_visible()
    eventually(lambda: chart_in_view(page), "the chart comes into view", page)
    shot("result-a-month")
    page.get_by_role("button", name="回到下面").click()
    eventually(lambda: abs(main.evaluate("(node) => node.scrollTop") - was) < 3, "back where it was", page)
    # The heat table by keyboard: one stop, arrows go from month to month.
    month.focus()
    page.keyboard.press("ArrowLeft")
    expect(panel.locator("[data-month='2025-11']")).to_be_focused()
    page.keyboard.press("ArrowUp")
    expect(panel.locator("[data-month='2026-11']")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.get_by_text(re.compile("^2026 年 11月 · 策略"))).to_be_visible()
    page.keyboard.press("Escape")
    # The deepest fall, by its row.
    panel.get_by_role("button", name=re.compile("^在图上看 2024-03-15 开始的这次回撤")).click()
    expect(page.get_by_text(re.compile("^回撤 -18.92% · 2024-03-15 起跌，2025-11-20 最低"))).to_be_visible()
    # A model reads the figures when it is asked to, and the reading is still there after another tab.
    panel.get_by_role("button", name="生成 AI 解读").click()
    expect(panel.get_by_text("正在写，大约半分钟。可以先看别的。")).to_be_visible()
    expect(panel.get_by_text("策略比一直持有多赚一些，但全靠一笔大赚。")).to_be_visible(timeout=20000)
    shot("result-reading")

    tabs.get_by_role("tab", name=re.compile("^交易")).click()
    page.wait_for_url("**?view=trades")
    rows = panel.locator("tr[data-trade]")
    expect(rows).to_have_count(12)
    assert rows.evaluate_all("(list) => list.map((row) => row.dataset.trade)") == [str(no) for no in range(12, 0, -1)], "the newest first"
    panel.get_by_role("button", name="收益", exact=True).click()
    assert rows.first.get_attribute("data-trade") == "9", "the best first"
    expect(panel.get_by_role("columnheader", name="收益")).to_have_attribute("aria-sort", "descending")
    panel.get_by_role("button", name="-5% 到 0%：4 笔").or_(panel.locator("button[title='-5% 到 0%：4 笔']")).click()
    expect(rows).to_have_count(4)
    panel.get_by_role("button", name="只看 -5% 到 0%").click()
    expect(rows).to_have_count(12)
    panel.get_by_role("radio", name="亏的").click()
    expect(rows).to_have_count(6)
    panel.get_by_role("radio", name="全部", exact=True).click()
    # A trade: marked in the table and on the chart, the next one is one click, and back again.
    panel.locator("tr[data-trade='8']").click()
    eventually(lambda: chart_in_view(page), "the chart comes into view", page)
    expect(panel.locator("tr[data-trade='8']")).to_have_attribute("aria-selected", "true")
    expect(page.get_by_text("第 8 笔，共 12 笔")).to_be_visible()
    page.get_by_role("button", name="下一笔").click()
    expect(page.get_by_text(re.compile("^第 9 笔 · "))).to_be_visible()
    shot("result-a-trade")
    page.get_by_role("button", name="回到下面").click()
    expect(panel.locator("tr[data-trade='9']")).to_have_attribute("aria-selected", "true")
    page.keyboard.press("Escape")
    expect(panel.locator("tr[aria-selected=true]")).to_have_count(0)
    panel.get_by_text("停牌").click()
    expect(page.get_by_text(re.compile("^2024-11-27 · 买入 · 停牌"))).to_be_visible()

    tabs.get_by_role("tab", name="成本").click()
    expect(panel.get_by_text("每边滑点到 0.31% 时，就和一直持有打平。")).to_be_visible()
    tabs.get_by_role("tab", name="是不是碰巧").click()
    expect(panel.get_by_text(re.compile("71% 的次数不如这个策略"))).to_be_visible()
    tabs.get_by_role("tab", name="假设与数据").click()
    panel.get_by_role("button", name="2025-06-24").click()
    expect(page.get_by_text(re.compile("^2025-06-24 · 每股分红"))).to_be_visible()
    # The files the service makes.
    page.get_by_role("button", name="导出这次结果").click()
    links = page.get_by_role("dialog").get_by_role("link")
    assert links.evaluate_all("(list) => list.map((link) => link.getAttribute('href'))") == [f"/api/backtest/runs/first/export?format={kind}" for kind in ("csv", "json")]
    page.keyboard.press("Escape")

    tabs.get_by_role("tab", name="日志").click()
    lines = panel.get_by_role("listitem")
    expect(lines).to_have_count(26)
    panel.get_by_label("在日志里找").fill("2024-05 卖出")
    expect(lines).to_have_count(1)
    panel.get_by_label("在日志里找").fill("没有的字")
    expect(panel.get_by_text("没有这样的日志。")).to_be_visible()
    panel.get_by_label("在日志里找").fill("")
    panel.get_by_label("只看提醒").check(force=True)
    expect(lines).to_have_count(1)
    # Straight to a tab by its address, as a link from elsewhere does.
    page.goto(url + "/backtest/runs/first?view=robust")
    expect(tabs.get_by_role("tab", name="是不是碰巧")).to_have_attribute("aria-selected", "true", timeout=60000)


def own_code(browser, url, run, errors):
    """The code that ran, its lines from the log, a rule as a sentence."""
    for source in ("code", "rule"):
        page = open_page(browser, errors)
        service = RunPageService(run, source=source)
        service.install(page)
        page.goto(url + "/backtest/runs/first?view=log")
        panel = page.get_by_role("tabpanel")
        if source == "code":
            panel.get_by_role("button", name="第 14 行").first.click()
            page.wait_for_url("**view=code&line=14")
            expect(panel.locator("pre > span").nth(13)).to_have_class(re.compile("bg-accent"))
            expect(panel.get_by_role("link", name="去改")).to_have_attribute("href", "/backtest/write?file=custom%3As_c0de77a2")
        else:
            page.get_by_role("tab", name="代码").click()
            expect(panel.get_by_text(re.compile("^收盘价上穿 20 日均线，并且成交量大于"))).to_be_visible()
        page.context.close()


def a_second_run(page, url, service, shot):
    page.goto(url + "/backtest/runs/first")
    expect(page.locator("[data-linked-chart=ready]")).to_be_visible(timeout=60000)
    before = len(service.bodies)
    page.locator("[data-chip='param:fast']").click()
    page.get_by_role("spinbutton", name="快线").or_(page.get_by_role("textbox", name="快线")).fill("20")
    page.keyboard.press("Enter")
    page.wait_for_url(re.compile(r"/backtest/runs/new\d+$"))
    assert service.bodies[before]["replaces"] == "first" and service.bodies[before]["params"] == {"fast": 20}
    said = page.locator("[data-last-run]")
    expect(said).to_contain_text("和上一次比：快线 10 日 → 20 日", timeout=20000)
    expect(said).to_contain_text("收益 +20.38% → +11.31%")
    chip = page.get_by_role("button", name=re.compile("^上一次 "))
    expect(chip).to_contain_text("+20.38%")
    expect(chip).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#main").get_by_text("上一次", exact=True).last).to_be_visible()
    shot("result-second-run")
    # Until it is closed; the chip brings it back.
    said.get_by_role("button", name="不再和上一次比").click()
    expect(said).to_have_count(0)
    expect(chip).to_have_attribute("aria-pressed", "false")
    chip.click()
    expect(said).to_be_visible()


def a_second_run_elsewhere(browser, url, run, errors, capture):
    """On a phone every control is in one dialog; there and in a narrow window the comparison has its own line, with nothing cut off."""
    for width, height, language in ((390, 844, "zh"), (1100, 800, "en")):
        page = open_page(browser, errors, viewport={"width": width, "height": height})
        page.add_init_script(f"localStorage.setItem('pdt.language', '{language}')")
        RunPageService(run).install(page)
        page.goto(url + "/backtest/runs/first?view=trades")
        chart = page.locator("[data-linked-chart=ready]")
        expect(chart).to_be_visible(timeout=60000)
        page.locator("[data-trade='9']").first.click()
        steps = page.get_by_role("button", name="下一笔" if language == "zh" else "Next trade")
        expect(steps).to_be_in_viewport()
        eventually(lambda: chart_in_view(page), "the chart is not in view", page)
        if width < 500:
            page.get_by_role("button", name="改", exact=True).click()
            dialog = page.get_by_role("dialog")
            dialog.get_by_label("快线").fill("20")
            dialog.get_by_role("button", name="运行").click()
        else:
            page.locator("[data-chip='param:fast']").click()
            page.keyboard.press("ControlOrMeta+a")
            page.keyboard.type("20")
            page.keyboard.press("Enter")
        page.wait_for_url(re.compile(r"/backtest/runs/new\d+"))
        said = page.locator("[data-last-run]")
        expect(said).to_contain_text("快线 10 日 → 20 日", timeout=20000)
        assert said.evaluate("(node) => [node, ...node.querySelectorAll('span')].filter((one) => one.scrollWidth > one.clientWidth + 1 && one.clientWidth > 1).length") == 0, width
        assert page.evaluate(SIDEWAYS) == 0 and page.evaluate(CUT) == [], width
        expect(page.locator("#main").get_by_text("贵州茅台", exact=True).first).to_be_visible()
        if capture:
            page.screenshot(path=str(capture / f"result-second-run-{width}.png"))
        page.context.close()


def a_record_that_needs_something(browser, url, run, errors, shot):
    """Checks that were cut short are made up when the reader asks for it, never by opening the record. A result that could not be kept says so and is
    kept with one click."""
    page = open_page(browser, errors)
    service = RunPageService(run)
    service.cut = {"cut"}
    service.install(page)
    page.goto(url + "/backtest/runs/cut")
    finish = page.get_by_role("button", name="把检查做完")
    expect(finish).to_be_visible(timeout=60000)
    page.wait_for_timeout(1500)
    assert service.finished == [], service.finished
    finish.click()
    expect(page.locator("[data-verdict=running]")).to_be_visible(timeout=20000)
    expect(page.locator("[data-verdict=running]")).to_have_count(0, timeout=20000)
    page.wait_for_timeout(500)
    assert service.finished == ["cut"], service.finished
    expect(finish).to_have_count(0)
    # A record that is whole asks for nothing.
    page.goto(url + "/backtest/runs/first")
    expect(page.locator("[data-linked-chart=ready]")).to_be_visible(timeout=60000)
    assert service.finished == ["cut"], service.finished
    # The address of a record that a later run of the same settings replaced leads to that one, and says so.
    page.goto(url + "/backtest/runs/replaced")
    page.wait_for_url("**/backtest/runs/first")
    expect(page.locator("[data-linked-chart=ready]")).to_be_visible(timeout=60000)
    expect(page.get_by_role("region", name="通知")).to_contain_text("这里是新的那一次")
    assert service.bodies == [], service.bodies
    # The service refuses: the page stays as it is and does not ask again and again.
    service.cut, service.refuse_checks = {"late"}, True
    page.goto(url + "/backtest/runs/late")
    expect(page.locator("[data-linked-chart=ready]")).to_be_visible(timeout=60000)
    finish.click()
    page.wait_for_timeout(1500)
    assert service.finished == ["cut", "late"], service.finished
    expect(page.locator("[data-verdict=running]")).to_have_count(0)

    service.unsaved = "磁盘满了，这次结果没有存进记录。"
    page.goto(url + "/backtest/runs/first")
    said = page.get_by_role("alert").filter(has_text="这次结果没有存进记录")
    expect(said).to_contain_text("磁盘满了", timeout=60000)
    if shot:
        page.screenshot(path=str(shot / "result-not-kept.png"))
    said.get_by_role("button", name="再存一次").click()
    expect(said).to_have_count(0)
    assert service.saved == ["first"], service.saved
    page.context.close()


# The run and the methods come in one moment: the answers to both are given to the page together, whichever is there first.
TOGETHER = """(() => {
  const given = Object.getOwnPropertyDescriptor(XMLHttpRequestEventTarget.prototype, 'onloadend')
  const waiting = []
  let done = false
  Object.defineProperty(XMLHttpRequest.prototype, 'onloadend', { configurable: true, get() { return given.get.call(this) }, set(handler) {
    given.set.call(this, handler && ((event) => {
      if (done || !/strategies.library|view=page/.test(this.responseURL)) return handler.call(this, event)
      waiting.push(() => handler.call(this, event))
      if (waiting.length < 2) return undefined
      done = true
      for (const go of waiting) go()
    }))
  } })
})()"""


def the_run_in_its_bar(browser, url, run, errors):
    """An address opens with the run's own method in the bar, also when nothing is remembered and the list of methods comes with the run: once the
    usual method was put in its place, and 运行 would have run another one than the page shows. The tabs are on the first screen, and an
    address with a tab opens at that tab."""
    context = browser.new_context(viewport={"width": 1440, "height": 900}, locale="zh-CN")
    context.add_init_script(TOGETHER)
    page = context.new_page()
    page.set_default_timeout(20000)
    page.on("pageerror", lambda error: errors.append(str(error)))
    RunPageService(run).install(page)
    page.goto(url + "/backtest/runs/first")
    expect(page.locator("[data-linked-chart=ready]")).to_be_visible(timeout=60000)
    page.wait_for_timeout(500)
    expect(page.locator("[data-chip=method]")).to_have_text("双均线")
    tab = page.get_by_role("tab", name=re.compile("成本"))
    box = tab.bounding_box()
    assert box["y"] + box["height"] <= 900, f"the tabs are under the first screen: {box}"
    page.goto(url + "/backtest/runs/first?view=costs")
    expect(page.get_by_role("tab", name=re.compile("成本"), selected=True)).to_be_visible(timeout=60000)
    eventually(lambda: page.get_by_role("tab", name=re.compile("成本")).bounding_box()["y"] < 140, "an address with a tab opens at it", page)
    page.context.close()


def the_first_stretch(browser, url, run, errors):
    """The chart begins with all days, also when the list of stocks comes after the prices and the chart is made anew for another kind of stock."""
    page = open_page(browser, errors)
    service = RunPageService(run)
    service.install(page)
    held = []
    page.route("**/api/backtest/data/catalog", held.append)
    page.goto(url + "/backtest?ticker=SHA:600519")
    chart, whole = page.locator("[data-linked-chart=ready]"), page.get_by_role("radiogroup", name="图上的区间").get_by_role("radio", name="全部")
    expect(chart).to_be_visible(timeout=60000)
    expect(whole).to_be_checked()
    for route in held:
        service.answer(route)
    page.wait_for_timeout(1500)
    expect(chart).to_be_visible()
    expect(whole).to_be_checked()
    page.context.close()


def a_press_that_comes_early(browser, url, run, errors):
    """运行, 开始找 and 开始比 pressed before the methods are there are kept and carried out when they come: no press is lost."""
    for path, button, wanted in (("/backtest?ticker=SHA:600519&preset=sma_cross", "运行", "/runs"),
                                 ("/backtest/search?ticker=SHA:600519&preset=sma_cross", "开始找", "/sweeps"),
                                 ("/backtest/search?mode=methods&ticker=SHA:600519", "开始比", "/runs")):
        page = open_page(browser, errors)
        service = RunPageService(run)
        service.install(page)
        held, sent = [], []
        page.route("**/api/backtest/strategies/library", held.append)

        def start(route):
            sent.append(route.request.url)
            route.fulfill(status=503, json={"detail": "先记下来，不做"})

        page.route(re.compile(r"/api/backtest/(runs|sweeps)$"), lambda route: start(route) if route.request.method == "POST" else route.fallback())
        page.goto(url + path)
        press = page.get_by_role("button", name=button, exact=True).first
        press.click(timeout=60000)
        page.wait_for_timeout(300)
        assert held and not sent, (path, len(held), sent)
        for route in held:
            service.answer(route)
        eventually(lambda: bool(sent), f"{button}: the press before the methods came starts nothing", page)
        assert sent[0].endswith(wanted), (path, sent)
        page.context.close()


def methods_that_cannot_run(browser, url, run, errors):
    """A long reason stays in its own cell; once the reasons of a row were printed over each other."""
    page = open_page(browser, errors)
    RunPageService(run).install(page)
    reason = "演示模式只能回测演示持仓里的股票：SHA:DEMO、NASDAQ:DEMO、HKG:DEMO、NYSE:DEMO 和另外几只写不下的股票"
    page.route(re.compile(r"/api/backtest/runs$"), lambda route: route.fulfill(status=403, json={"detail": reason, "errors": []}) if route.request.method == "POST" else route.fallback())
    page.goto(url + "/backtest/search?mode=methods&tickers=SHA:600519,HKG:00700&with=ma_trend,rsi_rebound,breakout&period=3y")
    page.get_by_role("button", name="开始比", exact=True).first.click(timeout=60000)
    said = page.locator("[data-methods] td").filter(has_text="演示模式只能")
    expect(said).to_have_count(6, timeout=20000)
    for cell in said.all():
        box, text = cell.bounding_box(), cell.locator("[title]").bounding_box()
        assert text["x"] >= box["x"] - 1 and text["x"] + text["width"] <= box["x"] + box["width"] + 1, (box, text)
        expect(cell.locator("[title]")).to_have_attribute("title", reason)
    page.context.close()


def without_trades(browser, url, errors, shot):
    page = open_page(browser, errors)
    RunPageService(run_of("none")).install(page)
    page.goto(url + "/backtest/runs/first")
    expect(page.get_by_text("成交量大于 20 日均量的 1.5 倍")).to_be_visible(timeout=60000)
    page.get_by_role("button", name="改条件").click()
    expect(page.get_by_role("dialog").get_by_label("快线")).to_be_visible()
    if shot:
        page.screenshot(path=str(shot / "result-none.png"))
    page.context.close()


def nobody_yet(browser, url, errors, shot):
    """No holdings, nothing stored, nothing run: the first step is offered."""
    page = open_page(browser, errors)
    service = RunPageService(run_of("none"), holdings=False, records=0)
    service.install(page)
    page.goto(url + "/backtest")
    expect(page.get_by_text("从一只股票开始")).to_be_visible(timeout=60000)
    if shot:
        page.screenshot(path=str(shot / "start-empty.png"))
    page.get_by_role("button", name="贵州茅台").click()
    expect(page.locator("[data-linked-chart=ready]")).to_be_visible(timeout=20000)
    expect(page.locator("[data-chip=capital]")).to_have_text("自动 ¥500,000")
    expect(page.get_by_role("button", name="运行")).to_be_enabled()
    page.context.close()


SELECTED = "(() => { const field = document.activeElement; return [field.value, field.value.slice(field.selectionStart, field.selectionEnd)]; })()"


def another_stock(browser, url, run, errors, shot):
    """The field of the stock begins with its code: typing replaces it, and nothing has to be deleted first."""
    page = open_page(browser, errors)
    RunPageService(run).install(page)
    page.goto(url + "/backtest/runs/first")
    chip = page.locator("[data-chip=ticker]")
    expect(chip).to_have_text(re.compile("贵州茅台.*600519"), timeout=60000)
    field = page.get_by_role("combobox", name="股票", exact=True)
    chip.click()
    expect(field).to_be_focused()
    assert page.evaluate(SELECTED) == ["SHA:600519", "SHA:600519"]
    shot("stock-field-open", page)
    # A second click, on the first letters: the caret is there and what is typed goes in.
    field.click(position={"x": 14, "y": 10})
    assert page.evaluate(SELECTED) == ["SHA:600519", ""]
    page.keyboard.type("X")
    assert "X" in field.input_value() and "600519" in field.input_value()
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    # By the keyboard, and by a click after the field was left with something in it.
    chip.focus()
    page.keyboard.press("Enter")
    expect(field).to_be_focused()
    page.keyboard.type("00700")
    expect(field).to_have_value("00700")
    page.keyboard.press("Enter")
    expect(chip).to_contain_text("00700")
    expect(chip).not_to_contain_text("600519")
    # Without a text the list says what its stocks are: prices that are stored are no holdings.
    row = {"exchange": "SHA", "currency": "CNY", "kind": "stock", "supported": True, "reason": None, "needs_confirmation": False, "in_holdings": False, "in_watchlist": False}
    known = [{**row, "ticker": "SHA:600036", "name": "招商银行", "matched_by": "stored"}, {**row, "ticker": "SHA:601318", "name": "中国平安", "matched_by": "holdings", "in_holdings": True}]
    page.route("**/api/instruments/search*", lambda route: route.fulfill(json={"query": "", "results": known, "source": "", "as_of": None, "index_available": True, "index_reason": None, "omitted": []}))
    chip.click()
    page.keyboard.press("Backspace")
    listed = page.get_by_role("listbox")
    expect(listed.locator("li")).to_have_text([re.compile("^存过行情的股票$"), re.compile("招商银行"), re.compile("^持仓和自选$"), re.compile("中国平安")])
    shot("stock-field-empty", page)
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    # The search of the header: what was left there does not stand before what is typed next.
    search = page.locator("#global-search")
    search.click()
    page.keyboard.type("6005")
    page.keyboard.press("Tab")
    expect(search).not_to_be_focused()
    search.click()
    assert page.evaluate(SELECTED) == ["6005", "6005"]
    page.keyboard.type("茅台")
    expect(search).to_have_value("茅台")
    page.context.close()

    page = open_page(browser, errors, viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    RunPageService(run).install(page)
    page.goto(url + "/backtest/runs/first")
    page.get_by_role("button", name="改", exact=True).click(timeout=60000)
    sheet = page.get_by_role("dialog", name="回测设定")
    field = sheet.get_by_role("combobox", name="股票")
    expect(field).to_have_value("SHA:600519")
    expect(sheet.get_by_text("贵州茅台", exact=True)).to_be_visible()
    shot("stock-field-phone", page)
    sheet.get_by_role("radio", name="近5年").or_(sheet.get_by_role("button", name="近5年")).first.click()
    field.tap()
    assert page.evaluate(SELECTED) == ["SHA:600519", "SHA:600519"]
    page.keyboard.type("00700")
    expect(field).to_have_value("00700")
    page.keyboard.press("Enter")
    expect(field).to_have_value("HKG:00700")
    # The field stays open here: the next code replaces this one as well.
    page.keyboard.type("600036")
    page.keyboard.press("Enter")
    expect(field).to_have_value("SHA:600036")
    sheet.get_by_role("button", name="好了").click()
    expect(page.locator("#main")).to_contain_text("600036")
    page.context.close()


#: Keeps what every canvas writes, and how many triangles and thin lines it fills, since the last reset.
CANVAS = """(() => {
  window.written = []; window.lines = 0;
  const paper = CanvasRenderingContext2D.prototype, [write, rect] = [paper.fillText, paper.fillRect];
  paper.fillText = function (text, ...rest) { window.written.push(String(text)); return write.call(this, text, ...rest); };
  paper.fillRect = function (x, y, width, height) { if (width === 1 && height === 5 && this.globalAlpha < 1) window.lines += 1; return rect.call(this, x, y, width, height); };
})()"""


def numbers_and_marks(browser, url, run, errors, capture):
    many = busy_run()
    for width, height, theme in ((1440, 900, "light"), (1100, 800, "dark"), (390, 844, "light")):
        page = open_page(browser, errors, viewport={"width": width, "height": height}, color_scheme=theme)
        page.add_init_script(f"localStorage.setItem('pdt.theme', '{theme}')")
        page.add_init_script(CANVAS)
        chart = page.locator("[data-linked-chart=ready]")
        # The numbers of the rule stand at the axis of its pane; those of another rule are others.
        for low, high in ((30, 70), (22, 81)):
            page.unroute_all()
            RunPageService(with_rsi(run, low, high)).install(page)
            page.goto(url + "/backtest/runs/first")
            expect(chart).to_be_visible(timeout=60000)
            eventually(lambda: {str(low), str(high)} <= set(page.evaluate("window.written")), f"{low} and {high} at {width}", page)
            assert "50" not in page.evaluate("window.written") or high - low > 45, "a mark between them has no room"
            if capture and low == 30:
                page.wait_for_timeout(400)
                page.screenshot(path=str(capture / f"levels-{width}-{theme}.png"))
        # Ten years of many trades: the ones without room are thin lines, and none is left when a few months are shown.
        page.unroute_all()
        RunPageService(many).install(page)
        page.goto(url + "/backtest/runs/first")
        expect(chart).to_be_visible(timeout=60000)
        eventually(lambda: page.evaluate("window.lines") > 0, f"thin lines at {width}", page)
        page.wait_for_timeout(400)
        if capture:
            page.screenshot(path=str(capture / f"many-{width}-{theme}.png"))
        page.get_by_role("radio", name="3月").or_(page.get_by_role("button", name="3月")).first.click()
        page.wait_for_timeout(500)
        page.evaluate("window.lines = 0")
        page.locator("[data-linked-chart=ready]").hover()
        page.mouse.move(width * .5, height * .6)
        page.wait_for_timeout(300)
        assert page.evaluate("window.lines") == 0, f"all triangles again at {width}"
        if capture:
            page.screenshot(path=str(capture / f"many-near-{width}-{theme}.png"))
        page.context.close()


def open_page(browser, errors, **options):
    page = browser.new_context(**{"viewport": {"width": 1440, "height": 900}, "locale": "zh-CN", **options}).new_page()
    page.set_default_timeout(20000)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda message: errors.append(message.text) if message.type == "error" and "Failed to load resource" not in message.text
            and "API Error" not in message.text else None)
    return page


def every_room(browser, url, run, errors, capture):
    for width, height in WIDTHS.items():
        for theme, language in (("light", "zh"), ("dark", "en")):
            touch = {"has_touch": True, "is_mobile": True} if width < 500 else {}
            page = open_page(browser, errors, viewport={"width": width, "height": height}, color_scheme=theme, **touch)
            page.add_init_script(f"localStorage.setItem('pdt.theme', '{theme}'); localStorage.setItem('pdt.language', '{language}')")
            RunPageService(run).install(page)
            for name, path in [("start", "/backtest"), *((view, f"/backtest/runs/first?view={view}") for view in VIEWS)]:
                page.goto(url + path)
                expect(page.locator("[data-linked-chart=ready]")).to_be_visible(timeout=60000)
                expect(page.get_by_role("heading", level=1)).to_have_count(1)
                page.wait_for_timeout(300)
                assert page.evaluate(SIDEWAYS) == 0, (name, width, language)
                assert page.evaluate(CUT) == [], (name, width, language)
                if capture:
                    page.screenshot(path=str(capture / f"{name}-{width}-{theme}.png"))
            page.context.close()


with ExitStack() as stack:
    out = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="backtest-run-browser-")))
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
    errors, run = [], generated_run()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = open_page(browser, errors)

        def shot(name, page=page):
            if capture:
                page.screenshot(path=str(capture / f"{name}.png"))

        service = RunPageService(run)
        service.install(page)
        the_start_page(page, url, service, shot)
        another_stock(browser, url, run, errors, shot)
        numbers_and_marks(browser, url, run, errors, capture)
        a_link_into_the_bar(page, url, service)
        every_detail(page, url, service, shot)
        a_second_run(page, url, service, shot)
        a_second_run_elsewhere(browser, url, run, errors, capture)
        own_code(browser, url, run, errors)
        a_record_that_needs_something(browser, url, run, errors, capture)
        the_run_in_its_bar(browser, url, run, errors)
        the_first_stretch(browser, url, run, errors)
        a_press_that_comes_early(browser, url, run, errors)
        methods_that_cannot_run(browser, url, run, errors)
        without_trades(browser, url, errors, capture)
        nobody_yet(browser, url, errors, capture)
        every_room(browser, url, run, errors, capture)
        browser.close()
    assert not errors, errors
print("backtest run browser smoke: ok")
