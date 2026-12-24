from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import validate_gen6_ssi_parity as validator


class ValidateGen6SsiParityTests(unittest.TestCase):
    def payloads(self, release_id: str):
        gen6_breakdown = {
            "raw_release_id": release_id, "market_observed_at": "2026-11-27T15:00:00+07:00",
            "signal_contract_version": validator.CONTRACT,
            "score_trade": 10.0, "score_hold": 8.0, "decision": "NEUTRAL",
            **{f"s_{name}": None for name in validator.SIGNALS},
        }
        gen6 = {
            "signals": [{
                "symbol": "FPT", "signal_date": "2026-11-27", "snap_time": "15:00",
                "raw_release_id": release_id, "market_observed_at": "2026-11-27T15:00:00+07:00",
                "signal_contract_version": validator.CONTRACT, "score_trade": 10.0,
                "decision": "NEUTRAL", "breakdown": gen6_breakdown,
            }]
        }
        ssi = {
            "signals": [{
                "symbol": "FPT", "signal_date": "2026-11-27", "snap_time": "15:00",
                "raw_release_id": release_id, "market_observed_at": "2026-11-27T15:00:00+07:00",
                "signal_contract_version": validator.CONTRACT,
                "score_trade": 10.0, "score_hold": 8.0, "decision": "NEUTRAL",
                "signals": {name: None for name in validator.SIGNALS},
            }]
        }
        return gen6, ssi

    def test_passes_only_when_release_snapshot_symbols_and_signal_contract_match(self):
        release_id = "20261129T001625Z-5435e39f"
        gen6, ssi = self.payloads(release_id)
        def fake_read(path: Path):
            return ssi if path.name.startswith("ssi-") else gen6
        with patch.object(validator, "verify_release", return_value={"universe": ["FPT"]}), patch.object(
            validator, "resolve_market_session", return_value={
                "market_signal_date": "2026-11-27", "market_snap_time": "15:00",
                "market_observed_at": "2026-11-27T15:00:00+07:00",
            }
        ), patch.object(validator, "read", side_effect=fake_read), patch.object(
            Path, "mkdir"
        ), patch.object(Path, "write_text"):
            report = validator.validate(release_id, root=Path("repo"))
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["signal_count"], 17)
        self.assertTrue(all(value["symbols_equal"] for value in report["versions"].values()))

    def test_engine_that_kept_another_release_is_not_comparable(self):
        # ADR-043: SSI kept Friday's official release; Gen 6 published the weekly.
        release_id = "20261129T001625Z-5435e39f"
        gen6, ssi = self.payloads(release_id)
        ssi["signals"][0]["raw_release_id"] = "20261127T163200Z-0a0b0c0d"
        written = []

        def fake_read(path: Path):
            return ssi if path.name.startswith("ssi-") else gen6

        with patch.object(validator, "verify_release", return_value={"universe": ["FPT"]}), patch.object(
            validator, "resolve_market_session", return_value={
                "market_signal_date": "2026-11-27", "market_snap_time": "15:00",
                "market_observed_at": "2026-11-27T15:00:00+07:00",
            }
        ), patch.object(validator, "read", side_effect=fake_read), patch.object(
            Path, "mkdir"
        ), patch.object(Path, "write_text", side_effect=lambda text, **_: written.append(text)):
            report = validator.validate(release_id, root=Path("repo"))
        self.assertEqual(report["status"], "NOT_COMPARABLE")
        self.assertEqual(report["reasons"], ["SSI_SERVING_FROM_OTHER_RELEASE"])
        self.assertEqual(report["failure_count"], 0)
        self.assertEqual(len(written), 1)

    def test_rejects_noncanonical_rows_in_dashboard_today_payload(self):
        release_id = "20261129T001625Z-5435e39f"
        gen6, ssi = self.payloads(release_id)
        gen6["signals"].insert(0, {**gen6["signals"][0], "signal_date": "2026-11-26"})
        ssi["signals"].insert(0, {**ssi["signals"][0], "signal_date": "2026-11-26"})

        def fake_read(path: Path):
            return ssi if path.name.startswith("ssi-") else gen6

        with patch.object(validator, "verify_release", return_value={"universe": ["FPT"]}), patch.object(
            validator, "resolve_market_session", return_value={
                "market_signal_date": "2026-11-27", "market_snap_time": "15:00",
                "market_observed_at": "2026-11-27T15:00:00+07:00",
            }
        ), patch.object(validator, "read", side_effect=fake_read), patch.object(
            Path, "mkdir"
        ), patch.object(Path, "write_text"):
            with self.assertRaisesRegex(RuntimeError, "PARITY_FAILED"):
                validator.validate(release_id, root=Path("repo"))

    def test_rejects_signal_score_or_decision_drift(self):
        release_id = "20261129T001625Z-5435e39f"
        gen6, ssi = self.payloads(release_id)
        ssi["signals"][0]["signals"]["ff_net"] = 2.0
        ssi["signals"][0]["score_trade"] = 11.0
        ssi["signals"][0]["decision"] = "BUY"

        def fake_read(path: Path):
            return ssi if path.name.startswith("ssi-") else gen6

        with patch.object(validator, "verify_release", return_value={"universe": ["FPT"]}), patch.object(
            validator, "resolve_market_session", return_value={
                "market_signal_date": "2026-11-27", "market_snap_time": "15:00",
                "market_observed_at": "2026-11-27T15:00:00+07:00",
            }
        ), patch.object(validator, "read", side_effect=fake_read), patch.object(
            Path, "mkdir"
        ), patch.object(Path, "write_text"):
            with self.assertRaisesRegex(RuntimeError, "PARITY_FAILED"):
                validator.validate(release_id, root=Path("repo"))
    def _validate(self, release_id, gen6, ssi):
        def fake_read(path: Path):
            return ssi if path.name.startswith("ssi-") else gen6

        with patch.object(validator, "verify_release", return_value={"universe": ["FPT"]}), patch.object(
            validator, "resolve_market_session", return_value={
                "market_signal_date": "2026-11-27", "market_snap_time": "15:00",
                "market_observed_at": "2026-11-27T15:00:00+07:00",
            }
        ), patch.object(validator, "read", side_effect=fake_read), patch.object(
            Path, "mkdir"
        ), patch.object(Path, "write_text"):
            return validator.validate(release_id, root=Path("repo"))

    def test_compares_gen6_with_ssi_legacy_definitions_after_adr017(self):
        # SSI production uses new insider/depth definitions; Gen 6 keeps the
        # old ones. Equal Gen 6 and SSI-legacy values must PASS.
        release_id = "20261129T001625Z-5435e39f"
        gen6, ssi = self.payloads(release_id)
        row = ssi["signals"][0]
        row["signals"]["insider"] = 0.0
        row.update({
            "score_trade": 4.0, "score_hold": 3.0, "decision": "SELL",
            "legacy_contract": {"adr": "ADR-017", "production_effect": False},
            "legacy_signals": {"insider": None, "depth_wall": None},
            "score_trade_legacy": 10.0, "score_hold_legacy": 8.0, "decision_legacy": "NEUTRAL",
        })
        report = self._validate(release_id, gen6, ssi)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(
            {value["ssi_comparison_basis"][0] for value in report["versions"].values()},
            {"ssi_legacy_definitions"},
        )

    def test_legacy_view_still_reports_real_calculation_drift(self):
        release_id = "20261129T001625Z-5435e39f"
        gen6, ssi = self.payloads(release_id)
        row = ssi["signals"][0]
        row.update({
            "legacy_contract": {"adr": "ADR-017", "production_effect": False},
            "legacy_signals": {"insider": 1.0, "depth_wall": None},
            "score_trade_legacy": 10.0, "score_hold_legacy": 8.0, "decision_legacy": "NEUTRAL",
        })
        with self.assertRaisesRegex(RuntimeError, "SIGNAL_VALUE_MISMATCH:v6.4.17:ssi-v4.17-independent:FPT:insider"):
            self._validate(release_id, gen6, ssi)

    def _same_definition_rows(self, release_id: str):
        """Gen 6 and SSI both declare the ADR-022 production definitions."""
        definitions = {"insider": "window_90d", "depth_wall": "trade_tape"}
        gen6, ssi = self.payloads(release_id)
        breakdown = gen6["signals"][0]["breakdown"]
        breakdown.update({
            "s_insider": 0.0, "score_trade": 4.0, "score_hold": 3.0,
            "signal_definitions": dict(definitions),
            "legacy_contract": {"adr": "ADR-022", "production_effect": False},
            "legacy_signals": {"insider": None, "depth_wall": None},
            "score_trade_legacy": 10.0, "score_hold_legacy": 8.0, "decision_legacy": "NEUTRAL",
            "insider_90d_status": "verified_empty", "insider_90d_buy_count": 0,
        })
        gen6["signals"][0].update({"score_trade": 4.0, "decision": "SELL"})
        row = ssi["signals"][0]
        row["signals"]["insider"] = 0.0
        row.update({
            "score_trade": 4.0, "score_hold": 3.0, "decision": "SELL",
            "signal_definitions": dict(definitions),
            "legacy_contract": {"adr": "ADR-017", "production_effect": False},
            "legacy_signals": {"insider": None, "depth_wall": None},
            "score_trade_legacy": 10.0, "score_hold_legacy": 8.0, "decision_legacy": "NEUTRAL",
            "indicator_evidence": {"insider_90d_status": "verified_empty", "insider_90d_buy_count": 0},
        })
        return gen6, ssi

    def test_same_declared_definitions_compare_production_and_legacy_views(self):
        release_id = "20261129T001625Z-5435e39f"
        gen6, ssi = self._same_definition_rows(release_id)
        report = self._validate(release_id, gen6, ssi)
        self.assertEqual(report["status"], "PASS")
        detail = report["versions"]["v6.4.18"]
        self.assertEqual(detail["ssi_comparison_basis"], ["legacy_definitions", "production"])
        self.assertEqual(detail["basis_mismatch_counts"]["production"], {"signal": 0, "score": 0, "decision": 0})

    def test_same_definitions_report_production_drift(self):
        release_id = "20261129T001625Z-5435e39f"
        gen6, ssi = self._same_definition_rows(release_id)
        gen6["signals"][0]["breakdown"]["s_insider"] = 1.0
        with self.assertRaisesRegex(RuntimeError, "SIGNAL_VALUE_MISMATCH:v6.4.17:ssi-v4.17-independent:FPT:insider"):
            self._validate(release_id, gen6, ssi)

    def test_same_definitions_report_legacy_view_drift(self):
        release_id = "20261129T001625Z-5435e39f"
        gen6, ssi = self._same_definition_rows(release_id)
        gen6["signals"][0]["breakdown"]["decision_legacy"] = "BUY"
        with self.assertRaisesRegex(RuntimeError, "DECISION_MISMATCH:legacy_definitions:v6.4.17"):
            self._validate(release_id, gen6, ssi)

    def test_same_definitions_compare_window_and_tape_evidence(self):
        release_id = "20261129T001625Z-5435e39f"
        gen6, ssi = self._same_definition_rows(release_id)
        gen6["signals"][0]["breakdown"]["insider_90d_status"] = "no_deals_in_window"
        with self.assertRaisesRegex(RuntimeError, "DISPLAY_VALUE_MISMATCH:v6.4.17:ssi-v4.17-independent:FPT:insider_90d_status"):
            self._validate(release_id, gen6, ssi)

    def test_different_declared_definitions_keep_the_legacy_basis(self):
        release_id = "20261129T001625Z-5435e39f"
        gen6, ssi = self._same_definition_rows(release_id)
        gen6["signals"][0]["breakdown"]["signal_definitions"] = {"insider": "all_history", "depth_wall": "stats"}
        views = validator.comparison_views(gen6["signals"][0], gen6["signals"][0]["breakdown"], ssi["signals"][0])
        self.assertEqual([basis for basis, _, _ in views], ["ssi_legacy_definitions"])

    def test_rejects_display_metric_drift_even_when_score_matches(self):
        release_id = "20261129T001625Z-5435e39f"
        gen6, ssi = self.payloads(release_id)
        gen6["signals"][0]["breakdown"]["adtv_bil"] = 100.0
        ssi["signals"][0]["indicator_evidence"] = {"adtv_bil": 99.0}

        def fake_read(path: Path):
            return ssi if path.name.startswith("ssi-") else gen6

        with patch.object(validator, "verify_release", return_value={"universe": ["FPT"]}), patch.object(
            validator, "resolve_market_session", return_value={
                "market_signal_date": "2026-11-27", "market_snap_time": "15:00",
                "market_observed_at": "2026-11-27T15:00:00+07:00",
            }
        ), patch.object(validator, "read", side_effect=fake_read), patch.object(
            Path, "mkdir"
        ), patch.object(Path, "write_text"):
            with self.assertRaisesRegex(RuntimeError, "PARITY_FAILED"):
                validator.validate(release_id, root=Path("repo"))

    def test_rejects_liquidity_wall_detail_drift_even_when_signal_is_excluded(self):
        release_id = "20261129T001625Z-5435e39f"
        gen6, ssi = self.payloads(release_id)
        gen6["signals"][0]["breakdown"].update({
            "depth_status": "missing_trade_size",
            "order_book_bid_price": 32.0,
            "order_book_bid_volume": 14_800,
            "depth_bid_price": None,
            "depth_bid_volume": None,
        })
        ssi["signals"][0]["indicator_evidence"] = {
            "depth_status": "missing_trade_size",
            "order_book_bid_price": 32.0,
            "order_book_bid_volume": 14_800,
            "depth_bid_price": 32.0,
            "depth_bid_volume": 14_800,
        }

        def fake_read(path: Path):
            return ssi if path.name.startswith("ssi-") else gen6

        with patch.object(validator, "verify_release", return_value={"universe": ["FPT"]}), patch.object(
            validator, "resolve_market_session", return_value={
                "market_signal_date": "2026-11-27", "market_snap_time": "15:00",
                "market_observed_at": "2026-11-27T15:00:00+07:00",
            }
        ), patch.object(validator, "read", side_effect=fake_read), patch.object(
            Path, "mkdir"
        ), patch.object(Path, "write_text"):
            with self.assertRaisesRegex(RuntimeError, "PARITY_FAILED"):
                validator.validate(release_id, root=Path("repo"))

    def test_rejects_different_snapshot(self):
        release_id = "20261129T001625Z-5435e39f"
        gen6, ssi = self.payloads(release_id)
        gen6["signals"][0]["snap_time"] = "14:35"
        def fake_read(path: Path):
            return ssi if path.name.startswith("ssi-") else gen6
        with patch.object(validator, "verify_release", return_value={"universe": ["FPT"]}), patch.object(
            validator, "resolve_market_session", return_value={
                "market_signal_date": "2026-11-27", "market_snap_time": "15:00",
                "market_observed_at": "2026-11-27T15:00:00+07:00",
            }
        ), patch.object(validator, "read", side_effect=fake_read), patch.object(
            Path, "mkdir"
        ), patch.object(Path, "write_text"):
            with self.assertRaisesRegex(RuntimeError, "PARITY_FAILED"):
                validator.validate(release_id, root=Path("repo"))

    def test_allows_matching_partial_universe_above_minimum_coverage(self):
        release_id = "20261129T001625Z-5435e39f"
        gen6, ssi = self.payloads(release_id)

        def fake_read(path: Path):
            if path.name == "vnstock6.json":
                return {"minimum_coverage": 1}
            return ssi if path.name.startswith("ssi-") else gen6

        with patch.object(
            validator, "verify_release", return_value={"universe": ["FPT", "KDC"]}
        ), patch.object(
            validator, "resolve_market_session", return_value={
                "market_signal_date": "2026-11-27", "market_snap_time": "15:00",
                "market_observed_at": "2026-11-27T15:00:00+07:00",
            }
        ), patch.object(validator, "read", side_effect=fake_read), patch.object(
            Path, "mkdir"
        ), patch.object(Path, "write_text"):
            report = validator.validate(release_id, root=Path("repo"))
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["minimum_coverage"], 1)
        self.assertEqual(report["versions"]["v6.4.18"]["missing_symbols"], ["KDC"])
        self.assertTrue(report["versions"]["v6.4.18"]["coverage_pass"])

    def test_summary_keeps_counts_and_basis_but_no_raw_failure_rows(self):
        summary = validator.summarize({
            "status": "FAIL", "raw_release_id": "20261221T072708Z-4aa48cfd",
            "market_signal_date": "2026-12-21", "market_snap_time": "14:25",
            "failure_count": 2, "failures": ["SIGNAL_VALUE_MISMATCH:x"],
            "versions": {"v6.4.18": {
                "ssi_version": "ssi-v4.18-independent", "gen6_rows": 100, "ssi_rows": 100,
                "compared_symbols": 100, "signal_value_mismatch_count": 2,
                "signal_mismatch_by_name": {"cf_core": 2},
                "ssi_comparison_basis": ["ssi_legacy_definitions"], "missing_symbols": [],
            }},
        })
        self.assertNotIn("failures", summary)
        detail = summary["versions"]["v6.4.18"]
        self.assertEqual(detail["signal_mismatch_by_name"], {"cf_core": 2})
        self.assertEqual(detail["ssi_comparison_basis"], ["ssi_legacy_definitions"])
        self.assertEqual(summary["market_snap_time"], "14:25")


if __name__ == "__main__":
    unittest.main()
