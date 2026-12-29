"""Measure whether Gen 6 and SSI give the same numbers on one raw market snapshot.

What is compared is listed once, in ``config/gen6_ssi_parity.json`` (ADR-072);
the web reads the same file. The Gen 6 workflow runs this after every shared
raw release. A difference is recorded, it never blocks publication.
"""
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
LIST_PATH = ROOT / "config" / "gen6_ssi_parity.json"
CONTRACT = "gen6-ssi-signal-v1"
VERSION_MAP = {
    "v6.4.17": "ssi-v4.17-independent",
    "v6.4.18": "ssi-v4.18-independent",
    "v6.4.19-shadow": "ssi-v4.19-shadow-independent",
}


def load_list(path: Path = LIST_PATH) -> dict[str, Any]:
    """The numbers both engines must agree on, and the shared fields that are not results."""
    value = json.loads(path.read_text(encoding="utf-8"))
    names = [field for group in value["groups"] for part in group["sets"] for field in part["fields"]]
    names += [field for item in value["not_compared"] for field in item["fields"]]
    if value["schema_version"] != 1 or len(names) != len(set(names)):
        raise ValueError("PARITY_LIST_INVALID")
    return value


PARITY_LIST = load_list()
GROUP_FIELDS = {
    group["id"]: [field for part in group["sets"] for field in part["fields"]] for group in PARITY_LIST["groups"]
}
SIGNALS = frozenset(GROUP_FIELDS["signals"])
# Signals and scores are read through comparison_views, everything else from the published rows.
NUMBER_SETS = [
    (part.get("when"), part["fields"])
    for group in PARITY_LIST["groups"] if group["id"] not in {"signals", "scores"} for part in group["sets"]
]
CLASSIFIED = {field for fields in GROUP_FIELDS.values() for field in fields} | {
    field for item in PARITY_LIST["not_compared"] for field in item["fields"]
}


def shares_definition(name: str, breakdown: dict[str, Any], ssi: dict[str, Any]) -> bool:
    """Both engines declare one and the same definition ``name``."""
    gen6_definitions, ssi_definitions = (row.get("signal_definitions") or {} for row in (breakdown, ssi))
    return name in gen6_definitions and gen6_definitions[name] == ssi_definitions.get(name)


class Coverage:
    """What one measurement really compared, so the comparison cannot shrink unnoticed (ADR-072)."""

    def __init__(self) -> None:
        self.compared: set[str] = set()
        self.with_values: set[str] = set()
        self.unlisted: set[str] = set()
        self.pairs = 0
        self.pairs_with_values = 0

    def add(self, field: str, gen6_value: Any, ssi_value: Any) -> None:
        self.compared.add(field)
        self.pairs += 1
        if gen6_value is not None or ssi_value is not None:
            self.with_values.add(field)
            self.pairs_with_values += 1

    def summary(self) -> dict[str, Any]:
        listed = [field for fields in GROUP_FIELDS.values() for field in fields]
        return {
            "fields": len(self.compared), "fields_with_values": len(self.with_values),
            "pairs": self.pairs, "pairs_with_values": self.pairs_with_values,
            "by_group": {
                group: sum(field in self.compared for field in fields) for group, fields in GROUP_FIELDS.items()
            },
            # Compared, but neither engine gave a value for any symbol.
            "empty_fields": [field for field in listed if field in self.compared and field not in self.with_values],
            # Their condition never held, e.g. the buy plan in a run without a BUY.
            "skipped_fields": [field for field in listed if field not in self.compared],
            # Published by both engines, but neither compared nor excluded in the list.
            "unlisted_fields": sorted(self.unlisted),
        }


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
    coverage = Coverage()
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
        display_mismatch_by_name: dict[str, int] = {}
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
                    coverage.add(signal, gen6_value, ssi_value)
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
                    coverage.add(score_name, gen6_value, ssi_value)
                    if not same_value(gen6_value, ssi_value):
                        score_mismatches += 1
                        counts["score"] += 1
                        failures.append(
                            f"SCORE_VALUE_MISMATCH:{tag}{gen6_version}:{ssi_version}:{symbol}:{score_name}:"
                            f"{gen6_value!r}:{ssi_value!r}"
                        )
                coverage.add("decision", gen6_view["decision"], view["decision"])
                if gen6_view["decision"] != view["decision"]:
                    decision_mismatches += 1
                    counts["decision"] += 1
                    failures.append(
                        f"DECISION_MISMATCH:{tag}{gen6_version}:{ssi_version}:{symbol}:"
                        f"{gen6_view['decision']!r}:{view['decision']!r}"
                    )
                display_pairs.extend(
                    (tag, field, gen6_view[field], view[field]) for field in ("confidence", "n_aligned")
                )
            gen6_values = {**gen6, **breakdown}
            ssi_values = {**ssi, **(ssi.get("indicator_evidence") or {})}
            # Gen 6 shows these two signals a second time under its own names.
            ssi_values["ff_score"] = (ssi.get("signals") or {}).get("ff_net")
            ssi_values["fundamental_score"] = (ssi.get("signals") or {}).get("fund_core")
            coverage.unlisted |= (gen6_values.keys() & ssi_values.keys()) - CLASSIFIED
            for when, fields in NUMBER_SETS:
                if (
                    when is None
                    or (when == "buy" and gen6_decision in {"BUY", "STRONG BUY"})
                    or (when == "same_definitions" and views[0][0] == "production")
                    or shares_definition(when, breakdown, ssi)
                ):
                    display_pairs.extend(("", field, gen6_values.get(field), ssi_values.get(field)) for field in fields)
            for tag, field, gen6_value, ssi_value in display_pairs:
                coverage.add(field, gen6_value, ssi_value)
                tolerance = PARITY_LIST["tolerance_by_field"].get(field, PARITY_LIST["tolerance"])
                if not same_value(gen6_value, ssi_value, tolerance=tolerance):
                    display_value_mismatches += 1
                    name = f"{tag}{field}"
                    display_mismatch_by_name[name] = display_mismatch_by_name.get(name, 0) + 1
                    failures.append(
                        f"DISPLAY_VALUE_MISMATCH:{gen6_version}:{ssi_version}:{symbol}:{name}:"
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
            "display_mismatch_by_name": dict(sorted(display_mismatch_by_name.items())),
            "ssi_comparison_basis": sorted(bases),
            "basis_mismatch_counts": dict(sorted(basis_counts.items())),
        }

    ssi_profiles = read(root / "config" / "ssi_independent.json").get("scoring_versions") or []
    report = {
        "schema_version": 2, "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "PASS" if not failures else "FAIL", "raw_release_id": raw_release_id,
        "market_signal_date": expected_date, "market_snap_time": expected_snap,
        "market_observed_at": expected_observed, "signal_contract_version": CONTRACT,
        "signal_count": len(SIGNALS), "universe_size": len(expected_symbols),
        "minimum_coverage": minimum_coverage,
        "scope": {
            **coverage.summary(),
            "unpaired_ssi_profiles": [name for name in ssi_profiles if name not in VERSION_MAP.values()],
        },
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
        "failure_count": report.get("failure_count", 0), "scope": report.get("scope"),
        "versions": {
            version: {
                key: detail.get(key) for key in (
                    "ssi_version", "gen6_rows", "ssi_rows", "compared_symbols",
                    "signal_value_mismatch_count", "score_mismatch_count",
                    "decision_mismatch_count", "display_value_mismatch_count",
                    "signal_mismatch_by_name", "display_mismatch_by_name",
                    "ssi_comparison_basis", "basis_mismatch_counts",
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
