"""ADR-027 evidence: forward IC of the old v4 signal bands vs the current SSI bands.

Read-only diagnostic. It changes no file and no score. It answers one
question on the old v4 production ledger: would restoring the old v4 bands
(audit section 13.2) have predicted the next returns better than the bands
SSI and Gen 6 use today?

Both sides run the real code, nothing is transcribed:
- old bands: ``steps.v2f_step_scoring_v3.FN_TABLE`` (the functions the v4
  scorer imported, v4.3 to v4.18);
- current bands: ``scripts.ssi_independent_pipeline.independent_signals``,
  fed with the raw indicator values stored in each old ledger row. The two
  derived inputs follow ``scripts/ssi_raw_features.py``: ``position_52w`` and
  ``relative_return_20d``.

Two samples:
- old v4.18 ledger: ``output/history/v2f_predictions_v4`` joined to
  ``v2f_outcomes_v4`` (TRADE, 3/5/10 sessions) and ``v2f_outcomes_v4_hold``
  (HOLD, 10/20 sessions) by ``pred_id``;
- SSI ledger: ``output/history/ssi-independent/predictions`` (profile
  ``ssi-v4.18-independent``), returns attached by SSI's own
  ``attach_outcomes`` on the current raw release. Here growth can be measured
  too, because the rows keep the revenue and profit YoY inputs.

Two parts have no old-code entry point and are rebuilt from the old source:
- old growth points: the v2.3 YoY bands of ``steps/v2f_step_scoring.py``
  (> 20% +5, > 10% +3, > 0 +1, < -10% -3, else -1, for revenue and for
  profit, clamped to +-10), then the real ``sc_growth``;
- the old ``deep_dd`` anchor on SSI rows: ``finance_score_fund`` is not in
  SSI, so ``fund_core`` (+-8) is rescaled to the old +-18 range.

Method:
- one observation per symbol per day: the last snapshot of the day;
- IC = mean over days of the cross-sectional Spearman rank correlation
  between the signal and the forward return; days with fewer than 30
  symbols or a constant signal are skipped; se = std / sqrt(days).

Run from the repository root: ``python scripts/diag_v4_band_ic.py``.
"""
from __future__ import annotations

import glob
import json
import math
import os
import sys
from collections import Counter, defaultdict
from typing import Any, Callable, Iterable

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from scripts import ssi_independent_pipeline as ssi  # noqa: E402
from scripts.ssi_raw_store import load_current_manifest  # noqa: E402
from steps.v2f_step_scoring_v3 import FN_TABLE, SUPERGROUPS  # noqa: E402
from utils.v2f_registry import CONFLUENCE_BONUS, CONFLUENCE_MIN_NORM  # noqa: E402

HISTORY = os.path.join(ROOT, "output", "history")
PROFILE = "ssi-v4.18-independent"
LEDGER_VERSION = "v4.18"
MIN_SYMBOLS = 30
# (label, old function, current signal key, old ledger score key)
SIGNALS = (
    ("willr_mr", "sc_willr", "willr_mr", "s_willr_mr"),
    ("bb_mr", "sc_bb", "bb_mr", "s_bb_mr"),
    ("overext_ema", "sc_overext", "overext_ema", "s_overext_ema"),
    ("rs_reversal", "sc_rs_rev", "rs_reversal", "s_rs_reversal"),
    ("deep_dd", "sc_deepdd", "deep_dd", "s_deep_dd"),
    ("dist_52w", "sc_52w", "dist_52w", "s_dist_52w"),
)
MEAN_REVERSION = ("willr_mr", "bb_mr", "overext_ema", "rs_reversal", "deep_dd")
MEAN_REVERSION_CAP = 22
FACTORS = ("mean_reversion", "breakout", "flow", "fundamental", "growth", "context")


def number(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def read_jsonl(folder: str) -> Iterable[dict[str, Any]]:
    for path in sorted(glob.glob(os.path.join(HISTORY, folder, "*.jsonl"))):
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    yield json.loads(line)
                except json.JSONDecodeError:
                    continue


def ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=values.__getitem__)
    result = [0.0] * len(values)
    start = 0
    while start < len(order):
        end = start
        while end + 1 < len(order) and values[order[end + 1]] == values[order[start]]:
            end += 1
        average = (start + end) / 2 + 1
        for index in order[start:end + 1]:
            result[index] = average
        start = end + 1
    return result


def spearman(left: list[float], right: list[float]) -> float | None:
    if len(left) < 2:
        return None
    a, b = ranks(left), ranks(right)
    mean_a, mean_b = sum(a) / len(a), sum(b) / len(b)
    cov = sum((x - mean_a) * (y - mean_b) for x, y in zip(a, b))
    var_a = sum((x - mean_a) ** 2 for x in a)
    var_b = sum((y - mean_b) ** 2 for y in b)
    return cov / math.sqrt(var_a * var_b) if var_a and var_b else None


def daily_ic(rows: list[dict[str, Any]], signal: str, outcome: str) -> tuple[float | None, float | None, int]:
    by_day: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for row in rows:
        x, y = number(row.get(signal)), number(row.get(outcome))
        if x is not None and y is not None:
            by_day[row["date"]].append((x, y))
    values = []
    for pairs in by_day.values():
        if len(pairs) < MIN_SYMBOLS or len({x for x, _ in pairs}) < 2:
            continue
        value = spearman([x for x, _ in pairs], [y for _, y in pairs])
        if value is not None:
            values.append(value)
    if not values:
        return None, None, 0
    mean = sum(values) / len(values)
    if len(values) < 2:
        return mean, None, len(values)
    std = math.sqrt(sum((v - mean) ** 2 for v in values) / (len(values) - 1))
    return mean, std / math.sqrt(len(values)), len(values)


def current_inputs(row: dict[str, Any]) -> dict[str, Any]:
    """The old ledger row as SSI feature input (formulas of ssi_raw_features)."""
    price, high, low = (number(row.get(key)) for key in ("price", "high_52w", "low_52w"))
    ret20, index20 = number(row.get("return_20d")), number(row.get("vnindex_return_20d"))
    return {
        **row,
        "position_52w": (price - low) / (high - low) if None not in (price, high, low) and high != low else None,
        "relative_return_20d": ret20 - index20 if ret20 is not None and index20 is not None else None,
    }


def current_confluence(row: dict[str, Any], weights: dict[str, float]) -> float | None:
    """The current factor-count confluence (>= 3 factors, |norm| >= .3) on stored factor norms."""
    norms = {name: number(row.get(f"trade_{name}_norm")) for name in FACTORS}
    if any(value is None for value in norms.values()):
        return None
    gates = row.get("gates") or {}
    live = {name: norms[name] for name in FACTORS if weights.get(name, 0) > 0 and (number(gates.get(name)) or 0) > 0}
    weight = sum(weights[name] * number(gates[name]) for name in live)
    if weight <= 0:
        return None
    raw = sum(weights[name] * number(gates[name]) * value for name, value in live.items()) / weight
    aligned = sum(1 for value in live.values() if abs(value) >= .3 and (raw == 0 or math.copysign(1, value) == math.copysign(1, raw)))
    return (5.0 if raw > 0 else -5.0) if aligned >= 3 else 0.0


def old_growth_points(revenue: float | None, profit: float | None) -> float | None:
    """v2.3 YoY growth bands (steps/v2f_step_scoring.py), clamped to +-10."""
    if revenue is None and profit is None:
        return None
    total = 0
    for value in (revenue, profit):
        if value is None:
            continue
        total += 5 if value > .20 else 3 if value > .10 else 1 if value > 0 else -3 if value < -.10 else -1
    return float(max(-10, min(10, total)))


def old_confluence(factors: dict[str, Any], weights: dict[str, float], regime: str) -> float | None:
    """Old v4 supergroup confluence on stored TRADE factor values."""
    index = ssi.REGIMES.index(regime if regime in ssi.REGIMES else "UNKNOWN")
    gates = {name: ssi.GATES[name][index] for name in FACTORS}
    values = {name: number(factors.get(name)) for name in FACTORS}
    live = {name: value for name, value in values.items() if value is not None and weights.get(name, 0) > 0 and gates[name] > 0}
    weight = sum(weights[name] * gates[name] for name in live)
    if weight <= 0:
        return None
    sign = 1 if sum(weights[name] * gates[name] * value for name, value in live.items()) >= 0 else -1
    aligned = 0
    for members in SUPERGROUPS.values():
        group = [name for name in members if name in live]
        group_weight = sum(weights[name] * gates[name] for name in group)
        if group_weight and sum(weights[name] * gates[name] * live[name] for name in group) / group_weight * sign >= CONFLUENCE_MIN_NORM:
            aligned += 1
    return float(CONFLUENCE_BONUS * sign) if aligned >= 2 else 0.0


def build_ssi_rows() -> list[dict[str, Any]]:
    release_dir, _ = load_current_manifest()
    rows = [row for row in ssi.load_stored_scored_history("9999-12-31") if row.get("scoring_version") == PROFILE]
    ssi.attach_outcomes(rows, ssi.load_release_ohlc(release_dir, verified=True))
    weights = json.load(open(ssi.CONFIG_PATH, encoding="utf-8"))["profiles"][PROFILE]["weights"]
    records = []
    for row in rows:
        evidence = row.get("indicator_evidence") or {}
        signals = row.get("signals") or {}
        regime = str(row.get("regime") or "UNKNOWN")
        fund_core = number(signals.get("fund_core"))
        source = {**evidence, "price": row.get("price"), "snap_time": row.get("snap_time"),
                  "finance_score_fund": None if fund_core is None else fund_core / 8 * 18}
        current = ssi.independent_signals(source, regime)
        record: dict[str, Any] = {
            "date": str(row.get("signal_date")), "snap": str(row.get("snap_time")), "symbol": row.get("symbol"),
            **{f"trade_{key}": number(row.get(key)) for key in ("ret_3d", "ret_5d", "ret_10d")},
            "score_trade": number(row.get("score_trade")),
            "confluence_old": old_confluence(row.get("factors") or {}, weights, regime),
            "confluence_current": number(row.get("confluence_bonus")),
        }
        context = {"_snap_time": row.get("snap_time")}
        for label, old_name, current_key, _ in SIGNALS:
            old_value, _ = FN_TABLE[old_name](source, context)
            has_input = current.get(current_key) is not None
            record[f"old_{label}"] = float(old_value) if has_input else None
            record[f"current_{label}"] = current.get(current_key)
        points = old_growth_points(number(evidence.get("growth_revenue_yoy")), number(evidence.get("growth_profit_yoy")))
        record["old_growth_core"] = None if points is None else float(FN_TABLE["sc_growth"]({"growth_score": points}, {})[0])
        record["current_growth_core"] = current.get("growth_core")
        for side in ("old", "current"):
            parts_mr = [record[f"{side}_{label}"] for label in MEAN_REVERSION]
            record[f"{side}_mean_reversion"] = None if any(v is None for v in parts_mr) else sum(parts_mr) / MEAN_REVERSION_CAP
        records.append(record)
    return records


def build_rows() -> tuple[list[dict[str, Any]], Counter, Counter]:
    trade = {row["pred_id"]: row for row in read_jsonl("v2f_outcomes_v4") if row.get("pred_id")}
    hold = {row["pred_id"]: row for row in read_jsonl("v2f_outcomes_v4_hold") if row.get("pred_id")}
    weights = json.load(open(ssi.CONFIG_PATH, encoding="utf-8"))["profiles"][PROFILE]["weights"]
    matched, compared = Counter(), Counter()
    latest: dict[tuple[str, str], dict[str, Any]] = {}
    for row in read_jsonl("v2f_predictions_v4"):
        if row.get("scoring_version") != LEDGER_VERSION:
            continue
        pred_id = str(row.get("pred_id") or "")
        parts = pred_id.split("_")
        if len(parts) < 3:
            continue
        outcome = trade.get(pred_id) or {}
        held = hold.get(pred_id) or {}
        record: dict[str, Any] = {
            "date": parts[1], "snap": parts[2], "symbol": row.get("symbol"),
            **{f"trade_{key}": number(outcome.get(key)) for key in ("ret_3d", "ret_5d", "ret_10d")},
            **{f"hold_{key}": number(held.get(key)) for key in ("ret_10d", "ret_20d")},
            "of_phasefix": number(row.get("s_of_phasefix")),
            "score_trade": number(row.get("score_trade")),
            "confluence_old": number(row.get("confluence_bonus")),
            "confluence_current": current_confluence(row, weights),
        }
        current = ssi.independent_signals(current_inputs(row), str(row.get("regime") or "UNKNOWN"))
        context = {"_snap_time": parts[2]}
        for label, old_name, current_key, stored_key in SIGNALS:
            old_value, _ = FN_TABLE[old_name](row, context)
            stored = number(row.get(stored_key))
            # The deep_dd fundamental anchor reads finance_score_fund, which the
            # ledger does not keep; the stored score is the production value.
            old_value = stored if label == "deep_dd" else old_value
            # Older rows keep the score but not the raw input; compare only
            # rows where the raw input is stored.
            has_input = current.get(current_key) is not None
            if stored is not None and has_input and label != "deep_dd":
                compared[label] += 1
                matched[label] += int(abs(float(old_value) - stored) < 1e-9)
            record[f"old_{label}"] = float(old_value) if has_input and old_value is not None else None
            record[f"current_{label}"] = current.get(current_key)
        for side in ("old", "current"):
            parts_mr = [record[f"{side}_{label}"] for label in MEAN_REVERSION]
            record[f"{side}_mean_reversion"] = None if any(v is None for v in parts_mr) else sum(parts_mr) / MEAN_REVERSION_CAP
        key = (record["date"], str(record["symbol"]))
        if key not in latest or record["snap"] >= latest[key]["snap"]:
            latest[key] = record
    return list(latest.values()), matched, compared


def fmt(value: float | None, digits: int = 4) -> str:
    return "—" if value is None else f"{value:+.{digits}f}"


def report(rows: list[dict[str, Any]], title: str, labels: list[str], extra: Iterable[tuple[str, str, str]]) -> None:
    days = sorted({row["date"] for row in rows})
    print(f"{title}: {len(rows)} symbol-days, {len(days)} days, {days[0] if days else '—'} → {days[-1] if days else '—'}")
    print(f"{'signal':<16}{'horizon':<10}{'old IC':>9}{'se':>8}{'current IC':>12}{'se':>8}{'days':>6}")
    for label in labels:
        for horizon in ("trade_ret_3d", "trade_ret_5d", "trade_ret_10d"):
            old_ic, old_se, n = daily_ic(rows, f"old_{label}", horizon)
            cur_ic, cur_se, _ = daily_ic(rows, f"current_{label}", horizon)
            print(f"{label:<16}{horizon[6:]:<10}{fmt(old_ic):>9}{fmt(old_se):>8}{fmt(cur_ic):>12}{fmt(cur_se):>8}{n:>6}")
    for label, column, horizon in extra:
        ic, se, n = daily_ic(rows, column, horizon)
        print(f"{label:<36} {horizon:<13} IC {fmt(ic)} se {fmt(se)} days {n}")
    print()


def main() -> int:
    labels = [s[0] for s in SIGNALS] + ["mean_reversion"]
    common = (
        ("confluence old (supergroups >= 2)", "confluence_old", "trade_ret_5d"),
        ("confluence current (factors >= 3)", "confluence_current", "trade_ret_5d"),
        ("score_trade v4.18 (context)", "score_trade", "trade_ret_5d"),
    )
    rows, matched, compared = build_rows()
    print("Old functions reproduce the stored production scores: " + ", ".join(f"{k} {matched[k]}/{compared[k]}" for k in compared))
    report(rows, f"Old ledger {LEDGER_VERSION}", labels, common + tuple(
        ("of_phasefix", "of_phasefix", horizon) for horizon in ("hold_ret_10d", "hold_ret_20d", "trade_ret_5d")))
    report(build_ssi_rows(), f"SSI ledger {PROFILE}", labels + ["growth_core"], common)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
