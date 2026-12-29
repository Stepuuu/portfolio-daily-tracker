# Roadmap

The direction is a private workspace connecting **records → evidence → decisions →
review**, where the confirmed ledger is the one record of the portfolio and an AI
response is never the only record of a change. Status is that of 4.2.0; the
[changelog](../CHANGELOG.md) lists the details.

## Done

**On the main branch, awaiting release**

- [Financial statements](FULL_GUIDE.md#financial-statements) for companies you follow and [portfolio insights](FULL_GUIDE.md#portfolio-insights) with dated sources.
- [Event lab](FULL_GUIDE.md#event-lab) for local training on synthetic or imported order events.
- [Several stocks in one account](FULL_GUIDE.md#several-stocks-in-one-account) with custom ranking or a Python function.

**In 4.2.0**

- **The interface in English**, on every page, with what the backend says and the assistant's
  answers. Chinese stays as it was.

**In 4.1.0**

- **Did it work?** **Returns & drawdown** with time-weighted returns, drawdown, an index and the sources of
  the result; **Trade review**, which compares your trades with leaving the shares alone.
- **A page for every stock**, with your trades on its candles.
- **Correcting an entry** in one step, booked together with its reversal.
- **Backtest:** four methods side by side, and a parameter search that checks its choice on
  data it did not see.
- **Quotes:** Tencent as a third source, a second source for daily bars, and holiday tables
  for 2021–2027.
- **Feishu to ledger.** The Feishu card's daily list becomes ledger events: its preview is the
  ledger's own proposal, and confirming on the card books it once.
- **Extensions**, for parts that belong to one installation only.

**In 4.0.0**

- **One portfolio store.** Holdings come only from the confirmed ledger. The setup
  wizard (`/setup`) creates the first account and opening balance from scratch,
  from a broker file or from the v3.2 files; the manual portfolio is read-only once
  a ledger exists.
- **Less typing.** **Record an entry** with code and name search, the price from the current
  quote, fee estimates from per-account fee profiles and a review step; a broker
  file importer for settlement, cash and holdings statements with column mapping, row
  statuses, account identities, deduplication, reconciliation and batches.
- **Trustworthy valuation.** Quotes keyed by exchange-qualified tickers with their
  source, exchange time and status; estimated and unavailable values marked, never
  0; exchange holiday tables; day profit that follows the shares traded.
- **Daily routines.** Price alerts with a monitor during trading sessions; trade
  plans with their alerts and a check of every trade; pre- and post-market briefs;
  the close snapshot made by the backend at 15:40.
- **Assistant boundaries.** Read tools for quotes, the watchlist, alerts, plans,
  briefs, trades, notes, bars, indicators and news; every write is a proposal you
  confirm; provider and stored text fenced as untrusted data; numbers checked
  against the turn's data.
- **Backtest, round 1.** One run service, five presets, buy-and-hold and index
  comparison, dated fee schedules, T+1, lots and limit rules, code-written
  headline and caveats, a reproducibility manifest and reruns.
- **Interface.** Six sections, a shared UI kit, light and dark themes, a phone
  layout with a bottom bar, settings in seven sections.

**Earlier**

- 3.1: the transaction ledger with previews, confirmations, reversals, native-currency
  cash, standard CSV import and the research journal.
- 3.2: the stock research workbench (manual and agent experiments, immutable
  datasets, schedules, CLI, HTTP and MCP) and the Feishu card workbench.

## Next

| Item | What it means |
|---|---|
| Corporate actions | Propose A-share cash dividends and bonus shares from public data as ledger previews (A-share stocks only; Hong Kong and US withholding stays manual) |
| Screenshot to draft | Turn a broker screenshot into an editable row table that you correct before any preview is made; costs are never inferred from profit or current price, and the flow is off without a vision model |
| Assistant dock | Redesign the chat dock: inline proposal cards and a "make a draft entry" path into **Record an entry** |
| Returns & drawdown | Work out the history from daily valuations of the ledger instead of the saved snapshots |
| Backtest round 3 | Setup statistics as studies and assistant tools |
| Cleanup | Remove `POST /api/settings/cash` and the `/api/portfolio` holdings endpoints |

## Later

- **Performance measurement.** Investment P&L apart from currency P&L and realized
  apart from unrealized; historical price selection so a
  backdated correction can regenerate old valuations.
- **Accounting depth.** Lot-level / FIFO accounting and tax reports; per-fund units
  instead of one CNY fund value; the Beijing exchange and B shares in the ledger.
- **Research to decisions.** Thesis versions, sources, catalysts and the next
  review date on the stock page; reports that cite source
  URLs and retrieval dates; rolling and walk-forward evaluation in the research lab.
- **Reach.** The daily report and the Feishu cards in English, a red/green preference, a shareable report with
  privacy controls.
- **Deployment.** Authenticated multi-user or remote deployment needs a separate
  design; until then the app is a single-user local service (see
  [SECURITY.md](SECURITY.md)).

## Not planned

Broker connections, order placement or paper trading; live minute or tick feeds;
shorting, margin and options in the backtest; strategies written by a model; an
arbitrary-code sandbox.

Contributions are welcome where an item has a clear acceptance check; see
[CONTRIBUTING.md](../CONTRIBUTING.md). Prefer small, reproducible changes over new
integrations.
