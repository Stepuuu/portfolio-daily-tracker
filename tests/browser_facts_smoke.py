"""买卖当时 on the stock page in a real browser, with its routes and the daily bars answered inside it from the invented example
(dashboard/frontend/tests/fixtures/facts.json). The real service answers in browser_tour_smoke.py.

* The picture and the card say the same; a trade is chosen by mouse, finger, keyboard, menu and buttons, and by the list of a mark that
  stands for several. The year moves with an older trade.
* An open publication: one click says whose days the ledger has, and the two filings move to the left. When the click is refused, it says so.
* 看标题 opens all announcements, fifty at a time; a click on a mark lists what lies there.
* A slow answer keeps the place, a failed one says what failed, prices that cannot be read leave the card, a stock he only looks
  at shows nothing.
* Every example in both themes and languages, 1440 to 375 px, without sideways scrolling.
Set TRACKER_SCREENSHOT_DIR to keep screenshots.
"""
from contextlib import ExitStack
import copy
from datetime import date, timedelta
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import expect, sync_playwright

from browser_rule_check_smoke import FIXTURES, WIDTHS, Visit, eventually, not_sideways, start_app

EXAMPLES = json.loads((FIXTURES / "facts.json").read_text(encoding="utf-8"))
#: A holding of the invented portfolio: the page of any other stock has no such panel.
HELD, LOOKED_AT = "SHA:DEMO", "SHA:600519"
LAST = date(2026, 12, 25)
TITLE = {"zh": "买卖当时", "en": "What was known when you traded"}


def weekdays(count):
    days, day = [], LAST
    while len(days) < count:
        if day.weekday() < 5:
            days.append(day.isoformat())
        day -= timedelta(days=1)
    return days[::-1]


DAYS = weekdays(792)


def closes(facts):
    """An invented price that goes through his own prices, always the same one."""
    known = {next(at for at, day in enumerate(DAYS) if day >= trade["day"]): float(trade["price"]) for trade in facts["trades"]} or {0: 10.0}
    first, last = min(known), max(known)
    points = sorted({0: known[first] * .82, len(DAYS) - 1: known[last] * .94, **known}.items())
    out = []
    for at in range(len(DAYS)):
        right = next(place for place, (where, _) in enumerate(points) if where >= at)
        (a, low), (b, high) = points[max(0, right - 1)], points[right]
        part = 1 if a == b else (at - a) / (b - a)
        wobble = min(1, min(at - a, b - at) / 6) * (math.sin(at / 3.1) + math.sin(at / 1.7) + math.sin(at / 11)) * .02 * high
        out.append(round(low + (high - low) * part + max(-abs(high), wobble), 3))
    return out


class FactsService:
    """The routes of 买卖当时 made from one example, and the bars of the day."""

    def __init__(self, name="timeline", *, change=None, refuse_days=False, status=200, bars=200, hold=False):
        self.facts = copy.deepcopy(EXAMPLES[name])
        if change:
            change(self.facts)
        self.refuse_days, self.status, self.bars_status, self.hold = refuse_days, status, bars, hold
        self.asked, self.said, self.waiting, self.bars_asked = [], [], [], []

    def install(self, page):
        page.route("**/api/facts/timeline?*", self.timeline)
        page.route("**/api/facts/events?*", self.events)
        page.route("**/api/facts/status", lambda route: route.fulfill(json=EXAMPLES["status"]))
        page.route("**/api/facts/us-days", self.us_days)
        page.route("**/api/market/bars?*", self.bars)

    def timeline(self, route):
        self.asked.append(route.request.url)
        if self.hold:
            self.waiting.append(route)
        elif self.status != 200:
            route.fulfill(status=self.status, json={"detail": "账本暂时读不到"})
        else:
            route.fulfill(json=self.facts)

    def let_go(self):
        self.hold = False
        for route in self.waiting:
            route.fulfill(json=self.facts)

    def us_days(self, route):
        self.said.append(route.request.post_data_json)
        if self.refuse_days:
            return route.fulfill(status=403, json={"detail": "演示模式只读"})
        days = self.said[-1]["days"]
        self.facts = copy.deepcopy(EXAMPLES["timeline_us_said" if days == "new_york" else "timeline_us"])
        self.facts["us_days"][self.said[-1]["account"]] = days
        return route.fulfill(json=self.said[-1])

    def events(self, route):
        question = {key: values[0] for key, values in parse_qs(urlparse(route.request.url).query).items()}
        self.asked.append(question)
        level, lane = int(question["level"]), self.facts["lanes"]["events"]
        rows = lane["items"][::-1] if level == 1 else [
            {**EXAMPLES["events"]["items"][0], "id": f"e:{level}:{at}", "level": level, "title": f"关于第 {at + 1} 件事的公告"} for at in range(lane["minor"] if level == 2 else lane["other"])]
        start = next((at + 1 for at, row in enumerate(rows) if row["id"] == question.get("after")), 0)
        page = rows[start:start + int(question["limit"])]
        route.fulfill(json={"ticker": self.facts["ticker"], "name": self.facts["name"], "level": level, "total": len(rows), "more": start + len(page) < len(rows),
                            "cover": lane["cover"], "items": page})

    def bars(self, route):
        question = parse_qs(urlparse(route.request.url).query)
        count = int(question["days"][0])
        self.bars_asked.append((question["ticker"][0], count))
        if self.bars_status != 200 and question["ticker"][0] == self.facts["ticker"]:
            return route.fulfill(status=self.bars_status, json={"detail": "数据源没有回答"})
        rows = [{"date": day, "open": close, "high": round(close * 1.02, 3), "low": round(close * .98, 3), "close": close, "volume": 1000} for day, close in zip(DAYS, closes(self.facts))][-count:]
        return route.fulfill(json={
            "ticker": question["ticker"][0], "currency": "CNY", "source": "虚构日线", "provider": "fake", "adjust": "qfq", "adjust_label": "前复权", "adjust_note": "",
            "fetched_at": f"{LAST}T16:00:00+08:00", "data_date": str(LAST), "last_bar_provisional": False, "calendar": "", "bars": rows,
            "coverage": {"rows": len(rows), "complete": True, "first": rows[0]["date"], "last": rows[-1]["date"], "latest_expected": str(LAST)}})


def panel(page, language="zh"):
    return page.get_by_role("region", name=TITLE[language], exact=True)


def heading(page):
    return panel(page).get_by_role("heading", level=3)


def opened(visit, service, **screen):
    page, service = visit(service, **screen)
    page.goto(f"{visit.url}/stock?ticker={HELD}")
    expect(panel(page, screen.get("language", "zh")).get_by_role("table").or_(panel(page, screen.get("language", "zh")).locator("svg[role=img]")).first).to_be_visible()
    return page, service


def middle(locator):
    box = locator.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def slider(page):
    return panel(page).get_by_role("slider")


# ------------------------------------------------------------------------------------------------ the steps

def choosing(visit):
    page, service = opened(visit, FactsService())
    expect(heading(page)).to_have_text("2026-10-30 卖出 600 股 @ 11.20")
    expect(panel(page)).to_contain_text("当天公布，先后不明：12:10 关于重要事项停牌的公告")
    expect(panel(page)).to_contain_text("下次公布业绩：2027 年 3 月 25 日晚上前后")
    assert (service.facts["ticker"], 792) in service.bars_asked, "the oldest trade is more than nine months back"
    # The buttons.
    panel(page).get_by_role("button", name="上一笔").click()
    expect(heading(page)).to_have_text("2026-08-31 买入 500 股 @ 12.40")
    expect(panel(page).get_by_role("table")).to_contain_text("+17.2%")
    visit.shot("facts-buy", full=True)
    # The menu, by year.
    panel(page).get_by_role("button", name="第 3 笔，共 4 笔").click()
    menu = page.get_by_role("dialog", name="选一笔买卖")
    assert menu.get_by_role("button").all_inner_texts()[0].startswith("10-30"), "the newest first"
    menu.get_by_role("button", name=re.compile("05-12")).click()
    expect(heading(page)).to_have_text("2026-05-12 买入 800 股 @ 12.90")
    expect(menu).to_have_count(0)
    # The mouse: near a mark of the price.
    marks = panel(page).locator("svg [data-trades]")
    assert marks.count() == 4
    first = min((middle(mark) for mark in marks.all()), key=lambda place: place[0])
    page.mouse.move(first[0] + 12, first[1])
    tip = panel(page).locator("[data-chart-readout]")
    expect(tip).to_contain_text("收盘价")
    page.mouse.click(first[0] + 12, first[1])
    expect(heading(page)).to_have_text("2026-03-03 买入 1,000 股 @ 10.00")
    expect(panel(page).get_by_role("button", name="上一笔")).to_be_disabled()
    # The keyboard: from the chosen day on, and Enter takes the nearest trade.
    page.mouse.move(5, 5)
    slider(page).focus()
    page.keyboard.press("ArrowRight")
    said = slider(page).get_attribute("aria-valuetext")
    assert said.startswith("2026-03-04 周三，收盘价 "), said
    page.keyboard.press("End")
    page.keyboard.press("Enter")
    expect(heading(page)).to_have_text("2026-10-30 卖出 600 股 @ 11.20")
    # What was new on a day is read out: published on Friday evening, it belongs to Monday.
    panel(page).get_by_role("button", name="上一笔").click()
    page.mouse.move(5, 5)
    slider(page).focus()
    page.keyboard.press("Home")
    said = []
    for _ in range(244):
        text = slider(page).get_attribute("aria-valuetext")
        if text in said[-1:]:
            break
        said.append(text)
        page.keyboard.press("ArrowRight")
    assert any(text.startswith("2026-08-31 周一") and "买入 500 股 @ 12.40" in text and "新公告：2026年半年度报告" in text for text in said), said
    # A mark of the announcements: the list of what lies there.
    three = panel(page).locator("svg g[data-side=known]").filter(has_text="3")
    page.mouse.click(*middle(three))
    box = page.get_by_role("dialog", name="这里的公告")
    expect(box.get_by_role("listitem")).to_have_count(3)
    expect(box.get_by_role("link").first).to_have_attribute("href", re.compile("^https://data.eastmoney.com/"))
    page.keyboard.press("Escape")
    expect(box).to_have_count(0)
    # Three years, and the trade stays chosen.
    panel(page).get_by_role("radio", name="3年").click()
    expect(panel(page)).to_contain_text("2025 年 10 月 1 日之前的公告没有取过，空着不代表没有事。")
    expect(heading(page)).to_have_text("2026-08-31 买入 500 股 @ 12.40")
    visit.shot("facts-three-years", full=True)


def an_older_trade(visit):
    def older(facts):
        for trade, day in zip(facts["trades"], ("2023-03-01", "2025-02-11")):
            trade.update(day=day, first_day=day, last_day=day)
    page, service = opened(visit, FactsService(change=older))
    eventually(lambda: (service.facts["ticker"], 792) in service.bars_asked, "three years are asked for", page)
    expect(panel(page)).to_contain_text("更早的 1 笔不在这 3 年里，没有画。")
    picture = panel(page).locator("svg[role=img]")
    expect(picture).to_have_attribute("aria-label", re.compile("至 2026-12-25"))
    panel(page).get_by_role("button", name="上一笔").click()
    panel(page).get_by_role("button", name="上一笔").click()
    expect(heading(page)).to_contain_text("2025-02-11")
    expect(picture).to_have_attribute("aria-label", re.compile("至 2025-05-"))
    expect(panel(page).locator("svg [data-trades]")).to_have_count(1)
    expect(panel(page)).to_contain_text("这一年按标题没有认出重要公告")
    visit.shot("facts-older", full=True)


def several_trades(facts):
    """Forty trades, some of them days apart."""
    made = []
    for at in range(40):
        day = DAYS[-235 + at * 5 + (at % 3)]
        made.append({**facts["trades"][0], "id": f"t{at}", "day": day, "first_day": day, "last_day": day, "side": "sell" if at % 3 == 2 else "buy", "price": "11.00"})
    facts["trades"] = made


def by_finger(visit):
    page, _ = opened(visit, FactsService(change=several_trades), width=375, height=812)
    not_sideways(page, "40 trades")
    marks = panel(page).locator("svg [data-trades]:not([data-trades='1'])")
    assert marks.count(), "some marks stand for several trades"
    mark = marks.first
    mark.scroll_into_view_if_needed()
    page.touchscreen.tap(*middle(mark))
    box = page.get_by_role("dialog", name="这里的几笔买卖")
    choice = box.get_by_role("button").first
    day = choice.inner_text()[:10]
    assert choice.bounding_box()["height"] >= 40
    visit.shot("facts-several-375")
    choice.tap()
    expect(heading(page)).to_contain_text(day)
    before = panel(page).get_by_role("button", name="上一笔")
    assert before.bounding_box()["height"] >= 44
    assert panel(page).get_by_role("radio").count() == 0, "three years are for a computer"
    # A tap on one of the lane's marks.
    dots = panel(page).locator("svg g[data-side]")
    page.touchscreen.tap(*middle(dots.first))
    expect(page.get_by_role("dialog", name="这里的公告")).to_be_visible()


def whose_days(visit):
    page, service = opened(visit, FactsService("timeline_us"))
    table = panel(page).get_by_role("table")
    expect(panel(page)).to_contain_text("这几天公布，先后不明：8 月 26 日 16:23（纽约） 业绩公布（8-K 2.02）")
    expect(table).to_contain_text("5 月 20 日 16:41（纽约） 公布")
    expect(panel(page).locator("svg g[data-side=same_day]")).to_have_text("2")
    visit.shot("facts-us-asked", full=True)
    panel(page).get_by_role("button", name="纽约", exact=True).click()
    expect(panel(page)).to_contain_text("这个账户的美股按纽约日期算")
    assert service.said == [{"account": "长期账户", "days": "new_york"}]
    expect(panel(page).locator("svg g[data-side=same_day]")).to_have_count(0)
    expect(table).to_contain_text("8 月 26 日 16:37（纽约） 公布")
    expect(table).to_contain_text("3 件")
    expect(panel(page).get_by_text("你记的是？")).to_have_count(0)
    visit.shot("facts-us-said", full=True)
    # And back.
    panel(page).get_by_role("button", name="改：账本记的是纽约还是北京的日期").click()
    panel(page).get_by_role("button", name="北京", exact=True).click()
    expect(panel(page)).to_contain_text("这个账户的美股按北京日期算")
    expect(panel(page).locator("svg g[data-side=same_day]")).to_have_text("2")

    page, service = opened(visit, FactsService("timeline_us", refuse_days=True))
    panel(page).get_by_role("button", name="北京", exact=True).click()
    expect(page.get_by_text("演示模式只读").first).to_be_visible()
    expect(panel(page).get_by_role("button", name="北京", exact=True)).to_be_enabled()


def all_announcements(visit):
    page, service = opened(visit, FactsService())
    table = panel(page).get_by_role("table")
    table.get_by_role("button", name="看标题").first.click()
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_role("heading")).to_contain_text("· 全部公告")
    expect(dialog.get_by_role("tab", name="次要")).to_have_attribute("aria-selected", "true")
    expect(dialog.get_by_role("listitem")).to_have_count(50)
    dialog.get_by_role("button", name="再看 50 条").click()
    expect(dialog.get_by_role("listitem")).to_have_count(61)
    expect(dialog.get_by_role("button", name="再看 50 条")).to_have_count(0)
    assert [question.get("after") for question in service.asked if isinstance(question, dict)] == [None, "e:2:49"]
    dialog.get_by_role("tab", name="重要").click()
    expect(dialog.get_by_role("listitem")).to_have_count(14)
    expect(dialog.get_by_role("listitem").first).to_contain_text(re.compile("2026-12-07 20:31\\s*监管、问询\\s*关于收到问询函的公告"))
    expect(dialog).to_contain_text("最近一次查看：12 月 25 日 21:41。")
    visit.shot("facts-all")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    table.get_by_role("button", name="看标题").last.click()
    expect(page.get_by_role("dialog").get_by_role("tab", name="重要")).to_have_attribute("aria-selected", "true")


def slow_and_failed(visit):
    page, service = visit(FactsService(hold=True))
    page.goto(f"{visit.url}/stock?ticker={HELD}")
    expect(panel(page)).to_be_visible()
    eventually(lambda: service.waiting, "the answer is asked for", page)
    waiting = panel(page).bounding_box()["height"]
    assert waiting > 450, waiting
    service.let_go()
    expect(panel(page).get_by_role("table")).to_be_visible()

    page, service = visit(FactsService(status=503))
    page.goto(f"{visit.url}/stock?ticker={HELD}")
    expect(panel(page)).to_contain_text("买卖当时读取失败")
    expect(panel(page)).to_contain_text("账本暂时读不到")
    service.status = 200
    panel(page).get_by_role("button", name="重试").click()
    expect(panel(page).get_by_role("table")).to_be_visible()

    # No prices: the card is still there, with every trade.
    page, service = visit(FactsService(bars=502))
    page.goto(f"{visit.url}/stock?ticker={HELD}")
    expect(panel(page)).to_contain_text("日线读取失败")
    expect(panel(page).get_by_role("table")).to_contain_text("+12.1%")
    expect(panel(page).get_by_role("button", name="第 4 笔，共 4 笔")).to_be_visible()

    page, service = visit(FactsService())
    page.goto(f"{visit.url}/stock?ticker={LOOKED_AT}")
    expect(page.get_by_role("heading", name="日线")).to_be_visible()
    page.wait_for_timeout(800)
    assert panel(page).count() == 0 and not service.asked, "a stock he only looks at has no such panel, and nothing is asked"


CASES = {"buy": ("timeline", 1), "evening": ("timeline", 2), "first": ("timeline", 3), "sale": ("timeline", 0), "hk": ("timeline_hk", 0), "us": ("timeline_us", 0), "said": ("timeline_us_said", 0),
         "fund": ("timeline_fund", 0), "many": ("timeline", 0)}
THEIRS = json.dumps(EXAMPLES, ensure_ascii=False) + "原文示例研究虚构日线前复权"


def every_width(visit):
    # The dark theme changes colours only: it is looked at on the widest and on the narrowest screen.
    for width, height in WIDTHS.items():
        for theme, language in [("light", "zh"), ("light", "en")] + ([("dark", "zh"), ("dark", "en")] if width in (1440, 375) else []):
            for name, (example, back) in CASES.items():
                what = f"{name} {width} {theme} {language}"
                page, _ = opened(visit, FactsService(example, change=several_trades if name == "many" else None), width=width, height=height, theme=theme, language=language)
                for _ in range(back):
                    panel(page, language).get_by_role("button", name={"zh": "上一笔", "en": "Trade before"}[language], exact=True).click()
                expect(panel(page, language).locator("svg[role=img]")).to_be_visible()
                not_sideways(page, what)
                area = panel(page, language)
                inner = area.evaluate("(box) => { const right = box.getBoundingClientRect().right; return [...box.querySelectorAll('svg[role=img] text')].filter((text) => text.getBoundingClientRect().right > right).map((text) => text.textContent) }")
                assert not inner, f"{what}: {inner} outside of the panel"
                if width in (1440, 375) and visit.capture:
                    area.scroll_into_view_if_needed()
                    size = page.viewport_size
                    page.set_viewport_size({"width": width, "height": 2600})
                    page.wait_for_timeout(250)
                    area.screenshot(path=str(visit.capture / f"facts-{name}-{width}-{theme}-{language}.png"))
                    page.set_viewport_size(size)
                if language == "en":
                    ours = [word for word in re.findall(r"[\u3400-\u9fff]+", area.inner_text()) if word not in THEIRS]
                    assert not ours, f"{what}: {ours}"


class ResearchDesk(FactsService):
    """Small, invented filings and a finished research run. A chart click never contacts a model or an issuer."""

    def __init__(self):
        super().__init__()
        self.refreshes, self.runs = [], []
        self.schedule = {"account": None, "tickers": [], "mode": "manual", "question": "", "language": "zh",
                         "enabled": False, "time": "18:00", "weekdays": [1, 2, 3, 4, 5], "next_run_at": None}
        self.holdings = [
            {"name": "Example A", "ticker": HELD, "account": "Alpha", "weight_pct": 60, "account_weight_pct": 100},
            {"name": "Example B", "ticker": "NASDAQ:DEMO", "account": "Beta", "weight_pct": 40, "account_weight_pct": 100},
        ]

    def install(self, page):
        super().install(page)
        page.route("**/api/financials?*", self.statements)
        page.route("**/api/financials/refresh", self.statements)
        page.route("**/api/portfolio-research/**", self.research)

    def statements(self, route):
        if route.request.method == "POST":
            ticker = route.request.post_data_json["ticker"]
            self.refreshes.append(ticker)
        else:
            ticker = parse_qs(urlparse(route.request.url).query)["ticker"][0]
        values = {"revenue": "45000000", "gross_profit": "18000000", "net_profit": "3100000",
                  "assets": "61500000", "liabilities": "19500000", "inventory": None,
                  "operating_cash": "2720000", "investing_cash": "-6400000", "free_cash": "-3680000"}
        filing = {"period": "fy", "end": "2025-12-31", "published": "2026-03-15", "url": "https://data.eastmoney.com/example/statement",
                  "values": values, "yoy": {"revenue": "12.50"}}
        route.fulfill(json={"ticker": ticker, "market": "CN" if ticker == HELD else "US", "kind": "stock",
                            "currency": "CNY" if ticker == HELD else "USD", "source": "Example", "url": filing["url"],
                            "fetched_at": "2026-03-16T08:00:00+08:00", "stale": False, "status": "ok", "reason": None,
                            "periods": [filing, {**filing, "end": "2024-12-31", "published": "2025-03-14",
                                                 "values": {"revenue": "40000000"}, "yoy": {}}]})

    def research(self, route):
        path = urlparse(route.request.url).path.rsplit("/", 1)[-1]
        if path == "portfolio":
            return route.fulfill(json={"accounts": ["Alpha", "Beta"], "holdings": self.holdings, "agent_available": True,
                                       "read_only": False, "price_date": "2026-04-01", "as_of": "2026-04-01"})
        if path == "schedule":
            if route.request.method == "PUT":
                body = route.request.post_data_json
                self.schedule = {**body, "next_run_at": "2026-04-02T18:00:00+08:00" if body["enabled"] else None}
            return route.fulfill(json=self.schedule)
        if path == "runs" and route.request.method == "GET":
            return route.fulfill(json=self.runs)
        if path == "runs":
            ask = route.request.post_data_json
            assert ask["client_request_id"]
            stamp = "2026-04-01T09:00:00+08:00"
            quote = {"id": "filing", "title": "Example annual report", "source": "Example", "url": "https://example.org/evidence",
                     "kinds": ["industry"], "published_at": "2026-03-15", "text": "Example sales", "tickers": [HELD], "stale": False}
            sections = [{"role": role, "status": "ok", "reason": None, "points": [
                {"kind": "view", "text": f"Example {role} finding", "tickers": [HELD], "evidence_ids": ["filing"]}]}
                        for role in ("industry", "macro", "policy", "review", "summary")]
            report = {"mode": ask["mode"], "status": "complete", "as_of": stamp, "sections": sections, "evidence": [quote], "warnings": []}
            self.runs.append({**ask, "id": "demo-run", "status": "completed", "stage": "completed", "created_at": stamp,
                              "finished_at": stamp, "error": None, "trigger": "manual", "holdings": self.holdings[:1], "result": report})
        assert path in {"runs", "demo-run"}, path
        route.fulfill(json=self.runs[0])


def statements(visit):
    for width, lang in ((1440, "zh"), (375, "en"), (375, "zh"), (1440, "en")):
        page, service = visit(ResearchDesk(), width=width, height=WIDTHS[width], language=lang)
        page.goto(f"{visit.url}/financials?ticker={HELD}")
        table = page.get_by_role("table")
        expect(table).to_contain_text("+12.5%")
        expect(table).to_contain_text("45.00")
        expect(table.get_by_role("link").first).to_have_attribute("href", "https://data.eastmoney.com/example/statement")
        page.get_by_role("button", name="更新财报" if lang == "zh" else "Refresh statements", exact=True).click()
        eventually(lambda: service.refreshes, "only the selected report was refreshed", page)
        assert service.refreshes == [HELD]
        page.get_by_label("对比持仓" if lang == "zh" else "Compare with", exact=True).select_option("NASDAQ:DEMO")
        expect(table).to_contain_text("USD")
        expect(table).to_contain_text("CNY")
        page.get_by_role("tab", name="资产负债表" if lang == "zh" else "Balance sheet").click()
        expect(table).to_contain_text("61.50")
        expect(table.get_by_role("row", name=re.compile("存货|Inventory")).locator("td span").first).to_have_text("—")
        page.get_by_role("tab", name="现金流量表" if lang == "zh" else "Cash flow").click()
        expect(table).to_contain_text("-3.68")
        page.get_by_role("radio", name="原币金额" if lang == "zh" else "Full amounts").click()
        expect(table).to_contain_text("-3,680,000")
        not_sideways(page, f"financial comparison {width} {lang}")
        visit.shot(f"statements-{width}-{lang}", full=True)
        page.locator('#main a[href^="/portfolio-research?ticker="]').click()
        page.wait_for_url("**/portfolio-research?ticker=*")
        expect(page.locator('fieldset button[aria-pressed="true"]')).to_have_count(1)
        expect(page.locator('fieldset button[aria-pressed="true"]')).to_contain_text("Example A")
        page.locator("#main textarea").fill("Which costs could rise?")
        page.get_by_role("button", name="开始研判" if lang == "zh" else "Start research", exact=True).click()
        expect(page.get_by_text("Example summary finding", exact=True)).to_be_visible()
        for role in ("review", "policy", "macro", "industry"):
            expect(page.get_by_text(f"Example {role} finding", exact=True)).to_be_visible()
        [run] = service.runs
        assert (run["mode"], run["language"], run["tickers"], run["question"]) == ("agent", lang, [HELD], "Which costs could rise?")
        page.get_by_role("button", name=re.compile("filing")).first.click()
        dialog = page.get_by_role("dialog")
        expect(dialog).to_contain_text("Example annual report")
        expect(dialog.get_by_role("link")).to_have_attribute("href", "https://example.org/evidence")
        page.keyboard.press("Escape")
        expect(dialog).to_have_count(0)
        schedule = page.get_by_role("button", name="定时研判" if lang == "zh" else "Schedule", exact=True)
        schedule.click()
        check = dialog.get_by_role("checkbox", name="开启定时研判" if lang == "zh" else "Run research on a schedule")
        check.check()
        dialog.get_by_role("button", name="使用页面当前选择" if lang == "zh" else "Use current selection").click()
        dialog.get_by_role("button", name="保存计划" if lang == "zh" else "Save schedule").click()
        expect(dialog).to_have_count(0)
        assert service.schedule["enabled"] and service.schedule["tickers"] == [HELD]
        schedule.click()
        check.uncheck()
        dialog.get_by_role("button", name="暂停计划" if lang == "zh" else "Pause schedule").click()
        expect(dialog).to_have_count(0)
        assert not service.schedule["enabled"]
        not_sideways(page, f"portfolio insights {width} {lang}")
        visit.shot(f"insights-{width}-{lang}", full=True)
        page.locator('#main a[href^="/backtest/portfolio?holdings=1"]').click()
        expect(page.locator("[data-way=score] input")).to_be_checked()
        not_sideways(page, f"factor controls {width} {lang}")


STEPS = [statements, choosing, an_older_trade, by_finger, whose_days, all_announcements, slow_and_failed, every_width]


def main(names):
    with ExitStack() as stack:
        out = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="facts-smoke-")))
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
    print("facts browser smoke: ok")


if __name__ == "__main__":
    main(sys.argv[1:])
