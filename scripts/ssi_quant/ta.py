"""Technical indicators for SSI, standard library only (ADR-035).

Definitions: ``foundation/quant/spec/ta.md``. Every indicator returns a dict
of output name -> list aligned with the input bars; ``None`` marks warm-up or
an undefined value. Output names follow the reference golden files so the
parity test can compare them column by column.

Entry point: ``compute(name, bars, **params)`` where ``bars`` is a mapping of
``open/high/low/close/volume`` lists (or a list of row dicts) in time order.
Indicators that compare with an index take ``benchmark=`` (closes aligned to
the bars); calendar-anchored ones take ``dates=`` (``YYYY-MM-DD`` strings).
"""
from __future__ import annotations

import math
from datetime import date
from typing import Any, Callable, Iterable, Sequence

Series = list  # list[float | None]
Number = float


# --------------------------------------------------------------------------- inputs


def columns(bars: Any) -> dict[str, list[float]]:
    """``open/high/low/close/volume`` lists from a mapping of lists or a list of rows."""
    if isinstance(bars, dict):
        return {key: [float(value) for value in bars[key]] for key in ("open", "high", "low", "close", "volume") if key in bars}
    rows = list(bars)
    return {key: [float(row[key]) for row in rows] for key in ("open", "high", "low", "close", "volume") if rows and key in rows[0]}


def _fmt(value: Any) -> str:
    """Parameter text in output names: floats keep one decimal at least (2.0, 0.015)."""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, float):
        text = repr(value)
        return text if "." in text or "e" in text else f"{text}.0"
    return str(value)


# --------------------------------------------------------------------------- primitives


def _first_full(x: Sequence[Any], n: int) -> int | None:
    """First index ``i`` with ``x[i-n+1..i]`` all defined."""
    run = 0
    for index, value in enumerate(x):
        run = run + 1 if value is not None else 0
        if run >= n:
            return index
    return None


def rolling(x: Sequence[Any], n: int, function: Callable[[list[float]], float | None]) -> Series:
    out: Series = [None] * len(x)
    for index in range(n - 1, len(x)):
        window = x[index - n + 1: index + 1]
        if all(value is not None for value in window):
            out[index] = function(list(window))
    return out


# Relative tolerance under which two computed values count as a tie in ranks.
TIE_TOLERANCE = 1e-12


def sma(x: Sequence[Any], n: int) -> Series:
    return rolling(x, n, lambda w: sum(w) / n)


def wma(x: Sequence[Any], n: int) -> Series:
    denominator = n * (n + 1) / 2
    return rolling(x, n, lambda w: sum((i + 1) * value for i, value in enumerate(w)) / denominator)


def ema(x: Sequence[Any], n: int, *, alpha: float | None = None, seed: str = "sma") -> Series:
    """Exponential average. ``seed="sma"`` (TA-Lib): starts at the mean of the first
    ``n`` defined values. ``seed="first"``: starts at the first defined value."""
    a = 2.0 / (n + 1) if alpha is None else alpha
    out: Series = [None] * len(x)
    if seed == "first":
        start = next((i for i, value in enumerate(x) if value is not None), None)
        if start is None:
            return out
        prior = float(x[start])
    else:
        start = _first_full(x, n)
        if start is None:
            return out
        prior = sum(x[start - n + 1: start + 1]) / n
    out[start] = prior
    for index in range(start + 1, len(x)):
        value = x[index]
        if value is None:
            continue
        prior = a * value + (1 - a) * prior
        out[index] = prior
    return out


def _seed(value: Any) -> str:
    if value not in ("sma", "first"):
        raise ValueError(f"SSI_QUANT_EMA_SEED:{value}")
    return str(value)


def rma(x: Sequence[Any], n: int) -> Series:
    """Wilder average (alpha = 1/n), seeded with the SMA of the first n values."""
    return ema(x, n, alpha=1.0 / n)


def stdev(x: Sequence[Any], n: int, ddof: int = 0) -> Series:
    def function(window: list[float]) -> float:
        mean = sum(window) / n
        return math.sqrt(max(sum((value - mean) ** 2 for value in window) / (n - ddof), 0.0))
    return rolling(x, n, function)


def variance(x: Sequence[Any], n: int, ddof: int = 0) -> Series:
    def function(window: list[float]) -> float:
        mean = sum(window) / n
        return sum((value - mean) ** 2 for value in window) / (n - ddof)
    return rolling(x, n, function)


def highest(x: Sequence[Any], n: int) -> Series:
    return rolling(x, n, max)


def lowest(x: Sequence[Any], n: int) -> Series:
    return rolling(x, n, min)


def diff(x: Sequence[Any], k: int = 1) -> Series:
    return [None if i < k or x[i] is None or x[i - k] is None else x[i] - x[i - k] for i in range(len(x))]


def shift(x: Sequence[Any], k: int) -> Series:
    """Values moved ``k`` places later (``k > 0``) or earlier (``k < 0``)."""
    if k >= 0:
        return [None] * min(k, len(x)) + list(x[: max(len(x) - k, 0)])
    return list(x[-k:]) + [None] * min(-k, len(x))


def _op(function: Callable[..., float | None], *series: Sequence[Any]) -> Series:
    return [None if any(value is None for value in values) else function(*values) for values in zip(*series)]


def _div(a: float, b: float) -> float | None:
    return a / b if b else None


TIE_TOLERANCE = 1e-9


def _sign(change: float, scale: float) -> int:
    """Sign of a price change, treating float noise as no change: a move smaller
    than ``TIE_TOLERANCE`` of the price level counts as 0 (the reference does the
    same; 61.54212099999999 vs 61.542121 is a tie)."""
    limit = TIE_TOLERANCE * abs(scale)
    return 1 if change > limit else -1 if change < -limit else 0


def true_range(high: Sequence[float], low: Sequence[float], close: Sequence[float], *, first: bool = False) -> Series:
    """``max(H−L, |H−C₋₁|, |L−C₋₁|)``; the first bar is ``H−L`` when ``first`` else ``None``."""
    out: Series = [None] * len(close)
    if close and first:
        out[0] = high[0] - low[0]
    for i in range(1, len(close)):
        out[i] = max(high[i] - low[i], abs(high[i] - close[i - 1]), abs(low[i] - close[i - 1]))
    return out


def _ols(window: list[float]) -> tuple[float, float, float]:
    """Intercept, slope and r² of ``window`` on x = 0..n−1."""
    n = len(window)
    mean_x = (n - 1) / 2
    mean_y = sum(window) / n
    sxx = sum((i - mean_x) ** 2 for i in range(n))
    sxy = sum((i - mean_x) * (y - mean_y) for i, y in enumerate(window))
    syy = sum((y - mean_y) ** 2 for y in window)
    slope = sxy / sxx
    intercept = mean_y - slope * mean_x
    r2 = sxy * sxy / (sxx * syy) if syy else None
    return intercept, slope, r2


# --------------------------------------------------------------------------- registry

INDICATORS: dict[str, Callable[..., dict[str, Series]]] = {}


def indicator(name: str) -> Callable[[Callable[..., dict[str, Series]]], Callable[..., dict[str, Series]]]:
    def register(function: Callable[..., dict[str, Series]]) -> Callable[..., dict[str, Series]]:
        INDICATORS[name] = function
        return function
    return register


def compute(name: str, bars: Any, **params: Any) -> dict[str, Series]:
    if name not in INDICATORS:
        raise KeyError(f"SSI_QUANT_TA_UNKNOWN:{name}")
    data = columns(bars)
    return INDICATORS[name](data, **params)


# --------------------------------------------------------------------------- trend


@indicator("sma")
def _sma(d, length=14, **_):
    return {f"SMA_{length}": sma(d["close"], length)}


@indicator("ema")
def _ema(d, length=14, seed="sma", **_):
    """``seed="sma"`` (TA-Lib, default) or ``"first"`` (SSI production since
    E12: starts at the first close, as pandas ``ewm(adjust=False)``)."""
    return {f"EMA_{length}": ema(d["close"], length, seed=_seed(seed))}


@indicator("wma")
def _wma(d, length=10, **_):
    return {f"WMA_{length}": wma(d["close"], length)}


@indicator("smma")
def _smma(d, length=7, **_):
    return {f"SMMA_{length}": rma(d["close"], length)}


@indicator("hma")
def _hma(d, length=10, **_):
    half, full = wma(d["close"], length // 2), wma(d["close"], length)
    raw = _op(lambda a, b: 2 * a - b, half, full)
    return {f"HMA_{length}": wma(raw, int(math.sqrt(length)))}


@indicator("alma")
def _alma(d, length=10, sigma=6.0, offset=0.85, **_):
    m = math.floor(offset * (length - 1))
    s = length / sigma
    weights = [math.exp(-((i - m) ** 2) / (2 * s * s)) for i in range(length)]
    total = sum(weights)
    out = rolling(d["close"], length, lambda w: sum(a * b for a, b in zip(weights, w)) / total)
    return {f"ALMA_{length}_{_fmt(float(sigma))}_{_fmt(float(offset))}": out}


@indicator("vwma")
def _vwma(d, length=20, **_):
    pv = [c * v for c, v in zip(d["close"], d["volume"])]
    num, den = rolling(pv, length, sum), rolling(d["volume"], length, sum)
    return {f"VWMA_{length}": _op(_div, num, den)}


@indicator("dema")
def _dema(d, length=9, **_):
    e1 = ema(d["close"], length)
    e2 = ema(e1, length)
    return {f"DEMA_{length}": _op(lambda a, b: 2 * a - b, e1, e2)}


@indicator("tema")
def _tema(d, length=9, **_):
    e1 = ema(d["close"], length)
    e2 = ema(e1, length)
    e3 = ema(e2, length)
    return {f"TEMA_{length}": _op(lambda a, b, c: 3 * a - 3 * b + c, e1, e2, e3)}


@indicator("trima")
def _trima(d, length=14, **_):
    first = (length + 1) // 2 if length % 2 else length // 2 + 1
    second = length + 1 - first
    return {f"TRIMA_{length}": sma(sma(d["close"], first), second)}


@indicator("t3")
def _t3(d, length=5, vfactor=0.7, **_):
    v = vfactor
    e = [d["close"]]
    for _ in range(6):
        e.append(ema(e[-1], length))
    c1, c2 = -v ** 3, 3 * v ** 2 + 3 * v ** 3
    c3, c4 = -6 * v ** 2 - 3 * v - 3 * v ** 3, 1 + 3 * v + v ** 3 + 3 * v ** 2
    out = _op(lambda a, b, c, f: c1 * a + c2 * b + c3 * c + c4 * f, e[6], e[5], e[4], e[3])
    return {f"T3_{length}_{_fmt(float(vfactor))}": out}


@indicator("kama")
def _kama(d, length=10, fast=2, slow=30, **_):
    close = d["close"]
    out: Series = [None] * len(close)
    fast_sc, slow_sc = 2.0 / (fast + 1), 2.0 / (slow + 1)
    if len(close) <= length:
        return {f"KAMA_{length}_{fast}_{slow}": out}
    prior = close[length - 1]
    for i in range(length, len(close)):
        volatility = sum(abs(close[j] - close[j - 1]) for j in range(i - length + 1, i + 1))
        er = abs(close[i] - close[i - length]) / volatility if volatility else 0.0
        sc = (er * (fast_sc - slow_sc) + slow_sc) ** 2
        prior = prior + sc * (close[i] - prior)
        out[i] = prior
    return {f"KAMA_{length}_{fast}_{slow}": out}


@indicator("linreg")
def _linreg(d, length=14, **_):
    return {f"LINREG_{length}": rolling(d["close"], length, lambda w: (lambda r: r[0] + r[1] * (length - 1))(_ols(w)))}


@indicator("linreg_slope")
def _linreg_slope(d, length=14, **_):
    return {f"LINREG_SLOPE_{length}": rolling(d["close"], length, lambda w: _ols(w)[1])}


@indicator("linreg_r2")
def _linreg_r2(d, length=14, **_):
    return {f"LINREG_R2_{length}": rolling(d["close"], length, lambda w: _ols(w)[2])}


def _dm(high, low):
    plus: Series = [None] * len(high)
    minus: Series = [None] * len(high)
    for i in range(1, len(high)):
        up, down = high[i] - high[i - 1], low[i - 1] - low[i]
        plus[i] = up if up > 0 and up > down else 0.0
        minus[i] = down if down > 0 and down > up else 0.0
    return plus, minus


def _wilder_sum(x: Sequence[Any], n: int, start: int, count: int) -> Series:
    """TA-Lib style smoothed sum: seed = sum of ``count`` values ending at ``start``,
    then ``S = S − S/n + x``."""
    out: Series = [None] * len(x)
    if start >= len(x):
        return out
    prior = sum(x[start - count + 1: start + 1])
    out[start] = prior
    for i in range(start + 1, len(x)):
        prior = prior - prior / n + x[i]
        out[i] = prior
    return out


@indicator("dm")
def _dm_ind(d, length=14, **_):
    plus, minus = _dm(d["high"], d["low"])
    start = length - 1
    return {
        f"DMP_{length}": _wilder_sum(plus, length, start, length - 1),
        f"DMN_{length}": _wilder_sum(minus, length, start, length - 1),
    }


def _adx_rma(d, n):
    """SSI production ADX (before E12 in scripts/ssi_raw_features.py): the first
    bar counts (true range H−L, no directional move), TR and ±DM are Wilder
    averages seeded with their first ``n`` values, DX starts on bar ``n``
    (an empty average range gives DX 0) and ADX is the Wilder average of DX."""
    high, low, close = d["high"], d["low"], d["close"]
    size = len(close)
    tr = true_range(high, low, close, first=True)
    plus: Series = [0.0 if size else None] + [None] * max(size - 1, 0)
    minus: Series = list(plus)
    for i in range(1, size):
        up, down = high[i] - high[i - 1], low[i - 1] - low[i]
        plus[i] = up if up > down and up > 0 else 0.0
        minus[i] = down if down > up and down > 0 else 0.0
    atr_, plus_avg, minus_avg = rma(tr, n), rma(plus, n), rma(minus, n)
    dip: Series = [None] * size
    dim: Series = [None] * size
    dx: Series = [None] * size
    for i in range(n - 1, size):
        if not atr_[i]:
            dx[i] = 0.0
            continue
        dip[i] = 100 * float(plus_avg[i] or 0) / atr_[i]
        dim[i] = 100 * float(minus_avg[i] or 0) / atr_[i]
        total = dip[i] + dim[i]
        dx[i] = 100 * abs(dip[i] - dim[i]) / total if total else 0.0
    adx = rma(dx, n)
    adxr = [None if i < n - 1 or adx[i] is None or adx[i - n + 1] is None else (adx[i] + adx[i - n + 1]) / 2 for i in range(size)]
    return {f"ADX_{n}": adx, f"ADXR_{n}": adxr, f"DMP_{n}": dip, f"DMN_{n}": dim}


@indicator("adx")
def _adx(d, length=14, method="talib", **_):
    """``method="talib"`` (default) or ``"rma"`` (SSI production, ``_adx_rma``)."""
    n = length
    if method == "rma":
        return _adx_rma(d, n)
    if method != "talib":
        raise ValueError(f"SSI_QUANT_ADX_METHOD:{method}")
    plus, minus = _dm(d["high"], d["low"])
    tr = true_range(d["high"], d["low"], d["close"])
    sp = _wilder_sum(plus, n, n - 1, n - 1)
    sm = _wilder_sum(minus, n, n - 1, n - 1)
    st = _wilder_sum(tr, n, n - 1, n - 1)
    dip: Series = [None] * len(tr)
    dim: Series = [None] * len(tr)
    dx: Series = [None] * len(tr)
    for i in range(n, len(tr)):
        # TA-Lib advances the smoothed sums once more before the first DI.
        if st[i]:
            dip[i] = 100 * sp[i] / st[i]
            dim[i] = 100 * sm[i] / st[i]
            total = dip[i] + dim[i]
            dx[i] = 100 * abs(dip[i] - dim[i]) / total if total else 0.0
    adx = rma(dx, n)
    adxr = [None if i < n - 1 or adx[i] is None or adx[i - n + 1] is None else (adx[i] + adx[i - n + 1]) / 2 for i in range(len(adx))]
    return {f"ADX_{n}": adx, f"ADXR_{n}": adxr, f"DMP_{n}": dip, f"DMN_{n}": dim}


@indicator("aroon")
def _aroon(d, length=14, **_):
    high, low = d["high"], d["low"]
    up: Series = [None] * len(high)
    down: Series = [None] * len(high)
    for i in range(length, len(high)):
        window_h = high[i - length: i + 1]
        window_l = low[i - length: i + 1]
        hi = max(range(len(window_h)), key=lambda j: (window_h[j], j))
        lo = min(range(len(window_l)), key=lambda j: (window_l[j], -j))
        up[i] = 100.0 * hi / length
        down[i] = 100.0 * lo / length
    osc = _op(lambda a, b: a - b, up, down)
    return {f"AROOND_{length}": down, f"AROONU_{length}": up, f"AROONOSC_{length}": osc}


@indicator("vortex")
def _vortex(d, length=14, **_):
    high, low, close = d["high"], d["low"], d["close"]
    tr = true_range(high, low, close)
    vp = [None] + [abs(high[i] - low[i - 1]) for i in range(1, len(high))]
    vm = [None] + [abs(low[i] - high[i - 1]) for i in range(1, len(high))]
    s_tr = rolling(tr, length, sum)
    return {
        f"VIP_{length}": _op(_div, rolling(vp, length, sum), s_tr),
        f"VIM_{length}": _op(_div, rolling(vm, length, sum), s_tr),
    }


@indicator("envelopes")
def _envelopes(d, length=14, deviation=0.1, **_):
    mid = sma(d["close"], length)
    k = deviation / 100.0
    tag = f"{length}_{_fmt(float(deviation))}"
    return {
        f"ENVU_{tag}": _op(lambda m: m * (1 + k), mid),
        f"ENVM_{tag}": mid,
        f"ENVL_{tag}": _op(lambda m: m * (1 - k), mid),
    }


# --------------------------------------------------------------------------- momentum


@indicator("rsi")
def _rsi(d, length=14, flat_value=0.0, **_):
    """``flat_value``: RSI when the average gain and loss are both 0 (default 0;
    SSI production uses 100, any zero average loss reads 100)."""
    return {f"RSI_{length}": rsi(d["close"], length, flat_value=flat_value)}


def rsi(x: Sequence[Any], n: int, *, flat_value: float | None = 0.0) -> Series:
    change = diff(x)
    gain = [None if c is None else max(c, 0.0) for c in change]
    loss = [None if c is None else max(-c, 0.0) for c in change]
    avg_gain, avg_loss = rma(gain, n), rma(loss, n)

    def value(g: float, l: float) -> float | None:
        if l == 0:
            return 100.0 if g else flat_value
        return 100.0 - 100.0 / (1.0 + g / l)
    return _op(value, avg_gain, avg_loss)


@indicator("stoch")
def _stoch(data, /, k=14, d=3, smooth_k=3, flat_value=0.0, **_):
    """``flat_value``: raw %K when the window's high equals its low (default 0;
    SSI production leaves it empty, ``None``)."""
    d_len, d = d, data
    hh, ll = highest(d["high"], k), lowest(d["low"], k)
    raw = _op(lambda c, h, l: 100.0 * (c - l) / (h - l) if h != l else flat_value, d["close"], hh, ll)
    slow_k = sma(raw, smooth_k)
    slow_d = sma(slow_k, d_len)
    tag = f"{k}_{d_len}_{smooth_k}"
    return {f"STOCHk_{tag}": slow_k, f"STOCHd_{tag}": slow_d, f"STOCHh_{tag}": _op(lambda a, b: a - b, slow_k, slow_d)}


@indicator("stochrsi")
def _stochrsi(data, /, length=14, rsi_length=14, k=3, d=3, **_):
    d_len, d = d, data
    r = rsi(d["close"], rsi_length)
    hh, ll = highest(r, length), lowest(r, length)
    raw = _op(lambda x, h, l: 100.0 * (x - l) / (h - l) if h != l else 0.0, r, hh, ll)
    kk = sma(raw, k)
    dd = sma(kk, d_len)
    tag = f"{length}_{rsi_length}_{k}_{d_len}"
    return {f"STOCHRSIk_{tag}": kk, f"STOCHRSId_{tag}": dd}


@indicator("mom")
def _mom(d, length=10, **_):
    return {f"MOM_{length}": diff(d["close"], length)}


@indicator("roc")
def _roc(d, length=9, **_):
    c = d["close"]
    return {f"ROC_{length}": [None if i < length or not c[i - length] else 100.0 * (c[i] / c[i - length] - 1) for i in range(len(c))]}


@indicator("rocr")
def _rocr(d, length=10, **_):
    c = d["close"]
    return {f"ROCR_{length}": [None if i < length or not c[i - length] else c[i] / c[i - length] for i in range(len(c))]}


@indicator("cci")
def _cci(d, length=14, c=0.015, **_):
    tp = [(h + l + cl) / 3 for h, l, cl in zip(d["high"], d["low"], d["close"])]

    def function(window: list[float]) -> float:
        mean = sum(window) / length
        mad = sum(abs(value - mean) for value in window) / length
        return (window[-1] - mean) / (c * mad) if mad else 0.0
    return {f"CCI_{length}_{_fmt(float(c))}": rolling(tp, length, function)}


@indicator("willr")
def _willr(d, length=14, flat_value=0.0, **_):
    """``flat_value``: %R when the window's high equals its low (default 0; SSI
    production leaves it empty, ``None``)."""
    hh, ll = highest(d["high"], length), lowest(d["low"], length)
    return {f"WILLR_{length}": _op(lambda c, h, l: -100.0 * (h - c) / (h - l) if h != l else flat_value, d["close"], hh, ll)}


@indicator("cmo")
def _cmo(d, length=9, **_):
    change = diff(d["close"])
    up = rolling([None if c is None else max(c, 0.0) for c in change], length, sum)
    down = rolling([None if c is None else max(-c, 0.0) for c in change], length, sum)
    return {f"CMO_{length}": _op(lambda u, w: 100.0 * (u - w) / (u + w) if u + w else 0.0, up, down)}


@indicator("uo")
def _uo(d, fast=7, medium=14, slow=28, **_):
    high, low, close = d["high"], d["low"], d["close"]
    bp: Series = [None] * len(close)
    tr: Series = [None] * len(close)
    for i in range(1, len(close)):
        low_ = min(low[i], close[i - 1])
        bp[i] = close[i] - low_
        tr[i] = max(high[i], close[i - 1]) - low_
    averages = [_op(_div, rolling(bp, n, sum), rolling(tr, n, sum)) for n in (fast, medium, slow)]
    out = _op(lambda a, b, c: 100.0 * (4 * a + 2 * b + c) / 7, *averages)
    return {f"UO_{fast}_{medium}_{slow}": out}


@indicator("macd")
def _macd(d, fast=12, slow=26, signal=9, seed="sma", **_):
    """``seed="sma"`` (TA-Lib, default): the fast average starts on the slow
    one's first bar. ``seed="first"`` (SSI production since E12): all three
    averages start at their first value, the line is defined from bar 1."""
    if _seed(seed) == "first":
        return _oscillator(d["close"], fast, slow, signal, "MACD", percent=False, seed="first")
    return _oscillator(d["close"], fast, slow, signal, "MACD", percent=False, align=True)


@indicator("ppo")
def _ppo(d, fast=12, slow=26, signal=9, **_):
    return _oscillator(d["close"], fast, slow, signal, "PPO", percent=True)


@indicator("pvo")
def _pvo(d, fast=12, slow=26, signal=9, **_):
    return _oscillator(d["volume"], fast, slow, signal, "PVO", percent=True)


def _oscillator(x, fast, slow, signal, prefix, *, percent, align=False, seed="sma"):
    s = ema(x, slow, seed=seed)
    if align:
        start = slow - fast
        f = [None] * start + ema(list(x[start:]), fast, seed=seed)
    else:
        f = ema(x, fast, seed=seed)
    line = _op((lambda a, b: 100.0 * (a - b) / b if b else None) if percent else (lambda a, b: a - b), f, s)
    sig = ema(line, signal, seed=seed)
    hist = _op(lambda a, b: a - b, line, sig)
    tag = f"{fast}_{slow}_{signal}"
    return {f"{prefix}_{tag}": line, f"{prefix}h_{tag}": hist, f"{prefix}s_{tag}": sig}


@indicator("apo")
def _apo(d, fast=12, slow=26, **_):
    return {f"APO_{fast}_{slow}": _op(lambda a, b: a - b, ema(d["close"], fast), ema(d["close"], slow))}


@indicator("trix")
def _trix(d, length=18, **_):
    e3 = ema(ema(ema(d["close"], length), length), length)
    return {f"TRIX_{length}": [None if i == 0 or e3[i] is None or e3[i - 1] in (None, 0) else 100.0 * (e3[i] / e3[i - 1] - 1) for i in range(len(e3))]}


@indicator("bop")
def _bop(d, **_):
    return {"BOP": [(c - o) / (h - l) if h > l else 0.0 for o, h, l, c in zip(d["open"], d["high"], d["low"], d["close"])]}


@indicator("ibs")
def _ibs(d, **_):
    return {"IBS": [(c - l) / (h - l) if h > l else 0.5 for h, l, c in zip(d["high"], d["low"], d["close"])]}


@indicator("bulls_power")
def _bulls(d, length=13, **_):
    return {f"BULLS_{length}": _op(lambda h, e: h - e, d["high"], ema(d["close"], length))}


@indicator("bears_power")
def _bears(d, length=13, **_):
    return {f"BEARS_{length}": _op(lambda l, e: l - e, d["low"], ema(d["close"], length))}


# --------------------------------------------------------------------------- volatility


@indicator("true_range")
def _tr(d, **_):
    return {"TRUERANGE_1": true_range(d["high"], d["low"], d["close"])}


def atr(high, low, close, n, *, first_tr: bool = False):
    return rma(true_range(high, low, close, first=first_tr), n)


@indicator("atr")
def _atr(d, length=14, first_tr=False, **_):
    """``first_tr``: count the first bar's true range as H−L (SSI production);
    default False leaves it out (TA-Lib)."""
    return {f"ATRr_{length}": atr(d["high"], d["low"], d["close"], length, first_tr=bool(first_tr))}


@indicator("natr")
def _natr(d, length=14, **_):
    a = atr(d["high"], d["low"], d["close"], length)
    return {f"NATR_{length}": _op(lambda x, c: 100.0 * x / c if c else None, a, d["close"])}


@indicator("stdev")
def _stdev(d, length=14, **_):
    return {f"STDEV_{length}": stdev(d["close"], length)}


@indicator("variance")
def _variance(d, length=30, **_):
    return {f"VAR_{length}": variance(d["close"], length)}


@indicator("bbands")
def _bbands(d, length=14, std=2.0, **_):
    mid = sma(d["close"], length)
    sd = stdev(d["close"], length)
    upper = _op(lambda m, s: m + std * s, mid, sd)
    lower = _op(lambda m, s: m - std * s, mid, sd)
    width = _op(lambda u, l, m: 100.0 * (u - l) / m if m else None, upper, lower, mid)
    percent = _op(lambda c, u, l: (c - l) / (u - l) if u != l else None, d["close"], upper, lower)
    tag = f"{length}_{_fmt(float(std))}"
    return {f"BBL_{tag}": lower, f"BBM_{tag}": mid, f"BBU_{tag}": upper, f"BBB_{tag}": width, f"BBP_{tag}": percent}


@indicator("donchian")
def _donchian(d, lower_length=20, upper_length=20, **_):
    lo, hi = lowest(d["low"], lower_length), highest(d["high"], upper_length)
    tag = f"{lower_length}_{upper_length}"
    return {f"DCL_{tag}": lo, f"DCM_{tag}": _op(lambda a, b: (a + b) / 2, lo, hi), f"DCU_{tag}": hi}


@indicator("midprice")
def _midprice(d, length=14, **_):
    return {f"MIDPRICE_{length}": _op(lambda h, l: (h + l) / 2, highest(d["high"], length), lowest(d["low"], length))}


@indicator("midpoint")
def _midpoint(d, length=14, **_):
    return {f"MIDPOINT_{length}": _op(lambda h, l: (h + l) / 2, highest(d["close"], length), lowest(d["close"], length))}


@indicator("highest")
def _highest(d, length=14, **_):
    return {f"HIGHEST_{length}": highest(d["close"], length)}


@indicator("lowest")
def _lowest(d, length=14, **_):
    return {f"LOWEST_{length}": lowest(d["close"], length)}


@indicator("mad")
def _mad(d, length=30, **_):
    return {f"MAD_{length}": rolling(d["close"], length, lambda w: sum(abs(v - sum(w) / length) for v in w) / length)}


@indicator("zscore")
def _zscore(d, length=20, **_):
    mean, sd = sma(d["close"], length), stdev(d["close"], length)
    return {f"ZSCORE_{length}": _op(lambda c, m, s: (c - m) / s if s else None, d["close"], mean, sd)}


# --------------------------------------------------------------------------- volume


@indicator("obv")
def _obv(d, **_):
    close, volume = d["close"], d["volume"]
    out: Series = [None] * len(close)
    if close:
        total = volume[0]
        out[0] = total
        for i in range(1, len(close)):
            if close[i] > close[i - 1]:
                total += volume[i]
            elif close[i] < close[i - 1]:
                total -= volume[i]
            out[i] = total
    return {"OBV": out}


def _mfm(high, low, close):
    return [((c - l) - (h - c)) / (h - l) if h > l else 0.0 for h, l, c in zip(high, low, close)]


def ad_line(d) -> Series:
    total, out = 0.0, []
    for m, v in zip(_mfm(d["high"], d["low"], d["close"]), d["volume"]):
        total += m * v
        out.append(total)
    return out


@indicator("ad")
def _ad(d, **_):
    return {"AD": ad_line(d)}


@indicator("adosc")
def _adosc(d, fast=3, slow=10, **_):
    line = ad_line(d)
    f, s = ema(line, fast, seed="first"), ema(line, slow, seed="first")
    out = _op(lambda a, b: a - b, f, s)
    return {f"ADOSC_{fast}_{slow}": [None if i < slow - 1 else value for i, value in enumerate(out)]}


@indicator("cmf")
def _cmf(d, length=20, min_periods=None, **_):
    """``min_periods`` (default = ``length``): fewest bars for a value; SSI
    production uses 1, a series shorter than the window sums all its bars."""
    mfv = [m * v for m, v in zip(_mfm(d["high"], d["low"], d["close"]), d["volume"])]
    least = length if min_periods is None else max(1, min(int(min_periods), length))
    flow, volume = rolling(mfv, length, sum), rolling(d["volume"], length, sum)
    for index in range(least - 1, min(length - 1, len(mfv))):
        flow[index], volume[index] = sum(mfv[: index + 1]), sum(d["volume"][: index + 1])
    return {f"CMF_{length}": _op(_div, flow, volume)}


@indicator("mfi")
def _mfi(d, length=14, **_):
    tp = [(h + l + c) / 3 for h, l, c in zip(d["high"], d["low"], d["close"])]
    pos: Series = [None] * len(tp)
    neg: Series = [None] * len(tp)
    for i in range(1, len(tp)):
        flow = tp[i] * d["volume"][i]
        move = _sign(tp[i] - tp[i - 1], tp[i - 1])
        pos[i] = flow if move > 0 else 0.0
        neg[i] = flow if move < 0 else 0.0
    sp, sn = rolling(pos, length, sum), rolling(neg, length, sum)
    return {f"MFI_{length}": _op(lambda p, n: 100.0 if n == 0 else 100.0 - 100.0 / (1 + p / n), sp, sn)}


@indicator("efi")
def _efi(d, length=13, **_):
    force = _op(lambda dc, v: dc * v, diff(d["close"]), d["volume"])
    return {f"EFI_{length}": ema(force, length)}


@indicator("vwap")
def _vwap(d, anchor="D", dates=None, **_):
    tp = [(h + l + c) / 3 for h, l, c in zip(d["high"], d["low"], d["close"])]
    keys = [_anchor_key(day, anchor) for day in (dates or [str(i) for i in range(len(tp))])]
    out: Series = []
    num = den = 0.0
    prior = None
    for key, price, volume in zip(keys, tp, d["volume"]):
        if key != prior:
            num = den = 0.0
            prior = key
        num += price * volume
        den += volume
        out.append(num / den if den else None)
    return {f"VWAP_{anchor}": out}


def _anchor_key(day: str, anchor: str) -> Any:
    if anchor == "D":
        return day
    parsed = date.fromisoformat(str(day)[:10])
    if anchor == "W":
        return parsed.isocalendar()[:2]
    if anchor == "M":
        return (parsed.year, parsed.month)
    if anchor in ("Q",):
        return (parsed.year, (parsed.month - 1) // 3)
    if anchor in ("Y", "A"):
        return parsed.year
    raise ValueError(f"SSI_QUANT_ANCHOR_INVALID:{anchor}")


@indicator("rvol")
def _rvol(d, length=20, **_):
    return {f"RVOL_{length}": _op(_div, d["volume"], sma(d["volume"], length))}


@indicator("pvt")
def _pvt(d, **_):
    close, volume = d["close"], d["volume"]
    total, out = 0.0, [0.0] if close else []
    for i in range(1, len(close)):
        if close[i - 1]:
            total += volume[i] * (close[i] / close[i - 1] - 1)
        out.append(total)
    return {"PVT": out}


@indicator("bw_mfi")
def _bw_mfi(d, **_):
    return {"BWMFI": [(h - l) / v if v else None for h, l, v in zip(d["high"], d["low"], d["volume"])]}


# --------------------------------------------------------------------------- statistics / prices


@indicator("hl2")
def _hl2(d, **_):
    return {"HL2": [(h + l) / 2 for h, l in zip(d["high"], d["low"])]}


@indicator("hlc3")
def _hlc3(d, **_):
    return {"HLC3": [(h + l + c) / 3 for h, l, c in zip(d["high"], d["low"], d["close"])]}


@indicator("ohlc4")
def _ohlc4(d, **_):
    return {"OHLC4": [(o + h + l + c) / 4 for o, h, l, c in zip(d["open"], d["high"], d["low"], d["close"])]}


@indicator("increasing")
def _increasing(d, length=1, **_):
    c = d["close"]
    return {f"INC_{length}": [0 if i < length else int(c[i] > c[i - length]) for i in range(len(c))]}


@indicator("decreasing")
def _decreasing(d, length=1, **_):
    c = d["close"]
    return {f"DEC_{length}": [0 if i < length else int(c[i] < c[i - length]) for i in range(len(c))]}


@indicator("percent_rank")
def _percent_rank(d, length=20, **_):
    c = d["close"]
    return {f"PERCENT_RANK_{length}": [None if i < length else 100.0 * sum(c[i - j] < c[i] for j in range(1, length + 1)) / length for i in range(len(c))]}


# --------------------------------------------------------------------------- Bill Williams family


def _hl2(d) -> list[float]:
    return [(h + l) / 2 for h, l in zip(d["high"], d["low"])]


@indicator("ao")
def _ao(d, fast=5, slow=34, **_):
    mid = _hl2(d)
    return {f"AO_{fast}_{slow}": _op(lambda a, b: a - b, sma(mid, fast), sma(mid, slow))}


@indicator("ac")
def _ac(d, fast=5, slow=34, signal=5, **_):
    ao = _ao(d, fast=fast, slow=slow)[f"AO_{fast}_{slow}"]
    return {f"AC_{fast}_{slow}_{signal}": _op(lambda a, s: a - s, ao, sma(ao, signal))}


def _alligator_lines(d, jaw, teeth, lips, jaw_shift, teeth_shift, lips_shift):
    mid = _hl2(d)
    return (shift(rma(mid, jaw), jaw_shift), shift(rma(mid, teeth), teeth_shift), shift(rma(mid, lips), lips_shift))


@indicator("alligator")
def _alligator(d, jaw=13, teeth=8, lips=5, jaw_shift=8, teeth_shift=5, lips_shift=3, **_):
    j, t, l = _alligator_lines(d, jaw, teeth, lips, jaw_shift, teeth_shift, lips_shift)
    return {"ALLIGATOR_JAW": j, "ALLIGATOR_TEETH": t, "ALLIGATOR_LIPS": l}


@indicator("gator")
def _gator(d, jaw=13, teeth=8, lips=5, jaw_shift=8, teeth_shift=5, lips_shift=3, **_):
    j, t, l = _alligator_lines(d, jaw, teeth, lips, jaw_shift, teeth_shift, lips_shift)
    return {"GATOR_UPPER": _op(lambda a, b: abs(a - b), j, t), "GATOR_LOWER": _op(lambda a, b: -abs(a - b), t, l)}


@indicator("fractals")
def _fractals(d, left=2, right=2, confirm=True, **_):
    high, low = d["high"], d["low"]
    size = len(high)
    tag = f"{left}_{right}"
    up, down = [0.0] * size, [0.0] * size
    up_level: Series = [None] * size
    down_level: Series = [None] * size
    for c in range(left, size - right):
        around = list(range(c - left, c)) + list(range(c + 1, c + right + 1))
        at = c + right if confirm else c
        if all(high[c] > high[j] for j in around):
            up[at], up_level[at] = 1.0, high[c]
        if all(low[c] < low[j] for j in around):
            down[at], down_level[at] = 1.0, low[c]
    return {f"FRACTAL_HIGH_{tag}": up, f"FRACTAL_LOW_{tag}": down, f"FRACTAL_HIGH_LEVEL_{tag}": up_level, f"FRACTAL_LOW_LEVEL_{tag}": down_level}


# --------------------------------------------------------------------------- more trend


@indicator("zlema")
def _zlema(d, length=14, **_):
    lag = (length - 1) // 2
    c = d["close"]
    adjusted = [None if i < lag else 2 * c[i] - c[i - lag] for i in range(len(c))]
    return {f"ZLEMA_{length}": ema(adjusted, length)}


@indicator("vidya")
def _vidya(d, length=14, **_):
    c = d["close"]
    change = diff(c)
    up = rolling([None if x is None else max(x, 0.0) for x in change], length, sum)
    down = rolling([None if x is None else max(-x, 0.0) for x in change], length, sum)
    alpha = 2.0 / (length + 1)
    out: Series = [None] * len(c)
    if len(c) <= length:
        return {f"VIDYA_{length}": out}
    prior = c[length - 1]
    for i in range(length, len(c)):
        total = up[i] + down[i]
        k = alpha * (abs(up[i] - down[i]) / total if total else 0.0)
        prior = k * c[i] + (1 - k) * prior
        out[i] = prior
    return {f"VIDYA_{length}": out}


@indicator("frama")
def _frama(d, length=16, **_):
    c = d["close"]
    high, low = d["high"], d["low"]
    n = length - length % 2
    half = n // 2
    out: Series = [None] * len(c)
    if len(c) < n:
        return {f"FRAMA_{length}": out}
    prior = sum(c[:n]) / n
    out[n - 1] = prior
    for i in range(n, len(c)):
        first_h, first_l = high[i - n + 1: i - half + 1], low[i - n + 1: i - half + 1]
        second_h, second_l = high[i - half + 1: i + 1], low[i - half + 1: i + 1]
        n1 = (max(first_h) - min(first_l)) / half
        n2 = (max(second_h) - min(second_l)) / half
        n3 = (max(first_h + second_h) - min(first_l + second_l)) / n
        if n1 > 0 and n2 > 0 and n3 > 0:
            dim = (math.log(n1 + n2) - math.log(n3)) / math.log(2)
        else:
            dim = 1.0
        alpha = min(max(math.exp(-4.6 * (dim - 1)), 0.01), 1.0)
        prior = alpha * c[i] + (1 - alpha) * prior
        out[i] = prior
    return {f"FRAMA_{length}": out}


@indicator("supersmoother")
def _supersmoother(d, length=10, **_):
    c = d["close"]
    root2 = math.sqrt(2.0)
    a = math.exp(-root2 * math.pi / length)
    b = 2 * a * math.cos(root2 * math.pi / length)
    c2, c3 = b, -a * a
    c1 = 1 - c2 - c3
    out: Series = []
    for i, value in enumerate(c):
        if i < 2:
            out.append(value)
        else:
            out.append(c1 * (value + c[i - 1]) / 2 + c2 * out[i - 1] + c3 * out[i - 2])
    return {f"SSMOOTH_{length}": out}


@indicator("cg")
def _cg(d, length=10, **_):
    def function(window: list[float]) -> float | None:
        recent = window[::-1]
        total = sum(recent)
        return -sum((i + 1) * value for i, value in enumerate(recent)) / total if total else None
    return {f"CG_{length}": rolling(d["close"], length, function)}


@indicator("ichimoku")
def _ichimoku(d, tenkan=9, kijun=26, senkou=52, dates=None, **_):
    high, low, close = d["high"], d["low"], d["close"]
    mid = lambda n: _op(lambda h, l: (h + l) / 2, highest(high, n), lowest(low, n))  # noqa: E731
    conversion, base, slow = mid(tenkan), mid(kijun), mid(senkou)
    span_a = _op(lambda a, b: (a + b) / 2, conversion, base)
    lead = kijun - 1
    out = {
        f"ISA_{tenkan}": shift(span_a, lead),
        f"ISB_{kijun}": shift(slow, lead),
        f"ITS_{tenkan}": conversion,
        f"IKS_{kijun}": base,
        f"ICS_{kijun}": shift(close, -lead),
        # Forward cloud: the spans not yet shown (last ``kijun - 1``), one per coming business day.
        f"ISA_{tenkan}_FWD": span_a[len(span_a) - lead:] + [None] * (kijun - lead),
        f"ISB_{kijun}_FWD": slow[len(slow) - lead:] + [None] * (kijun - lead),
    }
    if dates:
        out["FWD_DATES"] = _business_days_after(str(dates[-1])[:10], kijun)
    return out


def _business_days_after(day: str, count: int) -> list[str]:
    current = date.fromisoformat(day)
    days: list[str] = []
    while len(days) < count:
        current = date.fromordinal(current.toordinal() + 1)
        if current.weekday() < 5:
            days.append(current.isoformat())
    return days


@indicator("kst")
def _kst(d, roc1=10, roc2=15, roc3=20, roc4=30, sma1=10, sma2=10, sma3=10, sma4=15, signal=9, **_):
    c = d["close"]
    parts = []
    for weight, (r, s) in enumerate(((roc1, sma1), (roc2, sma2), (roc3, sma3), (roc4, sma4)), start=1):
        roc = [None if i < r or not c[i - r] else 100.0 * (c[i] / c[i - r] - 1) for i in range(len(c))]
        parts.append(_op(lambda x, w=weight: w * x, sma(roc, s)))
    line = _op(lambda a, b, e, f: a + b + e + f, *parts)
    return {f"KST_{roc1}_{roc2}_{roc3}_{roc4}_{sma1}_{sma2}_{sma3}_{sma4}": line, f"KSTs_{signal}": sma(line, signal)}


# --------------------------------------------------------------------------- more momentum


@indicator("tsi")
def _tsi(d, fast=13, slow=25, signal=13, **_):
    change = diff(d["close"])
    num = ema(ema(change, slow), fast)
    den = ema(ema([None if x is None else abs(x) for x in change], slow), fast)
    line = _op(lambda a, b: 100.0 * a / b if b else None, num, den)
    tag = f"{fast}_{slow}_{signal}"
    return {f"TSI_{tag}": line, f"TSIs_{tag}": ema(line, signal)}


@indicator("rvi")
def _rvi(d, length=10, **_):
    o, h, l, c = d["open"], d["high"], d["low"], d["close"]
    move = [cc - oo for oo, cc in zip(o, c)]
    span = [hh - ll for hh, ll in zip(h, l)]

    def swma(x):
        return [None if i < 3 else (x[i] + 2 * x[i - 1] + 2 * x[i - 2] + x[i - 3]) / 6 for i in range(len(x))]
    line = _op(_div, rolling(swma(move), length, sum), rolling(swma(span), length, sum))
    signal = [None if i < 3 or any(line[j] is None for j in range(i - 3, i + 1)) else (line[i] + 2 * line[i - 1] + 2 * line[i - 2] + line[i - 3]) / 6 for i in range(len(line))]
    return {f"RVI_{length}": line, f"RVIs_{length}": signal}


@indicator("fisher")
def _fisher(d, length=9, signal=1, **_):
    mid = _hl2(d)
    hh, ll = highest(mid, length), lowest(mid, length)
    out: Series = [None] * len(mid)
    if len(mid) < length:
        return {f"FISHERT_{length}_{signal}": out, f"FISHERTs_{length}_{signal}": out}
    v, prior = 0.0, 0.0
    for i in range(length - 1, len(mid)):
        rng = max(hh[i] - ll[i], 0.001)
        position = (mid[i] - ll[i]) / rng - 0.5
        v = 0.66 * position + 0.67 * v
        v = -0.999 if v < -0.99 else 0.999 if v > 0.99 else v
        prior = 0.5 * (math.log((1 + v) / (1 - v)) + prior)
        out[i] = prior
    return {f"FISHERT_{length}_{signal}": out, f"FISHERTs_{length}_{signal}": shift(out, signal)}


@indicator("demarker")
def _demarker(d, length=14, **_):
    high, low = d["high"], d["low"]
    up = [None] + [max(high[i] - high[i - 1], 0.0) for i in range(1, len(high))]
    down = [None] + [max(low[i - 1] - low[i], 0.0) for i in range(1, len(low))]
    a, b = sma(up, length), sma(down, length)
    return {f"DEM_{length}": _op(lambda x, y: x / (x + y) if x + y else None, a, b)}


@indicator("connors_rsi")
def _connors(d, rsi_length=3, streak_length=2, rank_length=100, **_):
    c = d["close"]
    streak = [0.0] * len(c)
    for i in range(1, len(c)):
        if c[i] > c[i - 1]:
            streak[i] = streak[i - 1] + 1 if streak[i - 1] > 0 else 1.0
        elif c[i] < c[i - 1]:
            streak[i] = streak[i - 1] - 1 if streak[i - 1] < 0 else -1.0
    change = [None] + [100.0 * (c[i] / c[i - 1] - 1) if c[i - 1] else None for i in range(1, len(c))]
    rank: Series = [None] * len(c)
    for i in range(rank_length + 1, len(c)):
        window = change[i - rank_length: i]
        if change[i] is not None and all(x is not None for x in window):
            rank[i] = 100.0 * sum(x < change[i] for x in window) / rank_length
    out = _op(lambda a, b, r: (a + b + r) / 3, rsi(c, rsi_length), rsi(streak, streak_length), rank)
    return {f"CRSI_{rsi_length}_{streak_length}_{rank_length}": out}


@indicator("bbwp")
def _bbwp(d, length=13, lookback=252, std=2.0, **_):
    mid = sma(d["close"], length)
    sd = stdev(d["close"], length)
    width = _op(lambda m, s: 2 * std * s / m if m else None, mid, sd)
    out: Series = [None] * len(width)
    for i in range(len(width)):
        if i - lookback < 0 or width[i] is None:
            continue
        window = width[i - lookback: i]
        if all(x is not None for x in window):
            # Widths equal up to rounding noise count as equal, so the rank
            # does not depend on how the platform sums floats.
            edge = width[i] + TIE_TOLERANCE * abs(width[i])
            out[i] = 100.0 * sum(x <= edge for x in window) / lookback
    return {f"BBWP_{length}_{lookback}": out}


# --------------------------------------------------------------------------- more volatility / bands


@indicator("adr")
def _adr(d, length=14, **_):
    rng = [h - l for h, l in zip(d["high"], d["low"])]
    adr = sma(rng, length)
    percent = sma([100.0 * (h - l) / l if l else None for h, l in zip(d["high"], d["low"])], length)
    return {f"ADR_{length}": adr, f"ADRP_{length}": percent}


@indicator("chandelier_exit")
def _chandelier(d, length=22, multiplier=3.0, **_):
    a = atr(d["high"], d["low"], d["close"], length)
    hh, ll = highest(d["high"], length), lowest(d["low"], length)
    tag = f"{length}_{_fmt(float(multiplier))}"
    return {f"CHANDELIERl_{tag}": _op(lambda h, x: h - multiplier * x, hh, a), f"CHANDELIERs_{tag}": _op(lambda l, x: l + multiplier * x, ll, a)}


@indicator("choppiness")
def _choppiness(d, length=14, **_):
    tr = true_range(d["high"], d["low"], d["close"], first=True)
    total = rolling(tr, length, sum)
    hh, ll = highest(d["high"], length), lowest(d["low"], length)
    out = _op(lambda s, h, l: 100.0 * math.log10(s / (h - l)) / math.log10(length) if h > l and s > 0 else None, total, hh, ll)
    return {f"CHOP_{length}": out}


@indicator("dist_ma_atr")
def _dist_ma_atr(d, ma_length=20, atr_length=14, **_):
    a = atr(d["high"], d["low"], d["close"], atr_length)
    return {f"DISTMAATR_{ma_length}_{atr_length}": _op(lambda c, m, x: (c - m) / x if x else None, d["close"], ema(d["close"], ma_length), a)}


@indicator("ui")
def _ui(d, length=14, **_):
    c = d["close"]
    hc = highest(c, length)
    dd = _op(lambda x, h: (100.0 * (x - h) / h) ** 2 if h else None, c, hc)
    return {f"UI_{length}": _op(math.sqrt, sma(dd, length))}


@indicator("massi")
def _massi(d, fast=9, slow=25, **_):
    rng = [h - l for h, l in zip(d["high"], d["low"])]
    e1 = ema(rng, fast)
    e2 = ema(e1, fast)
    return {f"MASSI_{fast}_{slow}": rolling(_op(_div, e1, e2), slow, sum)}


def _kc_lines(d, length, scalar, mode):
    if mode == "e":
        basis = ema(d["close"], length)
        band = ema(true_range(d["high"], d["low"], d["close"], first=True), length)
    else:
        basis = sma(d["close"], length)
        band = sma(true_range(d["high"], d["low"], d["close"]), length)
    return (_op(lambda b, x: b - scalar * x, basis, band), basis, _op(lambda b, x: b + scalar * x, basis, band))


@indicator("kc")
def _kc(d, length=20, scalar=2.0, **_):
    lower, basis, upper = _kc_lines(d, length, scalar, "e")
    tag = f"{length}_{_fmt(float(scalar))}"
    return {f"KCLe_{tag}": lower, f"KCBe_{tag}": basis, f"KCUe_{tag}": upper}


def _squeeze_momentum(d, length):
    hh, ll = highest(d["high"], length), lowest(d["low"], length)
    basis = sma(d["close"], length)
    centre = _op(lambda h, l, b: 0.25 * (h + l) + 0.5 * b, hh, ll, basis)
    gap = _op(lambda c, m: c - m, d["close"], centre)
    return rolling(gap, length, lambda w: (lambda r: r[0] + r[1] * (length - 1))(_ols(w)))


def _bb_lines(d, length, std):
    mid = sma(d["close"], length)
    sd = stdev(d["close"], length)
    return _op(lambda m, s: m - std * s, mid, sd), _op(lambda m, s: m + std * s, mid, sd)


def _inside(bl, bu, kl, ku) -> list[float]:
    return [1.0 if None not in (a, b, x, y) and a > x and b < y else 0.0 for a, b, x, y in zip(bl, bu, kl, ku)]


def _outside(bl, bu, kl, ku) -> list[float]:
    return [1.0 if None not in (a, b, x, y) and a < x and b > y else 0.0 for a, b, x, y in zip(bl, bu, kl, ku)]


@indicator("squeeze")
def _squeeze(d, bb_length=20, bb_std=2.0, kc_length=20, kc_scalar=1.5, **_):
    bl, bu = _bb_lines(d, bb_length, bb_std)
    kl, _basis, ku = _kc_lines(d, kc_length, kc_scalar, "s")
    on, off = _inside(bl, bu, kl, ku), _outside(bl, bu, kl, ku)
    tag = f"{bb_length}_{_fmt(float(bb_std))}_{kc_length}_{_fmt(float(kc_scalar))}"
    return {f"SQZ_{tag}": _squeeze_momentum(d, kc_length), "SQZ_ON": on, "SQZ_OFF": off, "SQZ_NO": [1.0 - a - b for a, b in zip(on, off)]}


@indicator("squeeze_pro")
def _squeeze_pro(d, bb_length=20, bb_std=2.0, kc_length=20, kc_scalar_wide=2.0, kc_scalar_normal=1.5, kc_scalar_narrow=1.0, **_):
    bl, bu = _bb_lines(d, bb_length, bb_std)
    bands = {name: _kc_lines(d, kc_length, scalar, "s") for name, scalar in (("WIDE", kc_scalar_wide), ("NORMAL", kc_scalar_normal), ("NARROW", kc_scalar_narrow))}
    tag = f"{bb_length}_{_fmt(float(bb_std))}_{kc_length}_{_fmt(float(kc_scalar_wide))}_{_fmt(float(kc_scalar_normal))}_{_fmt(float(kc_scalar_narrow))}"
    out = {f"SQZPRO_{tag}": _squeeze_momentum(d, kc_length)}
    for name, (kl, _basis, ku) in bands.items():
        out[f"SQZPRO_ON_{name}"] = _inside(bl, bu, kl, ku)
    wide_l, _b, wide_u = bands["WIDE"]
    out["SQZPRO_OFF"] = _outside(bl, bu, wide_l, wide_u)
    out["SQZPRO_NO"] = [1.0 - a - b for a, b in zip(out["SQZPRO_ON_WIDE"], out["SQZPRO_OFF"])]
    return out


# --------------------------------------------------------------------------- trailing stops


@indicator("supertrend")
def _supertrend(d, length=10, multiplier=3.0, **_):
    """Bands on the bar midpoint ± multiplier × ATR (first true range = H−L).
    The lower band only rises while the previous close stayed above it, the
    upper band only falls while the previous close stayed below it. The trend
    starts down and flips when the close crosses the previous opposite band."""
    close = d["close"]
    a = rma(true_range(d["high"], d["low"], close, first=True), length)
    mid = _hl2(d)
    size = len(close)
    tag = f"{length}_{_fmt(float(multiplier))}"
    line: Series = [None] * size
    direction: Series = [None] * size
    long_: Series = [None] * size
    short_: Series = [None] * size
    lower_prev = upper_prev = None
    trend = -1
    for i in range(size):
        if a[i] is None:
            continue
        lower, upper = mid[i] - multiplier * a[i], mid[i] + multiplier * a[i]
        if lower_prev is not None:
            if close[i - 1] > lower_prev:
                lower = max(lower, lower_prev)
            if close[i - 1] < upper_prev:
                upper = min(upper, upper_prev)
            if trend == -1 and close[i] > upper_prev:
                trend = 1
            elif trend == 1 and close[i] < lower_prev:
                trend = -1
        lower_prev, upper_prev = lower, upper
        direction[i] = float(trend)
        if trend == 1:
            line[i] = long_[i] = lower
        else:
            line[i] = short_[i] = upper
    return {f"SUPERT_{tag}": line, f"SUPERTd_{tag}": direction, f"SUPERTl_{tag}": long_, f"SUPERTs_{tag}": short_}


@indicator("pmax")
def _pmax(d, ma_length=10, atr_length=10, multiplier=3.0, **_):
    ma = ema(d["close"], ma_length)
    a = atr(d["high"], d["low"], d["close"], atr_length)
    size = len(ma)
    tag = f"{ma_length}_{atr_length}_{_fmt(float(multiplier))}"
    line: Series = [None] * size
    direction: Series = [None] * size
    long_: Series = [None] * size
    short_: Series = [None] * size
    long_stop = short_stop = None
    trend = 1
    for i in range(size):
        if ma[i] is None or a[i] is None:
            continue
        ls, ss = ma[i] - multiplier * a[i], ma[i] + multiplier * a[i]
        prev_ls = long_stop if long_stop is not None else ls
        prev_ss = short_stop if short_stop is not None else ss
        ls = max(ls, prev_ls) if ma[i] > prev_ls else ls
        ss = min(ss, prev_ss) if ma[i] < prev_ss else ss
        if trend == -1 and ma[i] > prev_ss:
            trend = 1
        elif trend == 1 and ma[i] < prev_ls:
            trend = -1
        long_stop, short_stop = ls, ss
        direction[i] = float(trend)
        if trend == 1:
            line[i] = long_[i] = ls
        else:
            line[i] = short_[i] = ss
    return {f"PMAX_{tag}": line, f"PMAXd_{tag}": direction, f"PMAXl_{tag}": long_, f"PMAXs_{tag}": short_}


@indicator("psar")
def _psar(d, af0=0.02, af=0.02, max_af=0.2, **_):
    """Parabolic SAR, TA-Lib order of steps: the first direction comes from the
    first bar's down-move; the stop shown on a bar is the one computed the bar
    before; a reversal shows the old extreme clipped to the last two ranges."""
    high, low = d["high"], d["low"]
    size = len(high)
    tag = f"{_fmt(float(af0))}_{_fmt(float(max_af))}"
    long_: Series = [None] * size
    short_: Series = [None] * size
    factor: Series = [None] * size
    reversal: Series = [0.0] * size
    if size < 2:
        return {f"PSARl_{tag}": long_, f"PSARs_{tag}": short_, f"PSARaf_{tag}": factor, f"PSARr_{tag}": reversal}
    up, down = high[1] - high[0], low[0] - low[1]
    is_long = not (down > 0 and down > up)
    if is_long:
        ep, sar = high[1], low[0]
    else:
        ep, sar = low[1], high[0]
    step = af
    new_low, new_high = low[1], high[1]
    for i in range(1, size):
        prev_low, prev_high = new_low, new_high
        new_low, new_high = low[i], high[i]
        if is_long:
            if new_low <= sar:
                is_long, reversal[i] = False, 1.0
                sar = max(ep, prev_high, new_high)
                short_[i] = sar
                step, ep = af0, new_low
                sar = max(sar + step * (ep - sar), prev_high, new_high)
            else:
                long_[i] = sar
                if new_high > ep:
                    ep, step = new_high, min(step + af, max_af)
                sar = min(sar + step * (ep - sar), prev_low, new_low)
        else:
            if new_high >= sar:
                is_long, reversal[i] = True, 1.0
                sar = min(ep, prev_low, new_low)
                long_[i] = sar
                step, ep = af0, new_high
                sar = min(sar + step * (ep - sar), prev_low, new_low)
            else:
                short_[i] = sar
                if new_low < ep:
                    ep, step = new_low, min(step + af, max_af)
                sar = max(sar + step * (ep - sar), prev_high, new_high)
        factor[i] = step
    return {f"PSARl_{tag}": long_, f"PSARs_{tag}": short_, f"PSARaf_{tag}": factor, f"PSARr_{tag}": reversal}


# --------------------------------------------------------------------------- more volume


@indicator("eom")
def _eom(d, length=14, divisor=100000000, **_):
    mid = _hl2(d)
    high, low, volume = d["high"], d["low"], d["volume"]
    raw: Series = [None] * len(mid)
    for i in range(1, len(mid)):
        scaled = volume[i] / divisor
        # distance × range / scaled volume: a bar with no range moves nothing (0).
        raw[i] = (mid[i] - mid[i - 1]) * (high[i] - low[i]) / scaled if scaled else None
    return {f"EOM_{length}_{divisor}": sma(raw, length)}


@indicator("nvi")
def _nvi(d, length=1, initial=1000.0, **_):
    c, v = d["close"], d["volume"]
    out: Series = [None] * len(c)
    if not c:
        return {f"NVI_{length}": out}
    level = float(initial)
    out[0] = level
    for i in range(1, len(c)):
        if i >= length and v[i] < v[i - 1] and c[i - length]:
            level *= c[i] / c[i - length]
        out[i] = level
    return {f"NVI_{length}": out}


@indicator("pocket_pivot")
def _pocket_pivot(d, lookback=10, **_):
    c, v = d["close"], d["volume"]
    out: Series = [None] * len(c)
    for i in range(lookback + 1, len(c)):
        down_volumes = [v[j] for j in range(i - lookback, i) if c[j] < c[j - 1]]
        ceiling = max(down_volumes) if down_volumes else 0.0
        out[i] = 1.0 if c[i] > c[i - 1] and v[i] > ceiling else 0.0
    return {f"POCKET_PIVOT_{lookback}": out}


@indicator("vp")
def _vp(d, width=10, **_):
    c, v = d["close"], d["volume"]
    low_, high_ = min(c), max(c)
    step = (high_ - low_) / width if width else 0.0
    edges = [low_ + step * k for k in range(width)] + [high_]
    bins = [{"close": [], "pos": 0.0, "neg": 0.0, "neut": 0.0} for _ in range(width)]
    for i, (price, volume) in enumerate(zip(c, v)):
        # Bins include their lower edge; the top bin also includes the maximum.
        k = min(int((price - low_) / step), width - 1) if step else 0
        while k > 0 and price < edges[k]:
            k -= 1
        while k < width - 1 and price >= edges[k + 1]:
            k += 1
        move = 0 if i == 0 else _sign(price - c[i - 1], c[i - 1])
        bucket = bins[k]
        bucket["close"].append(price)
        bucket["pos" if move > 0 else "neg" if move < 0 else "neut"] += volume
    return {
        "index": [float(k) for k in range(width)],
        "low_close": edges[:-1],
        "mean_close": [sum(b["close"]) / len(b["close"]) if b["close"] else None for b in bins],
        "high_close": edges[1:],
        "pos_volume": [b["pos"] for b in bins],
        "neg_volume": [b["neg"] for b in bins],
        "neut_volume": [b["neut"] for b in bins],
        "total_volume": [b["pos"] + b["neg"] + b["neut"] for b in bins],
    }


@indicator("pivots")
def _pivots(d, method="traditional", anchor="D", **_):
    high, low, close = d["high"], d["low"], d["close"]
    names = ["P", "S1", "S2", "S3", "S4", "R1", "R2", "R3", "R4"]
    out: dict[str, Series] = {f"PIVOTS_TRAD_{anchor}_{n}": [None] * len(close) for n in names}
    for i in range(1, len(close)):
        h, l, c = high[i - 1], low[i - 1], close[i - 1]
        p = (h + l + c) / 3
        levels = {
            "P": p, "R1": 2 * p - l, "S1": 2 * p - h, "R2": p + (h - l), "S2": p - (h - l),
            "R3": 2 * p + (h - 2 * l), "S3": 2 * p - (2 * h - l), "R4": 3 * p + (h - 3 * l), "S4": 3 * p - (3 * h - l),
        }
        for n in names:
            out[f"PIVOTS_TRAD_{anchor}_{n}"][i] = levels[n]
    return out


# --------------------------------------------------------------------------- relative strength (needs ``benchmark``)


def _ratio(d, benchmark):
    if benchmark is None:
        raise ValueError("SSI_QUANT_TA_BENCHMARK_REQUIRED")
    return [100.0 * c / b if b else None for c, b in zip(d["close"], benchmark)]


@indicator("rs_line")
def _rs_line(d, length=21, benchmark=None, **_):
    line = _ratio(d, benchmark)
    return {f"RS_LINE_{length}": line, f"RS_MANSFIELD_{length}": _op(lambda x, m: 100.0 * (x / m - 1) if m else None, line, sma(line, length))}


@indicator("rsmk")
def _rsmk(d, length=90, smooth=3, benchmark=None, **_):
    if benchmark is None:
        raise ValueError("SSI_QUANT_TA_BENCHMARK_REQUIRED")
    log_ratio = [math.log(c / b) if c and b else None for c, b in zip(d["close"], benchmark)]
    return {f"RSMK_{length}_{smooth}": ema(_op(lambda x: 100.0 * x, diff(log_ratio, length)), smooth)}


@indicator("rrg")
def _rrg(d, length=10, norm_length=10, benchmark=None, **_):
    """Rotation chart: RS-ratio = 100 + 10·z(EMA(RS)), RS-momentum = 100 + 10·z(EMA(%
    change of the ratio)), z-scores over ``norm_length`` (population SD).
    Quadrant 1 leading, 2 weakening, 3 lagging, 4 improving, 0 undefined."""
    line = _ratio(d, benchmark)

    def scaled_z(x):
        mean, sd = sma(x, norm_length), stdev(x, norm_length)
        return _op(lambda v, m, s_: 100.0 + 10.0 * (v - m) / s_ if s_ else None, x, mean, sd)
    ratio = scaled_z(ema(line, length))
    change = [None if i == 0 or ratio[i] is None or not ratio[i - 1] else 100.0 * (ratio[i] / ratio[i - 1] - 1) for i in range(len(ratio))]
    momentum = scaled_z(ema(change, length))

    def quadrant(r, m):
        if r is None or m is None:
            return 0.0
        if r >= 100:
            return 1.0 if m >= 100 else 2.0
        return 3.0 if m < 100 else 4.0
    tag = f"{length}_{norm_length}"
    return {f"RRG_RATIO_{tag}": ratio, f"RRG_MOM_{tag}": momentum, f"RRG_QUAD_{tag}": [quadrant(r, m) for r, m in zip(ratio, momentum)]}
