"""Keep SSI serving monotonic by market observation, including intraday time."""
from __future__ import annotations

import argparse
import json
import os
import re
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RELEASE_RE = re.compile(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}")
VERSION_RE = re.compile(r"ssi-v4\.(?:17|18|19)(?:-shadow)?-independent")


def _read(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"SSI_FRESHNESS_INVALID_JSON_OBJECT:{path}")
    return value


def _observation(day: Any, snap: Any) -> datetime:
    if not isinstance(day, str) or not isinstance(snap, str):
        raise ValueError("SSI_FRESHNESS_MISSING_OBSERVATION")
    if not re.fullmatch(r"[0-9]{2}:[0-9]{2}(?::[0-9]{2})?", snap):
        raise ValueError(f"SSI_FRESHNESS_INVALID_SNAP_TIME:{snap}")
    try:
        return datetime.combine(date.fromisoformat(day), time.fromisoformat(snap))
    except ValueError as exc:
        raise ValueError(f"SSI_FRESHNESS_INVALID_OBSERVATION:{day}:{snap}") from exc


def assess(root: Path, raw_release_id: str) -> dict[str, Any]:
    if not RELEASE_RE.fullmatch(raw_release_id):
        raise ValueError(f"SSI_FRESHNESS_INVALID_RELEASE_ID:{raw_release_id}")
    manifest = _read(root / "output" / "ssi" / "raw" / "releases" / raw_release_id / "manifest.json")
    if manifest.get("release_id") != raw_release_id:
        raise ValueError("SSI_FRESHNESS_RELEASE_ID_MISMATCH")
    candidate_date = manifest.get("market_signal_date")
    candidate_snap = manifest.get("market_snap_time")
    if candidate_date != manifest.get("signal_date"):
        raise ValueError("SSI_FRESHNESS_MANIFEST_DATE_MISMATCH")
    candidate = _observation(candidate_date, candidate_snap)

    serving = root / "output" / "serving" / "ssi" / "current"
    metadata_path = serving / "metadata.json"
    if not metadata_path.exists():
        if serving.exists() and any(serving.iterdir()):
            raise ValueError("SSI_FRESHNESS_METADATA_MISSING")
        current = None
    else:
        metadata = _read(metadata_path)
        version = metadata.get("primary_version") or metadata.get("version")
        if not isinstance(version, str) or not VERSION_RE.fullmatch(version):
            raise ValueError("SSI_FRESHNESS_INVALID_SERVING_VERSION")
        today = _read(serving / "today" / f"{version}.json")
        rows = today.get("signals")
        if not isinstance(rows, list) or not rows:
            raise ValueError("SSI_FRESHNESS_EMPTY_SERVING")
        observations = {
            _observation(row.get("signal_date"), row.get("snap_time"))
            for row in rows
            if isinstance(row, dict)
        }
        if len(observations) != 1 or len(rows) != sum(isinstance(row, dict) for row in rows):
            raise ValueError("SSI_FRESHNESS_INCONSISTENT_SERVING_OBSERVATIONS")
        current = observations.pop()
        if metadata.get("signal_date") != current.date().isoformat() or today.get("signal_date") != current.date().isoformat():
            raise ValueError("SSI_FRESHNESS_SERVING_DATE_MISMATCH")

    publish = current is None or candidate >= current
    return {
        "publish": publish,
        "raw_release_id": raw_release_id,
        "candidate_observation": candidate.isoformat(timespec="minutes"),
        "current_observation": current.isoformat(timespec="minutes") if current else None,
        "reason": "current_or_newer" if publish else "older_market_observation",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Check SSI market observation before publishing serving")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--raw-release-id", required=True)
    args = parser.parse_args()
    result = assess(args.root, args.raw_release_id)
    print(json.dumps(result, sort_keys=True))
    if output_path := os.environ.get("GITHUB_OUTPUT"):
        with Path(output_path).open("a", encoding="utf-8") as output:
            output.write(f"publish={str(result['publish']).lower()}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
