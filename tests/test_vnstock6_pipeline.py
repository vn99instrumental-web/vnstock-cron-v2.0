import unittest
import json
import shutil
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import vnstock6_native_pipeline as pipeline


class PipelineCadenceTest(unittest.TestCase):
    def test_unfinalized_daily_close_preserves_last_valid_status(self):
        root = Path(__file__).parent / ".tmp-daily-defer-status"
        shutil.rmtree(root, ignore_errors=True)
        self.addCleanup(lambda: shutil.rmtree(root, ignore_errors=True))
        status_path = root / "output" / "vnstock6" / "native-status.json"
        status_path.parent.mkdir(parents=True, exist_ok=True)
        status_path.write_text(
            json.dumps({"generated_at": "2026-11-26T09:00:00+00:00", "rows": 100}),
            encoding="utf-8",
        )

        with patch.object(pipeline, "ROOT", root):
            pipeline.defer_unfinalized_daily_close(
                date(2026, 11, 27),
                date(2026, 11, 26),
                "release-123",
            )

        saved = json.loads(status_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["rows"], 100)
        self.assertEqual(
            saved["daily_close"]["status"],
            "deferred_source_not_finalized",
        )
        self.assertEqual(saved["daily_close"]["expected_date"], "2026-11-27")
        self.assertEqual(saved["daily_close"]["market_date"], "2026-11-26")
        self.assertEqual(saved["daily_close"]["raw_release_id"], "release-123")

    def test_unfinalized_daily_close_requires_previous_valid_status(self):
        root = Path(__file__).parent / ".tmp-daily-defer-empty"
        shutil.rmtree(root, ignore_errors=True)
        self.addCleanup(lambda: shutil.rmtree(root, ignore_errors=True))

        with patch.object(pipeline, "ROOT", root):
            with self.assertRaisesRegex(
                RuntimeError,
                "VNSTOCK6_DAILY_SOURCE_NOT_FINALIZED_AND_NO_VALID_SNAPSHOT",
            ):
                pipeline.defer_unfinalized_daily_close(
                    date(2026, 11, 27),
                    date(2026, 11, 26),
                )

    def test_intraday_turnover_sums_each_bar_close_times_volume(self):
        frame = pd.DataFrame({
            "time": ["2026-11-18 09:00", "2026-11-18 09:05", "2026-11-17 14:55"],
            "close": [100, 101, 99], "volume": [1_000, 2_000, 9_000],
        })
        self.assertEqual(
            pipeline.intraday_turnover_value(frame, date(2026, 11, 18)),
            302_000_000,
        )

    def test_scoring_uses_bar_weighted_intraday_turnover_estimate(self):
        rows, index_rows = [], []
        for offset in range(260):
            current = (date(2026, 1, 1) + timedelta(days=offset)).isoformat()
            rows.append({
                "date": current, "open": 100, "high": 101, "low": 99,
                "close": 100 + offset * .01, "volume": 1_000 + offset,
                "market_source": "SSI",
            })
            index_rows.append({
                "date": current, "open": 1_700, "high": 1_710, "low": 1_690,
                "close": 1_700 + offset * .1, "volume": 1_000_000,
            })
        signal_date = rows[-1]["date"]
        market = {"raw": {
            "intraday_turnover_value_estimate": 302_000_000,
            "intraday_turnover_as_of": signal_date,
            "intraday_turnover_checked_at": "2026-09-17T02:30:00+00:00",
        }}
        fundamentals = {
            "fundamental": None, "growth": 0.6, "cash_flow": None, "ratios": {},
            "growth_revenue_yoy": 0.1, "growth_profit_yoy": 0.2,
            "latest_income_period": "2026-Q3",
            "latest_statement_periods": {"cash-flow": "2026-Q3"},
        }
        quant = {
            "ema20": 101, "ema50": 100, "ema200": 99,
            "rsi14": 50, "adx": 20, "supertrend": 100,
        }
        with patch.object(pipeline, "technical_indicators", return_value=quant):
            result = pipeline.score_v4_profiles(
                "FPT", rows, ["v6.4.18"], "09:30", fundamentals, index_rows, market
            )[0]
        self.assertEqual(result["adtv_bil"], .302)
        self.assertEqual(result["liquidity_source"], "SSI_OHLCV_ESTIMATE")
        self.assertEqual(result["turnover_quality"], "estimated")
        self.assertEqual(result["growth_revenue_yoy"], 0.1)
        self.assertEqual(result["growth_profit_yoy"], 0.2)
        self.assertEqual(result["growth_effective_yoy"], 0.15)
        self.assertEqual(result["growth_period"], "2026-Q3")
        self.assertEqual(result["cash_flow_period"], "2026-Q3")

    def test_raw_market_scores_production_definitions_and_keeps_legacy_view(self):
        # ADR-022: insider (90-day window) and depth_wall (trade tape) are
        # production; the previous Gen 6 definitions stay as a legacy view.
        from vnstock6_signal_definitions import SIGNAL_DEFINITIONS, insider_window, tape_session

        rows, index_rows = [], []
        for offset in range(260):
            current = (date(2026, 1, 1) + timedelta(days=offset)).isoformat()
            rows.append({
                "date": current, "open": 100, "high": 101, "low": 99,
                "close": 100 + offset * .01, "volume": 1_000 + offset, "market_source": "SSI",
            })
            index_rows.append({
                "date": current, "open": 1_700, "high": 1_710, "low": 1_690,
                "close": 1_700 + offset * .1, "volume": 1_000_000,
            })
        signal_date = rows[-1]["date"]
        deals = [{"side": "TRADE_BUY", "execution": {"date": "2026-01-05", "shares": 10}}] * 3
        market = {
            "raw": {"insider_buy_count": 3, "insider_sell_count": 0},
            "s_insider": 2.0, "insider_deal_status": "available",
            "insider_window": insider_window({"status": "success", "rows": deals}, signal_date),
            "trade_tape": tape_session({"status": "success", "rows": []}, signal_date),
        }
        fundamentals = {"fundamental": 0.5, "growth": 0.2, "cash_flow": None, "ratios": {}}
        quant = {"ema20": 101, "ema50": 100, "ema200": 99, "rsi14": 50, "adx": 20, "supertrend": 100}
        with patch.object(pipeline, "technical_indicators", return_value=quant):
            result = pipeline.score_v4_profiles(
                "FPT", rows, ["v6.4.18"], "15:00", fundamentals, index_rows, market
            )[0]
        self.assertEqual(result["signal_definitions"], SIGNAL_DEFINITIONS)
        self.assertEqual(result["s_insider"], 0.0)  # deals are older than 90 days
        self.assertEqual(result["insider_90d_status"], "no_deals_in_window")
        self.assertEqual(result["depth_tape_status"], "tape_missing")
        self.assertEqual(result["legacy_signals"], {"insider": 2.0, "depth_wall": None})
        self.assertEqual(result["legacy_contract"]["adr"], "ADR-022")
        self.assertIn(result["decision_legacy"], {"STRONG BUY", "BUY", "NEUTRAL", "SELL", "STRONG SELL"})
        self.assertGreaterEqual(result["score_trade_legacy"], result["score_trade"])

    def test_market_without_raw_inputs_declares_legacy_definitions(self):
        from vnstock6_signal_definitions import LEGACY_SIGNAL_DEFINITIONS

        rows, index_rows = [], []
        for offset in range(260):
            current = (date(2026, 1, 1) + timedelta(days=offset)).isoformat()
            rows.append({"date": current, "open": 100, "high": 101, "low": 99,
                         "close": 100 + offset * .01, "volume": 1_000, "market_source": "SSI"})
            index_rows.append({"date": current, "open": 1_700, "high": 1_710, "low": 1_690,
                               "close": 1_700 + offset * .1, "volume": 1_000_000})
        quant = {"ema20": 101, "ema50": 100, "ema200": 99, "rsi14": 50, "adx": 20, "supertrend": 100}
        with patch.object(pipeline, "technical_indicators", return_value=quant):
            result = pipeline.score_v4_profiles(
                "FPT", rows, ["v6.4.18"], "15:00", {"fundamental": 0.5, "ratios": {}}, index_rows,
                {"raw": {}, "s_insider": 1.0},
            )[0]
        self.assertEqual(result["signal_definitions"], LEGACY_SIGNAL_DEFINITIONS)
        self.assertEqual(result["s_insider"], 1.0)
        self.assertNotIn("legacy_contract", result)
    def test_intraday_ohlcv_retries_two_transient_empty_responses(self):
        empty = pd.DataFrame(columns=["time", "open", "high", "low", "close", "volume"])
        available = pd.DataFrame({
            "time": ["2026-11-18 09:00"], "open": [100], "high": [101],
            "low": [99], "close": [100], "volume": [1_000],
        })

        class Equity:
            def __init__(self): self.calls = 0
            def ohlcv(self, **kwargs):
                self.calls += 1
                return available if self.calls == 3 else empty

        equity = Equity()
        with patch.object(pipeline.time, "sleep"):
            rows, turnover = pipeline.fetch_intraday_ohlcv(
                equity, "FPT", "ssi", date(2026, 11, 18),
                datetime(2026, 11, 18, 9, 30),
            )
        self.assertEqual(equity.calls, 3)
        self.assertEqual(rows[0]["date"], "2026-11-18")
        self.assertEqual(turnover, 100_000_000)
    def test_live_depth_metadata_is_current_before_scoring(self):
        factors = {
            "FPT": {
                "endpoint_sources": {"order_book": "FHSC"},
                "raw": {"order_book": [{"bid_volume_1": 1200}], "average_trade_size": 100,
                        "trade_size_as_of": "2026-11-18"},
                "depth_status": "live_ready", "depth_signal_date": "2026-11-17",
            },
            "HPG": {
                "endpoint_sources": {"order_book": "FHSC_SESSION_CACHE"},
                "raw": {"order_book": [{"bid_volume_1": 900}]},
                "depth_signal_date": "2026-11-17",
            },
            "VPB": {
                "endpoint_sources": {"order_book": "FHSC"},
                "raw": {"order_book": [{"bid_volume_1": 900}], "average_trade_size": 100,
                        "trade_size_as_of": "2026-11-17"},
                "depth_status": "live_ready", "depth_signal_date": "2026-11-17",
            },
        }
        pipeline.stamp_live_depth_metadata(
            factors, date(2026, 11, 18), "09:35", "2026-11-18T02:35:00+00:00"
        )
        self.assertEqual(factors["FPT"]["depth_signal_date"], "2026-11-18")
        self.assertEqual(factors["FPT"]["depth_snap_time"], "09:35")
        self.assertEqual(factors["FPT"]["depth_captured_at"], "2026-11-18T02:35:00+00:00")
        self.assertEqual(factors["FPT"]["depth_status"], "live_scored")
        self.assertEqual(factors["HPG"]["depth_signal_date"], "2026-11-17")
        self.assertEqual(factors["VPB"]["depth_signal_date"], "2026-11-17")

    def test_market_cache_writer_normalizes_nested_order_book(self):
        cache_path = Path(__file__).parent / ".tmp-market-factors.json"
        self.addCleanup(lambda: cache_path.unlink(missing_ok=True))
        with patch.object(pipeline, "MARKET_FACTOR_CACHE", cache_path):
            pipeline.save_market_factor_cache({
                "FPT": {"raw": {"order_book": [{
                    "time": pd.Timestamp("2026-11-17 09:30:00"),
                    "bid_volume_1": 1200,
                    "ask_volume_1": float("nan"),
                }]}}
            })
        saved = json.loads(cache_path.read_text(encoding="utf-8"))
        record = saved["symbols"]["FPT"]["raw"]["order_book"][0]
        self.assertEqual(record["time"], "2026-11-17T09:30:00")
        self.assertEqual(record["bid_volume_1"], 1200)
        self.assertIsNone(record["ask_volume_1"])

    def test_daily_close_uses_market_close_observation(self):
        now = datetime(2026, 11, 17, 8, 20, tzinfo=timezone.utc)
        self.assertEqual(pipeline.scoring_snap_time(now, False), "15:00")
        self.assertEqual(pipeline.scoring_snap_time(now, True), "08:20")

    def test_weekly_weekend_expects_latest_friday_session(self):
        self.assertEqual(pipeline.expected_finalized_session(date(2026, 12, 20)), date(2026, 12, 18))
        self.assertEqual(pipeline.expected_finalized_session(date(2026, 12, 19)), date(2026, 12, 18))
        self.assertEqual(pipeline.expected_finalized_session(date(2026, 12, 16)), date(2026, 12, 16))

    def test_intraday_bars_are_aggregated_into_current_daily_candle(self):
        frame = pd.DataFrame(
            {
                "time": ["2026-11-13 09:00:00", "2026-11-13 09:05:00"],
                "open": [100, 102],
                "high": [103, 106],
                "low": [99, 101],
                "close": [102, 105],
                "volume": [1000, 1500],
            }
        )
        rows = pipeline.normalize_ohlcv(frame, "FPT", "ssi")
        self.assertEqual(
            rows,
            [{
                "symbol": "FPT", "date": "2026-11-13", "market_source": "SSI",
                "pipeline_generation": 6, "open": 100.0, "high": 106.0,
                "low": 99.0, "close": 105.0, "volume": 2500.0,
            }],
        )

    def test_vnindex_cache_repairs_mixed_kpoints_without_changing_volume(self):
        anchors = [
            {"date": (date(2026, 7, 1) + timedelta(days=day)).isoformat(),
             "open": 1700.0, "high": 1710.0, "low": 1690.0,
             "close": 1700.0, "volume": 1_000_000.0}
            for day in range(50)
        ]
        legacy = {"date": "2026-09-03", "open": 1.82182, "high": 1.84001,
                  "low": 1.81002, "close": 1.82772, "volume": 2_000_000.0}
        repaired = pipeline.normalize_vnindex_points(anchors + [legacy])
        self.assertEqual(repaired[-1]["close"], 1827.72)
        self.assertEqual(repaired[-1]["open"], 1821.82)
        self.assertEqual(repaired[-1]["volume"], 2_000_000.0)
        self.assertEqual(repaired[:50], anchors)
        self.assertEqual(pipeline.normalize_vnindex_points(repaired), repaired)

    def test_vnindex_cache_repairs_fully_kpoint_cache_without_anchor(self):
        rows = [
            {"date": "2026-12-18", "open": 1.6532, "high": 1.65832,
             "low": 1.61325, "close": 1.64333, "volume": 646_620_390.0},
            {"date": "2026-12-21", "open": 1.64521, "high": 1.64797,
             "low": 1.60986, "close": 1.61866, "volume": 733_373_048.0},
        ]
        repaired = pipeline.normalize_vnindex_points(rows)
        self.assertAlmostEqual(repaired[0]["close"], 1643.33, places=6)
        self.assertAlmostEqual(repaired[1]["low"], 1609.86, places=6)
        self.assertEqual(repaired[1]["volume"], 733_373_048.0)
        self.assertEqual(pipeline.normalize_vnindex_points(repaired), repaired)

    def test_vnindex_cache_rejects_ambiguous_mixed_scale_row(self):
        anchors = [{"close": 1700.0} for _ in range(50)]
        with self.assertRaisesRegex(ValueError, "GEN6_VNINDEX_AMBIGUOUS_PRICE_UNIT"):
            pipeline.normalize_vnindex_points(anchors + [{"date": "2026-09-03",
                "open": 1821.82, "high": 1.84, "low": 1.81, "close": 1.82772}])

    def test_market_fetch_start_uses_recent_correction_window(self):
        with patch.object(Path, "exists", return_value=True), patch.object(
            Path, "read_text", return_value='[{"date":"2026-11-10"}]'
        ):
            self.assertEqual(
                pipeline.market_fetch_start("FPT", date(2026, 11, 13), 500),
                "2026-10-27",
            )

    def test_market_fetch_start_bootstraps_when_cache_is_missing(self):
        with patch.object(Path, "exists", return_value=False):
            self.assertEqual(
                pipeline.market_fetch_start("FPT", date(2026, 11, 13), 500),
                "2025-07-01",
            )

    def test_manual_equity_backfill_extends_vnstock_request_without_truncating_cache(self):
        with patch.object(Path, "exists", return_value=True), patch.object(
            Path, "read_text", return_value='[{"date":"2026-11-10"}]'
        ):
            self.assertEqual(
                pipeline.market_fetch_start(
                    "FPT", date(2026, 11, 13), 500,
                    backfill_start=pipeline.EQUITY_HISTORY_BACKFILL_START,
                ),
                "2023-12-07",
            )
        with self.assertRaisesRegex(ValueError, "GEN6_EQUITY_HISTORY_BACKFILL_REQUIRES_NATIVE_POSTMARKET"):
            pipeline.run_native({}, False, intraday=True, backfill_ohlcv=True)

    def test_cache_freshness_requires_timestamp_within_limit(self):
        fresh = {"version": "1.1.0", "refreshed_at": datetime.now(timezone.utc).isoformat()}
        stale = {"version": "1.1.0", "refreshed_at": (datetime.now(timezone.utc) - timedelta(days=15)).isoformat()}
        self.assertTrue(pipeline.cache_entry_is_fresh(fresh, 14))
        self.assertFalse(pipeline.cache_entry_is_fresh(stale, 14))
        self.assertFalse(pipeline.cache_entry_is_fresh({}, 14))
        self.assertTrue(pipeline.cache_entry_is_fresh({"version": "1.0.0", "refreshed_at": fresh["refreshed_at"]}, 14))

    def test_fundamental_material_compare_ignores_refresh_metadata(self):
        before = {
            "fundamental": 0.4, "statement_signature": "same",
            "checked_at": "2026-11-16T01:00:00Z",
            "latest_income_signature": "probe-only",
            "latest_statement_signature": "composite-probe-only",
            "latest_statement_signatures": {"income-statement": "probe-only"},
            "statements": {"income": {"rows": 4, "fetched_at": "old"}},
        }
        after = {
            "fundamental": 0.4, "statement_signature": "same",
            "checked_at": "2026-11-17T01:00:00Z",
            "statements": {"income": {"rows": 4, "fetched_at": "new"}},
        }
        self.assertEqual(
            pipeline.fundamental_material_value(before), pipeline.fundamental_material_value(after)
        )

    def test_metadata_only_change_is_not_scoring_material(self):
        old = {
            "fundamental": .4, "growth": .25, "cash_flow_score": 5,
            "statement_signature": "same",
            "latest_income_period": None, "cash_flow_period": None,
            "latest_statement_periods": None,
        }
        updated = {
            **old, "latest_income_period": "2026-Q3",
            "cash_flow_period": "2026-Q3",
            "latest_statement_periods": {
                "income-statement": "2026-Q3", "cash-flow": "2026-Q3",
            },
        }
        self.assertEqual(
            pipeline.fundamental_material_value(old),
            pipeline.fundamental_material_value(updated),
        )
        self.assertNotEqual(
            pipeline.fundamental_period_metadata(old),
            pipeline.fundamental_period_metadata(updated),
        )

    def test_fundamental_ttl_matches_legacy_earnings_cadence(self):
        config = {
            "fundamental_refresh": {
                "max_age_days": 30,
                "earnings_max_age_days": 3,
                "earnings_months": [1, 2, 4],
            }
        }
        self.assertEqual(
            pipeline.fundamental_ttl_days(
                config, datetime(2026, 2, 10, tzinfo=timezone.utc)
            ),
            3,
        )
        self.assertEqual(
            pipeline.fundamental_ttl_days(
                config, datetime(2026, 3, 10, tzinfo=timezone.utc)
            ),
            30,
        )

    def test_stale_fundamentals_select_only_expired_symbols(self):
        config = {
            "universe": ["FPT", "SSI"],
            "fundamental_refresh": {
                "max_age_days": 30,
                "earnings_max_age_days": 3,
                "earnings_months": [11],
            },
        }
        cache = {
            "FPT": {"version": "1.1.0", "refreshed_at": datetime.now(timezone.utc).isoformat()},
            "SSI": {
                "version": "1.1.0",
                "refreshed_at": (
                    datetime.now(timezone.utc) - timedelta(days=4)
                ).isoformat()
            },
        }
        self.assertEqual(
            pipeline.stale_fundamental_symbols(
                config, cache, datetime(2026, 11, 13, tzinfo=timezone.utc)
            ),
            ["SSI"],
        )
    def test_daily_check_preserves_unchanged_factors(self):
        config = {
            "sources": {"reference": "ssi", "fundamental": "fhsc"},
            "universe": ["FPT"],
            "fundamental_refresh": {
                "max_age_days": 30,
                "earnings_max_age_days": 3,
                "earnings_months": [11],
            },
        }
        previous = {
            "version": "1.1.0", "statement_signature": "same",
            "latest_statement_signature": "latest-same",
            "refreshed_at": datetime.now(timezone.utc).isoformat(),
            "fundamental": 0.4, "growth": 0.2,
            "growth_revenue_yoy": 0.1, "growth_profit_yoy": 0.2,
        }
        reference = pd.DataFrame({"symbol": ["FPT"], "industry": ["Technology"]})
        unchanged = {
            "unchanged": True, "statement_signature": "same",
            "statements": {"balance_sheet": {"status": "success"}},
        }
        with patch.object(pipeline, "load_fundamental_cache", return_value={"FPT": previous}), patch.object(
            pipeline, "Reference"
        ) as reference_factory, patch.object(
            pipeline, "latest_statement_probe",
            return_value={
                "signature": "latest-same", "period": "2026-Q3", "rows": 3,
                "request_count": 3,
                "periods": {
                    "income-statement": "2026-Q3", "balance-sheet": "2026-Q3",
                    "cash-flow": "2026-Q3",
                },
                "statement_signatures": {
                    "income-statement": "income-same", "balance-sheet": "balance-same",
                    "cash-flow": "cash-same",
                },
            },
        ), patch.object(
            pipeline, "fundamental_factors", return_value=unchanged
        ) as fetch, patch.object(
            pipeline, "save_fundamental_cache"
        ) as save, patch.object(Path, "mkdir"), patch.object(Path, "write_text"):
            reference_factory.return_value.equity.list.return_value = reference
            status = pipeline.refresh_fundamental_cache(config, check_updates=True)
        self.assertEqual(status["counts"]["unchanged"], 1)
        self.assertEqual(status["counts"]["updated"], 0)
        fetch.assert_not_called()
        saved = save.call_args.args[1]["FPT"]
        self.assertEqual(saved["fundamental"], 0.4)
        self.assertEqual(saved["growth"], 0.2)
        self.assertIn("checked_at", saved)

    def _full_refresh(self, probe_result):
        config = {
            "sources": {"reference": "ssi", "fundamental": "fhsc"},
            "universe": ["FPT"],
            "fundamental_refresh": {"max_workers": 1},
        }
        reference = pd.DataFrame({"symbol": ["FPT"], "industry": ["Technology"]})
        materialized = {
            "fundamental": .4, "growth": .2,
            "growth_revenue_yoy": .1, "growth_profit_yoy": .2,
            "latest_income_period": "2026-Q3",
            "cash_flow_period": "2026-Q3",
            "latest_statement_periods": {
                "income-statement": "2026-Q3",
                "cash-flow": "2026-Q3",
                "balance-sheet": "2026-Q3",
            },
        }
        with patch.object(pipeline, "load_fundamental_cache", return_value={}), patch.object(
            pipeline, "Reference"
        ) as reference_factory, patch.object(
            pipeline, "latest_statement_probe", return_value=probe_result
        ) as probe, patch.object(
            pipeline, "fundamental_factors", return_value=dict(materialized)
        ) as fetch, patch.object(
            pipeline, "save_fundamental_cache"
        ) as save, patch.object(pipeline.time, "sleep"), patch.object(
            Path, "mkdir"
        ), patch.object(Path, "write_text"):
            reference_factory.return_value.equity.list.return_value = reference
            status = pipeline.refresh_fundamental_cache(config, check_updates=False)
        return status, save.call_args.args[1]["FPT"], probe, fetch

    def test_full_refresh_records_probe_signature_for_next_daily_check(self):
        # 21/12/2026: the weekly full refresh stored no signature, so the next
        # daily --check-updates recalculated all 100 symbols (~2 hours).
        probe_result = {
            "signature": "latest-q3", "period": "2026-Q3", "rows": 3, "request_count": 3,
            "periods": {
                "income-statement": "2026-Q3", "balance-sheet": "2026-Q3", "cash-flow": "2026-Q3",
            },
            "statement_signatures": {
                "income-statement": "income-q3", "balance-sheet": "balance-q3", "cash-flow": "cash-q3",
            },
        }
        status, saved, probe, fetch = self._full_refresh(probe_result)
        probe.assert_called_once_with("FPT", "fhsc")
        fetch.assert_called_once()
        self.assertEqual(status["update_detection"], "full_materialize")
        self.assertEqual(status["counts"]["updated"], 1)
        self.assertEqual(status["signatures_recorded"], 1)
        self.assertEqual(saved["latest_statement_signature"], "latest-q3")
        self.assertEqual(saved["latest_income_signature"], "income-q3")
        self.assertEqual(saved["latest_income_period"], "2026-Q3")
        self.assertEqual(saved["cash_flow_period"], "2026-Q3")

    def test_full_refresh_still_materializes_when_probe_fails(self):
        status, saved, probe, fetch = self._full_refresh(
            {"error": {"type": "RateLimit", "code": "VNSTOCK_SOURCE_RATE_LIMITED"}, "request_count": 1}
        )
        self.assertEqual(probe.call_count, 3)
        fetch.assert_called_once()
        self.assertEqual(status["counts"]["updated"], 1)
        self.assertEqual(status["signatures_recorded"], 0)
        self.assertNotIn("latest_statement_signature", saved)
        self.assertEqual(saved["latest_income_period"], "2026-Q3")

    def test_deadline_defers_remaining_symbols_and_keeps_their_cache(self):
        # Option C (owner, 22/12/2026): once the soft deadline passes no new
        # symbol starts; the rest keep their previous BCTC and the run publishes.
        config = {
            "sources": {"reference": "ssi", "fundamental": "fhsc"},
            "universe": ["FPT", "HPG", "SSI"],
            "fundamental_refresh": {"max_workers": 1},
        }
        previous = {
            symbol: {"fundamental": .1, "growth_revenue_yoy": .1, "growth_profit_yoy": .1}
            for symbol in config["universe"]
        }
        reference = pd.DataFrame({"symbol": config["universe"], "industry": ["Technology"] * 3})
        # Run start, FPT starts on time, then the deadline has passed.
        clock = iter([0.0, 0.0] + [999 * 60.0] * 10)
        with patch.object(pipeline, "load_fundamental_cache", return_value=dict(previous)), patch.object(
            pipeline, "Reference"
        ) as reference_factory, patch.object(
            pipeline, "latest_statement_probe", return_value={"error": {"type": "X"}, "request_count": 1}
        ), patch.object(
            pipeline, "fundamental_factors", return_value={"fundamental": .9}
        ) as fetch, patch.object(
            pipeline, "save_fundamental_cache"
        ) as save, patch.object(pipeline.time, "sleep"), patch.object(
            pipeline.time, "monotonic", side_effect=lambda: next(clock)
        ), patch.object(Path, "mkdir"), patch.object(Path, "write_text"):
            reference_factory.return_value.equity.list.return_value = reference
            status = pipeline.refresh_fundamental_cache(config, max_minutes=200)
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(status["counts"]["updated"], 1)
        self.assertEqual(status["counts"]["deferred_deadline"], 2)
        self.assertTrue(status["deadline_reached"])
        self.assertEqual(status["max_minutes"], 200)
        self.assertEqual(status["symbols"]["HPG"]["status"], "deferred_deadline")
        saved = save.call_args.args[1]
        self.assertEqual(saved["FPT"]["fundamental"], .9)
        self.assertEqual(saved["HPG"], previous["HPG"])
        self.assertEqual(saved["SSI"], previous["SSI"])

    def test_no_deadline_by_default(self):
        status, _saved, _probe, fetch = self._full_refresh({"error": {"type": "X"}, "request_count": 1})
        fetch.assert_called_once()
        self.assertIsNone(status["max_minutes"])
        self.assertFalse(status["deadline_reached"])
        self.assertEqual(status["counts"]["deferred_deadline"], 0)

    def test_raw_fundamental_status_keeps_same_run_native_refresh(self):
        with tempfile.TemporaryDirectory() as directory:
            status_path = Path(directory) / "fundamental-status.json"
            status_path.write_text(json.dumps({
                "run_id": "50853627172", "update_detection": "fhsc_latest_statements_limit_1",
                "check_updates": True, "symbols_requested": 100, "probe_request_count": 300,
                "signatures_recorded": 100, "counts": {"updated": 2, "unchanged": 98},
                "symbols": {"FPT": {"status": "unchanged"}},
            }), encoding="utf-8")
            kept = pipeline.same_run_native_refresh(status_path, "50853627172")
            self.assertEqual(kept["update_detection"], "fhsc_latest_statements_limit_1")
            self.assertEqual(kept["counts"], {"updated": 2, "unchanged": 98})
            self.assertNotIn("symbols", kept)
            self.assertIsNone(pipeline.same_run_native_refresh(status_path, "50827655469"))
            self.assertIsNone(pipeline.same_run_native_refresh(status_path, None))
            self.assertIsNone(pipeline.same_run_native_refresh(Path(directory) / "missing.json", "50853627172"))

    def test_stale_only_skips_source_calls_when_cache_is_fresh(self):
        config = {
            "sources": {"reference": "ssi", "fundamental": "fhsc"},
            "universe": ["FPT", "SSI"],
            "fundamental_refresh": {
                "max_age_days": 30,
                "earnings_max_age_days": 3,
                "earnings_months": [11],
            },
        }
        fresh = {
            symbol: {"version": "1.1.0", "refreshed_at": datetime.now(timezone.utc).isoformat()}
            for symbol in config["universe"]
        }
        with patch.object(
            pipeline, "load_fundamental_cache", return_value=fresh
        ), patch.object(
            pipeline, "fundamental_factors"
        ) as fetch, patch.object(
            Path, "mkdir"
        ), patch.object(
            Path, "write_text"
        ):
            status = pipeline.refresh_fundamental_cache(config, stale_only=True)
        fetch.assert_not_called()
        self.assertEqual(status["symbols_requested"], 0)
        self.assertEqual(status["counts"]["skipped_fresh"], 2)

    def test_failed_only_retries_exact_failed_symbols_from_one_run(self):
        config = {
            "sources": {"reference": "ssi", "fundamental": "fhsc"},
            "universe": ["FPT", "HPG", "SSI"],
            "fundamental_refresh": {"max_workers": 4},
        }
        previous = {symbol: {"fundamental": .2} for symbol in config["universe"]}
        with tempfile.TemporaryDirectory() as directory:
            status_path = Path(directory) / "fundamental-status.json"
            status_path.write_text(json.dumps({
                "run_id": "49197028889",
                "symbols": {
                    "FPT": {"status": "failed_preserved"},
                    "HPG": {"status": "updated"},
                    "SSI": {"status": "failed_preserved"},
                },
            }), encoding="utf-8")
            with patch.object(pipeline, "FUNDAMENTAL_STATUS_PATH", status_path), patch.object(
                pipeline, "load_fundamental_cache", return_value=previous
            ), patch.object(pipeline, "Reference") as reference_factory, patch.object(
                pipeline, "fundamental_factors", return_value={"fundamental": .4}
            ) as fetch, patch.object(pipeline, "save_fundamental_cache"), patch.object(
                pipeline.time, "sleep"
            ) as delay, patch.object(Path, "write_text"):
                reference_factory.return_value.equity.list.return_value = pd.DataFrame({
                    "symbol": config["universe"], "industry": ["Technology", "Materials", "Finance"],
                })
                status = pipeline.refresh_fundamental_cache(
                    config, failed_only=True, failed_from_run_id="49197028889"
                )
        self.assertEqual([call.args[0] for call in fetch.call_args_list], ["FPT", "SSI"])
        self.assertEqual(delay.call_count, 2)
        self.assertEqual(status["max_workers"], 1)
        self.assertEqual(status["symbols_requested"], 2)
        self.assertEqual(status["counts"]["skipped_not_failed"], 1)
        self.assertEqual(status["failed_from_run_id"], "49197028889")

    def test_failed_only_rejects_unrelated_status_run(self):
        with tempfile.TemporaryDirectory() as directory:
            status_path = Path(directory) / "fundamental-status.json"
            status_path.write_text('{"run_id":"other","symbols":{}}', encoding="utf-8")
            with patch.object(pipeline, "FUNDAMENTAL_STATUS_PATH", status_path), patch.object(
                pipeline, "load_fundamental_cache", return_value={}
            ), patch.object(pipeline, "Reference") as reference_factory:
                with self.assertRaisesRegex(ValueError, "source run ID mismatch"):
                    pipeline.refresh_fundamental_cache(
                        {"sources": {"reference": "ssi", "fundamental": "fhsc"},
                         "universe": ["FPT"]}, failed_only=True, failed_from_run_id="49197028889"
                    )
            reference_factory.assert_not_called()

    def test_failed_only_waits_for_source_rate_limit_before_retry(self):
        config = {
            "sources": {"reference": "ssi", "fundamental": "fhsc"},
            "universe": ["FPT"],
        }
        with tempfile.TemporaryDirectory() as directory:
            status_path = Path(directory) / "fundamental-status.json"
            status_path.write_text(json.dumps({
                "run_id": "49197028889", "symbols": {"FPT": {"status": "failed_preserved"}},
            }), encoding="utf-8")
            with patch.object(pipeline, "FUNDAMENTAL_STATUS_PATH", status_path), patch.object(
                pipeline, "load_fundamental_cache", return_value={"FPT": {"fundamental": .2}}
            ), patch.object(pipeline, "Reference") as reference_factory, patch.object(
                pipeline, "fundamental_factors", side_effect=[
                    {"error": {"code": "VNSTOCK_SOURCE_RATE_LIMITED"}},
                    {"fundamental": .4},
                ]
            ) as fetch, patch.object(pipeline, "save_fundamental_cache"), patch.object(
                pipeline.time, "sleep"
            ) as delay, patch.object(Path, "write_text"):
                reference_factory.return_value.equity.list.return_value = pd.DataFrame({
                    "symbol": ["FPT"], "industry": ["Technology"],
                })
                status = pipeline.refresh_fundamental_cache(
                    config, failed_only=True, failed_from_run_id="49197028889"
                )
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual([call.args[0] for call in delay.call_args_list], [7, 60])
        self.assertEqual(status["counts"]["updated"], 1)

    def test_raw_run_rejects_calculated_fundamental_cache_from_other_lineage(self):
        lineage = {
            "balance_sheet": "release-a",
            "income_statement": "release-b",
            "cash_flow": "release-a",
        }
        current = {
            "raw_input_release_ids": dict(lineage), "fundamental": 0.5,
            "normalization_policy_version": pipeline.SHARED_INPUT_POLICY_VERSION,
        }
        stale = {
            "raw_input_release_ids": {**lineage, "income_statement": "release-old"},
            "fundamental": 0.9,
        }
        self.assertEqual(pipeline.cache_entry_for_raw(current, lineage), current)
        self.assertIsNone(pipeline.cache_entry_for_raw(stale, lineage))
        self.assertIsNone(pipeline.cache_entry_for_raw(current, {}))
        self.assertFalse(
            pipeline.fundamental_cache_needs_raw_refresh({"FPT": current}, ["FPT"], lineage)
        )
        self.assertTrue(
            pipeline.fundamental_cache_needs_raw_refresh({"FPT": stale}, ["FPT"], lineage)
        )
        self.assertFalse(
            pipeline.fundamental_cache_needs_raw_refresh({}, ["FPT"], {})
        )

    def test_legacy_cash_flow_overlay_fills_only_missing_values(self):
        payload = {
            "generated_at": "2026-11-09T01:00:00+00:00",
            "symbols": {
                "FPT": {
                    "fetched_at": "2026-11-09T01:00:00+00:00",
                    "period": "2026-Q3",
                    "finance_score": {"cashflow": 5},
                    "cashflow": {"cf_operating": 120, "cf_quality": 1.2},
                }
            },
        }
        with patch.object(pipeline, "LEGACY_FINANCE_CACHE") as cache_path:
            cache_path.exists.return_value = True
            cache_path.read_text.return_value = json.dumps(payload)
            factors, restored = pipeline.overlay_legacy_cash_flow({"FPT": {"fundamental": .4}}, ["FPT"])
        self.assertEqual(restored, 1)
        self.assertEqual(factors["FPT"]["cash_flow_score"], 5)
        self.assertEqual(factors["FPT"]["cash_flow"], .5)
        self.assertEqual(factors["FPT"]["cash_flow_source"], "legacy_finance_cache")



class SharedRawPredictionIdTest(unittest.TestCase):
    def test_shared_raw_row_never_overwrites_native_row_of_same_snap(self):
        row = {
            "market_source": "SSI", "symbol": "FPT", "signal_date": "2026-12-21",
            "snap_time": "15:00", "scoring_version": "v6.4.18",
        }
        native_id = "v6_" + __import__("hashlib").sha256(
            b"6|SSI|FPT|2026-12-21|15:00|v6.4.18"
        ).hexdigest()[:24]
        shared_a = pipeline.shared_raw_pred_id(row, "20261221T163000Z-aaaaaaaa")
        shared_b = pipeline.shared_raw_pred_id(row, "20261221T163000Z-bbbbbbbb")
        self.assertRegex(shared_a, r"^v6_[0-9a-f]{24}$")
        self.assertNotEqual(shared_a, native_id)
        self.assertNotEqual(shared_a, shared_b)
        self.assertEqual(shared_a, pipeline.shared_raw_pred_id(dict(row), "20261221T163000Z-aaaaaaaa"))
        with tempfile.TemporaryDirectory() as temp:
            partition = Path(temp) / "2026-12-21.jsonl"
            pipeline.append_jsonl(partition, [{**row, "pred_id": native_id, "data_origin": "native"}], "pred_id")
            added = pipeline.append_jsonl(partition, [{**row, "pred_id": shared_a, "input_layer": "shared_provider_raw"}], "pred_id")
            self.assertEqual(added, 1)
            self.assertEqual(len(partition.read_text(encoding="utf-8").splitlines()), 2)


class RawFundamentalPeriodCheckTest(unittest.TestCase):
    PERIODS = {"balance-sheet": "2026-Q3", "income-statement": "2026-Q3", "cash-flow": "2026-Q3"}
    LINEAGE = {"balance_sheet": "20261220T001646Z-c0e65ded"}

    def native(self, periods=None):
        return {
            "engine": "vnstock_quant.fa", "fundamental": 0.4, "growth": 0.2, "cash_flow": 0.5,
            "cash_flow_score": 5, "ratios": {"RT_PRT_ROE": 0.16}, "checked_at": "2026-12-21T08:24:26+00:00",
            "latest_statement_signature": "sig", "latest_statement_periods": dict(periods or self.PERIODS),
        }

    def test_same_period_reuses_gen6_vnstock_quant_without_touching_native_metadata(self):
        previous = self.native()
        entry, status = pipeline.raw_fundamental_entry(
            previous, dict(self.PERIODS), "20261221T072708Z-4aa48cfd", self.LINEAGE, "2026-12-21T07:27:08Z")
        self.assertEqual(status, "same_period")
        for key in ("fundamental", "growth", "cash_flow", "ratios", "checked_at", "latest_statement_signature"):
            self.assertEqual(entry[key], previous[key])
        self.assertIsNotNone(pipeline.cache_entry_for_raw(entry, self.LINEAGE))
        self.assertEqual(pipeline.raw_scoring_factors(entry)["fundamental"], 0.4)
        self.assertEqual(
            pipeline.fundamental_material_value(entry), pipeline.fundamental_material_value(previous))

    def test_period_mismatch_or_missing_native_is_withheld_not_recomputed(self):
        behind = self.native({**self.PERIODS, "income-statement": "2026-Q2"})
        entry, status = pipeline.raw_fundamental_entry(
            behind, dict(self.PERIODS), "20261221T072708Z-4aa48cfd", self.LINEAGE, "t")
        self.assertEqual(status, "period_mismatch")
        self.assertEqual(entry["fundamental"], 0.4)  # native cache value preserved
        scored = pipeline.raw_scoring_factors(entry)
        self.assertIsNone(scored["fundamental"])
        self.assertIsNone(scored["cash_flow_score"])
        self.assertEqual(scored["fundamental_reason"], "gen6_native_bctc_period_mismatch")
        _, status = pipeline.raw_fundamental_entry(
            None, dict(self.PERIODS), "20261221T072708Z-4aa48cfd", self.LINEAGE, "t")
        self.assertEqual(status, "native_unavailable")
        legacy_raw = {**self.native(), "engine": "gen6_fundamental+shared_input_normalization"}
        _, status = pipeline.raw_fundamental_entry(
            legacy_raw, dict(self.PERIODS), "20261221T072708Z-4aa48cfd", self.LINEAGE, "t")
        self.assertEqual(status, "native_unavailable")


class OutcomeBasisTest(unittest.TestCase):
    """ADR-028: Gen 6 outcomes are close-to-close on one adjusted bar series."""

    def test_corporate_action_does_not_create_a_false_return(self):
        root = Path(__file__).parent / ".tmp-gen6-outcome-basis"
        shutil.rmtree(root, ignore_errors=True)
        self.addCleanup(lambda: shutil.rmtree(root, ignore_errors=True))
        (root / "pred").mkdir(parents=True)
        (root / "ohlc").mkdir(parents=True)
        # Snapshot price 32.45 was unadjusted; the stored series was later
        # re-adjusted (x0.848) after a stock dividend.
        prediction = {"pred_id": "p1", "symbol": "BID", "signal_date": "2026-11-11",
                      "snap_time": "14:25", "price": 32.45, "scoring_version": "v6.4.18",
                      "market_source": "SSI"}
        (root / "pred" / "2026-11-11.jsonl").write_text(json.dumps(prediction) + "\n", encoding="utf-8")
        closes = [("2026-11-11", 27.5), ("2026-11-12", 27.2), ("2026-11-13", 27.0), ("2026-11-14", 27.5)]
        (root / "ohlc" / "BID.json").write_text(json.dumps([{"date": day, "close": close} for day, close in closes]), encoding="utf-8")
        with patch.object(pipeline, "PRED_ROOT", root / "pred"), \
                patch.object(pipeline, "OHLC_ROOT", root / "ohlc"), \
                patch.object(pipeline, "OUTCOME_ROOT", root / "out"):
            pipeline.evaluate({"scoring_version": "v6.4.18"})
        rows = [json.loads(line) for line in (root / "out" / "2026-11.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(rows), 1)
        self.assertAlmostEqual(rows[0]["ret_1d"], (27.2 / 27.5 - 1) * 100, places=4)
        self.assertAlmostEqual(rows[0]["ret_3d"], 0.0, places=6)
        self.assertIsNone(rows[0]["ret_5d"])


if __name__ == "__main__":
    unittest.main()
