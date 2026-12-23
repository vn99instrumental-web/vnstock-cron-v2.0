"""The 61 classic candlestick patterns (``CDL_*``), standard library only (ADR-035).

Definitions: foundation/quant/spec/candles.md §4. The rules follow the open-source TA-Lib
pattern functions (BSD 3-Clause), which are the de-facto standard and what the golden scan
holds. This is an independent re-implementation, checked cell by cell against the golden file
and against TA-Lib's own output on synthetic bars.

Output per bar: ``100`` bullish / ``-100`` bearish (``80`` / ``-80`` for the weaker,
non-strict engulfing and harami, ``±200`` for a confirmed hikkake), ``0`` none, and ``0``
during each pattern's warm-up.

Size words are relative to recent candles. Each one is (range kind, average period, factor):
the average of that range over the ``period`` candles before the candle being judged, times
``factor`` (halved for ``shadows``, which adds both shadows); period 0 means the candle's own
range. Sums run incrementally (add the newest, drop the oldest) to keep exact tie behaviour.
"""
from __future__ import annotations

from typing import Any, Callable

from .ta import columns

# name: (range kind, average period, factor)
SETTINGS: dict[str, tuple[str, int, float]] = {
    "BodyLong": ("real_body", 10, 1.0),
    "BodyVeryLong": ("real_body", 10, 3.0),
    "BodyShort": ("real_body", 10, 1.0),
    "BodyDoji": ("high_low", 10, 0.1),
    "ShadowLong": ("real_body", 0, 1.0),
    "ShadowVeryLong": ("real_body", 0, 2.0),
    "ShadowShort": ("shadows", 10, 1.0),
    "ShadowVeryShort": ("high_low", 10, 0.1),
    "Near": ("high_low", 5, 0.2),
    "Far": ("high_low", 5, 0.6),
    "Equal": ("high_low", 5, 0.05),
}

PENETRATION = {"CDL_ABANDONEDBABY": 0.3, "CDL_DARKCLOUDCOVER": 0.5, "CDL_EVENINGDOJISTAR": 0.3,
               "CDL_EVENINGSTAR": 0.3, "CDL_MATHOLD": 0.5, "CDL_MORNINGDOJISTAR": 0.3, "CDL_MORNINGSTAR": 0.3}


class _Bars:
    def __init__(self, bars: Any) -> None:
        d = columns(bars)
        self.o, self.h, self.l, self.c = (list(map(float, d[k])) for k in ("open", "high", "low", "close"))
        self.n = len(self.c)

    def rb(self, i: int) -> float:
        return abs(self.c[i] - self.o[i])

    def top(self, i: int) -> float:
        return self.c[i] if self.c[i] >= self.o[i] else self.o[i]

    def bottom(self, i: int) -> float:
        return self.o[i] if self.c[i] >= self.o[i] else self.c[i]

    def us(self, i: int) -> float:
        return self.h[i] - self.top(i)

    def ls(self, i: int) -> float:
        return self.bottom(i) - self.l[i]

    def hl(self, i: int) -> float:
        return self.h[i] - self.l[i]

    def color(self, i: int) -> int:
        return 1 if self.c[i] >= self.o[i] else -1

    def gap_up(self, i: int, j: int) -> bool:      # real bodies: i above j
        return min(self.o[i], self.c[i]) > max(self.o[j], self.c[j])

    def gap_down(self, i: int, j: int) -> bool:
        return max(self.o[i], self.c[i]) < min(self.o[j], self.c[j])

    def range_of(self, kind: str, i: int) -> float:
        if kind == "real_body":
            return self.rb(i)
        if kind == "high_low":
            return self.hl(i)
        return self.us(i) + self.ls(i)

    def averages(self, name: str, start: int, k: int) -> list[float]:
        """Average of ``name`` for candle i−k, for every i ≥ start (window: the candles before it)."""
        kind, period, factor = SETTINGS[name]
        div = 2.0 if kind == "shadows" else 1.0
        out = [0.0] * self.n
        if period == 0:
            for i in range(start, self.n):
                out[i] = factor * self.range_of(kind, i - k) / div
            return out
        total = 0.0
        for j in range(start - period, start):
            total += self.range_of(kind, j - k)
        trailing = start - period
        for i in range(start, self.n):
            out[i] = factor * (total / period) / div
            total += self.range_of(kind, i - k) - self.range_of(kind, trailing - k)
            trailing += 1
        return out


Rule = Callable[[_Bars, int, Callable[[str, int], float]], float]
PATTERNS: dict[str, tuple[int, tuple[tuple[str, int], ...], Rule]] = {}
# Candles each rule reads at bar i: the pattern itself plus any context candle
# before it (``HAMMER`` also reads the previous low), warm-up excluded. The two
# stateful Hikkake patterns have their own scanners below.
CANDLES: dict[str, int] = {"CDL_HIKKAKE": 3, "CDL_HIKKAKEMOD": 4}


def _pattern(code: str, candles: int, *uses: tuple[str, int]) -> Callable[[Rule], Rule]:
    """Register a rule. Warm-up = longest average period among ``uses`` + candles − 1."""
    def register(rule: Rule) -> Rule:
        periods = [SETTINGS[name][1] for name, _ in uses] or [0]
        PATTERNS[code] = (max(periods) + candles - 1, uses, rule)
        CANDLES[code] = candles
        return rule
    return register


def _within(x: float, centre: float, band: float) -> bool:
    return centre - band <= x <= centre + band


# ----------------------------------------------------------------------- one candle


@_pattern("CDL_DOJI", 1, ("BodyDoji", 0))
def _doji(b, i, a):
    return 100 if b.rb(i) <= a("BodyDoji", 0) else 0


@_pattern("CDL_DRAGONFLYDOJI", 1, ("BodyDoji", 0), ("ShadowVeryShort", 0))
def _dragonfly(b, i, a):
    return 100 if b.rb(i) <= a("BodyDoji", 0) and b.us(i) < a("ShadowVeryShort", 0) and b.ls(i) > a("ShadowVeryShort", 0) else 0


@_pattern("CDL_GRAVESTONEDOJI", 1, ("BodyDoji", 0), ("ShadowVeryShort", 0))
def _gravestone(b, i, a):
    return 100 if b.rb(i) <= a("BodyDoji", 0) and b.ls(i) < a("ShadowVeryShort", 0) and b.us(i) > a("ShadowVeryShort", 0) else 0


@_pattern("CDL_LONGLEGGEDDOJI", 1, ("BodyDoji", 0), ("ShadowLong", 0))
def _long_legged(b, i, a):
    return 100 if b.rb(i) <= a("BodyDoji", 0) and (b.ls(i) > a("ShadowLong", 0) or b.us(i) > a("ShadowLong", 0)) else 0


@_pattern("CDL_RICKSHAWMAN", 1, ("BodyDoji", 0), ("ShadowLong", 0), ("Near", 0))
def _rickshaw(b, i, a):
    mid = b.l[i] + b.hl(i) / 2
    return 100 if (b.rb(i) <= a("BodyDoji", 0) and b.ls(i) > a("ShadowLong", 0) and b.us(i) > a("ShadowLong", 0)
                   and min(b.o[i], b.c[i]) <= mid + a("Near", 0) and max(b.o[i], b.c[i]) >= mid - a("Near", 0)) else 0


@_pattern("CDL_TAKURI", 1, ("BodyDoji", 0), ("ShadowVeryShort", 0), ("ShadowVeryLong", 0))
def _takuri(b, i, a):
    return 100 if b.rb(i) <= a("BodyDoji", 0) and b.us(i) < a("ShadowVeryShort", 0) and b.ls(i) > a("ShadowVeryLong", 0) else 0


@_pattern("CDL_BELTHOLD", 1, ("BodyLong", 0), ("ShadowVeryShort", 0))
def _belt_hold(b, i, a):
    if b.rb(i) > a("BodyLong", 0) and ((b.color(i) == 1 and b.ls(i) < a("ShadowVeryShort", 0)) or (b.color(i) == -1 and b.us(i) < a("ShadowVeryShort", 0))):
        return 100 * b.color(i)
    return 0


@_pattern("CDL_CLOSINGMARUBOZU", 1, ("BodyLong", 0), ("ShadowVeryShort", 0))
def _closing_marubozu(b, i, a):
    if b.rb(i) > a("BodyLong", 0) and ((b.color(i) == 1 and b.us(i) < a("ShadowVeryShort", 0)) or (b.color(i) == -1 and b.ls(i) < a("ShadowVeryShort", 0))):
        return 100 * b.color(i)
    return 0


@_pattern("CDL_MARUBOZU", 1, ("BodyLong", 0), ("ShadowVeryShort", 0))
def _marubozu(b, i, a):
    return 100 * b.color(i) if b.rb(i) > a("BodyLong", 0) and b.us(i) < a("ShadowVeryShort", 0) and b.ls(i) < a("ShadowVeryShort", 0) else 0


@_pattern("CDL_LONGLINE", 1, ("BodyLong", 0), ("ShadowShort", 0))
def _long_line(b, i, a):
    return 100 * b.color(i) if b.rb(i) > a("BodyLong", 0) and b.us(i) < a("ShadowShort", 0) and b.ls(i) < a("ShadowShort", 0) else 0


@_pattern("CDL_SHORTLINE", 1, ("BodyShort", 0), ("ShadowShort", 0))
def _short_line(b, i, a):
    return 100 * b.color(i) if b.rb(i) < a("BodyShort", 0) and b.us(i) < a("ShadowShort", 0) and b.ls(i) < a("ShadowShort", 0) else 0


@_pattern("CDL_SPINNINGTOP", 1, ("BodyShort", 0))
def _spinning_top(b, i, a):
    return 100 * b.color(i) if b.rb(i) < a("BodyShort", 0) and b.us(i) > b.rb(i) and b.ls(i) > b.rb(i) else 0


@_pattern("CDL_HIGHWAVE", 1, ("BodyShort", 0), ("ShadowVeryLong", 0))
def _high_wave(b, i, a):
    return 100 * b.color(i) if b.rb(i) < a("BodyShort", 0) and b.us(i) > a("ShadowVeryLong", 0) and b.ls(i) > a("ShadowVeryLong", 0) else 0


# ----------------------------------------------------------------------- hammer family (one candle + context)


def _small_body_long_shadow(b, i, a, long_lower: bool) -> bool:
    long_side, short_side = (b.ls(i), b.us(i)) if long_lower else (b.us(i), b.ls(i))
    return b.rb(i) < a("BodyShort", 0) and long_side > a("ShadowLong", 0) and short_side < a("ShadowVeryShort", 0)


@_pattern("CDL_HAMMER", 2, ("BodyShort", 0), ("ShadowLong", 0), ("ShadowVeryShort", 0), ("Near", 1))
def _hammer(b, i, a):
    return 100 if _small_body_long_shadow(b, i, a, True) and min(b.c[i], b.o[i]) <= b.l[i - 1] + a("Near", 1) else 0


@_pattern("CDL_HANGINGMAN", 2, ("BodyShort", 0), ("ShadowLong", 0), ("ShadowVeryShort", 0), ("Near", 1))
def _hanging_man(b, i, a):
    return -100 if _small_body_long_shadow(b, i, a, True) and min(b.c[i], b.o[i]) >= b.h[i - 1] - a("Near", 1) else 0


@_pattern("CDL_INVERTEDHAMMER", 2, ("BodyShort", 0), ("ShadowLong", 0), ("ShadowVeryShort", 0))
def _inverted_hammer(b, i, a):
    return 100 if _small_body_long_shadow(b, i, a, False) and b.gap_down(i, i - 1) else 0


@_pattern("CDL_SHOOTINGSTAR", 2, ("BodyShort", 0), ("ShadowLong", 0), ("ShadowVeryShort", 0))
def _shooting_star(b, i, a):
    return -100 if _small_body_long_shadow(b, i, a, False) and b.gap_up(i, i - 1) else 0


# ----------------------------------------------------------------------- two candles


@_pattern("CDL_ENGULFING", 3)
def _engulfing(b, i, a):
    o, c = b.o, b.c
    bull = b.color(i) == 1 and b.color(i - 1) == -1 and ((c[i] >= o[i - 1] and o[i] < c[i - 1]) or (c[i] > o[i - 1] and o[i] <= c[i - 1]))
    bear = b.color(i) == -1 and b.color(i - 1) == 1 and ((o[i] >= c[i - 1] and c[i] < o[i - 1]) or (o[i] > c[i - 1] and c[i] <= o[i - 1]))
    if not (bull or bear):
        return 0
    return b.color(i) * (100 if o[i] != c[i - 1] and c[i] != o[i - 1] else 80)


def _harami(b, i, a, inner: str):
    if not (b.rb(i - 1) > a("BodyLong", 1) and b.rb(i) <= a(inner, 0)):
        return 0
    hi, lo = max(b.c[i], b.o[i]), min(b.c[i], b.o[i])
    phi, plo = max(b.c[i - 1], b.o[i - 1]), min(b.c[i - 1], b.o[i - 1])
    if hi < phi and lo > plo:
        return -b.color(i - 1) * 100
    if hi <= phi and lo >= plo:
        return -b.color(i - 1) * 80
    return 0


@_pattern("CDL_HARAMI", 2, ("BodyLong", 1), ("BodyShort", 0))
def _harami_body(b, i, a):
    return _harami(b, i, a, "BodyShort")


@_pattern("CDL_HARAMICROSS", 2, ("BodyLong", 1), ("BodyDoji", 0))
def _harami_cross(b, i, a):
    return _harami(b, i, a, "BodyDoji")


@_pattern("CDL_COUNTERATTACK", 2, ("BodyLong", 1), ("BodyLong", 0), ("Equal", 1))
def _counterattack(b, i, a):
    if (b.color(i - 1) == -b.color(i) and b.rb(i - 1) > a("BodyLong", 1) and b.rb(i) > a("BodyLong", 0)
            and _within(b.c[i], b.c[i - 1], a("Equal", 1))):
        return 100 * b.color(i)
    return 0


@_pattern("CDL_DARKCLOUDCOVER", 2, ("BodyLong", 1))
def _dark_cloud(b, i, a):
    p = PENETRATION["CDL_DARKCLOUDCOVER"]
    return -100 if (b.color(i - 1) == 1 and b.rb(i - 1) > a("BodyLong", 1) and b.color(i) == -1 and b.o[i] > b.h[i - 1]
                    and b.c[i] > b.o[i - 1] and b.c[i] < b.c[i - 1] - b.rb(i - 1) * p) else 0


@_pattern("CDL_PIERCING", 2, ("BodyLong", 1), ("BodyLong", 0))
def _piercing(b, i, a):
    return 100 if (b.color(i - 1) == -1 and b.rb(i - 1) > a("BodyLong", 1) and b.color(i) == 1 and b.rb(i) > a("BodyLong", 0)
                   and b.o[i] < b.l[i - 1] and b.c[i] < b.o[i - 1] and b.c[i] > b.c[i - 1] + b.rb(i - 1) * 0.5) else 0


@_pattern("CDL_DOJISTAR", 2, ("BodyLong", 1), ("BodyDoji", 0))
def _doji_star(b, i, a):
    if b.rb(i - 1) > a("BodyLong", 1) and b.rb(i) <= a("BodyDoji", 0) and (
            (b.color(i - 1) == 1 and b.gap_up(i, i - 1)) or (b.color(i - 1) == -1 and b.gap_down(i, i - 1))):
        return -b.color(i - 1) * 100
    return 0


@_pattern("CDL_HOMINGPIGEON", 2, ("BodyLong", 1), ("BodyShort", 0))
def _homing_pigeon(b, i, a):
    return 100 if (b.color(i - 1) == -1 and b.color(i) == -1 and b.rb(i - 1) > a("BodyLong", 1) and b.rb(i) <= a("BodyShort", 0)
                   and b.o[i] < b.o[i - 1] and b.c[i] > b.c[i - 1]) else 0


@_pattern("CDL_INNECK", 2, ("BodyLong", 1), ("Equal", 1))
def _in_neck(b, i, a):
    return -100 if (b.color(i - 1) == -1 and b.rb(i - 1) > a("BodyLong", 1) and b.color(i) == 1 and b.o[i] < b.l[i - 1]
                    and b.c[i - 1] <= b.c[i] <= b.c[i - 1] + a("Equal", 1)) else 0


@_pattern("CDL_ONNECK", 2, ("BodyLong", 1), ("Equal", 1))
def _on_neck(b, i, a):
    return -100 if (b.color(i - 1) == -1 and b.rb(i - 1) > a("BodyLong", 1) and b.color(i) == 1 and b.o[i] < b.l[i - 1]
                    and _within(b.c[i], b.l[i - 1], a("Equal", 1))) else 0


@_pattern("CDL_THRUSTING", 2, ("BodyLong", 1), ("Equal", 1))
def _thrusting(b, i, a):
    return -100 if (b.color(i - 1) == -1 and b.rb(i - 1) > a("BodyLong", 1) and b.color(i) == 1 and b.o[i] < b.l[i - 1]
                    and b.c[i] > b.c[i - 1] + a("Equal", 1) and b.c[i] <= b.c[i - 1] + b.rb(i - 1) * 0.5) else 0


def _marubozu_pair(b, i, a) -> bool:
    return (b.color(i - 1) == -b.color(i)
            and b.rb(i - 1) > a("BodyLong", 1) and b.us(i - 1) < a("ShadowVeryShort", 1) and b.ls(i - 1) < a("ShadowVeryShort", 1)
            and b.rb(i) > a("BodyLong", 0) and b.us(i) < a("ShadowVeryShort", 0) and b.ls(i) < a("ShadowVeryShort", 0)
            and ((b.color(i - 1) == -1 and b.l[i] > b.h[i - 1]) or (b.color(i - 1) == 1 and b.h[i] < b.l[i - 1])))


@_pattern("CDL_KICKING", 2, ("BodyLong", 1), ("BodyLong", 0), ("ShadowVeryShort", 1), ("ShadowVeryShort", 0))
def _kicking(b, i, a):
    return 100 * b.color(i) if _marubozu_pair(b, i, a) else 0


@_pattern("CDL_KICKINGBYLENGTH", 2, ("BodyLong", 1), ("BodyLong", 0), ("ShadowVeryShort", 1), ("ShadowVeryShort", 0))
def _kicking_by_length(b, i, a):
    return 100 * b.color(i if b.rb(i) > b.rb(i - 1) else i - 1) if _marubozu_pair(b, i, a) else 0


@_pattern("CDL_MATCHINGLOW", 2, ("Equal", 1))
def _matching_low(b, i, a):
    return 100 if b.color(i - 1) == -1 and b.color(i) == -1 and _within(b.c[i], b.c[i - 1], a("Equal", 1)) else 0


@_pattern("CDL_SEPARATINGLINES", 2, ("ShadowVeryShort", 0), ("BodyLong", 0), ("Equal", 1))
def _separating_lines(b, i, a):
    if (b.color(i - 1) == -b.color(i) and _within(b.o[i], b.o[i - 1], a("Equal", 1)) and b.rb(i) > a("BodyLong", 0)
            and ((b.color(i) == 1 and b.ls(i) < a("ShadowVeryShort", 0)) or (b.color(i) == -1 and b.us(i) < a("ShadowVeryShort", 0)))):
        return 100 * b.color(i)
    return 0


# ----------------------------------------------------------------------- three candles


@_pattern("CDL_2CROWS", 3, ("BodyLong", 2))
def _two_crows(b, i, a):
    o, c = b.o, b.c
    return -100 if (b.color(i - 2) == 1 and b.rb(i - 2) > a("BodyLong", 2) and b.color(i - 1) == -1 and b.gap_up(i - 1, i - 2)
                    and b.color(i) == -1 and c[i - 1] < o[i] < o[i - 1] and o[i - 2] < c[i] < c[i - 2]) else 0


@_pattern("CDL_3INSIDE", 3, ("BodyLong", 2), ("BodyShort", 1))
def _three_inside(b, i, a):
    o, c = b.o, b.c
    if (b.rb(i - 2) > a("BodyLong", 2) and b.rb(i - 1) <= a("BodyShort", 1)
            and max(c[i - 1], o[i - 1]) < max(c[i - 2], o[i - 2]) and min(c[i - 1], o[i - 1]) > min(c[i - 2], o[i - 2])
            and ((b.color(i - 2) == 1 and b.color(i) == -1 and c[i] < o[i - 2]) or (b.color(i - 2) == -1 and b.color(i) == 1 and c[i] > o[i - 2]))):
        return -b.color(i - 2) * 100
    return 0


@_pattern("CDL_3OUTSIDE", 4)  # warm-up of 3, as in the reference
def _three_outside(b, i, a):
    o, c = b.o, b.c
    if ((b.color(i - 1) == 1 and b.color(i - 2) == -1 and c[i - 1] > o[i - 2] and o[i - 1] < c[i - 2] and c[i] > c[i - 1])
            or (b.color(i - 1) == -1 and b.color(i - 2) == 1 and o[i - 1] > c[i - 2] and c[i - 1] < o[i - 2] and c[i] < c[i - 1])):
        return b.color(i - 1) * 100
    return 0


@_pattern("CDL_3STARSINSOUTH", 3, ("ShadowVeryShort", 1), ("ShadowVeryShort", 0), ("ShadowLong", 2), ("BodyLong", 2), ("BodyShort", 0))
def _three_stars_in_south(b, i, a):
    o, h, l, c = b.o, b.h, b.l, b.c
    return 100 if (b.color(i - 2) == -1 and b.color(i - 1) == -1 and b.color(i) == -1
                   and b.rb(i - 2) > a("BodyLong", 2) and b.ls(i - 2) > a("ShadowLong", 2)
                   and b.rb(i - 1) < b.rb(i - 2) and c[i - 2] < o[i - 1] <= h[i - 2] and l[i - 1] < c[i - 2] and l[i - 1] >= l[i - 2]
                   and b.ls(i - 1) > a("ShadowVeryShort", 1)
                   and b.rb(i) < a("BodyShort", 0) and b.ls(i) < a("ShadowVeryShort", 0) and b.us(i) < a("ShadowVeryShort", 0)
                   and l[i] > l[i - 1] and h[i] < h[i - 1]) else 0


@_pattern("CDL_3WHITESOLDIERS", 3, ("ShadowVeryShort", 2), ("ShadowVeryShort", 1), ("ShadowVeryShort", 0),
          ("Near", 2), ("Near", 1), ("Far", 2), ("Far", 1), ("BodyShort", 0))
def _three_white_soldiers(b, i, a):
    o, c = b.o, b.c
    return 100 if (b.color(i - 2) == 1 and b.us(i - 2) < a("ShadowVeryShort", 2)
                   and b.color(i - 1) == 1 and b.us(i - 1) < a("ShadowVeryShort", 1)
                   and b.color(i) == 1 and b.us(i) < a("ShadowVeryShort", 0)
                   and c[i] > c[i - 1] > c[i - 2]
                   and o[i - 1] > o[i - 2] and o[i - 1] <= c[i - 2] + a("Near", 2)
                   and o[i] > o[i - 1] and o[i] <= c[i - 1] + a("Near", 1)
                   and b.rb(i - 1) > b.rb(i - 2) - a("Far", 2) and b.rb(i) > b.rb(i - 1) - a("Far", 1)
                   and b.rb(i) > a("BodyShort", 0)) else 0


@_pattern("CDL_3BLACKCROWS", 4, ("ShadowVeryShort", 2), ("ShadowVeryShort", 1), ("ShadowVeryShort", 0))
def _three_black_crows(b, i, a):
    o, c = b.o, b.c
    return -100 if (b.color(i - 3) == 1
                    and b.color(i - 2) == -1 and b.ls(i - 2) < a("ShadowVeryShort", 2)
                    and b.color(i - 1) == -1 and b.ls(i - 1) < a("ShadowVeryShort", 1)
                    and b.color(i) == -1 and b.ls(i) < a("ShadowVeryShort", 0)
                    and c[i - 2] < o[i - 1] < o[i - 2] and c[i - 1] < o[i] < o[i - 1]
                    and b.h[i - 3] > c[i - 2] and c[i - 2] > c[i - 1] > c[i]) else 0


@_pattern("CDL_IDENTICAL3CROWS", 3, ("ShadowVeryShort", 2), ("ShadowVeryShort", 1), ("ShadowVeryShort", 0), ("Equal", 2), ("Equal", 1))
def _identical_three_crows(b, i, a):
    o, c = b.o, b.c
    return -100 if (b.color(i - 2) == -1 and b.ls(i - 2) < a("ShadowVeryShort", 2)
                    and b.color(i - 1) == -1 and b.ls(i - 1) < a("ShadowVeryShort", 1)
                    and b.color(i) == -1 and b.ls(i) < a("ShadowVeryShort", 0)
                    and c[i - 2] > c[i - 1] > c[i]
                    and _within(o[i - 1], c[i - 2], a("Equal", 2)) and _within(o[i], c[i - 1], a("Equal", 1))) else 0


@_pattern("CDL_ABANDONEDBABY", 3, ("BodyLong", 2), ("BodyDoji", 1), ("BodyShort", 0))
def _abandoned_baby(b, i, a):
    p = PENETRATION["CDL_ABANDONEDBABY"]
    c = b.c
    if (b.rb(i - 2) > a("BodyLong", 2) and b.rb(i - 1) <= a("BodyDoji", 1) and b.rb(i) > a("BodyShort", 0) and (
            (b.color(i - 2) == 1 and b.color(i) == -1 and c[i] < c[i - 2] - b.rb(i - 2) * p and b.l[i - 1] > b.h[i - 2] and b.h[i] < b.l[i - 1])
            or (b.color(i - 2) == -1 and b.color(i) == 1 and c[i] > c[i - 2] + b.rb(i - 2) * p and b.h[i - 1] < b.l[i - 2] and b.l[i] > b.h[i - 1]))):
        return b.color(i) * 100
    return 0


@_pattern("CDL_ADVANCEBLOCK", 3, ("ShadowShort", 2), ("ShadowShort", 1), ("ShadowShort", 0), ("ShadowLong", 0),
          ("Near", 2), ("Near", 1), ("Far", 2), ("Far", 1), ("BodyLong", 2))
def _advance_block(b, i, a):
    o, c = b.o, b.c
    if not (b.color(i - 2) == 1 and b.color(i - 1) == 1 and b.color(i) == 1 and c[i] > c[i - 1] > c[i - 2]
            and o[i - 1] > o[i - 2] and o[i - 1] <= c[i - 2] + a("Near", 2)
            and o[i] > o[i - 1] and o[i] <= c[i - 1] + a("Near", 1)
            and b.rb(i - 2) > a("BodyLong", 2) and b.us(i - 2) < a("ShadowShort", 2)):
        return 0
    blocked = ((b.rb(i - 1) < b.rb(i - 2) - a("Far", 2) and b.rb(i) < b.rb(i - 1) + a("Near", 1))
               or b.rb(i) < b.rb(i - 1) - a("Far", 1)
               or (b.rb(i) < b.rb(i - 1) < b.rb(i - 2) and (b.us(i) > a("ShadowShort", 0) or b.us(i - 1) > a("ShadowShort", 1)))
               or (b.rb(i) < b.rb(i - 1) and b.us(i) > a("ShadowLong", 0)))
    return -100 if blocked else 0


def _star(b, i, a, *, doji: bool, bullish: bool, code: str) -> int:
    p = PENETRATION[code]
    second = b.rb(i - 1) <= (a("BodyDoji", 1) if doji else a("BodyShort", 1))
    first_color, gap = (-1, b.gap_down(i - 1, i - 2)) if bullish else (1, b.gap_up(i - 1, i - 2))
    third = b.c[i] > b.c[i - 2] + b.rb(i - 2) * p if bullish else b.c[i] < b.c[i - 2] - b.rb(i - 2) * p
    if (b.rb(i - 2) > a("BodyLong", 2) and b.color(i - 2) == first_color and second and gap
            and b.rb(i) > a("BodyShort", 0) and b.color(i) == -first_color and third):
        return 100 if bullish else -100
    return 0


@_pattern("CDL_EVENINGDOJISTAR", 3, ("BodyLong", 2), ("BodyDoji", 1), ("BodyShort", 0))
def _evening_doji_star(b, i, a):
    return _star(b, i, a, doji=True, bullish=False, code="CDL_EVENINGDOJISTAR")


@_pattern("CDL_EVENINGSTAR", 3, ("BodyLong", 2), ("BodyShort", 1), ("BodyShort", 0))
def _evening_star(b, i, a):
    return _star(b, i, a, doji=False, bullish=False, code="CDL_EVENINGSTAR")


@_pattern("CDL_MORNINGDOJISTAR", 3, ("BodyLong", 2), ("BodyDoji", 1), ("BodyShort", 0))
def _morning_doji_star(b, i, a):
    return _star(b, i, a, doji=True, bullish=True, code="CDL_MORNINGDOJISTAR")


@_pattern("CDL_MORNINGSTAR", 3, ("BodyLong", 2), ("BodyShort", 1), ("BodyShort", 0))
def _morning_star(b, i, a):
    return _star(b, i, a, doji=False, bullish=True, code="CDL_MORNINGSTAR")


@_pattern("CDL_GAPSIDESIDEWHITE", 3, ("Near", 1), ("Equal", 1))
def _gap_side_side_white(b, i, a):
    up = b.gap_up(i - 1, i - 2) and b.gap_up(i, i - 2)
    down = b.gap_down(i - 1, i - 2) and b.gap_down(i, i - 2)
    if ((up or down) and b.color(i - 1) == 1 and b.color(i) == 1
            and _within(b.rb(i), b.rb(i - 1), a("Near", 1)) and _within(b.o[i], b.o[i - 1], a("Equal", 1))):
        return 100 if b.gap_up(i - 1, i - 2) else -100
    return 0


@_pattern("CDL_STALLEDPATTERN", 3, ("BodyLong", 2), ("BodyLong", 1), ("BodyShort", 0), ("ShadowVeryShort", 1), ("Near", 2), ("Near", 1))
def _stalled(b, i, a):
    o, c = b.o, b.c
    return -100 if (b.color(i - 2) == 1 and b.color(i - 1) == 1 and b.color(i) == 1 and c[i] > c[i - 1] > c[i - 2]
                    and b.rb(i - 2) > a("BodyLong", 2) and b.rb(i - 1) > a("BodyLong", 1) and b.us(i - 1) < a("ShadowVeryShort", 1)
                    and o[i - 1] > o[i - 2] and o[i - 1] <= c[i - 2] + a("Near", 2)
                    and b.rb(i) < a("BodyShort", 0) and o[i] >= c[i - 1] - b.rb(i) - a("Near", 1)) else 0


@_pattern("CDL_STICKSANDWICH", 3, ("Equal", 2))
def _stick_sandwich(b, i, a):
    return 100 if (b.color(i - 2) == -1 and b.color(i - 1) == 1 and b.color(i) == -1 and b.l[i - 1] > b.c[i - 2]
                   and _within(b.c[i], b.c[i - 2], a("Equal", 2))) else 0


@_pattern("CDL_TASUKIGAP", 3, ("Near", 1))
def _tasuki_gap(b, i, a):
    o, c = b.o, b.c
    same_size = abs(b.rb(i - 1) - b.rb(i)) < a("Near", 1)
    if ((b.gap_up(i - 1, i - 2) and b.color(i - 1) == 1 and b.color(i) == -1 and o[i - 1] < o[i] < c[i - 1]
         and c[i] < o[i - 1] and c[i] > max(c[i - 2], o[i - 2]) and same_size)
            or (b.gap_down(i - 1, i - 2) and b.color(i - 1) == -1 and b.color(i) == 1 and c[i - 1] < o[i] < o[i - 1]
                and c[i] > o[i - 1] and c[i] < min(c[i - 2], o[i - 2]) and same_size)):
        return b.color(i - 1) * 100
    return 0


@_pattern("CDL_TRISTAR", 3, ("BodyDoji", 2))
def _tristar(b, i, a):
    # All three dojis are judged against the first candle's average.
    doji = a("BodyDoji", 2)
    if not (b.rb(i - 2) <= doji and b.rb(i - 1) <= doji and b.rb(i) <= doji):
        return 0
    out = 0
    if b.gap_up(i - 1, i - 2) and max(b.o[i], b.c[i]) < max(b.o[i - 1], b.c[i - 1]):
        out = -100
    if b.gap_down(i - 1, i - 2) and min(b.o[i], b.c[i]) > min(b.o[i - 1], b.c[i - 1]):
        out = 100
    return out


@_pattern("CDL_UNIQUE3RIVER", 3, ("BodyLong", 2), ("BodyShort", 0))
def _unique_three_river(b, i, a):
    o, c = b.o, b.c
    return 100 if (b.rb(i - 2) > a("BodyLong", 2) and b.color(i - 2) == -1 and b.color(i - 1) == -1
                   and c[i - 1] > c[i - 2] and o[i - 1] <= o[i - 2] and b.l[i - 1] < b.l[i - 2]
                   and b.rb(i) < a("BodyShort", 0) and b.color(i) == 1 and o[i] > b.l[i - 1]) else 0


@_pattern("CDL_UPSIDEGAP2CROWS", 3, ("BodyLong", 2), ("BodyShort", 1))
def _upside_gap_two_crows(b, i, a):
    o, c = b.o, b.c
    return -100 if (b.color(i - 2) == 1 and b.rb(i - 2) > a("BodyLong", 2) and b.color(i - 1) == -1 and b.rb(i - 1) <= a("BodyShort", 1)
                    and b.gap_up(i - 1, i - 2) and b.color(i) == -1 and o[i] > o[i - 1] and c[i] < c[i - 1] and c[i] > c[i - 2]) else 0


@_pattern("CDL_XSIDEGAP3METHODS", 3)
def _x_side_gap_three_methods(b, i, a):
    o, c = b.o, b.c
    if (b.color(i - 2) == b.color(i - 1) and b.color(i - 1) == -b.color(i)
            and min(c[i - 1], o[i - 1]) < o[i] < max(c[i - 1], o[i - 1]) and min(c[i - 2], o[i - 2]) < c[i] < max(c[i - 2], o[i - 2])
            and ((b.color(i - 2) == 1 and b.gap_up(i - 1, i - 2)) or (b.color(i - 2) == -1 and b.gap_down(i - 1, i - 2)))):
        return b.color(i - 2) * 100
    return 0


# ----------------------------------------------------------------------- four and five candles


@_pattern("CDL_3LINESTRIKE", 4, ("Near", 3), ("Near", 2))
def _three_line_strike(b, i, a):
    o, c = b.o, b.c
    if not (b.color(i - 3) == b.color(i - 2) == b.color(i - 1) and b.color(i) == -b.color(i - 1)
            and min(o[i - 3], c[i - 3]) - a("Near", 3) <= o[i - 2] <= max(o[i - 3], c[i - 3]) + a("Near", 3)
            and min(o[i - 2], c[i - 2]) - a("Near", 2) <= o[i - 1] <= max(o[i - 2], c[i - 2]) + a("Near", 2)):
        return 0
    if ((b.color(i - 1) == 1 and c[i - 1] > c[i - 2] > c[i - 3] and o[i] > c[i - 1] and c[i] < o[i - 3])
            or (b.color(i - 1) == -1 and c[i - 1] < c[i - 2] < c[i - 3] and o[i] < c[i - 1] and c[i] > o[i - 3])):
        return b.color(i - 1) * 100
    return 0


@_pattern("CDL_CONCEALBABYSWALL", 4, ("ShadowVeryShort", 3), ("ShadowVeryShort", 2), ("ShadowVeryShort", 1))
def _concealing_baby_swallow(b, i, a):
    return 100 if (b.color(i - 3) == -1 and b.color(i - 2) == -1 and b.color(i - 1) == -1 and b.color(i) == -1
                   and b.ls(i - 3) < a("ShadowVeryShort", 3) and b.us(i - 3) < a("ShadowVeryShort", 3)
                   and b.ls(i - 2) < a("ShadowVeryShort", 2) and b.us(i - 2) < a("ShadowVeryShort", 2)
                   and b.gap_down(i - 1, i - 2) and b.us(i - 1) > a("ShadowVeryShort", 1) and b.h[i - 1] > b.c[i - 2]
                   and b.h[i] > b.h[i - 1] and b.l[i] < b.l[i - 1]) else 0


@_pattern("CDL_BREAKAWAY", 5, ("BodyLong", 4))
def _breakaway(b, i, a):
    o, h, l, c = b.o, b.h, b.l, b.c
    if not (b.rb(i - 4) > a("BodyLong", 4) and b.color(i - 4) == b.color(i - 3) == b.color(i - 1) and b.color(i - 1) == -b.color(i)):
        return 0
    if ((b.color(i - 4) == -1 and b.gap_down(i - 3, i - 4) and h[i - 2] < h[i - 3] and l[i - 2] < l[i - 3]
         and h[i - 1] < h[i - 2] and l[i - 1] < l[i - 2] and o[i - 3] < c[i] < c[i - 4])
            or (b.color(i - 4) == 1 and b.gap_up(i - 3, i - 4) and h[i - 2] > h[i - 3] and l[i - 2] > l[i - 3]
                and h[i - 1] > h[i - 2] and l[i - 1] > l[i - 2] and c[i - 4] < c[i] < o[i - 3])):
        return b.color(i) * 100
    return 0


@_pattern("CDL_LADDERBOTTOM", 5, ("ShadowVeryShort", 1))
def _ladder_bottom(b, i, a):
    o, c = b.o, b.c
    return 100 if (b.color(i - 4) == -1 and b.color(i - 3) == -1 and b.color(i - 2) == -1
                   and o[i - 4] > o[i - 3] > o[i - 2] and c[i - 4] > c[i - 3] > c[i - 2]
                   and b.color(i - 1) == -1 and b.us(i - 1) > a("ShadowVeryShort", 1)
                   and b.color(i) == 1 and o[i] > o[i - 1] and c[i] > b.h[i - 1]) else 0


@_pattern("CDL_MATHOLD", 5, ("BodyLong", 4), ("BodyShort", 3), ("BodyShort", 2), ("BodyShort", 1))
def _mat_hold(b, i, a):
    p = PENETRATION["CDL_MATHOLD"]
    o, c = b.o, b.c
    floor_ = c[i - 4] - b.rb(i - 4) * p
    return 100 if (b.rb(i - 4) > a("BodyLong", 4) and b.rb(i - 3) < a("BodyShort", 3) and b.rb(i - 2) < a("BodyShort", 2)
                   and b.rb(i - 1) < a("BodyShort", 1) and b.color(i - 4) == 1 and b.color(i - 3) == -1 and b.color(i) == 1
                   and b.gap_up(i - 3, i - 4)
                   and floor_ < min(o[i - 2], c[i - 2]) < c[i - 4] and floor_ < min(o[i - 1], c[i - 1]) < c[i - 4]
                   and max(c[i - 2], o[i - 2]) < o[i - 3] and max(c[i - 1], o[i - 1]) < max(c[i - 2], o[i - 2])
                   and o[i] > c[i - 1] and c[i] > max(b.h[i - 3], b.h[i - 2], b.h[i - 1])) else 0


@_pattern("CDL_RISEFALL3METHODS", 5, ("BodyLong", 4), ("BodyShort", 3), ("BodyShort", 2), ("BodyShort", 1), ("BodyLong", 0))
def _rise_fall_three_methods(b, i, a):
    o, h, l, c = b.o, b.h, b.l, b.c
    s = b.color(i - 4)
    if not (b.rb(i - 4) > a("BodyLong", 4) and b.rb(i - 3) < a("BodyShort", 3) and b.rb(i - 2) < a("BodyShort", 2)
            and b.rb(i - 1) < a("BodyShort", 1) and b.rb(i) > a("BodyLong", 0)
            and s == -b.color(i - 3) and b.color(i - 3) == b.color(i - 2) == b.color(i - 1) and b.color(i - 1) == -b.color(i)):
        return 0
    held = all(min(o[j], c[j]) < h[i - 4] and max(o[j], c[j]) > l[i - 4] for j in (i - 3, i - 2, i - 1))
    if (held and c[i - 2] * s < c[i - 3] * s and c[i - 1] * s < c[i - 2] * s
            and o[i] * s > c[i - 1] * s and c[i] * s > c[i - 4] * s):
        return 100 * s
    return 0


# ----------------------------------------------------------------------- hikkake (stateful)


def _hikkake(b: _Bars, modified: bool) -> list[float]:
    """Inside bar then a false break (``±100``); ``±200`` when, within three bars, the close
    breaks the inside bar the other way. The modified form needs two nested inside bars and the
    middle bar's close near its low (bullish) or high (bearish)."""
    near_lookback = SETTINGS["Near"][1]
    start = max(1, near_lookback) + 5 if modified else 5
    out = [0.0] * b.n
    if b.n <= start:
        return out
    near = b.averages("Near", start - 3, 2) if modified else None
    h, l, c = b.h, b.l, b.c
    pattern_index, result = 0, 0
    for i in range(start - 3, b.n):
        if modified:
            hit = (h[i - 2] < h[i - 3] and l[i - 2] > l[i - 3] and h[i - 1] < h[i - 2] and l[i - 1] > l[i - 2] and (
                (h[i] < h[i - 1] and l[i] < l[i - 1] and c[i - 2] <= l[i - 2] + near[i])
                or (h[i] > h[i - 1] and l[i] > l[i - 1] and c[i - 2] >= h[i - 2] - near[i])))
        else:
            hit = (h[i - 1] < h[i - 2] and l[i - 1] > l[i - 2]
                   and ((h[i] < h[i - 1] and l[i] < l[i - 1]) or (h[i] > h[i - 1] and l[i] > l[i - 1])))
        value = 0
        if hit:
            result = 100 if h[i] < h[i - 1] else -100
            pattern_index = i
            value = result
        elif i <= pattern_index + 3 and ((result > 0 and c[i] > h[pattern_index - 1]) or (result < 0 and c[i] < l[pattern_index - 1])):
            value = result + (100 if result > 0 else -100)
            pattern_index = 0
        if i >= start:
            out[i] = float(value)
    return out


# ----------------------------------------------------------------------- public API


def lookback(code: str) -> int:
    if code in ("CDL_HIKKAKE", "CDL_HIKKAKEMOD"):
        return max(1, SETTINGS["Near"][1]) + 5 if code == "CDL_HIKKAKEMOD" else 5
    return PATTERNS[code][0]


CODES: tuple[str, ...] = tuple(sorted([*PATTERNS, "CDL_HIKKAKE", "CDL_HIKKAKEMOD"]))


def pattern(code: str, bars: Any) -> list[float]:
    b = bars if isinstance(bars, _Bars) else _Bars(bars)
    if code == "CDL_HIKKAKE":
        return _hikkake(b, False)
    if code == "CDL_HIKKAKEMOD":
        return _hikkake(b, True)
    start, uses, rule = PATTERNS[code]
    out = [0.0] * b.n
    if b.n <= start:
        return out
    averages = {(name, k): b.averages(name, start, k) for name, k in uses}
    for i in range(start, b.n):
        out[i] = float(rule(b, i, lambda name, k: averages[name, k][i]))
    return out


def scan(bars: Any) -> dict[str, list[float]]:
    """All 61 patterns, keyed ``CDL_*`` in alphabetical order."""
    b = _Bars(bars)
    return {code: pattern(code, b) for code in CODES}
