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
| `dashboard/core/{texts,texts_en}.py`, `backend/language.py` | what the backend says, its English, and the language of an answer |
| `dashboard/core/lab_*.py`, `research_agent.py` | research lab: datasets, jobs, agent, MCP bridge |
| `dashboard/backtesting/` | data, broker rules and fees, presets, run service, parameter search |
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
```

## Rules that hold everywhere

- Only a confirmed proposal changes the ledger. The assistant and extensions propose.
- Money and quantities are decimal strings, never floats.
- An unknown figure is `null` with a reason, shown as **Unavailable**. It is never 0.
- Stored text is Chinese in both languages. Only an answer to a page that asks for English (`X-Tracker-Language: en`) is
  translated, as the last step.
- A read never writes: no file created, no schema changed (`tests/test_reads_never_write.py`).
- Demo mode refuses writes in `backend/main.py`; tests use fictional data and no network.
- Text from providers or from your notes reaches the model only as fenced, untrusted data.

## Common changes

- **A page:** a file in `pages/`, one line in `routes.tsx`, a service, rules in `features/`, a Node test.
- **A text:** `t()` or `msg()` with the Chinese, and its English in the dictionary ([CONTRIBUTING.md](../CONTRIBUTING.md)).
- **An endpoint:** a router in `backend/api/`, one line in `backend/features.py`, a test beside `tests/test_*_api.py`.
- **An assistant tool:** a file in `core/agent_tools/`; tools read or propose, never write
  ([AGENT_TOOLS.md](../dashboard/docs/AGENT_TOOLS.md), in Chinese).
- **Private additions:** an extension package, without changing this repository ([EXTENSIONS.md](EXTENSIONS.md)).
