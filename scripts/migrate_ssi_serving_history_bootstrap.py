"""Create the immutable, past-only SSI dashboard history snapshot once.

This manual migration reads the restored Gen 6 serving history only while
building the snapshot. Production SSI reads only the copied SSI namespace.
The snapshot is display-only and never participates in current SSI scoring.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = ROOT / "output" / "serving" / "vnstock6" / "current" / "history"
OUTPUT_ROOT = ROOT / "output" / "serving" / "ssi" / "history-bootstrap"
NAMESPACE = "ssi-independent-serving-history-bootstrap"
VERSION_PAIRS = (
    ("v6.4.17", "ssi-v4.17-independent"),
    ("v6.4.18", "ssi-v4.18-independent"),
    ("v6.4.19-shadow", "ssi-v4.19-shadow-independent"),
)
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")


def _json_bytes(value: Any, *, pretty: bool = False) -> bytes:
    if pretty:
        text = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    else:
        text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return text.encode("utf-8")


def _read_history(path: Path, expected_version: str) -> list[dict[str, Any]]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or value.get("version") != expected_version or not isinstance(value.get("rows"), list):
        raise ValueError(f"SSI_SERVING_HISTORY_SOURCE_SCHEMA:{expected_version}")
    return [row for row in value["rows"] if isinstance(row, dict)]


def _snapshot_rows(
    rows: list[dict[str, Any]],
    *,
    cutoff: date,
    source_version: str,
    ssi_version: str,
) -> list[dict[str, Any]]:
    latest: dict[tuple[str, str], dict[str, Any]] = {}
    for source in rows:
        signal_date = str(source.get("signal_date") or "")
        symbol = str(source.get("symbol") or "").upper()
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", signal_date) or date.fromisoformat(signal_date) >= cutoff:
            continue
        if not re.fullmatch(r"[A-Z0-9]{2,12}", symbol):
            continue
        item = dict(source)
        snap_time = str(item.get("snap_time") or "")
        item["id"] = item.get("id") or f"ssi-history-bootstrap|{ssi_version}|{signal_date}|{symbol}|{snap_time or 'close'}"
        item["symbol"] = symbol
        item["scoring_version"] = ssi_version
        breakdown = dict(item.get("breakdown") or {})
        breakdown.update({
            "pred_id": breakdown.get("pred_id") or item["id"],
            "display_source": "ssi_history_bootstrap",
            "calculation_engine": "historical_gen6_import",
            "calculation_version": source_version,
            "historical_only": True,
            "runtime_gen6_dependency": False,
            "is_ssi_native": False,
        })
        item["breakdown"] = breakdown
        key = (signal_date, symbol)
        previous = latest.get(key)
        if previous is None or snap_time >= str(previous.get("snap_time") or ""):
            latest[key] = item
    return [latest[key] for key in sorted(latest)]


def _pointer(output_root: Path) -> dict[str, Any] | None:
    path = output_root / "current.json"
    if not path.is_file():
        return None
    value = json.loads(path.read_text(encoding="utf-8"))
    return value if isinstance(value, dict) else None


def migrate(
    *,
    cutoff: date,
    source_commit: str,
    source_root: Path = SOURCE_ROOT,
    output_root: Path = OUTPUT_ROOT,
    supersede: str | None = None,
) -> dict[str, Any]:
    """Copy past-only Gen 6 display rows once.

    ``supersede`` must name the bootstrap currently pointed to; only then is a
    new snapshot with a later cutoff allowed to replace the pointer. The older
    snapshot stays on disk unchanged for audit.
    """
    source_commit = source_commit.lower()
    if not COMMIT_RE.fullmatch(source_commit):
        raise ValueError("SSI_SERVING_HISTORY_SOURCE_COMMIT_INVALID")

    snapshots: dict[str, tuple[str, list[dict[str, Any]]]] = {}
    row_hashes = []
    for source_version, ssi_version in VERSION_PAIRS:
        rows = _snapshot_rows(
            _read_history(source_root / f"{source_version}.json", source_version),
            cutoff=cutoff,
            source_version=source_version,
            ssi_version=ssi_version,
        )
        if not rows:
            raise ValueError(f"SSI_SERVING_HISTORY_EMPTY:{ssi_version}")
        row_hash = hashlib.sha256(_json_bytes(rows)).hexdigest()
        snapshots[ssi_version] = (source_version, rows)
        row_hashes.append((ssi_version, row_hash))

    fingerprint = hashlib.sha256(_json_bytes({
        "cutoff_date": cutoff.isoformat(),
        "source_commit": source_commit,
        "row_hashes": row_hashes,
    })).hexdigest()
    bootstrap_id = f"serving-history-{cutoff.strftime('%Y%m%d')}-{fingerprint[:8]}"
    final = output_root / bootstrap_id
    current = _pointer(output_root)
    superseded: dict[str, Any] | None = None
    if current is not None and current.get("bootstrap_id") == bootstrap_id:
        return json.loads((final / "manifest.json").read_text(encoding="utf-8"))
    if current is not None:
        if not supersede or current.get("bootstrap_id") != supersede:
            raise RuntimeError("SSI_SERVING_HISTORY_BOOTSTRAP_ALREADY_INITIALIZED")
        if str(current.get("cutoff_date") or "") >= cutoff.isoformat():
            raise RuntimeError("SSI_SERVING_HISTORY_SUPERSEDE_NEEDS_LATER_CUTOFF")
        superseded = {"bootstrap_id": current.get("bootstrap_id"), "cutoff_date": current.get("cutoff_date")}

    output_root.mkdir(parents=True, exist_ok=True)
    if final.exists():
        manifest = json.loads((final / "manifest.json").read_text(encoding="utf-8"))
    else:
        staging = output_root / f".staging-{bootstrap_id}"
        if staging.exists():
            raise FileExistsError(f"SSI_SERVING_HISTORY_STAGING_EXISTS:{bootstrap_id}")
        staging.mkdir()
        datasets = []
        for ssi_version, (source_version, rows) in snapshots.items():
            relative = f"{ssi_version}.json.gz"
            payload = {
                "schema_version": 1,
                "namespace": NAMESPACE,
                "bootstrap_id": bootstrap_id,
                "cutoff_date": cutoff.isoformat(),
                "historical_only": True,
                "immutable": True,
                "runtime_gen6_dependency": False,
                "migration_origin": "gen6_serving_history_one_time",
                "version": ssi_version,
                "rows": rows,
            }
            body = gzip.compress(_json_bytes(payload), compresslevel=9, mtime=0)
            (staging / relative).write_bytes(body)
            datasets.append({
                "version": ssi_version,
                "source_version": source_version,
                "path": relative,
                "rows": len(rows),
                "bytes": len(body),
                "sha256": hashlib.sha256(body).hexdigest(),
            })
        manifest = {
            "schema_version": 1,
            "namespace": NAMESPACE,
            "bootstrap_id": bootstrap_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "cutoff_date": cutoff.isoformat(),
            "historical_only": True,
            "immutable": True,
            "runtime_gen6_dependency": False,
            "migration_origin": "gen6_serving_history_one_time",
            "migration_policy": "copy_once_rows_strictly_before_cutoff",
            "source_commit": source_commit,
            "supersedes": superseded,
            "datasets": datasets,
        }
        (staging / "manifest.json").write_bytes(_json_bytes(manifest, pretty=True))
        staging.rename(final)

    pointer = {
        "schema_version": 1,
        "bootstrap_id": bootstrap_id,
        "path": f"{bootstrap_id}/manifest.json",
        "cutoff_date": cutoff.isoformat(),
        "historical_only": True,
        "immutable": True,
        "runtime_gen6_dependency": False,
    }
    temporary = output_root / ".current.json.tmp"
    temporary.write_bytes(_json_bytes(pointer, pretty=True))
    os.replace(temporary, output_root / "current.json")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cutoff-date", required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--supersede", default=None, help="Bootstrap id currently pointed to, to replace it")
    args = parser.parse_args()
    result = migrate(
        cutoff=date.fromisoformat(args.cutoff_date),
        source_commit=args.source_commit,
        supersede=args.supersede,
    )
    print(json.dumps({
        "bootstrap_id": result["bootstrap_id"],
        "cutoff_date": result["cutoff_date"],
        "datasets": [
            {"version": item["version"], "rows": item["rows"], "bytes": item["bytes"]}
            for item in result["datasets"]
        ],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
