"""Forward IC snapshot for one engine's own ledger (ADR-028).

Engine-agnostic: the SSI pipeline and the Gen 6 serving step each pass their
own prediction rows (and, for Gen 6, its own outcome rows). This module never
opens files, so neither engine reads the other's ledger.

Methodology is the official evaluator's (``eval_forward_ic``), unchanged:

* ``daily_last``: one row per (symbol, signal_date), the latest snapshot.
* ``metrics``: Spearman rank IC inside each signal day (at least 5 symbols),
  averaged over days; published only with at least 3 matured days. Same rule as
  ``export_ic_to_supabase.compute_ic_rows``; ``n`` counts matured observations.
* ``indicators``: the same daily-mean IC for each signal of the version: the 17
  v4 signals, or the ones its rows declare in ``signal_groups`` (ADR-058).
* ``industry``: the same daily mean inside each industry
  (``export_ic_industry_to_supabase.compute_rows``).
* ``marginal``: cross-sectionally demeaned, z-scored OLS of returns on those
  signals (``analyze_marginal_ic.analyze_version``) ported to the standard
  library so the SSI runtime needs no numpy. A reference estimate, not the
  official IC. Ties in its pooled univariate IC use average ranks, as in the
  official ``_spearman``.

Read-only: scores and returns are never recomputed here.
"""
from __future__ import annotations

import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable, Iterable

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_forward_ic import _f, _spearman, daily_last  # noqa: E402  official methodology

SCHEMA_VERSION = 1
METHOD = "spearman_daily_mean_daily_last"
HORIZONS = (1, 3, 5, 10)
MIN_DAYS = 3
MIN_SYMBOLS_PER_DAY = 5
FACTORS = ("score_trade", "mean_reversion", "breakout", "flow", "fundamental", "growth", "context")
# 17 signals and their factor group (analyze_marginal_ic.IND_FACTOR).
INDICATOR_FACTOR = (
    ("s_willr_mr", "mean_reversion"), ("s_bb_mr", "mean_reversion"),
    ("s_overext_ema", "mean_reversion"), ("s_rs_reversal", "mean_reversion"),
    ("s_deep_dd", "mean_reversion"),
    ("s_dist_52w", "breakout"), ("s_vol_ratio_h", "breakout"), ("s_trend_st", "breakout"),
    ("s_ff_net", "flow"), ("s_of_phasefix", "flow"), ("s_prop_5d", "flow"),
    ("s_insider", "flow"), ("s_depth_wall", "flow"),
    ("s_fund_core", "fundamental"), ("s_cf_core", "fundamental"),
    ("s_growth_core", "growth"),
    ("s_mkt_context", "context"),
)
INDICATORS = tuple(name for name, _ in INDICATOR_FACTOR)
# Marginal regression thresholds (analyze_marginal_ic).
MARGINAL_MIN_OBS = 150
MARGINAL_MIN_COVERAGE = 0.40

Returns = Callable[[dict[str, Any], int], Any]


def signals_of(rows: Iterable[dict[str, Any]]) -> tuple[tuple[str, str], ...]:
    """(signal, factor group) pairs these rows were scored with.

    A scorer with its own groups writes them on every row as ``signal_groups``
    (ADR-058); the newest such row speaks for its version. Rows without the field
    are the 17 v4 signals, for SSI and Gen 6 alike.
    """
    declared = [row for row in rows if isinstance(row.get("signal_groups"), dict) and row["signal_groups"]]
    if not declared:
        return INDICATOR_FACTOR
    newest = max(declared, key=lambda row: (str(row.get("signal_date")), str(row.get("snap_time"))))
    return tuple((f"s_{name}", str(group)) for name, group in newest["signal_groups"].items())


def factors_of(pairs: tuple[tuple[str, str], ...]) -> tuple[str, ...]:
    """``score_trade`` and the factor groups of ``signals_of``, in the scorer's order."""
    return FACTORS if pairs == INDICATOR_FACTOR else ("score_trade", *dict.fromkeys(group for _, group in pairs))


def factor_value(row: dict[str, Any], factor: str) -> float | None:
    """Score or factor norm: SSI keeps norms in ``factors``, Gen 6 in ``trade_<f>_norm``."""
    if factor == "score_trade":
        return _f(row.get("score_trade"))
    factors = row.get("factors")
    if isinstance(factors, dict) and factor in factors:
        return _f(factors.get(factor))
    return _f(row.get(f"trade_{factor}_norm"))


def indicator_value(row: dict[str, Any], indicator: str) -> float | None:
    """Signal points: SSI keeps them in ``signals`` without the ``s_`` prefix."""
    signals = row.get("signals")
    name = indicator[2:]
    if isinstance(signals, dict) and name in signals:
        return _f(signals.get(name))
    return _f(row.get(indicator))


def row_returns(row: dict[str, Any], horizon: int) -> Any:
    return row.get(f"ret_{horizon}d")


def outcome_returns(outcomes: Iterable[dict[str, Any]]) -> Returns:
    """Returns from an outcome ledger keyed by pred_id; a later row wins."""
    by_pid: dict[str, dict[str, Any]] = {}
    for outcome in outcomes:
        if outcome.get("pred_id"):
            by_pid[str(outcome["pred_id"])] = outcome

    def lookup(row: dict[str, Any], horizon: int) -> Any:
        return (by_pid.get(str(row.get("pred_id"))) or {}).get(f"ret_{horizon}d")

    return lookup


def _daily_mean(by_day: dict[str, tuple[list[float], list[float]]]) -> tuple[float | None, int]:
    day_ics = [ic for day in sorted(by_day) if (ic := _spearman(*by_day[day])) is not None]
    if len(day_ics) < MIN_DAYS:
        return None, len(day_ics)
    return round(sum(day_ics) / len(day_ics), 6), len(day_ics)


def _paired(rows: list[dict[str, Any]], value: Callable[[dict[str, Any]], float | None],
            returns: Returns, horizon: int) -> tuple[dict[str, tuple[list[float], list[float]]], int]:
    by_day: dict[str, tuple[list[float], list[float]]] = defaultdict(lambda: ([], []))
    matured = 0
    for row in rows:
        score, realised = value(row), _f(returns(row, horizon))
        if score is None or realised is None:
            continue
        xs, ys = by_day[str(row.get("signal_date"))]
        xs.append(score)
        ys.append(realised)
        matured += 1
    return by_day, matured


def official_metrics(rows: list[dict[str, Any]], version: str, returns: Returns,
                     computed_at: str, horizons: Iterable[int] = HORIZONS) -> list[dict[str, Any]]:
    """Daily-mean IC per (factor, horizon); rows already daily-last for one version."""
    result = []
    for factor in factors_of(signals_of(rows)):
        for horizon in horizons:
            by_day, matured = _paired(rows, lambda row: factor_value(row, factor), returns, horizon)
            ic, days = _daily_mean(by_day)
            if ic is None:
                continue
            result.append({"config_version": version, "factor": factor, "horizon": horizon,
                           "ic": ic, "n": matured, "days": days, "computed_at": computed_at})
    return result


def indicator_metrics(rows: list[dict[str, Any]], version: str, returns: Returns,
                      horizons: Iterable[int] = HORIZONS) -> list[dict[str, Any]]:
    result = []
    for indicator, factor in signals_of(rows):
        for horizon in horizons:
            by_day, matured = _paired(rows, lambda row: indicator_value(row, indicator), returns, horizon)
            ic, days = _daily_mean(by_day)
            if ic is None:
                continue
            result.append({"version": version, "indicator": indicator, "factor": factor,
                           "horizon": horizon, "ic": ic, "n": matured, "days": days})
    return result


def industry_metrics(rows: list[dict[str, Any]], version: str, returns: Returns,
                     industry_of: Callable[[dict[str, Any]], Any],
                     horizons: Iterable[int] = HORIZONS) -> list[dict[str, Any]]:
    """Daily-mean IC inside each industry (export_ic_industry_to_supabase rule)."""
    result = []
    for factor in factors_of(signals_of(rows)):
        for horizon in horizons:
            groups: dict[str, dict[str, tuple[list[float], list[float]]]] = defaultdict(lambda: defaultdict(lambda: ([], [])))
            for row in rows:
                industry = industry_of(row)
                score, realised = factor_value(row, factor), _f(returns(row, horizon))
                if not industry or score is None or realised is None:
                    continue
                xs, ys = groups[str(industry)][str(row.get("signal_date"))]
                xs.append(score)
                ys.append(realised)
            for industry in sorted(groups):
                by_day = groups[industry]
                day_ics = [ic for pair in by_day.values() if len(pair[0]) >= MIN_SYMBOLS_PER_DAY
                           and (ic := _spearman(*pair)) is not None]
                if len(day_ics) < MIN_DAYS:
                    continue
                result.append({"version": version, "factor": factor, "industry": industry, "horizon": horizon,
                               "ic": round(sum(day_ics) / len(day_ics), 6),
                               "n": sum(len(pair[0]) for pair in by_day.values()), "n_days": len(day_ics)})
    return result


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def _std(values: list[float]) -> float:
    """Population standard deviation (numpy ``std`` default)."""
    mean = _mean(values)
    return math.sqrt(sum((value - mean) ** 2 for value in values) / len(values))


def _invert(matrix: list[list[float]]) -> list[list[float]] | None:
    """Gauss-Jordan inverse with partial pivoting; None when singular."""
    size = len(matrix)
    work = [row[:] + [1.0 if i == j else 0.0 for j in range(size)] for i, row in enumerate(matrix)]
    for col in range(size):
        pivot = max(range(col, size), key=lambda r: abs(work[r][col]))
        if abs(work[pivot][col]) < 1e-12:
            return None
        work[col], work[pivot] = work[pivot], work[col]
        scale = work[col][col]
        work[col] = [value / scale for value in work[col]]
        for r in range(size):
            if r != col and work[r][col] != 0.0:
                factor = work[r][col]
                work[r] = [a - factor * b for a, b in zip(work[r], work[col])]
    return [row[size:] for row in work]


def marginal_ic(rows: list[dict[str, Any]], version: str, returns: Returns,
                horizon: int) -> list[dict[str, Any]]:
    """analyze_marginal_ic.analyze_version on one version's daily-last rows."""
    factor_of = dict(signals_of(rows))
    names = tuple(factor_of)
    by_day: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        realised = _f(returns(row, horizon))
        if realised is None:
            continue
        item = {"ret": realised, **{name: indicator_value(row, name) for name in names}}
        by_day[str(row.get("signal_date"))].append(item)
    x_rows: list[list[float]] = []
    y_rows: list[float] = []
    cover = {name: 0 for name in names}
    for day in sorted(by_day):
        items = by_day[day]
        if len(items) < MIN_SYMBOLS_PER_DAY:
            continue
        ret_mean = _mean([item["ret"] for item in items])
        day_mean = {}
        for name in names:
            present = [item[name] for item in items if item[name] is not None]
            day_mean[name] = _mean(present) if present else 0.0
        for item in items:
            x_row = []
            for name in names:
                if item[name] is None:
                    x_row.append(0.0)
                else:
                    x_row.append(item[name] - day_mean[name])
                    cover[name] += 1
            x_rows.append(x_row)
            y_rows.append(item["ret"] - ret_mean)
    n = len(y_rows)
    if n < MARGINAL_MIN_OBS:
        return []
    columns = [[x_row[i] for x_row in x_rows] for i in range(len(names))]
    column_std = [_std(column) for column in columns]
    keep = [i for i, name in enumerate(names)
            if cover[name] >= MARGINAL_MIN_COVERAGE * n and column_std[i] > 1e-9]
    if len(keep) < 2:
        return []
    y_std = _std(y_rows)
    if y_std < 1e-12:
        return []
    z_columns = [[value / column_std[i] for value in columns[i]] for i in keep]
    y_z = [value / y_std for value in y_rows]
    k = len(keep)
    xtx = [[sum(a * b for a, b in zip(z_columns[i], z_columns[j])) for j in range(k)] for i in range(k)]
    xty = [sum(a * b for a, b in zip(z_columns[i], y_z)) for i in range(k)]
    inverse = _invert(xtx)
    if inverse is None:
        return []
    beta = [sum(inverse[i][j] * xty[j] for j in range(k)) for i in range(k)]
    fitted = [sum(beta[i] * z_columns[i][row] for i in range(k)) for row in range(n)]
    residual = [y - f for y, f in zip(y_z, fitted)]
    sse = sum(value * value for value in residual)
    sigma2 = sse / max(1, n - k)
    sst = sum(value * value for value in y_z)
    r2 = 1.0 - sse / sst if sst > 0 else 0.0
    result = []
    for j, index in enumerate(keep):
        name = names[index]
        se = math.sqrt(max(inverse[j][j] * sigma2, 0.0))
        xs, ys = [], []
        for day in sorted(by_day):
            items = by_day[day]
            if len(items) < MIN_SYMBOLS_PER_DAY:
                continue
            for item in items:
                if item[name] is not None:
                    xs.append(item[name])
                    ys.append(item["ret"])
        univariate = _spearman(xs, ys) if len(xs) >= MIN_SYMBOLS_PER_DAY else None
        result.append({"version": version, "indicator": name, "factor": factor_of[name], "horizon": horizon,
                       "coef": round(beta[j], 4), "tstat": round(beta[j] / se, 2) if se > 0 else 0.0,
                       "univar_ic": None if univariate is None else round(univariate, 3), "n": n})
    result.append({"version": version, "indicator": "_model_r2", "factor": None, "horizon": horizon,
                   "coef": round(r2, 4), "tstat": None, "univar_ic": None, "n": n})
    return result


def shadow_comparison(
    predictions: Iterable[dict[str, Any]],
    *,
    versions: Iterable[str],
    baseline: str,
    candidate: str,
    inputs: dict[str, Callable[[dict[str, Any]], float | None]] | None = None,
    returns: Returns = row_returns,
    horizons: Iterable[int] = HORIZONS,
) -> list[dict[str, Any]]:
    """Production score vs a shadow score on exactly the same rows (ADR-030).

    Only rows that carry both ``baseline`` and ``candidate`` count, and they are
    kept before ``daily_last`` so a session whose latest run carries the shadow
    is measured on that run. Both ICs then share one sample. Per version and
    horizon: the daily-mean Spearman IC of each score (official rule: at least
    5 symbols a day, at least 3 days), their difference, how many days the
    candidate ranked better, and the daily-mean IC of each raw input in
    ``inputs`` on the same rows. Read-only: nothing is recomputed.
    """
    inputs = inputs or {}
    versions = list(versions)
    by_version: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in predictions:
        version = str(row.get("scoring_version") or "")
        if version in versions and _f(row.get(baseline)) is not None and _f(row.get(candidate)) is not None:
            by_version[version].append(row)
    result = []
    for version in versions:
        rows = daily_last(by_version.get(version, []))
        dates = sorted({str(row.get("signal_date")) for row in rows})
        for horizon in horizons:
            base_days: dict[str, tuple[list[float], list[float]]] = defaultdict(lambda: ([], []))
            cand_days: dict[str, tuple[list[float], list[float]]] = defaultdict(lambda: ([], []))
            input_days: dict[str, dict[str, tuple[list[float], list[float]]]] = {
                name: defaultdict(lambda: ([], [])) for name in inputs
            }
            matured = 0
            for row in rows:
                realised = _f(returns(row, horizon))
                if realised is None:
                    continue
                day = str(row.get("signal_date"))
                matured += 1
                for days, value in ((base_days, row.get(baseline)), (cand_days, row.get(candidate))):
                    days[day][0].append(float(value))
                    days[day][1].append(realised)
                for name, getter in inputs.items():
                    value = getter(row)
                    if value is not None:
                        input_days[name][day][0].append(value)
                        input_days[name][day][1].append(realised)
            paired = []
            for day in sorted(base_days):
                base_ic, cand_ic = _spearman(*base_days[day]), _spearman(*cand_days[day])
                if base_ic is not None and cand_ic is not None:
                    paired.append((base_ic, cand_ic))
            enough = len(paired) >= MIN_DAYS
            base_mean = round(sum(pair[0] for pair in paired) / len(paired), 6) if enough else None
            cand_mean = round(sum(pair[1] for pair in paired) / len(paired), 6) if enough else None
            result.append({
                "version": version, "horizon": horizon,
                "baseline_ic": base_mean, "candidate_ic": cand_mean,
                "delta": round(cand_mean - base_mean, 6) if enough else None,
                "days": len(paired), "days_better": sum(pair[1] > pair[0] for pair in paired),
                "n": matured, "first_signal_date": dates[0] if dates else None,
                "inputs": {name: _daily_mean(input_days[name])[0] for name in inputs},
            })
    return result


def coverage(rows: list[dict[str, Any]], version: str, returns: Returns) -> dict[str, Any]:
    signal_dates = sorted({str(row.get("signal_date")) for row in rows if row.get("signal_date")})
    matured = [row for row in rows if _f(returns(row, 3)) is not None]
    matured_dates = sorted({str(row.get("signal_date")) for row in matured if row.get("signal_date")})
    return {
        "scoring_version": version,
        "signal_date_min": signal_dates[0] if signal_dates else None,
        "signal_date_max": signal_dates[-1] if signal_dates else None,
        "signal_days": len(signal_dates),
        "signal_rows": len(rows),
        # Signal dates whose 3-session outcome has matured.
        "outcome_date_min": matured_dates[0] if matured_dates else None,
        "outcome_date_max": matured_dates[-1] if matured_dates else None,
        "outcome_rows": len(matured),
        "latest_update": None,
    }


def build_snapshot(
    predictions: Iterable[dict[str, Any]],
    *,
    versions: Iterable[str],
    primary_version: str,
    generated_at: str,
    release_id: str | None,
    source: str,
    returns: Returns = row_returns,
    industry_of: Callable[[dict[str, Any]], Any] = lambda row: None,
    horizons: Iterable[int] = HORIZONS,
) -> dict[str, Any]:
    """One engine's IC dashboard snapshot (web ``ICDashboardSnapshot`` schema 1)."""
    horizons = tuple(horizons)
    versions = list(versions)
    by_version: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in predictions:
        version = str(row.get("scoring_version") or "")
        if version in versions and row.get("shadow_forward_eligible") is not False:
            by_version[version].append(row)
    metrics: list[dict[str, Any]] = []
    indicators: list[dict[str, Any]] = []
    marginal: list[dict[str, Any]] = []
    industry: list[dict[str, Any]] = []
    coverage_rows: list[dict[str, Any]] = []
    for version in versions:
        rows = daily_last(by_version.get(version, []))
        metrics += official_metrics(rows, version, returns, generated_at, horizons)
        indicators += indicator_metrics(rows, version, returns, horizons)
        for horizon in horizons:
            marginal += marginal_ic(rows, version, returns, horizon)
        industry += industry_metrics(rows, version, returns, industry_of, horizons)
        entry = coverage(rows, version, returns)
        entry["latest_update"] = generated_at
        coverage_rows.append(entry)
    freshness = {section: {"generated_at": generated_at, "source": f"{source}-ledger"}
                 for section in ("metrics", "indicators", "factor_versions", "marginal", "industry")}
    return {
        "schema_version": SCHEMA_VERSION,
        "release_id": release_id,
        "generated_at": generated_at,
        "published_at": generated_at,
        "source": source,
        "method": METHOD,
        "min_days": MIN_DAYS,
        "min_symbols_per_day": MIN_SYMBOLS_PER_DAY,
        "primary_version": primary_version,
        "scoring_versions": versions,
        "metrics": metrics,
        "indicators": indicators,
        "factor_versions": [],
        "marginal": marginal,
        "industry": industry,
        "industry_errors": {},
        "coverage": coverage_rows,
        "section_freshness": freshness,
    }
