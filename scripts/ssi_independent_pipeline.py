"""Independent SSI scoring from immutable provider-raw SSI + FHSC releases.

This module deliberately does not import the Gen6 scorer and never consumes
Gen6 features, ratios, signals, scores or decisions. Gen6 and SSI may share
only the immutable provider-raw release ID.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from scripts.forward_ic_snapshot import MIN_DAYS as IC_MIN_DAYS, build_snapshot as forward_ic_snapshot, shadow_comparison
from scripts.paper_portfolio import build_report as paper_portfolio_report, load_config as paper_portfolio_config, round_trip_pct
from scripts.ssi_version_review import build_review as version_review_report
from scripts.signal_outcome_analysis import BarCache, build_analysis as outcome_analysis
from scripts.trade_plan_outcomes import safe_plan_outcomes
from scripts.ic_cohorts import cohort_ic
from scripts import ssi_feature_engine as feature_engine
from scripts import ssi_intraday_stability as intraday_stability
from scripts import ssi_ticker_files as ticker_files
from scripts import ssi_v5_scoring as v5
from scripts import ssi_watched_indicators as watched_indicators
from scripts.ssi_raw_store import RAW_ROOT, RELEASE_RE, load_current_manifest
from scripts.ssi_raw_features import (
    FORMULA_VERSION, IDIO_VOL_FIELDS, INSIDER_WINDOW_FIELDS, LIVE_INDEX_FIELDS, LIVE_REGIME_FALLBACK_METHOD,
    ORDER_FLOW_TAPE_FIELDS, TAPE_DEPTH_FIELDS,
    _is_financial, build_feature_rows, load_release_ohlc,
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "ssi_independent.json"
SSI_SERVING = ROOT / "output" / "serving" / "ssi" / "current"
SSI_HISTORY = ROOT / "output" / "history" / "ssi-independent" / "predictions"
VOLUME_CURVE_SHADOW_PATH = ROOT / "config" / "ssi_volume_curve_shadow.json"
SSI_INTRADAY_HISTORY = ROOT / "output" / "history" / "ssi-independent" / "intraday"

CALCULATION_VERSION = "2.12.0"
SIGNAL_CONTRACT_VERSION = "gen6-ssi-signal-v1"

SIGNAL_SPANS = {
    "willr_mr": 6, "bb_mr": 5, "overext_ema": 3,
    "rs_reversal": 4, "deep_dd": 4, "dist_52w": 4,
    "trend_st": 4, "vol_ratio_h": 3, "ff_net": 6,
    "of_phasefix": 4, "prop_5d": 3, "insider": 2,
    "depth_wall": 3, "fund_core": 8, "cf_core": 3,
    "growth_core": 5, "mkt_context": 2,
}
INDICATOR_EVIDENCE_FIELDS = (
    "ema20", "ema50", "ema200", "adx", "supertrend",
    "rsi_14", "atr_14", "atr_pct", "obv", "macd", "macd_signal", "macd_histogram",
    "return_20d", "vnindex_return_20d", "relative_return_20d",
    "vol_ma_ratio", "adtv_bil", "session_turnover_bil", "adtv_20d_bil", "session_volume",
    "high_52w", "low_52w", "position_52w", "price_vs_ema200_pct",
    "willr_14", "stoch_k", "bb_mid", "bb_lower", "bb_upper", "bb_position", "cmf",
    "of_vol_spike_pct", "entry", "stop", "tp1", "tp2", "ohlcv_as_of",
    "foreign_net_5d", "foreign_net_20d", "foreign_buy_5d", "foreign_sell_5d", "foreign_as_of", "ff_intra_net", "ff_intra_ratio",
    "proprietary_net_5d", "proprietary_net_20d", "proprietary_net_prev_5d", "proprietary_usable_rows", "proprietary_as_of",
    "insider_buy_count", "insider_sell_count", "insider_unclassified_count", "insider_as_of",
    "depth_wall_score", "depth_bid_price", "depth_bid_volume", "depth_ask_price", "depth_ask_volume",
    "depth_bid_ask_ratio", "depth_average_trade_size", "depth_bid_multiple", "depth_ask_multiple",
    "order_book_bid_price", "order_book_bid_volume", "order_book_ask_price", "order_book_ask_volume",
    "depth_trade_size_source", "depth_status", "order_book_observed_source", "order_flow_source",
    "ratio_roe", "ratio_roa", "ratio_gross_margin", "ratio_net_margin", "ratio_current", "ratio_debt_equity",
    "growth_revenue_yoy", "growth_profit_yoy", "growth_effective_yoy", "growth_input_count", "growth_period",
    "cash_flow_operating", "cash_flow_quality", "cash_flow_source", "cash_flow_period", "cash_flow_basis",
    "cash_flow_bootstrap_used", "cash_flow_bootstrap_id", "cash_flow_scoring_eligible",
    "cash_flow_fallback_reason", "fundamental_period", "fundamental_formula_version",
    "vnindex_close", "vnindex_ema20", "vnindex_ema50", "vnindex_ema200", "vnindex_as_of",
    "technical_formula_version", "flow_formula_version",
    # ADR-025: old v4 ff_score momentum inputs, foreign room and valuation.
    "foreign_trend_20d", "foreign_accel_5v20", "foreign_momentum_rows",
    "foreign_room_remaining_shares", "foreign_room_total_shares", "foreign_room_remaining_pct", "foreign_room_as_of",
    "listed_shares", "market_cap_bil", "eps_ttm", "pe_ttm", "pb", "book_value_per_share",
    "revenue_ttm", "net_profit_ttm", "net_profit_total_ttm", "total_assets_latest", "equity_latest",
    "equity_parent_latest",
) + TAPE_DEPTH_FIELDS + ORDER_FLOW_TAPE_FIELDS + INSIDER_WINDOW_FIELDS + LIVE_INDEX_FIELDS + IDIO_VOL_FIELDS
# ADR-017 (owner decision 2026-12-21, no shadow): production ``insider`` uses a
# 90-day window with a provider-confirmed empty answer as neutral, and
# production ``depth_wall`` uses the same-session SSI trade tape. The previous
# (Gen 6-equivalent) definitions stay as counterfactual "legacy" scores so SSI
# can still be compared with Gen 6 signal for signal.
# ADR-025 (owner decision 2026-12-22, no shadow): the parts of the old v4
# scorer (steps/v2f_step_scoring_v4.py, v4.3-v4.18) that used indicators SSI
# computed but did not score: ff_net carries the foreign trend/acceleration
# term, vol_ratio_h uses the old five bands and joins the HOLD breakout
# factor, and profiles with extras add the intraday foreign flag (+-3) and the
# trade-tape buy-pressure flag (+-4) behind the old extras guard.
# ADR-026 (owner choice 2026-12-22, hybrid): fund_core adds the old v4 P/E
# and P/B bands (steps/v2f_step_scoring.py) to the mean of its six ratios.
# ADR-073 (owner decision 2026-12-30, no shadow): ``insider`` counts every deal once, by
# its result; before, a deal counted when it was registered and again when it was done.
SIGNAL_DEFINITION_VERSION = "ssi-signal-defs-7"
SIGNAL_DEFINITIONS = {
    "insider": "fhsc_deals_90d_window_each_once_by_result_confirmed_empty_neutral",
    "depth_wall": "ssi_v3_trade_tape_same_session_accounted_min50pct",
    "ff_net": "foreign_5d20d_stance_plus_trend_accel_20d_v4",
    "vol_ratio_h": "vol_ma_ratio_five_bands_hold_breakout_v4",
    "trade_extras": "ff_intra_flag_3_tape_buy_pressure_4_extras_guard_v4",
    # ADR-026 (E9.17): old v4 P/E and P/B bands join the six-ratio mean.
    "fund_core": "six_ratio_mean_plus_pe_pb_bands_v4",
    # ADR-029: revenue YoY counts for financial firms too (old v4 growth).
    "growth_core": "revenue_profit_yoy_mean_all_sectors_v4",
}
LEGACY_VARIANTS = {"insider": "insider", "depth": "depth_wall"}
# ADR-030 (shadow, no production effect): low idiosyncratic volatility. A
# stock whose own volatility over the 60 sessions before the signal date
# (after the VNINDEX move, ``idio_vol_60``) is at most 1.5% per session gets
# +4 TRADE points, above 2.0% gets -4, in between 0. ``score_trade_lowvol``
# adds them to the core score (so the extras guard sees them); production
# ``score_trade``, ``decision`` and the Gen 6 parity basis do not change.
# Promotion follows the forward test written in ADR-030.
LOW_VOL_SHADOW = {
    "adr": "ADR-030", "production_effect": False,
    "definition": "idio_vol_60_prior_sessions_le_1_5_plus4_gt_2_0_minus4_v1",
    "low_max_pct": 1.5, "high_min_pct": 2.0, "points": 4,
}
# ADR-058: a profile picks its scorer with ``scorer`` (absent: the v4 formula in
# this file; ``v5``: scripts/ssi_v5_scoring.py). ``stage: shadow`` marks a
# profile that is scored and measured forward but may not be the primary one.
V4_SCORER = "v4"
SHADOW_STAGE = "shadow"
# ADR-030 promotion test, read on SSI's own forward rows (golden rule 5).
LOW_VOL_PROMOTION = {
    "min_days": 30, "horizon": 5,
    "versions": ["ssi-v4.17-independent", "ssi-v4.18-independent"],
    "min_delta": .005, "min_days_better_share": .55, "input_ic_below": 0.0,
}
REGIMES = ("UPTREND", "SIDEWAYS", "RECOVERY", "DOWNTREND", "DEEP_DOWN", "UNKNOWN")
GATES = {
    "mean_reversion": (1, 1, 1, 1, 1, 1),
    "breakout": (.5, .7, .5, 1, 1, .5),
    "flow": (1, 1, 1, 1, 1, 1),
    "fundamental": (1, 1, .8, .8, .6, 1),
    "growth": (1, 1, .8, .8, .6, 1),
    "context": (1, 1, 1, 1, 1, 1),
}
FRACTION_ANCHORS = (
    (570, .08), (595, .18), (655, .38), (690, .46), (780, .46),
    (805, .66), (835, .74), (870, .92), (895, 1.0),
)
# ADR-044 (shadow, no production effect): the expected share of the day's
# volume re-measured on SSI's own runs (scripts/ssi_volume_curve_fit.py, frozen
# in config/ssi_volume_curve_shadow.json). Only ``of_phasefix`` changes; at the
# 15:00 post-close observation both curves give 1.0, so daily rows are equal.
_VOLUME_CURVE_SHADOW: dict[str, Any] | None = None
_VOLUME_CURVE_SHADOW_LOADED = False


def finite(value: Any) -> float | None:
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def clip(value: float, low: float = -1.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def curve_fraction(snap_time: Any, anchors: Iterable[tuple[float, float]]) -> float | None:
    """Expected share of the day's volume at ``snap_time`` on a piecewise-linear curve."""
    points = tuple(anchors)
    try:
        hours, minutes = str(snap_time).split(":")[:2]
        minute = int(hours) * 60 + int(minutes)
    except (ValueError, AttributeError):
        return None
    if minute < points[0][0]:
        return None
    if minute >= points[-1][0]:
        return 1.0
    for (m1, f1), (m2, f2) in zip(points, points[1:]):
        if m1 <= minute <= m2:
            return f1 if m2 == m1 else f1 + (f2 - f1) * (minute - m1) / (m2 - m1)
    return None


def expected_fraction(snap_time: Any) -> float | None:
    return curve_fraction(snap_time, FRACTION_ANCHORS)


def phase_points(spike: float | None, fraction: float | None) -> float:
    """``of_phasefix``: today's volume projected to a full session, against the average of the 4 sessions before.

    Not directional: heavy selling scores like heavy buying (E15.16).
    """
    if spike is None or fraction is None or fraction <= 0:
        return 0.0
    adjusted = ((1 + spike / 100) / fraction - 1) * 100
    return 4.0 if adjusted > 50 else 2.0 if adjusted > 20 else -4.0 if adjusted < -50 else -2.0 if adjusted < -20 else 0.0


def volume_curve_shadow() -> dict[str, Any] | None:
    """The frozen ADR-044 curve; None (no shadow fields) if absent or malformed."""
    global _VOLUME_CURVE_SHADOW, _VOLUME_CURVE_SHADOW_LOADED
    if _VOLUME_CURVE_SHADOW_LOADED:
        return _VOLUME_CURVE_SHADOW
    _VOLUME_CURVE_SHADOW_LOADED = True
    try:
        value = json.loads(VOLUME_CURVE_SHADOW_PATH.read_text(encoding="utf-8"))
        anchors = tuple((float(minute), float(share)) for minute, share in value["anchors"])
        version = str(value["curve_version"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    minutes = [minute for minute, _ in anchors]
    shares = [share for _, share in anchors]
    if (len(anchors) < 2 or minutes != sorted(minutes) or shares != sorted(shares)
            or shares[-1] != 1.0 or any(not 0 <= share <= 1 for share in shares)):
        return None
    _VOLUME_CURVE_SHADOW = {"curve_version": version, "anchors": anchors, "fit_to": (value.get("fit") or {}).get("to")}
    return _VOLUME_CURVE_SHADOW


def independent_regime(row: dict[str, Any]) -> str:
    """Market regime used by gates and ``mkt_context`` (ADR-019).

    The live index regime (today's VNINDEX vs yesterday's close) wins. Only
    when today's level is unavailable does the prior-close EMA rule apply.
    """
    live = str(row.get("market_regime_live") or "")
    if live in {"UPTREND", "SIDEWAYS", "DOWNTREND"}:
        return live
    return prior_close_regime(row)


def regime_method(row: dict[str, Any]) -> str:
    live = str(row.get("market_regime_live") or "")
    if live in {"UPTREND", "SIDEWAYS", "DOWNTREND"}:
        return str(row.get("market_regime_method"))
    return LIVE_REGIME_FALLBACK_METHOD


def prior_close_regime(row: dict[str, Any]) -> str:
    close = finite(row.get("vnindex_close"))
    ema20 = finite(row.get("vnindex_ema20"))
    ema50 = finite(row.get("vnindex_ema50"))
    ema200 = finite(row.get("vnindex_ema200"))
    ret20 = finite(row.get("vnindex_return_20d"))
    if close is None or ema20 is None or ema50 is None:
        return "UNKNOWN"
    if ret20 is not None and ret20 <= -10 and ema200 is not None and close < ema200:
        return "DEEP_DOWN"
    if close < ema20 < ema50:
        return "DOWNTREND"
    if close > ema20 > ema50:
        return "UPTREND"
    if close > ema20 and ema20 <= ema50:
        return "RECOVERY"
    return "SIDEWAYS"


def _foreign_signal(row: dict[str, Any]) -> float | None:
    net5 = finite(row.get("foreign_net_5d"))
    net20 = finite(row.get("foreign_net_20d"))
    buy5 = finite(row.get("foreign_buy_5d"))
    sell5 = finite(row.get("foreign_sell_5d"))
    if net5 is None or buy5 is None or sell5 is None:
        return None
    turnover = abs(buy5) + abs(sell5)
    intensity = net5 / turnover if turnover else 0.0
    raw = 0
    if abs(intensity) >= .10:
        aligned = net20 is not None and (net20 > 0) == (net5 > 0)
        raw = (10 if abs(intensity) >= .30 and aligned else 5) * (1 if net5 > 0 else -1)
    raw += foreign_momentum_points(row)
    return float(round(max(-15, min(15, raw)) / 15 * 6))


def foreign_momentum_points(row: dict[str, Any]) -> int:
    """Old v4 ff_score momentum: +5 when trend and acceleration are both up, -5 both down."""
    trend = finite(row.get("foreign_trend_20d"))
    accel = finite(row.get("foreign_accel_5v20"))
    if trend is None or accel is None:
        return 0
    if trend > 0 and accel > 0:
        return 5
    if trend < 0 and accel < 0:
        return -5
    return 0

def _proprietary_signal(row: dict[str, Any]) -> float | None:
    net5 = finite(row.get("proprietary_net_5d"))
    net20 = finite(row.get("proprietary_net_20d"))
    previous5 = finite(row.get("proprietary_net_prev_5d"))
    usable_rows = finite(row.get("proprietary_usable_rows"))
    if net5 is None or net20 is None:
        return None
    net5_bil, net20_bil = net5 / 1_000_000_000, net20 / 1_000_000_000
    trend = net5 / 5 - previous5 / 5 if previous5 is not None and (usable_rows or 0) >= 10 else 0
    raw = 10 if net5_bil > 5 and net20_bil > 0 and trend > 0 else 5 if net5_bil > 2 else 2 if net5_bil > .5 else 0 if net5_bil > -.5 else -2 if net5_bil > -2 else -5 if net5_bil > -5 else -10
    return float(round(raw / 10 * 3))

def _insider_signal(row: dict[str, Any]) -> float | None:
    buy = finite(row.get("insider_buy_count"))
    sell = finite(row.get("insider_sell_count"))
    if buy is None or sell is None or buy + sell <= 0:
        return None
    return _insider_count_score(buy - sell)

def _insider_count_score(net: float) -> float:
    return 2.0 if net >= 3 else 1.0 if net >= 1 else 0.0 if net == 0 else -1.0 if net >= -2 else -2.0

def _insider_window_signal(row: dict[str, Any]) -> float | None:
    """Insider over a 90-day window; a confirmed empty answer is neutral."""
    status = row.get("insider_90d_status")
    if status in ("verified_empty", "no_deals_in_window"):
        return 0.0
    buy = finite(row.get("insider_90d_buy_count"))
    sell = finite(row.get("insider_90d_sell_count"))
    if status != "window_scored" or buy is None or sell is None or buy + sell <= 0:
        return None
    return _insider_count_score(buy - sell)

def _production_insider(row: dict[str, Any]) -> float | None:
    """ADR-017: the windowed definition whenever the feature row carries it."""
    if row.get("insider_90d_status") is not None:
        return _insider_window_signal(row)
    return _insider_signal(row)

TAPE_SCORED_STATUSES = frozenset({"tape_scored", "tape_partial_scored"})


def _production_depth(row: dict[str, Any]) -> float | None:
    """ADR-017/020: the same-session SSI trade tape (complete, or partial with an
    exactly accounted gap and enough coverage); otherwise the legacy wall."""
    if row.get("depth_tape_status") in TAPE_SCORED_STATUSES:
        return finite(row.get("depth_tape_wall_score"))
    return _depth_signal(row)

def legacy_signals(row: dict[str, Any]) -> dict[str, float | None]:
    """Pre-ADR-017 definitions, identical to the Gen 6 benchmark contract."""
    return {"insider": _insider_signal(row), "depth_wall": _depth_signal(row)}

def _depth_signal(row: dict[str, Any]) -> float | None:
    exact = finite(row.get("depth_wall_score"))
    if exact is not None:
        return exact
    bid_multiple = finite(row.get("depth_bid_multiple"))
    ask_multiple = finite(row.get("depth_ask_multiple"))
    if bid_multiple is None or ask_multiple is None:
        return None
    def band(value: float) -> int:
        return 3 if value >= 250 else 2 if value >= 100 else 1 if value >= 40 else 0
    return float(max(-3, min(3, band(bid_multiple) - band(ask_multiple))))

def pe_band_part(pe: float | None) -> float | None:
    """Old v4 P/E points (+10/+7/+3/-5, loss -5) on the -1..1 scale of a ratio part."""
    if pe is None or pe == 0:
        return None
    if pe < 0:
        return -.5
    return 1.0 if pe < 10 else .7 if pe < 15 else .3 if pe <= 25 else -.5


def pb_band_part(pb: float | None) -> float | None:
    """Old v4 P/B points (+5/+3/0/-3, negative equity -5) on the -1..1 scale."""
    if pb is None or pb == 0:
        return None
    if pb < 0:
        return -1.0
    return 1.0 if pb < 1 else .6 if pb <= 2 else 0.0 if pb <= 3 else -.6


def _fundamental_signal(row: dict[str, Any]) -> float | None:
    # ADR-026: the mean of the six ratio parts and the old v4 P/E and P/B
    # bands, each part on -1..1, times the 8-point span. A missing input is
    # left out of the mean.
    specs = (
        ("ratio_roe", .08, .15, False),
        ("ratio_roa", .03, .08, False),
        ("ratio_gross_margin", .15, .25, False),
        ("ratio_net_margin", .05, .15, False),
        ("ratio_current", 1.0, 1.0, False),
        ("ratio_debt_equity", 1.5, 1.5, True),
    )
    parts: list[float] = []
    for key, center, scale, invert in specs:
        value = finite(row.get(key))
        if value is None:
            continue
        parts.append(clip((center - value if invert else value - center) / scale))
    for part in (pe_band_part(finite(row.get("pe_ttm"))), pb_band_part(finite(row.get("pb")))):
        if part is not None:
            parts.append(part)
    return round(sum(parts) / len(parts) * 8, 4) if parts else None


def _growth_signal(row: dict[str, Any]) -> float | None:
    values = [finite(row.get(key)) for key in ("growth_revenue_yoy", "growth_profit_yoy")]
    present = [value for value in values if value is not None]
    return round(sum(clip(value / .25) for value in present) / len(present) * 5, 4) if present else None


def _cashflow_signal(row: dict[str, Any]) -> float | None:
    financial = _is_financial((row.get("fundamental_metrics") or {}).get("industry"))
    eligible = row.get("cash_flow_scoring_eligible")
    if eligible is False or (eligible is None and financial):
        return None
    operating = finite(row.get("cash_flow_operating"))
    quality = finite(row.get("cash_flow_quality"))
    parts: list[float] = []
    if operating is not None:
        parts.append(5 if operating > 0 else -10)
    if quality is not None:
        parts.append(5 if quality > 1 else -5 if quality < .5 else 0)
    return int(round(clip(sum(parts), -10, 10) / 10 * 3)) if parts else None

def independent_signals(row: dict[str, Any], regime: str) -> dict[str, float | None]:
    willr = finite(row.get("willr_14"))
    bb = finite(row.get("bb_position"))
    overext = finite(row.get("price_vs_ema200_pct"))
    relative = finite(row.get("relative_return_20d"))
    pos52 = finite(row.get("position_52w"))
    adx = finite(row.get("adx"))
    supertrend = finite(row.get("supertrend"))
    price = finite(row.get("price")) or finite(row.get("entry"))
    vol_ratio = finite(row.get("vol_ma_ratio"))
    phase = phase_points(finite(row.get("of_vol_spike_pct")), expected_fraction(row.get("snap_time")))
    return {
        "willr_mr": None if willr is None else 6.0 if willr <= -80 else -6.0 if willr >= -20 else 0.0,
        "bb_mr": None if bb is None else 5.0 if bb <= .2 else -5.0 if bb >= .8 else 0.0,
        "overext_ema": None if overext is None else round(clip(-overext / 10) * 3, 4),
        "rs_reversal": None if relative is None else round(clip(-relative / 10) * 4, 4),
        "deep_dd": None if pos52 is None else 4.0 if pos52 < .2 else 0.0,
        "dist_52w": None if pos52 is None else 4.0 if pos52 >= .8 else 2.0 if pos52 >= .65 else 0.0,
        "trend_st": None if adx is None or supertrend is None or price is None else float((4 if adx >= 25 else 1 if adx < 18 else 2) * (1 if price > supertrend else -1)),
        "vol_ratio_h": None if vol_ratio is None else (
            3.0 if vol_ratio > 2.0 else 1.0 if vol_ratio > 1.5 else -3.0 if vol_ratio < .5 else -1.0 if vol_ratio < .7 else 0.0
        ),
        "ff_net": _foreign_signal(row),
        "of_phasefix": phase,
        "prop_5d": _proprietary_signal(row),
        "insider": _production_insider(row),
        "depth_wall": _production_depth(row),
        "fund_core": _fundamental_signal(row),
        "cf_core": _cashflow_signal(row),
        "growth_core": _growth_signal(row),
        "mkt_context": {"UPTREND": 2.0, "RECOVERY": 1.0, "SIDEWAYS": 0.0, "DOWNTREND": -1.0, "DEEP_DOWN": -2.0}.get(regime),
    }


def low_vol_points(row: dict[str, Any]) -> int | None:
    """ADR-030 shadow band on ``idio_vol_60`` (percent per session); None without the input."""
    value = finite(row.get("idio_vol_60"))
    if value is None:
        return None
    points = int(LOW_VOL_SHADOW["points"])
    if value <= LOW_VOL_SHADOW["low_max_pct"]:
        return points
    if value > LOW_VOL_SHADOW["high_min_pct"]:
        return -points
    return 0


def factor_values(signals: dict[str, float | None], horizon: str, *, include_extras: bool = True) -> dict[str, float | None]:
    def strict(keys: Iterable[str], cap: float) -> float | None:
        values = [signals.get(key) for key in keys]
        return None if any(value is None for value in values) else clip(sum(float(value) for value in values if value is not None) / cap)
    def available(spans: dict[str, int]) -> float | None:
        values = {key: signals.get(key) for key in spans if signals.get(key) is not None}
        return clip(sum(float(value) for value in values.values()) / sum(spans[key] for key in values)) if values else None
    flow = {"ff_net": 6, "of_phasefix": 4, "prop_5d": 3, "insider": 2}
    if horizon == "trade" and include_extras:
        flow["depth_wall"] = 3
    return {
        "mean_reversion": strict(("willr_mr", "bb_mr", "overext_ema", "rs_reversal", "deep_dd"), 22),
        # ADR-025: the old registry scores vol_ratio_h (span 3) in HOLD breakout only.
        "breakout": (
            strict(("dist_52w", "trend_st", "vol_ratio_h"), 11) if horizon == "hold" and include_extras
            else strict(("dist_52w", "vol_ratio_h"), 7) if horizon == "hold"
            else strict(("dist_52w", "trend_st"), 8) if include_extras else strict(("dist_52w",), 4)
        ),
        "flow": available(flow),
        "fundamental": available({"fund_core": 8, "cf_core": 3}) if include_extras else strict(("fund_core",), 8),
        "growth": strict(("growth_core",), 5),
        "context": strict(("mkt_context",), 2),
    }
def _decision(score: float, thresholds: dict[str, Any]) -> str:
    # ADR-029: each cut belongs to the band above it, as in the old v4 scorer
    # (score >= cut) and Gen 6: -10 is NEUTRAL, -25 is SELL.
    if score >= thresholds["strong_buy"]:
        return "STRONG BUY"
    if score >= thresholds["buy"]:
        return "BUY"
    if score < thresholds["strong_sell"]:
        return "STRONG SELL"
    if score < thresholds["sell"]:
        return "SELL"
    return "NEUTRAL"


def score_factors(factors: dict[str, float | None], regime: str, weights: dict[str, float], *, bonus: bool) -> dict[str, Any]:
    gate_index = REGIMES.index(regime if regime in REGIMES else "UNKNOWN")
    gates = {name: GATES[name][gate_index] for name in factors}
    included = {name: float(value) for name, value in factors.items() if value is not None and weights[name] > 0 and gates[name] > 0}
    available_weight = sum(weights[name] * gates[name] for name in included)
    if available_weight <= 0:
        raise ValueError("NO_AVAILABLE_SSI_SCORING_FACTORS")
    contributions = {name: 100 * weights[name] * gates[name] * value / available_weight for name, value in included.items()}
    raw = sum(contributions.values())
    aligned = sum(1 for value in included.values() if abs(value) >= .3 and (raw == 0 or math.copysign(1, value) == math.copysign(1, raw)))
    confluence = (5 if raw > 0 else -5) if bonus and aligned >= 3 else 0
    return {
        "score": round(clip(raw + confluence, -100, 100), 2),
        "core_score": round(clip(raw, -100, 100), 2), "raw_score": raw,
        "available_weight": round(available_weight, 6),
        "n_aligned": aligned,
        "confluence_bonus": confluence,
        "contributions": contributions,
        "gates": gates,
    }


# ADR-025: the old v4 TRADE extras (steps/v2f_step_scoring_v4.py v4.3-v4.18,
# utils/ff_intraday.py, utils/of_buy_pressure.py), on SSI inputs.
SESSION_OPEN, SESSION_LUNCH_START, SESSION_LUNCH_END, SESSION_CLOSE = 555, 690, 780, 870
FF_INTRA_FRACTION_GATE = .35
FF_INTRA_FLAG_RATIO = .08
FF_INTRA_FLAG_NET_VND = 10_000_000_000
FF_INTRA_FLAG_POINTS = 3
BUY_PRESSURE_BUY_RATIO = .55
BUY_PRESSURE_SELL_RATIO = .45
BUY_PRESSURE_VOLUME_GATE = 1.0
BUY_PRESSURE_MIN_TRADES = 50
BUY_PRESSURE_POINTS = 4


def session_fraction(snap_time: Any) -> float | None:
    """Share of the continuous session elapsed at ``snap_time`` (old utils/ff_intraday)."""
    try:
        hours, minutes = str(snap_time).split(":")[:2]
        minute = int(hours) * 60 + int(minutes)
    except (ValueError, AttributeError):
        return None
    morning = SESSION_LUNCH_START - SESSION_OPEN
    total = morning + SESSION_CLOSE - SESSION_LUNCH_END
    if minute <= SESSION_OPEN:
        return 0.0
    if minute >= SESSION_CLOSE:
        return 1.0
    if minute <= SESSION_LUNCH_START:
        elapsed = minute - SESSION_OPEN
    elif minute <= SESSION_LUNCH_END:
        elapsed = morning
    else:
        elapsed = morning + minute - SESSION_LUNCH_END
    return round(elapsed / total, 4)


def ff_intra_flag_points(row: dict[str, Any]) -> int:
    """Foreign investors buying/selling hard today: same side, |net/turnover| >= 8%, |net| >= 10 bn VND."""
    net = finite(row.get("ff_intra_net"))
    ratio = finite(row.get("ff_intra_ratio"))
    fraction = session_fraction(row.get("snap_time"))
    if net is None or ratio is None or fraction is None or fraction < FF_INTRA_FRACTION_GATE:
        return 0
    if net > 0 and ratio >= FF_INTRA_FLAG_RATIO and net >= FF_INTRA_FLAG_NET_VND:
        return FF_INTRA_FLAG_POINTS
    if net < 0 and ratio <= -FF_INTRA_FLAG_RATIO and abs(net) >= FF_INTRA_FLAG_NET_VND:
        return -FF_INTRA_FLAG_POINTS
    return 0


def buy_pressure(row: dict[str, Any]) -> tuple[int, float | None]:
    """Buy ratio by trade count on the same-session tape, gated by volume and trade count."""
    if row.get("of_tape_usable") is not True:
        return 0, None
    buys = finite(row.get("of_tape_buy_trades"))
    sells = finite(row.get("of_tape_sell_trades"))
    total = finite(row.get("of_tape_total_trades"))
    volume_ratio = finite(row.get("vol_ma_ratio"))
    if buys is None or sells is None or buys + sells <= 0:
        return 0, None
    ratio = buys / (buys + sells)
    if total is None or total < BUY_PRESSURE_MIN_TRADES or volume_ratio is None or volume_ratio < BUY_PRESSURE_VOLUME_GATE:
        return 0, ratio
    if ratio >= BUY_PRESSURE_BUY_RATIO:
        return BUY_PRESSURE_POINTS, ratio
    if ratio <= BUY_PRESSURE_SELL_RATIO:
        return -BUY_PRESSURE_POINTS, ratio
    return 0, ratio


def trade_extras(row: dict[str, Any]) -> dict[str, Any]:
    pressure, ratio = buy_pressure(row)
    return {
        "ff_intra_flag_pts": ff_intra_flag_points(row), "of_bp_pts": pressure,
        "of_buy_ratio": ratio, "session_fraction": session_fraction(row.get("snap_time")),
    }


def finalize_trade(
    trade: dict[str, Any], extras: dict[str, Any], thresholds: dict[str, Any], *, enabled: bool,
) -> dict[str, Any]:
    """TRADE score with the old extras, and the old guard: extras may upgrade
    a decision the core score earned, never create a BUY (old v4.7 rule)."""
    points = (extras["ff_intra_flag_pts"] + extras["of_bp_pts"]) if enabled else 0
    core = trade["core_score"]
    score = round(clip(trade["raw_score"] + trade["confluence_bonus"] + points, -100, 100), 2)
    decision = _decision(score, thresholds)
    guard = None
    if enabled:
        if decision == "STRONG BUY" and core < thresholds["strong_buy"]:
            decision, guard = "BUY", "SB→BUY"
        if decision == "BUY" and core < thresholds["buy"]:
            decision, guard = "NEUTRAL", "BUY→NEUTRAL"
    return {"score": score, "decision": decision, "extras_points": points, "extras_guard": guard}


def _confidence(trade: dict[str, Any], groups: int = len(GATES)) -> str:
    """HIGH: most of the weight has data and at least half of the scorer's groups agree."""
    if trade["available_weight"] >= .7 and trade["n_aligned"] >= math.ceil(groups / 2):
        return "HIGH"
    return "MEDIUM" if trade["available_weight"] >= .5 else "LOW"


def profile_scorer(profile: dict[str, Any]) -> str:
    return str(profile.get("scorer") or V4_SCORER)


def analysis_inputs(profile: dict[str, Any]) -> tuple[str, ...] | None:
    """Raw fields of the Analysis tab for a scorer with its own formula: what it
    scores, plus liquidity and size as context. None keeps the v4 list."""
    if profile_scorer(profile) != v5.SCORER:
        return None
    return (*(signal.field for signal in v5.SIGNALS), "adtv_20d_bil", "market_cap_bil")


def is_shadow_profile(profile: dict[str, Any]) -> bool:
    return profile.get("stage") == SHADOW_STAGE


def check_profiles(config: dict[str, Any]) -> list[str]:
    """The registered versions, after the checks that must hold before any row is scored."""
    versions = list(config.get("scoring_versions") or [config["version"]])
    profiles = config.get("profiles") or {}
    unknown_versions = [version for version in versions if version not in profiles]
    if unknown_versions:
        raise ValueError(f"UNSUPPORTED_SSI_SCORING_PROFILES:{unknown_versions}")
    if config["version"] not in versions:
        raise ValueError("SSI_PRIMARY_SCORING_VERSION_NOT_REGISTERED")
    if is_shadow_profile(profiles[config["version"]]):
        raise ValueError(f"SSI_PRIMARY_PROFILE_IN_SHADOW_STAGE:{config['version']}")
    for version in versions:
        scorer = profile_scorer(profiles[version])
        if scorer not in (V4_SCORER, v5.SCORER):
            raise ValueError(f"UNSUPPORTED_SSI_SCORER:{version}:{scorer}")
        if scorer == v5.SCORER and not set(v5.SHADOW_INPUTS) <= feature_engine.shadow_fields_of(version):
            raise ValueError(f"SSI_V5_INPUTS_NOT_DECLARED:{version}")
    return versions


def _row_identity(
    row: dict[str, Any], scoring_version: str, profile: dict[str, Any], *, calculation_version: str,
    contract_version: str, definition_version: str, definitions: dict[str, str], regime: str,
) -> dict[str, Any]:
    """Who, when, from which release and with which definitions: the same for every scorer."""
    signal_date, snap_time = str(row.get("signal_date") or ""), str(row.get("snap_time") or "")
    symbol = str(row.get("symbol") or "")
    digest = hashlib.sha256(f"ssi|{symbol}|{signal_date}|{snap_time}|{scoring_version}".encode()).hexdigest()[:20]
    return {
        "pred_id": f"ssi_{digest}", "symbol": symbol,
        "signal_date": signal_date, "snap_time": snap_time,
        "snapshot_at": row.get("snapshot_at"), "market_observed_at": row.get("market_observed_at"),
        "collected_at": row.get("collected_at"), "collection_cadence": row.get("collection_cadence"),
        "scoring_version": scoring_version,
        "reference_profile": profile["reference_profile"], "profile_extras": bool(profile["extras"]),
        "pipeline_generation": "SSI_INDEPENDENT_2", "market_source": "SSI",
        "fundamental_source": "FHSC", "data_origin": "ssi_raw_independent_calculation",
        "calculation_engine": "ssi_independent_python", "calculation_version": calculation_version,
        "signal_contract_version": contract_version,
        "signal_definition_version": definition_version,
        "signal_definitions": dict(definitions),
        "input_feature_version": row.get("feature_version") or FORMULA_VERSION,
        "raw_release_id": row.get("raw_release_id"), "input_layer": "ssi_independent_raw",
        "raw_input_release_ids": row.get("raw_input_release_ids") or {},
        "price": finite(row.get("price")), "previous_close": finite(row.get("previous_close")),
        "regime": regime, "market_regime": regime, "regime_method": regime_method(row),
    }


def _source_provenance(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "market": "SSI", "fundamental": "FHSC",
        "feature_layer": row.get("feature_version") or FORMULA_VERSION,
        "raw_release_id": row.get("raw_release_id"),
        "raw_input_release_ids": row.get("raw_input_release_ids") or {},
        "input_layer": "ssi_independent_raw", "bctc_engine": "ssi",
        "bctc_history_bootstrap_id": row.get("bctc_history_bootstrap_id"),
        "bctc_history_bootstrap_used": bool(row.get("cash_flow_bootstrap_used")),
        "standalone": True, "gen6_dependencies": [],
        "gen6_scores_consumed": False, "gen6_signals_consumed": False,
    }


# Row fields only the v4 formula produces: counterfactual scores for the Gen 6
# comparison (ADR-017), the low-volatility (ADR-030) and volume-curve (ADR-044) shadows.
V4_ONLY_ROW_FIELDS = (
    "score_trade_legacy_insider", "decision_legacy_insider", "_legacy_insider_delta",
    "score_trade_legacy_depth", "decision_legacy_depth", "_legacy_depth_delta",
    "score_trade_legacy", "decision_legacy", "_legacy_delta",
    "score_hold_legacy", "n_supergroups_aligned_legacy", "confidence_legacy",
    "low_vol_points", "score_trade_lowvol", "decision_lowvol", "_lowvol_delta", "shadow_contract",
    "of_phasefix_curve_shadow", "score_trade_curve_shadow", "decision_curve_shadow", "_curve_shadow_delta",
    "curve_shadow_contract", "legacy_contract",
)


def _score_row_v5(
    row: dict[str, Any], config: dict[str, Any], scoring_version: str, profile: dict[str, Any],
    evidence: dict[str, Any], regime: str, previous: dict[str, Any] | None,
) -> dict[str, Any]:
    """ADR-058: one row of the v5 scorer, in the ledger shape of the v4 rows.

    Fields that only exist in the v4 formula (extras, confluence, legacy and
    shadow variants) are null here, not 0: they were not calculated."""
    result = v5.score(row, profile["weights"], profile["market_fall"], profile["score_scale"])
    signals, factors = result["signals"], result["groups"]
    decision = _decision(result["score"], config["decision_thresholds"])
    if previous is not None and previous.get("signal_definition_version") != v5.SIGNAL_DEFINITION_VERSION:
        previous = None
    session_over = str(row.get("snap_time") or "")[:5] >= intraday_stability.FINAL_SNAP
    levels, plan = v5.trade_plan(row, decision, profile["trade_plan"], previous, session_over)
    return {
        **_row_identity(
            row, scoring_version, profile, calculation_version=v5.CALCULATION_VERSION,
            contract_version=v5.SIGNAL_CONTRACT_VERSION, definition_version=v5.SIGNAL_DEFINITION_VERSION,
            definitions=v5.SIGNAL_DEFINITIONS, regime=regime,
        ),
        # One score for both horizons (see the module docstring of ssi_v5_scoring).
        "score_trade": result["score"], "total_score": result["score"], "score_hold": result["score"],
        "decision": decision,
        "score_trade_core": result["score"], "trade_extras_points": None,
        # ADR-060: the score without the group that only counts in a market fall, and the
        # share every group really had in this score.
        "score_trade_base": result["base_score"], "factor_shares": result["shares"],
        "ff_intra_flag_pts": None, "of_bp_pts": None, "of_buy_ratio": None,
        "session_fraction": session_fraction(row.get("snap_time")), "extras_guard": None,
        "confidence": _confidence(result, result["n_groups"]),
        "available_weight": result["available_weight"],
        "configured_weight": round(sum(profile["weights"].values()), 6),
        "missing_data_policy": config["missing_data_policy"],
        "signal_coverage": sum(value is not None for value in signals.values()), "signal_count": len(v5.SIGNALS),
        "missing_signals": [name for name, value in signals.items() if value is None],
        "signals": signals, "signal_groups": dict(v5.SIGNAL_GROUPS), "factors": factors, "hold_factors": {},
        "indicator_evidence": {**evidence, **v5.evidence(row), **levels},
        "factor_contributions": result["contributions"], "hold_factor_contributions": {},
        "n_supergroups_aligned": result["n_aligned"], "confluence_bonus": None,
        # With or against a buyer, as lights on the web: the session so far (ADR-059) and the
        # proprietary desks (ADR-060). Then how to buy a BUY row, and why at that price.
        **result["lights"], "trade_plan": plan,
        "legacy_signals": {},
        "quant_parity": _compact_parity(row.get("quant_parity")),
        "shadow_features": dict(row.get("shadow_features") or {}),
        **{key: None for key in V4_ONLY_ROW_FIELDS},
        "source_provenance": _source_provenance(row),
    }


def score_rows(
    input_rows: list[dict[str, Any]], config: dict[str, Any], versions: list[str], history: Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    """One run scored for every version: symbol by symbol, each in the order of ``versions``.

    ADR-060: the v5 scorer compares a symbol with the others of its run, and its buy price
    depends on the label of the market session before, read from ``history`` (published rows)."""
    trials = {version for version in versions if profile_scorer(config["profiles"][version]) == v5.SCORER}
    market = v5.market_inputs(input_rows) if trials else {}
    published = {(row.get("scoring_version"), row.get("symbol"), row.get("signal_date")): row
                 for row in history if row.get("scoring_version") in trials}
    return [
        score_row({**row, **market[row["symbol"]]}, config, version,
                  published.get((version, row["symbol"], row.get("vnindex_as_of"))))
        if version in trials else score_row(row, config, version)
        for row in input_rows for version in versions
    ]


def score_row(
    row: dict[str, Any], config: dict[str, Any], version: str | None = None, previous: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """One symbol for one version. ``previous``: its published row of the session before (v5 only)."""
    scoring_version = version or str(config["version"])
    profiles = config.get("profiles") or {}
    if scoring_version not in profiles:
        raise ValueError(f"UNSUPPORTED_SSI_SCORING_PROFILE:{scoring_version}")
    profile = profiles[scoring_version]
    include_extras = bool(profile["extras"])
    trade_weights = profile["weights"]
    hold_weights = config["weights"]["hold"]
    if row.get("market_source") != config["sources"]["market"]:
        raise ValueError("SSI_INPUT_MARKET_SOURCE_MUST_BE_SSI")
    if row.get("fundamental_source") != config["sources"]["fundamental"]:
        raise ValueError("SSI_INPUT_FUNDAMENTAL_SOURCE_MUST_BE_FHSC")
    signal_date = str(row.get("signal_date") or "")
    if row.get("ohlcv_as_of") != signal_date:
        raise ValueError("SSI_MARKET_SIGNAL_DATE_MUST_MATCH_OHLCV_SESSION")
    evidence = {key: row.get(key) for key in INDICATOR_EVIDENCE_FIELDS}
    evidence["industry"] = (row.get("fundamental_metrics") or {}).get("industry")
    regime = independent_regime(row)
    if profile_scorer(profile) == v5.SCORER:
        return _score_row_v5(row, config, scoring_version, profile, evidence, regime, previous)
    signals = independent_signals(row, regime)
    trade_factors = factor_values(signals, "trade", include_extras=include_extras)
    hold_factors = factor_values(signals, "hold", include_extras=include_extras)
    trade = score_factors(trade_factors, regime, trade_weights, bonus=include_extras)
    hold = score_factors(hold_factors, regime, hold_weights, bonus=False)
    thresholds = config["decision_thresholds"]
    extras = trade_extras(row)
    final = finalize_trade(trade, extras, thresholds, enabled=include_extras)
    # ADR-030 shadow: the same TRADE score with the low-volatility points in
    # the core score. Never feeds score_trade, decision or Gen 6 parity.
    low_vol = low_vol_points(row)
    shadow_raw = trade["raw_score"] + (low_vol or 0)
    shadow_final = finalize_trade(
        {**trade, "raw_score": shadow_raw, "core_score": round(clip(shadow_raw, -100, 100), 2)},
        extras, thresholds, enabled=include_extras,
    )
    # ADR-044 shadow: the same TRADE score with ``of_phasefix`` on the
    # re-measured volume curve. Never feeds score_trade, decision or parity.
    curve = volume_curve_shadow()
    curve_shadow: dict[str, Any] = {
        "of_phasefix_curve_shadow": None, "score_trade_curve_shadow": None,
        "decision_curve_shadow": None, "_curve_shadow_delta": None, "curve_shadow_contract": None,
    }
    if curve is not None:
        curve_phase = phase_points(finite(row.get("of_vol_spike_pct")), curve_fraction(row.get("snap_time"), curve["anchors"]))
        curve_trade = score_factors(
            factor_values({**signals, "of_phasefix": curve_phase}, "trade", include_extras=include_extras),
            regime, trade_weights, bonus=include_extras,
        )
        curve_final = finalize_trade(curve_trade, extras, thresholds, enabled=include_extras)
        curve_shadow = {
            "of_phasefix_curve_shadow": curve_phase, "score_trade_curve_shadow": curve_final["score"],
            "decision_curve_shadow": curve_final["decision"],
            "_curve_shadow_delta": round(curve_final["score"] - final["score"], 2),
            "curve_shadow_contract": {
                "adr": "ADR-044", "production_effect": False, "curve_version": curve["curve_version"],
                "changes": ["of_phasefix"], "purpose": "intraday_stability_forward_test",
            },
        }
    old_signals = legacy_signals(row)
    legacy: dict[str, Any] = {}
    for name, overrides in (*((name, {key: old_signals[key]}) for name, key in LEGACY_VARIANTS.items()), ("all", old_signals)):
        variant = score_factors(
            factor_values({**signals, **overrides}, "trade", include_extras=include_extras),
            regime, trade_weights, bonus=include_extras,
        )
        suffix = "" if name == "all" else f"_{name}"
        variant_final = finalize_trade(variant, extras, thresholds, enabled=include_extras)
        legacy[f"score_trade_legacy{suffix}"] = variant_final["score"]
        legacy[f"decision_legacy{suffix}"] = variant_final["decision"]
        legacy[f"_legacy{suffix}_delta"] = round(variant_final["score"] - final["score"], 2)
    # ADR-018: the full Gen6-equivalent view also needs the hold score and the
    # display fields that depend on insider/depth, so a same-observation
    # comparison with Gen 6 uses one definition set end to end.
    legacy_trade = score_factors(
        factor_values({**signals, **old_signals}, "trade", include_extras=include_extras),
        regime, trade_weights, bonus=include_extras,
    )
    legacy_hold = score_factors(
        factor_values({**signals, **old_signals}, "hold", include_extras=include_extras),
        regime, hold_weights, bonus=False,
    )
    legacy["score_hold_legacy"] = legacy_hold["score"]
    legacy["n_supergroups_aligned_legacy"] = legacy_trade["n_aligned"]
    legacy["confidence_legacy"] = _confidence(legacy_trade)
    non_null = sum(value is not None for value in signals.values())
    return {
        **_row_identity(
            row, scoring_version, profile, calculation_version=CALCULATION_VERSION,
            contract_version=SIGNAL_CONTRACT_VERSION, definition_version=SIGNAL_DEFINITION_VERSION,
            definitions=SIGNAL_DEFINITIONS, regime=regime,
        ),
        "score_trade": final["score"], "total_score": final["score"], "score_hold": hold["score"],
        "decision": final["decision"],
        # Points shown are the points applied: profiles without extras (v4.19) get 0.
        "score_trade_core": trade["core_score"], "trade_extras_points": final["extras_points"],
        "ff_intra_flag_pts": extras["ff_intra_flag_pts"] if include_extras else 0,
        "of_bp_pts": extras["of_bp_pts"] if include_extras else 0,
        "of_buy_ratio": extras["of_buy_ratio"], "session_fraction": extras["session_fraction"],
        "extras_guard": final["extras_guard"],
        "confidence": _confidence(trade),
        "available_weight": trade["available_weight"], "configured_weight": round(sum(trade_weights.values()), 6),
        "missing_data_policy": config["missing_data_policy"],
        "signal_coverage": non_null, "signal_count": len(SIGNAL_SPANS),
        "missing_signals": [name for name, value in signals.items() if value is None],
        "signals": signals, "factors": trade_factors, "hold_factors": hold_factors,
        "indicator_evidence": evidence,
        "factor_contributions": trade["contributions"], "hold_factor_contributions": hold["contributions"],
        "n_supergroups_aligned": trade["n_aligned"], "confluence_bonus": trade["confluence_bonus"],
        "legacy_signals": old_signals, **legacy,
        # ADR-040: dual-run result of this row's library indicators, and the
        # library-only shadow inputs measured forward (never scored).
        "quant_parity": _compact_parity(row.get("quant_parity")),
        "shadow_features": dict(row.get("shadow_features") or {}),
        "low_vol_points": low_vol, "score_trade_lowvol": shadow_final["score"],
        "decision_lowvol": shadow_final["decision"],
        "_lowvol_delta": round(shadow_final["score"] - final["score"], 2),
        "shadow_contract": {**LOW_VOL_SHADOW, "purpose": "forward_test_before_promotion"},
        **curve_shadow,
        "legacy_contract": {"adr": "ADR-017", "production_effect": False, "purpose": "gen6_comparison",
                            "variants": dict(LEGACY_VARIANTS)},
        "source_provenance": _source_provenance(row),
    }

def _compact_parity(record: dict[str, Any] | None) -> dict[str, Any] | None:
    if not record:
        return None
    return {key: record.get(key) for key in ("spec_version", "mode", "checked", "mismatched")}


def report_quant_parity(summary: dict[str, Any]) -> str | None:
    """A GitHub Actions error line when the dual run disagrees (ADR-040).

    The run still publishes: mismatched fields already kept their old value."""
    if summary.get("status") == "clean":
        return None
    fields = ", ".join(f"{name}×{count}" for name, count in (summary.get("mismatched_by_field") or {}).items())
    return (
        "::error title=SSI quant parity (ADR-040)::"
        f"{summary.get('mismatched')} lệch / {summary.get('checked')} lần đối chiếu, "
        f"{summary.get('library_errors')} lỗi thư viện; đã dùng số code cũ. {fields}"
    )


def load_input_rows(
    config: dict[str, Any], required_raw_release_id: str | None = None,
    *, chart_history: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Calculate features only for the requested/current immutable raw release."""
    del config
    if required_raw_release_id:
        if not RELEASE_RE.fullmatch(required_raw_release_id):
            raise RuntimeError(f"SSI_RAW_RELEASE_NOT_FOUND:{required_raw_release_id}")
        release_dir = RAW_ROOT / "releases" / required_raw_release_id
        if not release_dir.is_dir():
            raise RuntimeError(f"SSI_RAW_RELEASE_NOT_FOUND:{required_raw_release_id}")
    else:
        release_dir, _ = load_current_manifest()
    if chart_history is None:
        _, rows = build_feature_rows(release_dir)
    else:
        _, rows = build_feature_rows(release_dir, chart_history=chart_history)
    if not rows:
        release_id = required_raw_release_id or release_dir.name
        raise RuntimeError(f"SSI_RAW_RELEASE_NOT_FOUND:{release_id}")
    return rows


def load_stored_scored_history(before_date: str) -> list[dict[str, Any]]:
    """Reuse already calculated SSI rows; historical raw is never recalculated."""
    latest: dict[tuple[str, str, str], dict[str, Any]] = {}
    if not SSI_HISTORY.exists():
        return []
    for path in sorted(SSI_HISTORY.glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            signal_date = str(row.get("signal_date") or "")
            symbol = str(row.get("symbol") or "")
            if signal_date and symbol and signal_date < before_date:
                version = str(row.get("scoring_version") or "")
                latest[(signal_date, symbol, version)] = row
    return [latest[key] for key in sorted(latest)]


def restart_changed_trials(
    rows: list[dict[str, Any]], current_rows: list[dict[str, Any]], trials: Iterable[str],
) -> None:
    """ADR-059: a trial whose definitions changed in place is measured from zero again.

    A new scoring version starts a new forward bucket by its name (golden rule 4). A trial
    changed under its old name does not, so its rows scored under other definitions than
    this run's leave the forward measures; their score and decision stay as published."""
    trials = set(trials)
    current = {row["scoring_version"]: row["signal_definition_version"] for row in current_rows}
    for row in rows:
        version = row.get("scoring_version")
        if version in trials and row.get("signal_definition_version") != current[version]:
            row["shadow_forward_eligible"] = False


def attach_outcomes(rows: list[dict[str, Any]], ohlc_by_symbol: dict[str, list[dict[str, Any]]]) -> None:
    """Measure close-to-close returns on one SSI OHLC adjustment basis.

    A provider can revise older OHLC for corporate actions. Dividing a later
    adjusted close by a prediction's original, unadjusted snapshot price would
    create a false return. Require the signal-date bar in the same SSI release.
    """
    by_symbol: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        by_symbol.setdefault(row["symbol"], []).append(row)
    for symbol, predictions in by_symbol.items():
        prices = ohlc_by_symbol.get(symbol, [])
        closes_by_date = {str(item.get("date")): finite(item.get("close")) for item in prices}
        for prediction in predictions:
            later = [item for item in prices if str(item.get("date")) > prediction["signal_date"]]
            base = closes_by_date.get(prediction["signal_date"])
            prediction["outcome_base_close"] = base
            for horizon in (3, 5, 10):
                key = f"ret_{horizon}d"
                future_close = finite(later[horizon - 1].get("close")) if len(later) >= horizon else None
                prediction[key] = round((future_close / base - 1) * 100, 4) if base and future_close else None


def _pearson(pairs: list[tuple[float, float]]) -> float | None:
    if len(pairs) < 3:
        return None
    xs, ys = zip(*pairs)
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    numerator = sum((x - mx) * (y - my) for x, y in pairs)
    denominator = math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    return round(numerator / denominator, 6) if denominator else None


def ic_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for horizon in (3, 5, 10):
        pairs = [(float(row["score_trade"]), float(row[f"ret_{horizon}d"])) for row in rows if row.get(f"ret_{horizon}d") is not None]
        result[f"ret_{horizon}d"] = {"n": len(pairs), "pearson": _pearson(pairs)}
    return result


def buy_robustness(rows: list[dict[str, Any]], latest_date: str) -> list[dict[str, Any]]:
    """Count SSI-native BUY decisions in at most 15 observed market sessions."""
    dates = sorted({str(row["signal_date"]) for row in rows if row.get("signal_date") and row["signal_date"] <= latest_date})[-15:]
    window = [row for row in rows if row.get("signal_date") in dates]
    latest_buys = {str(row["symbol"]) for row in window if row.get("signal_date") == latest_date
                   and row.get("decision") in {"BUY", "STRONG BUY"}}
    result = []
    for symbol in sorted(latest_buys):
        symbol_rows = [row for row in window if row.get("symbol") == symbol]
        buy_dates = {str(row["signal_date"]) for row in symbol_rows if row.get("decision") in {"BUY", "STRONG BUY"}}
        today = [row for row in symbol_rows if row.get("signal_date") == latest_date]
        today_buy = [row for row in today if row.get("decision") in {"BUY", "STRONG BUY"}]
        consecutive = 0
        for day in reversed(dates):
            if day not in buy_dates:
                break
            consecutive += 1
        result.append({
            "symbol": symbol, "total_days_15d": len({row["signal_date"] for row in symbol_rows}),
            "buy_days_15d": len(buy_dates), "total_snaps_today": len(today),
            "buy_snaps_today": len(today_buy),
            "first_buy_snap_vn": min((str(row.get("snap_time"))[:5] for row in today_buy), default=None),
            "consecutive_buy_days": consecutive,
        })
    return result


def industry_ic(rows: list[dict[str, Any]], latest: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Five-session score IC by SSI reference industry, never using Gen6 rows."""
    industry_by_symbol = {str(row["symbol"]): str((row.get("indicator_evidence") or {}).get("industry") or "")
                          for row in latest}
    pairs: dict[str, list[tuple[float, float]]] = {}
    for row in rows:
        industry = industry_by_symbol.get(str(row.get("symbol")), "")
        ret5 = finite(row.get("ret_5d"))
        score = finite(row.get("score_trade"))
        if industry and ret5 is not None and score is not None:
            pairs.setdefault(industry, []).append((score, ret5))
    return {industry: {"ic": _pearson(values), "n": len(values)} for industry, values in sorted(pairs.items())}


def add_active_buying(chart_history: dict[str, dict[str, Any]], rows: list[dict[str, Any]]) -> None:
    """ADR-078: the share of active buying that every session was scored with, beside the other
    numbers of that session on the chart. Only the runs of a session read its tape, so the earlier
    sessions come from the ledger rows; the first with this number is 25/12/2026."""
    sessions = {
        (symbol, item["date"]): item
        for symbol, own in chart_history.items() for item in (own.get("series") or {}).get("sessions", [])
    }
    for row in rows:
        share = finite((row.get("indicator_evidence") or {}).get("active_buy_share"))
        session = sessions.get((row["symbol"], row["signal_date"]))
        if share is not None and session is not None:
            session["active_buy_share"] = round(share, 4)


def _write_json(path: Path, value: Any, *, compact: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    layout: dict[str, Any] = {"separators": (",", ":")} if compact else {"indent": 2}
    path.write_text(json.dumps(value, ensure_ascii=False, **layout) + "\n", encoding="utf-8")


def build(required_raw_release_id: str | None = None) -> dict[str, Any]:
    """Score, measure and publish every profile of the config on one raw release.

    ADR-058: a shadow profile must never stop the published ones. If anything
    fails while it takes part, the same inputs are published again without it and
    the reason goes to the run log; its rows of earlier days stay in the ledger."""
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    versions = check_profiles(config)
    chart_history: dict[str, dict[str, Any]] = {}
    input_rows = load_input_rows(config, required_raw_release_id, chart_history=chart_history)
    published = [version for version in versions if not is_shadow_profile(config["profiles"][version])]
    try:
        return _build_profiles(config, versions, input_rows, chart_history, required_raw_release_id)
    except Exception as error:  # noqa: BLE001 - any failure, whatever its type, is retried without the trial
        if published == versions:
            raise
        print(trial_failure_annotation([version for version in versions if version not in published], error))
    return _build_profiles(config, published, input_rows, chart_history, required_raw_release_id)


def trial_failure_annotation(trials: list[str], error: Exception) -> str:
    """GitHub annotation: which shadow profiles this run left out, and why."""
    detail = " ".join(f"{type(error).__name__}: {error}".split())[:300]
    return (f"::error title=Bản chạy thử bị bỏ khỏi lượt này::{', '.join(trials)} lỗi nên lượt này chỉ công bố "
            f"các bản còn lại: {detail}")


def _build_profiles(
    config: dict[str, Any], versions: list[str], input_rows: list[dict[str, Any]],
    chart_history: dict[str, dict[str, Any]], required_raw_release_id: str | None,
) -> dict[str, Any]:
    # ADR-058: a shadow profile is scored and measured like the others, but the
    # owner's checkpoint for the published profiles (ADR-045) does not wait for it.
    published = [version for version in versions if not is_shadow_profile(config["profiles"][version])]
    trials = [version for version in versions if version not in published]
    v4_versions = [version for version in versions if profile_scorer(config["profiles"][version]) == V4_SCORER]

    if not input_rows:
        raise RuntimeError("NO_IMMUTABLE_SHARED_RAW_SSI_FHSC_INPUT_ROWS")
    history = load_stored_scored_history(max(str(row["signal_date"]) for row in input_rows))
    current_scored = score_rows(input_rows, config, versions, history)
    scored = history + current_scored
    restart_changed_trials(scored, current_scored, trials)
    raw_release_id = str(current_scored[0].get("raw_release_id") or "")
    if not RELEASE_RE.fullmatch(raw_release_id):
        raise RuntimeError(f"SSI_RAW_RELEASE_ID_INVALID:{raw_release_id}")
    ssi_ohlc = load_release_ohlc(RAW_ROOT / "releases" / raw_release_id, verified=True)
    attach_outcomes(scored, ssi_ohlc)
    generated = datetime.now(timezone.utc).isoformat()
    version_payloads: dict[str, dict[str, Any]] = {}
    histories: dict[str, list[dict[str, Any]]] = {}
    # ADR-033: TP/SL, MFE/MAE and variable correlations of the daily-last BUY
    # signals, on the same SSI release bars as the forward returns above.
    ssi_bars = BarCache(ssi_ohlc)
    analyses: dict[str, dict[str, Any]] = {}
    # ADR-074 (E15.11): each profile's buy plan walked on the same bars, with the
    # resting order, T+2, half exits and the session limit; v4 profiles are also
    # measured with the levels of the profile that has a ``trade_plan``.
    reference_profile = next((name for name, profile in config["profiles"].items() if profile.get("trade_plan")), None)
    reference_plan = config["profiles"][reference_profile]["trade_plan"] if reference_profile else None
    plan_cost_pct = round_trip_pct(paper_portfolio_config())

    for version in versions:
        version_rows = [row for row in scored if row.get("scoring_version") == version]
        dates = sorted({row["signal_date"] for row in version_rows})
        if not dates:
            raise RuntimeError(f"SSI_VERSION_HAS_NO_ROWS:{version}")
        latest_date = dates[-1]
        latest = sorted(
            (row for row in version_rows if row["signal_date"] == latest_date),
            key=lambda row: row["symbol"],
        )
        if required_raw_release_id and any(row.get("raw_release_id") != required_raw_release_id for row in latest):
            raise RuntimeError(f"SSI_RAW_RELEASE_NOT_LATEST:{required_raw_release_id}:{version}")
        if len(latest) < 80:
            raise RuntimeError(f"SSI_LATEST_COVERAGE_BELOW_80:{version}:{len(latest)}")

        ic = ic_summary(version_rows)
        summary = {
            "symbols": len(latest), "history_dates": len(dates), "history_rows": len(version_rows),
            "buy": sum(row["decision"] in {"BUY", "STRONG BUY"} for row in latest),
            "sell": sum(row["decision"] in {"SELL", "STRONG SELL"} for row in latest),
            # Rows with every signal of their own scorer (17 for v4, 27 for v5);
            # the old key keeps its name for the readers that already use it.
            "full_17_signal_rows": sum(row["signal_coverage"] == row["signal_count"] for row in latest),
            "signal_count": latest[0]["signal_count"],
            "minimum_signal_coverage": min(row["signal_coverage"] for row in latest),
            "scored_symbols": len(latest),
        }
        histories[version] = [
            {key: row.get(key) for key in (
                "pred_id", "symbol", "signal_date", "snap_time", "price", "score_trade", "score_hold",
                "decision", "confidence", "regime", "signal_coverage", "outcome_base_close", "ret_3d", "ret_5d", "ret_10d",
            )}
            for row in sorted(
                version_rows,
                key=lambda value: (value["signal_date"], value["symbol"]),
                reverse=True,
            )
        ]
        analyses[version] = outcome_analysis(
            version_rows, ssi_bars, version=version, generated_at=generated, source="ssi",
            inputs=analysis_inputs(config["profiles"][version]),
        )
        analyses[version]["plan_outcomes"] = safe_plan_outcomes(
            version_rows, ssi_bars, ssi_ohlc.keys(), version=version,
            plan=config["profiles"][version].get("trade_plan"), reference=reference_plan,
            reference_profile=reference_profile, cost_pct=plan_cost_pct, generated_at=generated,
        )
        version_payloads[version] = {
            "version": version,
            "reference_profile": config["profiles"][version]["reference_profile"],
            **({"stage": SHADOW_STAGE} if version in trials else {}),
            "signal_date": latest_date,
            "summary": summary,
            "latest": latest,
            "ic": ic,
            # E9.9: official Spearman IC split by definition version, regime
            # method and tape quality; cohorts under 3 matured days show no IC.
            "ic_cohorts": cohort_ic(version_rows),
            "expectancy": analyses[version]["expectancy"],
            "robustness": buy_robustness(version_rows, latest_date),
            "industry_ic": industry_ic(version_rows, latest),
            "ohlc_status": {
                "date": max((bar["date"] for symbol in ssi_ohlc for bar in ssi_ohlc[symbol]
                             if bar["date"] <= latest_date), default=None),
                "synced_at": current_scored[0].get("collected_at"),
                "source": "SSI", "raw_release_id": raw_release_id,
            },
        }

    primary = version_payloads[config["version"]]
    dashboard = {
        "schema_version": 2,
        "version": config["version"],
        "primary_version": config["version"],
        "scoring_versions": versions,
        "generated_at": generated,
        "signal_date": primary["signal_date"],
        "source_provenance": {
            "market": "SSI", "fundamental": "FHSC", "input_layer": "ssi_independent_raw",
            "raw_release_id": raw_release_id, "feature_engine": "ssi",
            "bctc_engine": "ssi", "standalone": True, "gen6_dependencies": [],
            "calculation": "SSI independent from immutable provider raw; no Gen6 artifact consumed",
        },
        "summary": primary["summary"],
        "latest": primary["latest"],
        "ic": primary["ic"],
        # No history here (ADR-062): the web reads each one from its own file, and in the
        # bundle they grew with every session towards the size the web can no longer cache.
        "versions": version_payloads,
        # ADR-040: library vs old code on this release's features.
        "quant_parity": feature_engine.summarize(input_rows, input_rows[0].get("vnindex_quant_parity")),
    }
    _write_json(SSI_SERVING / "dashboard.json", dashboard)
    metadata = {
        "quant_parity": dashboard["quant_parity"],
        "schema_version": dashboard["schema_version"],
        "version": dashboard["version"],
        "primary_version": dashboard["primary_version"],
        "scoring_versions": versions,
        "generated_at": generated,
        "signal_date": dashboard["signal_date"],
        "source_provenance": dashboard["source_provenance"],
        "summary": dashboard["summary"],
        "version_summaries": {
            version: {
                "signal_date": payload["signal_date"],
                "reference_profile": payload["reference_profile"],
                "summary": payload["summary"],
            }
            for version, payload in version_payloads.items()
        },
    }
    for version, payload in version_payloads.items():
        _write_json(
            SSI_SERVING / "today" / f"{version}.json",
            {"version": version, "signal_date": payload["signal_date"], "signals": payload["latest"], "summary": payload["summary"]},
        )
        _write_json(
            SSI_SERVING / "buy" / f"{version}.json",
            {
                "version": version,
                "signal_date": payload["signal_date"],
                "signals": [row for row in payload["latest"] if row["decision"] in {"BUY", "STRONG BUY"}],
                "summary": payload["summary"],
            },
        )
        _write_json(SSI_SERVING / "history" / f"{version}.json", {"version": version, "rows": histories[version]})
        _write_json(SSI_SERVING / "analysis" / f"{version}.json", analyses[version], compact=True)
    add_active_buying(chart_history, scored)
    for symbol in sorted({row["symbol"] for row in primary["latest"]}):
        _write_json(
            SSI_SERVING / "charts" / f"{symbol}.json",
            {
                "source": "SSI", "raw_release_id": raw_release_id, "symbol": symbol,
                "ohlc": chart_history.get(symbol, {}).get("ohlc", []),
                "history_provenance": chart_history.get(symbol, {}).get("provenance", {}),
                # What each session, deal and quarter adds to a number of v5.0; None when it failed.
                "series": chart_history.get(symbol, {}).get("series"),
            },
            compact=True,
        )
    # ADR-028: official daily-mean Spearman IC by factor, signal and industry,
    # plus the marginal reference estimate, from SSI's own rows and returns.
    ic_snapshot = forward_ic_snapshot(
        scored, versions=versions, primary_version=config["version"], generated_at=generated,
        release_id=raw_release_id, source="ssi", horizons=(3, 5, 10),
        industry_of=lambda row: (row.get("indicator_evidence") or {}).get("industry"),
    )
    # ADR-030: production score vs the low-volatility shadow on the same rows.
    # Only the v4 formula carries that shadow.
    shadow_rows = shadow_comparison(
        scored, versions=v4_versions, baseline="score_trade", candidate="score_trade_lowvol",
        inputs={
            "idio_vol_60": lambda row: finite((row.get("indicator_evidence") or {}).get("idio_vol_60")),
            # ADR-040: every shadow field of config/ssi_features.json is measured here.
            **{
                f"shadow:{name}": (lambda row, name=name: finite((row.get("shadow_features") or {}).get(name)))
                for name in feature_engine.load_spec_shadow_fields()
            },
        },
        horizons=(3, 5, 10),
    )
    # ADR-032: do the decisions beat the universe after fees and tax? Read-only.
    paper_portfolio = paper_portfolio_report(
        scored, versions=versions, primary_version=config["version"], generated_at=generated,
    )
    # ADR-045: a dated checkpoint for reviewing the default profile and the rank rule.
    version_review = version_review_report(
        ic_snapshot, paper_portfolio, versions=published, primary_version=config["version"],
        as_of=max(row["signal_date"] for row in scored), generated_at=generated, trials=trials,
    )
    _write_json(
        SSI_SERVING / "ic.json",
        {
            **ic_snapshot,
            "paper_portfolio": paper_portfolio,
            "version_review": version_review,
            "shadow": {
                **LOW_VOL_SHADOW, "baseline": "score_trade", "candidate": "score_trade_lowvol",
                "min_days": IC_MIN_DAYS, "promotion": dict(LOW_VOL_PROMOTION), "rows": shadow_rows,
            },
            # ADR-066: indicators no profile scores, against the later returns of the v5 rows.
            "watched_indicators": {
                version: watched_indicators.report(scored, version, config["profiles"][version])
                for version in versions if version not in v4_versions
            },
            "primary_version": config["version"],
            "generated_at": generated,
            "versions": {version: payload["ic"] for version, payload in version_payloads.items()},
            "cohorts": {version: payload["ic_cohorts"] for version, payload in version_payloads.items()},
        },
    )
    # ADR-044: every published run keeps a compact append-only snapshot, so an
    # intraday decision can be compared with the session's official daily one.
    intraday_stability.append_snapshot(SSI_INTRADAY_HISTORY, current_scored)
    stability = intraday_stability.stability_summary(
        SSI_INTRADAY_HISTORY, scored, versions=versions, primary_version=config["version"],
        shadow=volume_curve_shadow(), generated_at=generated, current_rows=current_scored, trials=trials,
    )
    _write_json(SSI_SERVING / "intraday-stability.json", stability)

    dates = sorted({row["signal_date"] for row in scored})
    expected_history_paths = {SSI_HISTORY / f"{date_value}.jsonl" for date_value in dates}
    SSI_HISTORY.mkdir(parents=True, exist_ok=True)
    for stale_path in SSI_HISTORY.glob("*.jsonl"):
        if stale_path not in expected_history_paths:
            stale_path.unlink()
    for date_value in dates:
        path = SSI_HISTORY / f"{date_value}.jsonl"
        date_rows = [row for row in scored if row["signal_date"] == date_value]
        path.write_text(
            "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in date_rows),
            encoding="utf-8",
        )
    # ADR-082: the same rows cut by symbol, one small file each, for a reader who asks about one stock.
    # Last of all and never in the way: without these files the run is still complete.
    metadata["ticker_files"] = ticker_files.safe_write(
        SSI_SERVING / "tickers", scored, symbols={*ssi_ohlc, *(row["symbol"] for row in current_scored)},
        versions=versions, primary_version=config["version"], trials=trials,
        review=version_review, stability=stability, generated_at=generated,
    )
    _write_json(SSI_SERVING / "metadata.json", metadata)
    return dashboard

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("build",), default="build", nargs="?")
    parser.add_argument("--raw-release-id")
    args = parser.parse_args()
    dashboard = build(args.raw_release_id)
    annotation = report_quant_parity(dashboard.get("quant_parity") or {})
    if annotation:
        print(annotation)
    print(json.dumps({"version": dashboard["version"], "scoring_versions": dashboard["scoring_versions"], "signal_date": dashboard["signal_date"], **dashboard["summary"]}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
