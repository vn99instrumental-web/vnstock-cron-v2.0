"""SSI v5.0 scorer (ADR-058 to ADR-060, ADR-064, shadow): 27 indicators, twelve groups, one score.

Pure functions on SSI feature rows. Standard library only; opens no file and
imports no other scorer. ``scripts/ssi_independent_pipeline.py`` calls it for a
profile whose config says ``"scorer": "v5"``; the v4 profiles never reach it.

How a score is made:

1. Each raw input becomes a part on -1..+1: one straight line through 0 at its
   centre, ``(value - centre) / scale``, clipped, the same on logarithms for a
   ratio, or fixed steps where the two-year data has steps. ``points = part x
   span``; the span is the weight of the indicator inside its group.
2. A group is the sum of its points over the sum of the spans that have data. A
   missing input shrinks the group's evidence; it is never filled with zero.
3. ``base = 100 x score_scale x sum(weight x group) / sum(weight)`` over the groups
   with data. Weights and ``score_scale`` belong to the profile in
   ``config/ssi_independent.json``.
4. ``score = (1 - w) x base + 100 x score_scale x w x rebound``. ``rebound`` is high
   for a stock that fell further than the others. ``w`` follows the market
   (``market_fall`` of the profile): 0 while the VN-Index is less than 5% below its
   60-session high, 20% of the score from 10% below.

``score_scale`` is there for the labels. The more subjects are averaged, the closer the
average comes to 0, while BUY stays at 25 for every profile: 1.2 brings back the number of
BUY rows the nineteen indicators gave (18.5 a session, 18.0 before). It changes no ranking.

Three groups compare a symbol with the others of the same run, so ``market_inputs``
reads all rows once before any of them is scored.

``orders``, ``liquidity`` and ``insider`` read the sessions before this one, so they are the
same in every run of a day. ``session`` reads the session so far (foreign net, active buying,
the order book), moves with each run, and is also the dashboard's in-session light.

ADR-064 made the list of subjects complete. Change of the 5-session IC, 506 closing runs to
25/12/2026, against the nineteen indicators of ADR-060, without ``session``: +0.117 to +0.130
(t 2.8); 10 sessions +0.018 (t 2.9), 20 sessions +0.027 (t 2.8). What each new part does:

* ``liquidity`` +0.006, +0.010 and +0.018 at 5, 10 and 20 sessions: stocks of which few shares
  change hands, and less than usual, did better. The volume surge of v4 had the opposite sign;
* ``insider`` +0.0017, +0.0019 and +0.0033 (t 1.5, 1.5, 2.7) on the 207 sessions with recorded deals;
* the order book read against the stock's own habit. The raw buyers' share turns against the buyer
  one run later (-0.027 at 5 sessions); against the habit it stays at or above 0;
* floor hits, up days, Hurst and the Supertrend side: small, inside the groups that were there.

About 200 readings were tried to choose these, so expect less than the numbers above.

What v4 has and v5 leaves out:

* market-regime gates: +0.0013 / +0.0004 on the IC of v4.17 / v4.18 when taken out (t <= 0.7);
* confluence bonus: -0.0022 / -0.0016, it helps v4 a little; added to v5 it gives nothing;
* operating cash flow (-0.0032 to -0.0035 at a weight of 5%, t -3.2 to -3.6), revenue growth (-0.0024),
  debt over equity (-0.0025), current ratio (-0.0016) and the 5 to 60-session foreign net (-0.0017 to -0.0026):
  each of them makes the ranking worse.

HOLD is the TRADE score: the weight rule gives the same groups almost the same
weights over 5 and over 20 sessions, so a second formula would add nothing.
"""
from __future__ import annotations

import math
from bisect import bisect_left, bisect_right
from statistics import median
from typing import Any, Callable, Iterable, NamedTuple

SCORER = "v5"
CALCULATION_VERSION = "5.0.5"
SIGNAL_CONTRACT_VERSION = "ssi-v5-signal-v1"
SIGNAL_DEFINITION_VERSION = "ssi-v5-signal-defs-6"
# A group counts as aligned with the score from this strength, as in v4.
ALIGNED_MIN = .3
# Share of a group's spans that must have data, where one input alone would mislead: the
# session needs the foreign flow, with active buying or with both readings of the order book.
GROUP_MIN_DATA = {"session": .6}
# Groups the dashboard also shows as a light beside the symbol: row field -> group. A
# light turns on from LIGHT_MIN on either side.
LIGHT_GROUPS = {"session_light": "session", "proprietary_light": "proprietary"}
LIGHT_MIN = .3
# The group whose weight depends on the market (``market_fall``), not on the profile.
CONDITIONAL_GROUP = "rebound"
# FHSC publishes a session's proprietary trades the next morning, sometimes a day later
# (17 daily runs in December 2026: 0, 1 or 2 sessions old). Older than this is no data.
PROPRIETARY_MAX_AGE = 3
BUY_DECISIONS = frozenset({"BUY", "STRONG BUY"})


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


def _side(gap: float) -> float:
    """+1 above the line, -1 on it or below."""
    return 1.0 if gap > 0 else -1.0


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


def _proprietary_steps(row: dict[str, Any]) -> float | None:
    """Net buying of the proprietary desks over 5 sessions, in the steps of the v4 signal
    ``prop_5d`` (VND billion; the tests hold both together). None when the newest session
    with data is too old."""
    net5, net20, previous5, sessions, age = (finite(row.get(name)) for name in (
        "proprietary_net_5d", "proprietary_net_20d", "proprietary_net_prev_5d", "proprietary_usable_rows",
        "proprietary_age_sessions",
    ))
    if net5 is None or net20 is None or age is None or age > PROPRIETARY_MAX_AGE:
        return None
    buying = net5 / 1e9
    rising = previous5 is not None and (sessions or 0) >= 10 and net5 > previous5
    raw = (10 if buying > 5 and net20 > 0 and rising else 5 if buying > 2 else 2 if buying > .5
           else 0 if buying > -.5 else -2 if buying > -2 else -5 if buying > -5 else -10)
    return round(raw / 10 * 3) / 3


class Signal(NamedTuple):
    key: str
    group: str
    span: int
    field: str
    # True: a library-only field of config/ssi_features.json (stage ``shadow``),
    # read from ``shadow_features``. Only a profile named in that field's
    # ``used_by`` may score it.
    shadow: bool
    part: Callable[[Any], float | None]
    definition: str
    # True: ``part`` reads the whole row, its steps need more than ``field``.
    whole_row: bool = False


SIGNALS: tuple[Signal, ...] = (
    # Risk: calm stocks did better, i.e. little stock-specific movement and many unchanged closes.
    Signal("low_vol", "risk", 4, "idio_vol_60", False, _line(1.7, -.6),
           "idio_vol_60_prior_sessions_zero_at_1_7_scale_0_6_low_is_good"),
    Signal("zero_return", "risk", 4, "zero_return_ratio_252", True, _line(.08, .04),
           "share_of_unchanged_closes_252_zero_at_0_08_scale_0_04"),
    Signal("floor_hits", "risk", 1, "floor_hit_ratio_120", True, _line(1 / 120, -2 / 120),
           "share_of_floor_closes_120_zero_at_1_session_scale_2_sessions_low_is_good"),
    Signal("up_days", "risk", 1, "up_ratio_252", True, _line(.45, -.05),
           "share_of_rising_closes_252_zero_at_0_45_scale_0_05_low_is_good"),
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
    Signal("hurst", "trend", 2, "hurst_rs_126", True, _line(.43, .12),
           "hurst_rescaled_range_126_zero_at_0_43_scale_0_12"),
    Signal("supertrend_side", "trend", 2, "supertrend_gap_pct", False, _side,
           "price_above_supertrend_10_3_plus_1_else_minus_1"),
    # Earnings growth: parent-company net profit, latest quarter year on year.
    Signal("profit_growth", "earnings", 5, "growth_profit_yoy", False, _line(0.0, .25),
           "net_profit_yoy_scale_0_25"),
    # Business quality: the rank among companies of the same kind (``market_inputs``).
    Signal("quality_rank", "quality", 4, "quality_peer_rank", False, _line(0.0, 1.0),
           "rank_in_9_peer_groups_bank_nim_finance_roe_others_low_dso_and_cash_cycle_else_roe"),
    # Price position inside the 52-week range.
    Signal("pos_52w", "position", 4, "position_52w", False, _position_52w,
           "position_52w_steps_ends_good_middle_bad"),
    # Orders placed before this session: larger buy orders than sell orders, and demand left unfilled.
    # A session the provider never counted is passed over (ADR-079).
    Signal("order_size", "orders", 5, "order_size_ratio_10", False, _log_line(.78, 1.05),
           "placed_buy_over_sell_order_size_counted_ones_of_10_prior_sessions_log_zero_at_0_78_plus_1_at_1_05"),
    Signal("buy_demand", "orders", 3, "buy_demand_ratio_3", False, _log_line(1.75, 2.2),
           "shares_placed_to_buy_over_traded_counted_ones_of_3_prior_sessions_else_last_3_counted_"
           "of_10_log_zero_at_1_75_plus_1_at_2_2"),
    # Liquidity: few shares change hands, and fewer than this stock's own usual.
    Signal("share_turnover", "liquidity", 3, "share_turnover_vs_median", False, _log_line(1.0, .25),
           "share_turnover_20_prior_sessions_over_run_median_log_zero_at_1_plus_1_at_a_quarter"),
    Signal("volume_dry", "liquidity", 3, "volume_ratio_20_120", False, _log_line(.9, .9 / 1.6),
           "mean_volume_20_over_120_prior_sessions_log_zero_at_0_9_plus_1_at_0_5625"),
    # Proprietary desks: what the brokers bought or sold for themselves.
    Signal("prop_5d", "proprietary", 3, "proprietary_net_5d", False, _proprietary_steps,
           "proprietary_net_5d_steps_of_v4_at_most_3_sessions_old", whole_row=True),
    # Insiders: deals to buy less deals to sell in 90 days; two of one side are enough. A deal
    # counts once, by its result (ADR-073).
    Signal("insider_net", "insider", 2, "insider_90d_net_count", False, _line(0.0, 2.0),
           "insider_buys_minus_sells_90_days_each_deal_once_by_result_scale_2_deals"),
    # The session so far: who is buying now.
    Signal("foreign_session", "session", 3, "ff_intra_ratio", False, _line(0.0, .15),
           "foreign_net_over_session_turnover_scale_0_15"),
    Signal("active_buy", "session", 2, "active_buy_share", False, _line(.5, .2),
           "active_buy_share_of_tape_volume_zero_at_0_5_scale_0_2"),
    # The order book against the habit of the same stock: some always have more shares waiting on one side.
    Signal("book_balance", "session", 1, "book_bid_share_gap", False, _line(0.0, .3),
           "bid_share_of_3_best_levels_less_its_median_of_10_sessions_scale_0_3"),
    Signal("wall_balance", "session", 1, "wall_balance", False, _line(0.0, 1.2),
           "log_of_largest_bid_level_vs_usual_over_largest_ask_level_vs_usual_scale_1_2"),
    # Fallen further than the others, waiting for the bounce. Always measured, weighted only in a fall.
    Signal("fall_60d", "rebound", 3, "return_60d_gap", False, _line(0.0, 15.0),
           "average_minus_own_60_session_return_scale_15_points"),
    Signal("below_high_60d", "rebound", 3, "drawdown_60d_gap", False, _line(0.0, 12.0),
           "average_minus_own_distance_to_60_session_high_scale_12_points"),
)
GROUPS: tuple[str, ...] = tuple(dict.fromkeys(signal.group for signal in SIGNALS))
# The groups a profile gives a weight to.
WEIGHTED_GROUPS: tuple[str, ...] = tuple(group for group in GROUPS if group != CONDITIONAL_GROUP)
SIGNAL_GROUPS: dict[str, str] = {signal.key: signal.group for signal in SIGNALS}
SIGNAL_DEFINITIONS: dict[str, str] = {signal.key: signal.definition for signal in SIGNALS}

# Who a company is ranked against for ``quality``: SSI's industry names, with small industries
# put together so that a group has enough companies. Any other name goes to OTHER_PEERS.
PEER_GROUPS: dict[str, tuple[str, ...]] = {
    "bank": ("Ngân hàng",),
    "finance": ("Môi giới chứng khoán", "Bảo hiểm nhân thọ", "Tài chính cá nhân"),
    "real_estate": ("Bất động sản",),
    "construction": ("Xây dựng", "Vật liệu xây dựng & Nội thất"),
    "materials": ("Thép và sản phẩm thép", "Sản phẩm hóa dầu, Nông dược & Hóa chất khác", "Nhựa, cao su & sợi"),
    "food": ("Thực phẩm", "Nuôi trồng nông & hải sản", "Sản xuất bia"),
    "energy": ("Sản xuất & Phân phối Điện", "Thiết bị điện", "Nước", "Phân phối xăng dầu & khí đốt",
               "Sản xuất và Khai thác dầu khí", "Thiết bị và Dịch vụ Dầu khí"),
    "transport": ("Kho bãi, hậu cần và bảo dưỡng", "Vận tải Thủy", "Dịch vụ hàng không", "Chuyển phát nhanh"),
}
OTHER_PEERS = "other"
PEER_GROUP_OF = {industry: group for group, industries in PEER_GROUPS.items() for industry in industries}
MIN_PEERS = 4
# Ratios behind the rank, best source first: net interest margin for a bank, return on equity for
# other finance, fast collection and a short cash cycle for the rest (low is good, hence -1).
QUALITY_RATIOS: dict[str, tuple[int, bool]] = {  # field: (direction, library-only field)
    "bank_nim": (1, True), "ratio_roe": (1, False), "dso_days": (-1, True), "cash_cycle_days": (-1, True),
}
QUALITY_BASES = {"bank": (("bank_nim",),), "finance": (("ratio_roe",),)}
QUALITY_BASES_OF_OTHERS = (("dso_days", "cash_cycle_days"), ("ratio_roe",))

# Library-only inputs this scorer reads; config/ssi_features.json must name the
# profile in ``used_by`` for exactly these fields (tested).
SHADOW_INPUTS: tuple[str, ...] = (
    *(signal.field for signal in SIGNALS if signal.shadow),
    *(field for field, (_, shadow) in QUALITY_RATIOS.items() if shadow),
)
# Filled by ``market_inputs``: the fall against the average symbol, the quality rank and the
# share turnover against the median symbol.
FALL_INPUTS = (  # own field, average of the run, average minus own
    ("return_60d", "average_return_60d", "return_60d_gap"),
    ("drawdown_60d_pct", "average_drawdown_60d_pct", "drawdown_60d_gap"),
)
QUALITY_INPUTS = ("quality_peer_rank", "quality_basis", "quality_peer_group", "quality_peers")
TURNOVER_INPUTS = ("share_turnover_20", "share_turnover_median", "share_turnover_vs_median")
# Inputs of this scorer alone (ADR-059, ADR-060, ADR-064): shown in its own evidence, not in the v4 rows.
OWN_INPUTS: tuple[str, ...] = (
    "order_size_ratio_10", "buy_demand_ratio_3", "buy_demand_from", "placed_orders_as_of", "placed_orders_blank",
    "active_buy_share",
    "book_bid_share_3", "book_bid_share_usual", "book_bid_share_gap",
    "bid_wall_vs_usual", "ask_wall_vs_usual", "wall_balance", "usual_book_sessions",
    "supertrend_gap_pct", "volume_20d_prior", "volume_120d_prior", "volume_ratio_20_120", "insider_90d_net_count",
    "proprietary_age_sessions", "vnindex_high_60d", "vnindex_drawdown_60d_pct",
    *(name for names in FALL_INPUTS for name in names), *QUALITY_INPUTS, *TURNOVER_INPUTS,
)


def _peer_ranks(values: dict[str, float]) -> dict[str, float]:
    """Rank inside one group from -1 (worst) to +1 (best); equal values share their rank."""
    ordered = sorted(values.values())
    if len(ordered) < MIN_PEERS:
        return {}
    return {symbol: (bisect_left(ordered, value) + bisect_right(ordered, value)) / len(ordered) - 1
            for symbol, value in values.items()}


def _quality_ranks(group: str, rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    ranks: dict[str, dict[str, float]] = {}
    for field, (direction, shadow) in QUALITY_RATIOS.items():
        values = {str(row["symbol"]): finite(((row.get("shadow_features") or {}) if shadow else row).get(field)) for row in rows}
        ranks[field] = _peer_ranks({symbol: direction * value for symbol, value in values.items() if value is not None})
    result = {}
    for symbol in (str(row["symbol"]) for row in rows):
        used = next((present for basis in QUALITY_BASES.get(group, QUALITY_BASES_OF_OTHERS)
                     if (present := [field for field in basis if symbol in ranks[field]])), [])
        rank = sum(ranks[field][symbol] for field in used) / len(used) if used else None
        result[symbol] = {"quality_peer_rank": None if rank is None else round(rank, 6) + 0.0,
                          "quality_basis": "+".join(used) or None, "quality_peer_group": group, "quality_peers": len(rows)}
    return result


def market_inputs(rows: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """What one row cannot tell alone, by symbol: its fall against the average symbol of the run
    (positive: it fell further), its share turnover in times that of the median symbol, and its
    quality rank among its peers."""
    rows = list(rows)
    result: dict[str, dict[str, Any]] = {str(row["symbol"]): {} for row in rows}
    for field, average, gap in FALL_INPUTS:
        values = {str(row["symbol"]): finite(row.get(field)) for row in rows}
        known = [value for value in values.values() if value is not None]
        mean = sum(known) / len(known) if known else None
        for symbol, value in values.items():
            result[symbol][average] = None if mean is None else round(mean, 6)
            result[symbol][gap] = None if mean is None or value is None else round(mean - value, 6)
    own, middle, times = TURNOVER_INPUTS
    turnover = {str(row["symbol"]): finite(row.get(own)) for row in rows}
    known = [value for value in turnover.values() if value is not None]
    usual = median(known) if known else None
    for symbol, value in turnover.items():
        result[symbol][middle] = None if usual is None else round(usual, 6)
        result[symbol][times] = None if not usual or value is None else round(value / usual, 6)
    peers: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        industry = (row.get("fundamental_metrics") or {}).get("industry")
        peers.setdefault(PEER_GROUP_OF.get(industry, OTHER_PEERS), []).append(row)
    for group, members in peers.items():
        for symbol, inputs in _quality_ranks(group, members).items():
            result[symbol].update(inputs)
    return result


def raw_input(row: dict[str, Any], signal: Signal) -> float | None:
    source = row.get("shadow_features") if signal.shadow else row
    return finite((source or {}).get(signal.field))


def signal_points(row: dict[str, Any]) -> dict[str, float | None]:
    """Points of the indicators, -span..+span; None where the input is missing."""
    points: dict[str, float | None] = {}
    for signal in SIGNALS:
        value = row if signal.whole_row else raw_input(row, signal)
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


def _light(value: float | None) -> str | None:
    if value is None:
        return None
    return "favourable" if value >= LIGHT_MIN else "adverse" if value <= -LIGHT_MIN else "neutral"


def lights(groups: dict[str, float | None]) -> dict[str, str | None]:
    """With or against a buyer: ``favourable``, ``neutral``, ``adverse``; None without data."""
    return {name: _light(groups.get(group)) for name, group in LIGHT_GROUPS.items()}


def checked_weights(weights: dict[str, Any]) -> dict[str, float]:
    """The profile's group weights: exactly the weighted groups, none negative, sum 1."""
    if set(weights) != set(WEIGHTED_GROUPS):
        raise ValueError(f"SSI_V5_WEIGHT_GROUPS:{sorted(weights)}")
    values = {group: finite(weights[group]) for group in WEIGHTED_GROUPS}
    if any(value is None or value < 0 for value in values.values()) or abs(sum(values.values()) - 1) > 1e-9:  # type: ignore[arg-type, operator]
        raise ValueError("SSI_V5_WEIGHT_VALUES")
    return values  # type: ignore[return-value]


def checked_scale(scale: Any) -> float:
    """The profile's ``score_scale``: a number above 0."""
    value = finite(scale)
    if value is None or value <= 0:
        raise ValueError("SSI_V5_SCORE_SCALE")
    return value


def _checked_rule(rule: Any, keys: tuple[str, ...], error: str) -> dict[str, float]:
    """Exactly these settings, every one a number that is not negative."""
    if not isinstance(rule, dict) or set(rule) != set(keys):
        raise ValueError(f"{error}_KEYS")
    values = {key: finite(rule[key]) for key in keys}
    if any(value is None or value < 0 for value in values.values()):
        raise ValueError(f"{error}_VALUES")
    return values  # type: ignore[return-value]


def rebound_weight(row: dict[str, Any], market_fall: dict[str, Any]) -> float:
    """Share of the score that ``rebound`` gets today: 0 while the VN-Index is less than
    ``from_pct`` below its 60-session closing high, ``max_weight`` from ``full_pct`` below.

    The index close of the session before is used, so every run of a day has one weight."""
    rule = _checked_rule(market_fall, ("from_pct", "full_pct", "max_weight"), "SSI_V5_MARKET_FALL")
    if rule["full_pct"] <= rule["from_pct"] or rule["max_weight"] >= 1:
        raise ValueError("SSI_V5_MARKET_FALL_VALUES")
    drawdown = finite(row.get("vnindex_drawdown_60d_pct"))
    if drawdown is None:
        return 0.0
    depth = (-drawdown - rule["from_pct"]) / (rule["full_pct"] - rule["from_pct"])
    return round(rule["max_weight"] * clip(depth, 0.0, 1.0), 6)


def score_groups(
    groups: dict[str, float | None], weights: dict[str, Any], rebound: float = 0.0, scale: Any = 1.0,
) -> dict[str, Any]:
    """Weighted mean of the groups that have data, times 100 and ``scale``, with ``rebound`` as the
    share of the conditional group. ``base_score`` is the same score without that group."""
    checked = checked_weights(weights)
    known = {group: float(groups[group]) for group in checked if groups.get(group) is not None and checked[group] > 0}  # type: ignore[arg-type]
    data_weight = sum(checked[group] for group in known)
    if data_weight <= 0:
        raise ValueError("NO_AVAILABLE_SSI_SCORING_FACTORS")
    fallen = groups.get(CONDITIONAL_GROUP)
    share = rebound if fallen is not None else 0.0
    shares = {group: (1 - share) * checked[group] / data_weight for group in known}
    if share:
        known[CONDITIONAL_GROUP], shares[CONDITIONAL_GROUP] = float(fallen), share  # type: ignore[arg-type]
    points = 100 * checked_scale(scale)
    contributions = {group: points * shares[group] * value for group, value in known.items()}
    raw = sum(contributions.values())
    base = sum(value for group, value in contributions.items() if group != CONDITIONAL_GROUP) / (1 - share)
    aligned = sum(1 for value in known.values() if abs(value) >= ALIGNED_MIN and (value > 0) == (raw > 0))
    return {
        "score": round(clip(raw, -100, 100), 2), "base_score": round(clip(base, -100, 100), 2),
        "available_weight": round((1 - rebound) * data_weight + share, 6), "n_aligned": aligned,
        # Groups that count today: the weighted ones, and the conditional one in a market fall.
        "n_groups": sum(value > 0 for value in checked.values()) + (rebound > 0),
        "shares": {group: round(value, 6) for group, value in shares.items()}, "contributions": contributions,
    }


def score(
    row: dict[str, Any], weights: dict[str, Any], market_fall: dict[str, Any], scale: Any = 1.0,
) -> dict[str, Any]:
    """Signals, groups, lights and score of one feature row that carries its ``market_inputs``."""
    signals = signal_points(row)
    groups = group_values(signals)
    return {"signals": signals, "groups": groups, "lights": lights(groups),
            **score_groups(groups, weights, rebound_weight(row, market_fall), scale)}


# ── Buy price, stop and targets (ADR-060) ──
# v4 copies the last price as the buy price and puts the levels 1.5 / 2 / 3 ATR away, whatever
# the score. Measured on the 9,030 BUY rows of this formula over 506 sessions (ADR-064):
#
# * a stop 3 ATR below and targets 5 and 8 ATR above beat the market by 1.41% per trade after
#   costs in at most 20 sessions (t 5.3); the v4 levels by 0.34% (t 2.8). The loss when the stop
#   is hit is about twice as large, so the position should be half as large;
# * buying at once is right except in one case, a stock whose close turned BUY that day (not STRONG
#   BUY, VN-Index less than 8% below its 60-session high): an order half an ATR lower for one session,
#   then a purchase at that session's close. It is a small gain: 0.03% on these rows (t 0.5, 929
#   signals), 0.15% on the rows of ADR-060 (t 3.0), above 0 on the BUY rows of all six formulas tried.
#   Inside a session the same wait loses 0.42% (t -3.0, 245 signals).
TRADE_PLAN_KEYS = ("wait_atr", "market_down_pct", "stop_atr", "tp1_atr", "tp2_atr", "max_sessions")
# Why this buy price; the dashboard has a sentence for each.
FIRST_BUY, ORDER_OPEN, ORDER_REACHED = "first_buy", "order_open", "order_reached"
STILL_BUY, IN_SESSION, STRONG_BUY, MARKET_DOWN, UNKNOWN = "still_buy", "in_session", "strong_buy", "market_down", "unknown"
PLAN_REASONS = (FIRST_BUY, ORDER_OPEN, ORDER_REACHED, STILL_BUY, IN_SESSION, STRONG_BUY, MARKET_DOWN, UNKNOWN)


def price_step(price: float, exchange: Any = "HOSE") -> float:
    """Smallest price move of an order, in thousand VND."""
    if str(exchange or "HOSE").upper() != "HOSE":
        return .1
    return .01 if price < 10 else .05 if price < 50 else .1


def on_step(price: float, exchange: Any = "HOSE", *, down: bool = False) -> float | None:
    """The nearest price an order can have, or the next one below; None at or under zero."""
    step = price_step(price, exchange)
    count = math.floor(price / step + (1e-9 if down else .5 - 1e-9))
    return round(count * step, 2) if count > 0 else None


def _buy_price(
    row: dict[str, Any], decision: str, rule: dict[str, float], previous: dict[str, Any] | None, session_over: bool,
) -> tuple[float | None, str]:
    """The buy price of a BUY row and the reason for it: the last price, except for the one wait above."""
    price, atr = finite(row.get("price")), finite(row.get("atr_14"))
    drawdown = finite(row.get("vnindex_drawdown_60d_pct"))
    placed = previous is not None and (previous.get("trade_plan") or {}).get("reason") == FIRST_BUY
    order = finite((previous.get("indicator_evidence") or {}).get("entry")) if placed else None  # type: ignore[union-attr]
    if price is None:
        return None, UNKNOWN
    if order is not None and not session_over:
        return (order, ORDER_OPEN) if price > order else (price, ORDER_REACHED)
    if drawdown is not None and drawdown <= -rule["market_down_pct"]:
        return price, MARKET_DOWN
    if previous is None or drawdown is None or atr is None:
        return price, UNKNOWN
    if previous.get("decision") in BUY_DECISIONS:
        return price, STILL_BUY
    if not session_over:
        return price, IN_SESSION
    if decision == "STRONG BUY":
        return price, STRONG_BUY
    lower = on_step(price - rule["wait_atr"] * atr, row.get("exchange"), down=True)
    return (price, UNKNOWN) if lower is None else (lower, FIRST_BUY)


def trade_plan(
    row: dict[str, Any], decision: str, rule: dict[str, Any], previous: dict[str, Any] | None, session_over: bool,
) -> tuple[dict[str, float | None], dict[str, Any] | None]:
    """``entry``, ``stop``, ``tp1``, ``tp2`` of one row, and for a BUY how to buy and why.

    ``previous`` is the published row of the market session before, scored with the same
    definitions; None when there is none. An order placed after a close stays the plan of every
    run inside the next session, and ends with it."""
    rule = _checked_rule(rule, TRADE_PLAN_KEYS, "SSI_V5_TRADE_PLAN")
    buying = decision in BUY_DECISIONS
    entry, reason = _buy_price(row, decision, rule, previous, session_over) if buying else (finite(row.get("price")), None)
    levels: dict[str, float | None] = {"entry": entry, "stop": None, "tp1": None, "tp2": None}
    atr = finite(row.get("atr_14"))
    if entry is not None and atr is not None:
        for name, distance in (("stop", -rule["stop_atr"]), ("tp1", rule["tp1_atr"]), ("tp2", rule["tp2_atr"])):
            levels[name] = on_step(entry + distance * atr, row.get("exchange"))
    if not buying:
        return levels, None
    return levels, {"action": "wait" if reason in (FIRST_BUY, ORDER_OPEN) else "now", "reason": reason, **rule}


def evidence(row: dict[str, Any]) -> dict[str, Any]:
    """The raw values behind the score that no v4 row carries, for the row's evidence block."""
    shadow = row.get("shadow_features") or {}
    return {**{field: shadow.get(field) for field in SHADOW_INPUTS}, **{field: row.get(field) for field in OWN_INPUTS}}
