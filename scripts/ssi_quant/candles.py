"""Candle shapes for SSI, standard library only (ADR-035).

Definitions: ``foundation/quant/spec/candles.md``. Inputs are aligned
``open/high/low/close`` lists (see ``ta.columns``); every function returns a
dict of output name -> list aligned with the bars. Signals are floats:
``1.0`` bullish / present, ``-1.0`` bearish, ``0.0`` none.

The 61 classic TA-Lib pattern codes (``CDL_*``) are frozen in the golden file
but not recomputed here yet (wave 2, see the spec).
"""
from __future__ import annotations

from typing import Any

from .ta import columns

PIN_NOSE_SHARE = 0.6     # long shadow >= 60% of the bar's range
PIN_TAIL_SHARE = 0.2     # opposite shadow <= 20% of the range
PIN_NOSE_TO_BODY = 2.0   # long shadow >= 2 x body


def heikin_ashi(bars: Any) -> dict[str, list[float]]:
    """HA close = mean of O, H, L, C; HA open = mean of the previous HA open and
    close (first: mean of O and C); HA high/low also cover HA open and close."""
    d = columns(bars)
    o, h, l, c = d["open"], d["high"], d["low"], d["close"]
    ha_close = [(a + b + x + y) / 4 for a, b, x, y in zip(o, h, l, c)]
    ha_open: list[float] = []
    for i in range(len(c)):
        ha_open.append((o[0] + c[0]) / 2 if i == 0 else (ha_open[i - 1] + ha_close[i - 1]) / 2)
    return {
        "HA_open": ha_open,
        "HA_high": [max(a, b, x) for a, b, x in zip(h, ha_open, ha_close)],
        "HA_low": [min(a, b, x) for a, b, x in zip(l, ha_open, ha_close)],
        "HA_close": ha_close,
    }


def inside_bar(bars: Any) -> dict[str, list[float]]:
    """1 when the bar's range sits within the previous bar's (edges may touch)."""
    d = columns(bars)
    h, l = d["high"], d["low"]
    return {"INSIDE_BAR": [0.0] + [1.0 if h[i] <= h[i - 1] and l[i] >= l[i - 1] else 0.0 for i in range(1, len(h))]}


def outside_bar(bars: Any) -> dict[str, list[float]]:
    """A bar whose high and low both break the previous bar's: +1 if it closes
    at or above its open, -1 otherwise."""
    d = columns(bars)
    o, h, l, c = d["open"], d["high"], d["low"], d["close"]
    out = [0.0] * len(c)
    for i in range(1, len(c)):
        if h[i] > h[i - 1] and l[i] < l[i - 1]:
            out[i] = 1.0 if c[i] >= o[i] else -1.0
    return {"OUTSIDE_BAR": out}


def pin_bar(bars: Any) -> dict[str, list[float]]:
    """+1 for a long lower shadow (rejection of lower prices), -1 for a long upper
    shadow. Long shadow >= 60% of range and >= 2 x body; other shadow <= 20%,
    body <= one third of the range. Bars with no range are 0."""
    d = columns(bars)
    out: list[float] = []
    for o, h, l, c in zip(d["open"], d["high"], d["low"], d["close"]):
        span = h - l
        if span <= 0:
            out.append(0.0)
            continue
        body = abs(c - o)
        upper, lower = h - max(o, c), min(o, c) - l
        small_body = body / span <= 1 / 3

        def long_tail(nose: float, tail: float) -> bool:
            return nose >= PIN_NOSE_TO_BODY * body and nose / span >= PIN_NOSE_SHARE and tail / span <= PIN_TAIL_SHARE and small_body
        out.append(1.0 if long_tail(lower, upper) else -1.0 if long_tail(upper, lower) else 0.0)
    return {"PIN_BAR": out}


def narrow_range(bars: Any, length: int) -> list[float]:
    """1 when the bar's range is above zero and strictly below each of the
    previous ``length - 1`` ranges."""
    d = columns(bars)
    span = [h - l for h, l in zip(d["high"], d["low"])]
    out = [0.0] * len(span)
    for i in range(length - 1, len(span)):
        out[i] = 1.0 if span[i] > 0 and span[i] < min(span[i - length + 1: i]) else 0.0
    return out


def nr4(bars: Any) -> dict[str, list[float]]:
    return {"NR4": narrow_range(bars, 4)}


def nr7(bars: Any) -> dict[str, list[float]]:
    return {"NR7": narrow_range(bars, 7)}


FUNCTIONS = {
    "heikin_ashi": heikin_ashi,
    "inside_bar": inside_bar,
    "outside_bar": outside_bar,
    "pin_bar": pin_bar,
    "nr4": nr4,
    "nr7": nr7,
}
