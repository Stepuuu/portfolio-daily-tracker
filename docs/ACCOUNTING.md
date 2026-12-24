# Accounting and data conventions

Two valuations exist side by side. The **Today page** (`/api/today`) values the
confirmed ledger at live quotes whenever you look; the **daily snapshot** (made at
15:40 on A-share trading days, or by the engine scripts) is a saved valuation in
`snapshots/` and `history.csv` that the **Returns & drawdown** page and the reports read. Both use
the same rules for a position's value; the differences are below.

## Live valuation (Today)

Implemented in `dashboard/core/market/valuation.py` and `today.py`:

- A position is worth quantity × price × currency rate; an account is its
  positions plus cash in every currency plus its CNY fund value. A zero cash
  balance needs no rate.
- A missing price or rate makes that figure `null` (shown as **Unavailable**) and every
  total that contains it `null` too, with the reason. A total is never the sum of
  only the known parts, and an unknown value is never 0. A price in another
  currency than the ledger books the holding in counts as missing (B shares).
- A figure is **verified** when its quote is live, delayed, or a close in a
  market and year the holiday table covers, and its rate is verified. Otherwise
  it keeps its number and is marked **Estimated**, with the reason. A close is
  verified only by a quote observed once that close is final
  (`SessionClock.close_settled` in `dashboard/core/market/calendar.py`): the
  mainland at 15:00, Hong Kong after its closing auction, New York 30 minutes
  after the bell (16:30 New York time, 13:30 on an early-close day), because its
  official closing price is published minutes after the close. Until then a New
  York close is estimated with the reason "close not final yet". A weight computed
  from an estimated total is estimated too.
- Quantities and average costs are used with every digit the ledger holds. The
  page rounds calculated figures for display; the full value opens from the
  dotted underline.
- **Day profit** follows the shares: quantity now × price − quantity before ×
  previous close − Σ(bought quantity × price + fee) + Σ(sold quantity × price −
  fee). It covers price moves and trade fees on listed positions; it leaves out
  dividends, standalone fees, currency moves on the previous value and fund
  revaluations. It is measured per instrument against the session its own quote
  belongs to (a US quote at 10:00 in Shanghai is yesterday's New York session).
- **Unrealized profit** is open positions against their weighted average cost.
  **Cumulative profit** (**Total profit** on the page) is total assets minus the
  contributed capital of the ledger (opening capital plus deposits, less withdrawals,
  across transfers).
- Percentages: day profit ÷ (total − day profit); unrealized profit ÷ Σ quantity ×
  average cost × current rate; cumulative profit ÷ contributed capital. Each is
  `null` when a part is unknown or the denominator is not positive.
- Money is rounded to the cent where it is first computed (per row and per cash
  balance); totals are sums of the rounded parts, so displayed totals reconcile.
- Trade dates are exchange-local: a US trade executed at 01:00 Tuesday in
  Shanghai belongs to Monday in New York and must be dated Monday.

## Performance (Returns & drawdown)

`/tracker` shows `GET /api/tracker/performance`, `/contribution` and `/benchmark`.
They are computed on every request by `dashboard/core/performance.py`, in decimals,
from the daily rows of `history.csv` and the daily snapshots
(`dashboard/core/portfolio_days.py` reads both). Nothing is written, and the
percentages saved in the files are not used.

V is a day's net assets in CNY (borrowed cash is negative), C the contributed capital.

- **Flow** of a day: the change of C since the row before. The flow stored with the
  day (`capital_change`) is not used: some days carry a wrong one. A difference of
  more than 1 CNY lists the day under `recomputed_flow_days`, and
  `/api/tracker/history` replaces the stored flow and the market change made from it
  and marks the row `flow_recomputed`. The files stay as they are.
- **An account that enters or leaves the records** brings or takes its net assets: the
  profit or loss it made elsewhere is not a result of that day. This needs a snapshot
  of both days; without one the change of C is all there is. A ledger opened with
  another contributed capital than the last snapshot had keeps the difference as a
  flow, because nobody can tell whether money moved. Both are named under
  `quality.notes`, and so is a day whose base was below 5% of the contributed capital
  or whose return is below −100%: such a percentage says nothing about the investments.
- **Result** (**Profit** on the page): the change of V minus the flow; a range's is the sum of its days'.
  **Daily return**: the result divided by the V of the row before. Money coming in counts as arriving at the end
  of its day, after the close. That is an approximation: a deposit invested the same
  morning earns on a base that does not contain it yet. Days on which more than 30% of
  the V of the row before came or went are therefore named under `quality.notes`.
- **Time-weighted return**: the product of (1 + daily return) − 1. Deposits and
  withdrawals do not move it. A day that follows net assets of zero or less has no
  return, and nothing can be linked across it: the figures past it are unavailable,
  with that day named.
- **Range**: the base is the last row before the first day asked for, or the first row
  of all. 1m, 3m, 6m and 1y count back from today in Shanghai to the same day of an
  earlier month, as **Trade review** does; ytd counts from the last row of the year before. Until
  the new year's first row is saved, **This year** is empty and says so.
- **Weekend rows**: a snapshot made on Saturday, after New York's Friday close, stands
  on that Friday on the axis and in its month, and replaces Friday's own row. Its real
  day finds its snapshot and aligns the index.
- **Maximum drawdown** of a range: the lowest point against the highest one since the
  range's base. **Current drawdown**: today against the highest point of the whole
  history, the same for every range.
- **Relative to the contributed capital** (`simple_return`): (V − C) ÷ C, the total profit in % of
  the Today page. Unavailable when C is not positive.
- **Annualized**: (1 + time-weighted return) ^ (365.25 ÷ calendar days) − 1, from 90 days on.
- **Money-weighted**: the yearly rate at which the base value and every flow
  would have grown to the final value (days ÷ 365), found by bisection, from 90 days
  on. Unavailable when no rate, or more than one, solves it.
- **Volatility**: the sample standard deviation (n − 1) of the daily returns × √252, from
  20 daily rows on. **Sharpe**: (mean daily return − 2% ÷ 252) ÷ that deviation × √252.
- **Win rate**: days with a gain ÷ days with a known return. **Payoff**: the average gain ÷
  the average loss, unavailable while one side is empty.
- **Months and years** link the daily returns in them and cover the whole history. One
  is partial when it holds the first row, is still running, or its rows stop before
  its last session.
- **Missing sessions** are mainland trading days without a row. The next row covers
  them too. A year the holiday table does not contain is not judged.
- An account's own history comes from the snapshots alone, so it starts with the first
  of them. A transfer is a flow of both accounts.

**Exposure** is taken from the last snapshot in the range: gross = positions + fund;
**Margin debt** = the sum of the negative currency balances in CNY, as a positive figure
(cash in another currency does not reduce it); **Leverage** = gross ÷ net assets; weights
are shares of gross. The total adds the accounts up, and a listing held in two accounts is
one holding. Older snapshots recorded the net cash only: a loan in one currency can hide
behind cash in another, so the margin debt is unknown there, never zero, and a net cash below
zero is given as the least it can be.

### Where the result came from

Between two consecutive snapshots of an account, each listing's result is

    market value now − market value before − net amount paid for it + its dividends

- The net amount paid comes from the ledger: quantity × price + fee, at the later
  snapshot's rate. A New York trade belongs to the first snapshot that shows it, the
  day after. A purchase therefore never appears as a gain, and a new holding starts
  at zero.
- **Before the ledger was opened** only the quantities are known. A change counts as a
  trade at that day's snapshot price, a complete sale at the price of the snapshot
  before, without a fee, and the row is marked **Estimated**. A split costs nothing; it is told from
  a trade by the quantity, the cost and the price moving together, where the price may
  show the move one snapshot early or late. A one-day
  change of more than 3% of the fund is a purchase or a sale then, not a result.
- **A snapshot priced from the session before or after** (made before the close was
  known, or late) moves a listing's result from one day to the next. Over a range it
  cancels out, so nothing is withheld for it.
- **Why a row is estimated** is given in fixed sentences, the same for every listing with the
  same cause (`estimated_reason`); the quote times and days are in `estimated_detail`.
- **A trade entered late, or a correction**, counts from the first snapshot that shows it,
  however many days after its date that is. A snapshot is made from the ledger as far
  as it was booked then, so its cash and quantities together say which entries it has.
  Where only the quantities agree with the ledger, entries that cancel out (sold and
  bought back) cannot be placed on a day: a range that begins or ends where it matters
  is marked **Estimated**. A quantity that no entries explain is marked "to be checked".
- **Fund**: its change minus the ledger's purchases and sales.
- **Cash and exchange rates** (`cash_fx`): the balances of the snapshot before × the change
  of the rate; the difference between the day's rate and the rate actually received
  in an exchange, or booked with a deposit or withdrawal in another currency.
- **Dividends and fees** (`dividends_fees`): fees and interest booked on their own, and
  dividends without a listing. A trade's fee and a listing's dividend are in its row.
- **Unexplained**: whatever is left of the range's result. It is always shown. With a
  ledger it is a cent or two of rounding a day. Two things leave more, as an opposite
  pair that cancels out over a longer range: a trade that was booked with a wrong
  price and put right after a snapshot, and a dividend, fee or fund purchase entered
  days after its date (the row has it on its date, the snapshot's cash only
  later). Snapshots from before the ledger do not tell what the cash was made of, so
  their exchange-rate moves, fees and dividends end here too.
- **Before the first snapshot** (`uncovered`): `history.csv` reaches further back than the
  snapshots. That part of the result cannot be assigned to holdings and is a figure
  of its own. The same goes for a range that begins on a day whose snapshot is missing,
  up to the next one.

Rows + fund + other + uncovered = **Profit**, to the cent, by construction: the
unexplained part is the test of the rest, not the sum.

One day's result per holding is the same calculation from one snapshot to the next. It
includes the exchange-rate move of the position and its dividend; **Day profit** on the Today
page contains neither.

### The index next to it

For each row the close of the session that the day's snapshot books: the mainland's and
Hong Kong's session of the day, New York's of the night before. The first one is 1. It
ends with the last published close and is not carried further, and the excess return
compares the same days. The three indices are price indices in their own currency:
without dividends, and without the exchange rate.

### Why the saved percentages differ

A snapshot keeps the metrics as they were computed when it was made, from the rows of
that moment. They remain for the reports and are not rewritten.

- `month_return_pct` is the month's result ÷ the assets at the month's start. The month's
  daily returns linked together differ from it when money moved during the month,
  because a deposit then counts in the base from the next day on, and a little from
  compounding alone.
- `max_drawdown_pct` is the worst decline of the whole history up to that day, whatever
  range is looked at; it never becomes smaller. Rows added or corrected later do not
  change it.
- `volatility_annual` and `sharpe_ratio` use the population deviation (n) from five days
  on; here it is the sample deviation (n − 1) from 20 rows on.
- A snapshot the API puts together for a day without a file has `null` for the metrics it
  does not compute.

## Legacy holdings files

The sections below describe the engine's dated holdings JSON and its snapshots.
With a ledger, the snapshot reads the confirmed ledger instead of a holdings file.

### Multi-currency cash

Existing holdings with a numeric `cash` continue to mean **CNY cash**. New holdings
may provide `cash_balances` as the authoritative native-currency balances:

```json
{
  "cash": 10000,
  "cash_balances": { "CNY": 10000, "USD": 500, "HKD": -2000 },
  "fund": 0,
  "cost_basis": 50000,
  "positions": []
}
```

If both are present, holdings `cash` must equal `cash_balances.CNY` (or zero if
CNY is omitted). A mismatch is rejected instead of silently double-counting.
Negative cash is permitted for borrowing. Only CNY, USD and HKD are currently supported.

In a **snapshot**, `cash` is the converted CNY total for existing reports and charts;
`cash_balances` preserves the originals and `cash_values_cny` records the conversion.
Do not copy snapshot `cash` into holdings while retaining the original balances.

```bash
python3 engine/scripts/portfolio_manager.py set-cash \
  --group "Account" --currency USD --value 500 --date 2026-09-09
```

Use your actual account name. `--currency` defaults to CNY; updating CNY preserves
other currencies. The daily parser recognizes explicitly named USD/美元 and
HKD/港元 cash clauses, but ambiguous language should use the CLI. This release does
not claim a complete conversational transaction ledger or automatic FX trading.
`fund` and account `cost_basis` remain CNY amounts. Cash editing records a balance;
it does **not** infer an external deposit, withdrawal, or transfer.

## Valuation and returns

These are the metrics the snapshots and the reports save. The **Returns & drawdown** page
computes its own ([Performance](#performance-returns--drawdown)).

- Missing, non-positive, NaN or infinite active-position prices refuse valuation.
- Missing required foreign exchange rates refuse valuation in the open edition;
  arbitrary static exchange rates are no longer substituted.
- Account `cost_basis` means contributed capital for the legacy return calculation,
  not the sum of currently held lots' purchase costs. Changing it changes inferred flows.
- Cumulative return percentages (`total_return_pct`, an account's `return_pct`, a
  position's `profit_pct`) divide profit by contributed capital or position cost.
  When that denominator is zero or negative, for example after withdrawing more
  than was paid in, the percentage is `null` in snapshots, empty in `history.csv`
  and shown as "—" in reports. The profit amount is still reported.
- Daily market change is `value change - contributed-capital change`. Buying stock
  with existing cash is an internal exchange, not an external withdrawal.
- The Markdown report's 日变动 (daily change) row, its 日涨跌 (daily move) trend column and the snapshot CLI
  summary show this flow-adjusted market change (`market_daily_change`). An
  inferred deposit or withdrawal (`capital_change`) is listed on its own row
  (当日入金 / 当日出金, deposit / withdrawal of the day) and is never presented as a gain or loss. `daily_change`
  in snapshots and `history.csv` remains the raw change in total value, flows
  included; history rows without the flow-adjusted column fall back to it.
- Daily returns use a beginning-value denominator and assume external flows occur
  at period end. This is an **approximation**, not exact intraday TWR or XIRR.
- Maximum drawdown uses linked daily returns and retains the worst historical
  decline. `current_drawdown_pct` reports the current decline separately.
- Position-level purchase cost still uses the snapshot FX rate. Historical FX lot
  accounting, realized gains, fees, dividends, splits and taxes need a transaction ledger.
- Monthly return remains market P&L divided by beginning-month assets: the last
  recorded value before the month, or the first recorded value of the month when
  tracking began during it (the snapshot and the tracker API agree); annualized
  metrics assume 252 observations per year. They are not rigorous for irregular or
  mixed-market histories. Missing history is not reconstructed into fictional trades.

The distinction between flows and investment returns is also explained in the
[Portfolio Performance methodology](https://help.portfolio-performance.info/en/concepts/performance/time-weighted/).
This project does not claim that its legacy approximation implements that exact method.

## History, writes and migration

Snapshots fill gaps in CSV history; CSV rows take precedence for overlapping dates.
Inputs are sorted and deduplicated; future and current-date history are excluded
when calculating a new snapshot. Synthetic API snapshots explicitly identify the
date from which their position details were borrowed.

Snapshot/holdings/history writes use temporary files and atomic replacement, which
prevents truncated individual files. Complete read-modify-write operations are
serialized by one advisory lock, `<portfolio>/.portfolio-update.lock`
(`engine/scripts/portfolio_write_lock.py`). The holdings CLI
(`portfolio_manager.py`), the daily update and pipeline CLI
(`portfolio_daily_update.py`), the snapshot CLI (`portfolio_snapshot.py`, except
`--dry-run`, which writes nothing), the dashboard agent's holdings and pipeline
tools and the Feishu workbench all take it, so they wait for each other instead
of losing updates. A snapshot run on its own releases the lock while it
downloads quotes and exchange rates; under the lock again it checks that the
holdings and configuration it priced are unchanged before it writes, downloads
once more if they changed, and saves nothing if they changed a second time.
The snapshot started by the pipeline runs under the lock its
parent holds, but only after checking it: the parent passes the lock-file path
in `PORTFOLIO_WRITE_LOCK_INHERITED` only while it really holds that lock, and the
child ignores a path that is not its own lock file and takes the lock itself if
a non-blocking probe shows that nobody holds it. Pipeline children run in their
own session: on a timeout the child and everything it started (for example the
Python process under `conda run`) are stopped before the lock is released, and
a child keeps the lock taken if its parent dies first. While the Feishu workbench
delivers a daily report the lock is released; a snapshot started then takes the
lock itself, and the workbench records the delivery after that snapshot ends.

The lock is advisory and local to one host. It does not cover files edited by
hand or by programs that do not take it, and **it is not a multi-file transaction
or conflict detection**: an interrupted run can leave, for example, a snapshot
without its `history.csv` row until the snapshot is generated again. Back up the
complete portfolio directory before a migration.

Existing records are not automatically rewritten. Old snapshots can retain old
metric definitions. Do not regenerate an old date using today's quote: the live
snapshot CLI does not yet implement historical quote selection. `--dry-run` does
not persist an inherited holdings file.

Since 4.0.0 the confirmed ledger is the only portfolio store. Once it exists, the
v3.2 manual portfolio (`data/portfolio.json`) and the engine's holdings-writing
commands refuse changes; both legacy files remain readable as migration sources
for the setup wizard. The **Returns & drawdown** page (`/tracker`) reads the saved snapshots
and `history.csv`, so it shows a day only after that day's snapshot exists.
