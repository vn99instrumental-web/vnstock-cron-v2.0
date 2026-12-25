"""Signal outcome analysis for the dashboard's Analysis and Buy tabs (ADR-033).

Engine-agnostic, like ``forward_ic_snapshot``: the SSI pipeline and the Gen 6
serving step each pass their own prediction rows and their own OHLC bars. This
module never opens files and imports no scorer, so neither engine reads the
other's data.

Definitions are those of the v4 analysis feed
(``supabase/migrations/0034_add_v419_shadow.sql``) and the v4 trade evaluator
(``steps/v2f_step_eval_predictions.py``), unchanged:

* Row selection: the official ``daily_last`` (one row per symbol and day, the
  latest snapshot), then BUY / STRONG BUY only. This is the IC tab's selection,
  so both engines and both tabs count the same signals.
* Base price ``t0_close``: the close on the signal date in the engine's own bar
  series, as each engine's forward returns already do (ADR-028). A later
  adjusted bar is never divided by an unadjusted snapshot price.
* ``ret_{1,3,5,10}d``: close-to-close on that series.
* Matured after 10 trading bars (``TRADE_BARS``); before that every outcome
  field stays empty ("pending").
* ``mfe_pct`` / ``mae_pct``: highest high / lowest low of those 10 bars.
* ``std_outcome``: first of +6 % (``tp``) or -4 % (``sl``) within 16 calendar
  days; both on the same bar counts as ``sl`` (conservative); neither is
  ``open``. ``std3_outcome`` is the same with +3 % / -3 %.
* ``own_outcome``: the signal's own TP1/TP2/stop levels with the same rule.
* Diagnostics: Pearson correlation of each variable with ``ret_5d`` and with
  "hit TP" (``std_outcome == "tp"``), pairwise variable correlation, and the
  same split by confidence and regime, with the old minimum samples (30 / 20).

Descriptive only: it never changes a score, a decision or the official IC.
"""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, timedelta
from itertools import combinations
from typing import Any, Callable, Iterable, Sequence

try:  # SSI runs it as the ``scripts`` package, Gen 6 serving as a plain script.
    from scripts.forward_ic_snapshot import factor_value, factors_of, indicator_value, signals_of
except ModuleNotFoundError:  # pragma: no cover - exercised by the Gen 6 workflow
    from forward_ic_snapshot import factor_value, factors_of, indicator_value, signals_of  # type: ignore[no-redef]

SCHEMA_VERSION = 1
BUY_DECISIONS = frozenset({"BUY", "STRONG BUY"})
TRADE_BARS = 10
HIT_WINDOW_DAYS = 16
STD_TP_PCT, STD_SL_PCT = 6.0, 4.0
STD3_TP_PCT, STD3_SL_PCT = 3.0, 3.0
RET_HORIZONS = (1, 3, 5, 10)
MAX_RESULTS = 2000
MIN_FACTOR_SAMPLES = 30
MIN_SPLIT_SAMPLES = 20
DEFINITION = {
    "selection": "daily_last BUY/STRONG BUY",
    "base": "signal-date close of the engine's own OHLC series",
    "mature_bars": TRADE_BARS,
    "hit_window_calendar_days": HIT_WINDOW_DAYS,
    "std": {"tp_pct": STD_TP_PCT, "sl_pct": STD_SL_PCT},
    "std3": {"tp_pct": STD3_TP_PCT, "sl_pct": STD3_SL_PCT},
    "same_bar_tp_and_sl": "sl",
}

# Indicator evidence both engines publish under the same name (SSI inside
# ``indicator_evidence``, Gen 6 as flat columns). Only scale-free or value
# measures are kept: an absolute price level (EMA, Bollinger band, Supertrend,
# ATR, 52-week high/low, MACD line, order-book price, VN-Index level), a share
# count (OBV, volumes, average trade size, insider net shares) or an absolute
# financial amount mostly tells a high-priced or large stock from a small one,
# which would crowd the "which indicator leads to TP" list with false leads.
EVIDENCE_FIELDS = (
    "adtv_20d_bil", "adtv_bil", "adx", "atr_pct", "bb_position", "cash_flow_quality", "cmf",
    "depth_tape_active_trades", "depth_tape_ask_multiple", "depth_tape_bid_multiple",
    "depth_tape_volume_coverage", "depth_tape_wall_score",
    "ff_intra_net", "ff_intra_ratio", "foreign_accel_5v20", "foreign_net_20d", "foreign_net_5d", "foreign_trend_20d",
    "growth_effective_yoy", "growth_profit_yoy", "growth_revenue_yoy",
    "insider_90d_buy_count", "insider_90d_sell_count", "insider_buy_count", "insider_sell_count",
    "insider_unclassified_count", "market_cap_bil",
    "of_tape_buy_trades", "of_tape_sell_trades", "of_tape_total_trades", "of_tape_unclassified_trades",
    "of_vol_spike_pct", "pb", "pe_ttm", "position_52w", "price_vs_ema200_pct",
    "proprietary_net_20d", "proprietary_net_5d", "ratio_current", "ratio_debt_equity", "ratio_gross_margin",
    "ratio_net_margin", "ratio_roa", "ratio_roe", "relative_return_20d", "return_20d", "rsi_14",
    "session_turnover_bil", "stoch_k", "vnindex_chg_pct_today", "vnindex_chg_pct_yesterday",
    "vnindex_return_20d", "vol_ma_ratio", "willr_14",
)
# Row-level scoring context both engines keep as top-level columns.
ROW_FIELDS = ("of_bp_pts", "confluence_bonus", "n_supergroups_aligned", "score_hold")
LEVEL_FIELDS = ("entry", "tp1", "tp2", "stop")


def _f(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _day(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _evidence(row: dict[str, Any], name: str) -> Any:
    evidence = row.get("indicator_evidence")
    if isinstance(evidence, dict) and name in evidence:
        return evidence.get(name)
    return row.get(name)


def _hold_factor(row: dict[str, Any], factor: str) -> float | None:
    hold = row.get("hold_factors")
    if isinstance(hold, dict) and factor in hold:
        return _f(hold.get(factor))
    return _f(row.get(f"hold_{factor}_norm"))


def trade_levels(row: dict[str, Any]) -> dict[str, float | None]:
    """The signal's own entry / TP1 / TP2 / stop, whichever engine wrote it."""
    levels = {name: _f(_evidence(row, name)) for name in LEVEL_FIELDS}
    if levels["stop"] is None:
        levels["stop"] = _f(_evidence(row, "stop_loss"))
    return levels


def variables(row: dict[str, Any], inputs: Sequence[str] | None = None) -> dict[str, float]:
    """Numeric diagnostics variables, named as the dashboard groups them.

    ``inputs`` names the raw fields of a scorer with its own formula (ADR-058).
    Its table then holds that formula alone: signals, groups and those fields,
    without the v4 indicators and v4 extra points it never reads.
    """
    output: dict[str, float] = {}
    pairs = signals_of([row])
    for factor in factors_of(pairs)[1:]:
        value = factor_value(row, factor)
        if value is not None:
            output[f"trade_{factor}_norm"] = value
        hold = _hold_factor(row, factor)
        if hold is not None:
            output[f"hold_{factor}_norm"] = hold
    for indicator, _ in pairs:
        value = indicator_value(row, indicator)
        if value is not None:
            output[indicator] = value
    for name in ROW_FIELDS if inputs is None else ("n_supergroups_aligned",):
        value = _f(row.get(name))
        if value is not None:
            output[name] = value
    for name in EVIDENCE_FIELDS if inputs is None else inputs:
        value = _f(_evidence(row, name))
        if value is not None:
            output[name] = value
    return output


def factor_group(name: str) -> str:
    if name.startswith("s_"):
        return "signal"
    if name.startswith("trade_") and name.endswith("_norm"):
        return "factor_trade"
    if name.startswith("hold_") and name.endswith("_norm"):
        return "factor_hold"
    if name.startswith("ff_intra_") or name == "of_bp_pts":
        return "flow"
    return "other"


def _clean_bars(bars: Iterable[dict[str, Any]]) -> list[tuple[str, dict[str, Any]]]:
    by_date: dict[str, dict[str, Any]] = {}
    for bar in bars or []:
        day = _day(bar.get("date"))
        if day is not None:
            by_date[day.isoformat()] = bar
    return sorted(by_date.items())


def bar_outcome(signal_date: str, bars: Iterable[dict[str, Any]],
                levels: dict[str, float | None] | None = None) -> dict[str, Any]:
    """Outcome of one signal from its engine's own daily bars (see module doc)."""
    return _outcome(signal_date, _clean_bars(bars), levels)


def _outcome(signal_date: str, ordered: list[tuple[str, dict[str, Any]]],
             levels: dict[str, float | None] | None) -> dict[str, Any]:
    result: dict[str, Any] = {"t0_close": None, **{f"ret_{h}d": None for h in RET_HORIZONS},
                              "mfe_pct": None, "mae_pct": None, "n_bars": 0,
                              "std_outcome": None, "std_days": None, "std3_outcome": None,
                              "own_outcome": None, "own_days": None}
    start = _day(signal_date)
    if start is None:
        return result
    key = start.isoformat()
    base = next((_f(bar.get("close")) for day, bar in ordered if day == key), None)
    if base is None or base <= 0:
        return result
    result["t0_close"] = round(base, 4)
    later = [bar for day, bar in ordered if day > key]
    result["n_bars"] = len(later)
    for horizon in RET_HORIZONS:
        close = _f(later[horizon - 1].get("close")) if len(later) >= horizon else None
        result[f"ret_{horizon}d"] = round((close / base - 1) * 100, 4) if close is not None else None
    if len(later) < TRADE_BARS:
        return result
    window = later[:TRADE_BARS]
    highs = [value for value in (_f(bar.get("high")) for bar in window) if value is not None]
    lows = [value for value in (_f(bar.get("low")) for bar in window) if value is not None]
    if not highs or not lows:
        return result
    result["mfe_pct"] = round((max(highs) / base - 1) * 100, 2)
    result["mae_pct"] = round((min(lows) / base - 1) * 100, 2)

    end = (start + timedelta(days=HIT_WINDOW_DAYS)).isoformat()
    hit_bars = [(day, bar) for day, bar in ordered if key < day <= end]

    def first_hit(kind: str, level: float | None) -> str | None:
        if level is None:
            return None
        for day, bar in hit_bars:
            value = _f(bar.get(kind))
            if value is not None and (value >= level if kind == "high" else value <= level):
                return day
        return None

    def days(day: str | None) -> int | None:
        return (date.fromisoformat(day) - start).days if day else None

    def label(up: str | None, down: str | None, tp: str = "tp") -> str:
        if up is not None and (down is None or up < down):
            return tp
        if down is not None:
            return "sl"
        return "open"

    up6, dn4 = first_hit("high", base * (1 + STD_TP_PCT / 100)), first_hit("low", base * (1 - STD_SL_PCT / 100))
    up3, dn3 = first_hit("high", base * (1 + STD3_TP_PCT / 100)), first_hit("low", base * (1 - STD3_SL_PCT / 100))
    result["std_outcome"] = label(up6, dn4)
    result["std_days"] = days(up6 if result["std_outcome"] == "tp" else dn4)
    result["std3_outcome"] = label(up3, dn3)
    levels = levels or {}
    tp1, tp2, stop = levels.get("tp1"), levels.get("tp2"), levels.get("stop")
    if tp1 is not None or stop is not None:
        otp1, otp2, ostop = first_hit("high", tp1), first_hit("high", tp2), first_hit("low", stop)
        if otp2 is not None and (ostop is None or otp2 < ostop):
            result["own_outcome"] = "tp2"
        elif otp1 is not None and (ostop is None or otp1 < ostop):
            result["own_outcome"] = "tp1"
        elif ostop is not None:
            result["own_outcome"] = "sl"
        else:
            result["own_outcome"] = "open"
        result["own_days"] = days(otp1 if otp1 is not None and (ostop is None or otp1 < ostop) else ostop)
    return result


def daily_last(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Official ``eval_forward_ic.daily_last``: latest snapshot per symbol and day."""
    best: dict[tuple[Any, Any], dict[str, Any]] = {}
    for row in rows:
        key = (row.get("symbol"), row.get("signal_date"))
        if key not in best or (row.get("snap_time") or "") > (best[key].get("snap_time") or ""):
            best[key] = row
    return list(best.values())


def _snap(value: Any) -> str | None:
    text = str(value or "")
    if "T" in text:
        text = text.split("T", 1)[1]
    return text[:5] or None


def _pearson(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 2 or len(xs) != len(ys):
        return None
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    dx = sum((x - mx) ** 2 for x in xs)
    dy = sum((y - my) ** 2 for y in ys)
    if dx <= 0 or dy <= 0:
        return None
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / math.sqrt(dx * dy)


def diagnostics(results: list[dict[str, Any]], values: list[dict[str, float]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Variable vs outcome correlation, variable pairs, and the confidence/regime split."""
    samples: dict[str, list[tuple[float, float, float | None, str | None, str | None]]] = defaultdict(list)
    per_row: list[dict[str, float]] = []
    for result, row_values in zip(results, values):
        ret5 = _f(result.get("ret_5d"))
        if ret5 is None:
            continue
        status = result.get("std_outcome")
        win = 1.0 if status == "tp" else (0.0 if status in {"sl", "open"} else None)
        confidence = str(result["confidence"]) if result.get("confidence") is not None else None
        regime = str(result["regime"]) if result.get("regime") is not None else None
        per_row.append(row_values)
        for name, value in row_values.items():
            samples[name].append((value, ret5, win, confidence, regime))

    corr: list[dict[str, Any]] = []
    accepted: set[str] = set()
    for name, items in sorted(samples.items()):
        if len(items) < MIN_FACTOR_SAMPLES:
            continue
        corr_ret = _pearson([x[0] for x in items], [x[1] for x in items])
        if corr_ret is None:
            continue
        won = [x for x in items if x[2] is not None]
        corr_win = _pearson([x[0] for x in won], [float(x[2]) for x in won])  # type: ignore[arg-type]
        accepted.add(name)
        corr.append({"factor": name, "grp": factor_group(name), "n": len(items),
                     "corr_ret5": round(corr_ret, 3), "corr_win": None if corr_win is None else round(corr_win, 3)})

    pair_values: dict[tuple[str, str], tuple[list[float], list[float]]] = defaultdict(lambda: ([], []))
    for row_values in per_row:
        names = sorted(set(row_values) & accepted)
        for left, right in combinations(names, 2):
            pair = pair_values[(left, right)]
            pair[0].append(row_values[left])
            pair[1].append(row_values[right])
    pairs = []
    for (left, right), (xs, ys) in sorted(pair_values.items()):
        value = _pearson(xs, ys)
        if len(xs) >= MIN_FACTOR_SAMPLES and value is not None:
            pairs.append({"fa": left, "fb": right, "n": len(xs), "corr": round(value, 3)})

    split: list[dict[str, Any]] = []
    for name, items in sorted(samples.items()):
        for dim, index in (("confidence", 3), ("regime", 4)):
            buckets: dict[str, list[tuple[float, float, float | None]]] = defaultdict(list)
            for item in items:
                if item[index] is not None:
                    buckets[str(item[index])].append((item[0], item[1], item[2]))
            for bucket, bucket_items in sorted(buckets.items()):
                corr_ret = _pearson([x[0] for x in bucket_items], [x[1] for x in bucket_items])
                if len(bucket_items) < MIN_SPLIT_SAMPLES or corr_ret is None:
                    continue
                won = [x for x in bucket_items if x[2] is not None]
                corr_win = _pearson([x[0] for x in won], [float(x[2]) for x in won])  # type: ignore[arg-type]
                split.append({"dim": dim, "bucket": bucket, "factor": name, "grp": factor_group(name),
                              "n": len(bucket_items), "corr_ret5": round(corr_ret, 3),
                              "corr_win": None if corr_win is None else round(corr_win, 3)})
    return corr, pairs, split


class BarCache:
    """Cleaned, date-sorted bars per symbol, built once per engine run."""

    def __init__(self, bars_by_symbol: dict[str, Any]):
        self._raw = bars_by_symbol
        self._clean: dict[str, list[tuple[str, dict[str, Any]]]] = {}

    def __call__(self, symbol: str) -> list[tuple[str, dict[str, Any]]]:
        if symbol not in self._clean:
            self._clean[symbol] = _clean_bars(self._raw.get(symbol) or [])
        return self._clean[symbol]


def forward_returns(row: dict[str, Any], bars: BarCache) -> dict[str, Any]:
    """``ret_{1,3,5,10}d`` of one row on its engine's bars, for industry IC."""
    outcome = _outcome(str(row.get("signal_date") or ""), bars(str(row.get("symbol") or "")), None)
    return {**row, **{f"ret_{h}d": outcome[f"ret_{h}d"] for h in RET_HORIZONS}}


def analysis_rows(rows: Iterable[dict[str, Any]], bars: BarCache, *, version: str,
                  inputs: Sequence[str] | None = None) -> tuple[list[dict[str, Any]], list[dict[str, float]]]:
    """Every daily-last BUY of one version with its outcome, plus its variables."""
    selected = [row for row in daily_last(row for row in rows if row.get("scoring_version") == version)
                if row.get("decision") in BUY_DECISIONS and row.get("symbol") and row.get("signal_date")]
    selected.sort(key=lambda row: (str(row.get("signal_date")), str(row.get("symbol"))))
    results: list[dict[str, Any]] = []
    values: list[dict[str, float]] = []
    for row in selected:
        symbol = str(row["symbol"])
        levels = trade_levels(row)
        outcome = _outcome(str(row["signal_date"]), bars(symbol), levels)
        results.append({
            "pred_id": row.get("pred_id"), "scoring_version": version, "symbol": symbol,
            "signal_date": row.get("signal_date"), "snap_time": _snap(row.get("snap_time")),
            "decision": row.get("decision"), "score_trade": _f(row.get("score_trade", row.get("total_score"))),
            "confidence": row.get("confidence"), "regime": row.get("regime"),
            "t0_close": outcome["t0_close"],
            **{f"ret_{h}d": outcome[f"ret_{h}d"] for h in RET_HORIZONS},
            "mfe_pct": outcome["mfe_pct"], "mae_pct": outcome["mae_pct"],
            "own_entry": levels["entry"], "own_tp1": levels["tp1"], "own_tp2": levels["tp2"], "own_stop": levels["stop"],
            "std_outcome": outcome["std_outcome"], "std_days": outcome["std_days"],
            "std3_outcome": outcome["std3_outcome"], "own_outcome": outcome["own_outcome"], "own_days": outcome["own_days"],
        })
        values.append(variables(row, inputs))
    return results, values


def build_analysis(rows: Iterable[dict[str, Any]], bars: BarCache, *, version: str,
                   generated_at: str, source: str, inputs: Sequence[str] | None = None) -> dict[str, Any]:
    """Analysis snapshot for one scoring version from one engine's rows and bars."""
    results, values = analysis_rows(rows, bars, version=version, inputs=inputs)
    corr, pairs, split = diagnostics(results, values)
    # Newest day first, symbols alphabetical inside a day; the oldest rows drop past the cap.
    ordered = sorted(results, key=lambda row: str(row.get("symbol")))
    ordered.sort(key=lambda row: str(row.get("signal_date")), reverse=True)
    ordered = ordered[:MAX_RESULTS]
    matured = sum(row["std_outcome"] is not None for row in results)
    return {
        "schema_version": SCHEMA_VERSION, "version": version, "source": source,
        "analytics_generated_at": generated_at, "definition": DEFINITION,
        "counts": {"signals": len(results), "matured": matured, "pending": len(results) - matured,
                   "published": len(ordered)},
        "expectancy": buy_expectancy(results),
        "results": ordered, "corr": corr, "pairs": pairs, "split": split,
    }


def buy_expectancy(results: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Average outcome of completed BUY signals by decision and confidence."""
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in results:
        if row.get("decision") in BUY_DECISIONS and _f(row.get("ret_5d")) is not None:
            groups[(str(row["decision"]), str(row.get("confidence") or "LOW"))].append(row)

    def average(values: list[dict[str, Any]], key: str, digits: int) -> float | None:
        numbers = [number for number in (_f(row.get(key)) for row in values) if number is not None]
        return round(sum(numbers) / len(numbers), digits) if numbers else None

    output = []
    for (decision, confidence), values in sorted(groups.items()):
        ret5 = [float(row["ret_5d"]) for row in values]
        output.append({
            "decision": decision, "confidence": confidence, "n": len(values),
            "avg_ret_1d": average(values, "ret_1d", 4), "avg_ret_5d": round(sum(ret5) / len(ret5), 4),
            "avg_ret_10d": average(values, "ret_10d", 4),
            "avg_mfe": average(values, "mfe_pct", 2), "avg_mae": average(values, "mae_pct", 2),
            "winrate_5d": round(100 * sum(value > 0 for value in ret5) / len(ret5), 1),
        })
    return output


def industry_ic(rows: Iterable[dict[str, Any]], industry_of: Callable[[dict[str, Any]], Any]) -> dict[str, dict[str, Any]]:
    """Five-session Pearson(score_trade, ret_5d) inside each industry."""
    pairs: dict[str, tuple[list[float], list[float]]] = defaultdict(lambda: ([], []))
    for row in rows:
        industry = str(industry_of(row) or "")
        score, ret5 = _f(row.get("score_trade")), _f(row.get("ret_5d"))
        if industry and score is not None and ret5 is not None:
            pairs[industry][0].append(score)
            pairs[industry][1].append(ret5)
    output = {}
    for industry, (xs, ys) in sorted(pairs.items()):
        value = _pearson(xs, ys) if len(xs) >= 3 else None
        output[industry] = {"ic": None if value is None else round(value, 6), "n": len(xs)}
    return output
