"""我的规则 in a real browser, with its routes answered inside it from the invented example (tests/fixtures/myRule.json).

* The brief page: the block of the evening in every form, one click that says why, another that takes it back, what is set aside until the
  next day; and nothing at all, to the pixel, when there is nothing to say. While it is being worked out its place is kept.
* 今日: a line for each request, one for many. The bell: what the rule asks for is in sight below other news of the evening.
* 按规则对账: from a sentence of 回看 to its cases, from a case to its row, from there to what the evenings said and to the rule; and another
  rule beside his own, on his trades and on earlier quotes.
* Every width in both themes and both languages, and a phone by touch.
Set TRACKER_SCREENSHOT_DIR to keep screenshots.
"""
import base64
from contextlib import ExitStack
import copy
from datetime import datetime
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import expect, sync_playwright

from browser_rule_check_smoke import ANSWER, FIXTURES, RULES, WIDTHS, RuleService, Visit, eventually, not_sideways, panel, said, start_app

EXAMPLES = json.loads((FIXTURES / "myRule.json").read_text(encoding="utf-8"))
STATE = EXAMPLES["GET /api/my-rule"]
#: The evening of the example: Friday 2026-03-13, 18:00 in Beijing.
EVENING = datetime.fromisoformat("2026-03-13T18:00:00+08:00")
TODAY = "2026-03-13"
ASIDE = "想好了，这次不按规则"


def nothing_to_say(state):
    state.update(requests=[], quiet=[], news=[], news_more=0, notes=[], unwatched=[], asks=[])


def request(state, **values):
    return {**copy.deepcopy(STATE["requests"][0]), **values}


def level(pct, since, price, line):
    return {"pct": pct, "from": since, "price": price, "line": line, "now": line}


def every_form(state):
    """Requests of every kind, and every line there is under them."""
    named = [("示例电子", "SHE:309999"), ("示例能源", "SHA:609997"), ("示例医药", "SHA:609996"), ("示例食品", "SHA:609998"), ("示例银行", "SHA:609999"), ("示例控股", "HKG:09999")]
    forms = [
        dict(reason="stop", because=["止损 8%"], level=level("8", "taken", "9.9", "9.11"), decided=TODAY, day=None, price=None, wait="next", due_on="2026-03-16", sessions=None, in_time=True, new=True, answers=[],
             options=STATE["requests"][0]["options"][-1:]),
        dict(reason="trailing", because=["从最高点回落 12%"], level=level("12", "high", "10.4", "9.15"), decided=TODAY, day=TODAY, price="9.15", sessions=0, in_time=True, new=True, answers=[], bought_by_rule=False,
             now={"day": TODAY, "close": "9.1", "pct": "-0.5"}, added={"day": TODAY, "shares": "300", "new": True}),
        dict(reason="stop", because=["止损 8%"], level=level("8", "buy", "10.1", "9.29"), decided="2026-03-12", day=None, price=None, wait="limit", sessions=None, in_time=True, answers=[],
             options=STATE["requests"][0]["options"][-1:]),
        dict(seen=[{"label": "20 日均线", "value": "9.52"}], decided="2026-03-06", old_rule="2026-03-11", sessions=4, answers=[],
             parts=[{"day": "2026-03-09", "sessions": 4, "shares": "400"}, {"day": "2026-03-10", "sessions": 3, "shares": "200"}]),
        dict(again={"on": "2026-03-10", "kind": "fallen", "pct": "8.8"}, sessions=4, answers=[{"code": "on_purpose", "label": ASIDE, "on": "2026-03-10"}]),
        dict(problem="3 月 12 日的成交价 91 不在当天最低 8.9 到最高 9.3 之间，可能是日期或价格记错了", sessions=4, answers=[]),
    ]
    state["requests"] = [request(state, id=f"ask:{place}", name=name, ticker=ticker, account="研究账户" if place % 2 else "长期账户", **form) for place, ((name, ticker), form) in enumerate(zip(named, forms))]
    state["asks"] = [name for name, _ in named]
    state["quiet"] = [{**request(state, id="ask:q1", name="示例地产", ticker="SHA:609990", answers=[{"code": "on_purpose", "label": ASIDE, "on": "2026-03-10"}]), "why": "on_purpose"},
                      {**request(state, id="ask:q2", name="示例电子", ticker="SHE:309999", answers=[]), "why": "not_true"}]
    state["news"] = [state["news"][0], {**state["news"][0], "id": "sale:1", "kind": "sale", "code": "early", "name": "示例医药", "ticker": "SHA:609996", "shares": "800", "day": "2026-03-04", "asks_sale": False,
                                        "options": EXAMPLES["GET /api/my-rule/why"]["SHA:609996|e1|1"]["options"]}]
    state["news_more"] = 2
    state["notes"] = [{"code": "back", "ticker": "SHE:309999", "name": "示例电子", "account": "研究账户", "decided": "2026-03-06", "day": "2026-03-18", "price": "10.35",
                       "text": "示例电子：规则 3 月 18 日开盘 10.35 又买回，3 月 6 日的要求到此为止。"}]
    state["unwatched"] = [{"ticker": "SHA:609990", "name": "示例地产", "account": "长期账户", "reason": "行情里 2026-03-12 起 1 股变 2 股，账本里没有记", "last_day": "2026-03-12", "new": True}]


class MyRuleService(RuleService):
    """The routes of 我的规则 as well: they answer from the example, and remember what was clicked."""

    def __init__(self, *, state=None, absent=False, moves=False, **others):
        super().__init__(**others)
        self.mine = copy.deepcopy(STATE)
        if state:
            state(self.mine)
        self.absent, self.said, self.status = absent, [], 200
        self.moves, self.chosen, self.stopped, self.previews, self.purchase, self.purchases = moves, [], [], [], copy.deepcopy(EXAMPLES["GET /api/my-rule/purchase"]), 0
        self.why_answers, self.copies = copy.deepcopy(EXAMPLES["GET /api/my-rule/why"]), []
        self.reflection, self.comparison, self.earlier = (copy.deepcopy(EXAMPLES[f"GET /api/my-rule/{name}"]) for name in ("reflection", "compare", "earlier"))
        self.asked_back = []

    def install(self, page):
        super().install(page)
        page.route(re.compile(r"/api/my-rule(\?.*)?$"), self.standing)
        page.route("**/api/my-rule/answers", self.answers)
        page.route("**/api/my-rule/preview?*", self.preview)
        page.route("**/api/my-rule/stop", self.stop)
        page.route(re.compile(r"/api/my-rule/why(\?.*)?$"), lambda route: route.fulfill(json=self.why_answers))
        page.route("**/api/my-rule/purchase?*", self.before)
        page.route("**/api/my-rule/reflection?*", lambda route: self.look_back(route, self.reflection))
        page.route("**/api/my-rule/compare?*", lambda route: self.look_back(route, self.comparison))
        page.route("**/api/my-rule/earlier?*", lambda route: self.look_back(route, self.earlier))

    def standing(self, route):
        if route.request.method == "POST":
            return self.choose(route)
        if self.absent:
            return route.fulfill(status=404, json={"detail": "Not Found"})
        if self.status != 200:
            return route.fulfill(status=self.status, json={"detail": "账本暂时读不到"})
        return route.fulfill(json=self.mine)

    def look_back(self, route, answer):
        address = urlparse(route.request.url)
        self.asked_back.append((address.path.rsplit("/", 1)[1], {key: values[0] for key, values in parse_qs(address.query).items()}))
        route.fulfill(json=answer) if answer else route.fulfill(status=500, json={"detail": "账本暂时读不到"})

    def answers(self, route):
        body = route.request.post_data_json
        self.said.append((body["subject"], body["code"]))
        items = [*self.mine["requests"], *self.mine["quiet"], *self.mine["news"]]
        # An answer in a row of 按规则对账 and one on the brief page are the same.
        for row in self.why_answers.values():
            if row["subject"] == body["subject"] and row["options"]:       # a sale in time is not asked about
                row["answers"] = [{"code": body["code"], "label": next(o["label"] for o in row["options"] if o["code"] == body["code"]), "on": TODAY}] if body["code"] else []
                found = row
        item = next((item for item in items if item["id"] == body["subject"]), None)
        if item is None:
            return route.fulfill(json={"answers": found["answers"]})
        item["again"] = None
        item["answers"] = [*item["answers"], {"code": body["code"], "label": next(o["label"] for o in item["options"] if o["code"] == body["code"]), "on": TODAY}] if body["code"] else []
        # As the service does: what was set aside is quiet from now on, and speaks again when he takes it back.
        if body["subject"].startswith("ask:"):
            for name in ("requests", "quiet"):
                self.mine[name] = [other for other in self.mine[name] if other is not item]
            if body["code"] == "on_purpose":
                self.mine["quiet"].append({**item, "why": "on_purpose"})
            else:
                self.mine["requests"].append({key: value for key, value in item.items() if key != "why"})
        route.fulfill(json={"answers": item["answers"]})

    def listed(self):
        """The list with 我的规则 in front, once there is one."""
        rules = copy.deepcopy([rule for rule in RULES["rules"] if self.own or rule["kind"] == "ready"])
        if not self.mine["versions"]:
            return rules
        rule = self.mine["rule"] or self.mine["versions"][0]
        mine = {**copy.deepcopy(RULES["rules"][0]), "id": "mine", "kind": "mine", "name": rule["name"], "sentence": rule["sentence"], "saved_at": "2026-03-02",
                "until": None if self.mine["rule"] else "2026-03-13", "spans": self.mine["spans"]}
        return [mine, *self.copies, *rules]

    def rules(self, route):
        rules = self.listed()
        route.fulfill(json={"rules": rules, "default": "mine" if self.mine["rule"] else rules[0]["id"], "booked": self.booked})

    def answer(self, question):
        found = next((rule for rule in self.copies if rule["id"] == question["rule"]), None)
        if found is not None:
            data = super().answer({**question, "rule": RULES["rules"][0]["id"]})
            return {**data, "rule": {key: value for key, value in found.items() if key != "reason"}}
        if question["rule"] != "mine":
            return super().answer(question)
        data = super().answer({**question, "rule": RULES["rules"][0]["id"]})
        data["rule"] = {key: value for key, value in self.listed()[0].items() if key != "reason"}
        data["counts"]["before_rule"] = 0
        for row in [*data["rows"], *data["bought"]]:
            row["before_rule"] = False
        return data

    def preview(self, route):
        question = {key: values[0] for key, values in parse_qs(urlparse(route.request.url).query).items()}
        self.previews.append(question)
        data = copy.deepcopy(EXAMPLES["GET /api/my-rule/preview (change)" if self.mine["rule"] else "GET /api/my-rule/preview (first)"])
        accounts, tickers = (list(filter(None, question.get(name, "").split(","))) for name in ("out_accounts", "out_tickers"))
        for row in data["holdings"]:
            row["under"] = row["account"] not in accounts and row["ticker"] not in tickers
        if question["rule"] == "mine":
            data.update(rule={**data["rule"], **{key: self.mine["rule"][key] for key in ("name", "sentence")}}, same=True, warnings=[])
        if self.moves == "moved":
            data.update(starts=dict.fromkeys(data["starts"], "2026-03-17"), token=f"{data['token']}!")
        data["token"] += "|".join([*accounts, *tickers])
        route.fulfill(json=data)

    def choose(self, route):
        body = route.request.post_data_json
        self.chosen.append(body)
        if self.moves is True:                   # a session has begun while the dialog was open
            self.moves = "moved"
            return route.fulfill(status=409, json={"detail": "开始的日子变了。"})
        first, old = not self.mine["rule"], copy.deepcopy(self.mine["rule"])
        preview = EXAMPLES["GET /api/my-rule/preview (first)" if first else "GET /api/my-rule/preview (change)"]
        new = {**copy.deepcopy(STATE["rule"]), "id": 1 if first else old["id"] + 1, "left_out": body["left_out"], "starts": preview["starts"]}
        if body["rule"] != "mine":
            new.update(name=preview["rule"]["name"], sentence=preview["rule"]["sentence"])
        line = {**copy.deepcopy(STATE["versions"][0]), **{key: new[key] for key in ("id", "name", "sentence", "starts")}}
        if first:
            self.mine.update(copy.deepcopy(STATE))
            self.mine.update(rule=new, versions=[line])
        else:
            self.mine.update(next=new, versions=[line, *self.mine["versions"]])
        route.fulfill(json=self.mine)

    def stop(self, route):
        self.stopped.append(route.request.post_data_json)
        nothing_to_say(self.mine)
        line = {**self.mine["versions"][0], "id": self.mine["versions"][0]["id"] + 1, "stopped": True, "starts": dict.fromkeys(STATE["rule"]["starts"], "2026-03-16")}
        self.mine.update(rule=None, next=None, versions=[line, *self.mine["versions"]], spans=[{"from": "2026-03-02", "until": TODAY}])
        route.fulfill(json=self.mine)

    def before(self, route):
        self.purchases += 1
        route.fulfill(json=self.purchase if not self.purchase.get("missing") or not self.brought else EXAMPLES["GET /api/my-rule/purchase"])


def block(page):
    return page.locator("[data-my-rule]")


def in_the_evening(visited):
    page, service = visited
    page.clock.set_fixed_time(EVENING)
    return page, service


def fold(page, words):
    page.get_by_role("button", name=re.compile(words)).click()


# ------------------------------------------------------------------------------------------------ the steps

def the_brief(visit):
    page, service = in_the_evening(visit(MyRuleService()))
    page.goto(f"{visit.url}/review")
    expect(block(page)).to_be_visible()
    expect(block(page)).to_contain_text("到 3 月 13 日收盘")
    expect(block(page).locator("h3")).to_have_text("规则要求卖：示例银行 · 长期账户，600 股")
    expect(block(page).locator("[data-asked]")).to_have_text("3 月 6 日收盘 9.4，收盘价小于 9.5，已经过了 4 个交易日。现在 9.1，卖出条件还成立。")
    # The rest is behind 怎么算的.
    block(page).locator("[data-request]").get_by_role("button", name="怎么算的").click()
    expect(page.get_by_text("按规则，3 月 9 日开盘该卖（9.35）。")).to_be_visible()
    page.keyboard.press("Escape")
    expect(block(page)).to_contain_text("3 月 12 日：怕卖完又涨")
    expect(block(page)).to_contain_text("你 3 月 13 日买了示例能源 500 股，规则没有要求买，而且现在就满足卖出条件。当时怎么想的？")
    expect(block(page)).to_contain_text("规则是你自己定的，卖不卖由你决定。")
    assert "¥" not in block(page).inner_text(), "no money outside 按规则对账"
    visit.shot("mine-brief")
    # One click says why, another takes it back, and the keyboard stays where the words were.
    trade = block(page).locator("[data-trade]")
    trade.get_by_role("button", name="怕错过").click()
    expect(trade).to_contain_text("3 月 13 日：怕错过")
    back = trade.get_by_role("button", name="撤销")
    expect(back).to_be_focused()
    page.keyboard.press("Enter")
    expect(trade.get_by_role("button", name="怕错过")).to_be_visible()
    assert service.said == [("buy:903020c452b302a0", "fear"), ("buy:903020c452b302a0", None)], service.said
    # An older answer is changed, not taken back by one click.
    asked = block(page).locator("[data-request]")
    asked.get_by_role("button", name="改").click()
    expect(asked.get_by_role("button", name="怕卖完又涨")).to_have_attribute("aria-pressed", "true")
    asked.get_by_role("button", name=ASIDE).click()
    # Set aside, it does not go away at once: a wrong click can be taken back until tomorrow.
    expect(asked).to_contain_text(f"3 月 13 日：{ASIDE}。条件再次成立，或者过 20 个交易日还成立，会再说。")
    expect(asked.get_by_role("button", name="已经卖了，去记上")).to_have_count(0)
    visit.shot("mine-brief-aside")
    page.reload()
    expect(asked.get_by_role("button", name="继续提醒")).to_be_visible()
    expect(block(page).locator("[data-quiet]")).to_have_count(0)
    page.clock.set_fixed_time(datetime.fromisoformat("2026-03-14T09:00:00+08:00"))
    page.reload()
    expect(block(page)).to_contain_text("先不提醒的 1 只")
    expect(asked).to_have_count(0)
    fold(page, "先不提醒的 1 只")
    expect(block(page).locator("[data-quiet]")).to_contain_text(f"3 月 13 日：{ASIDE}")
    block(page).locator("[data-quiet]").get_by_role("button", name="继续提醒").click()
    expect(asked).to_be_visible()
    # Sold already: 记一笔 opens with what is known; how many and at what price he says himself.
    asked.get_by_role("button", name="已经卖了，去记上").click()
    entry = page.get_by_role("dialog", name=re.compile("记一笔"))
    expect(entry).to_be_visible()
    expect(entry).to_contain_text("示例银行")
    visit.shot("mine-entry")
    page.keyboard.press("Escape")


def settled(page):
    """The page as it stays: the same picture twice, half a second apart."""
    before, main = None, page.locator("#main")
    for _ in range(20):
        now = main.screenshot(animations="disabled")
        if now == before:
            return now
        before = now
        page.wait_for_timeout(500)
    raise AssertionError("the page does not come to rest")


def apart(page, *pictures):
    """The largest difference of a pixel between two pictures, 0 to 255: the round corner of a panel can be painted a shade differently."""
    return page.evaluate("""async (pictures) => {
        const [a, b] = await Promise.all(pictures.map(async (data) => {
            const image = await createImageBitmap(await (await fetch(`data:image/png;base64,${data}`)).blob());
            const context = new OffscreenCanvas(image.width, image.height).getContext('2d');
            context.drawImage(image, 0, 0);
            return context.getImageData(0, 0, image.width, image.height);
        }));
        if (a.width !== b.width || a.height !== b.height) return 255;
        return a.data.reduce((most, value, place) => Math.max(most, Math.abs(value - b.data[place])), 0);
    }""", [base64.b64encode(picture).decode() for picture in pictures])


def nothing(visit):
    """Without anything to say the brief page and 今日 are what they were, to the pixel."""
    pictures = {}
    for name, service in {"none": MyRuleService(state=nothing_to_say), "absent": MyRuleService(absent=True)}.items():
        page, _ = in_the_evening(visit(service))
        page.route("**/api/briefs*", lambda route: route.fulfill(json=BRIEFS))
        page.goto(f"{visit.url}/review")
        expect(page.locator("#brief-date")).to_be_visible()
        page.wait_for_load_state("networkidle")
        expect(block(page)).to_have_count(0)
        pictures[name] = settled(page)
        visit.shot(f"mine-nothing-{name}")
        page.goto(f"{visit.url}/")
        expect(page.get_by_role("region", name="需要处理")).to_be_visible()
        expect(page.get_by_text("规则要求卖")).to_have_count(0)
        expect(page.get_by_text("我的规则")).to_have_count(0)
    assert apart(page, pictures["none"], pictures["absent"]) <= 4, "the page of an evening without anything is another one"
    # What only rests makes no block either; an older brief has none; a rule that cannot be read is said.
    rests = lambda state: (nothing_to_say(state), state["quiet"].append({**request(state), "why": "not_true"}))
    page, _ = in_the_evening(visit(MyRuleService(state=rests)))
    page.goto(f"{visit.url}/review")
    expect(page.locator("#brief-date")).to_be_visible()
    page.wait_for_load_state("networkidle")
    expect(block(page)).to_have_count(0)
    page, _ = in_the_evening(visit(MyRuleService()))
    page.route("**/api/briefs*", lambda route: route.fulfill(json={**BRIEFS, "date": "2026-03-12", "latest_date": TODAY}))
    page.goto(f"{visit.url}/review?date=2026-03-12")
    expect(page.locator("#brief-date")).to_be_visible()
    page.wait_for_load_state("networkidle")
    expect(block(page)).to_have_count(0)
    page, service = visit(MyRuleService())
    service.status = 503
    page.goto(f"{visit.url}/review")
    expect(page.get_by_text("我的规则暂时读不到，规则要求卖的这里可能没有写出来。")).to_be_visible()
    page.goto(f"{visit.url}/")
    expect(page.get_by_text("我的规则暂时读不到，这里可能不全。")).to_be_visible()


def the_place(visit):
    """The first answer after a start of the backend takes some seconds: the briefs stand where they will stand, when a block is expected."""
    names = [("示例银行", "SHA:609999"), ("示例能源", "SHA:609997"), ("示例医药", "SHA:609996"), ("示例食品", "SHA:609998"), ("示例控股", "HKG:09999")]
    top = """() => [...document.querySelectorAll('#main h2')].find((head) => /^盘[前后]简报/.test(head.textContent))?.getBoundingClientRect().top"""
    for width, height, much in ((1440, 900, 24), (375, 812, 60)):
        for stocks, trades in ((1, 0), (1, 1), (2, 0), (5, 0)):
            def state(it):
                it["requests"] = [request(it, id=f"ask:{ticker}", name=name, ticker=ticker, answers=[], new=True) for name, ticker in names[:stocks]]
                it["news"], it["notes"], it["asks"] = it["news"][:trades], [], [name for name, _ in names[:stocks]]
            page, _ = in_the_evening(visit(MyRuleService(state=state), width=width, height=height))
            held = []
            page.route(re.compile(r"/api/my-rule(\?.*)?$"), held.append)
            page.route("**/api/briefs*", lambda route: route.fulfill(json={**BRIEFS, "rule_block": {"stocks": stocks, "trades": trades}}))
            page.goto(f"{visit.url}/review")
            place = page.locator("[data-my-rule-place]")
            expect(place).to_contain_text("正在按收盘价看一遍…")
            page.wait_for_function(top)
            page.wait_for_timeout(300)
            before = page.evaluate(top)
            held.pop(0).fallback()
            expect(block(page)).to_be_visible()
            expect(place).to_have_count(0)
            page.wait_for_timeout(200)
            moved = page.evaluate(top) - before
            assert abs(moved) <= much, f"{width}: the briefs move by {moved} when the block of {stocks} and {trades} comes"
    # Without a rule, or when nothing is expected, nothing is held.
    for told in (None, {"stocks": 0, "trades": 0}):
        page, _ = in_the_evening(visit(MyRuleService(state=nothing_to_say)))
        held = []
        page.route(re.compile(r"/api/my-rule(\?.*)?$"), held.append)
        page.route("**/api/briefs*", lambda route: route.fulfill(json={**BRIEFS, "rule_block": told}))
        page.goto(f"{visit.url}/review")
        page.wait_for_function(top)
        eventually(lambda: held, "the rule was not asked for", page)
        expect(page.get_by_text("我的规则")).to_have_count(0)
        held.pop(0).fallback()


def many(visit):
    page, _ = in_the_evening(visit(MyRuleService(state=every_form)))
    page.goto(f"{visit.url}/review")
    expect(block(page)).to_contain_text("规则要求卖 6 只：新的 3 只，以前的 3 只")
    rows = block(page).locator("li > div > button[aria-expanded]")
    expect(rows).to_have_count(6)
    expect(block(page).locator("[data-request]")).to_have_count(0)
    visit.shot("mine-many")
    # New ones and one that speaks again first, then the one that could not be sold.
    expect(rows.nth(3)).to_contain_text("3 月 12 日起，一字跌停卖不掉")
    expect(rows.filter(has_text="示例电子")).to_contain_text("3 月 13 日起，规则在 3 月 16 日开盘卖")
    for place in range(6):
        rows.nth(place).click()
    texts = block(page).inner_text()
    for words in ("3 月 12 日到了止损价 9.29。一字跌停，那天卖不掉；能卖的那天开盘卖。", "3 月 13 日到了止损价 9.11。按规则，3 月 16 日开盘卖。", "3 月 13 日从最高价回落 12%，到了 9.15。现在 9.1，比回落线低 0.5%。",
                  "3 月 13 日又买的 300 股不在里面，从买入价另算。", "从你上次说不按规则起又跌了 8.8%。", "还没有了结。现在核对不了：",
                  "你 3 月 4 日卖了示例医药 800 股，规则还没有要求卖。", "还有 2 笔和规则不一样，在按规则对账里看。", "又买回，3 月 6 日的要求到此为止。", "示例地产现在没法替你看着：", "先不提醒的 2 只"):
        assert words in texts, words
    # While it cannot be sold there is only one word to say, and nothing to book.
    held_back = block(page).locator("[data-request]").filter(has_text="一字跌停，那天卖不掉")
    expect(held_back.get_by_role("button")).to_have_count(2)
    expect(held_back.get_by_role("button", name="怎么算的")).to_have_count(1)
    # What peculiar there is stands one click away.
    older = block(page).locator('[data-stock="SHA:609998"]')
    older.get_by_role("button", name="怎么算的").click()
    for words in ("3 月 6 日：20 日均线 9.52。", "不是同一天该卖：400 股 3 月 9 日开盘该卖，200 股 3 月 10 日开盘该卖。", "是 3 月 11 日以前的规则要求的。"):
        expect(page.get_by_text(words)).to_be_visible()
    page.keyboard.press("Escape")
    # One that speaks again is asked anew: what he said then is told, and every button is there.
    awake = block(page).locator("[data-stock]").filter(has_text="又跌了 8.8%")
    expect(awake.locator("[data-said-before]")).to_have_text(f"上次（3 月 10 日）：{ASIDE}。")
    expect(awake.get_by_role("button", name=ASIDE)).to_be_visible()
    expect(awake.get_by_role("button", name="已经卖了，去记上")).to_be_visible()
    expect(awake.get_by_role("button", name="继续提醒")).to_have_count(0)
    visit.shot("mine-many-open", full=True)
    page.goto(f"{visit.url}/")
    line = page.get_by_role("region", name="需要处理").get_by_role("link", name=re.compile("规则要求卖"))
    expect(line).to_have_count(1)
    expect(line).to_have_text(re.compile("规则要求卖：.*、.* 等 6 只"))
    expect(line).to_have_attribute("href", "/review")


def today(visit):
    page, _ = in_the_evening(visit(MyRuleService()))
    page.goto(f"{visit.url}/")
    lines = page.get_by_role("region", name="需要处理").get_by_role("link", name=re.compile("规则要求卖"))
    expect(lines).to_have_count(2)
    expect(lines.first).to_contain_text("规则要求卖：示例能源")
    expect(lines.nth(1)).to_contain_text("3 月 6 日起，过了 4 个交易日")
    visit.shot("mine-today")

    def top(name):
        return page.get_by_role("region", name=name).bounding_box()["y"]
    page.set_viewport_size({"width": 375, "height": 812})
    assert top("需要处理") < top("今日主要涨跌"), "one below the other, what waits for him comes first"


def the_bell(visit):
    """One notification an evening: below news of three companies the sale the rule asks for is in sight, on a telephone too."""
    news, asks = "示例食品：18:30 监管问询；示例电子：19:05 业绩预告，18:58 停复牌；示例控股：17:55 停复牌。点开可看标题和原文。", "你的规则要求卖：示例银行。"
    entry = {"seq": 1, "kind": "facts", "level": "warning", "title": "3 只股票有重要公告", "body": f"{news}\n{asks}", "data": {"href": "/review"}, "created_at": "2026-03-13T13:41:00+00:00", "read_at": None}
    for width, height in ((1440, 900), (375, 812)):
        page, _ = in_the_evening(visit(MyRuleService(), width=width, height=height))
        page.route("**/api/notifications*", lambda route: route.fulfill(json={"items": [entry], "unread": 1, "unread_by_level": {"info": 0, "warning": 1, "critical": 0}, "last_seq": 1}))
        page.goto(f"{visit.url}/")
        page.get_by_role("button", name=re.compile("^通知")).click()
        row = page.get_by_role("listitem").filter(has_text="3 只股票有重要公告")
        line = row.get_by_text(asks, exact=True)
        expect(line).to_be_visible()
        assert line.evaluate("(line) => line.scrollHeight <= line.clientHeight + 1"), f"{width}: the line of the rule is cut"
        visit.shot(f"mine-bell-{width}")
        row.get_by_role("button", name="展开").click()          # the news is longer than its two lines
        whole = row.locator("p")
        expect(whole).to_have_count(1)
        assert whole.inner_text().split("\n") == [news, asks]
        expect(row.get_by_role("button", name="收起")).to_be_visible()


def read_only(visit):
    """Where nothing may be written every button says so, and nothing is sent."""
    page, service = in_the_evening(visit(MyRuleService(), demo=True))
    page.goto(f"{visit.url}/review")
    expect(block(page)).to_be_visible()
    button = block(page).get_by_role("button", name="怕错过")
    expect(button).to_have_attribute("aria-disabled", "true")
    button.click(force=True)
    page.wait_for_timeout(300)
    assert not service.said


def strip(page):
    return page.locator("[data-my-rule-strip]")


def no_rule(state):
    nothing_to_say(state)
    state.update(rule=None, next=None, versions=[], spans=[], checked_at=None, closes=[], holdings={**state["holdings"], "under": 0})


def the_first_rule(visit):
    """From a rule that is looked at to one of his own: the dialog as it is printed in the design, what is left out, and first days that pass."""
    page, service = in_the_evening(visit(MyRuleService(state=no_rule, moves=True)))
    page.goto(f"{visit.url}/trades?view=rule")
    expect(strip(page)).to_contain_text("定一条自己的规则，以后每天收盘后替你看着：规则要求卖、你还拿着的，会告诉你。")
    visit.shot("mine-offer")
    page.get_by_role("button", name="定为我的规则").click()
    dialog = page.get_by_role("dialog", name="以后就按这条规则")
    for words in ("亏 8% 就走：亏 8% 止损。", "3 月 2 日起。以前的买卖不算。", "第一个晚上还不会要求卖哪只。", "已经拿着的 2 只，从接手价算起，不看原来的成本", "接手价（2 月 27 日收盘）",
                  "假如 60 个交易日前就定了它，你现在拿着的 2 只里，它会要求卖 1 只。", "每天收盘后，规则要求卖而你还拿着的，会告诉你。不会替你下单，也不会拦着你。"):
        expect(dialog).to_contain_text(words)
    expect(dialog.locator("tbody tr").first).to_contain_text("示例医药 · 长期账户")
    assert dialog.locator("tbody tr").first.locator("td").all_inner_texts()[1:] == ["9.9", "9.1"]
    expect(dialog.get_by_role("button", name="先不定")).to_be_focused()
    page.wait_for_timeout(200)
    visit.shot("mine-dialog-first")
    # What is left out is asked for again, and is part of what he confirms.
    dialog.get_by_role("checkbox", name=re.compile("示例银行")).click()
    expect(dialog).to_contain_text("已经拿着的 1 只")
    dialog.get_by_role("button", name="就按这条").click()
    expect(dialog).to_contain_text("开始的日子变了。上面已经是新的，可以再确认一次。")
    expect(dialog).to_contain_text("3 月 17 日起。")
    visit.shot("mine-dialog-moved")
    dialog.get_by_role("button", name="就按这条").click()
    expect(dialog).to_have_count(0)
    assert [body["left_out"] for body in service.chosen] == [{"accounts": [], "tickers": ["SHA:609999"]}] * 2, service.chosen
    assert service.chosen[0]["token"] != service.chosen[1]["token"], "the second click confirms what he saw then"
    # It is his now, stands first in the list, and is what the page shows, not 假如一直用它.
    expect(page.locator("select option").filter(has_text="我的规则：")).to_have_count(1)
    expect(page.get_by_text("定好了，3 月 17 日起每天收盘后替你看着。")).to_be_visible()
    expect(page.get_by_label("规则", exact=True)).to_have_value("mine")
    expect(strip(page)).to_contain_text("我的规则 3 月 2 日起，管着")
    expect(said(page)).to_contain_text("从 3 月 2 日定下规则起，你有 6 次没按规则做。")


def the_change(visit):
    page, service = in_the_evening(visit(MyRuleService()))
    page.goto(f"{visit.url}/trades?view=rule")
    expect(page.get_by_label("规则", exact=True)).to_have_value("mine")
    expect(page.locator("select option:checked").first).to_have_text("我的规则：跌破就走（3 月 2 日起）")
    expect(page.locator("select option").nth(1)).to_have_text("跌破就走（假如一直用它）")
    expect(strip(page)).to_contain_text("我的规则 3 月 2 日起，管着 2 只。")
    expect(strip(page)).not_to_contain_text("上次看是")
    managed(page)
    expect(strip(page)).to_contain_text("上次看是 3 月 13 日 17:30。")
    visit.shot("mine-strip", full=True)
    # The rule he has already is no change.
    page.get_by_label("规则", exact=True).select_option(RULES["rules"][0]["id"])
    expect(strip(page)).to_contain_text("这条就是你现在的规则。")
    page.get_by_label("规则", exact=True).select_option("template:sma")
    page.get_by_role("button", name="换成这条").click()
    dialog = page.get_by_role("dialog", name="换成这条规则")
    for words in ("收盘价大于 10.1 时买入；收盘价小于 9.5 时卖出。", "收盘价大于 10.1 时买入；收盘价小于 9.5 时卖出；亏 8% 止损。", "下个交易日起（A 股、港股 3 月 16 日，美股 3 月 13 日晚上）。以前的不会重算。",
                  "已经要求卖，换了规则也还在。", "看不出好坏。", "这说的不是规则好坏。", "手里的股票：止损还从原来的买入价或接手价算。", "第一个晚上不会多要求卖哪只。", "归它管的 2 只"):
        expect(dialog).to_contain_text(words)
    expect(dialog.locator("table")).to_have_count(0)
    page.wait_for_timeout(200)
    visit.shot("mine-dialog-change")
    dialog.get_by_role("button", name="归它管的 2 只").click()
    expect(dialog.locator("tbody tr")).to_have_count(2)
    dialog.get_by_role("button", name="下个交易日起换").click()
    expect(dialog).to_have_count(0)
    assert service.chosen[-1]["rule"] == "template:sma"
    expect(page.locator("select option").filter(has_text="我的规则：")).to_have_count(1)
    expect(page.get_by_text("换好了，下个交易日起（A 股、港股 3 月 16 日，美股 3 月 13 日晚上）按新的算。")).to_be_visible()
    expect(page.get_by_label("规则", exact=True)).to_have_value("mine")
    expect(strip(page)).to_contain_text("下个交易日起（A 股、港股 3 月 16 日，美股 3 月 13 日晚上）换成：")
    managed(page)
    expect(strip(page).locator("[data-manage] li")).to_have_count(2)


def managed(page):
    """管理 opened: changing, leaving out and stopping are not beside what he reads every day."""
    if page.locator("[data-manage]").count() == 0:
        strip(page).get_by_role("button", name=re.compile("^(管理|Manage)$")).click()
    expect(page.locator("[data-manage]")).to_be_visible()


def left_out_and_stopped(visit):
    page, service = in_the_evening(visit(MyRuleService()))
    page.goto(f"{visit.url}/trades?view=rule")
    expect(strip(page)).to_be_visible()
    expect(strip(page).get_by_role("button", name="停用")).to_have_count(0)
    managed(page)
    strip(page).get_by_role("button", name="不归它管的").click()
    dialog = page.get_by_role("dialog", name="哪些归规则管")
    expect(dialog.locator("tbody tr")).to_have_count(2)
    expect(dialog.get_by_role("button", name="就这样")).to_be_disabled()
    dialog.get_by_role("checkbox", name="研究账户", exact=True).click()
    expect(dialog.get_by_role("checkbox", name=re.compile("示例能源"))).to_be_disabled()
    page.wait_for_timeout(200)
    visit.shot("mine-dialog-out")
    dialog.get_by_role("button", name="就这样").click()
    expect(dialog).to_have_count(0)
    assert service.chosen == [{"rule": "mine", "left_out": {"accounts": ["研究账户"], "tickers": []}, "token": service.chosen[0]["token"]}]
    strip(page).get_by_role("button", name="停用").click()
    dialog = page.get_by_role("dialog", name="停用我的规则")
    expect(dialog).to_contain_text("停用以后不再提醒，以前的记录都还在。规则要求过、你还拿着的 2 只，也留在按规则对账里。其中 1 只刚要求不久，3 个交易日以内卖掉算按时。以后再定规则，从那时的收盘价重新算。")
    page.wait_for_timeout(200)
    visit.shot("mine-dialog-stop")
    dialog.get_by_role("button", name="停用", exact=True).click()
    expect(dialog).to_have_count(0)
    assert service.stopped == [{"token": "2"}], "the version he sees"
    expect(strip(page)).to_contain_text("我的规则已经停用，用过：3 月 2 日到 3 月 13 日。")
    expect(page.locator('select optgroup[label="用过的"] option')).to_have_text("跌破就走（3 月 2 日到 3 月 13 日）")
    visit.shot("mine-stopped")


def the_editor(visit):
    """改规则 opens the file the rule came from, else a copy of what the rule asks: one, whatever is changed in it. Over the editor stands which
    rule is his; a saved change is offered once, and leaving without it says that nothing has changed."""
    def files(page, service, made):
        def answer(route):
            if route.request.method != "POST":
                return route.fallback()
            made.append(route.request.post_data_json)
            service.copies = [{**RULES["rules"][0], "id": "custom:s_c0c0c0c0", "name": f"{made[-1]['name']} 2", "sentence": service.mine["rule"]["sentence"]}]
            return route.fulfill(json={"id": "custom:s_c0c0c0c0", "name": f"{made[-1]['name']} 2", "kind": "rule"})
        page.route("**/api/backtest/strategies/files", answer)

    page, _ = in_the_evening(visit(MyRuleService()))
    page.goto(f"{visit.url}/trades?view=rule")
    managed(page)
    strip(page).get_by_role("button", name="改规则").click()
    expect(page).to_have_url(re.compile(r"/backtest/write\?file=custom%3As_1a2b3c4d&for=mine$"))

    def older(state):
        state["rule"].update(source="ready:stop_8", sentence="收盘价小于 9 时卖出。", rule={"version": 3, "entry": {"rule": "always"}})
        state["versions"][0]["sentence"] = state["rule"]["sentence"]
    page, service = in_the_evening(visit(MyRuleService(state=older)))
    made = []
    files(page, service, made)
    page.goto(f"{visit.url}/trades?view=rule")
    managed(page)
    strip(page).get_by_role("button", name="改规则").click()
    expect(page).to_have_url(re.compile(r"/backtest/write\?file=custom%3As_c0c0c0c0&for=mine$"))
    page.get_by_role("link", name="交易复盘").first.click()
    chosen = page.get_by_label("规则", exact=True).first
    expect(chosen).to_have_value("custom:s_c0c0c0c0")
    expect(page).to_have_url(re.compile(r"rule=custom%3As_c0c0c0c0$"))
    chosen.select_option("mine")
    # Also after he has changed it there: the copy is the one of this rule, not the one that says the same.
    service.copies[0].update(sentence="收盘价小于 8 时卖出。", name="跌破就走 改过")
    page.reload()
    managed(page)
    strip(page).get_by_role("button", name="改规则").click()
    expect(page).to_have_url(re.compile(r"/backtest/write\?file=custom%3As_c0c0c0c0&for=mine$"))
    assert [(item["kind"], item["name"]) for item in made] == [("rule", "跌破就走")], made


def reasons_in_the_rows(visit):
    """当时怎么想的 in an opened row: what is said on the brief page is there, and the other way round, without a reload."""
    page, service = in_the_evening(visit(MyRuleService()))
    page.goto(f"{visit.url}/trades?view=rule")
    expect(panel(page, "和规则不一样的卖出")).to_be_visible()
    page.evaluate("document.querySelectorAll('main button[aria-expanded=false]:not([aria-haspopup])').forEach((button) => button.click())")
    expect(page.locator("[data-working]").first).to_be_visible()
    expect(page.locator("[data-working]").filter(has_text="3 月 12 日：怕卖完又涨")).to_have_count(1)
    late = page.locator("[data-working]").filter(has_text="3 月 24 日：怕错过")
    expect(late).to_have_count(1)
    visit.shot("mine-rows", full=True)
    # The same subject on both pages; a move within the app, so nothing is loaded anew.
    workings = page.locator("[data-working]")
    row = workings.nth(next(place for place in range(workings.count()) if "3 月 12 日：怕卖完又涨" in workings.nth(place).inner_text()))
    row.get_by_role("button", name="改", exact=True).click()
    row.get_by_role("button", name="下不了手").click()
    expect(page.locator("[data-working]").filter(has_text="3 月 13 日：下不了手")).to_have_count(1)
    page.get_by_role("link", name="今日简报").first.click()
    expect(block(page)).to_contain_text("3 月 13 日：下不了手")
    asked = block(page).locator("[data-request]")
    asked.get_by_role("button", name="改").click()
    asked.get_by_role("button", name="撤销").click()
    expect(asked).to_contain_text("还拿着，是因为：")
    page.get_by_role("link", name="交易复盘").first.click()
    expect(said(page)).to_be_visible()
    page.evaluate("document.querySelectorAll('main button[aria-expanded=false]:not([aria-haspopup])').forEach((button) => button.click())")
    expect(page.locator("[data-working]").first).to_be_visible()
    expect(page.locator("[data-working]").filter(has_text="3 月 13 日：下不了手")).to_have_count(0)
    # Another rule than his own asks for no reasons.
    page.get_by_label("规则", exact=True).select_option("template:sma")
    expect(said(page)).to_contain_text("和从头到尾都照这条规则做相比")
    expect(page.get_by_text("当时怎么想的？")).to_have_count(0)


def on_this_page(service):
    """The cases of the example with the rows of this page's answer, which is about somebody else."""
    rows = {"SHA:609999|a1|2": "SHA:609999|a1|4", "SHA:609996|e1|1": "SHA:609999|a1|1", "SHA:609999|a1|1": "SHA:609999|a1|3", "SHA:609997|d1": "SHA:609999|a3"}
    for case in service.reflection["cases"]:
        case["rows"] = [rows.get(name, name) for name in case["rows"]]
    service.why_answers = {rows.get(name, name): said for name, said in service.why_answers.items() if name not in rows.values()}


def looking_back(visit):
    """From a sentence of 回看 to the rows it is made of, from a row to what the evenings said and what he answered, and from there to the rule."""
    page, service = in_the_evening(visit(MyRuleService()))
    on_this_page(service)
    page.goto(f"{visit.url}/trades?view=rule")
    back = page.locator("[data-reflection]")
    rows = back.locator("tbody tr")
    expect(rows).to_have_count(2)
    assert [re.sub(r"\s+", " ", text) for text in rows.all_inner_texts()] == [
        "照做 2 次 和再拿 20 个交易日比 0 次 0 次 2 次 卖了还不到 20 个交易日",
        "没照做 5 次 和照做比 多拿 1 次 +¥679.65 已结算 少拿 2 次 -¥999.83 纪律 2 次 -¥164.30 还拿着"], rows.all_inner_texts()
    expect(back.locator("[data-say]")).to_contain_text("表中有 6 次按旧版规则核对")
    expect(back.locator("[data-shadow]")).to_have_text("原来那条规则还在旁边跟着算：改了以后到现在，两条规则做的都一样。")
    colours = back.locator("td button").evaluate_all("buttons => [...new Set(buttons.map((button) => getComputedStyle(button).color))]")
    assert colours == [back.locator("[data-say]").evaluate("(line) => getComputedStyle(line).color")], "an amount here is no gain and no loss"
    # From the sentence, a cell and a reason to the cases.
    cases = back.locator("[data-cases]")
    back.get_by_role("button", name="看是哪些").click()
    expect(cases.get_by_role("listitem")).to_have_count(7)
    back.get_by_role("button", name=re.compile("^少拿 2 次")).click()
    expect(cases.get_by_role("heading")).to_have_text("没照做，比照做少拿的 2 次")
    assert [re.sub(r"\s+", " ", text) for text in cases.get_by_role("listitem").all_inner_texts()] == [
        "3 月 24 日 示例电子 · 研究账户 买入和规则不同 -¥650.01 你说：怕错过 ，到表格里看这一笔", "3 月 6 日 示例电子 · 研究账户 卖晚了 -¥349.82 你说：下不了手 ，到表格里看这一笔"]
    back.get_by_role("button", name="怕卖完又涨 1 次").click()
    expect(cases.get_by_role("listitem")).to_have_count(1)
    visit.shot("mine-reflection-cases")
    # From a case to its row, opened, with the keyboard; a case of each table.
    working = lambda name: panel(page, name).locator("[data-working]")      # noqa: E731
    cases.get_by_role("button").press("Enter")
    held = working("规则要求卖、你还拿着的")
    expect(held).to_have_count(1)
    expect(page.locator("[data-opens]:focus")).to_have_attribute("data-opens", "SHA:609999|a1|4")
    expect(held.locator("[data-told]")).to_have_text(
        "3 月 6 日到 3 月 25 日，晚上提醒过你。最后一次说的是：“3 月 6 日收盘 9.4，收盘价小于 9.5，已经过了 12 个交易日。现在 9.1，卖出条件还成立。”")
    expect(held.locator("[data-reasons]")).to_contain_text("3 月 12 日：怕卖完又涨")
    visit.shot("mine-reflection-row")
    for cell, place, table in (("多拿 1 次", 0, "和规则不一样的卖出"), ("少拿 2 次", 0, "和规则不一样的买入"), ("2 次", 0, "卖出：按时卖")):
        button = back.get_by_role("row", name=re.compile("^照做" if table.startswith("卖出") else "^没照做")).get_by_role("button", name=re.compile(f"^{cell}"))
        button.click()
        wanted = cases.get_by_role("button").nth(place)
        wanted.click()
        expect(working(table)).to_have_count(1)
        expect(page.locator("[data-opens]:focus")).to_be_in_viewport()
    expect(working("卖出：按时卖").locator("[data-reasons]")).to_have_count(0)
    # From the row to the rule.
    held.get_by_role("button", name="改规则").click()
    expect(page).to_have_url(re.compile(r"/backtest/write\?file=custom%3As_1a2b3c4d&for=mine$"))

    # The question is that of the page; without a case there is no panel, and a failure is said.
    page, service = in_the_evening(visit(MyRuleService()))
    page.goto(f"{visit.url}/trades?view=rule&rule=mine&range=6m")
    expect(page.locator("[data-reflection] tbody tr")).to_have_count(2)
    assert service.asked_back == [("reflection", {"range": "6m"})], service.asked_back
    page, service = in_the_evening(visit(MyRuleService()))
    service.reflection.update(cases=[], say=[])
    page.goto(f"{visit.url}/trades?view=rule&rule=mine")
    expect(panel(page, "和规则不一样的卖出")).to_be_visible()
    expect(page.locator("[data-reflection]")).to_have_count(0)


def another_rule(visit):
    """和我的规则比: old and new side by side, and both ways to earlier quotes."""
    page, service = in_the_evening(visit(MyRuleService()))
    service.comparison["new"]["id"] = "template:sma"
    page.goto(f"{visit.url}/trades?view=rule&rule=mine")
    expect(page.locator("[data-reflection]")).to_be_visible()
    expect(page.locator("[data-versus]")).to_have_count(0)
    page.get_by_label("规则", exact=True).select_option("template:sma")
    beside = page.locator("[data-versus]")
    expect(page.locator("[data-reflection]")).to_have_count(0)
    expect(beside.locator("tbody tr")).to_have_count(4)
    assert [re.sub(r"\s+", " ", text) for text in beside.locator("tbody tr").all_inner_texts()][1:] == [
        "完全照做，比你实际 +¥297.30 +¥411.25", "规则要求卖 5 次 5 次", "规则不会买的 3 笔 3 笔"]
    expect(beside.locator("[data-texts]")).to_contain_text("收盘价小于 9.5 时卖出；亏 8% 止损。")
    expect(beside.locator("[data-versus-says]")).to_contain_text("这些买卖你改规则的时候已经知道了，在它们上面好看不算数。")
    visit.shot("versus")
    beside.get_by_role("button", name="放到更早的行情里比").click()
    expect(page).to_have_url(re.compile(r"/backtest/search\?mode=methods&"))
    question = {key: values[0] for key, values in parse_qs(urlparse(page.url).query).items()}
    assert question == {"mode": "methods", "tickers": ",".join(EXAMPLES["GET /api/my-rule/compare"]["earlier"]["tickers"]), "with": "custom:s_1a2b3c4d,template:sma",
                        "period": "custom", "start": "2023-02-26", "end": "2026-02-26"}, question

    page, service = in_the_evening(visit(MyRuleService()))
    service.comparison["new"].update(not_bought=None, sentence="亏 8% 止损。")
    service.comparison["left"] = [{"ticker": "SHA:609990", "name": "示例地产", "reason": "2026-03-10 没有日线，那天的买卖没法核对"}]
    service.comparison["earlier"].update(kind="months", start=None, end=None)
    page.goto(f"{visit.url}/trades?view=rule&rule=template:sma")
    beside = page.locator("[data-versus]")
    expect(beside).to_contain_text("没有算进来：示例地产。2026-03-10 没有日线，那天的买卖没法核对。")
    assert ("earlier", {"rule": "template:sma"}) not in service.asked_back, "only when he asks for it"
    beside.get_by_role("button", name="放到更早的行情里比").click()
    table = beside.locator("[data-earlier]")
    expect(table.locator("tr")).to_have_count(2)
    assert [re.sub(r"\s+", " ", text) for text in table.locator("tr").all_inner_texts()] == ["假定每个月第一天买入，216 次 现在的 换成这条 一直拿着", "120 个交易日以后，平均 +2.46% +3.71% +7.52%"]
    expect(table).to_contain_text("换成这条，35 次更好，108 次更差，73 次一样。这不是你的买卖。")
    visit.shot("versus-months")
    page, service = in_the_evening(visit(MyRuleService(state=no_rule)))
    page.goto(f"{visit.url}/trades?view=rule&rule=template:sma")
    expect(strip(page)).to_be_visible()
    expect(page.locator("[data-versus]")).to_have_count(0)


def from_the_editor(visit):
    """A changed rule, saved in the editor, stands beside the one in force before he takes it; there he can take it as well."""
    page, service = in_the_evening(visit(MyRuleService()))
    asks = {"version": 2, "entry": {"rule": "always"}, "exits": [], "stop_pct": 8}
    made = page.request.post(f"{visit.url}/api/backtest/strategies/files", data={"kind": "rule", "name": "试一条", "rule": asks})
    assert made.ok, made.text()
    file = made.json()["id"]
    service.copies = [{**RULES["rules"][0], "id": file, "name": "试一条", "sentence": "亏 9% 止损。"}]
    service.comparison["new"].update(id=file, sentence="亏 9% 止损。")
    page.goto(f"{visit.url}/backtest/write?file={file}&for=mine")
    level = page.locator("main").get_by_role("textbox", name=re.compile("止损")).or_(page.locator("main").get_by_role("spinbutton", name=re.compile("止损"))).first
    level.fill("9")
    page.keyboard.press("ControlOrMeta+s")
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_role("heading", name="从下个交易日起换成这条？")).to_be_visible()
    visit.shot("mine-edit-asks")
    dialog.get_by_role("button", name="先看两条规则在你的买卖上差多少").click()
    expect(page).to_have_url(re.compile(r"/trades\?view=rule&rule=custom%3A"))
    expect(page.get_by_text("你的规则没有变，还是：收盘价大于 10.1 时买入")).to_be_visible()
    expect(page.locator("[data-versus] [data-texts]")).to_contain_text("亏 9% 止损。")
    strip(page).get_by_role("button", name="换成这条").click()
    page.get_by_role("dialog").get_by_role("button", name="下个交易日起换").click()
    expect(page.locator("[data-reflection]")).to_be_visible()
    assert [body["rule"] for body in service.chosen] == [file]


def before_a_purchase(visit):
    page, service = visit(MyRuleService())
    booked = [{"kind": "buy", "date": "2026-12-24", "account": "长期账户", "ticker": "SHA:609997", "name": "示例能源", "currency": "CNY", "quantity": "500", "price": "9.2", "fee": "5"}]
    answer = page.request.post(f"{visit.url}/api/ledger/proposals", data={"events": booked})
    assert answer.ok, answer.text()
    address = f"{visit.url}/ledger?proposal={answer.json()['id']}"
    page.goto(address)
    review = page.get_by_role("dialog", name="核对入账")
    line = review.locator("[data-before-buy]")
    expect(line).to_contain_text("按你的规则，现在不会买示例能源：到 3 月 12 日收盘，最近 3 个交易日买入条件都不成立（收盘价大于 10.1）。")
    visit.shot("mine-purchase")
    # Without prices: one download, once, and then the answer.
    page, service = visit(MyRuleService(), clock=True)
    service.purchase = {"lines": [], "more": 0, "missing": ["SHA:609997"], "update": {"tickers": ["SHA:609997"], "start": "2025-06-01"}}
    page.goto(address)
    expect(line_of(page)).to_contain_text("还没有示例能源的行情，先看不了规则。")
    eventually(lambda: len(service.jobs) == 1, "the download starts by itself", page)
    service.finish()
    page.clock.run_for(20_000)
    expect(line_of(page)).to_contain_text("按你的规则，现在不会买示例能源")
    page.clock.run_for(40_000)
    page.wait_for_timeout(300)
    assert len(service.jobs) == 1, "once"
    # Four lines are three and a number; nothing at all when the rule asks for the purchase, or there is no rule.
    page, service = visit(MyRuleService())
    service.purchase["lines"] = [{**service.purchase["lines"][0], "text": f"第 {n} 笔。"} for n in range(1, 4)]
    service.purchase["more"] = 2
    page.goto(address)
    expect(line_of(page).locator("li")).to_have_count(4)
    expect(line_of(page)).to_contain_text("还有 2 笔，规则也没有要求买。")
    for service in (MyRuleService(), MyRuleService(state=no_rule), MyRuleService(absent=True)):
        service.purchase = {"lines": [], "more": 0, "missing": [], "update": None}
        page, _ = visit(service)
        page.goto(address)
        expect(page.get_by_role("dialog", name="核对入账").get_by_role("button", name=re.compile("确认入账"))).to_be_visible()
        page.wait_for_timeout(500)
        expect(line_of(page)).to_have_count(0)
    assert service.purchases == 0, "without a rule nothing is asked"


def line_of(page):
    return page.get_by_role("dialog", name="核对入账").locator("[data-before-buy]")


def the_tray(visit):
    """What the assistant proposes: the sentence of the rule, never its blocks; confirmed, it holds at once."""
    page, service = in_the_evening(visit(MyRuleService(state=no_rule)))
    item = {"id": "p1", "kind": "my_rule", "status": "pending", "source": "agent:chat", "created_at": "2026-03-13T17:50:00+08:00", "expires_at": "2026-03-20T17:50:00+08:00",
            "summary": "以后就按这条规则：亏 8% 止损。从下一个交易日起，拿着的 2 只从接手价算起。", "payload": {"name": "亏 8% 就走", "rule": {"version": 3, "exit": {"stop_loss_pct": "8"}}}}
    waiting = [item]
    page.route(re.compile(r"/api/proposals(\?.*)?$"), lambda route: route.fulfill(json={"items": waiting, "pending": len(waiting)}))

    def confirm(route):
        waiting.clear()
        service.mine.update(copy.deepcopy(STATE))
        route.fulfill(json={**item, "status": "confirmed"})
    page.route("**/api/proposals/p1/confirm", confirm)
    page.goto(f"{visit.url}/review")
    page.get_by_role("button", name=re.compile("^待确认")).click()
    tray = page.get_by_role("dialog", name="待确认")
    expect(tray).to_contain_text("我的规则")
    tray.get_by_role("button", name=re.compile("以后就按这条规则")).click()
    expect(tray).to_contain_text("亏 8% 就走")
    assert not re.search("stop_loss|version|\\{", tray.inner_text()), tray.inner_text()
    page.wait_for_timeout(200)
    visit.shot("mine-tray")
    tray.get_by_role("button", name="确认", exact=True).click()
    expect(page.get_by_text("已确认：以后就按这条规则").first).to_be_visible()
    page.keyboard.press("Escape")
    expect(block(page)).to_contain_text("规则要求卖：示例银行 · 长期账户，600 股")


def every_width(visit):
    """No page is wider than the screen; in English nothing Chinese is left but the service's own texts."""
    theirs = json.dumps(EXAMPLES, ensure_ascii=False)
    for width, height in WIDTHS.items():
        for theme in ("light", "dark"):
            for language in ("zh", "en"):
                for name, state in {"brief": None, "many": every_form}.items():
                    page, service = in_the_evening(visit(MyRuleService(state=state), width=width, height=height, theme=theme, language=language))
                    page.goto(f"{visit.url}/review")
                    expect(block(page)).to_be_visible()
                    what = f"{name} {width} {theme} {language}"
                    not_sideways(page, what)
                    page.evaluate("document.querySelectorAll('[data-my-rule] button[aria-expanded=false]').forEach((button) => button.click())")
                    not_sideways(page, f"{what}, open")
                    if width in (1440, 375):
                        visit.shot(f"mine-{name}-{width}-{theme}-{language}", full=True)
                    if language == "en":
                        known = theirs + json.dumps(service.mine, ensure_ascii=False)
                        ours = [word for word in re.findall(r"[\u3400-\u9fff]+", block(page).inner_text()) if word not in known]
                        assert not ours, ours
    page, service = in_the_evening(visit(MyRuleService(), width=375, height=812))
    page.goto(f"{visit.url}/review")
    block(page).get_by_role("button", name="怕错过").tap()
    expect(block(page)).to_contain_text("3 月 13 日：怕错过")
    for button in block(page).get_by_role("button").all():
        assert button.bounding_box()["height"] >= 36, "high enough for a finger"


def every_width_of_the_rule(visit):
    """The strip, the dialogs and the opened rows of 按规则对账, and the line before a purchase."""
    theirs = json.dumps([EXAMPLES, RULES, ANSWER], ensure_ascii=False)
    words = {"zh": ("不归它管的", "停用", "换成这条", "定为我的规则"), "en": ("Left out", "Stop it", "Change to this one", "Make it my rule")}
    for width, height in WIDTHS.items():
        for theme in ("light", "dark"):
            for language in ("zh", "en"):
                left, stopping, other, first = words[language]
                what = f"{width} {theme} {language}"
                for name, address, button, state in (("out", "mine", left, None), ("stop", "mine", stopping, None), ("change", "template:sma", other, None), ("first", "template:sma", first, no_rule)):
                    page, service = in_the_evening(visit(MyRuleService(state=state), width=width, height=height, theme=theme, language=language))
                    service.comparison["earlier"]["kind"] = "months"
                    page.goto(f"{visit.url}/trades?view=rule&rule={address}")
                    expect(strip(page)).to_be_visible()
                    not_sideways(page, what)
                    if name == "out":
                        expect(page.locator("[data-reflection] [data-say]")).to_be_visible()
                        page.evaluate("document.querySelectorAll('main button[aria-expanded=false]:not([aria-haspopup])').forEach((button) => button.click())")
                        expect(page.locator("[data-working] [data-reasons]").first).to_be_visible()
                        expect(page.locator("[data-cases]")).to_be_visible()
                        not_sideways(page, f"{what}, open")
                        if width in (1440, 375):
                            visit.shot(f"mine-rule-{width}-{theme}-{language}", full=True)
                    if name == "change":
                        page.locator("[data-versus] button[aria-expanded=false]").click()
                        expect(page.locator("[data-earlier] table")).to_be_visible()
                        not_sideways(page, f"{what}, both rules")
                        if width in (1440, 375):
                            visit.shot(f"mine-versus-{width}-{theme}-{language}", full=True)
                    if address == "mine":
                        managed(page)
                    strip(page).get_by_role("button", name=button, exact=True).click()
                    dialog = page.get_by_role("dialog")
                    expect(dialog.get_by_role("status")).to_have_count(0)
                    expect(dialog.locator("p").first).to_be_visible()
                    page.wait_for_timeout(200)
                    not_sideways(page, f"{what}, {name}")
                    box = dialog.bounding_box()
                    assert box["x"] >= 0 and box["x"] + box["width"] <= width and box["height"] <= height, f"{what}, {name}: {box}"
                    if width in (1440, 375):
                        visit.shot(f"mine-{name}-{width}-{theme}-{language}")
                    if language == "en":
                        ours = [word for word in re.findall(r"[\u3400-\u9fff]+", page.locator("#main").inner_text() + dialog.inner_text()) if word not in theirs]
                        assert not ours, ours


BRIEFS = {}
STEPS = [the_brief, nothing, the_place, many, today, the_bell, read_only, the_first_rule, the_change, left_out_and_stopped, the_editor, reasons_in_the_rows, looking_back, another_rule, from_the_editor, before_a_purchase, the_tray, every_width, every_width_of_the_rule]


def main(names):
    with ExitStack() as stack:
        out = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="my-rule-smoke-")))
        capture = Path(os.environ["TRACKER_SCREENSHOT_DIR"]) if os.environ.get("TRACKER_SCREENSHOT_DIR") else None
        if capture:
            capture.mkdir(parents=True, exist_ok=True)
        url = start_app(stack, out)
        errors = []
        expect.set_options(timeout=20_000)       # the first page of a development server may take long on a busy machine
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            visit = Visit(browser, url, capture, errors)
            BRIEFS.update(playwright.request.new_context(base_url=url).get("/api/briefs").json())
            for step in STEPS:
                if names and step.__name__ not in names:
                    continue
                began = time.monotonic()
                step(visit)
                print(f"  {step.__name__}: {time.monotonic() - began:.1f} s", flush=True)
            browser.close()
        assert not errors, errors
    print("my rule browser smoke: ok")


if __name__ == "__main__":
    main(sys.argv[1:])
