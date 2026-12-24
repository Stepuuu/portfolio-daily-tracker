"""What the browser checks of the English interface share: ``LOOK`` names what is wrong with a page as it stands (a Chinese
character in a text, a title or a label; wider than the window; a button, link or heading that is cut; a text that runs
out of its panel), ``Look`` is one window that looks, ``serve`` starts the application on fictional data and ``run`` walks
the parts side by side. Set TRACKER_SCREENSHOT_DIR to keep screenshots.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

from runner_date import create_demo_argv

ROOT = Path(__file__).resolve().parents[1]
SCHEME = "light" if os.environ.get("TRACKER_SCREENSHOT_THEME") == "light" else "dark"
NOW = "2026-11-17T10:32:05+08:00"   # a Tuesday, A-share morning session
WIDTHS = {1440: 900, 390: 844}
CAPTURE = Path(os.environ["TRACKER_SCREENSHOT_DIR"]) if os.environ.get("TRACKER_SCREENSHOT_DIR") else None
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
  const words = document.createTreeWalker(main ?? document.body, NodeFilter.SHOW_TEXT), range = document.createRange()
  for (let text; (text = words.nextNode());) {
    const panel = text.parentElement.closest('section, [role=region]')
    if (!text.data.trim() || !panel || text.parentElement.closest('.sr-only, option, table, svg, [class*=overflow-x-auto], [class*=overflow-auto]')) continue
    range.selectNodeContents(text)
    if (shown(text.parentElement) && range.getBoundingClientRect().right > panel.getBoundingClientRect().right + 1) found.push('out of its panel: ' + text.data.trim().slice(0, 60))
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
        self.url, self.width, self.phone, self.wrong, self.looked, self.theirs = url, width, width < 600, [], 0, set()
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
        self.wrong += [f"{self.width} {where}: {found}" for found in self.page.evaluate(LOOK) if not self.is_theirs(found)]
        if CAPTURE:
            self.page.screenshot(path=str(CAPTURE / f"en-{where}-{self.width}.png"))

    def is_theirs(self, found):
        """Chinese that is only in words of the person's own files (``theirs``)."""
        for word in sorted(self.theirs, key=len, reverse=True):
            found = found.replace(word, "")
        return found.startswith("Chinese ") and not re.search("[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]", found)

    def popups(self, where):
        """Everything on the page that explains or lists more: opened, looked at, closed again."""
        buttons = self.page.locator("#main").get_by_role("button", name=re.compile("^(How it is calculated|How the totals are made|More|More actions.*)$"))
        for index in range(min(buttons.count(), 6)):
            if buttons.nth(index).is_visible() and buttons.nth(index).get_attribute("aria-disabled") != "true":
                buttons.nth(index).click()
                self.look(f"{where}-open-{index}")
                self.page.keyboard.press("Escape")


def demo(directory, *options, now=NOW):
    """The small demo with English names in ``directory``, at a fixed time."""
    subprocess.run(create_demo_argv("--output", str(directory), "--ledger", "--language", "en", "--today", now[:10], *options),
                   check=True, stdout=subprocess.DEVNULL)
    set_time(directory, directory, now)


def set_time(source, directory, now=NOW):
    script = json.loads((source / "fake_quotes.json").read_text(encoding="utf-8"))
    (directory / "fake_quotes.json").write_text(json.dumps({**script, "now": now}, ensure_ascii=False), encoding="utf-8")


def serve(stack, directory, app="backend.main:app", **environment):
    """The application on the data of ``directory``, writable; its address."""
    out = directory.parent
    backend_port, frontend_port = port(), port()
    env = {**os.environ, "PORTFOLIO_DIR": str(directory), "TRACKER_CONFIG_FILE": str(out / f"{directory.name}.json"),
           "TRACKER_LAB_DIR": str(out / f"{directory.name}-lab"), "TRACKER_QUOTE_SOURCE": "fake", "TRACKER_DEMO_MODE": "0",
           "TRACKER_LAB_ONLY": "0", "TRACKER_ALERTS_ENABLED": "0", "PYTHONPATH": str(ROOT / "dashboard"),
           "BACKEND_PORT": str(backend_port), "FRONTEND_PORT": str(frontend_port), **environment}
    backend = subprocess.Popen([sys.executable, "-m", "uvicorn", app, "--port", str(backend_port), "--log-level", "warning"],
                               cwd=ROOT / "dashboard", env=env)
    stack.callback(stop, backend)
    frontend = subprocess.Popen(["node", "node_modules/vite/bin/vite.js"], cwd=ROOT / "dashboard" / "frontend", env=env)
    stack.callback(stop, frontend)
    ready(f"http://127.0.0.1:{backend_port}/health", backend)
    ready(f"http://127.0.0.1:{frontend_port}", frontend)
    return f"http://127.0.0.1:{frontend_port}"


def walk(part, width, url, locale="en-US"):
    """What is wrong in one part, by name; a part that cannot go on is one more thing wrong."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE"),
                                             headless=True, args=["--no-sandbox"])
        try:
            look = Look(browser, url, width, locale)
            try:
                part(look)
            except Exception as error:   # noqa: BLE001  reported with the others, and the run fails
                look.wrong.append(f"{width} {part.__name__}: {str(error)[:700]}")
                if CAPTURE:
                    look.page.screenshot(path=str(CAPTURE / f"en-failed-{part.__name__}-{width}.png"))
            return look.wrong, look.looked
        finally:
            browser.close()


def run(jobs):
    """Every ``(part, width, address[, locale])``, or only the parts named as arguments; fails with everything that is wrong."""
    jobs = [job for job in jobs if job[0].__name__ in sys.argv[1:] or not sys.argv[1:]]
    if CAPTURE:
        CAPTURE.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(min(8, os.cpu_count() or 4)) as pool:
        results = list(pool.map(lambda job: walk(*job), jobs))
    problems = [problem for wrong, _ in results for problem in wrong]
    assert not problems, "\n" + "\n".join(problems)
    print(json.dumps({"looked_at": sum(looked for _, looked in results), "language": "passed"}))
