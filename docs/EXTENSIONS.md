# Extensions

An extension is a separately installed Python module that adds to the running
backend without a change to any file of the application. A private
installation is then the released application plus its own package, and it
follows each release by upgrading the application alone.

**An extension runs with all of the backend's privileges.** It can read and
change the ledger, the desk store, the settings file with its API keys and
anything else the process can reach. It is not a sandbox: install only code
you wrote or trust as much as the application itself.

## Enabling

```bash
pip install ./my_private_package            # or put its directory on PYTHONPATH
TRACKER_EXTENSIONS=my_private.publisher,my_private.radar make start
```

`TRACKER_EXTENSIONS` is a comma-separated list of importable module names,
read from the environment or the repository's `.env` when the backend starts.
The modules are imported once, in that order, while `backend/main.py` is
imported, after the built-in routes are mounted. When the variable is unset or
empty nothing is imported and the backend behaves exactly as without this
feature. Under Docker, install the package into a backend image of your own
(the shipped one contains only `dashboard/`) and add the variable to the
backend's `environment` list.

## What a module may define

Each is optional.

| Name | Shape | Used |
|---|---|---|
| `routers()` | `[(APIRouter, prefix, tags), ...]`, as in `backend/features.py`; no router with its own `lifespan`, `on_startup` or `on_shutdown` | mounted at import, after the built-in routes |
| `background_tasks()` | `[f(app), ...]`, each returning an async context manager, as in `backend/features.py` | entered at start-up after the built-in tasks, left at shutdown before them |
| `on_close_report(report)` | a function or an `async def` | once per finished close report content, see below |
| module body | `core.agent_tools.register(factory)` (chat tools, see `core/agent_tools/__init__.py`), `core.notify.register_deliverer(function)` (delivery channels, see `core/notify.py`) | at import: before the chat agent builds its tools at start-up, and before anything is published |
| `workbench_pages()` | `[page, ...]`, see [Feishu workbench pages](#feishu-workbench-pages) | by the Feishu workbench, a separate process, at its start; never by the backend |

```python
# my_private/publisher.py
import asyncio
from contextlib import asynccontextmanager

from fastapi import APIRouter
from core import agent_tools, notify
from core.tools import Tool

router = APIRouter()


@router.get("/ping")
def ping():
    return {"ok": True}


def routers():
    return [(router, "/api/ext/publisher", ["飞书发布"])]


@asynccontextmanager
async def refresher(app):
    task = asyncio.create_task(refresh_forever())   # your own loop; it must never block the event loop
    yield
    task.cancel()


def background_tasks():
    return [refresher]


@agent_tools.register
def radar_tools(runtime):
    async def radar_watchlist() -> dict:            # read-only, and async like every tool function
        return {"items": []}
    return Tool(name="radar_watchlist", description="读取雷达关注列表", parameters=[], function=radar_watchlist)


def push(notification, timeout):                    # the deliverer contract of core/notify.py
    ...


notify.register_deliverer(push, timeout=10)


def on_close_report(report):
    send_card(report["trading_date"], report["report"], idempotency_key=report["report_sha"])
```

## The close report hook

`on_close_report(report)` is called when a trading day's close report is
finished, and again each time a report with other content is finished for the
same day: a late entry followed by `--action pipeline`, the Feishu workbench's
report or the assistant's `run_portfolio_pipeline`, whichever process made it.
The report file is in `engine/reports`, or in `TRACKER_REPORTS_DIR` when it is set.
It is read from the pipeline's checkpoint `PORTFOLIO_DIR/pipeline-state/<day>.json`
(which records the hash of the snapshot and of the report it made), not from
the close snapshot routine's run, which makes a day only once
(`core/close_reports.py`).

`report` has `trading_date`, `report` (the Markdown text), `report_sha` (its
SHA-256), `snapshot_sha`, `report_file`, `snapshot_file`, `replaces` (the
`report_sha` of the day's report you were told about before, or `None`) and
`attempt`.

- It runs in a thread of its own, one call per extension at a time, and the
  backend only looks at the pipeline's files after they are written and takes
  none of its locks: a slow, hanging or failing hook cannot break or delay the
  snapshot, the report or another extension.
- A call that raises is made again after 5 minutes, 30 minutes and 2 hours,
  then given up; each failure is listed in the app status.
- At least once: if the backend stops during a call, the call is made again
  once 15 minutes have passed since it began. Use `report_sha` as the
  idempotency key where the receiver takes one.
- The first time an extension's hook runs on a portfolio directory, the reports
  already finished then are recorded as known and not sent. Only checkpoints
  written in the last 7 days are looked at, every minute.
- What was told is kept in `desk-extensions.sqlite3` beside `desk.sqlite3`.
- It needs the engine scripts next to `dashboard/` (a source checkout); the
  Docker backend image has none, so the hook is never called there.

## Guarantees

- **A failing extension does not take the API down, and does not fail
  silently.** A module that cannot be imported, or whose `routers()`,
  `background_tasks()` or `on_close_report` cannot be used, contributes nothing:
  the tool factories and deliverers it registered are removed again. A router
  with its own `lifespan`, `on_startup` or `on_shutdown` is refused the same way
  (stage `router_lifespan`): FastAPI would run it inside the application's
  start-up, where one failure stops the whole API. Start-up work belongs in
  `background_tasks()`, which is isolated: a background task that raises or does
  not finish starting within 10 seconds of awaiting is left out and the others
  run (see "Never block the event loop" below); one that fails to stop is
  logged. Each failure
  is logged with the exception type and stack frames (never the message, which
  can carry data or credentials) and listed by `GET /api/app/status`:

  ```json
  "extensions": [
    {"name": "my_private.publisher", "status": "loaded",
     "provides": ["routers", "background_tasks", "agent_tools", "deliverers", "on_close_report"],
     "started": true, "errors": [{"stage": "on_close_report", "error": "ConnectionError",
                                  "at": "2026-11-20T07:41:02+00:00", "trading_date": "2026-11-20"}]},
    {"name": "my_private.radar", "status": "failed", "stage": "import",
     "error": "ModuleNotFoundError (feishu_sdk)"}
  ]
  ```

  The key is there only when `TRACKER_EXTENSIONS` names a module.
- **Routes are added, never replaced.** Built-in routes are mounted first and
  win a clash of method and path. Put yours under `/api/ext/<name>/`, except
  the routes of an [optional page](#optional-pages).
- **The same middleware.** Extension routes are behind the host allow-list
  (`TRACKER_ALLOWED_HOSTS`, [SECURITY.md](SECURITY.md)) and the CORS rule like
  every built-in route.
- **Optional pages.** The web app shows a page for company reports only when an
  extension provides its routes, see [Optional pages](#optional-pages).
- **Ordering.** Tools registered at import are in the chat agent's tool list
  (built at start-up and again when the model settings are reloaded); a tool
  whose name is taken is skipped and logged. A deliverer registered at import
  receives every notification published afterwards.

## Optional pages

The web app has a page whose data the application does not provide. It appears
in the menu only when its route is mounted, which `GET /api/app/status` then
says in `features` (the key is absent otherwise):

```json
{"mode": "full", "ledger": {"active": true, "revision": 12}, "version": "4.0.0",
 "features": ["research_reports"]}
```

| Feature | Shown when this route exists | Page |
|---|---|---|
| `research_reports` | `GET /api/research/reports` | **Company reports**: a list of company reports and a reader |

An extension that provides `research_reports` answers two routes, both read-only:

- `GET /api/research/reports?limit=N` (`N` from 1 to 500) gives
  `{"items": [report, ...]}`, newest first. The page asks for 20, then for 500.
- `GET /api/research/reports/{report_id}` gives `{"item": report}`, the report
  with its whole text in `markdown`.

A report has these fields; others are ignored:

| Field | Value |
|---|---|
| `report_id`, `symbol`, `company_name`, `title`, `created_at` | text; `symbol` is the bare code, `created_at` an ISO-8601 time |
| `industry_name`, `summary`, `publish_status`, `feishu_doc_url` | text or `null`; `summary` is Markdown |
| `sections_json` | `[{"step_id", "title", "content"}, ...]`, `content` in Markdown |
| `charts_json` | `null` or `{"peer_quotes": [{"symbol", "name", "price", "change_pct", "pe", "turnover"}, ...]}` |
| `metadata_json` | `null` or `{"quote": {...}, "news_counts": {"company", "industry"}, "evidence_urls": [...], "coverage": {"used_items": [...], "missing_items": [...], "evidence_url_count"}}`; every key optional |

Figures are numbers or `null`. Texts are shown as Markdown without HTML. Do not
put anything into an answer that the page's reader may not see: the browser
receives all of it.

## Modes

- **Demo mode** (`TRACKER_DEMO_MODE=1`) loads no extension at all; each is listed
  as `skipped`. The demo must never change data, and the backend cannot tell
  whether an extension's code (its GET routes included) only reads.
- **Lab-only mode** (`TRACKER_LAB_ONLY=1`) loads them, mounts their routes and
  registers their tools and deliverers, as it does the built-in ones, but starts
  no background task and calls no `on_close_report`: it starts no background
  task of its own either.

## What the author must do

- **Changes go through a confirmed proposal.** Anything that changes holdings,
  alert rules, trade plans, the watchlist, lessons or preferences must be
  proposed (`core.proposals.propose`, or a ledger preview) and applied only
  when the user confirms it on the page; a tool says that the user has to
  confirm and never claims the change was made. This is not enforced in code.
- **Protect your own routes.** The backend has no login. A route that writes
  should refuse requests from another site's pages (the `Origin` check of
  `backend/api/setup.py`), validate its input, answer with fixed messages and
  never echo an exception, a key or a token. GET routes must not write.
- **Never block the event loop.** Your routes, your background tasks (their
  start-up included) and your tool functions run on the application's event
  loop. A synchronous call that blocks there, such as an SDK call that waits for
  the network or a lock, stops the whole API, the routine scheduler (so the
  close snapshot starts late) and every extension started after yours, for as
  long as it blocks. Nothing can interrupt it: the 10-second start-up limit only
  covers code that awaits, and a blocked call never gets to an `await`. Run
  blocking work with `await asyncio.to_thread(...)` or in a thread of your own.
  Handle the errors of your own tasks once they run (only a failure to start or
  stop is seen by the backend). `on_close_report` already runs in a thread of
  its own.
- **Do not import another extension's module for what it registers.** A tool
  factory or deliverer counts as the extension whose module (or a module inside
  it) defines the function, so an extension that imports another named
  extension and then fails does not take that one's registrations with it.
  Everything else registered while your module is imported counts as yours and
  is removed if it fails. Put shared code in a module that registers nothing.
- **Do not import `backend.main`.** Your module is imported while it is being
  imported; use the `app` your task factories receive, or `request.app`.
- **Rely only on this page.** The hooks above, `agent_tools.register`,
  `notify.register_deliverer`, the `report` fields and, for workbench pages,
  `feishu_workbench.pages` (`Refused`, `button`, `markdown`, `PageRequest`,
  `CardClick`) are the interface; other modules of the application can change in
  any release.
- Log identifiers and exception types, not amounts, holdings or secrets; text
  shown to the user is Chinese.

## Feishu workbench pages

The Feishu workbench (`dashboard/feishu_workbench`, [FEISHU_WORKBENCH.md](FEISHU_WORKBENCH.md))
is a separate process. A module can add card pages to it with `workbench_pages()`;
that is the only thing the workbench uses of an extension.

**Loading.** The workbench reads `TRACKER_EXTENSIONS` from its own environment
only, not from `.env`: set it in the shell that runs
`python -m feishu_workbench.control start`, which passes its environment on.
The service runs in `dashboard/`, so install the package or put it on
`PYTHONPATH` as an absolute path. At start the workbench imports every module
named there, once, in order, the same modules as the backend: one variable
configures both. It then asks only for `workbench_pages()`. A module without
that function is imported and then left alone. The workbench never calls its
`routers()`, `background_tasks()` or `on_close_report`, and has no chat agent and
publishes no notifications, so what its module body registers is never used
there either. Every named module must therefore be cheap and free of side
effects to import (no threads, connections or files at import), because its body
runs in both processes. A module that cannot be imported, or whose pages are
refused, is logged with the exception type and stack frames and left out; the
workbench starts without it and the backend is not affected. When the variable
is unset or empty, or no module defines `workbench_pages()`, nothing changes:
no action, view or button is added.

```python
# my_private/news.py
from feishu_workbench.pages import Refused, button, markdown


def news_open(request):                    # PageRequest: action, actor, fields, view, model
    return "news_list", {"items": latest_titles(), "page": 0}


def news_list(model, context):             # the card's body, like a built-in view
    return [markdown(title) for title in model["items"]] + [button(context, "news.open", "刷新")]


def news_page(click):                      # CardClick: action, actor, chat, message, value, fields
    batch = sent_batch(click.value.get("batch_id"))       # your own record of the cards you sent
    if batch is None or batch.message_id != click.message:
        raise Refused("资讯卡片已失效。")
    return {"card": {"type": "raw", "data": render_page(batch, click.value.get("page"))}}


def workbench_pages():
    return [{"actions": {"news.open": news_open},
             "views": {"news_list": ("市场资讯", news_list)},
             "external": {"news.page": news_page},
             "entry": ("市场资讯", "news.open")}]
```

A page is a mapping with four optional keys:

| Key | Shape | What it does |
|---|---|---|
| `actions` | `{"ns.name": handle}` | buttons on cards the workbench renders. `handle(request)` runs in the workbench's worker after the press was checked as for a built-in button (allow-listed user, the card's nonce, its session, once per nonce) and returns `(view, model)`, where `view` is one of the same page's views; the workbench renders it as the card's next state |
| `views` | `{"name": (title, build)}` | `build(model, context)` returns the card's body elements; the workbench adds the header (the view's title, or the model's `title`, and the model's `subtitle`) and refuses a card over 28,000 bytes or 200 components. `button(context, action, label, primary=False)` makes a button for one of the page's actions, or `home` (no other built-in action: those act on their own views' models), bound to the card's nonce; `markdown(text)` shows text from outside escaped. The model is stored with the card as JSON; `notice` is for built-in views only |
| `external` | `{"ns.name": click}` | buttons on cards **another process** sent with the bot, whose value is `{"qr_workbench": 1, "action": "ns.name", ...}` and has no `nonce`. `click(request)` runs inside Feishu's callback, which the bridge gives 1.8 seconds, in a thread, possibly several at once. It returns `{}`, `{"toast": {"type": "info", "content": "..."}}` (also `success`, `warning`, `error`; at most 200 characters) and/or `{"card": {"type": "raw", "data": card}}`, which replaces the pressed card and must stay within the same budget. A value over 4,000 bytes is refused before `click` is called |
| `entry` | `(label, "ns.name")` | a button on the home card for one of the page's own `actions` (the first six pages' entries are shown) |

Action names are `namespace.name` (lowercase, up to three dots), and view names
are lowercase words. Built-in names are refused, and so are the workbench's
namespaces: `home.`, `daily.`, `assets.`, `research.`, `reports.` and `home_`,
`daily_`, `assets_`, `research_`, `reports_`, `error_`. A name another module
took first is refused too. A module with one refused page contributes no page at
all. An action whose name ends in `.confirm` is accepted only from a card of one
of the page's own views whose name ends in `_preview`. Such a card lives 15
minutes, as a built-in preview does.

A handler that raises `feishu_workbench.pages.Refused("…")` shows that message,
in Chinese and safe to show: on the card's error state for an action, as an error
toast for a click. Any other exception, a result that is not one of the page's
views, or an answer of another shape shows a fixed message instead, and is
logged with its type (and stack frames for an exception), never its message.

**What an external click means: the trust decision is the page's.** A card
another process sent carries no nonce of the workbench, so the workbench cannot
tell which card was pressed or by whom it was meant to be pressed. For an
`external` action it guarantees only three things:

- the press came through the bot's authenticated bridge;
- the user pressing is on the workbench's allow-list (`allowed_users`);
- the action name is one a page declared `external`.

It does **not** guarantee any of these:

- that the card was sent by your module;
- that the user pressing it is the one it was sent to (anyone allow-listed in
  the chat can press it);
- that the button's other values are the ones you wrote;
- that the press is fresh: an old card can be pressed again at any time, and
  Feishu redelivers.

So `click` must:

- look `request.message` up in its own record of the cards it sent, and refuse
  one it did not send, one that is no longer current, or one sent to another chat
  (`request.chat`) or user (`request.actor`);
- check every value as untrusted input;
- do only what is harmless to repeat, such as showing another page of the same
  content.

Anything that changes data belongs on a card the workbench renders, through an
`actions` page with a `_preview` view and its `.confirm`. Built-in actions
always need their nonce, with or without extensions.
