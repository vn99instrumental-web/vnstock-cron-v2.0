"""Forward IC split by cohort (E9.9): definition version, regime method, tape quality.

Definitions changed without a ``SCORING_VERSION`` bump (ADR-017 insider and
tape depth, ADR-019 live regime, ADR-022 for Gen 6). A forward IC pooled over
one scoring version would then mix rows scored under different definitions.
This module reports the IC of each cohort separately so the owner can see
whether the new definitions predict better, and only once enough sessions
have matured.

Methodology is the official one (``eval_forward_ic`` and
``export_ic_to_supabase.compute_ic_rows``):

1. daily-last: one row per (symbol, signal_date), the latest snapshot. This is
   applied before splitting, so a session belongs to the cohort of its final
   prediction and no (symbol, date) is counted twice;
2. Spearman rank IC inside each day (at least 5 symbols, from ``_spearman``),
   then the mean over days;
3. at least 3 days for a reported IC; fewer days report ``ic = None`` with the
   day count, never a number.

Read-only on ledger rows. Scores are never recomputed here.
"""
from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable, Iterable

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_forward_ic import _f, _spearman, daily_last  # noqa: E402  official methodology

METHOD = "spearman_daily_mean_daily_last"
MIN_DAYS = 3
MIN_SYMBOLS_PER_DAY = 5
UNDECLARED = "undeclared"
ALL = "all"

# Dimension → where a ledger row keeps it. SSI rows hold tape quality in
# ``indicator_evidence``; Gen 6 rows in ``breakdown`` or top level.
COHORT_DIMENSIONS = ("signal_definition_version", "regime_method", "depth_tape_quality")
FACTORS = ("score_trade", "insider", "depth_wall")


def _nested(row: dict[str, Any], key: str) -> Any:
    for container in (row, row.get("indicator_evidence"), row.get("breakdown")):
        if isinstance(container, dict) and container.get(key) not in (None, ""):
            return container.get(key)
    return None


def cohort_value(row: dict[str, Any], dimension: str) -> str:
    if dimension == ALL:
        return ALL
    value = _nested(row, dimension)
    return str(value) if value is not None else UNDECLARED


def factor_value(row: dict[str, Any], factor: str) -> float | None:
    if factor == "score_trade":
        return _f(row.get("score_trade"))
    signals = row.get("signals")
    if isinstance(signals, dict) and factor in signals:
        return _f(signals.get(factor))
    return _f(_nested(row, f"s_{factor}"))


def _scores(row: dict[str, Any], factor: str) -> bool:
    """Whether the row's version has this factor at all, with or without a value."""
    signals = row.get("signals")
    return (isinstance(signals, dict) and factor in signals) or _nested(row, f"s_{factor}") is not None


def _ledger_return(row: dict[str, Any], horizon: int) -> Any:
    return row.get(f"ret_{horizon}d")


def mean_daily_ic(
    rows: Iterable[dict[str, Any]], factor: str, horizon: int,
    returns: Callable[[dict[str, Any], int], Any] = _ledger_return,
) -> dict[str, Any]:
    by_day: dict[str, tuple[list[float], list[float]]] = defaultdict(lambda: ([], []))
    matured = 0
    for row in rows:
        score, realised = factor_value(row, factor), _f(returns(row, horizon))
        if score is None or realised is None:
            continue
        xs, ys = by_day[str(row.get("signal_date"))]
        xs.append(score)
        ys.append(realised)
        matured += 1
    day_ics = [ic for day in sorted(by_day) if (ic := _spearman(*by_day[day])) is not None]
    enough = len(day_ics) >= MIN_DAYS
    return {
        "ic": round(sum(day_ics) / len(day_ics), 6) if enough else None,
        "days": len(day_ics),
        "n": matured,
        "status": "ok" if enough else "insufficient_days",
    }


def cohort_ic(
    rows: Iterable[dict[str, Any]], *, horizons: Iterable[int] = (3, 5, 10),
    returns: Callable[[dict[str, Any], int], Any] = _ledger_return,
) -> dict[str, Any]:
    """IC per (dimension, cohort, factor, horizon) on daily-last rows.

    A factor that no row has is left out: a version may not score insider or tape
    depth (ADR-058), and "0 days so far" would promise a number that never comes.
    """
    eligible = daily_last([row for row in rows if row.get("shadow_forward_eligible") is not False])
    horizons = tuple(horizons)
    factors = [factor for factor in FACTORS if factor == "score_trade" or not eligible
               or any(_scores(row, factor) for row in eligible)]
    result: list[dict[str, Any]] = []
    for dimension in (ALL, *COHORT_DIMENSIONS):
        groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in eligible:
            groups[cohort_value(row, dimension)].append(row)
        for cohort in sorted(groups):
            members = groups[cohort]
            dates = sorted({str(row.get("signal_date")) for row in members})
            for factor in factors:
                for horizon in horizons:
                    result.append({
                        "dimension": dimension, "cohort": cohort, "factor": factor, "horizon": horizon,
                        "first_signal_date": dates[0], "last_signal_date": dates[-1],
                        "signal_dates": len(dates),
                        **mean_daily_ic(members, factor, horizon, returns),
                    })
    return {
        "method": METHOD,
        "min_days": MIN_DAYS,
        "min_symbols_per_day": MIN_SYMBOLS_PER_DAY,
        "dimensions": [ALL, *COHORT_DIMENSIONS],
        "factors": factors,
        "horizons": list(horizons),
        "rows": result,
    }
