from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch

from scripts import ssi_direct_collector as collector
from scripts import ssi_raw_store as store

ROOT = Path(__file__).resolve().parents[1]
TEMP_ROOT = ROOT / ".tmp" / "ssi-raw-store-tests"
TEMP_ROOT.mkdir(parents=True, exist_ok=True)


class FakeTransport:
    def fetch(self, endpoint, source, symbol, parameters):
        if endpoint == "reference":
            return [{"symbol": "FPT", "icb_name": "Technology"}]
        if endpoint in {"ohlcv", "index_ohlcv", "ohlcv_intraday"}:
            return [{"time": "2026-11-25", "open": 10, "high": 11, "low": 9, "close": 10.5, "volume": 1000}]
        return [{"time": "2026-11-25", "value": 1}]


def config():
    return {"namespace":"ssi-independent-raw", "market_history_calendar_days":800, "flow_history_calendar_days":45, "minimum_ohlcv_symbols":1, "max_workers":1, "universe":["FPT"]}


class SsiRawStoreTests(unittest.TestCase):
    def test_release_is_hashed_immutable_and_standalone(self):
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            root = Path(temp)
            manifest = collector.collect_release(config(), FakeTransport(), root, cadence="daily", signal_date=date(2026,11,25), created_at=datetime(2026,11,25,9,0,tzinfo=timezone.utc))
            verified = store.verify_release(root / "releases" / manifest["release_id"])
            self.assertFalse(verified["contract"]["gen6_dependency"])
            self.assertFalse(verified["contract"]["vnstock_dependency"])
            self.assertEqual(verified["namespace"], "ssi-independent-raw")
            self.assertEqual(json.loads((root / "current.json").read_text())["release_id"], manifest["release_id"])

    def test_pointer_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            root = Path(temp)
            (root / "current.json").write_text(json.dumps({"release_id":"../../bad"}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "CURRENT_RELEASE_ID_INVALID"):
                store.load_current_manifest(root)

    def test_history_bootstrap_is_past_only(self):
        equity, index, manifest = store.load_history_bootstrap()
        self.assertTrue(manifest and manifest["historical_only"] and manifest["immutable"])
        cutoff = date.fromisoformat(manifest["cutoff_date"])
        self.assertTrue(all(store.row_date(row) < cutoff for rows in equity.values() for row in rows))
        self.assertTrue(all(store.row_date(row) < cutoff for row in index))

    def test_slow_endpoint_falls_back_to_ssi_owned_history_bootstrap(self):
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            root = Path(temp)
            manifest = collector.collect_release(
                config(), FakeTransport(), root, cadence="intraday",
                signal_date=date(2026, 12, 2),
                created_at=datetime(2026, 12, 2, 7, 30, tzinfo=timezone.utc),
            )
            bootstrap_id = "history-20261201-12345678"
            bootstrap = root / "history-bootstrap" / bootstrap_id
            values = [{
                "schema_version": 1, "source": "SSI_HISTORY_BOOTSTRAP",
                "endpoint": "balance_sheet", "symbol": "FPT", "status": "success",
                "row_count": 1,
                "rows": [{"report_period": "2026Q3", "item_id": "BS_TOTAL_ASSETS", "item_value": 1}],
            }]
            metadata = store.write_jsonl(bootstrap / store.ENDPOINTS["balance_sheet"][1], values)
            metadata["path"] = store.ENDPOINTS["balance_sheet"][1]
            bootstrap_manifest = {
                "schema_version": 1, "namespace": "ssi-independent-history-bootstrap",
                "bootstrap_id": bootstrap_id, "cutoff_date": "2026-12-01",
                "historical_only": True, "immutable": True, "runtime_gen6_dependency": False,
                "datasets": [metadata],
            }
            (bootstrap / "manifest.json").write_text(json.dumps(bootstrap_manifest), encoding="utf-8")
            (root / "history-bootstrap" / "current.json").write_text(
                json.dumps({"bootstrap_id": bootstrap_id}), encoding="utf-8",
            )
            release = root / "releases" / manifest["release_id"]
            resolved, source_id = store.read_endpoint_with_fallback(release, "balance_sheet")
            self.assertEqual(source_id, bootstrap_id)
            self.assertEqual(resolved[0]["symbol"], "FPT")
            self.assertEqual(resolved[0]["resolution_policy"], "historical_ssi_bootstrap")
            self.assertEqual(resolved[0]["resolved_from_release_id"], bootstrap_id)
    def test_confirmed_empty_insider_does_not_resurrect_older_deals(self):
        """FHSC dropped STB's 2025-12-09 deal from its window; keep it dropped."""
        class InsiderTransport(FakeTransport):
            def __init__(self, insider_rows, pagination):
                self.insider_rows, self.pagination = insider_rows, pagination

            def fetch(self, endpoint, source, symbol, parameters):
                if endpoint == "insider_deal":
                    return list(self.insider_rows)
                return super().fetch(endpoint, source, symbol, parameters)

            def pagination_for(self, endpoint, symbol):
                return self.pagination if endpoint == "insider_deal" else None

        old_deal = [{"disclosure_id": "dc_old", "side": "TRADE_SELL", "execution": {"date": "2025-12-09"}}]
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            root = Path(temp)
            collector.collect_release(
                config(), InsiderTransport(old_deal, {"total_pages": 1, "verified_empty": False}), root,
                cadence="daily", signal_date=date(2026, 12, 8),
                created_at=datetime(2026, 12, 8, 16, 30, tzinfo=timezone.utc),
            )
            confirmed = collector.collect_release(
                config(), InsiderTransport([], {"total_pages": 0, "verified_empty": True}), root,
                cadence="daily", signal_date=date(2026, 12, 15),
                created_at=datetime(2026, 12, 15, 16, 30, tzinfo=timezone.utc),
            )
            resolved, _ = store.read_endpoint_with_fallback(root / "releases" / confirmed["release_id"], "insider_deal")
            self.assertEqual(resolved[0]["status"], "empty")
            self.assertNotIn("resolved_from_release_id", resolved[0])
            unverified = collector.collect_release(
                config(), InsiderTransport([], None), root,
                cadence="daily", signal_date=date(2026, 12, 16),
                created_at=datetime(2026, 12, 16, 16, 30, tzinfo=timezone.utc),
            )
            # An unconfirmed empty answer searches older releases, but stops at
            # the newer confirmed-empty release instead of the 2025 deal.
            resolved, _ = store.read_endpoint_with_fallback(root / "releases" / unverified["release_id"], "insider_deal")
            self.assertEqual(resolved[0]["resolved_from_release_id"], confirmed["release_id"])
            self.assertEqual(resolved[0]["rows"], [])

    def test_daily_reuses_the_last_book_observed_before_the_close(self):
        """ADR-023, 21/12: an evening re-run read the post-close book (15:32);
        the daily must keep the 14:25 run's closing-auction book (14:38)."""
        class BookTransport(FakeTransport):
            def __init__(self, updated_at):
                self.updated_at = updated_at

            def fetch(self, endpoint, source, symbol, parameters):
                if endpoint == "order_book":
                    return [{
                        "symbol": "FPT", "updated_at": self.updated_at,
                        "bids": [{"price": 10, "volume": 5000}], "asks": [{"price": 11, "volume": 300}],
                    }]
                return super().fetch(endpoint, source, symbol, parameters)

        day = date(2026, 11, 25)
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            root = Path(temp)
            last_slot = collector.collect_release(
                config(), BookTransport("2026-11-25T14:38:12+07:00"), root, cadence="intraday",
                signal_date=day, created_at=datetime(2026, 11, 25, 7, 27, tzinfo=timezone.utc),
            )
            collector.collect_release(
                config(), BookTransport("2026-11-25T15:32:40+07:00"), root, cadence="intraday",
                signal_date=day, created_at=datetime(2026, 11, 25, 14, 43, tzinfo=timezone.utc),
            )
            daily = collector.collect_release(
                config(), FakeTransport(), root, cadence="daily",
                signal_date=day, created_at=datetime(2026, 11, 25, 16, 31, tzinfo=timezone.utc),
            )
            self.assertFalse((root / "releases" / daily["release_id"] / store.ENDPOINTS["order_book"][1]).exists())
            resolved, source_id = store.read_endpoint_with_fallback(root / "releases" / daily["release_id"], "order_book")
            self.assertEqual(source_id, last_slot["release_id"])
            self.assertEqual(resolved[0]["resolved_from_release_id"], last_slot["release_id"])
            self.assertEqual(resolved[0]["resolution_policy"], "same_session_open_book")
            self.assertEqual(resolved[0]["rows"][-1]["updated_at"], "2026-11-25T14:38:12+07:00")

    def test_daily_has_no_book_when_only_post_close_books_exist(self):
        class LateBook(FakeTransport):
            def fetch(self, endpoint, source, symbol, parameters):
                if endpoint == "order_book":
                    return [{"symbol": "FPT", "updated_at": "2026-11-25T15:00:01+07:00", "bids": [], "asks": []}]
                return super().fetch(endpoint, source, symbol, parameters)

        day = date(2026, 11, 25)
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            root = Path(temp)
            collector.collect_release(
                config(), LateBook(), root, cadence="intraday",
                signal_date=day, created_at=datetime(2026, 11, 25, 14, 43, tzinfo=timezone.utc),
            )
            daily = collector.collect_release(
                config(), FakeTransport(), root, cadence="daily",
                signal_date=day, created_at=datetime(2026, 11, 25, 16, 31, tzinfo=timezone.utc),
            )
            resolved, source_id = store.read_endpoint_with_fallback(root / "releases" / daily["release_id"], "order_book")
            self.assertIsNone(source_id)
            self.assertEqual(resolved, [])

    def test_earlier_order_books_are_those_seen_in_the_sessions_before(self):
        """ADR-064: one list per market session before this one, newest first; books read after the
        close, books of the session itself and later releases are not among them."""
        class DayBook(FakeTransport):
            def __init__(self, day, seen_at, volume):
                self.day, self.seen_at, self.volume = day.isoformat(), seen_at, volume

            def fetch(self, endpoint, source, symbol, parameters):
                if endpoint == "order_book":
                    return [{"symbol": "FPT", "updated_at": f"{self.day}T{self.seen_at}+07:00",
                             "bids": [{"price": 10, "volume": self.volume}], "asks": []}]
                return [{**row, "time": self.day} if "time" in row else row for row in super().fetch(endpoint, source, symbol, parameters)]

        def volumes(sessions):
            return [[book["FPT"]["bids"][0]["volume"] for book in books] for books in sessions]

        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            root = Path(temp)
            releases = {}
            for day, cadence, collected, seen_at, volume in (
                (20, "intraday", "07:27", "14:38:12", 100),
                (23, "intraday", "02:26", "09:33:00", 200), (23, "intraday", "07:27", "14:38:12", 300),
                (24, "intraday", "03:26", "10:31:00", 400), (24, "intraday", "08:40", "15:32:40", 999),
                (25, "intraday", "02:26", "09:33:00", 500), (25, "intraday", "07:27", "14:38:12", 600),
                (25, "daily", "16:31", None, None), (26, "intraday", "02:26", "09:33:00", 700),
            ):
                hour, minute = (int(part) for part in collected.split(":"))
                manifest = collector.collect_release(
                    config(), DayBook(date(2026, 11, day), seen_at, volume), root, cadence=cadence,
                    signal_date=date(2026, 11, day), created_at=datetime(2026, 11, day, hour, minute, tzinfo=timezone.utc),
                )
                releases[(day, collected)] = root / "releases" / manifest["release_id"]
            for run in ("07:27", "16:31"):
                with self.subTest(run=run):
                    self.assertEqual(volumes(store.read_earlier_order_books(releases[(25, run)], 10)), [[400], [300, 200], [100]])
            self.assertEqual(volumes(store.read_earlier_order_books(releases[(25, "07:27")], 2)), [[400], [300, 200]])
            self.assertEqual(volumes(store.read_earlier_order_books(releases[(26, "02:26")], 1)), [[600, 500]])
            self.assertEqual(store.read_earlier_order_books(releases[(20, "07:27")], 10), [])

    def test_a_release_is_verified_once_per_process(self):
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            root = Path(temp)
            manifest = collector.collect_release(
                config(), FakeTransport(), root, cadence="daily", signal_date=date(2026, 11, 25),
                created_at=datetime(2026, 11, 25, 9, 0, tzinfo=timezone.utc),
            )
            release = root / "releases" / manifest["release_id"]
            with patch.object(store, "verify_release", side_effect=store.verify_release) as check:
                first, second = store.verified_manifest(release), store.verified_manifest(release)
            self.assertEqual(check.call_count, 1)
            self.assertIs(first, second)
            self.assertEqual(first["release_id"], manifest["release_id"])

    def test_order_book_observation_time_and_session_close(self):
        def book(updated_at=None, fetched_at=None):
            return {"rows": [{"updated_at": updated_at}] if updated_at else [{}], "fetched_at": fetched_at}

        self.assertTrue(store.order_book_observed_in_session(book("2026-12-21T14:45:00+07:00"), "2026-12-21"))
        self.assertFalse(store.order_book_observed_in_session(book("2026-12-21T14:45:01+07:00"), "2026-12-21"))
        # UTC and naive (read as ICT) timestamps are compared in ICT.
        self.assertTrue(store.order_book_observed_in_session(book("2026-12-21T07:40:00Z"), "2026-12-21"))
        self.assertFalse(store.order_book_observed_in_session(book("2026-12-21T08:00:00+00:00"), "2026-12-21"))
        self.assertTrue(store.order_book_observed_in_session(book("2026-12-21T14:31:00"), "2026-12-21"))
        # No row time: the fetch time decides; no time at all is not in session.
        self.assertTrue(store.order_book_observed_in_session(book(fetched_at="2026-12-21T07:27:08+00:00"), "2026-12-21"))
        self.assertFalse(store.order_book_observed_in_session(book(fetched_at="2026-12-21T14:43:19+00:00"), "2026-12-21"))
        self.assertFalse(store.order_book_observed_in_session(book(), "2026-12-21"))
        self.assertFalse(store.order_book_observed_in_session(None, "2026-12-21"))


if __name__ == "__main__":
    unittest.main()
