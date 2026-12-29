"""Append-only Gen 6/SSI parity ledger and the Gen 6 retirement gate (ADR-022).

Every Gen 6 run on a shared SSI raw release measures parity
(``validate_gen6_ssi_parity``). This module keeps one line per measurement in
an append-only ledger and derives the gate the owner set before Gen 6 can be
retired: ``REQUIRED_CLEAN_SESSIONS`` consecutive trading sessions in which
every measurement found 0 mismatches, compared on the production definitions
(ADR-022) and with the end-of-day (daily) run measured.

ADR-043 (option C): a past session whose daily run was never measured (the
daily failed or did not run) but whose intraday measurements were all clean is
skipped: it neither counts toward the streak nor breaks it. A report marked
``NOT_COMPARABLE`` (one engine kept a closed session's official version and did
not publish the release) is not a measurement and is not appended.

ADR-072: a line also carries the scope of its measurement (how many numbers
were compared, which stayed empty). Lines written before that have none; they
are kept as they are and their sessions show no count.

The gate only reports. It never switches the dashboard or stops Gen 6; those
stay owner decisions. Reports carry counts only, no provider rows.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "output" / "history" / "vnstock6" / "parity" / "gen6-ssi-parity.jsonl"
GATE = ROOT / "comparison" / "gen6-retirement-gate.json"
REQUIRED_CLEAN_SESSIONS = 10
GATE_BASIS = "production"
FINAL_CADENCES = frozenset({"daily"})
MISMATCH_KEYS = {
    "signal": "signal_value_mismatch_count",
    "score": "score_mismatch_count",
    "decision": "decision_mismatch_count",
    "display": "display_value_mismatch_count",
}


def read_report(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def is_not_comparable(report: dict[str, Any] | None, raw_release_id: str) -> bool:
    """An engine kept another release on its dashboard: nothing was measured."""
    return bool(report) and report.get("raw_release_id") == raw_release_id and report.get("status") == "NOT_COMPARABLE"


def ledger_entry(
    report: dict[str, Any] | None, *, raw_release_id: str, cadence: str,
    run_id: str | None = None, run_url: str | None = None, recorded_at: str | None = None,
) -> dict[str, Any]:
    """One compact ledger line; a missing or stale report is recorded as such."""
    entry: dict[str, Any] = {
        "schema_version": 1, "raw_release_id": raw_release_id, "cadence": cadence,
        "run_id": run_id, "run_url": run_url,
        "recorded_at": recorded_at or datetime.now(timezone.utc).isoformat(),
    }
    if report is None:
        return {**entry, "parity_status": "not_measured", "reason": "report_missing"}
    if report.get("raw_release_id") != raw_release_id:
        return {**entry, "parity_status": "not_measured", "reason": "report_for_other_release"}
    versions = report.get("versions") or {}
    totals = {name: 0 for name in MISMATCH_KEYS}
    bases: set[str] = set()
    compact: dict[str, Any] = {}
    for version, detail in sorted(versions.items()):
        counts = {name: int(detail.get(key) or 0) for name, key in MISMATCH_KEYS.items()}
        for name, value in counts.items():
            totals[name] += value
        version_bases = sorted(detail.get("ssi_comparison_basis") or [])
        bases.update(version_bases)
        compact[version] = {
            "compared_symbols": detail.get("compared_symbols"), "bases": version_bases,
            "mismatches": counts, "signal_mismatch_by_name": detail.get("signal_mismatch_by_name") or {},
            "display_mismatch_by_name": detail.get("display_mismatch_by_name") or {},
        }
    return {
        **entry,
        "parity_status": report.get("status"), "failure_count": int(report.get("failure_count") or 0),
        "market_signal_date": report.get("market_signal_date"),
        "market_snap_time": report.get("market_snap_time"),
        "report_generated_at": report.get("generated_at"),
        "bases": sorted(bases), "mismatches": totals, "versions": compact,
        "scope": report.get("scope"),
    }


def read_ledger(path: Path = LEDGER) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    entries = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            entries.append(json.loads(line))
    return entries


def append_entry(entry: dict[str, Any], path: Path = LEDGER) -> bool:
    """Append once per (release, cadence, run); never rewrite earlier lines."""
    key = (entry.get("raw_release_id"), entry.get("cadence"), entry.get("run_id"))
    if any((item.get("raw_release_id"), item.get("cadence"), item.get("run_id")) == key for item in read_ledger(path)):
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
    return True


def session_status(entries: list[dict[str, Any]]) -> str:
    """One trading session's verdict from all of its measurements."""
    measured = [item for item in entries if item.get("parity_status") in {"PASS", "FAIL"}]
    if any(item.get("parity_status") == "FAIL" or item.get("failure_count") for item in measured):
        return "mismatch"
    if len(measured) != len(entries):
        return "not_measured"
    if any(GATE_BASIS not in (item.get("bases") or []) for item in measured):
        return "legacy_basis"
    if not any(item.get("cadence") in FINAL_CADENCES for item in measured):
        return "no_daily"
    return "clean"


def compared_fields(entries: list[dict[str, Any]]) -> int | None:
    """Numbers per symbol every measurement of a session compared; None when one does not say (before ADR-072)."""
    counts = [(item.get("scope") or {}).get("fields") for item in entries]
    return min(counts) if counts and all(counts) else None


def latest_scope(entries: list[dict[str, Any]]) -> dict[str, Any] | None:
    """What the newest measurement compared, and which measurement that was."""
    for item in reversed(entries):
        if item.get("scope"):
            return {key: item.get(key) for key in (
                "market_signal_date", "market_snap_time", "cadence", "parity_status", "failure_count",
            )} | item["scope"]
    return None


def gate_summary(entries: list[dict[str, Any]], *, required: int = REQUIRED_CLEAN_SESSIONS) -> dict[str, Any]:
    by_date: dict[str, list[dict[str, Any]]] = {}
    unattributed = 0
    for item in entries:
        day = item.get("market_signal_date")
        if not day:
            unattributed += 1
            continue
        by_date.setdefault(str(day), []).append(item)
    sessions = []
    for day in sorted(by_date):
        items = by_date[day]
        sessions.append({
            "market_signal_date": day, "status": session_status(items), "measurements": len(items),
            "cadences": sorted({str(item.get("cadence")) for item in items}),
            "compared_fields": compared_fields(items),
            "mismatches": {
                name: sum(int((item.get("mismatches") or {}).get(name) or 0) for item in items)
                for name in MISMATCH_KEYS
            },
        })
    streak = 0
    streak_start = None
    in_progress = None
    skipped: list[str] = []
    for index, session in enumerate(reversed(sessions)):
        # A session without its end-of-day measurement neither counts nor
        # breaks the run: today's is still open; an older one lost its daily
        # run (ADR-043 option C). Any mismatch still breaks it.
        if session["status"] == "no_daily":
            if index == 0:
                in_progress = session["market_signal_date"]
            else:
                skipped.append(session["market_signal_date"])
            continue
        if session["status"] != "clean":
            break
        streak += 1
        streak_start = session["market_signal_date"]
    last_break = next(
        (session for session in reversed(sessions) if session["status"] not in {"clean", "no_daily"}),
        None,
    )
    return {
        "schema_version": 1, "generated_at": datetime.now(timezone.utc).isoformat(),
        "adr": "ADR-022", "rule": (
            f"{required} consecutive sessions, every measurement 0 mismatches "
            f"on the {GATE_BASIS} basis, end-of-day run measured; a past session "
            f"without a measured daily run neither counts nor breaks (ADR-043)"
        ),
        "required_clean_sessions": required, "consecutive_clean_sessions": streak,
        "remaining_sessions": max(0, required - streak), "ready": streak >= required,
        "streak_started": streak_start, "session_in_progress": in_progress,
        "skipped_sessions_without_daily": sorted(skipped),
        "last_breaking_session": last_break, "unattributed_measurements": unattributed,
        "measurement_count": len(entries), "scope": latest_scope(entries), "sessions": sessions[-30:],
        "decision_owner": "owner", "automatic_action": None,
    }


def write_gate(summary: dict[str, Any], path: Path = GATE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    record = commands.add_parser("record", help="append one parity measurement, then refresh the gate")
    record.add_argument("--report", required=True)
    record.add_argument("--raw-release-id", required=True)
    record.add_argument("--cadence", required=True)
    record.add_argument("--run-id")
    record.add_argument("--run-url")
    record.add_argument("--recorded-at")
    commands.add_parser("summarize", help="refresh the gate from the ledger")
    args = parser.parse_args()
    if args.command == "record":
        report = read_report(Path(args.report))
        if is_not_comparable(report, args.raw_release_id):
            print(json.dumps({"recorded": False, "reason": "not_comparable",
                              "reasons": (report or {}).get("reasons") or []}, sort_keys=True))
        else:
            entry = ledger_entry(
                report, raw_release_id=args.raw_release_id, cadence=args.cadence,
                run_id=args.run_id, run_url=args.run_url, recorded_at=args.recorded_at,
            )
            append_entry(entry)
    summary = gate_summary(read_ledger())
    write_gate(summary)
    print(json.dumps({key: summary[key] for key in (
        "consecutive_clean_sessions", "required_clean_sessions", "ready",
        "session_in_progress", "measurement_count",
    )}, sort_keys=True))


if __name__ == "__main__":
    main()
