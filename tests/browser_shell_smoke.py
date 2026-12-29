"""The app shell in a real browser, on the disposable demo: navigation at every width, the pages outside it,
the optional reports part, page titles, the search and the header's fit.

Checks: exactly one navigation per section name at 390, 900, 1280 and 1440 px; at 1440x900 the whole sidebar
shows without scrolling and leaves the space above its foot free; a stock's page is marked under 行情 (under 回测
in research-only mode); 公司研报 is listed only when the backend says it has it, and its address waits while that
is not known; 收益与回撤 is two taps away on a phone; the header holds eight-digit totals at 1280 px; no page is
wider than the window. A page whose file is gone after an update reloads the app once, then says so and leaves the
rest working, and never reloads over an open dialog. Going back from a stock returns to the same place on 今日 and
行情. The bell counts warnings and critical notices, shows information as a dot, opens what a notice is about and
refuses addresses outside the app. Set TRACKER_SCREENSHOT_DIR to keep screenshots.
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

ROOT = Path(__file__).resolve().parents[1]
SCHEME = "light" if os.environ.get("TRACKER_SCREENSHOT_THEME") == "light" else "dark"
SECTIONS = {
    "今日": ["收益与回撤"],
    "行情": ["自选", "财务报表", "提醒"],
    "账本": ["流水", "持仓与成本", "导入"],
    "计划与复盘": ["今日简报", "计划", "笔记"],
    "研究": ["回测", "持仓研判", "交易复盘", "逐笔实验", "工作台"],
}
DAY = "2026-11-17"  # the demo is made for this day, whatever day the smoke runs on
WIDTHS = {390: 844, 900: 900, 1280: 800, 1440: 900}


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


def no_sideways_scroll(page, where):
    """Neither the window nor the page area is wider than it shows."""
    page.wait_for_timeout(200)
    window, area = page.evaluate("""(() => {
      const main = document.getElementById('main')
      return [document.documentElement.scrollWidth - innerWidth, main.scrollWidth - main.clientWidth]
    })()""")
    assert window <= 0 and area <= 0, (where, window, area)


# The header's visible controls, left to right: none may start before the one before it ends, or leave the bar.
HEADER_FIT = """(() => {
  const bar = document.querySelector('header')
  const box = bar.getBoundingClientRect()
  const shown = (el) => el.getClientRects().length > 0 && getComputedStyle(el).position !== 'absolute'
  const parts = [...bar.children].flatMap((group) => [...group.children]).filter(shown).map((el) => {
    const r = el.getBoundingClientRect()
    return { text: el.innerText.replace(/\\s+/g, ' ').slice(0, 40), left: r.left, right: r.right, cut: el.scrollWidth - el.clientWidth }
  }).filter((part) => part.right > part.left)
  const problems = []
  parts.forEach((part, i) => {
    if (i && part.left < parts[i - 1].right - 0.5) problems.push([parts[i - 1].text, part.text])
    if (part.left < box.left || part.right > box.right + 0.5) problems.push(['outside', part.text])
  })
  const title = bar.querySelector('p')
  if (title && title.scrollWidth > title.clientWidth) problems.push(['cut', title.innerText])
  return { problems, overflow: bar.scrollWidth - bar.clientWidth, parts: parts.map((part) => part.text) }
})()"""

with ExitStack() as stack:
    out = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="shell-browser-")))
    portfolio = out / "portfolio"
    subprocess.run([sys.executable, str(ROOT / "engine/scripts/create_demo.py"), "--output", str(portfolio), "--ledger",
                    "--today", DAY], check=True, stdout=subprocess.DEVNULL)
    backend_port, frontend_port = port(), port()
    base_env = {**os.environ, "PORTFOLIO_DIR": str(portfolio), "TRACKER_CONFIG_FILE": str(out / "config.json"),
                "TRACKER_LAB_DIR": str(out / "lab"), "TRACKER_BACKTEST_DIR": str(out / "backtest"), "TRACKER_QUOTE_SOURCE": "fake",
                "TRACKER_NAME_LOOKUP": "0", "PYTHONPATH": str(ROOT / "dashboard"), "BACKEND_PORT": str(backend_port),
                "FRONTEND_PORT": str(frontend_port)}
    log = stack.enter_context((out / "preview.log").open("w"))
    capture = Path(os.environ["TRACKER_SCREENSHOT_DIR"]) if os.environ.get("TRACKER_SCREENSHOT_DIR") else None
    if capture:
        capture.mkdir(parents=True, exist_ok=True)

    def backend(**mode):
        env = {**base_env, "TRACKER_DEMO_MODE": "0", "TRACKER_LAB_ONLY": "0", **mode}
        process = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.main:app", "--app-dir", str(ROOT / "dashboard"),
                                    "--host", "127.0.0.1", "--port", str(backend_port)], cwd=out, env=env, stdout=log, stderr=log)
        stack.callback(stop, process)
        ready(f"http://127.0.0.1:{backend_port}/health", process)
        return process

    server = backend(TRACKER_DEMO_MODE="1")
    frontend = subprocess.Popen(["node", "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--strictPort"],
                                cwd=ROOT / "dashboard/frontend", env=base_env, stdout=log, stderr=log)
    stack.callback(stop, frontend)
    ready(f"http://127.0.0.1:{frontend_port}", frontend)
    url = f"http://127.0.0.1:{frontend_port}"
    results, errors = {}, []

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(viewport={"width": 1440, "height": 900}, locale="zh-CN", color_scheme=SCHEME)
        page = context.new_page()
        page.set_default_timeout(20000)
        page.on("pageerror", lambda error: errors.append(str(error)))

        def shot(name):
            if capture:
                page.screenshot(path=str(capture / f"{name}.png"))

        def main_nav():
            return page.get_by_role("navigation", name="主导航", exact=True)

        def section_nav(name):
            return page.get_by_role("navigation", name=name, exact=True)

        # The reports extension is optional: the browser answers for it, and for a status that cannot be read.
        status = {"features": None, "broken": False}

        def app_status(route):
            if status["broken"]:
                route.fulfill(status=503, json={"detail": "测试：状态读不到"})
                return
            answer = route.fetch()
            body = answer.json()
            if status["features"] is not None:
                body["features"] = status["features"]
            route.fulfill(response=answer, json=body)

        page.route("**/api/app/status", app_status)

        # -- one navigation per section name, at every width -----------------------------------------
        page.goto(url + "/ledger")
        expect(main_nav()).to_be_visible(timeout=60000)
        for width, height in WIDTHS.items():
            page.set_viewport_size({"width": width, "height": height})
            page.goto(url + "/ledger")
            expect(section_nav("账本").get_by_role("link", name="流水", exact=True)).to_have_attribute("aria-current", "page")
            expect(main_nav()).to_have_count(1)
            for name, pages in SECTIONS.items():
                listed = width >= 1280 or name == "账本"
                expect(section_nav(name)).to_have_count(1 if listed else 0)
                if listed:
                    assert section_nav(name).get_by_role("link").all_inner_texts() == pages, (width, name)
            expect(section_nav("设置")).to_have_count(0)
            header = page.get_by_role("banner").locator("p").first
            expect(header).to_have_text("流水" if width >= 1280 else "账本")
            no_sideways_scroll(page, f"ledger {width}")
            shot(f"shell-{width}")
        results["one_navigation"] = "passed"

        # -- the sidebar fits, and its foot leaves room for a host page's own button ------------------
        page.set_viewport_size({"width": 1440, "height": 900})
        status["features"] = ["research_reports"]
        page.goto(url + "/")
        expect(section_nav("研究").get_by_role("link")).to_have_text(["回测", "持仓研判", "交易复盘", "公司研报", "逐笔实验", "工作台"])
        fit = page.evaluate("""(() => {
          const nav = document.querySelector('aside nav')
          const list = nav.firstElementChild
          const rows = [...list.querySelectorAll('a')].map((link) => link.getBoundingClientRect().bottom)
          return { scroll: list.scrollHeight - list.clientHeight, last: Math.max(...rows), free: innerHeight - 64 - 48 }
        })()""")
        assert fit["scroll"] <= 0 and fit["last"] <= fit["free"], fit
        current = page.locator("aside nav [aria-current]")
        expect(current).to_have_text(["今日"])
        # A window too low for the list: it scrolls by itself, and the open page's entry is in sight.
        page.set_viewport_size({"width": 1280, "height": 560})
        page.goto(url + "/lab")
        expect(current).to_have_text(["工作台"])
        page.wait_for_function("""(() => {
          const row = document.querySelector('aside nav [aria-current]').getBoundingClientRect()
          const list = document.querySelector('aside nav').firstElementChild.getBoundingClientRect()
          return row.top >= list.top && row.bottom <= list.bottom
        })()""", timeout=5000)
        # Bringing the entry into sight does not move the place the keyboard starts from: Tab begins at 跳到正文.
        focused = "document.activeElement.innerText || document.activeElement.id || document.activeElement.tagName"
        page.keyboard.press("Tab")
        assert page.evaluate(focused).strip() == "跳到正文", page.evaluate(focused)
        skip = page.get_by_role("button", name="跳到正文").bounding_box()
        assert skip["x"] >= 0 and skip["y"] >= 0 and skip["width"] > 40, skip
        page.keyboard.press("Enter")
        assert page.evaluate("document.activeElement.id") == "main"
        page.set_viewport_size({"width": 1440, "height": 900})
        results["sidebar_fits"] = "passed"
        # A link on the page leads to a page: the keyboard goes on in it. One in the sidebar keeps its place there.
        page.goto(url + "/")
        page.locator("main a[href^='/backtest?']").first.focus()
        page.keyboard.press("Enter")
        expect(page).to_have_url(re.compile("/backtest"))
        page.wait_for_function("document.activeElement.id === 'main'", timeout=5000)
        assert page.locator("#main").get_attribute("aria-label"), "the page's name"
        link = main_nav().get_by_role("link", name="账本", exact=True)
        link.focus()
        page.keyboard.press("Enter")
        expect(page).to_have_url(re.compile("/ledger"))
        assert link.evaluate("node => node === document.activeElement")
        results["keyboard"] = "passed"

        # -- one mark at a time; a stock is marked under 行情 and names the tab -------------------------
        page.goto(url + "/tracker")
        expect(current).to_have_text(["收益与回撤"])
        expect(page).to_have_title("收益与回撤 · 今日 · 交易助手")
        page.goto(url + "/stock?ticker=SHA:DEMO")
        expect(current).to_have_text(["自选"])
        expect(current).to_have_attribute("aria-current", "true")
        expect(page).to_have_title(re.compile(r"^(?!股票).+ · 行情 · 交易助手$"))
        page.goto(url + "/stock")
        expect(page).to_have_title("股票 · 行情 · 交易助手")
        page.set_viewport_size({"width": 900, "height": 900})
        expect(main_nav().get_by_role("link", name="行情", exact=True)).to_have_attribute("aria-current", "page")
        results["marks_and_titles"] = "passed"

        # -- the search opens the stock's page ---------------------------------------------------------
        page.set_viewport_size({"width": 1440, "height": 900})
        page.goto(url + "/plans")
        field = page.get_by_role("combobox", name="搜索代码 / 名称")
        field.fill("SHA:DEMO")
        expect(page.get_by_role("option").first).to_be_visible()
        field.press("Enter")
        expect(page).to_have_url(f"{url}/stock?ticker=SHA:DEMO")
        expect(field).to_have_value("")
        results["search"] = "passed"

        # -- 公司研报: listed when present; its address waits while unknown, and leaves only when absent ---
        for path in ("/reports", "/reports/report-00000001"):
            page.goto(url + path)
            expect(current).to_have_text(["公司研报"])
            assert page.url == url + path
        # A page opened while the status cannot be read: it waits, and is not sent away.
        status["broken"] = True
        page.goto(url + "/reports?q=demo")
        expect(page.get_by_text("无法确认运行模式", exact=True)).to_be_visible(timeout=30000)
        expect(page.locator("main [aria-busy=true]")).to_have_text("正在加载…")
        assert page.url == url + "/reports?q=demo", page.url
        expect(main_nav().get_by_role("link", name="公司研报")).to_have_count(0)
        status.update(broken=False, features=None)
        page.get_by_role("button", name="重试").first.click()
        expect(page).to_have_url(f"{url}/", timeout=30000)
        page.goto(url + "/reports/report-00000001")
        expect(page).to_have_url(f"{url}/", timeout=30000)
        expect(main_nav().get_by_role("link", name="公司研报")).to_have_count(0)
        results["reports_part"] = "passed"

        # -- the header holds eight-digit totals at 1280 px, on the page with the longest title -------------
        def large_totals(route):
            answer = route.fetch()
            body = answer.json()
            body["totals"].update(total_cny="87654321.12", day_pnl_cny="-12345678.91", quality="estimated")
            route.fulfill(response=answer, json=body)

        page.route("**/api/today*", large_totals)
        for width in (1280, 1366, 1440, 1024, 768, 390):
            page.set_viewport_size({"width": width, "height": 800})
            page.goto(url + "/tracker")
            expect(page.get_by_role("banner").get_by_role("button", name=re.compile("^待确认"))).to_be_visible()
            if width >= 1280:
                expect(page.get_by_role("banner").get_by_text("总资产", exact=True)).to_be_visible()
            page.wait_for_timeout(200)
            header = page.evaluate(HEADER_FIT)
            assert header["overflow"] <= 0 and not header["problems"], (width, header)
            shot(f"header-{width}")
        # The page asks again by itself: an answer being rewritten at this moment is finished first.
        page.unroute_all(behavior="wait")
        page.route("**/api/app/status", app_status)
        results["header_fits"] = "passed"

        # -- back from a stock: the same place on the page it was opened from; a link starts at the top ---------
        page.set_viewport_size({"width": 1440, "height": 700})
        scroll_top = "Math.round(document.getElementById('main').scrollTop)"
        for path in ("/", "/market"):
            page.goto(url + path)
            link = page.locator("main a[href^='/stock?ticker=']").last
            expect(link).to_be_visible(timeout=30000)
            page.wait_for_timeout(800)
            page.evaluate("(() => { const m = document.getElementById('main'); m.scrollTop = Math.min(420, m.scrollHeight - m.clientHeight) })()")
            page.wait_for_timeout(200)
            left_at = page.evaluate(scroll_top)
            assert left_at > 60, (path, left_at, "the page is too short to prove anything")
            link.evaluate("node => node.click()")
            expect(page).to_have_url(re.compile("/stock"))
            expect(page.get_by_role("heading", level=1)).to_be_visible()
            page.wait_for_timeout(300)
            assert page.evaluate(scroll_top) == 0, (path, "a page opened by a link starts at its top")
            page.go_back()
            expect(page).to_have_url(re.compile(re.escape(url + path) + r"(\?.*)?$"))
            page.wait_for_function(f"Math.abs(document.getElementById('main').scrollTop - {left_at}) <= 1", timeout=5000)
            page.wait_for_timeout(1200)    # nothing that arrives later moves it again
            assert abs(page.evaluate(scroll_top) - left_at) <= 1, (path, left_at, page.evaluate(scroll_top))
            page.go_forward()
            expect(page).to_have_url(re.compile("/stock"))
            page.wait_for_timeout(300)
            assert page.evaluate(scroll_top) == 0
        results["scroll_restored"] = "passed"

        # -- a page whose file is slow: the click shows at once, in the navigation, the header and the page area --------
        slow = []
        notes_file = re.compile(r".*/src/pages/review/Notes\.tsx.*")
        page.goto(url + "/plans")
        expect(current).to_have_text(["计划"])
        page.route(notes_file, lambda route: slow.append(route))
        main_nav().get_by_role("link", name="笔记", exact=True).click()
        expect(current).to_have_text(["笔记"], timeout=2000)
        expect(page.locator("header p").first).to_have_text("笔记")
        expect(page.locator("main [aria-busy=true]")).to_have_text("正在加载…")
        # Another page can be opened meanwhile, and the slow one arrives when it does.
        main_nav().get_by_role("link", name="提醒", exact=True).click()
        expect(page.get_by_role("main", name="提醒")).to_be_visible()
        page.go_back()
        expect(current).to_have_text(["笔记"])
        assert slow, "the page's file was not asked for"
        for route in slow:
            route.continue_()
        page.unroute(notes_file)
        expect(page.locator("main [aria-busy=true]")).to_have_count(0)
        expect(page.get_by_role("main", name="笔记")).to_contain_text("笔记")
        results["slow_page"] = "passed"

        # -- an outdated page: one reload by itself, then the message; the rest of the app goes on ---------------
        page.set_viewport_size({"width": 1440, "height": 900})
        page.goto(url + "/")
        expect(current).to_have_text(["今日"])
        chunk = "**/src/pages/review/Notes.tsx*"
        loads = []
        page.on("request", lambda request: loads.append(request.url) if request.is_navigation_request() else None)
        before = len(errors)
        page.route(chunk, lambda route: route.abort())
        section_nav("计划与复盘").get_by_role("link", name="笔记", exact=True).click()
        outdated = page.get_by_role("heading", name="已有新版本，请刷新")
        expect(outdated).to_be_visible(timeout=30000)
        assert loads == [f"{url}/notes"], loads      # reloaded once, on the page that was asked for
        page.wait_for_timeout(1500)
        assert len(loads) == 1, loads                # and not again, although it still fails
        shot("outdated")
        main_nav().get_by_role("link", name="今日", exact=True).click()
        expect(page.get_by_role("table", name="持仓")).to_be_visible(timeout=30000)
        page.get_by_role("banner").get_by_role("button", name="助手").click()
        expect(page.get_by_role("complementary", name="助手").get_by_role("textbox").first).to_be_visible(timeout=30000)
        section_nav("计划与复盘").get_by_role("link", name="笔记", exact=True).click()
        expect(outdated).to_be_visible()
        expect(page.get_by_role("complementary", name="助手").get_by_role("textbox").first).to_be_visible()
        assert len(loads) == 1, loads
        page.get_by_role("button", name="关闭助手").first.click()
        # Beside the page (not over it) Escape closes it too, from inside it only.
        page.get_by_role("banner").get_by_role("button", name="助手").click()
        dock = page.get_by_role("complementary", name="助手")
        dock.get_by_role("textbox").first.focus()
        page.keyboard.press("Escape")
        expect(dock.get_by_role("textbox")).to_have_count(0)
        # Another update much later (nothing noted in this tab), but a dialog is open: it stays, and no reload.
        main_nav().get_by_role("link", name="今日", exact=True).click()
        expect(page.get_by_role("table", name="持仓")).to_be_visible(timeout=30000)
        page.evaluate("sessionStorage.clear()")
        page.keyboard.press("?")
        keys = page.locator("dialog[open]")
        expect(keys).to_have_count(1)
        page.go_back()
        expect(page).to_have_url(f"{url}/notes")
        expect(page.get_by_text("已有新版本，请刷新")).to_have_count(1)
        page.wait_for_timeout(1500)
        expect(keys).to_have_count(1)
        assert len(loads) == 1, loads
        page.keyboard.press("Escape")
        # The new build is there: 刷新 opens the page.
        page.unroute(chunk)
        page.get_by_role("button", name="刷新", exact=True).click()
        expect(page.get_by_label("投资逻辑 / 本次复盘结论")).to_be_visible(timeout=30000)
        assert len(loads) == 2, loads
        # React reports an error it caught to the console as well: only the blocked file may be in them.
        assert all("dynamically imported module" in error for error in errors[before:]), errors[before:]
        del errors[before:]
        results["outdated_page"] = "passed"

        # -- the bell: a dot for information, a number for warnings, a row opens what it is about ------------------
        inbox = {"items": [], "seq": 0}

        def notice(kind, level, title, **data):
            inbox["seq"] += 1
            inbox["items"].insert(0, {"seq": inbox["seq"], "kind": kind, "level": level, "title": title, "body": f"{title}的正文。" * 12,
                                      "data": data, "created_at": f"{DAY}T0{inbox['seq'] % 9}:00:00+00:00", "read_at": None})

        def notifications(route):
            asked = route.request.url
            unread = {level: sum(1 for item in inbox["items"] if item["level"] == level) for level in ("info", "warning", "critical")}
            items = [] if "after=" in asked or "before=" in asked else inbox["items"][:20]
            route.fulfill(json={"items": items, "unread": sum(unread.values()), "unread_by_level": unread, "last_seq": inbox["seq"]})

        writes = []
        page.on("request", lambda request: writes.append(request.url) if request.method != "GET" and "/notifications" in request.url else None)
        page.route("**/api/notifications*", notifications)
        for index in range(48):
            notice("routine.postmarket", "info", f"盘后简报 {index}", href="/review?date=2026-11-13", trading_date="2026-11-13")
        page.goto(url + "/")
        bell = page.get_by_role("banner").get_by_role("button", name=re.compile("^通知"))
        expect(bell).to_have_accessible_name("通知，48 条未读")
        expect(bell).to_have_text("")
        expect(bell.locator("[data-bell-dot]")).to_be_visible()
        shot("bell-dot")
        notice("something.new", "info", "站外地址", href="https://example.invalid/", link="//example.invalid/x")
        notice("alert", "critical", "止损提醒：示例宽基 SHA:DEMO", ticker="SHA:DEMO", link="/alerts")
        page.reload()
        expect(bell).to_have_accessible_name("通知，50 条未读，其中 1 条需要留意")
        expect(bell).to_have_text("1")
        expect(bell.locator("[data-bell-dot]")).to_have_count(0)
        bell.click()
        panel = page.get_by_role("dialog", name="通知列表")
        # A notice that names an address outside the app is no link: a click opens its text.
        expect(panel.get_by_role("link", name="站外地址")).to_have_count(0)
        outside = panel.get_by_role("listitem").filter(has_text="站外地址")
        text = outside.locator("p").first
        clamped = text.bounding_box()["height"]
        assert clamped <= 44, clamped            # two lines
        outside.get_by_role("button", name="展开").click()
        expect(outside.get_by_role("button", name="收起")).to_be_visible()
        assert text.bounding_box()["height"] > clamped
        shot("bell-list")
        panel.get_by_role("link", name="止损提醒：示例宽基 SHA:DEMO").click()
        expect(page).to_have_url(f"{url}/stock?ticker=SHA:DEMO")
        expect(panel).to_be_hidden()
        page.set_viewport_size({"width": 390, "height": 844})
        bell.click()
        sheet = page.get_by_role("dialog", name="通知")
        expect(sheet).to_be_visible()
        page.wait_for_timeout(400)
        box = sheet.bounding_box()
        assert box["width"] >= 389 and box["height"] >= 843, box
        shot("bell-phone")
        sheet.get_by_role("link", name="盘后简报 47").click()
        expect(page).to_have_url(f"{url}/review?date=2026-11-13")
        expect(sheet).to_be_hidden()
        assert writes == [], "the demo marks nothing read"
        page.unroute("**/api/notifications*")
        results["bell"] = "passed"

        # -- phones: 收益与回撤 in two taps; every new page fits ------------------------------------------
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(url + "/plans")
        main_nav().get_by_role("button", name="更多").click()
        more = page.get_by_role("navigation", name="更多页面")
        expect(more.get_by_role("link")).to_have_text(["收益与回撤", "财务报表", "提醒", "流水", "持仓与成本", "导入", "今日简报", "计划", "笔记",
                                                       "回测", "持仓研判", "交易复盘", "逐笔实验", "工作台", "设置"])
        expect(more.locator("[aria-current]")).to_have_text(["计划"])
        shot("more-390")
        more.get_by_role("link", name="收益与回撤").click()
        expect(page).to_have_url(f"{url}/tracker")
        expect(more).to_be_hidden()
        expect(section_nav("今日").get_by_role("link")).to_have_text(["今日", "收益与回撤"])
        for path in ("/trades", "/stock?ticker=SHA:DEMO", "/stock"):
            page.goto(url + path)
            expect(page.get_by_role("heading", level=1)).to_be_visible()
            no_sideways_scroll(page, path)
        results["phone"] = "passed"
        stop(server)

        # -- research-only mode: starts at 工作台; a stock is marked under 回测 ------------------------------
        server = backend(TRACKER_LAB_ONLY="1")
        page.set_viewport_size({"width": 1440, "height": 900})
        page.goto(url + "/")
        expect(page).to_have_url(f"{url}/lab", timeout=30000)
        assert main_nav().get_by_role("link").all_inner_texts() == ["研究", "回测", "工作台", "设置"]
        page.goto(url + "/stock?ticker=SHA:DEMO")
        expect(current).to_have_text(["回测"])
        page.goto(url + "/trades")
        expect(page).to_have_url(f"{url}/lab")
        main_nav().get_by_role("link", name="回测", exact=True).click()
        expect(page).to_have_url(f"{url}/backtest")
        main_nav().get_by_role("link", name="研究", exact=True).click()
        expect(page).to_have_url(f"{url}/lab")
        page.set_viewport_size({"width": 390, "height": 844})
        expect(main_nav().get_by_role("link")).to_have_text(["研究", "设置"])
        expect(main_nav().get_by_role("button")).to_have_count(0)
        results["lab_mode"] = "passed"

        assert not errors, errors
        browser.close()
    print(json.dumps({**results, "screenshots": str(capture) if capture else None, "page_errors": errors}, ensure_ascii=False))
