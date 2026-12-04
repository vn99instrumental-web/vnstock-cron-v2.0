import json
import tempfile
import unittest
from pathlib import Path

from scripts.ssi_serving_freshness import assess


class SsiServingFreshnessTests(unittest.TestCase):
    RELEASE = "20261204T080635Z-ff52d870"

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    def write(self, path: str, value: dict):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(value), encoding="utf-8")

    def candidate(self, day: str, snap: str):
        self.write(f"output/ssi/raw/releases/{self.RELEASE}/manifest.json", {
            "release_id": self.RELEASE,
            "signal_date": day,
            "market_signal_date": day,
            "market_snap_time": snap,
        })

    def serving(self, day: str, snap: str):
        version = "ssi-v4.19-shadow-independent"
        self.write("output/serving/ssi/current/metadata.json", {
            "primary_version": version, "signal_date": day,
        })
        self.write(f"output/serving/ssi/current/today/{version}.json", {
            "signal_date": day,
            "signals": [
                {"symbol": "FPT", "signal_date": day, "snap_time": snap},
                {"symbol": "SSI", "signal_date": day, "snap_time": snap},
            ],
        })

    def test_older_market_day_is_not_published_even_if_collected_later(self):
        self.candidate("2026-12-03", "15:00")
        self.serving("2026-12-04", "14:25")
        result = assess(self.root, self.RELEASE)
        self.assertFalse(result["publish"])
        self.assertEqual(result["reason"], "older_market_observation")

    def test_older_session_on_same_day_is_not_published(self):
        self.candidate("2026-12-04", "11:25")
        self.serving("2026-12-04", "14:25")
        self.assertFalse(assess(self.root, self.RELEASE)["publish"])

    def test_same_session_can_retry_calculation(self):
        self.candidate("2026-12-04", "14:25")
        self.serving("2026-12-04", "14:25")
        self.assertTrue(assess(self.root, self.RELEASE)["publish"])

    def test_newer_session_is_allowed(self):
        self.candidate("2026-12-04", "15:00")
        self.serving("2026-12-04", "14:25")
        self.assertTrue(assess(self.root, self.RELEASE)["publish"])

    def test_first_publish_is_allowed(self):
        self.candidate("2026-12-04", "15:00")
        self.assertTrue(assess(self.root, self.RELEASE)["publish"])

    def test_inconsistent_current_serving_fails_closed(self):
        self.candidate("2026-12-04", "15:00")
        self.serving("2026-12-04", "14:25")
        version = "ssi-v4.19-shadow-independent"
        self.write(f"output/serving/ssi/current/today/{version}.json", {
            "signal_date": "2026-12-04",
            "signals": [
                {"symbol": "FPT", "signal_date": "2026-12-04", "snap_time": "14:25"},
                {"symbol": "SSI", "signal_date": "2026-12-04", "snap_time": "11:25"},
            ],
        })
        with self.assertRaisesRegex(ValueError, "INCONSISTENT_SERVING_OBSERVATIONS"):
            assess(self.root, self.RELEASE)

    def test_existing_serving_without_metadata_fails_closed(self):
        self.candidate("2026-12-04", "15:00")
        self.write("output/serving/ssi/current/dashboard.json", {"signal_date": "2026-12-04"})
        with self.assertRaisesRegex(ValueError, "METADATA_MISSING"):
            assess(self.root, self.RELEASE)


if __name__ == "__main__":
    unittest.main()
