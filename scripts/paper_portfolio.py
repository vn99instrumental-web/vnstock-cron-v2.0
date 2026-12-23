"""Paper portfolio: does following the signals beat the universe after costs? (ADR-032)

The IC says whether scores rank returns; it does not say whether acting on
the decisions makes money once fees and taxes are paid. This module answers
that second question from the engine's own ledger, read-only, like
``forward_ic_snapshot`` (it opens no file and recomputes no score).

Method, per scoring version, basket and horizon ``h`` (sessions):

* Rows are ``daily_last`` (one row per symbol and signal date, the latest
  snapshot), the official IC rule. A signal date counts once the outcome
  ``ret_{h}d`` (close-to-close, percent) has matured for at least
  ``min_symbols_per_day`` symbols.
* Baskets: ``buy`` holds every BUY / STRONG BUY of that day, equal weight;
  ``top_quintile`` (reference only) holds the 20% highest ``score_trade``.
* Benchmark: the equal-weight mean of every symbol scored that day.
* Staggered book: each signal date opens a tranche held ``h`` sessions and
  replaces the tranche opened ``h`` signal dates earlier. The tranche trades
  only the names that changed: one-way turnover ``tau`` against that earlier
  tranche (``tau = 1`` when it is outside the sample: a cold start).
* Cost of a tranche = ``tau`` x round trip, where the round trip is the
  broker fee on the buy and on the sell plus the personal income tax on the
  sale (``config/paper_portfolio.json``).
* ``net_excess`` = basket return - benchmark return - cost, per signal date.
* Overlap: consecutive tranches share ``h - 1`` sessions, so the t-statistic
  uses Newey-West standard errors with ``h - 1`` lags, and the sample counts
  ``days // h`` independent windows. Below ``min_independent_windows`` the row
  is marked ``insufficient``: the number is shown, not trusted.

Days whose basket is empty are skipped and counted (``days_empty``).
"""
from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable, Iterable

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_forward_ic import _f, daily_last  # noqa: E402  official row rule

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "paper_portfolio.json"
SCHEMA_VERSION = 1
METHOD = "staggered_equal_weight_vs_universe_net_of_cost"
BUY_DECISIONS = ("BUY", "STRONG BUY")
BASKETS = ("buy", "top_quintile")

Returns = Callable[[dict[str, Any], int], Any]


def row_returns(row: dict[str, Any], horizon: int) -> Any:
    return row.get(f"ret_{horizon}d")


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    config = json.loads(path.read_text(encoding="utf-8"))
    costs = config["costs"]
    for key in ("broker_fee_per_side_pct", "sell_tax_pct"):
        value = _f(costs.get(key))
        if value is None or not 0 <= value < 5:
            raise ValueError(f"PAPER_PORTFOLIO_COST_INVALID:{key}")
    if int(config["min_independent_windows"]) < 1 or int(config["min_symbols_per_day"]) < 1:
        raise ValueError("PAPER_PORTFOLIO_SAMPLE_RULE_INVALID")
    return config


def round_trip_pct(config: dict[str, Any]) -> float:
    costs = config["costs"]
    return round(2 * float(costs["broker_fee_per_side_pct"]) + float(costs["sell_tax_pct"]), 6)


def basket(rows: list[dict[str, Any]], kind: str) -> set[str]:
    """Symbols held for one signal date (rows already daily-last, one day)."""
    if kind == "buy":
        return {str(row["symbol"]) for row in rows if str(row.get("decision") or "").upper() in BUY_DECISIONS}
    if kind == "top_quintile":
        ranked = sorted((row for row in rows if _f(row.get("score_trade")) is not None),
                        key=lambda row: (-float(row["score_trade"]), str(row["symbol"])))
        return {str(row["symbol"]) for row in ranked[:max(1, len(ranked) // 5)]} if ranked else set()
    raise ValueError(f"PAPER_PORTFOLIO_BASKET_INVALID:{kind}")


def one_way_turnover(new: set[str], old: set[str] | None) -> float:
    """Share of an equal-weight tranche that must be sold and rebought."""
    if not new:
        return 0.0
    if old is None or not old:
        return 1.0
    weights_new = {symbol: 1 / len(new) for symbol in new}
    weights_old = {symbol: 1 / len(old) for symbol in old}
    symbols = set(weights_new) | set(weights_old)
    return round(sum(abs(weights_new.get(s, 0.0) - weights_old.get(s, 0.0)) for s in symbols) / 2, 6)


def newey_west_t(values: list[float], lags: int) -> float | None:
    """t-statistic of the mean with Bartlett-weighted autocovariances."""
    n = len(values)
    if n < max(3, lags + 2):
        return None
    mean = sum(values) / n
    centred = [value - mean for value in values]
    variance = sum(x * x for x in centred) / n
    for lag in range(1, lags + 1):
        weight = 1 - lag / (lags + 1)
        variance += 2 * weight * sum(centred[i] * centred[i - lag] for i in range(lag, n)) / n
    if variance <= 0:
        return None
    return round(mean / math.sqrt(variance / n), 3)


def _mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


def evaluate(rows: list[dict[str, Any]], version: str, kind: str, horizon: int, config: dict[str, Any],
             returns: Returns = row_returns) -> dict[str, Any]:
    """One (version, basket, horizon) row; ``rows`` are daily-last rows of ``version``."""
    by_day: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_day[str(row.get("signal_date"))].append(row)
    calendar = sorted(by_day)
    baskets = {day: basket(by_day[day], kind) for day in calendar}
    cost_rt = round_trip_pct(config)
    min_symbols = int(config["min_symbols_per_day"])
    gross, net, costs, taus, sizes, basket_rets, universe_rets = [], [], [], [], [], [], []
    days_empty = cold_starts = 0
    used: list[str] = []
    for index, day in enumerate(calendar):
        realised = {str(row["symbol"]): value for row in by_day[day]
                    if (value := _f(returns(row, horizon))) is not None}
        if len(realised) < min_symbols:
            continue
        held = {symbol for symbol in baskets[day] if symbol in realised}
        if not held:
            days_empty += 1
            continue
        previous = baskets[calendar[index - horizon]] if index >= horizon else None
        cold_starts += previous is None
        tau = one_way_turnover(held, previous)
        basket_ret = sum(realised[s] for s in held) / len(held)
        universe_ret = sum(realised.values()) / len(realised)
        cost = tau * cost_rt
        gross.append(basket_ret - universe_ret)
        net.append(basket_ret - universe_ret - cost)
        costs.append(cost)
        taus.append(tau)
        sizes.append(len(held))
        basket_rets.append(basket_ret)
        universe_rets.append(universe_ret)
        used.append(day)
    windows = len(net) // horizon
    need = int(config["min_independent_windows"])
    return {
        "version": version, "basket": kind, "horizon": horizon,
        "days": len(net), "days_empty": days_empty, "cold_start_days": cold_starts,
        "independent_windows": windows, "min_independent_windows": need,
        "status": "ok" if windows >= need else "insufficient",
        "first_signal_date": used[0] if used else None, "last_signal_date": used[-1] if used else None,
        "avg_basket_size": round(sum(sizes) / len(sizes), 1) if sizes else None,
        "avg_turnover": _mean(taus),
        "basket_return_pct": _mean(basket_rets), "universe_return_pct": _mean(universe_rets),
        "gross_excess_pct": _mean(gross), "cost_pct": _mean(costs), "net_excess_pct": _mean(net),
        "net_t_newey_west": newey_west_t(net, horizon - 1),
        "hit_rate_net": round(sum(value > 0 for value in net) / len(net), 3) if net else None,
    }


def build_report(predictions: Iterable[dict[str, Any]], *, versions: Iterable[str], primary_version: str,
                 generated_at: str, config: dict[str, Any] | None = None,
                 returns: Returns = row_returns) -> dict[str, Any]:
    config = config or load_config()
    versions = list(versions)
    by_version: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in predictions:
        version = str(row.get("scoring_version") or "")
        if version in versions and row.get("shadow_forward_eligible") is not False:
            by_version[version].append(row)
    result_rows = []
    for version in versions:
        rows = daily_last(by_version.get(version, []))
        for kind in config.get("baskets") or BASKETS:
            for horizon in config["horizons"]:
                result_rows.append(evaluate(rows, version, kind, int(horizon), config, returns))
    return {
        "schema_version": SCHEMA_VERSION, "method": METHOD, "generated_at": generated_at,
        "primary_version": primary_version, "benchmark": "equal_weight_universe",
        "costs": {**config["costs"], "round_trip_pct": round_trip_pct(config)},
        "min_symbols_per_day": int(config["min_symbols_per_day"]),
        "min_independent_windows": int(config["min_independent_windows"]),
        "rows": result_rows,
    }
