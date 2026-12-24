"""UI kit gallery (/__ui) in a real browser: both themes, dialog focus, sticky header, phone width, the charts
read by mouse, by touch and by keyboard, and tables wider than their panel.

The gallery makes no API calls, so only the Vite dev server runs (the route exists in development builds).
"""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import tempfile
import time
import urllib.request

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
# The tokens' --bg and --up in each theme (src/styles/tokens.css).
BACKGROUND = {"dark": "rgb(11, 14, 19)", "light": "rgb(241, 243, 246)"}
UP = {"dark": "rgb(249, 112, 102)", "light": "rgb(184, 36, 26)"}
DAY = re.compile(r"\d{4}-\d{2}-\d{2} 周[一二三四五]")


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
    # A deadline, not a number of tries: on a loaded machine the backend's imports alone can take tens of seconds.
    deadline = time.monotonic() + seconds
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("Vite exited")
        try:
            opener.open(url, timeout=1).close()
            return
        except OSError:
            time.sleep(.1)
    raise RuntimeError("Vite did not become ready")


def chart(page, title):
    """A chart of the gallery: its frame, the drawing, the sheet over it that takes the pointer and the keys, and
    the day's readout."""
    frame = page.locator("#charts section").filter(has=page.get_by_role("heading", name=title, exact=True)).last
    return frame, frame.locator("svg[role=img]"), frame.get_by_role("slider"), frame.locator("[data-chart-readout]")


def day_of(readout):
    return DAY.search(readout.inner_text()).group(0)


def charts_by_mouse_and_keyboard(page):
    frame, drawing, sheet, readout = chart(page, "收益与回撤")
    drawing.scroll_into_view_if_needed()
    box = drawing.bounding_box()
    # The summary says what the picture shows, with its period and its ends.
    label = drawing.get_attribute("aria-label")
    assert "累计收益率与示例300指数" in label and "最深" in label, label
    assert "左右方向键" in sheet.get_attribute("aria-label")
    expect(readout).to_have_count(0)

    # Mouse: the day under the pointer, both lines, the drawdown and the day's own result; gone when it leaves.
    page.mouse.move(box["x"] + 10, box["y"] + 40)
    expect(readout).to_be_visible()
    first = day_of(readout)
    text = readout.inner_text()
    for name in ("我的组合", "示例300指数", "回撤", "当日盈亏"):
        assert name in text, (name, text)
    page.mouse.move(box["x"] + box["width"] * .8, box["y"] + 40)
    assert day_of(readout) > first
    inside = readout.bounding_box()
    assert inside["x"] >= box["x"] and inside["x"] + inside["width"] <= box["x"] + box["width"] + 1, inside
    page.mouse.move(box["x"] + 40, box["y"] - 60)
    expect(readout).to_have_count(0)

    # A click draws no box around the chart; the keyboard gets its ring.
    ring = "node => getComputedStyle(node).outlineColor"
    page.mouse.click(box["x"] + 300, box["y"] + 40)
    assert sheet.evaluate("node => node === document.activeElement")
    assert sheet.evaluate(ring) == "rgba(0, 0, 0, 0)", sheet.evaluate(ring)
    page.mouse.move(box["x"] + 40, box["y"] - 60)

    # Keyboard: the last day first, then day by day; Home, End, Page Up; Esc stops. A screen reader gets the
    # day with every figure as the value of the slider.
    page.keyboard.press("Tab")
    page.keyboard.press("Shift+Tab")
    assert sheet.evaluate("node => node === document.activeElement")
    page.wait_for_timeout(200)
    assert sheet.evaluate(ring) != "rgba(0, 0, 0, 0)", "the keyboard sees where it is"
    page.keyboard.press("End")
    last = day_of(readout)
    page.keyboard.press("ArrowLeft")
    before = day_of(readout)
    assert before < last, (before, last)
    page.keyboard.press("ArrowRight")
    assert day_of(readout) == last
    page.keyboard.press("ArrowRight")
    assert day_of(readout) == last, "stays on the last day"
    page.keyboard.press("PageUp")
    assert day_of(readout) < before
    page.keyboard.press("Home")
    assert day_of(readout) == first or day_of(readout) < first
    spoken = sheet.get_attribute("aria-valuetext")
    assert day_of(readout) in spoken and "我的组合" in spoken and "回撤" in spoken, spoken
    page.keyboard.press("Escape")
    expect(readout).to_have_count(0)

    # Enter selects the day; another period forgets it.
    page.keyboard.press("End")
    page.keyboard.press("Enter")
    expect(frame).to_contain_text(f"已选 {last.split()[0]}")
    frame.get_by_role("radio", name="1月", exact=True).click()
    expect(frame).to_contain_text("点一天看当天的持仓")
    frame.get_by_role("radio", name="全部", exact=True).click()

    # Between two and six date marks and three or four values, whatever the period.
    for period in ("1月", "3月", "6月", "全部"):
        frame.get_by_role("radio", name=period, exact=True).click()
        marks = frame.locator("svg[role=img] text").all_text_contents()
        dates = [mark for mark in marks if re.fullmatch(r"\d{4}-\d{2}|\d{2}-\d{2}", mark)]
        values = [mark for mark in marks if re.fullmatch(r"[+-]?[\d.]+%", mark)]
        assert 3 <= len(dates) <= 6 and len(set(dates)) == len(dates), (period, marks)
        assert 3 <= len(values) <= 4, (period, marks)

    # Gaps, a flat line, one day, no values: each draws, reads out, and says 不可用 for a missing day.
    _, gaps, gap_sheet, gap_text = chart(page, "有缺口")
    gap_sheet.focus()
    page.keyboard.press("Home")
    for _ in range(16):
        page.keyboard.press("ArrowRight")
    expect(gap_text).to_contain_text("不可用")
    assert "NaN" not in gaps.evaluate("node => node.outerHTML")
    for title in ("一直不变", "只有一天"):
        _, single, single_sheet, single_text = chart(page, title)
        single_sheet.focus()
        page.keyboard.press("End")
        expect(single_text).to_contain_text("1.0325")
        assert "NaN" not in single.evaluate("node => node.outerHTML"), title
    empty, drawing, _, _ = chart(page, "全是空值")
    expect(drawing).to_have_count(0)
    expect(empty).to_contain_text("这段时间没有数据")

    # The live value is one step after the last saved day: read like a day, named, and not a day.
    _, drawing, sheet, readout = chart(page, "净资产")
    assert "盘中 ¥" in drawing.get_attribute("aria-label")
    sheet.focus()
    page.keyboard.press("End")
    expect(readout).to_contain_text("盘中")
    assert DAY.search(readout.inner_text()) is None
    page.keyboard.press("ArrowLeft")
    assert day_of(readout)
    # Steps that are no dates keep their own names, on the axis and in the readout.
    frame, drawing, sheet, readout = chart(page, "参数与收益")
    assert {"5 天", "20 天", "60 天"} <= set(drawing.locator("text").all_text_contents())
    sheet.focus()
    page.keyboard.press("Home")
    expect(readout).to_contain_text("5 天")


def lists_and_figures(page):
    # Parts of a whole: the debt is listed with its value, without a bar, and the others keep their shares.
    shares = page.get_by_role("list", name="仓位")
    debt = shares.get_by_role("listitem").filter(has_text="融资负债")
    expect(debt).to_contain_text("负债，不画占比条")
    expect(debt).to_contain_text("-18.60%")
    assert debt.locator("[style*=width]").count() == 0
    widths = shares.locator("[style*=width]").evaluate_all(
        "nodes => nodes.map(node => node.getBoundingClientRect().width / node.parentElement.getBoundingClientRect().width)")
    assert [round(width, 3) for width in widths] == [.412, .273, .198, .094, .023], widths
    # With a largest single part given, that one fills its line; several added up are grey and fill it at most.
    joined = page.get_by_role("list", name="几项合在一起").locator("[style*=width]")
    widths = joined.evaluate_all(
        "nodes => nodes.map(node => node.getBoundingClientRect().width / node.parentElement.getBoundingClientRect().width)")
    assert [round(width, 2) for width in widths] == [1, .5, 1], widths
    colours = joined.evaluate_all("nodes => nodes.map(node => getComputedStyle(node).backgroundColor)")
    assert colours[0] == colours[1] != colours[2], colours
    # Gains to the right of the middle axis, losses to the left.
    signed = page.get_by_role("list", name="盈亏来源")
    sides = {}
    for name in ("示例控股", "示例科技"):
        bar = signed.get_by_role("listitem").filter(has_text=name).locator("[style*=width]")
        sides[name] = bar.evaluate("""node => { const bar = node.getBoundingClientRect(), row = node.parentElement.getBoundingClientRect()
            return (bar.left + bar.right) / 2 - (row.left + row.right) / 2 }""")
    assert sides["示例控股"] < 0 < sides["示例科技"], sides
    # One row opens into its parts; the last line is the total.
    full = page.get_by_role("list", name="完整的盈亏来源")
    expect(full.get_by_text("现金汇率")).to_be_visible()
    parts = full.get_by_role("button", name=re.compile("^其他"))
    expect(parts).to_have_attribute("aria-expanded", "true")
    parts.click()
    expect(full.get_by_text("现金汇率")).to_have_count(0)
    expect(full.get_by_role("listitem").last).to_contain_text("合计")

    # A rounded figure is a button with every digit behind it; Esc gives the focus back.
    figure = page.locator("#charts").get_by_role("button", name="¥51.471，完整值 ¥51.47083333333333333333333333")
    assert figure.get_attribute("title") == "¥51.47083333333333333333333333"
    figure.click()
    full = page.get_by_role("dialog", name="完整值")
    expect(full.get_by_text("¥51.47083333333333333333333333", exact=True)).to_be_visible()
    full.get_by_role("button", name="复制").click()
    expect(full.get_by_text(re.compile("已复制|已选中"))).to_be_visible()
    page.keyboard.press("Escape")
    expect(full).to_have_count(0)
    assert figure.evaluate("node => node === document.activeElement"), "focus returned to the figure"
    assert page.locator("a button, button button").count() == 0, "no button inside a link or a button"


def row_actions(page):
    """With a mouse the actions take no column and appear on hover and focus, at the end of the names: over no figure."""
    table = page.get_by_role("table", name="持仓")
    expect(table.get_by_role("columnheader", name="操作")).to_have_count(0)
    row = table.locator("tbody tr").filter(has_text="远航能源")
    overlay = row.locator("[data-row-actions]")
    page.mouse.move(5, 5)
    page.wait_for_timeout(200)
    assert overlay.evaluate("node => getComputedStyle(node).opacity") == "0"
    row.hover()
    page.wait_for_timeout(250)
    assert overlay.evaluate("node => getComputedStyle(node).opacity") == "1"
    covered = overlay.evaluate("""node => { const box = node.getBoundingClientRect()
        return [...node.closest('tr').querySelectorAll('td')].filter(cell => getComputedStyle(cell).textAlign === 'right')
          .filter(cell => { const own = cell.getBoundingClientRect(); return own.left < box.right - 1 && own.right > box.left + 1 }).length }""")
    assert covered == 0, covered
    # A row of two lines keeps its second one in sight: a page may have a badge or a button there.
    under = row.get_by_text("SHE:009102").first.bounding_box()
    buttons = overlay.bounding_box()
    assert buttons["y"] + buttons["height"] <= under["y"] + 4, (buttons, under)
    page.mouse.move(5, 5)
    row.get_by_role("button", name="买", exact=True).focus()
    page.keyboard.press("Tab")
    page.wait_for_timeout(250)
    assert overlay.evaluate("node => getComputedStyle(node).opacity") == "1", "shown while the keyboard is in the row"
    # The last data column ends 16 px before the edge, header and cells alike.
    pads = table.evaluate("node => [node.querySelector('thead th:last-child'), node.querySelector('tbody tr td:last-child')].map(cell => getComputedStyle(cell).paddingRight)")
    assert pads == ["16px", "16px"], pads


def wide_tables(page):
    """A table wider than its panel: its buttons are in reach, its names and its header stay, and it says there is more."""
    table = page.get_by_role("table", name="比面板宽的表")
    panel = page.locator("#charts section").filter(has=table).last
    scroller = table.locator("xpath=..")
    room = scroller.evaluate("node => [node.scrollWidth, node.clientWidth]")
    assert room[0] > room[1] + 50, room
    expect(panel.locator("[data-more]")).to_have_count(1)
    expect(table.get_by_role("columnheader", name="来源")).to_have_count(0)
    row = table.locator("tbody tr").nth(3)
    row.scroll_into_view_if_needed()
    page.mouse.wheel(0, 300)
    page.wait_for_timeout(200)
    row = table.locator("tbody tr").nth(8)
    row.hover(position={"x": 20, "y": 10})
    page.wait_for_timeout(250)
    edges = row.locator("[data-row-actions]").evaluate("node => { const a = node.getBoundingClientRect(), b = node.closest('section').getBoundingClientRect(); return [a.left - b.left, b.right - a.right] }")
    assert min(edges) >= 0, edges
    header = table.locator("thead th").first.evaluate("node => node.getBoundingClientRect().top")
    assert abs(header - 48) <= 1 or header > 48, header
    before = row.locator("td").first.evaluate("node => node.getBoundingClientRect().left")
    scroller.evaluate("node => { node.scrollLeft = node.scrollWidth }")
    page.wait_for_timeout(200)
    assert row.locator("td").first.evaluate("node => node.getBoundingClientRect().left") == before, "the names stay"
    expect(panel.locator("[data-more]")).to_have_count(0)
    # Groups open and close from their own header.
    months = page.get_by_role("table", name="每日记录")
    october = months.get_by_role("button", name=re.compile("^2026-10"))
    expect(october).to_have_attribute("aria-expanded", "false")
    expect(months.get_by_text("2026-10-30")).to_have_count(0)
    october.click()
    expect(months.get_by_text("2026-10-30")).to_be_visible()
    october.click()


def charts_by_touch(browser, url, capture, theme):
    context = browser.new_context(viewport={"width": 390, "height": 844}, locale="zh-CN", has_touch=True, is_mobile=True)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url)
    expect(page.get_by_role("heading", name="组件库", exact=True)).to_be_visible(timeout=60000)
    _, drawing, _, readout = chart(page, "收益与回撤")
    drawing.evaluate("node => node.scrollIntoView({block: 'center'})")
    page.wait_for_timeout(300)
    box = drawing.bounding_box()
    touch = context.new_cdp_session(page)

    def finger(kind, x=None, y=None):
        points = [] if x is None else [{"x": x, "y": y}]
        touch.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})

    # The figures stand above the plot, the last day's to begin with: nothing covers the lines, nothing jumps.
    last = day_of(readout)
    above = readout.bounding_box()
    assert above["y"] + above["height"] <= box["y"] + 1, (above, box)
    # A sideways drag reads day by day, and the day stays readable after the finger lifts.
    y = box["y"] + 80
    finger("touchStart", box["x"] + 60, y)
    page.wait_for_timeout(50)
    seen = [day_of(readout)]
    for step in range(1, 9):
        finger("touchMove", box["x"] + 60 + step * 20, y)
        page.wait_for_timeout(30)
        seen.append(day_of(readout))
    assert seen == sorted(seen) and len(set(seen)) >= 6 and seen[-1] < last, seen
    finger("touchEnd")
    page.wait_for_timeout(100)
    assert day_of(readout) == seen[-1]
    assert drawing.bounding_box() == box, "the plot stays where it is"
    room = readout.bounding_box()
    assert room["x"] >= 0 and room["x"] + room["width"] <= 390, room
    if capture:
        page.screenshot(path=str(Path(capture) / f"ui-chart-touch-{theme}.png"))
    # A touch elsewhere puts it away. An up or down drag scrolls the page and reads nothing.
    page.get_by_role("heading", name="收益与回撤", exact=True).tap()
    expect(readout).to_contain_text(last)
    top = page.evaluate("window.scrollY")
    finger("touchStart", box["x"] + 120, y + 60)
    for step in range(1, 11):
        finger("touchMove", box["x"] + 120, y + 60 - step * 20)
        page.wait_for_timeout(20)
    finger("touchEnd")
    page.wait_for_timeout(400)
    assert page.evaluate("window.scrollY") > top + 60, "the page scrolls through the chart"
    assert day_of(readout) == last
    # Fields are 16 px, so the phone does not zoom; row actions are always there.
    sizes = page.evaluate("[...document.querySelectorAll('input:not([type=checkbox]),select,textarea')].map(node => getComputedStyle(node).fontSize)")
    assert set(sizes) == {"16px"}, set(sizes)
    assert not errors, errors
    context.close()


with ExitStack() as stack:
    out = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="ui-browser-")))
    frontend_port = port()
    env = {**os.environ, "FRONTEND_PORT": str(frontend_port), "BACKEND_PORT": str(port())}
    log = stack.enter_context((out / "vite.log").open("w"))
    frontend = subprocess.Popen(["node", "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--strictPort"],
                                cwd=ROOT / "dashboard/frontend", env=env, stdout=log, stderr=log)
    stack.callback(stop, frontend)
    ready(f"http://127.0.0.1:{frontend_port}", frontend)
    capture = os.environ.get("TRACKER_SCREENSHOT_DIR")
    results = {}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE"),
                                              headless=True, args=["--no-sandbox"])
        for theme in ("dark", "light"):
            page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="zh-CN")
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("console", lambda message: errors.append(f"console: {message.text}") if message.type == "error" else None)
            page.goto(f"http://127.0.0.1:{frontend_port}/__ui?theme={theme}")
            expect(page.get_by_role("heading", name="组件库", exact=True)).to_be_visible(timeout=60000)

            # The theme comes from data-theme and the tokens follow it.
            assert page.evaluate("document.documentElement.dataset.theme") == theme
            assert page.locator("main").evaluate("node => getComputedStyle(node.parentElement).backgroundColor") == BACKGROUND[theme]
            assert page.locator("main .text-up").first.evaluate("node => getComputedStyle(node).color") == UP[theme]

            charts_by_mouse_and_keyboard(page)
            lists_and_figures(page)
            row_actions(page)
            wide_tables(page)

            # Dialog: focus moves inside, Esc closes it, focus returns to the button that opened it.
            trigger = page.get_by_role("button", name="在对话框中打开", exact=True)
            trigger.click()
            dialog = page.get_by_role("dialog", name="记一笔")
            expect(dialog).to_be_visible()
            assert page.evaluate("document.activeElement.closest('dialog') !== null"), "focus is inside the dialog"
            page.keyboard.press("Escape")
            expect(dialog).to_be_hidden()
            assert trigger.evaluate("node => node === document.activeElement"), "focus returned to the trigger"
            assert page.evaluate("document.documentElement.style.overflow") == "", "page scroll unlocked"
            # Once something was typed, Esc and the close button ask; Esc on the question keeps the form, also the
            # second Esc in a row, on which a browser closes a dialog by itself.
            trigger.click()
            dialog.get_by_label("备注").fill("分批")
            question = dialog.get_by_role("alert").filter(has_text="放弃已填内容？")
            page.keyboard.press("Escape")
            expect(question).to_be_visible()
            page.keyboard.press("Escape")
            expect(question).to_have_count(0)
            expect(dialog.get_by_label("备注")).to_have_value("分批")
            expect(dialog.get_by_label("备注")).to_be_focused()
            dialog.get_by_role("button", name="关闭", exact=True).click()
            dialog.get_by_role("button", name="放弃", exact=True).click()
            expect(dialog).to_be_hidden()

            # A folded panel shows its key figure and nothing else; its bar of several parts is grey.
            fold = page.get_by_role("button", name="收起的一节", exact=True)
            expect(page.get_by_text("最大回撤 -20.68%", exact=True)).to_be_visible()
            expect(page.get_by_text("换行处不留圆点")).to_have_count(0)
            fold.click()
            expect(page.get_by_text("换行处不留圆点")).to_be_visible()
            fold.click()
            expect(page.get_by_text("换行处不留圆点")).to_have_count(0)

            # A label points at its control even when the control brings its own id (directly or nested):
            # clicking the label focuses it and the control is named by it.
            controls = page.locator("#controls")
            for label, control_id in (("外部编号", "gallery-external-id"), ("委托编号", "gallery-nested-id"),
                                      ("成交编号", "gallery-wrapped-id")):
                named = controls.get_by_label(label, exact=True)
                expect(named).to_have_attribute("id", control_id)
                controls.locator("label", has_text=label).click()
                assert page.evaluate("document.activeElement.id") == control_id, label
            # A custom wrapper with its own id around a control without one: the label still reaches the
            # control inside, and the wrapper's id is not handed to it as well (ids stay unique).
            controls.locator("label", has_text="合同编号").click()
            assert page.evaluate("document.activeElement.tagName === 'INPUT' && !!document.activeElement.closest('#gallery-row-b')"), \
                "the label focuses the input inside the wrapper"
            assert page.evaluate("document.querySelectorAll('[id=\"gallery-row-b\"]').length") == 1
            expect(controls.get_by_label("合同编号", exact=True)).to_have_attribute("placeholder", "选填")

            # A number field reads one convention: a pasted decimal comma is refused with the reason, and the
            # value stays what it was (never 123); a thousands separator in its place is accepted.
            form = page.locator("#form")
            price = form.get_by_label("价格")   # the label reads "价格*" (required)
            expect(price).to_have_value("168.20")
            price.fill("1,23")
            expect(price).to_have_value("168.20")
            expect(price).to_have_attribute("aria-invalid", "true")
            expect(form.get_by_role("alert").filter(has_text="未接受“1,23”")).to_be_visible()
            price.fill("1,234.5")
            expect(price).to_have_value("1234.5")
            expect(form.get_by_text("未接受“1,23”", exact=False)).to_have_count(0)

            # A disabled button explains why, and stays focusable.
            blocked = page.get_by_role("button", name="确认入账", exact=True).first
            assert blocked.get_attribute("aria-disabled") == "true"
            reason = page.locator(f"[id='{blocked.get_attribute('aria-describedby')}']")
            assert reason.text_content() == "演示模式只读"

            # Toasts land in the polite live region.
            page.get_by_role("button", name="成功提示", exact=True).click()
            expect(page.get_by_role("region", name="通知").get_by_text("已入账 1 笔 · 版本 12")).to_be_visible()

            # Sticky header: scroll the ledger table's top out of view; its header stays under the 48 px bar.
            table = page.get_by_role("table", name="账本流水")
            top = table.evaluate("node => node.getBoundingClientRect().top + window.scrollY")
            page.evaluate("y => window.scrollTo(0, y)", top + 300)
            page.wait_for_timeout(100)
            assert table.evaluate("node => node.getBoundingClientRect().top") < 0, "table top scrolled away"
            header_top = table.locator("thead th").first.evaluate("node => node.getBoundingClientRect().top")
            assert abs(header_top - 48) <= 1, header_top
            # Numeric columns are right-aligned with tabular figures.
            amount = table.locator("tbody td:nth-child(7)").first
            assert amount.evaluate("node => getComputedStyle(node).textAlign") == "right"
            assert "tabular-nums" in amount.evaluate("node => getComputedStyle(node).fontVariantNumeric")
            page.evaluate("window.scrollTo(0, 0)")
            if capture:
                Path(capture).mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(Path(capture) / f"ui-gallery-{theme}.png"), full_page=True)

            # Phone width: nothing overflows sideways and holdings become cards.
            page.set_viewport_size({"width": 390, "height": 844})
            page.wait_for_timeout(300)
            widths = page.evaluate("[document.documentElement.scrollWidth, document.body.scrollWidth]")
            assert max(widths) <= 390, widths
            expect(page.get_by_role("list", name="持仓")).to_be_visible()
            if capture:
                page.screenshot(path=str(Path(capture) / f"ui-gallery-{theme}-mobile.png"), full_page=True)

            assert not errors, errors
            page.close()
            charts_by_touch(browser, f"http://127.0.0.1:{frontend_port}/__ui?theme={theme}", capture, theme)
            results[theme] = "passed"
        browser.close()
    print(json.dumps({"themes": results, "dialog_focus": "returned", "sticky_header": "passed",
                      "charts": "mouse, keyboard, touch", "mobile_width": 390,
                      "page_errors": []}))
