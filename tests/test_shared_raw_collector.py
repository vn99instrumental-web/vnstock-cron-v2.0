from __future__ import annotations

import copy
import json
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch

from scripts import shared_raw_collector as raw

ROOT = Path(__file__).resolve().parents[1]
TEMP_ROOT = ROOT / ".tmp" / "shared-raw-tests"
TEMP_ROOT.mkdir(parents=True, exist_ok=True)


class FakeTransport:
    def __init__(self, *, fail_ohlcv: set[str] | None = None):
        self.fail_ohlcv = fail_ohlcv or set()
        self.calls: list[tuple[str, str, str | None, dict]] = []

    def fetch(self, endpoint: str, source: str, symbol: str | None, parameters: dict):
        self.calls.append((endpoint, source, symbol, parameters))
        if endpoint == "ohlcv" and symbol in self.fail_ohlcv:
            raise RuntimeError("fixture transport failure containing no secret")
        if endpoint in {"ohlcv", "ohlcv_intraday", "index_ohlcv"}:
            return [{
                "time": "2026-11-25", "open": 100, "high": 103,
                "low": 99, "close": 102, "volume": 1000,
            }]
        if endpoint in {"foreign_flow", "foreign_flow_fhsc"}:
            return [{"time": "2026-11-25", "foreign_net_value": 100_000_000}]
        if endpoint == "session_stats":
            return [{"symbol": symbol, "time": "2026-11-25", "total_value": 1_000_000_000, "total_buy_trade_volume": 1000, "total_sell_trade_volume": 1000, "total_buy_trade": 10, "total_sell_trade": 10}]
        if endpoint == "active_session":
            return [{"symbol": symbol, "date": "2026-11-25", "active_buy_volume": 1000, "active_sell_volume": 1000, "buy_order_count": 10, "sell_order_count": 10}]
        if endpoint == "reference":
            return [{"symbol": "FPT", "industry": "Technology"}, {"symbol": "HPG", "industry": "Materials"}]
        if endpoint in {"balance_sheet", "income_statement", "cash_flow"}:
            return [{
                "report_period": "2026Q3", "item_id": f"RAW_{endpoint.upper()}",
                "item_name": endpoint, "item_unit": "VND", "item_value": 123,
            }]
        if endpoint == "order_book":
            return [{"time": "2026-11-25T15:00:00+07:00", "bid_volume_1": 10, "ask_volume_1": 8}]
        if endpoint == "proprietary_flow":
            return [{"time": "2026-11-25", "net_value": 5_000_000}]
        if endpoint == "insider_deal":
            return [{"transaction_date": "2026-11-20", "transaction_type": "buy"}]
        raise AssertionError(endpoint)


def config() -> dict:
    return {
        "schema_version": 1,
        "namespace": "ssi-fhsc-raw",
        "sources": {"market": "ssi", "fundamental": "fhsc"},
        "market_history_calendar_days": 800,
        "flow_history_calendar_days": 45,
        "minimum_ohlcv_symbols": 2,
        "max_workers": 2,
        "universe": ["FPT", "HPG"],
    }


class SharedRawCollectorTests(unittest.TestCase):
    def collect(self, root: Path, *, mode: str = "full", transport: FakeTransport | None = None):
        return raw.collect_release(
            config(),
            transport or FakeTransport(),
            root,
            mode=mode,
            signal_date=date(2026, 11, 25),
            created_at=datetime(2026, 11, 25, 9, 30, tzinfo=timezone.utc),
        )

    def test_full_release_is_immutable_hashed_and_source_explicit(self):
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            root = Path(temp)
            transport = FakeTransport()
            manifest = self.collect(root, transport=transport)
            release_dir = root / "releases" / manifest["release_id"]

            verified = raw.verify_release(release_dir)
            self.assertEqual(verified["qc"]["status"], "passed")
            self.assertEqual(verified["contract"]["calculated_fields"], [])
            self.assertEqual(verified["market_signal_date"], "2026-11-25")
            self.assertEqual(verified["signal_date"], verified["market_signal_date"])
            self.assertEqual(verified["market_snap_time"], "15:00")
            self.assertEqual(verified["collection_query_end_date"], "2026-11-25")
            for endpoint in ("balance_sheet", "income_statement", "cash_flow"):
                relative = raw.ENDPOINTS[endpoint][1]
                self.assertTrue(relative.endswith(".jsonl.gz"))
                envelopes = raw.read_dataset(release_dir, relative)
                self.assertEqual(len(envelopes), 2)
                self.assertTrue(all(value["source"] == "FHSC" for value in envelopes))
            self.assertFalse(verified["contract"]["gen6_dependency"])
            self.assertEqual(json.loads((root / "current.json").read_text())["release_id"], manifest["release_id"])
            self.assertEqual({call[1] for call in transport.calls if call[0] in {"ohlcv", "foreign_flow", "session_stats"}}, {"SSI"})
            self.assertEqual({call[1] for call in transport.calls if call[0] in {"balance_sheet", "income_statement", "cash_flow"}}, {"FHSC"})
            with self.assertRaisesRegex(FileExistsError, "IMMUTABLE"):
                self.collect(root)

    def test_intraday_cadence_has_live_inputs_but_skips_slow_statements(self):
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            transport = FakeTransport()
            manifest = self.collect(Path(temp), mode="market", transport=transport)
            called = {call[0] for call in transport.calls}
            self.assertTrue({"ohlcv_intraday", "order_book", "foreign_flow_fhsc", "active_session"} <= called)
            self.assertFalse({"balance_sheet", "income_statement", "cash_flow", "proprietary_flow", "insider_deal"} & called)
            self.assertEqual(manifest["cadence"], "intraday")
            self.assertEqual(manifest["mode"], "market")

    def test_intraday_session_prefers_live_bars_over_stale_daily_close(self):
        manifest = {
            "cadence": "intraday",
            "created_at": "2026-11-30T02:26:08+00:00",
            "collection_query_end_date": "2026-11-30",
            "signal_date": "2026-11-27",
            "market_signal_date": "2026-11-27",
            "market_observed_at": "2026-11-27T15:00:00+07:00",
            "market_snap_time": "15:00",
            "market_session_ohlcv_symbols": 2,
            "qc": {"checks": {"ohlcv_minimum": 2}},
        }
        datasets = {
            raw.ENDPOINTS["index_ohlcv"][1]: [
                {"symbol": "VNINDEX", "rows": [{"time": "2026-11-27"}]},
            ],
            raw.ENDPOINTS["ohlcv"][1]: [
                {"symbol": symbol, "rows": [{"time": "2026-11-27"}]}
                for symbol in ("FPT", "HPG")
            ],
            raw.ENDPOINTS["ohlcv_intraday"][1]: [
                {"symbol": symbol, "rows": [{"time": stamp}]}
                for symbol, stamp in (
                    ("FPT", "2026-11-30T09:25:00+07:00"),
                    ("HPG", "2026-11-30T09:30:00+07:00"),
                )
            ],
        }
        with patch.object(Path, "exists", autospec=True, return_value=True), patch.object(
            raw, "read_dataset", side_effect=lambda _release, relative: datasets[relative]
        ):
            session = raw.resolve_market_session(Path("release"), manifest)
        self.assertEqual(session["market_signal_date"], "2026-11-30")
        self.assertEqual(session["market_observed_at"], "2026-11-30T09:30:00+07:00")
        self.assertEqual(session["market_snap_time"], "09:30")
        self.assertEqual(session["market_session_ohlcv_symbols"], 2)

    def test_daily_and_weekly_cadence_contract(self):
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            daily_transport = FakeTransport()
            daily = raw.collect_release(
                config(), daily_transport, Path(temp) / "daily", cadence="daily",
                signal_date=date(2026, 11, 25),
                created_at=datetime(2026, 11, 25, 10, 30, tzinfo=timezone.utc),
            )
            daily_called = {call[0] for call in daily_transport.calls}
            self.assertTrue({"proprietary_flow", "insider_deal"} <= daily_called)
            self.assertFalse({"balance_sheet", "income_statement", "cash_flow"} & daily_called)
            self.assertNotIn("ohlcv_intraday", daily_called)
            self.assertNotIn("order_book", daily_called)
            self.assertEqual(daily["cadence"], "daily")

            weekly_transport = FakeTransport()
            weekly = raw.collect_release(
                config(), weekly_transport, Path(temp) / "weekly", cadence="weekly",
                signal_date=date(2026, 11, 25),
                created_at=datetime(2026, 11, 25, 11, 30, tzinfo=timezone.utc),
            )
            weekly_called = {call[0] for call in weekly_transport.calls}
            self.assertIn("order_book", weekly_called)
            self.assertIn("cash_flow", weekly_called)
            self.assertEqual(weekly["cadence"], "weekly")

    def test_weekly_weekend_collection_uses_latest_market_session(self):
        class WeekendTransport(FakeTransport):
            def fetch(self, endpoint: str, source: str, symbol: str | None, parameters: dict):
                rows = super().fetch(endpoint, source, symbol, parameters)
                if endpoint in {"ohlcv", "index_ohlcv"}:
                    for row in rows:
                        row["time"] = "2026-11-27"
                return rows

        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            manifest = raw.collect_release(
                config(), WeekendTransport(), Path(temp), cadence="weekly",
                signal_date=date(2026, 11, 29),
                created_at=datetime(2026, 11, 29, 0, 15, tzinfo=timezone.utc),
            )
            self.assertEqual(manifest["collection_query_end_date"], "2026-11-29")
            self.assertEqual(manifest["signal_date"], "2026-11-27")
            self.assertEqual(manifest["market_observed_at"], "2026-11-27T15:00:00+07:00")
            self.assertEqual(manifest["market_snap_time"], "15:00")

    def test_failed_quality_gate_does_not_publish_current_pointer(self):
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            root = Path(temp)
            with self.assertRaisesRegex(RuntimeError, "COVERAGE_BELOW_MINIMUM"):
                self.collect(root, transport=FakeTransport(fail_ohlcv={"FPT"}))
            self.assertFalse((root / "current.json").exists())
            self.assertFalse(any((root / "releases").glob("*")) if (root / "releases").exists() else False)

    def test_windows_crlf_checkout_preserves_manifest_verification(self):
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            root = Path(temp)
            manifest = self.collect(root)
            release_dir = root / "releases" / manifest["release_id"]
            dataset = release_dir / "market" / "equity-ohlcv.jsonl"
            dataset.write_bytes(dataset.read_bytes().replace(b"\n", b"\r\n"))
            self.assertEqual(raw.verify_release(release_dir)["release_id"], manifest["release_id"])

    def test_tamper_is_detected_by_dataset_hash(self):
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            root = Path(temp)
            manifest = self.collect(root)
            release_dir = root / "releases" / manifest["release_id"]
            dataset = release_dir / "market" / "equity-ohlcv.jsonl"
            dataset.write_bytes(dataset.read_bytes() + b"{}\n")
            with self.assertRaisesRegex(ValueError, "SIZE_MISMATCH"):
                raw.verify_release(release_dir)

    def test_manifest_rejects_calculated_field_declaration(self):
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            root = Path(temp)
            manifest = self.collect(root)
            release_dir = root / "releases" / manifest["release_id"]
            path = release_dir / "manifest.json"
            changed = copy.deepcopy(manifest)
            changed["contract"]["calculated_fields"] = ["score"]
            path.write_text(json.dumps(changed), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "CALCULATED_FIELDS_FORBIDDEN"):
                raw.verify_release(release_dir)

    def test_manifest_rejects_unsafe_universe_symbol(self):
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            root = Path(temp)
            manifest = self.collect(root)
            release_dir = root / "releases" / manifest["release_id"]
            path = release_dir / "manifest.json"
            changed = copy.deepcopy(manifest)
            changed["universe"] = ["../../SECRET"]
            path.write_text(json.dumps(changed), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "UNIVERSE_INVALID"):
                raw.verify_release(release_dir)
    def test_current_pointer_rejects_path_traversal_release_id(self):
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            root = Path(temp)
            root.mkdir(parents=True, exist_ok=True)
            (root / "current.json").write_text(json.dumps({"release_id": "../../outside"}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "CURRENT_RELEASE_ID_INVALID"):
                raw.load_current_manifest(root)


if __name__ == "__main__":
    unittest.main()
