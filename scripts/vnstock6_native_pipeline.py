"""Independent generation-6 SSI OHLC, technical scoring, ledger and outcomes.

Historical generation-4/5 ledgers remain immutable. New records are written only
under output/history/vnstock6 and carry explicit generation/source provenance.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from vnstock import Fundamental, Market, Reference, sources
from vnstock.errors import VnstockError

from shared_normalization import POLICY_VERSION as SHARED_INPUT_POLICY_VERSION, is_financial_industry, select_ohlcv_history
from vnstock6_scoring import availability_score
from vnstock6_quant import CASH_FLOW_FORMULA_VERSION, _latest_statement_period, fundamental_factors, technical_indicators
from vnstock6_fundamental_probe import STATEMENT_TYPES, latest_statement_probe
from vnstock6_market_factors import collect_market_factors
from vnstock6_raw_adapter import (
    RawRelease, accumulated_market_frames, fundamental_frames,
    market_factors_from_raw, reference_industries, reference_listed_shares,
)
from vnstock6_json_safe import dumps_json
from vnstock6_v4_scoring import (
    PROFILES, SIGNAL_CONTRACT_VERSION, classify_regime, depth_wall_metrics, factor_values, growth_value,
    indicator_snapshot, live_index_regime, score_profile, signal_values, statement_revenue_growth,
    trade_extra_points, valuation_inputs, valuation_metrics,
)
from vnstock6_signal_definitions import LEGACY_CONTRACT, ORDER_FLOW_TAPE_FIELDS, apply_production_definitions

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "vnstock6.json"
PRED_ROOT = ROOT / "output" / "history" / "vnstock6" / "predictions"
OUTCOME_ROOT = ROOT / "output" / "history" / "vnstock6" / "outcomes"
OHLC_ROOT = ROOT / "output" / "ohlc"
FUNDAMENTAL_CACHE = ROOT / "output" / "vnstock6" / "fundamental-factors.json"
FUNDAMENTAL_STATUS_PATH = ROOT / "output" / "vnstock6" / "fundamental-status.json"
LEGACY_FINANCE_CACHE = ROOT / "output" / "finance" / "cache.json"
MARKET_FACTOR_CACHE = ROOT / "output" / "vnstock6" / "market-factors.json"
VNINDEX_PATH = ROOT / "output" / "market" / "vnindex.json"
ICT = timezone(timedelta(hours=7))
EQUITY_HISTORY_BACKFILL_START = date(2023, 12, 7)


def scoring_snap_time(now: datetime, intraday: bool) -> str:
    """Label the market observation; snapshot_at retains the collection time."""
    return now.strftime("%H:%M") if intraday else "15:00"


def expected_finalized_session(today: date) -> date:
    """A weekend weekly refresh expects Friday's finalized market bars."""
    return today - timedelta(days=today.weekday() - 4) if today.weekday() >= 5 else today

def load_config() -> dict[str, Any]:
    value = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    sources_config = value.get("sources") or {}
    market_config = sources_config.get("market") or {}
    indicator_config = value.get("market_indicators") or {}
    if (
        sources_config.get("reference") != "ssi"
        or market_config.get("primary") != "ssi"
        or market_config.get("fallback") is not None
        or sources_config.get("fundamental") != "fhsc"
        or (indicator_config.get("foreign_flow") or {}).get("primary") != "ssi"
        or (indicator_config.get("foreign_flow") or {}).get("fallback") != "fhsc"
        or (indicator_config.get("trade_size") or {}).get("primary") != "ssi"
        or (indicator_config.get("trade_size") or {}).get("fallback") != "fhsc"
        or (indicator_config.get("order_book") or {}).get("primary") != "fhsc"
        or (indicator_config.get("proprietary_flow") or {}).get("primary") != "fhsc"
        or (indicator_config.get("insider_deal") or {}).get("primary") != "fhsc"
        or not value.get("universe")
    ):
        raise ValueError("VNStock6 config violates the approved SSI/FHSC endpoint contract")
    weights = (value.get("scoring") or {}).get("weights") or {}
    required = {"trend", "momentum", "breakout", "liquidity", "fundamental", "growth"}
    if set(weights) != required or abs(sum(float(item) for item in weights.values()) - 1.0) > 1e-9:
        raise ValueError("VNStock6 scoring weights must contain the six production-reference factors and sum to 1")
    route_sources = {
        "reference.equity.list": sources_config["reference"],
        "market.equity.ohlcv": sources_config["market"]["primary"],
        "fundamental.equity.balance_sheet": sources_config["fundamental"],
        "fundamental.equity.income_statement": sources_config["fundamental"],
        "fundamental.equity.cash_flow": sources_config["fundamental"],
        "market.equity.foreign_flow": "ssi",
        "market.equity.session_stats": "ssi",
        "market.equity.active_session": "fhsc",
        "market.equity.order_book": "fhsc",
        "market.equity.proprietary_flow": "fhsc",
        "market.equity.insider_deal": "fhsc",
    }
    # vnstock 6.0.0 exposes/documents this FHSC method but omits it from the
    # sources.readers registry. Keep all other route checks strict.
    documented_registry_gap = {"market.equity.insider_deal"}
    for route, source in route_sources.items():
        readers = {str(item).lower() for item in sources.readers(route)}
        if source not in readers and route not in documented_registry_gap:
            raise ValueError(f"VNStock6 source {source} cannot read {route}")
    return value


def finite(value: Any) -> float | None:
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None

_FUNDAMENTAL_VOLATILE_KEYS = frozenset({
    "checked_at", "refreshed_at", "fetched_at", "generated_at", "cache_stale",
    "latest_income_signature", "latest_income_period", "latest_statement_signature",
    "latest_statement_signatures", "latest_statement_periods", "cash_flow_period",
    "raw_release_id", "raw_input_release_ids", "raw_fundamental_check",
    "normalization_policy_version",
})

# Reporting-period corrections are metadata, not new scoring inputs.
_FUNDAMENTAL_PERIOD_KEYS = ("latest_income_period", "cash_flow_period", "latest_statement_periods")


def fundamental_period_metadata(value: dict[str, Any] | None) -> dict[str, Any]:
    record = value or {}
    return {key: record.get(key) for key in _FUNDAMENTAL_PERIOD_KEYS}



def fundamental_material_value(value: Any) -> Any:
    """Strip refresh metadata before deciding whether weekly BCTC changed."""
    if isinstance(value, dict):
        return {
            key: fundamental_material_value(item)
            for key, item in sorted(value.items())
            if key not in _FUNDAMENTAL_VOLATILE_KEYS
        }
    if isinstance(value, list):
        return [fundamental_material_value(item) for item in value]
    return value


def load_fundamental_cache(source: str) -> dict[str, Any]:
    if not FUNDAMENTAL_CACHE.exists():
        return {}
    value = json.loads(FUNDAMENTAL_CACHE.read_text(encoding="utf-8"))
    if str(value.get("source", "")).lower() != source.lower():
        return {}
    return dict(value.get("symbols") or {})


def overlay_legacy_cash_flow(factors: dict[str, Any], symbols: list[str]) -> tuple[dict[str, Any], int]:
    """Fill only missing cash-flow factors from the current audited BCTC cache."""
    output = {symbol: dict(value) for symbol, value in factors.items()}
    if not LEGACY_FINANCE_CACHE.exists():
        return output, 0
    try:
        payload = json.loads(LEGACY_FINANCE_CACHE.read_text(encoding="utf-8"))
        legacy_symbols = payload.get("symbols") or {}
    except (OSError, TypeError, json.JSONDecodeError):
        return output, 0
    restored = 0
    for symbol in symbols:
        target = dict(output.get(symbol) or {})
        if finite(target.get("cash_flow_score")) is not None:
            continue
        legacy = legacy_symbols.get(symbol) or {}
        score = finite((legacy.get("finance_score") or {}).get("cashflow"))
        if score is None:
            continue
        score = max(-10.0, min(10.0, score))
        cashflow = legacy.get("cashflow") or {}
        cfo = finite(cashflow.get("cf_operating"))
        quality = finite(cashflow.get("cf_quality"))
        if quality is None:
            profit = finite((legacy.get("income") or {}).get("net_profit_year"))
            quality = cfo / profit if cfo is not None and profit else None
        target.update({
            "cash_flow": score / 10,
            "cash_flow_score": int(score) if score.is_integer() else score,
            "cash_flow_operating": cfo,
            "cash_flow_quality": quality,
            "cash_flow_reason": None,
            "cash_flow_source": "legacy_finance_cache",
            "cash_flow_period": legacy.get("period"),
            "cash_flow_refreshed_at": legacy.get("fetched_at") or payload.get("generated_at"),
        })
        if not target.get("refreshed_at"):
            target["refreshed_at"] = legacy.get("fetched_at") or payload.get("generated_at")
        output[symbol] = target
        restored += 1
    return output, restored


def cache_entry_for_raw(
    cached: dict[str, Any] | None, expected_raw_input_release_ids: dict[str, str],
) -> dict[str, Any] | None:
    """Return a calculated cache entry only when all statement lineages match."""
    if not expected_raw_input_release_ids or not cached:
        return None
    if cached.get("normalization_policy_version") != SHARED_INPUT_POLICY_VERSION:
        return None
    cached_lineage = cached.get("raw_input_release_ids") or {}
    actual = {key: cached_lineage.get(key) for key in expected_raw_input_release_ids}
    if actual != expected_raw_input_release_ids:
        return None
    return cached


def fundamental_cache_needs_raw_refresh(
    cache: dict[str, Any], symbols: list[str], expected_raw_input_release_ids: dict[str, str],
) -> bool:
    """Refresh locally only when stored calculated factors do not match raw lineage."""
    return bool(expected_raw_input_release_ids) and any(
        cache_entry_for_raw(cache.get(symbol), expected_raw_input_release_ids) is None
        for symbol in symbols
    )


def load_market_factor_cache() -> dict[str, dict[str, Any]]:
    if not MARKET_FACTOR_CACHE.exists():
        return {}
    try:
        payload = json.loads(MARKET_FACTOR_CACHE.read_text(encoding="utf-8"))
        return dict(payload.get("symbols") or {})
    except (OSError, TypeError, json.JSONDecodeError):
        return {}


def stamp_live_depth_metadata(
    factors: dict[str, dict[str, Any]], signal_date: date, snap_time: str, captured_at: str,
) -> None:
    """Align live FHSC order-book provenance before scoring and validation."""
    for value in factors.values():
        source = str((value.get("endpoint_sources") or {}).get("order_book") or "")
        raw = value.get("raw") or {}
        if (
            source != "FHSC" or value.get("depth_status") != "live_ready"
            or not raw.get("order_book") or finite(raw.get("average_trade_size")) is None
            or raw.get("trade_size_as_of") != signal_date.isoformat()
        ):
            continue
        value.update({
            "depth_signal_date": signal_date.isoformat(),
            "depth_snap_time": snap_time,
            "depth_captured_at": captured_at,
            "depth_status": "live_scored",
        })

def save_market_factor_cache(factors: dict[str, Any]) -> None:
    MARKET_FACTOR_CACHE.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 2,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": "SSI_FAST+FHSC_SLOW",
        "symbols": dict(sorted(factors.items())),
    }
    MARKET_FACTOR_CACHE.write_text(
        dumps_json(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def save_fundamental_cache(source: str, factors: dict[str, Any]) -> None:
    FUNDAMENTAL_CACHE.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 2, "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": source.upper(), "calculation_engine": "vnstock_quant+shared_input_normalization",
        "calculation_version": "2.0.0", "normalization_policy_version": SHARED_INPUT_POLICY_VERSION,
        "symbols": dict(sorted(factors.items())),
    }
    FUNDAMENTAL_CACHE.write_text(
        dumps_json(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def market_fetch_start(
    symbol: str, today: date, history_days: int, *, backfill_start: date | None = None,
) -> str:
    """Bootstrap full history once, then refetch only a correction window."""
    path = OHLC_ROOT / f"{symbol}.json"
    if path.exists():
        try:
            rows = json.loads(path.read_text(encoding="utf-8"))
            latest = max(date.fromisoformat(str(row["date"])[:10]) for row in rows if row.get("date"))
            start = latest - timedelta(days=14)
            return min(start, backfill_start).isoformat() if backfill_start else start.isoformat()
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            pass
    start = today - timedelta(days=history_days)
    return min(start, backfill_start).isoformat() if backfill_start else start.isoformat()


def cache_entry_is_fresh(entry: dict[str, Any], max_age_days: int) -> bool:
    """Accept last-known-good values after a successful daily source check.

    ``checked_at`` advances when FHSC statements are unchanged; ``refreshed_at``
    advances only when statement content changes and factors are recalculated.
    Version 1.0 entries stay usable during the cash-flow migration so intraday
    does not discard otherwise valid fundamental and growth scores.
    """
    checked_at = entry.get("checked_at") or entry.get("refreshed_at")
    if not checked_at:
        return False
    try:
        checked = datetime.fromisoformat(str(checked_at).replace("Z", "+00:00"))
        if checked.tzinfo is None:
            checked = checked.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) - checked <= timedelta(days=max_age_days)
    except (TypeError, ValueError):
        return False


def fundamental_ttl_days(config: dict[str, Any], now: datetime | None = None) -> int:
    """Match the legacy cron v2.0 finance cadence: 3d in earnings months, else 30d."""
    refresh = config.get("fundamental_refresh") or {}
    current = now or datetime.now(ICT)
    earnings_months = {int(value) for value in refresh.get("earnings_months", [])}
    if current.month in earnings_months:
        return int(refresh.get("earnings_max_age_days", 3))
    return int(refresh.get("max_age_days", 30))


def stale_fundamental_symbols(
    config: dict[str, Any], cache: dict[str, Any], now: datetime | None = None
) -> list[str]:
    ttl_days = fundamental_ttl_days(config, now)
    return [
        symbol for symbol in config["universe"]
        if not cache_entry_is_fresh(cache.get(symbol) or {}, ttl_days)
    ]


def refresh_fundamental_cache(
    config: dict[str, Any], limit: int | None = None, stale_only: bool = False,
    check_updates: bool = False, failed_only: bool = False,
    failed_from_run_id: str | None = None, max_minutes: float | None = None,
) -> dict[str, Any]:
    """Refresh FHSC statements or check the universe for changed reports.

    Daily maintenance reads statements after market close, but recalculates only
    changed content. Weekly refresh deliberately recalculates the full universe.

    ``max_minutes`` is a soft deadline (owner decision 22/12/2026, option C):
    once it passes, no new symbol starts; the rest keep their previous BCTC as
    ``deferred_deadline`` and the next daily check picks them up. The run then
    still scores and publishes, so BCTC never runs into the trading session
    and never makes the job hit its own timeout.
    """
    started = time.monotonic()
    deadline = started + max_minutes * 60 if max_minutes else None
    source_config = config["sources"]
    reference_source = source_config["reference"]
    fundamental_source = source_config["fundamental"]
    factor_cache = load_fundamental_cache(fundamental_source)
    ttl_days = fundamental_ttl_days(config)
    # Every materializing refresh also records the FHSC latest-statement
    # signature. Without it the first daily --check-updates after a weekly full
    # refresh saw no signature and recalculated all symbols (~2 hours on
    # 21/12/2026). The failed-only retry stays minimal for the rate limit.
    probe_statements = not failed_only
    if failed_only:
        if check_updates or stale_only or not failed_from_run_id:
            raise ValueError("Gen6 failed-only retry requires one exact source run ID")
        previous_status = json.loads(FUNDAMENTAL_STATUS_PATH.read_text(encoding="utf-8"))
        if str(previous_status.get("run_id")) != str(failed_from_run_id):
            raise ValueError("Gen6 failed-only retry source run ID mismatch")
        prior_symbols = previous_status.get("symbols") or {}
        configured = [
            symbol for symbol in config["universe"]
            if (prior_symbols.get(symbol) or {}).get("status") in {"failed", "failed_preserved"}
        ]
        if not configured:
            raise ValueError("Gen6 failed-only retry has no failed symbols")
    else:
        configured = list(config["universe"]) if check_updates else (
            stale_fundamental_symbols(config, factor_cache)
            if stale_only else list(config["universe"])
        )

    reference = Reference(reference_source).equity.list() if configured else pd.DataFrame()
    symbol_column = next((column for column in reference.columns if str(column).lower() == "symbol"), None)
    industry_column = next((column for column in reference.columns if str(column).lower() in {"industry", "industry_name", "icb_name", "icb_name3", "icb_name2"}), None)
    industry_map = {str(row[symbol_column]).upper(): str(row[industry_column]) for _, row in reference.iterrows()} if symbol_column and industry_column else {}
    if stale_only or failed_only:
        universe = list(config["universe"])
        selected = configured if limit is None else configured[:limit]
    else:
        if symbol_column is None: raise ValueError("SSI reference schema missing symbol column")
        available = {str(value).upper() for value in reference[symbol_column].dropna()}
        universe = [symbol for symbol in config["universe"] if symbol in available]
        selected = universe if limit is None else universe[:limit]

    def fetch_one(symbol: str) -> tuple[str, dict[str, Any], dict[str, Any] | None]:
        if deadline is not None and time.monotonic() >= deadline:
            return symbol, {
                "status": "deferred_deadline", "phase": "deadline",
                "probe_request_count": 0,
                "material_changed": False, "metadata_changed": False,
            }, factor_cache.get(symbol)
        if failed_only:
            # The FHSC source is shared across workflows. Retry a small set
            # serially with room for its per-source rate window to recover.
            time.sleep(7)
        previous = factor_cache.get(symbol)
        probe: dict[str, Any] | None = None
        probe_attempt = 0
        probe_request_count = 0
        if probe_statements:
            # The probe runs before the full read, so a report published in
            # between changes the next daily probe and is never missed.
            for probe_attempt in range(1, 4):
                probe = latest_statement_probe(symbol, fundamental_source)
                probe_request_count += int(probe.get("request_count", 0))
                if not probe.get("error"):
                    break
                if probe_attempt < 3:
                    time.sleep(probe_attempt)
        if check_updates:
            if probe and probe.get("error") and previous:
                return symbol, {
                    "status": "failed_preserved",
                    "attempt": probe_attempt,
                    "phase": "probe",
                    "probe_request_count": probe_request_count,
                    "type": probe["error"].get("type"),
                    "code": probe["error"].get("code"),
                }, previous

            if probe and not probe.get("error") and previous:
                previous_probe = previous.get("latest_statement_signature")
                has_growth_inputs = all(
                    key in previous for key in ("growth_revenue_yoy", "growth_profit_yoy")
                )
                # A symbol newly classed as financial (personal finance after
                # ADR-017) must be recalculated once: its cached cash flow used
                # the non-financial latest-quarter path.
                has_current_financial_formula = (
                    not is_financial_industry(industry_map.get(symbol))
                    or (
                        previous.get("cash_flow_formula_version") == CASH_FLOW_FORMULA_VERSION
                        and (
                            previous.get("cash_flow_source") != "FHSC"
                            or previous.get("cash_flow_reason") == "sector_cash_flow_ttm_unavailable"
                        )
                    )
                )
                if previous_probe == probe["signature"] and has_growth_inputs and has_current_financial_formula:
                    value = dict(previous)
                    value["checked_at"] = datetime.now(timezone.utc).isoformat()
                    value["latest_statement_signature"] = probe["signature"]
                    value["latest_statement_signatures"] = probe["statement_signatures"]
                    value["latest_statement_periods"] = probe["periods"]
                    value["latest_income_signature"] = probe["statement_signatures"]["income-statement"]
                    value["latest_income_period"] = probe["periods"]["income-statement"]
                    value["cash_flow_period"] = probe["periods"]["cash-flow"]
                    return symbol, {
                        "status": "unchanged",
                        "attempt": probe_attempt,
                        "phase": "probe",
                        "probe_request_count": probe_request_count,
                        "material_changed": False,
                        "metadata_changed": (
                            fundamental_period_metadata(previous) != fundamental_period_metadata(value)
                        ),
                    }, value

        last_result: dict[str, Any] | None = None
        for attempt in range(1, 4):
            last_result = fundamental_factors(
                symbol,
                fundamental_source,
                industry_map.get(symbol),
            )
            if not last_result.get("error"):
                checked_at = datetime.now(timezone.utc).isoformat()
                last_result["checked_at"] = checked_at
                last_result["refreshed_at"] = checked_at
                if probe and not probe.get("error"):
                    last_result["latest_statement_signature"] = probe["signature"]
                    last_result["latest_statement_signatures"] = probe["statement_signatures"]
                    # Full normalized statements are the primary period evidence.
                    # The source probe only fills fields the full reader lacks.
                    normalized_periods = last_result.get("latest_statement_periods") or {}
                    last_result["latest_statement_periods"] = {
                        kind: normalized_periods.get(kind) or period
                        for kind, period in probe["periods"].items()
                    }
                    last_result["latest_income_signature"] = probe["statement_signatures"]["income-statement"]
                    last_result["latest_income_period"] = (
                        last_result.get("latest_income_period")
                        or probe["periods"]["income-statement"]
                    )
                    last_result["cash_flow_period"] = (
                        last_result.get("cash_flow_period")
                        or probe["periods"]["cash-flow"]
                    )
                material_changed = (
                    fundamental_material_value(previous) != fundamental_material_value(last_result)
                )
                metadata_changed = (
                    fundamental_period_metadata(previous) != fundamental_period_metadata(last_result)
                )
                return symbol, {
                    "status": "updated",
                    "attempt": attempt,
                    "phase": "materialize",
                    "probe_attempt": probe_attempt,
                    "probe_request_count": probe_request_count,
                    "material_changed": material_changed,
                    "metadata_changed": metadata_changed,
                }, last_result
            if attempt < 3:
                error_code = (last_result.get("error") or {}).get("code")
                time.sleep(60 if failed_only and error_code == "VNSTOCK_SOURCE_RATE_LIMITED" else attempt)
        return symbol, {
            "status": "failed_preserved" if previous else "failed",
            "attempt": 3,
            "type": (last_result or {}).get("error", {}).get("type"),
            "code": (last_result or {}).get("error", {}).get("code"),
            "material_changed": False,
            "metadata_changed": False,
            "probe_request_count": probe_request_count,
        }, previous

    results: dict[str, Any] = {}
    workers = max(1, min(
        1 if failed_only else int((config.get("fundamental_refresh") or {}).get("max_workers", 1)),
        len(selected) or 1,
    ))
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="vnstock6-fundamental") as executor:
        fetched = list(executor.map(fetch_one, selected))
    for symbol, result, value in fetched:
        results[symbol] = result
        if value is not None:
            factor_cache[symbol] = value

    if selected:
        save_fundamental_cache(fundamental_source, factor_cache)
    counts = {
        "updated": sum(item["status"] == "updated" for item in results.values()),
        "unchanged": sum(item["status"] == "unchanged" for item in results.values()),
        "failed": sum(item["status"] == "failed" for item in results.values()),
        "failed_preserved": sum(item["status"] == "failed_preserved" for item in results.values()),
        "material_changed": sum(bool(item.get("material_changed")) for item in results.values()),
        "metadata_changed": sum(bool(item.get("metadata_changed")) for item in results.values()),
        "skipped_fresh": len(config["universe"]) - len(configured) if stale_only else 0,
        "skipped_not_failed": len(config["universe"]) - len(configured) if failed_only else 0,
        "deferred_deadline": sum(item["status"] == "deferred_deadline" for item in results.values()),
    }
    status = {
        "schema_version": 1, "generated_at": datetime.now(timezone.utc).isoformat(),
        "reference_source": reference_source.upper(), "fundamental_source": fundamental_source.upper(),
        "configured_symbols": len(config["universe"]), "reference_symbols_available": len(universe),
        "symbols_requested": len(selected), "cache_symbols": len(factor_cache),
        "stale_only": stale_only, "check_updates": check_updates,
        "failed_only": failed_only, "failed_from_run_id": failed_from_run_id,
        "ttl_days": ttl_days,
        "run_id": os.environ.get("GITHUB_RUN_ID"),
        "update_detection": (
            "failed_only_vnstock_source" if failed_only else
            "fhsc_latest_statements_limit_1" if check_updates else "full_materialize"
        ),
        "probe_statement_types": list(STATEMENT_TYPES) if probe_statements else [],
        "signatures_recorded": sum(
            bool((factor_cache.get(symbol) or {}).get("latest_statement_signature"))
            for symbol in results
        ),
        "probe_request_count": sum(
            int(item.get("probe_request_count", 0)) for item in results.values()
        ),
        "max_workers": workers,
        "max_minutes": max_minutes,
        "elapsed_minutes": round((time.monotonic() - started) / 60, 1),
        "deadline_reached": bool(counts["deferred_deadline"]),
        "counts": counts, "symbols": results,
    }
    status_path = FUNDAMENTAL_STATUS_PATH
    status_path.parent.mkdir(parents=True, exist_ok=True)
    status_path.write_text(dumps_json(status, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"VNStock6 fundamentals: {counts['updated']} updated, {counts['unchanged']} unchanged, "
        f"{counts['failed']} failed, {counts['failed_preserved']} preserved, "
        f"{counts['material_changed']} materially changed, "
        f"{counts['deferred_deadline']} deferred by the {max_minutes or 'no'}-minute deadline"
    )
    failures: dict[str, int] = {}
    for value in results.values():
        if value["status"] in ("failed", "failed_preserved"):
            reason = str(value.get("code") or value.get("type") or "UnknownError")
            failures[reason] = failures.get(reason, 0) + 1
    if failures:
        print(f"VNStock6 fundamentals failure reasons: {dumps_json(dict(sorted(failures.items())))}")
    return status

RAW_STATEMENT_PERIOD_NAMES = ("balance-sheet", "income-statement", "cash-flow")
RAW_FUNDAMENTAL_BASIS = "gen6_native_vnstock_quant_same_period"


def raw_statement_periods(frames: list[pd.DataFrame]) -> dict[str, str | None]:
    return {
        name: _latest_statement_period(frame)
        for name, frame in zip(RAW_STATEMENT_PERIOD_NAMES, frames)
    }


def raw_fundamental_entry(
    previous: dict[str, Any] | None, raw_periods: dict[str, str | None],
    raw_release_id: str, lineage: dict[str, str], checked_at: str,
) -> tuple[dict[str, Any], str]:
    """Gen6 BCTC for a shared-raw run: its own vnstock_quant result, same period only.

    vnstock_quant's community quota (30 calculations a day) cannot recompute
    100 symbols on every cycle. Gen6's native weekly refresh computes the
    quarterly ratios with vnstock_quant itself; a shared-raw run reuses that
    result only when the raw release reports the same statement periods. The
    native values and refresh metadata are never overwritten, so the native
    refresh keeps its own reuse and TTL logic.
    """
    entry = dict(previous or {})
    native = bool(previous) and previous.get("engine") == "vnstock_quant.fa" and not previous.get("error")
    native_periods = dict((previous or {}).get("latest_statement_periods") or {})
    if not native:
        status = "native_unavailable"
    elif all(raw_periods.get(name) for name in RAW_STATEMENT_PERIOD_NAMES) and all(
        native_periods.get(name) == raw_periods.get(name) for name in RAW_STATEMENT_PERIOD_NAMES
    ):
        status = "same_period"
    else:
        status = "period_mismatch"
    entry.update({
        "raw_release_id": raw_release_id,
        "raw_input_release_ids": dict(lineage),
        "normalization_policy_version": SHARED_INPUT_POLICY_VERSION,
        "raw_fundamental_check": {
            "status": status, "basis": RAW_FUNDAMENTAL_BASIS,
            "raw_periods": dict(raw_periods), "native_periods": native_periods,
            "checked_at": checked_at,
        },
    })
    return entry, status


def raw_scoring_factors(cached: dict[str, Any]) -> dict[str, Any]:
    """Withhold Gen6 BCTC from a shared-raw run unless the periods match."""
    check = cached.get("raw_fundamental_check") or {}
    if check.get("status") == "same_period":
        return cached
    reason = f"gen6_native_bctc_{check.get('status') or 'unchecked'}"
    return {
        **cached,
        "fundamental": None, "growth": None, "cash_flow": None, "cash_flow_score": None,
        "growth_revenue_yoy": None, "growth_profit_yoy": None, "ratios": {},
        "fundamental_reason": reason, "growth_reason": reason, "cash_flow_reason": reason,
    }


NATIVE_REFRESH_SUMMARY_FIELDS = (
    "generated_at", "update_detection", "check_updates", "symbols_requested",
    "probe_request_count", "signatures_recorded", "max_minutes", "elapsed_minutes",
    "deadline_reached", "counts",
)


def same_run_native_refresh(status_path: Path, run_id: str | None) -> dict[str, Any] | None:
    """Keep the native BCTC refresh summary of this run in the shared-raw status.

    The daily run refreshes BCTC natively and then checks the shared raw
    release; both write fundamental-status.json. Without this the raw check
    erased how the native refresh detected updates and what it recalculated.
    """
    if not run_id or not status_path.exists():
        return None
    try:
        previous = json.loads(status_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if str(previous.get("run_id")) != str(run_id) or "update_detection" not in previous:
        return None
    return {key: previous[key] for key in NATIVE_REFRESH_SUMMARY_FIELDS if key in previous}


def refresh_fundamental_cache_from_raw(
    config: dict[str, Any], raw: RawRelease, limit: int | None = None,
) -> dict[str, Any]:
    """Check one verified raw release against Gen6's own vnstock_quant BCTC."""
    source = config["sources"]["fundamental"]
    factor_cache = load_fundamental_cache(source)
    selected = list(config["universe"])
    if limit is not None:
        selected = selected[:limit]
    checked_at = str(raw.manifest.get("created_at") or datetime.now(timezone.utc).isoformat())
    statement_lineage = {
        endpoint: raw.dataset_release_ids[endpoint]
        for endpoint in ("balance_sheet", "income_statement", "cash_flow")
        if raw.dataset_release_ids.get(endpoint)
    }
    results: dict[str, Any] = {}
    for symbol in selected:
        raw_periods = raw_statement_periods(fundamental_frames(raw, symbol))
        entry, status = raw_fundamental_entry(
            factor_cache.get(symbol), raw_periods, raw.release_id, statement_lineage, checked_at,
        )
        factor_cache[symbol] = entry
        results[symbol] = {
            "status": status, "phase": "raw_release", "raw_release_id": raw.release_id,
            "raw_periods": raw_periods,
            "native_periods": entry["raw_fundamental_check"]["native_periods"],
        }
    save_fundamental_cache(source, factor_cache)
    counts = {
        status: sum(item["status"] == status for item in results.values())
        for status in ("same_period", "period_mismatch", "native_unavailable")
    }
    status = {
        "schema_version": 1, "generated_at": datetime.now(timezone.utc).isoformat(),
        "reference_source": "SSI", "fundamental_source": "FHSC",
        "input_layer": "shared_provider_raw", "raw_release_id": raw.release_id,
        "raw_cadence": raw.manifest.get("cadence"), "basis": RAW_FUNDAMENTAL_BASIS,
        "configured_symbols": len(config["universe"]),
        "symbols_requested": len(selected), "cache_symbols": len(factor_cache),
        "run_id": os.environ.get("GITHUB_RUN_ID"), "counts": counts, "symbols": results,
    }
    status_path = ROOT / "output" / "vnstock6" / "fundamental-status.json"
    native_refresh = same_run_native_refresh(status_path, status["run_id"])
    if native_refresh:
        status["native_refresh"] = native_refresh
    status_path.parent.mkdir(parents=True, exist_ok=True)
    status_path.write_text(dumps_json(status, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"VNStock6 raw fundamentals {raw.release_id}: {counts['same_period']} same period "
        f"(Gen6 vnstock_quant reused), {counts['period_mismatch']} period mismatch, "
        f"{counts['native_unavailable']} native unavailable"
    )
    return status

def intraday_turnover_value(frame: pd.DataFrame, trading_day: date) -> float | None:
    """Estimate matched value as sum of each intraday bar close times volume."""
    data = frame.reset_index()
    lowered = {str(column).lower(): column for column in data.columns}
    time_column = next((lowered[key] for key in ("time", "date", "datetime", "index") if key in lowered), None)
    close_column, volume_column = lowered.get("close"), lowered.get("volume")
    if time_column is None or close_column is None or volume_column is None:
        return None
    parsed = pd.to_datetime(data[time_column], errors="coerce")
    close = pd.to_numeric(data[close_column], errors="coerce")
    volume = pd.to_numeric(data[volume_column], errors="coerce")
    mask = parsed.dt.date == trading_day
    values = (close[mask] * volume[mask]).dropna()
    if values.empty:
        return None
    return finite(values.sum() * 1_000)


def fetch_intraday_ohlcv(
    equity: Any, symbol: str, market_source: str, trading_day: date, now: datetime,
    retries: int = 2,
) -> tuple[list[dict[str, Any]], float | None]:
    """Fetch current-session bars with two bounded retries for transient empties."""
    for attempt in range(max(0, retries) + 1):
        live = equity.ohlcv(
            start=trading_day.isoformat(), end=now.isoformat(), interval="5m", compat="v6"
        )
        live_rows = normalize_ohlcv(live, symbol, market_source)
        if any(row["date"] == trading_day.isoformat() for row in live_rows):
            return live_rows, intraday_turnover_value(live, trading_day)
        if attempt < max(0, retries):
            time.sleep(0.5 * (attempt + 1))
    raise ValueError(f"No current-session intraday OHLC for {symbol} from {market_source}")

def normalize_ohlcv(frame: pd.DataFrame, symbol: str, market_source: str) -> list[dict[str, Any]]:
    data = frame.reset_index()
    lowered = {str(column).lower(): column for column in data.columns}
    time_column = next((lowered[key] for key in ("time", "date", "datetime", "index") if key in lowered), None)
    required = {name: lowered.get(name) for name in ("open", "high", "low", "close", "volume")}
    if time_column is None or any(column is None for column in required.values()):
        raise ValueError(f"SSI OHLC schema unsupported for {symbol}: {list(data.columns)}")
    data["_parsed_time"] = pd.to_datetime(data[time_column], errors="coerce")
    data = data.dropna(subset=["_parsed_time"]).sort_values("_parsed_time")
    rows: dict[str, dict[str, Any]] = {}
    for _, source in data.iterrows():
        parsed = source["_parsed_time"]
        day = parsed.date().isoformat()
        values = {name: finite(source[column]) for name, column in required.items()}
        if any(values[name] is None for name in ("open", "high", "low", "close")):
            continue
        row = rows.get(day)
        if row is None:
            rows[day] = {
                "symbol": symbol, "date": day, "market_source": market_source.upper(),
                "pipeline_generation": 6, **values,
            }
            continue
        row["high"] = max(float(row["high"]), float(values["high"]))
        row["low"] = min(float(row["low"]), float(values["low"]))
        row["close"] = values["close"]
        if values["volume"] is not None:
            row["volume"] = float(row.get("volume") or 0) + float(values["volume"])
    return [rows[key] for key in sorted(rows)]


def normalize_vnindex_points(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Repair kpoint rows in Gen6's own VNINDEX cache; points are canonical.

    Older vnstock SSI index observations were persisted as 1.x kpoints while
    newer observations are 1xxx points.  Keeping both scales corrupts the
    index EMAs and every profile's market-context signal.  VNINDEX has never
    traded at 0.5-5 points, so a row whose whole OHLC sits in that band is a
    kpoint row even with no point-scale anchor (the raw-mode adapter wrote a
    fully kpoint cache on 2026-12-21 before ADR-019 addendum A).
    """
    normalized: list[dict[str, Any]] = []
    for row in rows:
        close = finite(row.get("close"))
        if close is None or not 0.5 <= close <= 5:
            normalized.append(row)
            continue
        prices = {key: finite(row.get(key)) for key in ("open", "high", "low", "close")}
        if any(value is None or not 0.5 <= value <= 5 for value in prices.values()):
            raise ValueError(f"GEN6_VNINDEX_AMBIGUOUS_PRICE_UNIT:{row.get('date')}")
        normalized.append({
            **row,
            **{key: float(value) * 1000 for key, value in prices.items()},
        })
    return normalized


def merge_ohlcv(symbol: str, incoming: list[dict[str, Any]]) -> list[dict[str, Any]]:
    path = OHLC_ROOT / f"{symbol}.json"
    existing = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    merged = {str(row.get("date")): row for row in existing if row.get("date")}
    merged.update({row["date"]: row for row in incoming})
    result = [merged[key] for key in sorted(merged)][-900:]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dumps_json(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return result


def rsi(series: pd.Series, periods: int = 14) -> float | None:
    delta = series.diff()
    gain = delta.clip(lower=0).rolling(periods).mean()
    loss = -delta.clip(upper=0).rolling(periods).mean()
    denominator = loss.iloc[-1]
    if pd.isna(denominator):
        return None
    if denominator == 0:
        return 100.0
    return finite(100 - (100 / (1 + gain.iloc[-1] / denominator)))


def score(symbol: str, rows: list[dict[str, Any]], version: str, snap_time: str, factors: dict[str, Any], weights: dict[str, float]) -> dict[str, Any]:
    frame = pd.DataFrame(rows).sort_values("date")
    if len(frame) < 50:
        raise ValueError(f"Insufficient OHLC history for {symbol}: {len(frame)}")
    close = pd.to_numeric(frame["close"], errors="coerce")
    volume = pd.to_numeric(frame["volume"], errors="coerce")
    latest = frame.iloc[-1]
    indicators = technical_indicators(frame)
    ema20, ema50, ema200 = indicators.get("ema20"), indicators.get("ema50"), indicators.get("ema200")
    rsi14 = indicators.get("rsi14")
    current = finite(latest["close"])
    return20 = finite((current / close.iloc[-21] - 1) * 100) if len(frame) >= 21 and current else None
    vol_ratio = finite(volume.iloc[-1] / volume.tail(20).mean())
    high52 = finite(pd.to_numeric(frame["high"], errors="coerce").tail(252).max())
    low52 = finite(pd.to_numeric(frame["low"], errors="coerce").tail(252).min())
    trend = (20 if current and ema20 and current > ema20 else -20) + (15 if ema20 and ema50 and ema20 > ema50 else -15)
    momentum = 0 if rsi14 is None else (15 if 45 <= rsi14 <= 70 else -12 if rsi14 > 75 else 10 if rsi14 < 30 else 0)
    breakout = 15 if return20 is not None and return20 > 5 else -15 if return20 is not None and return20 < -5 else 0
    liquidity = 5 if vol_ratio is not None and vol_ratio >= 1.2 else -5 if vol_ratio is not None and vol_ratio < 0.5 else 0
    availability = availability_score({
        "price": current, "ema20": ema20, "ema50": ema50, "rsi14": rsi14,
        "return20": return20, "volume_ratio": vol_ratio,
        "fundamental": factors.get("fundamental"), "growth": factors.get("growth"),
        "fundamental_reason": factors.get("fundamental_reason"),
        "growth_reason": factors.get("growth_reason"),
    }, weights)
    total, decision = availability["score"], availability["decision"]
    signal_date = str(latest["date"])
    raw_id = f"6|{latest.get('market_source')}|{symbol}|{signal_date}|{snap_time}|{version}"
    pred_id = f"v6_{hashlib.sha256(raw_id.encode()).hexdigest()[:24]}"
    return {
        "pred_id": pred_id, "symbol": symbol, "signal_date": signal_date, "snap_time": snap_time,
        "scoring_version": version, "decision": decision, "score_trade": total, "total_score": total,
        "price": current, "confidence": "HIGH" if abs(total) >= 55 else "MEDIUM" if abs(total) >= 25 else "LOW",
        "pipeline_generation": 6, "reference_source": "SSI", "market_source": str(latest.get("market_source") or "UNKNOWN"),
        "fundamental_source": "FHSC", "data_origin": "native",
        "flow": "vnstock6_native", "universe_variant": "vn100-cutover", "registry_version": 2,
        "ema20": ema20, "ema50": ema50, "ema200": ema200, "rsi_14": rsi14,
        "return_20d": return20, "vol_ma_ratio": vol_ratio, "high_52w": high52, "low_52w": low52,
        "s_trend_st": trend, "s_momentum_native": momentum, "s_breakout_native": breakout,
        "s_volume_native": liquidity,
        "fundamental_status": "scored" if factors.get("fundamental") is not None else "excluded",
        "quant_indicators": indicators, "fundamental_metrics": factors,
        "calculation_engine": "vnstock_quant", "calculation_version": "1.0.0",
        "scoring_reference": "vnstock-production-factor-contract",
        **availability,
    }


REGIME_FALLBACK_METHOD = "prior_close_ema_fallback"


def raw_live_index_level(raw: RawRelease, signal_date: str) -> tuple[float | None, str | None]:
    """Latest complete in-session VNINDEX 5m close from the raw release (ADR-019)."""
    best: tuple[str, float] | None = None
    for row in raw.rows("index_ohlcv_intraday", "VNINDEX"):
        stamp = str(
            row.get("time") or row.get("datetime") or row.get("timestamp")
            or row.get("date") or row.get("trading_date") or ""
        ).replace("/", "-")
        if stamp[:10] != signal_date:
            continue
        values = [finite(row.get(key)) for key in ("open", "high", "low", "close", "volume")]
        if any(value is None for value in values):
            continue
        if best is None or stamp >= best[0]:
            best = (stamp, float(values[3]))
    return (best[1], "intraday_5m") if best else (None, None)


def score_v4_profiles(
    symbol: str, rows: list[dict[str, Any]], versions: list[str], snap_time: str,
    fundamentals: dict[str, Any], index_rows: list[dict[str, Any]],
    market: dict[str, Any] | None = None, snapshot_at: str | None = None,
    run_kind: str = "intraday", live_index_level: float | None = None,
    live_index_source: str | None = None,
) -> list[dict[str, Any]]:
    frame = pd.DataFrame(rows).sort_values("date")
    if len(frame) < 50:
        raise ValueError(f"Insufficient OHLC history for {symbol}: {len(frame)}")
    latest = frame.iloc[-1]
    quant = technical_indicators(frame)
    current = finite(latest["close"])
    signal_date = str(latest["date"])
    regime_info = classify_regime(index_rows, signal_date)
    # ADR-019: today's VNINDEX vs yesterday's close decides the regime; the
    # prior-close EMA rule above stays only as the fallback and for the
    # prior-close evidence fields (relative strength uses its return_20d).
    live = live_index_regime(index_rows, signal_date, live_index_level, live_index_source)
    regime_info = {
        **regime_info,
        "regime": live["regime"] or regime_info["regime"],
        "reason": live.get("method") if live["regime"] else REGIME_FALLBACK_METHOD,
    }
    live_fields = {
        key: live.get(key) for key in (
            "vnindex_live_close", "vnindex_live_as_of", "vnindex_live_source", "vnindex_prev_close",
            "vnindex_chg_pct_today", "vnindex_chg_pct_yesterday", "vnindex_return_20d_live",
        )
    }
    live_fields["market_regime_live"] = live["regime"]
    live_fields["market_regime_reason"] = live["reason"]
    indicators = indicator_snapshot(frame, quant, regime_info.get("return_20d"))
    market = market or {}
    market_raw = market.get("raw") or {}
    turnover_as_of = str(market_raw.get("session_turnover_as_of") or "")
    exact_turnover = finite(market_raw.get("session_turnover_value"))
    estimate_as_of = str(market_raw.get("intraday_turnover_as_of") or "")
    intraday_turnover = finite(market_raw.get("intraday_turnover_value_estimate"))
    if exact_turnover is not None and turnover_as_of == signal_date:
        indicators["adtv_bil"] = exact_turnover / 1_000_000_000
        indicators["session_turnover_bil"] = exact_turnover / 1_000_000_000
        indicators["liquidity_source"] = "SSI_SESSION_STATS"
        indicators["turnover_quality"] = "exact"
        indicators["turnover_as_of"] = turnover_as_of
        indicators["turnover_checked_at"] = market_raw.get("session_turnover_checked_at")
    elif intraday_turnover is not None and estimate_as_of == signal_date:
        indicators["adtv_bil"] = intraday_turnover / 1_000_000_000
        indicators["session_turnover_bil"] = intraday_turnover / 1_000_000_000
        indicators["liquidity_source"] = "SSI_OHLCV_ESTIMATE"
        indicators["turnover_quality"] = "estimated"
        indicators["turnover_as_of"] = estimate_as_of
        indicators["turnover_checked_at"] = market_raw.get("intraday_turnover_checked_at")
    else:
        indicators["liquidity_source"] = "SSI_OHLCV_ESTIMATE"
        indicators["turnover_quality"] = "estimated"
        indicators["turnover_as_of"] = signal_date
        indicators["turnover_checked_at"] = None
    foreign_as_of = str(market_raw.get("foreign_as_of") or "")
    foreign_net_1d = (
        finite(market_raw.get("foreign_net_1d"))
        if foreign_as_of == signal_date else None
    )
    turnover_bil = finite(indicators.get("session_turnover_bil"))
    foreign_ratio = (
        foreign_net_1d / (turnover_bil * 1_000_000_000)
        if foreign_net_1d is not None and turnover_bil and turnover_bil > 0 else None
    )
    if foreign_ratio is not None and abs(foreign_ratio) > 1:
        foreign_ratio = None
    # ADR-026: P/E and P/B at this row's price join fund_core.
    valuation = valuation_metrics(
        current, fundamentals.get("listed_shares"),
        fundamentals.get("net_profit_ttm"), fundamentals.get("equity_parent_latest"),
    )
    fundamentals = {**fundamentals, **valuation}
    signals = signal_values(indicators, fundamentals, regime_info["regime"], market, snap_time)
    depth_metrics = depth_wall_metrics(market, finite(indicators.get("entry")))
    # ADR-022: on a provider-raw release Gen 6 scores insider (90-day window)
    # and depth_wall (trade tape) under the production definitions, and keeps
    # its previous definitions as a legacy view for comparison.
    definitions = apply_production_definitions(signals, market, finite(indicators.get("entry")))
    signals = definitions["signals"]
    legacy_signals = definitions["legacy_signals"]
    # ADR-025: the old v4 TRADE extras, on this session's foreign value and tape.
    trade_tape = market.get("trade_tape") or {}
    extras = trade_extra_points(
        foreign_net_1d, foreign_ratio, snap_time, trade_tape, finite(indicators.get("vol_ma_ratio")),
    )
    order_flow_tape = {key: trade_tape.get(key) for key in ORDER_FLOW_TAPE_FIELDS}
    order_flow_tape["of_tape_usable"] = trade_tape.get("of_tape_usable") is True
    output: list[dict[str, Any]] = []
    for version in versions:
        factors = factor_values(signals, PROFILES[version]["extras"], "trade")
        hold_factors = factor_values(signals, PROFILES[version]["extras"], "hold")
        scored = score_profile(version, factors, regime_info["regime"], hold_factors, extras)
        # Points shown are the points applied: profiles without extras (v4.19) get 0.
        applied_extras = dict(extras) if PROFILES[version]["extras"] else {**extras, "ff_intra_flag_pts": 0, "of_bp_pts": 0}
        legacy_fields: dict[str, Any] = {}
        if definitions["windowed"]:
            legacy_view = {
                **signals, "s_insider": legacy_signals["insider"], "s_depth_wall": legacy_signals["depth_wall"],
            }
            legacy_scored = score_profile(
                version, factor_values(legacy_view, PROFILES[version]["extras"], "trade"),
                regime_info["regime"], factor_values(legacy_view, PROFILES[version]["extras"], "hold"), extras,
            )
            legacy_fields = {
                "legacy_signals": dict(legacy_signals),
                "score_trade_legacy": legacy_scored["score_trade"],
                "score_hold_legacy": legacy_scored["score_hold"],
                "decision_legacy": legacy_scored["decision"],
                "confidence_legacy": legacy_scored["confidence"],
                "n_supergroups_aligned_legacy": legacy_scored["n_supergroups_aligned"],
                "legacy_contract": dict(LEGACY_CONTRACT),
            }
        raw_id = f"6|{latest.get('market_source')}|{symbol}|{signal_date}|{snap_time}|{version}"
        is_buy = scored["decision"] in {"BUY", "STRONG BUY"}
        levels = {key: indicators.get(key) if is_buy else None for key in ("entry", "stop", "tp1", "tp2")}
        ratios = fundamentals.get("ratios") or {}
        output.append({
            "pred_id": f"v6_{hashlib.sha256(raw_id.encode()).hexdigest()[:24]}",
            "symbol": symbol, "signal_date": signal_date, "snap_time": snap_time,
            "snapshot_at": snapshot_at, "run_kind": run_kind,
            "data_as_of": snap_time if run_kind == "intraday" else "15:00",
            "scoring_version": version, "price": current,
            "pipeline_generation": 6, "reference_source": "SSI",
            "market_source": str(latest.get("market_source") or "UNKNOWN"),
            "fundamental_source": "FHSC", "data_origin": "native",
            "flow": "vnstock6_native_v4_profiles", "universe_variant": "vn100-hose",
            "registry_version": 3, "gate_version": 7,
            "regime_as_of": regime_info.get("as_of"), "regime_method": regime_info.get("reason"),
            "market_regime": regime_info.get("regime"),
            "vnindex_close": finite(regime_info.get("close")),
            "vnindex_ema20": finite(regime_info.get("ema20")),
            "vnindex_ema50": finite(regime_info.get("ema50")),
            "vnindex_ema200": finite(regime_info.get("ema200")),
            **live_fields,
            **indicators, **levels, **signals, **scored,
            **{key: value for key, value in depth_metrics.items() if key != "score"},
            "ff_intra_net": foreign_net_1d, "ff_intra_ratio": foreign_ratio,
            **applied_extras, **order_flow_tape,
            "foreign_trend_20d": finite(market_raw.get("foreign_trend_20d")),
            "foreign_accel_5v20": finite(market_raw.get("foreign_accel_5v20")),
            "foreign_momentum_rows": finite(market_raw.get("foreign_momentum_rows")),
            "foreign_net_1d": foreign_net_1d,
            "foreign_net_5d": finite(market_raw.get("foreign_net_5d")),
            "foreign_net_20d": finite(market_raw.get("foreign_net_20d")),
            "foreign_as_of": foreign_as_of or None,
            "foreign_source": (market.get("endpoint_sources") or {}).get("foreign_flow"),
            "proprietary_net_5d": finite(market_raw.get("proprietary_net_5d")),
            "proprietary_net_20d": finite(market_raw.get("proprietary_net_20d")),
            "proprietary_row_count": finite(market_raw.get("proprietary_row_count")),
            "proprietary_usable_rows": finite(market_raw.get("proprietary_usable_rows")),
            "proprietary_as_of": market_raw.get("proprietary_as_of"),
            "proprietary_source": (market.get("endpoint_sources") or {}).get("proprietary_flow"),
            "proprietary_flow_status": market.get("proprietary_flow_status"),
            "proprietary_flow_checked_at": market.get("proprietary_flow_checked_at"),
            "proprietary_flow_refreshed_at": market.get("proprietary_flow_refreshed_at"),
            "insider_buy_count": finite(market_raw.get("insider_buy_count")),
            "insider_sell_count": finite(market_raw.get("insider_sell_count")),
            "insider_row_count": finite(market_raw.get("insider_row_count")),
            "insider_unclassified_count": finite(market_raw.get("insider_unclassified_count")),
            "insider_as_of": market_raw.get("insider_as_of"),
            "insider_source": (market.get("endpoint_sources") or {}).get("insider_deal"),
            "insider_deal_status": market.get("insider_deal_status"),
            "insider_deal_checked_at": market.get("insider_deal_checked_at"),
            "insider_deal_refreshed_at": market.get("insider_deal_refreshed_at"),
            "order_book_source": (market.get("endpoint_sources") or {}).get("order_book"),
            "order_book_observed_source": (market.get("endpoint_sources") or {}).get("observed_order_book")
            or (market.get("endpoint_sources") or {}).get("order_book"),
            "depth_status": market.get("depth_status"),
            "depth_signal_date": market.get("depth_signal_date"),
            "depth_snap_time": market.get("depth_snap_time"),
            "depth_captured_at": market.get("depth_captured_at"),
            "order_flow_source": "SSI_OHLCV_PHASE_VOLUME",
            "order_flow_as_of": f"{signal_date} {snap_time}",
            "fundamental_score": signals.get("s_fund_core"), "growth_score": signals.get("s_growth_core"),
            "growth_revenue_yoy": finite(fundamentals.get("growth_revenue_yoy")),
            "growth_profit_yoy": finite(fundamentals.get("growth_profit_yoy")),
            "growth_effective_yoy": (
                finite(fundamentals.get("growth")) * 0.25
                if finite(fundamentals.get("growth")) is not None else None
            ),
            "growth_input_count": sum(
                finite(fundamentals.get(key)) is not None
                for key in ("growth_revenue_yoy", "growth_profit_yoy")
            ),
            "growth_period": fundamentals.get("latest_income_period")
            or (fundamentals.get("latest_statement_periods") or {}).get("income-statement"),
            "ratio_roe": ratios.get("RT_PRT_ROE"), "ratio_roa": ratios.get("RT_PRT_ROA"),
            "ratio_gross_margin": ratios.get("RT_PRT_GROSS_MARGIN"), "ratio_net_margin": ratios.get("RT_PRT_NET_MARGIN"),
            "ratio_current": ratios.get("RT_LQD_CR"), "ratio_debt_equity": ratios.get("RT_LEV_DE"),
            **valuation,
            "net_profit_ttm": finite(fundamentals.get("net_profit_ttm")),
            "equity_parent_latest": finite(fundamentals.get("equity_parent_latest")),
            "cash_flow_operating": fundamentals.get("cash_flow_operating"),
            "cash_flow_quality": fundamentals.get("cash_flow_quality"),
            "cash_flow_score": fundamentals.get("cash_flow_score"),
            "cash_flow_source": fundamentals.get("cash_flow_source") or "FHSC",
            "cash_flow_period": fundamentals.get("cash_flow_period")
            or (fundamentals.get("latest_statement_periods") or {}).get("cash-flow"),
            "cash_flow_refreshed_at": fundamentals.get("cash_flow_refreshed_at") or fundamentals.get("refreshed_at"),
            "market_indicator_sources": market.get("endpoint_sources") or {},
            "fundamental_status": ("stale_cache_scored" if fundamentals.get("cache_stale") else "scored") if signals.get("s_fund_core") is not None else "excluded",
            "quant_indicators": quant, "fundamental_metrics": fundamentals,
            "technical_engine": quant.get("engine"),
            "technical_version": quant.get("version"),
            "technical_fallback_indicators": list(quant.get("fallback_indicators") or []),
            "calculation_engine": "vnstock_quant+gen6_v4_profiles", "calculation_version": "1.4.0",
            "signal_contract_version": SIGNAL_CONTRACT_VERSION,
            "signal_definition_version": definitions["definition_version"],
            "signal_definitions": dict(definitions["definitions"]),
            **definitions["evidence"], **legacy_fields,
            "scoring_reference": "vnstock-v4.17-v4.18-v4.19-factor-architecture",
        })
    return output


def update_vnindex(market_source: str, today: date) -> list[dict[str, Any]]:
    existing = json.loads(VNINDEX_PATH.read_text(encoding="utf-8")) if VNINDEX_PATH.exists() else []
    start = (today - timedelta(days=550)).isoformat()
    if existing:
        start = (date.fromisoformat(str(existing[-1]["date"])[:10]) - timedelta(days=14)).isoformat()
    frame = Market(market_source).index("VNINDEX").ohlcv(start=start, interval="1D", compat="v6")
    incoming = normalize_ohlcv(frame, "VNINDEX", market_source)
    merged = {str(row["date"]): row for row in existing if row.get("date")}
    merged.update({row["date"]: row for row in incoming})
    rows = normalize_vnindex_points([merged[key] for key in sorted(merged)][-900:])
    VNINDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    VNINDEX_PATH.write_text(dumps_json(rows, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return rows


def shared_raw_pred_id(row: dict[str, Any], raw_release_id: str) -> str:
    """Prediction id for a row calculated from one shared SSI raw release.

    A native vnstock batch and a shared-raw batch can carry the same date,
    snap label and market source (both 15:00 postmarket, for example). The
    release id keeps them distinct so the ledger never overwrites one
    observation with another (ADR-018).
    """
    raw_id = (
        f"6|{row.get('market_source')}|{row.get('symbol')}|{row.get('signal_date')}|"
        f"{row.get('snap_time')}|{row.get('scoring_version')}|raw:{raw_release_id}"
    )
    return f"v6_{hashlib.sha256(raw_id.encode()).hexdigest()[:24]}"


def append_jsonl(path: Path, rows: list[dict[str, Any]], key: str) -> int:
    existing: dict[str, dict[str, Any]] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                item = json.loads(line)
                existing[str(item.get(key))] = item
    before = len(existing)
    existing.update({str(row[key]): row for row in rows})
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(dumps_json(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in existing.values())
    path.write_text(body, encoding="utf-8")
    return len(existing) - before


def defer_unfinalized_daily_close(
    expected_date: date,
    market_date: date,
    raw_release_id: str | None = None,
) -> None:
    """Keep the last valid snapshot when SSI daily bars are not finalized yet."""
    status_path = ROOT / "output" / "vnstock6" / "native-status.json"
    if not status_path.exists():
        raise RuntimeError(
            "VNSTOCK6_DAILY_SOURCE_NOT_FINALIZED_AND_NO_VALID_SNAPSHOT:"
            f"{market_date.isoformat()}:{expected_date.isoformat()}"
        )

    status = json.loads(status_path.read_text(encoding="utf-8"))
    status["daily_close"] = {
        "status": "deferred_source_not_finalized",
        "expected_date": expected_date.isoformat(),
        "market_date": market_date.isoformat(),
        "raw_release_id": raw_release_id,
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }
    status_path.write_text(
        dumps_json(status, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        "VNStock6 daily close deferred: "
        f"VNINDEX daily latest={market_date.isoformat()}, "
        f"expected={expected_date.isoformat()}; keeping last valid snapshot"
    )


def run_native(
    config: dict[str, Any], force: bool, intraday: bool = False,
    refresh_slow_market: bool = False, raw_release_id: str | None = None,
    backfill_ohlcv: bool = False,
) -> None:
    if backfill_ohlcv and (intraday or raw_release_id):
        raise ValueError("GEN6_EQUITY_HISTORY_BACKFILL_REQUIRES_NATIVE_POSTMARKET")
    now = datetime.now(ICT)
    today = now.date()
    if today.isoformat() < config["cutover_date"] and not force:
        raise RuntimeError("VNStock6 cutover date has not been reached")
    source_config = config["sources"]
    reference_source = source_config["reference"]
    # SSI remains the only OHLCV source. Slow FHSC proprietary/insider calls
    # are daily-only; intraday consumes their last-known-good cache.
    market_sources = [source_config["market"]["primary"]]
    fundamental_source = source_config["fundamental"]
    universe = list(config["universe"])
    predictions: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    source_counts: dict[str, int] = {source.upper(): 0 for source in market_sources}
    factor_cache = load_fundamental_cache(fundamental_source)
    raw = RawRelease.load(raw_release_id) if raw_release_id else None
    raw_equity_frames = accumulated_market_frames(raw, "ohlcv") if raw else {}
    raw_index_frames = accumulated_market_frames(raw, "index_ohlcv") if raw else {}
    # ADR-026: listed shares and industries from the release's own SSI equity list.
    raw_listed_shares = reference_listed_shares(raw) if raw else {}
    raw_industries = reference_industries(raw) if raw else {}
    if raw:
        restored_cash_flow = 0
    else:
        factor_cache, restored_cash_flow = overlay_legacy_cash_flow(factor_cache, universe)
    market_cache = load_market_factor_cache()
    raw_session = raw.market_session() if raw else None
    raw_has_depth = bool(raw and raw.dataset_release_ids.get("order_book"))
    expected_fundamental_lineage = {
        endpoint: raw.dataset_release_ids[endpoint]
        for endpoint in ("balance_sheet", "income_statement", "cash_flow")
        if raw and raw.dataset_release_ids.get(endpoint)
    }
    if raw and fundamental_cache_needs_raw_refresh(
        factor_cache, universe, expected_fundamental_lineage,
    ):
        # This is calculation-only: rebuild Gen 6 fundamentals from the stored
        # provider raw release, without collecting or calling SSI/FHSC again.
        refresh_fundamental_cache_from_raw(config, raw)
        factor_cache = load_fundamental_cache(fundamental_source)
        restored_cash_flow = 0
    if raw:
        # Gen6 remains the benchmark and may use its own audited historical
        # BCTC cache to fill gaps in a provider-raw release. This is Gen6-owned
        # fallback only: SSI must collect/cache FHSC fundamentals independently
        # and must never read this calculated Gen6 overlay at runtime.
        factor_cache, restored_cash_flow = overlay_legacy_cash_flow(factor_cache, universe)
    if raw:
        index_frame = raw_index_frames.get("VNINDEX")
        if index_frame is None or index_frame.empty:
            index_frame = raw.frame("index_ohlcv", "VNINDEX")
        index_incoming = normalize_ohlcv(index_frame, "VNINDEX", reference_source)
        existing_index = json.loads(VNINDEX_PATH.read_text(encoding="utf-8")) if VNINDEX_PATH.exists() else []
        index_rows, _ = select_ohlcv_history(
            index_incoming, existing_index, str(raw_session["market_signal_date"]),
        )
        index_rows = normalize_vnindex_points(index_rows)
        persisted_index = {str(row["date"]): row for row in existing_index if row.get("date")}
        persisted_index.update({row["date"]: row for row in index_incoming})
        VNINDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
        VNINDEX_PATH.write_text(
            dumps_json(normalize_vnindex_points([persisted_index[key] for key in sorted(persisted_index)][-900:]), ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
    else:
        index_rows = update_vnindex(reference_source, today)
    market_date = (
        date.fromisoformat(str(raw_session["market_signal_date"]))
        if raw_session else today if intraday else date.fromisoformat(str(index_rows[-1]["date"])[:10])
    )
    expected_date = expected_finalized_session(today)
    if not raw and not intraday and market_date < expected_date and not force:
        defer_unfinalized_daily_close(
            expected_date,
            market_date,
            raw.release_id if raw else None,
        )
        return
    if raw:
        market_factors = market_factors_from_raw(
            raw, universe, market_date, slow_cache=market_cache,
            refresh_slow=refresh_slow_market, fetch_depth=intraday or raw_has_depth,
        )
    else:
        market_factors = collect_market_factors(
            universe, market_date, int((config.get("market_indicators") or {}).get("max_workers", 4)),
            slow_cache=market_cache, refresh_slow=refresh_slow_market,
            fetch_depth=intraday,
        )
    snapshot_at = (
        datetime.fromisoformat(str(raw_session["market_observed_at"]).replace("Z", "+00:00"))
        if raw_session else datetime.now(ICT)
    )
    snap_time = str(raw_session["market_snap_time"]) if raw_session else scoring_snap_time(snapshot_at, intraday)
    if intraday or raw_has_depth:
        stamp_live_depth_metadata(
            market_factors, market_date, snap_time, snapshot_at.astimezone(timezone.utc).isoformat(),
        )
    run_kind = "intraday" if intraday else "postmarket"
    versions = list(config.get("scoring_versions") or [config["scoring_version"]])
    unknown_versions = [version for version in versions if version not in PROFILES]
    if unknown_versions:
        raise ValueError(f"Unsupported Gen6 scoring profiles: {unknown_versions}")
    max_age_days = fundamental_ttl_days(config, now)
    live_index_level, live_index_source = (
        raw_live_index_level(raw, market_date.isoformat()) if raw else (None, None)
    )
    for symbol in universe:
        attempts = []
        cached = factor_cache.get(symbol)
        if raw:
            # Never mix a calculated cache entry from another raw release into
            # this run. A missing factor is preferable to a divergent signal;
            # the dashboard will surface the resulting null in amber.
            cached = cache_entry_for_raw(cached, expected_fundamental_lineage)
            if cached:
                cached = raw_scoring_factors(cached)
        if cached:
            factors = dict(cached)
            factors["cache_stale"] = not cache_entry_is_fresh(cached, max_age_days)
        else:
            factors = {
                "fundamental": None, "growth": None, "cash_flow": None,
                "ratios": {}, "statements": {}, "cache_stale": False,
                "fundamental_reason": "fundamental_cache_unavailable",
                "growth_reason": "fundamental_cache_unavailable",
                "cash_flow_reason": "fundamental_cache_unavailable",
                "engine": "vnstock_quant.fa", "version": "1.0.0",
            }
        if raw and (factors.get("raw_fundamental_check") or {}).get("status") == "same_period":
            # ADR-026: P/E and P/B inputs from this release's FHSC statements,
            # read by Gen6 itself; withheld with the rest of Gen6 BCTC when the
            # statement periods differ.
            balance_frame, income_frame, _ = fundamental_frames(raw, symbol)
            factors.update(valuation_inputs(
                balance_frame, income_frame, market_date.isoformat(), raw_industries.get(symbol),
            ))
            factors["listed_shares"] = raw_listed_shares.get(symbol)
            if is_financial_industry(raw_industries.get(symbol)):
                # ADR-029: revenue YoY for financial firms from the same FHSC
                # statements; growth is then the mean of revenue and profit.
                factors["growth_revenue_yoy"] = statement_revenue_growth(income_frame, market_date.isoformat())
                factors["growth"] = growth_value(factors["growth_revenue_yoy"], factors.get("growth_profit_yoy"))

        for market_source in market_sources:
            try:
                if raw:
                    frame = raw_equity_frames.get(symbol)
                    if frame is None or frame.empty:
                        frame = raw.frame("ohlcv", symbol)
                    incoming = normalize_ohlcv(frame, symbol, market_source)
                    intraday_turnover = None
                    if intraday:
                        live_frame = raw.frame("ohlcv_intraday", symbol)
                        live_rows = normalize_ohlcv(live_frame, symbol, market_source)
                        if not any(row["date"] == market_date.isoformat() for row in live_rows):
                            raise ValueError(f"No current-session raw intraday OHLC for {symbol}")
                        intraday_turnover = intraday_turnover_value(live_frame, market_date)
                        incoming.extend(live_rows)
                else:
                    start = market_fetch_start(
                        symbol, today, int(config["history_days"]),
                        backfill_start=EQUITY_HISTORY_BACKFILL_START if backfill_ohlcv else None,
                    )
                    equity = Market(market_source).equity(symbol)
                    frame = equity.ohlcv(start=start, interval="1D", compat="v6")
                    incoming = normalize_ohlcv(frame, symbol, market_source)
                    intraday_turnover = None
                    if intraday:
                        live_rows, intraday_turnover = fetch_intraday_ohlcv(
                            equity, symbol, market_source, today, now,
                        )
                        incoming.extend(live_rows)
                persisted_history = merge_ohlcv(symbol, incoming)
                if raw:
                    primary_history = {
                        str(row.get("date") or ""): row for row in incoming
                        if row.get("date") and str(row.get("date")) <= market_date.isoformat()
                    }
                    merged, history_metadata = select_ohlcv_history(
                        [primary_history[key] for key in sorted(primary_history)],
                        persisted_history, market_date.isoformat(),
                    )
                else:
                    merged = persisted_history
                    history_metadata = {
                        "history_policy_version": SHARED_INPUT_POLICY_VERSION,
                        "history_source": "vnstock_equity_history_backfill" if backfill_ohlcv else "provider_incremental_cache",
                        "history_fallback_used": False,
                        "history_selected_rows": len(merged),
                    }
                symbol_market = dict(market_factors.get(symbol) or {})
                if intraday_turnover is not None:
                    market_raw = dict(symbol_market.get("raw") or {})
                    market_raw.update({
                        "intraday_turnover_value_estimate": intraday_turnover,
                        "intraday_turnover_as_of": market_date.isoformat(),
                        "intraday_turnover_method": "sum_5m_close_x_volume",
                        "intraday_turnover_checked_at": snapshot_at.astimezone(timezone.utc).isoformat(),
                    })
                    symbol_market["raw"] = market_raw
                if str(symbol_market.get("depth_signal_date") or "") != str(merged[-1]["date"]):
                    symbol_market["s_depth_wall"] = None
                scored_rows = score_v4_profiles(
                    symbol, merged, versions, snap_time, factors, index_rows,
                    symbol_market, snapshot_at.isoformat(), run_kind,
                    live_index_level, live_index_source,
                )
                for scored_row in scored_rows:
                    scored_row.update(history_metadata)
                if raw:
                    for scored_row in scored_rows:
                        scored_row["raw_release_id"] = raw.release_id
                        scored_row["pred_id"] = shared_raw_pred_id(scored_row, raw.release_id)
                        scored_row["input_layer"] = "shared_provider_raw"
                        scored_row["market_observed_at"] = raw_session["market_observed_at"]
                        scored_row["collected_at"] = raw.manifest.get("created_at")
                        scored_row["collection_cadence"] = raw.manifest.get("cadence")
                        scored_row["raw_input_release_ids"] = dict(raw.dataset_release_ids)
                        scored_row["shared_input_policy_version"] = SHARED_INPUT_POLICY_VERSION
                        scored_row.update(history_metadata)
                predictions.extend(scored_rows)
                source_counts[market_source.upper()] += 1
                break
            except Exception as exc:
                attempts.append({"source": market_source.upper(), "type": type(exc).__name__, "code": getattr(exc, "code", None)})
        else:
            errors.append({"symbol": symbol, "attempts": attempts})

    successful_symbols = len({row["symbol"] for row in predictions})
    if successful_symbols < int(config["minimum_coverage"]):
        raise RuntimeError(f"VNStock6 coverage {successful_symbols}/{len(universe)} below minimum; errors={errors[:10]}")
    partition = PRED_ROOT / f"{predictions[0]['signal_date']}.jsonl"
    added = append_jsonl(partition, predictions, "pred_id")
    primary_rows = [row for row in predictions if row.get("scoring_version") == config["scoring_version"]]
    if intraday:
        for row in primary_rows:
            depth = finite(row.get("s_depth_wall"))
            if depth is None:
                continue
            target = market_factors.setdefault(str(row["symbol"]), {})
            target["s_depth_wall"] = depth
    if intraday or refresh_slow_market:
        save_market_factor_cache(market_factors)
    indicator_coverage = {
        key: sum(row.get(key) is not None for row in primary_rows)
        for key in ("s_ff_net", "s_of_phasefix", "s_prop_5d", "s_insider", "s_depth_wall", "s_cf_core")
    }
    status = {
        "schema_version": 1, "generated_at": datetime.now(timezone.utc).isoformat(),
        "raw_release_id": raw.release_id if raw else None,
        "input_layer": "shared_provider_raw" if raw else "direct_provider",
        "raw_cadence": raw.manifest.get("cadence") if raw else None,
        "scoring_version": config["scoring_version"], "scoring_versions": versions, "universe_size": len(universe),
        "sources": {"reference": reference_source.upper(), "market_counts": source_counts, "fundamental": fundamental_source.upper()},
        "fundamental_status": "cache_scored", "fundamental_cache_max_age_days": max_age_days,
        "fundamental_cache_symbols": len(factor_cache),
        "cash_flow_overlay_symbols": restored_cash_flow,
        "slow_market_cache_symbols": len(market_cache), "slow_market_refreshed": refresh_slow_market,
        "market_factor_date": market_date.isoformat(),
        "fundamental_stale_cache_used": sum(
            bool(value) and not cache_entry_is_fresh(value, max_age_days)
            for value in factor_cache.values()
        ),
        "fundamental_symbols_refreshed": 0,
        "market_indicator_coverage": indicator_coverage,
        "session_stats_probe": next((
            value.get("session_stats_probe") for value in market_factors.values()
            if value.get("session_stats_probe")
        ), None),
        "depth_input_coverage": sum(
            bool((value.get("raw") or {}).get("order_book"))
            and finite((value.get("raw") or {}).get("average_trade_size")) is not None
            and (value.get("raw") or {}).get("trade_size_as_of") == market_date.isoformat()
            for value in market_factors.values()
        ),
        "successful_symbols": successful_symbols, "prediction_rows": len(predictions),
        "vnindex_rows": len(index_rows), "failed_symbols": errors, "records_added": added,
    }
    if not intraday:
        status["daily_close"] = {
            "status": "finalized",
            "expected_date": today.isoformat(),
            "market_date": market_date.isoformat(),
            "raw_release_id": raw.release_id if raw else None,
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }
    status_path = ROOT / "output" / "vnstock6" / "native-status.json"
    status_path.parent.mkdir(parents=True, exist_ok=True)
    status_path.write_text(dumps_json(status, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"VNStock6 native: {successful_symbols}/{len(universe)} symbols, "
        f"{len(predictions)} prediction rows, {added} new predictions"
    )


def evaluate(config: dict[str, Any]) -> None:
    predictions = []
    for path in sorted(PRED_ROOT.glob("*.jsonl")):
        predictions.extend(json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
    outcomes: list[dict[str, Any]] = []
    bars_by_symbol: dict[str, list[dict[str, Any]]] = {}
    for prediction in predictions:
        symbol = prediction["symbol"]
        if symbol not in bars_by_symbol:
            bars_by_symbol[symbol] = json.loads((OHLC_ROOT / f"{symbol}.json").read_text(encoding="utf-8"))
        bars = bars_by_symbol[symbol]
        later = [row for row in bars if str(row.get("date")) > prediction["signal_date"]]
        # ADR-028: close-to-close on one bar series, as SSI attach_outcomes.
        # The stored OHLC is re-adjusted after corporate actions, so dividing a
        # later adjusted close by the snapshot price created false returns.
        entry = next((finite(row.get("close")) for row in bars
                      if str(row.get("date")) == prediction["signal_date"]), None)
        if not entry or not later:
            continue
        row = {"pred_id": prediction["pred_id"], "symbol": prediction["symbol"], "scoring_version": config["scoring_version"], "lens": "trade", "pipeline_generation": 6, "market_source": prediction.get("market_source"), "n_bars": len(later), "eval_date": later[-1]["date"]}
        row["scoring_version"] = prediction["scoring_version"]
        for horizon in (1, 3, 5, 10):
            row[f"ret_{horizon}d"] = round((float(later[horizon - 1]["close"]) / entry - 1) * 100, 6) if len(later) >= horizon else None
        outcomes.append(row)
    if outcomes:
        by_month: dict[str, list[dict[str, Any]]] = {}
        for row in outcomes:
            by_month.setdefault(str(row["eval_date"])[:7], []).append(row)
        for month, rows in by_month.items():
            append_jsonl(OUTCOME_ROOT / f"{month}.jsonl", rows, "pred_id")
    print(f"VNStock6 outcomes updated: {len(outcomes)}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("run", "evaluate", "fundamentals"))
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--intraday", action="store_true")
    parser.add_argument("--refresh-slow-market", action="store_true")
    parser.add_argument("--raw-release-id")
    parser.add_argument("--backfill-ohlcv", action="store_true")
    parser.add_argument("--fundamental-limit", type=int)
    parser.add_argument("--stale-only", action="store_true")
    parser.add_argument("--check-updates", action="store_true")
    parser.add_argument("--failed-only", action="store_true")
    parser.add_argument("--failed-from-run-id")
    parser.add_argument(
        "--max-minutes", type=float,
        help="Soft deadline for a BCTC refresh: no new symbol starts after it",
    )
    args = parser.parse_args()
    config = load_config()
    if args.command == "run":
        run_native(
            config, args.force, args.intraday, args.refresh_slow_market,
            args.raw_release_id, args.backfill_ohlcv,
        )
    elif args.command == "fundamentals":
        if args.raw_release_id:
            refresh_fundamental_cache_from_raw(
                config, RawRelease.load(args.raw_release_id), args.fundamental_limit
            )
        else:
            refresh_fundamental_cache(
                config, args.fundamental_limit, args.stale_only, args.check_updates,
                args.failed_only, args.failed_from_run_id, args.max_minutes,
            )
    else:
        evaluate(config)


if __name__ == "__main__":
    main()
