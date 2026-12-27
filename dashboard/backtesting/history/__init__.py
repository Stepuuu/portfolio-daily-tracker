"""
回测记录存储 - 独立的回测历史数据库
与通用 memory.json 分离，专门存放每次回测的完整结果

功能:
  - 保存每次回测的完整结果 (策略、参数、统计、反思)
  - 按策略/标的/时间查询历史回测
  - 对比多次回测结果
  - 标记最优参数组合
  - 复现: 保存运行清单 (manifest: 设置、数据哈希、引擎版本) 与完整的每日净值

新增列只用 ALTER TABLE ADD COLUMN 追加 (见 RUN_COLUMNS / TRADE_COLUMNS), 为写入打开时
检查一遍, 对旧数据库幂等. 旧记录的新列为 NULL. 为读取打开 (backtesting.storage.for_reading:
页面的 GET) 时不建表也不迁移: 旧版本 (如 v3.2.1) 的数据库照原样读, 缺的列读作 NULL, 只读的
副本也能读.

没有 result_json 的旧记录 (v3.2.1 及更早) 由 legacy_result 只读地翻译成 RunResult 的形状,
带 legacy 标记 (哪些部分没有), 供打开和导出 (service.BacktestService.find).

页面读取的字段名作为别名一并返回 (旧页面读 primary_symbol / starred_count /
equity_curve / reflection / 教训的 run_date):
  list_runs, compare_runs, get_best_runs, get_all_lessons: primary_symbol (= symbol)
  get_run: primary_symbol, equity_curve (= equity_curve_json), reflection (= reflection_text)
  get_stats: starred_count (= starred_runs)
  get_all_lessons: run_date (该次回测的 run_date)
"""
import json
import sqlite3
import logging
from pathlib import Path
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Tuple
from backtesting.history import attempts as attempts_table, sweeps as sweeps_table
from backtesting.history.attempts import note_attempt, note_attempts  # noqa: F401  (called as history.note_attempt)
from core.texts import msg, texts_of, with_texts

logger = logging.getLogger(__name__)

# Additive columns of backtest_runs: (name, SQL type). Never renamed or removed.
RUN_COLUMNS = (
    ("ticker", "TEXT"),            # canonical EXCH:CODE (symbol keeps the label as entered)
    ("market", "TEXT"),            # CN / HK / US
    ("currency", "TEXT"),
    ("kind", "TEXT"),              # stock / etf
    ("adjust", "TEXT"),
    ("warmup", "INTEGER"),
    ("min_commission", "REAL"),
    ("lot_size", "INTEGER"),       # explicit lot override, NULL = market rule
    ("fees_json", "TEXT"),         # commission settings, slippage, fee schedule version
    ("data_sha256", "TEXT"),
    ("engine_version", "TEXT"),
    ("manifest_json", "TEXT"),     # everything a rerun needs
    ("result_json", "TEXT"),       # the full RunResult (daily equity, fills, round trips ...)
    ("headline_zh", "TEXT"),
    ("caveats_json", "TEXT"),
    ("preset", "TEXT"),
    ("period_preset", "TEXT"),
    ("source", "TEXT"),            # data source of the traded bars
    ("closed_trades", "INTEGER"),
    ("payoff_ratio", "REAL"),
    ("rerun_of", "TEXT"),
    ("first_date", "TEXT"),        # the first and last bar the run used (start_date/end_date: as requested)
    ("last_date", "TEXT"),
    ("strategy_id", "TEXT"),       # the id a run was started with: a preset, a built-in strategy, custom:<file>
    # What the list shows (HistoryRow3 of the pages contract), so that it never opens result_json:
    ("title", "TEXT"),             # 贵州茅台 · 双均线 10/30
    ("params_text", "TEXT"),       # 快线天数 10 日 · 慢线天数 30 日
    ("row_texts", "TEXT"),         # how both were made, so that they can be translated
    ("spark", "TEXT"),             # net value / capital, at most 40 points
    ("trust", "TEXT"),             # the verdict of the checks
    ("many_tries", "INTEGER"),     # 1: the check of the tries says that there were many
    ("excess", "REAL"),            # total return less that of holding
    ("source_sha256", "TEXT"),     # of the text of an own strategy
    ("run_key", "TEXT"),           # the same for two runs of one text, parameters, stock, period and settings; NULL: never replaced
)
TRADE_COLUMNS = (
    ("fees_json", "TEXT"),
    ("reason", "TEXT"),
)
# In a JSON column: how the texts of its value were made, so that they can be translated (core.texts.texts_of). The
# value itself holds the Chinese; get_run puts both together again and never hands the key out.
TEXTS = "_texts"
# New JSON columns are returned parsed under these names (the raw *_json key is dropped).
_JSON_ALIASES = {"manifest_json": "manifest", "result_json": "result", "caveats_json": "caveats", "fees_json": "fees"}


def _finite(value):
    """The value with NaN and infinities replaced by None (stored JSON stays valid JSON)."""
    if isinstance(value, float):
        return value if value == value and value not in (float("inf"), float("-inf")) else None
    if isinstance(value, dict):
        return {key: _finite(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite(item) for item in value]
    return value


def _json(value) -> Optional[str]:
    if value is None:
        return None
    return json.dumps(_finite(value), ensure_ascii=False, allow_nan=False, default=str)


def _with_texts(value: Dict[str, Any]) -> Dict[str, Any]:
    # The arrays of the days hold numbers only: walking through them would take longer than all the rest.
    series = value.get("series")
    texts = texts_of({**value, "series": {"indicators": [{**line, "values": None} for line in series["indicators"]], "end_note": series.get("end_note")}}
                     if series else value)
    return {**value, TEXTS: texts} if texts else value


def moment(value) -> Optional[str]:
    """A stored time (this computer's clock) as ISO 8601 with its offset; what is no time stays as it is."""
    if not value:
        return None
    try:
        when = datetime.fromisoformat(str(value))
    except ValueError:
        return str(value)
    return (when if when.tzinfo else when.astimezone()).isoformat(timespec="seconds")


def _period(preset: Optional[str], first: Optional[str], last: Optional[str]) -> Optional[str]:
    """"3y", or the days of a run whose period was typed."""
    if preset and preset != "custom":
        return preset
    return msg("{first} 至 {last}", first=first, last=last) if first and last else None


def _strategy_id(manifest: str) -> Optional[str]:
    """The id of the strategy in a stored manifest; None when it cannot be read."""
    try:
        found = ((json.loads(manifest).get("spec") or {}).get("strategy") or {}).get("id")
    except (ValueError, AttributeError):
        return None
    return found if isinstance(found, str) else None


def _row_columns(result: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """The columns of the list, from a finished result."""
    out = dict.fromkeys(("title", "params_text", "row_texts", "spark", "trust", "many_tries", "excess", "source_sha256"))
    if not result or result.get("schema") != 3:
        return out
    from backtesting.analyzer.measures import compared, spark
    from backtesting.run_settings import params_text, title_of
    facts, core, series = result["facts"], result["core"], result["series"]
    words = {"title": title_of(facts.get("name"), facts["ticker"], facts["strategy"]["name"], result["settings"]), "params_text": params_text(result["settings"])}
    own, hold = core["strategy"]["total_return"], (compared(core) or {}).get("total_return")
    values = [value for value in series["equity"] if value is not None]
    if values and facts.get("final_value") is not None:
        values[-1] = facts["final_value"]
    out.update(words, row_texts=_json(texts_of(words)) if texts_of(words) else None, spark=_json(spark(values, series["capital"])),
               trust=(result.get("trust") or {}).get("verdict"), many_tries=_many_tries(result), excess=None if own is None or hold is None else round(own - hold, 6),
               source_sha256=result.get("source_sha256"))
    return out


def _many_tries(result: Dict[str, Any]) -> int:
    checks = (result.get("trust") or {}).get("checks") or ()
    return int(any(check.get("id") == "tries" and check.get("remark") == "many_tries" for check in checks))


def _canonical(symbol: str) -> Optional[str]:
    try:
        from backtesting.data.symbols import resolve
        return resolve(symbol).ticker
    except Exception:
        return None


#: The orders of the list: the one asked for -> its column. A run without a value comes last.
SORTS = {"-created": "run_date DESC", "-return": "total_return DESC", "-excess": "excess DESC", "-sharpe": "sharpe_ratio DESC",
         "drawdown": "max_drawdown DESC"}


def _listed(row: Dict[str, Any]) -> Dict[str, Any]:
    """A row of the list. A run saved before its columns existed gets what its older columns say; what they do not is null."""
    from backtesting.reruns import engine_generation
    parameters, alpha, texts = row.pop("strategy_params", None), row.pop("alpha", None), row.pop("row_texts", None)
    legacy = engine_generation({"engine_version": row["engine_version"]}) < 3
    if texts:
        try:
            words = with_texts({"title": row["title"], "params_text": row["params_text"]}, json.loads(texts))
        except (ValueError, TypeError):
            words = {}
        row.update(words)
    if row["title"] is None:
        from backtesting.saved_texts import strategy_text
        numbers = _older_params(row, parameters)
        row["title"] = msg(" · ").join([str(row["ticker"] or row["symbol"]).split(":", 1)[-1], strategy_text(row["strategy_name"], row["preset"])])
        row["params_text"] = msg(" · ").join(numbers) if numbers else ""
        if row["excess"] is None and row["engine_version"]:          # v3.2.1 wrote 0 where it had none
            row["excess"] = alpha
    try:
        row["spark"] = json.loads(row["spark"]) if row["spark"] else None
    except ValueError:
        row["spark"] = None
    row.update(primary_symbol=row["symbol"], starred=bool(row["starred"]), sharpe=row["sharpe_ratio"] if row["engine_version"] else None, era="legacy" if legacy else "current",
               trust="bad" if legacy else row["trust"], many_tries=bool(row["many_tries"]), created_at=moment(row["created_at"] or row["run_date"]))
    return row


def _older_params(row: Dict[str, Any], stored: Optional[str]) -> List[str]:
    """均线天数 20 日 ...: the numbers of an older run, from its column of parameters."""
    from backtesting.run_settings import value_text
    from backtesting.strategies import listing
    try:
        values = json.loads(stored) if stored else {}
    except ValueError:
        return []
    if not isinstance(values, dict):
        return []
    rule = values.get("spec") if isinstance(values.get("spec"), dict) else None
    values = (rule.get("params") or {}) if rule is not None else listing.to_people(row["strategy_id"], values)
    form = listing.params_of(preset=row["preset"]) if row["preset"] else listing.params_of(strategy=row["strategy_id"] or "")
    known = {param["key"]: param for param in form or ()}
    return [msg("{label} {text}", label=known[key]["label"], text=value_text(known[key], value)) if key in known else f"{key} {value}"
            for key, value in values.items() if isinstance(value, (int, float, str))][:6]


#: Records that were deleted, by a later run of the same settings (``successor``) or by the owner (NULL): their addresses are still about.
GONE_TABLE = "CREATE TABLE IF NOT EXISTS gone_runs (run_id TEXT PRIMARY KEY, successor TEXT) WITHOUT ROWID"


class BacktestHistoryStore:
    """
    回测历史记录存储（独立 SQLite 数据库）

    表结构:
      - backtest_runs:      每次回测的基本信息与统计
      - backtest_trades:    每次回测的交易明细
      - backtest_lessons:   每次回测的反思教训
      - backtest_tags:      运行标签 (用于分组比较)
    """

    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            # dashboard/data, TRACKER_BACKTEST_DIR, or the demo's own directory (see storage.py)
            from backtesting.storage import history_db_path
            db_path = history_db_path()
        self.db_path = db_path
        # Constructed for reading (backtesting.storage.for_reading) before the first run was saved: every
        # read answers empty and the database is not created.
        from backtesting.storage import absent_for_reading, reading
        self.absent = absent_for_reading(db_path)
        # Constructed for reading, an existing database is read as it is: never created, migrated or
        # otherwise written (an older version's file, a read-only copy). Missing columns read as NULL.
        self.reading = reading()
        if self.absent or self.reading:
            return
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS backtest_runs (
                    run_id          TEXT PRIMARY KEY,
                    run_date        TEXT NOT NULL,
                    strategy_name   TEXT NOT NULL,
                    strategy_class  TEXT,
                    strategy_params TEXT,
                    symbol          TEXT NOT NULL,
                    start_date      TEXT,
                    end_date        TEXT,
                    initial_cash    REAL,
                    final_value     REAL,
                    total_return    REAL,
                    annualized_return REAL,
                    benchmark_return REAL,
                    alpha           REAL,
                    sharpe_ratio    REAL,
                    sortino_ratio   REAL,
                    calmar_ratio    REAL,
                    max_drawdown    REAL,
                    max_drawdown_duration INTEGER,
                    volatility      REAL,
                    var_95          REAL,
                    total_trades    INTEGER,
                    win_rate        REAL,
                    profit_factor   REAL,
                    avg_profit      REAL,
                    avg_loss        REAL,
                    max_single_profit REAL,
                    max_single_loss REAL,
                    -- 经纪商参数
                    commission_buy  REAL,
                    commission_sell REAL,
                    slippage_pct    REAL,
                    -- 反思
                    reflection_text TEXT,
                    -- 净值曲线（JSON数组）
                    equity_curve_json TEXT,
                    -- 摘要
                    summary_text    TEXT,
                    -- 元数据
                    tags            TEXT DEFAULT '[]',
                    notes           TEXT DEFAULT '',
                    starred         INTEGER DEFAULT 0,
                    created_at      TEXT DEFAULT (datetime('now','localtime'))
                );

                CREATE TABLE IF NOT EXISTS backtest_trades (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id          TEXT NOT NULL,
                    trade_date      TEXT,
                    symbol          TEXT,
                    direction       TEXT,
                    quantity        REAL,
                    price           REAL,
                    commission      REAL,
                    pnl             REAL,
                    FOREIGN KEY (run_id) REFERENCES backtest_runs(run_id)
                );

                CREATE TABLE IF NOT EXISTS backtest_lessons (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id          TEXT NOT NULL,
                    lesson_type     TEXT DEFAULT 'backtest',
                    description     TEXT,
                    lesson          TEXT,
                    created_at      TEXT DEFAULT (datetime('now','localtime')),
                    FOREIGN KEY (run_id) REFERENCES backtest_runs(run_id)
                );

                CREATE INDEX IF NOT EXISTS idx_runs_strategy ON backtest_runs(strategy_name);
                CREATE INDEX IF NOT EXISTS idx_runs_symbol ON backtest_runs(symbol);
                CREATE INDEX IF NOT EXISTS idx_runs_date ON backtest_runs(run_date);
                CREATE INDEX IF NOT EXISTS idx_trades_run ON backtest_trades(run_id);
                CREATE INDEX IF NOT EXISTS idx_lessons_run ON backtest_lessons(run_id);
            """)
            self._migrate(conn)
        logger.debug("[BacktestHistory] 数据库初始化完成")

    @staticmethod
    def _columns(conn, table: str = "backtest_runs") -> set:
        return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}

    @staticmethod
    def _select(names, existing: set, prefix: str = "") -> str:
        """The column list `names`, a column this database does not have (an older version's) as NULL."""
        return ", ".join(f"{prefix}{name}" if name in existing else f"NULL AS {name}" for name in names)

    @staticmethod
    def _migrate(conn) -> None:
        """Add the columns this version needs; a no-op when they exist. One at a time: two that open the file of an older version together
        must not both add them."""
        conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        added = set()
        for table, columns in (("backtest_runs", RUN_COLUMNS), ("backtest_trades", TRADE_COLUMNS)):
            existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
            for name, sql_type in columns:
                if name not in existing:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}")
                    added.add(name)
        if "strategy_id" in added:                 # what earlier versions wrote into the manifest only
            for run_id, manifest in conn.execute("SELECT run_id, manifest_json FROM backtest_runs WHERE manifest_json IS NOT NULL").fetchall():
                conn.execute("UPDATE backtest_runs SET strategy_id = ? WHERE run_id = ?", (_strategy_id(manifest), run_id))
        conn.execute("CREATE INDEX IF NOT EXISTS idx_runs_ticker ON backtest_runs(ticker)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_runs_key ON backtest_runs(run_key)")
        conn.execute(attempts_table.TABLE)
        conn.execute(GONE_TABLE)
        conn.execute(sweeps_table.TABLE)

    # ------------------------------------------------------------------ #
    #  保存回测
    # ------------------------------------------------------------------ #

    def save_run(
        self,
        result_dict: Dict[str, Any],
        reflection: Optional[Dict] = None,
        equity_curve: Optional[List] = None,
        trades: Optional[List] = None,
        broker_config: Optional[Dict] = None,
        tags: Optional[List[str]] = None,
        notes: str = "",
        manifest: Optional[Dict[str, Any]] = None,
        result: Optional[Dict[str, Any]] = None,
        run_key: Optional[str] = None,
    ) -> str:
        """
        保存一次回测的完整结果。
        返回 run_id。run_key: 见 RUN_COLUMNS; drop_older 按它找同一个回测的旧记录.

        equity_curve 按原样保存 (每日一点, 不抽样). manifest 是复现所需的运行清单
        (service.RunResult["manifest"]), result 是完整的 RunResult; 二者可省略
        (旧调用方式), 对应的新列为 NULL.
        """
        run_id = result_dict.get("run_id", datetime.now().strftime("%Y%m%d%H%M%S"))
        manifest = manifest or {}
        spec = manifest.get("spec") or {}
        facts = (result or {}).get("facts") or {}
        fees = {key: (broker_config or {}).get(key) for key in
                ("commission_buy", "commission_sell", "min_commission", "slippage_pct", "lot_size")}
        fees.update({key: broker_config[key] for key in ("cost_model", "cost_times") if (broker_config or {}).get(key) is not None})
        fees["fee_schedule_version"] = manifest.get("fee_schedule_version")
        listed = _row_columns(result)

        with sqlite3.connect(self.db_path) as conn:
            self._migrate(conn)
            conn.execute("""
                INSERT OR REPLACE INTO backtest_runs (
                    run_id, run_date, strategy_name, strategy_class, strategy_params,
                    symbol, start_date, end_date,
                    initial_cash, final_value, total_return, annualized_return,
                    benchmark_return, alpha,
                    sharpe_ratio, sortino_ratio, calmar_ratio,
                    max_drawdown, max_drawdown_duration, volatility, var_95,
                    total_trades, win_rate, profit_factor,
                    avg_profit, avg_loss, max_single_profit, max_single_loss,
                    commission_buy, commission_sell, slippage_pct,
                    reflection_text, equity_curve_json, summary_text,
                    tags, notes,
                    ticker, market, currency, kind, adjust, warmup, min_commission, lot_size,
                    fees_json, data_sha256, engine_version, manifest_json, result_json,
                    headline_zh, caveats_json, preset, period_preset, source,
                    closed_trades, payoff_ratio, rerun_of, first_date, last_date, strategy_id,
                    title, params_text, row_texts, spark, trust, many_tries, excess, source_sha256, run_key
                ) VALUES (
                    ?, ?, ?, ?, ?,
                    ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?,
                    ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?,
                    ?, ?, ?,
                    ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
            """, (
                run_id,
                result_dict.get("run_date", datetime.now().isoformat()),
                result_dict.get("strategy_name", ""),
                result_dict.get("strategy_class", ""),
                json.dumps(result_dict.get("strategy_params", {}), ensure_ascii=False, default=str),
                result_dict.get("primary_symbol", result_dict.get("symbol", "")),
                result_dict.get("start_date", ""),
                result_dict.get("end_date", ""),
                result_dict.get("initial_cash", 0),
                result_dict.get("final_value", 0),
                result_dict.get("total_return", 0),
                result_dict.get("annualized_return", 0),
                result_dict.get("benchmark_return", 0),
                result_dict.get("alpha", 0),
                result_dict.get("sharpe_ratio", 0),
                result_dict.get("sortino_ratio", 0),
                result_dict.get("calmar_ratio", 0),
                result_dict.get("max_drawdown", 0),
                result_dict.get("max_drawdown_duration", 0),
                result_dict.get("volatility", 0),
                result_dict.get("var_95", 0),
                result_dict.get("total_trades", 0),
                result_dict.get("win_rate", 0),
                result_dict.get("profit_factor", 0),
                result_dict.get("avg_profit", 0),
                result_dict.get("avg_loss", 0),
                result_dict.get("max_single_profit", 0),
                result_dict.get("max_single_loss", 0),
                broker_config.get("commission_buy", 0.0003) if broker_config else 0.0003,
                broker_config.get("commission_sell", 0.0013) if broker_config else 0.0013,
                broker_config.get("slippage_pct", 0.0002) if broker_config else 0.0002,
                json.dumps(_with_texts(reflection), ensure_ascii=False) if reflection else None,
                json.dumps(equity_curve, ensure_ascii=False) if equity_curve else None,
                result_dict.get("summary", ""),
                json.dumps(tags or [], ensure_ascii=False),
                notes,
                result_dict.get("ticker") or facts.get("ticker") or spec.get("ticker"),
                facts.get("market") or spec.get("market"),
                facts.get("currency") or spec.get("currency"),
                facts.get("kind") or spec.get("kind"),
                spec.get("adjust", result_dict.get("adjust")),
                spec.get("warmup"),
                (broker_config or {}).get("min_commission"),
                (broker_config or {}).get("lot_size"),
                _json(fees),
                manifest.get("data_sha256"),
                manifest.get("engine_version", result_dict.get("engine_version")),
                _json(manifest) if manifest else None,
                _json(_with_texts(result)) if result else None,
                (result or {}).get("headline_zh") or result_dict.get("headline_zh"),
                _json(result_dict.get("caveats")),
                (spec.get("preset") or {}).get("id") if isinstance(spec.get("preset"), dict) else None,
                (spec.get("period") or {}).get("preset") if isinstance(spec.get("period"), dict) else None,
                facts.get("source"),
                result_dict.get("closed_trades"),
                result_dict.get("payoff_ratio"),
                manifest.get("rerun_of"),
                facts.get("first_date"),
                facts.get("last_date"),
                (spec.get("strategy") or {}).get("id") if isinstance(spec.get("strategy"), dict) else None,
                *listed.values(), run_key,
            ))

            # 保存交易明细
            if trades:
                for t in trades:
                    conn.execute("""
                        INSERT INTO backtest_trades (run_id, trade_date, symbol, direction, quantity, price,
                                                     commission, pnl, fees_json, reason)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        run_id,
                        t.get("date", ""),
                        t.get("symbol", ""),
                        t.get("direction", ""),
                        t.get("quantity", 0),
                        t.get("price", 0),
                        t.get("commission", 0),
                        t.get("pnl", 0),
                        _json(t.get("fees")),
                        t.get("reason"),
                    ))

            # 保存教训
            if reflection and reflection.get("lessons"):
                self._insert_lessons(conn, run_id, result_dict.get("strategy_name", ""),
                                     result_dict.get("primary_symbol", ""), reflection["lessons"])

            conn.commit()

        logger.info(f"[BacktestHistory] 保存回测记录 run_id={run_id}")
        return run_id

    def drop_older(self, run_id: str, keep: Iterable[str] = ()) -> List[str]:
        """Delete the records of the same run (``run_key``) that are older than ``run_id``, but none with a star or a note and none of
        ``keep``: one record for one text, parameters, stock, period and settings. The ids that are gone."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("BEGIN IMMEDIATE")
            own = conn.execute("SELECT rowid, run_key FROM backtest_runs WHERE run_id = ?", (run_id,)).fetchone()
            if own is None or own[1] is None:
                return []
            older = [row[0] for row in conn.execute(
                "SELECT run_id FROM backtest_runs WHERE run_key = ? AND rowid < ? AND COALESCE(starred, 0) = 0 AND TRIM(COALESCE(notes, '')) = ''",
                (own[1], own[0]))]
            gone = [old for old in older if old not in set(keep)]
            for table in ("backtest_trades", "backtest_lessons", "backtest_runs"):
                conn.executemany(f"DELETE FROM {table} WHERE run_id = ?", [(old,) for old in gone])
            self._note_gone(conn, gone, run_id)
        return gone

    @staticmethod
    def _note_gone(conn, gone: Iterable[str], successor: Optional[str]) -> None:
        """Keep of deleted records that they were there, and which one took their place; what led to them leads to that one now."""
        conn.executemany("UPDATE gone_runs SET successor = ? WHERE successor = ?", [(successor, old) for old in gone])
        conn.executemany("INSERT OR REPLACE INTO gone_runs (run_id, successor) VALUES (?, ?)", [(old, successor) for old in gone])

    def fate(self, run_id: str) -> Optional[Dict[str, Any]]:
        """{replaced_by: the record that took the place of this one, None when it was deleted}; None: no such record is known to have been here."""
        if self.absent:
            return None
        with sqlite3.connect(self.db_path) as conn:
            try:
                row = conn.execute("SELECT successor FROM gone_runs WHERE run_id = ?", (run_id,)).fetchone()
            except sqlite3.OperationalError:             # the file of an earlier version, which is only read
                return None
        return None if row is None else {"replaced_by": row[0]}

    @staticmethod
    def _insert_lessons(conn, run_id: str, strategy_name: str, symbol: str, lessons) -> None:
        for lesson in lessons:
            conn.execute("""
                INSERT INTO backtest_lessons (run_id, lesson_type, description, lesson)
                VALUES (?, ?, ?, ?)
            """, (run_id, "backtest", f"{strategy_name} @ {symbol}", lesson))

    def update_result(self, run_id: str, result: Dict[str, Any]) -> bool:
        """The result of a saved run once its checks are done. Its star, its notes and its reading stay; a run deleted since stays deleted."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("UPDATE backtest_runs SET result_json = ?, trust = ?, many_tries = ? WHERE run_id = ?",
                                  (_json(_with_texts(result)), (result.get("trust") or {}).get("verdict"), _many_tries(result), run_id))
            conn.commit()
        return cursor.rowcount > 0

    def update_reflection(self, run_id: str, reflection: Dict[str, Any]) -> bool:
        """Store a reflection made after the run was saved (replaces earlier lessons)."""
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute("SELECT strategy_name, symbol FROM backtest_runs WHERE run_id = ?",
                               (run_id,)).fetchone()
            if row is None:
                return False
            conn.execute("UPDATE backtest_runs SET reflection_text = ? WHERE run_id = ?",
                         (json.dumps(_with_texts(reflection), ensure_ascii=False), run_id))
            conn.execute("DELETE FROM backtest_lessons WHERE run_id = ?", (run_id,))
            self._insert_lessons(conn, run_id, row[0], row[1], reflection.get("lessons") or [])
            conn.commit()
        return True

    # ------------------------------------------------------------------ #
    #  查询接口
    # ------------------------------------------------------------------ #

    def _filtered(self, conn, *, q=None, ticker=None, strategy=None, starred=False, strategy_name=None, symbol=None, era=None) -> Tuple[str, List[Any]]:
        """(WHERE ..., its values) of a search in the list."""
        existing, conditions, values = self._columns(conn), [], []

        def any_of(names, compare: str, value: Any) -> None:
            known = [name for name in names if name in existing]
            conditions.append("(" + " OR ".join(f"{name} {compare} ?" + (r" ESCAPE '\'" if compare == "LIKE" else "") for name in known) + ")" if known else "0")
            values.extend([value] * len(known))

        like = lambda text: "%" + str(text).replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%"           # noqa: E731
        if strategy_name:
            any_of(["strategy_name"], "LIKE", like(strategy_name))
        for word in str(q or "").split():
            any_of(["title", "strategy_name", "symbol", "ticker", "params_text", "notes"], "LIKE", like(word))
        for name in (symbol, ticker):
            if name:
                if "ticker" in existing:
                    conditions.append("(symbol = ? OR ticker = ?)")
                    values.extend([name, _canonical(name) or name])
                else:
                    conditions.append("symbol = ?")
                    values.append(name)
        if strategy:
            conditions.append("(" + " OR ".join([*(f"{name} = ?" for name in ("strategy_id", "preset") if name in existing),
                                                  *(["strategy_id LIKE ?"] if "strategy_id" in existing else []), "strategy_name LIKE ?"]) + ")")
            values.extend([strategy] * sum(name in existing for name in ("strategy_id", "preset")))
            values.extend([f"{strategy}:%"] if "strategy_id" in existing else [])
            values.append(f"%{strategy}%")
        if starred:
            conditions.append("starred = 1")
        if era in ("legacy", "current"):
            conditions.append(("" if era == "legacy" else "NOT ") + self._legacy(existing))
        return f"WHERE {' AND '.join(conditions)}" if conditions else "", values

    @staticmethod
    def _legacy(existing) -> str:
        """The condition of a run of an older version, as ``era`` in ``_listed`` says it (reruns.engine_generation below 3)."""
        return "(engine_version IS NULL OR CAST(engine_version AS INTEGER) < 3)" if "engine_version" in existing else "(1)"

    def facets(self) -> Dict[str, Any]:
        """What the lists over the records offer, counted over all of them: stocks and methods, most runs first, starred and older runs."""
        out: Dict[str, Any] = {"tickers": [], "strategies": [], "starred": 0, "legacy": 0}
        if self.absent:
            return out
        with sqlite3.connect(self.db_path) as conn:
            existing = self._columns(conn)
            if "ticker" in existing:
                out["tickers"] = [{"ticker": ticker, "name": None, "runs": runs} for ticker, runs in conn.execute(
                    "SELECT ticker, COUNT(*) FROM backtest_runs WHERE ticker IS NOT NULL GROUP BY ticker ORDER BY COUNT(*) DESC, ticker")]
            ids = [name for name in ("strategy_id", "preset") if name in existing]
            if ids:
                # The newest name of a method: an own strategy can be renamed.
                out["strategies"] = [{"id": key, "name": name, "runs": runs} for key, name, runs, _ in conn.execute(
                    f"SELECT COALESCE({', '.join([*ids, 'NULL'])}) AS id, strategy_name, COUNT(*), MAX(run_date) FROM backtest_runs WHERE id IS NOT NULL "
                    "GROUP BY id ORDER BY COUNT(*) DESC, id")]
            out["starred"], out["legacy"] = (conn.execute(f"SELECT COUNT(*) FROM backtest_runs WHERE {what}").fetchone()[0] for what in ("starred = 1", self._legacy(existing)))
        return out

    def list_runs(
        self,
        strategy_name: Optional[str] = None,
        symbol: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
        order_by: str = "run_date DESC",
        *,
        q: Optional[str] = None,
        ticker: Optional[str] = None,
        strategy: Optional[str] = None,
        starred: bool = False,
        sort: Optional[str] = None,
        era: Optional[str] = None,
    ) -> List[Dict]:
        """The rows of the list (HistoryRow3 of the pages contract), newest first; no result is opened.

        symbol      as it was typed at the time, or the canonical code; ticker the same
        strategy    the id a run was started with, a file with all its classes, or a part of the name
        q           words that are all found in the title, the strategy, the code, the parameters or the notes
        era         "legacy": only runs of an older version, "current": only the others
        sort        one of SORTS; ``order_by`` is the older way to say it"""
        if self.absent:
            return []
        # Nothing of a request reaches the statement but through these two lists.
        allowed_order_columns = [
            "run_date DESC", "run_date ASC", "total_return DESC",
            "annualized_return DESC", "sharpe_ratio DESC"
        ]
        if order_by not in allowed_order_columns:
            order_by = "run_date DESC"
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            existing = self._columns(conn)
            where, params = self._filtered(conn, q=q, ticker=ticker, strategy=strategy, starred=starred, strategy_name=strategy_name, symbol=symbol, era=era)
            if sort in SORTS:
                column = SORTS[sort].split()[0]
                order_by = f"{SORTS[sort]}, run_date DESC" if column in existing else "run_date DESC"
            listed = self._select((
                "run_id", "run_date", "strategy_name", "symbol", "initial_cash", "final_value", "total_return",
                "annualized_return", "sharpe_ratio", "max_drawdown", "total_trades", "win_rate", "profit_factor",
                "tags", "notes", "starred", "ticker", "market", "currency", "adjust", "start_date", "end_date",
                "headline_zh", "preset", "period_preset", "closed_trades", "data_sha256", "engine_version",
                "rerun_of", "first_date", "last_date", "created_at", "strategy_id", "title", "params_text", "row_texts", "spark", "trust", "many_tries", "excess",
                "source_sha256", "alpha", "strategy_params"), existing)
            rows = conn.execute(f"""
                SELECT {listed}
                FROM backtest_runs
                {where}
                ORDER BY {order_by}, rowid DESC
                LIMIT ? OFFSET ?
            """, params + [limit, offset]).fetchall()
        return [_listed(dict(row)) for row in rows]

    def manifests(self, run_ids: Iterable[str]) -> Dict[str, Optional[str]]:
        """{run id: its manifest, as the JSON that is stored}."""
        run_ids = list(run_ids)
        if self.absent or not run_ids:
            return {}
        with sqlite3.connect(self.db_path) as conn:
            if "manifest_json" not in self._columns(conn):
                return dict.fromkeys(run_ids)
            return dict(conn.execute(f"SELECT run_id, manifest_json FROM backtest_runs WHERE run_id IN ({','.join('?' * len(run_ids))})", run_ids).fetchall())

    def count_runs(self, **filters: Any) -> int:
        """How many runs a search finds (the filters of list_runs)."""
        if self.absent:
            return 0
        with sqlite3.connect(self.db_path) as conn:
            where, params = self._filtered(conn, **filters)
            return conn.execute(f"SELECT COUNT(*) FROM backtest_runs {where}", params).fetchone()[0]

    def get_run(self, run_id: str) -> Optional[Dict]:
        """获取单次回测完整结果"""
        from backtesting.saved_texts import told_result
        if self.absent:
            return None
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM backtest_runs WHERE run_id = ?", (run_id,)
            ).fetchone()

            if not row:
                return None

            result = dict(row)

            # 解析JSON字段
            for field in ["strategy_params", "equity_curve_json", "reflection_text", "tags"]:
                if result.get(field):
                    try:
                        result[field] = json.loads(result[field])
                    except (json.JSONDecodeError, TypeError):
                        pass
            for field, alias in _JSON_ALIASES.items():
                raw = result.pop(field, None)
                try:
                    result[alias] = json.loads(raw) if raw else None
                except (json.JSONDecodeError, TypeError):
                    result[alias] = None
            if isinstance(result["result"], dict):
                texts = result["result"].pop(TEXTS, None)
                result["result"] = with_texts(result["result"], texts) if texts else told_result(result["result"])
            if isinstance(result.get("reflection_text"), dict):
                texts = result["reflection_text"].pop(TEXTS, None)
                result["reflection_text"] = with_texts(result["reflection_text"], texts)
            # Field names the history page reads.
            result["primary_symbol"] = result.get("symbol")
            if result.get("equity_curve_json") is None and (result["result"] or {}).get("series"):
                from backtesting.page_result import net_rows       # the daily net value is in the result, once
                result["equity_curve_json"] = net_rows(result["result"])
            result["equity_curve"] = result.get("equity_curve_json")
            for name in ("row_texts", "spark"):
                result.pop(name, None)
            result["reflection"] = result.get("reflection_text")

            # 加载交易明细
            trades = conn.execute(
                "SELECT * FROM backtest_trades WHERE run_id = ? ORDER BY trade_date",
                (run_id,)
            ).fetchall()
            result["trades"] = []
            for t in trades:
                trade = dict(t)
                raw = trade.pop("fees_json", None)
                try:
                    trade["fees"] = json.loads(raw) if raw else None
                except (json.JSONDecodeError, TypeError):
                    trade["fees"] = None
                result["trades"].append(trade)

            # 加载教训
            lessons = conn.execute(
                "SELECT * FROM backtest_lessons WHERE run_id = ?", (run_id,)
            ).fetchall()
            result["lessons"] = [dict(l) for l in lessons]

        return result

    def delete_run(self, run_id: str) -> bool:
        """删除一次回测记录"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM backtest_trades WHERE run_id = ?", (run_id,))
            conn.execute("DELETE FROM backtest_lessons WHERE run_id = ?", (run_id,))
            cursor = conn.execute("DELETE FROM backtest_runs WHERE run_id = ?", (run_id,))
            if cursor.rowcount > 0:
                self._note_gone(conn, [run_id], None)
            conn.commit()
        return cursor.rowcount > 0

    def has_run(self, run_id: str) -> bool:
        if self.absent:
            return False
        with sqlite3.connect(self.db_path) as conn:
            return conn.execute("SELECT 1 FROM backtest_runs WHERE run_id = ?", (run_id,)).fetchone() is not None

    def toggle_star(self, run_id: str) -> bool:
        """切换收藏标记"""
        with sqlite3.connect(self.db_path) as conn:
            current = conn.execute(
                "SELECT starred FROM backtest_runs WHERE run_id = ?", (run_id,)
            ).fetchone()
            if not current:
                return False
            new_val = 0 if current[0] else 1
            conn.execute(
                "UPDATE backtest_runs SET starred = ? WHERE run_id = ?",
                (new_val, run_id)
            )
            conn.commit()
        return bool(new_val)

    def update_notes(self, run_id: str, notes: str):
        """更新回测备注"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "UPDATE backtest_runs SET notes = ? WHERE run_id = ?",
                (notes, run_id)
            )
            conn.commit()

    def compare_runs(self, run_ids: List[str]) -> List[Dict]:
        """对比多次回测结果"""
        if self.absent:
            return []
        results = []
        for rid in run_ids:
            run = self.get_run(rid)
            if run:
                results.append({
                    "run_id": run["run_id"],
                    "run_date": run["run_date"],
                    "strategy_name": run["strategy_name"],
                    "symbol": run["symbol"],
                    "primary_symbol": run["symbol"],
                    "ticker": run.get("ticker"),
                    "strategy_params": run.get("strategy_params", {}),
                    "total_return": run["total_return"],
                    "annualized_return": run["annualized_return"],
                    "sharpe_ratio": run["sharpe_ratio"],
                    "max_drawdown": run["max_drawdown"],
                    "win_rate": run["win_rate"],
                    "profit_factor": run["profit_factor"],
                    "total_trades": run["total_trades"],
                    "closed_trades": run.get("closed_trades"),
                    "start_date": run.get("start_date"),
                    "end_date": run.get("end_date"),
                    "first_date": run.get("first_date"),
                    "last_date": run.get("last_date"),
                    "adjust": run.get("adjust"),
                    "data_sha256": run.get("data_sha256"),
                })
        return results

    def get_best_runs(
        self,
        strategy_name: Optional[str] = None,
        symbol: Optional[str] = None,
        metric: str = "sharpe_ratio",
        top_n: int = 10,
    ) -> List[Dict]:
        """获取最优参数组合排行"""
        if self.absent:
            return []
        conditions = ["total_trades > 5"]  # 至少5笔交易才有统计意义
        params = []
        if strategy_name:
            conditions.append("strategy_name LIKE ?")
            params.append(f"%{strategy_name}%")

        # 防 SQL 注入: 白名单校验 metric
        allowed_metrics = [
            "total_return", "annualized_return", "sharpe_ratio",
            "sortino_ratio", "calmar_ratio", "profit_factor", "win_rate"
        ]
        if metric not in allowed_metrics:
            metric = "sharpe_ratio"

        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            existing = self._columns(conn)
            if symbol:
                if "ticker" in existing:
                    conditions.append("(symbol = ? OR ticker = ?)")
                    params.extend([symbol, _canonical(symbol) or symbol])
                else:
                    conditions.append("symbol = ?")
                    params.append(symbol)
            where = f"WHERE {' AND '.join(conditions)}"
            ticker = "ticker" if "ticker" in existing else "NULL AS ticker"
            rows = conn.execute(f"""
                SELECT run_id, run_date, strategy_name, symbol, strategy_params,
                       total_return, annualized_return, sharpe_ratio, max_drawdown,
                       win_rate, profit_factor, total_trades, {ticker}
                FROM backtest_runs
                {where}
                ORDER BY {metric} DESC
                LIMIT ?
            """, params + [top_n]).fetchall()

        results = []
        for row in rows:
            d = dict(row)
            d["primary_symbol"] = d["symbol"]
            if d.get("strategy_params"):
                try:
                    d["strategy_params"] = json.loads(d["strategy_params"])
                except (json.JSONDecodeError, TypeError):
                    pass
            results.append(d)
        return results

    def runs_by_ticker(self) -> Dict[str, int]:
        """{ticker: how many saved runs it has}"""
        if self.absent:
            return {}
        with sqlite3.connect(self.db_path) as conn:
            if "ticker" not in self._columns(conn):
                return {}
            return dict(conn.execute("SELECT ticker, COUNT(*) FROM backtest_runs WHERE ticker IS NOT NULL GROUP BY ticker"))

    def runs_by_source(self) -> Dict[str, int]:
        """{sha256 of the text of an own strategy: how many saved runs used it}"""
        if self.absent:
            return {}
        with sqlite3.connect(self.db_path) as conn:
            if "source_sha256" not in self._columns(conn):
                return {}
            return dict(conn.execute("SELECT source_sha256, COUNT(*) FROM backtest_runs WHERE source_sha256 IS NOT NULL GROUP BY source_sha256"))

    def last_runs(self) -> Dict[str, Dict[str, Any]]:
        """{strategy id: {run_id, ticker, total_return, created_at, period}} of the newest saved run of each strategy. ``period``: "3y", or its days."""
        if self.absent:
            return {}
        with sqlite3.connect(self.db_path) as conn:
            existing = self._columns(conn)
            names = [name for name in ("strategy_id", "preset") if name in existing]
            if not names or "ticker" not in existing:
                return {}
            known = names[0] if len(names) == 1 else f"COALESCE({', '.join(names)})"
            rows = conn.execute(f"SELECT {known}, run_id, COALESCE(ticker, symbol), total_return, COALESCE(created_at, run_date), "
                                f"{self._select(('period_preset', 'first_date', 'last_date'), existing)}, start_date, end_date FROM backtest_runs "
                                f"WHERE {known} IS NOT NULL ORDER BY run_date, rowid").fetchall()
        return {found: {"run_id": run_id, "ticker": ticker, "total_return": total, "created_at": moment(when), "period": _period(preset, first or start, last or end)}
                for found, run_id, ticker, total, when, preset, first, last, start, end in rows}

    def get_stats(self) -> Dict:
        """获取回测历史统计"""
        if self.absent:
            return {"total_runs": 0, "distinct_strategies": 0, "distinct_symbols": 0, "total_lessons": 0,
                    "starred_runs": 0, "starred_count": 0, "db_path": self.db_path, "kept": True}
        with sqlite3.connect(self.db_path) as conn:
            total = conn.execute("SELECT COUNT(*) FROM backtest_runs").fetchone()[0]
            strategies = conn.execute("SELECT COUNT(DISTINCT strategy_name) FROM backtest_runs").fetchone()[0]
            symbols = conn.execute("SELECT COUNT(DISTINCT symbol) FROM backtest_runs").fetchone()[0]
            lessons = conn.execute("SELECT COUNT(*) FROM backtest_lessons").fetchone()[0]
            starred = conn.execute("SELECT COUNT(*) FROM backtest_runs WHERE starred = 1").fetchone()[0]
        return {
            "total_runs": total,
            "distinct_strategies": strategies,
            "distinct_symbols": symbols,
            "total_lessons": lessons,
            "starred_runs": starred,
            "starred_count": starred,
            "db_path": self.db_path,
            "kept": True,
        }

    def get_all_lessons(self, limit: int = 100) -> List[Dict]:
        """获取所有回测教训（从专用教训表）"""
        if self.absent:
            return []
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            ticker = "r.ticker" if "ticker" in self._columns(conn) else "NULL AS ticker"
            rows = conn.execute(f"""
                SELECT l.*, r.strategy_name, r.symbol, r.total_return, r.sharpe_ratio,
                       {ticker}, r.run_date AS run_date
                FROM backtest_lessons l
                JOIN backtest_runs r ON l.run_id = r.run_id
                ORDER BY l.created_at DESC
                LIMIT ?
            """, (limit,)).fetchall()
        return [{**dict(r), "primary_symbol": r["symbol"]} for r in rows]


# ------------------------------------------------------------------ #
#  Records saved without a RunResult (v3.2.1 and earlier)
# ------------------------------------------------------------------ #

LEGACY_SAVED_BY = msg("v3.2.1 或更早")
LEGACY_LABEL = msg("旧版本（{version}）", version=LEGACY_SAVED_BY)
# (key, what is missing, its short name); key names the RunResult part (or kind of detail).
LEGACY_UNAVAILABLE = (
    ("manifest", msg("运行清单（设定、数据指纹、引擎和费用表版本）：不能按原来的设定重跑，也不能核对当时用的行情"), msg("运行清单")),
    ("benchmark", msg("“一直持有”和指数的对比"), msg("对照收益")),
    ("round_trips", msg("每一笔完整交易（买入到卖出）的明细"), msg("完整交易明细")),
    ("unfilled", msg("没有成交的信号"), msg("未成交信号")),
    ("end_mark", msg("期末仍持有的仓位按最后收盘价估值的标记"), msg("期末估值标记")),
    ("prices", msg("回测用的 K 线"), msg("K 线")),
    ("monthly_returns", msg("月度收益"), msg("月度收益")),
    ("equity_daily", msg("每日净值：旧版本只保存了最多约 300 个抽样点"), msg("每日净值")),
    ("metrics", msg("夏普比率、胜率等其余指标：旧版本算不出时记为 0，和真实的 0 分不开，这里不显示"
                    "（保存的原值在 legacy.saved_metrics）"), msg("其余指标")),
    ("fills_detail", msg("每笔成交的费用明细和成交原因"), msg("成交的费用明细和原因")),
)
# The other statistics of a RunResult's metrics: v3.2.1 wrote 0 where it had none.
LEGACY_UNSHOWN_METRICS = (
    "benchmark_return", "alpha", "max_drawdown_duration", "volatility", "var_95", "downside_deviation",
    "sharpe_ratio", "sortino_ratio", "calmar_ratio", "total_trades", "closed_trades", "winning_trades",
    "losing_trades", "breakeven_trades", "win_rate", "payoff_ratio", "profit_factor", "end_mark_pnl",
    "avg_profit", "avg_loss", "max_single_profit", "max_single_loss", "avg_holding_days",
)
_LEGACY_SAVED_METRICS = ("benchmark_return", "alpha", "sharpe_ratio", "sortino_ratio", "calmar_ratio",
                         "max_drawdown_duration", "volatility", "var_95", "total_trades", "win_rate",
                         "profit_factor", "avg_profit", "avg_loss", "max_single_profit", "max_single_loss")


def _number(value) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if value == value and value not in (float("inf"), float("-inf")) else None


def legacy_result(saved: Dict[str, Any]) -> Dict[str, Any]:
    """A record saved without a RunResult (get_run of a v3.2.1 row) in the RunResult's shape, read-only.

    Only what the record holds is filled in: the capital, final value, total and annual return and
    maximum drawdown it saved, the sampled net-value curve (as equity) and the trades (as fills).
    Everything else is null or empty, and ``legacy`` says so:
    {"saved_by", "note_zh", "unavailable": [{"key", "label_zh"}], "saved_metrics": {the other
    statistics exactly as saved, where v3.2.1 wrote 0 for "none"}}. The caveat legacy_result
    (warning) says it in the result too. Nothing is written."""
    from backtesting.saved_texts import strategy_text
    from backtesting.summary import MARKET_LABELS, METRIC_NOTES, pct, span_label
    symbol = saved.get("symbol") or ""
    try:
        from backtesting.data.symbols import resolve
        sym = resolve(symbol)
    except Exception:
        sym = None
    capital = _number(saved.get("initial_cash"))
    capital = capital if capital and capital > 0 else None
    curve = saved.get("equity_curve_json") if isinstance(saved.get("equity_curve_json"), list) else []
    equity = []
    for point in curve:
        net = _number(point.get("net_value")) if isinstance(point, dict) else None
        if net is None or not point.get("date"):
            continue
        equity.append({"date": str(point["date"])[:10],
                       "total_value": round(net * capital, 2) if capital is not None else None,
                       "net_value": net, "drawdown": _number(point.get("drawdown"))})
    first, last = (equity[0]["date"], equity[-1]["date"]) if equity else (None, None)
    total = _number(saved.get("total_return")) if capital is not None else None
    annual = _number(saved.get("annualized_return")) if first and last and first != last else None
    drawdown = _number(saved.get("max_drawdown")) if equity else None
    fills = [{"date": str(trade.get("trade_date") or "")[:10], "symbol": trade.get("symbol"),
              "direction": trade.get("direction"), "quantity": trade.get("quantity"), "price": trade.get("price"),
              "commission": trade.get("commission"), "pnl": trade.get("pnl"), "reason": None, "fees": None}
             for trade in saved.get("trades") or []]
    params = saved.get("strategy_params") if isinstance(saved.get("strategy_params"), dict) else {}
    name = saved.get("strategy_name") or None
    market = sym.market if sym is not None else None
    facts = {
        "ticker": sym.ticker if sym is not None else symbol, "label": symbol, "name": None,
        "market": market, "market_label": MARKET_LABELS.get(market) if market else None,
        "currency": sym.currency if sym is not None else None, "kind": sym.kind if sym is not None else None,
        "source": None, "demo": False,
        "strategy": {"kind": None, "id": name, "name": strategy_text(name), "class": saved.get("strategy_class") or None,
                     "params": params},
        "period": {"preset": None, "requested_start": saved.get("start_date") or None,
                   "requested_end": saved.get("end_date") or None, "first_date": first, "last_date": last,
                   "calendar_days": None, "bars": None,
                   "span_label": span_label(first, last) if first and last else None},
        "first_date": first, "last_date": last, "capital": capital,
        "final_value": _number(saved.get("final_value")) if capital is not None else None,
        "total_return": total, "annualized_return": annual,
        "same_stock_return": None,
        "same_stock_reason": msg("{version}保存的记录没有“一直持有”的对照。", version=LEGACY_LABEL),
        "index_ticker": None, "index_name": None, "index_return": None,
        "index_reason": msg("{version}保存的记录没有指数对比。", version=LEGACY_LABEL),
        "max_drawdown": drawdown, "max_drawdown_peak": None, "max_drawdown_trough": None,
        "closed_trades": None, "winning_trades": None, "losing_trades": None, "open_at_end": None,
        "fills": len(fills), "fees_total": None, "end_mark": None, "adjust": None,
        "warmup_bars": None, "warmup_auto": None,
        "commission": {"buy": _number(saved.get("commission_buy")), "sell": _number(saved.get("commission_sell")),
                       "min": None},
        "slippage_pct": _number(saved.get("slippage_pct")),
    }
    unavailable = [{"key": key, "label_zh": label if key != "equity_daily" or equity else msg("净值曲线")}
                   for key, label, _ in LEGACY_UNAVAILABLE]
    missing = msg("、").join(short for _, _, short in LEGACY_UNAVAILABLE)
    note = msg("用{version}做的回测，只留下了当时的主要数字、大概的走势和成交；算法和现在不同，不能和新的比较，也不能重跑。没有的部分：{missing}。",
               version=LEGACY_LABEL, missing=missing)
    period = msg("{first} 至 {last}（{span}）", first=first, last=last, span=span_label(first, last)) \
        if first and last else msg("区间不详")
    text = msg("{version}保存的回测，{period}", version=LEGACY_LABEL, period=period)
    text += msg("，这个方法收益 {total}", total=pct(total)) if total is not None else msg("，收益不可用")
    if drawdown is not None and drawdown < 0:
        digits = next((d for d in (1, 2, 3, 4) if round(drawdown * 100, d) != 0), None)
        text += msg("，最大回撤 {drawdown}", drawdown=pct(drawdown, digits)) if digits is not None \
            else msg("，最大回撤不到 0.0001%")
    text += msg("，共 {count} 笔成交。", count=len(fills)) if fills else msg("，没有成交记录。")
    text += msg("这条记录只保留了汇总指标、抽样净值和成交明细，没有“一直持有”和指数的对比。")
    metrics: Dict[str, Any] = {"final_value": facts["final_value"], "total_return": total,
                               "annualized_return": annual, "max_drawdown": drawdown}
    metrics.update({key: None for key in LEGACY_UNSHOWN_METRICS})
    unshown = msg("{version}保存的记录：这个指标算不出时记为 0，和真实的 0 分不开，这里不显示", version=LEGACY_LABEL)
    metrics["undefined"] = {key: unshown for key in LEGACY_UNSHOWN_METRICS}
    for key, value in (("final_value", metrics["final_value"]), ("total_return", total),
                       ("annualized_return", annual), ("max_drawdown", drawdown)):
        if value is None:
            metrics["undefined"][key] = msg("{version}保存的记录里没有可用的值", version=LEGACY_LABEL)
    return {
        "run_id": saved.get("run_id"), "created_at": saved.get("created_at") or saved.get("run_date"),
        "legacy": {"saved_by": LEGACY_SAVED_BY, "note_zh": note, "unavailable": unavailable,
                   "saved_metrics": {key: saved.get(key) for key in _LEGACY_SAVED_METRICS}},
        "facts": facts, "headline_zh": text,
        "caveats": [{"code": "legacy_result", "level": "warning", "text": note}],
        "metrics": metrics, "metric_notes": METRIC_NOTES,
        "equity": equity, "benchmark": {"same_stock": None, "index": None},
        "round_trips": [], "fills": fills, "unfilled": [], "warmup": None,
        "assumptions": {"line_zh": msg("按{version}当时的费用和成交规则计算", version=LEGACY_LABEL),
                        "slippage_pct": facts["slippage_pct"]},
        "rerun": None, "end_mark": None,
        "manifest": {"legacy": True, "engine_version": None, "spec": None, "coverage": [], "data_sha256": None},
    }


class EmptyHistoryStore:
    """The history of a mode that keeps none (the demo): every read is empty, and no
    database is opened or created. Writes are refused."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path

    def save_run(self, *args, **kwargs):
        raise RuntimeError("演示模式不保存回测历史")

    def drop_older(self, run_id: str, keep: Iterable[str] = ()) -> List[str]:
        return []

    def fate(self, run_id: str) -> Optional[Dict[str, Any]]:
        return None

    def update_reflection(self, run_id: str, reflection: Dict[str, Any]) -> bool:
        return False

    def update_result(self, run_id: str, result: Dict[str, Any]) -> bool:
        return False

    def count_runs(self, **filters: Any) -> int:
        return 0

    def facets(self) -> Dict[str, Any]:
        return {"tickers": [], "strategies": [], "starred": 0, "legacy": 0}

    def list_runs(self, *args, **kwargs) -> List[Dict]:
        return []

    def manifests(self, run_ids: Iterable[str]) -> Dict[str, Optional[str]]:
        return {}

    def get_run(self, run_id: str) -> Optional[Dict]:
        return None

    def delete_run(self, run_id: str) -> bool:
        return False

    def has_run(self, run_id: str) -> bool:
        return False

    def toggle_star(self, run_id: str) -> bool:
        return False

    def update_notes(self, run_id: str, notes: str):
        return None

    def compare_runs(self, run_ids: List[str]) -> List[Dict]:
        return []

    def get_best_runs(self, *args, **kwargs) -> List[Dict]:
        return []

    def runs_by_ticker(self) -> Dict[str, int]:
        return {}

    def runs_by_source(self) -> Dict[str, int]:
        return {}

    def last_runs(self) -> Dict[str, Dict[str, Any]]:
        return {}

    def get_stats(self) -> Dict:
        return {"total_runs": 0, "distinct_strategies": 0, "distinct_symbols": 0, "total_lessons": 0,
                "starred_runs": 0, "starred_count": 0, "db_path": self.db_path, "kept": False}

    def get_all_lessons(self, limit: int = 100) -> List[Dict]:
        return []


def as_schema3(saved: Dict[str, Any]) -> Dict[str, Any]:
    """The result of a saved run in the shape the pages read (history/translate.py)."""
    from backtesting.history.translate import as_schema3 as translated
    return translated(saved)


def attempts(ticker: str, start: str, end: str) -> int:
    """How many different settings were tried on this stock and period (history/attempts.py)."""
    return attempts_table.attempts(ticker, start, end)


def _reader():
    from backtesting.storage import for_reading
    with for_reading():
        return open_history()


def runs_by_ticker() -> Dict[str, int]:
    """{ticker: how many saved runs it has}. Reads only."""
    return _reader().runs_by_ticker()


def runs_by_source() -> Dict[str, int]:
    """{sha256 of the text of an own strategy: how many saved runs used it}. Reads only."""
    return _reader().runs_by_source()


def last_runs() -> Dict[str, Dict[str, Any]]:
    """{strategy id: LibraryItem.last_run of the pages contract}: the newest saved run of each strategy, with the name of its stock. Reads only."""
    from backtesting.run_plan import display_names
    found = _reader().last_runs()
    names = display_names(sorted({run["ticker"] for run in found.values() if run["ticker"]}))
    return {strategy: {**run, "name": names.get(run["ticker"])} for strategy, run in found.items()}


def open_history():
    """The history store of this mode: the configured database, or in demo mode an
    EmptyHistoryStore (a demo run completes in memory: nothing is saved, and reading
    the history creates nothing)."""
    from backtesting.storage import demo_mode, history_db_path
    if demo_mode():
        return EmptyHistoryStore(history_db_path())
    return BacktestHistoryStore()
