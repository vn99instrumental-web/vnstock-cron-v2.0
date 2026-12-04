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


if __name__ == "__main__":
    unittest.main()
