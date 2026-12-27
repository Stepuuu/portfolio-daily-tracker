"""写策略 in a real browser: strategies written as rules and as code, saved, tried, broken and repaired.

The strategies are kept and checked by the real ``strategies/library.py``; the runs are made up
(browser_backtest_write_service). What is held here:

* Five strategies of different kinds written through the page, as somebody would who has never done it and as somebody who has, with few clicks.
* Nothing typed is ever lost: a reload, a crash, a refused save, a file saved in another tab, a deletion taken back.
* A problem is written at its line, with its day; a click on a trade, a line of the log or a problem goes to its place.
* With own code switched off rules work in full and code can be read. In the demo nothing is saved and everything can be tried.
* Every state at 1440, 1100 and 390 px in both themes without a sideways scroll, and every example of the help runs in Python.
Set TRACKER_SCREENSHOT_DIR to keep screenshots.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import textwrap
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dashboard"))          # before tests/, which has a folder of the same name as the package

from playwright.sync_api import expect, sync_playwright   # noqa: E402

from backtesting.strategies import indicators, library   # noqa: E402
import browser_backtest_write_service as stand_in   # noqa: E402
from runner_date import create_demo_argv   # noqa: E402

WIDTHS = {1440: 900, 1100: 800, 390: 844}
STOCK = "贵州茅台"
SIDEWAYS = """(() => [document.documentElement, document.getElementById('main'), ...document.querySelectorAll('.h-\\\\[100dvh\\\\]')]
  .filter(Boolean).map((area) => area.scrollWidth - area.clientWidth).reduce((most, more) => Math.max(most, more), 0))()"""
# Texts cut off without a way to read the rest: neither an ellipsis nor an area that scrolls.
CUT = """(() => [...document.querySelectorAll('#main button, #main th, #main td, #main h1, #main h2, #main h3, #main label')].filter((node) => {
  const style = getComputedStyle(node)
  return node.clientWidth > 0 && node.scrollWidth > node.clientWidth + 1 && style.overflowX === 'hidden' && style.textOverflow !== 'ellipsis' && !node.querySelector('.truncate') && !node.closest('.sr-only')
}).map((node) => node.textContent.slice(0, 40)))()"""
OWN = '''from backtesting.write import *


class Trend(Strategy):
    名称 = "站上均线"
    days = Param(20, 5, 120, "天数")

    def init(self):
        self.ma = self.I.sma(self.days)

    def next(self):
        if self.data.close > self.ma:
            self.buy(stop_pct=8)
            self.log("买入")
        elif self.position:
            self.close()
'''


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


class Visit:
    """One browser with a library of its own, and hands that count."""

    def __init__(self, browser, url, runs, folder, errors, shot, *, width=1440, theme="light", allow=True, touch=False):
        stand_in.WriteService.allow(allow)
        self.url, self.errors, self.shot_ = url, errors, shot
        self.service = stand_in.WriteService(runs, folder)
        self.context = browser.new_context(viewport={"width": width, "height": WIDTHS[width]}, locale="zh-CN", color_scheme=theme, has_touch=touch, is_mobile=touch)
        self.context.grant_permissions(["clipboard-read", "clipboard-write"])
        self.context.add_init_script("const said = console.error; console.error = (...parts) => said(parts.map(String).join(' '))")       # with the names of the parts
        self.clicks = self.keys = 0
        self.doing = ""
        self.page = self.tab()

    def tab(self):
        page = self.context.new_page()
        page.set_default_timeout(20000)
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.on("console", lambda message: self.errors.append(f"{self.doing}: {message.text}") if message.type == "error" and "Failed to load resource" not in message.text
                and "API Error" not in message.text else None)
        self.service.install(page)
        return page

    def go(self, path="/backtest/write", page=None):
        page = page or self.page
        page.goto(self.url + path)
        expect(page.get_by_role("navigation", name="回测的五个地方")).to_be_visible(timeout=90000)
        expect(page.get_by_role("heading", level=1)).to_have_count(1)
        return page

    def shot(self, name):
        page = self.page
        assert page.evaluate(SIDEWAYS) == 0, name
        assert page.evaluate(CUT) == [], (name, page.evaluate(CUT))
        self.shot_(page, name)

    # -- hands

    def click(self, where, **how):
        (self.page.locator(where) if isinstance(where, str) else where).click(**how)
        self.clicks += 1

    def type(self, text):
        self.page.keyboard.type(text)
        self.keys += len(text)

    def press(self, *keys):
        for key in keys:
            self.page.keyboard.press(key)
        self.keys += len(keys)

    def pick(self, field, value):
        field.select_option(value)
        self.clicks += 2

    def count(self, what, clicks, keys):
        """No way of writing a strategy may become longer than it was when it was tried out."""
        print(f"  {what}: {self.clicks} clicks, {self.keys} keys")
        assert self.clicks <= clicks and self.keys <= keys, (what, self.clicks, self.keys)
        self.clicks = self.keys = 0

    def eventually(self, check, what, seconds=10):
        deadline = time.monotonic() + seconds
        while not check():
            assert time.monotonic() < deadline, what
            self.page.wait_for_timeout(50)

    # -- places

    def button(self, name, exact=True):
        return self.page.get_by_role("button", name=name, exact=exact)

    def undo_in_the_message(self):
        self.page.get_by_role("region", name="通知").get_by_role("button", name="撤销", exact=True).last.click()

    def tab_of(self, name):
        return self.page.locator(f"#write-tab-{name}")

    @property
    def code(self):
        return self.page.locator(".cm-content").first

    def text(self):
        return self.page.evaluate("document.querySelector('.cm-content').cmTile?.view?.state.doc.toString() ?? document.querySelector('.cm-content').cmView?.view?.state.doc.toString()")

    def pick_stock(self, name=STOCK):
        self.click(self.button(name).first)

    def result(self):
        """The result of the text as it is: finished, and not said to be older."""
        expect(self.page.locator("section[aria-label='试跑结果']")).to_be_visible(timeout=20000)
        expect(self.page.locator("[data-linked-chart=ready]")).to_be_visible(timeout=20000)

    def offered(self, name):
        """First in the list that opens while one types."""
        expect(self.page.locator(".cm-tooltip-autocomplete li").first.locator(".cm-completionLabel")).to_have_text(name)
        self.page.wait_for_timeout(120)                  # Enter does not choose what opened this very moment

    def saved(self):
        try:
            expect(self.page.get_by_role("status").filter(has_text="已保存")).to_be_visible()
        except AssertionError:
            raise AssertionError(f"not saved: {self.page.locator('#write-panel').inner_text()[:300]}\n{self.text()}") from None

    def files(self):
        return {item["name"]: item for item in self.service.library.items()}


# ---- five strategies ---------------------------------------------------------------------------------------------------------

def a_beginner_changes_a_template(visit):
    """均线趋势 with 60 days and a stop: a stock, two numbers, saved."""
    page = visit.go()
    expect(page.locator("[data-template=sma]")).to_have_attribute("aria-current", "true")
    visit.shot("first-visit")
    visit.pick_stock()
    visit.result()
    assert len(visit.service.bodies) == 1 and "rule" in visit.service.bodies[0], "the template is tried as soon as there is a stock"
    assert not visit.service.library.items() and visit.service.bodies[0]["save"] is False, "nothing is saved for looking"
    expect(visit.button("存进记录")).to_be_visible()
    visit.click(page.locator("[data-condition]").first.locator("input"))
    visit.type("60")
    visit.click(visit.button("另外 1 处也改成 60"))
    visit.click("[data-field='rule.stop_pct']")
    visit.type("8")
    visit.press("ControlOrMeta+s")
    visit.saved()
    visit.result()
    expect(page.locator("[data-sentence]")).to_have_text("收盘价大于 60 日均线时买入；收盘价小于 60 日均线时卖出；亏 8% 止损。")
    visit.count("a template with other numbers", 4, 4)
    # What is saved and what ran are said: the run of a saved strategy is among the records by itself, and the line says what was changed.
    assert "strategy" in visit.service.bodies[-1] and "save" not in visit.service.bodies[-1], visit.service.bodies[-1]
    expect(page.locator("[data-kept]")).to_have_text("已存进记录")
    expect(visit.button("存进记录")).to_have_count(0)
    expect(page.locator("[data-changes]")).to_be_visible()
    rule = visit.service.library.read(visit.files()["均线趋势"]["id"])["rule"]
    assert (rule["entry"]["right"]["period"], rule["exits"][0]["right"]["period"], rule["stop_pct"]) == (60, 60, 8)
    expect(page.locator("[data-core=before]")).to_be_visible()
    visit.button("改之前").click()
    expect(page.locator("[data-linked-chart=ready]")).to_be_visible()
    visit.shot("rule-saved")


def a_beginner_writes_a_rule(visit):
    """Fallen a lot while the long trend is up, sold when it has recovered: from an empty rule, by choosing words."""
    page = visit.page
    visit.click(visit.button("新建"))
    visit.click(visit.button(re.compile("^用规则"), exact=False))
    row = page.locator("[data-condition]")
    expect(row).to_have_count(2)
    visit.pick(row.first.locator("select").first, "rsi")
    visit.click(visit.button("加条件").first)
    second = row.nth(1)
    expect(second.locator("[data-side=left] select")).to_be_focused()
    visit.pick(second.get_by_role("combobox", name=re.compile("怎么比")), ">")
    visit.click(second.locator("input"))
    visit.type("200")
    visit.pick(row.last.locator("select").first, "rsi")
    expect(row.last.locator("input").last).to_have_value("70")
    visit.press("ControlOrMeta+s")
    visit.saved()
    visit.result()
    visit.count("a rule of one's own", 10, 4)
    expect(page.locator("[data-sentence]")).to_have_text("14 日 RSI 小于 30，并且收盘价大于 200 日均线时买入；14 日 RSI 大于 70 时卖出。")
    expect(row.first).to_contain_text(re.compile(r"\d+ 天"))
    # A group, an older value and a multiple; all of it taken back again with the keyboard.
    visit.button("加一组条件").first.click()
    expect(row).to_have_count(4)
    visit.button("更多").first.click()
    visit.button("左边：用几天前的值").click()
    expect(page.locator("[data-sentence]")).to_contain_text("1 天前")
    visit.result()
    visit.shot("rule-group")
    page.locator("[data-field='rule.stop_pct']").focus()
    page.keyboard.press("ControlOrMeta+z")
    page.keyboard.press("ControlOrMeta+z")
    expect(row).to_have_count(3)
    visit.saved()
    # Half a number is kept as it is, and says what is missing.
    page.locator("[data-field='rule.max_hold_days']").fill("2.5")
    expect(page.get_by_text("要填整数")).to_be_visible()
    expect(page.locator("[data-sentence]")).to_contain_text("还有 1 处要填")
    page.locator("[data-field='rule.max_hold_days']").fill("")


def a_function(visit):
    """Somebody who knows Python: strong and quiet, held until the average breaks."""
    page = visit.page
    visit.click(visit.button("新建"))
    visit.click(visit.button(re.compile("^用代码"), exact=False))
    expect(page.locator("[data-code-editor=ready]")).to_be_visible()
    visit.click(page.locator(".cm-line", has_text="return"))
    visit.press("End", "Shift+Home")
    visit.type("quiet = vola")
    visit.offered("volatility")
    expect(page.locator(".cm-completionInfo")).to_contain_text("折成一年")
    visit.shot("completion")
    visit.press("Enter", "End")
    visit.type(" < 40\nreturn hold(quiet & (bars.close > highest(bars.high, 20)), bars.close < sma(bars.close, days))")
    visit.press("ControlOrMeta+s")
    visit.saved()
    visit.result()
    visit.count("a function", 3, 125)
    assert "    quiet = volatility(bars.close, 20) < 40\n    return hold(" in visit.text(), visit.text()
    # The return in the list is that of the text that was run: it goes with the first change and comes back with that text.
    row, ran = page.locator("[data-strategy][aria-current=true]"), visit.text()
    expect(row).to_contain_text("%")
    visit.press("ControlOrMeta+End")
    visit.type(" or (")
    expect(row).not_to_contain_text("%")
    for _ in range(8):
        if visit.text() == ran:
            break
        visit.press("ControlOrMeta+z")
    assert visit.text() == ran, visit.text()
    expect(row).to_contain_text("%", timeout=20000)


def a_class(visit):
    """A breakout with a stop that follows the price; the full-width signs of a Chinese keyboard become what Python reads."""
    page = visit.page
    visit.click(visit.button("新建"))
    visit.click(visit.button(re.compile("^用代码"), exact=False))
    expect(page.locator("[data-code-editor=ready]")).to_be_visible()
    visit.click(visit.code)
    visit.press("ControlOrMeta+a")
    visit.type("from backtesting.write import *\n\n\nclass Turtle（Strategy）：\nwidth = Param（3， 1， 10， “几倍波幅”）\n\ndef init（self）：\nself.top = self.I.hig")
    visit.offered("highest")
    visit.press("Enter", "Tab")
    visit.press("End")
    visit.type("\nself.atr = self.I.atr(14)\n")
    visit.press("Shift+Tab")
    visit.type("\ndef next(self):\nif self.data.close > self.top:\nself.buy(")
    visit.type("traili")
    visit.offered("trailing_pct=")
    visit.press("Tab")
    visit.type("10")
    visit.press("End")
    visit.type("\n")
    visit.press("Shift+Tab")
    visit.type("if self.position:\nself.set_stop(self.data.close - self.width * self.atr)")
    visit.press("ControlOrMeta+s")
    visit.saved()
    visit.result()
    text = visit.text()
    print("   ", text.replace("\n", "\n    "))
    for part in ('class Turtle(Strategy):', '    width = Param(3, 1, 10, "几倍波幅")', "        self.top = self.I.highest(20)", "            self.buy(trailing_pct=10)"):
        assert part in text, (part, text)
    visit.count("a class", 3, 330)
    # A number of the code is tried without touching the code, and written into it with one click.
    page.locator("[data-param=width]").click()
    page.get_by_role("dialog").get_by_role("textbox").or_(page.get_by_role("dialog").get_by_role("spinbutton")).fill("5")
    page.keyboard.press("Enter")
    visit.result()
    assert visit.service.bodies[-1]["params"] == {"width": 5} and "strategy" in visit.service.bodies[-1], visit.service.bodies[-1]
    visit.saved()
    page.locator("[data-param=width]").click()
    visit.button("写进代码").click()
    assert "Param(5, 1, 10" in visit.text()
    visit.press("ControlOrMeta+s")
    visit.saved()


def a_template_as_code(visit):
    """Money every month: only code can say it. Opened, one number changed, saved under another name."""
    page = visit.page
    visit.clicks = visit.keys = 0
    visit.click("[data-template=monthly]")
    expect(page.locator("[data-code-editor=ready]")).to_be_visible()
    visit.click(page.locator("[data-param=money]"))
    visit.press("ControlOrMeta+a")
    visit.type("8000")
    visit.press("Enter")
    visit.result()
    visit.count("a template of code", 2, 6)
    assert visit.service.bodies[-1]["params"] == {"money": 8000}, visit.service.bodies[-1]
    page.get_by_role("heading", level=1).get_by_role("button").dblclick()
    page.keyboard.type("每月八千")
    page.keyboard.press("Enter")
    expect(page.get_by_role("heading", level=1)).to_contain_text("每月八千")
    page.keyboard.press("ControlOrMeta+s")
    visit.saved()
    assert '名称 = "每月八千"' in visit.service.library.read(visit.files()["每月八千"]["id"])["code"]


# ---- nothing is lost ---------------------------------------------------------------------------------------------------------

def nothing_is_lost(visit):
    page = visit.page
    visit.service.folder.joinpath("files").mkdir(parents=True, exist_ok=True)
    name = visit.service.library.create("站上均线", {"kind": "code", "code": OWN})["id"]
    visit.go(f"/backtest/write?file={name}&line=12")
    expect(page.locator("[data-code-editor=ready]")).to_be_visible()
    expect(page.locator(".cm-activeLine")).to_contain_text("if self.data.close > self.ma")
    visit.pick_stock()
    visit.result()

    # A reload, and a page that is closed without a word.
    visit.code.click()
    page.keyboard.press("ControlOrMeta+End")
    page.keyboard.type("# 还没写完")
    page.wait_for_timeout(500)
    page.reload()
    expect(visit.code).to_contain_text("# 还没写完")
    expect(page.get_by_role("status").filter(has_text="改动没保存")).to_be_visible()
    assert "还没写完" not in visit.service.library.read(name)["code"]

    # A text with an error is not saved: it says where, and the text stays.
    page.keyboard.press("ControlOrMeta+s")
    visit.saved()
    page.locator(".cm-line", has_text="self.close()").click()
    page.keyboard.press("End")
    page.keyboard.type("\nif self.data.close > 3")
    page.keyboard.press("ControlOrMeta+s")
    expect(page.get_by_role("status").filter(has_text="没有保存")).to_be_visible()
    note = page.locator(".cm-wrong-note")
    expect(note).to_be_visible()
    expect(visit.tab_of("problems")).to_have_attribute("aria-selected", "true")
    visit.shot("refused")
    assert "> 3" not in visit.service.library.read(name)["code"]
    assert "> 3" in visit.service.library.read(name)["draft"]["source"]["code"]
    page.keyboard.press("ControlOrMeta+z")
    expect(note).to_have_count(0)
    while "> 3" in visit.text():
        page.keyboard.press("ControlOrMeta+z")
    page.keyboard.press("ControlOrMeta+s")
    visit.saved()
    visit.eventually(lambda: visit.service.library.read(name)["draft"] is None, "a text that was given up is not offered again")

    # Refused, and the browser closed over it: the next day the page says so, and one click goes back to the saved text.
    page.locator(".cm-line", has_text="self.close()").click()
    page.keyboard.press("End")
    page.keyboard.type("\nif self.data.close > 4")
    page.keyboard.press("ControlOrMeta+s")
    expect(note).to_be_visible()
    page.wait_for_timeout(500)
    page.reload()
    expect(visit.code).to_contain_text("> 4")
    expect(page.locator("#main")).to_contain_text("没有存成")
    visit.shot("left-over")
    visit.button("丢掉，用存好的").click()
    expect(visit.code).not_to_contain_text("> 4")
    visit.saved()
    visit.eventually(lambda: visit.service.library.read(name)["draft"] is None, "the refused text is gone")

    # The same file saved in another tab meanwhile: both texts beside each other, and one is chosen.
    other = visit.go(f"/backtest/write?file={name}", visit.tab())
    expect(other.locator("[data-code-editor=ready]")).to_be_visible()
    other.locator(".cm-line", has_text="stop_pct=8").click()
    other.keyboard.press("End")
    other.keyboard.type("  # 那边")
    other.keyboard.press("ControlOrMeta+s")
    expect(other.get_by_role("status").filter(has_text="已保存")).to_be_visible()
    page.bring_to_front()
    page.locator(".cm-line", has_text="self.close()").click()
    page.keyboard.press("End")
    page.keyboard.type("  # 这边")
    page.keyboard.press("ControlOrMeta+s")
    dialog = page.get_by_role("dialog", name="这个策略在别处也改过了")
    expect(dialog.locator("[data-comparison=code]")).to_be_visible()
    expect(dialog).to_contain_text("# 那边")
    expect(dialog).to_contain_text("# 这边")
    visit.shot("conflict")
    dialog.get_by_role("button", name="用我这里的").click()
    visit.saved()
    kept = visit.service.library.read(name)["code"]
    assert "# 这边" in kept and "# 那边" not in kept
    other.close()

    # The text of the other tab is among the earlier versions, and comes back.
    page.get_by_role("heading", level=1).get_by_role("button").click()
    visit.button("以前的版本").click()
    dialog = page.get_by_role("dialog", name="以前的版本")
    expect(dialog.locator("[data-comparison=code]")).to_be_visible()
    visit.shot("versions")
    dialog.get_by_role("button", name="恢复这一版").click()
    expect(dialog).to_have_count(0)
    expect(visit.code).to_contain_text("# 那边")
    visit.saved()
    visit.undo_in_the_message()
    expect(visit.code).to_contain_text("# 这边")
    visit.saved()

    # Deleted, and taken back before the service was asked.
    page.get_by_role("heading", level=1).get_by_role("button").click()
    visit.button("删除").click()
    expect(page.locator(f"[data-strategy='{name}']")).to_have_count(0)
    visit.undo_in_the_message()
    expect(page.locator(f"[data-strategy='{name}']")).to_have_attribute("aria-current", "true")
    assert f"DELETE /strategies/files/{name}" not in visit.service.calls


def two_tabs_and_a_rule(visit):
    """The same rule changed in two tabs: both sentences beside each other, whatever else the stored file carries."""
    page = visit.page
    name = visit.service.library.create("两处改", {"kind": "rule", "rule": {"version": 2, "name": "两处改", "exits": [], "position_pct": 100, "stop_pct": 5,
                                        "entry": {"rule": "compare", "left": {"indicator": "close"}, "op": ">", "right": {"indicator": "sma", "period": 20}}}})["id"]
    visit.go(f"/backtest/write?file={name}")
    other = visit.go(f"/backtest/write?file={name}", visit.tab())
    for tab, stop in ((other, "6"), (page, "7")):
        tab.bring_to_front()
        tab.locator("[data-field='rule.stop_pct']").fill(stop)
        tab.keyboard.press("ControlOrMeta+s")
        if tab is other:
            expect(other.get_by_role("status").filter(has_text="已保存")).to_be_visible()
    dialog = page.get_by_role("dialog", name="这个策略在别处也改过了")
    expect(dialog.locator("[data-comparison=words]")).to_be_visible()
    expect(dialog).to_contain_text("亏 6% 止损")
    expect(dialog).to_contain_text("亏 7% 止损")
    dialog.get_by_role("button", name="用那边的").click()
    expect(page.locator("[data-sentence]")).to_contain_text("亏 6% 止损")
    other.close()


def words_and_foreign_code(visit):
    """A sentence in the code box is told that it is no code; code of another platform, what to write instead. Neither needs a click to be seen."""
    page = visit.page
    visit.click(visit.button("新建"))
    visit.click(visit.button(re.compile("^用代码"), exact=False))
    expect(page.locator("[data-code-editor=ready]")).to_be_visible()

    def pasted(text):
        page.evaluate("(text) => navigator.clipboard.writeText(text)", text)
        visit.code.click()
        page.keyboard.press("ControlOrMeta+a")
        page.keyboard.press("ControlOrMeta+v")

    panel = page.locator("#write-panel")
    # The run of the text before ends while the new one is read: the hints stay in view all the same.
    visit.service.steps = 6
    visit.pick_stock()
    visit.eventually(lambda: visit.service.bodies and visit.service.bodies[-1].get("code"), "the new text is tried by itself")
    pasted("当收盘价站上20日均线的时候买入\n跌破的时候卖出，止损8%\n")
    expect(panel).to_contain_text("这是一段文字，不是代码")
    expect(page.locator("[data-core=strategy]")).to_be_visible(timeout=20000)
    page.wait_for_timeout(600)
    visit.service.steps = 2
    expect(panel).to_contain_text("这是一段文字，不是代码")
    expect(panel).to_contain_text("用规则")
    visit.shot("prose")
    pasted("def initialize(context):\n    g.security = '600519.XSHG'\n\ndef handle_data(context, data):\n    order_target(g.security, 100)\n")
    expect(panel).to_contain_text("这是聚宽一类平台的写法")
    expect(panel).to_contain_text("order_target")
    visit.shot("joinquant")
    pasted("```python\nfrom backtesting.write import *\n\n\ndef position(bars):\n\treturn bars.close > sma(bars.close, 20)\n```\n")
    visit.eventually(lambda: visit.text() == "from backtesting.write import *\n\n\ndef position(bars):\n    return bars.close > sma(bars.close, 20)\n", "the marks around pasted code are gone")
    expect(panel).not_to_contain_text("聚宽")
    visit.button("复制全部代码").click()
    assert page.evaluate("navigator.clipboard.readText()") == visit.text()


# ---- what a run says ---------------------------------------------------------------------------------------------------------

def failure(text):
    """What the service says about a strategy that fails on a day: the line is where the code has it."""
    line = next(number for number, row in enumerate(text["code"].split("\n"), 1) if "self.close()" in row)
    return {"error": {"status": 422, "message": f"策略在 2024-03-07 运行到第 {line} 行时出错。", "code": "strategy", "fix": None},
            "problem": {"level": "error", "kind": "runtime", "message": "用 None 做不了减法", "hint": "这个指标在最初几天还没有值。", "line": line, "column": 13, "end_column": 25,
                        "bar_date": "2024-03-07", "path": None, "frames": [{"line": line, "name": "next", "text": "self.close()"}]},
            "logs": [{"date": "2024-03-06", "level": "info", "text": "准备卖出", "line": line - 1}]}


def a_run_leads_to_its_places(visit):
    page = visit.page
    visit.tab_of("trades").click()
    rows = page.locator("#write-panel tbody tr")
    rows.nth(1).click()
    expect(rows.nth(1)).to_have_attribute("aria-selected", "true")
    expect(page.get_by_text(re.compile(r"^第 2 笔 · "))).to_be_visible()
    visit.shot("trade")
    visit.tab_of("log").click()
    page.get_by_label("找日志或日期").fill("买入")
    page.locator("#write-panel li").first.get_by_role("button").click()
    expect(visit.code).to_be_focused()
    visit.tab_of("checks").click()
    expect(page.locator("#write-panel [data-check]").first).to_be_visible()

    # It fails on a day: the result before stays, dimmed, and the reason stands at the line.
    good = page.locator("[data-core=strategy] td").first.inner_text()
    visit.service.broken = failure
    visit.code.click()
    page.keyboard.press("ControlOrMeta+End")
    page.keyboard.type("# 再试")
    page.keyboard.press("ControlOrMeta+Enter")
    expect(page.locator("[data-run-stopped]")).to_contain_text("算到 2024-03-07 时", timeout=20000)
    expect(page.locator("[data-before]")).to_be_visible()
    assert page.locator("[data-core=strategy] td").first.inner_text() == good
    expect(page.locator(".cm-wrong-note")).to_contain_text("算到 2024-03-07 时")
    expect(visit.tab_of("problems")).to_have_attribute("aria-selected", "true")
    expect(page.locator("#write-panel")).to_contain_text("准备卖出")
    expect(page.get_by_role("status").filter(has_text="改动没保存")).to_be_visible()
    visit.shot("failed")
    visit.service.broken = None
    page.keyboard.press("ControlOrMeta+Enter")
    visit.result()
    expect(visit.tab_of("checks")).to_have_attribute("aria-selected", "true")
    expect(page.locator(".cm-wrong-note")).to_have_count(0)


def tried_before(visit):
    """A strategy opened again: its newest stored run stands beside the text, with the stock and the numbers of that run. Opening runs nothing, stores
    nothing and deletes nothing; a change of the text does run."""
    store = visit.service.library
    made = store.create("上次试过的", {"kind": "code", "code": "from backtesting.write import *\n\n\ndef position(bars, days=Param(20, 2, 250, '天数')):\n    return bars.close > sma(bars.close, days)\n"}, "")
    visit.service.last = {made["id"]: {"run_id": "kept9", "ticker": "HKG:00700", "total_return": 0.12, "created_at": "2026-12-20T20:00:00+08:00"}}
    visit.service.kept["kept9"] = {"strategy": made["id"], "ticker": "HKG:00700", "period": "3y", "params": {"days": 35}}
    visit.service.stale = True
    before = len(visit.service.bodies)
    visit.service.calls.clear()
    page = visit.go(f"/backtest/write?file={made['id']}")
    visit.result()
    expect(page.locator("#main").get_by_role("button", name=re.compile("腾讯控股")).first).to_be_visible()
    page.wait_for_timeout(2500)                          # longer than a change waits before it is tried
    assert len(visit.service.bodies) == before, visit.service.bodies[before:]
    assert not [call for call in visit.service.calls if call.split()[0] != "GET" and "preflight" not in call and "/check" not in call], visit.service.calls
    expect(page.get_by_text("在哪只股票上试？")).to_have_count(0)
    # The stored bars end some days ago: said beside the result, for the reader to decide.
    expect(page.get_by_text("行情还没有下载")).to_have_count(1)
    # What own code may do is said where it is written, until it was read once.
    told = page.get_by_role("note").filter(has_text=stand_in.RIGHTS)
    told.get_by_role("button", name="知道了").click()
    expect(told).to_have_count(0)
    page.reload()
    visit.result()
    expect(told).to_have_count(0)
    store.delete(made["id"])
    visit.service.last = {}


def the_help(visit):
    """说明 follows the cursor, is searched, and puts its example into the code; what it says runs."""
    page = visit.page
    visit.tab_of("help").click()
    page.locator(".cm-line", has_text="self.buy(stop_pct=8)").click()
    page.keyboard.press("Home")
    for _ in range(6):
        page.keyboard.press("ArrowRight")
    expect(page.get_by_role("option", selected=True)).to_contain_text("self.buy()")
    page.get_by_label("在说明里找").fill("回落")
    expect(page.get_by_role("option", selected=True)).to_contain_text("trailing_pct")
    visit.shot("help")
    page.locator(".cm-line", has_text="self.close()").click()
    page.keyboard.press("End")
    page.get_by_label("在说明里找").fill("拿满")
    visit.button("插入").click()
    visit.eventually(lambda: 'if self.position.days >= 20:\n    ' in textwrap.dedent(visit.text().split("self.close()", 1)[1].split("\n", 1)[1]), "the example stands under the line of the cursor")
    while "days >= 20" in visit.text():
        page.keyboard.press("ControlOrMeta+z")


def examples_run():
    """Every example of the help, loaded and tried by the child process that runs own strategies."""
    script = """import { reference } from './src/components/backtest/write/reference.ts'
let text = ''; for await (const part of process.stdin) text += part
console.log(JSON.stringify(['function', 'class'].flatMap((form) => reference(JSON.parse(text), form))))"""
    made = subprocess.run(["node", "--experimental-strip-types", "--input-type=module", "-e", script], cwd=ROOT / "dashboard/frontend", input=json.dumps(indicators.listed()),
                          check=True, capture_output=True, text=True)
    entries = [entry for entry in json.loads(made.stdout) if not entry["id"].startswith("other:")]
    head = "from backtesting.write import *\n\n\n"

    def whole(entry):
        """The example where 插入 would put it."""
        text, whole_lines = entry["example"].rstrip(), entry.get("lines")
        if entry["form"] == "function":
            if entry["group"] == "forms":
                return head + text
            given = f", {text}" if "=Param(" in text else ""
            body = "" if given else textwrap.indent(text if whole_lines else f"x = {text}", "    ") + "\n"
            return f"{head}def position(bars{given}):\n{body}    return bars.close > sma(bars.close, 20)\n"
        parts = {"param": 'days = Param(20, 5, 120, "days")', "init": "self.ma = self.I.sma(20)", "next": "pass"}
        if entry["group"] == "forms":
            parts["next" if "def next" in text else "init"] = textwrap.dedent(text.split("\n", 1)[1])
        elif "Param(" in text:
            parts["param"] = text
        elif "= self.I." in text:
            parts["init"] += "\n" + text
        else:
            parts["next"] = text if whole_lines or text.startswith(("self.log", "self.plot", "self.buy", "self.sell", "self.close(", "self.set_", "self.position.close")) else f"x = {text}"
        return (f"{head}class A(Strategy):\n    {parts['param']}\n\n    def init(self):\n{textwrap.indent(parts['init'], ' ' * 8)}\n\n"
                f"    def next(self):\n{textwrap.indent(parts['next'], ' ' * 8)}\n")

    def tried(entry):
        answer = library.check({"kind": "code", "code": whole(entry)}, load=True)
        return None if answer["ok"] and not answer["problems"] else (entry["id"], entry["example"], [problem["message"] for problem in answer["problems"]])

    stand_in.WriteService.allow(True)
    with ThreadPoolExecutor(2) as pool:
        wrong = [found for found in pool.map(tried, entries) if found]
    assert len(entries) > 100 and not wrong, wrong
    print(f"  {len(entries)} examples of the help run")


# ---- the switch, the demo, the states ----------------------------------------------------------------------------------------

def switched_off(visit):
    page = visit.go()
    visit.pick_stock()
    visit.result()
    page.get_by_role("radio", name="代码", exact=True).click()
    expect(page.get_by_role("note")).to_contain_text("TRACKER_ALLOW_CUSTOM_STRATEGIES=1")
    expect(visit.code).to_contain_text("class Rule(Strategy)")
    expect(visit.code).to_have_attribute("aria-readonly", "true")
    visit.shot("switched-off")
    visit.button("复制设置").click()
    assert page.evaluate("navigator.clipboard.readText()") == "TRACKER_ALLOW_CUSTOM_STRATEGIES=1"
    page.locator("[data-template=monthly]").click()
    expect(page.get_by_text("这段代码现在不能运行")).to_be_visible()
    page.locator("[data-template=boll]").click()
    page.keyboard.press("ControlOrMeta+s")
    visit.saved()
    visit.result()


def the_demo(visit):
    """Nothing is saved; a rule is tried and changed all the same."""
    os.environ["TRACKER_DEMO_MODE"] = "1"
    try:
        visit.page.route("**/health", lambda route: route.fulfill(json={**route.fetch().json(), "demo": True, "mode": "demo"}))
        page = visit.go("/backtest/write?template=rsi")
        visit.pick_stock()
        visit.result()
        page.locator("[data-field='rule.stop_pct']").fill("5")
        visit.result()
        assert visit.service.bodies[-1]["rule"]["stop_pct"] == 5
    finally:
        os.environ["TRACKER_DEMO_MODE"] = "0"


def every_state(browser, url, runs, out, errors, shot):
    number = 0
    for theme in ("light", "dark"):
        for width in WIDTHS:
            number += 1
            visit = Visit(browser, url, runs, out / f"state{number}", errors, shot, width=width, theme=theme, touch=width == 390)
            page, phone = visit.page, width == 390
            place = visit.doing = f"{width}-{theme}"

            def part(name):
                if phone:
                    page.get_by_role("radio", name=re.compile(name)).click()
                    page.wait_for_timeout(150)

            visit.go("/backtest/write?template=volume")
            part("^结果")
            expect(page.get_by_text("在哪只股票上试？")).to_be_visible()
            visit.shot(f"no-stock-{place}")
            visit.service.missing = {"SHA:600519"}
            visit.pick_stock()
            expect(page.get_by_text(f"还没有{STOCK}的行情。")).to_be_visible()
            visit.shot(f"no-bars-{place}")
            visit.button("运行").click()
            visit.service.missing = set()
            visit.result()
            visit.shot(f"rule-{place}")
            part("^写")
            page.locator("[data-condition]").first.locator("input").fill("")
            expect(page.locator("[data-sentence]")).to_contain_text("还有 1 处要填")
            visit.shot(f"rule-missing-{place}")
            visit.service.empty = True
            page.locator("[data-condition]").first.locator("input").fill("55")
            page.keyboard.press("Enter")
            part("^结果")
            expect(page.get_by_text("一次都没有买入").first).to_be_visible(timeout=20000)
            visit.shot(f"no-trades-{place}")
            visit.service.empty = False
            part("^写")
            visit.service.library.create("站上均线", {"kind": "code", "code": OWN})
            visit.go(f"/backtest/write?file={visit.files()['站上均线']['id']}")
            part("^写")
            expect(page.locator("[data-code-editor=ready]")).to_be_visible()
            if phone:
                page.wait_for_timeout(600)
            else:
                expect(page.get_by_text("还没有结果")).to_be_visible()
                visit.button("试跑").click()
                visit.result()
            visit.shot(f"code-{place}")
            part("日志和说明")
            visit.tab_of("help").click()
            visit.shot(f"help-{place}")
            if width != 1440:
                visit.button("打开策略列表").click()
                expect(page.locator("[data-template=sma]")).to_be_visible()
                visit.shot(f"list-{place}")
                page.keyboard.press("Escape")
            visit.service.away = True
            visit.page.goto(url + "/backtest/write")
            expect(page.get_by_text("读不到策略")).to_be_visible(timeout=30000)
            visit.service.away = False
            visit.button("重试").click()
            expect(page.get_by_role("heading", level=1)).to_contain_text("站上均线")
            visit.context.close()


with ExitStack() as stack:
    out = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="backtest-write-browser-")))
    portfolio = out / "portfolio"
    subprocess.run(create_demo_argv("--output", str(portfolio), "--ledger", "--today", "2026-12-24"), check=True, stdout=subprocess.DEVNULL)
    backend_port, frontend_port = port(), port()
    own = {"PORTFOLIO_DIR": str(portfolio), "TRACKER_CONFIG_FILE": str(out / "config.json"), "TRACKER_LAB_DIR": str(out / "lab"), "TRACKER_BACKTEST_DIR": str(out / "backtest"),
           "TRACKER_QUOTE_SOURCE": "fake", "TRACKER_NAME_LOOKUP": "0", "TRACKER_DEMO_MODE": "0", "TRACKER_LAB_ONLY": "0"}
    os.environ.update(own)
    env = {**os.environ, "PYTHONPATH": str(ROOT / "dashboard"), "BACKEND_PORT": str(backend_port), "FRONTEND_PORT": str(frontend_port)}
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
    errors, runs = [], stand_in.pool()

    def shot(page, name):
        page.wait_for_timeout(300)                          # after the fading in and out
        if capture:
            page.screenshot(path=str(capture / f"{name}.png"))

    def pictures(browser):
        for number, page in enumerate(page for context in browser.contexts for page in context.pages):
            shot(page, f"FAILED-{number}")

    with sync_playwright() as playwright, ExitStack() as watch:
        browser = playwright.chromium.launch()
        watch.push(lambda kind, *_: pictures(browser) if kind else None)
        only = set(sys.argv[1:])

        def wanted(name):
            if only and name not in only:
                return False
            print(name, flush=True)
            return True

        if wanted("five"):
            visit = Visit(browser, url, runs, out / "five", errors, shot)
            for write in (a_beginner_changes_a_template, a_beginner_writes_a_rule, a_function, a_class, a_template_as_code):
                visit.doing = write.__name__
                write(visit)
            assert len(visit.files()) == 5, visit.files().keys()
            visit.shot("five-strategies")
            visit.context.close()
        if wanted("lost"):
            visit = Visit(browser, url, runs, out / "lost", errors, shot)
            visit.doing = "nothing_is_lost"
            nothing_is_lost(visit)
            visit.doing = "a_run_leads_to_its_places"
            a_run_leads_to_its_places(visit)
            visit.doing = "the_help"
            the_help(visit)
            visit.context.close()
        if wanted("again"):
            visit = Visit(browser, url, runs, out / "again", errors, shot)
            visit.doing = "tried_before"
            tried_before(visit)
            visit.context.close()
        if wanted("told"):
            visit = Visit(browser, url, runs, out / "told", errors, shot)
            for tell in (two_tabs_and_a_rule, words_and_foreign_code):
                visit.doing = tell.__name__
                tell(visit)
            visit.context.close()
        if wanted("off"):
            visit = Visit(browser, url, runs, out / "off", errors, shot, allow=False)
            visit.doing = "switched_off"
            switched_off(visit)
            visit.context.close()
        if wanted("demo"):
            visit = Visit(browser, url, runs, out / "demo", errors, shot)
            visit.doing = "the_demo"
            the_demo(visit)
            visit.context.close()
        if wanted("states"):
            every_state(browser, url, runs, out, errors, shot)
        browser.close()
        if wanted("examples"):
            examples_run()
    assert not errors, errors
print("backtest write browser smoke: ok")
