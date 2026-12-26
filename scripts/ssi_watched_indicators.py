"""Indicators under watch: calculated and measured on every run, scored by no profile (ADR-066).

Four well-known ideas that v5.0 leaves out. Over the two years to 25/12/2026 none of them made its
ranking clearly better, so they are followed forward first:

* ``momentum_short``: short-term strength. Price over the VN-Index against its own 63-session mean,
  price over its 50-session mean, place inside the 55-session channel and MACD over price; each is
  ranked over the run, the four ranks are averaged and ranked again. It turned against the buyer
  while the VN-Index was far below its high, so its planned weight leaves as ``rebound`` comes in;
* ``sales_yield_peer_rank``: revenue of four quarters over market value (P/S upside down), ranked
  inside the peer group, because a retailer sells far more per dong of value than a bank;
* ``earnings_yield_5y``: mean yearly profit of five financial years over market value (P/E on
  five-year earnings, upside down). One exceptional year moves it by a fifth only;
* ``max_return_21``: the best session of the last 21 (MAX). Low is good: a stock that just jumped
  tended to lag. The library calculates it (``config/ssi_features.json``).

``add_values`` writes the values to ``shadow_features`` of every row of a run. ``report`` compares
them with the later returns: each one alone, and the v5 score as it would be with the indicator in
it, at the place and the weight written in ``WATCHED`` before the first session was counted.
Neither can stop a run: after an error the values or the report stay empty and the run log says why.

Standard library only; opens no file.
"""
from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
from typing import Any, Callable, Iterable, NamedTuple

from scripts import ssi_v5_scoring as v5
from scripts.forward_ic_snapshot import MIN_DAYS, MIN_SYMBOLS_PER_DAY, _spearman, daily_last, row_returns
from scripts.ssi_v5_scoring import _peer_ranks, clip, finite

ADR = "ADR-066"
# What an indicator has to show before it is put to the owner for the score: ``min_days`` sessions
# whose return over ``count_horizon`` sessions is known, then at each of ``horizons`` its own IC above
# ``min_ic`` and the IC of the v5 score not lower with it. Thirty sessions only rule out a clear
# failure: over the two years before, a random indicator passed in a quarter to a third of the windows.
REVIEW = {"min_days": 30, "count_horizon": 5, "horizons": (5, 10), "min_ic": 0.0, "min_score_ic_change": 0.0}
RS_SESSIONS, MEAN_SESSIONS, CHANNEL_SESSIONS = 63, 50, 55

MOMENTUM_PARTS = ("momentum_rs_63", "momentum_ma50_gap", "momentum_channel_55", "momentum_macd")
# What this module writes; ``max_return_21`` is already on the row, from the library.
FIELDS = (*MOMENTUM_PARTS, "momentum_short", "sales_yield", "sales_yield_peer_rank", "earnings_yield_5y")


class Watched(NamedTuple):
    field: str
    label: str
    direction: int        # 1: high is good; -1: low is good
    ranked: bool          # the value is a rank on -1..+1 already
    group: str | None     # the v5 group it would join with ``span``; None: a group of its own
    span: int = 0
    weight: float = 0.0   # share of the score of its own group while the market is calm


WATCHED: tuple[Watched, ...] = (
    Watched("momentum_short", "Đà giá ngắn", 1, True, None, weight=.05),
    Watched("sales_yield_peer_rank", "P/S thấp so trong ngành", 1, True, "value", 2),
    Watched("earnings_yield_5y", "P/E theo lãi bình quân 5 năm thấp", 1, False, "value", 2),
    Watched("max_return_21", "Phiên tăng mạnh nhất 21 phiên thấp (MAX)", -1, False, "risk", 2),
)


# ── The values of one run ──


def _relative_strength(bars: list[dict[str, Any]], days: list[str], levels: list[float]) -> float | None:
    """Price over the VN-Index against its mean of 63 sessions, less 1 (``ta.rs_line``, Mansfield).

    Inside a session the index bar of the day is not there yet and the last known level stands in;
    it is the same for every stock, so the ranking does not move."""
    ratios = []
    for bar in bars[-RS_SESSIONS:]:
        at = bisect_right(days, str(bar["date"])[:10]) - 1
        if at < 0 or not bar["close"] > 0:
            return None
        ratios.append(bar["close"] / levels[at])
    return ratios[-1] / (sum(ratios) / RS_SESSIONS) - 1 if len(ratios) == RS_SESSIONS else None


def momentum_parts(
    bars: list[dict[str, Any]], days: list[str], levels: list[float], macd: Any,
) -> dict[str, float | None]:
    """The four readings of ``momentum_short``, high is strong; all None under 63 sessions.

    ``days`` and ``levels``: the closes of the VN-Index, oldest first."""
    strength = _relative_strength(bars, days, levels)
    if strength is None:
        return dict.fromkeys(MOMENTUM_PARTS)
    price, macd = bars[-1]["close"], finite(macd)
    mean = sum(bar["close"] for bar in bars[-MEAN_SESSIONS:]) / MEAN_SESSIONS
    low = min(bar["low"] for bar in bars[-CHANNEL_SESSIONS:])
    high = max(bar["high"] for bar in bars[-CHANNEL_SESSIONS:])
    return {
        "momentum_rs_63": strength, "momentum_ma50_gap": price / mean - 1,
        "momentum_channel_55": (price - low) / (high - low) if high > low else None,
        "momentum_macd": None if macd is None else macd / price,
    }


def _yield(amount: Any, market_cap_bil: Any) -> float | None:
    amount, market_cap = finite(amount), finite(market_cap_bil)
    return None if amount is None or market_cap is None or market_cap <= 0 else amount / (market_cap * 1e9)


def _ranks(values: dict[str, dict[str, float | None]], field: str) -> dict[str, float]:
    return _peer_ranks({symbol: number for symbol, own in values.items() if (number := own.get(field)) is not None})


def run_values(
    rows: list[dict[str, Any]], bars: dict[str, list[dict[str, Any]]], index_bars: list[dict[str, Any]],
    yearly_profit: Callable[[str], float | None],
) -> dict[str, dict[str, float | None]]:
    """``FIELDS`` of every symbol of a run. ``bars``: normalized daily bars up to the signal date;
    ``yearly_profit``: mean yearly profit of a symbol over five financial years, in dong."""
    index = sorted((str(row["date"])[:10], close) for row in index_bars if (close := finite(row.get("close"))))
    days, levels = [day for day, _ in index], [close for _, close in index]
    values: dict[str, dict[str, float | None]] = {}
    peers: dict[str, list[str]] = defaultdict(list)
    for row in rows:
        symbol, market_cap = str(row["symbol"]), row.get("market_cap_bil")
        values[symbol] = {
            **momentum_parts(bars.get(symbol) or [], days, levels, row.get("macd")),
            "sales_yield": _yield(row.get("revenue_ttm"), market_cap),
            "earnings_yield_5y": _yield(yearly_profit(symbol), market_cap),
        }
        industry = (row.get("fundamental_metrics") or {}).get("industry")
        peers[v5.PEER_GROUP_OF.get(industry, v5.OTHER_PEERS)].append(symbol)
    parts = [_ranks(values, field) for field in MOMENTUM_PARTS]
    # Rounded first: added in another order, the same four ranks can end in another last digit (Python
    # 3.11, which production runs), and two symbols that are level would get different ranks.
    momentum = _peer_ranks({symbol: round(sum(part[symbol] for part in parts) / len(parts), 9)
                            for symbol in values if all(symbol in part for part in parts)})
    sales: dict[str, float] = {}
    for members in peers.values():
        sales.update(_ranks({symbol: values[symbol] for symbol in members}, "sales_yield"))
    for symbol, own in values.items():
        own["momentum_short"], own["sales_yield_peer_rank"] = momentum.get(symbol), sales.get(symbol)
    return {symbol: {field: None if own[field] is None else round(own[field], 6) + 0.0 for field in FIELDS}
            for symbol, own in values.items()}


def failure_annotation(step: str, error: Exception) -> str:
    """One GitHub line: the run published its scores, and what is missing from the watch."""
    detail = " ".join(f"{type(error).__name__}: {error}".split())[:300]
    return f"::warning title=Chỉ báo theo dõi thiếu số ở lượt này::{step} lỗi, điểm và nhãn không bị ảnh hưởng: {detail}"


def add_values(
    rows: list[dict[str, Any]], bars: dict[str, list[dict[str, Any]]], index_bars: list[dict[str, Any]],
    yearly_profit: Callable[[str], float | None],
) -> None:
    """Write ``FIELDS`` to ``shadow_features`` of every row; all None after an error."""
    values: dict[str, dict[str, float | None]] = {}
    try:
        values = run_values(rows, bars, index_bars, yearly_profit)
    except Exception as error:  # noqa: BLE001 - a watched indicator never stops a run that publishes scores
        print(failure_annotation("Phần tính giá trị", error))
    for row in rows:
        own = values.get(str(row["symbol"])) or dict.fromkeys(FIELDS)
        row["shadow_features"] = {**(row.get("shadow_features") or {}), **own}


# ── Forward measures ──


class Session(NamedTuple):
    day: str
    rows: list[dict[str, Any]]
    rebound: float                 # share of the v5 score that ``rebound`` has; 0 in a calm market
    scores: dict[str, float]       # the v5 score by symbol, from the groups on the row


def _sessions(rows: Iterable[dict[str, Any]], version: str, profile: dict[str, Any]) -> list[Session]:
    by_day: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in daily_last([row for row in rows if row.get("scoring_version") == version]):
        by_day[str(row["signal_date"])].append(row)
    result = []
    for day, members in sorted(by_day.items()):
        rebound = v5.rebound_weight(members[0]["indicator_evidence"], profile["market_fall"])
        # A row scored under other definitions had other groups: it says nothing about today's score.
        result.append(Session(day, members, rebound, {
            str(row["symbol"]): _score(row["factors"], rebound, profile)
            for row in members if row.get("shadow_forward_eligible") is not False
        }))
    return result


def _score(groups: dict[str, float | None], rebound: float, profile: dict[str, Any]) -> float:
    return v5.score_groups(groups, profile["weights"], rebound, profile["score_scale"])["score"]


def _ranks_of(item: Watched, rows: list[dict[str, Any]]) -> dict[str, float]:
    """The indicator on -1..+1 for the symbols that have it that day, high is good."""
    values = {str(row["symbol"]): item.direction * number for row in rows
              if (number := finite((row.get("shadow_features") or {}).get(item.field))) is not None}
    return values if item.ranked else _peer_ranks(values)


def _own_share(item: Watched, rebound: float, profile: dict[str, Any]) -> float:
    """Weight of an own group: whole in a calm market, 0 once ``rebound`` has its full weight."""
    return item.weight * (1 - rebound / profile["market_fall"]["max_weight"]) if rebound else item.weight


def score_with(
    item: Watched, rank: float, row: dict[str, Any], score: float, rebound: float, profile: dict[str, Any],
) -> float:
    """The v5 ``score`` of a ledger row with the indicator in its planned place."""
    if item.group is None:
        share = _own_share(item, rebound, profile)
        return round(clip((1 - share) * score + 100 * profile["score_scale"] * share * rank, -100, 100), 2)
    # Points as in the study: a rank is full at two thirds of the way, close to the reach of a coded line.
    members = [(signal.span, points) for signal in v5.SIGNALS
               if signal.group == item.group and (points := row["signals"].get(signal.key)) is not None]
    joined = ((sum(points for _, points in members) + clip(1.5 * rank) * item.span)
              / (sum(span for span, _ in members) + item.span))
    return _score({**row["factors"], item.group: joined}, rebound, profile)


def _mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 6) if len(values) >= MIN_DAYS else None


def _measure(
    days: list[tuple[Session, dict[str, float], dict[str, float]]], horizon: int,
) -> dict[str, Any]:
    """``days``: a session, the indicator by symbol and the score with it (empty: no weight that day)."""
    alone: dict[str, list[float]] = {"calm": [], "fallen": []}
    pairs: list[tuple[float, float]] = []
    for session, ranks, joined in days:
        returns = {str(row["symbol"]): number for row in session.rows if (number := finite(row_returns(row, horizon))) is not None}

        def ic(values: dict[str, float]) -> float | None:
            known = [symbol for symbol in values if symbol in returns]
            return _spearman([values[symbol] for symbol in known], [returns[symbol] for symbol in known])

        own = ic(ranks)
        if own is None:
            continue
        alone["fallen" if session.rebound else "calm"].append(own)
        without, with_it = (ic(session.scores), ic(joined)) if joined else (None, None)
        if without is not None and with_it is not None:
            pairs.append((without, with_it))
    every = alone["calm"] + alone["fallen"]
    without, with_it = (_mean([pair[side] for pair in pairs]) for side in (0, 1))
    return {
        "horizon": horizon, "ic": _mean(every), "days": len(every),
        "calm_ic": _mean(alone["calm"]), "calm_days": len(alone["calm"]),
        "fallen_ic": _mean(alone["fallen"]), "fallen_days": len(alone["fallen"]),
        "score_ic": without, "score_ic_with": with_it,
        "score_ic_change": None if without is None or with_it is None else round(with_it - without, 6),
        "score_days": len(pairs),
    }


def measure(
    rows: Iterable[dict[str, Any]], version: str, profile: dict[str, Any], horizons: Iterable[int] = (3, 5, 10),
) -> dict[str, Any]:
    """The forward record of every watched indicator, on the ledger rows of the v5 profile ``version``.

    ``ic``: daily-mean Spearman IC of the indicator alone; above 0 it points the right way.
    ``calm`` / ``fallen`` split it at the fall of the VN-Index from which v5 weighs ``rebound``.
    ``score_ic`` / ``score_ic_with``: the IC of the v5 score without and with the indicator, over the
    ``score_days`` in which it would have had weight. ``counted_days``: progress towards ``REVIEW``,
    the sessions in which both comparisons are known, so a change of the v5 formula restarts it. An
    indicator that only counts in a calm market is judged on calm sessions."""
    sessions, horizons, indicators = _sessions(rows, version, profile), tuple(horizons), []
    for item in WATCHED:
        days = []
        for session in sessions:
            ranks = _ranks_of(item, session.rows)
            if len(ranks) < MIN_SYMBOLS_PER_DAY:
                continue
            weighted = item.group is not None or _own_share(item, session.rebound, profile) > 0
            by_symbol = {str(row["symbol"]): row for row in session.rows}
            # A symbol without the indicator keeps its score, as a missing input does in v5.
            days.append((session, ranks, {
                symbol: score if symbol not in ranks else score_with(
                    item, ranks[symbol], by_symbol[symbol], score, session.rebound, profile)
                for symbol, score in session.scores.items() if weighted
            }))
        measured = {horizon: _measure(days, horizon) for horizon in horizons}
        counted = measured[REVIEW["count_horizon"]]
        indicators.append({
            "field": item.field, "label": item.label,
            "planned": {"group": item.group, "span": item.span} if item.group else {"weight": item.weight, "market": "calm"},
            "first_signal_date": days[0][0].day if days else None, "sessions": len(days),
            "counted_days": min(counted["days" if item.group else "calm_days"], counted["score_days"]),
            "horizons": list(measured.values()),
        })
    return {"adr": ADR, "production_effect": False, "review": dict(REVIEW), "indicators": indicators}


def report(rows: Iterable[dict[str, Any]], version: str, profile: dict[str, Any]) -> dict[str, Any] | None:
    """``measure``, or None and a line in the run log after an error."""
    try:
        return measure(rows, version, profile)
    except Exception as error:  # noqa: BLE001 - as in ``add_values``
        print(failure_annotation("Phần đo với lợi nhuận về sau", error))
        return None
