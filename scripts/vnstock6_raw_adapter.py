"""Gen6 adapters for immutable SSI/FHSC provider-raw releases.

This module never imports SSI scoring. It exposes raw provider rows to Gen6,
which continues to calculate its own vnstock_quant and profile factors.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd

try:
    from ssi_raw_store import ENDPOINTS, RAW_ROOT, RELEASE_RE, read_dataset, read_endpoint_with_fallback, resolve_market_session, verify_release
    from shared_normalization import POLICY_VERSION, expand_fhsc_wide_statement, select_preferred_foreign_rows
    from vnstock6_market_factors import (
        average_trade_size, foreign_score, insider_score, proprietary_score,
        rows_for_date, session_turnover_value,
    )
    from vnstock6_signal_definitions import insider_window, tape_session
except ModuleNotFoundError:  # package import used by unit tests
    from scripts.ssi_raw_store import ENDPOINTS, RAW_ROOT, RELEASE_RE, read_dataset, read_endpoint_with_fallback, resolve_market_session, verify_release
    from scripts.shared_normalization import POLICY_VERSION, expand_fhsc_wide_statement, select_preferred_foreign_rows
    from scripts.vnstock6_market_factors import (
        average_trade_size, foreign_score, insider_score, proprietary_score,
        rows_for_date, session_turnover_value,
    )
    from scripts.vnstock6_signal_definitions import insider_window, tape_session

# SSI raw equity OHLC is VND; Gen6 works in kVND. SSI raw VNINDEX is already
# in points, Gen6's own index scale, so index endpoints are never rescaled.
KVND_PRICE_ENDPOINTS = frozenset({"ohlcv", "ohlcv_intraday"})


@dataclass(frozen=True)
class RawRelease:
    release_id: str
    release_dir: Path
    manifest: dict[str, Any]
    datasets: dict[str, dict[str, dict[str, Any]]]
    dataset_release_ids: dict[str, str]

    @classmethod
    def load(cls, release_id: str, raw_root: Path = RAW_ROOT) -> "RawRelease":
        if not RELEASE_RE.fullmatch(str(release_id)):
            raise ValueError("INVALID_PROVIDER_RAW_RELEASE_ID")
        release_dir = raw_root / "releases" / release_id
        manifest = verify_release(release_dir)
        datasets: dict[str, dict[str, dict[str, Any]]] = {}
        dataset_release_ids: dict[str, str] = {}
        for endpoint in ENDPOINTS:
            values, source_release_id = read_endpoint_with_fallback(release_dir, endpoint)
            if source_release_id and values:
                dataset_release_ids[endpoint] = source_release_id
            for envelope in values:
                symbol = str(envelope.get("symbol") or "__all__").upper()
                datasets.setdefault(endpoint, {})[symbol] = envelope
        return cls(release_id, release_dir, manifest, datasets, dataset_release_ids)

    def envelope(self, endpoint: str, symbol: str | None = None) -> dict[str, Any]:
        key = str(symbol or "__all__").upper()
        return dict((self.datasets.get(endpoint) or {}).get(key) or {})

    def rows(self, endpoint: str, symbol: str | None = None) -> list[dict[str, Any]]:
        envelope = self.envelope(endpoint, symbol)
        return [dict(row) for row in envelope.get("rows") or [] if isinstance(row, dict)]

    def frame(self, endpoint: str, symbol: str | None = None) -> pd.DataFrame:
        frame = pd.DataFrame(self.rows(endpoint, symbol))
        if endpoint in KVND_PRICE_ENDPOINTS:
            # Direct SSI stores official equity prices in VND. Gen6's indicator
            # and turnover contracts use kVND, identical to vnstock compat=v6.
            # Index endpoints are already in points and stay unscaled.
            lowered = {str(column).lower(): column for column in frame.columns}
            for name in ("open", "high", "low", "close"):
                column = lowered.get(name)
                if column is not None:
                    frame[column] = pd.to_numeric(frame[column], errors="coerce") / 1000.0
        return frame

    def market_session(self) -> dict[str, Any]:
        return resolve_market_session(self.release_dir, self.manifest)


def accumulated_market_frames(raw: RawRelease, endpoint: str) -> dict[str, pd.DataFrame]:
    """Accumulate canonical real raw through one release; latest observation wins."""
    if endpoint not in {"ohlcv", "index_ohlcv"}:
        raise ValueError(f"UNSUPPORTED_ACCUMULATED_MARKET_ENDPOINT:{endpoint}")
    relative = ENDPOINTS[endpoint][1]
    by_symbol: dict[str, dict[str, dict[str, Any]]] = {}
    for manifest_path in sorted(raw.release_dir.parent.glob("*/manifest.json")):
        candidate = manifest_path.parent
        if candidate.name > raw.release_id or not (candidate / relative).is_file():
            continue
        verify_release(candidate)
        for envelope in read_dataset(candidate, relative):
            symbol = str(
                envelope.get("symbol") or ("VNINDEX" if endpoint == "index_ohlcv" else "")
            ).upper()
            if not symbol:
                continue
            for row in envelope.get("rows") or []:
                if not isinstance(row, dict):
                    continue
                observed = str(
                    row.get("time") or row.get("date") or row.get("trading_date") or ""
                )[:10]
                if observed:
                    by_symbol.setdefault(symbol, {})[observed] = dict(row)
    output: dict[str, pd.DataFrame] = {}
    for symbol, dated in by_symbol.items():
        frame = pd.DataFrame([dated[day] for day in sorted(dated)])
        if endpoint in KVND_PRICE_ENDPOINTS:
            lowered = {str(column).lower(): column for column in frame.columns}
            for name in ("open", "high", "low", "close"):
                column = lowered.get(name)
                if column is not None:
                    frame[column] = pd.to_numeric(frame[column], errors="coerce") / 1000.0
        output[symbol] = frame
    return output


def reference_industries(raw: RawRelease) -> dict[str, str]:
    rows = raw.rows("reference")
    if not rows:
        return {}
    data = pd.DataFrame(rows)
    lowered = {str(column).lower(): column for column in data.columns}
    symbol_column = lowered.get("symbol")
    industry_column = next((lowered[key] for key in (
        "industry", "industry_name", "icb_name", "icb_name3", "icb_name2"
    ) if key in lowered), None)
    if symbol_column is None or industry_column is None:
        return {}
    return {
        str(row[symbol_column]).upper(): str(row[industry_column])
        for _, row in data.iterrows()
        if row.get(symbol_column) not in (None, "") and row.get(industry_column) not in (None, "")
    }


def reference_listed_shares(raw: RawRelease) -> dict[str, float]:
    """Listed shares per symbol from the release's SSI equity list (ADR-026)."""
    shares: dict[str, float] = {}
    for row in raw.rows("reference"):
        lowered = {str(key).lower(): value for key, value in row.items()}
        symbol = str(lowered.get("symbol") or lowered.get("ticker") or lowered.get("code") or "").upper()
        raw_value = lowered.get("listed_share")
        if raw_value is None:
            raw_value = lowered.get("listed_shares")
        try:
            number = float(raw_value)
        except (TypeError, ValueError):
            continue
        if symbol and math.isfinite(number):
            shares[symbol] = number
    return shares


def _normalize_statement(frame: pd.DataFrame, kind: str | None = None) -> pd.DataFrame:
    """Map provider aliases to the long-frame contract expected by fa.Dataset.

    FHSC's direct endpoint is wide (one row per year/quarter, Vietnamese line
    keys). Expand it through the shared input normalizer first so periods and
    line items exist; Gen6 still derives its own factors from these rows.
    """
    data = frame.copy()
    lowered = {str(column).lower(): column for column in data.columns}
    has_line_id = any(alias in lowered for alias in ("id", "item_id", "line_code"))
    if kind and not has_line_id and {"year", "quarter"} <= set(lowered):
        data = pd.DataFrame(
            expand_fhsc_wide_statement(data.to_dict(orient="records"), kind),
            columns=["report_period", "item_id", "item_value", "basis"],
        )
        lowered = {str(column).lower(): column for column in data.columns}
    rename: dict[Any, str] = {}
    for target, aliases in {
        "period": ("period", "report_period"),
        "id": ("id", "item_id", "line_code"),
        "value": ("value", "item_value"),
    }.items():
        source = next((lowered[alias] for alias in aliases if alias in lowered), None)
        if source is not None and source != target:
            rename[source] = target
    return data.rename(columns=rename)


def fundamental_frames(raw: RawRelease, symbol: str) -> list[pd.DataFrame]:
    return [_normalize_statement(raw.frame(endpoint, symbol), kind) for endpoint, kind in (
        ("balance_sheet", "balance"), ("income_statement", "income"), ("cash_flow", "cash"),
    )]


def _cached_base(cached: dict[str, Any] | None) -> dict[str, Any]:
    # Provider-raw runs never seed signals from Gen6 calculated cache. Slow and
    # missing-symbol fallback is resolved once in shared_raw_collector.
    return {
        "refreshed_at": raw_time(cached or {}), "errors": {}, "endpoint_sources": {}, "raw": {},
        "s_ff_net": None, "s_depth_wall": None,
        "depth_signal_date": None, "depth_snap_time": None, "depth_captured_at": None,
        "depth_status": "not_available", "s_prop_5d": None, "s_insider": None,
        "proprietary_flow_status": "not_available", "proprietary_flow_checked_at": None,
        "proprietary_flow_refreshed_at": None, "insider_deal_status": "not_available",
        "insider_deal_checked_at": None, "insider_deal_refreshed_at": None,
        "shared_input_policy_version": POLICY_VERSION,
    }


def raw_time(value: dict[str, Any]) -> str | None:
    return value.get("refreshed_at") or value.get("generated_at")


def market_factors_from_raw(
    raw: RawRelease, symbols: list[str], signal_date: date,
    slow_cache: dict[str, dict[str, Any]] | None = None,
    refresh_slow: bool = False, fetch_depth: bool = True,
) -> dict[str, dict[str, Any]]:
    """Apply Gen6 factor formulas to raw endpoint rows without provider calls."""
    slow_cache = slow_cache or {}
    checked_at = str(raw.manifest.get("created_at") or "")
    output: dict[str, dict[str, Any]] = {}
    for symbol in symbols:
        cached = slow_cache.get(symbol) or {}
        result = _cached_base(cached)
        result["refreshed_at"] = checked_at
        result["raw_release_id"] = raw.release_id
        result["raw_input_release_ids"] = dict(raw.dataset_release_ids)

        foreign_rows, foreign_source = select_preferred_foreign_rows(
            raw.rows("foreign_flow", symbol), raw.rows("foreign_flow_fhsc", symbol),
            signal_date.isoformat(),
        )
        if foreign_rows:
            score, metrics = foreign_score(foreign_rows)
            if score is not None:
                result["s_ff_net"] = score
                result["raw"].update(metrics)
                result["endpoint_sources"]["foreign_flow"] = foreign_source
        else:
            result["errors"]["foreign_flow"] = {
                "type": "StaleOrEmptyData", "required_date": signal_date.isoformat(),
            }

        stats_rows = rows_for_date(raw.rows("session_stats", symbol), signal_date)
        all_active_rows = raw.rows("active_session", symbol)
        active_rows = rows_for_date(all_active_rows, signal_date)
        average = average_trade_size(stats_rows)
        if stats_rows:
            turnover = session_turnover_value(stats_rows)
            if turnover is not None:
                result["raw"].update({
                    "session_turnover_value": turnover,
                    "session_turnover_as_of": signal_date.isoformat(),
                    "session_turnover_checked_at": checked_at,
                })
                result["endpoint_sources"]["session_turnover"] = "SSI_SESSION_STATS"
            if average:
                result["endpoint_sources"]["trade_size"] = "SSI"
                result["raw"]["trade_size_as_of"] = signal_date.isoformat()
        if not average:
            average = average_trade_size(active_rows)
            if average:
                result["endpoint_sources"]["trade_size"] = "FHSC"
                result["raw"]["trade_size_as_of"] = signal_date.isoformat()
            elif all_active_rows:
                result["errors"]["active_session_fhsc"] = {
                    "type": "StaleOrUndatedData", "required_date": signal_date.isoformat(),
                }

        proprietary_rows = raw.rows("proprietary_flow", symbol)
        proprietary_envelope = raw.envelope("proprietary_flow", symbol)
        insider_rows = raw.rows("insider_deal", symbol)
        insider_envelope = raw.envelope("insider_deal", symbol)
        if proprietary_rows:
            score, metrics = proprietary_score(proprietary_rows)
            result["proprietary_flow_checked_at"] = checked_at
            result["raw"].update(metrics)
            if score is not None:
                result["s_prop_5d"] = score
                result["endpoint_sources"]["proprietary_flow"] = (
                    "FHSC_RAW_FALLBACK" if proprietary_envelope.get("resolved_from_release_id")
                    else "FHSC"
                )
                result["proprietary_flow_status"] = "available"
                result["proprietary_flow_refreshed_at"] = checked_at



        if insider_rows:
            score, metrics = insider_score(insider_rows)
            result["insider_deal_checked_at"] = checked_at
            result["raw"].update(metrics)
            if score is not None:
                result["s_insider"] = score
                result["endpoint_sources"]["insider_deal"] = (
                    "FHSC_RAW_FALLBACK" if insider_envelope.get("resolved_from_release_id")
                    else "FHSC"
                )
                result["insider_deal_status"] = "available"
                result["insider_deal_refreshed_at"] = checked_at
        # ADR-022: Gen 6's own production inputs for insider (90-day window,
        # confirmed-empty neutral) and depth_wall (same-session trade tape).
        result["insider_window"] = insider_window(
            insider_envelope, signal_date.isoformat(), release_id=raw.release_id,
        )
        result["trade_tape"] = tape_session(raw.envelope("trade_tape", symbol), signal_date.isoformat())

        live_order_book = raw.rows("order_book", symbol) if fetch_depth else []
        order_envelope = raw.envelope("order_book", symbol)
        order_fallback = bool(order_envelope.get("resolved_from_release_id"))
        order_row_date = str(
            (live_order_book[-1].get("time") or live_order_book[-1].get("date") or "")
            if live_order_book else ""
        )[:10]
        order_fetched_date = str(order_envelope.get("fetched_at") or "")[:10]
        order_current = (
            (not order_row_date or order_row_date == signal_date.isoformat())
            and (not order_fallback or order_fetched_date == signal_date.isoformat())
        )
        if live_order_book:
            observed_source = "FHSC_RAW_SESSION_CACHE" if order_fallback else "FHSC"
            result["endpoint_sources"]["observed_order_book"] = observed_source
            result["raw"]["observed_order_book"] = live_order_book
        order_book = live_order_book if order_current else []
        if order_book and average:
            result["endpoint_sources"]["order_book"] = (
                "FHSC_RAW_SESSION_CACHE" if order_fallback else "FHSC"
            )
            if order_fallback:
                captured_at = str(order_envelope.get("fetched_at") or "")
                row_time = str(live_order_book[-1].get("time") or live_order_book[-1].get("date") or "")
                if len(row_time) >= 16 and "T" in row_time:
                    cached_snap_time = row_time[11:16]
                else:
                    try:
                        cached_snap_time = datetime.fromisoformat(captured_at.replace("Z", "+00:00")).astimezone(
                            timezone(timedelta(hours=7))
                        ).strftime("%H:%M")
                    except ValueError:
                        cached_snap_time = None
                result.update({
                    "depth_signal_date": signal_date.isoformat(),
                    "depth_snap_time": cached_snap_time,
                    "depth_captured_at": captured_at or None,
                    "depth_status": "same_session_raw_cache",
                })
            else:
                result["depth_status"] = "live_ready"
        else:
            result["depth_status"] = (
                "stale_order_book" if live_order_book and not order_current else
                "missing_trade_size" if live_order_book else "missing_order_book"
            )
        result["raw"].update({"average_trade_size": average, "order_book": order_book})
        result["endpoint_rows"] = {
            "foreign_flow": len(foreign_rows), "session_stats": len(stats_rows),
            "order_book": len(order_book), "proprietary_flow": len(proprietary_rows),
            "insider_deal": len(insider_rows),
        }
        result["session_stats_probe"] = {
            "status": "raw_release", "release_id": raw.release_id,
        }
        output[symbol] = result
    return output
