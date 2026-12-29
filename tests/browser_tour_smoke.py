"""The owner's way through what looks back, on the large demo and the real service: nothing is answered inside the browser.

* One trade says the same in the picture 买卖当时, in 按规则对账 and in 回看, and each leads to the next.
* From the sentence of 回看 to a case, to its row, to what the evenings said, to an answer, which the morning's page has then as well.
* Whose days his US trades are: one click, and the filings of the evening before move to the side of what was known.
* From a row to the rule, from the editor to old and new side by side, and to a changed rule beside which the old one runs along.
* A share of every sort, the rule's page and the morning's, in the demo itself: both languages and themes, 1440 and 390 px, without sideways
  scrolling and without a Chinese word on an English page.
Set TRACKER_SCREENSHOT_DIR to keep screenshots.
"""
from contextlib import ExitStack
from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from playwright.sync_api import expect, sync_playwright

from browser_rule_check_smoke import ROOT, Visit, not_sideways, port, ready, stop

TODAY = "2026-12-28"
#: Monday evening in Beijing: the market has closed, New York has not opened.
NOW = f"{TODAY}T18:00:00+08:00"
SHARES = {"two-reports": "SHA:LX6102", "loss": "SHA:LX6103", "hong-kong": "HKG:HX0901", "us": "NASDAQ:SAMPLHAL", "fund": "SHA:LX5101", "silent": "SHE:LX3003"}
KEPT = "SHA:LX6101"
CHINESE = re.compile("[\u3400-\u9fff]")

BARS = """
import json, sys
from pathlib import Path
from core.market.demo_bars import demo_bars
folder, out = Path(sys.argv[1]), {}
for ticker in sys.argv[2:]:
    frame = demo_bars(ticker, directory=folder).tail(800)
    out[ticker] = [{"date": day.strftime("%Y-%m-%d"), **{name: float(row[name]) for name in ("open", "high", "low", "close", "volume")}} for day, row in frame.iterrows()]
(folder / "fake_bars.json").write_text(json.dumps(out), encoding="utf-8")
"""


def start(stack, out, name, app, demo, language):
    """The program on a large demo of its own; its address."""
    portfolio = out / name
    subprocess.run([sys.executable, str(ROOT / "engine/scripts/create_large_demo.py"), "--output", str(portfolio), "--today", TODAY, "--language", language], check=True, stdout=subprocess.DEVNULL)
    later(portfolio, NOW)
    backend_port, frontend_port = port(), port()
    env = {**os.environ, "PORTFOLIO_DIR": str(portfolio), "TRACKER_CONFIG_FILE": str(out / f"{name}.json"), "TRACKER_LAB_DIR": str(out / f"{name}-lab"),
           "TRACKER_BACKTEST_DIR": str(out / f"{name}-backtest"), "TRACKER_QUOTE_SOURCE": "fake", "TRACKER_NAME_LOOKUP": "0", "TRACKER_LAB_ONLY": "0",
           "TRACKER_DEMO_MODE": "1" if demo else "0", "PYTHONPATH": f"{ROOT / 'dashboard'}:{ROOT / 'tests'}", "BACKEND_PORT": str(backend_port), "FRONTEND_PORT": str(frontend_port)}
    if not demo:                         # outside the demo the chart reads its bars from a file
        subprocess.run([sys.executable, "-c", BARS, str(portfolio), KEPT, *SHARES.values()], env=env, check=True)
    log = stack.enter_context((out / f"{name}.log").open("w"))
    backend = subprocess.Popen([sys.executable, "-m", "uvicorn", app, "--host", "127.0.0.1", "--port", str(backend_port)], cwd=out, env=env, stdout=log, stderr=log)
    stack.callback(stop, backend)
    frontend = subprocess.Popen(["node", "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--strictPort"], cwd=ROOT / "dashboard/frontend", env=env, stdout=log, stderr=log)
    stack.callback(stop, frontend)
    ready(f"http://127.0.0.1:{backend_port}/health", backend)
    url = f"http://127.0.0.1:{frontend_port}"
    ready(url, frontend)
    return url


def later(portfolio, now):
    """The clock of the program and of its quotes."""
    quotes = portfolio / "fake_quotes.json"
    quotes.write_text(json.dumps({**json.loads(quotes.read_text("utf-8")), "now": now}, ensure_ascii=False), encoding="utf-8")


class Real:
    """No route is answered here."""

    def install(self, page):
        page.clock.install(time=datetime.fromisoformat(NOW))


def opened(visit, path, **screen):
    page, _ = visit(Real(), **screen)
    go(page, visit, path)
    return page


def go(page, visit, path):
    page.goto(f"{visit.url}{path}")
    page.wait_for_load_state("networkidle")


def asked(page, visit, path, **params):
    answer = page.request.get(f"{visit.url}/api/{path}", params=params)
    assert answer.ok, (path, answer.text()[:300])
    return answer.json()


def picture(page):
    return page.get_by_role("region", name="买卖当时", exact=True)


def heading(page):
    return picture(page).get_by_role("heading", level=3)


def back(page):
    return page.locator("[data-reflection]")


def framed(page):
    """The bar at the top stays where it is, however the page was scrolled."""
    assert page.evaluate("document.querySelector('header').getBoundingClientRect().top") == 0


# ------------------------------------------------------------------------------------------------ the steps

def one_trade(visit):
    page = opened(visit, "/trades?view=rule")
    [sale] = [row for row in asked(page, visit, "rule-check", rule="mine", range="all")["rows"] if (row["ticker"], row["status"]) == (KEPT, "late")]
    day, price, shares = sale["actual"]["day"], sale["actual"]["price"], f"{int(sale['shares']['actual']):,} 股"
    row = page.locator("main tr").filter(has_text=f"{day} · {shares} @ {price}")
    expect(row).to_have_count(1)
    expect(row).to_contain_text("卖晚了 8 个交易日")
    back(page).get_by_role("button", name=re.compile("^少拿 3 次")).click()
    expect(back(page).locator("[data-cases] li").filter(has_text=re.compile(r"示例霁川精密装备制造 · 长持账户\s*卖晚了"))).to_contain_text(f"-¥{abs(float(sale['difference_cny'])):,.2f}")
    row.get_by_role("button").first.click()
    page.get_by_role("link", name="看这只股票的买卖").click()
    expect(heading(page)).to_be_visible()
    picture(page).get_by_role("button", name="上一笔").click()
    expect(heading(page)).to_have_text(f"{day} 卖出 {shares} @ {price}")
    expect(page.get_by_role("cell", name=f"卖出 {shares} @ ¥{price}")).to_be_visible()


def looking_back(visit):
    page = opened(visit, "/trades?view=rule")
    expect(back(page)).to_contain_text("照做 2 次，没照做 4 次；还有 4 次没定。次数太少")
    back(page).get_by_role("button", name="看是哪些", exact=True).click()
    cases = back(page).locator("[data-cases] li")
    expect(cases).to_have_count(10)
    cases.first.get_by_role("button").click()
    told = page.locator("[data-told]")
    expect(told).to_contain_text("12 月 14 日到 12 月 25 日，晚上提醒过你。最后一次说的是：“12 月 14 日收盘，持有满 40 个交易日")
    framed(page)
    visit.shot("tour-row")
    # Every case leads to its row, in sight, also on a phone.
    for width in (390, 1440):
        page = opened(visit, "/trades?view=rule", width=width, height=844 if width == 390 else 900)
        back(page).get_by_role("button", name="看是哪些", exact=True).click()
        for number in range(10):
            back(page).locator("[data-cases] li button").nth(number).click()
            page.wait_for_function("() => { const row = document.activeElement; const top = row.getBoundingClientRect().top; return row.dataset.opens && row.ariaExpanded === 'true' && top > 100 && top < innerHeight * .75 }", timeout=5000)
            framed(page)
    page = opened(visit, "/trades?view=rule")
    back(page).get_by_role("button", name="看是哪些", exact=True).click()
    back(page).locator("[data-cases] li button").first.click()
    told = page.locator("[data-told]")
    expect(told).to_be_visible()
    page.get_by_role("group", name=re.compile("当时怎么想的")).or_(page.locator("main tr").filter(has=told)).get_by_role("button", name="下不了手", exact=True).click()
    expect(back(page).get_by_role("button", name="下不了手 2 次")).to_be_visible()
    # The same answer on the page of the morning, for the same shares.
    [request] = [one for one in asked(page, visit, "my-rule")["requests"] if one["decided"] == "2026-12-14"]
    go(page, visit, "/review")
    block = page.locator("section").filter(has=page.get_by_role("heading", name="我的规则", exact=True)).first
    expect(block).to_contain_text(f"长持账户，{int(request['shares']):,} 股")
    expect(block).to_contain_text("12 月 28 日：下不了手")
    expect(block).to_contain_text("先不提醒的 1 只")


def whose_days(visit):
    page = opened(visit, f"/stock?ticker={SHARES['us']}")
    box, table = picture(page), picture(page).get_by_role("table")
    expect(box).to_contain_text(re.compile("这几天公布，先后不明：.*业绩公布（8-K 2.02）.*定期报告（10-Q）"))
    expect(box.locator("svg g[data-side=same_day]")).to_have_text("2")
    expect(table).to_contain_text("没有别的公告")
    visit.shot("tour-us-asked", full=True)
    box.get_by_role("button", name="纽约", exact=True).click()
    expect(box).to_contain_text("这个账户的美股按纽约日期算")
    expect(box.locator("svg g[data-side=same_day]")).to_have_count(0)
    expect(table).to_contain_text("2 件")
    # He is not asked again, on this page and on that of any other US share of the account.
    go(page, visit, "/stock?ticker=NYSE:SAMPLPAC")
    expect(picture(page)).to_contain_text("这个账户的美股按纽约日期算")
    expect(picture(page).get_by_text("你记的是？")).to_have_count(0)


def another_rule(visit):
    page = opened(visit, "/trades?view=rule")
    strip = page.locator("[data-my-rule-strip=mine]")
    strip.get_by_role("button", name="管理").click()
    strip.get_by_role("button", name="改规则").click()
    expect(page).to_have_url(re.compile(r"/backtest/write\?file=custom%3A.*&for=mine$"))
    days = page.locator("main").get_by_role("textbox", name="拿满几个交易日卖出")
    expect(days).to_have_value("40")
    days.fill("30")
    page.keyboard.press("ControlOrMeta+s")
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_role("heading", name="从下个交易日起换成这条？")).to_be_visible()
    dialog.get_by_role("button", name="先看两条规则在你的买卖上差多少").click()
    versus = page.locator("[data-versus]")
    expect(versus.locator("[data-texts]")).to_contain_text(re.compile("持有满 40 个交易日卖出。.*持有满 30 个交易日卖出。", re.S))
    # The amount is that of the page above it, seen from the rule.
    whole = asked(page, visit, "rule-check", rule=re.search("rule=([^&#]+)", page.url)[1].replace("%3A", ":"), range="all")["total"]["difference_cny"]
    expect(versus).to_contain_text(f"{abs(float(whole)):,.2f}")
    versus.get_by_role("button", name="放到更早的行情里比").click()
    expect(versus).to_contain_text(re.compile(r"假定每个月第一天买入，\d+ 次"), timeout=60_000)
    visit.shot("tour-versus", full=True)
    page.locator("main").get_by_role("button", name="换成这条", exact=True).click()
    dialog = page.get_by_role("dialog")
    less = asked(page, visit, "my-rule/reflection", range="all")["departed"]["less"]
    expect(dialog).to_contain_text("已经要求卖，换了规则也还在。")
    expect(dialog).to_contain_text(f"{less['count']} 次没按规则，少拿了 ¥{abs(float(less['cny'])):,.2f}")
    dialog.get_by_role("button", name="下个交易日起换").click()
    expect(page.get_by_label("规则", exact=True).first).to_have_value("mine")
    expect(back(page)).to_contain_text("没照做 8 次")
    state = asked(page, visit, "my-rule")
    assert [version["sentence"] for version in state["versions"]] == ["持有满 30 个交易日卖出。", "持有满 40 个交易日卖出。"], state["versions"]
    # Two evenings later the old rule still runs along.
    later(visit.folder, "2026-12-30T18:00:00+08:00")
    go(page, visit, "/trades?view=rule")
    expect(back(page).locator("[data-shadow]")).to_contain_text("原来那条规则还在旁边跟着算")
    visit.shot("tour-changed", full=True)


def in_the_demo(visit):
    """``visit`` of the English demo, read-only: every new part as a visitor meets it."""
    pages = {**{name: f"/stock?ticker={ticker}" for name, ticker in SHARES.items()}, "rule": "/trades?view=rule", "versus": "/trades?view=rule&rule=ready:stop_8", "brief": "/review"}
    parts = {"rule": "[data-reflection]", "versus": "[data-versus]"}
    for width, height in {1440: 900, 390: 844}.items():
        for theme in ("light", "dark"):
            page = opened(visit, "/", width=width, height=height, theme=theme, language="en")
            for name, path in pages.items():
                go(page, visit, path)
                part = page.locator(parts[name]) if name in parts else page.get_by_role("region", name="What was known when you traded", exact=True) if name in SHARES else page.locator("main")
                expect(part).to_be_visible()
                what = f"{name} {width} {theme}"
                not_sideways(page, what)
                left = sorted({line for line in page.locator("main").inner_text().splitlines() if CHINESE.search(line)})
                assert not left, f"{what}: {left}"
                visit.shot(f"tour-{name}-{width}-{theme}-en", full=True)
    # The question of the US share is refused there, and says why.
    go(page, visit, f"/stock?ticker={SHARES['us']}")
    page.get_by_role("region", name="What was known when you traded", exact=True).get_by_role("button", name="New York", exact=True).click()
    expect(page.get_by_text(re.compile("read-only", re.I)).last).to_be_visible()


OWN, DEMO = [one_trade, looking_back, whose_days, another_rule], [in_the_demo]


def main(names):
    with ExitStack() as stack:
        out = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="tour-smoke-")))
        capture = Path(os.environ["TRACKER_SCREENSHOT_DIR"]) if os.environ.get("TRACKER_SCREENSHOT_DIR") else None
        if capture:
            capture.mkdir(parents=True, exist_ok=True)
        errors = []
        expect.set_options(timeout=20_000)       # the first page of a development server may take long on a busy machine
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            for steps, setting in ((OWN, ("own", "browser_tour_app:app", False, "zh")), (DEMO, ("demo", "backend.main:app", True, "en"))):
                steps = [step for step in steps if not names or step.__name__ in names]
                if not steps:
                    continue
                visit = Visit(browser, start(stack, out, *setting), capture, errors)
                visit.folder = out / setting[0]
                for step in steps:
                    began = time.monotonic()
                    step(visit)
                    print(f"  {step.__name__}: {time.monotonic() - began:.1f} s", flush=True)
            browser.close()
        assert not errors, errors
    print("tour browser smoke: ok")


if __name__ == "__main__":
    main(sys.argv[1:])
