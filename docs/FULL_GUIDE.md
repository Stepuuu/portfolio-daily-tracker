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
- [Financial statements](#financial-statements)
- [Portfolio insights](#portfolio-insights)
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
- [Event lab](#event-lab)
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

- `make tour`: the portfolio in the pictures of the README. It has two accounts, three markets and more than a year of history, and is good for looking at **Returns & drawdown**, **Trade review** and the page of each stock. **Against a rule** has a rule of three months to look back on. For [What was known when you traded](#what-was-known-when-you-traded), open Sample Isle Battery Materials (two reports on one evening), Sample Southbank Interactive (Hong Kong), Sample Halcyon (New York, with the question about its dates) or Sample Dividend Low Volatility ETF (a fund). The data is generated anew each day, in `.demo/tour-<date>`; you can simply delete the old ones.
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
- **What was known when you traded** (only for a stock you hold or have traded): each of your trades beside what the company had published by that day, see [below](#what-was-known-when-you-traded).
- **My trades reviewed**: whether your sales earned more or less than never having sold, see [Trade review](#trade-review).
- **Dividends, splits and notes** (your buys and sells are each listed in **My trades reviewed** instead), the **Holdings** in each account, the **Trade plan**, **Alerts** and the latest **Backtest** runs. With a research report extension installed there is also **Company reports**.

Daily bars are kept in memory, so opening the page again within the same trading session does not download them again; during the session the last bar is updated about once a minute. When no source answers, the page shows the daily bars it fetched last, with the time they were fetched.
When the data of the latest trading day is not there yet, the page says "The daily candles go up to …". An index has this page too, without holdings and trades.
Prices, changes and closes on the stock page, in the watchlist, on the index cards and in alert rules keep every digit the source gave (for example, $0.8437 is not shown as $0.84).

### What was known when you traded

The picture has three rows: the closing price with your trades, the growth of the company's revenue (from the start of its year, against the year before), and its announcements that matter. Choose a trade: what stands left of the line had been published by that day, what is faded on the right came later, and a ring on the line came out in the days of the trade, so that nobody can tell the order. The table under the picture says the same in words, with a link to the original of each report and announcement. Click a mark, **Trade before** / **Next trade** or the menu to choose another trade; **Show the titles** lists every announcement of the stock.

- Close in time does not mean connected. The page does not say which news moved the price, and it does not judge your trades.
- The ledger has dates, not times. For the mainland and Hong Kong, what came out before 9:00 counts as published on that day; what came out after 9:00 while you could still trade counts as order unknown; anything later counts as later.
- For US stocks you are asked once whether the dates in your ledger are those of New York or of Beijing. The answer is kept for the account and can be changed. Until then, what came out on the day before counts as order unknown too.
- On the left there are only numbers that can be shown to be the ones published at the time. Where the source has changed a number since, or it cannot be checked, the page names the report only; what is known today stands on the right.
- For Hong Kong and US stocks the page names the newest report of that day; its numbers are not connected yet. A fund has no company announcements, so there are only the price and your trades.
- The app reads announcements and reports at 08:15 and 21:40 each day, the same ones as for **Results days and company events** in the brief. Days it could not read are named: a gap does not mean that nothing happened.

## Financial statements

Open **Market › Financial statements** (`/financials`) or follow **Financial statements** on a stock page. On **Today**, open **More actions** on a holding to reach either **Financial statements** or **Portfolio insights**. A holding shared by several accounts appears once. You can also search by ticker or name. The page reads saved figures first. Use **Refresh statements** for missing or stale data. Check the source, refresh time and filing date for each company.

The full app queries Eastmoney for mainland, Hong Kong and US companies. It can reuse data for 24 hours and retains saved figures if the source fails. It shows up to 16 periods in the latest reporting currency. A newer filing in the local archive may have only revenue and net income to parent. The demo reads saved data only.

To see whether rising earnings have translated into cash:

1. Select annual reports and look at revenue and net income attributable to the parent. For interim reports compare the same period of the previous fiscal year.
2. Check operating cash flow and free cash flow. Capital spending is positive here. Free cash flow equals operating cash flow less that spending.
3. Check receivables and inventory on the balance sheet. If earnings grew faster than cash flow, check the filing for collection delays, stock building and one-off items.
4. Use **Compare with** to add a second holding. Columns match only when the type of period and the end date agree. Choose millions or full amounts. Each company reports in its own currency, so compare growth rates and ratios when currencies differ.

Income and cash flow figures run from the start of the fiscal year. Balance sheet figures are balances at period end. A dash marks a missing figure or an unavailable comparison. No growth rate is calculated if the prior year's figure is missing, zero or negative. Company statements do not apply to ETFs. Figures may have been restated. For a past trade, see [what was known when you traded](#what-was-known-when-you-traded).

## Portfolio insights

Open **Research › Portfolio insights** (`/portfolio-research`) and select an account and up to 50 holdings. You can also start from one company on the statements page. Weights are shares of the value of securities in the selected accounts. Cash and a fund balance entered as a single amount are excluded. The weights of two selected stocks can therefore add up to less than 100%. Check both the holdings date and the valuation date.

1. Enter a question, for example “Are these companies taking longer to collect payments? What evidence would contradict that view?” You can also leave it blank.
2. Choose **Gather evidence** or **Multi-agent research** and press **Start research**. Both modes can update public data. Only the second calls the chat model under **Settings › Model**. Three agents examine the industry, macroeconomy and policy in parallel. A reviewer challenges their findings and a final agent summarises the result. The same model can play all five roles.
3. Open the dated sources behind a conclusion. Check which parts are reported facts, which are possible effects and what to watch next. Filter by stock or open a previous run from history. Sections with gaps, timeouts or unverified citations show the reason or source excerpts.
4. To test a hypothesis about prices, open the portfolio backtest, check the list and period, and choose a method. Today's research and statement values are never used as historical signals.

The run looks up statements, saved announcements and market records. It also checks public releases from the National Bureau of Statistics of China, the National Development and Reform Commission and the US Federal Reserve. Items dated only to the day are eligible after that day ends in the source's time zone. The model receives no stale or undated evidence.

The model receives the selected tickers, question, public evidence and prior agents' findings. Account names, share counts, amounts and weights stay local. Leave private information out of the question. The demo is read-only.

**Schedule** is off by default. There is one schedule per portfolio. Press **Use current selection** to copy the scope. Choose weekdays and a time in Beijing, save and check the next run. The backend must be running. Selected weekdays include market holidays. Selecting all follows the holdings at each run. A fixed list skips stocks sold since selection. Use **Pause schedule** to stop future runs. **History** lists the latest 50 runs.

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

- **Pre-market brief** (08:45): the overnight US, Hong Kong and A-share indices; how far each holding and watchlist item is from its stop and target; plans and notes whose review date has come; the announcements and results days of the companies you hold; news about your A-share holdings (original text from third-party websites, for reference only); alerts that fired recently; proposals waiting for confirmation.
- **Post-market brief** (15:45): the day's trades and how they compare with your plans; the day profit of each holding (every row says which day's close or intraday price it uses); alerts that fired that day; holdings beyond a stop or target; lessons (about your trading, proposed by the assistant) waiting for confirmation.

![The pre-market and post-market briefs of a fictional trading day](images/en/brief.png)

Every number is computed by the program from the ledger and from quotes that carry a status label, and shows its source and time. A number that cannot be obtained reads **Unavailable** with the reason; when the data source of a whole section is unavailable, the section reads **Source unavailable**.

- Quantities, prices and fees of trades are written exactly as the ledger holds them, with every digit.
- When an alert rule and a trade plan give the same stop or target price for one holding, it is listed once and counted as one breach, and every plan and rule behind it is named.
- **Stops and targets of plans and alerts** looks only at the prices set in trade plans and alerts, and is left out when there are none; my rule has its own block above. When some holdings there have only a price that is **Stale**, or a US close that is not final yet, the count is marked **Estimated**, and the holdings that could not be checked are listed.
- **Pending proposals** counts every preview that was made against the current version of the ledger and can still be confirmed (manual previews that have already expired are not counted). The ledger page lists at most 30 regular proposals and 10 manual previews, so when there are many, the numbers in the two places differ.
- Briefs go only to the notifications inside the app (the bell). They are not pushed to Feishu (a Chinese workplace chat app); only the daily close report is pushed to Feishu.

**My rule** stands at the top. Once you have chosen a rule for selling under [Against a rule](#against-a-rule), the app looks at your holdings with the closing prices after every trading day (17:30): which stock the rule asks you to sell, when and why, and how far the price is from that line now. If you still hold it, one click says why. After **I have thought it over: not by the rule this time** it stays quiet until, for example, the condition is met anew. Whether you sell is your decision; the app places no order. When the rule asks for nothing and there is nothing else to say, nothing is shown here.

**Results days and company events** is about the A-share, Hong Kong and US companies you hold: announcements that matter (the time, what kind it is, the title and a link to the original), results due within two weeks, and which companies announced nothing or could not be read. The app reads Eastmoney's list of announcements (a Chinese financial website) at 08:15 and 21:40 every day. What matters is judged by the type and the title, which can be wrong; the other titles are one click away. Funds have no company announcements, and the results days of US companies cannot be looked up at present. `TRACKER_FACTS=0` switches it off; `TRACKER_MY_RULE=0` stops my rule from looking by itself in the evening.

**One notification an evening.** The post-market brief (15:45), my rule (17:30) and the companies' news of the evening (21:40) make one: when a later one has something new, it takes the place of the unread one of the same day, which is marked as read. What is new stands first, what the rule asks for in one line; that the post-market brief is ready is said only when there is nothing else. On the first evening of a month on which the rule is looked at, one line says how often you did and did not go by it in the month before. If you have read the earlier one, only what is new is said, and which sales the rule still asks for. The pre-market brief and a run that failed have notifications of their own. A notification contains no amount, no number of shares and no account. For example:

> **Sample Holdings: Profit warning**
> Published at 17:48. Open it for the titles and links.
> Your rule asks for a sale: Sample Bank, Sample Electronics.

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

### Against a rule

**Against a rule** at the top of the trade review answers "what if I had always sold by one rule?" Choose a ready-made rule (such as selling at a loss of 8%) or write your own. Your purchases stay as they were; only the sales are compared. The result is split into what the rule asked you to sell and you still hold, what you sold earlier than the rule, and what you sold later. Every stock opens to show the day, the price and the reason. Stocks without daily bars, or whose bars do not fit the ledger, are left out with the reason.

Press **Make it my rule**, and from the next trading day on it watches your holdings. You can leave out an account or a stock, and change or stop the rule at any time; the earlier record stays. What it finds after each close stands in the [Daily brief](#daily-brief) and on the Today page, and when you record a purchase you first see what the rule would make of it.

After a while **Looking back** tells the rule from the discipline: sales by the rule are compared with holding for another 20 trading days, what you did otherwise with what the rule would have done. With fewer than 10 results, or on fewer than 5 different days, it only says that this is too few and judges nothing. Click a count or a sentence to see which times it means, and once more to get to the row: it has what the evenings told you, the reason you gave, and the way to edit the rule.

Choose another rule, and **Compared with my rule** puts both side by side on your own trades. You knew these trades when you changed the rule, so looking good on them does not count; you can compare the two once more on quotes from the three years before your first trade. After a change the earlier rule goes on being worked out beside the new one, until the next change and for a year at most.

## Notes

Address `/notes`: research notes that record why you invested, what would make the reason invalid, and the next review date. A new entry does not overwrite earlier conclusions. When the review date comes, the note appears on the Today page and in the pre-market brief.

## Backtest

Address `/backtest` (**Research › Backtest**). It takes the past daily prices of one stock, works out how a way of buying and selling would have done, and says what was checked about the result and what was not.
[Several stocks in one account](#several-stocks-in-one-account) can be tested too.
It describes one stretch of the past. It is not a forecast and not investment advice.

![The result of a backtest (synthetic data): five lines to compare, the conclusion, the checks, candles and net value](images/en/backtest-result.png)

There are five places, named at the top of the page:

| Place | Address | What it is for |
|---|---|---|
| **Test** | `/backtest` | choose a stock, a method, a period and the capital, run, read the result. At the top you can change to **Several stocks** (`/backtest/portfolio`) |
| **Write** | `/backtest/write` | put a rule together from conditions, or write Python |
| **Data** | `/backtest/data` | candles, dividends, indicators, and what came out of checking the prices |
| **Search** | `/backtest/search` | try many settings of one method, or several methods side by side |
| **Records** | `/backtest/runs` | earlier backtests; choose 2 to 5 to compare them |

In this chapter: [run one](#run-one) · [read the result](#read-the-result) · [how it comes about](#how-a-result-comes-about) · [with a pocket calculator](#check-one-with-a-pocket-calculator) · [the eight checks](#the-eight-checks) · [the data](#look-at-the-data) · [a strategy from conditions](#write-a-strategy-from-conditions) · [in code](#write-a-strategy-in-code) · [searches](#search-for-settings-and-why-most-finds-are-luck) · [several stocks](#several-stocks-in-one-account) · [records](#records) · [sources](#where-the-data-comes-from) · [what is left out](#what-is-left-out)

### Run one

1. Choose a stock by code or name: mainland stocks and listed funds, Hong Kong, US. **Backtest** on Today, in **Holdings & cost**, on a stock's page and in a trade plan brings you here with the form filled in.
2. Choose a method. Five are ready-made:
   - **Holding (for comparison)**: puts the whole capital in from the first open that can be bought at, and holds to the end. What the first day does not sell is bought on the days after;
   - **Moving average**: buys when the close rises above its N-day average, sells when it falls below (20 days unless you change it);
   - **Rebound after a fall**: buys when RSI(14) is below 30; sells when it is above 70, after 20 trading days, or at a loss of 8%;
   - **Breakout**: buys when the close is above the highest close of the 20 days before, sells when it is below the lowest close of the 10 days before;
   - **Stop and target (a holding)**: buys from the date you give, then sells at a loss of 8%, at a gain of 20%, or after a fall of 10% from the high. 0 switches each of them off.

   There are also three examples in code, and the strategies you wrote yourself.
3. Choose the period (the last 1, 3, 5 or 10 years, or your own dates) and the capital, then press **Run**. Capital left empty is ¥100,000, or, when that does not pay for one lot, a round amount that does; the settings say so. The first run of a stock downloads its prices, which takes about 5 to 20 seconds.
4. Fees, the cost of trading, dividend tax, rights issues, interest on idle cash, the kind of price and the comparison index are under **Setup**. What you leave empty takes its default. **Assumptions and data** on the result lists every setting that was used.

### Read the result

The table at the top has five lines. A line that does not exist, such as an index that could not be read, is left out:

- **This strategy**: the return after commission, taxes, fees and the cost of trading.
- **Always holding**: the same money and the same fees, all of it in the stock from the first open that can be bought at, held to the end.
- **Price with dividends**: what the stock itself did. Dividends are put back in on the same day; capital, whole lots and fees are left out. It is therefore often higher than **Always holding**, whose dividends stay in the account as cash unless you choose otherwise. When the dividends could not be fetched and you chose to go on without them, the line is called **Price without dividends**, and the conclusion says that they are missing.
- **X% invested every day**: X is the average part this strategy had invested. A strategy that is out of the market half the time should rise less and fall less. Only this line shows whether the timing helped. It is a computed line, without fees.
- **The index**: the CSI 300 with dividends; the S&P 500 and the Hang Seng Index without them, and the table says so.

When one lot is dear or little is traded, **Always holding** may not get what its money pays for: less than 90% is invested after 20 trading days, or it buys later than the first day on which anybody could. The line is then called **Always holding (partly)**, the reason stands under the table, and the conclusion, the line in the chart and the years and months are set against **Price with dividends** instead. With more capital the comparison is with always holding again.

**Sharpe** is the usual one: the daily return of the whole account less the risk-free rate of the time, its average over its volatility, for a year. Cash that is not invested counts too, so a method that is often out of the market gets less. The range beside it holds with roughly 95% confidence.

Beside the table (above it in a narrow window) are the conclusion and the eight checks. The program writes the conclusion by fixed rules; no model is asked.
**Ahead in this period** is said only when the strategy made more than always holding and more than the same exposure, did not lose money itself, and with every try counted in there is a confidence of 95% that it is not luck. For your own code the check for future data must have an answer first, and it is never said of code with 6 or more dates in it.
**Test on unseen days** takes the method and the stock to **Search**.
**Generate an AI reading** at the end of **Overview** lets the model you have set up put the figures into a few sentences. It is made only when you press it, and sends the stock code, the name of the strategy and the figures of this run to that model. What it writes is an opinion, not a check. Without a model, fixed sentences are used.

The tabs: **Overview** (months and years, the deepest drawdowns), **Trades** (every trade, and the orders that did not fill; when the run reaches the last stored day and its close asks for a purchase or a sale, one line at the top says so, which is not advice), **Costs** (where the money went, and what higher costs would do), **Luck or not** (against random days, without the best trades, the range of the Sharpe ratio), **Assumptions and data** (every setting, what else is good to know, the dividends and prices that were used, and what the program checked about itself), **Code** and **Log**. **Export** gives tables (trades, fills, dividends and splits, daily net value and the settings, for Excel) or everything as JSON.

What is still held on the last day is valued at that day's close, less the fees and tax of selling it. It counts in the return and not in the win rate.

### How a result comes about

**Prices.** What is stored are the prices as they were traded, and every dividend, bonus share, split and rights issue. Orders fill at the traded prices; dividends and shares are booked in the account. For an indicator such as an average, past prices are restated to the day on which the method decides. So an ex-dividend day is not taken for a fall, and no dividend is used before it was paid.

**The order of a day.**

1. After the close of the day before, the method sees prices up to that close and decides. Its order can fill at today's open at the earliest.
2. If today is an ex-date, the dividend and the new shares are booked for the shares held at yesterday's close. A fraction of a share is paid in cash. Stops and limits that are still waiting come down in the same proportion.
3. The open: first sales, then purchases. A stop that the open is already below sells at the open.
4. During the day: a stop sells when the low reaches it, a target when the high reaches it. When both are reached on one day the stop counts, because daily prices do not show which came first.
   A stop of a mainland stock that is reached on the day of the purchase cannot sell that day (T+1). From the next trading day on it waits until the price reaches it again, or the open is already below it; it does not sell at the next open by itself.
5. The close: the net value of the day is worked out at the closing price. A dividend counts in it from the ex-date on, and can be spent from the trading day after it was paid. In Hong Kong and the US that is often weeks after the ex-date.

**The price of a fill and the cost of trading.** Orders fill at the open. To really buy at that price you usually pay a little more. That little is estimated from the size of the order and booked on its own:

- **Spread**: half of the one price step that lies between the buying and the selling price, and at least 0.01% of the amount;
- **Impact**: how far the order itself pushes the price. It is the usual daily move of the stock × the square root of (the amount ÷ the usual turnover of a day). "Usual" are the 20 trading days before the fill; the day itself is not used.

An example: a stock that moves 2% on a usual day and trades 1 billion yuan. For an order of 100,000 yuan the impact is 2% × 0.01 = 0.02%, or 20 yuan. The smaller the stock and the larger the order, the more is paid. When the usual figures are not known, the impact is 0.10%.
The estimate is on the high side; for a single order above 3 million yuan it may be too low instead. A target and a limit order fill at the price you wrote and pay neither, or at the open when that is better.

Under **Setup** you can choose **A fixed rate**, which is how it was done before: the fill is the open plus or minus slippage, 0.05% each way unless you change it, rounded against you to the smallest price step. Results saved earlier keep their fixed rate and do not change. You can also leave these costs out, or take half or twice the estimate.
A fill never lies outside the day's high and low or the price limits.

**Quantity.** Purchases are in whole lots: 100 shares in Shanghai and Shenzhen; at least 200 on the STAR Market and then any number; in Hong Kong the lot the exchange publishes for the stock; 1 share in the US. The number of shares is worked out at the close on which the method decided: fewer are bought when the open is dearer and the money does not reach, none are added when it is cheaper. An order takes at most 10% of the day's volume, and at most 3% when it fills exactly at a price limit. **Always holding**, and a purchase with a buy date and no stop or target, goes on buying on the days after until it has the shares that the first day's price would have paid for. Other purchases are not completed later.

**What does not fill.** Nothing trades on a halted day. A stock locked at its upper limit all day cannot be bought, one locked at its lower limit cannot be sold. A purchase that does not fill that day is dropped, unless you gave it a date from which to buy; a sale keeps waiting for up to 20 days on which the stock trades, also one with a limit price; once all shares are sold, the other sales that still wait are cancelled (they go on waiting when shares are bought again at that same open). Of several limits the one the price passes first fills first: sales from the lowest up, purchases from the highest down. Mainland stocks and most funds bought today can be sold from the next trading day on (T+1). Bond, money-market, gold, cross-border and commodity futures funds can be sold the same day.

**Fees and taxes** are those of the day of the fill. Each part is rounded to the cent on its own; Hong Kong stamp duty is rounded up to the next dollar and the SEC fee up to the next cent. The table is `dashboard/backtesting/broker/fee_schedules.json`.

| Market | Commission (you can change it) | On sales | On purchases and sales |
|---|---|---|---|
| Mainland stocks | 0.025%, at least ¥5 | stamp duty 0.05% (0.1% before 2023-08-28) | transfer fee 0.001% (0.002% before 2022-04-29) |
| Mainland funds | 0.025%, at least ¥5 | none | none |
| Hong Kong | 0.025%, at least HK$5 | none | stamp duty 0.1% (0.13% from August 2021 to 2023-11-16; none on funds), trading fee 0.00565%, two levies of about 0.0029% |
| US | 0 | SEC fee, at the rate of the day | none |

**Dividend tax.** For mainland stocks it is taken when you sell, by how long each share was held: 20% up to one month, 10% up to one year, nothing after that; from dividends between 2013 and 2015-09-07, 5% is taken also after more than a year. From dividends before 2013, 10% was kept back when they were paid (20% before June 2005), however long the share was held. Dividends of funds are not taxed. For Hong Kong and the US it depends on the person, so nothing is taken unless you enter a rate under **Setup**.

**Rights issues** are taken up as far as the cash reaches, unless you choose otherwise. The new shares can be sold from the ex-date on; in reality they are listed some days later (11 days for China Merchants Securities in 2020). **Idle cash** earns nothing unless you choose the market rate or a fixed one.

### Check one with a pocket calculator

China Merchants Bank (600036), **Stop and target (a holding)**, buy date 2025-06-03, **A fixed rate** as the cost of trading (easy to do by hand), everything else as proposed, capital ¥100,000, from 2025-06-03 to 2025-09-30.
Open `/backtest?ticker=600036&preset=stop_target&entry=2025-06-03&start=2025-06-03&end=2025-09-30&capital=100000&cost_model=fixed` and press **Run**.

| Step | How | Result |
|---|---|---:|
| Price paid | open of 2025-06-03: 43.50 × 1.0005 = 43.522, rounded up to the cent | 43.53 |
| Shares | 100,000 ÷ 43.53 = 2,297, in whole lots | 2,200 |
| Amount paid | 2,200 × 43.53 | 95,766.00 |
| Fees of the purchase | commission 95,766 × 0.025% = 23.94, transfer fee × 0.001% = 0.96 | 24.90 |
| Cash left | 100,000 − 95,766.00 − 24.90 | 4,209.10 |
| Dividend | ex-date 2025-07-11, ¥2 a share × 2,200 | 4,400.00 |
| Proportion of the ex-date | (close of the day before, 48.24, − 2) ÷ 48.24 | 0.95854 |
| Line 10% below the high | highest price since the purchase, 48.55 on 2025-07-10, × 0.95854 × 0.9 = 41.883, rounded down to the cent | 41.88 |
| Price of the sale | the low of 2025-09-01 is 41.88 and reaches the line. With slippage it would be 41.85, but nobody sold below 41.88 that day | 41.88 |
| Amount of the sale | 2,200 × 41.88 | 92,136.00 |
| Fees of the sale | commission 23.03, stamp duty × 0.05% = 46.07, transfer fee 0.92 | 70.02 |
| Dividend tax | held for almost three months: 4,400 × 10% | 440.00 |
| **Money at the end** | 4,209.10 + 4,400.00 + 92,136.00 − 70.02 − 440.00 | **100,235.08** |

The price fell from 43.53 to 41.88, and the trade still made ¥235.08: the dividend after tax, ¥3,960, is more than the ¥3,630 lost on the price plus the fees. Holding over the same days gives −3.00%.

### The eight checks

Each check ends in one of these: No problem found, Doubtful, Do not use, No answer, Not checked. **No problem found means only that somebody looked and found nothing. It does not mean that the strategy is good.**
When **Books** does not add up, the backtest fails and shows no figures.

| Check | What was done | What it does not show |
|---|---|---|
| **Data** | whether trading days are missing, whether moves go beyond the price limits, whether dividends and splits have two sources, and the closes against a second source; with less than three quarters of the days compared there is no tick but **Checked in part only** | two sources can be wrong together; open, high, low and volume have one source only; an imported file can be checked only in part |
| **Books** | a second program works out the cash, shares, dividends, taxes, fees and net value of every day from the prices again and compares each day | both programs use the same fee table and the same prices; an error there is made twice |
| **Fills** | every fill lies between the day's high and low and obeys price limits, halts, T+1, lots, price steps and the volume cap; no fill that was due is missing. For rules made of conditions, every decision to buy or sell is worked out again too | whether you would really have got that price |
| **Future data** | only for your own code: on up to 12 dates the later prices are exchanged for a large rise, for a large fall, and then removed, and the strategy runs again each time; code that works out whole columns is asked with every day as the last one; a run on forward-adjusted prices is made once more with all prices multiplied by a number. The earlier orders must be the same every time | dates and prices that were read off a chart and written into the code; that you already knew what rose when you wrote it |
| **Repeat** | only for your own code: the same prices once more must give the same orders | what another period would look like |
| **Trades** | fewer than 10 completed trades say nothing, 10 to 29 are rough; gives the range in which the true win rate roughly lies | enough trades are not proof: they are not independent of each other |
| **Out of sample** | only when opened from **Search**: how the method did in the part that was not used to choose it | what the future brings. A part that is used again and again is no longer unseen |
| **Tries** | how often this stock and period were tried: other settings and other dates each count, and so do the same settings on other stocks; a warning from 4 on. Deleting records does not lower it | what you tried elsewhere, or in your head |

Ready-made methods and rules made of conditions cannot name a later day, so **Future data** and **Repeat** are not run for them and say Not checked.
These two need many more runs, which are made after the figures have appeared. When the program was closed before they were done, the record has the button **Finish the checks**.

**Luck or not** has a few more figures:

- **The range of the Sharpe ratio.** One stretch of history is one sample. The bar shows where the true value lies with about 95% confidence. When it crosses 0, skill and luck cannot be told apart.
- **Random days.** The same number of trades, each held as long, bought on random days, 1,000 times over. If the strategy is no better than most of them, its days were no help. It needs 10 trades.
- **Without the best trades.** What is left without the best 1 or 3, as if the account had held no shares during them.
- **Confidence it beats the same exposure.** With many tries the best one looks good even if none works. This is what is left when that is taken off; it has to reach 95%.

### Look at the data

The list shows the stocks that are stored: the last year as a line, the close and its change, up to which day, whether days are missing, whether something is doubtful. Choose one for its candles. **Update** downloads up to the last closed trading day and fills the days in between that were never downloaded; **Import CSV** takes a file of your own; **Compare** draws several stocks in one chart.
A stock whose dividends were never asked for says so, and its returns are without them; **Ask now** fetches them.

- **Day / Week / Month**, **Forward-adjusted / Real prices**, **Log** (the same rise has the same height), **Measure** (drag over a stretch to see how much it moved), **Indicators**.
- Keys: ← → one step, with Shift ten, + − zoom, M starts measuring, Esc ends it.

The marks in the chart:

| Mark | Meaning |
|---|---|
| a diamond at the lower edge | a dividend, bonus shares, a split, a rights issue or a lowered reference price, with the amount beside it |
| an amber dot at the lower edge | a day the checks have doubts about |
| a triangle (results only) | pointing up: a purchase; pointing down: a sale |
| a hollow triangle | an order that did not fill |
| a short upright line (results only) | a purchase or sale too: where they are crowded some have no triangle until you zoom in |
| a shaded stretch | days on which shares were held |

Below the chart: **Overview** (what holding it gave and from which day on, year by year, what was checked), **Dividends and splits**, **Two sources** (on which days which figure differs) and **Figures of every day**.
A stock with a jump that looks like a missing split cannot be tested. When you have looked it up and the move was real, press **This move is real**; you can take that back. Until then every return and drawdown over that day is a —, with the reason beside it.
When a company spins off a business, **Dividends and splits** names the new company and what it was worth per share. It is booked as cash received and is not part of the dividends per year.
Forward-adjusted prices here are scaled by the reference price of each ex-date, so a percentage is what a holder really got who bought shares with every dividend. Most quote programs subtract the dividends instead; see [Where the data comes from](#where-the-data-comes-from).

**Import CSV**: one file, one stock. The first line names the columns: `date,open,high,low,close,volume`; Chinese names work too, in UTF-8 or GBK. You see the newest days as they were read before anything is stored. Volume is in shares. It is read as lots of 100 when the column is named `成交量(手)`, when you choose **Lots**, or when the turnover in the file proves it; the preview says so.

With prices **As traded (not adjusted)**, dividends are downloaded separately and the stock can be tested at real prices. Prices that are already adjusted can only be tested with the same adjustment, and there is no second source to check them with.

**A download never overwrites what you imported.** An update fetches only the days that are missing and compares the rest. When the two do not agree the program does not decide: the page of the stock says where they differ, and you press **Use the imported ones** or **Use the download**. Until then the stock cannot be tested. **Use the download** deletes the imported prices; import the file again to go back.

**Download everything again** (under **More actions** of a stock) is for prices that the source has corrected. An ordinary update takes only new days and does not see it.
When a new version of the program reads dividends and splits in another way, the stored ones are read again at the next run or update; without a network they are used as they are, and the page says so.

**Prices of an earlier version.** 4.2.0 and earlier stored prices of another kind, which are not used any more. A line above the list says how many stocks that concerns: **Download again** replaces them, **Delete the old prices** frees the space.

### Write a strategy from conditions

Under **Write**, start from a template or press **New**. A rule has these parts and needs no switch:

- **Buy**: when the conditions are met; on the first day; or on a given date.
- **Sell**: when a condition is met; of several, one is enough.
- a **stop** at a loss, a **target** at a gain, a sale after a **fall from the peak**, a sale after so many trading days.
- **Size**: the percentage of the whole account used each time, and how many days to wait after a sale.

A condition is "left side, comparison, right side". The left side is a figure; the comparison is one of crosses above, crosses below, is above, is below, is at least, is at most; the right side is another figure or a fixed number.
**Add condition** means that all must hold. **Add group** can ask for any one of several, up to three levels deep. Both sides can use the value of some days ago, or a multiple of it.

A rule can also be kept as a file `<name>.rule.json`, sent to the API, or turned into code and continued there. The whole format:

```json
{
  "version": 2,
  "name": "Above the average on high volume",
  "entry": {"all": [
    {"rule": "compare", "left": {"indicator": "close"}, "op": "cross_above", "right": {"indicator": "sma", "period": 20}},
    {"rule": "compare", "left": {"indicator": "volume"}, "op": ">", "right": {"indicator": "volume_sma", "period": 20, "times": 1.5}}
  ]},
  "exits": [
    {"rule": "compare", "left": {"indicator": "close"}, "op": "<", "right": {"indicator": "sma", "period": 20}}
  ],
  "position_pct": 100,
  "stop_pct": 8,
  "target_pct": 20,
  "trailing_pct": 10,
  "max_hold_days": 60,
  "cooldown_days": 5
}
```

| Key | What to write |
|---|---|
| `entry` | a condition; or `{"rule": "always"}`: buy on the first day, once. Or leave it out and give `entry_date` |
| `entry_date` | `"2024-03-01"`: buy on the first day from then on that can be traded |
| `exits` | a list of conditions, which may be empty |
| `position_pct` | 0 to 100; 100 when left out |
| `stop_pct` `target_pct` `trailing_pct` | percent, 8 is 8%. Counted from the price paid, triggered during the day. Leaving it out, or 0, means off |
| `max_hold_days` | the day of the purchase is day 0; halted days do not count |
| `cooldown_days` | the day the position was closed is day 0 |
| a condition | `{"rule": "compare", "left": …, "op": …, "right": …}`, or `{"all": […]}`, `{"any": […]}` |
| `op` | `>` `<` `>=` `<=` `cross_above` `cross_below` |
| `left` `right` | `{"indicator": …}` with `"period"`, or `"args"` when it takes several numbers; also `"offset": 3` (3 days ago) and `"times": 1.5`. `right` can be a plain number |
| `args` | MACD: `{"fast": 12, "slow": 26, "signal": 9}`; Bollinger: `{"period": 20, "width": 2}`; KDJ: `{"n": 9, "k": 3, "d": 3}` |

The names of the indicators are in the [table below](#indicators).

### Write a strategy in code

Code is switched off at first. Set `TRACKER_ALLOW_CUSTOM_STRATEGIES=1` before you start the app, and it can run. It runs on this computer with your rights, so run only code you trust.
Each run has a process of its own, with at most 60 seconds and 2 GB of memory (less on a small machine); beyond that it is stopped, and you are told at which line and on which day. This guards against accidents. It is not a security boundary; see [Security](SECURITY.md).

Both forms begin with the same line. Use either.

**Form 1: a function.** It gives, for every day at once, how much you want to hold at the close. The position is changed to that at the next open.

```python
from backtesting.write import *

def position(bars, days=Param(20, 2, 250, "Average days")):
    return bars.close > sma(bars.close, days)
```

True or 1 is everything, 0.5 is half, False or 0 is nothing. A day without a value (an average that has not enough days yet) counts as nothing. Going from 1 to 0.5 sells half in whole lots; when less than one lot is missing to the part you want, there is no order.

**Form 2: a class.** It decides once after every close. It can buy and sell in parts, set stops and look at what it holds.

```python
from backtesting.write import *

class AverageWithStop(Strategy):
    days = Param(20, 2, 250, "Average days")

    def init(self):                       # once at the start: the indicators
        self.ma = self.I.sma(self.days)

    def next(self):                       # after every close: buy or sell
        if self.data.close > self.ma:
            self.buy(stop_pct=8)          # at the next open, with a stop 8% below
        elif self.data.close < self.ma:
            self.close()                  # sell everything at the next open
```

**Save and try** checks the text first, then runs it on the stock and period chosen above. When something is wrong, **Problems** names the line, what is wrong and what to write instead; looking at later days is found too.
A text that is not right yet does not replace the saved file; it is kept as a draft. Every saved version can be brought back. A strategy opened again stands beside its newest stored result; opening it runs nothing. **Help** on the right holds the tables below, each entry with an example; a click puts it into the code.
Strategies written for JoinQuant (聚宽), RiceQuant (米筐) or backtrader and formulas of 通达信 or TradingView do not run here as they are. Paste one, and **Problems** says for the words it knows what to write here instead. It does not rewrite the text for you.

#### Parameters

`Param(default, min, max, "name", step=…, choices=[…])`. The number then appears at the top of the page and can be searched. A default written as `"2024-03-01"` is a date. `参数(20, 最小=5, 最大=120, 说明="…")` is the same in Chinese.

#### Indicators

| Name in a rule | In a function | In a class (in `init`) | What it is |
|---|---|---|---|
| `close` `open` `high` `low` | `bars.close` … | `self.data.close` … | prices |
| `volume` `amount` | `bars.volume` `bars.amount` | `self.data.volume` `self.data.amount` | shares traded, money traded |
| `sma` `ema` | `sma(bars.close, 20)` | `self.I.sma(20)` | simple and exponential average, today included |
| `highest` `lowest` | `highest(bars.high, 20)` | `self.I.highest(20)` | highest high, lowest low of the 20 days before today, **today not included** |
| `highest_close` `lowest_close` | `highest(bars.close, 20)` | `self.I.highest_close(20)` | the same of the closes |
| `rsi` | `rsi(bars.close, 14)` | `self.I.rsi(14)` | 0 to 100, after Wilder |
| `macd_dif` `macd_dea` `macd_hist` | `dif, dea, hist = macd(bars.close, 12, 26, 9)` | `self.I.macd(12, 26, 9)` | the histogram is DIF − DEA, not doubled |
| `boll_upper` `boll_mid` `boll_lower` | `upper, middle, lower = boll(bars.close, 20, 2)` | `self.I.boll(20, 2)` | Bollinger bands |
| `kdj_k` `kdj_d` | `k, d = kdj(bars, 9, 3, 3)` | `self.I.kdj(9, 3, 3)` | KDJ |
| `atr` | `atr(bars, 14)` | `self.I.atr(14)` | average range of a day, in money |
| `volume_sma` | `sma(bars.volume, 20)` | `self.I.volume_sma(20)` | average volume |
| `change_pct` | `change_pct(bars.close, 1)` | `self.I.change_pct(1)` | change against some days ago in percent, 5 is 5% |
| `volatility` | `volatility(bars.close, 20)` | `self.I.volatility(20)` | yearly volatility in percent |

In a function, `sma`, `ema` and the others work on any column. The formulas are at the top of `dashboard/backtesting/strategies/indicators.py`.
The deviation of the Bollinger bands is divided by the number of days N, as their author and most programs do; `volatility` divides by N − 1.

#### In a function

| Write | Meaning |
|---|---|
| `bars.close` `bars.open` `bars.high` `bars.low` | whole columns of prices, adjusted for dividends and splits, so they can be compared across an ex-date |
| `bars.real_close` `bars.real_open` `bars.real_high` `bars.real_low` | the prices of that day as traded. For a fixed price, as in `bars.real_close > 1000` |
| `bars.volume` `bars.amount` `bars.dates` | shares, money, dates (`bars.dates.month == 12`) |
| `bars.last_of_month` `bars.last_of_week` `bars.first_of_month` | whether the day is the last trading day of its month or week, or the first of its month |
| `.shift(1)` | the value of the day before. Never negative |
| `.rolling(20).mean()` | the average of the last 20 days; also `max` `min` `sum` `std` |
| `.diff(1)` `.pct_change(1)` | how much more than a day ago; the change as a part (0.05 is 5%) |
| `cross_above(a, b)` `cross_below(a, b)` | crosses above, crosses below; true on that day only |
| `hold(enter, leave)` | buys on the first condition and holds until the second |
| `A & B`, `A \| B` | both; either. Put each condition in brackets |
| `0.5 * (condition)` | half the money. Several of these can be added up |

#### In a class

| Write | Meaning |
|---|---|
| `self.data.close` `.open` `.high` `.low` `.volume` `.amount` | today's figure; `self.data.close(1)` is yesterday's. Never negative |
| `self.data.prev_close` `.pct_change` `.change` `.turnover` `.vwap` | close of the day before (on an ex-date the reference price), change in %, change in money, turnover rate, average price |
| `self.data.history(60)` | a table of the last 60 days, today in the last row |
| `self.data.date` `self.today` | today's date, as `"2024-03-07"` |
| `self.data.last_of_month` `.last_of_week` `.first_of_month` | whether today is the last trading day of its month or week, or the first of its month |

| `self.buy()` | buys at the next open with all the money. Does not buy again while something is held |
| `self.buy(weight=0.5)` | with half of the account. Or `quantity=200` (shares), or `amount=20000` (money) |
| `stop_pct=8` `target_pct=20` `trailing_pct=10` | inside `buy`: stop, target, fall from the high; triggered during the day |
| `limit=…` `not_before="2024-03-01"` `add=True` | inside `buy`: a limit price (a purchase has it for the next day only), wait until a date, buy although something is held |
| `self.close()` | sells everything and withdraws the sales that wait for a limit |
| `self.sell(0.5)` | sells half, rounded down to whole lots. Also `part=` `quantity=` `limit=` `reason="max_hold"`. A sale with a limit waits for up to 20 traded days too |
| `self.set_stop(price)` `self.set_target(price)` | moves the stop or the target to a price |
| `if self.position:` | whether something is held. `self.position` has `quantity` (shares), `days` (days held, without halted ones; the days in the table under **Trades** are those of the exchange, halts included), `avg_cost`, `profit_pct` (gain in %), `weight` (part of the account), `value` and `close()` (sell everything) |
| `self.cash` `self.equity` | cash that can be spent, the whole account |
| `self.bought` `self.bars_since_exit` | whether it ever bought; trading days since the last position was closed |
| `self.p.days` | the value of a parameter, the same as `self.days` |
| `cross_above(a, b)` `cross_below(a, b)` | crosses above, crosses below today |
| `self.log("…", x)` `self.plot("name", x)` | a line in the log; a line in the chart |
| `on_trade(self, trade)` `on_corporate_action(self, event, factor)` | optional: called after a fill, and on an ex-date |

When a strategy keeps a price in a variable of its own for later (as in `self.entry = self.data.close`), that number is out of date after an ex-date. There are two ways out. Write `on_corporate_action` and multiply the price you kept by `factor`. Or do nothing: the program then runs on forward-adjusted prices and says so in the settings. The prices and shares of such a run are not the ones of that time.

You can import `numpy`, `pandas`, `math`, `statistics`, `datetime`, `collections`, `itertools`, `functools`, `random`, `re`, `decimal` and similar modules for working things out, but reading or writing files and going online are refused while the strategy runs, and the run stops at that line.
Strategies written for 4.2.0 (`on_init` / `on_bar` / `parameters`) still run.

### Search for settings, and why most finds are luck

**Settings**: choose a method and 1 to 6 stocks, and give a parameter several values; at most 60 settings and 240 backtests at a time.
The history of each stock is cut in two. The first part (70% unless you change it) is used to choose, the second only to check. Both begin with all the money and no shares.
When every parameter has one value, the same setting is run on up to 30 stocks; nothing is chosen then, and nothing is cut.

Among many tries, one always looks good. Try 20 settings that are worth nothing, each with a 5% chance to pass by luck: the chance that at least one passes is 1 − 0.95²⁰ ≈ 64%. So a find has to pass two tests:

1. In the part that was not used to choose, it made money, and more than **the same average amount invested every day**. In a stock that rose, anybody who held it made money.
2. With all tries counted in, the confidence that it is not luck reaches 95%. Earlier tries on roughly the same period (more than a fifth of the shorter one shared) and the other stocks of the same search count too.

One to try: the CSI 300 ETF (510300) over the last 10 years, choosing among averages of 5, 10, 20, 40 and 60 days. Training picks 40 days. Out of sample it made 24.1%, and the same average amount invested every day only 13.8%, which looks good.
With the number of tries and the ups and downs of each day counted in, the confidence that it is not luck is 11%, so the conclusion is "no evidence" (figures of 2026-12-25).

Most searches end like this. That is not a fault of the program; it is usual for simple methods on daily prices. And passing both tests still speaks only about this stretch of the past.

The result also shows every setting in both parts (a good one should have good neighbours; a single peak is mostly luck), and what came out **had one picked again every half year**, chosen on two years and used for the next half year. Where the setting changes, everything is sold at the close and the next one begins with cash; all costs are taken off.
Click a setting to open its full backtest. The last 50 searches are kept and can be opened after a restart; when prices have changed since, the page says so.

**Methods**: several methods with their usual numbers on 1 to 6 stocks, with the same days and capital, beside always holding. They are not kept in the records.

### Several stocks in one account

Address `/backtest/portfolio`, or **Several stocks** at the top of **Test**. It takes 2 to 50 stocks, and mainland, Hong Kong and US stocks can be mixed. On the first visit the list is filled with your holdings, so one press of **Start the backtest** runs it.

**How the money is shared out**

- **The same for each**;
- **Fixed shares**: you set how much each one gets; what is left over stays cash;
- **The strongest few**: at every rebalance only the few that rose most lately, the same for each. A stock that fell over the last 60 sessions is left out, and its place stays cash;
- **Each one above its average**: a stock is held while its close is above its own 200-day average, each with at most 1/number of stocks.
- **Factor ranking** scores stocks by return, volatility and drawdown, then assigns target weights by rank.
- **Portfolio in Python** takes a function that returns a target weight for each stock.

#### Factor ranking

Press **Use my holdings**, check the account and tickers, and choose **Factor ranking**. If the list exceeds 50 stocks, the page loads the largest 50 by market value. Start with **Return only**. Try **Balance momentum and risk** on the same stocks, period, costs and schedule. Compare maximum drawdown, turnover and return after costs. To isolate one factor, vary just its coefficient.

Score = total return × momentum coefficient − annualised volatility × volatility coefficient − drawdown magnitude × drawdown coefficient. Each coefficient is between 0 and 100, with at least one positive. Look back 2 to 750 sessions of each stock's own market, accounting for dividends and splits. Volatility is the sample standard deviation of daily returns multiplied by √252. You can require a positive return and a close above a moving average. Set the average length to zero to disable that filter.

Per stock, take the smaller of the individual cap and total exposure divided by the requested number of stocks. For example, with three places, 90% exposure and a 25% cap, two qualifying stocks get 25% each and 50% stays in cash. These are targets at a rebalance. Fills and later price moves can leave actual weights above or below them.

#### Portfolio in Python

For trusted code only, set `TRACKER_ALLOW_CUSTOM_STRATEGIES=1` and restart the backend. It is off by default and unavailable in the demo. The portfolio function is `weights`. For the single-stock `position` function, see [Write a strategy in code](#write-a-strategy-in-code).

```python
def weights(closes, top=2, lookback=60):
    if len(closes) <= lookback:
        return None
    gain = closes.iloc[-1] / closes.iloc[-1 - lookback] - 1
    winners = gain[gain > 0].nlargest(top)
    return {ticker: 1 / top for ticker in winners.index}
```

This example picks at most two stocks with a positive return and gives each half the capital. Try `top=3, lookback=60` in **Parameter overrides**. You can override up to 32 numeric parameters. Set the warm-up period to between 2 and 750 days and allow enough history to compute the return.

- `closes` is a table of total return prices through the close of the decision day, with one exchange-qualified ticker per column. Dates are the union of the markets' sessions. A closed market carries its previous price. Dates before listing have no price. When markets differ, the 60 rows in this example can include a stock's days off.
- Optional inputs are `held`, the previous target weights (fills may differ), and `turnover`, traded amounts in each stock's currency.
- Return a dictionary, a Series or a DataFrame whose last row gives the weights. Use only tickers in the list and finite nonnegative weights totalling at most 1. Omitted stocks have a target of zero. Any balance stays in cash. An empty dictionary targets all cash. `None` skips this rebalance.
- The browser keeps the draft and the result includes the code and parameters. Inspect the checks, rebalance decisions and unfilled trades, including the day of each decision and fill. The engine recalculates targets on up to five dates in reverse order. If the results differ, check for state left behind by an earlier call.

#### Rebalancing and results

Choose the last session of each week, month or quarter, or rebalance only at the start. Factor ranking and Python also allow every trading day. A drift threshold applies only to equal and fixed weights. The method sets targets after the close. Trades happen at the next open, with sales before purchases. A change of less than a tenth of the target is left alone, to save the fees.

Capital left empty becomes a round amount of 100,000 or more that pays for two lots of every stock and with which **Bought and left alone** can spend nearly all of its money too. When you type one, the page says before the run which stocks it does not buy a lot of at their dearest, with a button to take them off the list and one for the automatic capital.

**There is one account.** With more than one currency it is kept in yuan; every exchange is made at the reference rate of the day less 0.2%, which you can change. Commission and dividend tax are set for each market. A purchase without enough money waits for that day's sales; a stock that cannot be sold because of a halt or its lower limit is tried again every day; so is a sale that brings less than its fees while there is no cash to pay the rest.

**Reading the result.** Besides the figures that one stock has:

- **Bought and left alone**: the same list and shares, bought at the start and never touched. Only when the method does better did the rebalancing help;
- **The same exposure every day**: as much in stocks as the method had on average, spread over the whole list. A method that chooses among the stocks has to beat this too;
- **What to hold now**: takes your holdings of today and works out what to buy and sell if the method rebalanced now. What has to be traded stands first; of a stock whose trading is halted it only says so. A method that buys once never tells you to trade, only what it would hold if it began today. When the run could buy a stock of which your money does not pay a lot, it says so and offers a test with your amount. Your shares are used for this one answer, are not stored, and no order is placed (with one exception: **Fixed shares** filled in from your holdings are kept with the backtest as percentages, without the number of shares);
- **Each rebalance** and **Not filled**: what was decided, on which day it was done, what could not be bought and why;
- the sentences under the conclusion: the stocks were picked today, and that advantage is not the method's; whether the profit came from one or two stocks; how often a random choice on the same days did better.

A second program works out the whole account and every trade again; where the two differ, the conclusion is **Do not use**. Tries are counted by list and period: the more you try, the harder it gets to be called **Ahead in this period**.
Luck still gets through: of 100 useless methods, each tried 12 times on one list, about 3 are still called ahead, and 5 to 8 in a market that rose strongly.

The last 50 runs are kept, also after a restart. With the prices of 50 stocks stored, a test over 6 years takes about 8 to 10 seconds.

### Records

Runs of the ready-made methods, the examples and your saved strategies are kept in **Records**. Code and rules that you have not saved are kept only when you ask for it. Of the same method, numbers, stock, period and settings only the newest run is kept, unless the older one has a star or a note; the address of a replaced run leads to the newer one.
 You can search, star, annotate and delete them, and **Compare** 2 to 5: their net values in one chart, and what differs in settings and strategy.
A run on other prices than **Real prices** says so in its row, and one whose stored prices have changed since says **Prices changed**. **Doubtful** speaks of the prices, the books, the fills or future data; a method that was only tried often on the stock says **Many tries**.
When a run could not be kept, because the disk is full for example, the result says why; press **Save again**, or it is gone when the program restarts.
A record holds all settings, a fingerprint of the prices, and the versions of the program and the fee table. The same prices, settings and code give the same result again. **Run again** works a record out once more with its settings and says which figures changed.

**Records of the old method.** 4.2.0 and earlier used forward-adjusted prices from which the data vendor had subtracted the dividends, so returns of stocks that paid dividends were wrong (see the [changelog](../CHANGELOG.md)). These records are still there, marked **Old method, returns unreliable**. **Run again with the present program** works them out anew. Records of v3.2.1 and earlier hold no settings: they can be read and exported, not run again.
Prices stored by earlier versions are kept under another name and not used any more. They can be deleted under **Data**.

### Where the data comes from

| | Daily prices | Dividends, bonus shares, splits | Checked against |
|---|---|---|---|
| Mainland stocks | Tencent, else Eastmoney | Tencent, Sina, Eastmoney | Sina |
| Mainland funds | Tencent, else Eastmoney | Sina, Eastmoney | Sina |
| Hong Kong | Tencent, else Eastmoney | Sina, Eastmoney, Tencent | none |
| US | Sina; the years before a move to another exchange from Tencent | Eastmoney, Tencent; splits from Sina; spin-offs from the table of company notices | Tencent (from 2018) |
| Indices | CSI 300 with dividends: China Securities Index, or without them, and then it says so; S&P 500: Tencent, else Sina; Hang Seng: Tencent; both without dividends | | |

Backtests ask nothing of Yahoo: its terms do not allow programs. Only Yahoo has the S&P 500 with dividends, so the one without them is used, and the line of the index lacks them.

**Exchange rates** come from the reference rates that the European Central Bank publishes on working days: yuan for a euro, divided by dollars (Hong Kong dollars) for a euro. The program brings those since 2005 and asks for newer ones when they are needed, once a day at most. They are reference rates, not the ones your bank gives you.

**US spin-offs** are in no price source, so they come from a table put together by hand from the companies' own notices (Form 8937, press releases, SEC filings): `dashboard/backtesting/data/us_spin_offs.json`, 171 companies, as of 2026-12-26. The new shares count as cash at the price in the notice, or, when the notice states none, at the price of their first day of trading; the data check says which. This is as if you had sold them on that day: what they did later does not count. The change of the day itself is worked out from the prices of both companies at the same time, not by taking the value off the close of the day before. **The table is not complete.** A spin-off that is not in it looks like a fall in the price, and the return comes out too low; the data check names the days that open more than 10 % lower, except those on which the whole market fell.

A few stocks have old prices that the source has converted (DuPont before 2019-06-03, for example), so they are not the ones traded then. When a split does not show in the price, the data check calls the data wrong and says from which day on it can be used.

The lot size of a Hong Kong stock comes from Tencent's quote. It is asked for with the first prices of the stock and again after 30 days. A stock whose lot is not known is taken with lots of 100, and the result says so.

**When dividends do not agree.** A dividend that only one source has is booked only when the price really fell by about that much on its ex-date. Of different amounts the middle one is taken (in Hong Kong the one most sources have, or Sina's when no two agree), and the result says that they did not agree.

On some ex-dates there is only the exchange's reference price, without a dividend or new shares. Most of them are reorganisations: most of the new shares went to the creditors, and sometimes a part to ordinary holders. So there is a table made from the companies' notices (`dashboard/backtesting/data/reorganisations.json`, 104 cases, looked for until 2026-12-26), and a holder is booked what it says, which can be nothing.
For a case that is not in the table: when the price was lowered by no more than 10%, the holder is taken to have received nothing and the page says that this was not checked; when it was lowered by more, the check **Data** says **Do not use**, and from which day on the stock can be tested.


Prices that a vendor has already adjusted are not used. The forward-adjusted prices of Tencent and Eastmoney **subtract** later dividends from old prices, which makes every percentage wrong: the more dividends and the longer the time, the more. Here only the traded prices and the dividends are taken, and the proportions are worked out by the program.

These sources publish no description and can change at any time. When dividends cannot be fetched and none are stored, the run stops and says so. It does not go on as if there were none.

### What is left out

- Daily prices only. They do not show whether the high or the low came first; when it matters, the worse case for you is taken. There are no minute prices and no order book.
- The list is one you picked today. To test only stocks that exist and are famous today is optimistic in itself: nobody tries the ones that were delisted. Stocks cannot be picked from a whole market by conditions.
- [Factor ranking](#factor-ranking) counts each stock's own sessions. A [portfolio in Python](#portfolio-in-python) receives the union of trading days across the markets.
- No short selling, margin, options or trading after hours.
- Spread and impact are estimated from daily prices, without an order book. When your order is very large, or the day very quiet, reality is worse.
- Several stocks: no quota for exchanging money, which moves between markets on the same day; rights issues are not taken up; idle cash earns nothing.
- Mainland: the exchange handling fee and the regulator's fee are taken as part of the commission. There is no list of when a stock was ST; so before 2026-07-06 a day of a main-board stock with a single price at exactly the 5% limit is taken for an ST stock locked at its limit: nothing fills, and the result says so. All other days have the 10% limit. There are no special rules for the first day of a delisting period or of a resumed listing.
- Hong Kong: no settlement fee, platform fee or odd-lot market. US: no FINRA fee.
- New shares of a rights issue can be sold from the ex-date on, although they are listed some days later.
- The tax on the face value of bonus shares is left out. Reinvesting dividends is off unless you choose it.
- The Beijing exchange, B shares, LOFs and closed-end funds are not supported.
- Demo mode can test only the codes in the demo holdings, on prices made by the program, and does not keep the results.

Other limits are listed under [Known limitations](LIMITATIONS.md#backtest).

## Event lab

In the full app, open **Research › Event lab** (`/microstructure`) and choose **Train on example**. Its 4,800 synthetic events illustrate the workflow. Training runs locally without a chat model. For real research, supply event data you have permission to use. Daily bars and personal trade confirmations cannot reconstruct the order book.

### Import events

Select **Download template** to check the columns. Remove personal and account information before uploading. Check the column mapping in **Import CSV**. Use one security per CSV, up to 100,000 rows and 16 MiB, in UTF-8 or GB18030. These three rows illustrate a buy order, an aggressive buy at the same timestamp and a later cancellation on the sell side. For training, aim for at least 1,000 consecutive events.

```csv
ticker,timestamp,sequence,event,side,price,size,bid,ask,bid_size,ask_size
EXAMPLE,2026-03-02 09:31:00.001,1,add,buy,10.00,200,10.00,10.01,500,300
EXAMPLE,2026-03-02 09:31:00.001,2,trade,buy,10.01,100,10.00,10.01,500,200
EXAMPLE,2026-03-02 09:31:00.005,3,cancel,sell,10.01,100,10.00,10.01,500,100
```

- `ticker` identifies the security. Sort `timestamp` in exchange-local time. Provide `sequence` to order events with identical timestamps. Sequence numbers must increase strictly within each day and can restart on a new day.
- `event` is `add`, `trade` or `cancel`. Use `buy` or `sell` for `side`, using the aggressor for trades. Supply the event price in `price` and a positive whole quantity in `size`.
- Each row needs the best `bid` and `ask` **after that event**, with bid below ask. For depth, supply both `bid_size` and `ask_size` or omit both.

### Train and check the result

Choose a dataset, set the input window and forecast horizon, then press **Train**. A horizon of ten events can take very different lengths of time in active and quiet markets. A new date, a gap of 30 minutes or more or a missing sequence number starts a new segment. If too few samples survive, add contiguous data or shorten the window and horizon.

The default task takes 24 events and predicts the change in the midpoint of the best bid and ask ten events later. Moves within ±0.5 basis points count as flat. Larger moves count as up or down. This threshold defines the labels. A separate confidence threshold controls simulated entries. The sequence model uses temporal convolutions over nearby events. The linear baseline uses the last event and averages over the window.

Training, validation and test take roughly 60%, 20% and 20%, in that order. The entire input and the label endpoint must fit in the same split and segment. Each split needs at least 30 complete samples. Training needs at least two classes. Scaling uses the training data. Validation log loss selects the epoch. Compare test accuracy, macro F1 and the confusion matrix with the linear baseline and with always predicting the most common class. Check how often rises and falls are mistaken for a flat market.

**Simulation after costs** opens a long position when the predicted direction is up and its probability reaches the selected threshold. It buys at the next ask and sells at the bid at the horizon. Trades cannot overlap. Fees and slippage apply on each side, in basis points (1 bp = 0.01%). Compare the same run with and without costs. The spread still applies with both costs set to zero. The simulation assumes full fills at the quote and ignores queues, depth, price limits and T+1. Such quick exits may be impossible in mainland equities.

Use **Training history** to review a run, **Export model** to keep it and **Predict from latest event** to inspect the newest data for the same security. That prediction has no observed future label yet. The app stores datasets and models locally, separately from the ledger.

### Reproduce a run from the command line

Run these commands from the repository root in the project's Python environment. The example writes the data, model, report and test positions to a temporary directory.

```bash
out=$(mktemp -d)
python scripts/micro_train.py example --output "$out/events.csv"
python scripts/micro_train.py fit "$out/events.csv" --model sequence --output "$out/model.json" --report "$out/report.json"
python scripts/micro_train.py predict "$out/events.csv" --model-file "$out/model.json"
python scripts/micro_train.py anchors "$out/events.csv" --output "$out/anchors.csv"
```

To score an external model, stay in the same shell and save its probabilities to `$out/predictions.csv` with the header `event_index,down,flat,up`. The index counts data rows in the original CSV from zero, excluding the header. Include each index in `anchors.csv` exactly once and no others. Probabilities must sum to one per row. Use the same data, window, horizon and movement threshold throughout. Generate each prediction using only data available through that row. The evaluator cannot check how the external model was trained.

```bash
python scripts/micro_train.py evaluate "$out/events.csv" --predictions "$out/predictions.csv" --output "$out/metrics.json"
```

## Assistant

Click **Assistant** in the header to open the chat panel (on a phone it is in the bottom bar). You can read statements, collect evidence and backtest without a model.

- Setting it up: the **AI assistant** step of the setup wizard, or **Settings › Model**. It supports DeepSeek, OpenAI, Anthropic and OpenAI-compatible endpoints (such as Ollama or vLLM on your own machine).
- What it can read: the valuation on the Today page (with quote times and states), quotes, the watchlist, alert rules, trade plans, briefs, confirmed trades, research notes, daily bars, technical indicators, and news and announcements about single stocks. Ask for saved financial figures or the latest portfolio analysis covering a stock. Refresh them on their pages. Market breadth (how many stocks rise and how many fall), sectors and the news flashes of CLS (a Chinese financial news service) are off by default (`TRACKER_AGENT_BREADTH=1` and `TRACKER_AGENT_CLS_FLASH=1` turn them on).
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
- **Desk data** (`desk.sqlite3`): the price alert rules and the record of alerts that fired; the trade plans and their links to trades; my rule (every change of it, what it asked to be sold, and the reasons you clicked); the watchlist; the assistant's proposals (including the lessons and profile changes you discarded); the pre-market and post-market briefs and the run history of the daily routines; portfolio insights and its schedule, the company announcements, report figures and results days read from public sources; the import records, the column mappings and the code aliases; the fee rates of each account; the notifications inside the app; and whether the setup wizard has been completed.

**Not in these two backups**: the assistant's memory (`dashboard/data/memory.json`), the model settings and API keys (`config.json`, `.env`), the event lab (`microstructure.sqlite3`), cached financial statements (`financials/`), the experiments of the research lab, the backtest records and the stored prices, the strategies you wrote (`dashboard/backtesting/strategies/custom`), and the old holdings files and the close snapshots (the JSON and CSV files in the data directory). Back these up separately if you need them. **Export the entries (JSON)** makes a JSON file that is convenient to read but cannot be used to restore.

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
6. A backtest saved by v3.2 used adjusted prices that were wrong and is marked **Old method, returns unreliable**. It holds no settings, so you can read and export it but not run it again; the message is "This record was saved by an older version without the settings needed to repeat it (the run manifest), so it cannot be run again". See [Records](#records).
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
| **Old method, returns unreliable** | A backtest saved by 4.2.0 or earlier. Its adjusted prices had the dividends subtracted from old prices, so its returns are wrong | Press **Run again with the present program**. Those of v3.2.1 and earlier can only be viewed and exported |
| **Valued at the end (not sold)** | A position not yet sold when the backtest ended, valued at the close of the last day, less the fees and tax of selling it | It counts in the return, not in the win rate |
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
