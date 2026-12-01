"""Non-blocking drift monitor for independently collected Gen6 and SSI outputs."""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
VERSION_MAP = {
    "v6.4.17": "ssi-v4.17-independent",
    "v6.4.18": "ssi-v4.18-independent",
    "v6.4.19-shadow": "ssi-v4.19-shadow-independent",
}
SIGNALS = {
    "willr_mr", "bb_mr", "overext_ema", "rs_reversal", "deep_dd", "dist_52w",
    "trend_st", "vol_ratio_h", "ff_net", "of_phasefix", "prop_5d", "insider",
    "depth_wall", "fund_core", "cf_core", "growth_core", "mkt_context",
}


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _equal(left: Any, right: Any) -> bool:
    if left is None or right is None:
        return left is right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return math.isclose(float(left), float(right), rel_tol=0, abs_tol=1e-9)
    return left == right


def monitor(root: Path = ROOT) -> dict[str, Any]:
    versions, total_signal, total_score, total_decision, input_drift = {}, 0, 0, 0, False
    for gen6_version, ssi_version in VERSION_MAP.items():
        gen6 = _read(root / "output" / "serving" / "vnstock6" / "current" / "today" / f"{gen6_version}.json").get("signals", [])
        ssi = _read(root / "output" / "serving" / "ssi" / "current" / "today" / f"{ssi_version}.json").get("signals", [])
        gen6_by = {str(row.get("symbol")): row for row in gen6}
        ssi_by = {str(row.get("symbol")): row for row in ssi}
        gen6_dates = {str(row.get("signal_date") or "") for row in gen6_by.values()}
        ssi_dates = {str(row.get("signal_date") or "") for row in ssi_by.values()}
        gen6_snaps = {str((row.get("breakdown") or {}).get("snap_time") or row.get("snap_time") or "") for row in gen6_by.values()}
        ssi_snaps = {str(row.get("snap_time") or "") for row in ssi_by.values()}
        comparable_input = gen6_dates == ssi_dates and len(gen6_dates) == 1 and gen6_snaps == ssi_snaps and len(gen6_snaps) == 1
        if not comparable_input:
            input_drift = True
        signal_mismatches = score_mismatches = decision_mismatches = 0
        compared = sorted(set(gen6_by) & set(ssi_by)) if comparable_input else []
        for symbol in compared:
            gen6_row, ssi_row = gen6_by[symbol], ssi_by[symbol]
            breakdown = gen6_row.get("breakdown") or {}
            for signal in SIGNALS:
                if not _equal(breakdown.get(f"s_{signal}"), (ssi_row.get("signals") or {}).get(signal)):
                    signal_mismatches += 1
            for field in ("score_trade", "score_hold"):
                if not _equal(breakdown.get(field, gen6_row.get(field)), ssi_row.get(field)):
                    score_mismatches += 1
            if gen6_row.get("decision", breakdown.get("decision")) != ssi_row.get("decision"):
                decision_mismatches += 1
        total_signal += signal_mismatches
        total_score += score_mismatches
        total_decision += decision_mismatches
        versions[gen6_version] = {
            "ssi_version": ssi_version, "gen6_dates": sorted(gen6_dates), "ssi_dates": sorted(ssi_dates), "gen6_snaps": sorted(gen6_snaps), "ssi_snaps": sorted(ssi_snaps),
            "input_comparable": comparable_input, "compared_symbols": len(compared),
            "signal_mismatches": signal_mismatches, "score_mismatches": score_mismatches,
            "decision_mismatches": decision_mismatches,
        }
    status = "INPUT_DRIFT" if input_drift else ("CALCULATION_DRIFT" if total_signal + total_score + total_decision else "PASS")
    report = {
        "schema_version": 1, "generated_at": datetime.now(timezone.utc).isoformat(), "status": status,
        "blocking": False, "versions": versions,
        "totals": {"signal_mismatches": total_signal, "score_mismatches": total_score, "decision_mismatches": total_decision},
    }
    path = root / "comparison" / "gen6-ssi-drift.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    print(json.dumps(monitor(), sort_keys=True))
