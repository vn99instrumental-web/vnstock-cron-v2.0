"""SSI v5.0 scorer (ADR-058, ADR-059, shadow): fifteen indicators, seven groups, one score.

Pure functions on one SSI feature row. Standard library only; opens no file and
imports no other scorer. ``scripts/ssi_independent_pipeline.py`` calls it for a
profile whose config says ``"scorer": "v5"``; the v4 profiles never reach it.

How a score is made:

1. Each raw input becomes a part on -1..+1: one straight line through 0 at its
   centre, ``(value - centre) / scale``, clipped, the same on logarithms for a
   ratio, or fixed steps where the two-year data has steps. ``points = part x
   span``; the span is the weight of the indicator inside its group.
2. A group is the sum of its points over the sum of the spans that have data. A
   missing input shrinks the group's evidence; it is never filled with zero.
3. ``score = 100 x sum(weight x group) / sum(weight)`` over the groups with
   data. The weights belong to the profile in ``config/ssi_independent.json``.

ADR-059 added two groups. ``orders`` reads the orders placed in the sessions
before this one, so it is the same in every run of a day. ``session`` reads the
session so far (foreign net, active buying, waiting orders), moves with each run,
and is also the dashboard's in-session light (``session_light``). Its weight stays
low on purpose: over 80 sessions 10% helped the intraday runs up to 10 sessions
ahead and cost the closing run nothing; at 30% the 20-session ranking got worse.

What v4 has and v5 leaves out (change of the 5-session IC when the part is
taken out of v4.17 / v4.18, 501 sessions):

* market-regime gates: +0.0013 / +0.0004, no effect (t <= 0.7);
* confluence bonus: -0.0022 / -0.0016, it helps v4 a little; added to v5 it
  gives nothing on the validation period (-0.0002).

HOLD is the TRADE score: the weight rule gives the same groups almost the same
weights over 5 and over 20 sessions, so a second formula would add nothing.
"""
from __future__ import annotations

import math
from typing import Any, Callable, NamedTuple

SCORER = "v5"
CALCULATION_VERSION = "5.0.1"
SIGNAL_CONTRACT_VERSION = "ssi-v5-signal-v1"
SIGNAL_DEFINITION_VERSION = "ssi-v5-signal-defs-2"
# A group counts as aligned with the score from this strength, as in v4.
ALIGNED_MIN = .3
# Share of a group's spans that must have data, where one input alone would mislead:
# the session needs the foreign flow and at least one of its other two inputs.
GROUP_MIN_DATA = {"session": .6}
# The in-session light is this group; it turns on from this strength on either side.
LIGHT_GROUP = "session"
LIGHT_MIN = .3


def finite(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def clip(value: float, low: float = -1.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _line(centre: float, scale: float) -> Callable[[float], float]:
    """0 at ``centre``, +-1 one ``scale`` away; a negative scale means low is good."""
    return lambda value: (value - centre) / scale


def _log_line(centre: float, full: float) -> Callable[[float], float | None]:
    """For a ratio: 0 at ``centre``, +1 at ``full``, equal steps for equal percentages."""
    return lambda value: math.log(value / centre) / math.log(full / centre) if value > 0 else None


def _earnings_yield(pe: float) -> float | None:
    """Trailing earnings over price: 7% is neutral, 12% (P/E 8.3) is +1, a loss is -1."""
    return None if pe == 0 else (1 / pe - .07) / .05


def _price_to_book(pb: float) -> float | None:
    """P/B 1.8 is neutral, 0.6 is +1, 3.0 is -1; negative equity is -1."""
    return None if pb == 0 else -1.0 if pb < 0 else (1.8 - pb) / 1.2


def _squeeze(on: float) -> float:
    """Bollinger bands inside the Keltner channel: the price is stuck, -1; else 0."""
    return -1.0 if on >= .5 else 0.0


def _position_52w(position: float) -> float:
    """Place inside the 52-week range. The two ends did best, the middle worst."""
    if position >= .95:
        return 1.0
    if position >= .8:
        return .5
    if position >= .65:
        return 0.0
    if position >= .35:
        return -.5
    return 0.0 if position >= .2 else .5


class Signal(NamedTuple):
    key: str
    group: str
    span: int
    field: str
    # True: a library-only field of config/ssi_features.json (stage ``shadow``),
    # read from ``shadow_features``. Only a profile named in that field's
    # ``used_by`` may score it.
    shadow: bool
    part: Callable[[float], float | None]
    definition: str


SIGNALS: tuple[Signal, ...] = (
    # Risk: calm stocks did better, i.e. little stock-specific movement and many unchanged closes.
    Signal("low_vol", "risk", 4, "idio_vol_60", False, _line(1.7, -.6),
           "idio_vol_60_prior_sessions_zero_at_1_7_scale_0_6_low_is_good"),
    Signal("zero_return", "risk", 4, "zero_return_ratio_252", True, _line(.08, .04),
           "share_of_unchanged_closes_252_zero_at_0_08_scale_0_04"),
    # Value: cheap against earnings and against book.
    Signal("earnings_yield", "value", 5, "pe_ttm", False, _earnings_yield,
           "inverse_pe_ttm_zero_at_0_07_scale_0_05_loss_minus_1"),
    Signal("pb_value", "value", 3, "pb", False, _price_to_book,
           "pb_zero_at_1_8_scale_1_2_low_is_good_negative_equity_minus_1"),
    # Trend quality: a clear, orderly move in either direction.
    Signal("adx_level", "trend", 4, "adx", False, _line(24.0, 12.0),
           "adx_14_rma_zero_at_24_scale_12"),
    Signal("choppiness", "trend", 2, "choppiness_14", True, _line(48.0, -10.0),
           "choppiness_14_zero_at_48_scale_10_low_is_good"),
    Signal("squeeze", "trend", 2, "squeeze_on", True, _squeeze,
           "bollinger_20_2_inside_keltner_20_1_5_minus_1"),
    Signal("linreg_fit", "trend", 2, "linreg_r2_20", True, _line(.45, .3),
           "linear_fit_r2_20_zero_at_0_45_scale_0_3"),
    # Earnings growth: parent-company net profit, latest quarter year on year.
    Signal("profit_growth", "earnings", 5, "growth_profit_yoy", False, _line(0.0, .25),
           "net_profit_yoy_scale_0_25"),
    # Price position inside the 52-week range.
    Signal("pos_52w", "position", 4, "position_52w", False, _position_52w,
           "position_52w_steps_ends_good_middle_bad"),
    # Orders placed before this session: larger buy orders than sell orders, and demand left unfilled.
    Signal("order_size", "orders", 5, "order_size_ratio_10", False, _log_line(.78, 1.05),
           "placed_buy_over_sell_order_size_10_prior_sessions_log_zero_at_0_78_plus_1_at_1_05"),
    Signal("buy_demand", "orders", 3, "buy_demand_ratio_3", False, _log_line(1.75, 2.2),
           "shares_placed_to_buy_over_traded_3_prior_sessions_log_zero_at_1_75_plus_1_at_2_2"),
    # The session so far: who is buying now.
    Signal("foreign_session", "session", 3, "ff_intra_ratio", False, _line(0.0, .15),
           "foreign_net_over_session_turnover_scale_0_15"),
    Signal("active_buy", "session", 2, "active_buy_share", False, _line(.5, .2),
           "active_buy_share_of_tape_volume_zero_at_0_5_scale_0_2"),
    Signal("book_balance", "session", 1, "book_bid_share_3", False, _line(.5, .25),
           "bid_share_of_3_best_levels_zero_at_0_5_scale_0_25"),
)
GROUPS: tuple[str, ...] = tuple(dict.fromkeys(signal.group for signal in SIGNALS))
SIGNAL_GROUPS: dict[str, str] = {signal.key: signal.group for signal in SIGNALS}
SIGNAL_DEFINITIONS: dict[str, str] = {signal.key: signal.definition for signal in SIGNALS}
# Library-only inputs this scorer reads; config/ssi_features.json must name the
# profile in ``used_by`` for exactly these fields (tested).
SHADOW_INPUTS: tuple[str, ...] = tuple(signal.field for signal in SIGNALS if signal.shadow)
# Inputs of this scorer alone (ADR-059): shown in its own evidence, not in the v4 rows.
OWN_INPUTS: tuple[str, ...] = (
    "order_size_ratio_10", "buy_demand_ratio_3", "placed_orders_as_of", "active_buy_share", "book_bid_share_3",
)


def raw_input(row: dict[str, Any], signal: Signal) -> float | None:
    source = row.get("shadow_features") if signal.shadow else row
    return finite((source or {}).get(signal.field))


def signal_points(row: dict[str, Any]) -> dict[str, float | None]:
    """Points of the indicators, -span..+span; None where the input is missing."""
    points: dict[str, float | None] = {}
    for signal in SIGNALS:
        value = raw_input(row, signal)
        part = None if value is None else signal.part(value)
        # ``+ 0.0`` turns -0.0 into 0.0, which screens would show as "-0".
        points[signal.key] = None if part is None else round(clip(part) * signal.span, 4) + 0.0
    return points


def group_values(points: dict[str, float | None]) -> dict[str, float | None]:
    """Each group on -1..+1 over the indicators that have data; None when too few have."""
    values: dict[str, float | None] = {}
    for group in GROUPS:
        members = [signal for signal in SIGNALS if signal.group == group]
        present = [signal for signal in members if points.get(signal.key) is not None]
        spans = sum(signal.span for signal in present)
        enough = spans > 0 and spans >= GROUP_MIN_DATA.get(group, 0) * sum(signal.span for signal in members)
        values[group] = clip(sum(float(points[signal.key]) for signal in present) / spans) if enough else None  # type: ignore[arg-type]
    return values


def session_light(groups: dict[str, float | None]) -> str | None:
    """Is this moment with or against a buyer: ``favourable``, ``neutral``, ``adverse``; None without data."""
    value = groups.get(LIGHT_GROUP)
    if value is None:
        return None
    return "favourable" if value >= LIGHT_MIN else "adverse" if value <= -LIGHT_MIN else "neutral"


def checked_weights(weights: dict[str, Any]) -> dict[str, float]:
    """The profile's group weights: exactly the scorer's groups, none negative, sum 1."""
    if set(weights) != set(GROUPS):
        raise ValueError(f"SSI_V5_WEIGHT_GROUPS:{sorted(weights)}")
    values = {group: finite(weights[group]) for group in GROUPS}
    if any(value is None or value < 0 for value in values.values()) or abs(sum(values.values()) - 1) > 1e-9:  # type: ignore[arg-type, operator]
        raise ValueError("SSI_V5_WEIGHT_VALUES")
    return values  # type: ignore[return-value]


def score_groups(groups: dict[str, float | None], weights: dict[str, Any]) -> dict[str, Any]:
    """Weighted mean of the groups that have data, times 100."""
    checked = checked_weights(weights)
    included = {group: float(value) for group, value in groups.items() if value is not None and checked[group] > 0}
    available_weight = sum(checked[group] for group in included)
    if available_weight <= 0:
        raise ValueError("NO_AVAILABLE_SSI_SCORING_FACTORS")
    contributions = {group: 100 * checked[group] * value / available_weight for group, value in included.items()}
    raw = sum(contributions.values())
    aligned = sum(1 for value in included.values() if abs(value) >= ALIGNED_MIN and (value > 0) == (raw > 0))
    return {
        "score": round(clip(raw, -100, 100), 2), "available_weight": round(available_weight, 6),
        "n_aligned": aligned, "contributions": contributions,
    }


def score(row: dict[str, Any], weights: dict[str, Any]) -> dict[str, Any]:
    """Signals, groups and score of one feature row."""
    signals = signal_points(row)
    groups = group_values(signals)
    return {"signals": signals, "groups": groups, "light": session_light(groups), **score_groups(groups, weights)}


def evidence(row: dict[str, Any]) -> dict[str, Any]:
    """The raw values behind the score that no v4 row carries, for the row's evidence block."""
    shadow = row.get("shadow_features") or {}
    return {**{field: shadow.get(field) for field in SHADOW_INPUTS}, **{field: row.get(field) for field in OWN_INPUTS}}
