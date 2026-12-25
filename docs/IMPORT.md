# Broker file import / 券商文件导入

**Ledger › Import** (`/ledger/import`) turns a broker export into ledger proposals.
Nothing is booked until you check the preview and press **Confirm and book**. The rules
below are those of `dashboard/core/importers/`; the request and response shapes are in
`dashboard/backend/api/imports.py`. Step by step: the
[full guide](FULL_GUIDE.md#import-a-broker-file), 中文见
[完整使用指南](FULL_GUIDE_CN.md#导入券商文件)。

![Import preview of a synthetic broker file: counts per status, rows with their status, and the reconciliation](images/en/import-preview.png)

## What it reads

| | |
|---|---|
| Statements | Settlement and account statements (交割单 / 对账单: trades and cash rows), holdings statements (持仓), and the project's own CSV template |
| File types | CSV; tab, comma, semicolon, pipe or space separated TXT; XLS; XLSX; a web page saved as `.xls`. The type comes from the first bytes, not the file name: many broker ".xls" files are GBK text |
| Encodings | UTF-8 (with or without BOM), GBK / GB18030, UTF-16 with BOM |
| Limits | 5 MB, 20,000 data rows, 100 columns, 500 characters per cell. An `.xlsx` is also measured while it is unpacked and refused beyond fixed limits |
| Sheets | Hidden sheets are ignored. When more than one visible sheet holds data, the page asks which one to import |

The header row is the row among the first 60 with the most known column names;
title lines above it (for example 交割单 2026-11-01 至 2026-11-14) are kept and a
row dated outside the period they state needs review.

### Presets

A preset only names the format the header looks like ("Recognized as …"). The columns are
read by the same synonym mapper whatever the preset.

| Preset | Statement |
|---|---|
| Tonghuashun settlement statement | transactions |
| Eastmoney settlement statement | transactions |
| Tongdaxin settlement statement | transactions |
| Cash statement | transactions |
| Tonghuashun holdings | holdings |
| Tongdaxin holdings | holdings |
| Template of this app | template |
| General table | anything else, mapped by column names |

**The presets are not verified against real exports of every broker.** They
were written from documented column names, and the page says "Preset not
verified with a file from your broker". If your broker's file is read wrongly,
correct the column mapping in step 2; the corrected mapping is saved for that
ledger account and header layout (units in headers such as `(元)` or `(手)` are
part of the layout) and applied automatically next time.

## The four steps

1. **Choose a file**: choose the ledger account (or a new account name) and the file.
   The statement kind is detected; you can change it.
2. **Check columns**: check which column feeds which field (date, code, action, quantity,
   price, amount, cash change, fee columns ...). Two columns that could feed the
   same field and disagree (two 成交价格 columns, for example) must be settled here.
   If the file has 资金账号 / 股东代码 columns with more than one value, choose which
   belong to this ledger account.
3. **Preview & duplicates**: every row with its status, the counts per status, the rows
   that will not be booked and why, and the **Reconciliation**. Fix **Needs review** rows
   with the row editor, or leave them out.
4. **Confirm**: **Make the preview** creates one ordinary ledger proposal; review its
   before/after and press **Confirm and book**. A file with more than 1,000 events is
   confirmed in batches (**Batch 1 of 3** …); the next batch is prepared after the
   previous one is confirmed.

## Row statuses

| Status | Meaning | Booked? |
|---|---|---|
| **New** | bookable, not in the ledger yet | yes, checked by default |
| **Possible duplicate** | the ledger already has an entry of the same account, date, security, kind and quantity (or the same currency and cash amount) under another id, for example typed by hand or imported from an overlapping export without 成交编号 | only if you check it |
| **Already imported** | the same row is already booked | no |
| **Differs from the booked entry** | the same id is booked with different values; the differing fields are listed. When that entry has been reversed already, the row says so and names the correction that stands in its place | no |
| **Needs review** | something the booking needs is missing, ambiguous or contradictory; the row says what (`needs`) | not until fixed |
| **Skipped** | 撤单, 废单, 申购配号, 指定交易, 转托管, 冻结 and rows you set to skip | no, listed |
| **Not supported** | the Beijing exchange and B shares (the ledger books mainland listings in CNY only) | no, listed |
| **Combined** | the lending leg of a 逆回购, folded into its 购回 row | via the other row |

A row is bookable only when the file itself establishes the security, the
direction, the quantity and its unit, the price, the currency of every amount,
the fee, the account it belongs to, and that it is not booked yet. Nothing
defaults to CNY, to the selected account, to a buy, or to the first of two
columns. Typical **Needs review** cases: a correction row (冲正, 红冲, 冲销, 撤销), 新股 /
配股 / ETF 申赎 / 场外基金 / 融资融券 rows, a fee that cannot be read or derived, a
short numeric code that could be Hong Kong or an A-share code whose leading zeros
were lost, a US symbol listed on both NASDAQ and NYSE, an unsupported currency.

How rows become events:

- 证券买入 / 证券卖出 (also 担保品 and 港股通) → `buy` / `sell`. A 港股通 trade (Southbound
  Stock Connect) settled in CNY becomes an `fx` (CNY → HKD) plus the HKD trade and moves
  exactly the CNY settlement (发生金额). A fee the file states in HKD is converted at the
  settlement rate (from the file, or implied by the CNY amount), never taken as
  CNY; a fee that does not fit the settlement needs review.
- 红利入账 → `dividend`; 股息红利差异扣税 → `fee`; 银行转证券 / 证券转银行 → `deposit` /
  `withdrawal`; 利息归本 / 结息 → `interest`. A dividend or interest row that
  states the gross amount (成交金额), the tax or fee withheld and the amount posted
  (发生金额), where gross − withheld = posted, is booked at the posted amount; when
  they do not add up, the row asks for the amount actually received.
- 逆回购 (204xxx / 1318xx): the two legs become one `interest` event with the net
  cash, only when the pairing is unambiguous.
- 送股 / 转增 → `split`, with the ratio computed from the shares held at that date.
- Fees are the sum of the fee columns, checked against |发生金额| − 成交金额 when
  both exist, or derived from them. An imported trade moves exactly the cash the
  file states (see [LEDGER.md](LEDGER.md#broker-file-import)).
- Currency: a bare `$` on a price or trade amount is the listing's own dollar
  (`$190` of a NASDAQ listing is USD, of a Hong Kong listing HKD); a `$` that
  nothing else explains needs review.
- Order within a day: the file's order is made chronological. Rows without times
  keep their order when the selected account's own 资金余额 column confirms it
  (another 资金账号's balances do not count); without balances, only the account's
  trades move, a sale before the buy it pays for, so a day the account can afford
  is never refused for the order of its trades. Every other row (deposits,
  dividends, fund rows, template rows) keeps its place in the file. A day with a
  split or another row that changes the share count of a stock traded that day
  keeps the file's order. A
  newest-first export of a single day is recognised by its 资金余额 chain.
- Workbook cells stored as numbers are read as their exact values, whatever
  decimal-comma convention the text cells of the file use.
- An overlapping export without 成交编号: a booked fill is matched to the row with
  its own price, fee and amount first, so two same-size fills of a day pair
  correctly and only the new fill is booked. Two fills with different 成交编号 are
  two fills, never a **Possible duplicate** of each other; the numbers are compared without
  leading zeros (a workbook stores the text `000123` as the number 123).
- Booked events, duplicate candidates and the reconciliation's share lines are
  compared by listing, not spelling: a fill booked as `HKG:700` is the file's
  `00700`, and a share line counts the listing under every spelling the account
  holds.
- Two known limitations, one Hong Kong listing under two spellings and a buy listed before
  the deposit that pays for it, are in [LIMITATIONS.md](LIMITATIONS.md#ledger-and-import)
  with what to do.

Not handled by the importer: new-share payment and allotment (新股入帐, 中签缴款),
rights issues (配股), ETF creations and redemptions, 场外基金 subscriptions, 融资融券
and generic cash adjustments are **Needs review** or **Skipped** and are booked with
**Record an entry**; Beijing exchange trades and B shares are **Not supported**.

Re-importing the same file adds nothing: every row gets a stable id (from
成交编号 or 流水号 when present, otherwise a hash of the row), and
`source = import:<account>`.

## Account identities (资金账号 / 股东代码)

One ledger account stands for one broker account. When a file holds rows of more
than one 资金账号, or two 股东代码 of the same market, it is *mixed* and you must
choose which values belong to the ledger account before a preview can be made.
Rows of other values, or rows without any value (unless you accept them), are
**Needs review**. The values confirmed into a ledger account and your explicit choices are
remembered: a later file with another or an excluded identity needs your choice
even when it holds only one. One Shanghai and one Shenzhen 股东代码 are one
account.

## Reconciliation

- **Trades and cash rows**: when the file has 资金余额 / 股份余额 columns, the
  ledger as of the file's last date plus the included rows is compared with the
  file's last balances of this account: **Match**, or the difference with likely causes
  (for example **Needs review** rows that are not booked). A balance the ledger meets
  while rows that move that cash or those shares are still **Needs review**,
  **Not supported** or unchecked is **Not compared**, with the number of rows left out,
  never **Match**. A difference must be acknowledged ("I have checked these differences
  and still want the preview") before the preview is generated.
- **Holdings statement, new account**: it becomes one opening balance. The opening
  date, cash per currency and contributed capital are not in a holdings export, so you
  enter them; the contributed capital is suggested as cash + Σ quantity × cost + the
  fund value and labelled "Estimated as cash + cost of the holdings + fund valuation,
  for reference only: replace it with the money you have actually put in, in total".
  Once booked it is no longer marked as an estimate and Today's total profit is computed
  from it, so replace it with the capital you actually paid in. A broker's 参考 /
  摊薄成本 (reference or diluted cost) includes realized gains and can differ from the
  ledger's weighted average cost.
- **Holdings statement, existing account**: a table of file quantity against ledger
  quantity (**Match**, **Differs** or **Not compared**). A difference offers a prefilled
  **Record an entry**; it never proposes corrective trades by itself.

## The template

Download it with **Download the template** on the upload step (`GET /api/ledger/template.csv`). Columns:

```csv
external_id,date,kind,account,ticker,currency,quantity,price,fee,amount,fx_rate,to_account,to_currency,received_amount,ratio,note
ex-001,2026-11-03,deposit,示例账户,,CNY,,,,50000,,,,,,fictional
ex-002,2026-11-04,buy,示例账户,NASDAQ:EXAMPLE,USD,2,100,1,,,,,,,fictional
ex-003,2026-11-10,dividend,示例账户,NASDAQ:EXAMPLE,USD,,,,0.80,,,,,,fictional
```

The values are fictional. Rules for template rows: every row needs an
`external_id` that is unique in the file; `currency` is required (except for a
`split`); a `buy` or `sell` needs a `fee` (write 0 when there was none); the
`account` must be the account chosen on the upload step or empty; `opening` and
`reverse` rows are refused (use **Record an entry**). Event fields are those of
[LEDGER.md](LEDGER.md#accounting-conventions); A-share codes are 6 digits
(`SHA:600000`), Hong Kong codes up to 5 (`HKG:00700`).

## What to do with rows that need review

1. Open the row (**Fix row n**). The dialog says why it needs review and which fields
   resolve it.
2. Fix those fields (choose the security, the kind, the quantity in shares, the
   fee, the currency, the date ...) and press **Save changes**, or **Skip this row** to
   leave it out.
3. If the problem is a column, go back to **Check columns**; if it is the account, choose
   the identities there again.
4. Some rows cannot be fixed here (the dialog says "This row cannot be changed here"):
   book them with **Record an entry** after the import, or correct the file and import it
   again.

A row you leave as **Needs review** is simply not booked; the reconciliation names it as
a likely cause of any difference.

## Storage and retention

The uploaded file is never stored. A session in `desk.sqlite3` keeps the file
name, size and SHA-256, the parsed cells (title lines included), the mapping,
your choices and edits and the batch records; it is deleted 30 days after the
upload, and at most 50 sessions are kept. Saved column mappings and remembered
US exchanges stay until you delete them. An import preview is bound to its
session: it cannot be confirmed once the import was edited, deleted or expired,
once the ledger changed, or after an upgrade that changed the import rules;
generate it again. The rules carry a version, `INTERPRETATION_VERSION` in
`dashboard/core/importers/__init__.py` (4 in 4.0.0), which is part of every
preview's fingerprint: a preview made under an earlier version is withdrawn when
you confirm it, and you import the same file again. A preview of the 3.2 CSV
import still pending at the upgrade is withdrawn the same way ("Please import again").

The page says **Everything is already imported** only when nothing but
**Already imported**, **Skipped** and **Combined** rows is left; otherwise it says which
rows remain.
