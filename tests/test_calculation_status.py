import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.calculation_status import (
    write_engine_status, write_independent_pair_status, write_pair_status,
    write_standalone_engine_status,
)


RELEASE = "20261130T154022Z-a1b2c3d4"
RUN_URL = "https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/123"


class CalculationStatusTests(unittest.TestCase):
    @patch("scripts.calculation_status._write_json")
    @patch("scripts.calculation_status._read_json")
    def test_failure_preserves_last_success(self, read_json, write_json):
        read_json.return_value = {
            "last_success_raw_release_id": RELEASE,
            "last_success_at": "2026-11-30T16:00:00+00:00",
        }
        failed = write_engine_status(
            Path("unused"), engine="gen6", status="failure",
            raw_release_id="20261201T010203Z-deadbeef", cadence="intraday",
            requested_engine="gen6", run_id="123", run_url=RUN_URL,
            updated_at="2026-12-01T01:05:00+00:00", failed_step="gen6_calculation",
            error_summary="calculation failed",
        )
        self.assertEqual(failed["status"], "failure")
        self.assertEqual(failed["last_success_raw_release_id"], RELEASE)
        self.assertEqual(failed["last_success_at"], "2026-11-30T16:00:00+00:00")
        write_json.assert_called_once()

    @patch("scripts.calculation_status._write_json")
    @patch("scripts.calculation_status._read_json", return_value={})
    def test_success_advances_last_success(self, _read_json, write_json):
        success = write_engine_status(
            Path("unused"), engine="ssi", status="success", raw_release_id=RELEASE,
            cadence="weekly", requested_engine="ssi", run_id="123", run_url=RUN_URL,
            updated_at="2026-12-01T01:05:00Z",
        )
        self.assertEqual(success["last_success_raw_release_id"], RELEASE)
        self.assertEqual(success["failed_step"], None)
        self.assertEqual(success["error_summary"], None)
        write_json.assert_called_once()

    @patch("scripts.calculation_status._write_json")
    def test_pair_status_distinguishes_pass_fail_and_incomplete(self, _write_json):
        passed = write_pair_status(
            Path("unused"), raw_release_id=RELEASE, gen6_status="success",
            ssi_status="success", parity_status="success", run_id="123", run_url=RUN_URL,
        )
        failed = write_pair_status(
            Path("unused"), raw_release_id=RELEASE, gen6_status="success",
            ssi_status="success", parity_status="failure", run_id="123", run_url=RUN_URL,
        )
        incomplete = write_pair_status(
            Path("unused"), raw_release_id=RELEASE, gen6_status="success",
            ssi_status="failure", parity_status="skipped", run_id="123", run_url=RUN_URL,
        )
        self.assertEqual(passed["status"], "PASS")
        self.assertEqual(failed["status"], "FAIL")
        self.assertEqual(incomplete["status"], "INCOMPLETE")

    @patch("scripts.calculation_status._write_json")
    @patch("scripts.calculation_status._read_json", return_value={})
    def test_rejects_non_github_run_url(self, _read_json, _write_json):
        with self.assertRaises(ValueError):
            write_engine_status(
                Path("unused"), engine="ssi", status="failure", raw_release_id=RELEASE,
                cadence="daily", requested_engine="ssi", run_id="123",
                run_url="https://example.com/run/123",
            )

    @patch("scripts.calculation_status._write_json")
    @patch("scripts.calculation_status._read_json", return_value={})
    def test_standalone_engines_keep_distinct_input_release_contracts(self, _read_json, _write_json):
        gen6 = write_standalone_engine_status(
            Path("unused"), engine="gen6", status="success",
            input_release_id="20261202T073557Z", cadence="intraday",
            signal_date="2026-12-02", run_id="123", run_url=RUN_URL,
        )
        ssi = write_standalone_engine_status(
            Path("unused"), engine="ssi", status="success",
            input_release_id="20261202T073115Z-b51a5a2e", cadence="intraday",
            signal_date="2026-12-02", run_id="124", run_url=RUN_URL,
        )
        self.assertEqual(gen6["mode"], "independent")
        self.assertIsNone(gen6["raw_release_id"])
        self.assertEqual(ssi["raw_release_id"], "20261202T073115Z-b51a5a2e")

    @patch("scripts.calculation_status._write_json")
    @patch("scripts.calculation_status._read_json", return_value={})
    def test_gen6_accepts_canonical_shared_raw_lineage(self, _read_json, _write_json):
        shared_release = "20261203T012130Z-6370b07f"
        gen6 = write_standalone_engine_status(
            Path("unused"), engine="gen6", status="success",
            input_release_id=shared_release, cadence="daily",
            signal_date="2026-12-02", run_id="125", run_url=RUN_URL,
        )
        self.assertEqual(gen6["input_release_id"], shared_release)
        self.assertEqual(gen6["raw_release_id"], shared_release)

    @patch("scripts.calculation_status._write_json")
    @patch("scripts.calculation_status._read_json")
    def test_independent_pair_uses_published_serving_and_nonblocking_drift(self, read_json, _write_json):
        def value(path):
            text = path.as_posix()
            if "vnstock6/current/metadata.json" in text:
                return {"release_id": "20261202T073557Z", "coverage": {"v6": {"max": "2026-12-02"}}}
            if "serving/ssi/current/metadata.json" in text:
                return {
                    "primary_version": "ssi-v4.19-shadow-independent", "signal_date": "2026-12-02",
                    "source_provenance": {"raw_release_id": "20261202T073115Z-b51a5a2e"},
                }
            if "gen6-ssi-drift.json" in text:
                return {"status": "INPUT_DRIFT"}
            return {"status": "success"}
        read_json.side_effect = value
        pair = write_independent_pair_status(
            Path("unused"), run_id="124", run_url=RUN_URL,
            updated_at="2026-12-02T08:00:00Z",
        )
        self.assertEqual(pair["status"], "PASS")
        self.assertFalse(pair["blocking"])
        self.assertEqual(pair["comparison_status"], "INPUT_DRIFT")
        self.assertFalse(pair["comparison_blocking"])
        self.assertNotEqual(
            pair["engines"]["gen6"]["input_release_id"],
            pair["engines"]["ssi"]["input_release_id"],
        )


if __name__ == "__main__":
    unittest.main()
