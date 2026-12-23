"""Backtest building blocks, standard library only (ADR-035).

Definitions: foundation/quant/spec/backtest.md.

- ``tick_size`` / ``price_band``: Vietnamese equity tick table and daily price band, the floor
  rounded up and the ceiling rounded down to the tick.
- ``limit_events``: sessions locked at, or closing at, the floor or ceiling. Bars may be
  adjusted prices off the tick grid, so "at the limit" means within half a tick of it.
- ``deflated_sharpe_ratio``: Bailey and López de Prado (2014).
"""
from __future__ import annotations

import math
from statistics import NormalDist
from typing import Any, Sequence

EULER_GAMMA = 0.5772156649015329

# Exchange rules used here (public exchange regulations): daily band and tick table.
PROFILES: dict[str, dict[str, Any]] = {
    "vn_hose": {"daily_limit_pct": 0.07, "tick_table": ((10_000.0, 10.0), (50_000.0, 50.0), (math.inf, 100.0))},
    "vn_hnx": {"daily_limit_pct": 0.10, "tick_table": ((math.inf, 100.0),)},
    "vn_upcom": {"daily_limit_pct": 0.15, "tick_table": ((math.inf, 100.0),)},
}


def _profile(profile: str) -> dict[str, Any]:
    if profile not in PROFILES:
        raise KeyError(f"SSI_QUANT_BACKTEST_PROFILE:{profile}")
    return PROFILES[profile]


def tick_size(price: float, profile: str = "vn_hose") -> float:
    """Tick for a price in dong: HOSE 10 below 10,000, 50 below 50,000, else 100."""
    for upper, tick in _profile(profile)["tick_table"]:
        if price < upper:
            return tick
    raise AssertionError("unreachable")


def price_band(reference: float, profile: str = "vn_hose") -> tuple[float, float]:
    """(floor, ceiling) in dong: reference·(1 ∓ limit), floor rounded up, ceiling down."""
    pct = _profile(profile)["daily_limit_pct"]
    low, high = reference * (1 - pct), reference * (1 + pct)
    t_low, t_high = tick_size(low, profile), tick_size(high, profile)
    # round(…, 9) keeps an exact multiple (53,500.000000001) on its tick.
    return math.ceil(round(low / t_low, 9)) * t_low, math.floor(round(high / t_high, 9)) * t_high


def price_scale(closes: Sequence[float], price_unit: str = "auto") -> float:
    """Multiplier to dong. ``auto``: SSI quotes equities in thousand dong, so a series whose
    highest close is below 1,000 is read as thousands (SSI's own rule)."""
    if price_unit == "thousand":
        return 1000.0
    if price_unit == "native":
        return 1.0
    if price_unit == "auto":
        finite = [float(x) for x in closes if x is not None]
        return 1000.0 if finite and max(finite) < 1000 else 1.0
    raise ValueError(f"SSI_QUANT_BACKTEST_PRICE_UNIT:{price_unit}")


def limit_events(bars: dict[str, Sequence[Any]], profile: str = "vn_hose", *, price_unit: str = "auto") -> list[dict[str, Any]]:
    """Columns ``time`` (or ``date``), ``open``, ``high``, ``low``, ``close``, ``volume``.

    The reference price is the previous close. A session is ``floor_lock`` when its high is
    within half a tick of the floor, ``ceiling_lock`` when its low is within half a tick of the
    ceiling, otherwise ``closed_at_floor`` / ``closed_at_ceiling`` by the close."""
    k = price_scale(bars["close"], price_unit)
    dates = bars.get("time") or bars.get("date")
    out = []
    for i in range(1, len(bars["close"])):
        if bars["close"][i - 1] is None or bars["close"][i] is None:
            continue
        reference = float(bars["close"][i - 1]) * k
        floor_, ceiling = price_band(reference, profile)
        half_floor, half_ceiling = tick_size(floor_, profile) / 2, tick_size(ceiling, profile) / 2
        high, low, close = (float(bars[column][i]) * k for column in ("high", "low", "close"))
        if high <= floor_ + half_floor:
            kind, limit = "floor_lock", floor_
        elif low >= ceiling - half_ceiling:
            kind, limit = "ceiling_lock", ceiling
        elif close <= floor_ + half_floor:
            kind, limit = "closed_at_floor", floor_
        elif close >= ceiling - half_ceiling:
            kind, limit = "closed_at_ceiling", ceiling
        else:
            continue
        out.append({
            "bar_index": i, "date": str(dates[i])[:10] if dates else None, "kind": kind,
            "limit_price": limit, "reference_price": reference, "volume": float(bars["volume"][i]),
        })
    return out


def deflated_sharpe_ratio(returns: Sequence[float], *, periods_per_year: float = 252.0, num_trials: int = 1, trial_sharpe_std: float = 0.0) -> float:
    """Probability that the true Sharpe ratio exceeds the best of ``num_trials`` by luck.

    Per-period Sharpe SR = mean / sample σ; skewness G1 and excess kurtosis G2 are the sample
    (bias-adjusted) estimators. SR₀ = σ_SR·[(1−γ)·Φ⁻¹(1−1/N) + γ·Φ⁻¹(1−1/(N·e))] with
    σ_SR = trial_sharpe_std/√periods_per_year (0 when N = 1);
    DSR = Φ((SR − SR₀)·√(T−1) / √(1 − G1·SR + (G2 + 2)/4·SR²))."""
    r = [float(x) for x in returns if x is not None and math.isfinite(float(x))]
    n = len(r)
    if n < 5:
        raise ValueError("SSI_QUANT_DSR_SHORT")
    mean = math.fsum(r) / n
    m2 = math.fsum((x - mean) ** 2 for x in r) / n
    m3 = math.fsum((x - mean) ** 3 for x in r) / n
    m4 = math.fsum((x - mean) ** 4 for x in r) / n
    sd = math.sqrt(m2 * n / (n - 1))
    sr = mean / sd
    g1 = math.sqrt(n * (n - 1)) / (n - 2) * m3 / m2 ** 1.5
    g2 = (n - 1) / ((n - 2) * (n - 3)) * ((n + 1) * (m4 / m2 ** 2 - 3) + 6)
    normal = NormalDist()
    sigma = trial_sharpe_std / math.sqrt(periods_per_year)
    sr0 = 0.0 if num_trials <= 1 else sigma * (
        (1 - EULER_GAMMA) * normal.inv_cdf(1 - 1 / num_trials)
        + EULER_GAMMA * normal.inv_cdf(1 - 1 / (num_trials * math.e))
    )
    return normal.cdf((sr - sr0) * math.sqrt(n - 1) / math.sqrt(1 - g1 * sr + (g2 + 2) / 4 * sr * sr))
