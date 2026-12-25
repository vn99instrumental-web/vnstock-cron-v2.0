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
    "weights": {"risk": .175, "value": .175, "trend": .14, "earnings": .105, "position": .105, "orders": .20, "session": .10},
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
    """ADR-058, ADR-059: the v5 scorer on its own, and beside the published profiles."""

    @classmethod
    def setUpClass(cls):
        cls.config = config_with_trial()
        cls.weights = cls.config["profiles"][V5]["weights"]

    def sample(self, **overrides):
        """Inputs whose parts can be checked by hand: every line gives +-0.4, 0.5 or 0.6.

        The two ratios of placed orders sit half-way between 0 and +1 on a log scale."""
        shadow = {"zero_return_ratio_252": .10, "choppiness_14": 43.0, "squeeze_on": 1.0, "linreg_r2_20": .60,
                  "hurst_rs_126": .6}
        shadow.update(overrides.pop("shadow_features", {}))
        return {
            **SsiIndependentPipelineTests.sample(None), "idio_vol_60": 1.4, "pe_ttm": 10.0, "pb": 1.2, "adx": 30.0,
            "growth_profit_yoy": .10, "position_52w": .85,
            "order_size_ratio_10": math.sqrt(.78 * 1.05), "buy_demand_ratio_3": math.sqrt(1.75 * 2.2),
            "placed_orders_as_of": "2026-11-20", "ff_intra_ratio": .06, "active_buy_share": .60, "book_bid_share_3": .375,
            "shadow_features": shadow, **overrides,
        }

    def test_score_by_hand(self):
        row = module.score_row(self.sample(), self.config, V5)
        self.assertEqual(row["signals"], {
            "low_vol": 2.0,          # (1.7 - 1.4) / 0.6 = 0.5 of 4 points
            "zero_return": 2.0,      # (0.10 - 0.08) / 0.04 = 0.5 of 4
            "earnings_yield": 3.0,   # (1/10 - 0.07) / 0.05 = 0.6 of 5
            "pb_value": 1.5,         # (1.8 - 1.2) / 1.2 = 0.5 of 3
            "adx_level": 2.0,        # (30 - 24) / 12 = 0.5 of 4
            "choppiness": 1.0,       # (48 - 43) / 10 = 0.5 of 2
            "squeeze": -2.0,         # squeeze on = -1 of 2
            "linreg_fit": 1.0,       # (0.60 - 0.45) / 0.3 = 0.5 of 2
            "profit_growth": 2.0,    # 0.10 / 0.25 = 0.4 of 5
            "pos_52w": 2.0,          # 0.80 to 0.95 of the range = 0.5 of 4
            "order_size": 2.5,       # half-way from 0.78 to 1.05 on a log scale = 0.5 of 5
            "buy_demand": 1.5,       # half-way from 1.75 to 2.2 on a log scale = 0.5 of 3
            "foreign_session": 1.2,  # 0.06 / 0.15 = 0.4 of 3
            "active_buy": 1.0,       # (0.60 - 0.5) / 0.2 = 0.5 of 2
            "book_balance": -.5,     # (0.375 - 0.5) / 0.25 = -0.5 of 1
        })
        expected = {"risk": .5, "value": 4.5 / 8, "trend": .2, "earnings": .4, "position": .5, "orders": .5,
                    "session": 1.7 / 6}
        self.assertEqual(set(row["factors"]), set(expected))
        for group, value in expected.items():
            self.assertAlmostEqual(row["factors"][group], value, places=12)
        self.assertEqual(self.weights, {"risk": .175, "value": .175, "trend": .14, "earnings": .105, "position": .105,
                                        "orders": .20, "session": .10})
        # 100 x (.0875 + .0984375 + .028 + .042 + .0525 + .1 + .028333)
        self.assertEqual(row["score_trade"], 43.68)
        self.assertEqual((row["score_hold"], row["score_trade_core"], row["total_score"]), (43.68,) * 3)
        self.assertEqual((row["decision"], row["confidence"], row["n_supergroups_aligned"]), ("BUY", "HIGH", 5))
        self.assertAlmostEqual(sum(row["factor_contributions"].values()), row["score_trade"], places=2)

    def test_edges_of_every_part(self):
        cases = {
            "low_vol": ("idio_vol_60", {0.5: 4, 1.7: 0, 2.3: -4, 9.0: -4, None: None}),
            "zero_return": ("zero_return_ratio_252", {.12: 4, .08: 0, .04: -4, 0.0: -4, None: None}),
            # A loss is the worst earnings yield; a P/E of exactly 0 is a missing number.
            "earnings_yield": ("pe_ttm", {5.0: 5, 1 / .07: 0, 60.0: -5, -12.0: -5, 0.0: None, None: None}),
            "pb_value": ("pb", {.6: 3, 1.8: 0, 3.0: -3, -2.0: -3, 0.0: None, None: None}),
            "adx_level": ("adx", {36.0: 4, 24.0: 0, 12.0: -4, None: None}),
            "choppiness": ("choppiness_14", {38.0: 2, 48.0: 0, 58.0: -2, None: None}),
            "squeeze": ("squeeze_on", {1.0: -2, 0.0: 0, None: None}),
            "linreg_fit": ("linreg_r2_20", {.75: 2, .45: 0, .15: -2, None: None}),
            "profit_growth": ("growth_profit_yoy", {.25: 5, 0.0: 0, -.25: -5, 9.0: 5, None: None}),
            "pos_52w": ("position_52w", {1.0: 4, .95: 4, .94: 2, .8: 2, .79: 0, .65: 0, .64: -2, .35: -2, .34: 0,
                                         .2: 0, .19: 2, 0.0: 2, None: None}),
            "order_size": ("order_size_ratio_10", {1.05: 5, .78: 0, .78 ** 2 / 1.05: -5, 3.0: 5, 0.0: None, None: None}),
            "buy_demand": ("buy_demand_ratio_3", {2.2: 3, 1.75: 0, 1.75 ** 2 / 2.2: -3, 1.0: -3, 0.0: None, None: None}),
            "foreign_session": ("ff_intra_ratio", {.15: 3, 0.0: 0, -.15: -3, .9: 3, None: None}),
            "active_buy": ("active_buy_share", {.7: 2, .5: 0, .3: -2, 0.0: -2, None: None}),
            "book_balance": ("book_bid_share_3", {.75: 1, .5: 0, .25: -1, 1.0: 1, None: None}),
        }
        self.assertEqual(set(cases), {signal.key for signal in v5.SIGNALS})
        for signal in v5.SIGNALS:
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

    def test_missing_input_is_left_out_not_zero_filled(self):
        row = module.score_row(self.sample(idio_vol_60=None, growth_profit_yoy=None), self.config, V5)
        self.assertEqual((row["signal_coverage"], row["signal_count"]), (13, 15))
        self.assertEqual(row["missing_signals"], ["low_vol", "profit_growth"])
        self.assertAlmostEqual(row["factors"]["risk"], .5, places=12)      # from zero_return alone
        self.assertIsNone(row["factors"]["earnings"])
        self.assertAlmostEqual(row["available_weight"], .895, places=6)
        self.assertEqual(row["score_trade"], round(100 * (.0875 + .0984375 + .028 + .0525 + .1 + .17 / 6) / .895, 2))
        with self.assertRaisesRegex(ValueError, "NO_AVAILABLE_SSI_SCORING_FACTORS"):
            v5.score({}, self.weights)

    def test_the_session_group_needs_foreign_flow_and_one_more_input(self):
        gone = dict.fromkeys(("ff_intra_ratio", "active_buy_share", "book_bid_share_3"))
        cases = {  # inputs present -> group, light
            ("ff_intra_ratio", "active_buy_share"): (2.2 / 5, "favourable"),
            ("ff_intra_ratio", "book_bid_share_3"): (.7 / 4, "neutral"),
            ("active_buy_share", "book_bid_share_3"): (None, None),
            ("ff_intra_ratio",): (None, None),
            (): (None, None),
        }
        for present, (value, light) in cases.items():
            with self.subTest(present=present):
                row = module.score_row(self.sample(**{key: None for key in gone if key not in present}), self.config, V5)
                self.assertEqual(row["session_light"], light)
                if value is None:
                    self.assertIsNone(row["factors"]["session"])
                    self.assertAlmostEqual(row["available_weight"], .9, places=6)
                else:
                    self.assertAlmostEqual(row["factors"]["session"], value, places=12)
        # One of the two readings of placed orders is enough for their group.
        row = module.score_row(self.sample(buy_demand_ratio_3=None), self.config, V5)
        self.assertAlmostEqual(row["factors"]["orders"], .5, places=12)

    def test_the_light_is_the_session_group_and_nothing_else(self):
        for value, light in {1.0: "favourable", .3: "favourable", .2999: "neutral", 0.0: "neutral", -.2999: "neutral",
                             -.3: "adverse", -1.0: "adverse", None: None}.items():
            with self.subTest(value=value):
                self.assertEqual(v5.session_light({**dict.fromkeys(v5.GROUPS, .9), "session": value}), light)
        row = module.score_row(self.sample(ff_intra_ratio=-.15, active_buy_share=.3, book_bid_share_3=.25), self.config, V5)
        self.assertEqual((row["factors"]["session"], row["session_light"]), (-1.0, "adverse"))
        # It moves the score by its own weight only: from +1.7/6 to -1 of a tenth.
        self.assertAlmostEqual(43.68 - row["score_trade"], 10 * (1 + 1.7 / 6), places=1)

    def test_high_confidence_needs_half_of_the_groups_of_the_scorer(self):
        result = {"available_weight": .9, "n_aligned": 3}
        self.assertEqual(module._confidence(result), "HIGH")                       # 3 of the 6 v4 groups
        self.assertEqual(module._confidence(result, len(v5.GROUPS)), "MEDIUM")     # 3 of 7
        self.assertEqual(module._confidence({**result, "n_aligned": 4}, len(v5.GROUPS)), "HIGH")

    def test_row_keeps_the_ledger_shape_and_leaves_v4_fields_empty(self):
        old = module.score_row(self.sample(), self.config, PUBLISHED[0])
        new = module.score_row(self.sample(), self.config, V5)
        self.assertEqual(set(new) - set(old), {"signal_groups", "session_light"})
        self.assertEqual(set(old) - set(new), set())
        for key in (*module.V4_ONLY_ROW_FIELDS, "trade_extras_points", "confluence_bonus", "extras_guard"):
            self.assertIsNone(new[key], key)
        self.assertEqual((new["hold_factors"], new["legacy_signals"]), ({}, {}))
        self.assertEqual(new["signal_groups"], v5.SIGNAL_GROUPS)
        self.assertEqual(list(new["signals"]), list(new["signal_groups"]))
        self.assertEqual(set(new["factors"]), set(self.weights))
        self.assertEqual(new["signal_definition_version"], "ssi-v5-signal-defs-2")
        # The raw value behind every signal is on the row; the v4 rows carry none of its own inputs.
        self.assertEqual(set(new["indicator_evidence"]) - set(old["indicator_evidence"]),
                         {*v5.SHADOW_INPUTS, *v5.OWN_INPUTS})
        self.assertEqual(new["indicator_evidence"]["placed_orders_as_of"], "2026-11-20")
        for signal in v5.SIGNALS:
            self.assertIn(signal.field, new["indicator_evidence"])
        self.assertNotIn("hurst_rs_126", new["indicator_evidence"])

    def test_the_analysis_tab_of_v5_lists_its_own_inputs_only(self):
        from scripts.signal_outcome_analysis import variables
        profiles = self.config["profiles"]
        self.assertTrue(all(module.analysis_inputs(profiles[version]) is None for version in PUBLISHED))
        inputs = module.analysis_inputs(profiles[V5])
        row = module.score_row(self.sample(adtv_20d_bil=120.0, market_cap_bil=9000.0), self.config, V5)
        self.assertEqual(set(variables(row, inputs)), {
            *(f"s_{signal.key}" for signal in v5.SIGNALS), *(f"trade_{group}_norm" for group in self.weights),
            *(signal.field for signal in v5.SIGNALS), "adtv_20d_bil", "market_cap_bil", "n_supergroups_aligned",
        })

    def test_the_market_regime_changes_no_v5_score(self):
        down = {"vnindex_close": 900, "vnindex_ema20": 950, "vnindex_ema50": 1000, "vnindex_ema200": 1100,
                "vnindex_return_20d": -8}
        up, bear = (module.score_row(self.sample(**extra), self.config, V5) for extra in ({}, down))
        self.assertNotEqual(up["regime"], bear["regime"])
        self.assertEqual(up["score_trade"], bear["score_trade"])

    def test_a_shadow_field_enters_no_published_score(self):
        strong = {"zero_return_ratio_252": 0.0, "choppiness_14": 70.0, "squeeze_on": 0.0, "linreg_r2_20": 0.0}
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
        old_groups = {"risk": .25, "value": .25, "trend": .20, "earnings": .15, "position": .15}
        for weights in ({"risk": 1.0}, old_groups, {**self.weights, "risk": .30}, {**self.weights, "risk": -.175, "value": .525}):
            with self.subTest(weights=weights), self.assertRaisesRegex(ValueError, "SSI_V5_WEIGHT"):
                module.score_row(self.sample(), changed(weights=weights), V5)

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
        self.assertEqual((summary["signal_count"], summary["full_17_signal_rows"]), (15, 80))
        self.assertEqual(dashboard["summary"]["signal_count"], 17)
        self.assertEqual(len(self.ledger()), 80 * 4)
        ic = self.serving("ic.json")
        self.assertEqual([entry["version"] for entry in ic["version_review"]["versions"]], PUBLISHED)
        self.assertEqual([entry["version"] for entry in ic["version_review"]["trials"]], [V5])
        self.assertEqual({row["version"] for row in ic["shadow"]["rows"]}, set(PUBLISHED))
        self.assertTrue((self.root / "serving" / "today" / f"{V5}.json").exists())
        # The trial's history is in its own file only, so the bundle does not grow with it.
        for version in [*PUBLISHED, V5]:
            rows = self.serving(f"history/{version}.json")["rows"]
            self.assertEqual({row["pred_id"] for row in rows}, {row["pred_id"] for row in self.ledger() if row["scoring_version"] == version})
            self.assertEqual(self.serving("dashboard.json")["versions"][version]["history"], [] if version == V5 else rows)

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
        self.assertEqual(self.serving("ic.json")["version_review"]["trials"], [])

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
        # Once while scoring, once after half of the files are written.
        for target, name in ((module.v5, "score"), (module, "version_review_report")):
            real = getattr(target, name)

            def broken(*args, **kwargs):
                if name == "score" or kwargs.get("trials"):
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

    def test_a_failure_of_the_published_profiles_still_stops_the_run(self):
        with patch.object(module, "attach_outcomes", side_effect=RuntimeError("no prices")), \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(RuntimeError, "no prices"):
            module.build()


if __name__ == "__main__":
    unittest.main()
