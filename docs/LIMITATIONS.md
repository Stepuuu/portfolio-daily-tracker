# Known limitations

English · [中文](LIMITATIONS_CN.md)

What the app cannot do, what you still do by hand, and what is known to be imperfect. Problems that only concern the
upgrade from 3.2 are in the [4.0.0 notes](../CHANGELOG.md#known-limitations-已知限制).

## What stays manual

- **Trades.** There is no broker connection. Trades come from what you type, from files you export, or from proposals
  you confirm.
- **Prices and fees.** **Use the current price** is a convenience: type the price on your trade confirmation. The
  fee is an estimate from your fee profile. If your broker charged another fee, correct the entry with **Correct**, or
  import the broker's file. An estimated fee is marked only in the entry's note; the cost and profit computed from it
  are not marked.
- **Funds not traded on an exchange.** The ledger keeps one CNY value per account, not units. Update it with a
  **Fund valuation** entry.
- **Dividends and splits.** You record them, or they come with an imported settlement statement. Nothing proposes them.
- **Special cases.** New shares, rights issues, ETF creations and redemptions, fund subscriptions and convertible
  bonds are booked by hand.
- **Screenshots.** The assistant can read one and talk about it. It never books what it sees.

## Not supported

- The Beijing exchange and B shares.
- Southbound Stock Connect trades in **Record an entry**. Import them, or use the Feishu card.
- Broker orders, minute data, shorting, margin and options in the backtest.

## English interface

Every page is in English and Chinese. The interface follows the language of the browser; the button in the header (on a
phone under More) and Settings › About & help change it. What still appears in Chinese on an English page:

- **What was written down in Chinese:** your notes and names, names of stocks as the quote source gives them, news and
  announcements, conversations, and the words of a broker's file you import.
- **What the app stored before version 4.2:** notifications, daily briefs, and a few texts of old backtests. New ones
  appear in the language of the page that shows them.
- **What is made for reading elsewhere:** the daily report, everything sent to Feishu, and the files exported from a
  backtest or the research lab. The comment a model adds to a brief is in Chinese too, because no page asks for it.
- The assistant answers in English when the interface is in English. It works with Chinese instructions and data inside,
  so a Chinese term can slip into an answer.

Red means up and green means down in both languages. Sizes are 万 and 亿 in Chinese, K, M and B in English.

## What the label of a price means

Every price shows its source and the exchange's time. A label appears when the price is not live.

| Label | Meaning | Counts as verified |
|---|---|---|
| none | live: at most 1 minute old | yes |
| **Delayed** | 1 to 20 minutes old | yes |
| **Noon price** | the last price before the midday break | yes |
| **Close** | the close of the last session | yes, except in a year without a holiday table, and for 30 minutes after the New York close, until the official closing price is out |
| **Stale** | more than 20 minutes old during trading, or not the close after it | no |
| **Previous close** | no trade yet today, or suspended | no |
| **Time unknown** | a price without an exchange time | no |
| **Unavailable** | no usable price | not computed |

A figure that uses an unverified price or exchange rate is marked **Estimated**. A total that contains an unavailable
figure is unavailable too, never 0.

## Quotes

- They come from public endpoints without any guarantee. In measurements in November 2026, Eastmoney's mainland and
  Hong Kong prices took about 2 seconds and Yahoo's were about 15 minutes late. Tencent answered in about 0.2 seconds
  from servers in mainland China on which Eastmoney did not answer.
- Holiday tables cover the mainland, Hong Kong and New York from 2021 to 2027. In other years every weekday counts as a
  trading day, and the page says "Trading calendar not verified (weekdays only)".
- A stock that trades rarely can stay **Stale** through the evening if its source does not renew the time after the close.
  The same happens in the midday break when the last price is more than 20 minutes older than the break.
- If a source stopped within the last 20 minutes before the midday break, its price shows as **Noon price** and counts as
  verified until the afternoon.

## Close snapshot

- It is made at 15:40. With a Hong Kong holding it shows **Waiting** and is made once Hong Kong's close is final, at
  16:10. If the source does not show the closing price yet, it looks again at 16:15, 16:20 and 16:25. At 16:28 it saves
  the day's last price, marked **with estimates**.
- **Run now** while it waits looks again at once. If the close is still not final it goes on waiting. This uses up
  no retry and sends no notification.
- A day marked **with estimates** is not made again when better data arrives later.
- The Docker image of the backend has no engine scripts, so the snapshot shows as unavailable there. See
  [Running it](ALERTS_AND_ROUTINES.md#running-it) for the command to run on the host.

## Ledger and import

- **Previous close** in **Record an entry** has no time of its own. The time next to it belongs to the current quote.
- The suggested contributed capital is cash + positions at cost + funds. It is not marked as an estimate
  once booked, and your total profit is computed from it. Enter what you really paid in.
- An opening balance sent straight to the API without `contributed_cny` books 0. The pages always ask for it.
- The import presets for Tonghuashun, Eastmoney and Tongdaxin were written from published column names. They were not
  checked with real broker files.
- If the ledger holds one Hong Kong stock under two spellings (`HKG:700` and `HKG:00700`), it shows two rows, valued
  apart. An imported sale can then ask for review with "the ledger held only 0 then". Press **Skip this row** for it and
  record the sale with **Record an entry**.
- In a file without times or cash balances, a buy listed before the deposit that pays for it on the same day needs
  review. Tick **Allow margin** for the row, or move the deposit above the buy.

## Returns and trade review

- Returns are worked out from the saved daily snapshots, not from a new valuation of the ledger. They start with the
  first saved day.
- A deposit counts from the end of its day. One that was invested the same morning distorts that day a little.
- Trades from before the ledger was opened are inferred from the snapshots, without fees, and marked **Estimated**.
- Late entries and corrections are placed by the cash and quantities of the snapshots. If a snapshot's cash is not the
  ledger's (a file changed by hand), a result that depends on the day of such an entry is marked **Estimated**. In rare cases, such
  as a snapshot that was also made again later, the mark is missing and a result can be on the wrong side of a day.
- The indices are price indices in their own currency, without dividends.

[ACCOUNTING.md](ACCOUNTING.md) has the exact definitions.

## What was known when you traded, and looking back

- Announcements and reports come from Eastmoney's public list. What matters is decided by type and title, and can be
  decided wrongly; days that could not be read are named.
- Only mainland stocks have the growth of revenue and profit. The source changes old numbers, so a number counts as
  published on the day only when it can be shown to be unchanged. For reports that were more than a year old when the
  app began to read, that cannot be shown, and only the report is named.
- The ledger has no time of a trade. What came out on the same day, or in the days around a trade inferred from
  snapshots, is given as order unknown.
- Other companies of the industry, economic figures, policy and news are not in the picture.
- **Looking back** begins on the day you chose the rule and looks at the 20 trading days after a sale by the rule.
  When it says that something does not look like chance, luck alone would do the same 3 to 4 times in 100.
- What you bought with the money of a sale is in neither looking back nor the comparison of two rules.

## Financial statements and portfolio insights

- [Financial statements](FULL_GUIDE.md#financial-statements) shows selected line items and the latest available revisions. A figure with no filing date cannot establish what was known at a trade. Check fiscal periods, accounting conventions and currencies before comparing.
- [Portfolio insights](FULL_GUIDE.md#portfolio-insights) can only use available evidence. Outages or stale data can leave gaps. Matching by keyword can miss a relevant story or assign a competitor's news to a holding. Check citations against the original. They cannot establish causation.
- Weights use holdings and available snapshot prices. A missing valuation can leave weights blank. Selecting a subset can leave the weights below 100% in total.

## Backtest

How it is worked out and what each check looks at is in the [guide](FULL_GUIDE.md#backtest), with [what is left out](FULL_GUIDE.md#what-is-left-out). The main points:

- It describes one stretch of the past. "No problem found" means that somebody looked and found nothing. It is neither a guarantee nor a forecast.
- Daily prices only. They do not show whether a day rose or fell first; when a stop and a target are both reached on one day, the stop counts.
- Spread and impact are estimated from the size of the order and from daily prices, without an order book. Mostly the estimate is too high; for a single order above 3 million yuan it may be too low. With **A fixed rate**, whether your order moves the price is not modelled.
- The prices come from public endpoints and may be wrong. Only closes and dividends are compared with a second source. What could not be compared, or only in part, is said so and not passed over.

- In factor ranking, the individual and portfolio limits apply to targets. Halts, lot sizes and subsequent price moves can leave actual weights above the limits. The repeat check on Python strategies samples only some rebalance dates.
- Testing the past with today's names is optimistic in itself: few people try the stocks that were delisted. With several stocks the page says so whenever anything was bought, but it cannot take this advantage out for you.
- With several stocks in one account, money is exchanged at a reference rate less a fixed part, without quotas, and moves between markets on the same day. Rights issues are not taken up, and idle cash earns nothing. A stock that is halted or delisted is valued at its last price; it may really be worth much less.
- "Ahead" can still be luck. Of 100 useless methods, each tried 12 times on one list, about 3 are still called ahead, and 5 to 8 in a market that rose strongly.
- There is no list of when a stock was ST. It can only be guessed from a day with a single price at exactly 5%. The special rules for the first day of a delisting period or of a resumed listing are missing.
- New shares of a rights issue can be sold from the ex-date on, although they are listed some days later.
- A Hong Kong stock whose lot is not known is taken with lots of 100. Dividend tax for Hong Kong and the US has to be entered; otherwise none is taken.
- What an ordinary holder got when a mainland company was reorganised comes from a table made from the companies' notices (104 cases, looked for until 2026-12-26). It is not complete. For a case that is not in it, more than 10% new shares make the data **Do not use**, because nobody can tell who got them; with less, the holder is taken to have received nothing, and the page says so.
- US spin-offs come from a table made by hand (171 companies, as of 2026-12-26). It is not complete: a spin-off that is not in it counts as a fall. The shares handed out are booked as cash; what they did afterwards is not included.
- Hong Kong: shares of another company, or a right to buy them, that were handed out without a stated value are not counted; the page names the day.

- **Always holding** obeys the 10% of the day's volume and whole lots too, so it cannot buy enough when one lot is dear or little is traded. The strategy is then compared with **Price with dividends**, which has no costs and is therefore less exact.
- The check for **Future data** draws at most 12 dates, and it cannot find dates and prices that were read off a chart and written into the code. When it finds nothing, that does not prove that a strategy never looks ahead.
- "Confidence that it is not luck" counts only what was tried here. What you tried elsewhere, or in your head, it does not know. Methods that really work often stay below 95% too: a few years of daily prices do not say that much.
- Your own code runs with your rights. The separate process, its limits on time and memory, and the refusal of files and the network guard against accidents; they are not a security boundary.
- An index of another market cannot be compared over years without a holiday table; the comparison is then unavailable.
- Right after the close the source may not have the day's bar yet. A second run within the hour does not download again. Press **Update** under **Data**, or run it later.
- Results saved by 4.2.0 and earlier are unreliable and marked **Old method**. Those of v3.2.1 and earlier can be opened and exported, but not run again.

## Event lab

- [Event lab](FULL_GUIDE.md#event-lab) classifies changes in the midpoint between the best bid and ask. Quotes are required on every event. A bar or a list of personal fills alone lacks this information.
- A simulated trade crosses the spread and pays the chosen costs. It assumes full fills without a queue, price limit or T+1 restriction. A correct midpoint prediction can still lose money.
- Repeatedly choosing parameters by the same test period makes it unsuitable as an independent check. Reserve a later period for a fresh test.

## Alerts, briefs and notifications

- Alerts are checked only while the backend runs and the market is in continuous trading. They are not stop orders.
- Alerts and briefs appear under the bell only. The daily close report can also be sent to Feishu. An
  [extension](EXTENSIONS.md) can add other channels.
- When one stock in several accounts adds up to exactly the limit of a **Weight limit** rule, the hint in the dialog and the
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
- A proposal confirmed after the backup shows **Confirmed** when you confirm it again after the restore, but it does
  nothing. Make that change in the settings.
- The wizard shows the saved API address in full, except the query. Never put a key in the address.
