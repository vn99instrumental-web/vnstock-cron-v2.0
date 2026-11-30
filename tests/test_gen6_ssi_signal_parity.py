from __future__ import annotations

import json
import unittest
from pathlib import Path

from scripts import ssi_independent_pipeline as ssi
from scripts.ssi_raw_features import flow_features, industry_map_from_reference, prior_index_context
from scripts.vnstock6_market_factors import foreign_score, insider_score, proprietary_score
from scripts.vnstock6_v4_scoring import factor_values as gen6_factors
from scripts.vnstock6_v4_scoring import score_profile as gen6_score
from scripts.vnstock6_v4_scoring import signal_values as gen6_signals


ROOT = Path(__file__).resolve().parents[1]


class Gen6SsiSignalParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = json.loads((ROOT / "config" / "ssi_independent.json").read_text(encoding="utf-8"))

    def fixture(self):
        dates = [f"2026-11-{day:02d}" for day in range(18, 28)]
        foreign = [
            {"date": day, "foreign_buy_value": 2_000_000_000, "foreign_sell_value": 1_000_000_000, "foreign_net_value": 1_000_000_000}
            for day in dates
        ]
        proprietary = [
            {"date": day, "net_value": 100_000_000 if index < 5 else 2_000_000_000}
            for index, day in enumerate(dates)
        ]
        insider = [
            {"date": "2026-11-27", "transaction_type": value}
            for value in ("buy", "buy", "buy", "buy", "sell", "unclassified")
        ]
        order_book = [{
            "bid_price_1": 99.5, "bid_volume_1": 25_000,
            "bid_price_2": 98.5, "bid_volume_2": 10_000,
            "bid_price_3": 95.0, "bid_volume_3": 100_000,
            "ask_price_1": 100.5, "ask_volume_1": 4_000,
            "ask_price_2": 101.5, "ask_volume_2": 3_000,
            "ask_price_3": 105.0, "ask_volume_3": 100_000,
        }]
        session = [{
            "date": "2026-11-27", "total_buy_trade_volume": 5_000,
            "total_sell_trade_volume": 5_000, "total_buy_trade": 50,
            "total_sell_trade": 50, "total_value": 100_000_000_000,
        }]
        flow = flow_features(
            foreign, proprietary, insider, order_book, session,
            signal_date="2026-11-27", current_price=100,
        )
        row = {
            "symbol": "FPT", "signal_date": "2026-11-27", "snap_time": "15:00",
            "snapshot_at": "2026-11-27T15:00:00+07:00", "market_observed_at": "2026-11-27T15:00:00+07:00",
            "market_source": "SSI", "fundamental_source": "FHSC", "ohlcv_as_of": "2026-11-27",
            "raw_release_id": "20261129T001625Z-5435e39f", "feature_version": "ssi-raw-features-1.2.0",
            "price": 100, "entry": 100, "willr_14": -85, "bb_position": .1,
            "price_vs_ema200_pct": -5, "relative_return_20d": -3, "position_52w": .1,
            "adx": 27, "supertrend": 95, "vol_ma_ratio": 1.8, "of_vol_spike_pct": 30,
            "ratio_roe": .23, "ratio_roa": .11, "ratio_gross_margin": .35,
            "ratio_net_margin": .17, "ratio_current": 1.8, "ratio_debt_equity": .5,
            "growth_revenue_yoy": .2, "growth_profit_yoy": .3,
            "cash_flow_operating": 10, "cash_flow_quality": 1.2,
            "vnindex_close": 1200, "vnindex_ema20": 1150, "vnindex_ema50": 1100,
            "vnindex_ema200": 1000, "vnindex_return_20d": 5,
            "fundamental_metrics": {"industry": "Technology"},
            **flow,
        }
        foreign_value, _ = foreign_score(foreign)
        proprietary_value, _ = proprietary_score(proprietary)
        insider_value, _ = insider_score(insider)
        market = {
            "s_ff_net": foreign_value, "s_prop_5d": proprietary_value,
            "s_insider": insider_value, "insider_deal_status": "available",
            "raw": {"order_book": order_book, "average_trade_size": 100},
        }
        fundamental_value = ((1 + 1 + .8 + .8 + .8 + (1 / 1.5)) / 6)
        fundamental = {
            "fundamental": fundamental_value, "growth": .9,
            "cash_flow_score": 10, "growth_revenue_yoy": .2, "growth_profit_yoy": .3,
        }
        indicators = {
            "willr_14": -85, "bb_position": .1, "price_vs_ema200_pct": -5,
            "relative_return_20d": -3, "position_52w": .1, "adx": 27,
            "supertrend": 95, "entry": 100, "vol_ma_ratio": 1.8,
            "of_vol_spike_pct": 30,
        }
        return row, indicators, fundamental, market

    def test_all_17_signals_factors_scores_and_decision_match(self):
        row, indicators, fundamental, market = self.fixture()
        ssi_values = ssi.independent_signals(row, "UPTREND")
        gen6_values = gen6_signals(indicators, fundamental, "UPTREND", market, "15:00")
        normalized_gen6 = {key.removeprefix("s_"): value for key, value in gen6_values.items()}
        self.assertEqual(set(ssi_values), set(ssi.SIGNAL_SPANS))
        self.assertEqual(ssi_values, normalized_gen6)
        self.assertEqual(ssi_values, {
            "willr_mr": 6.0, "bb_mr": 5.0, "overext_ema": 1.5, "rs_reversal": 1.2,
            "deep_dd": 4.0, "dist_52w": 0.0, "trend_st": 4.0, "vol_ratio_h": 3.0,
            "ff_net": 4.0, "of_phasefix": 2.0, "prop_5d": 3.0, "insider": 2.0,
            "depth_wall": 2.0, "fund_core": 6.7556, "cf_core": 3,
            "growth_core": 4.5, "mkt_context": 2.0,
        })
        for ssi_version, gen6_version in (
            ("ssi-v4.17-independent", "v6.4.17"),
            ("ssi-v4.18-independent", "v6.4.18"),
            ("ssi-v4.19-shadow-independent", "v6.4.19-shadow"),
        ):
            with self.subTest(version=ssi_version):
                extras = self.config["profiles"][ssi_version]["extras"]
                ssi_trade = ssi.factor_values(ssi_values, "trade", include_extras=extras)
                ssi_hold = ssi.factor_values(ssi_values, "hold", include_extras=extras)
                gen_trade = gen6_factors(gen6_values, extras, "trade")
                gen_hold = gen6_factors(gen6_values, extras, "hold")
                self.assertEqual(ssi_trade, gen_trade)
                self.assertEqual(ssi_hold, gen_hold)
                ssi_row = ssi.score_row(row, self.config, ssi_version)
                gen_row = gen6_score(gen6_version, gen_trade, "UPTREND", gen_hold)
                self.assertEqual(ssi_row["score_trade"], gen_row["score_trade"])
                self.assertEqual(ssi_row["score_hold"], gen_row["score_hold"])
                self.assertEqual(ssi_row["decision"], gen_row["decision"])

    def test_missing_phase_is_neutral_in_both_calculators(self):
        row, indicators, fundamental, market = self.fixture()
        row["of_vol_spike_pct"] = None
        indicators["of_vol_spike_pct"] = None
        self.assertEqual(ssi.independent_signals(row, "UPTREND")["of_phasefix"], 0.0)
        self.assertEqual(gen6_signals(indicators, fundamental, "UPTREND", market, "15:00")["s_of_phasefix"], 0.0)

    def test_icb_name_and_prior_vnindex_close_contract(self):
        mapped = industry_map_from_reference([{"symbol": "SSI", "icb_name": "Chứng khoán"}])
        self.assertEqual(mapped, {"SSI": "Chứng khoán"})
        self.assertIsNone(ssi._cashflow_signal({
            "fundamental_metrics": {"industry": mapped["SSI"]},
            "cash_flow_operating": 10, "cash_flow_quality": 1.2,
        }))
        rows = [
            {"date": f"2026-10-{day:02d}", "open": day, "high": day, "low": day, "close": day, "volume": 1}
            for day in range(1, 29)
        ] + [
            {"date": "2026-10-28", "open": 28, "high": 28, "low": 28, "close": 28, "volume": 1},
            {"date": "2026-10-29", "open": 99, "high": 99, "low": 99, "close": 99, "volume": 1},
        ]
        context, _ = prior_index_context(rows, "2026-10-29")
        self.assertEqual(context["vnindex_as_of"], "2026-10-28")
        self.assertEqual(context["vnindex_close"], 28)

    def test_ssi_default_profile_is_419(self):
        self.assertEqual(self.config["version"], "ssi-v4.19-shadow-independent")


if __name__ == "__main__":
    unittest.main()
