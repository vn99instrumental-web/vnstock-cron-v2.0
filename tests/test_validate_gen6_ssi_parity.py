from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import monitor_gen6_ssi_drift, validate_gen6_ssi_parity as validator
from scripts.ssi_independent_pipeline import INDICATOR_EVIDENCE_FIELDS, SIGNAL_DEFINITIONS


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


class ParityListTests(unittest.TestCase):
    """ADR-072: one list says what is compared, and every measurement says what it really compared."""

    RELEASE = "20261229T113100Z-4d5c05a7"
    SESSION = {
        "market_signal_date": "2026-12-29", "market_snap_time": "15:00",
        "market_observed_at": "2026-12-29T15:00:00+07:00",
    }
    # What an SSI row carries outside indicator_evidence, and the two signals Gen 6 shows a second time.
    SSI_ROW_FIELDS = {
        "price", "previous_close", "market_regime", "regime", "total_score", "available_weight", "configured_weight",
        "confluence_bonus", "score_trade_core", "trade_extras_points", "ff_intra_flag_pts", "of_bp_pts", "of_buy_ratio",
        "session_fraction", "extras_guard",
    }
    SHOWN_TWICE = {"ff_score": "ff_net", "fundamental_score": "fund_core"}

    def rows(self, decision: str = "BUY") -> tuple[dict, dict]:
        """One symbol on which both engines agree on every number and declare the same definitions."""
        identity = {
            "symbol": "FPT", "signal_date": "2026-12-29", "snap_time": "15:00", "raw_release_id": self.RELEASE,
            "market_observed_at": self.SESSION["market_observed_at"], "signal_contract_version": validator.CONTRACT,
            "decision": decision, "score_trade": 30.0, "confidence": 80.0, "signal_definitions": dict(SIGNAL_DEFINITIONS),
        }
        numbers = {field: 10.0 for _, fields in validator.NUMBER_SETS for field in fields}
        gen6 = {**identity, "n_aligned": 4, "breakdown": {
            **identity, **numbers, "score_hold": 20.0, **{f"s_{name}": 10.0 for name in validator.SIGNALS},
        }}
        ssi = {
            **identity, "score_hold": 20.0, "n_supergroups_aligned": 4,
            "signals": {name: 10.0 for name in validator.SIGNALS}, "indicator_evidence": dict(numbers),
        }
        return gen6, ssi

    def measure(self, gen6: dict, ssi: dict) -> dict:
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(validator, "verify_release", return_value={"universe": ["FPT"]}), \
                patch.object(validator, "resolve_market_session", return_value=self.SESSION):
            root = Path(folder)
            files = {f"{name}.json": {"signals": [gen6]} for name in validator.VERSION_MAP}
            files |= {f"{name}.json": {"signals": [ssi]} for name in validator.VERSION_MAP.values()}
            files["config/vnstock6.json"] = {"minimum_coverage": 1}
            files["config/ssi_independent.json"] = {
                "scoring_versions": [*validator.VERSION_MAP.values(), "ssi-v5.0-shadow-independent"],
            }
            (root / "config").mkdir()
            for name, value in files.items():
                (root / name).write_text(json.dumps(value), encoding="utf-8")
            report = root / "report.json"
            try:
                validator.validate(self.RELEASE, root=root, gen6_today_root=root, ssi_today_root=root, report_path=report)
            except RuntimeError:
                pass  # The report says what differed.
            return json.loads(report.read_text(encoding="utf-8"))

    def test_every_listed_name_is_one_the_engines_publish(self):
        # A misspelt name would be empty on both sides and count as equal forever.
        published = set(INDICATOR_EVIDENCE_FIELDS) | self.SSI_ROW_FIELDS | set(self.SHOWN_TWICE)
        listed = {field for _, fields in validator.NUMBER_SETS for field in fields}
        self.assertEqual(listed - published, set())
        self.assertEqual(self.SSI_ROW_FIELDS | set(self.SHOWN_TWICE), listed - set(INDICATOR_EVIDENCE_FIELDS))

    def test_the_code_knows_every_condition_and_reads_the_scores_group(self):
        conditions = {when for when, _ in validator.NUMBER_SETS}
        self.assertLessEqual(conditions - {None, "buy", "same_definitions"}, set(SIGNAL_DEFINITIONS))
        self.assertEqual(
            set(validator.GROUP_FIELDS["scores"]), {"score_trade", "score_hold", "decision", "confidence", "n_aligned"},
        )
        self.assertTrue(all(group["label"] and group["includes"] for group in validator.PARITY_LIST["groups"]))
        self.assertTrue(all(item["reason"] for item in validator.PARITY_LIST["not_compared"]))

    def test_a_name_listed_twice_is_refused(self):
        value = copy.deepcopy(validator.PARITY_LIST)
        value["not_compared"][0]["fields"].append("rsi_14")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "list.json"
            path.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "PARITY_LIST_INVALID"):
                validator.load_list(path)

    def test_a_clean_measurement_says_what_it_compared(self):
        report = self.measure(*self.rows())
        self.assertEqual(report["status"], "PASS")
        total = sum(len(fields) for fields in validator.GROUP_FIELDS.values())
        scope = report["scope"]
        self.assertEqual((scope["fields"], scope["fields_with_values"], scope["pairs"]), (total, total, total * 3))
        self.assertEqual(scope["by_group"], {name: len(fields) for name, fields in validator.GROUP_FIELDS.items()})
        self.assertEqual((scope["empty_fields"], scope["skipped_fields"], scope["unlisted_fields"]), ([], [], []))
        self.assertEqual(scope["unpaired_ssi_profiles"], ["ssi-v5.0-shadow-independent"])
        self.assertEqual(validator.summarize(report)["scope"], scope)

    def test_a_wrong_number_is_reported_by_name_whichever_number_it_is(self):
        for _, fields in validator.NUMBER_SETS:
            for field in fields:
                with self.subTest(field=field):
                    gen6, ssi = self.rows()
                    gen6["breakdown"][field] = 10.5
                    detail = self.measure(gen6, ssi)["versions"]["v6.4.18"]
                    self.assertEqual(detail["display_mismatch_by_name"], {field: 1})
                    self.assertEqual(detail["signal_value_mismatch_count"], 0)

    def test_a_number_only_one_engine_gives_is_a_mismatch(self):
        for engine in ("GEN6", "SSI"):
            with self.subTest(missing=engine):
                gen6, ssi = self.rows()
                (gen6["breakdown"] if engine == "GEN6" else ssi["indicator_evidence"]).pop("ema200")
                self.assertEqual(self.measure(gen6, ssi)["versions"]["v6.4.18"]["display_mismatch_by_name"], {"ema200": 1})

    def test_a_number_neither_engine_gives_is_equal_but_reported_as_empty(self):
        gen6, ssi = self.rows()
        gen6["breakdown"].pop("ema200")
        ssi["indicator_evidence"]["ema200"] = None
        report = self.measure(gen6, ssi)
        self.assertEqual((report["status"], report["scope"]["empty_fields"]), ("PASS", ["ema200"]))
        self.assertEqual(report["scope"]["fields_with_values"], report["scope"]["fields"] - 1)

    def test_adx_start_up_difference_is_rounding_and_a_wrong_adx_is_not(self):
        # VPX, 260 sessions, 29/12: the two smoothings start differently and still differ in the sixth digit.
        for field, ssi_value, status in (
            ("adx", 51.26849347668748, "PASS"), ("adx", 51.29, "FAIL"), ("supertrend", 51.26849347668748, "FAIL"),
        ):
            with self.subTest(field=field, ssi=ssi_value):
                gen6, ssi = self.rows()
                gen6["breakdown"][field] = 51.26849119025518
                ssi["indicator_evidence"][field] = ssi_value
                self.assertEqual(self.measure(gen6, ssi)["status"], status)

    def test_the_buy_plan_counts_only_where_gen6_says_buy(self):
        plan = ["entry", "stop", "tp1", "tp2"]
        for decision, status, skipped in (("NEUTRAL", "PASS", plan), ("BUY", "FAIL", []), ("STRONG BUY", "FAIL", [])):
            with self.subTest(decision=decision):
                gen6, ssi = self.rows(decision)
                for field in plan:
                    gen6["breakdown"].pop(field)
                report = self.measure(gen6, ssi)
                self.assertEqual((report["status"], report["scope"]["skipped_fields"]), (status, skipped))

    def test_inputs_of_a_definition_count_only_when_both_engines_declare_it(self):
        gen6, ssi = self.rows()
        gen6["breakdown"]["signal_definitions"] = {**SIGNAL_DEFINITIONS, "fund_core": "another_definition"}
        gen6["breakdown"]["pe_ttm"] = 99.0
        report = self.measure(gen6, ssi)
        self.assertEqual(report["status"], "PASS")
        self.assertIn("pe_ttm", report["scope"]["skipped_fields"])
        self.assertNotIn("growth_revenue_yoy", report["scope"]["skipped_fields"])

    def test_a_new_shared_number_nobody_listed_is_reported_without_failing(self):
        gen6, ssi = self.rows()
        gen6["breakdown"]["ichimoku"] = 1.0
        ssi["indicator_evidence"]["ichimoku"] = 2.0
        ssi["indicator_evidence"]["only_ssi_has_this"] = 1.0
        report = self.measure(gen6, ssi)
        self.assertEqual((report["status"], report["scope"]["unlisted_fields"]), ("PASS", ["ichimoku"]))


class DriftMonitorTests(unittest.TestCase):
    def test_monitor_watches_the_same_signals_and_versions(self):
        # The monitor also runs in the SSI workflow, which must not read the Gen 6 comparison, so it keeps its own copy.
        self.assertEqual(monitor_gen6_ssi_drift.SIGNALS, validator.SIGNALS)
        self.assertEqual(monitor_gen6_ssi_drift.VERSION_MAP, validator.VERSION_MAP)


if __name__ == "__main__":
    unittest.main()
