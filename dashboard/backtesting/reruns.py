"""What a rerun compares: the settings a run resolved to, its data and its engine, and the sentences about what is no longer the same."""
from __future__ import annotations

import dataclasses
import functools
import hashlib
import json
from typing import Any, Dict, List, Optional

import pandas as pd

from backtesting import summary
from backtesting.broker import cash_rates, market_rules
from backtesting.broker.fees import default_schedule
from backtesting.provenance import canonical_json, jsonable
from backtesting.run_costs import make_broker_config
from backtesting.simulation import SAME_STOCK_SPEC
from core.texts import msg


def fee_schedule_sha256() -> str:
    """sha256 of the fee table as loaded (canonical JSON), so an edit without a new
    version is noticed too."""
    return hashlib.sha256(canonical_json(default_schedule().data).encode("utf-8")).hexdigest()


@functools.lru_cache(maxsize=1)
def _lists_version() -> Optional[str]:
    """The version of the exchanges' lists that tell funds and classes apart."""
    return json.loads(market_rules.LISTS_FILE.read_text(encoding="utf-8")).get("version")


def resolved_settings(plan, series: Optional[str] = None) -> Dict[str, Any]:
    """manifest.resolved: what the run's settings meant when it ran.

    lot              the lot rule used {minimum, step, assumed} (market rule or override)
    commission       the commission rates and minimum used {buy, sell, min}, defaults filled in
    benchmark_ticker the index compared with ("auto" resolved), or null
    broker_config    every BrokerConfig field (limits, T+1, volume cap, order lifetimes ...)
    fee_schedule_version, fee_schedule_sha256   the dated tax and levy table
    same_stock_spec  the rule of the same-stock comparison
    benchmark_series the series the index was read from (IDX:H00300 has the dividends), or null
    facts            what was known about the instrument (lot and the day of the list it is from, class of its price limits ...)
    cash_rates_version, rule_lists_version      the other dated tables
    runtime          python, pandas and numpy versions
    A rerun compares these with its own (settings_changed) and keeps benchmark_ticker.
    """
    import platform
    import numpy
    schedule = default_schedule()
    lot = market_rules.lot_rule(plan.symbol.ticker, plan.market_code, plan.broker.get("lot_size"), plan.facts)
    rate, minimum = schedule.commission_default(plan.market_code)
    broker = plan.broker

    def chosen(value, default):
        return float(value) if value is not None else float(default)

    return jsonable({
        "lot": {"minimum": lot.minimum, "step": lot.step, "assumed": lot.assumed},
        "commission": {"buy": chosen(broker.get("commission_buy"), rate),
                       "sell": chosen(broker.get("commission_sell"), rate),
                       "min": chosen(broker.get("min_commission"), minimum)},
        "benchmark_ticker": plan.benchmark,
        "benchmark_series": series,
        "facts": plan.facts.to_dict() if plan.facts is not None else None,
        "broker_config": dataclasses.asdict(make_broker_config(broker)),
        "fee_schedule_version": schedule.version,
        "fee_schedule_sha256": fee_schedule_sha256(),
        "cash_rates_version": cash_rates.cash_table().get("version"),
        "rule_lists_version": _lists_version(),
        "same_stock_spec": SAME_STOCK_SPEC,
        "runtime": {"python": platform.python_version(), "pandas": pd.__version__, "numpy": numpy.__version__},
    })


SETTING_LABELS = {"lot": msg("每手股数规则"), "commission": msg("佣金（含市场默认值）"),
                  "broker_config": msg("撮合规则（涨跌停、T+1、成交量上限等）"),
                  "fee_schedule_sha256": msg("税费表"), "same_stock_spec": msg("“一直持有”对照的规则"),
                  "benchmark_series": msg("对比指数的数据"), "cash_rates_version": msg("利率表"), "rule_lists_version": msg("证券分类表")}
#: Settings that records of earlier versions do not have; without them there is nothing to compare.
_ADDED = ("benchmark_series", "cash_rates_version", "rule_lists_version")


def _same(before: Any, after: Any) -> bool:
    """Equal, as far as both say anything: a record of an earlier version has fewer fields."""
    if isinstance(before, dict) and isinstance(after, dict):
        return all(before[key] == after[key] for key in before.keys() & after.keys())
    return before == after


def settings_caveats(before: Optional[Dict[str, Any]], after: Dict[str, Any], *,
                     before_manifest: Optional[Dict[str, Any]] = None, unverified=()) -> List[Dict[str, str]]:
    """Caveats for a rerun whose resolved settings differ from the saved run's.

    A record saved before manifest.resolved existed has nothing to compare: the fee
    table is compared by its version when the manifest has one (settings_changed), and
    everything else is named in a settings_unverified caveat, never assumed the same.
    `unverified`: more settings planning could not check (e.g. what "auto" meant)."""
    out = []
    if not isinstance(before, dict):
        old_version = (before_manifest or {}).get("fee_schedule_version")
        if old_version and old_version != after.get("fee_schedule_version"):
            out.append(summary.settings_changed_caveat([SETTING_LABELS["fee_schedule_sha256"]]))
        unknown = [label for key, label in SETTING_LABELS.items()
                   if key not in _ADDED and (key != "fee_schedule_sha256" or not old_version)]
        out.append(summary.settings_unverified_caveat(list(unverified) + unknown + [msg("运行环境的版本")]))
        return out
    changed = [label for key, label in SETTING_LABELS.items() if key in before and not _same(before.get(key), after.get(key))]
    if changed:
        out.append(summary.settings_changed_caveat(changed))
    if unverified:
        out.append(summary.settings_unverified_caveat(list(unverified)))
    if "runtime" in before and before.get("runtime") != after.get("runtime"):
        out.append(summary.runtime_changed_caveat(before.get("runtime"), after.get("runtime")))
    return out


# How manifest.data_sha256 is made. 1: bars_sha256 rule 1 (OHLCV and amount only).
# 2: bars_sha256 rule 2 (every bar column). 3: rule 2 plus, per coverage, features_sha256:
# bars_sha256 of the frame handed to the strategy (the bars and the engine's derived
# features, warm-up included). 4: repository.market_sha256 of the traded bars, the corporate
# actions and the sessions; features_sha256 only for a strategy class of the application, which
# reads them (rules compute their indicators in a module that the definition fingerprints).
# A rerun compares data only under the same rule.
DATA_HASH_VERSION = 4


def combined_sha256(coverage: List[Dict[str, Any]]) -> str:
    """sha256 of the lines "<ticker>|<adjust>|<sha256>|<features_sha256 or empty>\n" of
    every coverage, sorted by ticker and adjust (DATA_HASH_VERSION)."""
    digest = hashlib.sha256()
    for item in sorted(coverage, key=lambda c: (c.get("ticker", ""), c.get("adjust", ""))):
        digest.update(f"{item.get('ticker')}|{item.get('adjust')}|{item.get('sha256')}|"
                      f"{item.get('features_sha256') or ''}\n".encode())
    return digest.hexdigest()


def same_hash_rule(original_manifest: Dict[str, Any], manifest: Dict[str, Any]) -> bool:
    """True when both manifests hashed their data by the same rule (DATA_HASH_VERSION);
    a record saved before data_hash_version existed used rule 1."""
    return (original_manifest or {}).get("data_hash_version", 1) == manifest.get("data_hash_version", 1)


def engine_generation(manifest: Optional[Dict[str, Any]]) -> int:
    """2 for engine 2.2.0; 0 when a record does not say."""
    first = str((manifest or {}).get("engine_version") or "").split(".")[0]
    return int(first) if first.isdigit() else 0


def on_vendor_prices(manifest: Optional[Dict[str, Any]]) -> bool:
    """A run of an engine before 3 on prices the data vendor had adjusted: its returns leave dividends out or count them in part. Not so
    for bars of one's own, invented ones, and US bars, which were adjusted for dividends."""
    if engine_generation(manifest) >= 3:
        return False
    spec = (manifest or {}).get("spec") or {}
    coverage = ((manifest or {}).get("coverage") or [{}])[0]
    source = str(coverage.get("source") or "")
    return spec.get("adjust", "qfq") in ("qfq", "hfq", None) and spec.get("market") in ("CN", "HK", None) \
        and not source.startswith(("import", "dataframe", "demo")) and not spec.get("demo")


def rerun_caveats(original: Dict[str, Any], manifest: Dict[str, Any]) -> List[Dict[str, str]]:
    before_manifest = original.get("manifest") or {}
    if on_vendor_prices(before_manifest):
        return [summary.vendor_prices_caveat()]              # nothing else is worth comparing
    if not same_hash_rule(before_manifest, manifest):
        out = [summary.data_unverified_caveat(before_manifest.get("data_hash_version", 1),
                                              manifest.get("data_hash_version"))]
    else:
        def hashes(item):
            return item.get("sha256"), item.get("features_sha256")

        before = {c.get("ticker"): hashes(c) for c in before_manifest.get("coverage") or []}
        after = {c.get("ticker"): hashes(c) for c in manifest.get("coverage") or []}
        changes = []
        for ticker in sorted(set(before) | set(after)):
            old, new = before.get(ticker), after.get(ticker)
            if old == new:
                continue
            if old is not None and new is not None and old[0] == new[0]:
                # The same bars; the features computed from them differ (their code changed).
                changes.append({"ticker": ticker, "before": old[1], "after": new[1], "features": True})
            else:
                changes.append({"ticker": ticker, "before": old and old[0], "after": new and new[0]})
        out = [summary.data_changed_caveat(changes)] if changes else []
    old_version = (original.get("manifest") or {}).get("engine_version")
    if old_version != manifest.get("engine_version"):
        out.append(summary.engine_changed_caveat(old_version, manifest.get("engine_version")))
    return out


def rerun_summary(original: Dict[str, Any], manifest: Dict[str, Any], metrics: Dict[str, Any]) -> Dict[str, Any]:
    before_manifest = original.get("manifest") or {}
    old_metrics = original.get("metrics") or {}
    changed = {key: [old_metrics.get(key), value] for key, value in metrics.items()
               if key in old_metrics and old_metrics.get(key) != value}
    return {
        "of": original.get("run_id"),
        "data_sha256_before": before_manifest.get("data_sha256"),
        "data_sha256_after": manifest.get("data_sha256"),
        # None: the saved hash was made by another rule and cannot be compared.
        "same_data": (before_manifest.get("data_sha256") == manifest.get("data_sha256"))
        if same_hash_rule(before_manifest, manifest) else None,
        "data_hash_version_before": before_manifest.get("data_hash_version", 1),
        "engine_version_before": before_manifest.get("engine_version"),
        "metrics_identical": bool(old_metrics) and not changed,
        "changed_metrics": changed,
        "comparable": not on_vendor_prices(before_manifest),
    }
