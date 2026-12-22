from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from scripts import ssi_direct_collector as collector
from scripts import ssi_raw_store as raw_store
from scripts.vnstock6_quant import fundamental_factors_from_frames
from scripts.vnstock6_raw_adapter import (
    KVND_PRICE_ENDPOINTS, RawRelease, accumulated_market_frames, fundamental_frames,
    market_factors_from_raw,
)
from scripts.ssi_raw_store import ENDPOINTS
from tests.test_shared_raw_collector import FakeTransport, config

ROOT = Path(__file__).resolve().parents[1]
TEMP_ROOT = ROOT / ".tmp" / "vnstock6-raw-adapter-tests"
TEMP_ROOT.mkdir(parents=True, exist_ok=True)


class Gen6RawAdapterTests(unittest.TestCase):
    def test_exact_release_is_verified_and_market_factors_are_gen6_owned(self):
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            root = Path(temp)
            manifest = collector.collect_release(
                config(), FakeTransport(), root, cadence="weekly",
                signal_date=date(2026, 11, 25),
                created_at=datetime(2026, 11, 25, 12, 0, tzinfo=timezone.utc),
            )
            raw = RawRelease.load(manifest["release_id"], root)
            self.assertEqual(raw.manifest["cadence"], "weekly")
            self.assertTrue(raw.rows("ohlcv", "FPT"))
            for frame in fundamental_frames(raw, "FPT"):
                self.assertTrue({"period", "id", "value"} <= set(frame.columns))
            factors = market_factors_from_raw(
                raw, ["FPT"], date(2026, 11, 25), refresh_slow=True, fetch_depth=True,
            )["FPT"]
            self.assertEqual(factors["raw_release_id"], manifest["release_id"])
            self.assertEqual(factors["endpoint_sources"]["foreign_flow"], "SSI")
            self.assertEqual(factors["endpoint_sources"]["order_book"], "FHSC")
            self.assertIsNotNone(factors["s_ff_net"])

    @staticmethod
    def _market_raw(datasets: dict) -> RawRelease:
        release_id = "20261130T072957Z-56679bd0"
        return RawRelease(
            release_id, Path("."), {"created_at": "2026-11-30T07:29:57Z"},
            datasets, {name: release_id for name in datasets},
        )

    def test_direct_ssi_market_frame_is_converted_from_vnd_to_kvnd(self):
        raw = self._market_raw({
            "ohlcv": {"FPT": {"rows": [{
                "time": "2026-11-30", "open": 100_000, "high": 103_000,
                "low": 99_000, "close": 102_000, "volume": 1_000,
            }]}},
        })
        self.assertEqual(raw.frame("ohlcv", "FPT").iloc[0]["close"], 102.0)

    def test_direct_ssi_index_frame_stays_in_points(self):
        rows = [{
            "time": "2026-12-21", "open": 1645.21, "high": 1647.97,
            "low": 1609.86, "close": 1618.66, "volume": 733_373_048,
        }]
        raw = self._market_raw({"index_ohlcv": {"VNINDEX": {"rows": rows}}})
        self.assertEqual(raw.frame("index_ohlcv", "VNINDEX").iloc[0]["close"], 1618.66)
        self.assertNotIn("index_ohlcv", KVND_PRICE_ENDPOINTS)
        self.assertNotIn("index_ohlcv_intraday", KVND_PRICE_ENDPOINTS)

    def test_accumulated_index_frame_stays_in_points_and_equity_is_kvnd(self):
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as tmp:
            releases = Path(tmp) / "releases"
            for release_id, day, index_close, equity_close in (
                ("20261218T080000Z-aaaaaaaa", "2026-12-18", 1643.33, 25_000),
                ("20261221T080000Z-bbbbbbbb", "2026-12-21", 1618.66, 24_500),
            ):
                release = releases / release_id
                (release / "market").mkdir(parents=True)
                (release / "manifest.json").write_text("{}", encoding="utf-8")
                for endpoint, symbol, close in (
                    ("index_ohlcv", "VNINDEX", index_close), ("ohlcv", "FPT", equity_close),
                ):
                    envelope = {"symbol": symbol, "rows": [{
                        "time": day, "open": close, "high": close,
                        "low": close, "close": close, "volume": 1,
                    }]}
                    (release / ENDPOINTS[endpoint][1]).write_text(
                        json.dumps(envelope) + "\n", encoding="utf-8",
                    )
            raw = RawRelease("20261221T080000Z-bbbbbbbb", releases / "20261221T080000Z-bbbbbbbb", {}, {}, {})
            with patch("scripts.vnstock6_raw_adapter.verify_release", return_value={}):
                index = accumulated_market_frames(raw, "index_ohlcv")["VNINDEX"]
                equity = accumulated_market_frames(raw, "ohlcv")["FPT"]
        self.assertEqual(list(index["close"]), [1643.33, 1618.66])
        self.assertEqual(list(equity["close"]), [25.0, 24.5])

    def test_cached_foreign_flow_keeps_its_actual_as_of_date(self):
        raw = self._market_raw({
            "foreign_flow": {"FPT": {"rows": [{
                "time": "2026-11-29", "foreign_net_value": 10,
            }]}},
        })
        result = market_factors_from_raw(raw, ["FPT"], date(2026, 11, 30))["FPT"]
        self.assertEqual(result["endpoint_sources"]["foreign_flow"], "SSI_RAW_CACHE")
        self.assertEqual(result["raw"]["foreign_as_of"], "2026-11-29")

    def test_raw_run_carries_windowed_insider_and_trade_tape_inputs(self):
        # ADR-022: Gen 6 derives its own production insider/depth inputs from
        # the same raw envelopes SSI reads.
        raw = self._market_raw({
            "insider_deal": {"FPT": {"status": "empty", "rows": [],
                                     "provider_pagination": {"verified_empty": True}}},
            "trade_tape": {"FPT": {"status": "success", "rows": [{
                "trading_date": "2026-11-30", "complete": True, "reference_cumulative_volume": 5_000,
                "captured_volume": 5_000, "total_buy_trade": 20, "total_buy_trade_volume": 2_000,
                "total_sell_trade": 30, "total_sell_trade_volume": 3_000, "unclassified_trade_volume": 0,
                "pre_join_volume": 0, "missed_volume": 0, "no_cumulative_ticks": 0, "inconsistent": 0,
            }]}},
        })
        result = market_factors_from_raw(raw, ["FPT"], date(2026, 11, 30))["FPT"]
        self.assertEqual(result["insider_window"]["insider_90d_status"], "verified_empty")
        self.assertEqual(result["insider_window"]["score"], 0.0)
        self.assertEqual(result["insider_window"]["insider_source_release_id"], raw.release_id)
        self.assertIsNone(result["s_insider"])
        self.assertEqual(result["trade_tape"]["depth_tape_status"], "tape_ready")
        self.assertEqual(result["trade_tape"]["depth_tape_average_trade_size"], 100.0)

    def test_stale_active_session_cannot_supply_current_depth_denominator(self):
        raw = self._market_raw({
            "active_session": {"FPT": {"rows": [{
                "time": "2026-11-27T00:00:00+07:00",
                "active_buy_volume": 1_000, "active_sell_volume": 1_000,
                "buy_order_count": 10, "sell_order_count": 10,
            }]}},
            "order_book": {"FPT": {"rows": [{
                "time": "2026-11-30T14:25:00+07:00",
                "bid_price_1": 100, "bid_volume_1": 5_000,
                "ask_price_1": 101, "ask_volume_1": 4_000,
            }]}},
        })
        result = market_factors_from_raw(raw, ["FPT"], date(2026, 11, 30))["FPT"]
        self.assertEqual(result["depth_status"], "missing_trade_size")
        self.assertIsNone(result["raw"]["average_trade_size"])
        self.assertNotIn("trade_size", result["endpoint_sources"])
        self.assertNotIn("order_book", result["endpoint_sources"])
        self.assertEqual(result["endpoint_sources"]["observed_order_book"], "FHSC")

    def test_current_endpoint_update_cannot_relabel_previous_active_session(self):
        raw = self._market_raw({
            "active_session": {"FPT": {"rows": [{
                "time": "2026-11-29T00:00:00+07:00",
                "updated_at": "2026-11-30T14:25:00+07:00",
                "active_buy_volume": 1_000, "active_sell_volume": 1_000,
                "buy_order_count": 10, "sell_order_count": 10,
            }]}},
            "order_book": {"FPT": {"rows": [{
                "bid_price_1": 100, "bid_volume_1": 5_000,
                "ask_price_1": 101, "ask_volume_1": 4_000,
            }]}},
            "insider_deal": {"FPT": {"rows": [
                {"side": "TRADE_BUY", "execution": {"date": "2026-06-12"}},
                {"side": "TRADE_SELL", "execution": {"date": "2026-06-01"}},
            ]}},
        })
        result = market_factors_from_raw(raw, ["FPT"], date(2026, 11, 30))["FPT"]
        self.assertIsNone(result["raw"]["average_trade_size"])
        self.assertNotIn("trade_size", result["endpoint_sources"])
        self.assertNotIn("order_book", result["endpoint_sources"])
        self.assertEqual(result["depth_status"], "missing_trade_size")
        self.assertEqual(result["endpoint_sources"]["observed_order_book"], "FHSC")
        self.assertEqual(result["s_insider"], 0)
        self.assertEqual(result["raw"]["insider_as_of"], "2026-06-12")

    def test_private_calculated_depth_cache_is_never_used_by_raw_run(self):
        raw = self._market_raw({})
        base_cache = {
            "depth_signal_date": "2026-11-30", "depth_snap_time": "14:20",
            "raw": {
                "average_trade_size": 100,
                "order_book": [{
                    "bid_price_1": 100, "bid_volume_1": 5_000,
                    "ask_price_1": 101, "ask_volume_1": 4_000,
                }],
            },
        }
        incomplete = market_factors_from_raw(
            raw, ["FPT"], date(2026, 11, 30), slow_cache={"FPT": base_cache}
        )["FPT"]
        self.assertEqual(incomplete["depth_status"], "missing_order_book")
        self.assertNotIn("order_book", incomplete["endpoint_sources"])

        complete_cache = dict(base_cache)
        complete_cache["depth_captured_at"] = "2026-11-30T07:20:00+00:00"
        complete = market_factors_from_raw(
            raw, ["FPT"], date(2026, 11, 30), slow_cache={"FPT": complete_cache}
        )["FPT"]
        self.assertEqual(complete["depth_status"], "missing_order_book")
        self.assertIsNone(complete["depth_snap_time"])
        self.assertIsNone(complete["depth_captured_at"])
        self.assertNotIn("order_book", complete["endpoint_sources"])

    def test_stale_order_book_fallback_is_observed_but_not_scored(self):
        raw = self._market_raw({
            "session_stats": {"FPT": {"rows": [{
                "time": "2026-11-30", "total_buy_trade_volume": 1_000,
                "total_sell_trade_volume": 1_000, "total_buy_trade": 10,
                "total_sell_trade": 10,
            }]}},
            "order_book": {"FPT": {
                "resolved_from_release_id": "20261129T070000Z-11111111",
                "fetched_at": "2026-11-29T07:00:00Z",
                "rows": [{"bid_price_1": 100, "bid_volume_1": 5_000}],
            }},
        })
        result = market_factors_from_raw(raw, ["FPT"], date(2026, 11, 30))["FPT"]
        self.assertEqual(result["raw"]["trade_size_as_of"], "2026-11-30")
        self.assertEqual(result["depth_status"], "stale_order_book")
        self.assertEqual(result["raw"]["order_book"], [])
        self.assertEqual(result["raw"]["observed_order_book"][0]["bid_volume_1"], 5_000)

    def test_fundamental_frames_share_raw_normalization_but_keep_quant_audit(self):
        balance = pd.DataFrame({
            "period": ["2026Q3", "2026Q3"],
            "id": ["BS_TOTAL_ASSETS", "BS_EQUITY"], "value": [100, 100],
        })
        income = pd.DataFrame({
            "period": ["2025Q3", "2025Q4", "2026Q1", "2026Q2", "2026Q3"],
            "id": ["IS_NET_PROFIT_AFTER_TAX"] * 5, "value": [10, 11, 12, 13, 15],
        })
        cash = pd.DataFrame({"period": ["2026Q3"], "id": ["CF_OPERATING"], "value": [18]})
        ratios = pd.DataFrame({
            "period": ["2026Q3"], "id": ["RT_PRT_ROE"], "value": [0.15],
        })
        with patch("scripts.vnstock6_quant.fa.Dataset.from_frames", return_value=object()) as dataset, patch(
            "scripts.vnstock6_quant.fa.ratios", return_value=ratios,
        ) as ratio_engine:
            result = fundamental_factors_from_frames("FPT", [balance, income, cash], "Technology")
        dataset.assert_not_called()
        ratio_engine.assert_not_called()
        self.assertEqual(result["engine"], "gen6_fundamental+shared_input_normalization")
        self.assertAlmostEqual(result["ratios"]["RT_PRT_ROE"], 0.51)
        self.assertEqual(result["quant_ratios_audit"], {})
        self.assertNotIn("error", result)

    def test_fhsc_wide_statements_expand_to_periods_and_gen6_factors(self):
        quarters = [(2025, 3), (2025, 4), (2026, 1), (2026, 2), (2026, 3)]
        income = [{
            "year": year, "quarter": quarter,
            "doanhthuthuanvebanhangvacungcapdichvu": 100 + index * 10,
            "loinhuangopvebanhangvacungcapdichvu": 40 + index * 4,
            "loinhuansauthuecuacongtyme": 10 + index,
        } for index, (year, quarter) in enumerate(quarters)]
        balance = [{
            "year": year, "quarter": quarter, "tongcongtaisan": 1000, "vonchusohuu": 500,
            "taisannganhan": 400, "nonganhan": 200, "nophaitra": 500,
        } for year, quarter in quarters]
        cash = [{"year": 2026, "quarter": 3, "luuchuyentienthuantuhoatdongkinhdoanh": 30}]
        raw = self._market_raw({
            "balance_sheet": {"FPT": {"rows": balance}},
            "income_statement": {"FPT": {"rows": income}},
            "cash_flow": {"FPT": {"rows": cash}},
        })
        frames = fundamental_frames(raw, "FPT")
        for frame in frames:
            self.assertTrue({"period", "id", "value"} <= set(frame.columns))
        result = fundamental_factors_from_frames(
            "FPT", frames, "Technology", signal_date="2026-12-21",
        )
        self.assertIsNotNone(result["fundamental"])
        self.assertIsNotNone(result["growth"])
        self.assertIsNotNone(result["cash_flow"])
        self.assertEqual(result["fundamental_period"], "2026-Q3")
        self.assertEqual(result["latest_statement_periods"], {
            "balance-sheet": "2026-Q3", "income-statement": "2026-Q3", "cash-flow": "2026-Q3",
        })
        self.assertAlmostEqual(result["growth_revenue_yoy"], 140 / 100 - 1)

    def test_shared_fhsc_wide_expansion_matches_ssi_owned_normalizer(self):
        from scripts.shared_normalization import FHSC_WIDE_STATEMENT_FIELDS, expand_fhsc_wide_statement
        from scripts.ssi_raw_features import FHSC_STATEMENT_FIELDS, normalize_fhsc_statement

        self.assertEqual(FHSC_WIDE_STATEMENT_FIELDS, FHSC_STATEMENT_FIELDS)
        rows = [
            {"year": 2026, "quarter": 3, "tongcongtaisan": 10, "vonchusohuu": "4"},
            {"year": 2026, "quarter": 0, "tongcongtaisan": 99},
            {"year": "x", "quarter": 2, "tongcongtaisan": 99},
            {"item_id": "BS_EQUITY", "report_period": "2026-Q2", "item_value": 3},
        ]
        ssi = [{key: value for key, value in row.items() if key != "item_unit"}
               for row in normalize_fhsc_statement(rows, "balance")]
        self.assertEqual(expand_fhsc_wide_statement(rows, "balance"), ssi)


    def test_accumulated_market_history_prefers_latest_real_observation(self):
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            releases = Path(temp) / "releases"
            older = releases / "20261201T030000Z-11111111"
            current = releases / "20261202T030000Z-22222222"
            payloads = (
                (older, [
                    {"time": "2026-11-30", "open": 9_000, "high": 9_000, "low": 9_000, "close": 9_000, "volume": 1},
                    {"time": "2026-12-01", "open": 10_000, "high": 10_000, "low": 10_000, "close": 10_000, "volume": 1},
                ]),
                (current, [
                    {"time": "2026-12-01", "open": 20_000, "high": 20_000, "low": 20_000, "close": 20_000, "volume": 2},
                    {"time": "2026-12-02", "open": 30_000, "high": 30_000, "low": 30_000, "close": 30_000, "volume": 3},
                ]),
            )
            for release, rows in payloads:
                release.mkdir(parents=True)
                envelope = {
                    "source": "SSI", "endpoint": "ohlcv", "symbol": "FPT",
                    "status": "success", "row_count": len(rows), "rows": rows,
                }
                raw_store.write_jsonl(release / raw_store.ENDPOINTS["ohlcv"][1], [envelope])
                (release / "manifest.json").write_text("{}", encoding="utf-8")
            selected = RawRelease(current.name, current, {}, {}, {})
            with patch("scripts.vnstock6_raw_adapter.verify_release", return_value={}):
                frame = accumulated_market_frames(selected, "ohlcv")["FPT"]
        self.assertEqual(frame["time"].tolist(), ["2026-11-30", "2026-12-01", "2026-12-02"])
        self.assertEqual(frame["close"].tolist(), [9.0, 20.0, 30.0])

if __name__ == "__main__":
    unittest.main()
