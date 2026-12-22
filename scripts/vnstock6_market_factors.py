"""Approved Gen6 foreign-flow and bid/ask factors with endpoint provenance."""
from __future__ import annotations

import math
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from typing import Any

import numpy as np
import pandas as pd
from vnstock import Market

UTC = timezone.utc


def finite(value: Any) -> float | None:
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def _records(frame: Any) -> list[dict[str, Any]]:
    if frame is None:
        return []
    if isinstance(frame, pd.DataFrame):
        return frame.reset_index().to_dict("records")
    if isinstance(frame, dict):
        return [frame]
    return list(frame) if isinstance(frame, list) else []


def _value(row: dict[str, Any], *names: str) -> Any:
    normalized = {str(key).lower().replace(" ", "_"): value for key, value in row.items()}
    for name in names:
        if name in normalized:
            return normalized[name]
    return None


def _nested_value(row: dict[str, Any], side: str, field: str = "value") -> float | None:
    payload = _value(row, side)
    if not isinstance(payload, dict):
        return None
    total = payload.get("total")
    if isinstance(total, dict):
        nested = finite(total.get(field))
        if nested is not None:
            return nested
    return finite(payload.get(field))


def _sum(rows: list[dict[str, Any]], *names: str) -> float | None:
    side = (
        "buy" if any("buy" in name for name in names)
        else "sell" if any("sell" in name for name in names)
        else "net" if any("net" in name for name in names)
        else None
    )
    values = []
    for row in rows:
        number = finite(_value(row, *names))
        if number is None and side:
            number = _nested_value(row, side)
        values.append(number)
    values = [value for value in values if value is not None]
    return sum(values) if values else None


def _net_value(row: dict[str, Any]) -> float | None:
    net = finite(_value(
        row, "foreign_net_value", "net_val", "net_value",
        "total_foreign_net_value", "fr_net_value_total", "proprietary_net_value",
    ))
    if net is None:
        net = _nested_value(row, "net")
    if net is not None:
        return net
    buy = finite(_value(
        row, "foreign_buy_value", "buy_val", "buy_value",
        "total_foreign_buy_value", "fr_buy_value_total", "proprietary_buy_value",
    ))
    sell = finite(_value(
        row, "foreign_sell_value", "sell_val", "sell_value",
        "total_foreign_sell_value", "fr_sell_value_total", "proprietary_sell_value",
    ))
    buy = buy if buy is not None else _nested_value(row, "buy")
    sell = sell if sell is not None else _nested_value(row, "sell")
    return buy - sell if buy is not None and sell is not None else None


def _as_of(rows: list[dict[str, Any]]) -> str | None:
    """Return source-provided date text without guessing endpoint semantics."""
    dates = [value for row in rows if (value := _row_date(row))]
    return max(dates) if dates else None


def _row_date(row: dict[str, Any]) -> str | None:
    execution = _value(row, "execution")
    if isinstance(execution, dict) and execution.get("date") not in (None, ""):
        return str(execution["date"])[:10]
    value = _value(
        row, "time", "date", "trading_date", "deal_date",
        "transaction_date", "public_date", "report_date",
    )
    return str(value)[:10] if value not in (None, "") else None


def rows_for_date(rows: list[dict[str, Any]], target: date) -> list[dict[str, Any]]:
    """Keep only source rows that explicitly belong to the requested session."""
    wanted = target.isoformat()
    return [row for row in rows if _row_date(row) == wanted]


def _sort_by_date(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(rows, key=lambda row: _row_date(row) or "")


def foreign_score(rows: list[dict[str, Any]]) -> tuple[float | None, dict[str, Any]]:
    """Match the v4 foreign 5/20-session bands, using actual daily values."""
    if not rows:
        return None, {}
    rows = _sort_by_date(rows)
    latest, recent = rows[-20:], rows[-5:]
    buy5 = _sum(recent, "foreign_buy_value", "buy_val", "buy_value", "total_foreign_buy_value", "fr_buy_value_total")
    sell5 = _sum(recent, "foreign_sell_value", "sell_val", "sell_value", "total_foreign_sell_value", "fr_sell_value_total")
    net5 = _sum(recent, "foreign_net_value", "net_val", "net_value", "total_foreign_net_value", "fr_net_value_total")
    if net5 is None and buy5 is not None and sell5 is not None:
        net5 = buy5 - sell5
    net20 = _sum(latest, "foreign_net_value", "net_val", "net_value", "total_foreign_net_value", "fr_net_value_total")
    if net20 is None:
        buy20 = _sum(latest, "foreign_buy_value", "buy_val", "buy_value", "total_foreign_buy_value", "fr_buy_value_total")
        sell20 = _sum(latest, "foreign_sell_value", "sell_val", "sell_value", "total_foreign_sell_value", "fr_sell_value_total")
        if buy20 is not None and sell20 is not None:
            net20 = buy20 - sell20
    if net5 is None:
        return None, {}
    turnover = abs(buy5 or 0) + abs(sell5 or 0)
    intensity = net5 / turnover if turnover else 0.0
    raw = 0
    if abs(intensity) >= 0.10:
        aligned = net20 is not None and (net20 > 0) == (net5 > 0)
        raw = (10 if abs(intensity) >= 0.30 and aligned else 5) * (1 if net5 > 0 else -1)
    momentum = foreign_momentum(latest)
    trend, accel = momentum["foreign_trend_20d"], momentum["foreign_accel_5v20"]
    if trend is not None and accel is not None and trend * accel > 0:
        raw += 5 if trend > 0 else -5
    return round(max(-15, min(15, raw)) / 15 * 6), {
        "foreign_net_1d": _net_value(rows[-1]),
        "foreign_as_of": str(_value(rows[-1], "time", "date", "trading_date") or "")[:10] or None,
        "foreign_net_5d": net5, "foreign_net_20d": net20, "foreign_intensity": intensity,
        **momentum,
    }


def foreign_momentum(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The old v4 snapshot's ff_trend and ff_acceleration (ADR-025).

    ``ff_trend`` is the least-squares slope of the daily foreign net value and
    ``ff_acceleration`` the 5-session mean less the window mean, both in VND
    billion rounded to 2 decimals, as ``steps/v2f_step_snapshot.py`` did;
    the window is the same 20 sessions as ``foreign_net_20d``.
    """
    net = [value for value in (_net_value(row) for row in rows) if value is not None]
    if len(net) < 5:
        return {"foreign_trend_20d": None, "foreign_accel_5v20": None, "foreign_momentum_rows": len(net)}
    series = np.asarray(net, dtype=float)
    slope = float(np.polyfit(np.arange(len(series)), series, 1)[0])
    mean = float(series.mean())
    accel = round((float(series[-5:].mean()) - mean) / 1e9, 2) if mean != 0 else 0.0
    return {"foreign_trend_20d": round(slope / 1e9, 2), "foreign_accel_5v20": accel, "foreign_momentum_rows": len(net)}


def proprietary_score(rows: list[dict[str, Any]]) -> tuple[float | None, dict[str, Any]]:
    if not rows:
        return None, {}
    rows = _sort_by_date(rows)
    nets: list[float] = []
    for row in rows[-20:]:
        net = _net_value(row)
        if net is not None:
            nets.append(net)
    metadata: dict[str, Any] = {
        "proprietary_row_count": len(rows),
        "proprietary_usable_rows": len(nets),
        "proprietary_as_of": _as_of(rows),
    }
    if not nets:
        return None, metadata
    net5, net20 = sum(nets[-5:]) / 1e9, sum(nets) / 1e9
    trend = (sum(nets[-5:]) / 5) - (sum(nets[-10:-5]) / 5) if len(nets) >= 10 else 0
    raw = 10 if net5 > 5 and net20 > 0 and trend > 0 else 5 if net5 > 2 else 2 if net5 > .5 else 0 if net5 > -.5 else -2 if net5 > -2 else -5 if net5 > -5 else -10
    return round(raw / 10 * 3), {
        "proprietary_net_5d": sum(nets[-5:]), "proprietary_net_20d": sum(nets), **metadata,
    }


def insider_score(rows: list[dict[str, Any]]) -> tuple[float | None, dict[str, Any]]:
    if not rows:
        return None, {}
    buy = sell = unclassified = 0
    for row in rows:
        # FHSC's current v6 payload names the direction "side" while older
        # cache/bootstrap rows use "transaction_type". Both are provider raw
        # aliases for the same field and must produce the same Gen6 score.
        kind = str(_value(row, "transaction_type", "deal_type", "type", "side") or "").lower()
        if any(word in kind for word in ("mua", "buy", "purchase", "acqui")):
            buy += 1
        elif any(word in kind for word in ("b\u00e1n", "ban", "sell", "dispos")):
            sell += 1
        else:
            unclassified += 1
    metadata = {
        "insider_buy_count": buy, "insider_sell_count": sell,
        "insider_row_count": len(rows), "insider_unclassified_count": unclassified,
        "insider_as_of": _as_of(rows),
    }
    if buy + sell == 0:
        return None, metadata
    net = buy - sell
    score = 5 if net >= 3 else 3 if net >= 1 else 0 if net == 0 else -3 if net >= -2 else -5
    return round(score / 5 * 2), metadata


def average_trade_size(rows: list[dict[str, Any]]) -> float | None:
    """Compute the v4 depth denominator from SSI session aggregate fields."""
    if not rows:
        return None
    row = rows[-1]
    buy = _value(row, "buy") if isinstance(_value(row, "buy"), dict) else {}
    sell = _value(row, "sell") if isinstance(_value(row, "sell"), dict) else {}
    buy_volume = finite(_value(row, "total_buy_trade_volume", "active_buy_volume", "total_trade_buy"))
    sell_volume = finite(_value(row, "total_sell_trade_volume", "active_sell_volume", "total_trade_sell"))
    buy_count = finite(_value(row, "total_buy_trade", "buy_order_count", "total_buy"))
    sell_count = finite(_value(row, "total_sell_trade", "sell_order_count", "total_sell"))
    buy_volume = buy_volume if buy_volume is not None else finite(buy.get("volume")) or 0.0
    sell_volume = sell_volume if sell_volume is not None else finite(sell.get("volume")) or 0.0
    buy_count = buy_count if buy_count is not None else finite(buy.get("order_count")) or 0.0
    sell_count = sell_count if sell_count is not None else finite(sell.get("order_count")) or 0.0
    count = buy_count + sell_count
    return (buy_volume + sell_volume) / count if count > 0 else None


def session_turnover_value(rows: list[dict[str, Any]]) -> float | None:
    """Return exact accumulated session turnover in VND from SSI aggregates."""
    if not rows:
        return None
    return finite(_value(rows[-1], "total_value", "total_match_value", "matched_value"))


def _error(exc: Exception) -> dict[str, Any]:
    return {"type": type(exc).__name__, "code": getattr(exc, "code", None), "action": getattr(exc, "action", None)}


def probe_session_stats(
    symbols: list[str], today: date, probe_count: int = 3,
) -> tuple[bool, dict[str, Any]]:
    """Probe whether SSI has published current-session daily statistics."""
    preferred = [symbol for symbol in ("FPT", "HPG", "SSI") if symbol in symbols]
    sample = (preferred + [symbol for symbol in symbols if symbol not in preferred])[:max(1, probe_count)]
    empty: list[str] = []
    errors: list[dict[str, Any]] = []
    for symbol in sample:
        try:
            rows = _records(Market("ssi").equity(symbol).session_stats(
                start=today.isoformat(), end=today.isoformat(), compat="v6", floating=2
            ))
            if rows_for_date(rows, today):
                return True, {"status": "available", "symbols": sample, "available_symbol": symbol}
            empty.append(symbol)
        except Exception as exc:
            errors.append({"symbol": symbol, **_error(exc)})
    if len(empty) == len(sample):
        return False, {"status": "circuit_open_empty", "symbols": sample, "empty_symbols": empty}
    return True, {"status": "probe_inconclusive", "symbols": sample, "empty_symbols": empty, "errors": errors}

def fetch_symbol(
    symbol: str, today: date, cached_slow: dict[str, Any] | None = None,
    refresh_slow: bool = False, fetch_depth: bool = True, slow_retries: int = 3,
    fetch_session_stats: bool = True,
) -> dict[str, Any]:
    """Fetch fast endpoints and preserve slow FHSC factors between daily refreshes."""
    # FHSC has sparse per-symbol proprietary sessions. Use the same 45-calendar-
    # day window as the independent SSI collector so a 20-session score can use
    # 20 actual provider rows instead of silently scoring a shorter history.
    start, end = (today - timedelta(days=45)).isoformat(), today.isoformat()
    cached_slow = cached_slow or {}
    cached_raw = cached_slow.get("raw") or {}
    cached_depth_current = cached_slow.get("depth_signal_date") == today.isoformat()
    cached_order_book = _records(cached_raw.get("order_book")) if cached_depth_current else []
    cached_average = (
        finite(cached_raw.get("average_trade_size"))
        if cached_depth_current and cached_raw.get("trade_size_as_of") == today.isoformat()
        else None
    )
    cached_depth_complete = bool(
        cached_order_book and cached_average and cached_average > 0
        and finite(cached_slow.get("s_depth_wall")) is not None
        and str(cached_slow.get("depth_captured_at") or "").strip()
    )
    checked_at = datetime.now(UTC).isoformat()
    result: dict[str, Any] = {
        "refreshed_at": checked_at, "errors": {},
        "endpoint_sources": {}, "raw": {}, "s_ff_net": None,
        "s_depth_wall": finite(cached_slow.get("s_depth_wall")) if cached_depth_complete else None,
        "depth_signal_date": cached_slow.get("depth_signal_date") if cached_depth_complete else None,
        "depth_snap_time": cached_slow.get("depth_snap_time") if cached_depth_complete else None,
        "depth_captured_at": cached_slow.get("depth_captured_at") if cached_depth_complete else None,
        "depth_status": "same_session_cache" if cached_depth_complete else "not_available",
        "s_prop_5d": finite(cached_slow.get("s_prop_5d")),
        "s_insider": finite(cached_slow.get("s_insider")),
        "proprietary_flow_status": cached_slow.get("proprietary_flow_status"),
        "proprietary_flow_checked_at": cached_slow.get("proprietary_flow_checked_at"),
        "proprietary_flow_refreshed_at": cached_slow.get("proprietary_flow_refreshed_at"),
        "insider_deal_status": cached_slow.get("insider_deal_status"),
        "insider_deal_checked_at": cached_slow.get("insider_deal_checked_at"),
        "insider_deal_refreshed_at": cached_slow.get("insider_deal_refreshed_at"),
    }
    for key in (
        "proprietary_net_5d", "proprietary_net_20d", "proprietary_row_count",
        "proprietary_usable_rows", "insider_buy_count", "insider_sell_count",
        "insider_row_count", "insider_unclassified_count",
    ):
        value = finite(cached_raw.get(key))
        if value is not None:
            result["raw"][key] = value
    for key in ("proprietary_as_of", "insider_as_of"):
        if cached_raw.get(key) not in (None, ""):
            result["raw"][key] = cached_raw[key]
    if result["s_prop_5d"] is not None:
        result["endpoint_sources"]["proprietary_flow"] = "FHSC_CACHE"
        result["proprietary_flow_status"] = result["proprietary_flow_status"] or "available"
    else:
        result["proprietary_flow_status"] = result["proprietary_flow_status"] or "not_available"
    if result["s_insider"] is not None:
        result["endpoint_sources"]["insider_deal"] = "FHSC_CACHE"
        result["insider_deal_status"] = result["insider_deal_status"] or "available"
    else:
        result["insider_deal_status"] = result["insider_deal_status"] or "not_available"
    if cached_depth_complete:
        result["endpoint_sources"]["order_book"] = "FHSC_SESSION_CACHE"
    proprietary_rows: list[dict[str, Any]] = []
    insider_rows: list[dict[str, Any]] = []
    if refresh_slow:
        result["proprietary_flow_checked_at"] = checked_at
        for attempt in range(max(1, slow_retries)):
            try:
                proprietary_rows = _records(Market("fhsc").equity(symbol).proprietary_flow(start=start, end=end, compat="v6", floating=2))
                score, raw = proprietary_score(proprietary_rows)
                if score is None:
                    status = "empty_response_unverified" if not proprietary_rows else "unclassified_response"
                    result["proprietary_flow_status"] = status
                    result["raw"].update(raw)
                    result["errors"]["proprietary_flow_fhsc"] = {"type": status}
                    break
                result["s_prop_5d"], result["endpoint_sources"]["proprietary_flow"] = score, "FHSC"
                result["raw"].update(raw)
                result["proprietary_flow_status"] = "available"
                result["proprietary_flow_refreshed_at"] = checked_at
                result["errors"].pop("proprietary_flow_fhsc", None)
                break
            except Exception as exc:
                result["proprietary_flow_status"] = "source_error"
                result["errors"]["proprietary_flow_fhsc"] = _error(exc)
                if attempt + 1 < max(1, slow_retries):
                    time.sleep(0.5 * (attempt + 1))
        result["insider_deal_checked_at"] = checked_at
        # Same bounded retry as proprietary flow: the 17/12 daily refresh left
        # 25/100 symbols at insider_deal_status=source_error on one attempt.
        for attempt in range(max(1, slow_retries)):
            try:
                insider_rows = _records(Market("fhsc").equity(symbol).insider_deal(compat="v6", floating=2))
                score, raw = insider_score(insider_rows)
                if score is None:
                    status = "empty_response_unverified" if not insider_rows else "unclassified_response"
                    result["insider_deal_status"] = status
                    result["raw"].update(raw)
                    result["errors"]["insider_deal_fhsc"] = {"type": status}
                else:
                    result["s_insider"], result["endpoint_sources"]["insider_deal"] = score, "FHSC"
                    result["raw"].update(raw)
                    result["insider_deal_status"] = (
                        "available_with_unclassified"
                        if finite(raw.get("insider_unclassified_count")) else "available"
                    )
                    result["insider_deal_refreshed_at"] = checked_at
                    result["errors"].pop("insider_deal_fhsc", None)
                break
            except Exception as exc:
                result["insider_deal_status"] = "source_error"
                result["errors"]["insider_deal_fhsc"] = _error(exc)
                if attempt + 1 < max(1, slow_retries):
                    time.sleep(0.5 * (attempt + 1))
    foreign_rows: list[dict[str, Any]] = []
    ssi_foreign_rows: list[dict[str, Any]] = []
    def _foreign_rows(source: str) -> list[dict[str, Any]]:
        # One retry on a transport/provider exception only (HDG lost ff_net on
        # 21/12 to a single failed call). Stale or empty data is not retried.
        try:
            return _records(Market(source).equity(symbol).foreign_flow(
                start=start, end=end, interval="1D", compat="v6", floating=2
            ))
        except Exception:
            time.sleep(0.5)
            return _records(Market(source).equity(symbol).foreign_flow(
                start=start, end=end, interval="1D", compat="v6", floating=2
            ))

    for source in ("ssi", "fhsc"):
        try:
            candidate_rows = _foreign_rows(source)
            if source == "ssi":
                ssi_foreign_rows = candidate_rows
            current_rows = rows_for_date(candidate_rows, today)
            score, raw = foreign_score(candidate_rows)
            if score is not None and current_rows:
                current_net = _net_value(_sort_by_date(current_rows)[-1])
                if current_net is None:
                    raise ValueError(f"{source.upper()} foreign_flow has no usable current-session value")
                raw["foreign_net_1d"] = current_net
                raw["foreign_as_of"] = today.isoformat()
                foreign_rows = candidate_rows
                result["s_ff_net"] = score
                result["raw"].update(raw)
                result["endpoint_sources"]["foreign_flow"] = source.upper()
                break
            result["errors"][f"foreign_flow_{source}"] = {
                "type": "StaleOrEmptyData", "as_of": _as_of(_sort_by_date(candidate_rows)),
                "required_date": today.isoformat(),
            }
        except Exception as exc:
            result["errors"][f"foreign_flow_{source}"] = _error(exc)

    stats_rows: list[dict[str, Any]] = []
    average: float | None = None
    try:
        if not fetch_session_stats:
            raise RuntimeError("SSI session_stats circuit open after empty availability probe")
        candidate_stats = _records(Market("ssi").equity(symbol).session_stats(
            start=today.isoformat(), end=end, compat="v6", floating=2
        ))
        stats_rows = rows_for_date(candidate_stats, today)
        if not stats_rows:
            raise ValueError("SSI session_stats did not return the requested session")
        turnover = session_turnover_value(stats_rows)
        if turnover is not None:
            result["raw"]["session_turnover_value"] = turnover
            result["raw"]["session_turnover_as_of"] = today.isoformat()
            result["raw"]["session_turnover_checked_at"] = checked_at
            result["endpoint_sources"]["session_turnover"] = "SSI_SESSION_STATS"
        average = average_trade_size(stats_rows)
        if average:
            result["endpoint_sources"]["trade_size"] = "SSI"
            result["raw"]["trade_size_as_of"] = today.isoformat()
        elif fetch_depth:
            raise ValueError("SSI session_stats returned no average trade size")
        current_stats = stats_rows[-1]
        stats_buy = finite(_value(current_stats, "fr_buy_value_total"))
        stats_sell = finite(_value(current_stats, "fr_sell_value_total"))
        stats_net = finite(_value(current_stats, "fr_net_value_total"))
        if stats_net is None and stats_buy is not None and stats_sell is not None:
            stats_net = stats_buy - stats_sell
        if stats_net is not None and ssi_foreign_rows:
            current_foreign = {
                "time": today.isoformat(),
                "foreign_buy_value": stats_buy,
                "foreign_sell_value": stats_sell,
                "foreign_net_value": stats_net,
            }
            aligned_history = [
                row for row in ssi_foreign_rows if _row_date(row) != today.isoformat()
            ] + [current_foreign]
            score, raw = foreign_score(aligned_history)
            if score is not None:
                result["s_ff_net"] = score
                result["raw"].update(raw)
                result["raw"]["foreign_as_of"] = today.isoformat()
                result["endpoint_sources"]["foreign_flow"] = "SSI_SESSION_STATS"
                foreign_rows = aligned_history
    except Exception as exc:
        result["errors"]["session_stats_ssi"] = _error(exc)
        if fetch_depth:
            try:
                candidate_active = _records(Market("fhsc").equity(symbol).active_session(compat="v6", floating=2))
                active_rows = rows_for_date(candidate_active, today)
                average = average_trade_size(active_rows)
                if average:
                    result["endpoint_sources"]["trade_size"] = "FHSC"
                    result["raw"]["trade_size_as_of"] = today.isoformat()
                else:
                    result["errors"]["active_session_fhsc"] = {
                        "type": "StaleOrEmptyData", "as_of": _as_of(_sort_by_date(candidate_active)),
                        "required_date": today.isoformat(),
                    }
            except Exception as fallback_exc:
                average = None
                result["errors"]["active_session_fhsc"] = _error(fallback_exc)

    if not fetch_depth:
        if cached_order_book:
            result["raw"]["order_book"] = cached_order_book
        if cached_average is not None:
            result["raw"]["average_trade_size"] = cached_average
            result["raw"]["trade_size_as_of"] = today.isoformat()
        result["endpoint_rows"] = {
            "foreign_flow": len(foreign_rows), "session_stats": len(stats_rows),
            "order_book": len(cached_order_book),
            "proprietary_flow": len(proprietary_rows), "insider_deal": len(insider_rows),
        }
        return result

    result["endpoint_sources"]["order_book_primary"] = "SSI_UNSUPPORTED"
    try:
        live_order_book = _records(Market("fhsc").equity(symbol).order_book(compat="v6", floating=2))
        if live_order_book:
            result["endpoint_sources"]["order_book"] = "FHSC"
        else:
            result["errors"]["order_book_fhsc"] = {"type": "EmptyData"}
    except Exception as exc:
        live_order_book = []
        result["errors"]["order_book_fhsc"] = _error(exc)
    if live_order_book:
        result["raw"]["observed_order_book"] = live_order_book
        result["endpoint_sources"]["observed_order_book"] = "FHSC"
    if live_order_book and average and average > 0:
        order_book = live_order_book
        result["depth_status"] = "live_ready"
    elif cached_depth_complete:
        order_book = cached_order_book
        average = cached_average
        result["raw"]["trade_size_as_of"] = today.isoformat()
        result["endpoint_sources"]["order_book"] = "FHSC_SESSION_CACHE"
        if not live_order_book:
            result["raw"]["observed_order_book"] = cached_order_book
            result["endpoint_sources"]["observed_order_book"] = "FHSC_SESSION_CACHE"
        result["depth_status"] = "same_session_cache"
    else:
        order_book = live_order_book
        result["s_depth_wall"] = None
        result["depth_signal_date"] = None
        result["depth_snap_time"] = None
        result["depth_captured_at"] = None
        result["depth_status"] = (
            "missing_trade_size" if live_order_book else "missing_order_book"
        )
    result["raw"].update({"average_trade_size": average, "order_book": order_book})
    result["endpoint_rows"] = {
        "foreign_flow": len(foreign_rows), "session_stats": len(stats_rows), "order_book": len(order_book),
        "proprietary_flow": len(proprietary_rows), "insider_deal": len(insider_rows),
    }
    return result


def retry_rate_limited_foreign(
    factors: dict[str, dict[str, Any]], today: date, attempts: int = 3,
) -> None:
    """Retry only missing post-market FHSC foreign rows through Gen 6 vnstock.

    The first concurrent pass may exhaust the provider's short rate window.
    This serial pass does not recollect the other market factors or accept a
    previous session as today's value.
    """
    start, end = (today - timedelta(days=45)).isoformat(), today.isoformat()
    calls = 0
    for symbol, value in factors.items():
        error = (value.get("errors") or {}).get("foreign_flow_fhsc") or {}
        if value.get("s_ff_net") is not None or error.get("code") != "VNSTOCK_SOURCE_RATE_LIMITED":
            continue
        for attempt in range(max(1, attempts)):
            if calls:
                time.sleep(1.0 if attempt == 0 else min(20.0, 5.0 * attempt))
            calls += 1
            try:
                rows = _records(Market("fhsc").equity(symbol).foreign_flow(
                    start=start, end=end, interval="1D", compat="v6", floating=2,
                ))
                current_rows = rows_for_date(rows, today)
                score, raw = foreign_score(rows)
                current_net = _net_value(_sort_by_date(current_rows)[-1]) if current_rows else None
                if score is None or current_net is None:
                    value["errors"]["foreign_flow_fhsc"] = {
                        "type": "StaleOrEmptyData", "as_of": _as_of(_sort_by_date(rows)),
                        "required_date": today.isoformat(),
                    }
                    break
                raw["foreign_net_1d"] = current_net
                raw["foreign_as_of"] = today.isoformat()
                value["s_ff_net"] = score
                value["raw"].update(raw)
                value["endpoint_sources"]["foreign_flow"] = "FHSC"
                value["endpoint_rows"]["foreign_flow"] = len(rows)
                value["errors"].pop("foreign_flow_fhsc", None)
                break
            except Exception as exc:
                value["errors"]["foreign_flow_fhsc"] = _error(exc)
                if value["errors"]["foreign_flow_fhsc"].get("code") != "VNSTOCK_SOURCE_RATE_LIMITED":
                    break


def collect_market_factors(
    symbols: list[str], today: date, max_workers: int = 4,
    slow_cache: dict[str, dict[str, Any]] | None = None,
    refresh_slow: bool = False, fetch_depth: bool = True,
) -> dict[str, dict[str, Any]]:
    slow_cache = slow_cache or {}
    session_stats_enabled, session_stats_probe = (
        probe_session_stats(symbols, today) if fetch_depth
        else (True, {"status": "not_probed_postmarket"})
    )
    workers = max(1, min(int(max_workers), len(symbols) or 1))
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="vnstock6-market") as executor:
        values = list(executor.map(
            lambda symbol: fetch_symbol(
                symbol, today, slow_cache.get(symbol), refresh_slow, fetch_depth,
                fetch_session_stats=session_stats_enabled,
            ), symbols
        ))
    for value in values:
        value["session_stats_probe"] = session_stats_probe
    factors = dict(zip(symbols, values))
    if not fetch_depth:
        retry_rate_limited_foreign(factors, today)
    return factors
