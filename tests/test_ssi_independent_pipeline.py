from __future__ import annotations

import copy
import importlib.util
import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path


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


class SsiIndependentPipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = json.loads((ROOT / "config" / "ssi_independent.json").read_text(encoding="utf-8"))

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
        self.assertEqual(self.config["scoring_versions"], [
            "ssi-v4.19-shadow-independent",
            "ssi-v4.18-independent",
            "ssi-v4.17-independent",
        ])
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
        self.assertEqual(len({row["pred_id"] for row in rows}), 3)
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
if __name__ == "__main__":
    unittest.main()
