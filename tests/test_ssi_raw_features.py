from __future__ import annotations

import contextlib
import io
import json
import math
import os
import tempfile
import unittest
from unittest.mock import patch
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from scripts import ssi_raw_store as raw
from scripts import ssi_direct_collector as collector
from scripts import ssi_raw_features as features
from scripts import ssi_normalization as normalization


ROOT = Path(__file__).resolve().parents[1]
TEMP_ROOT = ROOT / ".tmp" / "ssi-raw-feature-tests"
TEMP_ROOT.mkdir(parents=True, exist_ok=True)


def statement(item: str, values: list[float]) -> list[dict]:
    periods = ["2025Q3", "2025Q4", "2026Q1", "2026Q2", "2026Q3"]
    return [{"report_period": period, "item_id": item, "item_value": value, "item_unit": "VND"} for period, value in zip(periods, values)]


class FeatureTransport:
    def __init__(self, last_market_date: date = date(2026, 11, 25)):
        self.last_market_date = last_market_date

    def fetch(self, endpoint: str, source: str, symbol: str | None, parameters: dict):
        if endpoint == "reference":
            return [{"symbol": "FPT", "industry": "Technology"}]
        if endpoint in {"ohlcv", "ohlcv_intraday", "index_ohlcv"}:
            start = self.last_market_date - timedelta(days=299)
            return [{
                "time": (start + timedelta(days=index)).isoformat(),
                "open": 90 + index / 10, "high": 92 + index / 10,
                "low": 89 + index / 10, "close": 91 + index / 10,
                "volume": 1_000_000 + index * 1000,
            } for index in range(300)]
        if endpoint in {"foreign_flow", "foreign_flow_fhsc"}:
            return [{"time": f"2026-11-{day:02d}", "foreign_net_value": day * 1_000_000} for day in range(1, 21)]
        if endpoint == "session_stats":
            return [{"time": "2026-11-25", "total_buy_trade_volume": 5000, "total_sell_trade_volume": 5000, "total_buy_trade": 50, "total_sell_trade": 50}]
        if endpoint == "active_session":
            return [{"active_buy_volume": 5000, "active_sell_volume": 5000, "buy_order_count": 50, "sell_order_count": 50}]
        if endpoint == "income_statement":
            return (
                statement("IS_NET_REVENUE", [100, 110, 120, 130, 125])
                + statement("IS_GROSS_PROFIT", [40, 44, 48, 52, 50])
                + statement("IS_NET_PROFIT_AFTER_TAX", [10, 11, 12, 13, 15])
                + [{"report_period": "2027Q1", "item_id": "IS_NET_PROFIT_AFTER_TAX", "item_value": 9999}]
            )
        if endpoint == "balance_sheet":
            return (
                statement("BS_TOTAL_ASSETS", [500, 520, 540, 560, 600])
                + statement("BS_EQUITY", [200, 210, 220, 230, 240])
                + statement("BS_SHORT_TERM_ASSETS", [150, 160, 170, 180, 200])
                + statement("BS_SHORT_TERM_LIABILITIES", [75, 80, 85, 90, 100])
                + statement("BS_TOTAL_LIABILITIES", [300, 310, 320, 330, 360])
            )
        if endpoint == "cash_flow":
            return statement("CF_NET_CASH_FLOWS_FROM_OPERATING_ACTIVITIES", [12, 13, 14, 15, 18])
        if endpoint == "order_book":
            return [{"bid_price_1": 120.5, "bid_volume_1": 1000, "bid_price_2": 120.0, "bid_volume_2": 800, "bid_price_3": 115.0, "bid_volume_3": 600, "ask_price_1": 121.5, "ask_volume_1": 200, "ask_price_2": 122.0, "ask_volume_2": 200, "ask_price_3": 128.0, "ask_volume_3": 200}]
        if endpoint == "proprietary_flow":
            return [{"time": f"2026-11-{day:02d}", "net_value": day * 2_000_000} for day in range(1, 21)]
        if endpoint == "insider_deal":
            return [{"transaction_date": "2026-11-20", "transaction_type": "buy"}]
        raise AssertionError(endpoint)


class SsiRawFeatureTests(unittest.TestCase):
    def test_cli_uses_requested_release_instead_of_current_pointer(self):
        requested = "20261130T022608Z-cf686a42"
        manifest = {"release_id": requested, "signal_date": "2026-11-30"}
        with patch("sys.argv", ["ssi_raw_features", "--raw-release-id", requested]), \
             patch.object(features.Path, "is_file", return_value=True), \
             patch.object(features, "build_feature_rows", return_value=(manifest, [{"symbol": "FPT"}])) as build, \
             patch("builtins.print"):
            self.assertEqual(features.main(), 0)
        self.assertEqual(build.call_args.args[0], features.RAW_ROOT / "releases" / requested)

    def test_intraday_bars_replace_stale_daily_session_from_same_raw_release(self):
        daily = [
            {"time": "2026-11-27", "open": 90, "high": 92, "low": 89, "close": 91, "volume": 1000},
        ]
        intraday = [
            {"time": "2026-11-30T09:15:00+07:00", "open": 100, "high": 102, "low": 99, "close": 101, "volume": 200},
            {"time": "2026-11-30T09:20:00+07:00", "open": 101, "high": 104, "low": 100, "close": 103, "volume": 300},
        ]
        merged = features.merge_ohlcv_rows(daily, intraday, "2026-11-30")
        self.assertEqual([row["date"] for row in merged], ["2026-11-27", "2026-11-30"])
        self.assertEqual(merged[-1], {
            "date": "2026-11-30", "open": 100.0, "high": 104.0,
            "low": 99.0, "close": 103.0, "volume": 500.0,
        })
        self.assertEqual(features.technical_features(merged, None, "2026-11-30")["ohlcv_as_of"], "2026-11-30")

    def test_newest_first_ssi_bars_keep_market_open_and_latest_close(self):
        bars = [
            {"time": "2026-12-02T14:25:00+07:00", "open": 20300, "high": 20400, "low": 20200, "close": 20350, "volume": 300},
            {"time": "2026-12-02T09:15:00+07:00", "open": 19600, "high": 19800, "low": 19500, "close": 19700, "volume": 200},
        ]
        merged = features.merge_ohlcv_rows(
            [], bars, "2026-12-02", intraday_price_divisor=1000.0,
        )
        self.assertEqual(merged[0], {
            "date": "2026-12-02", "open": 19.6, "high": 20.4,
            "low": 19.5, "close": 20.35, "volume": 500.0,
        })

    def test_intraday_turnover_and_indicator_conventions_match_gen6_contract(self):
        bars = [
            {"time": "2026-12-03T09:15:00+07:00", "close": 20_000, "volume": 100},
            {"time": "2026-12-03T09:20:00+07:00", "close": 21_000, "volume": 200},
            {"time": "2026-12-02T14:25:00+07:00", "close": 99_000, "volume": 999},
        ]
        self.assertAlmostEqual(features._intraday_turnover_bil(bars, "2026-12-03"), 0.0062)
        self.assertEqual(features._obv([10, 11, 10], [100, 200, 50]), 250)

        closes = [10.0] * 19 + [100.0]
        rows = [
            {"date": f"2026-11-{index + 1:02d}", "open": close, "high": close,
             "low": close, "close": close, "volume": 100}
            for index, close in enumerate(closes)
        ]
        result = features.technical_features(rows, None, rows[-1]["date"])
        self.assertEqual(result["bb_position"], 1.0)

    def test_ssi_vnd_and_bootstrap_kvnd_share_one_price_contract(self):
        direct = features._normalized_ohlcv([
            {"time": "2026-12-02", "open": 20000, "high": 21000, "low": 19000, "close": 20500, "volume": 1_000_000},
        ], "2026-12-02", price_divisor=1000.0)
        bootstrap = features._normalized_ohlcv([
            {"time": "2026-12-01", "open": 19, "high": 20, "low": 18, "close": 19.5, "volume": 900_000},
        ], "2026-12-02")
        technical = features.technical_features(bootstrap + direct, None, "2026-12-02")
        self.assertEqual(technical["price"], 20.5)
        self.assertAlmostEqual(technical["session_turnover_bil"], 20.5)

    def test_bctc_formulas_and_pit_guard_are_ssi_owned(self):
        transport = FeatureTransport()
        income = transport.fetch("income_statement", "FHSC", "FPT", {})
        balance = transport.fetch("balance_sheet", "FHSC", "FPT", {})
        cash = transport.fetch("cash_flow", "FHSC", "FPT", {})
        result = features.fundamental_features(balance, income, cash, "2026-11-25", "Technology")
        self.assertAlmostEqual(result["ratio_roe"], 51 / 225)
        self.assertAlmostEqual(result["ratio_roa"], 51 / 555)
        self.assertAlmostEqual(result["ratio_gross_margin"], 0.4)
        self.assertAlmostEqual(result["ratio_net_margin"], 51 / 485)
        self.assertAlmostEqual(result["ratio_current"], 2.0)
        self.assertAlmostEqual(result["ratio_debt_equity"], 360 / 240)
        self.assertAlmostEqual(result["growth_revenue_yoy"], 0.25)
        self.assertAlmostEqual(result["growth_profit_yoy"], 0.5)
        self.assertAlmostEqual(result["cash_flow_quality"], 1.2)
        self.assertEqual(result["fundamental_period"], "2026-Q3")
        self.assertEqual(result["fundamental_formula_version"], features.FORMULA_VERSION)

    def test_quarterly_ratios_use_parent_equity_total_margin_and_latest_leverage(self):
        balance = (
            statement("BS_TOTAL_ASSETS", [2000, 2100, 2200, 2300, 2400])
            + statement("BS_EQUITY", [1000, 1100, 1200, 1300, 1400])
            + statement("BS_MINORITY_INTEREST", [100, 100, 100, 100, 100])
            + statement("BS_TOTAL_LIABILITIES", [1000, 1000, 1000, 1000, 1000])
        )
        income = (
            statement("IS_NET_REVENUE", [100, 100, 100, 100, 100])
            + statement("IS_NET_PROFIT_AFTER_TAX_OF_PARENT", [100, 10, 20, 30, 40])
            + statement("IS_NET_PROFIT_AFTER_TAX", [200, 12, 24, 36, 48])
        )
        cash = statement("CF_CASH_FLOW_FROM_OPERATING_ACTIVITIES", [1, 2, 3, 4, 24])
        result = features.fundamental_features(balance, income, cash, "2026-11-25", "Real Estate")
        self.assertAlmostEqual(result["ratio_roe"], 100 / 1150)
        self.assertAlmostEqual(result["ratio_roa"], 100 / 2250)
        self.assertAlmostEqual(result["ratio_net_margin"], 120 / 400)
        self.assertAlmostEqual(result["ratio_debt_equity"], 1000 / 1400)
        self.assertAlmostEqual(result["growth_profit_yoy"], 48 / 200 - 1)
        self.assertAlmostEqual(result["cash_flow_quality"], 24 / 48)
        bank = features.fundamental_features(balance, income, [], "2026-11-25", "Bank")
        self.assertAlmostEqual(bank["ratio_roe"], 100 / 1250)
        self.assertIsNone(bank["ratio_net_margin"])
        # ADR-029: revenue YoY counts for financial firms too (old v4 growth).
        self.assertAlmostEqual(bank["growth_revenue_yoy"], 100 / 100 - 1)
        for sector in ("Bảo hiểm nhân thọ", "Tài chính cá nhân"):
            financial = features.fundamental_features(balance, income, [], "2026-11-25", sector)
            self.assertIsNone(financial["ratio_gross_margin"])
            self.assertIsNone(financial["ratio_net_margin"])
            self.assertAlmostEqual(financial["growth_revenue_yoy"], 100 / 100 - 1)

    def test_fhsc_wide_minority_interest_is_kept_for_parent_equity(self):
        rows = features.normalize_fhsc_statement([
            {"year": 2026, "quarter": 3, "vonchusohuu": 1400,
             "loiichcodongkhongkiemsoat": 100},
        ], "balance")
        self.assertEqual(normalization._latest(rows, "minority_interest"), 100)

    def test_fhsc_wide_quarterly_statements_feed_ssi_ratios(self):
        periods = [(2025, 4), (2026, 1), (2026, 2), (2026, 3)]
        balance = [{"year": 2026, "quarter": 3, "tongcongtaisan": 600,
                    "vonchusohuu": 240, "nophaitra": 360,
                    "taisannganhan": 200, "nonganhan": 100}]
        income = [{"year": year, "quarter": quarter,
                   "doanhthuthuanvebanhangvacungcapdichvu": 100,
                   "loinhuangopvebanhangvacungcapdichvu": 40,
                   "loinhuansauthuecuacongtyme": profit}
                  for (year, quarter), profit in zip(periods, (10, 11, 12, 13))]
        cash = [{"year": year, "quarter": quarter,
                 "luuchuyentienthuantuhoatdongkinhdoanh": cfo}
                for (year, quarter), cfo in zip(periods, (12, 13, 14, 15))]
        result = features.fundamental_features(balance, income, cash, "2026-12-07", "Technology")
        self.assertAlmostEqual(result["ratio_roe"], 46 / 240)
        self.assertAlmostEqual(result["ratio_gross_margin"], .4)
        self.assertAlmostEqual(result["ratio_current"], 2)
        self.assertEqual(result["cash_flow_operating"], 15)
        self.assertEqual(result["cash_flow_source"], "FHSC")
        self.assertEqual(result["fundamental_period"], "2026-Q3")

    def test_fhsc_financial_wide_quarters_supply_traced_ttm(self):
        periods = [(2025, 4), (2026, 1), (2026, 2), (2026, 3)]
        income = [{"year": year, "quarter": quarter, "tongthunhaphoatdong": 100,
                   "codongcuacongtyme": 10}
                  for year, quarter in periods]
        cash = [{"year": year, "quarter": quarter,
                 "luuchuyentienthuantucachoatdongsxkd": 20}
                for year, quarter in periods]
        ttm = features.quarterly_ttm_cashflow_seed(income, cash, "2026-12-07")
        self.assertEqual(ttm["cash_flow_operating"], 80)
        self.assertEqual(ttm["net_profit_annual"], 40)
        self.assertEqual(ttm["source"], "FHSC_QUARTERLY_TTM")
        result = features.fundamental_features(
            [{"year": 2026, "quarter": 3, "tongtaisan": 600,
              "vonchusohuu": 240, "tongnophaitra": 360}],
            income, cash, "2026-12-07", "Bank", provider_annual_cashflow_seed=ttm,
        )
        self.assertEqual(result["cash_flow_source"], "FHSC_QUARTERLY_TTM")
        self.assertEqual(result["cash_flow_basis"], "quarterly_ttm_provider_raw")
        self.assertEqual(result["cash_flow_quality"], 2)
        self.assertFalse(result["cash_flow_bootstrap_used"])
        self.assertAlmostEqual(result["ratio_roe"], 40 / 240)
        self.assertIsNone(features.quarterly_ttm_cashflow_seed(income[:-1], cash, "2026-12-07"))
        self.assertIsNone(features.quarterly_ttm_cashflow_seed(income, cash, "2026-06-30"))

    def test_financial_ttm_prefers_total_profit_from_finhay_raw(self):
        periods = [(2025, 4), (2026, 1), (2026, 2), (2026, 3)]
        income = [
            {"year": year, "quarter": quarter, "codongcuacongtyme": 10,
             "loinhuansauthue": 12}
            for year, quarter in periods
        ]
        cash = [
            {"year": year, "quarter": quarter,
             "luuchuyentienthuantucachoatdongsxkd": 20}
            for year, quarter in periods
        ]
        ttm = features.quarterly_ttm_cashflow_seed(income, cash, "2026-12-07")
        self.assertEqual(ttm["net_profit_annual"], 48)
        result = features.fundamental_features(
            [], income, cash, "2026-12-07", "Bank",
            provider_annual_cashflow_seed=ttm,
        )
        self.assertAlmostEqual(result["cash_flow_quality"], 80 / 48)

    def test_newer_fhsc_ttm_beats_old_annual_and_history_seed(self):
        annual = {"period": "2025-Q4", "cash_flow_operating": 5,
                  "net_profit_annual": 5, "source": "FHSC_ANNUAL"}
        ttm = {"period": "2026-Q3", "cash_flow_operating": 80,
               "net_profit_annual": 40, "source": "FHSC_QUARTERLY_TTM"}
        selected = features.newest_provider_cashflow_seed(annual, ttm)
        result = features.fundamental_features(
            [], [], [], "2026-12-07", "Bank",
            {"period": "2026-Q3", "cash_flow_operating": -10,
             "net_profit_annual": 10}, "bctc-history", selected,
        )
        self.assertEqual(result["cash_flow_source"], "FHSC_QUARTERLY_TTM")
        self.assertFalse(result["cash_flow_bootstrap_used"])
        self.assertEqual(result["cash_flow_quality"], 2)
        self.assertEqual(features.newest_provider_cashflow_seed(
            dict(annual, period="2026-Q3"), ttm,
        )["source"], "FHSC_ANNUAL")

    def test_fhsc_wide_field_aliases_cover_securities_and_insurance(self):
        for income, cash in (
            ({"doanhthuhoatdong": 100, "lnsauthuecuachusohuu": 10},
             {"luuchuyenthuantuhoatdongkd": 20}),
            ({"doanhthuthuan": 100, "lnstcuacongtyme": 10},
             {"luuchuyentienthuantuhdkd": 20}),
        ):
            income_lines = features.normalize_fhsc_statement(
                [dict(income, year=2026, quarter=3)], "income",
            )
            cash_lines = features.normalize_fhsc_statement(
                [dict(cash, year=2026, quarter=3)], "cash",
            )
            self.assertEqual(features._latest(income_lines, "revenue"), 100)
            self.assertEqual(features._latest(income_lines, "net_profit"), 10)
            self.assertEqual(features._latest(cash_lines, "cfo"), 20)

    def test_bctc_history_seed_fills_only_unusable_direct_cashflow(self):
        transport = FeatureTransport()
        balance = transport.fetch("balance_sheet", "FHSC", "FPT", {})
        income = transport.fetch("income_statement", "FHSC", "FPT", {})
        cash = transport.fetch("cash_flow", "FHSC", "FPT", {})
        seed = {
            "period": "2026-Q3",
            "cash_flow_operating": 200.0,
            "net_profit_annual": 100.0,
            "bootstrap_id": "bctc-20261201-deadbeef",
        }

        financial = features.fundamental_features(
            balance, income, cash, "2026-11-25", "Bank", seed, seed["bootstrap_id"],
        )
        self.assertTrue(financial["cash_flow_bootstrap_used"])
        self.assertTrue(financial["cash_flow_scoring_eligible"])
        self.assertEqual(financial["cash_flow_source"], "SSI_BCTC_HISTORY_BOOTSTRAP")
        self.assertEqual(financial["cash_flow_operating"], 200.0)
        self.assertEqual(financial["cash_flow_quality"], 2.0)

        missing_direct = features.fundamental_features(
            balance, income, [], "2026-11-25", "Technology", seed, seed["bootstrap_id"],
        )
        self.assertTrue(missing_direct["cash_flow_bootstrap_used"])
        self.assertEqual(missing_direct["cash_flow_fallback_reason"], "fhsc_direct_cash_flow_unavailable")

        usable_direct = features.fundamental_features(
            balance, income, cash, "2026-11-25", "Technology", seed, seed["bootstrap_id"],
        )
        self.assertFalse(usable_direct["cash_flow_bootstrap_used"])
        self.assertEqual(usable_direct["cash_flow_source"], "FHSC")
        self.assertEqual(usable_direct["cash_flow_operating"], 18)

    def test_newer_fhsc_annual_raw_replaces_bootstrap_without_gen6(self):
        provider = features.annual_cashflow_seed(
            [{
                "report_period": "2026",
                "item_id": "IS_NET_PROFIT_AFTER_TAX",
                "item_value": 100.0,
            }],
            [{
                "report_period": "2026",
                "item_id": "CF_NET_CASH_FLOWS_FROM_OPERATING_ACTIVITIES",
                "item_value": 200.0,
            }],
            "2026-12-03",
        )
        result = features.fundamental_features(
            [], [], [], "2026-12-03", "Bank",
            {
                "period": "2026-Q3",
                "cash_flow_operating": -10.0,
                "net_profit_annual": 100.0,
            },
            "bctc-20261201-deadbeef",
            provider,
        )
        self.assertEqual(provider["period"], "2026-Q4")
        self.assertEqual(result["cash_flow_source"], "FHSC_ANNUAL")
        self.assertEqual(result["cash_flow_basis"], "annual_provider_raw")
        self.assertFalse(result["cash_flow_bootstrap_used"])
        self.assertTrue(result["cash_flow_scoring_eligible"])
        self.assertEqual(result["cash_flow_quality"], 2.0)
        older_provider = dict(provider, period="2025-Q4")
        cached = features.fundamental_features(
            [], [], [], "2026-12-03", "Bank",
            {
                "period": "2026-Q3",
                "cash_flow_operating": -10.0,
                "net_profit_annual": 100.0,
            },
            "bctc-20261201-deadbeef",
            older_provider,
        )
        self.assertEqual(cached["cash_flow_source"], "SSI_BCTC_HISTORY_BOOTSTRAP")
        self.assertTrue(cached["cash_flow_bootstrap_used"])

    def test_future_bctc_history_seed_is_rejected_by_pit_guard(self):
        result = features.fundamental_features(
            [], [], [], "2026-11-25", "Technology",
            {
                "period": "2027-Q1",
                "cash_flow_operating": 200.0,
                "net_profit_annual": 100.0,
            },
            "bctc-20261201-deadbeef",
        )
        self.assertFalse(result["cash_flow_bootstrap_used"])
        self.assertIsNone(result["cash_flow_operating"])

    def test_active_session_fallback_supplies_depth_trade_size(self):
        result = features.flow_features(
            [], [], [],
            [{"bid_price_1": 99, "bid_volume_1": 1000, "bid_price_2": 98.5, "bid_volume_2": 800, "bid_price_3": 95, "bid_volume_3": 600,
              "ask_price_1": 101, "ask_volume_1": 200, "ask_price_2": 101.5, "ask_volume_2": 150, "ask_price_3": 105, "ask_volume_3": 300}],
            [],
            [{"active_buy_volume": 5000, "active_sell_volume": 5000,
              "buy_order_count": 50, "sell_order_count": 50}],
            current_price=100,
        )
        self.assertEqual(result["depth_trade_size_source"], "FHSC_ACTIVE_SESSION")
        self.assertAlmostEqual(result["depth_bid_multiple"], 10.0)
        self.assertAlmostEqual(result["depth_ask_multiple"], 2.0)
        self.assertEqual(result["depth_bid_volume"], 1000)
        self.assertEqual(result["depth_ask_volume"], 200)

    def test_ssi_v2_same_session_trade_counts_supply_depth_denominator(self):
        book = [{"bid_price_1": 99, "bid_volume_1": 1000,
                 "ask_price_1": 101, "ask_volume_1": 200}]
        trade_counts = [{"time": "2026-12-10", "total_buy_trade": 25,
                         "total_buy_trade_volume": 5000, "total_sell_trade": 15,
                         "total_sell_trade_volume": 3000}]
        result = features.flow_features(
            [], [], [], book, [], [], signal_date="2026-12-10", current_price=100,
            trade_counts=trade_counts,
        )
        self.assertEqual(result["depth_trade_size_source"], "SSI_V2_DAILY_STOCK_PRICE")
        self.assertEqual(result["depth_average_trade_size"], 200)
        self.assertIsNotNone(result["depth_wall_score"])

        stale = features.flow_features(
            [], [], [], book, [], [], signal_date="2026-12-11", current_price=100,
            trade_counts=trade_counts,
        )
        self.assertIsNone(stale["depth_average_trade_size"])
        self.assertIsNone(stale["depth_wall_score"])

    def test_nested_fhsc_payloads_are_normalized(self):
        foreign = [{
            "time": "2026-12-02",
            "net": {"total": {"value": 30}},
            "buy": {"total": {"value": 100}},
            "sell": {"total": {"value": 70}},
        }]
        order_book = [{
            "bids": [{"price": 99, "volume": 1000}, {"price": 98.5, "volume": 800}],
            "asks": [{"price": 101, "volume": 200}, {"price": 101.5, "volume": 150}],
        }]
        active_session = [{
            "time": "2026-12-02",
            "buy": {"volume": 5000, "order_count": 50},
            "sell": {"volume": 5000, "order_count": 50},
        }]
        selected, source = normalization.select_preferred_foreign_rows([], foreign, "2026-12-02")
        self.assertEqual(source, "FHSC")
        result = features.flow_features(
            selected, [], [], order_book, [], active_session,
            signal_date="2026-12-02", current_price=100,
        )
        self.assertEqual(result["foreign_net_5d"], 30)
        self.assertEqual(result["foreign_buy_5d"], 100)
        self.assertEqual(result["foreign_sell_5d"], 70)
        self.assertEqual(result["order_book_bid_price"], 99)
        self.assertEqual(result["order_book_ask_price"], 101)
        self.assertEqual(result["depth_average_trade_size"], 100)
        self.assertIsNotNone(result["depth_wall_score"])
        self.assertEqual(result["depth_trade_size_source"], "FHSC_ACTIVE_SESSION")
    def test_previous_session_trade_size_is_not_reused_as_current(self):
        result = features.flow_features(
            [], [],
            [
                {"side": "TRADE_BUY", "execution": {"date": "2026-06-12"}},
                {"side": "TRADE_SELL", "execution": {"date": "2026-06-01"}},
            ],
            [{"bid_price_1": 99, "bid_volume_1": 1000,
              "ask_price_1": 101, "ask_volume_1": 200}],
            [],
            [{"time": "2026-12-02", "updated_at": "2026-12-03T14:25:00+07:00",
              "active_buy_volume": 5000, "active_sell_volume": 5000,
              "buy_order_count": 50, "sell_order_count": 50}],
            signal_date="2026-12-03", current_price=100,
        )
        self.assertEqual(result["insider_buy_count"], 1)
        self.assertEqual(result["insider_sell_count"], 1)
        self.assertEqual(result["insider_as_of"], "2026-06-12")
        self.assertIsNone(result["depth_average_trade_size"])
        self.assertIsNone(result["depth_wall_score"])
        self.assertIsNone(result["depth_trade_size_source"])
        self.assertEqual(result["depth_status"], "missing_trade_size")

    def test_stale_active_session_cannot_supply_depth_trade_size(self):
        result = features.flow_features(
            [], [], [],
            [{"bid_price_1": 99, "bid_volume_1": 1000,
              "ask_price_1": 101, "ask_volume_1": 200}],
            [],
            [{"time": "2026-11-27T00:00:00+07:00",
              "active_buy_volume": 5000, "active_sell_volume": 5000,
              "buy_order_count": 50, "sell_order_count": 50}],
            signal_date="2026-12-01", current_price=100,
        )
        self.assertIsNone(result["depth_average_trade_size"])
        self.assertIsNone(result["depth_wall_score"])
        self.assertIsNone(result["depth_trade_size_source"])
        self.assertEqual(result["depth_status"], "missing_trade_size")
        self.assertEqual(result["order_book_bid_price"], 99)
        self.assertEqual(result["order_book_ask_price"], 101)
        self.assertIsNone(result["depth_bid_price"])
        self.assertIsNone(result["depth_bid_volume"])
        self.assertIsNone(result["depth_ask_price"])
        self.assertIsNone(result["depth_ask_volume"])

    def test_financial_sector_cashflow_quality_is_null(self):
        transport = FeatureTransport()
        result = features.fundamental_features(
            transport.fetch("balance_sheet", "FHSC", "FPT", {}),
            transport.fetch("income_statement", "FHSC", "FPT", {}),
            transport.fetch("cash_flow", "FHSC", "FPT", {}),
            "2026-11-25", "Ngân hàng",
        )
        self.assertIsNone(result["cash_flow_quality"])
        self.assertIsNotNone(result["cash_flow_operating"])

    def test_end_to_end_feature_rows_read_only_shared_raw(self):
        config = {
            "schema_version": 1, "namespace": "ssi-independent-raw", "sources": {},
            "market_history_calendar_days": 800, "flow_history_calendar_days": 45,
            "minimum_ohlcv_symbols": 1, "max_workers": 1, "universe": ["FPT"],
        }
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            root = Path(temp)
            manifest = collector.collect_release(
                config, FeatureTransport(), root, cadence="weekly", signal_date=date(2026, 11, 25),
                created_at=datetime(2026, 11, 25, 4, 30, tzinfo=timezone.utc),
            )
            release = root / "releases" / manifest["release_id"]
            chart_history = {}
            _, rows = features.build_feature_rows(release, chart_history=chart_history)
            self.assertEqual(len(rows), 1)
            row = rows[0]
            self.assertEqual(row["input_layer"], "ssi_independent_raw")
            self.assertEqual(row["feature_engine"], "ssi")
            self.assertEqual(row["raw_release_id"], manifest["release_id"])
            self.assertEqual(row["snap_time"], "11:30")
            self.assertGreaterEqual(len(chart_history["FPT"]["ohlc"]), 200)
            self.assertEqual(chart_history["FPT"]["ohlc"][-1]["date"], row["ohlcv_as_of"])
            self.assertEqual(chart_history["FPT"]["provenance"]["history_source"], "ssi_raw")
            # ADR-078: the lists of the chart are those of this row.
            series = chart_history["FPT"]["series"]
            self.assertEqual(series["sessions"][-1], {"date": row["signal_date"], "foreign_net_share": round(row["ff_intra_ratio"], 4)}
                             if row["ff_intra_ratio"] is not None else {"date": row["signal_date"]})
            desks = [item["proprietary_net_bil"] for item in series["sessions"] if "proprietary_net_bil" in item]
            self.assertAlmostEqual(sum(desks[-5:]) * 1e9, row["proprietary_net_5d"], delta=1e6)
            self.assertEqual(sum(item["buy"] for item in series["insider_deals"]), row["insider_90d_buy_count"])
            self.assertEqual(series["profit_quarters"][-1]["quarter"], row["growth_period"])
            for key in (
                "ema20", "ema50", "ema200", "rsi_14", "atr_14", "obv", "macd", "macd_signal",
                "cmf", "willr_14", "bb_position", "price_vs_ema200_pct", "relative_return_20d",
                "position_52w", "adx", "supertrend", "adtv_bil", "ratio_roe",
                "growth_revenue_yoy", "foreign_net_5d", "depth_bid_multiple",
            ):
                self.assertIsNotNone(row[key], key)
            # ADR-059: the book of the release reaches the row; the provider sent no placed orders and no tape.
            self.assertEqual(row["book_bid_share_3"], .8)
            self.assertLessEqual({*features.PLACED_ORDER_FIELDS, "active_buy_share"}, set(row))
            # ADR-060: 299 rising days, trades of the proprietary desks up to 20 November, five days before.
            self.assertAlmostEqual(row["return_60d"], (120.9 / 114.9 - 1) * 100)
            self.assertEqual((row["drawdown_60d_pct"], row["vnindex_drawdown_60d_pct"]), (0.0, 0.0))
            self.assertAlmostEqual(row["vnindex_high_60d"], 120.8)
            self.assertEqual((row["proprietary_age_sessions"], row["exchange"]), (5, None))
            self.assertLessEqual({"bank_nim", "dso_days", "cash_cycle_days", "choppiness_14"}, set(row["shadow_features"]))
            self.assertNotIn("shadow_statements", row)
            # ADR-064: bars of 279 to 298 (1,000,000 + 1,000 a day), today's own volume left out; one release has
            # no earlier book to show a habit; one insider bought.
            self.assertEqual((row["volume_20d_prior"], row["volume_120d_prior"]), (1_288_500.0, 1_238_500.0))
            self.assertAlmostEqual(row["volume_ratio_20_120"], 1_288_500 / 1_238_500, places=6)
            self.assertEqual((row["share_turnover_20"], row["book_bid_share_gap"], row["wall_balance"]), (None,) * 3)
            self.assertAlmostEqual(row["supertrend_gap_pct"], (row["price"] / row["supertrend"] - 1) * 100, places=5)
            self.assertGreater(row["supertrend_gap_pct"], 0)
            self.assertEqual(row["insider_90d_net_count"], 1)
            # ADR-066: the indicators under watch. The VN-Index is the same series here; closes of 116.0 to 120.9,
            # a channel of 113.5 to 121.9. One symbol has no rank; no listed shares were sent, so no yield.
            watched = row["shadow_features"]
            for name, value in {"momentum_rs_63": 0.0, "momentum_ma50_gap": 120.9 / 118.45 - 1, "momentum_channel_55": 7.4 / 8.4,
                                "momentum_macd": row["macd"] / row["price"], "max_return_21": 1 / 1188}.items():
                self.assertAlmostEqual(watched[name], value, places=6, msg=name)
            self.assertEqual([watched[name] for name in ("momentum_short", "sales_yield", "sales_yield_peer_rank", "earnings_yield_5y")],
                             [None] * 4)

    def test_exact_session_turnover_and_foreign_ratio_follow_gen6(self):
        self.assertAlmostEqual(features._exact_session_turnover_bil([
            {"time": "2026-11-24", "total_match_value": 1},
            {"trading_date": "2026/11/25", "total_match_value": 118_637_605_000,
             "total_deal_value": 19_403_577_000},
        ], "2026-11-25"), 118.637605)
        self.assertIsNone(features._exact_session_turnover_bil(
            [{"time": "2026-11-24", "total_match_value": 1}], "2026-11-25",
        ))
        self.assertAlmostEqual(features.foreign_intraday_ratio(-50e9, 100.0), -0.5)
        # VJC 21/12: net -524.8 bil includes put-through, matched value 165.9 bil.
        self.assertIsNone(features.foreign_intraday_ratio(-524_842_516_400, 165.94228))
        self.assertIsNone(features.foreign_intraday_ratio(None, 100.0))
        self.assertIsNone(features.foreign_intraday_ratio(1.0, 0))

    def test_feature_rows_prefer_exact_session_turnover(self):
        class ExactTransport(FeatureTransport):
            def fetch(self, endpoint, source, symbol, parameters):
                rows = super().fetch(endpoint, source, symbol, parameters)
                if endpoint == "session_stats":
                    rows = [dict(rows[0], total_match_value=250_000_000_000)]
                return rows

        config = {
            "schema_version": 1, "namespace": "ssi-independent-raw", "sources": {},
            "market_history_calendar_days": 800, "flow_history_calendar_days": 45,
            "minimum_ohlcv_symbols": 1, "max_workers": 1, "universe": ["FPT"],
        }
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            root = Path(temp)
            manifest = collector.collect_release(
                config, ExactTransport(), root, cadence="weekly", signal_date=date(2026, 11, 25),
                created_at=datetime(2026, 11, 25, 4, 30, tzinfo=timezone.utc),
            )
            _, rows = features.build_feature_rows(root / "releases" / manifest["release_id"])
        row = rows[0]
        self.assertEqual(row["adtv_bil"], 250.0)
        self.assertEqual(row["session_turnover_bil"], 250.0)
        self.assertEqual(row["liquidity_source"], "SSI_SESSION_STATS")
        self.assertEqual(row["turnover_quality"], "exact")
        if row.get("ff_intra_net") is not None:
            self.assertAlmostEqual(row["ff_intra_ratio"], row["ff_intra_net"] / 250e9)

    def test_legacy_weekend_manifest_derives_friday_market_session(self):
        config = {
            "schema_version": 1, "namespace": "ssi-independent-raw", "sources": {},
            "market_history_calendar_days": 800, "flow_history_calendar_days": 45,
            "minimum_ohlcv_symbols": 1, "max_workers": 1, "universe": ["FPT"],
        }
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            root = Path(temp)
            manifest = collector.collect_release(
                config, FeatureTransport(date(2026, 11, 27)), root, cadence="weekly",
                signal_date=date(2026, 11, 29),
                created_at=datetime(2026, 11, 29, 0, 15, tzinfo=timezone.utc),
            )
            release = root / "releases" / manifest["release_id"]
            legacy = dict(manifest)
            for key in (
                "market_signal_date", "market_observed_at", "market_snap_time",
                "market_session_ohlcv_symbols", "collection_query_end_date", "collected_at",
            ):
                legacy.pop(key, None)
            legacy["signal_date"] = "2026-11-29"
            (release / "manifest.json").write_text(json.dumps(legacy), encoding="utf-8")

            resolved, rows = features.build_feature_rows(release)
            self.assertEqual(resolved["signal_date"], "2026-11-27")
            self.assertEqual(rows[0]["signal_date"], "2026-11-27")
            self.assertEqual(rows[0]["snap_time"], "15:00")
            self.assertEqual(rows[0]["ohlcv_as_of"], "2026-11-27")

    def test_shared_foreign_policy_prefers_current_ssi_then_fhsc(self):
        ssi = [{"time": "2026-11-30", "foreign_net_value": 10}]
        fhsc = [{"time": "2026-11-30", "foreign_net_value": 20}]
        rows, source = normalization.select_preferred_foreign_rows(ssi, fhsc, "2026-11-30")
        self.assertIs(rows, ssi)
        self.assertEqual(source, "SSI")
        rows, source = normalization.select_preferred_foreign_rows(
            [{"time": "2026-11-29", "foreign_net_value": 10}], fhsc, "2026-11-30",
        )
        self.assertIs(rows, fhsc)
        self.assertEqual(source, "FHSC")

    def test_shared_history_uses_legacy_raw_cache_only_when_ssi_is_short(self):
        primary = [
            {"date": f"2026-01-{day:02d}", "close": day}
            for day in range(1, 29)
        ]
        fallback = [{"date": "2025-12-31", "close": 1}]
        selected, metadata = normalization.select_ohlcv_history(
            primary, fallback, "2026-12-31", minimum_rows=20,
        )
        self.assertFalse(metadata["history_fallback_used"])
        self.assertNotIn("2025-12-31", {row["date"] for row in selected})
        selected, metadata = normalization.select_ohlcv_history(
            primary[:10], fallback, "2026-12-31", minimum_rows=20,
        )
        self.assertTrue(metadata["history_fallback_used"])
        self.assertIn("2025-12-31", {row["date"] for row in selected})
    def test_runtime_has_no_gen6_import_or_path(self):
        text = (ROOT / "scripts" / "ssi_raw_features.py").read_text(encoding="utf-8").lower()
        self.assertNotIn("vnstock6", text)
        self.assertNotIn("output/serving", text)

    def test_accumulated_ssi_history_uses_newest_release_and_ignores_future(self):
        with tempfile.TemporaryDirectory(dir=TEMP_ROOT) as temp:
            releases = Path(temp) / "releases"
            older = releases / "20261201T030000Z-11111111"
            current = releases / "20261202T030000Z-22222222"
            future = releases / "20261203T030000Z-33333333"
            for release, close in ((older, 10_000), (current, 20_000), (future, 30_000)):
                envelope = {
                    "schema_version": 1, "source": "SSI", "endpoint": "ohlcv", "symbol": "FPT",
                    "parameters": {}, "fetched_at": "2026-12-02T03:00:00+00:00",
                    "status": "success", "row_count": 1,
                    "rows": [{"time": "2026-12-01", "open": close, "high": close, "low": close, "close": close, "volume": 1}],
                    "error": None,
                }
                envelope["raw_sha256"] = raw.content_hash(envelope["rows"])
                index_envelope = dict(envelope, endpoint="index_ohlcv", symbol="VNINDEX")
                index_close = {older: 1640.0, current: 1649.74, future: 1659.55}[release]
                index_envelope["rows"] = [{"time": "2026-12-01", "open": index_close,
                    "high": index_close, "low": index_close, "close": index_close, "volume": 1}]
                index_envelope["raw_sha256"] = raw.content_hash(index_envelope["rows"])
                raw.write_jsonl(release / raw.ENDPOINTS["ohlcv"][1], [envelope])
                raw.write_jsonl(release / raw.ENDPOINTS["index_ohlcv"][1], [index_envelope])
                (release / "manifest.json").write_text("{}", encoding="utf-8")
            with patch.object(features, "verified_manifest", return_value={}):
                equity, index = features.load_ssi_market_history_through(current)
        self.assertEqual(equity["FPT"][0]["close"], 20)
        self.assertEqual(index[0]["close"], 1649.74)


    def test_direct_ssi_aliases_and_zero_debt_are_preserved(self):
        flow = features.flow_features(
            [{
                "time": "2026-12-02", "total_foreign_buy_value": 100,
                "total_foreign_sell_value": 70, "total_foreign_net_value": 30,
            }], [], [],
            [{
                "bid_price_1": 99, "bid_volume_1": 1_000,
                "ask_price_1": 101, "ask_volume_1": 200,
            }],
            [{
                "time": "2026-12-02", "total_buy_trade_volume": 800,
                "total_sell_trade_volume": 200, "total_buy_trade": 8,
                "total_sell_trade": 2,
            }],
            signal_date="2026-12-02", current_price=100,
        )
        self.assertEqual(flow["ff_intra_net"], 30)
        self.assertEqual(flow["depth_average_trade_size"], 100)
        balance = (
            statement("BS_TOTAL_ASSETS", [500, 520, 540, 560, 600])
            + statement("BS_EQUITY", [200, 210, 220, 230, 240])
            + statement("BS_TOTAL_LIABILITIES", [300, 310, 320, 330, 360])
            + statement("BS_TOTAL_BORROWINGS", [0, 0, 0, 0, 0])
        )
        result = features.fundamental_features(
            balance, statement("IS_NET_PROFIT_AFTER_TAX", [10, 11, 12, 13, 15]),
            [], "2026-11-25", "Technology",
        )
        self.assertEqual(result["ratio_debt_equity"], 0)

    def test_ssi_v3_buy_volume_and_value_do_not_masquerade_as_trade_count(self):
        flow = features.flow_features(
            [], [], [], [{"bid_price_1": 99, "bid_volume_1": 1000}],
            [{"time": "2026-12-02", "total_buy": 1000,
              "total_sell": 900, "total_trade_buy": 100_000,
              "total_trade_sell": 90_000}],
            signal_date="2026-12-02", current_price=100,
        )
        self.assertIsNone(flow["depth_average_trade_size"])
        self.assertIsNone(flow["depth_wall_score"])
        self.assertEqual(flow["depth_status"], "missing_trade_size")

    def test_placed_orders_use_the_sessions_before_this_one(self):
        # ADR-059. Twelve market sessions; every session: 100 buy orders for 2,000 shares, 100 sell
        # orders for 1,000 shares, 1,000 shares traded.
        days = [f"2026-12-{day:02d}" for day in (1, 2, 3, 4, 7, 8, 9, 10, 11, 14, 15, 16)]
        def session(day, **changes):
            return {"trading_date": day.replace("-", "/"), "total_buy": 100, "total_trade_buy": 2_000,
                    "total_sell": 100, "total_trade_sell": 1_000, "total_match": 1_000, **changes}
        def run(rows, today="2026-12-16"):
            return features.placed_order_features(rows, days, today)

        full = [session(day) for day in days]
        self.assertEqual(run(full), {"order_size_ratio_10": 2.0, "buy_demand_ratio_3": 2.0, "buy_demand_from": "2026-12-11",
                                     "placed_orders_as_of": "2026-12-15", "placed_orders_blank": None})
        # The session itself never counts, whether the provider still sends 0 or already sends totals.
        for today in (session("2026-12-16", total_buy=0, total_trade_buy=0, total_sell=0, total_trade_sell=0),
                      session("2026-12-16", total_trade_buy=90_000)):
            self.assertEqual(run([*full[:-1], today]), run(full))
        # Order size: geometric mean of the ten sessions before today.
        mixed = [session(day, total_trade_buy=500 if index % 2 else 2_000) for index, day in enumerate(days)]
        self.assertEqual(run(mixed)["order_size_ratio_10"], 1.0)
        self.assertEqual(run([session(days[0], total_trade_buy=9e9), *full[1:]])["order_size_ratio_10"], 2.0)
        # Nothing was traded: there is no demand to compare with.
        self.assertEqual([run([{**row, "total_match": 0} for row in full])[key] for key in ("buy_demand_ratio_3", "buy_demand_from")], [None, None])
        self.assertEqual(run([]), dict.fromkeys(features.PLACED_ORDER_FIELDS))

    def test_a_session_without_order_counts_is_passed_over(self):
        # ADR-079. Ten market sessions before today; the buyers ask for 1, 2, … 10 times the shares traded.
        days = [f"2026-12-{day:02d}" for day in (2, 3, 4, 7, 8, 9, 10, 11, 14, 15)]
        def run(*blank, **changes):
            """Without the counts of the sessions this many back (1 is the last one), as the provider sends them."""
            rows = [{"trading_date": day.replace("-", "/"), "total_buy": 100, "total_trade_buy": 1_000 * times, "total_sell": 100,
                     "total_trade_sell": 1_000, "total_match": 1_000, **changes} for times, day in enumerate(days, 1)]
            for back in blank:
                rows[-back].update(total_buy=0, total_sell=0, total_trade_buy=0, total_trade_sell=0)
            return features.placed_order_features(rows, [*days, "2026-12-16"], "2026-12-16")

        # One of the last three is blank: the other two carry the number. Two or three are blank: the last three counted ones.
        for blank, demand, since in (((), 9, 8), ((1,), 8.5, 8), ((2,), 9, 8), ((3,), 9.5, 8), ((4,), 9, 8),
                                     ((1, 2), 7, 6), ((1, 3), 22 / 3, 6), ((2, 3), 23 / 3, 6), ((1, 2, 3), 6, 5), ((2, 3, 4), 7, 5)):
            with self.subTest(blank=blank):
                result = run(*blank)
                counted = [times for times in range(1, 11) if 11 - times not in blank]
                self.assertEqual((result["buy_demand_ratio_3"], result["buy_demand_from"]), (round(demand, 6), days[since - 1]))
                self.assertAlmostEqual(result["order_size_ratio_10"], math.prod(counted) ** (1 / len(counted)), places=5)
                self.assertEqual(result["placed_orders_blank"], "+".join(days[-back] for back in sorted(blank, reverse=True)) or None)
                self.assertEqual(result["placed_orders_as_of"], days[counted[-1] - 1])
        # Both numbers need three counted sessions. With two, one of them alone would speak for the whole group.
        self.assertEqual((run(*range(4, 11))["order_size_ratio_10"], run(*range(4, 11))["buy_demand_ratio_3"]), (round(720 ** (1 / 3), 6), 9.0))
        few = run(*range(3, 11))
        self.assertEqual([few[key] for key in ("order_size_ratio_10", "buy_demand_ratio_3", "buy_demand_from", "placed_orders_as_of")], [None, None, None, days[-1]])
        # Counted, but the shares traded are not known: nothing to compare the demand with.
        unknown = run(total_match=None)
        self.assertEqual((unknown["buy_demand_ratio_3"], unknown["placed_orders_blank"]), (None, None))
        self.assertIsNotNone(unknown["order_size_ratio_10"])

    def test_the_chart_lists_add_up_to_the_numbers_that_are_scored(self):
        # ADR-078. Twelve market sessions with other numbers every day. The provider never sent the 2nd, had
        # not counted the orders of the 7th, and has nothing of the desks on the 11th.
        days = [f"2026-12-{day:02d}" for day in (1, 2, 3, 4, 7, 8, 9, 10, 11, 14, 15, 16)]
        today, calendar = days[-1], ["2026-11-27", *days]
        sent = [(index, day) for index, day in enumerate(days) if day != "2026-12-02"]
        stats = [{"trading_date": day.replace("-", "/"), "total_buy": 100 + index, "total_trade_buy": 2_000 + 90 * index,
                  "total_sell": 120 - index, "total_trade_sell": 1_500 + 70 * index, "total_match": 1_000 + 40 * index,
                  "total_match_value": 2_000_000_000} for index, day in sent]
        stats[3].update(total_buy=0, total_sell=0, total_trade_buy=0, total_trade_sell=0)
        foreign = [{"trading_date": day, "foreign_net_value": (index - 5) * 1e8} for index, day in sent]
        desks = [{"trading_date": day, "proprietary_net_value": (index - 6) * 1e9} for index, day in sent if day != "2026-12-11"]
        def notice(side, executed=None, start="2026-12-01", name="A"):
            return {"filer_name": name, "side": side, "execution": {"date": executed, "shares": 500 if executed else None},
                    "registration": {"start_date": start, "end_date": "2026-12-12", "shares": 900}}
        insider = {"status": "success", "rows": [
            notice("TRADE_BUY"), notice("TRADE_BUY", "2026-12-10"),                       # one deal: registered, then done
            notice("TRADE_BUY", "2026-12-10", name="B"), notice("TRADE_SELL", "2026-12-10", name="C"),
            notice("TRADE_SELL", start="2026-12-14", name="D"), notice("TRADE_BUY", "2026-06-01", start="2026-05-20", name="E"),
        ]}
        income = statement("IS_NET_PROFIT_AFTER_TAX", [100e9, 90e9, -30e9, 60e9, 125e9])
        flow = features.flow_features(foreign, desks, [], [], stats, [], signal_date=today, current_price=20)
        # The turnover of the session itself can be an estimate, so its share is taken from the row.
        row = {"symbol": "FPT", "signal_date": today, **flow, "ff_intra_ratio": .312345}
        series = features.chart_series(row, session_dates=calendar, session=stats, foreign=foreign, proprietary=desks, insider=insider, income=income)

        # Every market session since the first number, oldest first, so the ten before today are those of the score.
        sessions = {item["date"]: item for item in series["sessions"]}
        self.assertEqual(list(sessions), days)
        self.assertEqual(sessions["2026-12-02"], {"date": "2026-12-02"})
        self.assertNotIn("order_size_ratio", sessions[today])
        placed = features.placed_order_features(stats, calendar, today)
        sizes = [item["order_size_ratio"] for item in series["sessions"][-11:-1] if "order_size_ratio" in item]
        self.assertEqual(len(sizes), 8)
        self.assertAlmostEqual(math.exp(sum(map(math.log, sizes)) / len(sizes)), placed["order_size_ratio_10"], places=3)
        demand, matched = [item["buy_demand_ratio"] for item in series["sessions"][-4:-1]], [item["total_match"] for item in stats[-4:-1]]
        self.assertAlmostEqual(sum(a * b for a, b in zip(demand, matched)) / sum(matched), placed["buy_demand_ratio_3"], places=3)
        self.assertEqual([sessions[day]["foreign_net_share"] for day in (days[0], days[-2], today)], [-.25, .25, .3123])
        traded = [item["proprietary_net_bil"] for item in series["sessions"] if "proprietary_net_bil" in item]
        self.assertNotIn("proprietary_net_bil", sessions["2026-12-11"])
        self.assertAlmostEqual(sum(traded[-5:]) * 1e9, flow["proprietary_net_5d"])

        self.assertEqual(series["insider_deals"], [{"date": "2026-12-10", "buy": 2, "sell": 1}, {"date": "2026-12-14", "buy": 0, "sell": 1}])
        window = features.insider_window_features(insider, today)
        self.assertEqual((window["insider_90d_buy_count"], window["insider_90d_sell_count"]), (2, 2))
        quarters = series["profit_quarters"]
        self.assertEqual([item["quarter"] for item in quarters], ["2025-Q3", "2025-Q4", "2026-Q1", "2026-Q2", "2026-Q3"])
        self.assertEqual([item["net_profit_bil"] for item in quarters], [100, 90, -30, 60, 125])
        growth = features.fundamental_features([], income, [], today, "Technology")["growth_profit_yoy"]
        self.assertAlmostEqual(quarters[-1]["net_profit_bil"] / quarters[0]["net_profit_bil"] - 1, growth)

    def test_chart_lists_say_nothing_where_nothing_is_known_and_never_stop_a_run(self):
        day = "2026-12-16"
        row = {"symbol": "FPT", "signal_date": day, "ff_intra_ratio": None}
        nothing = {"session_dates": ["2026-12-15"], "session": [], "foreign": [], "proprietary": [], "insider": None, "income": []}
        empty = {"sessions": [{"date": day}], "insider_deals": [], "profit_quarters": []}
        self.assertEqual(features.chart_series(row, **nothing), empty)
        # The result of a later day is not known yet, and an insider file that failed is no deal.
        later = {"rows": [{"side": "TRADE_BUY", "execution": {"date": "2026-12-17", "shares": 5}, "registration": {}}]}
        for insider in ({"status": "success", **later}, {"status": "error", **later}):
            self.assertEqual(features.chart_series(row, **{**nothing, "insider": insider}), empty)
        chart = {"FPT": {"ohlc": []}, "VCB": {"ohlc": []}}
        log = io.StringIO()
        with contextlib.redirect_stdout(log):
            features.add_chart_series(chart, [row, {**row, "symbol": "VCB"}], {"FPT": nothing, "VCB": {**nothing, "session": [None]}})
        self.assertEqual(chart, {"FPT": {"ohlc": [], "series": empty}, "VCB": {"ohlc": []}})
        self.assertTrue(log.getvalue().startswith("::warning title=Chart thiếu số từng phiên ở lượt này::1 mã, "))
        self.assertEqual((log.getvalue().count("\n"), "VCB: AttributeError" in log.getvalue()), (1, True))

    def test_session_pressure_reads_the_tape_and_three_book_levels(self):
        tape = {"status": "success", "rows": [
            {"trading_date": "2026-12-15", "total_buy_trade_volume": 9, "total_sell_trade_volume": 1},
            {"trading_date": "2026-12-16", "total_buy_trade_volume": 300, "total_sell_trade_volume": 700},
        ]}
        def level(volume):
            return {"price": 10_000, "volume": volume}
        book = [{"bids": [level(100), level(200), level(300), level(9_999)], "asks": [level(150), level(50), level(200)]}]
        nothing = dict.fromkeys(features.SESSION_PRESSURE_FIELDS)
        self.assertEqual(features.session_pressure_features(tape, True, book, "2026-12-16"),
                         {**nothing, "active_buy_share": .3, "book_bid_share_3": .6})
        # A tape that failed the ADR-020 check is not read, and there may be no book at all.
        self.assertEqual(features.session_pressure_features(tape, False, [], "2026-12-16"), nothing)
        # At the ceiling nobody sells: an empty side is 0. An empty book is missing.
        self.assertEqual(features.session_pressure_features(None, False, [{"bids": [level(500)], "asks": []}], "2026-12-16")["book_bid_share_3"], 1.0)
        self.assertEqual(features.session_pressure_features(None, False, [{"bids": [], "asks": []}], "2026-12-16"), nothing)
        flat = [{"bid_vol_1": 10, "bid_volume_2": 20, "ask_volume_1": 10}]
        self.assertEqual(features.session_pressure_features(None, False, flat, "2026-12-16")["book_bid_share_3"], .75)

    def test_the_order_book_is_read_against_the_habit_of_the_stock(self):
        # ADR-064. The habit: buyers usually have 40% of the shares waiting, the largest level is
        # usually 200 shares to buy and 300 to sell; 10,000 shares are traded a day, so 100 is added.
        def level(volume):
            return {"price": 10_000, "volume": volume}
        usual = {"bid_share": .4, "bid_wall": 200.0, "ask_wall": 300.0, "sessions": 7}
        def run(bids, asks, usual_book=usual, usual_volume=10_000.0):
            book = [{"bids": [level(volume) for volume in bids], "asks": [level(volume) for volume in asks]}]
            result = features.session_pressure_features(None, False, book, "2026-12-16", usual_book, usual_volume)
            return {name: value for name, value in result.items() if name not in ("active_buy_share", "book_bid_share_3")}

        self.assertEqual(run([100, 500, 200], [100, 50, 50]), {
            "book_bid_share_usual": .4, "book_bid_share_gap": .4, "usual_book_sessions": 7,
            "bid_wall_vs_usual": 2.0, "ask_wall_vs_usual": .5,          # (500 + 100) / 300, (100 + 100) / 400
            "wall_balance": round(math.log(4), 6),
        })
        # The usual book is no news; nobody to sell at the ceiling is.
        self.assertEqual((run([200], [300])["book_bid_share_gap"], run([200], [300])["wall_balance"]), (0.0, 0.0))
        ceiling = run([200], [])
        self.assertEqual((ceiling["book_bid_share_gap"], ceiling["ask_wall_vs_usual"]), (.6, .25))
        # Without the usual volume the walls have no size, the share still has its habit. No habit: neither.
        self.assertEqual((run([200], [300], usual_volume=None)["book_bid_share_gap"], run([200], [300], usual_volume=None)["wall_balance"]), (0.0, None))
        self.assertEqual(set(run([200], [300], usual_book=None).values()), {None})

        # The habit itself: the median of the sessions, each of them the median of its runs.
        def book(bid, ask):
            return {"FPT": {"bids": [level(bid), level(bid / 2)], "asks": [level(ask)]}}
        sessions = [[book(100, 150), book(300, 150), book(200, 150)], [book(400, 600)], [book(100, 50)], [book(1_000, 1_000)]]
        habit = features.usual_order_books(sessions)["FPT"]
        self.assertEqual((habit["bid_wall"], habit["ask_wall"], habit["sessions"]), (300.0, 375.0, 4))      # 200, 400, 100, 1000 and 150, 600, 50, 1000
        self.assertAlmostEqual(habit["bid_share"], (300 / 450 + 1_500 / 2_500) / 2)                         # .667, .5, .75, .6
        # Three sessions, or a fourth in which its book was empty, are not a habit.
        self.assertEqual(features.usual_order_books(sessions[:3]), {})
        self.assertEqual(features.usual_order_books([*sessions[:3], [{"FPT": {"bids": [], "asks": []}}]]), {})
        self.assertEqual(features.usual_order_books([]), {})

    def test_the_usual_volume_counts_the_market_sessions_before_this_one(self):
        # ADR-064. 130 market sessions; 1,000 shares a day, then 500 in the last 20 before today.
        days = [(date(2026, 6, 1) + timedelta(days=index)).isoformat() for index in range(131)]
        today = days[-1]
        def bar(day, volume):
            return {"date": day, "volume": volume}
        rows = [bar(day, 500 if index >= 110 else 1_000) for index, day in enumerate(days[:-1])] + [bar(today, 9_000_000)]
        def run(rows, shares=100_000):
            return features.prior_volume_features(rows, days, shares, today)

        result = run(rows)
        self.assertEqual((result["volume_20d_prior"], result["volume_120d_prior"]), (500.0, 916.67))      # today never counts
        self.assertEqual((result["share_turnover_20"], result["volume_ratio_20_120"]), (.5, round(500 / 916.67, 6)))
        # A session without a bar is a gap, an older one does not take its place: 16 of 20 and 60 of 120 are enough.
        self.assertEqual(run([row for row in rows if row["date"] not in days[110:114]])["volume_20d_prior"], 500.0)
        gaps = run([row for row in rows if row["date"] not in days[110:115]])
        self.assertEqual((gaps["volume_20d_prior"], gaps["share_turnover_20"], gaps["volume_ratio_20_120"]), (None,) * 3)
        self.assertEqual(gaps["volume_120d_prior"], round((100 * 1_000 + 15 * 500) / 115, 2))
        self.assertIsNotNone(run(rows[70:])["volume_120d_prior"])
        self.assertIsNone(run(rows[71:])["volume_120d_prior"])
        # The number of listed shares is unknown: no turnover, the rest stays. No bars: nothing.
        self.assertEqual((run(rows, None)["share_turnover_20"], run(rows, None)["volume_20d_prior"]), (None, 500.0))
        self.assertEqual(run([]), dict.fromkeys(features.PRIOR_VOLUME_FIELDS))
        self.assertEqual([features._gap_pct(price, line) for price, line in ((105, 100), (95, 100), (100, 100), (None, 100), (100, None), (100, 0))],
                         [5.0, -5.0, 0.0, None, None, None])

    def test_the_fall_over_60_sessions_of_a_symbol_and_of_the_index(self):
        # ADR-060. The session itself is one of the 60; an older high no longer counts.
        self.assertEqual(features.fall_from_high([200.0, *[100.0] * 59, 90.0])[0], 100.0)
        self.assertAlmostEqual(features.fall_from_high([200.0, *[100.0] * 59, 90.0])[1], -10.0)
        self.assertAlmostEqual(features.fall_from_high([200.0, *[100.0] * 58, 90.0])[1], -55.0)
        self.assertEqual(features.fall_from_high([float(value) for value in range(1, 101)]), (100.0, 0.0))
        self.assertEqual(features.fall_from_high([50.0] * 19), (None, None))
        self.assertEqual(features.fall_from_high([50.0] * 20), (50.0, 0.0))

        def bars(closes):
            start = date(2026, 9, 1)
            return [{"time": (start + timedelta(days=index)).isoformat(), "open": close, "high": close, "low": close, "close": close,
                     "volume": 1_000} for index, close in enumerate(closes)]
        def technical(closes):
            rows = bars(closes)
            return features.technical_features(rows, None, rows[-1]["time"])
        fallen = technical([100.0, *[125.0] * 59, 80.0])
        self.assertAlmostEqual(fallen["return_60d"], -20.0)
        self.assertAlmostEqual(fallen["drawdown_60d_pct"], -36.0)
        short = technical([125.0] * 59 + [80.0])             # 60 closes: 59 sessions of change
        self.assertIsNone(short["return_60d"])
        self.assertAlmostEqual(short["drawdown_60d_pct"], -36.0)

        # The index of the session before: its own bar of today, even a crash, does not count yet.
        index = bars([1000.0] * 30 + [900.0, 500.0])
        context, _ = features.prior_index_context(index, index[-1]["time"])
        self.assertEqual((context["vnindex_as_of"], context["vnindex_high_60d"]), (index[-2]["time"], 1000.0))
        self.assertAlmostEqual(context["vnindex_drawdown_60d_pct"], -10.0)
        empty, _ = features.prior_index_context([], "2026-12-25")
        self.assertEqual((empty["vnindex_high_60d"], empty["vnindex_drawdown_60d_pct"]), (None, None))

    def test_age_of_the_proprietary_trades_in_market_sessions(self):
        # Friday 18, then Monday 21 to Friday 25 December: a weekend is no session.
        sessions = [f"2026-12-{day}" for day in (17, 18, 21, 22, 23, 24, 25)]
        def age(*days, today="2026-12-25", value=1):
            return features.proprietary_age([{"time": day, "net_value": value} for day in days], sessions, today)
        self.assertEqual([age("2026-12-25"), age("2026-12-17", "2026-12-24"), age("2026-12-23"), age("2026/12/22")], [0, 1, 2, 3])
        self.assertEqual(age("2026-12-18", today="2026-12-21"), 1)
        # A run before the index has a bar of today counts the same.
        self.assertEqual(features.proprietary_age([{"time": "2026-12-24", "net_value": 1}], sessions[:-1], "2026-12-25"), 1)
        # Rows without a value, or dated after the session, say nothing.
        self.assertIsNone(age("2026-12-24", value=None))
        self.assertIsNone(age("2026-12-26"))
        self.assertEqual(features.proprietary_age([{"time": "2026-12-23", "net_value": 1}, {"time": "2026-12-24", "net_value": None}],
                                                  sessions, "2026-12-25"), 2)
        self.assertIsNone(features.proprietary_age([], sessions, "2026-12-25"))

    def test_quality_ratios_come_from_the_statements_as_library_only_fields(self):
        balance = (statement("BS_TOTAL_ASSETS", [500, 520, 540, 560, 600]) + statement("BS_EQUITY", [200, 210, 220, 230, 240]))
        income = statement("IS_NET_REVENUE", [100, 110, 120, 130, 125])
        fields = {"bank_nim", "dso_days", "cash_cycle_days"}
        for industry in ("Technology", "Ngân hàng"):
            result = features.fundamental_features(balance, income, [], "2026-11-25", industry)
            self.assertEqual(set(result["shadow_statements"]), fields)
            self.assertFalse(fields & set(result))
        self.assertEqual(features.exchange_map_from_reference([{"symbol": "fpt", "board": "hose"}, {"ticker": "SHS", "exchange": "HNX"}, {"code": "ABC"}]),
                         {"FPT": "HOSE", "SHS": "HNX", "ABC": None})

    def test_order_book_reused_from_earlier_release_is_labelled_cache(self):
        # A daily release has no order-book file; the reader then resolves the
        # book from the latest release of the same session. Gen 6 labels that
        # book FHSC_RAW_SESSION_CACHE and SSI must not call it a fresh read.
        cached = {"symbol": "SJS", "resolved_from_release_id": "20261221T144319Z-6ce946b9"}
        own = {"symbol": "SJS"}
        self.assertEqual(features.order_book_source_label(cached, "FHSC"), "FHSC_RAW_SESSION_CACHE")
        self.assertEqual(features.order_book_source_label(own, "FHSC"), "FHSC")
        self.assertIsNone(features.order_book_source_label(cached, None))
        self.assertIsNone(features.order_book_source_label(None, None))


if __name__ == "__main__":
    unittest.main()
