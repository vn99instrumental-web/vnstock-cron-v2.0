from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from scripts import ssi_direct_collector as collector
from scripts import ssi_market_history as history
from scripts.ssi_raw_features import load_ssi_market_history_through

FIRST = date(2026, 11, 2)
CONFIG = {
    "namespace": "ssi-independent-raw", "market_history_calendar_days": 90, "flow_history_calendar_days": 45,
    "minimum_ohlcv_symbols": 1, "max_workers": 1, "universe": ["VNM", "FPT"],
}


class Transport:
    """Each day's release returns its last three sessions, and revises the older two."""

    def __init__(self, day: date):
        self.day = day

    def fetch(self, endpoint, source, symbol, parameters):
        if endpoint == "reference":
            return [{"symbol": "FPT", "icb_name": "Technology"}, {"symbol": "VNM", "icb_name": "Food"}]
        if endpoint in {"ohlcv", "index_ohlcv", "ohlcv_intraday"}:
            return [
                {"time": (self.day - timedelta(days=back)).isoformat(), "open": 10_000, "high": 12_000, "low": 9_000,
                 "close": 10_000 + self.day.toordinal() % 97 + back / 7, "volume": 1_000 + back}
                for back in range(3)
            ]
        return [{"time": self.day.isoformat(), "value": 1}]


def collect(root: Path, day: date, hour: int = 9) -> Path:
    manifest = collector.collect_release(
        CONFIG, Transport(day), root, cadence="daily", signal_date=day,
        created_at=datetime(day.year, day.month, day.day, hour, tzinfo=timezone.utc),
    )
    return root / "releases" / manifest["release_id"]


class SsiMarketHistoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "raw"
        self.releases = [collect(self.root, FIRST + timedelta(days=offset)) for offset in range(18)]

    def fold(self) -> dict:
        self.covered = history.covered_releases(self.root, 15)
        return history.build(self.root, self.covered)

    def archive(self) -> None:
        for path in self.covered:
            shutil.rmtree(path)

    def assert_same(self, left, right):
        # json keeps the order of symbols and the exact digits of every number.
        self.assertEqual(json.dumps(left), json.dumps(right))

    def test_answer_is_identical_after_the_old_releases_are_gone(self):
        expected = {path: load_ssi_market_history_through(path) for path in self.releases[3:]}
        manifest = self.fold()
        self.assertEqual([path.name for path in self.covered], list(manifest["covered_releases"]))
        self.assertEqual(len(self.covered), 3)
        self.archive()
        for path, answer in expected.items():
            self.assert_same(history.load_market_history_through(path), answer)
        # The production reader does lose bars there: the file is what keeps them.
        self.assertNotEqual(json.dumps(load_ssi_market_history_through(self.releases[-1])),
                            json.dumps(expected[self.releases[-1]]))

    def test_without_a_file_every_release_is_read(self):
        self.assert_same(history.load_market_history_through(self.releases[-1]),
                         load_ssi_market_history_through(self.releases[-1]))

    def test_older_release_never_sees_bars_collected_after_it(self):
        expected = load_ssi_market_history_through(self.releases[1])
        self.fold()
        self.assert_same(history.load_market_history_through(self.releases[1]), expected)

    def test_older_release_stops_when_its_history_was_archived(self):
        self.fold()
        shutil.rmtree(self.releases[0])
        with self.assertRaisesRegex(RuntimeError, "RELEASE_ARCHIVED"):
            history.load_market_history_through(self.releases[1])

    def test_release_that_arrives_late_is_not_lost(self):
        self.fold()
        collect(self.root, FIRST + timedelta(days=1), hour=11)
        newest = self.releases[-1]
        self.assert_same(history.load_market_history_through(newest), load_ssi_market_history_through(newest))
        self.archive()
        with self.assertRaisesRegex(RuntimeError, "RELEASE_ARCHIVED"):
            history.load_market_history_through(newest)

    def test_next_fold_continues_from_the_file(self):
        self.fold()
        self.archive()
        self.releases += [collect(self.root, FIRST + timedelta(days=offset)) for offset in range(18, 21)]
        newest = self.releases[-1]
        expected = history.load_market_history_through(newest)
        manifest = self.fold()
        self.assertEqual(len(manifest["covered_releases"]), 6)
        self.archive()
        self.assert_same(history.load_market_history_through(newest), expected)

    def test_changed_file_is_refused(self):
        manifest = self.fold()
        path = self.root / history.FOLDER / manifest["history_id"] / history.DATA_NAME
        path.write_bytes(path.read_bytes()[:-1] + b"x")
        with self.assertRaisesRegex(ValueError, "INTEGRITY_MISMATCH"):
            history.load_market_history_through(self.releases[-1])

    def test_pointer_cannot_leave_the_folder(self):
        self.fold()
        (self.root / history.FOLDER / "current.json").write_text('{"history_id": "../../x"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "ID_INVALID"):
            history.load_market_history_through(self.releases[-1])

    def test_keeps_the_sessions_v5_needs(self):
        with self.assertRaisesRegex(ValueError, "KEEP_BELOW_MINIMUM"):
            history.covered_releases(self.root, 14)

    def test_comparison_sees_a_changed_missing_or_retyped_value(self):
        base = {"a": [1.0, None], "b": 2}
        self.assertEqual(history._differences(base, {"a": [1.0, None], "b": 2}), [])
        self.assertEqual(history._differences(base, {"a": [1.0000001, None], "b": 2}), [".a[0]"])
        self.assertEqual(history._differences(base, {"a": [1.0, None]}), [".b"])
        self.assertEqual(history._differences(base, {"a": [1.0, None], "b": 2.0}), [".b"])


if __name__ == "__main__":
    unittest.main()
