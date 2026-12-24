# Known limitations

English · [中文](LIMITATIONS_CN.md)

What the app cannot do, what you still do by hand, and what is known to be imperfect. Problems that only concern the
upgrade from 3.2 are in the [4.0.0 notes](../CHANGELOG.md#known-limitations-已知限制).

## What stays manual

- **Trades.** There is no broker connection. Trades come from what you type, from files you export, or from proposals
  you confirm.
- **Prices and fees.** 按现价 (use the current price) is a convenience: type the price on your trade confirmation. The
  fee is an estimate from your fee profile. If your broker charged another fee, correct the entry with 更正, or
  import the broker's file. An estimated fee is marked only in the entry's note; the cost and profit computed from it
  are not marked.
- **Funds (场外基金).** The ledger keeps one CNY value per account, not units. Update it with a 基金估值 entry.
- **Dividends and splits.** You record them, or they come with an imported 交割单. Nothing proposes them.
- **Special cases.** New shares, rights issues (配股), ETF creations and redemptions, fund subscriptions and convertible
  bonds are booked by hand.
- **Screenshots.** The assistant can read one and talk about it. It never books what it sees.

## Not supported

- 北交所 (Beijing exchange) and B shares.
- 港股通 (Southbound Connect) trades in 记一笔. Import them, or use the Feishu card.
- Broker orders, minute data, shorting, margin and options in the backtest.
- English on every page: see [below](#english-interface).

## English interface

The interface follows the language of the browser. It can be changed with the button in the header (on a phone under
More) and in 设置 › 关于与帮助 (settings › about and help).

- **In English:** the frame of the app, Today, the market pages with every stock's own page, alerts, plans, the ledger
  without its import, the setup wizard, and what the backend says on them.
- **In Chinese only so far:** returns and drawdown, the import, the daily brief, notes, all research pages, the
  settings except accounts and fees, and the assistant. Such a page says so at the top.
- **What is stored stays as it was written:** notes, names, briefs, the snapshot's reasons for an estimate, and what
  goes to Feishu. Notifications stored before this version stay in Chinese.
- Red means up and green means down in both languages. Sizes are 万 and 亿 in Chinese, K, M and B in English.

## What the label of a price means

Every price shows its source and the exchange's time. A label appears when the price is not live.

| Label | Meaning | Counts as verified |
|---|---|---|
| none | live: at most 1 minute old | yes |
| 延迟 (delayed) | 1 to 20 minutes old | yes |
| 午间价 (noon) | the last price before the midday break | yes |
| 收盘价 (close) | the close of the last session | yes, except in a year without a holiday table, and for 30 minutes after the New York close, until the official closing price is out |
| 已过期 (stale) | more than 20 minutes old during trading, or not the close after it | no |
| 昨收价 (previous close) | no trade yet today, or suspended | no |
| 时间未知 (time unknown) | a price without an exchange time | no |
| 不可用 (unavailable) | no usable price | not computed |

A figure that uses an unverified price or exchange rate is marked 估算 (estimated). A total that contains an unavailable
figure is unavailable too, never 0.

## Quotes

- They come from public endpoints without any guarantee. In measurements in November 2026, Eastmoney's mainland and
  Hong Kong prices took about 2 seconds and Yahoo's were about 15 minutes late. Tencent answered in about 0.2 seconds
  from servers in mainland China on which Eastmoney did not answer.
- Holiday tables cover the mainland, Hong Kong and New York from 2021 to 2027. In other years every weekday counts as a
  trading day, and the page says 交易日历未核实（按工作日推算）.
- A stock that trades rarely can stay 已过期 through the evening if its source does not renew the time after the close.
  The same happens in the midday break when the last price is more than 20 minutes older than the break.
- If a source stopped within the last 20 minutes before the midday break, its price shows as 午间价 and counts as
  verified until the afternoon.

## Close snapshot

- It is made at 15:40. With a Hong Kong holding it shows 等待中 (waiting) and is made once Hong Kong's close is final, at
  16:10. If the source does not show the closing price yet, it looks again at 16:15, 16:20 and 16:25. At 16:28 it saves
  the day's last price, marked 含估算 (contains estimates).
- 立即运行 (run now) while it waits looks again at once. If the close is still not final it goes on waiting. This uses up
  no retry and sends no notification.
- A day marked 含估算 is not made again when better data arrives later.
- The Docker image of the backend has no engine scripts, so the snapshot shows 不可用 there. See
  [Running it](ALERTS_AND_ROUTINES.md#running-it) for the command to run on the host.

## Ledger and import

- 昨收 (previous close) in 记一笔 has no time of its own. The time next to it belongs to the current quote.
- The suggested 累计净投入 (contributed capital) is cash + positions at cost + funds. It is not marked as an estimate
  once booked, and your total profit is computed from it. Enter what you really paid in.
- An opening balance sent straight to the API without `contributed_cny` books 0. The pages always ask for it.
- The import presets for 同花顺, 东方财富 and 通达信 were written from published column names. They were not checked
  with real broker files.
- If the ledger holds one Hong Kong stock under two spellings (`HKG:700` and `HKG:00700`), it shows two rows, valued
  apart. An imported sale can then ask for review with 账本当时只持有 0 股. Set that row to 跳过 (skip) and record the
  sale with 记一笔.
- In a file without times or cash balances, a buy listed before the deposit that pays for it on the same day needs
  review. Tick 允许融资 (allow margin) for the row, or move the deposit above the buy.

## Returns and trade review

- Returns are worked out from the saved daily snapshots, not from a new valuation of the ledger. They start with the
  first saved day.
- A deposit counts from the end of its day. One that was invested the same morning distorts that day a little.
- Trades from before the ledger was opened are inferred from the snapshots, without fees, and marked 估算.
- Late entries and corrections are placed by the cash and quantities of the snapshots. If a snapshot's cash is not the
  ledger's (a file changed by hand), a result that depends on the day of such an entry is marked 估算. In rare cases, such
  as a snapshot that was also made again later, the mark is missing and a result can be on the wrong side of a day.
- The indices are price indices in their own currency, without dividends.

[ACCOUNTING.md](ACCOUNTING.md) has the exact definitions.

## Backtest

What it assumes: orders fill at the next bar's open with 0.05% slippage. A-share T+1, lot sizes, days locked at the
price limit, and the taxes and fees of each date apply. A position still open at the end is listed apart as 期末仍持有
and valued at the last close.

![Completed trades and the position still held at the end, on synthetic data](images/backtest-held.png)

- It describes one past path. The parameters were seen on the same history, so it is not a forecast.
- Every A-share ETF is treated as T+1. Gold, bond, money-market and cross-border ETFs can really be sold the same day.
- Hong Kong board lots are assumed to be 100 shares. Dividend tax by holding period is not modelled.
- An index of another market cannot be compared over years without a holiday table; the comparison is then unavailable.
- Right after the close the source may not have the day's bar yet. A second run within the hour does not download again.
  Press 更新到今天 (update to today) under 数据, or run it later.
- Results of a parameter search are kept in memory and are gone after a restart.
- Results saved by 3.2 can be opened and exported, but not run again.

## Alerts, briefs and notifications

- Alerts are checked only while the backend runs and the market is in continuous trading. They are not stop orders.
- Alerts and briefs appear under the bell only. The daily close report can also be sent to Feishu. An
  [extension](EXTENSIONS.md) can add other channels.
- When one stock in several accounts adds up to exactly the limit of a 仓位上限 rule, the hint in the dialog and the
  monitor can disagree.
- A brief counts every pending preview. The ledger page lists at most 30 proposals and 10 manual previews.

## Assistant

- A number in an answer is checked only for whether it appears in the data, not for whether it belongs to the figure it
  names. A weight of 100% keeps "up 100%" from being footnoted. Rely on the numbers on the pages.
- Preferences are recognised by the form of a sentence and can be read wrongly. They are saved only when you confirm.

## Backup and restore

- The two backups are two downloads. Book nothing in between.
- Close every open page before you restore. A page left open can reuse old notification numbers and mark new alerts as
  read.
- A proposal confirmed after the backup shows 已确认 (confirmed) when you confirm it again after the restore, but it does
  nothing. Make that change in the settings.
- The wizard shows the saved API address in full, except the query. Never put a key in the address.
