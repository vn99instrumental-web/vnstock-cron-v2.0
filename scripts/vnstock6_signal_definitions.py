"""Gen 6 production definitions for insider and depth_wall (ADR-022).

Gen 6 calculates these two signals itself, from the same provider-raw release
SSI reads, under the definitions the owner set for production (ADR-017/020):

* ``insider``: FHSC deals dated inside a 90-day window, each deal once and by
  its result (ADR-073); a provider answer that is confirmed empty, or has no
  deal inside the window, is a known neutral (0); only an error or an unknown
  answer stays missing.
* ``depth_wall``: the top-3 order-book wall measured in average trades, where
  the average trade size comes from the same-session SSI trade tape. A tape
  that missed part of the session is still used when every missing share is
  exactly accounted for and the captured ticks cover at least half of the
  session volume; the average then uses the captured trades only.

This module never imports SSI code: the two engines share only the raw
release and the definition names below, so a same-observation comparison is a
real cross-check of two independent calculations. The previous Gen 6
definitions stay available as the ``legacy`` view.
"""
from __future__ import annotations

import math
import unicodedata
from datetime import date
from typing import Any

try:
    from vnstock6_v4_scoring import depth_wall_metrics
except ModuleNotFoundError:  # package import used by unit tests
    from scripts.vnstock6_v4_scoring import depth_wall_metrics

# ADR-025 (owner decision 2026-12-22, no shadow): parts of the old v4 scorer
# that Gen 6 computed inputs for but did not score. They apply to every Gen 6
# row, whichever insider/depth_wall definitions the row carries.
V4_RESTORED_DEFINITIONS = {
    "ff_net": "foreign_5d20d_stance_plus_trend_accel_20d_v4",
    "vol_ratio_h": "vol_ma_ratio_five_bands_hold_breakout_v4",
    "trade_extras": "ff_intra_flag_3_tape_buy_pressure_4_extras_guard_v4",
    # ADR-026 (E9.17, hybrid): old v4 P/E and P/B bands join the six-ratio mean.
    "fund_core": "six_ratio_mean_plus_pe_pb_bands_v4",
    # ADR-029: revenue YoY counts for financial firms too (old v4 growth).
    "growth_core": "revenue_profit_yoy_mean_all_sectors_v4",
}
SIGNAL_DEFINITION_VERSION = "gen6-signal-defs-6"
# Definition names are a cross-engine contract: equal names mean both engines
# claim the same definition, and the parity check then compares production.
SIGNAL_DEFINITIONS = {
    "insider": "fhsc_deals_90d_window_each_once_by_result_confirmed_empty_neutral",
    "depth_wall": "ssi_v3_trade_tape_same_session_accounted_min50pct",
    **V4_RESTORED_DEFINITIONS,
}
LEGACY_SIGNAL_DEFINITION_VERSION = "gen6-legacy-signal-defs-4"
LEGACY_SIGNAL_DEFINITIONS = {
    "insider": "fhsc_all_disclosures_net_count",
    "depth_wall": "session_stats_average_trade_size",
    **V4_RESTORED_DEFINITIONS,
}
LEGACY_CONTRACT = {
    "adr": "ADR-022", "production_effect": False, "purpose": "ssi_comparison",
    "definition_version": LEGACY_SIGNAL_DEFINITION_VERSION,
    "definitions": dict(LEGACY_SIGNAL_DEFINITIONS),
}

INSIDER_WINDOW_DAYS = 90
TAPE_MIN_ACTIVE_TRADES = 30
TAPE_MIN_COVERAGE = 0.5
TAPE_SCORED_STATUSES = frozenset({"tape_scored", "tape_partial_scored"})

INSIDER_WINDOW_FIELDS = (
    "insider_90d_buy_count", "insider_90d_sell_count", "insider_90d_net_shares",
    "insider_90d_status", "insider_window_days", "insider_source_release_id",
)
TAPE_DEPTH_FIELDS = (
    "depth_tape_wall_score", "depth_tape_status", "depth_tape_average_trade_size",
    "depth_tape_bid_price", "depth_tape_bid_volume", "depth_tape_ask_price", "depth_tape_ask_volume",
    "depth_tape_bid_multiple", "depth_tape_ask_multiple", "depth_tape_active_trades",
    "depth_tape_volume_coverage", "depth_tape_observed_at", "depth_tape_snapshot_kind",
    "depth_tape_snapshot_label", "depth_tape_snapshot_sha256", "depth_tape_min_active_trades",
    "depth_tape_quality", "depth_tape_pre_join_volume", "depth_tape_missed_volume",
    "depth_tape_first_tick_at", "depth_tape_min_coverage",
)
# ADR-025: buy/sell trade counts of the same-session tape, the input of the
# old v4 buy-pressure flag; usable only when the tape row is complete or its
# gap is exactly accounted for (the same rule as the depth denominator).
ORDER_FLOW_TAPE_FIELDS = (
    "of_tape_buy_trades", "of_tape_sell_trades", "of_tape_unclassified_trades",
    "of_tape_total_trades", "of_tape_usable",
)
_BUY_WORDS = ("mua", "buy", "purchase", "acqui")
_SELL_WORDS = ("b\u00e1n", "ban", "sell", "dispos")


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _field(row: dict[str, Any], *names: str) -> Any:
    normalized = {str(key).lower().replace(" ", "_"): value for key, value in row.items()}
    for name in names:
        if name in normalized:
            return normalized[name]
    return None


def insider_side(row: dict[str, Any]) -> str | None:
    """``buy``, ``sell`` or None (transfers, gifts and unknown kinds)."""
    kind = str(_field(row, "transaction_type", "deal_type", "type", "side") or "").lower()
    if any(word in kind for word in _BUY_WORDS):
        return "buy"
    if any(word in kind for word in _SELL_WORDS):
        return "sell"
    return None


def insider_net_score(net: float) -> float:
    """Net buy-minus-sell deal count to the Gen 6 insider span (-2..2)."""
    raw = 5 if net >= 3 else 3 if net >= 1 else 0 if net == 0 else -3 if net >= -2 else -5
    return float(round(raw / 5 * 2))


def insider_event_date(row: dict[str, Any]) -> str:
    """Execution date; a registration not yet executed dates from its start."""
    execution = _field(row, "execution")
    if isinstance(execution, dict) and execution.get("date") not in (None, ""):
        return str(execution["date"])[:10]
    value = _field(row, "time", "date", "trading_date", "transaction_date", "report_period", "period")
    if value not in (None, ""):
        return str(value)[:10]
    registration = _field(row, "registration")
    if isinstance(registration, dict):
        return str(registration.get("start_date") or "")[:10]
    return ""


def _block(row: dict[str, Any], name: str) -> dict[str, Any]:
    value = _field(row, name)
    return value if isinstance(value, dict) else {}


def _day(row: dict[str, Any]) -> int | None:
    try:
        return date.fromisoformat(insider_event_date(row)).toordinal()
    except ValueError:
        return None


def _person(row: dict[str, Any]) -> str:
    return unicodedata.normalize("NFC", " ".join(str(_field(row, "filer_name") or "").split())).casefold()


def _period(row: dict[str, Any]) -> tuple[str, ...] | None:
    """First and last day of the registration period, None when not given."""
    registration = _block(row, "registration")
    if not registration.get("start_date"):
        return None
    return tuple(str(registration.get(name) or "")[:10] for name in ("start_date", "end_date"))


def _outcome(row: dict[str, Any]) -> tuple[Any, ...] | None:
    """Day, side and shares of a result notice, None for a registration."""
    execution = _block(row, "execution")
    return (_day(row), _field(row, "side"), _finite(execution.get("shares"))) if execution.get("date") else None


def _same_deal(left: dict[str, Any], right: dict[str, Any]) -> bool:
    """One person has one deal per registration period; a result published
    again without its period still has the same day, side and shares."""
    return bool(_person(left)) and _person(left) == _person(right) and (
        (_period(left) is not None and _period(left) == _period(right))
        or (_outcome(left) is not None and _outcome(left) == _outcome(right))
    )


def insider_deals(rows: list[dict[str, Any]], signal_date: str) -> list[dict[str, Any]]:
    """One notice per deal known on ``signal_date`` (ADR-073).

    The provider announces a deal twice, first its registration and then its
    result. The result is the one to keep: it tells what was done."""
    end = date.fromisoformat(str(signal_date)[:10]).toordinal()
    known = [row for row in rows if (day := _day(row)) is not None and day <= end]
    known.sort(key=lambda row: (_outcome(row) is None, -(_day(row) or 0)))  # results first, newest on top
    return [row for index, row in enumerate(known) if not any(_same_deal(row, other) for other in known[:index])]


def insider_window(
    envelope: dict[str, Any] | None, signal_date: str, *,
    release_id: str | None = None, window_days: int = INSIDER_WINDOW_DAYS,
) -> dict[str, Any]:
    """Windowed insider counts plus the signal they produce (``score``).

    A deal whose result reports no share traded is neither a buy nor a sell."""
    envelope = envelope or {}
    result: dict[str, Any] = dict.fromkeys(INSIDER_WINDOW_FIELDS)
    result["insider_window_days"] = window_days
    result["insider_source_release_id"] = envelope.get("resolved_from_release_id") or (release_id if envelope else None)
    result["score"] = None
    status = envelope.get("status")
    rows = [row for row in envelope.get("rows") or [] if isinstance(row, dict)] if status == "success" else []
    if not rows:
        pagination = envelope.get("provider_pagination")
        if status == "empty" and isinstance(pagination, dict) and pagination.get("verified_empty") is True:
            result.update({
                "insider_90d_buy_count": 0, "insider_90d_sell_count": 0,
                "insider_90d_net_shares": 0.0, "insider_90d_status": "verified_empty", "score": 0.0,
            })
        else:
            result["insider_90d_status"] = "missing"
        return result
    try:
        end = date.fromisoformat(str(signal_date)[:10]).toordinal()
    except ValueError:
        result["insider_90d_status"] = "missing"
        return result
    start = end - window_days
    buy = sell = 0
    net_shares = 0.0
    for row in insider_deals(rows, signal_date):
        outcome = _outcome(row)
        shares = outcome[2] if outcome is not None else None
        if (_day(row) or 0) < start or (outcome is not None and not shares):
            continue
        side = insider_side(row)
        if side == "buy":
            buy += 1
            net_shares += shares or 0
        elif side == "sell":
            sell += 1
            net_shares -= shares or 0
    result.update({
        "insider_90d_buy_count": buy, "insider_90d_sell_count": sell, "insider_90d_net_shares": net_shares,
        "insider_90d_status": "window_scored" if buy + sell else "no_deals_in_window",
        "score": insider_net_score(buy - sell) if buy + sell else 0.0,
    })
    return result


def _tape_complete(row: dict[str, Any]) -> bool:
    """Every share of the session was captured, from the counters themselves."""
    reference = _finite(row.get("reference_cumulative_volume"))
    traded = sum(_finite(row.get(key)) or 0 for key in (
        "total_buy_trade_volume", "total_sell_trade_volume", "unclassified_trade_volume"))
    return bool(
        row.get("complete") is True and reference is not None and reference > 0
        and traded == reference and _finite(row.get("captured_volume")) == reference
        and all(_finite(row.get(key)) == 0 for key in (
            "pre_join_volume", "missed_volume", "no_cumulative_ticks", "inconsistent"))
    )


def _tape_accounted(row: dict[str, Any]) -> bool:
    """Captured + pre-join + reconnect-gap shares add up to the session volume."""
    reference = _finite(row.get("reference_cumulative_volume"))
    captured = _finite(row.get("captured_volume"))
    traded = sum(_finite(row.get(key)) or 0 for key in (
        "total_buy_trade_volume", "total_sell_trade_volume", "unclassified_trade_volume"))
    pre_join = _finite(row.get("pre_join_volume")) or 0
    missed = _finite(row.get("missed_volume")) or 0
    return bool(
        reference is not None and reference > 0 and captured is not None and captured > 0
        and captured == traded and captured + pre_join + missed == reference
        and (pre_join + missed > 0 or row.get("complete") is True)
        and all(_finite(row.get(key)) == 0 for key in ("no_cumulative_ticks", "inconsistent"))
    )


def _row_date(row: dict[str, Any]) -> str:
    return str(_field(row, "trading_date", "date", "time") or "")[:10]


def tape_session(
    envelope: dict[str, Any] | None, signal_date: str, *,
    min_active_trades: int = TAPE_MIN_ACTIVE_TRADES, min_coverage: float = TAPE_MIN_COVERAGE,
) -> dict[str, Any]:
    """Same-session trade-tape evidence; ``status`` is ``tape_ready`` when usable."""
    envelope = envelope or {}
    selection = envelope.get("tape_selection") if isinstance(envelope.get("tape_selection"), dict) else {}
    result: dict[str, Any] = dict.fromkeys(TAPE_DEPTH_FIELDS + ORDER_FLOW_TAPE_FIELDS)
    result.update({
        "of_tape_usable": False,
        "depth_tape_min_active_trades": min_active_trades, "depth_tape_min_coverage": min_coverage,
        "depth_tape_snapshot_kind": selection.get("kind"), "depth_tape_snapshot_label": selection.get("label"),
        "depth_tape_snapshot_sha256": selection.get("sha256"),
    })
    rows = [row for row in envelope.get("rows") or [] if isinstance(row, dict)] if envelope.get("status") == "success" else []
    row = next((item for item in reversed(rows) if _row_date(item) == str(signal_date)[:10]), None)
    if row is None:
        result["depth_tape_status"] = "tape_other_session" if rows else "tape_missing"
        return result
    buy_trades = _finite(row.get("total_buy_trade")) or 0
    sell_trades = _finite(row.get("total_sell_trade")) or 0
    buy_volume = _finite(row.get("total_buy_trade_volume")) or 0
    sell_volume = _finite(row.get("total_sell_trade_volume")) or 0
    active = int(buy_trades + sell_trades)
    unclassified = int(_finite(row.get("unclassified_trade")) or 0)
    result.update({
        "of_tape_buy_trades": int(buy_trades), "of_tape_sell_trades": int(sell_trades),
        "of_tape_unclassified_trades": unclassified, "of_tape_total_trades": active + unclassified,
    })
    reference = _finite(row.get("reference_cumulative_volume"))
    captured = _finite(row.get("captured_volume"))
    result.update({
        "depth_tape_active_trades": active,
        "depth_tape_volume_coverage": captured / reference if captured is not None and reference else None,
        "depth_tape_observed_at": row.get("observed_at"),
        "depth_tape_pre_join_volume": _finite(row.get("pre_join_volume")),
        "depth_tape_missed_volume": _finite(row.get("missed_volume")),
        "depth_tape_first_tick_at": row.get("first_tick_at"),
        # Unclassified trades carry no side, so they stay out of both terms.
        "depth_tape_average_trade_size": (
            (buy_volume + sell_volume) / active if active > 0 and buy_volume + sell_volume > 0 else None
        ),
    })
    coverage = result["depth_tape_volume_coverage"]
    if _tape_complete(row):
        result["depth_tape_quality"] = "complete"
    elif _tape_accounted(row) and coverage is not None and coverage >= min_coverage:
        result["depth_tape_quality"] = "partial"
    else:
        result["depth_tape_status"] = "tape_incomplete"
        result["depth_tape_average_trade_size"] = None
        return result
    result["of_tape_usable"] = True
    if active < min_active_trades:
        result["depth_tape_status"] = "tape_thin"
        result["depth_tape_average_trade_size"] = None
        return result
    result["depth_tape_status"] = "tape_ready"
    return result


def tape_depth_wall(market: dict[str, Any], price: float | None) -> dict[str, Any]:
    """The Gen 6 wall formula with the trade-tape average as denominator."""
    tape = dict(market.get("trade_tape") or {})
    result = {key: tape.get(key) for key in TAPE_DEPTH_FIELDS}
    if not tape:
        result["depth_tape_status"] = "tape_missing"
        return result
    if tape.get("depth_tape_status") != "tape_ready":
        return result
    raw = dict(market.get("raw") or {})
    raw["average_trade_size"] = tape.get("depth_tape_average_trade_size")
    depth = depth_wall_metrics({**market, "raw": raw}, price)
    if depth.get("score") is None:
        result["depth_tape_status"] = "missing_order_book"
        return result
    result.update({
        "depth_tape_wall_score": depth["score"],
        "depth_tape_status": "tape_scored" if tape.get("depth_tape_quality") == "complete" else "tape_partial_scored",
        "depth_tape_bid_price": depth.get("depth_bid_price"), "depth_tape_bid_volume": depth.get("depth_bid_volume"),
        "depth_tape_ask_price": depth.get("depth_ask_price"), "depth_tape_ask_volume": depth.get("depth_ask_volume"),
        "depth_tape_bid_multiple": depth.get("depth_bid_multiple"),
        "depth_tape_ask_multiple": depth.get("depth_ask_multiple"),
    })
    return result


def apply_production_definitions(
    signals: dict[str, float | None], market: dict[str, Any], price: float | None,
) -> dict[str, Any]:
    """Production signals, the legacy pair and the evidence for one symbol.

    Only a market row built from a provider-raw release carries the windowed
    insider answer and the trade tape; any other row keeps the legacy
    definitions and says so.
    """
    legacy = {"insider": signals.get("s_insider"), "depth_wall": signals.get("s_depth_wall")}
    window = market.get("insider_window")
    if not isinstance(window, dict) or "trade_tape" not in market:
        return {
            "signals": dict(signals), "legacy_signals": legacy, "evidence": {},
            "definition_version": LEGACY_SIGNAL_DEFINITION_VERSION,
            "definitions": dict(LEGACY_SIGNAL_DEFINITIONS), "windowed": False,
        }
    tape = tape_depth_wall(market, price)
    production = dict(signals)
    production["s_insider"] = window.get("score")
    if tape.get("depth_tape_status") in TAPE_SCORED_STATUSES:
        production["s_depth_wall"] = _finite(tape.get("depth_tape_wall_score"))
    evidence = {key: window.get(key) for key in INSIDER_WINDOW_FIELDS}
    evidence.update(tape)
    return {
        "signals": production, "legacy_signals": legacy, "evidence": evidence,
        "definition_version": SIGNAL_DEFINITION_VERSION,
        "definitions": dict(SIGNAL_DEFINITIONS), "windowed": True,
    }
