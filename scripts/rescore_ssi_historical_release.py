"""Manual, calculation-only repair of one SSI historical prediction date.

The input is an immutable SSI/FHSC raw release. This command writes only the
matching SSI prediction partition; a later current-release calculation rebuilds
outcomes, dashboard history, and charts from the repaired partition.
"""
from __future__ import annotations

import argparse
import json

from scripts.ssi_independent_pipeline import (
    CONFIG_PATH, SSI_HISTORY, check_profiles, is_shadow_profile, load_input_rows, load_stored_scored_history, score_rows,
)
from scripts.ssi_raw_store import RAW_ROOT, RELEASE_RE, load_current_manifest, verify_release


def versions_to_repair(config: dict[str, object], signal_date: str) -> list[str]:
    """Every published profile, and a shadow one only if it scored that date (ADR-058).

    A trial that started later has no prediction to repair there; scoring it now
    would put hindsight into its forward record."""
    path = SSI_HISTORY / f"{signal_date}.jsonl"
    recorded = {
        json.loads(line).get("scoring_version")
        for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    } if path.exists() else set()
    return [version for version in check_profiles(config)
            if version in recorded or not is_shadow_profile(config["profiles"][version])]


def rescore(raw_release_id: str, *, check_only: bool = False) -> dict[str, object]:
    if not RELEASE_RE.fullmatch(raw_release_id):
        raise ValueError("SSI_HISTORICAL_RAW_ID_INVALID")
    manifest = verify_release(RAW_ROOT / "releases" / raw_release_id)
    if manifest["cadence"] not in {"intraday", "daily", "weekly"}:
        raise ValueError("SSI_HISTORICAL_MARKET_RELEASE_REQUIRED")
    signal_date = str(manifest["market_signal_date"])
    _, current = load_current_manifest()
    if signal_date >= str(current["market_signal_date"]):
        raise ValueError("SSI_HISTORICAL_DATE_NOT_PAST")
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    versions = versions_to_repair(config, signal_date)
    input_rows = load_input_rows(config, raw_release_id)
    symbols = {str(row["symbol"]) for row in input_rows}
    if len(input_rows) != len(symbols) or len(symbols) < 80:
        raise ValueError("SSI_HISTORICAL_INPUT_COVERAGE_INVALID")
    rows = score_rows(input_rows, config, versions, load_stored_scored_history(signal_date))
    if len(rows) != len(symbols) * len(versions) or any(
        row["signal_date"] != signal_date or row["raw_release_id"] != raw_release_id
        or not 0 < float(row["price"]) < 1000 for row in rows
    ):
        raise ValueError("SSI_HISTORICAL_SCORE_CONTRACT_INVALID")
    if not check_only:
        path = SSI_HISTORY / f"{signal_date}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows), encoding="utf-8")
    return {"raw_release_id": raw_release_id, "signal_date": signal_date,
            "symbols": len(symbols), "rows": len(rows), "check_only": check_only,
            "min_price": min(float(row["price"]) for row in rows),
            "max_price": max(float(row["price"]) for row in rows)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw-release-id", required=True)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    print(json.dumps(rescore(args.raw_release_id, check_only=args.check_only), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
