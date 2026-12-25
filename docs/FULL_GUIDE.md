# Portfolio Daily Tracker: full guide

English · [中文](FULL_GUIDE_CN.md)

The interface is in English and Chinese. It follows the language of your browser; the button **中文** in the header changes it (**EN** on a Chinese page; on a phone or in a narrow window it is under **More**), and so does **Settings › About & help**. This guide names pages, buttons and messages by their English labels, and the [Chinese guide](FULL_GUIDE_CN.md) by the Chinese ones. What still appears in Chinese on an English page is listed in [Known limitations](LIMITATIONS.md#english-interface). Red means up and green means down, in both languages.

This guide goes through the six sections of the web app: **Today**, **Market**, **Ledger**, **Plans & review**, **Research** and **Settings**. It explains how to do each step and what the messages on the pages mean. For an overview of the features see the [README](../README.md), for environment variables see [Configuration](CONFIGURATION.md), for what the app cannot do or does imperfectly see [Known limitations](LIMITATIONS.md), and for how the code is organized see [Architecture](ARCHITECTURE.md). All example data is fictional.

GitHub: https://github.com/Stepuuu/portfolio-daily-tracker

## Contents

- [Before you start](#before-you-start)
- [Install and start](#install-and-start)
- [Setup wizard](#setup-wizard)
- [Today](#today)
- [Market: search, watchlist and a page for every stock](#market-search-watchlist-and-a-page-for-every-stock)
- [Price alerts](#price-alerts)
- [Ledger: entries, holdings and cost](#ledger-entries-holdings-and-cost)
- [Import a broker file](#import-a-broker-file)
- [Trade plans](#trade-plans)
- [Daily brief](#daily-brief)
- [Automatic snapshot after the close](#automatic-snapshot-after-the-close)
- [Returns and drawdown](#returns-and-drawdown)
- [Trade review](#trade-review)
- [Notes](#notes)
- [Backtest](#backtest)
- [Assistant](#assistant)
- [Settings](#settings)
- [Backup and restore](#backup-and-restore)
- [Upgrading from v3.2](#upgrading-from-v32)
- [What the messages on a page mean](#what-the-messages-on-a-page-mean)
- [Questions and answers](#questions-and-answers)

## Before you start

- Holdings and cash come **only from the ledger**. You change it with **Record an entry**, by importing a broker file, or by confirming a proposal from the **Assistant**, and you always see a preview of the changes before you confirm. You no longer edit the holdings JSON or `config.json` by hand.
- The app does not connect to a broker, places no orders and gives no investment advice. An alert is only a notification, not a stop-loss order at your broker.
- Quotes come from public endpoints: Eastmoney first, then Tencent, then Yahoo, each asked only for the prices the one before could not supply. They can be late or stop. Every price shows its source and time; for the price of a trade, rely on your broker's trade confirmation. By default Eastmoney and Tencent are reached directly, not through the proxy set in the environment. (On servers in mainland China the Eastmoney endpoint may be unreachable, while a direct connection to Tencent usually works.) If you need the proxy, set `TRACKER_EASTMONEY_PROXY=1` or `TRACKER_TENCENT_PROXY=1`. `TRACKER_QUOTE_SOURCE=tencent` uses only Tencent quotes; exchange rates still come from Yahoo and Eastmoney.
- Price alerts and the daily routines work only while the backend is running. If you stop the backend, you get no alerts.

## Install and start

You need Python 3.10+ and Node.js 22.12+, plus Bash 4.3+ for the local start script. Or use Docker (with Compose) instead.

### Run on your own machine

```bash
git clone https://github.com/Stepuuu/portfolio-daily-tracker.git
cd portfolio-daily-tracker
python3 -m venv .venv
source .venv/bin/activate
make setup
make start
```

`make setup` installs the tested versions of the Python dependencies from `dashboard/requirements.lock`, runs `npm ci` in `dashboard/frontend`, copies the two configuration templates to `dashboard/config.json` and `engine/portfolio/config.json` if those files do not exist yet, and creates the data directories.

`make start` starts the backend (`127.0.0.1:8000`) and the web app (`127.0.0.1:3000`). To start only the backend use `make backend`; to stop use `make stop`. Open http://localhost:3000.

### Docker

```bash
docker compose up -d
```

The web app is at http://localhost:3000. The backend's port 8000 is bound to this machine only. The data directory `engine/portfolio` is mounted at `/app/portfolio` in the container, and the model settings are kept in a volume named `dashboard-data`. `make docker` is the same as `docker compose up --build` (it runs in the foreground).

Two things are different under Docker. The backend image contains only `dashboard/`, so the [automatic snapshot after the close](#automatic-snapshot-after-the-close) is shown as unavailable. And environment variables have to go into the `environment` list of the `backend` service in `docker-compose.yml` (by default only `TRACKER_ALLOWED_HOSTS` and the two API keys are passed in); see [Configuration](CONFIGURATION.md#where-to-set-a-variable).

### Demo mode and research mode

Both demos, `make tour` and `make demo`, are read-only. `make tour-en` and `make demo-en` are the same with English names and notes, in directories of their own (`.demo/tour-en-<date>`, `.demo/portfolio-en`). The top of the page shows **Demo mode · Fictional data, read-only**, and every button that writes something is disabled and says why.

- `make tour`: the portfolio in the pictures of the README. It has two accounts, three markets and more than a year of history, and is good for looking at **Returns & drawdown**, **Trade review** and the page of each stock. The data is generated anew each day, in `.demo/tour-<date>`; you can simply delete the old ones.
- `make demo`: a smaller portfolio that also has trade plans, alerts and a ledger proposal waiting for confirmation. It is generated in `.demo/portfolio` on the first run. A demo directory left by an older version is generated again, but only if everything in it was written by the demo generator. If it holds any other record, account, desk data (alerts, plans, watchlist and the like) or file, nothing is changed and the command stops with a message (exit code 2). A demo directory made by an unreleased development version is refused in the same way; delete `.demo/portfolio` and run the command again.
- `make lab`: starts only **Research** and **Settings**, and needs no account.

### Open the app at another address

The backend accepts only the host names `localhost`, `127.0.0.1`, `[::1]` and the Compose service name `backend`. To open the app at an address on your local network or at the domain of a reverse proxy, put that name in `TRACKER_ALLOWED_HOSTS` (separate several names with commas) and restart the backend. Note: this is not login protection; see [Security](SECURITY.md).

## Setup wizard

The address is `/setup` (http://localhost:3000/setup). On a fresh install the Today page takes you there once by itself. Later you can open it under **Settings › About & help** with **Run the setup wizard again**; nothing you have saved is lost. Every step shows its real state: **Done**, **To do** or **Optional**. Every step can be skipped, with **Skip this step** or **Next** at the bottom.

1. **Welcome**: choose how to create the opening balance:
   - **Start from scratch**: create an account and enter its cash, holdings and contributed capital (explained in step 2);
   - **Import a broker file**: build the ledger from the holdings statement your broker exports. A settlement statement (the broker's list of settled trades) can be imported once the account has its opening balance. This opens the import page; see [Import a broker file](#import-a-broker-file);
   - **Move earlier holdings**: turn the holdings file of v3.2 into an opening balance, check it, then book it (record it in the ledger);
   - **See the demo first**: look at every page with fictional data; nothing is saved. The page then shows how to start the demo: stop the backend and run `make demo`.
2. **Accounts & opening**: enter the account name, the cash in each currency, the **Contributed capital** (all the money of your own that you have put into this account, less what you took out; in CNY, required), the total value of the account's mutual funds (funds not traded on an exchange), and the quantity and cost of each holding. If all amounts are in CNY, the page suggests a value for the contributed capital, labeled "estimated from cash + cost of holdings + funds, only a guide: enter what you really put in". It is filled in only when you press **Use the suggestion**. Note: once booked, this figure is no longer marked as estimated, and the total profit on the Today page is computed from it, so do your best to enter the amount you really paid in. Press **Preview**, check the preview, then press **Confirm and book**.
3. **Fee rates**: the commission rate and the minimum commission of each account. The preset for A-shares (stocks listed in mainland China) is 2.5 bp (2.5 per 10,000, or 0.025%) with a minimum of 5 CNY; you can tick **No 5 CNY minimum**. For Hong Kong and US stocks, fees are estimated only after you fill in a complete fee profile yourself.
4. **Quotes & alerts**: checks whether quotes can be fetched, whether the alert monitor and the daily routines are running, and the notification channels.
5. **AI assistant** (optional): choose DeepSeek, OpenAI, Anthropic or **Compatible API** (an OpenAI-compatible endpoint), enter the model and the **API key**, press **Save**, then press **Test the connection**, which tests only the saved settings. The key is write-only: neither the pages nor the app's API ever return it.
   - A saved key belongs only to the address (scheme, host, port) and the provider it was saved for. If you change to another address or provider and save, the old key is erased, and a remote address needs its key to be entered again.
   - If `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` is set in the server's environment, you can save the matching official address without entering a key (choose that provider, or enter its official address under **Compatible API**). An address on this machine, such as Ollama, needs no key either. The page asks for a key only where the app's API would refuse to save without one.
   - The page shows the saved **API address** as it is, including the path but not the query parameters. So never put a key in the address; enter it in the field **API key**.
6. **Done**.

### Migrating the old holdings

The wizard looks for two kinds of v3.2 files. It only reads them and never changes them:

- `holdings/<date>.json` in the data directory (the engine's daily holdings): it takes the newest file dated on or before the date of the opening balance.
- `data/portfolio.json` in the backend's working directory (the data of the old holdings page): it becomes one account, named 主账户 (main account) by default. The file has no contributed capital, so you have to enter it.

Numbers in the files are read as the exact decimals written there. Values that cannot be read (a quantity, a cost, a code, cash that contradicts itself) are listed one by one for you to fill in, or you can leave that row out. For a file without a date, the page says which date you have to enter. If the old file records no contributed capital for an account, you have to enter it before you can preview; it is never booked as 0. The result is an ordinary ledger proposal that you check and confirm. If the file is changed while you are checking, the proposal becomes void and has to be generated again.

After you have migrated one account, the other old files and accounts that are not in the ledger yet are still listed under **Move earlier holdings**; only sources that still have something to migrate are listed. A file that has been migrated in full does not appear again. Once `data/portfolio.json` has been migrated, migrating it again under another account name is refused too, so the same assets are never booked twice. The exception is when that migration has been reversed (a reversal is an entry that cancels an earlier one): then it can be migrated once more.

## Today

![The Today page: fictional accounts valued at scripted quotes, with total assets over time, day profit, the largest movers, unrealized profit and weights](images/en/today.png)

<img src="images/en/today-mobile.png" alt="The Today page and the bottom bar on a phone" width="280">

The address is `/`. The line at the top shows the state of the markets (for example **A-shares Not open** or **US Closed**), the source of the quotes and the state of **Today's snapshot** (the record saved after the close).

- **Total assets**: the market value of the holdings of all accounts, plus the cash in every currency and the mutual funds, converted to CNY at current exchange rates.
- **Day profit**: price moves on the shares you hold, and the fees of the day's trades. Shares bought today count from the price you paid; shares sold today count up to the price you got. It leaves out dividends, fees recorded separately, exchange rate moves and changes in the value of funds.
- **Unrealized profit**: the profit or loss of open positions against their weighted average cost.
- **Total profit**: total assets minus **Contributed capital**.
- **Margin debt** and **Leverage**: when an account's balance in a currency is negative, it is listed on its own and not merged into cash. Leverage = (holdings + funds) ÷ net assets.
- **Total assets over time**: the total assets saved after each day's close. The dashed line is contributed capital, and the hollow dot is now. The line of figures below shows this month, this year and the current drawdown (how far the value is below its highest point so far), up to the last record.
- **Largest movers today**: the holdings with the largest gains and losses in money. **Needs attention**: alerts that fired, plans and notes that are due, proposals waiting for confirmation, and quotes that are missing or stale.
- **Holdings** (a table): **Price**, **Change %**, **Day profit**, **Quantity**, **Cost**, **Market value**, **Unrealized profit**, **Return** (in %) and **Weight** (in the whole portfolio, cash and funds included). The quote source and state that the rows share are written once, under the table's heading; only rows that differ show their own. Click a row to open its [stock page](#stock-page). Cash and funds are folded into the row of the account; click them there to see the details. The tags for a plan (**Plan · …**) and for alerts (**2 alerts**) in a row can be clicked too.
- **Today's contributions**: the profit or loss of each holding today; together they add up to the day profit. **Weights**: the share of each holding in total assets.
- **Today's alerts**, **Due today** (plans and notes whose review date has come) and **Pending ledger proposals** (they wait for your confirmation and are listed under **Needs attention**, with the link **Review the proposal**).
- **Refresh** skips the quote cache and fetches the prices again at once.
- Prices, fees, quantities and amounts recorded in the ledger entries are shown exactly as recorded. Calculated figures are rounded only for display: amounts to 2 decimals, average cost to 3 (4 for ETFs, funds and anything below 1), percentages to 2. A number that is not 0 is never shown as 0. Click a figure with a dotted underline (or select it with the keyboard) to see its full value; calculations always use the full value. When total assets are only estimated, the weight in every row is marked estimated too.
- For 30 minutes after the New York close (until 16:30 New York time, or 13:30 on an early-close day), the exchange's official closing price of a US stock is not published yet. The price then shows as **Close** but is marked **Estimated**, and hovering over it shows "close not final yet". Only a price read again after the 30 minutes counts as a verified close.
- A holding that trades rarely, and whose source does not renew the time of its quote after the close that day, shows **Stale** and counts as estimated all evening, until the next quote that carries a time. The midday break, when the mainland and Hong Kong markets pause, works the same way: a quote from more than 20 minutes before the break shows as stale during the break.

For the meaning of the status labels see [What the messages on a page mean](#what-the-messages-on-a-page-mean).

## Market: search, watchlist and a page for every stock

### Search by code or name

On any page press `Ctrl K` / `⌘K` or `/`, or click the search box in the header. You can type a code (`600519`, `00700`, `AAPL`) or a name in Chinese (`茅台`, Moutai).
Results are listed in this order: your holdings, your watchlist, choices the app remembers, the name list.

- The exchange of a 6-digit code is worked out from its prefix: `000001` is Ping An Bank, `SHE:000001`. Indices use only the `IDX:` prefix (for example `IDX:000001`, the Shanghai Composite).
- A number of 5 digits or fewer is a Hong Kong stock, and letters are a US stock. When the same symbol exists on both NASDAQ and NYSE, you are asked to choose once, and the choice is remembered.
- Codes of the Beijing exchange, B shares (shares listed in Shanghai and Shenzhen but traded in US or Hong Kong dollars), subscription codes (used to apply for new shares) and reverse repo codes (short-term lending of cash against bonds on the exchange) are listed but cannot be chosen, and the reason is given.
- The name list (A-shares, meaning mainland Chinese shares, and ETFs) is downloaded in the background. While it is missing you can still search by code, and the page says "The index of names is unavailable for now".

### Watchlist

The address is `/market`. After you press **Add to the watchlist**, the table shows **Price**, **Change %**, **Change** (in money), **Note** (your own) and **Alerts** (how many there are). You can change the order with the arrow buttons (**Move … up**, **Move … down**) and write a note. The list holds at most 200 securities.
At the top of the page are cards for the main indices; click one to see its daily bars. Below them is **My holdings**, ordered by today's change. The watchlist can be shown in **My order**, or with **Top gainers** or **Top losers** first.

### Stock page

Click a security on any page, such as **Today**, **Market**, **Entries**, **Alerts** or **Trade review**, or choose it in the search, and its own page opens: `/stock?ticker=EXCHANGE:CODE` (for example `/stock?ticker=HKG:00700`; different spellings of the same security open the same page).

![A stock's page, on fictional data: candles with your own buys and sells](images/en/stock.png)

From top to bottom:

- **Quote**: price, change, open, high, low, previous close and volume, with the buttons **Record an entry**, **Set an alert**, **Make a plan**, **Backtest**, **Ask the assistant** and **Add to the watchlist**. On a phone they stay at the bottom of the screen.
- **Daily chart**: candles for **3M**, **6M**, **1Y** or **3Y** (3 months, 6 months, 1 year, 3 years), the 5, 20 and 60-day moving averages, your own **Trades** (buy ▲, sell ▼, hollow when inferred from snapshots), and the price levels of your **Cost**, **Plan** and **Alerts**. Each group can be switched off; the names and prices of the last three are written on the price axis on the right. Move from day to day with the mouse, by touch or with the left and right arrow keys; **Show the table** lists the numbers. Until the close the last candle is hollow and can still change. The source, the price adjustment (for dividends and splits) and the time the data was fetched are written below the chart.
- **My trades reviewed**: whether your sales earned more or less than never having sold, see [Trade review](#trade-review).
- **Dividends, splits and notes** (your buys and sells are each listed in **My trades reviewed** instead), the **Holdings** in each account, the **Trade plan**, **Alerts** and the latest **Backtest** runs. With a research report extension installed there is also **Company reports**.

Daily bars are kept in memory, so opening the page again within the same trading session does not download them again; during the session the last bar is updated about once a minute. When no source answers, the page shows the daily bars it fetched last, with the time they were fetched.
When the data of the latest trading day is not there yet, the page says "The daily candles go up to …". An index has this page too, without holdings and trades.
Prices, changes and closes on the stock page, in the watchlist, on the index cards and in alert rules keep every digit the source gave (for example, $0.8437 is not shown as $0.84).

## Price alerts

The address is `/alerts` (**Market › Alerts**). An alert only notifies; it never places an order.

![The alerts page: each rule's condition, price and distance, and state, with the monitor status line](images/en/alerts.png)

### Create an alert

1. Press **New alert**, or **Set an alert** on Today or on a stock's page.
2. Choose the security and the type:
   - **Stop-loss**: alerts when the price ≤ the price you set;
   - **Target price**: alerts when the price ≥ the price you set;
   - **Change %** (the move of the day): choose **Down by** or **Up by**, then enter the percentage without a sign. `5` with **Down by** means down 5% or more, `5` with **Up by** means up 5% or more; one rule watches one direction only;
   - **Weight limit**: alerts when this holding's share of the whole portfolio (in CNY, cash and funds included) reaches the value you set; it can be limited to one account.
3. Press **Save the alert**. When the current price already meets the condition, the page says "The next check after saving will alert you". You cannot create an alert on a code that no source can quote, such as a stock code that falls in the range used by index codes (`SHA:000001`); the page gives the reason.

Rules that come from a trade plan are read-only on the alerts page (their source is shown as **Plan #n**). Change them in the plan.

The **Price / distance** column of the rules table says "… away" (how far the price has to move, in %) for price rules, "… points away" (percentage points) for percentage rules, or **Reached**. "Reached" is decided by the same exact comparison the monitor uses, not by the rounded distance; a distance so small that rounding would turn it into 0 keeps two significant digits. When the condition is met but the monitor is skipping the rule at that moment (for example while checking is paused, or in demo mode), it says **Reached · not checked**: no alert is sent then.
When **Fired today** cannot be refreshed, the count shows **Unavailable** with the reason; an old count is never presented as the latest one.

### When rules are checked and how you are told

- The alert monitor runs inside the backend and checks only while a market is in **continuous trading**, every 5 seconds by default. It does not check at night, on weekends and holidays, in the midday break or in the call auctions (the short phases around the open and the close when orders are collected and matched at one price); the rule then shows **Market closed, not checked**.
- It uses only quotes it can trust. A price that is **Stale**, **Time unknown** or **Unavailable** is not used, and a price rule does not use the previous close when there has been no trade yet that day. The rule then shows **Paused** in amber, with the reason and since when. A weight limit rule also pauses when any price or exchange rate in the portfolio is only an estimate.
- After it has fired, a rule alerts again only when the price has moved back at least 0.5% beyond the threshold (0.5 percentage points for percentage rules) or on the next trading day. Each rule fires at most 3 times a day, and two alerts are at least one cooldown apart (300 seconds by default).
- Alerts appear under the bell in the header (notifications inside the app). There are at most 20 in 10 minutes, 5 of them kept for stop-losses; the rest are combined into one summary.
- When fetching quotes fails three times in a row, one notice is sent: "Quotes interrupted, alerts paused". When quotes are back, the notice "Quotes are back, alerts are running again" follows.

### Monitor status

The **Monitor** line at the top of the alerts page shows one of these:

**Running**, **Running · waiting for the market to open**, **Running · no rule is enabled**, **Running · some rules cannot be checked**, **Quotes are unstable**, **Quotes interrupted, paused**, **Checking failed**, **Standby · another backend process is checking** (a second backend was started on the same data directory, and only one of them checks), **Not running**, **Stopped**, **Not responding**, **Switched off** (`TRACKER_ALERTS_ENABLED=0`), **Demo mode does not check alerts** (in demo mode every rule shows this too).

The detailed rules, the environment variables and how it runs under Docker are in [ALERTS_AND_ROUTINES.md](ALERTS_AND_ROUTINES.md).

## Ledger: entries, holdings and cost

### Record an entry

Press `N`, or **Record an entry** in the header (**Record** at the bottom of the screen on a phone). When you open it from a holding's row on Today, from a stock's page or from a plan, the security and the direction (buy or sell) are already filled in.

1. **Type**: **Buy**, **Sell**, **Dividend**, **Deposit** and **Withdrawal** are shown directly. The other types are under **More**: **Currency exchange**, **Transfer**, **Split / bonus shares**, **Fund purchase**, **Fund redemption**, **Fund valuation**, **Fee** and **Interest**. For a new account use **New account (opening balance)**, listed there too. A reversal is not entered here: it is the button **Reverse** on the entry it undoes, see [Entries](#entries).
2. **Account** and **Date**: the local date of the exchange where the trade took place. A US trade is recorded with the New York date.
3. **Stock**: type a code or name and choose from the list, or type the full code with its exchange prefix, such as `SHA:600519`, `HKG:00700` or `NASDAQ:AAPL`. For a sale only the securities this account held on that date are listed, with "… shares can be sold" and the button **All**. The same security can be spelled in different ways (such as `HKG:700` and `HKG:00700`, or a US share class with a dot or a dash). If the account already held the security on the trade date, a new trade is recorded under the spelling the account held that day (if it held both spellings: the one you typed when it is one of them, otherwise the one with the larger position). If it did not hold the security that day, the spelling you typed is used. The one exception is an earlier trade added later (dated before the account's other records of that security): when those records use only one spelling, that spelling is used. An old ledger that already had one security recorded under two spellings before the upgrade stays as it is, still shown as two rows and calculated separately.
4. **Quantity** and **Price**: next to the price you see the current price and the previous close, and can press **Use the current price** to fill it in ("The price on your trade confirmation is the one that counts"). For A-shares (mainland Chinese shares) the form reminds you that they trade in lots of 100 shares. Note that the **Previous close** has no time of its own: the time next to it belongs to the current quote.
5. **Fee**: estimated from the fee rates of the account, with the details shown, and marked **Estimated** ("Worked out from the rates, not the fee on the trade confirmation"). You can change it to the figure on your trade confirmation. If you leave it empty, the estimate is booked (written to the ledger) and the note says "Fee estimated". This mark is only in the note of that entry: the cost and profit calculated from it are no longer marked as estimated. If your broker charged a different fee, press **Correct** in **Entries** and enter the real fee, or import the broker's file. For Hong Kong and US stocks nothing is estimated while no rates are set, and you have to enter the fee yourself.
6. A currency exchange or a deposit in a foreign currency shows a reference rate ("The reference rate is not the rate your bank gave you"). It is filled in only when you press **Use the reference rate**. It is best to enter the amount that really arrived at the bank.
7. Press **Preview**, or Enter, to go to **Review and book**. It shows cash, shares and cost before and after, a comparison with the trade plan (such as "Outside the planned entry range") and warnings (such as not enough cash). Only **Confirm and book** writes to the ledger; **Back to the form** returns to the form. A preview you open from **Pending** can also be thrown away with **Discard**.
8. After confirming you can press **Record another**; the account and date stay the same.

A manual preview that is not confirmed within 2 hours expires. When the ledger has changed since the preview, the page says "The preview is out of date" and you have to preview again.
B shares (`SHA:900xxx`, `SHE:200xxx`, `SHE:201xxx`) trade in US or Hong Kong dollars, while the ledger keeps Shanghai and Shenzhen securities in CNY, so they cannot be recorded; a proposal for B shares made before the upgrade is also refused when you confirm it. Trades through Southbound Stock Connect (buying Hong Kong shares through a mainland broker, settled in CNY) cannot be recorded with **Record an entry**; import the broker's file.
An opening balance must include the contributed capital (the money you have paid into the account in total). Only when the booking API is called directly, without the page, is it booked as 0 if left out.

### Entries

The address is `/ledger`. It lists every confirmed record by date. Buys, sells and cash records have **Correct**: the form is filled in as in the original record, and after you change it the reversal and the new record are in one preview, so that both are confirmed together or neither is booked. A record corrected within the same day keeps its original place in that day, so sales later that day are still calculated with the right cost. You can also undo a single entry with **Reverse**. The original record is always kept. You can filter by account, type, date and note, and the filters are kept in the page address. The foot of the table totals buys, sells, fees, and dividends and interest, per currency.
**Import** at the top right of the page opens the import page.

### Holdings and cost

The address is `/ledger/positions`. It shows the holdings of each account, their weighted average cost (buy fees included) and the cash. These are bookkeeping figures, not live market value; for market value see the Today page.
The accounting rules are in [LEDGER.md](LEDGER.md) and [ACCOUNTING.md](ACCOUNTING.md).

## Import a broker file

The address is `/ledger/import` (**Ledger › Import**). The full description of the rules and fields is in [IMPORT.md](IMPORT.md).

![Import preview of a synthetic broker file: the number of rows per status, the status of each row and the reconciliation](images/en/import-preview.png)

### What it can read

- Settlement statements (交割单, the broker's list of settled trades), cash statements (资金对账单), holdings statements (持仓), and this app's own CSV template (press **Download the template** on the upload page).
- CSV, TXT, XLS, XLSX, and web pages saved as `.xls`; UTF-8 or GBK; at most 5 MB and 20,000 rows.
- There are presets for the formats of Chinese trading apps such as Tonghuashun (同花顺), Eastmoney (东方财富) and Tongdaxin (通达信), but **the presets were written from published column names and have not been checked with real broker files**, and the page says "Preset not verified with a file from your broker". If a column is read wrongly, correct it in step 2; the corrected mapping is saved per account and header layout and used automatically next time.

### The four steps

1. **Choose a file**: choose the account to import into (or choose **New account…** and enter a name for it), then choose a file or drop it on the page. An account without an opening balance has to get one first, for example by importing a holdings statement; only then can you import a settlement statement into it.
2. **Check columns**: check what each column stands for (date, code, action, quantity, price, amount, fee columns and so on). When everything is settled, press **Continue: preview & duplicates**.
   - When there are **Columns in conflict**, for example two trade price columns with different values, you must choose one of them.
   - When the file contains several cash account numbers (资金账号) or shareholder codes (股东代码, the investor's number at an exchange), choose which of them belong to this account; the other rows become **Needs review**.
   - For numeric codes of 5 digits or fewer, choose whether to read them as **Hong Kong** or as **A-share** (mainland Chinese) codes.
3. **Preview & duplicates**: the status of every row and the totals, and the **Reconciliation**. What the statuses mean:

   | Status | Meaning |
   |---|---|
   | **New** | Can be booked; ticked by default |
   | **Possible duplicate** | The ledger already has a record with the same account, date, security, type and quantity (or the same currency and amount), for example one entered by hand; not ticked by default |
   | **Already imported** | This row is already booked and is not booked twice |
   | **Differs from the booked entry**; the page shortens it to **Changed** | An entry with the same number is already booked with different content; not booked, and the fields that differ are listed |
   | **Needs review** | Something needed for booking is missing or cannot be determined, and the reason is given; not booked until corrected |
   | **Skipped** | Canceled orders (撤单), rejected orders (废单), lottery numbers for new share subscriptions (申购配号), designating a broker for Shanghai shares (指定交易), moving shares to another broker (转托管), freezes (冻结) and the like |
   | **Not supported** | The Beijing exchange and B shares (mainland listings traded in US or Hong Kong dollars) |
   | **Combined** | The lending row of a reverse repo (逆回购, short-term lending of cash against bonds on the exchange), merged into its repayment row |

4. **Confirm**: press **Make the preview**, check it, then press **Confirm and book**. More than 1,000 records are confirmed in batches (such as **Batch 1 of 3**); the next batch is prepared after the previous one is confirmed. The page says **Everything is already imported** only when all remaining rows are already imported, skipped or merged; otherwise it says which rows are left.

### How some rows are booked

- **Southbound Stock Connect** (港股通, Hong Kong shares bought through a mainland broker): booked as a currency exchange for the CNY settlement amount (发生金额) plus the trade in HKD, so that the change in cash is exactly the settlement amount. A fee the file states in HKD is converted to CNY at the settlement rate (or the rate implied by the settlement amount); it is never taken as CNY.
- **Dividends**: when the file states the amount before tax, the tax and fees withheld and the amount received, and "before tax − withheld = received", the amount received is booked. When they do not add up, the row needs review: enter the amount you really received.
- **Amounts with `$`**: a `$` on a trade price or trade amount is read as the currency of the market the security is listed on (US dollars for US stocks, Hong Kong dollars for Hong Kong stocks). When nothing tells whether it is US or Hong Kong dollars, the row needs review.
- **Order within a day**: without trade times, the order is worked out from this account's own cash balances (balances of other cash accounts are not used). Without balances either, only this account's buys and sells are moved: a sale is placed before the buy that needs its money, so a row is never judged short of cash because of the order of the rows. Other rows (deposits, dividends, funds, rows of this app's template and so on) keep their order in the file. When a day has a split, bonus shares or another row that changes the number of shares, and the same security was also bought or sold that day, the whole day keeps the order of the file. Exports sorted with the newest first are recognized too.
- **Numbers in workbooks**: cells stored as numbers in XLS / XLSX are read at their exact value, whatever decimal comma style the text cells use.
- **Overlapping exports**: when two exports overlap and have no trade numbers (成交编号), trades already booked are first matched by their own price, so only the new trade is booked. Two trades that both have a trade number, and different ones, are two trades and are not marked as possible duplicates; leading zeros are ignored when numbers are compared (a workbook stores the text `000123` as the number 123).
- **Codes spelled differently**: the check for rows already imported and the reconciliation compare by security, whatever the spelling (for example `HKG:700` in the ledger and `00700` in the file).
- **What you do by hand**: payment for and booking of new shares won in a subscription lottery (新股中签), rights issues (配股), ETF creations and redemptions, purchases of funds outside the exchange (场外基金), margin trading and short selling (融资融券) and general cash adjustments are marked as needs review or skipped; add them with **Record an entry** after the import. The Beijing exchange is not supported.
- **Known limitations**: when one Hong Kong stock is in the ledger under two spellings, or a buy is listed before the deposit that pays for it on the same day, the row is marked as needs review. What to do is in [Known limitations](LIMITATIONS.md#ledger-and-import).

### What to do with rows that need review

1. Press **Fix** in the row. The dialog **Fix row n** says why the row needs review (**Why it needs review**) and which fields to change.
2. Correct them and press **Save changes**; if you do not want to import the row, press **Skip this row**.
3. When the cause is the column mapping or the account, go back to **Check columns** and fix it there.
4. When the dialog says "This row cannot be changed here", add it with **Record an entry** after the import, or correct the file and import it again.

Rows you do not deal with are not booked; the reconciliation lists them as a possible cause of a difference.

### Reconciliation

- When the file has columns for the cash balance and the share balance, "the ledger as of the last day in the file + the rows of this import" is compared with the balances in the file. The result is **Match**, or the difference with its likely causes. When there is a difference, you must first tick **I have checked these differences and still want the preview**. If rows that would change that cash or those shares still need review, are unsupported or are not ticked, it says **Not compared**, with how many rows were left out, even when the numbers agree; it does not say they match.
- A holdings statement imported into a **new account** creates an opening balance. The opening date, the cash in each currency and the contributed capital (the money you have paid in overall) are not in a holdings statement, so you have to enter them and press **Save the opening details**. For the contributed capital the page suggests "cash + positions at cost + fund value" and says "Estimated as cash + cost of the holdings + fund valuation, for reference only: replace it with the money you have actually put in, in total". Once booked it is no longer marked as estimated, and the total profit on the Today page is calculated from it. A broker's "reference" or "diluted" cost (参考成本, 摊薄成本) includes realized profit and loss and can differ from the ledger's weighted average cost.
- A holdings statement imported into an **existing account** lists the quantity in the file next to the quantity in the ledger, with **Match**, **Differs** or **Not compared**. A row with a difference offers **Record an entry** to add what is missing; correcting trades are never created automatically.

### Importing again, and expiry

When you import the same file again, every row shows **Already imported** and nothing is booked twice. The uploaded file itself is not stored; the import record is deleted after 30 days.
A booking preview is tied to its import: when the import is changed, deleted or expired, or the ledger has changed, the preview is void and you have to press **Make the preview** again.
After an upgrade to a version that changed the import rules (the version of the rules is `INTERPRETATION_VERSION` in `dashboard/core/importers/__init__.py`, now 4), a booking preview made under the old rules and not yet confirmed is withdrawn when you confirm it; import the same file again.

## Trade plans

Address `/plans` (**Plans & review › Plans**). A plan is only for your records and reminders; it never places an order.

1. Press **New plan** and fill in the form: the **Stock**, the **Account** (if you choose none, the plan applies to all accounts), **Why buy it**, **What would show I am wrong**, the entry range, the **Stop-loss**, the **Target**, the planned position in % of the portfolio or the **Planned shares**, and the **Review date**.
2. Press **Save draft** or **Save and start**. Activating a plan automatically creates its stop, target price and (when a planned weight is given) weight limit alerts; when the plan is closed or canceled, these alerts are disabled. There can be only one active plan for the same security in the same account.
3. The list of plans and a plan's details show the current price, the distance to the stop, the distance to the target, the current and the planned weight, and the maximum loss under the plan (for Hong Kong and US stocks converted to CNY at the current exchange rate, and marked **Estimated** when the rate is not verified). While a US close is not final yet, the price in a plan is shown in amber with the reason, as on the Today page.
   - You can move the stop of an active plan up to breakeven or into profit, as long as you do not change the entry range (the stop must still be below the target; the stop of a draft must still be below the entry price). The maximum loss is then recorded as 0, and the plan states the profit that the stop locks in, for example "The stop … is not below the …: reaching the stop costs nothing and, with … planned shares, locks in …".
   - The days on which a plan is activated and ends are counted in local trading days of the security's market: for a US plan, the New York date decides whether a trade falls within the period of the plan.
4. The previews of **Record an entry** and **Import** show **Compared with the trade plan**. It points out a buy without a plan, a price outside the entry range, a buy at or below the stop, more than the planned shares or weight, a sale below the stop, a sale before the target is reached, and so on. **It only warns and never blocks**: the ledger records what actually happened.
5. To close a plan (**End the plan**) you have to say why (**Why it ends**); when you cancel one (**Cancel the plan**), the reason is optional. A plan's details show the trades and alert rules linked to it, and there you can press **Backtest this plan**.

## Daily brief

Address `/review` (**Plans & review › Daily brief**). Two briefs are made automatically on every A-share trading day (A-shares are stocks listed in mainland China):

- **Pre-market brief** (08:45): the overnight US, Hong Kong and A-share indices; how far each holding and watchlist item is from its stop and target; plans and notes whose review date has come; announcements and news about your A-share holdings since the previous close (original text from third-party websites, for reference only); alerts that fired recently; proposals waiting for confirmation.
- **Post-market brief** (15:45): the day's trades and how they compare with your plans; the day profit of each holding (every row says which day's close or intraday price it uses); alerts that fired that day; holdings beyond a stop or target; lessons (about your trading, proposed by the assistant) waiting for confirmation.

![The pre-market and post-market briefs of a fictional trading day](images/en/brief.png)

Every number is computed by the program from the ledger and from quotes that carry a status label, and shows its source and time. A number that cannot be obtained reads **Unavailable** with the reason; when the data source of a whole section is unavailable, the section reads **Source unavailable**.

- Quantities, prices and fees of trades are written exactly as the ledger holds them, with every digit.
- When an alert rule and a trade plan give the same stop or target price for one holding, it is listed once and counted as one breach, and every plan and rule behind it is named.
- When some holdings under **Holdings past a stop or target** have only a price that is **Stale**, or a US close that is not final yet, the count is marked **Estimated**, and the holdings that could not be checked are listed.
- **Pending proposals** counts every preview that was made against the current version of the ledger and can still be confirmed (manual previews that have already expired are not counted). The ledger page lists at most 30 regular proposals and 10 manual previews, so when there are many, the numbers in the two places differ.
- Briefs go only to the notifications inside the app (the bell). They are not pushed to Feishu (a Chinese workplace chat app); only the daily close report is pushed to Feishu.

Use ‹ › to change the trading day, and press **Make now** / **Make again** to make a brief by hand. When a brief fails, the parts already made are still saved, and the page shows when it will be tried again. With `TRACKER_BRIEF_COMMENTARY=1` a comment by the chat model is added. It is shown apart as **Comment by the model** and supplies no facts.

Times and switches: `TRACKER_PREMARKET_TIME` and `TRACKER_POSTMARKET_TIME` set the times; `TRACKER_PREMARKET=0` and `TRACKER_POSTMARKET=0` switch a brief off. Set them as environment variables or in `.env`; they take effect after you restart the backend.

## Automatic snapshot after the close

While the backend runs, it makes the close snapshot (the saved valuation of the day) by itself. You do not have to run a command every day, and you do not need a separate scheduler:

- **Time**: 15:40 Beijing time on A-share trading days (days on which the mainland China exchanges are open). It does not run on weekends or on days when the exchanges are closed (the holiday table is `dashboard/core/market/holidays.json`).
- **Only while the backend runs**: a backend started after 15:40 still makes the snapshot of **that same day**. Days on which the backend was not running are not made up later; use the manual command below.
- **What it does**: it runs `engine/scripts/portfolio_daily_update.py --action auto-pipeline --date <that day>`. This pipeline holds the write lock (the project's other programs wait until it is released) and makes the snapshot, the day's row in `history.csv` and the daily report in Markdown (saved in `engine/reports`; set `TRACKER_REPORTS_DIR` to use another directory, for example `reports` under the data directory, so that it is backed up together with the data). When `config.json` in the data directory sets `feishu_chat_id`, the daily report is pushed to Feishu; when it does not, the report is only saved.

  Dates are Beijing dates: without `--date`, every script uses today's date in Beijing. The time at which the snapshot was made is recorded with its time zone, and the time at the end of the report is written in Beijing time (for example 2026-11-20 15:40:12（北京时间）, where 北京时间 means Beijing time), whatever the time zone of the server.

  When the day's snapshot already exists it is not made again; only a missing history row or report is added.
- **When a price is missing**: if the price of any holding cannot be fetched, no snapshot is saved (the holding is not counted as 0) and the run is recorded as failed.
- **Only closing prices are booked**: the price of a market that is still trading, or whose close is not final yet, is not a closing price and is not booked into the snapshot. When you hold Hong Kong stocks, Hong Kong's close is not final at 15:40 (it is final only at 16:10, after the closing auction, the last round of matching that sets the closing price). That run **does not count as failed**: its status is **Waiting**, with the reason "Waiting for the final close (Hong Kong); recorded after 16:10". It sends no notification and uses up no retry, and the scheduler's first check after 16:10 (within about a minute) makes the snapshot. A manual run during the wait checks once immediately: if the close is final, the snapshot is made; if not, it goes on waiting (still the same record, no failure, no notification). With A-shares only, the snapshot is made at 15:40 as usual.

  A day's snapshot books only that day's closes (for A-shares and Hong Kong stocks the trading day itself, for US stocks the New York trading day of the night before). When it is made before that day's close (for example, a daily report made in the early hours, after you recorded a trade dated today on the Feishu card), it never books the previous day's close as that day's, whichever route it takes (the close snapshot, `--action auto-pipeline` or `pipeline`, or the report of the Feishu card). It waits, just as it does when a close is not final yet (with A-shares only, until 15:00 that day). A market that is closed that day still carries the close of its latest trading day. When an older version made the day's snapshot before the closes were final (judged by the time recorded in the snapshot), a pipeline that runs after they are final makes it again from the closing prices, together with the history row, the report and the push, instead of only filling in what is missing.

  For US holdings, 15:40 uses the New York close of the night before, which is already final, so there is no wait. Only a retry that runs after New York has opened in the evening waits until that day's New York close is final (16:30 New York time, 13:30 on an early-close day) before it is booked. Hong Kong half days (close at 12:00, final at 12:10) and Hong Kong holidays need no wait.

  Whether a price is a closing price is judged by the same table of rules as on the Today page (`dashboard/core/market/quotes.py`), and the codes requested from Yahoo are also the same as on the Today page (for example `HKG:00700` → `0700.HK`, `NYSE:BRK.B` → `BRK-B`). Holdings that Yahoo has no price for, or whose price cannot be booked, are then requested from Tencent in one request (the codes are again the same as on the Today page, for example `sh600519`, `hk00700`, `usBRK.B`; the connection is direct, or through the proxy of the environment with `TRACKER_TENCENT_PROXY=1`; `tencent_url` in `config.json` replaces the address). They are judged by the same table, and when one is booked the output says 价格取自腾讯行情 (price taken from Tencent). A holding that is only waiting for its close to be final is not requested from Tencent (every source has to wait). A holding that is waiting for the closing auction's trade to reach Yahoo is requested from Tencent, and if Tencent already has a close that can be verified, it is booked directly.

  For each holding the snapshot records in `price_source` (`yahoo` or `tencent`) where the price came from, and 数据来源 (data sources) at the end of the daily report lists the sources actually used that day (still Yahoo Finance when everything came from Yahoo; Yahoo Finance、腾讯 (Yahoo Finance and Tencent) when some of it came from Tencent).

  A Tencent price is booked only when it is a **closing row**: its quote time is on that trading day and not earlier than the closing trade (A-shares 15:00, Hong Kong 16:08, US 16:00), and for US stocks it must also be within one minute after the close (Tencent does not tell after-hours trades apart). A price with an earlier time (during the session, before the closing auction, a placeholder before the open) is never booked, however late the run is. The close of the previous trading day is carried forward only when Tencent marks the stock as suspended. While the run waits for Yahoo's closing auction trade, only a close that Tencent can verify ends the wait; an estimate does not.

  The pipeline limits the snapshot to 120 seconds. The Tencent request takes at most 6 seconds, and when the time left is not enough for the exchange rate request (30 seconds), Tencent is not asked any more; the run finishes, or waits for its retry, as usual.

  With `TRACKER_QUOTE_SOURCE=tencent` only Tencent is used, with `yahoo` only Yahoo, and with `eastmoney` also only Yahoo (the snapshot does not read Eastmoney's quotes). A price that the Today page would mark **Stale** is not taken for a closing price. For example, when at 16:10 the source still has a Hong Kong price from 15:55 (earlier than the closing auction's trade), the status is again **Waiting**, with the reason "Waiting for the final close (Hong Kong); recorded at 16:28 at the latest". The price of the closing auction can reach the source at any moment (Yahoo is usually about 15 minutes late, so the 16:08 trade appears only around 16:23). The run therefore fetches again at every five-minute mark (16:15, 16:20, 16:25), and as soon as it gets a close that can be verified it books it, without marking it as estimated.

  If there is still no later trade time once the time of the closing trade plus the source's normal delay has passed (Hong Kong 16:28, A-shares 15:20), the last price traded that day is booked and marked **with estimates**; see the estimate mark below. This happens with a rarely traded stock that had no trade in the closing auction, or with a source that does not update the time of the close. The run finishes normally; it does not count as failed and sends no notification. A last New York trade more than one minute before the close (for example a price stuck at 14:42) is not a closing price either; it is booked as the last price traded that day and marked **with estimates**. When no price can be fetched at all, this is still treated as a missing price and retried automatically.

  Amounts are computed with the ledger's own digits (quantities and cost prices are not cut off), as on the Today page.
- **The estimate mark**: in the cases below the snapshot is made as usual, but it is marked **with estimates** (含估算 in the daily report) with the reason, by the same rules as **Estimated** on the Today page:
  - a holding has no new trade price for the latest trading day of its market (it may be suspended, or the source has not updated): it is booked at the latest close;
  - a holding traded that day but has no new trade time after the closing auction: it is booked at the last price traded that day (the reason reads "No newer trade time after the closing auction; recorded at the last price of the day");
  - the year of the close is not in the holiday table, so the close cannot be verified;
  - an exchange rate has not been updated for more than 1 hour, or the source gave no time for it. The rate comes from the same source as on the Today page: Yahoo first, then Eastmoney's offshore rate (the rate of the yuan traded outside mainland China) when Yahoo's is stale or has no time. When `TRACKER_QUOTE_SOURCE` selects only one of these two, only that one is used; Tencent has no usable exchange rates, so with `tencent` the rate still comes from Yahoo first, then Eastmoney. Only when neither has a verified rate is the newest of them used and marked as estimated;
  - the holdings come from the old holdings files, which have not been [migrated to the ledger](#migrating-the-old-holdings) yet (the reason reads "The holdings come from the earlier holdings files and have not been moved to the ledger yet"). The Today page then shows "No confirmed holdings yet" without totals, while the snapshot is still made from the old files. After you migrate them in `/setup` and confirm the entry, later snapshots are made from the ledger and no longer carry this mark.

  The mark is stored in the snapshot file (`summary.estimated`, `summary.estimated_reasons`, and `estimated_reason` on a holding; `holdings_source` records whether the holdings come from the ledger, `ledger`, or from the old files, `legacy_files`). It is shown in the first line of the daily report; in the summary of the run ("with estimates: …" with the reason; this is what the **Snapshot after the close** line of the post-market brief shows); and on the page **Returns & drawdown**: the amber mark below the chart, the **Estimated** label in **Daily records**, and the note at the top of that day's holdings. The chart, the drawdown and the monthly returns use the figures of these days as usual; check them before you use them in a review.

  A suspended stock and a source that has not updated cannot be told apart; both are booked at the latest close and marked **with estimates**. After the stock trades again, the exchange rate or the source recovers, or the holdings are migrated to the ledger, a day with the mark is **not made again automatically**: when the day's snapshot already exists, the automatic snapshot only adds a missing history row or report.
- **The first snapshot**: when there is no earlier snapshot or history row to compare with, the day's change, the deposits and withdrawals and the daily return are recorded as unavailable, not as 0; they are left empty in `history.csv`, and the page shows —.
- **Failure and retries**: a failed run is retried automatically once after 15 minutes and once more after another 30 minutes (until 09:00 the next day at the latest). If it still fails, one notification is sent. Once the problem is solved, you can press **Run now** under **Settings › Jobs & notifications**, or use `POST /api/routines/close_snapshot/run`.
- **Checking the status**: the **Today's snapshot** tag at the top of the Today page (**done**, **being made**, **to be recorded after 16:10**, **another attempt will follow**, **failed**, **skipped**, **unavailable** or **not automatic**), and `GET /api/routines/status` and `GET /api/routines/runs`. While the run waits for the price of the closing auction, the tag gives the time of the next check (for example **Today's snapshot to be recorded after 16:15**); the latest time at which it is booked (16:28) is only in the tooltip ("Waiting for the final close (Hong Kong); recorded at 16:28 at the latest").
- **When it does not run**: in demo mode; in research mode, `TRACKER_LAB_ONLY=1`; with scripted quotes, `TRACKER_QUOTE_SOURCE=fake`; when switched off with `TRACKER_CLOSE_SNAPSHOT=0`. When there is neither a ledger nor a holdings file yet, it is recorded as **Skipped**.
- **When it is unavailable**: the data directory has no `config.json` (`make setup` copies one from `engine/portfolio/config.example.json`); no holdings were in force on that day; or the installation has no snapshot engine.
- **Docker**: the backend image contains only `dashboard/` and no snapshot engine, so the status shows "This installation has no snapshot engine (engine/scripts), as in the Docker image of the backend". Use the manual command below on the host (you can put it in cron, to run after 15:40); it uses the same `engine/portfolio` directory that the container mounts.
- **If you already have a cron job or a separate scheduler**: using both does not make the day's snapshot twice, and the report is made and pushed by whichever runs first. If you want to keep only your existing scheduled job, set `TRACKER_CLOSE_SNAPSHOT=0`.

If you do not keep the backend running, run the same process by hand:

```bash
cd engine && python3 scripts/portfolio_daily_update.py --action auto-pipeline
```

`engine/scripts/portfolio_scheduler.py` can still be run on its own (at 18:00 Beijing time it asks about changes in your holdings, at 19:00 it runs the pipeline, whatever the time zone of the server). This script, `portfolio-cron.sh` and `portfolio-daily.sh` use by default the Python interpreter that started them (`python3` for the shell scripts, or the one named in `PYTHON`). To run them in a conda environment, set `CONDA_ENV=<environment name>` (`CONDA_EXE` names the conda executable).

## Returns and drawdown

Address `/tracker` (**Today › Returns & drawdown**; formerly called Portfolio trend). It reads the records and holdings snapshots saved after each day's close; it is not a live valuation.

![Returns and drawdown (fictional data): the return compared with an index, the drawdown, and where the profit and loss came from](images/en/performance.png)

- Choose the period, the account and the index to compare with (**CSI 300**, **Hang Seng**, **S&P 500**, or **None** for no comparison). All choices are kept in the page address.
- One sentence at the top says whether you made or lost money in this period and which stocks it mainly came from. Below it are **Profit** (in money), **Return (time-weighted)**, **Excess over …** (the index), **Current drawdown** and **Max. drawdown in period**. The time-weighted return leaves out the effect of deposits and withdrawals, so it differs from the total profit in % on the Today page, which is relative to contributed capital (the money you paid in less what you took out).
- **Chart over time**: either the return, with the index and the drawdown, or net assets, with contributed capital. The chart marks days with money coming in or going out and days that contain estimates; click a day to see its holdings.
- **Sources of the result** (where the profit and loss came from): by holding, account or market. The rows add up to **Profit**. Funds, **Other** (exchange rates on cash, dividends and fees, and what cannot be explained) and the part before the first holdings snapshot each have a row of their own. When the part that cannot be explained is large, the **Other** row states its amount and the reason directly. The reasons for estimates are summed up in one or two lines; the full reason and the quote times for each stock are under **Details**.
- The page also has **Accounts compared**, **Monthly returns** (click a month to see only that month), **Risk and methods**, **Holdings of the day** and **Daily records**.
- Days whose snapshot contains estimates are marked **Estimated**; see the estimate mark under [Automatic snapshot after the close](#automatic-snapshot-after-the-close). For a day without a snapshot there is only the summary of assets, without details of the holdings.
- Early snapshots have only the total cash, not the cash per currency. On those days the **Margin debt** is not known, and the page does not claim that there was none.
- An account that is added, or that is no longer recorded, counts as money coming in or going out at its net assets at that time, not as profit or loss of that day.
- **This year** counts from the year that today is in: in January, until the first record of the new year has been saved, it is empty.

Each figure is defined in [ACCOUNTING.md](ACCOUNTING.md).

## Trade review

Address `/trades` (**Research › Trade review**). It answers the question "did my buying and selling help?"

![Trade review (fictional data): your own trades compared with never touching the shares](images/en/trades.png)

- **All stocks**: the actual result is compared with not touching a single share from the starting point on. The difference is the effect of your trading, split into a part from sales and a part from purchases, and then listed by stock. A new purchase is compared with not buying and keeping the cash. Dividends due on the shares held at the starting point are listed separately; dividends received on shares bought later, and dividends missed on shares sold, count toward the effect of that trade.
- **One stock** (**My trades reviewed** on the stock's page): looks only at sales and compares them with never having sold. The part you bought back later is counted at the price you paid for it; the part you did not buy back is counted at the latest close. The two places answer different questions, so their numbers will not be the same; **How it is calculated** explains this.
- Trades from before the ledger began are inferred from the changes in the number of shares in the daily snapshots and are marked **Estimated**: they use that day's price and have no fees.
- When there is no current price, when a price does not fit that day's high and low, or when a split seems to be missing from the records, no comparison is made and the reason is given. When there are too few trades, the page says so ("too few to conclude anything, just for looking back").

  Trade prices in the ledger must lie within the high and low of their day. Snapshot prices are used only to check the daily bars. If the snapshots of a few days (at most 3, or a tenth of the days checked if that is more, and never more than the days and trades that do match) used the price of the trading day before or after, one sentence says so and the comparison is not affected. If only one day out of 20 or more matches no neighboring trading day either, the comparison is still made and that day is named (except the first day, the last day and days with a trade). If several days in a row differ from the close by the same ratio, or if more days do not match, there is still no comparison. Snapshots of the same stock in several accounts are counted together.
- **Realized profit** counts only the sales in the ledger. Each currency is kept apart, and they are not added together.

## Notes

Address `/notes`: research notes that record why you invested, what would make the reason invalid, and the next review date. A new entry does not overwrite earlier conclusions. When the review date comes, the note appears on the Today page and in the pre-market brief.

## Backtest

Address `/backtest` (**Research › Backtest**). It tests a simple rule on one stock with past prices, and says how reliable the result is.

![The result of a backtest (synthetic data): the conclusion, the comparison with holding all the time, net value and drawdown, and notes on how far to trust it](images/en/backtest-result.png)

1. **Quick backtest**: choose the **Stock** (type a code or name, or open the list to pick a holding). You can also press **Backtest** in a holding's row on Today or **Holdings & cost**, to backtest that holding; press **Backtest** on a stock's page; or press **Backtest this plan** in a trade plan.
2. Choose a method:
   - **Holding (for comparison)**: buy on the first day that can be traded and hold to the end;
   - **Moving average**: buy when the close rises above the N-day moving average, sell when it falls below;
   - **Rebound after a fall**: buy when RSI(14), the relative strength index over 14 days, is below 30; sell when it is above 70, after holding for a full 20 days, or at a loss of 8%;
   - **Breakout**: buy when the close is a new N-day high, sell when it falls below the lowest close of M days;
   - **Stop and target (a holding)**: buy on a given date, then leave at a loss of 8%, at a gain of 20%, or after a fall of 10% from the high. Each of the three can be switched off.
3. Choose the period (**1 year**, **3 years**, **5 years** or **Custom**) and the **Capital**, then press **Start the backtest**.
4. The result: a conclusion written by the program; a comparison with holding the same stock all the time and with a market index (CSI 300, Hang Seng Index or S&P 500); the return curve, the drawdown, every trade and the monthly returns; and caveats (such as in-sample, meaning that the rule was not tested on any other period or stock; prices not adjusted for dividends and splits; data spliced together from separate downloads; assumed fees). A comparison that cannot be computed is shown as **Unavailable**, not as 0%. An AI reading is not made by default; press **Generate an AI reading** when you want one.

   A position that has not been sold when the data ends does not count as a completed trade. It is listed apart under **Still held at the end**: buy date, valuation date, shares, average buy price, last close and unrealized profit, with the status **Valued, not sold**. **Completed trades** lists only positions that were sold.
5. **History** keeps every run (with a manifest of the run: the settings, a hash of the data, and the versions of the engine and the fee table). You can press **Run again** to check it; it shows whether the data, the strategy, the settings or the engine have changed (for an uploaded strategy, the fingerprint used for this also covers the local modules it imports). The history lists 100 runs at a time; press **Load more** for earlier ones. A backtest saved with unadjusted prices is still unadjusted when you open it again. Records saved by v3.2.1 and earlier are marked **Record from an older version**: they show only what was saved then, the missing parts are shown as unavailable, and they can be exported but not run again.

   **Data** manages the local cache of daily bars. For each security and each kind of price adjustment it shows the source, the download time, the date range and whether the data is complete. **Update to today** refreshes every kind of adjustment in the cache and states to which day each one now reaches. **Strategy files** shows the built-in strategies (uploading Python strategies is off by default and needs `TRACKER_ALLOW_CUSTOM_STRATEGIES=1`).

How orders fill: at the opening price of the next bar (one bar is one trading day) after the signal, with 0.05% slippage (every price is assumed to be that much worse for you). A-shares follow T+1: shares bought today can be sold only from the next trading day on. The lot size is 100 shares (on the STAR Market of the Shanghai exchange, at least 200 shares and then in steps of 1 share; for Hong Kong 100 shares are assumed, and the result says so). Nothing fills on a day when the price stays locked at the price limit (the furthest an A-share may rise or fall in one day). At most 10% of a bar's volume is used. Stops and targets trigger within a bar. A buy order that does not fill expires after 1 bar; a sell order is retried for at most 20 bars.

Taxes and fees are read by date from `dashboard/backtesting/broker/fee_schedules.json` (stamp duty, transfer fee, Hong Kong trading fee and levies, US SEC fee). The default commission is only an assumption, and you can change it. **Not modeled**: minute data, short selling, margin, options, placing orders, screening many stocks, a table of Hong Kong lot sizes, and the dividend tax that depends on how long you held the shares.

**Compare methods** (switch to it inside the quick backtest): compares **Holding**, **Moving average**, **Rebound after a fall** and **Breakout**, with their default parameters, over the same period and with the same capital and fees. For one stock it shows the curves and all the figures. For 2 to 6 stocks it is a table in which each cell is the difference from holding all the time; click a cell to open the full backtest. When the dates or sources of the data are not the same, the page only states the differences and does not rank. The results are not saved in the history. The link contains only the settings; after opening it again, press **Start the comparison** to compute it once more. Picking the best of several methods is itself a choice made on the same stretch of history; it does not mean that the method will work later.

**Parameter search** (the tab of that name on the backtest page): one preset method × several sets of parameters × up to 6 securities, with at most 60 sets of parameters and 240 backtests at a time. The history of each security is cut into two parts: the training period (by default the first 70%) is used to choose the parameters, and the out-of-sample part is used only for checking and takes no part in the choice. Each part starts with the full capital and no position, and every run is a complete backtest. Sets without a trade in the training period are placed last; when no set has a trade, no conclusion is drawn. The results are kept only in memory and must be run again after the backend restarts; to keep a set of parameters, press **Full backtest** to run it once, which saves it in the history. **Stop and target (a holding)** buys only once and cannot be searched.

Where the daily bars come from: Shanghai and Shenzhen stocks, ETFs and A-share indices are requested from Eastmoney first, and from Tencent when Eastmoney refuses; Hong Kong stocks are requested from Eastmoney first, and from Yahoo when Eastmoney refuses (only forward-adjusted, meaning that past prices are restated for later dividends and splits). When Eastmoney drops the connection or does not answer within 8 seconds, requests that have a fallback source ask the fallback first for the next 30 seconds; each further dropped connection doubles this time, up to 10 minutes. As soon as Eastmoney recovers it is used again. Requests without a fallback (such as unadjusted Hong Kong prices) still ask it directly. The source named in a result is the one that actually supplied the data.

Methods that read no indicator, such as holding all the time, get no automatic warm-up (extra bars before the start, used only for indicators), and they do not carry the two caveats about parameters seen on the same stretch of history and about too few completed trades.

When the daily bars in the cache stop before the latest trading day that has closed, they are downloaded again (at most once an hour for the same series; backtests in between rely on the latest check). If the source still does not have that day, the result ends at the last bar there is, and the caveats say up to which day the quotes reach (`data_ends_early`).

Demo mode can backtest only the codes in the demo holdings. It uses fictional prices made by the program, does not compare with an index, and does not save the result in the history.

The known limitations are listed [here](LIMITATIONS.md#backtest).

## Assistant

Click **Assistant** in the header to open the chat panel (on a phone it is in the bottom bar). The assistant is optional: everything else works without a model.

- Setting it up: the **AI assistant** step of the setup wizard, or **Settings › Model**. It supports DeepSeek, OpenAI, Anthropic and OpenAI-compatible endpoints (such as Ollama or vLLM on your own machine).
- What it can read: the valuation on the Today page (with quote times and states), quotes, the watchlist, alert rules, trade plans, briefs, confirmed trades, research notes, daily bars, technical indicators, and news and announcements about single stocks. Market breadth (how many stocks rise and how many fall), sectors and the news flashes of CLS (a Chinese financial news service) are off by default (`TRACKER_AGENT_BREADTH=1` and `TRACKER_AGENT_CLS_FLASH=1` turn them on).
- It can only propose: ledger entries, alerts, plans, additions to the watchlist and lessons are all previews that wait for your confirmation (the amounts and quantities it gives are read as the exact decimal numbers written; a number with a floating-point error is refused). They appear under **Pending** in the header and in the chat; press **Review the proposal** to look at one. Before it proposes an opening balance it must first get the contributed capital of every account from you; otherwise no proposal is made.

  Lessons and changes to your trading profile that it draws from a conversation become proposals waiting for confirmation under **Settings › Trading preferences**. A lesson you have discarded is not proposed again, and a sector you say you do not like (such as banks in 我不喜欢银行股，只喜欢科技股, "I don't like bank stocks, I only like tech stocks") is not recorded as one you prefer. Sectors are recognized by the form of the sentence, which can go wrong, so read the proposal through before you confirm it.
- Text returned by news and quote sources (including the reason why a price could not be fetched), and the names and notes you saved yourself, are all handed to the model as untrusted data. A number that is in the answer but not in the data of this turn (what was fetched for this answer) gets a footnote. The footnote checks only by the kind of unit: for a percentage in the answer it only looks at whether it appeared in some percentage field of this turn's data, not at whether it belongs to the figure in question (for example, a weight of 100% can keep "up 100%" from getting a footnote). Amounts and share counts are likewise checked only as amounts and as quantities. Rely on the numbers on the pages.

  A current price of 0 is also recognized by the form of the sentence: 现价 0.00 元 (current price 0.00 yuan) gets a footnote, while an invented 0 written like 现价为人民币0.00元 (the current price is RMB 0.00) or 当前价约为0.00元 (the current price is about 0.00 yuan) may not. When one data source of the older quote tools has no price (before the open, or for a suspended stock), the next source is asked; when none has one, the tool says it is unavailable and does not treat it as 0 or −100%. The previous close is kept from the first source that gave one.
- You can paste or drag in a screenshot for it to look at. The holdings it recognizes are only shown in the chat and are **not booked**. A cost price is taken only when the picture states it clearly; otherwise it is left empty. To book something, use **Record an entry** or import a file.
- The questions you send, today's data, the results of its tools and your pictures are sent to the model provider you configured. Its answers are for reference only and are not investment advice.

## Settings

Address `/settings/<section>`. The sections of **Settings** are:

| Section | What it holds |
|---|---|
| **Accounts & fees** | The fee rates of each account. **Record an entry** uses them to prefill an estimated fee; the real fee is the one on your broker's trade confirmation |
| **Model** | The model used by the chat assistant, and the model connections of the research lab. Research mode (`make lab`) does not start the chat assistant, so the chat model cannot be saved here in that mode, and the page says why |
| **Data & quotes** | The state of the quote sources, the cached daily bars (the prices of each trading day), and which years the trading calendar covers |
| **Jobs & notifications** | The alert monitor, the daily routines (their status, their next run, and the button **Run now**) and the notification channels. The switches and times are read from environment variables when the backend starts; they are not saved on this page |
| **Trading preferences** | Your trading profile, emotional triggers and trading lessons, and the changes proposed by the assistant that wait for your confirmation. You can also clear the assistant's memory here (**Clear the assistant's memory**). Deleting a lesson deletes only the one shown on the page: if another browser tab has already changed the list, the deletion is refused and the list is read again. Lessons have no page of their own; they are here |
| **Backup & export** | Download backups of the ledger and of the desk data, and export the entries |
| **About & help** | The version, the running mode, the language (**Browser's language**, **中文** or **English**; saved only in this browser), the appearance (**Follow the system**, **Light** or **Dark**; it follows the system by default and is saved only in this browser), **Run the setup wizard again**, the keyboard shortcuts and links to the documentation |

Keyboard shortcuts: `N` records an entry, `Ctrl K` / `⌘K` or `/` searches for a code or a name, `?` lists the shortcuts, `Esc` closes a dialog, a side panel or the assistant.

The web app reads the backend's running mode again every minute, and also when the backend comes back after an interruption. When the backend has been restarted in demo mode or in normal mode, the notice at the top and the buttons that write something change to match. You do not need to reload the page.

## Backup and restore

**Settings › Backup & export** has two download buttons: **Download the ledger backup** gives you `ledger-backup.sqlite3`, and **Download the desk data backup** gives you `desk-backup.sqlite3`. Both are consistent copies made while the backend is running. They correspond to two files in the data directory:

- **Ledger** (`ledger.sqlite3`): all confirmed entries (opening balances, buys and sells, dividends, deposits and withdrawals, currency exchanges, splits and reversals); the ledger proposals not confirmed yet, whether from **Record an entry**, from an import or from the assistant; and the research notes.
- **Desk data** (`desk.sqlite3`): the price alert rules and the record of alerts that fired; the trade plans and their links to trades; the watchlist; the assistant's proposals (including the lessons and profile changes you discarded); the pre-market and post-market briefs and the run history of the daily routines; the import records, the column mappings and the code aliases; the fee rates of each account; the notifications inside the app; and whether the setup wizard has been completed.

**Not in these two backups**: the assistant's memory (`dashboard/data/memory.json`), the model settings and API keys (`config.json`, `.env`), the experiments of the research lab, the backtest history and the cached daily bars, and the old holdings files and the close snapshots (the JSON and CSV files in the data directory). Back these up separately if you need them. **Export the entries (JSON)** makes a JSON file that is convenient to read but cannot be used to restore.

The two backups are two separate downloads, and each holds what was there at the moment you downloaded it. If you record a trade between the two downloads, they will not match. While you make a backup, record nothing, and download both files one directly after the other.

To restore (the page puts it this way: "stop the backend, replace the files ledger.sqlite3 and desk.sqlite3 in the data folder with the backups, under the same names, then start it again"):

1. Close every open page of the app. Then stop the backend (`make stop`; with Docker, `docker compose stop backend`) and every scheduled job that writes to the data directory.
2. Find the data directory (`PORTFOLIO_DIR`, by default `engine/portfolio`; with Docker it is the same `engine/portfolio`, mounted into the container). Move the existing `ledger.sqlite3` and `desk.sqlite3`, and the files of the same names with `-wal` and `-shm` at the end, out of it to another place.
3. Optional: check each backup with SQLite's `PRAGMA integrity_check`. The result must be `ok`.
4. Rename `ledger-backup.sqlite3` to `ledger.sqlite3` and `desk-backup.sqlite3` to `desk.sqlite3`, and put them in the data directory.
5. Start the backend, open the web app again, and check the account balances, the number of entries, the alerts, the plans and the research notes.

You can also restore only one of the two files. But when the two files come from different times, the import records and the links between plans and trades may not match, so it is best to restore them as a pair.

Why you must close the pages first: if a page is open during the restore, new notifications may reuse numbers from before the restore, and opening an old notification then marks new alerts as read too. Also, a proposal that you confirmed after the backup was made shows **Confirmed** when you confirm it again after the restore, but it does not take effect again. Make such a change directly in the settings.

## Upgrading from v3.2

1. Back up first. In 3.2, press **备份** (backup) on the ledger page (3.2 has no desk data file yet). Or stop the backend and copy `ledger.sqlite3` and `desk.sqlite3` (if there is one) from the data directory (by default `engine/portfolio`) to a safe place. If you still use the old holdings files, back up the whole data directory. For how to restore, see [Backup and restore](#backup-and-restore).
2. After updating the code, run `make setup` (the Python and Node dependencies have changed).
3. The databases are upgraded automatically. `desk.sqlite3` is created on the first write; if it already exists, it is upgraded when the backend starts (except in demo mode). `ledger.sqlite3` gains one table on the first write. The backtest history `backtest_history.db` gains its new columns on the first write (opened read-only, a file from an older version is read as it is, so a read-only copy can be read too). An existing cache of daily bars, `backtesting.db`, gains its new tables when it is opened. Reading alone (opening a page, or the assistant reading data) creates no file and does not change the ledger or the desk data.
4. After starting, open `/setup`. If there is no ledger yet, choose **Move earlier holdings** or **Import a broker file** to create the opening balance. If there is already a ledger, check the fees, quotes, alerts and daily routines here.
5. Once the ledger is in use, the old holdings page, `POST /api/settings/cash` and the holdings endpoints of `/api/portfolio` return 409 (an HTTP error code); a later version will remove them. Old links redirect: `/portfolio` → `/ledger`, `/memory` → `/settings/preferences`, `/help` → `/settings/about`, `/dashboard` → `/`.
6. The technical indicators RSI, ATR, ADX and MFI now follow their standard definitions, so old backtest results that used them will differ. A backtest saved by v3.2 has no run manifest (the record of the settings needed to run it again). When you open it, it is marked **Record from an older version** and the missing parts show **Unavailable**. You can export it but not run it again; the message is "This record was saved by an older version without the settings needed to repeat it (the run manifest), so it cannot be run again".
7. Alert rules that repeat each other (such as `HKG:700` and `HKG:00700` with the same threshold) are merged at the first write after the upgrade: the oldest one is kept, the others are disabled with the reason stated, and one notification is sent. A repeated rule disabled this way does not stop you from disabling or editing the one that was kept, and you can still change its own note. But you cannot enable it again while the kept one exists.
8. An import preview that was not confirmed before the upgrade (including one made by the CSV import of 3.2) is refused once when you confirm it, and withdrawn. Import the same file again. A proposal for B shares (shares listed in Shanghai or Shenzhen but traded in US or Hong Kong dollars) made before the upgrade is refused when you confirm it; just discard it.
9. If you used `portfolio_scheduler.py` or cron to make the daily snapshot, you can stop it. If you keep it, the snapshot of a day is still not made twice.

## What the messages on a page mean

| Message | Meaning | What to do |
|---|---|---|
| **Unavailable** | No usable price, exchange rate or data could be fetched. The figure and every total that contains it are not shown (they are never counted as 0) | Hover over it to see the reason. Press **Refresh** a little later, or check your network and proxy |
| **Estimated** | The figure was calculated with a price or exchange rate that is not verified (such as a stale price, the previous close, a price without an exchange time, a stale exchange rate, a close in a year without a holiday table, or a US close that is not final yet) | You can use the figure as a guide, but it is not verified. It returns to normal by itself once quotes recover |
| **Stale** hh:mm | During trading hours the price has not been updated for more than 20 minutes, or the price received after the close is not the closing price | Usually the data source is late or interrupted; wait or refresh |
| **Delayed** | The price is 1–20 minutes behind the exchange's time (Yahoo's Hong Kong quotes, for example, are about 15 minutes late) | It is still used as a verified price |
| **Close** hh:mm | The closing price of the last trading day | Nothing to do. In a year without a holiday table it is marked as estimated. For 30 minutes after the US close the hover text says "close not final yet" and it is marked as estimated too; after that it becomes the verified close by itself |
| A dotted line under a figure | The figure was rounded for display | Click it to see the full value. Booking and calculations always use the full value |
| ≈ before a figure | The figure was converted at an exchange rate, or estimated | For reference; it is not a booked amount |
| **Waiting** | The close snapshot is waiting for the closing price to be final. Examples: "Waiting for the final close (Hong Kong); recorded after 16:10" and "… recorded at 16:28 at the latest". The times are Beijing time | Nothing to do; the snapshot is made automatically when the time comes. This is not a failure. To check again at once, run it by hand with **Run now** under **Settings › Jobs & notifications** |
| **with estimates** | The snapshot of this day used estimated prices or exchange rates, or the old holdings files | Check the day before you use it in a review; it is not made again automatically |
| **Record from an older version** | A backtest result saved by v3.2.1 or earlier, with only the parts that were saved then | You can only view and export it, not run it again |
| **Valued, not sold** | A position not yet sold when the backtest ended, valued at the last close | See **Still held at the end** in the backtest result; it does not count as a completed trade |
| **Not compared** | In the reconciliation of an import, some rows that would affect this balance are not counted yet | First deal with the rows marked **Needs review** or tick the rows concerned, then look at the reconciliation |
| **Noon price** | The last price before the midday break | Nothing to do; it counts as verified, and is updated after the afternoon open |
| **Previous close** | There has been no trade yet today (before the open, or the stock is suspended), so the previous close is used | Nothing to do. Price alerts are not checked in this case |
| **Time unknown** | The data source gave a price but no usable exchange time | It is shown as estimated, and alerts do not use it |
| **Trading calendar not verified (weekdays only)** | The exchange's holiday table for this year is not included yet, so trading days are judged from weekdays only | A holiday may be taken for a trading day; wait for a new version that includes the table |
| **Paused** | The alert monitor is not checking this rule for now (the price is stale or unavailable, there has been no trade yet, or the weight is only an estimate). The reason and the start time are written after it | It continues by itself once quotes recover |
| **Market closed, not checked** | The rule's market is not in continuous trading (the regular session, without the midday break and the short call auctions around the open and the close) | Nothing to do |
| **The preview is out of date** | The ledger has changed since this preview, or a manual preview is more than 2 hours old | Press **Back to the form** and preview again |
| **Needs review** | This row of the import lacks information needed to book it, or the information cannot be determined | Open the row and correct it as the message says, or choose **Skip this row** |
| **Possible duplicate** | The ledger already has a similar entry | Tick it only after you have made sure that it is not the same one |
| **Preset not verified with a file from your broker** | The import format was written from published column names and has not been verified with a file from your broker | Check every column in the step **Check columns** |
| **Today's snapshot: not automatic** | The background scheduler is not running (in demo mode, for example) | Start the backend in normal mode |
| **Disconnected** / **Data not updated** | The web page has received no data from the backend for a while and is showing old data | Check whether the backend is running, and press **Try again** |
| **Demo mode · Fictional data, read-only** | You are using the demo data | Start the app with your own data: `make start` |

## Questions and answers

**The web page shows "Disconnected" or stays blank.** The backend is not running or failed to start. Look at the output in the terminal where you ran `make start`. `Backend dependencies are missing. Run make setup first.` means that the dependencies are not installed yet. If a port is already in use, choose another `BACKEND_PORT` / `FRONTEND_PORT`. `Backend did not become ready within 30 seconds (BACKEND_START_TIMEOUT).` means that the backend did not answer within 30 seconds, which is common on a slow or busy machine: give it more time with `BACKEND_START_TIMEOUT=120 make start` (1 to 3600 seconds). With Docker, when `docker compose up` reports the backend as `unhealthy`, write `BACKEND_START_TIMEOUT=120` in the `.env` file at the repository root; failed health checks are not counted during that time.

**The API returns `400 Invalid host header`, or you can view but not save (403).** You opened the app under a name or IP address other than `localhost`. Add it to `TRACKER_ALLOWED_HOSTS` and restart the backend, but read the [security notes](SECURITY.md) first.

**The Today page shows "No confirmed holdings yet".** The ledger has no opening balance yet. Open `/setup`, or import a holdings file under **Ledger › Import**, or use **New account (opening balance)** in **Record an entry**.

**All quotes are unavailable.** None could be fetched from Eastmoney, Tencent or Yahoo. Check your network. If you need a proxy, set `TRACKER_EASTMONEY_PROXY=1` and `TRACKER_TENCENT_PROXY=1` (these use the proxy set in the environment) or `TRACKER_YAHOO_PROXY`, and restart the backend. **Settings › Data & quotes** shows the state of each quote source.

**An alert did not fire.** First look at the **Monitor** line on the **Alerts** page: is the backend running, and does the line say **Standby** or **Switched off**? Then see whether the state of the rule is **Paused** or **Market closed, not checked**. Alerts are checked only during continuous trading and only with prices that can be trusted.

**The Today page shows "Today's snapshot unavailable".** Read the hover text for the reason: the Docker image of the backend does not contain the snapshot engine (run the manual command on the host, see [Automatic snapshot after the close](#automatic-snapshot-after-the-close)); the data directory has no `config.json` (run `make setup`); or no holdings were in force on that day.

**The Today page shows "Today's snapshot failed".** Most often the price of one of the holdings could not be fetched (it is never counted as 0). Once quotes recover, press **Run now** under **Settings › Jobs & notifications**.

**Record an entry says that B shares are not supported.** The ledger records Shanghai and Shenzhen securities in CNY. B shares trade in US or Hong Kong dollars and are not supported for now.

**When you press Confirm and book, the message is "Not booked: this preview is no longer valid".** The import was edited, deleted or expired after the preview was created, or the ledger has changed. Go back to the import page and press **Make the preview** again.

**The message is "The system is busy and cannot do this for now. Please try again later."** Another write (such as the alert monitor or a daily routine) is holding the database lock. Try again a little later.

**The start-up log has a line `SQLite 3.51.1 can deadlock when threads open and close one database file; …` (or 3.51.0).** SQLite 3.51.0 and 3.51.1 (conda's Python 3.11 came with 3.51.1 in early 2026) have a deadlock that was fixed in 3.51.2: when several threads of one process open and close the same database file at the same time, they wait for each other and none of them returns. On these two versions the program automatically opens and closes databases one at a time (`dashboard/core/sqlite_guard.py`) and writes this line in the backend's start-up log. Other versions are not affected and do not show the line. Upgrading SQLite is recommended (for example `conda update sqlite`). To see your current version, run `python3 -c 'import sqlite3; print(sqlite3.sqlite_version)'`.

**An old API endpoint returns 账本已启用：现金请在交易账本中记录（入金、出金、换汇），这里的旧版现金设置已停用。 (the ledger is in use: record cash in the ledger, as a deposit, withdrawal or currency exchange; the old cash setting here is disabled).** Once the ledger is in use, the old cash and holdings endpoints are disabled. Use **Record an entry**.

**Buttons do not work in demo mode.** The demo data is read-only (the API returns `Demo mode is read-only`). Run `make start` to use your own data.

**An import says "The file is larger than 5 MB. Export a shorter range of dates and try again."** Export several shorter date ranges and import them one by one. Rows that repeat show **Already imported**.

**pip fails to install, or cannot find a package.** pip may be pointing to an internal mirror. You can tell it to use PyPI: `python3 -m pip install -r dashboard/requirements.lock -i https://pypi.org/simple/`.

---

*Portfolio Daily Tracker — MIT License — https://github.com/Stepuuu/portfolio-daily-tracker*
