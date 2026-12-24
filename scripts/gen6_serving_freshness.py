"""Apply the ADR-043 publication rule to Gen 6's own serving.

Gen 6 calculates on the SSI raw release of the same cycle (ADR-018). It must keep a
closed session final exactly like SSI does, otherwise a Sunday weekly or a holiday run
would rewrite Gen 6's Friday while SSI keeps it, and the parity measurement and the
retirement gate would record a mismatch that is only a publication difference.

The rule itself lives in ``scripts.ssi_serving_freshness.decide``: Gen 6 reads SSI's
module (allowed direction); SSI never reads Gen 6.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from scripts.ssi_serving_freshness import collected_local_date, decide, emit, observation, read_candidate

ROOT = Path(__file__).resolve().parents[1]
GEN6_VERSIONS = ("v6.4.19-shadow", "v6.4.18", "v6.4.17")


def _row_release(row: dict[str, Any]) -> str | None:
    return row.get("raw_release_id") or (row.get("breakdown") or {}).get("raw_release_id")


def current_serving(root: Path) -> tuple[datetime | None, set[str | None]]:
    today_root = root / "output" / "serving" / "vnstock6" / "current" / "today"
    rows: list[Any] = []
    for version in GEN6_VERSIONS:
        path = today_root / f"{version}.json"
        if not path.exists():
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or not isinstance(payload.get("signals"), list):
            raise ValueError(f"GEN6_FRESHNESS_INVALID_SERVING:{version}")
        rows.extend(payload["signals"])
    if not rows:
        return None, set()
    if len(rows) != sum(isinstance(row, dict) for row in rows):
        raise ValueError("GEN6_FRESHNESS_INCONSISTENT_SERVING_OBSERVATIONS")
    observations = {observation(row.get("signal_date"), row.get("snap_time")) for row in rows}
    if len(observations) != 1:
        raise ValueError("GEN6_FRESHNESS_INCONSISTENT_SERVING_OBSERVATIONS")
    return observations.pop(), {_row_release(row) for row in rows}


def assess(root: Path, raw_release_id: str, *, allow_final_session_rewrite: bool = False) -> dict[str, Any]:
    manifest, candidate = read_candidate(root, raw_release_id)
    collected_date = collected_local_date(manifest, raw_release_id)
    current, current_release_ids = current_serving(root)
    publish, reason = decide(
        candidate=candidate, candidate_release_id=raw_release_id, collected_date=collected_date,
        current=current, current_release_ids=current_release_ids,
        allow_final_session_rewrite=allow_final_session_rewrite,
    )
    return {
        "engine": "gen6",
        "publish": publish,
        "reason": reason,
        "raw_release_id": raw_release_id,
        "candidate_observation": candidate.isoformat(timespec="minutes"),
        "candidate_collected_date_ict": collected_date.isoformat(),
        "current_observation": current.isoformat(timespec="minutes") if current else None,
        "current_raw_release_ids": sorted(str(value) for value in current_release_ids),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Check the shared observation before publishing Gen 6 serving")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--raw-release-id", required=True)
    parser.add_argument("--allow-final-session-rewrite", action="store_true")
    args = parser.parse_args()
    emit(assess(args.root, args.raw_release_id, allow_final_session_rewrite=args.allow_final_session_rewrite))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
