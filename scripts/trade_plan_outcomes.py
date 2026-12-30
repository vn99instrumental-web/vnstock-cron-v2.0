"""E15.11 (ADR-074): how each SSI profile's buy plan did on its real daily-last BUY rows.

The Analysis tab of ADR-033 counts hits within 16 calendar days of the signal-date close and does
not check a resting order. This module walks every daily-last BUY or STRONG BUY with the rules of a
plan instead, on the same SSI release bars:

* **buy** at the signal-date close; or, when the row's own plan says ``wait``, with a limit order at
  the row's ``entry`` for the next session: filled at ``min(open, limit)`` when the low reaches it,
  otherwise bought at that session's close (the rule of ADR-060);
* **sell** only from the second session after the buy (T+2). Half goes at TP1; from the next
  session the stop of the other half is the buy price; the other half goes at TP2. After
  ``max_sessions`` sessions what is left is sold at that session's close. A stop fills at
  ``min(open, stop)``, a target at ``max(open, target)``; a bar that reaches both counts the stop;
* **costs** are the round trip of ``config/paper_portfolio.json``. The **benchmark** is the
  equal-weight universe from the signal-date close to the close of each exit, so every policy
  starts from the same decision.

Each signal is measured under several policies: the profile's own plan, buying at once with the
same levels, buying at once with the old v4 levels (1.5 / 2 / 3 ATR) or with the v5.0 levels, and
holding ``max_sessions`` sessions with no stop and no target. A trade that has not reached its end
is marked to the latest close (``open``), net of the same costs, so partial results can be read
before ``MIN_CLOSED`` trades have closed; the summaries keep closed and open trades apart.

The numbers are official only here: the web shows them and computes none (CLAUDE.md rule 3).
The module never opens files, so the pipeline and the tests feed it the same way.
"""
from __future__ import annotations

import math
from statistics import median
from typing import Any, Iterable

try:  # package import in the pipeline, plain import when run as a script
    from scripts.signal_outcome_analysis import BUY_DECISIONS, BarCache, daily_last
    from scripts.ssi_v5_scoring import on_step
except ImportError:  # pragma: no cover
    from signal_outcome_analysis import BUY_DECISIONS, BarCache, daily_last  # type: ignore[no-redef]
    from ssi_v5_scoring import on_step  # type: ignore[no-redef]

SCHEMA_VERSION = 1
# Shares bought in one session can be sold from the second session after it.
SELL_FROM_SESSION = 2
# The levels every v4 row publishes (``scripts/ssi_raw_features.py``: stop, tp1, tp2), not rounded.
LEGACY_LEVELS = {"stop_atr": 1.5, "tp1_atr": 2.0, "tp2_atr": 3.0}
# TASKS E15.11: a reading needs at least this many closed trades; fewer are shown as a small sample.
MIN_CLOSED = 100
MAX_TRADES = 400
EXITS = ("sl", "tp1_be", "tp1_time", "tp2", "time")
FILLS = ("limit", "close", "market")


def _f(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _evidence(row: dict[str, Any], name: str) -> Any:
    evidence = row.get("indicator_evidence")
    if isinstance(evidence, dict) and evidence.get(name) is not None:
        return evidence.get(name)
    return row.get(name)


def _round(value: float | None, digits: int = 4) -> float | None:
    return None if value is None else round(value, digits)


def _rule_levels(rule: dict[str, Any]) -> dict[str, float]:
    return {name: float(rule[name]) for name in ("stop_atr", "tp1_atr", "tp2_atr")}


def policies(plan: dict[str, Any] | None, reference: dict[str, Any] | None,
             reference_profile: str | None = None) -> list[dict[str, Any]]:
    """The policies measured for one profile.

    ``plan`` is the profile's own ``trade_plan`` block (v5.0) or None (v4, which buys at the last
    price with the levels of ``LEGACY_LEVELS``). ``reference`` is the ``trade_plan`` of the profile
    ``reference_profile`` whose levels a v4 profile is compared with. With neither there is no
    session limit to use.
    """
    rule = plan or reference
    if not rule:
        return []
    sessions = int(float(rule["max_sessions"]))
    hold = {"key": "hold", "entry": "now", "levels": None, "levels_source": None,
            "rounded": False, "max_sessions": sessions}
    if plan:
        own = _rule_levels(plan)
        return [
            {"key": "plan", "entry": "plan", "levels": own, "levels_source": "trade_plan", "rounded": True,
             "max_sessions": sessions, "wait_atr": _f(plan.get("wait_atr"))},
            {"key": "now", "entry": "now", "levels": own, "levels_source": "trade_plan", "rounded": True,
             "max_sessions": sessions},
            {"key": "legacy", "entry": "now", "levels": dict(LEGACY_LEVELS), "levels_source": "v4",
             "rounded": False, "max_sessions": sessions},
            hold,
        ]
    measured = [{"key": "plan", "entry": "now", "levels": dict(LEGACY_LEVELS), "levels_source": "v4",
                 "rounded": False, "max_sessions": sessions}]
    if reference:
        measured.append({"key": "reference", "entry": "now", "levels": _rule_levels(reference),
                         "levels_source": "trade_plan", "levels_of": reference_profile, "rounded": True,
                         "max_sessions": sessions})
    return [*measured, hold]


class _Benchmark:
    """Equal-weight mean close-to-close return of the universe between two dates, in percent."""

    def __init__(self, bars: BarCache, symbols: Iterable[str]):
        self._closes: dict[str, dict[str, float]] = {}
        for symbol in symbols:
            for day, bar in bars(symbol):
                close = _f(bar.get("close"))
                if close and close > 0:
                    self._closes.setdefault(day, {})[symbol] = close
        self._cache: dict[tuple[str, str], float | None] = {}

    def __call__(self, start: str, end: str) -> float | None:
        key = (start, end)
        if key not in self._cache:
            first, last = self._closes.get(start, {}), self._closes.get(end, {})
            moves = [last[symbol] / first[symbol] - 1 for symbol in first if symbol in last]
            self._cache[key] = sum(moves) / len(moves) * 100 if moves else None
        return self._cache[key]


def _levels(policy: dict[str, Any], price: float, atr: float, exchange: Any) -> dict[str, float] | None:
    spec = policy["levels"]
    if spec is None:
        return None
    raw = {"stop": price - spec["stop_atr"] * atr, "tp1": price + spec["tp1_atr"] * atr,
           "tp2": price + spec["tp2_atr"] * atr}
    if not policy["rounded"]:
        return raw
    rounded = {name: on_step(value, exchange) for name, value in raw.items()}
    return None if any(value is None for value in rounded.values()) else rounded  # type: ignore[return-value]


def _bar(ordered: list[tuple[str, dict[str, Any]]], index: int) -> tuple[float, float, float, float] | None:
    bar = ordered[index][1]
    values = tuple(_f(bar.get(name)) for name in ("open", "high", "low", "close"))
    if any(value is None or value <= 0 for value in values):
        return None
    return values  # type: ignore[return-value]


def simulate(policy: dict[str, Any], row: dict[str, Any], ordered: list[tuple[str, dict[str, Any]]],
             index: int, atr: float, cost_pct: float, benchmark: _Benchmark) -> dict[str, Any]:
    """One signal under one policy; ``index`` is the signal-date bar in ``ordered``."""
    signal_date = ordered[index][0]
    exchange = row.get("exchange") or _evidence(row, "exchange")
    plan = row.get("trade_plan") if isinstance(row.get("trade_plan"), dict) else {}
    limit = _f(_evidence(row, "entry"))
    waits = policy["entry"] == "plan" and plan.get("action") == "wait" and limit is not None
    if waits:
        if index + 1 >= len(ordered):
            return {"status": "pending", "fill": None, "limit": _round(limit)}
        bar = _bar(ordered, index + 1)
        if bar is None:
            return {"status": "pending", "fill": None, "limit": _round(limit)}
        open_, _, low, close = bar
        buy_index = index + 1
        price, fill = (min(open_, limit), "limit") if low <= limit else (close, "close")
    else:
        bar = _bar(ordered, index)
        if bar is None:
            return {"status": "pending", "fill": None}
        buy_index, price, fill = index, bar[3], "market"

    levels = _levels(policy, price, atr, exchange)
    if policy["levels"] is not None and levels is None:
        return {"status": "pending", "fill": None}
    last = buy_index + policy["max_sessions"]
    sold: list[tuple[float, float, int]] = []  # (share, price, bar index)
    stop = levels["stop"] if levels else None
    half = False
    exit_reason: str | None = None
    for j in range(buy_index + SELL_FROM_SESSION, min(last, len(ordered) - 1) + 1):
        bar = _bar(ordered, j)
        if bar is None:
            continue
        open_, high, low, close = bar
        if levels is not None:
            if low <= stop:  # type: ignore[operator]
                sold.append((1.0 - 0.5 * half, min(open_, stop), j))  # type: ignore[type-var]
                exit_reason = "tp1_be" if half else "sl"
                break
            if not half:
                if high >= levels["tp1"]:
                    sold.append((0.5, max(open_, levels["tp1"]), j))
                    half = True
                    if high >= levels["tp2"]:
                        sold.append((0.5, max(open_, levels["tp2"]), j))
                        exit_reason = "tp2"
                        break
                    stop = price  # the other half: stop at the buy price from the next session
            elif high >= levels["tp2"]:
                sold.append((0.5, max(open_, levels["tp2"]), j))
                exit_reason = "tp2"
                break
        if j == last:
            sold.append((1.0 - 0.5 * half, close, j))
            exit_reason = "tp1_time" if half else "time"
            break

    held = sum(share for share, _, _ in sold)
    marks = list(sold)
    status = "closed" if exit_reason else "open"
    if status == "open":
        latest = _bar(ordered, len(ordered) - 1)
        mark_index = len(ordered) - 1
        if latest is None:
            return {"status": "pending", "fill": fill}
        marks.append((1.0 - held, latest[3], mark_index))
    gross = sum(share * (exit_price / price - 1) for share, exit_price, _ in marks) * 100
    net = gross - cost_pct
    bench_parts = [(share, benchmark(signal_date, ordered[at][0])) for share, _, at in marks]
    bench = None if any(value is None for _, value in bench_parts) else sum(share * value for share, value in bench_parts)  # type: ignore[misc]
    final = marks[-1][2]
    return {
        "status": status, "fill": fill, "buy_date": ordered[buy_index][0], "buy": _round(price),
        **({"limit": _round(limit)} if waits else {}),
        "stop": _round(levels["stop"]) if levels else None,
        "tp1": _round(levels["tp1"]) if levels else None,
        "tp2": _round(levels["tp2"]) if levels else None,
        "exit": exit_reason, "exit_date": ordered[final][0] if status == "closed" else None,
        "sessions": final - buy_index, "half_sold": half,
        "ret": _round(net), "excess": _round(None if bench is None else net - bench),
    }


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _day_t(trades: list[tuple[str, float]]) -> tuple[int, float | None]:
    """t of the mean excess across signal dates: same-day trades move together, so a date is one draw."""
    by_day: dict[str, list[float]] = {}
    for day, value in trades:
        by_day.setdefault(day, []).append(value)
    means = [sum(values) / len(values) for values in by_day.values()]
    if len(means) < 3:
        return len(means), None
    centre = sum(means) / len(means)
    spread = math.sqrt(sum((value - centre) ** 2 for value in means) / (len(means) - 1))
    return len(means), (round(centre / (spread / math.sqrt(len(means))), 2) if spread else None)


def summarize(outcomes: list[tuple[str, dict[str, Any]]]) -> dict[str, Any]:
    """Counts and means of one policy; ``outcomes`` pairs each signal date with its outcome."""
    closed = [(day, item) for day, item in outcomes if item["status"] == "closed"]
    still = [(day, item) for day, item in outcomes if item["status"] == "open"]
    measured = closed + still
    rets = [item["ret"] for _, item in closed if item["ret"] is not None]
    excess = [(day, item["excess"]) for day, item in closed if item["excess"] is not None]
    days, t_value = _day_t(excess)
    open_rets = [item["ret"] for _, item in still if item["ret"] is not None]
    open_excess = [item["excess"] for _, item in still if item["excess"] is not None]
    all_excess = [(day, item["excess"]) for day, item in measured if item["excess"] is not None]
    all_days, all_t = _day_t(all_excess)
    return {
        "signals": len(outcomes),
        "pending": sum(item["status"] == "pending" for _, item in outcomes),
        "open": len(still), "closed": len(closed),
        "fills": {name: sum(item.get("fill") == name for _, item in outcomes) for name in FILLS},
        "closed_ret": _round(_mean(rets)), "closed_median": _round(median(rets)) if rets else None,
        "closed_win_pct": _round(sum(value > 0 for value in rets) / len(rets) * 100, 2) if rets else None,
        "closed_excess": _round(_mean([value for _, value in excess])),
        "closed_days": days, "closed_excess_t": t_value,
        "closed_sessions": _round(_mean([float(item["sessions"]) for _, item in closed]), 2),
        "exits": {name: sum(item["exit"] == name for _, item in closed) for name in EXITS},
        "closed_sl_pct": _round(sum(item["exit"] == "sl" for _, item in closed) / len(closed) * 100, 2) if closed else None,
        "open_ret": _round(_mean(open_rets)), "open_excess": _round(_mean(open_excess)),
        "open_half_sold": sum(bool(item.get("half_sold")) for _, item in still),
        "all_ret": _round(_mean([item["ret"] for _, item in measured if item["ret"] is not None])),
        "all_excess": _round(_mean([value for _, value in all_excess])),
        "all_days": all_days, "all_excess_t": all_t,
        "enough_closed": len(closed) >= MIN_CLOSED,
    }


def build_plan_outcomes(
    rows: Iterable[dict[str, Any]], bars: BarCache, universe: Iterable[str], *, version: str,
    plan: dict[str, Any] | None, reference: dict[str, Any] | None, cost_pct: float, generated_at: str,
    reference_profile: str | None = None,
) -> dict[str, Any]:
    """The ``plan_outcomes`` block of one profile's analysis snapshot."""
    measured = policies(plan, reference, reference_profile)
    selected = [row for row in daily_last(row for row in rows if row.get("scoring_version") == version)
                if row.get("decision") in BUY_DECISIONS and row.get("symbol") and row.get("signal_date")]
    selected.sort(key=lambda row: (str(row["signal_date"]), str(row["symbol"])))
    symbols = list(universe)
    benchmark = _Benchmark(bars, symbols)
    latest_bar = max((day for symbol in symbols for day, _ in bars(symbol)[-1:]), default=None)
    by_policy: dict[str, list[tuple[str, dict[str, Any]]]] = {policy["key"]: [] for policy in measured}
    trades: list[dict[str, Any]] = []
    waiting_close = no_atr = 0
    for row in selected:
        symbol, signal_date = str(row["symbol"]), str(row["signal_date"])
        ordered = bars(symbol)
        index = next((i for i, (day, _) in enumerate(ordered) if day == signal_date), None)
        if index is None:
            waiting_close += 1  # the session of the signal is not in the release yet
            continue
        atr = _f(_evidence(row, "atr_14"))
        if atr is None or atr <= 0:
            no_atr += 1
            continue
        plan_of_row = row.get("trade_plan") if isinstance(row.get("trade_plan"), dict) else {}
        outcome = {policy["key"]: simulate(policy, row, ordered, index, atr, cost_pct, benchmark)
                   for policy in measured}
        for key, item in outcome.items():
            by_policy[key].append((signal_date, item))
        trades.append({
            "symbol": symbol, "signal_date": signal_date, "decision": row.get("decision"),
            "reason": plan_of_row.get("reason"), "action": plan_of_row.get("action"),
            "close": _round(_f(ordered[index][1].get("close"))), "atr": _round(atr),
            "outcomes": outcome,
        })
    trades.sort(key=lambda trade: str(trade["symbol"]))
    trades.sort(key=lambda trade: str(trade["signal_date"]), reverse=True)
    for trade in trades[:MAX_TRADES]:  # the published copy leaves out empty fields
        trade["outcomes"] = {key: {name: value for name, value in item.items()
                                   if value is not None and value is not False}
                             for key, item in trade["outcomes"].items()}
    return {
        "schema_version": SCHEMA_VERSION, "version": version, "generated_at": generated_at,
        "definition": {
            "cost_round_trip_pct": cost_pct, "sell_from_session": SELL_FROM_SESSION,
            "same_bar": "stop_first", "benchmark": "equal_weight_universe_from_signal_close",
            "min_closed": MIN_CLOSED, "bars_to": latest_bar,
        },
        "counts": {"signals": len(selected), "measured": len(trades), "waiting_close": waiting_close,
                   "no_atr": no_atr, "published": min(len(trades), MAX_TRADES)},
        "policies": [{**policy, "summary": summarize(by_policy[policy["key"]])} for policy in measured],
        "trades": trades[:MAX_TRADES],
    }


def safe_plan_outcomes(*args: Any, **kwargs: Any) -> dict[str, Any] | None:
    """``build_plan_outcomes`` for the pipeline: a failure here leaves the block empty instead of stopping the run.

    Scores, labels and prices never depend on this block, so the run goes on and the log gets one warning line.
    """
    try:
        return build_plan_outcomes(*args, **kwargs)
    except Exception as error:  # noqa: BLE001 - whatever breaks here, the scoring run must still publish
        version = kwargs.get("version", "?")
        print(f"::warning title=Kế hoạch mua chưa đo được ở lượt này::{version}: {type(error).__name__}: {error}. "
              "Điểm, nhãn và mức giá không bị ảnh hưởng.")
        return None
