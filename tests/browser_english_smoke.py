"""The English interface in a real browser, on the demo with English names (``create_demo.py --language en``).

A browser that asks for English gets it on the first visit; 中文 is one click away, kept over a reload, and a Chinese
browser starts in Chinese. Every page that has been translated, and what opens on it (an entry of every kind, its
preview and refusal, alerts, a plan, the pending proposal, notifications, the search, the first run), is looked at at
1440 and 390 px: no Chinese character is left in a text, a title or a label, nothing is wider than the window, and
no button, link or heading is cut (stock names and notes, which are cut on purpose, have a title). A page not
translated yet says so. Set TRACKER_SCREENSHOT_DIR to keep screenshots.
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
import time
import urllib.request

from playwright.sync_api import expect, sync_playwright

from runner_date import create_demo_argv

ROOT = Path(__file__).resolve().parents[1]
SCHEME = "light" if os.environ.get("TRACKER_SCREENSHOT_THEME") == "light" else "dark"
NOW = "2026-11-17T10:32:05+08:00"   # a Tuesday, A-share morning session
WIDTHS = {1440: 900, 390: 844}
PAGES = {
    "today": "/", "watchlist": "/market", "stock": "/stock?ticker=SHA:DEMO", "stock-us": "/stock?ticker=NASDAQ:DEMO",
    "index": "/stock?ticker=SHA:000300", "alerts": "/alerts", "entries": "/ledger", "positions": "/ledger/positions",
    "plans": "/plans", "plan": "/plans?plan=2", "not-found": "/nowhere",
    **{f"setup-{step}": f"/setup?step={step}" for step in ("welcome", "account", "fees", "market", "ai", "done")},
}
CHINESE_ONLY = {"brief": "/review", "notes": "/notes", "import": "/ledger/import", "settings": "/settings/about"}
# What is left in Chinese, and what does not fit. 中文 on the switch and parts marked lang="zh-CN" are meant to be.
LOOK = r"""() => {
  const chinese = /[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]/
  const shown = (node) => { const box = node.getBoundingClientRect(); return box.width > 0 && box.height > 0 && getComputedStyle(node).visibility !== 'hidden' }
  const meant = (node) => node.closest('[lang="zh-CN"]')
  const found = []
  const texts = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
  for (let text; (text = texts.nextNode());) {
    const node = text.parentElement
    if (chinese.test(text.data) && node && !meant(node) && !['SCRIPT', 'STYLE'].includes(node.tagName)) found.push('Chinese text: ' + text.data.trim())
  }
  for (const node of document.querySelectorAll('*')) for (const name of ['aria-label', 'title', 'placeholder', 'alt', 'aria-description']) {
    const value = node.getAttribute(name)
    if (value && chinese.test(value) && !meant(node)) found.push(`Chinese ${name}: ${value}`)
  }
  if (chinese.test(document.title)) found.push('Chinese page title: ' + document.title)
  const main = document.getElementById('main')
  for (const area of [document.documentElement, main]) if (area && area.scrollWidth > area.clientWidth) found.push(`${area.tagName} is ${area.scrollWidth} px wide in ${area.clientWidth}`)
  for (const node of document.querySelectorAll('button, a, [role=tab], [role=radio], [role=menuitemradio], label, h1, h2, h3, dt, dd, legend')) {
    if (!shown(node) || node.clientWidth < 3 || node.closest('.sr-only')) continue
    const cut = [node, ...node.querySelectorAll('*')].find((part) => part.clientWidth > 2 && part.scrollWidth > part.clientWidth + 1
      && ['hidden', 'clip'].includes(getComputedStyle(part).overflowX) && !part.closest('.sr-only'))
    const text = node.textContent.trim()
    if (cut && !node.closest('[title]') && !node.querySelector('[title]') && !text.includes('Sample') && !text.startsWith('Demo data')) found.push(`cut: ${node.tagName} "${text.slice(0, 60)}"`)
    const box = node.getBoundingClientRect()
    if (box.right > innerWidth + 1 && !node.closest('table, [class*=overflow-x-auto], [class*=overflow-auto]')) found.push(`outside: ${node.tagName} "${text.slice(0, 60)}"`)
  }
  return [...new Set(found)]
}"""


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


def label(scope, name):
    """The field labelled ``name``; a required field's label ends with an asterisk the screen reader skips."""
    return scope.get_by_label(re.compile("^" + re.escape(name) + r"\s*\*?$"))


class Look:
    """One window; ``look(where)`` keeps what is wrong, so that one run names every place."""

    def __init__(self, browser, url, width, locale="en-US"):
        self.url, self.width, self.phone, self.wrong, self.looked = url, width, width < 600, [], 0
        context = browser.new_context(viewport={"width": width, "height": WIDTHS[width]}, locale=locale, color_scheme=SCHEME,
                                      timezone_id="Asia/Shanghai", reduced_motion="reduce", has_touch=self.phone, is_mobile=self.phone)
        self.page = context.new_page()
        self.page.set_default_timeout(10000)
        self.page.on("pageerror", lambda error: self.wrong.append(f"script error: {error}"))

    def open(self, path):
        self.page.goto(self.url + path)
        self.page.wait_for_load_state("networkidle")

    def look(self, where):
        self.page.wait_for_timeout(250)
        self.looked += 1
        self.wrong += [f"{self.width} {where}: {found}" for found in self.page.evaluate(LOOK)]
        if CAPTURE:
            self.page.screenshot(path=str(CAPTURE / f"en-{where}-{self.width}.png"))

    def popups(self, where):
        """Everything on the page that explains or lists more: opened, looked at, closed again."""
        buttons = self.page.locator("#main").get_by_role("button", name=re.compile("^(How it is calculated|How the totals are made|More|More actions.*)$"))
        for index in range(min(buttons.count(), 6)):
            if buttons.nth(index).is_visible() and buttons.nth(index).get_attribute("aria-disabled") != "true":
                buttons.nth(index).click()
                self.look(f"{where}-open-{index}")
                self.page.keyboard.press("Escape")


def entry(look):
    """记一笔: every kind's form and what it says about missing values; on the wide window one is booked and reversed."""
    page = look.page
    look.open("/ledger")
    page.get_by_role("main").get_by_role("button", name="Record an entry").click()
    form = page.get_by_role("dialog", name="Record an entry")
    for kind in ("Buy", "Sell", "Dividend", "Deposit", "Withdrawal"):
        form.get_by_role("radio", name=kind, exact=True).click()
        form.get_by_role("button", name="Preview", exact=True).click()
        look.look(f"entry-{kind.lower()}")
    form.get_by_role("button", name=re.compile("[Mm]ore types")).click()
    kinds = page.get_by_role("menuitemradio")
    names = kinds.all_inner_texts()
    look.look("entry-kinds")
    page.keyboard.press("Escape")
    for name in names:
        form.get_by_role("button", name=re.compile("[Mm]ore types")).click()
        kinds.filter(has_text=re.compile("^" + re.escape(name) + "$")).click()
        form.get_by_role("button", name="Preview", exact=True).click()
        look.look("entry-" + re.sub(r"\W+", "-", name.lower()))
    form.get_by_role("radio", name="Buy", exact=True).click()
    label(form, "Stock").fill("SHA:DEMO")
    label(form, "Stock").press("Tab")
    label(form, "Quantity").fill("100")
    label(form, "Price").fill("12")          # both windows book from the same cash
    label(form, "Fee").fill("5")
    look.look("entry-filled")
    form.get_by_role("button", name="Preview", exact=True).click()
    review = page.get_by_role("dialog", name="Review and book")
    expect(review.get_by_role("button", name="Confirm and book", exact=True)).to_be_enabled()
    look.look("entry-review")
    if look.phone:
        return
    review.get_by_role("button", name="Confirm and book", exact=True).click()
    expect(page.get_by_role("region", name="Notifications").get_by_text(re.compile(r"^1 entry booked"))).to_be_visible()
    look.look("entry-booked")
    row = page.get_by_role("row").filter(has_text="2026-11-17").first
    row.hover()
    row.get_by_role("button", name=re.compile("^Reverse")).first.click()
    look.look("entry-reverse")


def alerts(look):
    page = look.page
    look.open("/alerts")
    page.get_by_role("button", name="New alert").first.click()
    form = page.get_by_role("dialog", name="New alert")
    look.look("alert-empty")
    label(form, "Stock").fill("SHA:DEMO")
    label(form, "Stock").press("Tab")
    for kind in form.get_by_role("radio").all():
        kind.click()
        look.look("alert-" + re.sub(r"\W+", "-", kind.inner_text().strip().lower()))
    form.get_by_role("button", name=re.compile("^(Save|Create|Add)")).first.click()
    look.look("alert-refused")


def plan(look):
    page = look.page
    look.open("/plans")
    page.get_by_role("button", name="New plan").first.click()
    form = page.get_by_role("dialog").first
    form.get_by_role("button", name="Save draft").click()
    look.look("plan-refused")
    label(form, "Stock").fill("NASDAQ:DEMO")
    label(form, "Stock").press("Tab")
    for name, value in {"Entry, from": "100", "Entry, to": "104", "Stop-loss": "92", "Target": "125"}.items():
        label(form, name).fill(value)
    label(form, "Why buy it").fill("A fictional reason.")
    label(form, "What would show I am wrong").fill("A fictional condition.")
    look.look("plan-filled")
    if look.phone:
        return
    form.get_by_role("button", name="Save and start").click()
    expect(page.get_by_role("dialog", name="The plan is active")).to_be_visible()
    look.look("plan-active")


def shell(look):
    """The pending proposal, the notifications, the search and, on a phone, the drawer with every page."""
    page = look.page
    look.open("/")
    look.popups("today")
    page.get_by_role("banner").get_by_role("button", name=re.compile("^Notifications")).click()
    look.look("notifications")
    page.keyboard.press("Escape")
    page.get_by_role("banner").get_by_role("button", name=re.compile(r"^\d+ pending$")).click()
    look.look("pending")
    page.keyboard.press("Escape")
    page.keyboard.press("Control+k")
    look.look("search")
    page.keyboard.type("Sample")
    look.look("search-results")
    page.keyboard.press("Escape")            # the results, then the search
    page.keyboard.press("Escape")
    page.keyboard.press("?")
    look.look("shortcuts")
    page.keyboard.press("Escape")
    if look.phone:
        page.get_by_role("button", name="More", exact=True).last.click()
        look.look("drawer")


def first_run(look):
    page = look.page
    look.open("/")
    look.look("first-visit")
    look.open("/setup")
    page.get_by_role("button", name=re.compile("^Start from scratch")).click()
    look.look("first-account")
    form = page.get_by_role("region", name="New account")
    label(form, "Name of the account").fill(f"Account {look.width}")
    form.get_by_role("button", name="Preview", exact=True).click()
    look.look("first-refused")
    label(form, "Opening date").fill("2026-11-14")
    label(form, "CNY opening cash").fill("20000")
    label(form, "Contributed capital (CNY)").fill("20000")
    form.get_by_role("button", name="Preview", exact=True).click()
    expect(page.get_by_role("button", name="Confirm and book")).to_be_enabled()
    look.look("first-review")
    if look.phone:
        return
    page.get_by_role("button", name="Confirm and book").click()
    expect(page.get_by_text("This step is done")).to_be_visible()
    look.look("first-booked")


def choice(look):
    """中文 is one click away and is kept; the settings go back to the browser's language."""
    page = look.page
    look.open("/")
    expect(page.locator("html")).to_have_attribute("lang", "en")
    expect(page).to_have_title(re.compile("^Today"))
    page.get_by_role("banner").get_by_role("button", name="切换到中文").click()
    expect(page.locator("html")).to_have_attribute("lang", "zh-CN")
    page.reload()
    expect(page).to_have_title(re.compile("^今日"))
    page.goto(look.url + "/settings/about")
    page.get_by_role("radiogroup", name="语言").get_by_role("radio", name="跟随浏览器").click()
    expect(page.locator("html")).to_have_attribute("lang", "en")
    for where, path in CHINESE_ONLY.items():
        look.open(path)
        expect(page.get_by_text("This page is in Chinese only for now.")).to_be_visible()


def pages(look):
    for where, path in PAGES.items():
        look.open(path)
        look.look(where)
        if where not in ("today", "not-found"):
            look.popups(where)
        assert where == "not-found" or not look.page.get_by_text("Page not found").count(), path


def chinese_browser(look):
    look.open("/")
    expect(look.page).to_have_title(re.compile("^今日"))
    expect(look.page.get_by_role("heading", name="持仓", exact=True)).to_be_visible()


CAPTURE = Path(os.environ["TRACKER_SCREENSHOT_DIR"]) if os.environ.get("TRACKER_SCREENSHOT_DIR") else None


def run(part, width, url):
    """What is wrong in one part, by name; a part that cannot go on is one more thing wrong."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE"),
                                             headless=True, args=["--no-sandbox"])
        try:
            look = Look(browser, url, width, "zh-CN" if part is chinese_browser else "en-US")
            try:
                part(look)
            except Exception as error:   # noqa: BLE001  reported with the others, and the run fails
                look.wrong.append(f"{width} {part.__name__}: {str(error)[:700]}")
                if CAPTURE:
                    look.page.screenshot(path=str(CAPTURE / f"en-failed-{part.__name__}-{width}.png"))
            return look.wrong, look.looked
        finally:
            browser.close()


with ExitStack() as stack:
    out = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="english-browser-")))
    demo, fresh = out / "demo", out / "fresh"
    subprocess.run(create_demo_argv("--output", str(demo), "--ledger", "--language", "en", "--today", NOW[:10]),
                   check=True, stdout=subprocess.DEVNULL)
    script = json.loads((demo / "fake_quotes.json").read_text(encoding="utf-8"))
    fresh.mkdir()
    for directory in (demo, fresh):
        (directory / "fake_quotes.json").write_text(json.dumps({**script, "now": NOW}, ensure_ascii=False), encoding="utf-8")
    if CAPTURE:
        CAPTURE.mkdir(parents=True, exist_ok=True)
    urls = []
    for directory in (demo, fresh):
        backend_port, frontend_port = port(), port()
        env = {**os.environ, "PORTFOLIO_DIR": str(directory), "TRACKER_CONFIG_FILE": str(out / f"{directory.name}.json"),
               "TRACKER_LAB_DIR": str(out / f"{directory.name}-lab"), "TRACKER_QUOTE_SOURCE": "fake", "TRACKER_DEMO_MODE": "0",
               "TRACKER_LAB_ONLY": "0", "TRACKER_ALERTS_ENABLED": "0", "PYTHONPATH": str(ROOT / "dashboard"),
               "BACKEND_PORT": str(backend_port), "FRONTEND_PORT": str(frontend_port)}
        backend = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.main:app", "--port", str(backend_port), "--log-level", "warning"],
                                   cwd=ROOT / "dashboard", env=env)
        stack.callback(stop, backend)
        frontend = subprocess.Popen(["node", "node_modules/vite/bin/vite.js"], cwd=ROOT / "dashboard" / "frontend", env=env)
        stack.callback(stop, frontend)
        ready(f"http://127.0.0.1:{backend_port}/health", backend)
        ready(f"http://127.0.0.1:{frontend_port}", frontend)
        urls.append(f"http://127.0.0.1:{frontend_port}")
    jobs = [(part, width, urls[part is first_run]) for part in (pages, shell, entry, alerts, plan, first_run) for width in WIDTHS]
    jobs += [(choice, 1440, urls[0]), (chinese_browser, 390, urls[0])]
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda job: run(*job), jobs))
    problems = [problem for wrong, _ in results for problem in wrong]
    assert not problems, "\n" + "\n".join(problems)
    print(json.dumps({"looked_at": sum(looked for _, looked in results), "language": "passed"}))
