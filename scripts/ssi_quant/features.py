"""Daily per-stock features for SSI, standard library only (ADR-035).

Definitions: ``foundation/quant/spec/features.md``. Inputs: aligned daily bars
(``open/high/low/close/volume`` plus ``value`` = traded value in VND) and the
benchmark closes on the same dates. Prices may be in thousand VND: every
feature here is a ratio of prices, so the unit cancels; ``value`` must be VND.

``history(bars, benchmark)`` returns ``{column: list}`` aligned with the bars,
``None`` during warm-up. Column names are ``<feature>_<window>``.
"""
from __future__ import annotations

import math
from typing import Any, Callable, Sequence

ANNUAL_DAYS = 252
DEFAULT_LIMIT = 0.07
# A close-to-close move within this distance of the price limit counts as a
# limit (or floor) session. Settled on the golden answers: 1 of 37 borderline
# sessions differs (MWG 2026-03-11, +6.790%, which the reference does not count).
LIMIT_TOLERANCE = 0.0022
SHOCK_SIGMAS = 2.0
VARIANCE_RATIO_Q = 5

# feature -> windows on the default card (``history_card``)
CARD: dict[str, tuple[int, ...]] = {
    "return": (5, 21, 63, 126, 252),
    "momentum_12_1": (252,),
    "up_ratio": (252,),
    "skew": (252,),
    "kurtosis": (252,),
    "max_return": (21,),
    "volatility": (21, 63, 252),
    "parkinson": (21,),
    "yang_zhang": (21,),
    "price_to_high": (252,),
    "price_to_low": (252,),
    "days_since_high": (252,),
    "trend_slope": (63,),
    "trend_r2": (63,),
    "autocorrelation": (252,),
    "variance_ratio": (252,),
    "avg_traded_value": (21, 63),
    "amihud": (252,),
    "zero_return_ratio": (252,),
    "zero_volume_ratio": (252,),
    "limit_hit_ratio": (252,),
    "beta": (252,),
    "down_beta": (252,),
    "up_beta": (252,),
    "correlation": (252,),
    "idiosyncratic_volatility": (252,),
    "relative_return": (63, 252),
    "up_capture": (252,),
    "down_capture": (252,),
    "max_drawdown": (252,),
    "ulcer_index": (252,),
    "hurst_rs": (126, 252),
    "floor_hit_ratio": (252,),
    "shock_asymmetry": (252,),
}
# features outside the card, with their default window
EXTRA: dict[str, int] = {"garman_klass": 21, "rogers_satchell": 21}
# Not yet matched to the reference (see the spec): computed with SSI's own
# definition and excluded from the parity test.
UNMATCHED: frozenset[str] = frozenset()


# --------------------------------------------------------------------------- helpers


def _sum(values: Any) -> float:
    """Correctly rounded sum: the same multiset of numbers gives the same
    result in any order and on any Python version (3.12 changed ``sum``)."""
    return math.fsum(values)


def _mean(w: Sequence[float]) -> float:
    return _sum(w) / len(w)


def _var(w: Sequence[float], ddof: int = 1) -> float:
    m = _mean(w)
    return _sum((x - m) ** 2 for x in w) / (len(w) - ddof)


def _std(w: Sequence[float], ddof: int = 1) -> float:
    return math.sqrt(_var(w, ddof))


def _cov(a: Sequence[float], b: Sequence[float]) -> float:
    ma, mb = _mean(a), _mean(b)
    return _sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (len(a) - 1)


def _corr(a: Sequence[float], b: Sequence[float]) -> float | None:
    ma, mb = _mean(a), _mean(b)
    sa = math.sqrt(_sum((x - ma) ** 2 for x in a))
    sb = math.sqrt(_sum((y - mb) ** 2 for y in b))
    return _sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb) if sa and sb else None


def _beta(a: Sequence[float], b: Sequence[float]) -> float | None:
    if len(b) < 3:
        return None
    vb = _var(b)
    return _cov(a, b) / vb if vb else None


def _window(x: Sequence[Any], i: int, n: int) -> list[Any] | None:
    if i - n + 1 < 0:
        return None
    w = list(x[i - n + 1: i + 1])
    return None if any(v is None for v in w) else w


def _roll(x: Sequence[Any], n: int, function: Callable[[list[float]], float | None]) -> list[float | None]:
    out: list[float | None] = []
    for i in range(len(x)):
        w = _window(x, i, n)
        out.append(None if w is None else function(w))
    return out


def _skew(w: Sequence[float]) -> float | None:
    """Sample skewness with the small-sample adjustment (as pandas)."""
    n = len(w)
    m = _mean(w)
    m2 = _sum((x - m) ** 2 for x in w) / n
    m3 = _sum((x - m) ** 3 for x in w) / n
    if not m2 or n < 3:
        return None
    return m3 / m2 ** 1.5 * math.sqrt(n * (n - 1)) / (n - 2)


def _kurtosis(w: Sequence[float]) -> float | None:
    """Excess kurtosis with the small-sample adjustment (as pandas)."""
    n = len(w)
    m = _mean(w)
    m2 = _sum((x - m) ** 2 for x in w) / n
    m4 = _sum((x - m) ** 4 for x in w) / n
    if not m2 or n < 4:
        return None
    g = m4 / m2 ** 2
    return ((n + 1) * (g - 3) + 6) * (n - 1) / ((n - 2) * (n - 3))


def _ols(y: Sequence[float]) -> tuple[float, float | None]:
    """Slope and r² of ``y`` on 0..n−1."""
    n = len(y)
    mx, my = (n - 1) / 2, _mean(y)
    sxx = _sum((i - mx) ** 2 for i in range(n))
    sxy = _sum((i - mx) * (v - my) for i, v in enumerate(y))
    syy = _sum((v - my) ** 2 for v in y)
    return sxy / sxx, (sxy * sxy / (sxx * syy) if syy else None)


def _variance_ratio(w: Sequence[float], q: int) -> float | None:
    """Lo-MacKinlay VR(q) with overlapping q-sums and their bias correction."""
    n = len(w)
    mu = _mean(w)
    var_1 = _sum((x - mu) ** 2 for x in w) / (n - 1)
    if not var_1 or n <= q:
        return None
    sums = [_sum(w[j - q + 1: j + 1]) for j in range(q - 1, n)]
    m = q * (n - q + 1) * (1 - q / n)
    return _sum((s - q * mu) ** 2 for s in sums) / m / var_1


def _capture(a: Sequence[float], b: Sequence[float], up: bool) -> float | None:
    """Annualized compound return of the stock on the benchmark's up (down)
    days divided by the benchmark's own on the same days."""
    pairs = [(x, y) for x, y in zip(a, b) if (y > 0 if up else y < 0)]
    if not pairs:
        return None
    k = len(pairs)
    stock = math.prod(1 + x for x, _ in pairs) ** (ANNUAL_DAYS / k) - 1
    market = math.prod(1 + y for _, y in pairs) ** (ANNUAL_DAYS / k) - 1
    return stock / market if market else None


def _expected_rs(n: int) -> float:
    """Anis-Lloyd expected R/S for block size n with Peters' (n−0.5)/n factor, using the
    large-n form of the Gamma ratio, 1/√(nπ/2), at every n."""
    tail = _sum(math.sqrt((n - i) / i) for i in range(1, n))
    return (n - 0.5) / n / math.sqrt(n * math.pi / 2) * tail


def _hurst_rs(w: Sequence[float]) -> float | None:
    """Anis-Lloyd corrected R/S Hurst exponent: blocks of 8, 16, ... (≤ window) aligned to the
    end of the window (the oldest leftover returns are dropped), R/S per block with the block's
    own mean and population σ, mean R/S per size, H = 0.5 + OLS slope of ln(R/S) − ln E[R/S]
    on ln(size)."""
    n_total = len(w)
    xs: list[float] = []
    ys: list[float] = []
    size = 8
    while size <= n_total:
        values = []
        count = n_total // size
        offset = n_total - count * size
        for j in range(count):
            block = w[offset + j * size:offset + (j + 1) * size]
            m = _mean(block)
            cum, hi, lo = 0.0, -math.inf, math.inf
            for x in block:
                cum += x - m
                hi, lo = max(hi, cum), min(lo, cum)
            sd = _std(block, 0)
            if sd:
                values.append((hi - lo) / sd)
        if values:
            xs.append(math.log(size))
            ys.append(math.log(_mean(values)) - math.log(_expected_rs(size)))
        size *= 2
    if len(xs) < 2:
        return None
    slope, _ = _ols_xy(xs, ys)
    return 0.5 + slope


def _ols_xy(xs: Sequence[float], ys: Sequence[float]) -> tuple[float, float]:
    mx, my = _mean(xs), _mean(ys)
    slope = _sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / _sum((a - mx) ** 2 for a in xs)
    return slope, my - slope * mx


# --------------------------------------------------------------------------- main


def _series(bars: Any) -> dict[str, list[float]]:
    if isinstance(bars, dict):
        return {k: [float(v) for v in bars[k]] for k in ("open", "high", "low", "close", "volume", "value") if k in bars}
    rows = list(bars)
    return {k: [float(r[k]) for r in rows] for k in ("open", "high", "low", "close", "volume", "value") if rows and k in rows[0]}


def feature(name: str, window: int, bars: Any, benchmark: Sequence[float | None] | None = None, *, limit: float = DEFAULT_LIMIT) -> list[float | None]:
    """One feature column. ``benchmark`` = index closes aligned with the bars."""
    d = _series(bars)
    o, h, l, c = d["open"], d["high"], d["low"], d["close"]
    size = len(c)
    w = window
    r: list[float | None] = [None] + [c[i] / c[i - 1] - 1 for i in range(1, size)]
    lr: list[float | None] = [None] + [math.log(c[i] / c[i - 1]) for i in range(1, size)]
    m: list[float | None] = [None] * size
    if benchmark is not None:
        m = [None] + [None if benchmark[i] is None or not benchmark[i - 1] else benchmark[i] / benchmark[i - 1] - 1 for i in range(1, size)]
    ann = math.sqrt(ANNUAL_DAYS)

    def per_bar(function: Callable[[int], float | None], first: int) -> list[float | None]:
        return [None if i < first else function(i) for i in range(size)]

    def pair(i: int) -> tuple[list[float], list[float]] | None:
        a, b = _window(r, i, w), _window(m, i, w)
        return None if a is None or b is None else (a, b)

    if name == "return":
        return per_bar(lambda i: c[i] / c[i - w] - 1, w)
    if name == "momentum_12_1":
        return per_bar(lambda i: c[i - 21] / c[i - w] - 1, w)
    if name == "up_ratio":
        return _roll(r, w, lambda x: _sum(v > 0 for v in x) / w)
    if name == "skew":
        return _roll(r, w, _skew)
    if name == "kurtosis":
        return _roll(r, w, _kurtosis)
    if name == "max_return":
        return _roll(r, w, max)
    if name == "volatility":
        return _roll(r, w, lambda x: _std(x) * ann)
    if name == "parkinson":
        sq = [math.log(a / b) ** 2 for a, b in zip(h, l)]
        return _roll(sq, w, lambda x: math.sqrt(_mean(x) / (4 * math.log(2)) * ANNUAL_DAYS))
    if name == "garman_klass":
        gk = [0.5 * math.log(a / b) ** 2 - (2 * math.log(2) - 1) * math.log(cc / oo) ** 2 for a, b, cc, oo in zip(h, l, c, o)]
        return _roll(gk, w, lambda x: math.sqrt(max(_mean(x), 0.0) * ANNUAL_DAYS))
    if name == "rogers_satchell":
        rs = [math.log(a / cc) * math.log(a / oo) + math.log(b / cc) * math.log(b / oo) for a, b, cc, oo in zip(h, l, c, o)]
        return _roll(rs, w, lambda x: math.sqrt(max(_mean(x), 0.0) * ANNUAL_DAYS))
    if name == "yang_zhang":
        overnight = [None] + [math.log(o[i] / c[i - 1]) for i in range(1, size)]
        intraday = [math.log(cc / oo) for cc, oo in zip(c, o)]
        rs = [math.log(a / cc) * math.log(a / oo) + math.log(b / cc) * math.log(b / oo) for a, b, cc, oo in zip(h, l, c, o)]
        k = 0.34 / (1.34 + (w + 1) / (w - 1))

        def yz(i: int) -> float | None:
            on = _window(overnight, i, w)
            if on is None:
                return None
            total = _var(on) + k * _var(intraday[i - w + 1: i + 1]) + (1 - k) * _mean(rs[i - w + 1: i + 1])
            return math.sqrt(max(total, 0.0) * ANNUAL_DAYS)
        return per_bar(yz, w)
    if name == "price_to_high":
        return per_bar(lambda i: c[i] / max(c[i - w + 1: i + 1]), w - 1)
    if name == "price_to_low":
        return per_bar(lambda i: c[i] / min(c[i - w + 1: i + 1]), w - 1)
    if name == "days_since_high":
        def since(i: int) -> float:
            window_ = c[i - w + 1: i + 1]
            top = max(window_)
            last = max(j for j, v in enumerate(window_) if v == top)
            return float(w - 1 - last)
        return per_bar(since, w - 1)
    if name in ("trend_slope", "trend_r2"):
        logs = [math.log(v) for v in c]
        if name == "trend_slope":
            return per_bar(lambda i: _ols(logs[i - w + 1: i + 1])[0] * ANNUAL_DAYS, w - 1)
        return per_bar(lambda i: _ols(logs[i - w + 1: i + 1])[1], w - 1)
    if name == "autocorrelation":
        return per_bar(lambda i: _corr(r[i - w + 2: i + 1], r[i - w + 1: i]), w)
    if name == "variance_ratio":
        return _roll(lr, w, lambda x: _variance_ratio(x, VARIANCE_RATIO_Q))
    if name == "avg_traded_value":
        return _roll(d["value"], w, _mean)
    if name == "amihud":
        value = d["value"]
        illiquidity = [None if x is None or not v else abs(x) / v * 1e9 for x, v in zip(r, value)]
        return _roll(illiquidity, w, _mean)
    if name == "zero_return_ratio":
        return _roll(r, w, lambda x: _sum(v == 0 for v in x) / w)
    if name == "zero_volume_ratio":
        return _roll(d["volume"], w, lambda x: _sum(v == 0 for v in x) / w)
    if name == "limit_hit_ratio":
        edge = limit - LIMIT_TOLERANCE
        return _roll(r, w, lambda x: _sum(abs(v) >= edge for v in x) / w)
    if name == "floor_hit_ratio":
        edge = limit - LIMIT_TOLERANCE
        return _roll(r, w, lambda x: _sum(v <= -edge for v in x) / w)
    if name == "shock_asymmetry":
        def shocks(x: list[float]) -> float:
            mu, sd = _mean(x), _std(x)
            return (_sum(v < mu - SHOCK_SIGMAS * sd for v in x) - _sum(v > mu + SHOCK_SIGMAS * sd for v in x)) / w
        return _roll(r, w, shocks)
    if name in ("max_drawdown", "ulcer_index"):
        # Drawdowns of the wealth path that compounds the window's returns from
        # 1 (as ``risk.drawdowns``). Equal to price over running peak − 1 on
        # paper; compounding decides which of two windows with the same peak
        # and trough ranks lower in ``profile``.
        def path(i: int) -> list[float]:
            wealth, peak, out = 1.0, 1.0, []
            for j in range(i - w + 1, i + 1):
                wealth *= 1 + r[j]
                peak = max(peak, wealth)
                out.append(wealth / peak - 1)
            return out
        if name == "max_drawdown":
            return per_bar(lambda i: min(0.0, min(path(i))), w)
        return per_bar(lambda i: math.sqrt(_sum(d * d for d in path(i)) / w), w)
    if name == "hurst_rs":
        return _roll(lr, w, _hurst_rs)
    # ------------------------------------------------ market-relative
    if benchmark is None:
        raise ValueError(f"SSI_QUANT_FEATURE_BENCHMARK_REQUIRED:{name}")
    if name == "beta":
        return per_bar(lambda i: (lambda p: None if p is None else _beta(*p))(pair(i)), w)
    if name in ("down_beta", "up_beta"):
        up = name == "up_beta"

        def conditional(i: int) -> float | None:
            p = pair(i)
            if p is None:
                return None
            kept = [(x, y) for x, y in zip(*p) if (y > 0 if up else y < 0)]
            return _beta([x for x, _ in kept], [y for _, y in kept])
        return per_bar(conditional, w)
    if name == "correlation":
        return per_bar(lambda i: (lambda p: None if p is None else _corr(*p))(pair(i)), w)
    if name == "idiosyncratic_volatility":
        def idio(i: int) -> float | None:
            p = pair(i)
            if p is None:
                return None
            a, b = p
            beta = _beta(a, b)
            if beta is None:
                return None
            alpha = _mean(a) - beta * _mean(b)
            resid = [x - alpha - beta * y for x, y in zip(a, b)]
            return math.sqrt(_sum(e * e for e in resid) / (len(resid) - 2)) * ann
        return per_bar(idio, w)
    if name == "relative_return":
        return per_bar(lambda i: (c[i] / c[i - w] - 1) - (benchmark[i] / benchmark[i - w] - 1), w)
    if name in ("up_capture", "down_capture"):
        up = name == "up_capture"
        return per_bar(lambda i: (lambda p: None if p is None else _capture(p[0], p[1], up))(pair(i)), w)
    raise KeyError(f"SSI_QUANT_FEATURE_UNKNOWN:{name}")


def history(bars: Any, benchmark: Sequence[float | None] | None = None, *, features: dict[str, Sequence[int]] | None = None, limit: float = DEFAULT_LIMIT) -> dict[str, list[float | None]]:
    """Feature columns ``<name>_<window>`` (``momentum_12_1`` keeps its own name);
    default = the card windows."""
    wanted = features if features is not None else CARD
    out: dict[str, list[float | None]] = {}
    for name, windows in wanted.items():
        for window in windows:
            out[column_name(name, window)] = feature(name, window, bars, benchmark, limit=limit)
    return out


def column_name(name: str, window: int) -> str:
    return name if name == "momentum_12_1" else f"{name}_{window}"


def parse_column(column: str) -> tuple[str, int]:
    """Inverse of ``column_name``."""
    if column == "momentum_12_1":
        return column, CARD["momentum_12_1"][0]
    name, window = column.rsplit("_", 1)
    return name, int(window)


# feature -> (group, unit), as shown in the profile table
META: dict[str, tuple[str, str]] = {
    "return": ("returns", "ratio"), "momentum_12_1": ("returns", "ratio"), "up_ratio": ("returns", "ratio"),
    "skew": ("returns", "times"), "kurtosis": ("returns", "times"), "max_return": ("returns", "ratio"),
    "volatility": ("volatility", "ratio"), "parkinson": ("volatility", "ratio"), "garman_klass": ("volatility", "ratio"),
    "rogers_satchell": ("volatility", "ratio"), "yang_zhang": ("volatility", "ratio"), "shock_asymmetry": ("volatility", "ratio"),
    "price_to_high": ("trend", "ratio"), "price_to_low": ("trend", "ratio"), "days_since_high": ("trend", "sessions"),
    "trend_slope": ("trend", "ratio"), "trend_r2": ("trend", "ratio"), "autocorrelation": ("trend", "ratio"),
    "variance_ratio": ("trend", "times"), "hurst_rs": ("trend", "ratio"),
    "avg_traded_value": ("liquidity", "vnd"), "amihud": ("liquidity", "per_bn_vnd"), "zero_return_ratio": ("liquidity", "ratio"),
    "zero_volume_ratio": ("liquidity", "ratio"), "limit_hit_ratio": ("liquidity", "ratio"), "floor_hit_ratio": ("liquidity", "ratio"),
    "beta": ("market", "times"), "down_beta": ("market", "times"), "up_beta": ("market", "times"), "correlation": ("market", "ratio"),
    "idiosyncratic_volatility": ("market", "ratio"), "relative_return": ("market", "ratio"), "up_capture": ("market", "times"),
    "down_capture": ("market", "times"), "max_drawdown": ("drawdown", "ratio"), "ulcer_index": ("drawdown", "ratio"),
}


def profile(bars: Any, benchmark: Sequence[float | None] | None = None, *, limit: float = DEFAULT_LIMIT) -> list[dict[str, Any]]:
    """Latest value of each card feature with its percentile in the stock's own
    history: (count below + half the count equal) / n_history. Equal values
    are compared exactly, so float noise can move a tied percentile by half a
    rank against another implementation."""
    columns = history(bars, benchmark, limit=limit)
    rows: list[dict[str, Any]] = []
    for name, windows in CARD.items():
        group, unit = META[name]
        for window in windows:
            series = columns[column_name(name, window)]
            past = [v for v in series if v is not None]
            current = series[-1] if series else None
            percentile = None
            if current is not None and past:
                below = _sum(v < current for v in past)
                equal = _sum(v == current for v in past)
                percentile = (below + 0.5 * equal) / len(past)
            rows.append({
                "feature": name, "group": group, "window": None if name == "momentum_12_1" else float(window),
                "value": current, "unit": unit, "percentile": percentile, "n_history": float(len(past)),
                "reason": None if current is not None else "INSUFFICIENT_HISTORY",
            })
    return rows
