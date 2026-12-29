"""按规则对账 in a real browser, with its two routes and the download of prices answered inside it.

* The first visit: from no rule to an answer with one click. The switch, Back, and the half used last.
* The answer: its figures are those of the invented example and add up to the one at the top, each leads to its rows, and a row opens by
  mouse and by keyboard down to the booked trade.
* The choices: rule, period, account and stocks. What he leaves out is asked for, kept in the browser, and never in the address.
* No answer: a rule that is gone or cannot be used, nothing bought, every stock left out, nothing that could be compared.
* Prices on their way: one download a visit, a new question every 15 seconds at most and never two at once, one more at the end; a stock
  that failed is not asked for again; the ones after the first fifty are. Nothing is downloaded where nothing may be written.
* Every width in both themes and both languages, and a phone by touch.
Set TRACKER_SCREENSHOT_DIR to keep screenshots.
"""
from contextlib import ExitStack
import copy
from decimal import Decimal
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
from urllib.parse import parse_qs, urlparse
import urllib.request

from playwright.sync_api import expect, sync_playwright

from runner_date import create_demo_argv

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "dashboard/frontend/tests/fixtures"
ANSWER = json.loads((FIXTURES / "ruleCheck.json").read_text(encoding="utf-8"))
RULES = json.loads((FIXTURES / "ruleCheckRules.json").read_text(encoding="utf-8"))
WIDTHS = {1440: 900, 1100: 800, 768: 1024, 375: 812}
SIDEWAYS = """(() => [document.documentElement, document.getElementById('main')].map((area) => area.scrollWidth - area.clientWidth)
  .reduce((most, more) => Math.max(most, more), 0))()"""
HIDDEN = "[...document.querySelectorAll('#main table')].map((table) => table.offsetWidth - table.closest('div').clientWidth).filter((more) => more > 0)"
OWN = "custom:s_1a2b3c4d"
SAID = "规则存下以后，你有 1 次没按它做；存下之前还有 5 次和它不一样。偏离规则的买卖合计 -¥549.76。按时卖（2）差额 -¥426.28。全部差额 -¥976.04。"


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


def start_app(stack, out):
    """The application with an invented portfolio; its address."""
    portfolio = out / "portfolio"
    subprocess.run(create_demo_argv("--output", str(portfolio), "--ledger", "--today", "2026-12-24"), check=True, stdout=subprocess.DEVNULL)
    backend_port, frontend_port = port(), port()
    env = {**os.environ, "PORTFOLIO_DIR": str(portfolio), "TRACKER_CONFIG_FILE": str(out / "config.json"), "TRACKER_LAB_DIR": str(out / "lab"),
           "TRACKER_BACKTEST_DIR": str(out / "backtest"), "TRACKER_QUOTE_SOURCE": "fake", "TRACKER_NAME_LOOKUP": "0", "PYTHONPATH": str(ROOT / "dashboard"),
           "TRACKER_DEMO_MODE": "0", "TRACKER_LAB_ONLY": "0", "BACKEND_PORT": str(backend_port), "FRONTEND_PORT": str(frontend_port)}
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


class RuleService:
    """The two routes made from the fixtures, and a download that goes on until the test says so."""

    def __init__(self, *, own=True, booked=True, missing=(), failing=(), change=None):
        self.own, self.booked, self.missing, self.failing, self.change = own, booked, list(missing), set(failing), change
        self.asked, self.jobs, self.finished, self.brought = [], [], set(), set()

    def install(self, page):
        page.route("**/api/rule-check/rules", self.rules)
        page.route("**/api/rule-check?*", self.check)
        page.route("**/api/backtest/data/update", self.update)
        page.route("**/api/backtest/data/update/*", self.follow)

    def rules(self, route):
        rules = [rule for rule in RULES["rules"] if self.own or rule["kind"] == "ready"]
        route.fulfill(json={"rules": rules, "default": OWN if self.own else None, "booked": self.booked})

    def check(self, route):
        question = {key: values[0] for key, values in parse_qs(urlparse(route.request.url).query).items()}
        self.asked.append(question)
        if question["rule"] == "custom:gone":
            route.fulfill(status=404, json={"detail": "没有这条规则，可能已经删掉了"})
        elif question["rule"] == "template:hold":
            route.fulfill(status=422, json={"detail": RULES["rules"][2]["reason"]})
        else:
            route.fulfill(json=self.answer(question))

    def answer(self, question):
        data = copy.deepcopy(ANSWER)
        rule = next(rule for rule in RULES["rules"] if rule["id"] == question["rule"])
        data["rule"] = {key: value for key, value in rule.items() if key != "reason"}
        data["range"], data["account"] = question["range"], question.get("account")
        if rule["kind"] == "ready":
            data["counts"]["before_rule"] = 0
        if question["range"] == "3m":
            nothing(data)
        out = set(filter(None, question.get("skip", "").split(",")))
        for stock in data["stocks"]:
            stock["skipped"] = stock["ticker"] in out
        for name in ("rows", "bought", "not_bought", "not_judged", "later"):
            data[name] = [row for row in data[name] if row["ticker"] not in out]
        if data["first"] and data["first"]["id"].split("|")[0] in out:
            data["first"] = None
        if out and all(stock["skipped"] for stock in data["stocks"]):
            data["counts"]["judged"] = 0
        self.prices(data)
        if self.change:
            self.change(data)
        return data

    def prices(self, data):
        behind = [ticker for ticker in self.missing if ticker not in self.brought]
        waiting = [{"ticker": ticker, "name": f"示例{ticker[-2:]}", "account": None, "day": None, "quantity": None, "reason": "还没有存过它的行情"} for ticker in behind]
        data["not_judged"] = [item for item in data["not_judged"] if item["ticker"] not in self.missing] + waiting
        if behind:
            data["quotes"] = {"behind": [{"ticker": ticker, "last_day": None} for ticker in behind], "update": {"tickers": behind[:50], "start": "2025-06-01"}}
        if behind and len(self.missing) >= len(data["stocks"]):
            data["counts"]["judged"] = 0
            for stock in data["stocks"]:
                stock.update(departed=None, departed_cny=None, difference=None, difference_cny=None)

    def state(self, job):
        done = job["id"] in self.finished
        items = [{"ticker": ticker.replace("NASDAQ:", "US:"), "status": ("failed" if ticker in self.failing else "done") if done else "running" if place == 0 else "waiting",
                  "added": 900 if done else 0, "last": "2026-03-25" if done else None, "message": "数据源没有回答" if done and ticker in self.failing else None}
                 for place, ticker in enumerate(job["tickers"])]
        return {"id": job["id"], "status": "done" if done else "running", "done": len(items) if done else 0, "total": len(items), "items": items}

    def update(self, route):
        if route.request.method != "POST":
            return route.fulfill(json={"job": None})
        body = route.request.post_data_json
        self.jobs.append({"id": f"job{len(self.jobs) + 1}", **body})
        return route.fulfill(status=202, json=self.state(self.jobs[-1]))

    def follow(self, route):
        name = urlparse(route.request.url).path.rsplit("/", 1)[1]
        route.fulfill(json=self.state(next(job for job in self.jobs if job["id"] == name)))

    def finish(self):
        """The last download ends."""
        job = self.jobs[-1]
        self.brought |= set(job["tickers"]) - self.failing
        self.finished.add(job["id"])


def nothing(data):
    for name in ("rows", "bought", "not_bought", "stocks", "not_judged", "later"):
        data[name] = []
    data.update(first=None, to=None, to_oldest=None)
    data["counts"] = dict.fromkeys(data["counts"], 0)


def unjudged(data):
    kept = data["not_judged"], data["stocks"][3:]
    nothing(data)
    data["not_judged"], data["stocks"] = kept
    data["total"].update(departed_cny=None, difference_cny=None, reason="没有一批能核对")
    data["proof"]["checked"] = 0


def eventually(check, what, page, seconds=10):
    deadline = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < deadline, what
        page.wait_for_timeout(50)


def said(page):
    return page.locator("[data-sentence]").first


def panel(page, title):
    return page.get_by_role("region", name=title, exact=True)


def notes(page):
    """What stands behind 怎么算的 under the sentence."""
    page.locator("#main").get_by_role("button", name="怎么算的", exact=True).first.click()
    box = page.get_by_role("dialog", name="怎么算的")
    expect(box).to_be_visible()
    lines = box.locator("li").all_inner_texts()
    page.keyboard.press("Escape")
    expect(box).to_have_count(0)
    return lines


def open_not_judged(page):
    """The panel at the end, which is closed while there is an answer."""
    found = panel(page, "没有核对的")
    button = found.get_by_role("button", name="没有核对的")
    if button.get_attribute("aria-expanded") == "false":
        button.click()
    return found


def not_sideways(page, what):
    assert page.evaluate(SIDEWAYS) == 0, f"{what}: wider than the screen"


# ------------------------------------------------------------------------------------------------ the steps

def first_visit(visit):
    page, service = visit(RuleService(own=False))
    page.goto(f"{visit.url}/trades")
    expect(page.get_by_role("radio", name="和不动比")).to_be_checked()
    page.get_by_role("radio", name="按规则对账").click()
    expect(page.get_by_text("选一条规则，看看如果照它买卖，和你实际做的差多少钱")).to_be_visible()
    expect(page.get_by_text("你还没有自己的规则，先拿一条现成的试试。")).to_be_visible()
    expect(page.get_by_role("link", name="写我自己的规则")).to_have_attribute("href", "/backtest/write")
    assert not service.asked, "nothing is compared before a rule is chosen"
    assert page.locator("[data-rule]").count() == 1, "one that never asks for a sale is not offered"
    visit.shot("first-visit")
    # From writing his own and back: it is used by itself.
    page.get_by_role("link", name="写我自己的规则").click()
    expect(page).to_have_url(re.compile("/backtest/write"))
    expect(page.locator("[data-rule]")).to_have_count(0)               # the address changes before the page does; nobody goes back that fast
    service.own = True
    page.go_back()
    expect(said(page)).to_have_text(SAID)

    page, service = visit(RuleService(own=False))
    page.goto(f"{visit.url}/trades?view=rule")
    page.locator('[data-rule="template:sma"]').click()
    expect(said(page)).to_have_text("和从头到尾都照这条规则做相比，你现在少拿了 ¥976.04。")
    expect(page.get_by_text("这是现成的规则，不是你当时给自己定的，只能当参照。")).to_be_visible()
    assert "比如示例银行：你 2026-03-05 卖了 500 股，规则那时还不会卖。" in notes(page)
    assert not re.search("没按规则|你没卖|才卖", page.locator("#main").inner_text()), "a rule that was not his is no reproach"
    # The next visit: the same half and the same rule, without a word in the address.
    page.goto(f"{visit.url}/today")
    page.goto(f"{visit.url}/trades")
    expect(said(page)).to_contain_text("和从头到尾都照这条规则做相比")
    assert service.asked[-1]["rule"] == "template:sma"

    # With nothing in the ledger no rule is offered: it would end in the same place one click later.
    page, service = visit(RuleService(own=False, booked=False))
    page.goto(f"{visit.url}/trades?view=rule")
    expect(page.get_by_text("还没有可以核对的买卖")).to_be_visible()
    expect(page.get_by_role("link", name="去看流水")).to_be_visible()
    assert page.locator("[data-rule]").count() == 0 and not service.asked


def the_switch(visit):
    page, _ = visit(RuleService())
    page.goto(f"{visit.url}/trades?range=1y")
    expect(page.get_by_text("每只股票的买卖影响").first).to_be_visible()
    page.get_by_role("radio", name="按规则对账").click()
    expect(said(page)).to_have_text(SAID)
    expect(page.get_by_role("radiogroup", name="买入时间").get_by_role("radio", name="1年")).to_be_checked()
    page.go_back()
    expect(page.get_by_role("radio", name="和不动比")).to_be_checked()
    expect(page.get_by_text("每只股票的买卖影响").first).to_be_visible()
    page.go_forward()
    expect(said(page)).to_be_visible()
    # The menu leads to the half used last; Back from there to what stood there before.
    page.get_by_role("link", name="交易复盘").first.click()
    expect(page.get_by_role("radio", name="按规则对账")).to_be_checked()
    page.reload()
    page.go_back()
    expect(page.get_by_role("radio", name="1年")).to_be_checked()
    page.go_back()
    expect(page.get_by_role("radio", name="和不动比")).to_be_checked()
    page.go_forward()
    expect(said(page)).to_be_visible()
    page.get_by_role("radio", name="和不动比").click()
    expect(page.get_by_role("radio", name="和不动比")).to_be_checked()
    expect(page.get_by_role("radio", name="1年")).to_be_checked()
    page.goto(f"{visit.url}/trades")
    expect(page.get_by_role("radio", name="和不动比")).to_be_checked()


def the_answer(visit):
    page, _ = visit(RuleService())
    page.goto(f"{visit.url}/trades?view=rule")
    expect(said(page)).to_have_text(SAID)
    # Under the sentence one grey line and the one about a rule he did not have yet; everything else is behind 怎么算的.
    expect(page.locator("[data-ground]")).to_have_text("核对了 6 批持股，到 2026-03-25 收盘；刚记的 1 笔买卖，等收盘价出来再核对；2 项没有核对。")
    expect(page.locator("[data-not-his]")).to_have_text("规则是 2026-03-15 存下的，之前的 5 次只是往回看，不算你没守规则。")
    behind = notes(page)
    assert behind[0] == "买入有 2 次和规则不同，规则存下以后的第一次是 2026-03-24 买入示例电子 1,000 股。其中 1 批规则后来已经要求卖，你还拿着，盈亏算在买入里。", behind
    assert "其中没卖、卖晚了、卖早了和买入不同，合起来是 -¥549.76。" in behind and any("用另一套程序从账本重新算过一遍" in line for line in behind), behind
    strip = page.get_by_role("group", name="和完全照做的差额的几部分")
    figures = [re.sub(r"\s+", " ", re.sub("，看是哪些", "", text)) for text in strip.locator("dl").all_inner_texts()]
    assert figures == ["没卖 +¥458.46 2 次", "卖晚了 -¥349.73 1 笔", "卖早了 +¥2.95 1 笔", "买入和规则不同 -¥661.44 2 笔", "按时卖 -¥426.28 2 笔"], figures
    amounts = [Decimal(re.search(r"[-+]?¥[\d,]+\.\d\d", text).group().replace("¥", "").replace(",", "")) for text in figures]
    assert sum(amounts) == Decimal(ANSWER["total"]["difference_cny"]) and "976.04" not in strip.inner_text(), "the parts of the amount in the sentence, which stands once"
    held = panel(page, "规则要求卖、你还拿着的")
    expect(held).to_contain_text("不是让你现在卖")
    expect(held).to_contain_text("算在买入里")
    expect(held).to_contain_text("其中 100 股 2026-03-26 已记卖出，收盘后核对")
    visit.shot("answer")
    # A row opens by a click anywhere on it, and by the keyboard from its first cell.
    sales = panel(page, "和规则不一样的卖出")
    expect(sales.locator("tbody > tr")).to_have_count(4)
    late = sales.get_by_role("cell").filter(has_text=re.compile("^卖晚了 3 个交易日"))
    late.click()
    expect(sales.locator("[data-working]")).to_contain_text("1,000 × 9.35 = 9,350.00 − 费用 9.77 = 9,340.23")
    expect(sales.locator("[data-working]")).to_contain_text("8,990.50 − 9,340.23 = -349.73")
    visit.shot("answer-open")
    late.click()
    expect(sales.locator("[data-working]")).to_have_count(0)
    first = sales.locator("tbody button").first
    first.focus()
    page.keyboard.press("Enter")
    expect(first).to_have_attribute("aria-expanded", "true")
    expect(sales.locator("[data-working]")).to_contain_text("又按 9.8 买回（费用 5.05 已算在内）")
    sales.get_by_role("link", name="看这只股票的买卖").click()
    expect(page).to_have_url(re.compile(r"SHA:609999#trades$"))
    expect(page.locator("[data-sentence]")).to_have_count(0)      # the address changes before the page does
    page.go_back()
    expect(sales.locator("tbody > tr")).to_have_count(4)
    # Rows of one stock and one day differ in the purchase, to the eye and to a screen reader.
    names = sales.locator("tbody tr button").evaluate_all("(buttons) => buttons.map((button) => button.textContent)")
    assert len(names) == len(set(names)) == 4 and "，示例电子，研究账户，2026-03-03 买入，卖晚了 3 个交易日，1,000 股，怎么算的" in names[2], names
    # A figure leads to exactly its rows, those of the table above included; the list leads back.
    strip.get_by_role("button", name="没卖").click()
    missed = panel(page, "卖出：没卖")
    expect(missed.locator("tbody > tr")).to_have_count(2)
    expect(missed).to_contain_text("每批买入一行，共 2 行，合计 +¥458.46。")
    eventually(lambda: missed.evaluate("(region) => region.parentElement === document.activeElement"), "the keyboard goes there too", page)
    visit.shot("part")
    choice = page.get_by_role("combobox", name="看哪些卖出")
    choice.select_option("on_time")
    expect(panel(page, "卖出：按时卖").locator("tbody > tr")).to_have_count(2)
    choice.select_option("")
    expect(sales.locator("tbody > tr")).to_have_count(4)
    strip.get_by_role("button", name="买入和规则不同").click()
    eventually(lambda: panel(page, "和规则不一样的买入").evaluate("(region) => region.parentElement === document.activeElement"), "and to the purchases", page)
    # The notes scroll in themselves.
    page.get_by_role("button", name="口径").first.click()
    expect(page.get_by_role("dialog", name="口径").locator("li")).to_have_count(11)
    box = page.get_by_role("dialog", name="口径").bounding_box()
    assert box["y"] >= 0 and box["y"] + box["height"] <= 900, box
    page.keyboard.press("Escape")
    bought = panel(page, "和规则不一样的买入")
    bought.get_by_text("你晚了 4 个交易日").click()
    expect(bought.locator("[data-working]")).to_contain_text("10,355.10 − 11,005.11 = -650.01")
    unbought = panel(page, "规则要求买、你没买的")
    expect(unbought.get_by_role("table")).to_have_count(0)
    unbought.get_by_role("button", name="规则要求买、你没买的").click()
    expect(unbought.get_by_role("table")).to_contain_text("+9.18%")
    refused = panel(page, "没有核对的")
    expect(refused).to_contain_text("2 项")
    expect(refused.locator("li")).to_have_count(0)
    expect(open_not_judged(page)).to_contain_text("行情里没有这次拆分")


def the_choices(visit):
    page, service = visit(RuleService())
    page.goto(f"{visit.url}/trades?view=rule")
    expect(said(page)).to_contain_text("你有 1 次没按它做")
    stocks = page.get_by_role("button", name=re.compile("^(全部|去掉了) "))
    expect(stocks).to_have_text("全部 4 只")
    stocks.click()
    menu = page.get_by_role("dialog", name="算哪些股票")
    expect(menu).to_contain_text("没有核对")
    menu.get_by_role("checkbox", name="示例银行").click()
    expect(stocks).to_have_text("去掉了 1 只")
    eventually(lambda: service.asked[-1].get("skip") == "SHA:609999", "the request carries what he left out", page)
    page.keyboard.press("Escape")
    eventually(lambda: "只看了 3 只，你去掉了 1 只。" in notes(page), "it is said how many he left out", page)
    assert "609999" not in page.url and "skip" not in page.url, page.url
    visit.shot("stocks")
    page.reload()
    expect(stocks).to_have_text("去掉了 1 只")
    assert service.asked[-1]["skip"] == "SHA:609999", "the browser remembers it"
    kept = json.loads(page.evaluate("localStorage.getItem('pdt.trades.rule')"))
    assert kept == {"rule": OWN, "skip": {OWN: ["SHA:609999"]}}, kept
    # Another rule has its own list; coming back finds the old one.
    page.get_by_role("combobox", name="规则").select_option("template:sma")
    expect(stocks).to_have_text("全部 4 只")
    eventually(lambda: service.asked[-1]["rule"] == "template:sma", "the other rule is asked for", page)
    assert "skip" not in service.asked[-1] and "rule=template%3Asma" in page.url, (service.asked[-1], page.url)
    unusable = page.locator('option[value="template:hold"]')
    assert unusable.is_disabled() and "从来不要求卖出" in unusable.text_content()
    page.go_back()
    expect(stocks).to_have_text("去掉了 1 只")
    stocks.click()
    menu.get_by_role("button", name="全不选").click()
    expect(page.get_by_text("股票都去掉了")).to_be_visible()
    menu.get_by_role("button", name="全选", exact=True).click()
    expect(said(page)).to_contain_text("你有 1 次没按它做")
    page.keyboard.press("Escape")
    page.get_by_role("combobox", name="账户").select_option("研究账户")
    eventually(lambda: service.asked[-1].get("account") == "研究账户", "the account is asked for", page)
    expect(page.get_by_text("买入时间", exact=True)).to_be_visible()
    page.get_by_role("radio", name="3月").click()
    expect(page.get_by_text("这段时间没有买入")).to_be_visible()
    expect(page.get_by_role("link", name="去看流水")).to_be_visible()
    visit.shot("no-purchase")


def no_answer(visit):
    page, _ = visit(RuleService())
    page.goto(f"{visit.url}/trades?view=rule&rule=custom:gone")
    expect(page.get_by_text("没有这条规则了")).to_be_visible()
    visit.shot("rule-gone")
    page.get_by_role("combobox", name="规则").select_option(OWN)
    expect(said(page)).to_contain_text("你有 1 次没按它做")
    page.goto(f"{visit.url}/trades?view=rule&rule=template:hold")
    expect(page.get_by_text("这条规则不能用来对账")).to_be_visible()
    expect(page.get_by_text("这条规则从来不要求卖出，没有可以核对的。换一条规则再看。")).to_be_visible()
    expect(page.get_by_role("button", name="重试")).to_have_count(0)
    visit.shot("rule-unusable")

    def doubtful(data):
        data["stocks"][1]["doubt"] = "2026-03-10 这一天没有 K 线"
    page, _ = visit(RuleService(change=doubtful))
    page.goto(f"{visit.url}/trades?view=rule")
    expect(page.locator("[data-ground]")).to_contain_text("1 只的行情有疑点")
    expect(panel(page, "行情有疑点的")).to_contain_text("2026-03-10 这一天没有 K 线")
    page, _ = visit(RuleService(change=unjudged))
    page.goto(f"{visit.url}/trades?view=rule")
    expect(page.get_by_text("没有一批能核对").first).to_be_visible()
    expect(panel(page, "没有核对的")).to_contain_text("行情里没有这次拆分")
    expect(page.locator("[data-sentence]")).to_have_count(0)
    expect(page.locator("[data-ground]")).to_have_count(0)
    page, _ = visit(RuleService(change=nothing))
    page.goto(f"{visit.url}/trades?view=rule")
    expect(page.get_by_text("还没有可以核对的买卖")).to_be_visible()


def prices_on_their_way(visit):
    page, service = visit(RuleService(missing=["HKG:09999"]), clock=True)
    page.goto(f"{visit.url}/trades?view=rule")
    expect(page.get_by_text("先算了 3 只，还有 1 只在取行情；取好会自动重算，下面的数字还会变。")).to_be_visible()
    expect(page.locator("[data-update]")).to_be_visible()
    eventually(lambda: service.jobs, "a download", page)
    assert [(job["tickers"], job["start"]) for job in service.jobs] == [(["HKG:09999"], "2025-06-01")]
    expect(open_not_judged(page)).to_contain_text("示例银行")
    expect(panel(page, "没有核对的")).not_to_contain_text("还没有存过它的行情")
    visit.shot("prices-coming")
    before = len(service.asked)
    page.clock.run_for(14_000)
    page.wait_for_timeout(300)
    assert len(service.asked) == before, "not before 15 seconds"
    page.clock.run_for(2_000)
    eventually(lambda: len(service.asked) == before + 1, "and then once", page)
    page.clock.run_for(15_000)
    eventually(lambda: len(service.asked) == before + 2, "and again", page)
    service.finish()
    page.clock.run_for(1_000)
    expect(page.get_by_text("只在取行情")).to_have_count(0)
    eventually(lambda: len(service.asked) == before + 3, f"once more at the end: {len(service.asked) - before}", page)
    page.clock.run_for(60_000)
    page.wait_for_timeout(300)
    assert len(service.asked) == before + 3 and len(service.jobs) == 1, "and then it rests"
    expect(page.locator("[data-update]")).to_contain_text("到 2026-03-25")

    page, service = visit(RuleService(missing=[stock["ticker"] for stock in ANSWER["stocks"]]), clock=True)
    page.goto(f"{visit.url}/trades?view=rule")
    expect(page.get_by_text("第一次要先取你买过的 4 只股票的日线")).to_be_visible()
    visit.shot("prices-first")
    eventually(lambda: len(service.jobs) == 1, "one download", page)
    service.finish()
    page.clock.run_for(1_000)
    expect(said(page)).to_contain_text("你有 1 次没按它做")


def prices_that_fail(visit):
    page, service = visit(RuleService(missing=["HKG:09999"], failing=["HKG:09999"]), clock=True)
    page.goto(f"{visit.url}/trades?view=rule")
    expect(page.get_by_text("只在取行情")).to_be_visible()
    eventually(lambda: len(service.jobs) == 1, "one download", page)
    service.finish()
    page.clock.run_for(1_000)
    expect(page.locator("[data-update]")).to_contain_text("数据源没有回答")
    expect(open_not_judged(page)).to_contain_text("还没有存过它的行情")
    expect(page.get_by_text("只在取行情")).to_have_count(0)
    page.get_by_role("radio", name="1年").click()
    page.clock.run_for(40_000)
    page.wait_for_timeout(300)
    assert len(service.jobs) == 1, "it is not tried again by itself"
    visit.shot("prices-failed")
    service.failing.clear()
    page.get_by_role("button", name="再试一次").click()
    eventually(lambda: len(service.jobs) == 2, "the person can", page)
    service.finish()
    page.clock.run_for(1_000)
    expect(panel(page, "没有核对的")).not_to_contain_text("还没有存过它的行情")

    # The whole download may be refused; the answer stays and the reason is on the page.
    page, service = visit(RuleService(missing=["HKG:09999"]), clock=True)
    page.route("**/api/backtest/data/update", lambda route: route.fulfill(status=422, json={"detail": "代码不对"}) if route.request.method == "POST"
               else route.fulfill(json={"job": None}))
    page.goto(f"{visit.url}/trades?view=rule")
    expect(page.get_by_text("没有更新：代码不对")).to_be_visible()
    expect(said(page)).to_contain_text("你有 1 次没按它做")
    expect(open_not_judged(page)).to_contain_text("还没有存过它的行情")

    # The ones after the first fifty follow in a download of their own.
    page, service = visit(RuleService(missing=[f"SHA:6{number:05d}" for number in range(60)], change=lambda data: data["counts"].update(judged=6)), clock=True)
    page.goto(f"{visit.url}/trades?view=rule")
    eventually(lambda: [len(job["tickers"]) for job in service.jobs] == [50], "fifty first", page)
    service.finish()
    page.clock.run_for(1_000)
    eventually(lambda: [len(job["tickers"]) for job in service.jobs] == [50, 10], "then the rest", page)
    service.finish()
    page.clock.run_for(1_000)
    expect(page.get_by_text("只在取行情")).to_have_count(0)

    page, service = visit(RuleService(missing=["HKG:09999"]), demo=True)
    page.goto(f"{visit.url}/trades?view=rule")
    expect(open_not_judged(page)).to_contain_text("还没有存过它的行情")
    page.wait_for_timeout(500)
    assert not service.jobs, "nothing is downloaded where nothing may be written"


def every_width(visit):
    """No page is wider than the screen, closed and with every row open; in English nothing Chinese is left but the service's own texts."""
    theirs = set(re.findall(r"[\u3400-\u9fff]+", json.dumps([ANSWER, RULES], ensure_ascii=False)))
    for width, height in WIDTHS.items():
        for theme in ("light", "dark"):
            for language in ("zh", "en"):
                page, _ = visit(RuleService(), width=width, height=height, theme=theme, language=language)
                page.goto(f"{visit.url}/trades?view=rule")
                expect(said(page)).to_be_visible()
                what = f"{width} {theme} {language}"
                not_sideways(page, what)
                if width >= 1100:
                    assert page.evaluate(HIDDEN) == [], f"{what}: the amounts at the end of a table are out of sight"
                visit.shot(f"width-{width}-{theme}-{language}", full=True)
                page.locator("#main [aria-haspopup=dialog]").filter(has_text=re.compile("^(怎么算的|How it is worked out)$")).first.click()
                expect(page.locator("[role=dialog] [data-sentence]").first).to_be_visible()
                not_sideways(page, f"{what}, notes")
                page.wait_for_timeout(200)        # it fades in
                visit.shot(f"width-{width}-{theme}-{language}-notes")
                page.keyboard.press("Escape")
                page.evaluate("document.querySelectorAll('main button[aria-expanded=false]:not([aria-haspopup])').forEach((button) => button.click())")
                expect(page.locator("[data-working]")).to_have_count(8)
                not_sideways(page, f"{what}, open")
                visit.shot(f"width-{width}-{theme}-{language}-open", full=True)
                if language == "en":
                    text = page.locator("#main").inner_text()
                    ours = [word for word in re.findall(r"[\u3400-\u9fff]+", text) if word not in theirs]
                    assert not ours, ours
    # On a phone what the rule asks for comes first, within a screen, and the figures after it.
    page, _ = visit(RuleService(), width=375, height=812)
    page.goto(f"{visit.url}/trades?view=rule")
    asked, figures = (found.bounding_box()["y"] for found in (panel(page, "规则要求卖、你还拿着的").locator("li").first, page.get_by_role("group", name="和完全照做的差额的几部分")))
    assert asked < 812 and asked < figures, (asked, figures)
    # A card opens by touch, and the controls are high enough for a finger.
    card = panel(page, "和规则不一样的卖出").locator("li").first
    card.locator("button").first.tap()
    expect(card.locator("[data-working]")).to_be_visible()
    card.locator("[data-working] dd").first.tap()
    expect(card.locator("[data-working]")).to_be_visible()


class Visit:
    """A new browser for every visit: what one remembers does not reach the next."""

    def __init__(self, browser, url, capture, errors):
        self.browser, self.url, self.capture, self.errors, self.page = browser, url, capture, errors, None

    def __call__(self, service, *, width=1440, height=900, theme="light", language="zh", clock=False, demo=False):
        if self.page:
            self.page.context.close()
        phone = width < 640
        context = self.browser.new_context(viewport={"width": width, "height": height}, locale="zh-CN", color_scheme=theme, has_touch=phone, is_mobile=phone)
        context.add_init_script(f"localStorage.setItem('pdt.theme', '{theme}'); localStorage.setItem('pdt.language', '{language}')")
        page = self.page = context.new_page()
        page.set_default_timeout(20000)
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.on("console", lambda message: self.errors.append(message.text) if message.type == "error" and "Failed to load resource" not in message.text
                and "API Error" not in message.text else None)
        if clock:
            page.clock.install()
        if demo:
            page.route("**/api/app/status", lambda route: route.fulfill(json={"mode": "demo", "features": []}))
        service.install(page)
        return page, service

    def shot(self, name, full=False):
        if not self.capture:
            return
        size = self.page.viewport_size
        if full:
            high = self.page.evaluate("document.getElementById('main').scrollHeight + 120")
            self.page.set_viewport_size({"width": size["width"], "height": max(size["height"], high)})
            self.page.wait_for_timeout(200)
        self.page.screenshot(path=str(self.capture / f"rule-{name}.png"))
        if full:
            self.page.set_viewport_size(size)


STEPS = [first_visit, the_switch, the_answer, the_choices, no_answer, prices_on_their_way, prices_that_fail, every_width]


def main(names):
    with ExitStack() as stack:
        out = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="rule-check-smoke-")))
        capture = Path(os.environ["TRACKER_SCREENSHOT_DIR"]) if os.environ.get("TRACKER_SCREENSHOT_DIR") else None
        if capture:
            capture.mkdir(parents=True, exist_ok=True)
        url = start_app(stack, out)
        errors = []
        expect.set_options(timeout=20_000)       # the first page of a development server may take long on a busy machine
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            visit = Visit(browser, url, capture, errors)
            for step in STEPS:
                if names and step.__name__ not in names:
                    continue
                began = time.monotonic()
                step(visit)
                print(f"  {step.__name__}: {time.monotonic() - began:.1f} s", flush=True)
            browser.close()
        assert not errors, errors
    print("rule check browser smoke: ok")


if __name__ == "__main__":
    main(sys.argv[1:])
