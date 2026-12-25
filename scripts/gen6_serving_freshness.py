"""Apply the ADR-043 publication rule to Gen 6's own serving.

Gen 6 calculates on the SSI raw release of the same cycle (ADR-018). It must keep a
closed session final exactly like SSI does, otherwise a Sunday weekly or a holiday run
would rewrite Gen 6's Friday while SSI keeps it, and the parity measurement and the
retirement gate would record a mismatch that is only a publication difference.

The rule itself lives in ``scripts.ssi_serving_freshness.decide``: Gen 6 reads SSI's
module (allowed direction); SSI never reads Gen 6. What is already official comes from
Gen 6's own ledger, written together with its screens in every publish (ADR-056).
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from scripts.ssi_serving_freshness import collected_local_date, decide, emit, observation, read_candidate

ROOT = Path(__file__).resolve().parents[1]


def _row_release(row: dict[str, Any]) -> str | None:
    return row.get("raw_release_id") or (row.get("breakdown") or {}).get("raw_release_id")


def current_publication(root: Path) -> tuple[datetime | None, set[str | None]]:
    """Newest observation in the ledger and the raw release published last for it; (None, empty) before the first.

    A day's file keeps every run of that day in publishing order, so among the runs of the
    newest observation (an evening run and the 23:30 one) the last line is the official one.
    """
    days = sorted((root / "output" / "history" / "vnstock6" / "predictions").glob("*.jsonl"))
    if not days:
        return None, set()
    newest, release = None, None
    with days[-1].open(encoding="utf-8") as lines:
        for line in lines:
            if not line.strip():
                continue
            row = json.loads(line)
            seen = observation(row.get("signal_date"), row.get("snap_time"))
            if newest is None or seen >= newest:
                newest, release = seen, _row_release(row)
    if newest is None:
        raise ValueError(f"GEN6_FRESHNESS_EMPTY_LEDGER:{days[-1].name}")
    return newest, {release}


def assess(root: Path, raw_release_id: str, *, allow_final_session_rewrite: bool = False) -> dict[str, Any]:
    manifest, candidate = read_candidate(root, raw_release_id)
    collected_date = collected_local_date(manifest, raw_release_id)
    current, current_release_ids = current_publication(root)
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
