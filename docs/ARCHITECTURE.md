# Architecture

One backend process, one web app, files on disk. The confirmed ledger is the only record of holdings;
everything else is derived from it or stands beside it.

## Where things are

| Path | What it is |
|---|---|
| `dashboard/backend/` | FastAPI. `main.py` starts it, `features.py` registers most routers and the background tasks, `api/*.py` has one file per area; its docstring is the API contract |
| `dashboard/core/ledger.py` | events, proposals, confirmation, replay |
| `dashboard/core/market/` | quotes (Eastmoney, Tencent, Yahoo), trading calendar, daily bars, valuation, the Today payload |
| `dashboard/core/{alerts,routines,importers,agent_tools}/` | alert monitor; close snapshot and briefs; broker files; the assistant's tools |
| `dashboard/core/{plans,proposals,watchlist,notify,desk_store}.py` | the desk: what you plan and watch, stored in `desk.sqlite3` |
| `dashboard/core/{portfolio_days,performance,trade_review}.py` | reads the daily records; returns and sources; trade review |
| `dashboard/core/{rule_check,my_rule}/` | 按规则对账: your trades beside one rule for selling; 我的规则: the rule in force, what it asked for and your reasons |
| `dashboard/core/facts/` | company announcements, results days and figures, each with the time it was published and first seen; `timeline.py`: what was known at each of your trades |
| `dashboard/core/financials.py`, `core/facts/statements.py` | current financial statements, reporting currency, comparable fiscal periods and per-listing cache |
| `dashboard/core/portfolio_research/` | evidence collection, agents, job queue and schedule |
| `dashboard/core/routines/evening_notice.py` | makes one notification of what the post-market brief, my rule and the announcements say on one day |
| `dashboard/core/{texts,texts_en}.py`, `core/texts_en_backtest/`, `backend/language.py` | what the backend says, its English (the backtester has a dictionary of its own), and the language of an answer |
| `dashboard/core/lab_*.py`, `research_agent.py` | research lab: datasets, jobs, agent, MCP bridge |
| `dashboard/backtesting/` | the backtester; see [How a backtest runs](#how-a-backtest-runs) |
| `dashboard/{agents,providers}/` | the assistant's loop; model, news and older quote providers |
| `dashboard/feishu_workbench/` | the Feishu card service, a process of its own |
| `dashboard/frontend/src/` | React. `routes.tsx` is the page table; see below |
| `engine/scripts/` | snapshot, report and daily pipeline, run by the backend or by hand; demo generators |
| `openclaw/` | the bridge from OpenClaw to the Feishu service, and an agent skill |
| `tests/` | pytest; `browser_*smoke.py` drive a real browser on fictional data |

Frontend layers: `pages/` (one per route) → `components/` (by area; `ui/` is the shared kit) →
`features/` (pure TypeScript: rules and wording, tested in Node) → `services/` (HTTP) and `lib/` (formatting).
`i18n/en/` has the English of every text; the Chinese text in the code is its key.

## How data flows

```
Record an entry / broker file / assistant / Feishu card
        │  propose (nothing changes yet)
        ▼
   proposal ── you confirm ──▶ ledger.sqlite3 ── replay ──▶ holdings, cash, cost
                                                                │
        live quotes + exchange rates ───────────────────────────┼──▶ Today, alerts, briefs
                                                                │
        15:40 close snapshot (engine/scripts, a child process) ─┴──▶ snapshots/, history.csv, reports/
                                                                          │
                                       ledger trades + index closes ──────┴──▶ Returns & drawdown, Trade review

        17:30 my rule (ledger + daily bars, core/my_rule) ───────────┬──▶ desk.sqlite3 ──▶ Daily brief, Today,
        08:15, 21:40 announcements (public source, core/facts) ──────┘                     one notification an evening
```

## Portfolio research

- `GET /api/financials?ticker=…` reads the saved figures. `POST /api/financials/refresh` accepts a JSON object with a
  `ticker` field. A fresh result can be reused for 24 hours. A successful download is cached under `PORTFOLIO_DIR/financials/`.
  The historical trade chart keeps its own evidence rules.
- Under `/api/portfolio-research`, read `GET /portfolio` for the selectable holdings. Submit `POST /runs` with
  `account` (null for all), `tickers` (empty for all in scope), `question`, `language` (`zh` or `en`), `mode` (`manual` or `agent`)
  and an optional `client_request_id`. Poll `GET /runs/{id}`, cancel with `POST /runs/{id}/cancel` or list the last 50 with
  `GET /runs`. Jobs and their results live in `desk.sqlite3`. `GET /schedule` and `PUT /schedule` read and set the
  same scope plus `enabled`, `time` (Beijing, `HH:MM`) and `weekdays` (Monday 1 to Sunday 7).
- Public release lists are cached in `PORTFOLIO_DIR/research-public-feeds.json`. The optional `TRACKER_NEWS_SIGNALS_DB`
  is opened read-only. The `signals` table needs `id`, `source`, `source_name`, `content`, `url`, `published_at` and
  `created_at` (UTC). Only use it for public material. Without it the other sources still work.

## Event lab

The full app keeps event datasets and training records in `PORTFOLIO_DIR/microstructure.sqlite3`. Under
`/api/microstructure`, use `GET /template` for the CSV columns, `POST /datasets` for a CSV body or
`POST /datasets/example` for synthetic data. For alternative headers, the `mapping` query parameter is a
JSON object mapping standard field names to input headings. Submit `POST /runs` with `dataset_id` and the
training settings, then read `GET /runs/{id}`. Use `POST /runs/{id}/cancel`, `POST /runs/{id}/predict`
or `GET /runs/{id}/export` for cancellation, a prediction or a JSON model. Delete associated runs before
deleting their dataset.

## How a backtest runs

```
POST /api/backtest/runs ─▶ run_plan.py: what is asked for, every default filled in
        ─▶ data/repository.py: traded prices, dividends and splits, trading days, checks of the data
        ─▶ engine.py + broker/: one trading day after another ─▶ a record of every order, fill, event and day
        ─▶ analyzer/referee.py: a second program works the record out again; another account: the run fails; a fill against the rules: "Do not use"
        ─▶ analyzer/{measures,robust,trust}.py: figures, luck, the eight checks ─▶ page_result.py ─▶ history/
```

| Path in `dashboard/backtesting/` | What it is |
|---|---|
| `contracts.py` | the types that the parts hand to each other, and the arithmetic of adjusting and rounding |
| `data/` | `sources.py` asks, `actions.py` decides which dividend is believed, `store.py` keeps, `checks.py` judges |
| `broker/` | `simulated.py` fills orders, `ledger.py` holds the money (`Decimal`, cents), `market_rules.py` and the JSON tables have the dated rules |
| `strategies/` | rules (`spec.py`, `rules.py`), own code (`authoring.py` for classes, `columns.py` for functions), indicators, templates, saved files (`library.py`) |
| `sandbox.py`, `sandbox_child.py` | own code runs in a child process |
| `analyzer/` | figures, the second program, the look-ahead test, statistics of luck |
| `sweep*.py` | searches |
| `portfolio/` | several stocks in one account: `service.py` runs, `plan.py` and `spec.py` check what is asked, `account.py` and `engine.py` trade, `methods.py` decides, `rates.py` exchanges, `referee.py` is its second program, `compare.py` and `trust.py` judge, `now.py` answers what to hold now |
| `golden_ledgers.json`, `selfcheck.py` | accounts worked out by hand; the program checks itself against them after an update |

The second programs (`analyzer/referee*.py`, `portfolio/referee.py`) import nothing from the engines or the broker, and a test keeps it that way.
Do not mend one by copying from the other: that they are two is the point.

## Rules that hold everywhere

- Only a confirmed proposal changes the ledger. The assistant and extensions propose.
- Money and quantities are decimal strings, never floats.
- An unknown figure is `null` with a reason, shown as **Unavailable**. It is never 0.
- Stored text is Chinese in both languages. Only an answer to a page that asks for English (`X-Tracker-Language: en`) is
  translated, as the last step.
- A read never writes: no file created, no schema changed (`tests/test_reads_never_write.py`).
- What was announced or asked for on a day stays as it was known then. A later version stands beside it.
- Demo mode refuses writes in `backend/main.py`; tests use fictional data and no network.
- Text from providers or from your notes reaches the model only as fenced, untrusted data.

## Common changes

- **A page:** a file in `pages/`, one line in `routes.tsx`, a service, rules in `features/`, a Node test.
- **A text:** `t()` or `msg()` with the Chinese, and its English in the dictionary ([CONTRIBUTING.md](../CONTRIBUTING.md)).
- **An endpoint:** a router in `backend/api/`, one line in `backend/features.py`, a test beside `tests/test_*_api.py`.
- **A fee, a price limit or another market rule:** a dated row in the JSON tables of `dashboard/backtesting/broker/`, or in
  `market_rules.py` and, on its own, in `analyzer/referee_rules.py`; a test with a date before and after the change.
- **An assistant tool:** a file in `core/agent_tools/`; tools read or propose, never write
  ([AGENT_TOOLS.md](../dashboard/docs/AGENT_TOOLS.md), in Chinese).
- **Private additions:** an extension package, without changing this repository ([EXTENSIONS.md](EXTENSIONS.md)).
