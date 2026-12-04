"""One-time migration of historical annual BCTC values into SSI-owned raw storage.

This manual tool may read the legacy finance cache once. Scheduled/runtime SSI
code never imports this module and never opens the source cache.
"""
from __future__ import annotations

import argparse
import calendar
import json
import math
import os
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from scripts.ssi_raw_store import (
    BCTC_BOOTSTRAP_ROOT,
    BCTC_SEED_PATH,
    content_hash,
    write_jsonl,
)


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE_CACHE = ROOT / "output" / "finance" / "cache.json"
DEFAULT_UNIVERSE_CONFIG = ROOT / "config" / "ssi_raw.json"


def _finite(value: Any) -> float | None:
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def _period_end(raw: Any) -> date | None:
    match = re.fullmatch(r"(\d{4})-?Q([1-4])", str(raw or "").strip().upper())
    if not match:
        return None
    year, quarter = int(match.group(1)), int(match.group(2))
    month = quarter * 3
    return date(year, month, calendar.monthrange(year, month)[1])


def _load_universe(path: Path) -> set[str]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    symbols = {str(value).upper() for value in payload.get("universe") or []}
    if not symbols or any(not re.fullmatch(r"[A-Z0-9]{2,5}", value) for value in symbols):
        raise ValueError("SSI_BCTC_BOOTSTRAP_UNIVERSE_INVALID")
    return symbols


def _seed_envelopes(payload: dict[str, Any], universe: set[str], cutoff: date) -> list[dict[str, Any]]:
    generated_at = datetime.fromisoformat(str(payload["generated_at"]).replace("Z", "+00:00"))
    if generated_at.date() >= cutoff:
        raise ValueError("SSI_BCTC_BOOTSTRAP_SOURCE_NOT_HISTORICAL")
    result: list[dict[str, Any]] = []
    symbols = payload.get("symbols") or {}
    for symbol in sorted(universe):
        item = symbols.get(symbol)
        if not isinstance(item, dict):
            continue
        period = str(item.get("period") or "")
        period_end = _period_end(period)
        fetched_at = str(item.get("fetched_at") or payload["generated_at"])
        try:
            fetched_date = datetime.fromisoformat(fetched_at.replace("Z", "+00:00")).date()
        except ValueError as exc:
            raise ValueError(f"SSI_BCTC_BOOTSTRAP_FETCHED_AT_INVALID:{symbol}") from exc
        cfo = _finite((item.get("cashflow") or {}).get("cf_operating"))
        profit = _finite((item.get("income") or {}).get("net_profit_year"))
        if period_end is None or period_end >= cutoff or fetched_date >= cutoff or cfo is None or profit is None:
            continue
        rows = [
            {
                "report_period": period,
                "item_id": "CF_OPERATING_ANNUAL",
                "item_value": cfo,
                "item_unit": "VND",
                "basis": "annual_last_known_good",
            },
            {
                "report_period": period,
                "item_id": "IS_NET_PROFIT_ANNUAL",
                "item_value": profit,
                "item_unit": "VND",
                "basis": "annual_last_known_good",
            },
        ]
        result.append({
            "schema_version": 1,
            "source": "SSI_HISTORY_BOOTSTRAP",
            "endpoint": "annual_cash_flow_seed",
            "symbol": symbol,
            "status": "success",
            "row_count": len(rows),
            "observed_at": fetched_at,
            "raw_sha256": content_hash(rows),
            "rows": rows,
        })
    if not result:
        raise ValueError("SSI_BCTC_BOOTSTRAP_NO_USABLE_VALUES")
    return result


def migrate(
    *,
    cutoff: date,
    source_cache: Path = DEFAULT_SOURCE_CACHE,
    universe_config: Path = DEFAULT_UNIVERSE_CONFIG,
    output_root: Path = BCTC_BOOTSTRAP_ROOT,
) -> dict[str, Any]:
    payload = json.loads(source_cache.read_text(encoding="utf-8"))
    universe = _load_universe(universe_config)
    envelopes = _seed_envelopes(payload, universe, cutoff)
    fingerprint = content_hash({
        "cutoff_date": cutoff.isoformat(),
        "source": payload.get("source"),
        "source_schema_version": payload.get("schema_version"),
        "source_generated_at": payload.get("generated_at"),
        "symbols": [(item["symbol"], item["raw_sha256"]) for item in envelopes],
    })
    bootstrap_id = f"bctc-{cutoff.strftime('%Y%m%d')}-{fingerprint[:8]}"
    final = output_root / bootstrap_id
    pointer_path = output_root / "current.json"
    if pointer_path.is_file():
        pointer = json.loads(pointer_path.read_text(encoding="utf-8"))
        if pointer.get("bootstrap_id") != bootstrap_id:
            raise RuntimeError("SSI_BCTC_BOOTSTRAP_ALREADY_INITIALIZED")
        return json.loads((final / "manifest.json").read_text(encoding="utf-8"))

    staging = output_root / f".staging-{bootstrap_id}"
    if final.exists() or staging.exists():
        raise FileExistsError(f"SSI_BCTC_BOOTSTRAP_TARGET_EXISTS:{bootstrap_id}")
    staging.mkdir(parents=True)
    dataset = write_jsonl(staging / BCTC_SEED_PATH, envelopes)
    dataset["path"] = BCTC_SEED_PATH
    manifest = {
        "schema_version": 1,
        "namespace": "ssi-independent-bctc-history-bootstrap",
        "bootstrap_id": bootstrap_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "cutoff_date": cutoff.isoformat(),
        "historical_only": True,
        "immutable": True,
        "runtime_gen6_dependency": False,
        "runtime_vnstock_dependency": False,
        "calculated_fields": [],
        "source_scores_copied": False,
        "migration_policy": "copy_once_historical_statement_values_before_cutoff",
        "source_metadata": {
            "provider": payload.get("source"),
            "schema_version": payload.get("schema_version"),
            "generated_at": payload.get("generated_at"),
        },
        "symbol_count": len(envelopes),
        "metric_count": sum(item["row_count"] for item in envelopes),
        "datasets": [dataset],
    }
    (staging / "manifest.json").write_bytes(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8") + b"\n"
    )
    output_root.mkdir(parents=True, exist_ok=True)
    staging.rename(final)
    pointer = {
        "schema_version": 1,
        "bootstrap_id": bootstrap_id,
        "path": f"{bootstrap_id}/manifest.json",
        "cutoff_date": cutoff.isoformat(),
    }
    temporary = output_root / ".current.json.tmp"
    temporary.write_bytes(
        json.dumps(pointer, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8") + b"\n"
    )
    os.replace(temporary, pointer_path)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cutoff-date", required=True)
    parser.add_argument("--source-cache", default=str(DEFAULT_SOURCE_CACHE))
    parser.add_argument("--universe-config", default=str(DEFAULT_UNIVERSE_CONFIG))
    args = parser.parse_args()
    result = migrate(
        cutoff=date.fromisoformat(args.cutoff_date),
        source_cache=Path(args.source_cache),
        universe_config=Path(args.universe_config),
    )
    print(json.dumps({
        "bootstrap_id": result["bootstrap_id"],
        "cutoff_date": result["cutoff_date"],
        "symbol_count": result["symbol_count"],
        "metric_count": result["metric_count"],
        "source_scores_copied": result["source_scores_copied"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
