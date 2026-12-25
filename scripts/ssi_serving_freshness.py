"""Keep SSI serving monotonic by market observation and keep a closed session final.

What is already official is read from SSI's own ledger: every publish writes the ledger
and the screens together (ADR-056), so the newest ledger day is what the dashboard shows.

ADR-043: one official version per market session.

* A newer market observation (later day, or later intraday time) always publishes.
* An older one never does.
* An equal observation publishes only when it cannot change the official record of
  a closed session:
  - the ledger already comes from this very raw release (calculation-only retry);
  - or the release was collected on the market day itself (ICT), e.g. the 23:30
    daily replacing an earlier evening run of the same session;
  - or the owner explicitly asked for a rewrite (``--allow-final-session-rewrite``).
  A later collection of a closed session (Sunday weekly, a holiday run, a next-morning
  re-run) keeps its raw release for audit but does not rewrite the ledger or serving.
"""
from __future__ import annotations

import argparse
import json
import os
import re
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[1]
ICT = timezone(timedelta(hours=7))
RELEASE_RE = re.compile(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}")


def _read(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"SSI_FRESHNESS_INVALID_JSON_OBJECT:{path}")
    return value


def observation(day: Any, snap: Any) -> datetime:
    if not isinstance(day, str) or not isinstance(snap, str):
        raise ValueError("SSI_FRESHNESS_MISSING_OBSERVATION")
    if not re.fullmatch(r"[0-9]{2}:[0-9]{2}(?::[0-9]{2})?", snap):
        raise ValueError(f"SSI_FRESHNESS_INVALID_SNAP_TIME:{snap}")
    try:
        return datetime.combine(date.fromisoformat(day), time.fromisoformat(snap))
    except ValueError as exc:
        raise ValueError(f"SSI_FRESHNESS_INVALID_OBSERVATION:{day}:{snap}") from exc


def collected_local_date(manifest: dict[str, Any], release_id: str) -> date:
    """ICT calendar day on which the raw release was collected."""
    for key in ("collected_at", "created_at"):
        value = manifest.get(key)
        if isinstance(value, str) and value:
            try:
                stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError(f"SSI_FRESHNESS_INVALID_COLLECTED_AT:{value}") from exc
            if stamp.tzinfo is None:
                raise ValueError(f"SSI_FRESHNESS_NAIVE_COLLECTED_AT:{value}")
            return stamp.astimezone(ICT).date()
    stamp = datetime.strptime(release_id[:16], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    return stamp.astimezone(ICT).date()


def read_candidate(root: Path, raw_release_id: str) -> tuple[dict[str, Any], datetime]:
    if not RELEASE_RE.fullmatch(raw_release_id):
        raise ValueError(f"SSI_FRESHNESS_INVALID_RELEASE_ID:{raw_release_id}")
    manifest = _read(root / "output" / "ssi" / "raw" / "releases" / raw_release_id / "manifest.json")
    if manifest.get("release_id") != raw_release_id:
        raise ValueError("SSI_FRESHNESS_RELEASE_ID_MISMATCH")
    candidate_date = manifest.get("market_signal_date")
    if candidate_date != manifest.get("signal_date"):
        raise ValueError("SSI_FRESHNESS_MANIFEST_DATE_MISMATCH")
    return manifest, observation(candidate_date, manifest.get("market_snap_time"))


def decide(
    *, candidate: datetime, candidate_release_id: str, collected_date: date,
    current: datetime | None, current_release_ids: Iterable[str | None],
    allow_final_session_rewrite: bool = False,
) -> tuple[bool, str]:
    """The ADR-043 publication rule, shared by SSI and Gen 6."""
    if current is None:
        return True, "first_publish"
    if candidate > current:
        return True, "newer_market_observation"
    if candidate < current:
        return False, "older_market_observation"
    if set(current_release_ids) == {candidate_release_id}:
        return True, "same_release_retry"
    if collected_date == candidate.date():
        return True, "same_day_recollection"
    if allow_final_session_rewrite:
        return True, "owner_requested_final_session_rewrite"
    return False, "session_already_final"


def current_publication(root: Path) -> tuple[datetime | None, set[str | None]]:
    """Observation and raw release of the newest session in the ledger; (None, empty) before the first one."""
    days = sorted((root / "output" / "history" / "ssi-independent" / "predictions").glob("*.jsonl"))
    if not days:
        return None, set()
    with days[-1].open(encoding="utf-8") as lines:
        rows = [json.loads(line) for line in lines if line.strip()]
    if not rows:
        raise ValueError(f"SSI_FRESHNESS_EMPTY_LEDGER:{days[-1].name}")
    observations = {observation(row.get("signal_date"), row.get("snap_time")) for row in rows}
    if len(observations) != 1:
        raise ValueError(f"SSI_FRESHNESS_INCONSISTENT_LEDGER_OBSERVATIONS:{days[-1].name}")
    current = observations.pop()
    if current.date().isoformat() != days[-1].stem:
        raise ValueError(f"SSI_FRESHNESS_LEDGER_DATE_MISMATCH:{days[-1].name}")
    return current, {row.get("raw_release_id") for row in rows}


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
        "publish": publish,
        "reason": reason,
        "raw_release_id": raw_release_id,
        "candidate_observation": candidate.isoformat(timespec="minutes"),
        "candidate_collected_date_ict": collected_date.isoformat(),
        "current_observation": current.isoformat(timespec="minutes") if current else None,
        "current_raw_release_ids": sorted(str(value) for value in current_release_ids),
    }


def emit(result: dict[str, Any]) -> None:
    """Print the decision and hand ``publish``/``reason`` to GitHub Actions."""
    print(json.dumps(result, sort_keys=True))
    if output_path := os.environ.get("GITHUB_OUTPUT"):
        with Path(output_path).open("a", encoding="utf-8") as output:
            output.write(f"publish={str(result['publish']).lower()}\n")
            output.write(f"reason={result['reason']}\n")
    if summary_path := os.environ.get("GITHUB_STEP_SUMMARY"):
        verdict = "publishes" if result["publish"] else "keeps the current serving"
        with Path(summary_path).open("a", encoding="utf-8") as summary:
            summary.write(
                f"Release `{result['raw_release_id']}` ({result['candidate_observation']}) {verdict}: "
                f"`{result['reason']}` (current {result['current_observation']}).\n"
            )


def main() -> int:
    parser = argparse.ArgumentParser(description="Check SSI market observation before publishing serving")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--raw-release-id", required=True)
    parser.add_argument("--allow-final-session-rewrite", action="store_true",
                        help="owner-requested rewrite of a closed session by a later collection")
    args = parser.parse_args()
    emit(assess(args.root, args.raw_release_id, allow_final_session_rewrite=args.allow_final_session_rewrite))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
