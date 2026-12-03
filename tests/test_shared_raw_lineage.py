from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import shared_raw_collector as collector


class SharedRawLineageTests(unittest.TestCase):
    def test_slow_endpoint_uses_latest_earlier_verified_release(self):
        current = Path("root/releases/20261127T070500Z-aaaaaaaa")
        candidate = Path("root/releases/20261127T000500Z-bbbbbbbb")
        envelope = {
            "symbol": "FPT", "status": "success",
            "rows": [{"endpoint": "proprietary_flow"}],
        }
        with patch.object(
            collector, "_verified_immutable_manifest", return_value={"universe": ["FPT"]},
        ), patch.object(
            collector, "_fallback_candidates", return_value=[candidate],
        ), patch.object(collector, "read_dataset", return_value=[envelope]):
            values, source_release_id = collector.read_endpoint_with_fallback(
                current, "proprietary_flow",
            )
        self.assertEqual(values[0]["rows"], [{"endpoint": "proprietary_flow"}])
        self.assertEqual(values[0]["resolved_from_release_id"], candidate.name)
        self.assertEqual(source_release_id, candidate.name)

    def test_order_book_never_falls_back_across_market_sessions(self):
        current = Path("root/releases/20261127T080500Z-aaaaaaaa")
        candidate_manifest = Path("root/releases/20261126T000500Z-bbbbbbbb/manifest.json")
        sessions = [
            {"market_signal_date": "2026-11-27"},
            {"market_signal_date": "2026-11-26"},
        ]
        with patch.object(Path, "exists", autospec=True, side_effect=lambda path: "20261126T000500Z" in str(path)), patch.object(
            Path, "glob", return_value=[candidate_manifest]
        ), patch.object(collector, "resolve_market_session", side_effect=sessions), patch.object(
            collector, "verify_release", return_value={"market_signal_date": "2026-11-26"}
        ), patch.object(collector, "read_dataset") as read:
            values, source_release_id = collector.read_endpoint_with_fallback(current, "order_book")
        self.assertEqual(values, [])
        self.assertIsNone(source_release_id)
        read.assert_not_called()


if __name__ == "__main__":
    unittest.main()
