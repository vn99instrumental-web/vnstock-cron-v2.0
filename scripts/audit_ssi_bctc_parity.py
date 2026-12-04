"""Audit SSI BCTC fallback at symbol-period-item grain against Gen6 benchmark."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from scripts.ssi_raw_store import (
    RAW_ROOT,
    RELEASE_RE,
    load_bctc_history_seed,
    read_endpoint_with_fallback,
    verify_release,
)


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GEN6_TODAY = ROOT / "output" / "serving" / "vnstock6" / "current" / "today"
DEFAULT_SSI_TODAY = ROOT / "output" / "serving" / "ssi" / "current" / "today"
DEFAULT_REPORT = ROOT / "comparison" / "ssi-bctc-audit.json"
GEN6_VERSION = "v6.4.18"
SSI_VERSION = "ssi-v4.18-independent"


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _by_symbol(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    rows = payload.get("signals") or []
    result = {str(row.get("symbol") or ""): row for row in rows}
    if len(result) != len(rows) or "" in result:
        raise ValueError("SSI_BCTC_AUDIT_DUPLICATE_OR_EMPTY_SYMBOL")
    return result


def audit(
    raw_release_id: str,
    *,
    gen6_today_root: Path = DEFAULT_GEN6_TODAY,
    ssi_today_root: Path = DEFAULT_SSI_TODAY,
    report_path: Path = DEFAULT_REPORT,
) -> dict[str, Any]:
    if not RELEASE_RE.fullmatch(raw_release_id):
        raise ValueError("SSI_BCTC_AUDIT_RELEASE_ID_INVALID")
    release_dir = RAW_ROOT / "releases" / raw_release_id
    manifest = verify_release(release_dir)
    cash_envelopes, _ = read_endpoint_with_fallback(release_dir, "cash_flow")
    raw_by_symbol = {str(value.get("symbol") or ""): value for value in cash_envelopes}
    seed_by_symbol, seed_manifest = load_bctc_history_seed(RAW_ROOT)
    if seed_manifest is None:
        raise RuntimeError("SSI_BCTC_AUDIT_BOOTSTRAP_MISSING")

    gen6 = _by_symbol(_read(gen6_today_root / f"{GEN6_VERSION}.json"))
    ssi = _by_symbol(_read(ssi_today_root / f"{SSI_VERSION}.json"))
    expected = set(map(str, manifest.get("universe") or []))
    failures: list[str] = []
    if set(gen6) != expected or set(ssi) != expected:
        failures.append("SYMBOL_SET_MISMATCH")

    details: list[dict[str, Any]] = []
    for symbol in sorted(set(gen6) & set(ssi)):
        gen6_signal = (gen6[symbol].get("breakdown") or {}).get("s_cf_core")
        ssi_signal = (ssi[symbol].get("signals") or {}).get("cf_core")
        evidence = ssi[symbol].get("indicator_evidence") or {}
        if gen6_signal != ssi_signal:
            failures.append(f"CASH_FLOW_SIGNAL_MISMATCH:{symbol}:{gen6_signal}:{ssi_signal}")
        if not evidence.get("cash_flow_bootstrap_used"):
            continue
        seed = seed_by_symbol.get(symbol) or {}
        raw = raw_by_symbol.get(symbol) or {}
        cfo = seed.get("cash_flow_operating")
        profit = seed.get("net_profit_annual")
        quality = cfo / profit if cfo is not None and profit not in (None, 0) else None
        reason = str(evidence.get("cash_flow_fallback_reason") or "unknown")
        financial_policy = reason == "financial_sector_benchmark_policy"
        provider_raw_unavailable = str(raw.get("status") or "missing") != "success"
        details.append({
            "symbol": symbol,
            "cause": reason,
            "financial_policy": financial_policy,
            "provider_raw_unavailable": provider_raw_unavailable,
            "provider_raw_status": raw.get("status"),
            "provider_raw_error_code": (raw.get("error") or {}).get("code"),
            "provider_raw_rows": raw.get("row_count"),
            "provider_raw_release_id": raw.get("resolved_from_release_id") or raw_release_id,
            "seed_bootstrap_id": evidence.get("cash_flow_bootstrap_id"),
            "seed_period": seed.get("period"),
            "seed_items": {
                "CF_OPERATING_ANNUAL": cfo,
                "IS_NET_PROFIT_ANNUAL": profit,
            },
            "recomputed_cash_flow_quality": quality,
            "gen6_cf_core": gen6_signal,
            "ssi_cf_core": ssi_signal,
            "candidate_matches_benchmark": gen6_signal == ssi_signal,
        })
    if not details:
        failures.append("NO_BCTC_BOOTSTRAP_ROWS_USED")
    if any(item["seed_bootstrap_id"] != seed_manifest["bootstrap_id"] for item in details):
        failures.append("BCTC_BOOTSTRAP_LINEAGE_MISMATCH")
    if any(not item["candidate_matches_benchmark"] for item in details):
        failures.append("BCTC_BOOTSTRAP_SIGNAL_MISMATCH")

    causes = Counter(item["cause"] for item in details)
    statuses = Counter(str(item["provider_raw_status"] or "missing") for item in details)
    financial_policy_symbols = [item["symbol"] for item in details if item["financial_policy"]]
    provider_unavailable_symbols = [item["symbol"] for item in details if item["provider_raw_unavailable"]]
    overlap_symbols = [
        item["symbol"]
        for item in details
        if item["financial_policy"] and item["provider_raw_unavailable"]
    ]
    report = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "PASS" if not failures else "FAIL",
        "raw_release_id": raw_release_id,
        "gen6_version": GEN6_VERSION,
        "ssi_version": SSI_VERSION,
        "universe_size": len(expected),
        "seed_bootstrap_id": seed_manifest["bootstrap_id"],
        "seed_snapshot_symbol_count": len(seed_by_symbol),
        "seed_used_symbol_count": len(details),
        "cause_counts_note": "cause_counts is exclusive; dimension counts below may overlap",
        "cause_counts": dict(sorted(causes.items())),
        "financial_policy_symbol_count": len(financial_policy_symbols),
        "financial_policy_symbols": financial_policy_symbols,
        "provider_raw_unavailable_symbol_count": len(provider_unavailable_symbols),
        "provider_raw_unavailable_symbols": provider_unavailable_symbols,
        "cause_overlap_symbol_count": len(overlap_symbols),
        "cause_overlap_symbols": overlap_symbols,
        "provider_raw_status_counts": dict(sorted(statuses.items())),
        "cash_flow_signal_mismatch_count": sum(
            (gen6[symbol].get("breakdown") or {}).get("s_cf_core")
            != (ssi[symbol].get("signals") or {}).get("cf_core")
            for symbol in set(gen6) & set(ssi)
        ),
        "source_scores_copied": seed_manifest["source_scores_copied"],
        "runtime_gen6_dependency": seed_manifest["runtime_gen6_dependency"],
        "runtime_vnstock_dependency": seed_manifest["runtime_vnstock_dependency"],
        "details": details,
        "failures": failures,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if failures:
        raise RuntimeError(f"SSI_BCTC_AUDIT_FAILED:{failures[:5]}")
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw-release-id", required=True)
    parser.add_argument("--gen6-today-root", default=str(DEFAULT_GEN6_TODAY))
    parser.add_argument("--ssi-today-root", default=str(DEFAULT_SSI_TODAY))
    parser.add_argument("--report-path", default=str(DEFAULT_REPORT))
    args = parser.parse_args()
    report = audit(
        args.raw_release_id,
        gen6_today_root=Path(args.gen6_today_root),
        ssi_today_root=Path(args.ssi_today_root),
        report_path=Path(args.report_path),
    )
    print(json.dumps({
        "status": report["status"],
        "seed_bootstrap_id": report["seed_bootstrap_id"],
        "seed_used_symbol_count": report["seed_used_symbol_count"],
        "cause_counts": report["cause_counts"],
        "financial_policy_symbol_count": report["financial_policy_symbol_count"],
        "provider_raw_unavailable_symbol_count": report["provider_raw_unavailable_symbol_count"],
        "cause_overlap_symbol_count": report["cause_overlap_symbol_count"],
        "cash_flow_signal_mismatch_count": report["cash_flow_signal_mismatch_count"],
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
