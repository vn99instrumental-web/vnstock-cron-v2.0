"""Seed the ADR-044 intraday snapshots from the git history of the SSI serving.

Until ADR-056 (25/12/2026) every published SSI run committed
``output/serving/ssi/current/today/<profile>.json`` to ``main``, so the intraday rows
that the ledger later replaced are still in its history. This one-off tool reads them
back and appends them with ``source = git_history_backfill``. Later runs write their
own intraday ledger and need no backfill.

* Only intraday rows (``collection_cadence = intraday``, run before 15:00) are taken.
* A session is skipped when any intraday row was calculated by another
  ``calculation_version`` or ``signal_definition_version`` than the session's
  official end-of-day row: the comparison must not mix code versions.
* The volume-curve shadow is rebuilt only when the row's own production score,
  decision and ``of_phasefix`` are reproduced exactly from its stored signals with
  today's profile weights; otherwise the shadow fields stay empty.

Read-only on git; writes only ``output/history/ssi-independent/intraday``.
"""
from __future__ import annotations

import argparse
import json
import subprocess
from collections import defaultdict
from pathlib import Path
from typing import Any

from scripts import ssi_intraday_stability as stability
from scripts.ssi_independent_pipeline import (
    CONFIG_PATH, SSI_HISTORY, SSI_INTRADAY_HISTORY, V4_SCORER, curve_fraction, expected_fraction, factor_values,
    finalize_trade, finite, phase_points, profile_scorer, score_factors, volume_curve_shadow,
)

ROOT = Path(__file__).resolve().parents[1]
TODAY_ROOT = "output/serving/ssi/current/today"


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def rebuild_shadow(row: dict[str, Any], config: dict[str, Any], curve: dict[str, Any]) -> dict[str, Any] | None:
    profile = (config.get("profiles") or {}).get(row.get("scoring_version"))
    signals = row.get("signals")
    # The volume-curve shadow only exists in the v4 formula (ADR-058: v5 has no ``of_phasefix``).
    if not profile or not isinstance(signals, dict) or profile_scorer(profile) != V4_SCORER:
        return None
    include_extras = bool(profile["extras"])
    weights, thresholds = profile["weights"], config["decision_thresholds"]
    extras = {"ff_intra_flag_pts": row.get("ff_intra_flag_pts") or 0, "of_bp_pts": row.get("of_bp_pts") or 0}
    regime = str(row.get("regime") or "UNKNOWN")
    check = finalize_trade(
        score_factors(factor_values(signals, "trade", include_extras=include_extras), regime, weights, bonus=include_extras),
        extras, thresholds, enabled=include_extras,
    )
    spike = finite((row.get("indicator_evidence") or {}).get("of_vol_spike_pct"))
    if (check["score"] != row.get("score_trade") or check["decision"] != row.get("decision")
            or phase_points(spike, expected_fraction(row.get("snap_time"))) != signals.get("of_phasefix")):
        return None
    phase = phase_points(spike, curve_fraction(row.get("snap_time"), curve["anchors"]))
    shadow = finalize_trade(
        score_factors(factor_values({**signals, "of_phasefix": phase}, "trade", include_extras=include_extras),
                      regime, weights, bonus=include_extras),
        extras, thresholds, enabled=include_extras,
    )
    return {"of_phasefix_curve_shadow": phase, "score_trade_curve_shadow": shadow["score"],
            "decision_curve_shadow": shadow["decision"]}


def official_versions(history: Path = SSI_HISTORY) -> dict[str, set[tuple[Any, Any]]]:
    """Code versions of each session's official end-of-day rows."""
    found: dict[str, set[tuple[Any, Any]]] = defaultdict(set)
    for path in sorted(history.glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                if row.get("snap_time") == stability.FINAL_SNAP:
                    found[str(row["signal_date"])].add((row.get("calculation_version"), row.get("signal_definition_version")))
    return found


def collect(since: str, ref: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    curve = volume_curve_shadow()
    commits = _git("log", ref, f"--since={since}", "--format=%H", "--", TODAY_ROOT).split()
    finals = official_versions()
    by_release: dict[str, list[dict[str, Any]]] = {}
    seen: set[tuple[str, str]] = set()
    for commit in reversed(commits):
        for name in _git("ls-tree", "--name-only", commit, f"{TODAY_ROOT}/").split():
            try:
                payload = json.loads(_git("show", f"{commit}:{name}"))
            except (subprocess.CalledProcessError, ValueError):
                continue
            rows = [row for row in payload.get("signals") or [] if isinstance(row, dict)]
            if not rows or rows[0].get("collection_cadence") != "intraday" or str(rows[0].get("snap_time")) >= stability.FINAL_SNAP:
                continue
            release = str(rows[0].get("raw_release_id") or "")
            version = str(rows[0].get("scoring_version") or "")
            if release and (release, version) not in seen:
                seen.add((release, version))
                by_release.setdefault(release, []).extend(rows)
    kept: list[dict[str, Any]] = []
    report = {"releases_seen": len(by_release), "sessions_skipped_code_change": [], "rows": 0, "shadow_rebuilt": 0}
    skipped: set[str] = set()
    for release, rows in sorted(by_release.items()):
        day = str(rows[0].get("signal_date"))
        versions = {(row.get("calculation_version"), row.get("signal_definition_version")) for row in rows}
        if day not in finals or not versions <= finals[day] or len(finals[day]) != 1:
            skipped.add(day)
            continue
        for row in rows:
            shadow = rebuild_shadow(row, config, curve) if curve else None
            report["shadow_rebuilt"] += shadow is not None
            kept.append({**row, **(shadow or {})})
    report["rows"] = len(kept)
    report["sessions_skipped_code_change"] = sorted(skipped)
    return kept, report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--since", default="2026-12-01")
    parser.add_argument("--ref", default="origin/main")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    rows, report = collect(args.since, args.ref)
    if args.write:
        report["written"] = stability.append_snapshot(SSI_INTRADAY_HISTORY, rows, source="git_history_backfill")
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
