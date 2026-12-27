"""Data of the backtester under /api/backtest/data: what is stored, one instrument with its lines, figures and checks, several beside each
other, downloads in the background, import, export, deletion.

Every GET answers from what is stored: it downloads nothing and writes nothing (tests/test_reads_never_write.py). The shapes of
/catalog, /series, /stats, /compare, /quality and /update are those of the pages contract (frontend features/backtest/contract.ts).
In the demo the bars are made up and nothing is kept (``kept: false``).

Older routes that stay: GET /data/cache, /data/symbols, /data/preview/{symbol}, POST /data/download (one instrument, while the caller waits)."""
import asyncio
import csv
import io
import logging
import math
import sqlite3 as _sqlite3
from contextlib import closing
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from backend.api.backtest_shared import PlainBodies, _json_body, _user_error, demo as _demo, run_routes
from backend.language import Answer
from backtesting.data.quality import DataQualityError
from backtesting.data.symbols import SymbolError
from backtesting.service import UserError
from core.texts import msg

logger = logging.getLogger(__name__)
router = APIRouter(route_class=PlainBodies)
MAX_CSV_BYTES = 20 * 1024 * 1024     # 三十年的日线不到 1 MB
MAX_TICKERS = 50                     # one update names at most so many; "all" has no limit
COMPARE_LEAST, COMPARE_MOST = 2, 6


class DataDownloadRequest(BaseModel):
    symbol: str
    start_date: str
    end_date: str
    # Kept for older callers: traded prices are downloaded whatever is sent, 前复权 and 后复权 are worked out from them.
    adjust: str = "qfq"
    all_adjustments: bool = False


# ================================================================== #
#  What every route needs
# ================================================================== #

def _clock() -> datetime:
    """The clock of these routes (tests replace it)."""
    return datetime.now()


def _demo_bar_path() -> str:
    from backtesting.storage import bars_db_path
    return bars_db_path()


def _bar_store_for_reading():
    """The bar cache for a read, or ``None`` when there is none to read: the demo keeps none, and a normal
    one does not exist before its first download (a read answers empty and creates nothing)."""
    if _demo():
        return None
    store = _open_store()
    return None if getattr(store, "absent", False) else store


def _open_store():
    from backtesting.data.store import DataStore
    from backtesting.storage import for_reading
    with for_reading():
        return DataStore()


def _symbol(text: str):
    """The instrument of a ticker in the address, which may be a name (茅台); the demo has only its own."""
    from backtesting.data.find import find
    try:
        if _demo():
            from backtesting.demo import demo_symbol, demo_tickers
            known = demo_tickers()
            ticker = str(text or "").strip().upper()
            if ticker not in known:
                raise UserError(msg("演示模式只有 {tickers}", tickers=msg("、").join(sorted(known)) or msg("（无）")), 404)
            return demo_symbol(ticker)
        return find(text)
    except SymbolError as exc:
        raise UserError(exc.args[0], 422, [{"field": "ticker", "message": exc.args[0]}]) from None


def _demo_market(ticker: str):
    from backtesting.demo import EPOCH, demo_market
    return demo_market(ticker, EPOCH, _clock().strftime("%Y-%m-%d"), now=_clock())


def _demo_name(ticker: str) -> Optional[str]:
    from backtesting.demo import demo_tickers
    return demo_tickers().get(ticker, {}).get("name")


def _window(start: Optional[str], end: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    from backtesting.data.holding import DayError, window
    try:
        return window(start, end)
    except DayError as exc:
        raise UserError(exc.args[0]) from None


def _kind(symbol) -> str:
    """"index" for one without its dividends, "total_return" for an index that counts them."""
    from backtesting.data.symbols import is_benchmark
    return "total_return" if is_benchmark(symbol) else symbol.kind


def _held(symbol):
    """The stored market of an instrument with its name (holding.Held), or None."""
    from backtesting.data.actions import Note
    from backtesting.data.holding import Held
    from backtesting.data.repository import BarRepository
    from backtesting.demo import DemoDataError
    if _demo():
        try:
            return Held(_demo_market(symbol.ticker), _demo_name(symbol.ticker), symbol.currency)
        except DemoDataError:
            return None
    store = _open_store()
    if store.absent:
        return None
    market = BarRepository(store=store, loader=object(), now=_clock).stored_market(symbol.ticker, _clock())
    if market is None:
        return None
    stored = store.load_actions(symbol.ticker) if symbol.adjustable else None
    return Held(market, market.facts.name, symbol.currency, _kind(symbol), [Note.from_dict(note) for note in stored["notes"]] if stored else ())


def _run_counts() -> Dict[str, int]:
    """{ticker: how many saved runs used it}."""
    from backtesting.data.symbols import resolve
    from backtesting.storage import open_for_reading
    history = run_routes()._get_history_store(reading=True)
    if getattr(history, "absent", False) or not getattr(history, "db_path", None):
        return {}
    counts: Dict[str, int] = {}
    try:
        with closing(open_for_reading(history.db_path)) as conn:
            named = {row[1] for row in conn.execute("PRAGMA table_info(backtest_runs)")}
            key = "COALESCE(ticker, symbol)" if "ticker" in named else "symbol"
            rows = conn.execute(f"SELECT {key}, COUNT(*) FROM backtest_runs GROUP BY 1").fetchall()
    except _sqlite3.Error:
        logger.warning("[Backtest] the saved runs could not be counted", exc_info=True)
        return {}
    for text, count in rows:
        try:
            ticker = resolve(text).ticker
        except (SymbolError, AttributeError, TypeError):
            continue
        counts[ticker] = counts.get(ticker, 0) + count
    return counts


# ================================================================== #
#  The data page (contract.ts, version 3)
# ================================================================== #

@router.get("/data/catalog", summary="存着哪些行情: 区间、缺口、核对结果")
def get_catalog():
    """Catalog. ``old`` (additive): series an earlier version downloaded under another meaning, which nothing reads any more, ``stored`` when
    the instrument was downloaded again since; ``old_note``: {text, again, rows} for the line above the list, or null. Its buttons are POST
    /data/update {"tickers": "old"} and DELETE /data/old. ``unasked_note``: {text, count}, the line for the stocks whose dividends nobody was
    asked for yet; its button is POST /data/update {"tickers": "unasked"}."""
    from backtesting.data.catalogue import catalogue, demo_item, old_items, old_note, unasked_note
    if _demo():
        from backtesting.demo import DemoDataError, demo_tickers
        items = []
        for ticker, about in sorted(demo_tickers().items()):
            try:
                items.append(demo_item(_demo_market(ticker), about.get("name")))
            except DemoDataError:
                continue
        return {"kept": False, "items": items, "old": [], "old_note": None, "unasked_note": None}
    store = _open_store()
    items = catalogue(store, _run_counts(), _clock())
    old = old_items(store, _traded(items))
    # Written as it is: looking through every value of a long list once more took longer than making it.
    return Answer({"kept": True, "items": items, "old": old, "old_note": old_note(old), "unasked_note": unasked_note(items)})


@router.get("/data/quotes", summary="每只存着的股票: 最近的价格、涨跌和一年的走势")
def get_quotes(tickers: Optional[str] = None):
    """{quotes: {ticker: DataQuote | null}}: of all stored instruments, or of ``tickers`` with commas between them (null: not stored). Each figure is
    kept until the bars or the events of the instrument change."""
    from backtesting.data.quotes import quotes, quotes_of
    try:
        wanted = None if tickers is None else list(dict.fromkeys(_symbol(text).ticker for text in tickers.split(",") if text.strip()))
    except UserError as exc:
        return _user_error(exc)
    if not _demo():
        return Answer({"quotes": quotes(_open_store(), wanted)})
    from backtesting.demo import DemoDataError, demo_tickers
    found = {}
    for ticker in wanted if wanted is not None else sorted(demo_tickers()):
        try:
            found[ticker] = quotes_of(_demo_market(ticker))
        except DemoDataError:
            found[ticker] = None
    return {"quotes": found}


def _traded(items) -> set:
    """The tickers of the list whose traded prices are stored."""
    return {item["ticker"] for item in items if item["adjust"] == "none"}


@router.get("/data/series/{ticker}", summary="存着的日线、分红送转和指标线")
def get_series(ticker: str, start: Optional[str] = None, end: Optional[str] = None, lines: Optional[str] = None):
    """DataSeries: stored bars only (by default the last ten years). ``lines``: "sma:20,boll:20:2", see backtesting/data/lines.py."""
    from backtesting.data.catalogue import series, series_of
    from backtesting.data.lines import LineError, parse
    try:
        symbol, (first, last) = _symbol(ticker), _window(start, end)
        try:
            asked = parse(lines or "")
        except LineError as exc:
            raise UserError(exc.args[0], 422, [{"field": "lines", "message": exc.args[0]}]) from None
    except UserError as exc:
        return _user_error(exc)
    if not _demo():
        return Answer(series(_open_store(), symbol.ticker, first, last, _clock(), asked))
    held = _held(symbol)
    if held is None:
        return _user_error(UserError(msg("演示模式没有 {ticker} 的行情", ticker=symbol.ticker), 404))
    days = held.market.raw.index
    answer = series_of(held.market, symbol.currency, first or _years_before(last or days[-1]), last, asked)
    return {**answer, "name": held.name, "stored": {"first": days[0].strftime("%Y-%m-%d"), "last": days[-1].strftime("%Y-%m-%d")}}


def _years_before(day) -> str:
    import pandas as pd
    from backtesting.data.catalogue import SERIES_YEARS
    return (pd.Timestamp(day) - pd.DateOffset(years=SERIES_YEARS)).strftime("%Y-%m-%d")


@router.get("/data/stats/{ticker}", summary="一直拿着会怎样: 各段时间和每年的收益 (含分红)")
def get_stats(ticker: str):
    """DataStats, from stored bars."""
    from backtesting.data.holding import stats
    try:
        symbol = _symbol(ticker)
    except UserError as exc:
        return _user_error(exc)
    return {**stats(symbol.ticker, _held(symbol)), "currency": symbol.currency}


@router.get("/data/compare", summary="几只股票放在一起比 (含分红)")
def get_compare(tickers: str, start: Optional[str] = None, end: Optional[str] = None):
    """DataCompare: 2 to 6 tickers with commas between them."""
    from backtesting.data.holding import compare
    try:
        wanted = list(dict.fromkeys(_symbol(text).ticker for text in tickers.split(",") if text.strip()))
        if not COMPARE_LEAST <= len(wanted) <= COMPARE_MOST:
            raise UserError(msg("要比较 {least} 到 {most} 只，这里有 {count} 只", least=COMPARE_LEAST, most=COMPARE_MOST, count=len(wanted)))
        first, last = _window(start, end)
    except UserError as exc:
        return _user_error(exc)
    found = {ticker: _held(_symbol(ticker)) for ticker in wanted}
    return compare([held for held in found.values() if held is not None], first, last, [ticker for ticker, held in found.items() if held is None])


@router.get("/data/quality/{ticker}", summary="一只股票的行情核对结果")
def get_quality(ticker: str):
    """DataQuality: worked out from what is stored."""
    from backtesting.data.catalogue import quality, quality_of
    try:
        symbol = _symbol(ticker)
    except UserError as exc:
        return _user_error(exc)
    if _demo():
        held = _held(symbol)
        return quality_of(held.market) if held else _user_error(UserError(msg("演示模式没有 {ticker} 的行情", ticker=symbol.ticker), 404))
    return quality(_open_store(), symbol.ticker, _clock())


EXPORT_COLUMNS = ("date", "open", "high", "low", "close", "volume", "amount", "turnover", "growth_factor", "share_factor")


@router.get("/data/export/{ticker}.csv", summary="导出存着的日线 (CSV)")
def export_bars(ticker: str, start: Optional[str] = None, end: Optional[str] = None):
    """The stored bars as they were traded; it can be imported again. ``growth_factor`` is F: 后复权 = price x F, 前复权 = price x F / the
    last F of the file; ``share_factor`` is S."""
    try:
        symbol, (first, last) = _symbol(ticker), _window(start, end)
        held = _held(symbol)
        bars = held.market.raw.loc[first:last] if held else None
        if bars is None or bars.empty:
            raise UserError(msg("还没有存 {ticker} 的行情，先更新再导出", ticker=symbol.ticker), 404)
    except UserError as exc:
        return _user_error(exc)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(EXPORT_COLUMNS)
    market = held.market
    columns = [bars[name].tolist() for name in EXPORT_COLUMNS[1:8]]
    factors = [series.loc[bars.index].tolist() for series in (market.factors, market.share_factors)]
    for day, *cells in zip(bars.index.strftime("%Y-%m-%d"), *columns, *factors):
        writer.writerow([day, *("" if math.isnan(value) else f"{value:.12g}" for value in cells)])
    name = f"{symbol.ticker.replace(':', '-')}.csv"
    return Response(content=out.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ================================================================== #
#  Updates in the background
# ================================================================== #

def _repository():
    """The repository of one download; its store and loader are looked up now, so a test may have replaced them."""
    from backtesting.data import store
    from backtesting.data.repository import BarRepository
    return BarRepository(store=store.DataStore(), now=_clock)


_UPDATES = None


def updates():
    """The one UpdateService of the process, made with the first update."""
    global _UPDATES
    if _UPDATES is None:
        from backtesting.data.updates import UpdateService
        _UPDATES = UpdateService(lambda: _repository(), lambda: _clock())
    return _UPDATES


def stop_updates() -> None:
    """The application ends: what waits is not begun any more."""
    if _UPDATES is not None:
        _UPDATES.stop()


@router.post("/data/update", summary="在后台更新行情", status_code=202)
async def start_update(request: Request):
    """{tickers: [..] | "all" | "old" | "unasked", start?: "2016-01-01", again?: true} -> UpdateJob; follow it with GET /data/update/{id}.

    "all": also the instruments of which only bars of an earlier version are there ("old": these alone), without those for which the owner
    chose his own prices. "unasked": the stocks whose dividends nobody was asked for yet. ``start`` earlier than the first
    stored day fetches what is before it; without it a new instrument gets eleven years. ``again``: the whole series anew, in the place of
    what is stored, also where the two say something else; what the owner imported stays."""
    try:
        body = await _json_body(request)
        return Answer(status_code=202, content=await asyncio.to_thread(_begin_update, body))
    except UserError as exc:
        return _user_error(exc)


def _begin_update(body: Any) -> Dict[str, Any]:
    from backtesting.data.catalogue import WANTED, catalogue, old_items
    from backtesting.data.updates import update_tickers
    if not isinstance(body, dict) or set(body) - {"tickers", "start", "again"} or not isinstance(body.get("again", False), bool):
        raise UserError(msg('请求体要写成 {"tickers": ["SHA:600519"]}，全部更新写 {"tickers": "all"}'))
    wanted = body.get("tickers")
    start, _ = _window(_text(body.get("start")), None)
    if start is not None and not "1990-01-01" <= start <= _clock().strftime("%Y-%m-%d"):
        raise UserError(msg("开始日期要在 1990-01-01 和今天之间"), 422, [{"field": "start", "message": msg("开始日期要在 1990-01-01 和今天之间")}])
    if wanted in ("all", "old", "unasked"):
        store = _open_store()
        items = catalogue(store, _run_counts(), _clock())
        if wanted == "unasked":
            tickers = [item["ticker"] for item in items if item["unasked"]]
        else:
            old = [item["ticker"] for item in old_items(store, _traded(items)) if not item["stored"] and _is_code(item["ticker"])]
            tickers = [*(item["ticker"] for item in items if item["keep"] != "import"), *old] if wanted == "all" else old
        if not tickers:
            raise UserError(msg("旧版本存的股票都已经重新下载过了。") if wanted == "old" else msg("每只股票的分红和拆股都已经问过了。") if wanted == "unasked" else
                            msg("存着的股票你都选了用自己导入的价格，没有要下载的。") if items else msg("还没有存过行情，没有可以更新的。"))
    elif isinstance(wanted, list) and wanted and all(isinstance(item, str) and item.strip() for item in wanted):
        try:
            tickers = update_tickers(wanted)
        except SymbolError as exc:
            raise UserError(exc.args[0], 422, [{"field": "tickers", "message": exc.args[0]}]) from None
        if len(tickers) > MAX_TICKERS:
            raise UserError(msg("一次最多更新 {most} 只，这里有 {count} 只", most=MAX_TICKERS, count=len(tickers)))
        for ticker in tickers:                   # an index he asks for by its code belongs in the list, one the program uses does not
            if _symbol(ticker).kind == "index" and not _demo():
                _repository().store.save_facts(ticker, {WANTED: True})
    else:
        raise UserError(msg("请写上要更新的代码"), 422, [{"field": "tickers", "message": msg("请写上要更新的代码")}])
    return updates().start(tickers, start, body.get("again", False))


def _is_code(text: str) -> bool:
    from backtesting.data.symbols import resolve
    try:
        return bool(resolve(text))
    except SymbolError:
        return False


@router.post("/data/real-move", summary="确认某一天的大涨大跌是真实的")
async def real_move(request: Request):
    """{ticker, day, real} -> DataQuality of the stock. ``real`` true: the owner looked the day up, the price really moved like that, and a run is
    made on it; false: he takes that back. It is kept with the stock, the day and its change. 422 when no check doubts the day."""
    try:
        body = await _json_body(request)
        return await asyncio.to_thread(_real_move, body)
    except UserError as exc:
        return _user_error(exc)


def _real_move(body: Any) -> Any:
    from backtesting.data.catalogue import quality
    if not isinstance(body, dict) or set(body) != {"ticker", "day", "real"} or not isinstance(body["ticker"], str) or not isinstance(body["day"], str) \
            or not isinstance(body["real"], bool):
        raise UserError(msg('请求体要写成 {"ticker": "US:SAVA", "day": "2024-11-25", "real": true}；取消确认写 false'))
    if _demo():
        raise UserError(msg("演示模式的行情是虚构的，不用确认"), 409)
    symbol = _symbol(body["ticker"])
    try:
        _repository().confirm(symbol, body["day"], body["real"], _clock())
    except KeyError:
        raise UserError(msg("{day} 没有要确认的涨跌", day=body["day"][:20]) if body["real"] else msg("{day} 没有确认过", day=body["day"][:20])) from None
    return quality(_open_store(), symbol.ticker, _clock())


@router.post("/data/imported", summary="自己导入的和下载的不一致时，用哪一份")
async def choose_imported(request: Request):
    """{ticker, keep: "import" | "download"} -> {ticker, keep, job}. "import": only the owner's own bars of the instrument stay, and nothing is
    downloaded for it any more. "download": his bars are deleted, and an update fetches the instrument (``job``: its UpdateJob)."""
    try:
        body = await _json_body(request)
        return await asyncio.to_thread(_choose_imported, body)
    except UserError as exc:
        return _user_error(exc)


def _choose_imported(body: Any) -> Dict[str, Any]:
    if not isinstance(body, dict) or set(body) != {"ticker", "keep"} or body["keep"] not in ("import", "download") or not isinstance(body["ticker"], str):
        raise UserError(msg('请求体要写成 {"ticker": "SHA:600519", "keep": "import"}；换成下载的写 "download"'))
    if _demo():
        raise UserError(msg("演示模式里没有自己导入的行情"), 409)
    symbol = _symbol(body["ticker"])
    repo = _repository()
    if not repo.store.imported_days(symbol.ticker):
        raise UserError(msg("{ticker} 没有自己导入的行情", ticker=symbol.ticker), 404)
    if body["keep"] == "import":
        said = repo.imported_check(symbol)
        if not said.detail["can_keep"]:          # no choice makes these right
            raise UserError(said.text, 409)
    first = repo.store.get_date_range(symbol.ticker, "")[0]
    repo.choose(symbol, body["keep"])
    job = updates().start([symbol.ticker], first) if body["keep"] == "download" else None
    return {"ticker": symbol.ticker, "keep": body["keep"], "job": job}


@router.post("/data/imported/volume", summary="把自己导入的成交量从手换算成股")
async def imported_volume(request: Request):
    """{ticker} -> {ticker, days, imported}: the volumes the owner imported in lots are multiplied by 100 (DataQuality.imported.volume says so
    first). ``imported``: what is said about his prices afterwards. 409 when they are in shares already."""
    try:
        body = await _json_body(request)
        return await asyncio.to_thread(_imported_volume, body)
    except UserError as exc:
        return _user_error(exc)


def _imported_volume(body: Any) -> Dict[str, Any]:
    if not isinstance(body, dict) or set(body) != {"ticker"} or not isinstance(body["ticker"], str):
        raise UserError(msg('请求体要写成 {"ticker": "SHA:600519"}'))
    if _demo():
        raise UserError(msg("演示模式里没有自己导入的行情"), 409)
    symbol, repo = _symbol(body["ticker"]), _repository()
    if not repo.store.imported_days(symbol.ticker):
        raise UserError(msg("{ticker} 没有自己导入的行情", ticker=symbol.ticker), 404)
    days = repo.volumes_in_shares(symbol)
    if not days:
        raise UserError(msg("这只股票导入的成交量已经是股数，不用换算。"), 409)
    check = repo.imported_check(symbol)
    return {"ticker": symbol.ticker, "days": days, "imported": {**check.detail, "status": check.status, "text": check.text}}


def _text(value: Any) -> Optional[str]:
    return None if value is None else str(value)


@router.get("/data/update", summary="最近一次更新")
def latest_update():
    """{"job": the update begun last in this process, or null}: a page that is opened again finds it here."""
    return {"job": _UPDATES.latest() if _UPDATES is not None else None}


@router.get("/data/update/{update_id}", summary="更新的进度")
def get_update(update_id: str):
    job = _UPDATES.get(update_id) if _UPDATES is not None else None
    return job if job is not None else _user_error(_no_update())


@router.post("/data/update/{update_id}/cancel", summary="停止更新")
def cancel_update(update_id: str):
    """What is being downloaded is finished, the rest is not begun."""
    job = _UPDATES.cancel(update_id) if _UPDATES is not None else None
    return job if job is not None else _user_error(_no_update())


def _no_update() -> UserError:
    return UserError(msg("没有找到这次更新（服务重启以后就看不到以前的了）"), 404)


# ================================================================== #
#  Import and deletion
# ================================================================== #

async def _csv_of(file: UploadFile) -> bytes:
    """The bytes of an uploaded file; 413 for one that is too large, before it is read as a table."""
    content = await file.read(MAX_CSV_BYTES + 1)
    if len(content) > MAX_CSV_BYTES:
        raise HTTPException(status_code=413, detail=msg("CSV 导入失败: 文件超过 {size} MB; 一次请只导入一只股票的日线", size=MAX_CSV_BYTES // 1024 // 1024))
    return content


@router.post("/data/look-csv", summary="看看一个 CSV 会怎样被读")
async def look_csv(file: UploadFile = File(...)):
    """What an import would read of a file (contract: CsvLook); nothing is stored."""
    from backtesting.data.csv_import import look
    return await asyncio.to_thread(look, await _csv_of(file), date.today())


@router.post("/data/import-csv", summary="从CSV导入数据")
async def import_csv(file: UploadFile = File(...), symbol: str = Form(...), adjust: str = Form(""), volume_unit: str = Form("")):
    """One instrument's daily bars from a file: date, open, high, low, close, volume, in English or Chinese (backtesting/data/csv_import.py says
    what is read). ``adjust``: "" or "none" traded prices, "qfq", "hfq". ``volume_unit``: "shares", "lots" (of 100 shares) or "", as the column's
    name says.

    Answer: {symbol (as sent), ticker, rows_imported, filename, adjust, sorted_by_date, first, last, ignored_columns, provisional_dates,
    provisional_note (only with such dates), check: the DataCheck "imported" of these prices, null for adjusted ones}. A mistake answers 400
    (413 a file that is too large, 422 an unknown code, 409 adjusted prices called traded ones, or prices that contradict the stored ones) with
    ``detail`` and ``errors``: [{line, message}] where a line is wrong."""
    return await asyncio.to_thread(_import, await _csv_of(file), symbol, adjust, file.filename, volume_unit)


CSV_UNREADABLE = msg("CSV 导入失败: 文件内容无法读取。请检查日期 (YYYY-MM-DD) 和数字的写法, "
                     "每行都要有 date, open, high, low, close, volume")


def _import(content: bytes, text: str, adjust: str, filename: Optional[str], unit: str = "") -> Any:
    from backtesting.data import store as stores
    from backtesting.data.csv_import import CsvRefused, contradiction, read_bars
    from backtesting.data.imports import not_traded
    from backtesting.data.find import find
    from backtesting.data.quality import require_valid_daily_bars
    adjust = adjust.strip().lower().replace("none", "")
    if adjust not in ("", "qfq", "hfq"):
        raise HTTPException(status_code=400, detail=msg("CSV 导入失败: {e}", e=msg("不支持的复权方式 {adjust}; 可选 qfq (前复权) / hfq (后复权) / 空 (不复权)",
                                                                              adjust=adjust[:20])))
    if unit not in ("", "shares", "lots"):
        raise HTTPException(status_code=400, detail=msg("CSV 导入失败: {e}", e=msg("成交量的单位只能写 shares（股）或 lots（手）；空着就按列名")))
    try:
        ticker = find(text).ticker
    except SymbolError as exc:
        raise HTTPException(status_code=422, detail=msg("CSV 导入失败: {e}", e=exc)) from None
    try:
        found = read_bars(content, date.today(), {"lots": True, "shares": False}.get(unit))
        require_valid_daily_bars(found.frame, symbol=ticker, adjust=adjust)
        store, repo, beside = stores.DataStore(), _repository(), None
        first, last = (day.strftime("%Y-%m-%d") for day in (found.frame.index[0], found.frame.index[-1]))
        if not adjust and store.stored_symbols([ticker]):
            beside, known = repo.downloaded_beside(ticker, found.frame), store.load_actions(ticker)
            against = not_traded(found.frame, repo.compare_his(ticker, found.frame, beside), known["actions"] if known is not None else [])
            against = against or contradiction(store.load_daily(ticker, first, last, ""), found.frame)
            if against is not None:
                raise HTTPException(status_code=409, detail=msg("CSV 导入失败: {e}", e=against))
        # An upload has no fetch time: it is judged now. A row dated today before the market's close is final is provisional (the file was
        # made during the session) and is neither saved nor covered.
        rows = store.save_daily(ticker, found.frame, adjust)
        provisional = list(store.last_save.provisional) if store.last_save is not None else []
        store.record_coverage(ticker, adjust, first, last)       # the file vouches for the days it spans, up to the last final one
        if not adjust and rows:
            repo.imported_anew(ticker, beside=beside)
        check = repo.imported_check(ticker) if not adjust and rows else None
    except HTTPException:
        raise
    except CsvRefused as exc:
        return Answer(status_code=400, content={"detail": msg("CSV 导入失败: {e}", e=exc.args[0]), "errors": exc.errors})
    except DataQualityError as exc:
        raise HTTPException(status_code=400, detail=msg("CSV 导入失败: {e}", e=exc)) from None
    except Exception as exc:
        # What pandas or the store raised (its class and message) goes to the log; the person gets a fixed text.
        from backtesting.storage import why_not_written
        from core.provider_errors import log_failure
        unwritten = why_not_written(exc)
        if unwritten:
            logger.error("[Backtest] an import could not be stored", exc_info=True)
            raise HTTPException(status_code=507, detail=msg("没有存下来：{why}。已经存的行情没有变。", why=unwritten)) from None
        log_failure(logger, "backtest CSV import", exc)
        raise HTTPException(status_code=400, detail=CSV_UNREADABLE) from None
    answer = {"symbol": text, "ticker": ticker, "rows_imported": rows, "filename": filename, "adjust": adjust, "sorted_by_date": found.sorted,
              "first": first, "last": last, "ignored_columns": found.ignored, "provisional_dates": provisional,
              "check": check.to_dict() if check is not None else None}
    if provisional:
        answer["provisional_note"] = msg("{days} 的行情在导入时还没有收盘确定, 是临时数据, 没有导入; 收盘后再导入这一天",
                                         days=msg("、").join(provisional))
    return answer


@router.delete("/data/cache/{symbol}", summary="删除标的缓存数据")
def delete_cache(symbol: str):
    """Everything stored of an instrument, under each spelling of its code."""
    from backtesting.data import store as stores
    from backtesting.data.symbols import resolve
    store = stores.DataStore()
    try:
        keys = store.stored_symbols(resolve(symbol).store_keys) or [symbol]
    except SymbolError:
        keys = [symbol]                  # a series under a name nobody understands can still be deleted
    return {"deleted_rows": sum(store.delete_symbol(key) for key in keys), "symbol": symbol}


@router.delete("/data/old", summary="删除旧口径的行情")
def delete_old(ticker: Optional[str] = None):
    """The series of Catalog.old: all of them, or those of one ticker."""
    from backtesting.data import store as stores
    from backtesting.data.symbols import resolve
    store = stores.DataStore()
    if ticker is None:
        return {"deleted_rows": store.delete_old_series()}
    try:
        keys = {ticker, *resolve(ticker).store_keys}
    except SymbolError:
        keys = {ticker}
    return {"deleted_rows": sum(store.delete_old_series(key) for key in sorted(keys))}


# ================================================================== #
#  Older routes
# ================================================================== #

@router.get("/data/cache", summary="数据库概览")
def get_cache_stats():
    """Counts and dates, and per cached instrument (additive fields of ``symbol_details``): ``source``
    (the source of its latest download or import, null when the cache predates source records),
    ``fetched_at`` (that download's time, null when unknown), ``complete`` (true when its bars lie inside
    one recorded download interval, false when they do not, null when nothing was recorded) and
    ``adjustments`` (the same per price adjustment, with ``rows``, ``first``, ``last``, ``coverage`` and
    ``sources``; ``DataStore.describe``)."""
    store = _bar_store_for_reading()
    if store is None:                   # the demo keeps no bar cache; a normal one before its first download
        empty = {"symbols": 0, "total_rows": 0, "earliest_date": None, "latest_date": None,
                 "db_path": _demo_bar_path(), "symbol_details": []}
        return {**empty, "kept": False} if _demo() else empty
    stats = store.get_stats()
    symbols = store.get_available_symbols()
    described = {entry["symbol"]: entry for entry in store.describe(symbols)}
    details = []
    for sym in symbols:
        try:
            d_range = store.get_date_range(sym)
            detail = {"symbol": sym, "start_date": d_range[0], "end_date": d_range[1]}
        except Exception:
            detail = {"symbol": sym, "start_date": None, "end_date": None}
        entry = described.get(sym) or {}
        details.append({**detail, "source": entry.get("source"), "fetched_at": entry.get("fetched_at"),
                        "complete": entry.get("complete"), "adjustments": entry.get("adjustments", [])})
    stats["symbol_details"] = details
    return stats


@router.get("/data/symbols", summary="列出所有已缓存标的")
def list_cached_symbols():
    store = _bar_store_for_reading()
    if store is None:
        return {"symbols": []}
    result = []
    for entry in store.describe(store.get_available_symbols()):
        held = entry["adjustments"]
        result.append({"symbol": entry["symbol"], "rows": sum(item["rows"] for item in held),
                       "start_date": min((item["first"] for item in held), default=None), "end_date": max((item["last"] for item in held), default=None)})
    return {"symbols": result}


PREVIEW_COLUMNS = ("open", "high", "low", "close", "volume", "amount", "pct_change", "turnover")


@router.get("/data/preview/{symbol}", summary="预览标的K线数据")
def preview_data(symbol: str, limit: int = 50, offset: int = 0, adjust: Optional[str] = None):
    """The newest days first. ``adjust`` left out: the series that is stored, an imported 前复权 one first. 前复权 and 后复权 are worked out from
    the traded prices. ``available_adjustments``: the stored ones."""
    from backtesting.data.catalogue import adjusted_preview
    from backtesting.data.repository import BarRepository
    from backtesting.data.symbols import resolve
    store = _bar_store_for_reading()
    try:
        held = BarRepository(store=store, loader=object()).available(resolve(symbol)) if store is not None else {}
    except SymbolError:
        held = {}
    available = [value for value in ("qfq", "", "hfq") if value in held]
    adjust = (available[0] if available else "qfq") if adjust is None else adjust.strip().lower().replace("none", "")
    bars = adjusted_preview(store, symbol, adjust) if held and adjust in ("qfq", "", "hfq") else None
    rows = [] if bars is None else bars.iloc[::-1].iloc[min(max(offset, 0), len(bars)):][:min(max(limit, 0), len(bars))]
    data = [] if bars is None else [
        {"date": day.strftime("%Y-%m-%d"), **{name: None if math.isnan(value) else value for name, value in zip(PREVIEW_COLUMNS, values)}}
        for day, *values in zip(rows.index, *(rows[name].tolist() for name in PREVIEW_COLUMNS))]
    return {"symbol": symbol, "adjust": adjust, "available_adjustments": available, "total_rows": 0 if bars is None else len(bars), "data": data}


@router.post("/data/download", summary="下载并缓存股票数据")
def download_data(req: DataDownloadRequest):
    """Downloads [start_date, end_date] of one instrument while the caller waits. Traded prices and events are stored, nothing else.

    Answer: {symbol, rows_saved, start_date, end_date, adjustments: [{adjust: "", label, ok, rows_saved, rows, first, last, last_session,
    up_to_date, error}]}: rows / first / last are what is stored now, last_session the last trading day up to end_date whose close has settled
    (null without a session calendar), up_to_date whether the stored bars reach it; ``error`` with ``ok`` true: the bars are there, the
    dividends and splits are not. A download that failed answers 422 or 502."""
    from backtesting.contracts import ActionsUnavailable, BarsUnavailableError
    from backtesting.data.holding import DayError, window
    from backtesting.data.repository import ONLY_HIS
    from backtesting.data.symbols import INDEX, resolve
    from core.provider_errors import log_failure
    try:
        sym = resolve(req.symbol)         # an unknown form is a 422 before any network call
        first, last = window(req.start_date, req.end_date)
        if not (first and last):
            raise DayError(msg("开始和结束日期都要写，例如 2024-01-31"))
    except (SymbolError, DayError) as e:
        raise HTTPException(status_code=422, detail=msg("数据下载失败: {e}", e=e))
    note = None
    try:
        repo = _repository()
        before = (repo.available(sym).get("") or {"rows": 0})["rows"]
        try:
            if sym.kind == INDEX:
                coverage = repo.load(sym.ticker, first, last, adjust="")[1]
            else:
                coverage = repo.load_market(sym.ticker, first, last, now=_clock()).coverage
            if sym.kind != INDEX and repo.keeps_his(sym):
                note = ONLY_HIS
            elif coverage.offline:
                raise HTTPException(status_code=502, detail=msg("数据下载失败：{why}", why=msg("行情来源没有回答，没有更新；已经存的行情没有变。请稍后再试。")))
        except ActionsUnavailable as exc:
            note = exc.args[0]
        entry = _stored_entry(repo.store, sym, last)
    except HTTPException:
        raise
    except BarsUnavailableError as exc:
        raise HTTPException(status_code=502, detail=msg("数据下载失败：{why}", why=exc.args[0])) from None
    except (SymbolError, DataQualityError) as e:
        raise HTTPException(status_code=422, detail=msg("数据下载失败: {e}", e=e)) from None
    except Exception as e:
        from backtesting.storage import why_not_written
        unwritten = why_not_written(e)
        if unwritten:
            logger.error("[Backtest] a download could not be stored", exc_info=True)
            raise HTTPException(status_code=507, detail=msg("没有存下来：{why}。已经存的行情没有变。", why=unwritten)) from None
        # The class and message of what a library raised go to the log only.
        raise HTTPException(status_code=502, detail=msg("数据下载失败：{why}", why=log_failure(logger, "backtest download", e))) from None
    saved = max((entry["rows"] or 0) - before, 0)
    return {"symbol": req.symbol, "rows_saved": saved, "start_date": req.start_date, "end_date": req.end_date,
            "adjustments": [{"adjust": "", "label": msg("真实价格"), "ok": True, "rows_saved": saved, "error": note, **entry}]}


def _stored_entry(store, sym, end_date: str) -> Dict[str, Any]:
    """What is stored of the traded prices after a download, and whether they reach the last settled session up to end_date."""
    from backtesting.data.repository import BarRepository, last_settled_session
    found = BarRepository(store=store, loader=object()).available(sym).get("")
    try:
        session = last_settled_session(sym.market, end_date, _clock())
    except (TypeError, ValueError):
        session = None
    last = found["last"] if found else None
    return {"rows": found["rows"] if found else None, "first": found["first"] if found else None, "last": last,
            "last_session": session.strftime("%Y-%m-%d") if session is not None else None,
            "up_to_date": (last >= session.strftime("%Y-%m-%d")) if last and session is not None else None}
