import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from validate_vnstock6_candidate import (
    OPTIONAL_INDICATOR_COVERAGE,
    OPTIONAL_METADATA_COVERAGE,
    OPTIONAL_SOURCE_COVERAGE,
    REQUIRED_QUALITY_COVERAGE,
    cash_flow_bundle_error,
    depth_bundle_errors,
    fundamental_refresh_summary,
    github_command_escape,
    source_lag_days,
)


class FundamentalRefreshSummaryTest(unittest.TestCase):
    def test_same_session_source_fields_are_reported_but_not_release_blocking(self):
        self.assertIn("ff_intra_net", OPTIONAL_SOURCE_COVERAGE)
        self.assertIn("ff_intra_ratio", OPTIONAL_SOURCE_COVERAGE)
        self.assertNotIn("ff_intra_net", REQUIRED_QUALITY_COVERAGE)
        self.assertNotIn("ff_intra_ratio", REQUIRED_QUALITY_COVERAGE)

    def test_depth_quality_allows_missing_same_session_denominator(self):
        self.assertIn("s_depth_wall", OPTIONAL_SOURCE_COVERAGE)
        self.assertIn("depth_average_trade_size", OPTIONAL_SOURCE_COVERAGE)
        self.assertNotIn("s_depth_wall", REQUIRED_QUALITY_COVERAGE)
        self.assertNotIn("depth_average_trade_size", REQUIRED_QUALITY_COVERAGE)
        self.assertIn("order_book_bid_price", OPTIONAL_SOURCE_COVERAGE)
        self.assertIn("order_book_ask_price", OPTIONAL_SOURCE_COVERAGE)
        self.assertNotIn("order_book_bid_price", REQUIRED_QUALITY_COVERAGE)
        self.assertNotIn("order_book_ask_price", REQUIRED_QUALITY_COVERAGE)

    def test_cash_flow_gap_is_optional_but_scored_value_requires_provenance(self):
        self.assertIn("s_cf_core", OPTIONAL_INDICATOR_COVERAGE)
        self.assertIn("cash_flow_period", OPTIONAL_METADATA_COVERAGE)
        self.assertIsNone(cash_flow_bundle_error({"s_cf_core": None}))
        self.assertEqual(
            cash_flow_bundle_error({"s_cf_core": 2, "cash_flow_period": "2026-Q3"}),
            {"missing": ["cash_flow_source"]},
        )
        self.assertIsNone(cash_flow_bundle_error({
            "s_cf_core": 2, "cash_flow_period": "2026-Q3", "cash_flow_source": "FHSC",
        }))

    def test_tape_scored_depth_uses_the_tape_bundle(self):
        # ADR-022: real 21/12 EIB row; the legacy session-stats bundle is
        # missing (missing_trade_size) but the same-session tape scored it.
        row = {
            "symbol": "EIB", "scoring_version": "v6.4.18", "signal_date": "2026-12-21",
            "breakdown": {
                "s_depth_wall": -1.0, "depth_status": "missing_trade_size",
                "depth_tape_status": "tape_partial_scored", "depth_tape_wall_score": -1.0,
                "depth_tape_average_trade_size": 2620.36,
                "depth_tape_first_tick_at": "2026-12-21T13:00:05+07:00",
                "depth_tape_observed_at": "2026-12-21T14:50:01+07:00",
            },
        }
        self.assertEqual(depth_bundle_errors(row), [])
        other_session = {**row, "breakdown": {**row["breakdown"], "depth_tape_first_tick_at": "2026-12-18T09:15:00+07:00"}}
        self.assertEqual([e["field"] for e in depth_bundle_errors(other_session)], ["depth_tape_atomic_bundle"])
        utc_same_session = {**row, "breakdown": {**row["breakdown"], "depth_tape_first_tick_at": "2026-12-21T06:00:05Z"}}
        self.assertEqual(depth_bundle_errors(utc_same_session), [])
        wall_mismatch = {**row, "breakdown": {**row["breakdown"], "depth_tape_wall_score": 2.0}}
        self.assertEqual([e["field"] for e in depth_bundle_errors(wall_mismatch)], ["depth_tape_atomic_bundle"])
        no_average = {**row, "breakdown": {**row["breakdown"], "depth_tape_average_trade_size": None}}
        self.assertEqual([e["field"] for e in depth_bundle_errors(no_average)], ["depth_tape_atomic_bundle"])

    def test_legacy_scored_depth_still_requires_the_session_bundle(self):
        row = {
            "symbol": "FPT", "scoring_version": "v6.4.18", "signal_date": "2026-12-21",
            "s_depth_wall": 1.0, "depth_status": "missing_trade_size",
            "depth_tape_status": "tape_incomplete",
        }
        self.assertEqual(
            [e["field"] for e in depth_bundle_errors(row)],
            ["depth_signal_date", "depth_atomic_bundle"],
        )
        complete = {
            **row, "depth_signal_date": "2026-12-21", "depth_average_trade_size": 900.0,
            "depth_status": "live_scored", "depth_captured_at": "2026-12-21T07:25:00Z",
        }
        self.assertEqual(depth_bundle_errors(complete), [])
        self.assertEqual(depth_bundle_errors({"s_depth_wall": None}), [])

    def test_github_command_escape_keeps_annotation_on_one_line(self):
        self.assertEqual(github_command_escape("bad%\nvalue\r"), "bad%25%0Avalue%0D")

    def test_source_lag_uses_signal_and_source_dates(self):
        self.assertEqual(source_lag_days("2026-11-17", "2026-11-20"), 3)
        self.assertIsNone(source_lag_days(None, "2026-11-20"))

    def test_marks_refresh_from_current_run_as_success(self):
        status = {
            "run_id": "123", "generated_at": "2026-11-17T01:00:00Z",
            "update_detection": "fhsc_latest_statements_limit_1",
            "counts": {"updated": 1, "unchanged": 99},
        }
        summary = fundamental_refresh_summary(status, "123", degraded=False)
        self.assertEqual(summary["status"], "success")
        self.assertEqual(summary["counts"]["updated"], 1)
        self.assertEqual(
            summary["update_detection"], "fhsc_latest_statements_limit_1"
        )

    def test_cached_run_does_not_report_previous_refresh_as_current(self):
        status = {
            "run_id": "previous", "generated_at": "2026-11-16T01:00:00Z",
            "update_detection": "fhsc_latest_statements_limit_1",
            "counts": {"updated": 89, "failed_preserved": 11},
        }
        summary = fundamental_refresh_summary(status, "current", degraded=False)
        self.assertEqual(summary["status"], "cache_reused")
        self.assertEqual(summary["counts"]["updated"], 0)
        self.assertEqual(summary["counts"]["failed_preserved"], 0)
        self.assertEqual(summary["last_refresh_counts"]["updated"], 89)
        self.assertEqual(summary["source_run_id"], "previous")

    def test_legacy_status_without_run_id_is_cache_reused(self):
        summary = fundamental_refresh_summary(
            {"counts": {"updated": 89}}, "current", degraded=False
        )
        self.assertEqual(summary["status"], "cache_reused")
        self.assertIsNone(summary["source_run_id"])


if __name__ == "__main__":
    unittest.main()
