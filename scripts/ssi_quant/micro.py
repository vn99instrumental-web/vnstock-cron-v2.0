"""Market microstructure from matched trades (tape), standard library only (ADR-035).

Definitions: foundation/quant/spec/micro.md. Ticks are dicts with ``time`` (ISO-8601 with
offset, or ``datetime``), ``price``, ``volume`` and optionally ``match_type`` (``Buy``/``Sell``,
the aggressor side reported by the source).

- ``classify``: aggressor sign per tick, +1 buy / −1 sell / 0 unknown. ``auto`` reads
  ``match_type`` when every tick has one, otherwise the tick rule.
- ``bars``: time, volume or tick bars with OHLC, volume, value, VWAP, trade count and the
  buy/sell split. Volume bars split a trade that crosses the bar size between bars.
- ``cvd``: cumulative signed volume, restarting each day.
- ``vpin``: mean order imbalance |buy − sell| / volume over the last ``window`` bars.
- ``realized``: realized variance, bipower variation and the jump part per day.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Any, Iterable, Sequence

BUY, SELL = 1.0, -1.0
SIDES = {"buy": BUY, "b": BUY, "sell": SELL, "s": SELL}
TRADING_DAYS = 252


def _time(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))


def _ticks(ticks: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for row in ticks:
        out.append({
            "time": _time(row["time"]), "price": float(row["price"]), "volume": float(row["volume"]),
            "match_type": row.get("match_type"),
        })
    return out


def tick_rule(prices: Sequence[float]) -> list[float]:
    """Sign of the last non-zero price change; 0 until the price first moves."""
    out, sign = [], 0.0
    for i, price in enumerate(prices):
        if i:
            change = price - prices[i - 1]
            if change > 0:
                sign = BUY
            elif change < 0:
                sign = SELL
        out.append(sign)
    return out


def classify(ticks: Iterable[dict[str, Any]], method: str = "auto") -> list[float]:
    rows = _ticks(ticks)
    sides = [SIDES.get(str(row["match_type"] or "").strip().lower()) for row in rows]
    if method == "auto" and rows and all(side is not None for side in sides):
        return [float(side) for side in sides]  # type: ignore[arg-type]
    if method in ("auto", "tick_rule"):
        return tick_rule([row["price"] for row in rows])
    raise ValueError(f"SSI_QUANT_MICRO_METHOD:{method}")


def _floor(moment: datetime, minutes: int) -> datetime:
    midnight = moment.replace(hour=0, minute=0, second=0, microsecond=0)
    elapsed = int((moment - midnight).total_seconds() // 60)
    return midnight + timedelta(minutes=elapsed - elapsed % minutes)


def _new_bar(start: datetime) -> dict[str, Any]:
    return {
        "start": start, "open": None, "high": -math.inf, "low": math.inf, "close": None,
        "volume": 0.0, "value": 0.0, "trades": 0, "buy_volume": 0.0, "sell_volume": 0.0, "end_time": None,
    }


def _add(bar: dict[str, Any], tick: dict[str, Any], volume: float, sign: float, *, new_trade: bool) -> None:
    price = tick["price"]
    if bar["open"] is None:
        bar["open"] = price
    bar["high"], bar["low"], bar["close"] = max(bar["high"], price), min(bar["low"], price), price
    bar["volume"] += volume
    bar["value"] += price * volume
    if new_trade:
        bar["trades"] += 1
    if sign > 0:
        bar["buy_volume"] += volume
    elif sign < 0:
        bar["sell_volume"] += volume
    bar["end_time"] = tick["time"]


def _finish(bar: dict[str, Any], *, complete: bool | None = None, oversize: bool | None = None) -> dict[str, Any]:
    out = {
        "time": bar["start"], "open": bar["open"], "high": bar["high"], "low": bar["low"], "close": bar["close"],
        "volume": bar["volume"], "value": bar["value"],
        "vwap": bar["value"] / bar["volume"] if bar["volume"] else None,
        "trades": float(bar["trades"]), "buy_volume": bar["buy_volume"], "sell_volume": bar["sell_volume"],
        "end_time": bar["end_time"],
    }
    if complete is not None:
        out["complete"] = complete
        out["oversize"] = bool(oversize)
    return out


def bars(ticks: Iterable[dict[str, Any]], by: str = "time", size: Any = "5min", method: str = "auto") -> list[dict[str, Any]]:
    rows = _ticks(ticks)
    signs = classify(rows, method)
    if by == "time":
        text = str(size).strip().lower()
        if not text.endswith("min"):
            raise ValueError(f"SSI_QUANT_MICRO_SIZE:{size}")
        minutes = int(text[:-3])
        out: list[dict[str, Any]] = []
        current: dict[str, Any] | None = None
        for tick, sign in zip(rows, signs):
            start = _floor(tick["time"], minutes)
            if current is None or start != current["start"]:
                if current is not None:
                    out.append(_finish(current))
                current = _new_bar(start)
            _add(current, tick, tick["volume"], sign, new_trade=True)
        if current is not None:
            out.append(_finish(current))
        return out
    if by == "tick":
        count = int(size)
        out = []
        for first in range(0, len(rows), count):
            chunk = list(zip(rows[first:first + count], signs[first:first + count]))
            bar = _new_bar(chunk[0][0]["time"])
            for tick, sign in chunk:
                _add(bar, tick, tick["volume"], sign, new_trade=True)
            out.append(_finish(bar, complete=len(chunk) == count, oversize=False))
        return out
    if by == "volume":
        target = float(size)
        out = []
        bar: dict[str, Any] | None = None
        for tick, sign in zip(rows, signs):
            left, first_part = tick["volume"], True
            while left > 0:
                if bar is None:
                    bar = _new_bar(tick["time"])
                take = min(left, target - bar["volume"])
                _add(bar, tick, take, sign, new_trade=first_part or bar["trades"] == 0)
                first_part = False
                left -= take
                if bar["volume"] >= target:
                    out.append(_finish(bar, complete=True, oversize=False))
                    bar = None
        if bar is not None:
            out.append(_finish(bar, complete=False, oversize=False))
        return out
    raise ValueError(f"SSI_QUANT_MICRO_BY:{by}")


def cvd(ticks: Iterable[dict[str, Any]], anchor: str = "D", method: str = "auto") -> list[float]:
    """Cumulative (buy − sell) volume, restarting at each calendar day of the tick time."""
    if anchor != "D":
        raise ValueError(f"SSI_QUANT_MICRO_ANCHOR:{anchor}")
    rows = _ticks(ticks)
    signs = classify(rows, method)
    out, total, day = [], 0.0, None
    for tick, sign in zip(rows, signs):
        if tick["time"].date() != day:
            day, total = tick["time"].date(), 0.0
        total += sign * tick["volume"]
        out.append(total)
    return out


def vpin(volume_bars: Sequence[dict[str, Any]], window: int = 50) -> list[float | None]:
    """Σ|buy − sell| / Σ volume over the last ``window`` bars (None before ``window`` bars)."""
    out: list[float | None] = []
    for i in range(len(volume_bars)):
        if i + 1 < window:
            out.append(None)
            continue
        chunk = volume_bars[i + 1 - window:i + 1]
        total = math.fsum(float(bar["volume"]) for bar in chunk)
        imbalance = math.fsum(abs(float(bar["buy_volume"]) - float(bar["sell_volume"])) for bar in chunk)
        out.append(imbalance / total if total else None)
    return out


def realized(closes: Sequence[tuple[Any, float]], anchor: str = "D", periods: int = TRADING_DAYS) -> list[dict[str, Any]]:
    """Per day from intraday closes ``(time, close)``: log returns within the day only.

    rv = Σ r², bv = (π/2)·Σ|r_t||r_{t−1}| (no n/(n−1) factor), jump = max(rv − bv, 0), jump_share = jump/rv,
    rvol = √rv, rvol_annual = rvol·√periods, n = number of returns."""
    if anchor != "D":
        raise ValueError(f"SSI_QUANT_MICRO_ANCHOR:{anchor}")
    days: dict[Any, list[float]] = {}
    for moment, close in closes:
        days.setdefault(_time(moment).date(), []).append(float(close))
    out = []
    for day, prices in days.items():
        r = [math.log(prices[i] / prices[i - 1]) for i in range(1, len(prices))]
        n = len(r)
        rv = math.fsum(x * x for x in r)
        bv = math.pi / 2 * math.fsum(abs(r[i]) * abs(r[i - 1]) for i in range(1, n)) if n > 1 else None
        jump = max(rv - bv, 0.0) if bv is not None else None
        out.append({
            "date": day, "rv": rv, "bv": bv, "jump": jump,
            "jump_share": jump / rv if jump is not None and rv else None,
            "rvol": math.sqrt(rv), "rvol_annual": math.sqrt(rv) * math.sqrt(periods), "n": float(n),
        })
    return out
