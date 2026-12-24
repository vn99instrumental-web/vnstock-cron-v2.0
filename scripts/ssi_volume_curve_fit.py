"""Fit the shadow intraday volume curve from SSI's own stored raw releases (ADR-044).

``of_phasefix`` projects today's partial volume to a full session with an expected
share of the day's volume at the run time (``expected_fraction``). This tool measures
that share on real runs: for every stored intraday release, the volume the run saw
(sum of the symbol's 5-minute bars of the session, exactly what the feature layer
uses) divided by the symbol's final daily volume from a later daily release. The
median over symbols gives one point per run; the median over runs of a time cluster
gives one anchor. The open is 09:15 with share 0 and the lunch break is flat.

It also reports an out-of-sample check: fit on the first half of the days, then
compare the ``of_phasefix`` band with the end-of-day band on the second half.

Standard library only; reads ``output/ssi/raw`` and writes the frozen curve to
``config/ssi_volume_curve_shadow.json`` with ``--write``.
"""
from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from scripts.ssi_raw_store import RAW_ROOT, read_dataset

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "config" / "ssi_volume_curve_shadow.json"
# Run-time clusters of the n8n intraday slots (minutes after midnight, ICT):
# 09:30-09:40, 10:25-10:40, 11:20-11:30, 13:25-13:40, 14:20-14:30.
CLUSTERS = ((570, 580), (625, 640), (680, 690), (805, 820), (860, 870))
OPEN_MINUTE = 555        # 09:15, first continuous-session bar
LUNCH = (690, 780)       # 11:30-13:00, no trading
CLOSE_MINUTE = 895       # same final anchor as production
MIN_SYMBOLS = 50


def _day(row: dict[str, Any]) -> str:
    return str(row.get("trading_date") or row.get("time") or "")[:10].replace("/", "-")


def _minute(snap: str) -> int:
    hours, minutes = snap.split(":")[:2]
    return int(hours) * 60 + int(minutes)


def run_points(raw_root: Path = RAW_ROOT) -> list[dict[str, Any]]:
    """One record per stored intraday release with per-symbol volumes."""
    releases = raw_root / "releases"
    manifests: dict[str, dict[str, Any]] = {}
    for path in sorted(releases.glob("*/manifest.json")):
        try:
            manifests[path.parent.name] = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    final: dict[tuple[str, str], float] = {}
    for release_id, manifest in sorted(manifests.items()):
        if manifest.get("cadence") not in {"daily", "weekly"}:
            continue
        for envelope in read_dataset(releases / release_id, "market/equity-ohlcv.jsonl"):
            for row in envelope.get("rows") or []:
                if row.get("volume") is not None:
                    final[(_day(row), str(envelope.get("symbol")))] = float(row["volume"])
    days = sorted({day for day, _ in final})
    previous = {day: days[index - 1] for index, day in enumerate(days) if index}
    points = []
    for release_id, manifest in sorted(manifests.items()):
        if manifest.get("cadence") != "intraday":
            continue
        day, snap = manifest.get("market_signal_date"), manifest.get("market_snap_time")
        if not isinstance(day, str) or not isinstance(snap, str):
            continue
        try:
            bars = read_dataset(releases / release_id, "market/equity-ohlcv-intraday.jsonl")
        except FileNotFoundError:
            continue
        rows = []
        for envelope in bars:
            symbol = str(envelope.get("symbol"))
            seen = sum(float(bar.get("volume") or 0) for bar in envelope.get("rows") or [] if str(bar.get("time", ""))[:10] == day)
            end_of_day, yesterday = final.get((day, symbol)), final.get((previous.get(day), symbol))
            if seen > 0 and end_of_day and yesterday:
                rows.append({"symbol": symbol, "seen": seen, "final": end_of_day, "yesterday": yesterday})
        if len(rows) >= MIN_SYMBOLS:
            points.append({"release_id": release_id, "day": day, "snap": snap, "minute": _minute(snap), "rows": rows})
    return points


def fit(points: list[dict[str, Any]]) -> list[list[float]]:
    by_cluster: dict[tuple[int, int], list[tuple[int, float]]] = defaultdict(list)
    for point in points:
        share = statistics.median(row["seen"] / row["final"] for row in point["rows"])
        for low, high in CLUSTERS:
            if low <= point["minute"] <= high:
                by_cluster[(low, high)].append((point["minute"], share))
    missing = [cluster for cluster in CLUSTERS if not by_cluster.get(cluster)]
    if missing:
        raise RuntimeError(f"SSI_VOLUME_CURVE_CLUSTER_WITHOUT_RUNS:{missing}")
    anchors = [[OPEN_MINUTE, 0.0]]
    for cluster in CLUSTERS:
        values = by_cluster[cluster]
        minute = round(statistics.median(item[0] for item in values))
        share = round(statistics.median(item[1] for item in values), 3)
        anchors.append([minute, share])
        if cluster == (680, 690):
            anchors += [[LUNCH[0], share], [LUNCH[1], share]]
    anchors.append([CLOSE_MINUTE, 1.0])
    return anchors


def interpolate(anchors: list[list[float]] | tuple[tuple[float, float], ...], minute: int) -> float | None:
    if minute < anchors[0][0]:
        return None
    if minute >= anchors[-1][0]:
        return 1.0
    for (m1, f1), (m2, f2) in zip(anchors, anchors[1:]):
        if m1 <= minute <= m2:
            return f1 if m2 == m1 else f1 + (f2 - f1) * (minute - m1) / (m2 - m1)
    return None


def band(ratio: float, fraction: float | None) -> float:
    """``of_phasefix`` points for a seen/yesterday volume ratio at a session share."""
    if fraction is None or fraction <= 0:
        return 0.0
    adjusted = (ratio / fraction - 1) * 100
    return 4.0 if adjusted > 50 else 2.0 if adjusted > 20 else -4.0 if adjusted < -50 else -2.0 if adjusted < -20 else 0.0


def evaluate(points: list[dict[str, Any]], production: Any, shadow: list[list[float]]) -> dict[str, Any]:
    totals = {"rows": 0, "production_same_band": 0, "shadow_same_band": 0,
              "production_minus4": 0, "shadow_minus4": 0, "final_minus4": 0}
    for point in points:
        prod_fraction = interpolate(production, point["minute"])
        shadow_fraction = interpolate(shadow, point["minute"])
        for row in point["rows"]:
            ratio = row["seen"] / row["yesterday"]
            end_of_day = band(row["final"] / row["yesterday"], 1.0)
            prod, shade = band(ratio, prod_fraction), band(ratio, shadow_fraction)
            totals["rows"] += 1
            totals["production_same_band"] += prod == end_of_day
            totals["shadow_same_band"] += shade == end_of_day
            totals["production_minus4"] += prod == -4
            totals["shadow_minus4"] += shade == -4
            totals["final_minus4"] += end_of_day == -4
    rows = totals.pop("rows")
    return {"rows": rows, **{key: round(value / rows, 4) if rows else None for key, value in totals.items()}}


def build(raw_root: Path = RAW_ROOT) -> dict[str, Any]:
    from scripts.ssi_independent_pipeline import FRACTION_ANCHORS

    points = run_points(raw_root)
    if not points:
        raise RuntimeError("SSI_VOLUME_CURVE_NO_INTRADAY_RUNS")
    days = sorted({point["day"] for point in points})
    split = days[len(days) // 2]
    train = [point for point in points if point["day"] < split]
    test = [point for point in points if point["day"] >= split]
    anchors = fit(points)
    return {
        "schema_version": 1,
        "adr": "ADR-044",
        "production_effect": False,
        "curve_version": f"ssi-volume-curve-{days[-1]}-v1",
        "definition": (
            "median over runs of the median over symbols of (sum of the session's 5-minute bars seen by the run) / "
            "(final daily volume), per run-time cluster; 09:15 share 0; lunch flat; 14:55 share 1"
        ),
        "fitted_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "fit": {"from": days[0], "to": days[-1], "days": len(days), "runs": len(points),
                "symbols_per_run_min": min(len(point["rows"]) for point in points)},
        "anchors": anchors,
        "production_anchors": [list(anchor) for anchor in FRACTION_ANCHORS],
        "in_sample": evaluate(points, FRACTION_ANCHORS, anchors),
        "out_of_sample": {
            "fit_days_before": split, "test_days_from": split, "test_runs": len(test),
            "anchors": fit(train),
            **evaluate(test, FRACTION_ANCHORS, fit(train)),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help=f"write {OUTPUT.relative_to(ROOT)}")
    args = parser.parse_args()
    result = build()
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.write:
        OUTPUT.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
