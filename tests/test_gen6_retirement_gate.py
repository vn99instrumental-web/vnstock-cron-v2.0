"""Gen 6/SSI parity ledger and the 10-clean-session retirement gate (ADR-022)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts import gen6_retirement_gate as gate

RELEASE = "20261222T080500Z-0a1b2c3d"


def report(day: str, *, release: str = RELEASE, mismatches: int = 0, bases=("legacy_definitions", "production")) -> dict:
    version = {
        "compared_symbols": 100, "ssi_comparison_basis": list(bases),
        "signal_value_mismatch_count": mismatches, "score_mismatch_count": 0,
        "decision_mismatch_count": 0, "display_value_mismatch_count": 0,
        "signal_mismatch_by_name": {"insider": mismatches} if mismatches else {},
    }
    return {
        "status": "FAIL" if mismatches else "PASS", "raw_release_id": release,
        "market_signal_date": day, "market_snap_time": "15:00", "failure_count": mismatches,
        "generated_at": f"{day}T16:00:00+00:00", "versions": {"v6.4.18": version},
    }


def entry(day: str, cadence: str = "daily", **kwargs) -> dict:
    return gate.ledger_entry(report(day, **kwargs), raw_release_id=RELEASE, cadence=cadence, run_id=f"{day}-{cadence}")


def trading_days(count: int) -> list[str]:
    return [f"2027-01-{day:02d}" for day in range(1, count + 1)]


class LedgerEntryTests(unittest.TestCase):
    def test_keeps_counts_and_bases_only(self):
        item = entry("2026-12-22", mismatches=2)
        self.assertEqual(item["parity_status"], "FAIL")
        self.assertEqual(item["mismatches"], {"signal": 2, "score": 0, "decision": 0, "display": 0})
        self.assertEqual(item["bases"], ["legacy_definitions", "production"])
        self.assertNotIn("failures", item)

    def test_keeps_the_scope_and_the_names_of_wrong_numbers(self):
        measured = report("2026-12-30")
        measured["scope"] = {"fields": 165}
        measured["versions"]["v6.4.18"]["display_mismatch_by_name"] = {"ema20": 3}
        item = gate.ledger_entry(measured, raw_release_id=RELEASE, cadence="daily")
        self.assertEqual(item["scope"], {"fields": 165})
        self.assertEqual(item["versions"]["v6.4.18"]["display_mismatch_by_name"], {"ema20": 3})
        self.assertIsNone(entry("2026-12-22")["scope"])

    def test_missing_or_stale_report_is_not_a_measurement(self):
        missing = gate.ledger_entry(None, raw_release_id=RELEASE, cadence="daily")
        stale = gate.ledger_entry(report("2026-12-21", release="20261221T163159Z-29439aa2"),
                                  raw_release_id=RELEASE, cadence="daily")
        self.assertEqual((missing["parity_status"], missing["reason"]), ("not_measured", "report_missing"))
        self.assertEqual(stale["reason"], "report_for_other_release")

    def test_append_is_once_per_run_and_never_rewrites(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ledger.jsonl"
            first = entry("2026-12-22")
            self.assertTrue(gate.append_entry(first, path))
            self.assertFalse(gate.append_entry(dict(first), path))
            self.assertTrue(gate.append_entry(entry("2026-12-22", cadence="intraday"), path))
            self.assertEqual(len(gate.read_ledger(path)), 2)


def scoped(day: str, fields: int, cadence: str = "daily") -> dict:
    return {**entry(day, cadence), "scope": {"fields": fields, "empty_fields": []}}


class ScopeTests(unittest.TestCase):
    """ADR-072: the gate says how many numbers each session compared; old lines did not record it."""

    def test_a_session_counts_what_every_measurement_compared(self):
        summary = gate.gate_summary([
            entry("2026-12-28"), entry("2026-12-29", "intraday"), scoped("2026-12-29", 165),
            scoped("2026-12-30", 161, "intraday"), scoped("2026-12-30", 165),
        ])
        self.assertEqual(
            {item["market_signal_date"]: item["compared_fields"] for item in summary["sessions"]},
            {"2026-12-28": None, "2026-12-29": None, "2026-12-30": 161},
        )
        self.assertEqual(summary["consecutive_clean_sessions"], 3)

    def test_the_gate_shows_the_scope_of_the_newest_measurement(self):
        summary = gate.gate_summary([scoped("2026-12-29", 165), scoped("2026-12-30", 161, "intraday")])
        self.assertEqual(summary["scope"], {
            "market_signal_date": "2026-12-30", "market_snap_time": "15:00", "cadence": "intraday",
            "parity_status": "PASS", "failure_count": 0, "fields": 161, "empty_fields": [],
        })
        self.assertIsNone(gate.gate_summary([entry("2026-12-28")])["scope"])


class GateTests(unittest.TestCase):
    def test_ten_clean_sessions_make_the_gate_ready(self):
        entries = [entry(day) for day in trading_days(10)]
        summary = gate.gate_summary(entries)
        self.assertEqual(summary["consecutive_clean_sessions"], 10)
        self.assertTrue(summary["ready"])
        self.assertIsNone(summary["automatic_action"])

    def test_a_mismatch_restarts_the_count(self):
        days = trading_days(12)
        entries = [entry(day) for day in days]
        entries.append(entry(days[4], cadence="intraday", mismatches=1))
        summary = gate.gate_summary(entries)
        self.assertEqual(summary["consecutive_clean_sessions"], 7)
        self.assertEqual(summary["last_breaking_session"]["market_signal_date"], days[4])
        self.assertFalse(summary["ready"])

    def test_todays_open_session_neither_counts_nor_breaks(self):
        days = trading_days(4)
        entries = [entry(day) for day in days[:3]] + [entry(days[3], cadence="intraday")]
        summary = gate.gate_summary(entries)
        self.assertEqual(summary["consecutive_clean_sessions"], 3)
        self.assertEqual(summary["session_in_progress"], days[3])

    def test_past_session_without_end_of_day_measurement_neither_counts_nor_breaks(self):
        # ADR-043 option C: the daily run of days[1] failed; its intraday runs were clean.
        days = trading_days(4)
        entries = [entry(days[0]), entry(days[1], cadence="intraday"), entry(days[2]), entry(days[3])]
        summary = gate.gate_summary(entries)
        self.assertEqual(summary["consecutive_clean_sessions"], 3)
        self.assertEqual(summary["skipped_sessions_without_daily"], [days[1]])
        self.assertIsNone(summary["last_breaking_session"])
        self.assertEqual(summary["streak_started"], days[0])

    def test_skipped_session_with_a_mismatch_still_breaks(self):
        days = trading_days(4)
        entries = [entry(days[0]), entry(days[1], cadence="intraday", mismatches=1), entry(days[2]), entry(days[3])]
        summary = gate.gate_summary(entries)
        self.assertEqual(summary["consecutive_clean_sessions"], 2)
        self.assertEqual(summary["last_breaking_session"]["market_signal_date"], days[1])

    def test_ten_counted_sessions_are_needed_even_with_skips(self):
        days = trading_days(12)
        entries = [entry(day, cadence="intraday" if index in (3, 7) else "daily") for index, day in enumerate(days)]
        summary = gate.gate_summary(entries)
        self.assertEqual(summary["consecutive_clean_sessions"], 10)
        self.assertTrue(summary["ready"])
        self.assertEqual(summary["skipped_sessions_without_daily"], [days[3], days[7]])

    def test_not_comparable_report_is_not_a_measurement(self):
        not_comparable = {"status": "NOT_COMPARABLE", "raw_release_id": RELEASE,
                          "reasons": ["SSI_SERVING_FROM_OTHER_RELEASE"]}
        self.assertTrue(gate.is_not_comparable(not_comparable, RELEASE))
        self.assertFalse(gate.is_not_comparable({**not_comparable, "raw_release_id": "20261221T163159Z-29439aa2"}, RELEASE))
        self.assertFalse(gate.is_not_comparable(report("2026-12-22"), RELEASE))
        self.assertFalse(gate.is_not_comparable(None, RELEASE))

    def test_legacy_basis_and_unmeasured_sessions_do_not_count(self):
        legacy = entry("2026-12-21", bases=("ssi_legacy_definitions",))
        unmeasured = gate.ledger_entry(None, raw_release_id=RELEASE, cadence="daily")
        unmeasured["market_signal_date"] = "2026-12-22"
        self.assertEqual(gate.session_status([legacy]), "legacy_basis")
        self.assertEqual(gate.session_status([unmeasured, entry("2026-12-22")]), "not_measured")
        self.assertEqual(gate.gate_summary([legacy, entry("2026-12-22")])["consecutive_clean_sessions"], 1)


if __name__ == "__main__":
    unittest.main()
