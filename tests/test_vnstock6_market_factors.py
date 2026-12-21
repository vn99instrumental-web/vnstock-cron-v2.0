import unittest
from datetime import date
from unittest.mock import patch

from scripts.vnstock6_market_factors import (
    average_trade_size,
    fetch_symbol,
    foreign_score,
    insider_score,
    proprietary_score,
    probe_session_stats,
    retry_rate_limited_foreign,
    session_turnover_value,
)


class MarketFactorTest(unittest.TestCase):
    def test_postmarket_foreign_retry_recovers_only_rate_limited_current_rows(self):
        class RateLimited(Exception):
            code = "VNSTOCK_SOURCE_RATE_LIMITED"

        calls = []

        class Equity:
            def __init__(self, symbol): self.symbol = symbol
            def foreign_flow(self, **kwargs):
                calls.append(self.symbol)
                if self.symbol == "FPT" and calls.count("FPT") == 1:
                    raise RateLimited("temporarily limited")
                return [{
                    "time": "2026-12-15" if self.symbol == "FPT" else "2026-12-14",
                    "foreign_buy_value": 120, "foreign_sell_value": 20,
                    "foreign_net_value": 100,
                }]

        class Factory:
            def equity(self, symbol): return Equity(symbol)

        factors = {
            "FPT": {
                "s_ff_net": None,
                "raw": {}, "endpoint_sources": {}, "endpoint_rows": {"foreign_flow": 0},
                "errors": {"foreign_flow_fhsc": {"code": "VNSTOCK_SOURCE_RATE_LIMITED"}},
            },
            "HPG": {
                "s_ff_net": 2,
                "raw": {}, "endpoint_sources": {"foreign_flow": "SSI"},
                "endpoint_rows": {"foreign_flow": 1}, "errors": {},
            },
            "VNM": {
                "s_ff_net": None,
                "raw": {}, "endpoint_sources": {}, "endpoint_rows": {"foreign_flow": 0},
                "errors": {"foreign_flow_fhsc": {"code": "VNSTOCK_SOURCE_RATE_LIMITED"}},
            },
        }
        with patch("scripts.vnstock6_market_factors.Market", return_value=Factory()), patch(
            "scripts.vnstock6_market_factors.time.sleep"
        ):
            retry_rate_limited_foreign(factors, date(2026, 12, 15), attempts=2)

        self.assertEqual(calls, ["FPT", "FPT", "VNM"])
        self.assertEqual(factors["FPT"]["s_ff_net"], 4)
        self.assertEqual(factors["FPT"]["raw"]["foreign_as_of"], "2026-12-15")
        self.assertEqual(factors["FPT"]["endpoint_sources"]["foreign_flow"], "FHSC")
        self.assertNotIn("foreign_flow_fhsc", factors["FPT"]["errors"])
        self.assertIsNone(factors["VNM"]["s_ff_net"])
        self.assertEqual(factors["VNM"]["errors"]["foreign_flow_fhsc"]["required_date"], "2026-12-15")
        self.assertEqual(factors["HPG"]["endpoint_sources"]["foreign_flow"], "SSI")

    def test_session_stats_probe_opens_circuit_after_three_empty_symbols(self):
        calls = []

        class Equity:
            def __init__(self, symbol): self.symbol = symbol
            def session_stats(self, **kwargs):
                calls.append(self.symbol)
                return []

        class Factory:
            def equity(self, symbol): return Equity(symbol)

        with patch("scripts.vnstock6_market_factors.Market", return_value=Factory()):
            enabled, status = probe_session_stats(
                ["ACB", "FPT", "HPG", "SSI", "VCB"], date(2026, 11, 18)
            )
        self.assertFalse(enabled)
        self.assertEqual(calls, ["FPT", "HPG", "SSI"])
        self.assertEqual(status["status"], "circuit_open_empty")

    def test_session_stats_probe_keeps_endpoint_when_any_probe_is_available(self):
        class Equity:
            def __init__(self, symbol): self.symbol = symbol
            def session_stats(self, **kwargs):
                return [{"time": "2026-11-18", "total_value": 100}] if self.symbol == "HPG" else []

        class Factory:
            def equity(self, symbol): return Equity(symbol)

        with patch("scripts.vnstock6_market_factors.Market", return_value=Factory()):
            enabled, status = probe_session_stats(["FPT", "HPG", "SSI"], date(2026, 11, 18))
        self.assertTrue(enabled)
        self.assertEqual(status["available_symbol"], "HPG")
    def test_foreign_flow_uses_v4_bands(self):
        rows = [
            {"foreign_buy_value": 100.0, "foreign_sell_value": 20.0, "foreign_net_value": 80.0}
            for _ in range(20)
        ]
        score, raw = foreign_score(rows)
        self.assertEqual(score, 4)
        self.assertGreater(raw["foreign_intensity"], 0.3)
        self.assertEqual(raw["foreign_net_1d"], 80.0)

    def test_proprietary_flow_uses_existing_v4_bands(self):
        rows = [{"net_value": 1_500_000_000.0} for _ in range(10)]
        score, raw = proprietary_score(rows)
        self.assertEqual(score, 2)
        self.assertEqual(raw["proprietary_net_5d"], 7_500_000_000.0)

    def test_proprietary_flow_reads_v6_net_value_column(self):
        rows = [
            {"time": f"2026-12-{day:02d}", "proprietary_net_value": 1_500_000_000.0}
            for day in range(1, 11)
        ]
        score, raw = proprietary_score(rows)
        self.assertEqual(score, 2)
        self.assertEqual(raw["proprietary_net_5d"], 7_500_000_000.0)
        self.assertEqual(raw["proprietary_usable_rows"], 10)
        self.assertEqual(raw["proprietary_as_of"], "2026-12-10")

    def test_proprietary_flow_v6_buy_sell_fallback(self):
        rows = [{"proprietary_buy_value": 2_000_000_000, "proprietary_sell_value": 500_000_000} for _ in range(5)]
        score, raw = proprietary_score(rows)
        self.assertEqual(score, 2)
        self.assertEqual(raw["proprietary_net_5d"], 7_500_000_000)

    def test_insider_flow_uses_existing_v4_counts(self):
        score, raw = insider_score([
            {"transaction_type": "Mua"},
            {"transaction_type": "buy"},
            {"transaction_type": "sell"},
        ])
        self.assertEqual(score, 1)
        self.assertEqual(raw["insider_buy_count"], 2)
        self.assertEqual(raw["insider_sell_count"], 1)
        self.assertEqual(raw["insider_row_count"], 3)
        self.assertEqual(raw["insider_unclassified_count"], 0)

    def test_unclassified_insider_rows_are_not_assumed_neutral(self):
        self.assertIsNone(insider_score([{"transaction_type": "unknown"}])[0])

    def test_insider_flow_supports_current_fhsc_side_schema(self):
        score, raw = insider_score([
            {"side": "TRADE_BUY", "execution": {"date": "2026-06-12"}},
            {"side": "TRADE_BUY", "execution": {"date": "2026-06-05"}},
            {"side": "TRADE_SELL", "execution": {"date": "2026-06-01"}},
            {"side": "TRANSFER_OUT", "execution": {"date": "2026-05-20"}},
        ])
        self.assertEqual(score, 1)
        self.assertEqual(raw["insider_buy_count"], 2)
        self.assertEqual(raw["insider_sell_count"], 1)
        self.assertEqual(raw["insider_unclassified_count"], 1)
        self.assertEqual(raw["insider_as_of"], "2026-06-12")


    def test_average_trade_size_uses_ssi_session_totals(self):
        rows = [{
            "total_buy_trade_volume": 800,
            "total_sell_trade_volume": 200,
            "total_buy_trade": 8,
            "total_sell_trade": 2,
        }]
        self.assertEqual(average_trade_size(rows), 100)
        self.assertEqual(session_turnover_value([{"total_value": 12_345_000_000}]), 12_345_000_000)

    def test_daily_mode_skips_depth_calls_and_preserves_session_cache(self):
        class Equity:
            def foreign_flow(self, **kwargs):
                return [{"time": "2026-11-16", "foreign_buy_value": 100, "foreign_sell_value": 20}] * 20
            def session_stats(self, **kwargs):
                return [{"time": "2026-11-16", "total_value": 12_345_000_000}]
            def active_session(self, **kwargs):
                raise AssertionError("daily must not fetch active session")
            def order_book(self, **kwargs):
                raise AssertionError("daily must not fetch order book")

        class Factory:
            def equity(self, symbol): return Equity()

        cache = {
            "s_depth_wall": 2, "depth_signal_date": "2026-11-16",
            "depth_snap_time": "14:19", "depth_captured_at": "2026-11-16T07:19:00Z",
            "raw": {
                "average_trade_size": 1000, "trade_size_as_of": "2026-11-16",
                "order_book": [{
                    "bid_price_1": 100, "bid_volume_1": 5000,
                    "ask_price_1": 101, "ask_volume_1": 1000,
                }],
            },
        }
        with patch("scripts.vnstock6_market_factors.Market", return_value=Factory()):
            result = fetch_symbol("FPT", date(2026, 11, 16), cache, fetch_depth=False)
        self.assertEqual(result["s_depth_wall"], 2)
        self.assertEqual(result["depth_snap_time"], "14:19")
        self.assertEqual(result["endpoint_rows"]["order_book"], 1)
        self.assertEqual(result["raw"]["average_trade_size"], 1000)
        self.assertEqual(result["raw"]["trade_size_as_of"], "2026-11-16")
        self.assertEqual(result["raw"]["order_book"][0]["bid_volume_1"], 5000)

    def test_foreign_falls_back_and_depth_uses_fhsc_book(self):
        class Equity:
            def __init__(self, source):
                self.source = source

            def foreign_flow(self, **kwargs):
                if self.source == "ssi":
                    raise RuntimeError("ssi unavailable")
                return [
                    {"time": "2026-11-16", "foreign_buy_value": 100, "foreign_sell_value": 20, "foreign_net_value": 80}
                ] * 20

            def session_stats(self, **kwargs):
                return [{
                    "time": "2026-11-16", "total_value": 12_345_000_000,
                    "total_buy_trade_volume": 800, "total_sell_trade_volume": 200,
                    "total_buy_trade": 8, "total_sell_trade": 2,
                }]

            def active_session(self, **kwargs):
                return []

            def order_book(self, **kwargs):
                return [{
                    "bid_price_1": 100, "bid_volume_1": 5000,
                    "ask_price_1": 101, "ask_volume_1": 1000,
                }]

        class Factory:
            def __init__(self, source):
                self.source = source

            def equity(self, symbol):
                return Equity(self.source)

        with patch("scripts.vnstock6_market_factors.Market", side_effect=lambda source: Factory(source)):
            result = fetch_symbol("FPT", date(2026, 11, 16))
        self.assertEqual(result["endpoint_sources"]["foreign_flow"], "FHSC")
        self.assertEqual(result["endpoint_sources"]["trade_size"], "SSI")
        self.assertEqual(result["endpoint_sources"]["order_book"], "FHSC")
        self.assertEqual(result["s_ff_net"], 4)
        self.assertEqual(result["raw"]["average_trade_size"], 100)
        self.assertEqual(result["raw"]["trade_size_as_of"], "2026-11-16")


    def test_intraday_preserves_slow_cache_without_calling_slow_endpoints(self):
        class Equity:
            def foreign_flow(self, **kwargs): return [{"time": "2026-11-16", "foreign_buy_value": 100, "foreign_sell_value": 20, "foreign_net_value": 80}] * 20
            def session_stats(self, **kwargs): return [{"time": "2026-11-16", "total_value": 12_345_000_000, "total_buy_trade_volume": 800, "total_sell_trade_volume": 200, "total_buy_trade": 8, "total_sell_trade": 2}]
            def order_book(self, **kwargs): return []
            def proprietary_flow(self, **kwargs): raise AssertionError("slow endpoint called during intraday")
            def insider_deal(self, **kwargs): raise AssertionError("slow endpoint called during intraday")

        class Factory:
            def equity(self, symbol): return Equity()

        cache = {
            "s_prop_5d": -3, "s_insider": 2,
            "raw": {"proprietary_net_5d": -6_000_000_000, "insider_buy_count": 3, "insider_sell_count": 0},
        }
        with patch("scripts.vnstock6_market_factors.Market", return_value=Factory()):
            result = fetch_symbol("FPT", date(2026, 11, 16), cache, refresh_slow=False)
        self.assertEqual(result["s_prop_5d"], -3)
        self.assertEqual(result["s_insider"], 2)
        self.assertEqual(result["endpoint_sources"]["proprietary_flow"], "FHSC_CACHE")
        self.assertEqual(result["proprietary_flow_status"], "available")
        self.assertEqual(result["insider_deal_status"], "available")

    def test_daily_refresh_replaces_slow_cache(self):
        requested = []
        class Equity:
            def foreign_flow(self, **kwargs): return []
            def session_stats(self, **kwargs): return []
            def active_session(self, **kwargs): return []
            def order_book(self, **kwargs): return []
            def proprietary_flow(self, **kwargs):
                requested.append(kwargs)
                return [{"net_value": 1_500_000_000.0}] * 10
            def insider_deal(self, **kwargs): return [{"transaction_type": "Mua"}] * 3

        class Factory:
            def equity(self, symbol): return Equity()

        with patch("scripts.vnstock6_market_factors.Market", return_value=Factory()):
            result = fetch_symbol("FPT", date(2026, 11, 16), {}, refresh_slow=True)
        self.assertEqual(result["s_prop_5d"], 2)
        self.assertEqual(result["s_insider"], 2)
        self.assertEqual(result["endpoint_sources"]["proprietary_flow"], "FHSC")
        self.assertEqual(result["proprietary_flow_status"], "available")
        self.assertEqual(result["insider_deal_status"], "available")
        self.assertEqual(requested[0]["start"], "2026-10-02")
        self.assertEqual(requested[0]["end"], "2026-11-16")

    def test_daily_refresh_retries_transient_insider_error(self):
        attempts = []
        class Equity:
            def foreign_flow(self, **kwargs): return []
            def proprietary_flow(self, **kwargs): return [{"net_value": 1_500_000_000.0}] * 10
            def insider_deal(self, **kwargs):
                attempts.append(1)
                if len(attempts) == 1:
                    raise RuntimeError("temporary FHSC failure")
                return [{"transaction_type": "Mua"}] * 3

        class Factory:
            def equity(self, symbol): return Equity()

        with patch("scripts.vnstock6_market_factors.Market", return_value=Factory()), \
             patch("scripts.vnstock6_market_factors.time.sleep"):
            result = fetch_symbol(
                "FPT", date(2026, 11, 16), {}, refresh_slow=True, fetch_depth=False, slow_retries=3,
            )
        self.assertEqual(len(attempts), 2)
        self.assertEqual(result["s_insider"], 2)
        self.assertEqual(result["insider_deal_status"], "available")
        self.assertNotIn("insider_deal_fhsc", result["errors"])

    def test_empty_slow_responses_are_distinct_from_zero_and_preserve_cache(self):
        class Equity:
            def foreign_flow(self, **kwargs): return []
            def proprietary_flow(self, **kwargs): return []
            def insider_deal(self, **kwargs): return []

        class Factory:
            def equity(self, symbol): return Equity()

        cache = {"s_prop_5d": 2, "s_insider": -1}
        with patch("scripts.vnstock6_market_factors.Market", return_value=Factory()):
            result = fetch_symbol(
                "FPT", date(2026, 11, 16), cache,
                refresh_slow=True, fetch_depth=False, slow_retries=1,
            )
        self.assertEqual(result["s_prop_5d"], 2)
        self.assertEqual(result["s_insider"], -1)
        self.assertEqual(result["proprietary_flow_status"], "empty_response_unverified")
        self.assertEqual(result["insider_deal_status"], "empty_response_unverified")

    def test_stale_foreign_flow_is_not_used_for_current_session(self):
        class Equity:
            def foreign_flow(self, **kwargs):
                return [{
                    "time": "2026-11-15", "foreign_buy_value": 100,
                    "foreign_sell_value": 20, "foreign_net_value": 80,
                }] * 20

            def session_stats(self, **kwargs):
                return [{"time": "2026-11-16", "total_value": 12_345_000_000}]

        class Factory:
            def equity(self, symbol): return Equity()

        with patch("scripts.vnstock6_market_factors.Market", return_value=Factory()):
            result = fetch_symbol(
                "FPT", date(2026, 11, 16), {}, fetch_depth=False
            )
        self.assertIsNone(result["s_ff_net"])
        self.assertNotIn("foreign_net_1d", result["raw"])
        self.assertEqual(
            result["errors"]["foreign_flow_fhsc"]["required_date"], "2026-11-16"
        )
        self.assertEqual(
            result["endpoint_sources"]["session_turnover"], "SSI_SESSION_STATS"
        )
        self.assertEqual(
            result["raw"]["session_turnover_as_of"], "2026-11-16"
        )

    def test_ssi_session_stats_aligns_current_foreign_value(self):
        class Equity:
            def foreign_flow(self, **kwargs):
                return [{
                    "time": "2026-11-15", "foreign_buy_value": 100,
                    "foreign_sell_value": 20, "foreign_net_value": 80,
                }] * 20

            def session_stats(self, **kwargs):
                return [{
                    "time": "2026-11-16", "total_value": 12_345_000_000,
                    "fr_buy_value_total": 300, "fr_sell_value_total": 100,
                    "fr_net_value_total": 200,
                }]

        class Factory:
            def equity(self, symbol): return Equity()

        with patch("scripts.vnstock6_market_factors.Market", return_value=Factory()):
            result = fetch_symbol(
                "FPT", date(2026, 11, 16), {}, fetch_depth=False
            )
        self.assertEqual(result["raw"]["foreign_net_1d"], 200)
        self.assertEqual(result["raw"]["foreign_as_of"], "2026-11-16")
        self.assertEqual(
            result["endpoint_sources"]["foreign_flow"], "SSI_SESSION_STATS"
        )

    def test_incomplete_live_depth_keeps_atomic_same_session_cache(self):
        class Equity:
            def foreign_flow(self, **kwargs): return []
            def session_stats(self, **kwargs): raise RuntimeError("stats unavailable")
            def active_session(self, **kwargs): return []
            def order_book(self, **kwargs): return [{"bid_price_1": 101, "bid_volume_1": 9_000}]

        class Factory:
            def equity(self, symbol): return Equity()

        cache = {
            "s_depth_wall": 2, "depth_signal_date": "2026-11-20",
            "depth_snap_time": "09:35", "depth_captured_at": "2026-11-20T02:35:00Z",
            "raw": {
                "average_trade_size": 100, "trade_size_as_of": "2026-11-20",
                "order_book": [{"bid_price_1": 100, "bid_volume_1": 5_000, "ask_price_1": 100.5, "ask_volume_1": 4_000}],
            },
        }
        with patch("scripts.vnstock6_market_factors.Market", return_value=Factory()):
            result = fetch_symbol("FPT", date(2026, 11, 20), cache)
        self.assertEqual(result["depth_status"], "same_session_cache")
        self.assertEqual(result["depth_snap_time"], "09:35")
        self.assertEqual(result["raw"]["average_trade_size"], 100)
        self.assertEqual(result["raw"]["trade_size_as_of"], "2026-11-20")
        self.assertEqual(result["raw"]["order_book"][0]["bid_price_1"], 100)
        self.assertEqual(result["raw"]["observed_order_book"][0]["bid_price_1"], 101)
        self.assertEqual(result["endpoint_sources"]["observed_order_book"], "FHSC")

    def test_same_session_cache_without_capture_time_is_excluded(self):
        class Equity:
            def foreign_flow(self, **kwargs): return []
            def session_stats(self, **kwargs): raise RuntimeError("stats unavailable")
            def active_session(self, **kwargs): return []
            def order_book(self, **kwargs): return [{"bid_price_1": 101, "bid_volume_1": 9_000}]

        class Factory:
            def equity(self, symbol): return Equity()

        cache = {
            "s_depth_wall": 2, "depth_signal_date": "2026-11-20",
            "depth_snap_time": "09:35", "depth_captured_at": None,
            "raw": {
                "average_trade_size": 100,
                "order_book": [{"bid_price_1": 100, "bid_volume_1": 5_000, "ask_price_1": 100.5, "ask_volume_1": 4_000}],
            },
        }
        with patch("scripts.vnstock6_market_factors.Market", return_value=Factory()):
            result = fetch_symbol("FPT", date(2026, 11, 20), cache)
        self.assertEqual(result["depth_status"], "missing_trade_size")
        self.assertIsNone(result["s_depth_wall"])
        self.assertIsNone(result["depth_signal_date"])

    def test_incomplete_live_depth_without_atomic_cache_is_excluded(self):
        class Equity:
            def foreign_flow(self, **kwargs): return []
            def session_stats(self, **kwargs): raise RuntimeError("stats unavailable")
            def active_session(self, **kwargs): return []
            def order_book(self, **kwargs): return [{"bid_price_1": 101, "bid_volume_1": 9_000}]

        class Factory:
            def equity(self, symbol): return Equity()

        with patch("scripts.vnstock6_market_factors.Market", return_value=Factory()):
            result = fetch_symbol("FPT", date(2026, 11, 20), {})
        self.assertEqual(result["depth_status"], "missing_trade_size")
        self.assertIsNone(result["s_depth_wall"])
        self.assertIsNone(result["depth_signal_date"])
        self.assertEqual(result["raw"]["observed_order_book"][0]["bid_price_1"], 101)
        self.assertEqual(result["endpoint_sources"]["observed_order_book"], "FHSC")

    def test_stale_fhsc_trade_size_does_not_score_live_book(self):
        class Equity:
            def foreign_flow(self, **kwargs): return []
            def session_stats(self, **kwargs): raise RuntimeError("stats unavailable")
            def active_session(self, **kwargs):
                return [{"date": "2026-11-19", "buy": {"volume": 800, "order_count": 8},
                         "sell": {"volume": 200, "order_count": 2}}]
            def order_book(self, **kwargs):
                return [{"bid_price_1": 100, "bid_volume_1": 5000,
                         "ask_price_1": 101, "ask_volume_1": 1000}]

        class Factory:
            def equity(self, symbol): return Equity()

        stale_cache = {
            "s_depth_wall": 2, "depth_signal_date": "2026-11-20",
            "depth_snap_time": "09:35", "depth_captured_at": "2026-11-20T02:35:00Z",
            "raw": {"average_trade_size": 100, "trade_size_as_of": "2026-11-19",
                    "order_book": [{"bid_price_1": 100, "bid_volume_1": 5000}]},
        }
        with patch("scripts.vnstock6_market_factors.Market", return_value=Factory()):
            result = fetch_symbol("FPT", date(2026, 11, 20), stale_cache)
        self.assertIsNone(result["s_depth_wall"])
        self.assertEqual(result["depth_status"], "missing_trade_size")
        self.assertEqual(result["errors"]["active_session_fhsc"]["as_of"], "2026-11-19")
        self.assertEqual(result["raw"]["observed_order_book"][0]["bid_volume_1"], 5000)

    def test_nested_fhsc_values_and_sorted_sessions_are_supported(self):
        foreign = [{
            "time": "2026-12-02",
            "net": {"total": {"value": 30}},
            "buy": {"total": {"value": 100}},
            "sell": {"total": {"value": 70}},
        }]
        _, foreign_raw = foreign_score(foreign)
        self.assertEqual(foreign_raw["foreign_net_1d"], 30)
        self.assertEqual(foreign_raw["foreign_net_5d"], 30)
        rows = [
            {"time": f"2026-12-{day:02d}", "net": {"total": {"value": day * 1_000_000_000}}}
            for day in (6, 1, 5, 2, 4, 3)
        ]
        _, proprietary_raw = proprietary_score(rows)
        self.assertEqual(proprietary_raw["proprietary_net_5d"], 20_000_000_000)
        self.assertEqual(proprietary_raw["proprietary_as_of"], "2026-12-06")
        self.assertEqual(average_trade_size([{
            "buy": {"volume": 800, "order_count": 8},
            "sell": {"volume": 200, "order_count": 2},
        }]), 100)

if __name__ == "__main__":
    unittest.main()
