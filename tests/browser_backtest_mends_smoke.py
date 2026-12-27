"""Every button that offers a mend is pressed, with the real service: it leads to a run that has the mend.

The prices are invented and there is no network (browser_backtest_offline_app). 600010 gave a new share for each old one, so its forward-adjusted
prices are half as high before that day; nobody knows the dividends of SMOK, whose price is a third in one day.

* 改用真实价格 on a finished result: a rule with a fixed price, own code that runs on forward-adjusted prices by itself, and a text that was never saved. The
  request says the real prices, the new result was made with them, and the same doubt does not come back.
* A refused run: 改成 ¥… for a capital that buys no lot; 先不算分红和拆股 where nobody knows the dividends. What that leads to is refused for the fall; no
  button leads back to the first refusal. The fall is confirmed on 看数据, and the run is made.
* The same remedy in the bar of 测策略, in a search and on 写策略.
Set TRACKER_SCREENSHOT_DIR to keep screenshots.
"""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import random
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dashboard"))          # before tests/, which has a folder of the same name as the package

from playwright.sync_api import expect, sync_playwright   # noqa: E402

from datetime import datetime   # noqa: E402
from zoneinfo import ZoneInfo   # noqa: E402

from backtesting.data.repository import last_settled_session   # noqa: E402
from backtesting.data.sessions import expected_sessions   # noqa: E402
from runner_date import create_demo_argv   # noqa: E402

SPLIT, FALLS = "SHA:600010", "US:SMOK"
CHEAP = {"version": 2, "name": "便宜就买", "position_pct": 100, "exits": [{"rule": "compare", "left": {"indicator": "close"}, "op": "<", "right": {"indicator": "sma", "period": 20}}]}
OWN = '''from backtesting.write import *


class Cheap(Strategy):
    名称 = "记住买价"

    def init(self):
        self.ma = self.I.sma(20)
        self.paid = 0.0

    def next(self):
        price = self.data.close
        if not self.position and price < LEVEL and price > self.ma:
            self.buy()
            self.paid = price
        elif self.position and (price > self.paid * 1.1 or price < self.ma):
            self.close()
'''


OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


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


def ask(url, body=None, kind="application/json"):
    data = body if isinstance(body, bytes) else None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, headers={"Content-Type": kind} if data is not None else {})
    try:
        with OPENER.open(request, timeout=60) as answer:
            return json.loads(answer.read() or "null")
    except urllib.error.HTTPError as exc:
        raise AssertionError(f"{url}: {exc.code} {exc.read().decode()[:400]}") from None


def ready(url, process, seconds=120):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"{url}: process exited")
        try:
            OPENER.open(url, timeout=1).close()
            return
        except OSError:
            time.sleep(.1)
    raise RuntimeError(f"{url} did not become ready")


def sessions(market="CN", years=4):
    now = datetime.now(ZoneInfo("Asia/Shanghai" if market == "CN" else "America/New_York"))
    last = last_settled_session(market, now.date(), now)
    return [f"{day:%Y-%m-%d}" for day in expected_sessions(market, last.replace(year=last.year - years, day=min(last.day, 28)), last)]


def invented(days, seed, begin=30.0, step=None):
    """CSV of a stock that does not exist. ``step``: (place, factor) of one opening that is that many times the close before."""
    dice, close, rows = random.Random(seed), begin, ["date,open,high,low,close,volume"]
    for at, day in enumerate(days):
        close *= step[1] if step and at == step[0] else 1
        opened, drift = close * (1 + dice.gauss(0, 0.004)), 0.0014 if at // 70 % 2 else -0.0008
        ended = close * (1 + max(-0.05, min(0.05, dice.gauss(drift, 0.014))))
        opened, ended = round(opened, 2), round(ended, 2)
        rows.append(f"{day},{opened},{round(max(opened, ended) * (1 + dice.random() * 0.006), 2)},{round(min(opened, ended) * (1 - dice.random() * 0.006), 2)},{ended},{100 * dice.randint(30000, 90000)}")
        close = ended
    return "\n".join(rows) + "\n"


class Desk:
    def __init__(self, browser, url, api, errors, capture):
        self.url, self.api, self.capture = url, f"{api}/api/backtest", capture
        self.page = browser.new_context(viewport={"width": 1440, "height": 900}, locale="zh-CN", color_scheme="light").new_page()
        self.page.set_default_timeout(30000)
        self.page.on("pageerror", lambda error: errors.append(str(error)))

    def go(self, path):
        self.page.goto(self.url + path)
        expect(self.page.get_by_role("navigation", name="回测的五个地方")).to_be_visible(timeout=90000)
        return self.page

    def shot(self, name):
        if self.capture:
            self.page.wait_for_timeout(300)
            self.page.screenshot(path=str(self.capture / f"{name}.png"))

    def bring(self, ticker, text):
        mark = uuid.uuid4().hex
        parts = "".join(f'--{mark}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n' for name, value in (("symbol", ticker), ("adjust", "")))
        body = f'{parts}--{mark}\r\nContent-Disposition: form-data; name="file"; filename="prices.csv"\r\nContent-Type: text/csv\r\n\r\n{text}\r\n--{mark}--\r\n'.encode()
        return ask(f"{self.api}/data/import-csv", body, f"multipart/form-data; boundary={mark}")

    def run(self, body):
        """A run made without the page, when it and its checks are over."""
        made = ask(f"{self.api}/runs", body)["run_id"]
        return made, self.over(made)

    def over(self, run_id, seconds=120):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            state = ask(f"{self.api}/runs/{run_id}?view=page")
            if state["status"] in ("failed", "cancelled") or state["status"] == "completed" and (state.get("checks") or {}).get("state") not in ("waiting", "running"):
                return state
            time.sleep(.3)
        raise AssertionError(f"{run_id} is not over")

    def press(self, name, at=None):
        """Presses the button and follows the run it begins: (what was asked, how it ended)."""
        before = self.page.url
        with self.page.expect_request(lambda request: request.method == "POST" and request.url.endswith("/api/backtest/runs")) as sent:
            (at or self.page).get_by_role("button", name=name, exact=True).click()
        self.page.wait_for_url(lambda address: "/backtest/runs/" in address and address != before)
        return sent.value.post_data_json, self.over(self.page.url.rsplit("/", 1)[1])


def lookahead(state):
    return next(check for check in state["result"]["trust"]["checks"] if check["id"] == "lookahead")


def real_prices(desk, what, body):
    """A finished result that the level of its adjusted prices makes useless, and its button."""
    run_id, state = desk.run(body)
    assert state["status"] == "completed" and state["result"]["price_mode"] == "qfq", state.get("error")
    found = lookahead(state)
    assert found["status"] in ("bad", "warn") and found["fix"]["set"] == {"adjust": "real"}, found
    page = desk.go(f"/backtest/runs/{run_id}")
    panel = page.get_by_role("region", name="检查结果")
    expect(panel.get_by_role("button", name="改用真实价格", exact=True)).to_be_visible(timeout=60000)
    desk.shot(f"{what}-before")
    asked, now = desk.press("改用真实价格", panel)
    assert asked["adjust"] == "real" and asked["replaces"] == run_id, asked
    for key in ("preset", "strategy", "rule", "code", "ticker", "period", "capital", "params"):
        assert asked.get(key) == (body.get(key) if key != "strategy" else body.get(key)), (key, asked)
    assert now["status"] == "completed" and now["result"]["price_mode"] == "real", now.get("error")
    assert not lookahead(now).get("fix"), lookahead(now)
    expect(page.locator("[data-linked-chart=ready]")).to_be_visible(timeout=60000)
    expect(page.get_by_role("region", name="检查结果").get_by_role("button", name="改用真实价格")).to_have_count(0)
    # The prices, and the fixed rate of a run whose request named no cost model.
    expect(page.locator("[data-chip=settings]")).to_contain_text("2 项改过")
    desk.shot(f"{what}-after")


def a_lot(desk):
    """A capital that buys no lot: refused by the service with the amount that would do."""
    run_id, state = desk.run({"ticker": SPLIT, "preset": "ma_trend", "period": "3y", "capital": 1000})
    fix = state["error"]["fix"]
    page = desk.go(f"/backtest/runs/{run_id}")
    expect(page.locator("[data-run-failed=lot]")).to_be_visible(timeout=60000)
    asked, now = desk.press(f"{fix['label']}，并运行")
    assert asked["capital"] == fix["set"]["capital"] and now["status"] == "completed", (asked, now.get("error"))
    # The same in the bar before a run: the note's button changes the capital, and 运行 is free again.
    page.locator("[data-chip=capital]").click()
    page.get_by_role("textbox", name="本金").or_(page.get_by_role("spinbutton", name="本金")).fill("1000")
    page.keyboard.press("Escape")
    page.get_by_role("button", name=fix["label"], exact=True).click()
    asked, now = desk.press("运行")
    assert asked["capital"] == fix["set"]["capital"] and now["status"] == "completed", asked


def no_circle(desk, day):
    """Nobody knows the dividends; without them its price is a third one day. The second refusal does not send back to the first."""
    run_id, state = desk.run({"ticker": FALLS, "preset": "buy_and_hold", "period": "3y"})
    assert state["error"]["fix"]["set"] == {"adjust": "none"}, state
    page = desk.go(f"/backtest/runs/{run_id}")
    asked, now = desk.press("先不算分红和拆股，并运行")
    assert asked["adjust"] == "none" and now["status"] == "failed" and day in now["error"]["message"], now
    failed = page.locator("[data-run-failed]")
    expect(failed).to_contain_text(day)
    expect(failed.get_by_role("button", name=re.compile("改用真实价格"))).to_have_count(0)
    desk.shot("no-circle")
    failed.get_by_role("button", name="看数据").click()
    page.wait_for_url("**/backtest/data?ticker=*")
    expect(page.locator("[data-refused]").first).to_contain_text(day, timeout=30000)
    # The row of all days: that of one year has a dash for its yearly rate in any case.
    whole = page.locator("[data-spans] tbody tr").last
    expect(whole).to_contain_text("—")
    desk.shot("refused-figures")
    page.locator("[data-real-moves]").get_by_role("button", name="这是真实的涨跌").click()
    expect(page.locator("[data-real-moves]")).to_contain_text("你确认过这是真实的涨跌", timeout=30000)
    # The spans over that day had no figure while it was in doubt; they have one now, without a reload.
    expect(whole).not_to_contain_text("—", timeout=30000)
    desk.shot("confirmed")
    desk.go(f"/backtest/runs/{run_id}")
    asked, now = desk.press("先不算分红和拆股，并运行")
    assert asked["adjust"] == "none" and now["status"] == "completed", now.get("error")
    expect(page.locator("[data-linked-chart=ready]")).to_be_visible(timeout=60000)
    desk.shot("without-dividends")


def a_search(desk):
    page = desk.go(f"/backtest/search?ticker={SPLIT}&preset=ma_trend&capital=1000&period=3y")
    page.get_by_role("button", name=re.compile("^开始找|^找|^开始")).first.click()
    more = page.get_by_role("button", name=re.compile("再找一次$"))
    expect(more.first).to_be_visible(timeout=90000)
    with page.expect_request(lambda request: request.method == "POST" and request.url.endswith("/api/backtest/sweeps")) as sent:
        more.first.click()
    assert sent.value.post_data_json.get("capital") != 1000, sent.value.post_data_json
    expect(page.locator("[data-search]")).to_be_visible(timeout=120000)
    expect(page.get_by_role("button", name=re.compile("再找一次$"))).to_have_count(0)


def while_writing(desk):
    """写策略: the refused try has the same button, and the method of 测策略 stays its own."""
    page = desk.go("/backtest/write?template=sma")
    page.evaluate("() => localStorage.getItem('pdt.backtest.form')")
    page.locator("[data-chip=ticker]").or_(page.get_by_role("button", name=re.compile("600"))).first.click()
    page.keyboard.press("ControlOrMeta+a")
    page.keyboard.type("SMOK")
    page.keyboard.press("Enter")
    offered = page.get_by_role("button", name="先不算分红和拆股，并运行")
    page.get_by_role("button", name=re.compile("试跑")).first.click()
    expect(offered).to_be_visible(timeout=60000)
    with page.expect_request(lambda request: request.method == "POST" and request.url.endswith("/api/backtest/runs")) as sent:
        offered.click()
    asked = sent.value.post_data_json
    # The strategy that is open is run, not the ready-made method chosen under 测策略.
    assert asked["adjust"] == "none" and "preset" not in asked and (str(asked.get("strategy")).startswith("custom:") or "rule" in asked or "code" in asked), asked
    expect(page.locator("[data-linked-chart=ready]")).to_be_visible(timeout=60000)
    kept = json.loads(page.evaluate("() => localStorage.getItem('pdt.backtest.form')"))
    assert not kept["method"] or kept["method"]["kind"] == "preset", kept


with ExitStack() as stack:
    out = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="backtest-mends-browser-")))
    portfolio = out / "portfolio"
    subprocess.run(create_demo_argv("--output", str(portfolio), "--ledger", "--today", "2026-12-24"), check=True, stdout=subprocess.DEVNULL)
    days, abroad = sessions(), sessions("US")
    bonus, fall = days[-400], abroad[-300]
    backend_port, frontend_port = port(), port()
    env = {**os.environ, "PORTFOLIO_DIR": str(portfolio), "TRACKER_CONFIG_FILE": str(out / "config.json"), "TRACKER_LAB_DIR": str(out / "lab"),
           "TRACKER_BACKTEST_DIR": str(out / "backtest"), "TRACKER_STRATEGY_DIR": str(out / "strategies"), "TRACKER_QUOTE_SOURCE": "fake", "TRACKER_NAME_LOOKUP": "0",
           "TRACKER_ALLOW_CUSTOM_STRATEGIES": "1", "TRACKER_DEMO_MODE": "0", "TRACKER_LAB_ONLY": "0", "PYTHONPATH": str(ROOT / "dashboard"),
           "BACKEND_PORT": str(backend_port), "FRONTEND_PORT": str(frontend_port), "SMOKE_BONUS_DAY": bonus}
    log = stack.enter_context((out / "preview.log").open("w"))
    capture = Path(os.environ["TRACKER_SCREENSHOT_DIR"]) if os.environ.get("TRACKER_SCREENSHOT_DIR") else None
    if capture:
        capture.mkdir(parents=True, exist_ok=True)
        stack.callback(lambda: (capture / "preview.log").write_text((out / "preview.log").read_text()))
    api, url = f"http://127.0.0.1:{backend_port}", f"http://127.0.0.1:{frontend_port}"
    backend = subprocess.Popen([sys.executable, "-m", "uvicorn", "browser_backtest_offline_app:app", "--app-dir", str(ROOT / "tests"), "--host", "127.0.0.1",
                                "--port", str(backend_port)], cwd=out, env=env, stdout=log, stderr=log)
    stack.callback(stop, backend)
    frontend = subprocess.Popen(["node", "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--strictPort"], cwd=ROOT / "dashboard/frontend", env=env,
                                stdout=log, stderr=log)
    stack.callback(stop, frontend)
    ready(f"{api}/health", backend)
    ready(url, frontend)
    errors = []

    with sync_playwright() as playwright, ExitStack() as watch:
        browser = playwright.chromium.launch()
        desk = Desk(browser, url, api, errors, capture)

        def picture_of_the_failure(kind, *_):
            if kind and capture:
                desk.page.screenshot(path=str(capture / "FAILED.png"))
            return False                                     # anything true would swallow the failure

        watch.push(picture_of_the_failure)
        split = invented(days, 5, step=(len(days) - 400, 0.5))
        desk.bring(SPLIT, split)
        desk.bring(FALLS, invented(abroad, 7, begin=90.0, step=(len(abroad) - 300, 1 / 3)))
        # Between the price of today and twice as much, where the real and the adjusted prices part.
        level = round(sorted(float(row.split(",")[4]) for row in split.splitlines()[-700:-420])[140] / 2, 1)
        rule = {**CHEAP, "entry": {"all": [{"rule": "compare", "left": {"indicator": "close"}, "op": "<", "right": level},
                                           {"rule": "compare", "left": {"indicator": "close"}, "op": "cross_above", "right": {"indicator": "sma", "period": 20}}]}}
        code = OWN.replace("LEVEL", str(level))
        print("a rule", flush=True)
        saved = ask(f"{desk.api}/strategies/files", {"kind": "rule", "rule": rule, "name": rule["name"]})["id"]
        real_prices(desk, "rule", {"ticker": SPLIT, "strategy": saved, "period": "3y", "adjust": "qfq"})
        print("own code", flush=True)
        saved = ask(f"{desk.api}/strategies/files", {"kind": "code", "code": code, "name": "记住买价"})["id"]
        real_prices(desk, "code", {"ticker": SPLIT, "strategy": saved, "period": "3y"})
        print("a text that was only tried", flush=True)
        real_prices(desk, "tried", {"ticker": SPLIT, "code": code, "period": "3y", "save": False})
        print("a lot", flush=True)
        a_lot(desk)
        print("a search", flush=True)
        a_search(desk)
        print("no circle", flush=True)
        no_circle(desk, fall)
        print("while writing", flush=True)
        while_writing(desk)
        browser.close()
    assert not errors, errors
print("backtest mends browser smoke: ok")
