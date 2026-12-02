"""One-time, past-only migration from the legacy Gen6 raw cache into SSI storage.

The resulting immutable files are owned by SSI. Production SSI code never
opens the source paths and remains operational when Gen6 is disabled.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from scripts.ssi_raw_store import BOOTSTRAP_ROOT, content_hash, row_date, write_jsonl

ROOT = Path(__file__).resolve().parents[1]
LEGACY_EQUITY_ROOT = ROOT / "output" / "ohlc"
LEGACY_INDEX_PATH = ROOT / "output" / "market" / "vnindex.json"
SLOW_BOOTSTRAP_DATASETS = (
    "fundamental/balance-sheet.jsonl.gz",
    "fundamental/income-statement.jsonl.gz",
    "fundamental/cash-flow.jsonl.gz",
    "market/proprietary-flow.jsonl",
    "market/insider-deal.jsonl",
)


def _read_rows(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    return [row for row in payload if isinstance(row, dict)] if isinstance(payload, list) else []


def _historical(rows: list[dict[str, Any]], cutoff: date) -> list[dict[str, Any]]:
    by_day = {}
    for row in rows:
        observed = row_date(row)
        if observed is not None and observed < cutoff:
            item = {key: value for key, value in row.items() if key not in {"pipeline_generation", "score", "decision", "signal"}}
            item["date"] = observed.isoformat()
            by_day[item["date"]] = item
    return [by_day[key] for key in sorted(by_day)]


def _verified_slow_datasets(source_release: Path, cutoff: date) -> tuple[list[dict[str, Any]], str]:
    manifest = json.loads((source_release / "manifest.json").read_text(encoding="utf-8"))
    created_at = datetime.fromisoformat(str(manifest["created_at"]).replace("Z", "+00:00"))
    if created_at.date() >= cutoff:
        raise ValueError("SSI_HISTORY_BOOTSTRAP_SOURCE_NOT_HISTORICAL")
    source_release_id = str(manifest.get("release_id") or "")
    if source_release.name != source_release_id:
        raise ValueError("SSI_HISTORY_BOOTSTRAP_SOURCE_ID_MISMATCH")
    declared = {str(item.get("path") or ""): item for item in manifest.get("datasets") or []}
    copied = []
    for relative in SLOW_BOOTSTRAP_DATASETS:
        item = declared.get(relative)
        if not item:
            continue
        path = source_release / relative
        body = path.read_bytes()
        if not relative.endswith(".gz"):
            body = body.replace(b"\r\n", b"\n")
        if len(body) != int(item["bytes"]):
            raise ValueError(f"SSI_HISTORY_BOOTSTRAP_SOURCE_SIZE_MISMATCH:{relative}")
        if hashlib.sha256(body).hexdigest() != str(item["sha256"]):
            raise ValueError(f"SSI_HISTORY_BOOTSTRAP_SOURCE_HASH_MISMATCH:{relative}")
        copied.append({**item, "path": relative, "body": body})
    if not copied:
        raise ValueError("SSI_HISTORY_BOOTSTRAP_SOURCE_HAS_NO_SLOW_DATA")
    return copied, source_release_id


def migrate(*, cutoff: date, output_root: Path = BOOTSTRAP_ROOT, equity_root: Path = LEGACY_EQUITY_ROOT, index_path: Path = LEGACY_INDEX_PATH, slow_source_release: Path | None = None) -> dict[str, Any]:
    equity = []
    for path in sorted(equity_root.glob("*.json")):
        symbol = path.stem.upper()
        rows = _historical(_read_rows(path), cutoff)
        if rows:
            equity.append({
                "schema_version": 1, "source": "SSI_HISTORY_BOOTSTRAP", "endpoint": "ohlcv",
                "symbol": symbol, "status": "success", "row_count": len(rows),
                "raw_sha256": content_hash(rows), "rows": rows,
            })
    index_rows = _historical(_read_rows(index_path), cutoff)
    index = [{
        "schema_version": 1, "source": "SSI_HISTORY_BOOTSTRAP", "endpoint": "index_ohlcv",
        "symbol": "VNINDEX", "status": "success" if index_rows else "empty", "row_count": len(index_rows),
        "raw_sha256": content_hash(index_rows), "rows": index_rows,
    }]
    slow_datasets: list[dict[str, Any]] = []
    slow_source_release_id = None
    if slow_source_release is not None:
        slow_datasets, slow_source_release_id = _verified_slow_datasets(slow_source_release, cutoff)
    fingerprint = content_hash({
        "cutoff": cutoff.isoformat(),
        "equity": [(row["symbol"], row["raw_sha256"]) for row in equity],
        "index": index[0]["raw_sha256"],
        "slow": [(item["path"], item["sha256"]) for item in slow_datasets],
    })
    bootstrap_id = f"history-{cutoff.strftime('%Y%m%d')}-{fingerprint[:8]}"
    final, staging = output_root / bootstrap_id, output_root / f".staging-{bootstrap_id}"
    if final.exists():
        return json.loads((final / "manifest.json").read_text(encoding="utf-8"))
    if staging.exists():
        raise FileExistsError(f"SSI_HISTORY_BOOTSTRAP_STAGING_EXISTS:{bootstrap_id}")
    staging.mkdir(parents=True)
    datasets = []
    for relative, values in (("market/equity-ohlcv.jsonl.gz", equity), ("market/vnindex-ohlcv.jsonl.gz", index)):
        metadata = write_jsonl(staging / relative, values)
        metadata["path"] = relative
        datasets.append(metadata)
    for item in slow_datasets:
        relative = str(item["path"])
        path = staging / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(item["body"])
        datasets.append({key: value for key, value in item.items() if key != "body"})
    manifest = {
        "schema_version": 1, "namespace": "ssi-independent-history-bootstrap", "bootstrap_id": bootstrap_id,
        "created_at": datetime.now(timezone.utc).isoformat(), "cutoff_date": cutoff.isoformat(),
        "historical_only": True, "immutable": True, "runtime_gen6_dependency": False,
        "migration_origin": "legacy_gen6_raw_cache", "migration_policy": "copy_once_rows_strictly_before_cutoff",
        "slow_data_origin": "historical_ssi_fhsc_provider_raw" if slow_source_release_id else None,
        "slow_source_release_id": slow_source_release_id,
        "equity_symbols": len(equity), "equity_rows": sum(row["row_count"] for row in equity),
        "index_rows": len(index_rows), "datasets": datasets,
    }
    (staging / "manifest.json").write_bytes(json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8") + b"\n")
    output_root.mkdir(parents=True, exist_ok=True)
    staging.rename(final)
    pointer = {"schema_version": 1, "bootstrap_id": bootstrap_id, "path": f"{bootstrap_id}/manifest.json", "cutoff_date": cutoff.isoformat()}
    temporary = output_root / ".current.json.tmp"
    temporary.write_bytes(json.dumps(pointer, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8") + b"\n")
    os.replace(temporary, output_root / "current.json")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cutoff-date", required=True)
    parser.add_argument("--slow-source-release")
    args = parser.parse_args()
    result = migrate(
        cutoff=date.fromisoformat(args.cutoff_date),
        slow_source_release=Path(args.slow_source_release) if args.slow_source_release else None,
    )
    print(json.dumps({key: result[key] for key in ("bootstrap_id", "cutoff_date", "equity_symbols", "equity_rows", "index_rows")}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
