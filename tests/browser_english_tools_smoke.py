"""The English interface in a real browser, continued from browser_english_smoke.py: returns and trade review, the daily
brief, notes, the import of broker files, settings, backtests with their prices and searches (the real service on the
invented bars of browser_backtest_app), the research lab and the company reports.

Each width has an application of its own, on the demo with English names (Tuesday 2026-11-17, 15:50, after the A-share
close), so every step may write. Names of parts as arguments (``settings lab``) run only these. Set TRACKER_SCREENSHOT_DIR
to keep screenshots.
"""
from contextlib import ExitStack
from datetime import date, timedelta
import math
from pathlib import Path
import re
import tempfile

from playwright.sync_api import expect

from english_look import ROOT, WIDTHS, demo, label, run, serve

NOW = "2026-11-17T15:50:00+08:00"
REFUSED = {"status": 503, "json": {"detail": "The backend's own words"}}


def unfold(page):
    """Every fold of the page, opened; some open others."""
    page.evaluate("document.querySelectorAll('#main details').forEach((node) => { node.open = true })")
    for _ in range(12):
        folded = page.locator("#main button[aria-expanded=false]:not([aria-haspopup]):visible")
        if not folded.count():
            break
        folded.first.click()
        page.wait_for_timeout(80)


def said(look, text, where):
    """The toast with ``text``."""
    toasts = look.page.get_by_role("region", name="Notifications", exact=True)
    expect(toasts.get_by_text(text, exact=False).last).to_be_visible()
    look.look(where)


def answered(look, pattern, path, where, **answer):
    """The page at ``path`` when a request is answered with ``answer``; a refusal is tried again before the page says so."""
    look.page.route(pattern, lambda route: route.fulfill(**answer))
    look.open(path)
    look.page.wait_for_timeout(2500 if answer.get("status", 200) >= 500 else 0)
    look.look(where)
    look.page.unroute(pattern)


def returns(look):
    """收益与回撤: the whole page with every fold open, both groupings, the chart, single days, refusals."""
    page = look.page
    look.open("/tracker?range=all")
    expect(page.locator("#performance-sources")).to_be_visible(timeout=60000)
    look.look("returns")
    look.popups("returns")
    unfold(page)
    look.look("returns-open")
    for group in ("Account", "Market"):
        page.locator("#performance-sources").get_by_text(group, exact=True).first.click()
        look.look(f"returns-by-{group.lower()}")
    days = page.request.get(f"{look.url}/api/tracker/performance?range=all").json()["points"]
    for where, path in {"day": f"/tracker?date={days[-2]['date']}", "first-day": f"/tracker?range=all&date={days[0]['date']}",
                        "weekend": "/tracker?date=2026-11-15", "assets": "/tracker?range=all&chart=assets", "nobody": "/tracker?account=Nobody"}.items():
        look.open(path)
        unfold(page)
        look.look(f"returns-{where}")
    answered(look, "**/api/tracker/performance*", "/tracker", "returns-refused", **REFUSED)
    answered(look, "**/api/tracker/contribution*", "/tracker", "returns-no-sources", **REFUSED)


def trades(look):
    """交易复盘: the overview with every fold open, one account, nothing to show, a refusal."""
    page = look.page
    look.open("/trades")
    expect(page.get_by_text(re.compile("compared with not trading|You have not|no trade", re.I)).first).to_be_visible(timeout=60000)
    look.look("trades")
    look.popups("trades")
    unfold(page)
    look.look("trades-open")
    for where, path in {"3m": "/trades?range=3m", "nobody": "/trades?account=Nobody"}.items():
        look.open(path)
        look.look(f"trades-{where}")
    answered(look, "**/api/trades/summary*", "/trades", "trades-refused", **REFUSED)


def briefs(look):
    """今日简报: both briefs, a day without one, a weekend, a date that does not exist, an unreadable store."""
    page = look.page
    look.open("/review")
    for name in ("Pre-market brief", "Post-market brief"):
        brief = page.get_by_role("region", name=name, exact=True)
        expect(brief.get_by_text(re.compile("^(Made at|It could not be made)")).first).to_be_visible(timeout=60000)
    expect(page.get_by_text("The comment is written in Chinese.", exact=False).first).to_be_visible()
    unfold(page)
    look.look("brief")
    look.popups("brief")
    chinese = page.request.get(f"{look.url}/api/briefs?date={NOW[:10]}").text()
    assert "盘前简报" in chinese and "Pre-market brief" not in chinese and "_texts" not in chinese, "what is stored and sent without the header"
    for where, day in {"another-day": "2026-11-16", "weekend": "2026-11-21", "unverified": "2028-01-04", "no-such-date": "2026-02-30"}.items():
        look.open(f"/review?date={day}")
        look.look(f"brief-{where}")
    answered(look, "**/api/briefs*", "/review", "brief-refused", **REFUSED)


def notes(look):
    """笔记: none, refused, written with a review that is due, another one begun and left, one that is not there."""
    page = look.page
    look.open("/notes")
    save = page.get_by_role("button", name="Save note")
    if save.count():
        save.click()
        look.look("notes-refused")
    else:
        page.get_by_role("button", name="Write a note").click()
        page.get_by_role("dialog").get_by_role("button", name="Save note").click()
        look.look("notes-refused")
    form = page.get_by_role("dialog") if page.get_by_role("dialog").count() else page.get_by_role("main")
    form.get_by_label("Stock").fill("SHA:DEMO")
    page.keyboard.press("Tab")
    form.get_by_label("Thesis / conclusion of this review").fill("A fictional note.")
    form.get_by_label("What would show that it is wrong?").fill("A fictional condition.")
    form.get_by_label("Review date").fill("2026-11-16")
    look.look("notes-writing")
    form.get_by_role("button", name="Save note").click()
    expect(page.get_by_role("region", name="Research notes")).to_contain_text("A fictional note.")
    look.look("notes")
    page.get_by_role("button", name="Write a note").click()
    page.get_by_role("dialog").get_by_label("Thesis / conclusion of this review").fill("Begun.")
    page.get_by_role("dialog").get_by_role("button", name="Cancel", exact=True).click()
    look.look("notes-leave")
    look.open("/notes?note=missing")
    look.look("notes-missing")
    answered(look, "**/api/ledger/journal", "/notes", "notes-unreadable", **REFUSED)


TRADE = ["成交日期", "证券代码", "证券名称", "操作", "成交数量", "成交均价", "成交金额", "手续费", "发生金额"]
ACCOUNTS = ["成交日期", "证券代码", "证券名称", "操作", "成交数量", "成交价格", "成交金额", "手续费", "资金账号", "股东代码"]


def imports(look):
    """导入: files that are refused, one from the upload to the booked entries, rows that need a person, several accounts."""
    page, account = look.page, "Broker account"
    opening = {"kind": "opening", "date": "2026-11-01", "account": account, "cash_balances": {"CNY": "500000.00"}, "contributed_cny": "551000",
               "positions": [{"ticker": "SHA:600036", "name": "Example Bank", "quantity": "1000", "cost_price": "30"},
                             {"ticker": "SHE:000001", "name": "Sample Bank", "quantity": "2000", "cost_price": "10.5"}]}
    proposal = page.request.post(f"{look.url}/api/ledger/proposals", data={"events": [opening]}).json()
    assert page.request.post(f"{look.url}/api/ledger/proposals/{proposal['id']}/confirm").ok, proposal

    def begin(name, data):
        look.open("/ledger/import")
        expect(label(page, "Import into account")).to_be_enabled(timeout=60000)
        label(page, "Import into account").select_option(label=account)
        page.get_by_label("Choose a file from your broker").set_input_files({"name": name, "mimeType": "application/octet-stream", "buffer": data})

    def upload(name, data):
        begin(name, data)
        expect(page.get_by_role("region", name="Check columns")).to_be_visible(timeout=60000)

    def csv(header, *rows):
        look.theirs.update(word for line in (header, *rows) for word in line)
        return "\n".join(",".join(line) for line in (header, *rows)).encode()

    def preview():
        page.get_by_role("button", name="Continue: preview & duplicates").click()
        expect(page.get_by_role("region", name="Preview & duplicates")).to_be_visible()
    look.open("/ledger/import")
    look.look("import")
    for name, data in {"empty.csv": b"", "image.png": b"\x89PNG\x00\x01\x02" * 40, "notes.txt": b"hello\nworld\n"}.items():
        begin(name, data)
        expect(page.get_by_text(re.compile("^This (file|kind of file) cannot be "))).to_be_visible(timeout=30000)
        look.look(f"import-refused-{name.split('.')[0]}")

    upload("trades.csv", csv(TRADE, ["2026-11-13", "600036", "Example Bank", "证券买入", "100", "40.00", "4000.00", "5.00", "-4005.00"],
                             ["2026-11-13", "000001", "Sample Bank", "证券卖出", "100", "11.00", "1100.00", "5.00", "1095.00"]))
    look.look("import-columns")
    page.get_by_role("button", name="Change the column mapping").click()
    look.look("import-columns-open")
    preview()
    look.look("import-preview")
    page.get_by_role("button", name=re.compile("^Make the (opening )?preview")).click()
    confirm = page.get_by_role("button", name="Confirm and book", exact=True)
    expect(confirm).to_be_visible(timeout=30000)
    look.look("import-review")
    confirm.click()
    expect(page.get_by_role("region", name="Result of the import")).to_be_visible(timeout=30000)
    look.look("import-done")

    upload("kinds.csv", csv(TRADE, ["2026-11-13", "600519", "示例酒业", "证券卖出", "900", "10.00", "9000.00", "5.00", "8995.00"],
                            ["2026-11-13", "600036", "示例银行", "融资买入", "100", "40.00", "4000.00", "5.00", "-4005.00"],
                            ["2026-11-13", "113000", "示例转债", "债转股", "10", "", "", "", ""], ["2026-11-13", "", "", "资金调整", "", "", "", "", "12.00"],
                            ["2026-11-13", "830799", "示例北证", "证券买入", "100", "10.00", "1000.00", "5.00", "-1005.00"],
                            ["2026-13-45", "600036", "示例银行", "证券买入", "100", "40.00", "4000.00", "5.00", "-4005.00"],
                            ["2026-11-13", "600036", "示例银行", "证券买入", "100", "40.00", "5000.00", "5.00", "-4005.00"],
                            ["2026-11-13", "600036", "示例银行", "撤单", "0", "", "", "", ""], ["2026-10-13", "600036", "示例银行", "证券买入", "100", "40.00", "4000.00", "5.00", "-4005.00"]))
    preview()
    look.look("import-kinds")
    page.get_by_role("tab", name=re.compile("^Needs review")).first.click()
    fixes = page.get_by_role("button", name=re.compile(r"^Fix row \d+$"))
    expect(fixes.first).to_be_visible()
    look.look("import-needs-review")
    for index in range(min(fixes.count(), 4)):
        fixes.nth(index).click()
        look.look(f"import-fix-{index}")
        page.get_by_role("dialog").get_by_role("button", name="Cancel").evaluate("node => node.click()")   # the list of codes can cover it
    page.get_by_role("button", name="Drop this import").click()
    look.look("import-drop")
    page.get_by_role("dialog").get_by_role("button", name="Drop the import").click()

    upload("accounts.csv", csv(ACCOUNTS, ["2026-11-03", "600519", "示例酒业", "证券买入", "100", "10.00", "1000.00", "5.00", "111", "A000000001"],
                               ["2026-11-05", "600036", "示例银行", "证券买入", "100", "8.00", "800.00", "5.00", "222", "A000000002"]))
    look.look("import-accounts")
    look.open("/ledger/import?session=" + "0" * 32 + "&step=3")
    expect(page.get_by_text("This import has expired or was deleted")).to_be_visible(timeout=20000)
    look.look("import-gone")


def settings(look):
    """设置: every section, what it says after saving, refusals, proposals and lessons of the assistant."""
    page = look.page

    def section(slug):
        look.open(f"/settings/{slug}")

    def region(name):
        return page.get_by_role("region", name=name, exact=True)
    for slug in ("accounts", "models", "data", "automation", "preferences", "backup", "about"):
        section(slug)
        look.look(f"settings-{slug}")
        look.popups(f"settings-{slug}")

    section("models")
    form = region("Model of the assistant")
    form.get_by_label("API group").select_option("third_party")
    look.look("settings-models-group")
    form.get_by_role("button", name="Save", exact=True).click()
    said(look, "Model of the assistant saved: ", "settings-models-saved")
    for pattern, slug in (("**/api/settings/config", "models"), ("**/api/setup/llm", "models"), ("**/api/setup/status*", "data"), ("**/api/settings/calendar", "data"),
                          ("**/api/routines/status", "automation"), ("**/api/alerts/status", "automation"), ("**/api/memory", "preferences"), ("**/api/proposals?*", "preferences")):
        answered(look, pattern, f"/settings/{slug}", f"settings-{slug}-without-{re.sub('[^a-z]+', '-', pattern).strip('-')}", **REFUSED)
    section("automation")
    page.get_by_role("button", name=re.compile("^Run now: ")).first.click()
    look.look("settings-run-now")

    # The assistant's proposals and the trading profile: stored in Chinese, shown in English.
    page.request.post(f"{look.url}/api/memory/preferences/sector", data={"sector": "Fictional sector"})
    section("preferences")
    profile = region("Trading profile")
    profile.get_by_label("Trading experience").select_option(label="Beginner (under 1 year)")
    profile.get_by_role("checkbox", name="Semiconductors", exact=True).check()
    profile.get_by_role("button", name="Save", exact=True).click()
    said(look, "Trading preferences saved", "settings-preferences-saved")
    assert "半导体" in page.request.get(f"{look.url}/api/memory").json()["profile"]["preferred_sectors"], "stored in Chinese"
    lessons = region("Trading lessons")
    lessons.get_by_label("New trading lesson").fill("Fictional: keep the stop.")
    lessons.get_by_role("button", name="Add", exact=True).click()
    said(look, "Lesson recorded", "settings-lesson")
    lessons.get_by_role("button", name=re.compile("^Delete lesson: ")).first.click()
    look.look("settings-lesson-delete")
    page.get_by_role("dialog").get_by_role("button", name="Delete", exact=True).click()
    said(look, "Lesson deleted", "settings-lesson-deleted")
    page.get_by_role("button", name="Clear the assistant's memory").click()
    look.look("settings-memory-clear")
    page.keyboard.press("Escape")

    section("backup")
    with page.expect_download() as started:
        page.get_by_role("button", name="Download the ledger backup").click()
    assert started.value.suggested_filename == "ledger-backup.sqlite3"
    said(look, "Download of ledger-backup.sqlite3 started", "settings-backup-started")
    section("about")
    links = [link.get_attribute("href") for link in region("Documentation").get_by_role("link").all()]
    assert links and not [link for link in links if "_CN" in link], links


STOCKS = {"贵州茅台", "腾讯控股", "苹果", "沪深300ETF"}          # names of listed stocks, as the source of the prices calls them


def finished(look):
    """The result of the run that is on its way, with its chart."""
    expect(look.page.locator("[data-core=strategy], [data-core-table]").first).to_be_visible(timeout=90000)
    expect(look.page.locator("[data-linked-chart=ready]")).to_be_visible(timeout=60000)
    look.page.wait_for_load_state("networkidle")


def written(page):
    """Every piece of the code on the page: its words are the writer's."""
    return set(page.evaluate("""() => { const out = [], area = document.createTreeWalker(document.getElementById('main'), NodeFilter.SHOW_TEXT)
      for (let text; (text = area.nextNode());) if (text.data.trim() && text.parentElement.closest('pre, .cm-content, code, [data-code]')) out.push(text.data.trim())
      return out }"""))


def backtests(look):
    """测策略 and 记录: the start page and its controls, a stock nobody knows, a run with every tab and its reading, one without a trade, one
    that fails, the records and what can be done with them, a run that is gone."""
    page = look.page
    look.theirs |= STOCKS

    def start(query):
        look.open(f"/backtest?{query}")
        page.get_by_role("button", name="Run", exact=True).first.click()
        page.wait_for_url(re.compile("/backtest/runs/[0-9a-f]+"))
    look.open("/backtest")
    look.look("backtest")
    for preset in ("stop_target", "rsi_rebound", "breakout", "buy_and_hold", "dual_ma"):
        look.open(f"/backtest?ticker=NASDAQ:AAPL&{'strategy' if preset == 'dual_ma' else 'preset'}={preset}&from=watch")
        look.look(f"backtest-{preset}")
    look.open("/backtest?ticker=NOBODY:1&preset=ma_trend")
    page.wait_for_timeout(1200)
    look.look("backtest-unknown-code")
    look.open("/backtest?ticker=SHA:600519&preset=ma_trend&capital=0")
    if look.phone:
        page.get_by_role("button", name="Edit", exact=True).click()
        page.get_by_role("dialog").get_by_text(re.compile("^More settings")).click()
    else:
        for chip in ("method", "param:period", "period", "capital"):
            page.locator(f"[data-chip='{chip}']").click()
            look.look(f"backtest-chip-{chip.replace(':', '-')}")
            page.keyboard.press("Escape")
        page.locator("[data-chip=settings]").click()
    page.get_by_role("dialog").get_by_label(re.compile("^Lot size")).first.fill("1.5")
    look.look("backtest-settings-refused")
    page.keyboard.press("Escape")
    start("ticker=NASDAQ:AAPL&preset=rsi_rebound&buy_below=35&max_hold_days=30&period=5y")
    finished(look)
    look.look("backtest-result")
    page.get_by_role("tabpanel").get_by_role("button", name="Generate an AI reading").click()
    expect(page.get_by_text("Made by rules (no model used)")).to_be_visible(timeout=30000)
    address = page.url.split("?")[0].removeprefix(look.url)
    for view in ("overview", "trades", "costs", "robust", "data", "code", "log"):
        look.open(f"{address}?view={view}")
        finished(look)
        if view == "code":
            look.theirs |= written(page)
        unfold(page)
        look.look(f"backtest-{view}")
    for button in ("Export this result", "Show as a table"):
        page.get_by_role("button", name=button).first.click()
        look.look(f"backtest-{button.split()[0].lower()}")
        page.keyboard.press("Escape")
    # The next one, with what changed; no trade; no money; no prices.
    if not look.phone:
        page.locator("[data-chip='param:buy_below']").click()
        page.keyboard.press("ControlOrMeta+a")
        page.keyboard.type("30")
        page.keyboard.press("Enter")
        expect(page.locator("[data-last-run]")).to_be_visible(timeout=60000)
        look.look("backtest-second-run")
    start("ticker=SHA:600519&preset=rsi_rebound&buy_below=5&period=1y")
    finished(look)
    look.look("backtest-without-a-trade")
    for where, query in {"no-prices": "ticker=SHA:600999&preset=ma_trend", "no-money": "ticker=NASDAQ:AAPL&preset=ma_trend&capital=5"}.items():
        look.open(f"/backtest?{query}")
        page.wait_for_timeout(800)
        go = page.get_by_role("button", name="Run", exact=True).first
        if go.get_attribute("aria-disabled") != "true":
            go.click()
            expect(page.locator("[data-run-failed]")).to_be_visible(timeout=60000)
        look.look(f"backtest-{where}")
    look.open("/backtest/runs")
    expect(page.locator("[data-run]").first).to_be_visible(timeout=60000)
    look.look("backtest-records")
    first = page.locator("[data-run]").first
    if look.phone:
        first.get_by_role("button").last.click()
        look.look("backtest-record-menu")
        page.keyboard.press("Escape")
    for index in range(2):
        page.locator("[data-run]").nth(index).get_by_role("checkbox").click()
    look.look("backtest-records-chosen")
    ids = [page.locator("[data-run]").nth(index).get_attribute("data-run") for index in range(2)]
    page.get_by_role("searchbox").first.fill("nothing like this")
    page.wait_for_timeout(600)
    look.look("backtest-records-none")
    for where, path in {"compare": f"/backtest/compare?ids={','.join(ids)}", "compare-with": f"/backtest/compare?ids={ids[0]}", "compare-gone": f"/backtest/compare?ids={ids[0]},0123456789ab"}.items():
        look.open(path)
        page.wait_for_timeout(800)
        unfold(page)
        look.theirs |= written(page)
        look.look(f"backtest-{where}")
    look.open("/backtest/runs/0123456789ab")
    page.wait_for_timeout(1000)
    look.look("backtest-gone")


def prices(look):
    """看数据: the list, a file that is refused, one that is taken, and its stock."""
    page = look.page
    look.theirs |= STOCKS
    look.open("/backtest/data")
    look.look("prices")
    page.get_by_role("button", name="Import CSV").first.click()
    form = page.get_by_role("dialog")
    form.get_by_role("textbox").first.fill("SHA:600000")
    for name, content in {"refused": "day,price\n2025-03-01,10\n",
                          "done": "date,open,high,low,close,volume\n" + "\n".join(f"2025-03-{day:02d},10,11,9,10.2,1000" for day in range(3, 29) if date(2025, 3, day).weekday() < 5)}.items():
        form.locator("input[type=file]").set_input_files({"name": f"{name}.csv", "mimeType": "text/csv", "buffer": content.encode()})
        if name == "done":
            form.get_by_role("button", name="Import", exact=True).click()
            expect(form).to_have_count(0)
        else:                                    # the service has looked into the file: what is wrong stands there before anything is imported
            expect(form).to_contain_text("This file cannot be imported yet")
            expect(form.get_by_role("button", name="Import", exact=True)).to_have_attribute("aria-disabled", "true")

        look.look(f"prices-import-{name}")
    look.open("/backtest/data?ticker=SHA:600000")
    look.look("prices-of-a-stock")


def searches(look):
    """找参数: what it is, what it refuses, one and two numbers, several stocks with one that has no prices, methods beside each other, the list."""
    page = look.page
    look.theirs |= STOCKS

    def ask(query, button="Search"):
        look.open(f"/backtest/search?{query}")
        go = page.get_by_role("button", name=button, exact=True).last
        if go.get_attribute("aria-disabled") != "true":
            go.click()
    look.open("/backtest/search")
    look.look("search")
    ask("tickers=SHA:600519&preset=breakout&grid.high_days=abc&grid.low_days=1-2-3/0")
    look.look("search-refused")
    for where, query in {"map": "tickers=US:AAPL&preset=breakout&period=3y&metric=total_return",
                         "line": "tickers=SHA:600519&preset=ma_trend&period=3y&grid.period=20-60/20",
                         "stocks": "tickers=SHA:600519,HKG:00700,SHA:600999&preset=ma_trend&period=3y&metric=sharpe_ratio&grid.period=20,60",
                         "no-money": "tickers=SHA:600519&preset=ma_trend&period=1y&grid.period=20,60&capital=2000"}.items():
        ask(query)
        expect(page.locator("[data-search]")).to_be_visible(timeout=120000)
        page.wait_for_load_state("networkidle")
        unfold(page)
        look.look(f"search-{where}")
    ask("tickers=SHA:600519,HKG:00700&preset=ma_trend&period=3y&grid.period=20", "Start")
    expect(page.locator("[data-spread]")).to_be_visible(timeout=120000)
    look.look("search-one-setting")
    look.open("/backtest/search")
    expect(page.locator("[data-earlier] a").first).to_be_visible(timeout=20000)
    look.look("search-earlier")
    ask("mode=methods&tickers=SHA:600519,HKG:00700&with=ma_trend,rsi_rebound&period=1y", "Compare")
    expect(page.locator("[data-methods]").get_by_role("link", name=re.compile("^Open")).nth(3)).to_be_visible(timeout=120000)
    look.look("search-methods")


def bars(days, *symbols):
    """A CSV of fictional prices."""
    rows, day, dates = ["date,symbol,open,high,low,close,volume"], date(2023, 1, 2), []
    while len(dates) < days:
        if day.weekday() < 5:
            dates.append(day)
        day += timedelta(days=1)
    for number, symbol in enumerate(symbols):
        for index, day in enumerate(dates):
            price = 20 + 3 * math.sin(index / 9 + number) + index / 100
            rows.append(f"{day},{symbol},{price:.2f},{price * 1.01:.2f},{price * .99:.2f},{price * 1.002:.2f},{1000 + index}")
    return "\n".join(rows).encode()


def lab(look):
    """研究工作台: the form, data that is refused and data that is taken, a run and its result, one that fails, the other tabs."""
    page = look.page

    def data(name, content):
        if not page.get_by_role("region", name="Prepare research data").count():
            page.get_by_role("button", name="Add stock prices / CSV").click()
        label(page, "Data source").select_option("csv")
        page.get_by_label("Import a CSV of prices for research").set_input_files({"name": name, "mimeType": "text/csv", "buffer": content})

    def imported(name, content):
        with page.expect_response(re.compile("/api/lab/datasets/import")):
            data(name, content)
        page.wait_for_load_state("networkidle")
        expect(page.get_by_text("Dataset chosen: Imported stock prices")).to_be_visible()

    def finished(status):
        expect(page.locator("#main").get_by_text(re.compile(f"^({status})$")).first).to_be_visible(timeout=60000)
    look.open("/lab")
    expect(label(page, "Question to study")).to_have_value("Does recent price momentum improve the prediction of future returns?", timeout=60000)
    page.get_by_role("button", name="Costs, time split and settings to repeat it").click()
    look.look("lab")
    label(page, "Research template").select_option("volatility")
    look.look("lab-volatility")
    page.get_by_role("button", name="Add stock prices / CSV").click()
    form = page.get_by_role("region", name="Prepare research data")
    label(form, "Stock codes").fill("DEMO")
    form.get_by_role("button", name="Create a dataset from the cache").click()
    look.look("lab-no-cache")
    data("bad.csv", b"date,symbol,open,high,low,close,volume\n2024-01-02,DEMO,inf,10,9,10,1\n")
    expect(form.get_by_text(re.compile("missing, not finite or out of range"))).to_be_visible()
    look.look("lab-data-refused")
    imported("good.csv", bars(420, "SHA:609999", "HKG:09998"))
    page.get_by_role("button", name="Run the manual experiment").click()
    finished("Done")
    expect(page.get_by_role("heading", name="Net value and benchmark in the test period")).to_be_visible()
    unfold(page)
    look.look("lab-result")
    imported("short.csv", bars(90, "609999"))
    page.get_by_role("button", name="Run the manual experiment").click()
    finished("Failed")
    look.look("lab-failed")
    page.get_by_role("tab", name="Past experiments").click()
    look.look("lab-records")
    page.get_by_role("tab", name="Methods and learning").click()
    look.look("lab-methods")
    page.get_by_role("tab", name="Connections and schedules").click()
    page.get_by_role("button", name="Add a connection").click()
    look.look("lab-connection")
    label(page, "Name of the connection").fill("Fictional model")
    label(page, "Name of the model").fill("fictional")
    label(page, "API address (optional)").fill("http://127.0.0.1:9/v1?key=1")
    page.get_by_role("button", name="Save the connection").click()
    expect(page.get_by_text(re.compile("without credentials, a query or a fragment"))).to_be_visible()
    look.look("lab-connection-refused")


def report(number, symbol, company, day, **more):
    text = "## Findings\n\nA fictional sentence.\n\n### A heading\n\nMore fictional words."
    return {"report_id": f"report-{number}", "industry_name": "Example industry", "symbol": symbol, "company_name": company, "title": f"{company} research {day}",
            "summary": "- A fictional summary.", "sections_json": [{"step_id": f"part_{part}", "title": f"Part {part}", "content": text} for part in (1, 2)],
            "charts_json": {"peer_quotes": [{"symbol": "609998", "name": "Example Peer", "price": 12.3, "change_pct": 1.2, "pe": 20, "turnover": 0.8}]},
            "metadata_json": {"quote": {"price": 10.5, "change_pct": -0.8, "open": 10.6, "high": 10.9, "low": 10.4, "prev_close": 10.58, "pe": 18.2, "turnover": 1.1, "amount": 123456789},
                              "evidence_urls": [f"https://example.com/source/{part}" for part in range(9)],
                              "coverage": {"used_items": ["Annual report"], "missing_items": ["Industry figures"], "evidence_url_count": 9}},
            "publish_status": "published", "feishu_doc_url": "https://example.com/fictional", "created_at": f"{day}T08:00:00", **more}


def reports(look):
    """公司研报, an optional extension this browser answers for: the list, its filters, one report with and without its parts."""
    page = look.page
    held = [report(1, "DEMO", "Sample Electronics", "2026-11-12"), report(2, "DEMO", "Sample Electronics", "2026-10-20"),
            report(3, "609999", "Example Technology", "2026-11-10", publish_status="failed", feishu_doc_url=None, metadata_json=None, charts_json=None),
            report(4, "609997", "Example Materials", "2026-06-01", industry_name=None, summary=None, sections_json=[], publish_status=None, feishu_doc_url=None)]

    def status(route):
        answer = route.fetch()
        route.fulfill(response=answer, json={**answer.json(), "features": ["research_reports"]})

    def single(route):
        found = next((item for item in held if item["report_id"] == route.request.url.rsplit("/", 1)[1]), None)
        route.fulfill(**({"json": {"item": {**found, "markdown": "# Title\n\nThe whole fictional text."}}} if found else {"status": 404, "json": {"detail": "x"}}))
    page.route("**/api/app/status", status)
    page.route(re.compile(r"/api/research/reports\?"), lambda route: route.fulfill(json={"items": held}))
    page.route(re.compile(r"/api/research/reports/[^?]+$"), single)
    look.open("/reports")
    expect(page.get_by_text("4 reports · 3 companies")).to_be_visible(timeout=60000)
    look.look("reports")
    page.get_by_role("radio", name="By company").click()
    look.look("reports-by-company")
    page.get_by_role("searchbox", name="Search the reports").fill("nothing like this")
    expect(page.get_by_text("No report matches")).to_be_visible()
    look.look("reports-none")
    for number in (1, 3, 4, 99):
        look.open(f"/reports/report-{number}")
        page.wait_for_timeout(400)
        look.look(f"report-{number}")
        if number == 1 and look.phone:
            page.get_by_role("button", name="Contents", exact=True).click()
            look.look("report-contents")


with ExitStack() as stack:
    out = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="english-tools-", ignore_cleanup_errors=True)))
    jobs = []
    for width in WIDTHS:
        held = out / f"demo-{width}"
        demo(held, now=NOW)
        url = serve(stack, held, app="browser_english_app:app", PYTHONPATH=f"{ROOT / 'dashboard'}:{ROOT / 'tests'}",
                    SETTINGS_SMOKE_MEMORY=str(out / f"memory-{width}.json"), TRACKER_BACKTEST_DIR=str(out / f"backtests-{width}"),
                    TRACKER_STRATEGY_DIR=str(out / f"strategies-{width}"), TRACKER_ALLOW_CUSTOM_STRATEGIES="1", BACKTEST_FIXTURE_REFLECT_SECONDS="1", TRACKER_BRIEF_COMMENTARY="1")
        jobs += [(part, width, url) for part in (returns, trades, briefs, notes, imports, settings, backtests, prices, searches, lab, reports)]
    run(jobs)
