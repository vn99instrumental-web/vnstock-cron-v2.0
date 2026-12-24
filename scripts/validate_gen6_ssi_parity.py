"""Fail publication unless Gen6 and SSI consumed one raw market snapshot and one signal contract."""
from __future__ import annotations

import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from scripts.ssi_raw_store import RAW_ROOT, RELEASE_RE, resolve_market_session, verify_release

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
DISPLAY_METRICS = {
    "rsi_14", "atr_14", "atr_pct", "macd", "macd_signal", "macd_histogram",
    "willr_14", "stoch_k", "cmf", "bb_position", "vol_ma_ratio", "adtv_bil",
    "adtv_20d_bil", "obv", "ratio_roe", "ratio_roa", "ratio_gross_margin",
    "ratio_net_margin", "ratio_current", "ratio_debt_equity",
    "cash_flow_operating", "cash_flow_quality", "cash_flow_period",
    "insider_buy_count", "insider_sell_count", "insider_unclassified_count", "insider_as_of",
    "order_book_bid_price", "order_book_bid_volume", "order_book_ask_price", "order_book_ask_volume",
    "order_book_observed_source", "depth_bid_price", "depth_bid_volume", "depth_ask_price",
    "depth_ask_volume", "depth_bid_ask_ratio", "depth_average_trade_size",
    "depth_bid_multiple", "depth_ask_multiple", "depth_status",
}
# ADR-022: evidence behind the production insider/depth_wall definitions.
# Compared only when both engines declare those definitions.
WINDOWED_DISPLAY_METRICS = {
    "insider_90d_buy_count", "insider_90d_sell_count", "insider_90d_net_shares", "insider_90d_status",
    "depth_tape_status", "depth_tape_quality", "depth_tape_wall_score", "depth_tape_average_trade_size",
    "depth_tape_bid_price", "depth_tape_bid_volume", "depth_tape_ask_price", "depth_tape_ask_volume",
    "depth_tape_bid_multiple", "depth_tape_ask_multiple", "depth_tape_active_trades",
    "depth_tape_volume_coverage", "depth_tape_observed_at", "depth_tape_snapshot_sha256",
}

# ADR-025: the restored old-v4 parts. Scoring fields sit at the top level of
# both rows; their inputs sit in SSI's indicator_evidence. Compared only when
# both engines declare the restored definitions.
V4_RESTORED_SCORE_FIELDS = (
    "score_trade_core", "trade_extras_points", "ff_intra_flag_pts", "of_bp_pts",
    "of_buy_ratio", "session_fraction", "extras_guard",
)
V4_RESTORED_EVIDENCE_FIELDS = (
    "foreign_trend_20d", "foreign_accel_5v20", "foreign_momentum_rows",
    "of_tape_buy_trades", "of_tape_sell_trades", "of_tape_unclassified_trades",
    "of_tape_total_trades", "of_tape_usable",
)


# ADR-026: the P/E and P/B inputs behind fund_core, compared when both
# engines declare the hybrid fund_core definition.
VALUATION_EVIDENCE_FIELDS = (
    "listed_shares", "market_cap_bil", "pe_ttm", "pb", "net_profit_ttm", "equity_parent_latest",
)
HYBRID_FUND_CORE = "six_ratio_mean_plus_pe_pb_bands_v4"

# ADR-029: the YoY inputs behind growth_core, compared when both engines
# count revenue for financial firms.
GROWTH_EVIDENCE_FIELDS = ("growth_revenue_yoy", "growth_profit_yoy")
ALL_SECTOR_GROWTH = "revenue_profit_yoy_mean_all_sectors_v4"


def declares_restored_v4(breakdown: dict[str, Any], ssi: dict[str, Any]) -> bool:
    return all("trade_extras" in (row.get("signal_definitions") or {}) for row in (breakdown, ssi))


def declares_hybrid_fund_core(breakdown: dict[str, Any], ssi: dict[str, Any]) -> bool:
    return all(
        (row.get("signal_definitions") or {}).get("fund_core") == HYBRID_FUND_CORE
        for row in (breakdown, ssi)
    )


def declares_all_sector_growth(breakdown: dict[str, Any], ssi: dict[str, Any]) -> bool:
    return all(
        (row.get("signal_definitions") or {}).get("growth_core") == ALL_SECTOR_GROWTH
        for row in (breakdown, ssi)
    )


def read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def same_value(left: Any, right: Any, *, tolerance: float = 1e-9) -> bool:
    """Compare nullable numeric contract values without hiding real drift."""
    if left is None or right is None:
        return left is right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return math.isclose(float(left), float(right), rel_tol=0.0, abs_tol=tolerance)
    return left == right


def ssi_gen6_equivalent(ssi: dict[str, Any]) -> dict[str, Any]:
    """SSI values under Gen 6's signal definitions (ADR-017/ADR-018).

    SSI production uses newer insider/depth_wall definitions on purpose. Gen 6
    keeps the old ones, so an apples-to-apples comparison reads SSI's
    published legacy counterfactual. Rows without it are compared as-is.
    """
    signals = dict(ssi.get("signals") or {})
    if not ssi.get("legacy_contract"):
        return {
            "basis": "ssi_production", "signals": signals,
            "score_trade": ssi.get("score_trade"), "score_hold": ssi.get("score_hold"),
            "decision": ssi.get("decision"), "confidence": ssi.get("confidence"),
            "n_aligned": ssi.get("n_supergroups_aligned"),
        }
    signals.update(ssi.get("legacy_signals") or {})
    return {
        "basis": "ssi_legacy_definitions",
        "signals": signals,
        "score_trade": ssi.get("score_trade_legacy"),
        "score_hold": ssi.get("score_hold_legacy", ssi.get("score_hold")),
        "decision": ssi.get("decision_legacy"),
        "confidence": ssi.get("confidence_legacy", ssi.get("confidence")),
        "n_aligned": ssi.get("n_supergroups_aligned_legacy", ssi.get("n_supergroups_aligned")),
    }


def ssi_production(ssi: dict[str, Any]) -> dict[str, Any]:
    return {
        "basis": "production", "signals": dict(ssi.get("signals") or {}),
        "score_trade": ssi.get("score_trade"), "score_hold": ssi.get("score_hold"),
        "decision": ssi.get("decision"), "confidence": ssi.get("confidence"),
        "n_aligned": ssi.get("n_supergroups_aligned"),
    }


def gen6_production(gen6: dict[str, Any], breakdown: dict[str, Any]) -> dict[str, Any]:
    return {
        "signals": {name: breakdown.get(f"s_{name}") for name in SIGNALS},
        "score_trade": breakdown.get("score_trade", gen6.get("score_trade")),
        "score_hold": breakdown.get("score_hold", gen6.get("score_hold")),
        "decision": gen6.get("decision", breakdown.get("decision")),
        "confidence": gen6.get("confidence"), "n_aligned": gen6.get("n_aligned"),
    }


def gen6_legacy(gen6: dict[str, Any], breakdown: dict[str, Any]) -> dict[str, Any]:
    signals = {name: breakdown.get(f"s_{name}") for name in SIGNALS}
    signals.update(breakdown.get("legacy_signals") or {})
    return {
        "signals": signals, "score_trade": breakdown.get("score_trade_legacy"),
        "score_hold": breakdown.get("score_hold_legacy"), "decision": breakdown.get("decision_legacy"),
        "confidence": breakdown.get("confidence_legacy"),
        "n_aligned": breakdown.get("n_supergroups_aligned_legacy"),
    }


def comparison_views(gen6: dict[str, Any], breakdown: dict[str, Any], ssi: dict[str, Any]) -> list[tuple[str, dict[str, Any], dict[str, Any]]]:
    """(basis, Gen 6 view, SSI view) pairs to compare for one symbol.

    When both engines declare the same insider/depth_wall definitions
    (ADR-022), production is compared with production, and each engine's
    legacy view with the other's. Otherwise Gen 6 production is compared with
    SSI's legacy counterfactual, as before (ADR-018).
    """
    declared = breakdown.get("signal_definitions")
    if declared and declared == ssi.get("signal_definitions"):
        views = [("production", gen6_production(gen6, breakdown), ssi_production(ssi))]
        if breakdown.get("legacy_contract") and ssi.get("legacy_contract"):
            legacy = ssi_gen6_equivalent(ssi)
            views.append(("legacy_definitions", gen6_legacy(gen6, breakdown), legacy))
        return views
    view = ssi_gen6_equivalent(ssi)
    return [(view["basis"], gen6_production(gen6, breakdown), view)]


def unique_by_symbol(rows: list[dict[str, Any]], label: str) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        symbol = str(row.get("symbol") or "")
        if not symbol or symbol in result:
            raise ValueError(f"PARITY_DUPLICATE_OR_EMPTY_SYMBOL:{label}:{symbol}")
        result[symbol] = row
    return result


def validate(
    raw_release_id: str,
    *,
    root: Path = ROOT,
    gen6_today_root: Path | None = None,
    ssi_today_root: Path | None = None,
    report_path: Path | None = None,
) -> dict[str, Any]:
    if not RELEASE_RE.fullmatch(raw_release_id):
        raise ValueError("PARITY_RAW_RELEASE_ID_INVALID")
    gen6_today_root = gen6_today_root or root / "output" / "serving" / "vnstock6" / "current" / "today"
    ssi_today_root = ssi_today_root or root / "output" / "serving" / "ssi" / "current" / "today"
    raw_root = root / "output" / "ssi" / "raw"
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
    report_path = report_path or root / "comparison" / "gen6-ssi-parity.json"

    # ADR-043: an engine may keep a closed session's official version and not
    # publish this release. Its dashboard then carries no row of the release at
    # all; that is a publication difference, not a calculation mismatch.
    not_comparable = []
    for engine, today_root, names, release_of in (
        ("SSI", ssi_today_root, VERSION_MAP.values(), lambda row: row.get("raw_release_id")),
        ("GEN6", gen6_today_root, VERSION_MAP.keys(), lambda row: (row.get("breakdown") or {}).get("raw_release_id")),
    ):
        carried = [
            release_of(row) == raw_release_id
            for name in names
            for row in read(today_root / f"{name}.json").get("signals", [])
            if isinstance(row, dict)
        ]
        if carried and not any(carried):
            not_comparable.append(f"{engine}_SERVING_FROM_OTHER_RELEASE")
    if not_comparable:
        report = {
            "schema_version": 2, "generated_at": datetime.now(timezone.utc).isoformat(),
            "status": "NOT_COMPARABLE", "reasons": not_comparable, "raw_release_id": raw_release_id,
            "market_signal_date": expected_date, "market_snap_time": expected_snap,
            "market_observed_at": expected_observed, "signal_contract_version": CONTRACT,
            "versions": {}, "failures": [], "failure_count": 0,
        }
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return report

    for gen6_version, ssi_version in VERSION_MAP.items():
        gen6_payload = read(gen6_today_root / f"{gen6_version}.json")
        ssi_payload = read(ssi_today_root / f"{ssi_version}.json")
        gen6_all_rows = list(gen6_payload.get("signals", []))
        ssi_all_rows = list(ssi_payload.get("signals", []))
        gen6_rows = [
            row for row in gen6_all_rows
            if (row.get("breakdown") or {}).get("raw_release_id") == raw_release_id
            and str(row.get("signal_date") or "") == expected_date
        ]
        ssi_rows = [
            row for row in ssi_all_rows
            if row.get("raw_release_id") == raw_release_id
            and str(row.get("signal_date") or "") == expected_date
        ]
        if len(gen6_all_rows) != len(gen6_rows):
            failures.append(
                f"GEN6_DASHBOARD_CONTAINS_NONCANONICAL_ROWS:{gen6_version}:"
                f"{len(gen6_all_rows)}:{len(gen6_rows)}"
            )
        if len(ssi_all_rows) != len(ssi_rows):
            failures.append(
                f"SSI_DASHBOARD_CONTAINS_NONCANONICAL_ROWS:{ssi_version}:"
                f"{len(ssi_all_rows)}:{len(ssi_rows)}"
            )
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

        signal_value_mismatches = 0
        score_mismatches = 0
        decision_mismatches = 0
        display_value_mismatches = 0
        signal_mismatch_by_name: dict[str, int] = {}
        bases: set[str] = set()
        basis_counts: dict[str, dict[str, int]] = {}
        compared_symbols = sorted(set(gen6_by_symbol) & set(ssi_by_symbol))
        for symbol in compared_symbols:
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
            views = comparison_views(gen6, breakdown, ssi)
            gen6_signal_names = {key.removeprefix("s_") for key in breakdown if key.startswith("s_") and key.removeprefix("s_") in SIGNALS}
            if gen6_signal_names != SIGNALS:
                failures.append(f"GEN6_SIGNAL_SET_MISMATCH:{symbol}:{len(gen6_signal_names)}")
            gen6_decision = gen6.get("decision", breakdown.get("decision"))
            display_pairs = []
            for basis, gen6_view, view in views:
                bases.add(basis)
                counts = basis_counts.setdefault(basis, {"signal": 0, "score": 0, "decision": 0})
                tag = "" if basis == views[0][0] else f"{basis}:"
                if set(view["signals"].keys()) != SIGNALS:
                    failures.append(f"SSI_SIGNAL_SET_MISMATCH:{tag}{symbol}:{len(view['signals'])}")
                for signal in sorted(SIGNALS):
                    gen6_value = gen6_view["signals"].get(signal)
                    ssi_value = view["signals"].get(signal)
                    if not same_value(gen6_value, ssi_value):
                        signal_value_mismatches += 1
                        counts["signal"] += 1
                        signal_mismatch_by_name[signal] = signal_mismatch_by_name.get(signal, 0) + 1
                        failures.append(
                            f"SIGNAL_VALUE_MISMATCH:{tag}{gen6_version}:{ssi_version}:{symbol}:{signal}:"
                            f"{gen6_value!r}:{ssi_value!r}"
                        )
                for score_name in ("score_trade", "score_hold"):
                    gen6_value = gen6_view[score_name]
                    ssi_value = view[score_name]
                    if not same_value(gen6_value, ssi_value):
                        score_mismatches += 1
                        counts["score"] += 1
                        failures.append(
                            f"SCORE_VALUE_MISMATCH:{tag}{gen6_version}:{ssi_version}:{symbol}:{score_name}:"
                            f"{gen6_value!r}:{ssi_value!r}"
                        )
                if gen6_view["decision"] != view["decision"]:
                    decision_mismatches += 1
                    counts["decision"] += 1
                    failures.append(
                        f"DECISION_MISMATCH:{tag}{gen6_version}:{ssi_version}:{symbol}:"
                        f"{gen6_view['decision']!r}:{view['decision']!r}"
                    )
                display_pairs.extend([
                    (f"{tag}confidence", gen6_view["confidence"], view["confidence"]),
                    (f"{tag}n_aligned", gen6_view["n_aligned"], view["n_aligned"]),
                ])
            evidence = ssi.get("indicator_evidence") or {}
            display_pairs.extend([
                ("price", gen6.get("price"), ssi.get("price")),
                ("previous_close", gen6.get("previous_close"), ssi.get("previous_close")),
                ("ff_intra_net", gen6.get("ff_intra_net"), evidence.get("ff_intra_net")),
                ("ff_intra_ratio", gen6.get("ff_intra_ratio"), evidence.get("ff_intra_ratio")),
                ("ff_score", gen6.get("ff_score"), (ssi.get("signals") or {}).get("ff_net")),
                ("fundamental_score", gen6.get("fundamental_score"), (ssi.get("signals") or {}).get("fund_core")),
            ])
            if gen6_decision in {"BUY", "STRONG BUY"}:
                display_pairs.extend(
                    (field, gen6.get(field), evidence.get(field))
                    for field in ("entry", "stop", "tp1")
                )
            display_pairs.extend(
                (field, breakdown.get(field), evidence.get(field))
                for field in sorted(DISPLAY_METRICS)
            )
            if views[0][0] == "production":
                display_pairs.extend(
                    (field, breakdown.get(field), evidence.get(field))
                    for field in sorted(WINDOWED_DISPLAY_METRICS)
                )
            if declares_restored_v4(breakdown, ssi):
                display_pairs.extend(
                    (field, breakdown.get(field), ssi.get(field)) for field in V4_RESTORED_SCORE_FIELDS
                )
                display_pairs.extend(
                    (field, breakdown.get(field), evidence.get(field)) for field in V4_RESTORED_EVIDENCE_FIELDS
                )
            if declares_hybrid_fund_core(breakdown, ssi):
                display_pairs.extend(
                    (field, breakdown.get(field), evidence.get(field)) for field in VALUATION_EVIDENCE_FIELDS
                )
            if declares_all_sector_growth(breakdown, ssi):
                display_pairs.extend(
                    (field, breakdown.get(field), evidence.get(field)) for field in GROWTH_EVIDENCE_FIELDS
                )
            for field, gen6_value, ssi_value in display_pairs:
                if not same_value(gen6_value, ssi_value, tolerance=1e-6):
                    display_value_mismatches += 1
                    failures.append(
                        f"DISPLAY_VALUE_MISMATCH:{gen6_version}:{ssi_version}:{symbol}:{field}:"
                        f"{gen6_value!r}:{ssi_value!r}"
                    )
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
            "compared_symbols": len(compared_symbols),
            "signal_values_equal": signal_value_mismatches == 0,
            "scores_equal": score_mismatches == 0,
            "decisions_equal": decision_mismatches == 0,
            "display_values_equal": display_value_mismatches == 0,
            "signal_value_mismatch_count": signal_value_mismatches,
            "score_mismatch_count": score_mismatches,
            "decision_mismatch_count": decision_mismatches,
            "display_value_mismatch_count": display_value_mismatches,
            "signal_mismatch_by_name": dict(sorted(signal_mismatch_by_name.items())),
            "ssi_comparison_basis": sorted(bases),
            "basis_mismatch_counts": dict(sorted(basis_counts.items())),
        }

    report = {
        "schema_version": 2, "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "PASS" if not failures else "FAIL", "raw_release_id": raw_release_id,
        "market_signal_date": expected_date, "market_snap_time": expected_snap,
        "market_observed_at": expected_observed, "signal_contract_version": CONTRACT,
        "signal_count": len(SIGNALS), "universe_size": len(expected_symbols),
        "minimum_coverage": minimum_coverage,
        "versions": versions, "failures": failures[:100], "failure_count": len(failures),
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if failures:
        raise RuntimeError(f"GEN6_SSI_PARITY_FAILED:{len(failures)}:{failures[:5]}")
    return report


def summarize(report: dict[str, Any]) -> dict[str, Any]:
    """Compact, log-safe parity summary: counts only, no raw provider rows."""
    return {
        "status": report.get("status"), "raw_release_id": report.get("raw_release_id"),
        "reasons": report.get("reasons") or [],
        "market_signal_date": report.get("market_signal_date"),
        "market_snap_time": report.get("market_snap_time"),
        "failure_count": report.get("failure_count", 0),
        "versions": {
            version: {
                key: detail.get(key) for key in (
                    "ssi_version", "gen6_rows", "ssi_rows", "compared_symbols",
                    "signal_value_mismatch_count", "score_mismatch_count",
                    "decision_mismatch_count", "display_value_mismatch_count",
                    "signal_mismatch_by_name", "ssi_comparison_basis", "basis_mismatch_counts",
                )
            }
            for version, detail in (report.get("versions") or {}).items()
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw-release-id", required=True)
    parser.add_argument("--gen6-today-root")
    parser.add_argument("--ssi-today-root")
    parser.add_argument("--report-path")
    args = parser.parse_args()
    report_path = Path(args.report_path) if args.report_path else ROOT / "comparison" / "gen6-ssi-parity.json"
    try:
        report = validate(
            args.raw_release_id,
            gen6_today_root=Path(args.gen6_today_root) if args.gen6_today_root else None,
            ssi_today_root=Path(args.ssi_today_root) if args.ssi_today_root else None,
            report_path=report_path,
        )
    except RuntimeError:
        if report_path.exists():
            print(json.dumps(summarize(json.loads(report_path.read_text(encoding="utf-8"))), sort_keys=True))
        raise
    print(json.dumps(summarize(report), sort_keys=True))


if __name__ == "__main__":
    main()
