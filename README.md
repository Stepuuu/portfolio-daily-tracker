<div align="center">

# Portfolio Daily Tracker

### Did your trading help, or would sitting still have done better?

A self-hosted record and review of your own trades in mainland Chinese (A-share), Hong Kong and US stocks.<br>
One person, one computer, no broker login, no orders. **The interface is in English and Chinese**; [some pages](docs/LIMITATIONS.md#english-interface) are in Chinese only so far, and the [full guide](docs/FULL_GUIDE.md) explains their labels.

[![Checks](https://github.com/Stepuuu/portfolio-daily-tracker/actions/workflows/checks.yml/badge.svg)](https://github.com/Stepuuu/portfolio-daily-tracker/actions/workflows/checks.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

English · [中文](README_CN.md) · [Full guide](docs/FULL_GUIDE.md) · [Changelog](CHANGELOG.md) · [Roadmap](docs/ROADMAP.md)

</div>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/hero-dark.webp">
  <img src="docs/images/hero.webp" alt="The Today page in front, returns against an index behind it, and the same app on a phone, all on invented data">
</picture>

*Everything in the pictures is invented. They show the Chinese interface. Red means up and green means down, as is usual in China; the English interface keeps these colours.*

Several accounts, three markets, three currencies: did you make money this year? Type your trades or import them from a file. From public quotes the app works out what every account is worth in yuan (CNY), and then helps you look back at your own decisions.

It is strict about three things:

- **It compares you with not trading.** For every stock you see what your own buys and sales added or cost, against leaving the shares alone.
- **It says when a number is shaky.** Every price shows its source and time. A value that rests on an unverified price is marked 估算 (estimated). One that cannot be computed shows 不可用 (unavailable), never 0.
- **It books nothing until you confirm.** You first see cash, shares and cost before and after. Every entry can be reversed later.

## Try it in two commands

You need Linux or macOS, Python 3.10+, Node.js 22.12+ and Bash 4.3+ (macOS ships an older Bash: run `brew install bash` first). On Windows use WSL. Get the code:

```bash
git clone https://github.com/Stepuuu/portfolio-daily-tracker.git
cd portfolio-daily-tracker
python3 -m venv .venv && source .venv/bin/activate
```

Then:

```bash
make setup     # about a minute, depending on your connection
make tour-en   # ready in about ten seconds; make tour has Chinese names
```

Open http://localhost:3000. The page is in the language of your browser; the button in the header (**中文** or **EN**) changes it, on a phone it is under More (更多). Three places to click first:

1. any stock in the list of holdings on the first page;
2. **Returns & drawdown** (收益与回撤), in the menu on the left;
3. **Trade review** (交易复盘), further down in the same menu. This page and the one before are still in Chinese.

In a narrow window the menu shows only icons: 2 is a tab behind the house, 3 a tab behind the flask.

You are looking at the invented investor of most pictures on this page, brought up to yesterday, so the figures change from day to day. No sign-up, no API key. The tour is read-only and never touches your own data. Stop it with `Ctrl C`.

Rather watch first? This takes 26 seconds:

![A tour in six scenes with English captions: Today, returns against an index, a stock with the owner's trades on its candles, trade review, a comparison of trading rules, and the app on a phone](docs/images/tour.gif)

## The questions it answers

### Did my own buying and selling help?

**交易复盘** (trade review) sets your result beside the one you would have had by leaving the shares alone. In this picture the trades made the loss on stocks ¥214,186 smaller (estimates included), and each bar shows what one stock contributed. What cannot be compared fairly is left out, and the page says why.

![Trade review: the effect of the owner's buying and selling, in total and for each stock](docs/images/trades.png)

### Did I make money this year, and did I beat the index?

**收益与回撤** (returns and drawdown): the portfolio in this picture lost ¥151,193 this year and is still 7.72 percentage points ahead of its index, the CSI 300 of large mainland stocks. The return leaves out the effect of money you paid in or took out. The page also shows the deepest fall, each month, and the holdings that caused the result. It works from the closing values the app saves each day, so returns begin when you begin to use it.

![Returns and drawdown: the portfolio against an index, the drawdown, and the profit or loss of each holding](docs/images/performance.png)

### Where did I buy and sell this one?

Every stock has a page of its own. The candles carry your buys (▲), your sales (▼) and your average cost. Below them are your position, plans, alerts, backtests and notes. A new note never overwrites an old one, so you can still read what you thought at the time.

![A stock's page: candles with the owner's own trades and average cost](docs/images/stock.png)

### What needs a look today?

On mainland trading days a brief is ready at 08:45 Beijing time (UTC+8): how far each holding is from its stop and target, and which plans are due for review. A second one at 15:45 checks the day's trades against your plans. The investor in this picture gets two warnings. The plan was to buy at 58–61 and to hold 1,200 shares; the trade was at 62 and brought the holding to 1,300.

<img src="docs/images/brief-check.png" width="520" alt="Part of the brief after the close: one buy above the planned entry range, and more shares than planned">

### What if I had followed a rule instead?

Try three simple rules (moving average, rebound after a fall, breakout) on up to six stocks and compare each with simply holding, the first column of this picture. Here 7 of 18 combinations did better than holding, and the page itself says that a result from fewer than five trades is probably luck. A-shares follow the exchange's rules: lot sizes, daily price limits, no selling before the next trading day. Fees and trading taxes are included, tax on dividends is not. It describes the past and is not a forecast.

<img src="docs/images/compare.png" width="560" alt="Three rules on six invented stocks, in percentage points ahead of or behind holding each stock; 7 of 18 are ahead">

<details>
<summary><b>Everything in the app, page by page, with the Chinese menu labels</b></summary>

| Page | What is there |
|---|---|
| 今日 Today | total assets, the day's profit, cash per currency, margin debt, weights, the largest movers, and what needs your attention |
| 收益与回撤 Returns and drawdown | against the CSI 300, Hang Seng or S&P 500; monthly returns; results by holding, account or market |
| 行情 Market | index cards, a watchlist of up to 200 securities, search by code or name with `Ctrl K` |
| 提醒 Alerts | a stop, a target, a daily move or a position weight, checked while the backend runs ([picture](docs/images/alerts.png)) |
| 账本 Ledger | record an entry, all entries, holdings and cost, import |
| 计划与复盘 Plans and review | the daily brief, trade plans, notes with a review date |
| 回测 Backtest | one rule on one stock in detail ([picture](docs/images/backtest-result.png)), several rules side by side, or a parameter search checked on data the search did not see |
| 交易复盘 Trade review | your trades against leaving the shares alone |
| 工作台 Research lab | repeatable experiments on daily bars, by hand or with an agent: [docs/RESEARCH.md](docs/RESEARCH.md) |
| 公司研报 Company reports | only when an [extension](docs/EXTENSIONS.md#optional-pages) provides them |
| 设置 Settings | accounts and fee rates, chat model, quotes, alerts and routines, backup and export, light or dark theme |

The pages follow the light or dark theme of your system and [fit a phone](docs/images/today-mobile.png).

</details>

## Getting your trades in

**Type one.** Press `N` for 记一笔 (record an entry). You then see what will change: 确认入账 (confirm) books it, 返回修改 (go back) does not. If the trade leaves your own plan, you get a warning. The app does not stop you, because the ledger records what really happened. The fee is estimated from your rates; for Hong Kong and US stocks enter those once in the settings.

<img src="docs/images/entry-review.png" width="420" alt="Checking an entry before it is booked: cash, shares and cost before and after, and a warning from the trade plan">

**Or import a file,** as CSV, TXT, XLS or XLSX. Rows it cannot read with certainty wait for you, a file imported twice adds nothing, and balances in the file are compared with your ledger.

- *From a Chinese broker:* trade confirmations, cash statements and positions, with presets for Tonghuashun (同花顺), East Money (东方财富) and Tongdaxin (通达信). The presets were written from published column names, not from real files, so check the columns and correct them if needed.
- *From any other broker:* copy your trades into the app's own CSV template, which has English column names. Press 下载模板 (download the template) on the import page. See [docs/IMPORT.md](docs/IMPORT.md).

<details>
<summary>See the preview of an invented broker file</summary>

![Import preview: the state of every row, and the comparison with the balances in the file](docs/images/import-preview.png)

</details>

## What it does not do

- **Connect to a broker.** It never asks for a broker password and cannot place an order.
- **Give investment advice.** It reports numbers and the rules you set. It does not tell you what to buy.
- **Promise real-time prices.** Quotes come from public endpoints (Eastmoney, Tencent, Yahoo) that can be late or stop. To fetch them the app sends these services the codes of what you hold or watch, never quantities or amounts. [A late price is never shown as live](docs/LIMITATIONS.md#what-the-label-of-a-price-means).
- **Serve several users.** There is no login: anyone who can reach the port can read and change your records. Keep it on your own machine, and read [SECURITY.md](SECURITY.md) before you open it from a phone or another computer.
- **Cover every market or currency.** Cash can be in CNY, HKD or USD, and totals are in CNY. The Beijing exchange and B shares are not supported. Hong Kong shares bought through a mainland broker (Southbound Stock Connect, 港股通) can be imported but not typed. The rest is in [Known limitations](docs/LIMITATIONS.md).

## Use it with your own data

```bash
source .venv/bin/activate   # in every new terminal
make start                  # on your machine, after make setup
```

or, with Docker and without Python or Node:

```bash
docker compose up -d
```

Open http://localhost:3000. A setup wizard creates your account and its opening balance: 从零开始 (from scratch), 导入券商文件 (from a broker file) or 迁移旧版持仓 (from the files of version 3.2). You can skip any step and come back to it. No file needs editing.

Leave the backend running, and a mainland trading day looks like this (Beijing time, UTC+8). Started later, the app catches up on that day; a day on which it did not run is not made up.

| When | What happens |
|---|---|
| 08:45 | the brief before the open is ready |
| While a market is open | the Today page follows its prices, and alerts appear under the bell in the app |
| After a trade | press `N`, or import your broker's file at the end of the day or week |
| 15:40 | the closing values and a report are saved; with a Hong Kong holding, at 16:10 or a little later. US stocks count at the New York close of the night before |
| 15:45 | the brief after the close compares the trades recorded so far with your plans |

- **Under Docker the closing values are not saved by themselves**, and returns need them. [Alerts and routines](docs/ALERTS_AND_ROUTINES.md#running-it) has the command to run on the host, which needs Python there.
- If the backend is slow to start, allow it longer: `BACKEND_START_TIMEOUT=120 make start`.
- The backend listens on 127.0.0.1:8000 and the web app on 127.0.0.1:3000. Ports, quote sources, proxies and the rest: [docs/CONFIGURATION.md](docs/CONFIGURATION.md).
- `make demo-en` is a smaller tour, also read-only, that has trade plans, alerts and a proposal waiting for confirmation (`make demo` with Chinese names). `make lab` starts only the research pages.

## The assistant proposes, you decide

Everything above works without it. If you want one, connect DeepSeek, OpenAI, Anthropic or any OpenAI-compatible endpoint, including a local one.

- **It can read** your valuation, trades, plans, alerts, notes, price history and news.
- **It can only propose.** Entries, alerts, plans and the conclusions it would like to remember are previews that you confirm or discard.
- News and notes are passed to the model as untrusted data. Numbers in an answer that appear nowhere in its data get a footnote.
- Your question, the portfolio figures and any image you add are sent to the model provider you chose.

## Your data and backups

Everything is in files on your computer. Under 设置 › 备份与导出 (settings, backup and export) press 下载账本备份 (the ledger) and right after it 下载桌面数据备份 (alerts, plans and the rest), and book nothing in between. They cover the first two files below; copy the others yourself if you want to keep them. [How to restore](docs/FULL_GUIDE.md#backup-and-restore) · [Upgrading from 4.0](CHANGELOG.md#upgrading-from-40) · [Upgrading from 3.2](docs/FULL_GUIDE.md#upgrading-from-v32)

| Where | What |
|---|---|
| `engine/portfolio/ledger.sqlite3` | every confirmed entry, and your research notes |
| `engine/portfolio/desk.sqlite3` | alerts, plans, watchlist, briefs, imports, fee rates |
| `engine/portfolio/snapshots/`, `history.csv` | the closing values of each day |
| `engine/reports/` | the daily reports |
| `dashboard/data/` | the assistant's memory and conversations, backtest and research data |
| `dashboard/config.json`, `.env` | model settings and API keys |

Under Docker, `dashboard/data/` and the model settings are in the volume `dashboard-data` instead.

## Documentation

| | |
|---|---|
| [Full guide](docs/FULL_GUIDE.md) | every page, step by step, with the Chinese labels explained |
| [Configuration](docs/CONFIGURATION.md) · [Known limitations](docs/LIMITATIONS.md) | settings, and what does not work or stays manual |
| [Ledger](docs/LEDGER.md) · [Import](docs/IMPORT.md) · [Accounting](docs/ACCOUNTING.md) | how entries are booked and figures computed |
| [Alerts and routines](docs/ALERTS_AND_ROUTINES.md) · [Security](docs/SECURITY.md) | what runs by itself, and what is protected |
| [Research lab](docs/RESEARCH.md) · [Feishu workbench](docs/FEISHU_WORKBENCH.md) | experiments, and cards in a Feishu (Lark) chat |
| [Architecture](docs/ARCHITECTURE.md) · [Extensions](docs/EXTENSIONS.md) | how the code is laid out, and adding private parts |

## Development

```bash
make setup-dev                              # pytest and the browser driver
make test                                   # Python tests, offline
(cd dashboard/frontend && npm run build)    # type check and build
```

[CONTRIBUTING.md](CONTRIBUTING.md) lists every check that CI runs. Issues and pull requests are welcome, in English or Chinese. Please use fictional data only, and report vulnerabilities as described in [SECURITY.md](SECURITY.md#reporting-a-vulnerability).

## License and citation

[MIT](LICENSE)

<details>
<summary>BibTeX</summary>

```bibtex
@misc{portfolio-daily-tracker,
  author = {Stepuuu}, title = {Portfolio Daily Tracker}, year = {2026}, publisher = {GitHub},
  howpublished = {\url{https://github.com/Stepuuu/portfolio-daily-tracker}},
}
```

</details>
