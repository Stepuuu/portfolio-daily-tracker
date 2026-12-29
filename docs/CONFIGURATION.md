# Configuration

English · [中文](CONFIGURATION_CN.md)

Nothing is required. The setup wizard (`/setup`) saves the chat model and the fees of your accounts. Everything else
is an environment variable, listed here. Restart the backend after a change.

## Where to set a variable

| How you run it | Where to put variables |
|---|---|
| `make start`, `make backend`, `make tour`, `make demo`, `make lab` | the shell, for example `TRACKER_CLOSE_SNAPSHOT=0 make start`, or a file named `.env` at the repository root |
| Docker Compose | the `environment` list of the `backend` service in `docker-compose.yml`. By default only `TRACKER_ALLOWED_HOSTS`, `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` are passed on from `.env` |
| `make snapshot`, the scripts in `engine/scripts/`, `scripts/research.py` | the shell only |
| The Feishu companion | the shell it is started from, and its own `config.json` ([FEISHU_WORKBENCH.md](FEISHU_WORKBENCH.md)) |

**What reads `.env`:** the backend, when it starts, and Docker Compose, for the values used in `docker-compose.yml`. A
variable already set in the shell wins over the file.

**What does not read it:**

- `start.sh`. The variables it uses itself (`BACKEND_HOST`, `BACKEND_PORT`, `FRONTEND_HOST`, `FRONTEND_PORT`, `PYTHON`,
  `BACKEND_START_TIMEOUT`) must be in the shell.
- The engine scripts when you run them yourself. If `PORTFOLIO_DIR` is only in `.env`, `make snapshot` works on
  `engine/portfolio` instead. The close snapshot that the backend starts gets the backend's variables.
- `make setup`, `make test` and the demo generator, which also always use `python3`, whatever `PYTHON` says.

`.env.example` is a template. Copying it is optional.

## Data and modes

| Variable | Default | Meaning |
|---|---|---|
| `PORTFOLIO_DIR` | `engine/portfolio` (`/app/portfolio` in Docker) | the ledger, the desk store, snapshots and older holdings files |
| `TRACKER_REPORTS_DIR` | `engine/reports` | the daily Markdown reports (`portfolio-YYYYMMDD.md`). Use an absolute path. Inside `PORTFOLIO_DIR` they are backed up with the data |
| `TRACKER_CONFIG_FILE` | `config.json` in `dashboard/` (in Docker: `/app/data/config.json`, in the `dashboard-data` volume) | the model settings and keys that the wizard saves |
| `TRACKER_BACKTEST_DIR` | `dashboard/data` | for backtests: stored prices, records, and the versions of your strategies |
| `TRACKER_LAB_DIR` | `dashboard/data/lab` | data of the research lab |
| `TRACKER_DEMO_MODE` | off | `1`: fictional data, read-only. Set by `make tour` and `make demo` |
| `TRACKER_LAB_ONLY` | off | `1`: research and settings only. Set by `make lab` |
| `QR_PORTFOLIO_DIR` | none | older name, used by the backend and the Feishu companion when `PORTFOLIO_DIR` is not set. The engine scripts ignore it |

## Access and start-up

| Variable | Default | Meaning |
|---|---|---|
| `TRACKER_ALLOWED_HOSTS` | `localhost`, `127.0.0.1`, `[::1]`, `backend` | more host names the API answers for and accepts changes from, separated by commas. Needed when you open the app under an address other than `localhost`. Read [SECURITY.md](../SECURITY.md) first |
| `BACKEND_HOST`, `BACKEND_PORT` | `127.0.0.1`, `8000` | address of the backend. Compose uses only the port |
| `FRONTEND_HOST`, `FRONTEND_PORT` | `127.0.0.1`, `3000` | address of the web app. Compose uses only the port |
| `PYTHON` | `python3` | interpreter used by `start.sh` and the shell scripts of the engine |
| `BACKEND_START_TIMEOUT` | `30` for `start.sh`, none for Compose | seconds the backend may take to start, from 1 to 3600. `start.sh` gives up after it. Compose ignores failed health checks during it, and does read it from `.env` |

## Quotes

By default Eastmoney is asked first, then Tencent, then Yahoo, each only for what the one before could not price.

| Variable | Default | Meaning |
|---|---|---|
| `TRACKER_QUOTE_SOURCE` | all three | `eastmoney`, `tencent` or `yahoo`: only that source. Tencent has no exchange rates, so with `tencent` they still come from Yahoo, then Eastmoney. `fake`: scripted quotes from `PORTFOLIO_DIR/fake_quotes.json` |
| `TRACKER_EASTMONEY_PROXY` | off | `1`: reach Eastmoney through the proxy of the environment instead of directly |
| `TRACKER_TENCENT_PROXY` | off | `1`: the same for Tencent |
| `TRACKER_YAHOO_PROXY` | `HTTPS_PROXY` | proxy address for Yahoo quotes on the pages |
| `TRACKER_SYMBOL_INDEX` | on | `0`: do not download the name list of A shares and ETFs. Search by code still works |
| `TRACKER_NAME_LOOKUP` | on | `0`: the Feishu card does not ask Tencent for the names of securities that are in no local list |

The close snapshot uses the `proxy` setting in the portfolio's `config.json` for Yahoo, not `TRACKER_YAHOO_PROXY`.

## Alerts and daily routines

| Variable | Default | Meaning |
|---|---|---|
| `TRACKER_ALERTS_ENABLED` | on | `0`: alerts are not checked |
| `TRACKER_ALERT_INTERVAL_SECONDS` | `5` | seconds between two checks, from 1 to 300 |
| `TRACKER_CLOSE_SNAPSHOT` | on | `0`: no automatic close snapshot. Its time, 15:40, is fixed |
| `TRACKER_PREMARKET`, `TRACKER_PREMARKET_TIME` | on, `08:45` | the brief before the open, and its time in Beijing |
| `TRACKER_POSTMARKET`, `TRACKER_POSTMARKET_TIME` | on, `15:45` | the brief after the close, and its time in Beijing |
| `TRACKER_MY_RULE` | on | `0`: **My rule** does not look by itself in the evening, so no notification tells you when it asks for a sale; the pages still show it. Its time, 17:30 in Beijing, is fixed |
| `TRACKER_FACTS` | on | `0`: company announcements and results days are neither read (08:15 and 21:40 in Beijing, both fixed) nor shown |
| `TRACKER_BRIEF_COMMENTARY` | off | `1`: add a comment by the chat model to the briefs |

## Assistant

| Variable | Default | Meaning |
|---|---|---|
| `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` | none | keys for the official addresses. A key set here wins over one saved by the wizard |
| `TRACKER_AGENT_BREADTH` | off | `1`: tools for market breadth and sectors |
| `TRACKER_AGENT_CLS_FLASH` | off | `1`: the news flash tool of CLS, a Chinese financial news service |
| `CLAUDE_SKILLS_DIR` | none | a directory of extra skill files for the assistant's instructions |

## Research and extensions

| Variable | Default | Meaning |
|---|---|---|
| `TRACKER_NEWS_SIGNALS_DB` | none | optional absolute path to a local SQLite store of public news, opened read-only for portfolio insights. See [Architecture](ARCHITECTURE.md#portfolio-research) |
| `TRACKER_ALLOW_CUSTOM_STRATEGIES` | off | `1`: allow writing and running Python strategies in the backtester. Each runs in a process of its own that ends when it takes too long; this guards against accidents and is not a security boundary, so run only code you trust. Rules and factor ranking need no switch |
| `TRACKER_STRATEGY_DIR` | `dashboard/backtesting/strategies/custom` | where your own strategies are kept, one file each. `docker-compose.yml` sets `/app/data/strategies`: the default would be inside the image and lost when it is built again |
| `TRACKER_LAB_PLUGINS` | none | research plugins to load ([RESEARCH_EXTENSIONS.md](RESEARCH_EXTENSIONS.md)) |
| `TRACKER_LAB_URL` | `http://127.0.0.1:8000` | the backend used by `scripts/research.py` |
| `TRACKER_URL` | `http://127.0.0.1:8000` | the backend used by the MCP bridge of the research lab |
| `TRACKER_ACCESS_TOKEN` | none | sent by the MCP bridge as a bearer token, for a gateway in front of the backend. The backend itself does not check it |
| `TRACKER_EXTENSIONS` | none | Python modules that add pages, tools or notification channels, separated by commas. They run with all rights of the backend ([EXTENSIONS.md](EXTENSIONS.md)) |

[Portfolio insights](FULL_GUIDE.md#portfolio-insights) uses the chat model under **Settings › Model**. Use **Gather evidence** to check sources and dates. Then run **Multi-agent research** and look for the cross-check and citations. Set the optional schedule on that page. It starts disabled.

## Feishu and engine scripts

| Variable | Default | Meaning |
|---|---|---|
| `FEISHU_APP_ID`, `FEISHU_APP_SECRET` | none | the bot used by the Feishu companion, unless it reads them from an OpenClaw configuration |
| `QR_WORKBENCH_CONFIG` | `data/feishu-workbench/config.json`, from the directory it is started in | the companion's configuration file |
| `QR_WORKBENCH_BRIDGE_URL`, `QR_WORKBENCH_BRIDGE_TOKEN_FILE`, `QR_WORKBENCH_ACCOUNT_ID` | see the [guide](FEISHU_WORKBENCH.md) | set for the OpenClaw process, not for the backend |
| `CONDA_ENV`, `CONDA_EXE` | none, `conda` | run the engine's scripts in this conda environment |
| `OPENCLAW_HOME`, `NVM_SH` | your home directory, `~/.nvm/nvm.sh` | where the daily pipeline finds OpenClaw and Node when it pushes the report |

The chat that receives the daily report is not a variable: it is `feishu_chat_id` in the portfolio's `config.json`.
