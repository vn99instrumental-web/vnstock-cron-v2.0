"""Fail publication unless Gen6 and SSI consumed one raw market snapshot and one signal contract."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from scripts.shared_raw_collector import RAW_ROOT, RELEASE_RE, resolve_market_session, verify_release

ROOT = Path(__file__).resolve().parents[1]
GEN6_ROOT = ROOT / "output" / "serving" / "vnstock6" / "current" / "today"
SSI_ROOT = ROOT / "output" / "serving" / "ssi" / "current" / "today"
REPORT = ROOT / "comparison" / "gen6-ssi-parity.json"
CONTRACT = "gen6-ssi-signal-v1"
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


def read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def unique_by_symbol(rows: list[dict[str, Any]], label: str) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        symbol = str(row.get("symbol") or "")
        if not symbol or symbol in result:
            raise ValueError(f"PARITY_DUPLICATE_OR_EMPTY_SYMBOL:{label}:{symbol}")
        result[symbol] = row
    return result


def validate(raw_release_id: str, *, root: Path = ROOT) -> dict[str, Any]:
    if not RELEASE_RE.fullmatch(raw_release_id):
        raise ValueError("PARITY_RAW_RELEASE_ID_INVALID")
    raw_root = root / "output" / "shared-raw" / "ssi-fhsc"
    release_dir = raw_root / "releases" / raw_release_id
    manifest = verify_release(release_dir)
    session = resolve_market_session(release_dir, manifest)
    expected_symbols = set(map(str, manifest["universe"]))
    config = read(root / "config" / "vnstock6.json")
    minimum_coverage = int(config.get("minimum_coverage", len(expected_symbols)))
    expected_date = str(session["market_signal_date"])
    expected_snap = str(session["market_snap_time"])
    expected_observed = str(session["market_observed_at"])
    failures: list[str] = []
    versions: dict[str, Any] = {}

    for gen6_version, ssi_version in VERSION_MAP.items():
        gen6_payload = read(root / "output" / "serving" / "vnstock6" / "current" / "today" / f"{gen6_version}.json")
        ssi_payload = read(root / "output" / "serving" / "ssi" / "current" / "today" / f"{ssi_version}.json")
        gen6_rows = [
            row for row in gen6_payload.get("signals", [])
            if (row.get("breakdown") or {}).get("raw_release_id") == raw_release_id
            and str(row.get("signal_date") or "") == expected_date
        ]
        ssi_rows = [
            row for row in ssi_payload.get("signals", [])
            if row.get("raw_release_id") == raw_release_id
            and str(row.get("signal_date") or "") == expected_date
        ]
        try:
            gen6_by_symbol = unique_by_symbol(gen6_rows, gen6_version)
            ssi_by_symbol = unique_by_symbol(ssi_rows, ssi_version)
        except ValueError as exc:
            failures.append(str(exc))
            gen6_by_symbol, ssi_by_symbol = {}, {}
        gen6_symbols = set(gen6_by_symbol)
        ssi_symbols = set(ssi_by_symbol)
        if not gen6_symbols <= expected_symbols or len(gen6_symbols) < minimum_coverage:
            failures.append(f"GEN6_SYMBOL_COVERAGE_MISMATCH:{gen6_version}:{len(gen6_symbols)}:{minimum_coverage}:{len(expected_symbols)}")
        if not ssi_symbols <= expected_symbols or len(ssi_symbols) < minimum_coverage:
            failures.append(f"SSI_SYMBOL_COVERAGE_MISMATCH:{ssi_version}:{len(ssi_symbols)}:{minimum_coverage}:{len(expected_symbols)}")
        if gen6_symbols != ssi_symbols:
            failures.append(f"CALCULATOR_SYMBOL_SET_MISMATCH:{gen6_version}:{ssi_version}")

        for symbol in sorted(set(gen6_by_symbol) & set(ssi_by_symbol)):
            gen6 = gen6_by_symbol[symbol]
            breakdown = gen6.get("breakdown") or {}
            ssi = ssi_by_symbol[symbol]
            for label, row, observed_key in (
                ("GEN6", {**breakdown, **gen6}, "market_observed_at"),
                ("SSI", ssi, "market_observed_at"),
            ):
                if str(row.get("signal_date") or "") != expected_date:
                    failures.append(f"{label}_SIGNAL_DATE_MISMATCH:{symbol}")
                if str(row.get("snap_time") or "") != expected_snap:
                    failures.append(f"{label}_SNAP_TIME_MISMATCH:{symbol}")
                if str(row.get(observed_key) or "") != expected_observed:
                    failures.append(f"{label}_OBSERVED_AT_MISMATCH:{symbol}")
                if str(row.get("signal_contract_version") or "") != CONTRACT:
                    failures.append(f"{label}_SIGNAL_CONTRACT_MISMATCH:{symbol}")
            gen6_lineage = breakdown.get("raw_input_release_ids") or {}
            ssi_lineage = ssi.get("raw_input_release_ids") or {}
            if gen6_lineage != ssi_lineage:
                failures.append(f"RAW_INPUT_LINEAGE_MISMATCH:{symbol}")
            gen6_signal_names = {key.removeprefix("s_") for key in breakdown if key.startswith("s_") and key.removeprefix("s_") in SIGNALS}
            ssi_signal_names = set((ssi.get("signals") or {}).keys())
            if gen6_signal_names != SIGNALS:
                failures.append(f"GEN6_SIGNAL_SET_MISMATCH:{symbol}:{len(gen6_signal_names)}")
            if ssi_signal_names != SIGNALS:
                failures.append(f"SSI_SIGNAL_SET_MISMATCH:{symbol}:{len(ssi_signal_names)}")
        versions[gen6_version] = {
            "ssi_version": ssi_version,
            "gen6_rows": len(gen6_rows), "ssi_rows": len(ssi_rows),
            "symbols_equal": gen6_symbols == ssi_symbols,
            "coverage_pass": (
                gen6_symbols == ssi_symbols
                and gen6_symbols <= expected_symbols
                and len(gen6_symbols) >= minimum_coverage
            ),
            "missing_symbols": sorted(expected_symbols - gen6_symbols),
        }

    report = {
        "schema_version": 1, "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "PASS" if not failures else "FAIL", "raw_release_id": raw_release_id,
        "market_signal_date": expected_date, "market_snap_time": expected_snap,
        "market_observed_at": expected_observed, "signal_contract_version": CONTRACT,
        "signal_count": len(SIGNALS), "universe_size": len(expected_symbols),
        "minimum_coverage": minimum_coverage,
        "versions": versions, "failures": failures[:100], "failure_count": len(failures),
    }
    report_path = root / "comparison" / "gen6-ssi-parity.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if failures:
        raise RuntimeError(f"GEN6_SSI_PARITY_FAILED:{len(failures)}:{failures[:5]}")
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw-release-id", required=True)
    args = parser.parse_args()
    report = validate(args.raw_release_id)
    print(json.dumps({"status": report["status"], "raw_release_id": report["raw_release_id"], "signal_count": report["signal_count"], "universe_size": report["universe_size"]}))


if __name__ == "__main__":
    main()
