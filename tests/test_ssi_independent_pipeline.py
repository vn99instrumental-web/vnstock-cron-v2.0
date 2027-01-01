from __future__ import annotations

import contextlib
import copy
import importlib.util
import io
import json
import math
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from scripts import rescore_ssi_historical_release as rescore
from scripts import ssi_intraday_snapshot_backfill as intraday_backfill
from scripts import ssi_v5_scoring as v5


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("ssi_independent_pipeline", ROOT / "scripts" / "ssi_independent_pipeline.py")
assert SPEC and SPEC.loader
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)

EXPECTED_SIGNAL_KEYS = {
    "willr_mr", "bb_mr", "overext_ema", "rs_reversal", "deep_dd", "dist_52w",
    "trend_st", "vol_ratio_h", "ff_net", "of_phasefix", "prop_5d", "insider",
    "depth_wall", "fund_core", "cf_core", "growth_core", "mkt_context",
}
EXPECTED_PROFILE_SPEC = {
    "ssi-v4.17-independent": {
        "weights": {"mean_reversion": .27, "breakout": .1307, "flow": .2724,
                    "fundamental": .2179, "growth": .109, "context": 0.0},
        "extras": True,
    },
    "ssi-v4.18-independent": {
        "weights": {"mean_reversion": .50, "breakout": .05, "flow": .15,
                    "fundamental": .20, "growth": .10, "context": 0.0},
        "extras": True,
    },
    "ssi-v4.19-shadow-independent": {
        "weights": {"mean_reversion": .05, "breakout": .15, "flow": .20,
                    "fundamental": .25, "growth": .35, "context": 0.0},
        "extras": False,
    },
}


V5 = "ssi-v5.0-shadow-independent"
V5_PROFILE = {
    "scorer": "v5", "stage": "shadow", "reference_profile": "none",
    "weights": {"risk": .14, "value": .12, "trend": .13, "earnings": .06, "quality": .04, "position": .08, "orders": .17,
                "liquidity": .09, "proprietary": .04, "insider": .03, "session": .10},
    "score_scale": 1.2,
    "market_fall": {"from_pct": 5, "full_pct": 10, "max_weight": .20},
    "trade_plan": {"wait_atr": .5, "market_down_pct": 8, "stop_atr": 3, "tp1_atr": 5, "tp2_atr": 8, "max_sessions": 20},
    "extras": False,
}
PUBLISHED = list(reversed(EXPECTED_PROFILE_SPEC))


def production_config():
    return json.loads((ROOT / "config" / "ssi_independent.json").read_text(encoding="utf-8"))


def config_with_trial():
    """The production config with the trial in it. Removing the trial's entry from the config is
    how production switches it off (ADR-058); its scorer stays tested, and that run is not blocked."""
    config = production_config()
    if V5 not in config["profiles"]:
        config["profiles"][V5] = copy.deepcopy(V5_PROFILE)
        config["scoring_versions"].append(V5)
    return config


class SsiIndependentPipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = production_config()

    def sample(self):
        return {
            "symbol": "FPT", "signal_date": "2026-11-23", "snap_time": "15:30",
            "snapshot_at": "2026-11-23T15:30:00+07:00", "market_source": "SSI", "fundamental_source": "FHSC",
            "raw_release_id": "20261123T083000Z-deadbeef", "feature_version": "ssi-raw-features-1.1.0",
            "ohlcv_as_of": "2026-11-23",
            "price": 100, "willr_14": -85, "bb_position": .1, "price_vs_ema200_pct": -5,
            "relative_return_20d": -3, "position_52w": .1, "adx": 27, "supertrend": 95,
            "vol_ma_ratio": 1.8, "of_vol_spike_pct": 30, "adtv_20d_bil": 100,
            "foreign_net_5d": 60_000_000_000, "foreign_net_20d": 100_000_000_000,
            "foreign_buy_5d": 120_000_000_000, "foreign_sell_5d": 60_000_000_000,
            "proprietary_net_5d": 6_000_000_000, "proprietary_net_20d": 10_000_000_000,
            "proprietary_net_prev_5d": 1_000_000_000, "proprietary_usable_rows": 10,
            "insider_buy_count": 4, "insider_sell_count": 1, "insider_unclassified_count": 0,
            "depth_bid_multiple": 120, "depth_ask_multiple": 20,
            "ratio_roe": .25, "ratio_roa": .12, "ratio_gross_margin": .4,
            "ratio_net_margin": .2, "ratio_current": 2, "ratio_debt_equity": .5,
            "growth_revenue_yoy": .2, "growth_profit_yoy": .3,
            "cash_flow_operating": 10, "cash_flow_quality": 1.2,
            "vnindex_close": 1200, "vnindex_ema20": 1150, "vnindex_ema50": 1100,
            "vnindex_ema200": 1000, "vnindex_return_20d": 5,
            "fundamental_metrics": {"industry": "Technology"},
        }

    def test_does_not_consume_gen6_scores_or_signals(self):
        first = self.sample()
        second = copy.deepcopy(first)
        for key in module.SIGNAL_SPANS:
            second[f"s_{key}"] = -999
        second.update({"score_trade": -999, "score_hold": -999, "decision": "STRONG SELL"})
        self.assertEqual(module.score_row(first, self.config), module.score_row(second, self.config))

    def test_missing_optional_flow_is_excluded_not_zero_filled(self):
        row = self.sample()
        for key in ("insider_buy_count", "insider_sell_count", "depth_bid_multiple", "depth_ask_multiple"):
            row[key] = None
        scored = module.score_row(row, self.config)
        self.assertEqual(scored["signal_coverage"], 15)
        self.assertEqual(set(scored["missing_signals"]), {"insider", "depth_wall"})
        self.assertIsInstance(scored["score_trade"], float)

    def test_buy_metrics_use_only_matured_ssi_history(self):
        rows = [
            {"symbol": "FPT", "signal_date": "2026-12-08", "snap_time": "14:25", "decision": "BUY",
             "confidence": "HIGH", "score_trade": 70, "ret_5d": 4, "ret_10d": None},
            {"symbol": "FPT", "signal_date": "2026-12-09", "snap_time": "14:25", "decision": "BUY",
             "confidence": "HIGH", "score_trade": 60, "ret_5d": None, "ret_10d": None},
            {"symbol": "FPT", "signal_date": "2026-12-10", "snap_time": "14:25", "decision": "BUY",
             "confidence": "HIGH", "score_trade": 80, "ret_5d": -2, "ret_10d": None},
        ]
        # ADR-033: the expectancy rule is the neutral analysis module's, shared with Gen 6.
        from scripts.signal_outcome_analysis import buy_expectancy
        self.assertEqual(buy_expectancy(rows)[0]["n"], 2)
        self.assertEqual(buy_expectancy(rows)[0]["avg_ret_5d"], 1)
        self.assertEqual(module.buy_robustness(rows, "2026-12-10")[0]["buy_days_15d"], 3)
        latest = [{"symbol": "FPT", "indicator_evidence": {"industry": "Technology"}}]
        self.assertEqual(module.industry_ic(rows, latest)["Technology"]["n"], 2)

    def test_outcomes_use_same_adjusted_ssi_close_basis_and_require_base_bar(self):
        rows = [{"symbol": "SJS", "signal_date": "2026-12-01", "price": 53.3},
                {"symbol": "SJS", "signal_date": "2026-11-30", "price": 53.5}]
        prices = [{"date": "2026-12-01", "close": 34.03738}] + [
            {"date": f"2026-12-{day:02d}", "close": close}
            for day, close in ((2, 33.01562), (3, 32.5686), (4, 32.5), (7, 32.0), (8, 31.9))
        ]
        module.attach_outcomes(rows, {"SJS": prices})
        self.assertEqual(rows[0]["outcome_base_close"], 34.03738)
        self.assertEqual(rows[0]["ret_5d"], round((31.9 / 34.03738 - 1) * 100, 4))
        self.assertIsNone(rows[1]["outcome_base_close"])
        self.assertIsNone(rows[1]["ret_5d"])

    def test_missing_phase_input_matches_gen6_neutral_zero(self):
        row = self.sample()
        row["of_vol_spike_pct"] = None
        scored = module.score_row(row, self.config)
        self.assertEqual(scored["signals"]["of_phasefix"], 0.0)
        self.assertNotIn("of_phasefix", scored["missing_signals"])

    def test_financial_cashflow_seed_is_scored_but_unseeded_financial_is_not(self):
        row = self.sample()
        row["fundamental_metrics"] = {"industry": "Bank"}
        self.assertIsNone(module.independent_signals(row, "UPTREND")["cf_core"])

        row.update({
            "cash_flow_scoring_eligible": True,
            "cash_flow_source": "SSI_BCTC_HISTORY_BOOTSTRAP",
            "cash_flow_bootstrap_used": True,
        })
        self.assertEqual(module.independent_signals(row, "UPTREND")["cf_core"], 3)

    def test_indicator_evidence_contract_is_preserved(self):
        scored = module.score_row(self.sample(), self.config)
        self.assertEqual(set(scored["indicator_evidence"]), set(module.INDICATOR_EVIDENCE_FIELDS) | {"industry"})
        self.assertEqual(scored["indicator_evidence"]["ratio_roe"], .25)
        self.assertEqual(scored["indicator_evidence"]["willr_14"], -85)
        self.assertEqual(scored["indicator_evidence"]["industry"], "Technology")

    def test_signal_contract_matches_gen6_v418(self):
        self.assertEqual(set(module.SIGNAL_SPANS), EXPECTED_SIGNAL_KEYS)

    def test_all_ssi_profiles_match_gen6_profile_spec_without_runtime_import(self):
        trials = [V5] if V5 in self.config["profiles"] else []
        self.assertEqual(self.config["scoring_versions"], [
            "ssi-v4.19-shadow-independent",
            "ssi-v4.18-independent",
            "ssi-v4.17-independent",
            *trials,
        ])
        self.assertEqual([self.config["profiles"][version] for version in trials], [V5_PROFILE] * len(trials))
        for ssi_version, expected in EXPECTED_PROFILE_SPEC.items():
            with self.subTest(ssi_version=ssi_version):
                self.assertEqual(self.config["profiles"][ssi_version]["weights"], expected["weights"])
                self.assertEqual(self.config["profiles"][ssi_version]["extras"], expected["extras"])

    def test_v419_shadow_excludes_extras_like_reference_profile(self):
        row = self.sample()
        v418 = module.score_row(row, self.config, "ssi-v4.18-independent")
        v419 = module.score_row(row, self.config, "ssi-v4.19-shadow-independent")
        self.assertNotEqual(v418["factors"]["breakout"], v419["factors"]["breakout"])
        self.assertEqual(v419["factors"], module.factor_values(v419["signals"], "trade", include_extras=False))
        self.assertNotEqual(v418["factors"]["flow"], v419["factors"]["flow"])
        self.assertEqual(v419["confluence_bonus"], 0)
        self.assertFalse(v419["profile_extras"])
        self.assertEqual(v419["reference_profile"], "v6.4.19-shadow")

    def test_versions_share_features_but_have_distinct_score_identity(self):
        rows = [module.score_row(self.sample(), self.config, version) for version in self.config["scoring_versions"]]
        self.assertEqual(len({row["pred_id"] for row in rows}), len(self.config["scoring_versions"]))
        self.assertEqual({row["raw_release_id"] for row in rows}, {"20261123T083000Z-deadbeef"})
        self.assertTrue(all(row["source_provenance"]["gen6_dependencies"] == [] for row in rows))
    def test_non_trading_signal_date_is_rejected(self):
        row = self.sample()
        row["signal_date"] = "2026-11-24"
        with self.assertRaisesRegex(ValueError, "MATCH_OHLCV_SESSION"):
            module.score_row(row, self.config)

    def test_wrong_source_is_rejected(self):
        row = self.sample()
        row["market_source"] = "VCI"
        with self.assertRaisesRegex(ValueError, "MARKET_SOURCE"):
            module.score_row(row, self.config)

    def test_scored_row_declares_shared_raw_standalone_provenance(self):
        scored = module.score_row(self.sample(), self.config)
        provenance = scored["source_provenance"]
        self.assertEqual(provenance["input_layer"], "ssi_independent_raw")
        self.assertEqual(provenance["bctc_engine"], "ssi")
        self.assertTrue(provenance["standalone"])
        self.assertEqual(provenance["gen6_dependencies"], [])
        self.assertEqual(scored["raw_release_id"], "20261123T083000Z-deadbeef")


    def test_exact_retry_calculates_only_requested_release(self):
        release_id = "20261127T083000Z-deadbeef"
        exact_latest = {"symbol": "FPT", "signal_date": "2026-11-27", "raw_release_id": release_id}
        with patch.object(Path, "is_dir", return_value=True), patch.object(
            module, "build_feature_rows", return_value=({}, [exact_latest])
        ) as build_features:
            selected = module.load_input_rows(self.config, release_id)
        self.assertEqual(selected, [exact_latest])
        self.assertEqual(build_features.call_count, 1)
        self.assertEqual(build_features.call_args.args[0].name, release_id)

    def test_exact_retry_rejects_unknown_release(self):
        with self.assertRaisesRegex(RuntimeError, "SSI_RAW_RELEASE_NOT_FOUND:missing"):
            module.load_input_rows(self.config, "missing")

    def test_stored_history_is_reused_without_recalculating_raw(self):
        older = {"symbol": "FPT", "signal_date": "2026-11-26", "score_trade": 60}
        same_day = {"symbol": "VCB", "signal_date": "2026-11-27", "score_trade": 70}
        paths = [Path("2026-11-26.jsonl"), Path("2026-11-27.jsonl")]
        payloads = [json.dumps(older) + "\n", json.dumps(same_day) + "\n"]
        with patch.object(module, "SSI_HISTORY", Path("history")), patch.object(
            Path, "exists", return_value=True
        ), patch.object(Path, "glob", return_value=paths), patch.object(
            Path, "read_text", side_effect=payloads
        ):
            selected = module.load_stored_scored_history("2026-11-27")
        self.assertEqual(selected, [older])


class SsiV5Tests(unittest.TestCase):
    """ADR-058 to ADR-060, ADR-064: the v5 scorer on its own, and beside the published profiles."""

    # Weighted mean of the groups of ``sample`` without the fall group: 120 times this is the base score.
    WEIGHTED_SUM = .3715

    @classmethod
    def setUpClass(cls):
        cls.config = config_with_trial()
        cls.profile = cls.config["profiles"][V5]
        cls.weights = cls.profile["weights"]

    def sample(self, **overrides):
        """Inputs whose parts can be checked by hand: every line gives +-0.4, 0.5 or 0.6.

        The two ratios of placed orders sit half-way between 0 and +1 on a log scale. The four
        fields of ``market_inputs`` are given, as ``score_rows`` would add them."""
        shadow = {"zero_return_ratio_252": .10, "choppiness_14": 43.0, "squeeze_on": 1.0, "linreg_r2_20": .60,
                  "floor_hit_ratio_120": 0.0, "up_ratio_252": .475, "hurst_rs_126": .37,
                  "bank_nim": None, "dso_days": 40.0, "cash_cycle_days": 60.0}
        shadow.update(overrides.pop("shadow_features", {}))
        return {
            **SsiIndependentPipelineTests.sample(None), "idio_vol_60": 1.4, "pe_ttm": 10.0, "pb": 1.2, "adx": 30.0,
            "growth_profit_yoy": .10, "position_52w": .85,
            "order_size_ratio_10": math.sqrt(.78 * 1.05), "buy_demand_ratio_3": math.sqrt(1.75 * 2.2),
            "placed_orders_as_of": "2026-11-20", "ff_intra_ratio": .06, "active_buy_share": .60, "supertrend_gap_pct": 5.0,
            "volume_ratio_20_120": .9 * 1.6 ** .4, "share_turnover_20": .1, "insider_90d_net_count": -1,
            "book_bid_share_3": .35, "book_bid_share_gap": -.15, "wall_balance": -.6,
            "proprietary_age_sessions": 1, "exchange": "HOSE", "atr_14": 4.0,
            "vnindex_as_of": "2026-11-20", "vnindex_high_60d": 1300.0, "vnindex_drawdown_60d_pct": -7.0,
            "return_60d": -20.0, "drawdown_60d_pct": -22.0,
            "quality_peer_rank": .5, "return_60d_gap": 7.5, "drawdown_60d_gap": 4.8, "share_turnover_vs_median": .25 ** .6,
            "shadow_features": shadow, **overrides,
        }

    def test_score_by_hand(self):
        row = module.score_row(self.sample(), self.config, V5)
        self.assertEqual(row["signals"], {
            "low_vol": 2.0,          # (1.7 - 1.4) / 0.6 = 0.5 of 4 points
            "zero_return": 2.0,      # (0.10 - 0.08) / 0.04 = 0.5 of 4
            "floor_hits": .5,        # no close at the floor in 120 sessions = 0.5 of 1
            "up_days": -.5,          # (0.45 - 0.475) / 0.05 = -0.5 of 1
            "earnings_yield": 3.0,   # (1/10 - 0.07) / 0.05 = 0.6 of 5
            "pb_value": 1.5,         # (1.8 - 1.2) / 1.2 = 0.5 of 3
            "adx_level": 2.0,        # (30 - 24) / 12 = 0.5 of 4
            "choppiness": 1.0,       # (48 - 43) / 10 = 0.5 of 2
            "squeeze": -2.0,         # squeeze on = -1 of 2
            "linreg_fit": 1.0,       # (0.60 - 0.45) / 0.3 = 0.5 of 2
            "hurst": -1.0,           # (0.37 - 0.43) / 0.12 = -0.5 of 2
            "supertrend_side": 2.0,  # 5% above the line = +1 of 2
            "profit_growth": 2.0,    # 0.10 / 0.25 = 0.4 of 5
            "quality_rank": 2.0,     # three quarters of the peers are worse = 0.5 of 4
            "pos_52w": 2.0,          # 0.80 to 0.95 of the range = 0.5 of 4
            "order_size": 2.5,       # half-way from 0.78 to 1.05 on a log scale = 0.5 of 5
            "buy_demand": 1.5,       # half-way from 1.75 to 2.2 on a log scale = 0.5 of 3
            "share_turnover": 1.8,   # 0.44 times the median, six tenths of the way to a quarter = 0.6 of 3
            "volume_dry": -1.2,      # 1.09 times its long-run volume = -0.4 of 3
            "prop_5d": 3.0,          # bought for 6 billion, more than the 5 sessions before: the top step
            "insider_net": -1.0,     # one deal to sell more than to buy = -0.5 of 2
            "foreign_session": 1.2,  # 0.06 / 0.15 = 0.4 of 3
            "active_buy": 1.0,       # (0.60 - 0.5) / 0.2 = 0.5 of 2
            "book_balance": -.5,     # 15 points fewer buyers than usual / 30 = -0.5 of 1
            "wall_balance": -.5,     # -0.6 / 1.2 = -0.5 of 1
            "fall_60d": 1.5,         # 7.5 points more than the average / 15 = 0.5 of 3
            "below_high_60d": 1.2,   # 4.8 points more than the average / 12 = 0.4 of 3
        })
        expected = {"risk": .4, "value": 4.5 / 8, "trend": 3 / 14, "earnings": .4, "quality": .5, "position": .5, "orders": .5,
                    "liquidity": .1, "proprietary": 1.0, "insider": -.5, "session": 1.2 / 7, "rebound": 2.7 / 6}
        self.assertEqual(list(row["factors"]), list(expected))
        for group, value in expected.items():
            self.assertAlmostEqual(row["factors"][group], value, places=12)
        self.assertEqual(self.weights, {"risk": .14, "value": .12, "trend": .13, "earnings": .06, "quality": .04, "position": .08,
                                        "orders": .17, "liquidity": .09, "proprietary": .04, "insider": .03, "session": .10})
        # Without the fall: 120 x (.056 + .0675 + .027857 + .024 + .02 + .04 + .085 + .009 + .04 - .015 + .017143).
        self.assertEqual(self.profile["score_scale"], 1.2)
        self.assertAlmostEqual(sum(self.weights[group] * expected[group] for group in self.weights), self.WEIGHTED_SUM, places=12)
        self.assertEqual(row["score_trade_base"], 44.58)
        # The VN-Index is 7% below its high: (7 - 5) / (10 - 5) of 20% = 8% for the fall group.
        self.assertEqual(row["factor_shares"]["rebound"], .08)
        self.assertAlmostEqual(row["factor_shares"]["risk"], .92 * .14, places=6)
        self.assertEqual(row["score_trade"], 45.33)          # .92 x 44.58 + .08 x 1.2 x 45
        self.assertEqual((row["score_hold"], row["score_trade_core"], row["total_score"]), (45.33,) * 3)
        self.assertEqual((row["decision"], row["confidence"], row["n_supergroups_aligned"]), ("BUY", "HIGH", 8))
        self.assertAlmostEqual(sum(row["factor_contributions"].values()), row["score_trade"], places=2)
        self.assertAlmostEqual(row["factor_contributions"]["risk"], 120 * .92 * .14 * .4, places=9)
        self.assertAlmostEqual(sum(row["factor_shares"].values()), 1, places=5)

    def test_the_scale_moves_every_score_alike_and_never_beyond_100(self):
        """ADR-064: with more subjects the average is closer to 0; one factor brings the labels back."""
        groups = {**dict.fromkeys(v5.WEIGHTED_GROUPS, .5), "rebound": -.2}
        plain, scaled = (v5.score_groups(groups, self.weights, .1, scale) for scale in (1.0, 1.2))
        self.assertEqual((plain["score"], plain["base_score"]), (43.0, 50.0))      # .9 x 50 - .1 x 20
        self.assertEqual((scaled["score"], scaled["base_score"]), (51.6, 60.0))
        self.assertEqual(plain["shares"], scaled["shares"])
        self.assertEqual((plain["n_aligned"], plain["available_weight"]), (scaled["n_aligned"], scaled["available_weight"]))
        self.assertEqual(v5.score_groups(dict.fromkeys(v5.WEIGHTED_GROUPS, .9), self.weights, 0, 1.2)["score"], 100)

    def test_edges_of_every_part(self):
        cases = {
            "low_vol": ("idio_vol_60", {0.5: 4, 1.7: 0, 2.3: -4, 9.0: -4, None: None}),
            "zero_return": ("zero_return_ratio_252", {.12: 4, .08: 0, .04: -4, 0.0: -4, None: None}),
            "floor_hits": ("floor_hit_ratio_120", {0.0: .5, 1 / 120: 0, 2 / 120: -.5, 3 / 120: -1, .2: -1, None: None}),
            "up_days": ("up_ratio_252", {.4: 1, .45: 0, .5: -1, .1: 1, None: None}),
            # A loss is the worst earnings yield; a P/E of exactly 0 is a missing number.
            "earnings_yield": ("pe_ttm", {5.0: 5, 1 / .07: 0, 60.0: -5, -12.0: -5, 0.0: None, None: None}),
            "pb_value": ("pb", {.6: 3, 1.8: 0, 3.0: -3, -2.0: -3, 0.0: None, None: None}),
            "adx_level": ("adx", {36.0: 4, 24.0: 0, 12.0: -4, None: None}),
            "choppiness": ("choppiness_14", {38.0: 2, 48.0: 0, 58.0: -2, None: None}),
            "squeeze": ("squeeze_on", {1.0: -2, 0.0: 0, None: None}),
            "linreg_fit": ("linreg_r2_20", {.75: 2, .45: 0, .15: -2, None: None}),
            "hurst": ("hurst_rs_126", {.55: 2, .43: 0, .31: -2, .9: 2, None: None}),
            # On the line counts as below it, as ``trend_st`` of v4 has it.
            "supertrend_side": ("supertrend_gap_pct", {.01: 2, 0.0: -2, -8.0: -2, None: None}),
            "profit_growth": ("growth_profit_yoy", {.25: 5, 0.0: 0, -.25: -5, 9.0: 5, None: None}),
            "pos_52w": ("position_52w", {1.0: 4, .95: 4, .94: 2, .8: 2, .79: 0, .65: 0, .64: -2, .35: -2, .34: 0,
                                         .2: 0, .19: 2, 0.0: 2, None: None}),
            "order_size": ("order_size_ratio_10", {1.05: 5, .78: 0, .78 ** 2 / 1.05: -5, 3.0: 5, 0.0: None, None: None}),
            "buy_demand": ("buy_demand_ratio_3", {2.2: 3, 1.75: 0, 1.75 ** 2 / 2.2: -3, 1.0: -3, 0.0: None, None: None}),
            "share_turnover": ("share_turnover_vs_median", {.25: 3, 1.0: 0, 4.0: -3, .01: 3, 0.0: None, None: None}),
            "volume_dry": ("volume_ratio_20_120", {.5625: 3, .9: 0, 1.44: -3, 5.0: -3, 0.0: None, None: None}),
            "insider_net": ("insider_90d_net_count", {2: 2, 1: 1, 0: 0, -1: -1, -7: -2, None: None}),
            "foreign_session": ("ff_intra_ratio", {.15: 3, 0.0: 0, -.15: -3, .9: 3, None: None}),
            "active_buy": ("active_buy_share", {.7: 2, .5: 0, .3: -2, 0.0: -2, None: None}),
            "book_balance": ("book_bid_share_gap", {.3: 1, 0.0: 0, -.3: -1, .9: 1, None: None}),
            "wall_balance": ("wall_balance", {1.2: 1, 0.0: 0, -1.2: -1, 5.0: 1, None: None}),
            "quality_rank": ("quality_peer_rank", {.9: 3.6, 0.0: 0, -.9: -3.6, None: None}),
            "fall_60d": ("return_60d_gap", {15.0: 3, 0.0: 0, -15.0: -3, 60.0: 3, None: None}),
            "below_high_60d": ("drawdown_60d_gap", {12.0: 3, 0.0: 0, -12.0: -3, -40.0: -3, None: None}),
        }
        # ``prop_5d`` reads several fields; the next test holds it to the v4 signal.
        self.assertEqual(set(cases), {signal.key for signal in v5.SIGNALS if not signal.whole_row})
        for signal in v5.SIGNALS:
            if signal.whole_row:
                continue
            field, expected = cases[signal.key]
            self.assertEqual(signal.field, field)
            for value, points in expected.items():
                with self.subTest(signal=signal.key, value=value):
                    row = {"shadow_features": {field: value}} if signal.shadow else {field: value}
                    result = v5.signal_points(row)[signal.key]
                    if points is None:
                        self.assertIsNone(result)
                    else:
                        self.assertAlmostEqual(result, points, places=3)
                        self.assertLessEqual(abs(result), signal.span)

    def test_the_proprietary_points_are_those_of_v4_while_the_data_is_fresh(self):
        """Same steps as ``prop_5d`` of v4. FHSC publishes the next morning, sometimes a day later:
        up to three sessions old is used, older or of unknown age is missing."""
        checked = set()
        for net5 in (-9e9, -5e9, -4.9e9, -2e9, -1.9e9, -.5e9, -.4e9, 0.0, .5e9, .6e9, 2e9, 2.1e9, 5e9, 5.1e9, 80e9, None):
            for net20 in (-1e9, 0.0, 1e9, None):
                for previous5 in (None, -20e9, net5, 90e9):
                    for sessions in (None, 9, 10, 20):
                        row = {"proprietary_net_5d": net5, "proprietary_net_20d": net20, "proprietary_net_prev_5d": previous5,
                               "proprietary_usable_rows": sessions}
                        expected = module._proprietary_signal(row)
                        checked.add(expected)
                        for age, points in ((0, expected), (3, expected), (4, None), (None, None)):
                            with self.subTest(**row, age=age):
                                self.assertEqual(v5.signal_points({**row, "proprietary_age_sessions": age})["prop_5d"], points)
        self.assertEqual(checked, {None, -3, -2, -1, 0, 1, 2, 3})

    def test_missing_input_is_left_out_not_zero_filled(self):
        row = module.score_row(self.sample(idio_vol_60=None, growth_profit_yoy=None), self.config, V5)
        self.assertEqual((row["signal_coverage"], row["signal_count"]), (25, 27))
        self.assertEqual(row["missing_signals"], ["low_vol", "profit_growth"])
        self.assertAlmostEqual(row["factors"]["risk"], 2 / 6, places=12)      # from the other three of its group
        self.assertIsNone(row["factors"]["earnings"])
        base = 120 * (self.WEIGHTED_SUM - .14 * (.4 - 2 / 6) - .024) / .94
        self.assertEqual(row["score_trade_base"], round(base, 2))
        # The share of the fall group is the market's, not raised by the missing group.
        self.assertEqual(row["factor_shares"]["rebound"], .08)
        self.assertEqual(row["score_trade"], round(.92 * base + .08 * 54, 2))
        self.assertAlmostEqual(row["available_weight"], .92 * .94 + .08, places=6)
        with self.assertRaisesRegex(ValueError, "NO_AVAILABLE_SSI_SCORING_FACTORS"):
            v5.score({}, self.weights, self.profile["market_fall"])

    def test_the_fall_group_counts_only_when_the_market_has_fallen(self):
        shares = {-4.9: 0, -5.0: 0, -6.25: .05, -8.75: .15, -10.0: .20, -45.0: .20, 0.0: 0, None: 0}
        for drawdown, share in shares.items():
            with self.subTest(drawdown=drawdown):
                row = module.score_row(self.sample(vnindex_drawdown_60d_pct=drawdown), self.config, V5)
                self.assertEqual(row["factor_shares"].get("rebound", 0), share)
                self.assertEqual(row["score_trade"], round((1 - share) * 44.58 + share * 54, 2))
                # The group is on the row, and so measured day by day, also while it has no weight.
                self.assertAlmostEqual(row["factors"]["rebound"], .45, places=12)
                self.assertEqual("rebound" in row["factor_contributions"], share > 0)
                self.assertEqual(row["n_supergroups_aligned"], 8 if share else 7)
        # No fall data of the symbol: the score is the base, and less of it is known.
        gone = module.score_row(self.sample(return_60d_gap=None, drawdown_60d_gap=None), self.config, V5)
        self.assertEqual((gone["score_trade"], gone["available_weight"]), (44.58, .92))
        # One of its two readings is enough.
        half = module.score_row(self.sample(return_60d_gap=None), self.config, V5)
        self.assertAlmostEqual(half["factors"]["rebound"], .4, places=12)

    def test_quality_is_the_rank_among_companies_of_the_same_kind(self):
        def company(symbol, industry, roe=None, **ratios):
            return {"symbol": symbol, "fundamental_metrics": {"industry": industry}, "ratio_roe": roe, "shadow_features": ratios}

        rows = [
            # Banks: net interest margin alone. Equal margins share a rank; no margin, no rank.
            *(company(f"B{index}", "Ngân hàng", .9, bank_nim=nim) for index, nim in enumerate((.02, .03, .03, .05))),
            company("B4", "Ngân hàng", .99),
            # Property: low DSO and a short cash cycle, averaged; one is enough; neither: return on equity.
            company("P0", "Bất động sản", .30, dso_days=10.0, cash_cycle_days=900.0),
            company("P1", "Bất động sản", .20, dso_days=20.0, cash_cycle_days=-5.0),
            company("P2", "Bất động sản", .10, dso_days=30.0, cash_cycle_days=100.0),
            company("P3", "Bất động sản", .05, dso_days=40.0, cash_cycle_days=200.0),
            company("P4", "Bất động sản", .01, dso_days=50.0),
            company("P5", "Bất động sản", .40),
            company("P6", "Bất động sản"),
            # Three insurers and brokers only: too few to rank.
            company("F0", "Môi giới chứng khoán", .1), company("F1", "Bảo hiểm nhân thọ", .2), company("F2", "Tài chính cá nhân", .3),
            # Industries of no list are ranked together.
            *(company(f"O{index}", industry, .1 * index) for index, industry in enumerate(("Phần mềm", "Bán lẻ", None, "Du lịch"))),
        ]
        found = {symbol: (inputs["quality_peer_rank"], inputs["quality_basis"], inputs["quality_peer_group"], inputs["quality_peers"])
                 for symbol, inputs in v5.market_inputs(rows).items()}
        both, one = "dso_days+cash_cycle_days", "dso_days"
        self.assertEqual(found, {
            "B0": (-.75, "bank_nim", "bank", 5), "B1": (0.0, "bank_nim", "bank", 5), "B2": (0.0, "bank_nim", "bank", 5),
            "B3": (.75, "bank_nim", "bank", 5), "B4": (None, None, "bank", 5),
            "P0": (round((.8 - .75) / 2, 6), both, "real_estate", 7),      # best DSO, longest cash cycle
            "P1": (round((.4 + .75) / 2, 6), both, "real_estate", 7), "P2": (round((0 + .25) / 2, 6), both, "real_estate", 7),
            "P3": (round((-.4 - .25) / 2, 6), both, "real_estate", 7), "P4": (-.8, one, "real_estate", 7),
            "P5": (round(11 / 6 - 1, 6), "ratio_roe", "real_estate", 7), "P6": (None, None, "real_estate", 7),
            "F0": (None, None, "finance", 3), "F1": (None, None, "finance", 3), "F2": (None, None, "finance", 3),
            "O0": (-.75, "ratio_roe", "other", 4), "O1": (-.25, "ratio_roe", "other", 4),
            "O2": (.25, "ratio_roe", "other", 4), "O3": (.75, "ratio_roe", "other", 4),
        })
        # Every industry stands in one peer group, so no company is counted twice.
        self.assertEqual(len(v5.PEER_GROUP_OF), sum(len(names) for names in v5.PEER_GROUPS.values()))

    def test_the_fall_is_measured_against_the_average_symbol_of_the_run(self):
        rows = [{"symbol": "A", "return_60d": -30.0, "drawdown_60d_pct": -35.0}, {"symbol": "B", "return_60d": 6.0, "drawdown_60d_pct": 0.0},
                {"symbol": "C", "return_60d": None, "drawdown_60d_pct": -10.0}]
        found = v5.market_inputs(rows)
        self.assertEqual([found[symbol]["return_60d_gap"] for symbol in "ABC"], [18.0, -18.0, None])
        self.assertEqual([found[symbol]["drawdown_60d_gap"] for symbol in "ABC"], [20.0, -15.0, -5.0])
        self.assertEqual({(found[symbol]["average_return_60d"], found[symbol]["average_drawdown_60d_pct"]) for symbol in "ABC"}, {(-12.0, -15.0)})
        self.assertEqual(v5.market_inputs([{"symbol": "A"}])["A"]["return_60d_gap"], None)

    def test_share_turnover_is_measured_against_the_median_symbol_of_the_run(self):
        rows = [{"symbol": symbol, "share_turnover_20": value} for symbol, value in (("A", .1), ("B", .2), ("C", .4), ("D", 1.0), ("E", None))]
        found = v5.market_inputs(rows)
        self.assertEqual({found[symbol]["share_turnover_median"] for symbol in "ABCDE"}, {.3})      # between .2 and .4
        self.assertEqual([found[symbol]["share_turnover_vs_median"] for symbol in "ABCDE"], [.333333, .666667, 1.333333, 3.333333, None])
        nothing = v5.market_inputs([{"symbol": "A"}])["A"]
        self.assertEqual((nothing["share_turnover_median"], nothing["share_turnover_vs_median"]), (None, None))
        self.assertIsNone(v5.market_inputs([{"symbol": "A", "share_turnover_20": 0.0}])["A"]["share_turnover_vs_median"])

    def test_the_session_group_needs_foreign_flow_and_active_buying_or_the_book(self):
        flow, active, share, wall = "ff_intra_ratio", "active_buy_share", "book_bid_share_gap", "wall_balance"
        cases = {  # inputs present -> group, light
            (flow, active, share, wall): (1.2 / 7, "neutral"),
            (flow, active): (2.2 / 5, "favourable"),          # no habit of the book yet: a new symbol
            (flow, share, wall): (.2 / 5, "neutral"),         # no tape
            (flow, share): (None, None),
            (flow, wall): (None, None),
            (active, share, wall): (None, None),
            (flow,): (None, None),
            (): (None, None),
        }
        for present, (value, light) in cases.items():
            with self.subTest(present=present):
                row = module.score_row(self.sample(**{key: None for key in (flow, active, share, wall) if key not in present}), self.config, V5)
                self.assertEqual(row["session_light"], light)
                if value is None:
                    self.assertIsNone(row["factors"]["session"])
                    self.assertAlmostEqual(row["available_weight"], .92 * .90 + .08, places=6)
                else:
                    self.assertAlmostEqual(row["factors"]["session"], value, places=12)
        # One of the two readings of placed orders is enough for their group.
        row = module.score_row(self.sample(buy_demand_ratio_3=None), self.config, V5)
        self.assertAlmostEqual(row["factors"]["orders"], .5, places=12)

    def test_each_light_is_its_own_group_and_nothing_else(self):
        for name, group in {"session_light": "session", "proprietary_light": "proprietary"}.items():
            for value, light in {1.0: "favourable", .3: "favourable", .2999: "neutral", 0.0: "neutral", -.2999: "neutral",
                                 -.3: "adverse", -1.0: "adverse", None: None}.items():
                with self.subTest(light=name, value=value):
                    self.assertEqual(v5.lights({**dict.fromkeys(v5.GROUPS, .9), group: value})[name], light)
        row = module.score_row(self.sample(ff_intra_ratio=-.15, active_buy_share=.3, book_bid_share_gap=-.3, wall_balance=-1.2), self.config, V5)
        self.assertEqual((row["factors"]["session"], row["session_light"], row["proprietary_light"]), (-1.0, "adverse", "favourable"))
        # It moves the score by its own weight only: from +1.2/7 to -1 of 10%, of the 92% left by the fall group.
        self.assertAlmostEqual(45.33 - row["score_trade"], 1.2 * .92 * 10 * (1 + 1.2 / 7), places=1)
        # One step of the proprietary signal is enough for its light: bought for more than half a billion.
        row = module.score_row(self.sample(proprietary_net_5d=.6e9), self.config, V5)
        self.assertEqual((row["signals"]["prop_5d"], row["proprietary_light"]), (1.0, "favourable"))
        stale = module.score_row(self.sample(proprietary_age_sessions=4), self.config, V5)
        self.assertEqual((stale["signals"]["prop_5d"], stale["factors"]["proprietary"], stale["proprietary_light"]), (None,) * 3)

    def test_high_confidence_needs_half_of_the_groups_that_count_today(self):
        result = {"available_weight": .9, "n_aligned": 3}
        self.assertEqual(module._confidence(result), "HIGH")            # 3 of the 6 v4 groups
        self.assertEqual(module._confidence(result, 7), "MEDIUM")
        # Eleven groups in a normal market, twelve after a fall: six have to agree in both.
        for drawdown, groups in ((-1.0, 11), (-7.0, 12)):
            counted = v5.score(self.sample(vnindex_drawdown_60d_pct=drawdown), self.weights, self.profile["market_fall"])["n_groups"]
            self.assertEqual(counted, groups)
            self.assertEqual([module._confidence({**result, "n_aligned": aligned}, counted) for aligned in (5, 6)], ["MEDIUM", "HIGH"])

    def test_row_keeps_the_ledger_shape_and_leaves_v4_fields_empty(self):
        old = module.score_row(self.sample(), self.config, PUBLISHED[0])
        new = module.score_row(self.sample(), self.config, V5)
        self.assertEqual(set(new) - set(old), {"signal_groups", "session_light", "proprietary_light", "trade_plan",
                                               "score_trade_base", "factor_shares"})
        self.assertEqual(set(old) - set(new), set())
        for key in (*module.V4_ONLY_ROW_FIELDS, "trade_extras_points", "confluence_bonus", "extras_guard"):
            self.assertIsNone(new[key], key)
        self.assertEqual((new["hold_factors"], new["legacy_signals"]), ({}, {}))
        self.assertEqual(new["signal_groups"], v5.SIGNAL_GROUPS)
        self.assertEqual(list(new["signals"]), list(new["signal_groups"]))
        self.assertEqual(set(new["factors"]), {*self.weights, v5.CONDITIONAL_GROUP})
        self.assertEqual(new["signal_definition_version"], "ssi-v5-signal-defs-6")
        # The raw value behind every signal is on the row; the v4 rows carry none of its own inputs.
        self.assertEqual(set(new["indicator_evidence"]) - set(old["indicator_evidence"]),
                         {*v5.SHADOW_INPUTS, *v5.OWN_INPUTS})
        self.assertEqual(new["indicator_evidence"]["placed_orders_as_of"], "2026-11-20")
        for signal in v5.SIGNALS:
            self.assertIn(signal.field, new["indicator_evidence"])

    def test_the_analysis_tab_of_v5_lists_its_own_inputs_only(self):
        from scripts.signal_outcome_analysis import variables
        profiles = self.config["profiles"]
        self.assertTrue(all(module.analysis_inputs(profiles[version]) is None for version in PUBLISHED))
        inputs = module.analysis_inputs(profiles[V5])
        row = module.score_row(self.sample(adtv_20d_bil=120.0, market_cap_bil=9000.0), self.config, V5)
        self.assertEqual(set(variables(row, inputs)), {
            *(f"s_{signal.key}" for signal in v5.SIGNALS), *(f"trade_{group}_norm" for group in v5.GROUPS),
            *(signal.field for signal in v5.SIGNALS), "adtv_20d_bil", "market_cap_bil", "n_supergroups_aligned",
        })

    def test_the_market_regime_changes_no_v5_score(self):
        down = {"vnindex_close": 900, "vnindex_ema20": 950, "vnindex_ema50": 1000, "vnindex_ema200": 1100,
                "vnindex_return_20d": -8}
        up, bear = (module.score_row(self.sample(**extra), self.config, V5) for extra in ({}, down))
        self.assertNotEqual(up["regime"], bear["regime"])
        self.assertEqual(up["score_trade"], bear["score_trade"])

    def test_a_shadow_field_enters_no_published_score(self):
        strong = {"zero_return_ratio_252": 0.0, "choppiness_14": 70.0, "squeeze_on": 0.0, "linreg_r2_20": 0.0,
                  "floor_hit_ratio_120": .5, "hurst_rs_126": 1.0, "up_ratio_252": 1.0}
        for version in PUBLISHED:
            before = module.score_row(self.sample(), self.config, version)
            after = module.score_row(self.sample(shadow_features=strong), self.config, version)
            self.assertEqual({k: v for k, v in before.items() if k != "shadow_features"},
                             {k: v for k, v in after.items() if k != "shadow_features"})

    def test_bad_profiles_are_refused_before_scoring(self):
        def changed(**profile):
            config = copy.deepcopy(self.config)
            config["profiles"][V5].update(profile)
            return config

        self.assertEqual(module.check_profiles(self.config), self.config["scoring_versions"])
        with self.assertRaisesRegex(ValueError, "PRIMARY_PROFILE_IN_SHADOW_STAGE"):
            module.check_profiles({**self.config, "version": V5})
        with self.assertRaisesRegex(ValueError, "UNSUPPORTED_SSI_SCORER"):
            module.check_profiles(changed(scorer="v9"))
        with patch.object(module.feature_engine, "shadow_fields_of", return_value={"squeeze_on"}), \
                self.assertRaisesRegex(ValueError, "SSI_V5_INPUTS_NOT_DECLARED"):
            module.check_profiles(self.config)
        old_groups = {"risk": .16, "value": .16, "trend": .13, "earnings": .09, "quality": .05, "position": .09, "orders": .18,
                      "proprietary": .05, "session": .09}
        with_fall = {**self.weights, "risk": .04, "rebound": .10}       # its weight is the market's, never the profile's
        for weights in ({"risk": 1.0}, old_groups, with_fall, {**self.weights, "risk": .30}, {**self.weights, "risk": -.14, "value": .40}):
            with self.subTest(weights=weights), self.assertRaisesRegex(ValueError, "SSI_V5_WEIGHT"):
                module.score_row(self.sample(), changed(weights=weights), V5)
        for scale in (None, 0, -1.2, "x", float("inf")):
            with self.subTest(score_scale=scale), self.assertRaisesRegex(ValueError, "SSI_V5_SCORE_SCALE"):
                module.score_row(self.sample(), changed(score_scale=scale), V5)
        fall, plan = self.profile["market_fall"], self.profile["trade_plan"]
        for rule in (None, {}, {**fall, "more": 1}, {**fall, "full_pct": 5}, {**fall, "max_weight": 1}, {**fall, "from_pct": -1},
                     {**fall, "max_weight": "x"}):
            with self.subTest(market_fall=rule), self.assertRaisesRegex(ValueError, "SSI_V5_MARKET_FALL"):
                module.score_row(self.sample(), changed(market_fall=rule), V5)
        for rule in (None, {}, {**plan, "more": 1}, {**plan, "stop_atr": None}, {**plan, "wait_atr": -.5}):
            with self.subTest(trade_plan=rule), self.assertRaisesRegex(ValueError, "SSI_V5_TRADE_PLAN"):
                module.score_row(self.sample(), changed(trade_plan=rule), V5)

    def plan(self, decision="BUY", previous="NEUTRAL", snap="15:00", **row):
        """Levels and plan of a 20,000 dong stock with an ATR of 800 dong. ``previous``: its label the
        session before, None when there was none, or that whole row."""
        if isinstance(previous, str):
            previous = {"decision": previous, "trade_plan": {"reason": "still_buy"} if "BUY" in previous else None,
                        "indicator_evidence": {"entry": 21.0}}
        row = {"price": 20.0, "atr_14": .8, "exchange": "HOSE", "vnindex_drawdown_60d_pct": -3.0, **row}
        levels, plan = v5.trade_plan(row, decision, self.profile["trade_plan"], previous, snap >= "15:00")
        return tuple(levels.values()), plan and (plan["action"], plan["reason"])

    def test_buy_price_stop_and_targets(self):
        now = (20.0, 17.6, 24.0, 26.4)        # stop 3 ATR below, targets 5 and 8 ATR above the buy price
        lower = (19.6, 17.2, 23.6, 26.0)      # the same distances from half an ATR lower
        placed = {"decision": "BUY", "trade_plan": {"reason": "first_buy"}, "indicator_evidence": {"entry": 19.6}}
        cases = {
            "first close at BUY": (self.plan(), lower, ("wait", "first_buy")),
            "straight to STRONG BUY": (self.plan("STRONG BUY"), now, ("now", "strong_buy")),
            "BUY since an earlier session": (self.plan(previous="BUY"), now, ("now", "still_buy")),
            "STRONG BUY the session before": (self.plan(previous="STRONG BUY"), now, ("now", "still_buy")),
            "turned BUY inside the session": (self.plan(snap="10:30"), now, ("now", "in_session")),
            "VN-Index far below its high": (self.plan(vnindex_drawdown_60d_pct=-8.0), now, ("now", "market_down")),
            "far below, no row before": (self.plan(previous=None, vnindex_drawdown_60d_pct=-11.0), now, ("now", "market_down")),
            "VN-Index just above that line": (self.plan(vnindex_drawdown_60d_pct=-7.9), lower, ("wait", "first_buy")),
            "no row the session before": (self.plan(previous=None), now, ("now", "unknown")),
            "VN-Index unknown": (self.plan(vnindex_drawdown_60d_pct=None), now, ("now", "unknown")),
            # The order of last night: the same number in every run of the next session, until the price gets there.
            "order open": (self.plan(previous=placed, snap="10:30", price=20.1, atr_14=.9), (19.6, 16.9, 24.1, 26.8), ("wait", "order_open")),
            "order open, now STRONG BUY": (self.plan("STRONG BUY", placed, "14:25"), lower, ("wait", "order_open")),
            "order open in a falling market": (self.plan(previous=placed, snap="09:30", vnindex_drawdown_60d_pct=-9.0), lower, ("wait", "order_open")),
            "order reached": (self.plan(previous=placed, snap="13:30", price=19.6), lower, ("now", "order_reached")),
            "price below the order": (self.plan(previous=placed, snap="13:30", price=19.2), (19.2, 16.8, 23.2, 25.6), ("now", "order_reached")),
            "session over, not filled": (self.plan(previous=placed), now, ("now", "still_buy")),
            # Not a buy: the levels stay on the row, nothing to do.
            "NEUTRAL": (self.plan("NEUTRAL"), now, None),
            "label gone inside the session": (self.plan("NEUTRAL", placed, "10:30"), now, None),
            # Missing data.
            "no ATR": (self.plan(atr_14=None), (20.0, None, None, None), ("now", "unknown")),
            "no price": (self.plan(price=None), (None,) * 4, ("now", "unknown")),
        }
        for name, ((levels, plan), expected_levels, expected_plan) in cases.items():
            with self.subTest(name):
                self.assertEqual((levels, plan), (expected_levels, expected_plan))
        self.assertLessEqual({plan[1] for _, _, plan in cases.values() if plan}, set(v5.PLAN_REASONS))
        self.assertEqual({plan[1] for _, _, plan in cases.values() if plan}, set(v5.PLAN_REASONS))

    def test_prices_stand_on_a_price_step_of_the_exchange(self):
        for price, exchange, step in ((9.99, "HOSE", .01), (10.0, "HOSE", .05), (49.95, None, .05), (50.0, "HOSE", .1), (9.0, "HNX", .1)):
            self.assertEqual(v5.price_step(price, exchange), step)
        self.assertEqual([v5.on_step(price) for price in (9.996, 15.42, 15.43, 49.98, 61.24, .004)], [10.0, 15.4, 15.45, 50.0, 61.2, None])
        self.assertEqual([v5.on_step(price, down=True) for price in (9.999, 15.449, 15.45, 61.29, 19.6, .009)], [9.99, 15.4, 15.45, 61.2, 19.6, None])
        # An order is never above the wanted price, and never more than one step below it.
        for thousandth in range(5_000, 80_000, 37):
            price = thousandth / 1000
            order = v5.on_step(price, down=True)
            self.assertTrue(price - v5.price_step(price) < order <= price + 1e-9, price)
            self.assertLessEqual(abs(v5.on_step(price) - price), v5.price_step(price) / 2 + 1e-9)
        # A penny stock whose stop would be below zero has no stop.
        self.assertIsNone(self.plan(price=1.0, atr_14=.5)[0][1])

    def test_a_row_carries_its_buy_plan_and_the_reason(self):
        previous = {"decision": "NEUTRAL", "signal_definition_version": v5.SIGNAL_DEFINITION_VERSION, "indicator_evidence": {"entry": 99}}
        row = module.score_row(self.sample(), self.config, V5, previous)
        self.assertEqual(row["trade_plan"], {"action": "wait", "reason": "first_buy", **self.profile["trade_plan"]})
        self.assertEqual({name: row["indicator_evidence"][name] for name in ("entry", "stop", "tp1", "tp2")},
                         {"entry": 98.0, "stop": 86.0, "tp1": 118.0, "tp2": 130.0})
        # A row of other definitions had another formula: its label says nothing about this one.
        other = module.score_row(self.sample(), self.config, V5, {**previous, "signal_definition_version": "ssi-v5-signal-defs-2"})
        self.assertEqual((other["trade_plan"]["reason"], other["indicator_evidence"]["entry"]), ("unknown", 100))
        # The published profiles keep the last price and their own distances.
        old = module.score_row(self.sample(entry=100, stop=94, tp1=108, tp2=112), self.config, PUBLISHED[0])
        self.assertEqual([old["indicator_evidence"][name] for name in ("entry", "stop", "tp1", "tp2")], [100, 94, 108, 112])
        self.assertNotIn("trade_plan", old)

    def test_a_run_is_scored_symbol_by_symbol_with_the_label_of_the_session_before(self):
        rows = [self.sample(symbol=symbol, return_60d=value, quality_peer_rank="not used", return_60d_gap="not used",
                            drawdown_60d_gap="not used", share_turnover_20=turnover, share_turnover_vs_median="not used")
                for symbol, value, turnover in (("AAA", -30.0, .1), ("BBB", 0.0, .3))]
        def label(symbol, day, decision, **changes):
            return {"scoring_version": V5, "symbol": symbol, "signal_date": day, "decision": decision,
                    "signal_definition_version": v5.SIGNAL_DEFINITION_VERSION, **changes}
        history = [label("AAA", "2026-11-19", "NEUTRAL"), label("AAA", "2026-11-20", "BUY"),
                   # BBB: an older session and another version do not count.
                   label("BBB", "2026-11-19", "BUY"), label("BBB", "2026-11-20", "BUY", scoring_version=PUBLISHED[0])]
        versions = [*PUBLISHED, V5]
        scored = module.score_rows(rows, self.config, versions, history)
        self.assertEqual([(row["symbol"], row["scoring_version"]) for row in scored],
                         [(symbol, version) for symbol in ("AAA", "BBB") for version in versions])
        trial = [row for row in scored if row["scoring_version"] == V5]
        self.assertEqual([row["trade_plan"]["reason"] for row in trial], ["still_buy", "unknown"])
        self.assertEqual([row["indicator_evidence"]["return_60d_gap"] for row in trial], [15.0, -15.0])
        self.assertEqual([row["indicator_evidence"]["quality_peers"] for row in trial], [2, 2])
        self.assertEqual([row["indicator_evidence"]["share_turnover_vs_median"] for row in trial], [.5, 1.5])
        # The published profiles are scored one row at a time, exactly as before.
        self.assertEqual([row for row in scored if row["scoring_version"] != V5],
                         [module.score_row(row, self.config, version) for row in rows for version in PUBLISHED])
        self.assertEqual(module.score_rows(rows, self.config, PUBLISHED, []), [row for row in scored if row["scoring_version"] != V5])

    def test_past_dates_are_never_back_filled_with_a_trial(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(rescore, "SSI_HISTORY", Path(folder)):
            self.assertEqual(rescore.versions_to_repair(self.config, "2026-12-01"), PUBLISHED)
            lines = [json.dumps({"scoring_version": version}) for version in PUBLISHED]
            (Path(folder) / "2026-12-02.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
            self.assertEqual(rescore.versions_to_repair(self.config, "2026-12-02"), PUBLISHED)
            (Path(folder) / "2026-12-03.jsonl").write_text("\n".join([*lines, json.dumps({"scoring_version": V5})]),
                                                           encoding="utf-8")
            self.assertEqual(rescore.versions_to_repair(self.config, "2026-12-03"), [*PUBLISHED, V5])

    def test_the_volume_curve_backfill_skips_v5_rows(self):
        curve = {"anchors": [(570.0, .1), (895.0, 1.0)]}
        row = module.score_row(self.sample(), self.config, V5)
        self.assertIsNone(intraday_backfill.rebuild_shadow(row, self.config, curve))
        old = module.score_row(self.sample(), self.config, PUBLISHED[0])
        self.assertIsNotNone(intraday_backfill.rebuild_shadow(old, self.config, curve))


class SsiBuildTests(unittest.TestCase):
    """A whole ``build`` on synthetic rows: what is published with the trial, and without it."""

    DAY = "2026-11-23"

    def setUp(self):
        self.config = config_with_trial()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.write_config(self.config)
        base = SsiV5Tests.sample(SsiV5Tests)
        self.rows = [{**base, "symbol": f"S{index:02d}", "adx": 12.0 + index % 25, "pe_ttm": 6.0 + index % 17,
                      "price": 20.0 + index} for index in range(80)]
        days = [f"2026-11-{day:02d}" for day in (16, 17, 18, 19, 20, 23)]
        ohlc = {row["symbol"]: [{"date": day, "open": row["price"], "high": row["price"] + 1, "low": row["price"] - 1,
                                 "close": row["price"], "volume": 1e6} for day in days] for row in self.rows}
        for name, value in {
            "load_input_rows": lambda *args, **kwargs: self.rows, "load_release_ohlc": lambda *args, **kwargs: ohlc,
            "SSI_SERVING": self.root / "serving", "SSI_HISTORY": self.root / "ledger",
            "SSI_INTRADAY_HISTORY": self.root / "intraday", "CONFIG_PATH": self.root / "config.json",
        }.items():
            patcher = patch.object(module, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def write_config(self, config):
        (self.root / "config.json").write_text(json.dumps(config), encoding="utf-8")

    def build(self):
        log = io.StringIO()
        with contextlib.redirect_stdout(log):
            dashboard = module.build()
        return dashboard, log.getvalue()

    def ledger(self, day=DAY):
        text = (self.root / "ledger" / f"{day}.jsonl").read_text(encoding="utf-8")
        return [json.loads(line) for line in text.splitlines()]

    def serving(self, name):
        return json.loads((self.root / "serving" / name).read_text(encoding="utf-8"))

    def test_the_trial_is_published_beside_the_default_profile(self):
        dashboard, log = self.build()
        self.assertEqual(log, "")
        self.assertEqual(dashboard["scoring_versions"], [*PUBLISHED, V5])
        self.assertEqual(dashboard["primary_version"], PUBLISHED[0])
        self.assertEqual(dashboard["versions"][V5]["stage"], "shadow")
        self.assertNotIn("stage", dashboard["versions"][PUBLISHED[0]])
        summary = dashboard["versions"][V5]["summary"]
        self.assertEqual((summary["signal_count"], summary["full_17_signal_rows"]), (27, 80))
        self.assertEqual(dashboard["summary"]["signal_count"], 17)
        self.assertEqual(len(self.ledger()), 80 * 4)
        ic = self.serving("ic.json")
        self.assertEqual([entry["version"] for entry in ic["version_review"]["versions"]], PUBLISHED)
        self.assertEqual([entry["version"] for entry in ic["version_review"]["trials"]], [V5])
        self.assertEqual({row["version"] for row in ic["shadow"]["rows"]}, set(PUBLISHED))
        self.assertEqual(set(ic["watched_indicators"]), {V5})
        self.assertTrue((self.root / "serving" / "today" / f"{V5}.json").exists())
        # ADR-062: every history is in its own file only, so the bundle does not grow with the sessions.
        bundle = self.serving("dashboard.json")
        for version, payload in [(PUBLISHED[0], bundle), *bundle["versions"].items()]:
            rows = self.serving(f"history/{version}.json")["rows"]
            self.assertEqual({row["pred_id"] for row in rows}, {row["pred_id"] for row in self.ledger() if row["scoring_version"] == version})
            self.assertNotIn("history", payload)
        # ADR-082: the same rows once more, one small file per symbol.
        self.assertEqual(self.serving("metadata.json")["ticker_files"], 80)
        self.assertEqual(self.serving("tickers/index.json")["stock_count"], 80)
        for row in self.serving(f"today/{PUBLISHED[0]}.json")["signals"]:
            stock = self.serving(f"tickers/{row['symbol']}.json")
            self.assertEqual([other["version"] for other in stock["others"]], [*PUBLISHED[1:], V5])
            for key in ("decision", "score_trade", "confidence", "factor_contributions", "signals"):
                self.assertEqual(stock["primary"][key], row[key])
            self.assertEqual(stock["evidence"]["rsi_14"], row["indicator_evidence"]["rsi_14"])

    def test_broken_ticker_files_leave_the_run_as_it_was(self):
        self.build()
        whole = {path.name: path.read_bytes() for path in (self.root / "ledger").iterdir()}
        with patch.object(module.ticker_files, "build_files", side_effect=KeyError("boom")):
            dashboard, log = self.build()
        self.assertEqual((log.startswith("::warning title="), log.count("\n")), (True, 1))
        self.assertEqual({path.name: path.read_bytes() for path in (self.root / "ledger").iterdir()}, whole)
        self.assertEqual(dashboard["scoring_versions"], [*PUBLISHED, V5])
        self.assertEqual(self.serving("metadata.json")["ticker_files"], 0)
        self.assertFalse((self.root / "serving" / "tickers").exists())

    def test_the_chart_file_has_the_bars_and_the_lists_of_its_symbol(self):
        # ADR-078. The bars and lists come with the rows; the share of active buying of earlier sessions
        # comes from the ledger, for the sessions the lists reach.
        def load(*args, chart_history, **kwargs):
            chart_history["S00"] = {"ohlc": [{"date": self.DAY, "close": 20.0}], "provenance": {"history_source": "ssi_raw"}, "series": {
                "sessions": [{"date": "2026-11-20", "foreign_net_share": .1}, {"date": self.DAY}], "insider_deals": [], "profit_quarters": []}}
            chart_history["S01"] = {"ohlc": []}                                         # its lists failed
            return self.rows
        self.rows[0]["active_buy_share"] = .61234
        old = module.score_row(self.rows[0], self.config, V5)
        (self.root / "ledger").mkdir(parents=True)
        for day, share in (("2026-11-19", .9), ("2026-11-20", .4)):
            stored = {**old, "signal_date": day, "pred_id": day, "indicator_evidence": {**old["indicator_evidence"], "active_buy_share": share}}
            (self.root / "ledger" / f"{day}.jsonl").write_text(json.dumps(stored) + "\n", encoding="utf-8")
        with patch.object(module, "load_input_rows", load):
            self.build()
        chart = self.serving("charts/S00.json")
        self.assertEqual(chart["ohlc"], [{"date": self.DAY, "close": 20.0}])
        self.assertEqual(chart["series"]["sessions"], [
            {"date": "2026-11-20", "foreign_net_share": .1, "active_buy_share": .4}, {"date": self.DAY, "active_buy_share": .6123}])
        self.assertEqual([self.serving(f"charts/{symbol}.json")["series"] for symbol in ("S01", "S02")], [None, None])

    def test_removing_the_config_entry_switches_the_trial_off(self):
        self.build()
        config = copy.deepcopy(self.config)
        del config["profiles"][V5]
        config["scoring_versions"].remove(V5)
        self.write_config(config)
        dashboard, log = self.build()
        self.assertEqual(log, "")
        self.assertEqual(dashboard["scoring_versions"], PUBLISHED)
        self.assertEqual({row["scoring_version"] for row in self.ledger()}, set(PUBLISHED))
        for name in ("dashboard.json", "metadata.json"):
            self.assertEqual(self.serving(name)["scoring_versions"], PUBLISHED)
        ic = self.serving("ic.json")
        self.assertEqual((ic["version_review"]["trials"], ic["watched_indicators"]), ([], {}))

    def test_a_trial_changed_in_place_is_measured_from_its_new_definition(self):
        # ADR-059: rows of other definitions stay in the ledger as published, outside the forward measures.
        (self.root / "ledger").mkdir(parents=True)
        days = {"2026-11-16": "ssi-v5-signal-defs-1", "2026-11-17": v5.SIGNAL_DEFINITION_VERSION}
        stored = {}
        for day, definition in days.items():
            rows = [{**module.score_row(row, self.config, version), "signal_date": day, "pred_id": f"{day}{row['symbol']}{version}"}
                    for row in self.rows for version in (PUBLISHED[0], V5)]
            for row in rows:
                if row["scoring_version"] == V5:
                    row["signal_definition_version"] = definition
            stored[day] = rows
            (self.root / "ledger" / f"{day}.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        self.build()
        for day, definition in days.items():
            for before, after in zip(sorted(stored[day], key=lambda row: row["pred_id"]),
                                     sorted(self.ledger(day), key=lambda row: row["pred_id"])):
                left_out = before["scoring_version"] == V5 and definition != v5.SIGNAL_DEFINITION_VERSION
                self.assertEqual(after.get("shadow_forward_eligible"), False if left_out else None)
                for key in ("score_trade", "decision", "signals", "signal_definition_version"):
                    self.assertEqual(after[key], before[key])
        cohorts = self.serving("ic.json")["cohorts"]
        dates = {version: next(row["signal_dates"] for row in cohorts[version]["rows"] if row["dimension"] == "all")
                 for version in (PUBLISHED[0], V5)}
        self.assertEqual(dates, {PUBLISHED[0]: 3, V5: 2})
        self.assertNotIn("shadow_forward_eligible", self.ledger()[0])

    def test_a_failing_trial_never_stops_the_published_profiles(self):
        earlier = {**module.score_row(self.rows[0], self.config, V5), "signal_date": "2026-11-20"}
        (self.root / "ledger").mkdir(parents=True)
        (self.root / "ledger" / "2026-11-20.jsonl").write_text(json.dumps(earlier) + "\n", encoding="utf-8")
        # In each step of its own, and once after half of the files are written.
        for target, name in ((module.v5, "market_inputs"), (module.v5, "score"), (module.v5, "trade_plan"),
                             (module, "version_review_report")):
            real = getattr(target, name)

            def broken(*args, **kwargs):
                if target is module.v5 or kwargs.get("trials"):
                    raise RuntimeError("trial\nboom")
                return real(*args, **kwargs)

            with self.subTest(name), patch.object(target, name, broken):
                dashboard, log = self.build()
                self.assertEqual(dashboard["scoring_versions"], PUBLISHED)
                self.assertEqual({row["scoring_version"] for row in self.ledger()}, set(PUBLISHED))
                self.assertEqual(self.serving("dashboard.json")["scoring_versions"], PUBLISHED)
                self.assertTrue(log.startswith("::error title="))
                self.assertEqual(log.count("\n"), 1)       # one annotation line, whatever the message holds
                self.assertIn(f"{V5} lỗi", log)
                self.assertIn("RuntimeError: trial boom", log)
                # What the trial recorded before stays recorded.
                self.assertEqual([row["scoring_version"] for row in self.ledger("2026-11-20")], [V5])

    def test_a_failing_watch_is_one_line_in_the_log_and_the_trial_stays(self):
        with patch.object(module.watched_indicators, "measure", side_effect=RuntimeError("watch\nboom")):
            dashboard, log = self.build()
        self.assertEqual(dashboard["scoring_versions"], [*PUBLISHED, V5])
        self.assertEqual(self.serving("ic.json")["watched_indicators"], {V5: None})
        self.assertTrue(log.startswith("::warning title="))
        self.assertEqual((log.count("\n"), "RuntimeError: watch boom" in log), (1, True))

    def test_a_day_whose_last_run_lost_the_trial_keeps_one_observation(self):
        # ADR-056 reads the official session from the ledger and refuses a day with two times:
        # rows of a trial left over from an intraday run would block every later run.
        self.rows = [{**row, "snap_time": "14:25"} for row in self.rows]
        self.build()
        self.assertEqual({(row["scoring_version"], row["snap_time"]) for row in self.ledger()},
                         {(version, "14:25") for version in [*PUBLISHED, V5]})
        self.rows = [{**row, "snap_time": "15:00"} for row in self.rows]
        with patch.object(module.v5, "score", side_effect=RuntimeError("boom")):
            self.build()
        self.assertEqual({(row["scoring_version"], row["snap_time"]) for row in self.ledger()},
                         {(version, "15:00") for version in PUBLISHED})

    def test_the_order_of_a_first_buy_is_kept_through_the_next_session(self):
        """Three runs over two sessions: the plan comes from the published row of the session before."""
        fresh = {"vnindex_drawdown_60d_pct": -3.0}
        self.rows = [{**row, **fresh, "signal_date": "2026-11-19", "ohlcv_as_of": "2026-11-19", "vnindex_as_of": "2026-11-18",
                      "snap_time": "15:00", "pe_ttm": 60.0, "idio_vol_60": 2.3} for row in self.rows]
        self.build()
        self.assertTrue(all("BUY" not in row["decision"] for row in self.ledger("2026-11-19") if row["scoring_version"] == V5))
        base = SsiV5Tests.sample(SsiV5Tests)
        def session(day, before, snap, **changes):
            return [{**row, **{key: base[key] for key in ("pe_ttm", "idio_vol_60")}, **fresh, "signal_date": day, "ohlcv_as_of": day,
                     "vnindex_as_of": before, "snap_time": snap, **changes} for row in self.rows]
        def plans(day):
            rows = [row for row in self.ledger(day) if row["scoring_version"] == V5 and row["decision"] == "BUY"]
            self.assertGreater(len(rows), 40)
            return {row["symbol"]: (row["trade_plan"]["reason"], row["indicator_evidence"]["entry"]) for row in rows}
        self.rows = session("2026-11-20", "2026-11-19", "15:00")
        self.build()
        evening = plans("2026-11-20")
        self.assertEqual({reason for reason, _ in evening.values()}, {"first_buy"})
        self.assertEqual(evening["S30"], ("first_buy", 48.0))          # 50.0 less half of an ATR of 4.0
        self.rows = session("2026-11-23", "2026-11-20", "10:30")
        self.build()
        self.assertEqual(plans("2026-11-23"), {symbol: ("order_open", entry) for symbol, (_, entry) in evening.items()})
        self.rows = session("2026-11-23", "2026-11-20", "15:00")
        self.build()
        self.assertEqual(plans("2026-11-23")["S30"], ("still_buy", 50.0))

    def test_a_failure_of_the_published_profiles_still_stops_the_run(self):
        with patch.object(module, "attach_outcomes", side_effect=RuntimeError("no prices")), \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(RuntimeError, "no prices"):
            module.build()


if __name__ == "__main__":
    unittest.main()
