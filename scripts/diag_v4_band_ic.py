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

Method:
- ledger: ``output/history/v2f_predictions_v4`` joined to
  ``v2f_outcomes_v4`` (TRADE, 3/5/10 sessions) and ``v2f_outcomes_v4_hold``
  (HOLD, 10/20 sessions) by ``pred_id``;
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
from steps.v2f_step_scoring_v3 import FN_TABLE  # noqa: E402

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


def main() -> int:
    rows, matched, compared = build_rows()
    days = sorted({row["date"] for row in rows})
    print(f"Ledger {LEDGER_VERSION}: {len(rows)} symbol-days, {len(days)} days, {days[0] if days else '—'} → {days[-1] if days else '—'}")
    print("Old functions reproduce the stored production scores: " + ", ".join(f"{k} {matched[k]}/{compared[k]}" for k in compared))
    print()
    print(f"{'signal':<16}{'horizon':<10}{'old IC':>9}{'se':>8}{'current IC':>12}{'se':>8}{'days':>6}")
    for label in [s[0] for s in SIGNALS] + ["mean_reversion"]:
        for horizon in ("trade_ret_3d", "trade_ret_5d", "trade_ret_10d"):
            old_ic, old_se, n = daily_ic(rows, f"old_{label}", horizon)
            cur_ic, cur_se, _ = daily_ic(rows, f"current_{label}", horizon)
            print(f"{label:<16}{horizon[6:]:<10}{fmt(old_ic):>9}{fmt(old_se):>8}{fmt(cur_ic):>12}{fmt(cur_se):>8}{n:>6}")
    print()
    for label, column in (("confluence old (supergroups >= 2)", "confluence_old"), ("confluence current (factors >= 3)", "confluence_current")):
        ic, se, n = daily_ic(rows, column, "trade_ret_5d")
        print(f"{label:<36} ret_5d IC {fmt(ic)} se {fmt(se)} days {n}")
    ic, se, n = daily_ic(rows, "score_trade", "trade_ret_5d")
    print(f"{'score_trade ' + LEDGER_VERSION + ' (context)':<36} ret_5d IC {fmt(ic)} se {fmt(se)} days {n}")
    for horizon in ("hold_ret_10d", "hold_ret_20d", "trade_ret_5d"):
        ic, se, n = daily_ic(rows, "of_phasefix", horizon)
        print(f"{'of_phasefix':<36} {horizon:<13} IC {fmt(ic)} se {fmt(se)} days {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
