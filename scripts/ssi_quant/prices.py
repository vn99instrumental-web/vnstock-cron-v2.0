"""Corporate-action price adjustment for SSI, standard library only (ADR-035).

Definitions: ``foundation/quant/spec/prices.md``. SSI's raw sessions carry
the exchange's reference price, so every ex-right day can be checked twice:

* the **event factor**, from the announced terms (cash per share, bonus or
  stock-dividend ratio, rights ratio and subscription price):
  ``(P - cash + rights * rights_price) / (P * (1 + stock + rights))``, with
  ``P`` the last close before the ex-right day;
* the **exchange factor**, ``reference price on the ex-right day / P``.

``basis`` picks which one adjusts the history (the other one is the
fallback when the first cannot be computed); ``status`` says whether the two
agree. ``mode="full"`` adjusts for every event; ``mode="split"`` keeps cash
dividends out, so only changes in the number of shares move the history.

Every price column of a session before an ex-right day is multiplied by the
product of the factors of all later ex-right days. Volume is left as traded.
"""
from __future__ import annotations

import datetime as _dt
from typing import Any, Iterable, Mapping

PRICE_COLUMNS = ("reference_price", "ceiling_price", "floor_price", "open", "high", "low", "close")
MODES = ("full", "split")
BASES = ("event", "exchange")

# The exchange rounds reference prices to the price step (10-100 dong), so the
# two factors agree only up to that rounding. 0.5% covers a 100-dong step on
# a 20,000-dong share.
CONFIRM_TOLERANCE = 0.005

# Event codes and issue types read from SSI's corporate-action feed.
CASH_CODES = frozenset({"DIV"})
STOCK_ISSUE_TYPES = frozenset({"bonus_share", "stock_dividend", "share_dividend"})
RIGHTS_ISSUE_TYPES = frozenset({"rights", "rights_issue"})

FACTOR_COLUMNS = (
    "date", "ex_date", "kinds", "cash", "stock", "rights", "rights_price", "rights_price_source",
    "prev_close", "exchange_factor", "witness", "factor", "status",
)


def _day(value: Any) -> str:
    if isinstance(value, (_dt.date, _dt.datetime)):
        return value.isoformat()[:10]
    return str(value)[:10]


def _number(value: Any) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number else None


def classify(event: Mapping[str, Any]) -> dict[str, Any] | None:
    """One event's terms: ``{"kind", "cash", "stock", "rights", "rights_price"}``.

    ``None`` for an event that does not change the price (e.g. a meeting).
    """
    code = str(event.get("event_code") or "").upper()
    issue = str(event.get("issue_type") or "").lower()
    ratio = _number(event.get("exercise_ratio")) or 0.0
    value = _number(event.get("value_per_share"))
    if code in CASH_CODES and value:
        return {"kind": "cash", "cash": value, "stock": 0.0, "rights": 0.0, "rights_price": None}
    if issue in STOCK_ISSUE_TYPES and ratio:
        return {"kind": "stock", "cash": 0.0, "stock": ratio, "rights": 0.0, "rights_price": None}
    if issue in RIGHTS_ISSUE_TYPES and ratio:
        return {"kind": "rights", "cash": 0.0, "stock": 0.0, "rights": ratio, "rights_price": value}
    return None


def _event_factor(prev_close: float, cash: float, stock: float, rights: float, rights_price: float | None) -> float | None:
    if rights and rights_price is None:
        return None
    denominator = prev_close * (1.0 + stock + rights)
    if denominator <= 0:
        return None
    return (prev_close - cash + rights * (rights_price or 0.0)) / denominator


def factors(sessions: Iterable[Mapping[str, Any]], events: Iterable[Mapping[str, Any]], *, mode: str = "full", basis: str = "event") -> list[dict[str, Any]]:
    """One row per ex-right day that falls on or before the last session."""
    if mode not in MODES or basis not in BASES:
        raise ValueError(f"mode must be one of {MODES} and basis one of {BASES}")
    rows = sorted(({**s, "_day": _day(s.get("trading_date"))} for s in sessions), key=lambda s: s["_day"])
    days = [s["_day"] for s in rows]
    grouped: dict[str, list[dict[str, Any]]] = {}
    for event in events:
        terms = classify(event)
        if terms is not None:
            grouped.setdefault(_day(event.get("exright_date")), []).append(terms)
    out: list[dict[str, Any]] = []
    for ex_date in sorted(grouped):
        at = next((i for i, day in enumerate(days) if day >= ex_date), None)
        if at is None or at == 0:
            continue  # after the last session, or nothing before it to adjust
        terms = grouped[ex_date]
        cash = sum(t["cash"] for t in terms)
        stock = sum(t["stock"] for t in terms)
        rights = sum(t["rights"] for t in terms)
        prices = [t["rights_price"] for t in terms if t["rights"]]
        rights_price = prices[0] if prices and all(p is not None for p in prices) else None
        prev_close = _number(rows[at - 1].get("close"))
        reference = _number(rows[at].get("reference_price"))
        exchange = reference / prev_close if reference and prev_close else None
        event = _event_factor(prev_close, cash, stock, rights, rights_price) if prev_close else None
        if event is not None and exchange is not None:
            status = "confirmed" if abs(event - exchange) <= CONFIRM_TOLERANCE * event else "conflict"
        elif exchange is not None:
            status = "exchange_only"
        else:
            status = "event_only" if event is not None else "unknown"
        chosen = (event if event is not None else exchange) if basis == "event" else (exchange if exchange is not None else event)
        if chosen is not None and mode == "split" and cash:
            # Add the cash back: the reference price would have been higher by
            # cash / (1 + stock + rights), so the factor by that over P.
            chosen += cash / (prev_close * (1.0 + stock + rights))
        out.append({
            "date": days[at], "ex_date": ex_date,
            "kinds": "+".join(sorted({t["kind"] for t in terms})),
            "cash": cash, "stock": stock, "rights": rights,
            "rights_price": rights_price, "rights_price_source": "event" if rights_price is not None else "",
            "prev_close": prev_close, "exchange_factor": exchange,
            "witness": "reference" if exchange is not None else "",
            "factor": chosen if chosen is not None else 1.0,
            "status": status,
        })
    return out


def adjust(sessions: Iterable[Mapping[str, Any]], events: Iterable[Mapping[str, Any]], *, mode: str = "full", basis: str = "event") -> list[dict[str, Any]]:
    """Sessions in date order with the price columns adjusted to today's basis."""
    rows = sorted((dict(s) for s in sessions), key=lambda s: _day(s.get("trading_date")))
    table = factors(rows, events, mode=mode, basis=basis)
    for row in rows:
        day = _day(row.get("trading_date"))
        scale = 1.0
        for item in table:
            if day < item["date"]:
                scale *= item["factor"]
        if scale != 1.0:
            for column in PRICE_COLUMNS:
                value = _number(row.get(column))
                if value is not None:
                    row[column] = value * scale
    return rows
