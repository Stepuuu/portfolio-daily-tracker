"""An isolated portfolio and a real browser, API, training queue and model download.

Run from the repo root with the dashboard dependencies and Playwright installed:
    python tests/browser_microstructure_smoke.py
"""
from contextlib import ExitStack
import json
from math import isclose
from pathlib import Path
import tempfile

from playwright.sync_api import expect, sync_playwright

from browser_rule_check_smoke import SIDEWAYS, start_app


def exercise(page, url):
    def button(text):
        return page.get_by_role("button", name=text, exact=True)

    def download(text):
        with page.expect_download() as event:
            page.get_by_role("link", name=text, exact=True).click()
        return event.value.path().read_bytes()

    page.goto(url + "/microstructure")
    expect(button("用示例训练")).to_be_visible()
    assert page.evaluate(SIDEWAYS) <= 1
    csv = download("下载模板")
    assert csv.startswith(b"ticker,timestamp,event,side,price,size,bid,ask")
    button("用示例训练").click()
    tape = page.locator("[data-micro-tape]")
    expect(tape).to_contain_text("合成示例")
    tape.locator("summary").click()
    expect(tape.locator("tbody tr").first).to_be_visible()
    assert page.evaluate(SIDEWAYS) <= 1
    expect(page.get_by_role("link", name="导出模型")).to_be_visible(timeout=120_000)
    model = json.loads(download("导出模型"))
    assert model["model"] == "sequence" and "embedding" in model["weights"]
    assert model["ticker"] == "DEMO" and model["synthetic"]
    assert page.evaluate(SIDEWAYS) <= 1

    with page.expect_response("**/runs/*/predict") as prediction:
        button("预测最新一笔").click()
    assert prediction.value.ok
    result = prediction.value.json()
    assert result["ticker"] == model["ticker"]
    assert isclose(sum(result["probabilities"]), 1, abs_tol=1e-6)
    assert result["probabilities"][result["direction"]] == max(result["probabilities"])

    # A second file has a vendor-specific column name and a different symbol.
    page.set_viewport_size({"width": 1280, "height": 800})
    button("导入 CSV").click()
    dialog = page.get_by_role("dialog")
    source = dialog.locator('input[type="file"]')
    source.set_input_files({"name": "bad.csv", "mimeType": "text/csv", "buffer": b"ticker,ticker\nX,X\n"})
    expect(button("确认导入")).to_be_disabled()
    minimal = b"\n".join(b",".join(row.split(b",")[:8]) for row in csv.splitlines())
    source.set_input_files({
        "name": "vendor.csv", "mimeType": "text/csv",
        "buffer": minimal.replace(b"ticker,", b"vendor_symbol,", 1).replace(b"DEMO,", b"EXAMPLE,"),
    })
    dialog.locator("select").first.select_option("vendor_symbol")
    button("确认导入").click()
    expect(tape).to_contain_text("EXAMPLE")
    expect(tape).to_contain_text("未提供买一量")
    page.get_by_role("radio", name="线性模型").click()
    horizon = page.get_by_label("预测步长")
    horizon.fill("1")
    expect(button("开始训练")).to_be_disabled()
    horizon.fill("12")
    button("开始训练").click()
    expect(page.get_by_role("link", name="导出模型")).to_be_visible(timeout=120_000)
    linear = json.loads(download("导出模型"))
    assert linear["model"] == "linear" and linear["ticker"] == "EXAMPLE"
    assert linear["params"]["horizon"] == 12
    page.reload()
    expect(tape).to_contain_text("EXAMPLE")
    button("训练记录").click()
    expect(dialog.get_by_role("button", name="查看")).to_have_count(2)
    dialog.get_by_role("button", name="查看").last.click()
    expect(tape).to_contain_text("DEMO")
    assert json.loads(download("导出模型")) == model
    assert page.evaluate(SIDEWAYS) <= 1

    page.evaluate("localStorage.setItem('pdt.language', 'en')")
    page.set_viewport_size({"width": 375, "height": 812})
    page.reload()
    expect(tape).to_contain_text("EXAMPLE")
    expect(tape).to_contain_text("Bid and ask sizes are missing")
    expect(page.get_by_role("link", name="Export model")).to_be_visible()
    page.get_by_text("View time splits, loss and confusion matrix", exact=True).click()
    expect(page.get_by_role("heading", name="Test set confusion matrix")).to_be_visible()
    assert page.evaluate(SIDEWAYS) <= 1


def main():
    errors = []
    with ExitStack() as stack:
        out = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="microstructure-")))
        url = start_app(stack, out)
        expect.set_options(timeout=20_000)
        playwright = stack.enter_context(sync_playwright())
        browser = playwright.chromium.launch()
        stack.callback(browser.close)
        page = browser.new_page(locale="zh-CN", viewport={"width": 375, "height": 812}, has_touch=True)
        page.add_init_script("if (!localStorage.getItem('pdt.language')) localStorage.setItem('pdt.language', 'zh')")
        page.on("pageerror", lambda error: errors.append(str(error)))
        exercise(page, url)
        assert not errors, errors
    print("microstructure browser: ok")


if __name__ == "__main__":
    main()
