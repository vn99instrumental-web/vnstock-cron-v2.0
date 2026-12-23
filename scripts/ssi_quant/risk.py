"""Return-series risk measures for SSI, standard library only (ADR-034).

Definitions: ``foundation/quant/spec/risk.md``. Inputs are simple daily
returns (``returns(closes)``), oldest first; market measures take the
benchmark's returns on the same dates. ``periods`` = sessions per year (252).
Losses (VaR, CVaR) are reported as positive numbers.
"""
from __future__ import annotations

import math
from statistics import NormalDist
from typing import Any, Sequence

PERIODS = 252
LIMIT = 0.07
# risk.limit_hit_ratio counts |r| >= limit - 0.005 (settled on the golden
# answers: 0 differences); features.limit_hit_ratio uses a tighter edge.
LIMIT_TOLERANCE = 0.005
_N = NormalDist()


def returns(closes: Sequence[float]) -> list[float]:
    return [closes[i] / closes[i - 1] - 1 for i in range(1, len(closes))]


# --------------------------------------------------------------------------- helpers


def _mean(x: Sequence[float]) -> float:
    return sum(x) / len(x)


def _var(x: Sequence[float], ddof: int = 1) -> float:
    m = _mean(x)
    return sum((v - m) ** 2 for v in x) / (len(x) - ddof)


def _std(x: Sequence[float], ddof: int = 1) -> float:
    return math.sqrt(_var(x, ddof))


def _cov(a: Sequence[float], b: Sequence[float]) -> float:
    ma, mb = _mean(a), _mean(b)
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (len(a) - 1)


def _quantile(x: Sequence[float], q: float) -> float:
    """Linear interpolation between order statistics (numpy's default)."""
    s = sorted(x)
    position = q * (len(s) - 1)
    low = math.floor(position)
    high = min(low + 1, len(s) - 1)
    return s[low] + (s[high] - s[low]) * (position - low)


def _wealth(r: Sequence[float]) -> list[float]:
    total, out = 1.0, []
    for v in r:
        total *= 1 + v
        out.append(total)
    return out


# --------------------------------------------------------------------------- single series


def cumulative_return(r: Sequence[float]) -> float:
    return math.prod(1 + v for v in r) - 1


def annual_return(r: Sequence[float], periods: int = PERIODS) -> float:
    return (1 + cumulative_return(r)) ** (periods / len(r)) - 1


def annual_volatility(r: Sequence[float], periods: int = PERIODS) -> float:
    return _std(r) * math.sqrt(periods)


def _daily_rf(rf: float, periods: int) -> float:
    """Annual risk-free rate turned into a per-session rate by compounding."""
    return (1 + rf) ** (1 / periods) - 1


def sharpe_ratio(r: Sequence[float], rf: float = 0.0, periods: int = PERIODS) -> float | None:
    excess = [v - _daily_rf(rf, periods) for v in r]
    sd = _std(excess)
    return _mean(excess) / sd * math.sqrt(periods) if sd else None


def downside_deviation(r: Sequence[float], periods: int = PERIODS) -> float:
    """sqrt(Σ min(r, 0)² / (n − 1)) × sqrt(periods)."""
    return math.sqrt(sum(min(v, 0.0) ** 2 for v in r) / (len(r) - 1)) * math.sqrt(periods)


def sortino_ratio(r: Sequence[float], periods: int = PERIODS) -> float | None:
    dd = downside_deviation(r, periods)
    return _mean(r) * periods / dd if dd else None


def drawdowns(r: Sequence[float]) -> list[float]:
    """Wealth over its running peak − 1, starting from wealth 1 before the first return."""
    peak, out = 1.0, []
    for w in _wealth(r):
        peak = max(peak, w)
        out.append(w / peak - 1)
    return out


def max_drawdown(r: Sequence[float]) -> float:
    return min(0.0, min(drawdowns(r)))


def calmar_ratio(r: Sequence[float], periods: int = PERIODS) -> float | None:
    mdd = max_drawdown(r)
    return annual_return(r, periods) / abs(mdd) if mdd else None


def ulcer_index(r: Sequence[float]) -> float:
    return math.sqrt(_mean([d * d for d in drawdowns(r)]))


def skew(r: Sequence[float]) -> float | None:
    n = len(r)
    m = _mean(r)
    m2 = sum((v - m) ** 2 for v in r) / n
    m3 = sum((v - m) ** 3 for v in r) / n
    return m3 / m2 ** 1.5 * math.sqrt(n * (n - 1)) / (n - 2) if m2 and n > 2 else None


def kurtosis(r: Sequence[float]) -> float | None:
    """Excess kurtosis, small-sample adjusted."""
    n = len(r)
    m = _mean(r)
    m2 = sum((v - m) ** 2 for v in r) / n
    m4 = sum((v - m) ** 4 for v in r) / n
    if not m2 or n < 4:
        return None
    g = m4 / m2 ** 2
    return ((n + 1) * (g - 3) + 6) * (n - 1) / ((n - 2) * (n - 3))


def var_historical(r: Sequence[float], level: float = 0.95) -> float:
    return -_quantile(r, 1 - level)


def var_normal(r: Sequence[float], level: float = 0.95) -> float:
    return -(_mean(r) + _N.inv_cdf(1 - level) * _std(r))


def var_cornish_fisher(r: Sequence[float], level: float = 0.95) -> float:
    z = _N.inv_cdf(1 - level)
    s, k = skew(r) or 0.0, kurtosis(r) or 0.0
    zc = z + (z * z - 1) * s / 6 + (z ** 3 - 3 * z) * k / 24 - (2 * z ** 3 - 5 * z) * s * s / 36
    return -(_mean(r) + zc * _std(r))


def var(r: Sequence[float], level: float = 0.95) -> float:
    return var_historical(r, level)


def cvar_historical(r: Sequence[float], level: float = 0.95) -> float:
    cut = _quantile(r, 1 - level)
    tail = [v for v in r if v <= cut]
    return -_mean(tail)


def cvar_normal(r: Sequence[float], level: float = 0.95) -> float:
    alpha = 1 - level
    z = _N.inv_cdf(alpha)
    return -(_mean(r) - _std(r) * math.exp(-z * z / 2) / math.sqrt(2 * math.pi) / alpha)


def cvar(r: Sequence[float], level: float = 0.95) -> float:
    return cvar_historical(r, level)


def zero_return_ratio(r: Sequence[float]) -> float:
    return sum(v == 0 for v in r) / len(r)


def limit_hit_ratio(r: Sequence[float], limit: float = LIMIT) -> float:
    edge = limit - LIMIT_TOLERANCE
    return sum(abs(v) >= edge for v in r) / len(r)


def omega_ratio(r: Sequence[float], threshold: float = 0.0) -> float | None:
    gains = sum(v - threshold for v in r if v > threshold)
    losses = -sum(v - threshold for v in r if v < threshold)
    return gains / losses if losses else None


def tail_ratio(r: Sequence[float]) -> float | None:
    low = _quantile(r, 0.05)
    return abs(_quantile(r, 0.95)) / abs(low) if low else None


def stability(r: Sequence[float]) -> float | None:
    """r² of cumulative log return on time."""
    total, y = 0.0, []
    for v in r:
        total += math.log1p(v)
        y.append(total)
    n = len(y)
    mx, my = (n - 1) / 2, _mean(y)
    sxx = sum((i - mx) ** 2 for i in range(n))
    sxy = sum((i - mx) * (v - my) for i, v in enumerate(y))
    syy = sum((v - my) ** 2 for v in y)
    return sxy * sxy / (sxx * syy) if syy else None


def amihud(r: Sequence[float], value: Sequence[float]) -> float | None:
    """Mean |r| per billion VND traded."""
    points = [abs(v) / t * 1e9 for v, t in zip(r, value) if t]
    return _mean(points) if points else None


# --------------------------------------------------------------------------- against a benchmark


def beta(r: Sequence[float], m: Sequence[float]) -> float | None:
    vm = _var(m)
    return _cov(r, m) / vm if vm else None


def _conditional_beta(r, m, up):
    kept = [(x, y) for x, y in zip(r, m) if (y > 0 if up else y < 0)]
    if len(kept) < 3:
        return None
    return beta([x for x, _ in kept], [y for _, y in kept])


def down_beta(r: Sequence[float], m: Sequence[float]) -> float | None:
    return _conditional_beta(r, m, False)


def up_beta(r: Sequence[float], m: Sequence[float]) -> float | None:
    return _conditional_beta(r, m, True)


def alpha(r: Sequence[float], m: Sequence[float], periods: int = PERIODS) -> float | None:
    b = beta(r, m)
    return None if b is None else _mean([x - b * y for x, y in zip(r, m)]) * periods


def alpha_compounded(r: Sequence[float], m: Sequence[float], periods: int = PERIODS) -> float | None:
    b = beta(r, m)
    return None if b is None else (1 + _mean([x - b * y for x, y in zip(r, m)])) ** periods - 1


def r_squared(r: Sequence[float], m: Sequence[float]) -> float | None:
    vr, vm = _var(r), _var(m)
    return _cov(r, m) ** 2 / (vr * vm) if vr and vm else None


def tracking_error(r: Sequence[float], m: Sequence[float], periods: int = PERIODS) -> float:
    return _std([x - y for x, y in zip(r, m)]) * math.sqrt(periods)


def information_ratio(r: Sequence[float], m: Sequence[float], periods: int = PERIODS) -> float | None:
    active = [x - y for x, y in zip(r, m)]
    sd = _std(active)
    return _mean(active) / sd * math.sqrt(periods) if sd else None


def treynor_ratio(r: Sequence[float], m: Sequence[float], periods: int = PERIODS) -> float | None:
    b = beta(r, m)
    return _mean(r) * periods / b if b else None


def m2(r: Sequence[float], m: Sequence[float], periods: int = PERIODS) -> float | None:
    """Modigliani: the stock's Sharpe ratio scaled to the benchmark's volatility."""
    s = sharpe_ratio(r, periods=periods)
    return None if s is None else s * annual_volatility(m, periods)


def m2_alpha(r: Sequence[float], m: Sequence[float], periods: int = PERIODS) -> float | None:
    value = m2(r, m, periods)
    return None if value is None else value - _mean(m) * periods


def dimson_beta(r: Sequence[float], m: Sequence[float], lags: int = 1) -> float | None:
    """Sum of the slopes of r on m(t−lags..t+lags) in one least-squares fit."""
    n = len(r)
    rows = []
    for t in range(lags, n - lags):
        rows.append(([1.0] + [m[t + k] for k in range(-lags, lags + 1)], r[t]))
    coefficients = _least_squares([x for x, _ in rows], [y for _, y in rows])
    return None if coefficients is None else sum(coefficients[1:])


def _least_squares(x: list[list[float]], y: list[float]) -> list[float] | None:
    """Normal equations solved by Gauss-Jordan with partial pivoting."""
    k = len(x[0])
    a = [[sum(row[i] * row[j] for row in x) for j in range(k)] + [sum(row[i] * v for row, v in zip(x, y))] for i in range(k)]
    for col in range(k):
        pivot = max(range(col, k), key=lambda i: abs(a[i][col]))
        if abs(a[pivot][col]) < 1e-18:
            return None
        a[col], a[pivot] = a[pivot], a[col]
        for i in range(k):
            if i != col:
                factor = a[i][col] / a[col][col]
                a[i] = [u - factor * v for u, v in zip(a[i], a[col])]
    return [a[i][k] / a[i][i] for i in range(k)]


SINGLE = {
    "cumulative_return": cumulative_return, "annual_return": annual_return, "annual_volatility": annual_volatility,
    "sharpe_ratio": sharpe_ratio, "downside_deviation": downside_deviation, "sortino_ratio": sortino_ratio,
    "max_drawdown": max_drawdown, "calmar_ratio": calmar_ratio, "ulcer_index": ulcer_index, "skew": skew,
    "kurtosis": kurtosis, "var_historical": var_historical, "var_normal": var_normal,
    "var_cornish_fisher": var_cornish_fisher, "cvar_historical": cvar_historical, "cvar_normal": cvar_normal,
    "zero_return_ratio": zero_return_ratio, "limit_hit_ratio": limit_hit_ratio, "omega_ratio": omega_ratio,
    "tail_ratio": tail_ratio, "stability": stability,
}
PAIRED = {
    "beta": beta, "dimson_beta": dimson_beta, "alpha": alpha, "alpha_compounded": alpha_compounded,
    "r_squared": r_squared, "tracking_error": tracking_error, "information_ratio": information_ratio,
    "treynor_ratio": treynor_ratio, "m2": m2, "m2_alpha": m2_alpha, "down_beta": down_beta, "up_beta": up_beta,
}
SUMMARY_ORDER = (
    "cumulative_return", "annual_return", "annual_volatility", "sharpe_ratio", "downside_deviation", "sortino_ratio",
    "max_drawdown", "calmar_ratio", "ulcer_index", "skew", "kurtosis", "var_historical", "var_normal",
    "var_cornish_fisher", "cvar_historical", "cvar_normal", "zero_return_ratio", "limit_hit_ratio", "beta",
    "dimson_beta", "alpha", "alpha_compounded", "r_squared", "tracking_error", "information_ratio", "treynor_ratio",
    "m2", "m2_alpha", "omega_ratio", "tail_ratio", "stability", "down_beta", "up_beta",
)


def summary(r: Sequence[float], m: Sequence[float] | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name in SUMMARY_ORDER:
        if name in SINGLE:
            out[name] = SINGLE[name](r)
        elif m is not None:
            out[name] = PAIRED[name](r, m)
    return out
