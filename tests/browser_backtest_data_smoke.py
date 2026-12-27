"""看数据 and 找参数 in a real browser, with stored stocks, updates and searches answered by browser_backtest_data_service.

* The list: what needs a look first, one scale for every bar, the keyboard, an update of all with one stock that fails, a code that is not
  stored downloaded and opened, a file read before it is sent, two stocks put beside each other.
* An update that is stopped and goes on, one begun by another window.
* The first visit after an upgrade: the prices of the earlier version are named, downloaded again with one button, deleted when asked.
* Imported prices that do not agree with the download: one of the two is chosen; imported adjusted prices alone are not called nothing.
* One stock: the figures of the page against the bars themselves (day, week, month, the change of a day, the year, a measured stretch), indicators
  remembered, a day in question shown on the chart, a day found by its date, the next stock with an arrow, 用它回测.
* 找参数: ranges while typing, the verdict before any map, the picked setting and its neighbours, a setting shown everywhere and opened as a run,
  several stocks, a search the service has forgotten, stopping one; several methods beside each other.
* Every place at 1440, 1100 and 390 px in both themes: nothing wider than the screen, one heading, no error in the console.
Set TRACKER_SCREENSHOT_DIR to keep screenshots, TRACKER_SCREENSHOT_LOCALE=en for English.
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
from browser_backtest_data_service import DataService, LAST
from runner_date import create_demo_argv

ROOT = Path(__file__).resolve().parents[1]
WIDTHS = {1440: 900, 1100: 800, 390: 844}
SIDEWAYS = """(() => [document.documentElement, document.getElementById('main'), ...document.querySelectorAll('.h-\\\\[100dvh\\\\]')]
  .filter(Boolean).map((area) => area.scrollWidth - area.clientWidth).reduce((most, more) => Math.max(most, more), 0))()"""
SEARCH = "/backtest/search?tickers=SHA:600519&preset=sma_cross&grid.fast=5-30/5&grid.slow=30-120/15&period=5y&train=70&metric=sharpe_ratio"
PLACES = {
    "data": "/backtest/data", "stock": "/backtest/data?ticker=SHA:601398", "events": "/backtest/data?ticker=SHA:600519&view=events",
    "second": "/backtest/data?ticker=HKG:00700&view=second", "days": "/backtest/data?ticker=SHA:600519&view=days", "unstored": "/backtest/data?ticker=SHA:601318",
    "beside": "/backtest/data?tickers=SHA:600519,HKG:00700,NASDAQ:NVDA", "search": SEARCH, "methods": "/backtest/search?mode=methods&tickers=SHA:600519&with=sma_cross",
}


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
            time.sleep(0.2)
    raise RuntimeError(f"{url}: not ready")


def percent(value):
    """As the pages write a change: +1.23%."""
    return f"{100 * value:+,.2f}%"


def money(value, digits=2):
    return f"{value:,.{digits}f}"


def chart(page):
    found = page.locator("[data-time-chart=ready]")
    expect(found).to_be_visible(timeout=60000)
    page.wait_for_timeout(250)
    return found


def readout(page):
    return page.locator("[data-chart-day]").inner_text()


def the_list(page, url, service, shot):
    page.goto(url + "/backtest/data")
    rows = page.locator("[data-stock]")
    expect(rows.first).to_be_visible(timeout=60000)
    codes = [row.get_attribute("data-stock") for row in rows.all()]
    assert codes[:2] == ["SHA:601398", "HKG:00700"], ("what needs a look comes first", codes)
    assert codes[-1] == "IDX:000300", "an index is there to compare with, after every stock"
    # On one scale the shorter history starts further to the right and all that are up to date end together.
    bars = {code: page.get_by_role("row").filter(has=page.locator(f"[data-stock='{code}']")).get_by_role("img").locator("span").first.bounding_box() for code in codes}
    assert bars["SHE:300750"]["x"] > bars["SHA:600519"]["x"] + 20
    assert abs(sum(bars["SHE:300750"][key] for key in ("x", "width")) - sum(bars["SHA:600519"][key] for key in ("x", "width"))) < 1.5
    gap = service.stocks["SHA:601398"].gaps[0]
    expect(page.get_by_title(f"缺 {gap['from']} 至 {gap['to']}，{gap['days']} 个交易日")).to_be_visible()
    shot("list")
    page.get_by_role("radio", name=re.compile("^有疑问")).click()
    expect(rows).to_have_count(2)
    page.get_by_role("radio", name=re.compile("^全部")).click()
    # ↓, Space and Enter do what the mouse does.
    rows.nth(0).focus()
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Space")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Space")
    expect(page.get_by_text("选中 2 只")).to_be_visible()
    page.get_by_role("button", name="放在一起看").click()
    page.wait_for_url("**/backtest/data?tickers=*")


def beside(page, service, shot):
    chart(page)
    first, second = service.stocks["HKG:00700"], service.stocks["SHA:600519"]
    answer = service.compare([first.ticker, second.ticker], f"{int(LAST[:4]) - 5}{LAST[4:]}")
    table = page.locator("[data-beside]")
    for line in answer["lines"]:
        expect(table.get_by_role("row").filter(has_text=line["name"])).to_contain_text(percent(line["total_return"]))
    expect(page.locator("[data-correlation]")).to_contain_text(f"{answer['correlation'][0][1]:.2f}")
    expect(page.get_by_text("几只的币种不同，没有换算汇率。")).to_be_visible()
    shot("beside")
    page.get_by_role("button", name="去掉腾讯控股").click()
    page.wait_for_url("**/backtest/data?ticker=SHA*600519")


def updates(page, url, service, shot):
    page.goto(url + "/backtest/data")
    service.failing = {"NASDAQ:NVDA"}
    page.get_by_role("button", name="全部更新").click()
    strip = page.locator("[data-update]")
    expect(strip).to_contain_text("正在更新")
    shot("updating")
    # Leaving the page does not lose the job.
    page.goto(url + "/backtest/search")
    page.goto(url + "/backtest/data")
    expect(strip).to_contain_text("没有成功：英伟达", timeout=20000)
    expect(strip).to_contain_text("更新了 8 只，一共新存了 33 天。")
    assert service.updates == [{"tickers": "all"}]
    service.failing = set()
    strip.get_by_role("button", name="再试一次").click()
    expect(strip).to_contain_text("英伟达已经是最新的")
    assert service.updates[-1] == {"tickers": ["NASDAQ:NVDA"]}
    strip.get_by_role("button", name="收起").click()
    expect(strip).to_have_count(0)


def a_stopped_update(page, url, service, shot):
    """Stopped: what is being read is finished, the rest is named and can go on. An update begun elsewhere is found. Old prices are deleted when asked."""
    service.slow = 3
    page.goto(url + "/backtest/data")
    page.get_by_role("button", name="全部更新").click()
    strip = page.locator("[data-update]")
    strip.get_by_role("button", name="停止").click()
    expect(strip).to_contain_text("正在停下")
    shot("stopping")
    expect(strip).to_contain_text(re.compile(r"停下了，还有 \d+ 只没有更新"), timeout=20000)
    shot("stopped")
    left = len(service.stocks) - service.jobs[service.latest]["until"]
    expect(strip).to_contain_text(f"还有 {left} 只没有更新")
    service.slow = 1
    with page.expect_response(lambda answer: answer.request.method == "POST" and "update" in answer.url):
        strip.get_by_role("button", name="接着更新").click()
    assert len(service.updates[-1]["tickers"]) == left, service.updates[-1]
    expect(strip).to_contain_text("更新了", timeout=20000)
    strip.get_by_role("button", name="收起").click()
    expect(strip).to_have_count(0)
    page.reload()
    expect(page.locator("[data-stock]").first).to_be_visible()
    page.wait_for_timeout(400)
    expect(strip).to_have_count(0)                          # a report that was read does not come back
    # Begun by another window, or by this one before it was closed.
    service.slow = 4
    service.begin({"tickers": "all"})
    page.reload()
    expect(strip).to_contain_text("正在更新")
    service.slow = 1
    expect(strip).to_contain_text("更新了", timeout=20000)
    strip.get_by_role("button", name="收起").click()


def after_an_older_version(page, url, service, shot):
    """The first visit after an upgrade: every stock is there under another meaning only. The page says so instead of showing an empty list, one button
    downloads them again, and the old rows go only when asked."""
    everything, service.stocks = service.stocks, {}
    service.old = [{"ticker": ticker, "name": name, "first": "2023-01-03", "last": "2024-12-31", "rows": 484} for ticker, name in (("SHA:601318", "中国平安"), ("SHA:600036", "招商银行"))]
    page.goto(url + "/backtest/data")
    note = page.locator("[data-old]")
    expect(note).to_contain_text("2 只股票的行情是旧版本存的，新的回测不用它，要重新下载。")
    expect(note).to_contain_text("中国平安、招商银行")
    expect(page.get_by_role("button", name="全部更新")).to_be_enabled()
    expect(page.get_by_text("还没有存过行情")).to_have_count(0)
    shot("old")
    note.get_by_role("button", name="重新下载").click()
    strip = page.locator("[data-update]")
    expect(strip).to_contain_text("更新了", timeout=20000)
    assert service.updates[-1] == {"tickers": "old"}, service.updates[-1]
    expect(page.locator("[data-stock='SHA:601318']")).to_be_visible()
    # Only the old rows are left: nothing to do any more, but they can go.
    expect(note).to_contain_text("现在的程序不用它")
    expect(note.get_by_role("button", name="重新下载")).to_have_count(0)
    strip.get_by_role("button", name="收起").click()
    note.get_by_role("button", name="删除旧行情").click()
    expect(page.get_by_role("dialog")).to_contain_text("这 968 根日线是旧版本留下的")
    shot("old-delete")
    page.get_by_role("dialog").get_by_role("button", name="删掉", exact=True).click()
    expect(note).to_have_count(0)
    assert service.old == [] and service.deleted == []
    service.stocks, service.latest = everything, None


def prices_of_ones_own(page, url, service, shot):
    """Imported prices that do not agree with the download: he chooses, on the page of the stock, and the list says which stock waits for him.
    Imported adjusted prices alone: said, instead of 'nothing is stored'."""
    service.own = {"SHA:600519": "ask"}
    page.goto(url + "/backtest/data")
    row = page.get_by_role("row").filter(has=page.locator("[data-stock='SHA:600519']"))
    expect(row).to_contain_text("要你选一份")
    page.goto(url + "/backtest/data?ticker=SHA:600519")
    ask = page.locator("[data-imported-choice]")
    expect(ask).to_contain_text("其中 12 天的收盘价和下载的不一样", timeout=20000)
    chart(page)
    shot("own-prices")
    ask.get_by_role("button", name="用导入的").click()
    expect(ask).to_have_count(0)
    assert service.chosen == [{"ticker": "SHA:600519", "keep": "import"}], service.chosen
    # Later he wants the download after all: asked first, because his rows go.
    page.get_by_role("button", name="更多操作").click()
    page.get_by_role("button", name="导入的换成下载的").click()
    dialog = page.get_by_role("dialog").filter(has_text="把贵州茅台换成下载的行情？")
    expect(dialog).to_contain_text("要再导入一次")
    dialog.get_by_role("button", name="换成下载的").click()
    expect(page.locator("[data-update]")).to_contain_text("贵州茅台", timeout=20000)
    assert service.chosen[-1] == {"ticker": "SHA:600519", "keep": "download"}
    page.locator("[data-update]").get_by_role("button", name="收起").click()
    page.get_by_role("button", name="更多操作").click()
    expect(page.get_by_role("button", name="导入的换成下载的")).to_have_count(0)
    # The whole series anew, for prices that were corrected at the source.
    page.get_by_role("button", name="从头再下载一遍").click()
    expect(page.locator("[data-update]")).to_contain_text("贵州茅台", timeout=20000)
    assert service.updates[-1] == {"tickers": ["SHA:600519"], "again": True}, service.updates[-1]
    page.locator("[data-update]").get_by_role("button", name="收起").click()
    # Adjusted prices that were called traded ones: there is nothing to choose, only the download is offered.
    service.own = {"SHA:600519": "false"}
    page.goto(url + "/backtest/data?ticker=SHA:600519")
    expect(ask).to_contain_text("不能当真实价格用", timeout=20000)
    expect(ask.get_by_role("button")).to_have_text(["换成下载的"])
    service.own = {"SHA:601318": "adjusted"}
    page.goto(url + "/backtest/data?ticker=SHA:601318")
    expect(page.get_by_text("只有你导入的前复权价格")).to_be_visible(timeout=20000)
    expect(page.get_by_text("还没有存过")).to_have_count(0)
    shot("adjusted-only")
    service.own = {}
    page.goto(url + "/backtest/data")


def what_nobody_knows(page, url, service, shot):
    """Dividends nobody asked for are not called none, a jump that looks like a split is the owner's to call real, and what a check has to say about
    single days begins with what was not counted and is all there."""
    service.unasked, service.jumps = {"HKG:09988"}, {"SHE:300750": {"2025-04-07": -0.3334}}
    page.goto(url + "/backtest/data")
    row = page.get_by_role("row").filter(has=page.locator("[data-stock='HKG:09988']"))
    expect(row).to_contain_text("还没有问过分红")
    note = page.locator("[data-unasked]")
    expect(note).to_contain_text("1 只股票还没有问过分红")
    shot("unasked")
    page.goto(url + "/backtest/data?ticker=HKG:09988")
    main = page.locator("#main")
    expect(main).to_contain_text("还没有问过分红，下面的收益不含分红。", timeout=20000)
    expect(main).not_to_contain_text("含分红，没扣费用")
    shot("unasked-stock")
    page.goto(url + "/backtest?ticker=HKG:09988")
    expect(main).to_contain_text("近3年价格（不含分红）", timeout=20000)
    expect(main).not_to_contain_text("价格（含分红）")

    page.goto(url + "/backtest/data")
    note.get_by_role("button", name="现在去问").click()
    expect(page.locator("[data-update]")).to_contain_text("阿里巴巴-W 新存了", timeout=20000)
    assert service.updates[-1] == {"tickers": "unasked"}, service.updates[-1]
    expect(note).to_have_count(0)
    page.locator("[data-update]").get_by_role("button", name="收起").click()

    page.goto(url + "/backtest/data?ticker=SHE:300750")
    jump = page.locator("[data-real-moves]")
    expect(jump).to_contain_text("2025-04-07", timeout=20000)
    expect(jump).to_contain_text("-33.34%")
    shot("jump")
    jump.get_by_role("button", name="这是真实的涨跌").click()
    expect(jump).to_contain_text("你确认过这是真实的涨跌")
    assert service.real == {("SHE:300750", "2025-04-07")}
    jump.get_by_role("button", name="收回").click()
    expect(jump.get_by_role("button", name="这是真实的涨跌")).to_be_visible()
    assert service.real == set()
    service.jumps = {}

    page.goto(url + "/backtest/data?ticker=HKG:00700")
    remarks = page.locator("[data-check=events] [data-remarks]")
    expect(remarks.locator("li")).to_have_count(3, timeout=20000)
    expect(remarks.locator("li").first).to_contain_text("没有计入")
    remarks.get_by_role("button", name="全部 6 条").click()
    expect(remarks.locator("li")).to_have_count(6)
    shot("remarks")
    page.goto(url + "/backtest/data")


def import_a_file(page, service, out, shot):
    page.get_by_role("button", name="导入 CSV").click()
    service.files = out
    dialog = page.get_by_role("dialog")
    bad = out / "bad.csv"
    bad.write_text("date,open,close\n2026-12-24,1,1\n")
    dialog.locator("input[type=file]").set_input_files(str(bad))
    expect(dialog.get_by_role("alert")).to_contain_text("CSV 缺少必要列: 最高价（high）、最低价（low）、成交量（volume）")
    expect(dialog.get_by_role("button", name="导入", exact=True)).to_have_attribute("aria-disabled", "true")
    # What Chinese software writes: its own names, its encoding, lots, the newest day first. Read as the import reads it.
    chinese = out / "600519.csv"
    chinese.write_bytes("日期,开盘,最高,最低,收盘,成交量(手),涨跌幅\n2026/12/24,11,12,10,12,300,1%\n2026/12/23,10,12,10,11,200,1%\n2026/12/22,10,11,9,10,100,1%\n".encode("gbk"))
    dialog.locator("input[type=file]").set_input_files(str(chinese))
    expect(dialog.get_by_text("3 天，2026-12-22 至 2026-12-24")).to_be_visible()
    expect(dialog.get_by_role("alert")).to_have_count(0)
    expect(dialog).to_contain_text("“成交量(手)”是按手写的，已经换成股。")
    expect(dialog).to_contain_text("没有用到的列：涨跌幅。")
    expect(dialog.locator("table")).to_contain_text("30,000")
    expect(dialog.get_by_role("button", name="导入", exact=True)).not_to_have_attribute("aria-disabled", "true")
    shot("import-chinese")
    good = out / "SHA_600519.csv"
    good.write_text("date,open,high,low,close,volume\n2026-12-22,10,11,9,10,100\n2026-12-23,10,12,10,11,200\n2026-12-24,11,12,10,12,300\n")
    dialog.locator("input[type=file]").set_input_files(str(good))
    expect(dialog.get_by_text("3 天，2026-12-22 至 2026-12-24")).to_be_visible()
    expect(dialog.get_by_label("是哪只股票")).to_have_value("600519")
    shot("import")
    dialog.get_by_role("button", name="导入", exact=True).click()
    page.wait_for_url("**/backtest/data?ticker=SHA*600519")
    # The browser keeps the contents of a file to itself; its name and the fields beside it are there.
    sent = service.imported[0]
    assert len(service.imported) == 1 and all(part in sent for part in ('filename="SHA_600519.csv"', "600519", 'name="adjust"\r\n\r\nnone')), sent


def one_stock(page, url, service, shot):
    """What the page works out against the bars themselves."""
    stock = service.stocks["SHA:600519"]
    page.goto(url + "/backtest/data?ticker=SHA:600519")
    drawn = chart(page)
    assert drawn.bounding_box()["y"] < 200, "the chart starts at the top"
    closes, factors, last = stock.bars["close"], stock.factor, len(stock.dates) - 1
    text = readout(page)
    for wanted in (LAST, money(closes[-1]), money(stock.bars["open"][-1]), percent(closes[-1] * factors[-1] / (closes[-2] * factors[-2]) - 1)):
        assert wanted in text, (wanted, text)
    average = sum(value * factor for value, factor in zip(closes[-20:], factors[-20:])) / 20 / factors[-1]
    expect(page.locator("[data-chart-lines]")).to_contain_text(re.compile(rf"SMA 20\s*{re.escape(money(round(average, 4)))}"))
    shot("stock")

    # The chart has the arrows as soon as the page is open.
    page.keyboard.press("ArrowLeft")
    page.keyboard.press("ArrowLeft")
    assert stock.dates[-3] in readout(page), readout(page)
    page.keyboard.press("m")
    page.keyboard.press("Shift+ArrowLeft")
    begin, end = last - 12, last - 2
    expect(page.get_by_text("价格（含分红）").locator("..")).to_contain_text(percent(closes[end] * factors[end] / (closes[begin] * factors[begin]) - 1))
    page.keyboard.press("Escape")

    # A week and a month, from the days.
    def bar(length):
        days = [at for at, day in enumerate(stock.dates) if day[:7] == LAST[:7]] if length == "month" else list(range(last - 3, last + 1))
        scale = [factors[at] / factors[last] for at in days]
        return (stock.bars["open"][days[0]] * scale[0], max(stock.bars["high"][at] * by for at, by in zip(days, scale)), min(stock.bars["low"][at] * by for at, by in zip(days, scale)), closes[last])
    for name, length, day in (("周", "week", "12-24"), ("月", "month", LAST[:7])):
        page.get_by_role("radio", name=name, exact=True).click()
        page.wait_for_timeout(300)
        text = readout(page)
        assert day in text and all(money(value) in text for value in bar(length)), (name, bar(length), text)
    page.get_by_role("radio", name="日", exact=True).click()

    # What holding was like, as the service says, and the checks.
    stats = service.stats(stock)
    expect(page.locator("[data-spans]")).to_contain_text(percent(stats["spans"][0]["total_return"]))
    expect(page.locator("[data-years]")).to_contain_text(percent(stats["yearly"][-1]["total_return"]))
    expect(page.locator("[data-yield]")).to_contain_text(f"{100 * stats['dividend_yield']:.2f}%")

    # Indicators are remembered, also after loading the page again, and are asked for with their numbers.
    page.get_by_role("button", name=re.compile("^指标")).click()
    panel = page.locator("[data-line=macd]")
    panel.get_by_role("checkbox").check()
    page.locator("[data-line=rsi]").get_by_role("textbox").fill("6")
    page.keyboard.press("Escape")
    expect(page.get_by_text("RSI 6")).to_be_visible()
    expect(page.get_by_text("DIF 12/26")).to_be_visible()
    shot("indicators")
    page.reload()
    chart(page)
    expect(page.get_by_text("RSI 6")).to_be_visible()
    assert any("rsi:6" in lines and "macd:12:26:9" in lines for lines in service.asked), service.asked[-4:]
    page.get_by_role("button", name=re.compile("^指标")).click()
    for line in ("macd", "rsi"):
        page.locator(f"[data-line={line}]").get_by_role("checkbox").uncheck()
    page.keyboard.press("Escape")

    # A day in the table shows itself on the chart; a date without trading finds the next one.
    page.get_by_role("tab", name="每天的数字").click()
    page.get_by_label("找哪一天").fill("2024-10-02")
    expect(page.get_by_text("下一个交易日是 2024-10-08")).to_be_visible()
    row = page.locator("[data-day='2024-10-08']")
    at = stock.dates.index("2024-10-08")
    expect(row).to_contain_text(money(closes[at]))
    expect(row).to_contain_text(percent(closes[at] * factors[at] / (closes[at - 1] * factors[at - 1]) - 1))
    row.get_by_role("button").click()
    page.wait_for_timeout(400)
    assert "2024-10-08" in readout(page)
    shot("days")


def drawn_again(page, url):
    """The chart is the same after a look at the weeks: nothing of the drawing before is left on it. Once the dividends of the weeks stayed among
    those of the days, beside other dates."""
    page.goto(url + "/backtest/data?ticker=SHA:600519")
    box = chart(page).bounding_box()

    def picture():
        """What is drawn, without the frame, which tells where the keyboard is."""
        page.get_by_role("radio", name="日", exact=True).hover()
        page.wait_for_timeout(500)
        return page.screenshot(clip={"x": box["x"] + 4, "y": box["y"] + 4, "width": box["width"] - 8, "height": box["height"] - 8})

    days = picture()
    page.get_by_role("radio", name="周", exact=True).click()
    assert picture() != days, "weeks look like days"
    page.get_by_role("radio", name="日", exact=True).click()
    assert picture() == days, "something of the weeks is left on the chart of the days"


def a_day_in_question(page, url, service, shot):
    page.goto(url + "/backtest/data?ticker=SHA:601398")
    chart(page)
    first = service.stocks["SHA:601398"].gaps[0]["from"]
    page.locator("[data-check=sessions] [data-go]").click()
    page.wait_for_timeout(500)
    text = readout(page)
    assert "2019-07-19" in text and "有疑问：交易日是否齐全" in text, ("the first day after the gap", first, text)
    shot("doubt")
    # More is stored than the ten years on the chart: 全部 reads the rest, also in weeks, and the dividends are those of every year.
    apple = service.stocks["NASDAQ:AAPL"]
    page.goto(url + "/backtest/data?ticker=NASDAQ:AAPL")
    chart(page)
    page.get_by_role("radio", name="周", exact=True).click()
    page.get_by_role("radio", name="全部", exact=True).click()
    expect(page.get_by_role("group", name=re.compile(f"{apple.dates[0]} 至 {LAST}"))).to_be_visible()
    expect(page.get_by_role("radio", name="全部", exact=True)).to_be_checked()
    page.get_by_role("radio", name="日", exact=True).click()
    page.get_by_role("tab", name=re.compile("^分红和拆股")).click()
    expect(page.get_by_role("tabpanel")).to_contain_text(apple.events[0]["date"])
    page.goto(url + "/backtest/data?ticker=SHA:601398")
    chart(page)
    # ↓ on the chart is the next stock of the list, with the same chart.
    page.keyboard.press("ArrowDown")
    page.wait_for_url("**/backtest/data?ticker=HKG*00700")
    expect(page.get_by_role("banner").get_by_text("腾讯控股 00700")).to_be_visible()
    chart(page)
    page.get_by_role("tab", name="两处来源").click()
    expect(page.get_by_text(re.compile("天，99.87% 一样"))).to_be_visible()
    page.get_by_role("button", name="用它回测").click()
    page.wait_for_url("**/backtest")
    page.go_back()
    # Deleting is asked about first.
    chart(page)
    page.get_by_role("button", name="更多操作").click()
    page.get_by_role("button", name="删掉存下的行情").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("button", name="取消").click()
    assert service.deleted == []


def a_new_code(page, url, service):
    page.goto(url + "/backtest/data")
    page.get_by_label("看一只股票").fill("601318")
    page.keyboard.press("Enter")
    page.wait_for_url(re.compile("ticker=.*601318"))
    chart(page)
    assert service.updates[-1]["tickers"][0].endswith("601318"), service.updates[-1]


def search(page, url, service, shot):
    page.goto(url + SEARCH)
    expect(page.get_by_text("5 10 15 20 25 30", exact=True)).to_be_visible(timeout=60000)
    expect(page.get_by_text(re.compile("^42 组，"))).to_be_visible()
    fast = page.get_by_label("快线")
    fast.fill("5-60 步长 1")
    expect(page.get_by_role("button", name="开始找")).to_be_disabled()
    expect(page.get_by_role("alert").filter(has_text="最多 60 组")).to_be_visible()
    fast.fill("5, x")
    expect(page.locator("[data-try=fast]").get_by_role("alert")).to_contain_text("看不懂“x”")
    fast.fill("5-30 步长 5")
    page.keyboard.press("Enter")
    expect(page.locator("[data-searching]")).to_contain_text("正在试贵州茅台")
    shot("searching")
    found = page.locator("[data-finding]")
    expect(found).to_be_visible(timeout=20000)
    assert service.sweeps == [{"tickers": ["SHA:600519"], "preset": "sma_cross", "grid": {"fast": [5, 10, 15, 20, 25, 30], "slow": [30, 45, 60, 75, 90, 105, 120]},
                               "period": "5y", "train_ratio": 0.7, "metric": "sharpe_ratio", "cost_model": "size"}], service.sweeps
    result = service.searches["s1"]["result"]["tickers"][0]
    best = result["rows"][0]
    # The sentence stands above every map, and no word of the page calls the setting good.
    maps = page.locator("[data-map]")
    expect(maps).to_have_count(2)
    assert found.bounding_box()["y"] < maps.first.bounding_box()["y"]
    expect(found).to_contain_text(result["verdict"]["text"])
    expect(found).to_contain_text(percent(best["test"]["same_exposure_return"]))
    assert not re.search("最优|可靠|有效|稳赚", page.locator("main").inner_text())
    for part in ("train", "test"):
        picked = page.locator(f"[data-map={part}] [data-picked]")
        expect(picked).to_have_text(f"{best[part]['sharpe_ratio']:.2f}")
        assert page.locator(f"[data-map={part}] [data-beside]").count() in (3, 5, 8, 4, 7)
    expect(page.locator("[data-standing]")).to_be_visible()
    expect(page.locator("[data-ranks]")).to_be_visible()
    expect(page.locator("[data-walk]")).to_contain_text(percent(result["walk_forward"]["total_return"]))
    shot("found")
    # A cell shows its setting in the table and offers its run.
    other = next(row for row in result["rows"] if row["params"] == {"fast": 10, "slow": 60})
    page.locator("[data-map=test]").get_by_role("button", name=re.compile("慢线 60 · 快线 10：")).click()
    chosen = page.locator("[data-chosen]")
    expect(chosen).to_contain_text(f"训练期第 {other['train_rank']}")
    chosen.get_by_role("button", name="打开回测").click()
    page.wait_for_url("**/backtest/runs/new*")
    assert service.bodies[-1] == {"ticker": "SHA:600519", "preset": "sma_cross", "period": "5y", "params": {"fast": 10, "slow": 60}, "warmup": 120, "sweep_id": "s1"}, service.bodies[-1]
    # Back: the figures are still there. The picked setting has its run already, with every check.
    page.go_back()
    expect(found).to_be_visible()
    asked = len(service.bodies)
    found.get_by_role("button", name="打开这组的回测").click()
    page.wait_for_url("**/backtest/runs/whole1*")
    assert len(service.bodies) == asked


def searches_that_end_otherwise(page, url, service, shot):
    page.goto(url + SEARCH + "&sweep=forgotten")
    expect(page.get_by_text("这次的结果已经不在了")).to_be_visible(timeout=20000)
    # An address never starts a search by itself.
    assert len(service.sweeps) == 1
    service.pace = 30
    page.get_by_role("button", name="按上面的设定找一次").click()
    page.get_by_role("button", name="停止").click()
    expect(page.get_by_text("已经停止")).to_be_visible(timeout=10000)
    service.pace, service.finding = 1, "ahead"
    page.goto(url + SEARCH.replace("SHA:600519", "SHA:600519,SHE:300750,SHA:999999").replace("30-120/15", "30-120/30").replace("sharpe_ratio", "total_return"))
    page.get_by_role("button", name="开始找").click()
    stocks = page.locator("[data-stocks]")
    expect(stocks).to_contain_text("有 2 只的把握到了 95%", timeout=20000)
    expect(stocks).to_contain_text("试的股票越多，越容易碰巧有一只看着好。")
    expect(stocks).to_contain_text("没有取到行情")
    shot("stocks")
    stocks.get_by_role("button", name=re.compile("宁德时代")).click()
    expect(page.locator("[data-walk]")).to_be_visible()
    service.finding = None
    # One number: two lines.
    page.goto(url + SEARCH.replace("grid.slow=30-120/15", "grid.slow=default"))
    page.get_by_role("button", name="开始找").click()
    expect(page.locator("[data-lines]")).to_be_visible(timeout=20000)
    shot("lines")


def one_setting_on_many_stocks(page, url, service, shot):
    codes = ["SHA:600519", "SHE:300750", "SHA:510300", "HKG:00700", "NASDAQ:NVDA", "NASDAQ:AAPL", "SHA:601398", "SHA:999999"]
    page.goto(url + SEARCH.replace("SHA:600519", ",".join(codes)))
    expect(page.get_by_role("alert").filter(has_text="一次最多 6 只")).to_be_visible(timeout=20000)
    page.get_by_role("button", name="只用默认的数").click()
    page.get_by_label("快线").fill("20")
    page.get_by_role("button", name="开始测").click()
    table = page.locator("[data-spread]")
    expect(table).to_be_visible(timeout=20000)
    assert {key: service.sweeps[-1].get(key) for key in ("grid", "params", "tickers")} == {"grid": {}, "params": {"fast": 20}, "tickers": codes}, service.sweeps[-1]
    result = service.searches[f"s{len(service.sweeps)}"]["result"]
    expect(page.locator("[data-summary]")).to_have_text(result["summary"])
    first = result["tickers"][0]["whole"]
    row = table.get_by_role("row").filter(has_text="贵州茅台")
    for wanted in (percent(first["total_return"]), percent(first["hold_return"]), f"{100 * (first['total_return'] - first['same_exposure_return']):+,.2f}"):
        expect(row).to_contain_text(wanted)
    expect(table).to_contain_text("没有取到行情")
    shot("spread")
    row.get_by_role("button", name="打开").click()
    page.wait_for_url("**/backtest/runs/new*")
    assert service.bodies[-1]["params"] == {"fast": 20} and service.bodies[-1]["ticker"] == "SHA:600519", service.bodies[-1]


def methods(page, url, service, shot):
    page.goto(url + "/backtest/search?mode=methods&tickers=SHA:600519&with=sma_cross&period=3y")
    before = len(service.bodies)
    page.get_by_role("button", name="开始比").click()
    table = page.locator("[data-methods]")
    core = service.run["result"]["core"]
    expect(table).to_contain_text(percent(core["strategy"]["total_return"]), timeout=20000)
    expect(table).to_contain_text(percent(core["same_exposure"]["total_return"]))
    assert service.bodies[before:] == [{"ticker": "SHA:600519", "preset": "sma_cross", "period": "3y", "warmup": 120, "benchmark": "none", "save": False, "cost_model": "size"}], service.bodies[before:]
    chart(page)
    shot("methods")


def every_place(browser, url, run, errors, capture):
    for theme in ("light", "dark"):
        for width, height in WIDTHS.items():
            context = browser.new_context(viewport={"width": width, "height": height}, locale="zh-CN", color_scheme=theme, has_touch=width < 500, is_mobile=width < 500)
            context.add_init_script(f"localStorage.setItem('pdt.theme', '{theme}')")
            page = context.new_page()
            page.set_default_timeout(20000)
            page.on("pageerror", lambda error: errors.append(str(error)))
            service = DataService(run)
            service.install(page)
            for name, path in PLACES.items():
                page.goto(url + path)
                expect(page.get_by_role("navigation", name="回测的五个地方")).to_be_visible(timeout=60000)
                expect(page.get_by_role("heading", level=1)).to_have_count(1)
                if name in ("search", "methods"):
                    page.get_by_role("button", name="开始找" if name == "search" else "开始比").click()
                    expect(page.locator("[data-finding], [data-methods]")).to_be_visible(timeout=20000)
                    expect(page.get_by_role("button", name="停止")).to_have_count(0, timeout=20000)
                page.wait_for_timeout(700)
                assert page.evaluate(SIDEWAYS) == 0, (name, width, theme)
                if capture:
                    page.screenshot(path=str(capture / f"{name}-{width}-{theme}.png"))
            context.close()


with ExitStack() as stack:
    out = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="backtest-data-browser-")))
    portfolio = out / "portfolio"
    subprocess.run(create_demo_argv("--output", str(portfolio), "--ledger", "--today", LAST), check=True, stdout=subprocess.DEVNULL)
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
        page = browser.new_context(viewport={"width": 1440, "height": 900}, locale="zh-CN", color_scheme="light").new_page()
        page.set_default_timeout(20000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: errors.append(message.text) if message.type == "error" and "Failed to load resource" not in message.text
                and "API Error" not in message.text else None)

        def shot(name):
            if capture:
                page.screenshot(path=str(capture / f"step-{name}.png"))

        service = DataService(run)
        service.install(page)
        the_list(page, url, service, shot)
        beside(page, service, shot)
        updates(page, url, service, shot)
        a_stopped_update(page, url, service, shot)
        after_an_older_version(page, url, service, shot)
        prices_of_ones_own(page, url, service, shot)
        what_nobody_knows(page, url, service, shot)
        import_a_file(page, service, out, shot)
        one_stock(page, url, service, shot)
        drawn_again(page, url)
        a_day_in_question(page, url, service, shot)
        a_new_code(page, url, service)
        search(page, url, service, shot)
        searches_that_end_otherwise(page, url, service, shot)
        one_setting_on_many_stocks(page, url, service, shot)
        methods(page, url, service, shot)
        every_place(browser, url, run, errors, capture)
        browser.close()
    assert not errors, errors
print("backtest data browser smoke: ok")
