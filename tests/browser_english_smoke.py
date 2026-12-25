"""The English interface in a real browser, on the demo with English names (``create_demo.py --language en``).

A browser that asks for English gets it on the first visit; 中文 is one click away, kept over a reload, and a Chinese
browser starts in Chinese. Every page that has been translated, and what opens on it (an entry of every kind, its
preview and refusal, alerts, a plan, the pending proposal, notifications, the search, the first run), is looked at at
1440 and 390 px: no Chinese character is left in a text, a title or a label, nothing is wider than the window, and
no button, link or heading is cut (stock names and notes, which are cut on purpose, have a title). The
other pages are in browser_english_tools_smoke.py. Names of parts as arguments (``pages assistant``) run only these. Set TRACKER_SCREENSHOT_DIR to keep screenshots.
"""
import base64
from contextlib import ExitStack
from pathlib import Path
import re
import tempfile

from playwright.sync_api import expect

from english_look import WIDTHS, demo, label, run, serve, set_time

PAGES = {
    "today": "/", "watchlist": "/market", "stock": "/stock?ticker=SHA:DEMO", "stock-us": "/stock?ticker=NASDAQ:DEMO",
    "index": "/stock?ticker=SHA:000300", "alerts": "/alerts", "entries": "/ledger", "positions": "/ledger/positions",
    "plans": "/plans", "plan": "/plans?plan=2", "not-found": "/nowhere",
    **{f"setup-{step}": f"/setup?step={step}" for step in ("welcome", "account", "fees", "market", "ai", "done")},
}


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
    review = page.get_by_role("dialog", name="Review and book")
    # An estimated fee, then a price taken from the quote: the review says where each comes from.
    label(form, "Stock").fill("SHA:603999")
    label(form, "Stock").press("Tab")
    label(form, "Quantity").fill("100")
    label(form, "Price").fill("12")
    expect(form.get_by_text(re.compile("^Estimated from"))).to_be_visible()
    form.get_by_role("button", name="Preview", exact=True).click()
    expect(review.get_by_text(re.compile("^Fee estimated: from the"))).to_be_visible()
    look.look("entry-fee-review")
    review.get_by_role("button", name="Back to the form", exact=True).click()
    label(form, "Stock").fill("SHA:DEMO")
    label(form, "Stock").press("Tab")
    label(form, "Quantity").fill("10")       # both windows book from the same cash
    form.get_by_role("button", name="Use the current price", exact=True).click()
    label(form, "Fee").fill("5")
    look.look("entry-filled")
    form.get_by_role("button", name="Preview", exact=True).click()
    expect(review.get_by_text(re.compile("^Price from the current quote: Simulated quotes "))).to_be_visible()
    expect(review.get_by_role("button", name="Confirm and book", exact=True)).to_be_enabled()
    look.look("entry-review")
    if look.phone:
        return
    review.get_by_role("button", name="Confirm and book", exact=True).click()
    expect(page.get_by_role("region", name="Notifications").get_by_text(re.compile(r"^1 entry booked"))).to_be_visible()
    look.look("entry-booked")
    booked = page.request.get(f"{look.url}/api/ledger/events").json()["events"]
    assert any("〔价格取自现价：模拟行情 " in (event.get("note") or "") for event in booked), "stored in Chinese"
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


def assistant(look):
    """The assistant without a model: its answers are made here, with what the code says about failures and history."""
    page = look.page
    asked = []

    def message(route):
        asked.append(route.request.headers.get("x-tracker-language"))
        if "fail" in (route.request.post_data or ""):
            route.fulfill(status=429, json={"detail": "The model limits the number of requests (429). Try again later"})
        else:
            route.fulfill(status=200, headers={"Content-Type": "text/event-stream"}, body='data: "Sample is at **CNY 60.00**."\n\ndata: [DONE]\n\n')
    day = {"timestamp": "2026-11-16T10:05:00", "user": "How is Sample?", "assistant": "It is at CNY 59.60.", "images_count": 2, "image_paths": []}
    page.route("**/api/chat/message", message)
    page.route("**/api/chat/extract", lambda route: route.fulfill(json={"response": ""}))
    page.route("**/api/chat/history", lambda route: route.fulfill(json={"message": ""}))
    page.route("**/api/chat/conversations", lambda route: route.fulfill(json={"conversations": [
        {"date": "2026-11-16", "file": "chat_2026-11-16.jsonl", "size": 2048}, {"date": "2026-11-13", "file": "chat_2026-11-13.jsonl", "size": 90}]}))
    page.route("**/api/chat/conversations/2026-11-16", lambda route: route.fulfill(json={"date": "2026-11-16", "turns": [day]}))
    page.route("**/api/chat/conversations/2026-11-13", lambda route: route.fulfill(json={"date": "2026-11-13", "turns": []}))
    page.route("**/api/chat/conversations/2026-11-16/load", lambda route: route.fulfill(status=503, json={"detail": "The assistant has not started yet"}))
    look.open("/")
    page.get_by_role("button", name="Assistant", exact=True).first.click()
    dock = page.get_by_role("complementary", name="Assistant")
    expect(dock.get_by_text("Ask the assistant")).to_be_visible()
    look.look("assistant-empty")
    dock.locator("input[type=file]").set_input_files({"name": "holdings.png", "mimeType": "image/png", "buffer": base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")})
    expect(dock.get_by_role("button", name="Remove the picture holdings.png")).to_be_visible()
    look.look("assistant-picture")
    dock.get_by_role("button", name="Remove the picture holdings.png").click()
    for words, answer in (("How is Sample?", "CNY 60.00"), ("fail", "The request failed: The model limits")):
        dock.get_by_placeholder("Write a message…").fill(words)
        dock.get_by_role("button", name="Send").click()
        expect(dock.get_by_text(answer)).to_be_visible()
    assert asked == ["en", "en"], "a streamed question names the language of the page"
    look.look("assistant-answers")
    said = []
    page.once("dialog", lambda dialog: (said.append(dialog.message), dialog.dismiss()))
    dock.get_by_role("button", name="New", exact=True).click()
    assert said and said[0].startswith("Start a new conversation?"), said
    dock.get_by_role("button", name="History", exact=True).click()
    history = page.get_by_role("dialog", name="Conversations")
    look.look("assistant-days")
    history.get_by_role("button", name=re.compile("November 16, 2026")).click()
    expect(history.get_by_text("CNY 59.60")).to_be_visible()
    look.look("assistant-day")
    history.get_by_role("button", name="Continue it").click()
    expect(page.get_by_text("This conversation could not be continued: The assistant has not started yet")).to_be_visible()
    look.look("assistant-refused")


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


with ExitStack() as stack:
    out = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="english-browser-")))
    held, fresh = out / "demo", out / "fresh"
    demo(held)
    fresh.mkdir()
    set_time(held, fresh)
    urls = [serve(stack, directory) for directory in (held, fresh)]
    run([(part, width, urls[part is first_run]) for part in (pages, shell, entry, alerts, plan, assistant, first_run) for width in WIDTHS]
        + [(choice, 1440, urls[0]), (chinese_browser, 390, urls[0], "zh-CN")])
