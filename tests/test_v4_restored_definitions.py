"""ADR-025: parts of the old v4 scorer restored in both engines.

Each test runs the SSI and the Gen 6 calculation on the same input and checks
they agree, plus the old v4 values the definitions come from.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from scripts import ssi_independent_pipeline as ssi
from scripts.ssi_raw_features import (
    foreign_momentum as ssi_momentum, foreign_room_features, valuation_features,
)
from scripts.vnstock6_market_factors import foreign_momentum as gen6_momentum
from scripts.vnstock6_market_factors import foreign_score
from scripts.vnstock6_signal_definitions import SIGNAL_DEFINITIONS as GEN6_DEFINITIONS
from scripts.vnstock6_signal_definitions import tape_session
from scripts.vnstock6_v4_scoring import buy_pressure_points, ff_intra_flag_points
from scripts.vnstock6_v4_scoring import factor_values as gen6_factors
from scripts.vnstock6_v4_scoring import score_profile as gen6_score
from scripts.vnstock6_v4_scoring import session_fraction as gen6_fraction
from scripts.vnstock6_v4_scoring import signal_values as gen6_signals

ROOT = Path(__file__).resolve().parents[1]
BN = 1_000_000_000


def foreign_rows(nets: list[float]) -> list[dict]:
    """FHSC-shaped rows, newest first, as the provider returns them."""
    rows = [
        {"date": f"2026-11-{index + 1:02d}", "net": {"total": {"value": value}},
         "buy": {"total": {"value": max(value, 0) + BN}}, "sell": {"total": {"value": max(-value, 0) + BN}}}
        for index, value in enumerate(nets)
    ]
    return list(reversed(rows))


def tape_row(buys: int, sells: int, unclassified: int = 0, **overrides) -> dict:
    row = {
        "trading_date": "2026-12-22", "observed_at": "2026-12-22T14:25:30+07:00",
        "total_buy_trade": buys, "total_sell_trade": sells, "unclassified_trade": unclassified,
        "total_buy_trade_volume": buys * 100, "total_sell_trade_volume": sells * 100,
        "captured_volume": (buys + sells) * 100, "reference_cumulative_volume": (buys + sells) * 100,
        "pre_join_volume": 0, "missed_volume": 0, "inconsistent": 0, "no_cumulative_ticks": 0,
        "complete": True,
    }
    row.update(overrides)
    return row


class DefinitionContractTests(unittest.TestCase):
    def test_both_engines_declare_the_same_definitions(self):
        self.assertEqual(ssi.SIGNAL_DEFINITIONS, GEN6_DEFINITIONS)
        self.assertEqual(ssi.SIGNAL_DEFINITION_VERSION, "ssi-signal-defs-6")


class ForeignMomentumTests(unittest.TestCase):
    def test_trend_and_acceleration_match_old_snapshot_in_both_engines(self):
        nets = [(-3 + index * .5) * BN for index in range(25)]  # rising every session
        rows = foreign_rows(nets)
        expected = {"foreign_trend_20d": .5, "foreign_accel_5v20": 3.75, "foreign_momentum_rows": 20}
        self.assertEqual(ssi_momentum(rows), expected)
        self.assertEqual(gen6_momentum(sorted(rows, key=lambda row: row["date"])[-20:]), expected)

    def test_fewer_than_five_sessions_has_no_momentum(self):
        rows = foreign_rows([BN, 2 * BN, 3 * BN, 4 * BN])
        self.assertIsNone(ssi_momentum(rows)["foreign_trend_20d"])
        self.assertIsNone(gen6_momentum(rows)["foreign_trend_20d"])

    def test_ff_net_adds_plus_minus_five_and_stays_within_six(self):
        cases = {
            # rising inflow: stance +10 (strong, aligned) + momentum +5 -> 15/15*6
            "rising": ([(1 + index * .2) * BN for index in range(20)], 6.0),
            # falling outflow: stance -10 - 5 -> -6
            "falling": ([(-1 - index * .2) * BN for index in range(20)], -6.0),
            # flat inflow: stance only, no momentum -> 10/15*6
            "flat": ([BN] * 20, 4.0),
        }
        for name, (nets, expected) in cases.items():
            with self.subTest(case=name):
                rows = foreign_rows(nets)
                row = {**ssi_feature_row(rows)}
                self.assertEqual(ssi._foreign_signal(row), expected)
                self.assertEqual(foreign_score(rows)[0], expected)


def ssi_feature_row(rows: list[dict]) -> dict:
    from scripts.ssi_raw_features import flow_features
    return flow_features(rows, [], [], [], [], signal_date=sorted(row["date"] for row in rows)[-1], current_price=10)


class VolumeRatioTests(unittest.TestCase):
    BANDS = {2.1: 3, 2.0: 1, 1.6: 1, 1.5: 0, 1.0: 0, .7: 0, .69: -1, .5: -1, .49: -3}

    def test_old_five_bands_in_both_engines(self):
        for ratio, expected in self.BANDS.items():
            with self.subTest(ratio=ratio):
                ssi_value = ssi.independent_signals({"vol_ma_ratio": ratio}, "UPTREND")["vol_ratio_h"]
                gen6_value = gen6_signals({"vol_ma_ratio": ratio}, {}, "UPTREND", {}, "15:00")["s_vol_ratio_h"]
                self.assertEqual(ssi_value, expected)
                self.assertEqual(gen6_value, expected)

    def test_vol_ratio_scores_in_hold_breakout_only(self):
        signals = {"dist_52w": 4.0, "trend_st": 4.0, "vol_ratio_h": 3.0}
        gen6 = {f"s_{key}": value for key, value in signals.items()}
        for extras, hold_expected, trade_expected in ((True, 1.0, 1.0), (False, 1.0, 1.0)):
            ssi_hold = ssi.factor_values(signals, "hold", include_extras=extras)["breakout"]
            ssi_trade = ssi.factor_values(signals, "trade", include_extras=extras)["breakout"]
            self.assertEqual(ssi_hold, gen6_factors(gen6, extras, "hold")["breakout"])
            self.assertEqual(ssi_trade, gen6_factors(gen6, extras, "trade")["breakout"])
        weak = {"dist_52w": 0.0, "trend_st": 0.0, "vol_ratio_h": -3.0}
        self.assertAlmostEqual(ssi.factor_values(weak, "hold")["breakout"], -3 / 11)
        self.assertAlmostEqual(ssi.factor_values(weak, "hold", include_extras=False)["breakout"], -3 / 7)
        self.assertEqual(ssi.factor_values(weak, "trade")["breakout"], 0.0)
        self.assertIsNone(ssi.factor_values({"dist_52w": 4.0, "trend_st": 4.0}, "hold")["breakout"])


class TradeExtrasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = json.loads((ROOT / "config" / "ssi_independent.json").read_text(encoding="utf-8"))

    def test_session_fraction_follows_old_continuous_session(self):
        expected = {"09:00": 0.0, "09:15": 0.0, "10:00": .2, "11:30": .6, "12:10": .6, "13:00": .6,
                    "13:25": .7111, "14:25": .9778, "14:30": 1.0, "16:31": 1.0}
        for snap, fraction in expected.items():
            with self.subTest(snap=snap):
                self.assertEqual(ssi.session_fraction(snap), fraction)
                self.assertEqual(gen6_fraction(snap), fraction)

    def test_intraday_foreign_flag(self):
        cases = (
            (12 * BN, .10, "14:25", 3), (-12 * BN, -.10, "14:25", -3),
            (12 * BN, .07, "14:25", 0), (9 * BN, .20, "14:25", 0),
            (12 * BN, .10, "09:40", 0),  # before 35% of the session
            (None, .10, "14:25", 0),
        )
        for net, ratio, snap, expected in cases:
            with self.subTest(net=net, ratio=ratio, snap=snap):
                row = {"ff_intra_net": net, "ff_intra_ratio": ratio, "snap_time": snap}
                self.assertEqual(ssi.ff_intra_flag_points(row), expected)
                self.assertEqual(ff_intra_flag_points(net, ratio, snap), expected)

    def test_buy_pressure_from_tape_counts(self):
        from scripts.ssi_raw_features import tape_depth_features
        cases = (
            (tape_row(60, 40), 1.2, 4), (tape_row(40, 60), 1.2, -4), (tape_row(50, 50), 1.2, 0),
            (tape_row(60, 40), .9, 0),  # volume below the 20-session average
            (tape_row(30, 15), 1.2, 0),  # fewer than 50 trades
            (tape_row(60, 40, missed_volume=500, complete=False), 1.2, 0),  # tape not usable
        )
        for row, volume_ratio, expected in cases:
            with self.subTest(row=row, volume_ratio=volume_ratio):
                envelope = {"status": "success", "rows": [row]}
                ssi_tape = tape_depth_features(envelope, [], "2026-12-22", 10)
                gen6_tape = tape_session(envelope, "2026-12-22")
                self.assertEqual(
                    {key: ssi_tape[key] for key in ssi_tape if key.startswith("of_tape_")},
                    {key: gen6_tape[key] for key in gen6_tape if key.startswith("of_tape_")},
                )
                self.assertEqual(ssi.buy_pressure({**ssi_tape, "vol_ma_ratio": volume_ratio})[0], expected)
                self.assertEqual(buy_pressure_points(gen6_tape, volume_ratio)[0], expected)

    def test_extras_and_guard_match_between_engines(self):
        thresholds = self.config["decision_thresholds"]
        factor_sets = {
            # core about 24 + confluence 5: the old guard keeps it NEUTRAL
            "guard_buy": {"mean_reversion": .35, "breakout": .35, "flow": .35, "fundamental": .0, "growth": .0, "context": None},
            # core about 48 + confluence + extras -> STRONG BUY guarded to BUY
            "guard_strong_buy": {"mean_reversion": .66, "breakout": .3, "flow": .3, "fundamental": .3, "growth": .3, "context": None},
            "plain_sell": {"mean_reversion": -.5, "breakout": -.5, "flow": -.5, "fundamental": -.2, "growth": 0, "context": None},
        }
        extras_cases = (
            {"ff_intra_flag_pts": 0, "of_bp_pts": 0},
            {"ff_intra_flag_pts": 3, "of_bp_pts": 4},
            {"ff_intra_flag_pts": -3, "of_bp_pts": -4},
        )
        for ssi_version, gen6_version in (
            ("ssi-v4.17-independent", "v6.4.17"), ("ssi-v4.18-independent", "v6.4.18"),
            ("ssi-v4.19-shadow-independent", "v6.4.19-shadow"),
        ):
            profile = self.config["profiles"][ssi_version]
            for name, factors in factor_sets.items():
                for extras in extras_cases:
                    with self.subTest(version=ssi_version, factors=name, extras=extras):
                        trade = ssi.score_factors(factors, "UPTREND", profile["weights"], bonus=profile["extras"])
                        final = ssi.finalize_trade(trade, extras, thresholds, enabled=profile["extras"])
                        gen6 = gen6_score(gen6_version, factors, "UPTREND", factors, extras)
                        self.assertEqual(final["score"], gen6["score_trade"])
                        self.assertEqual(final["decision"], gen6["decision"])
                        self.assertEqual(final["extras_guard"], gen6["extras_guard"])
                        self.assertEqual(trade["core_score"], gen6["score_trade_core"])
                        # contributions + confluence + extras add up to the score
                        total = sum(trade["contributions"].values()) + trade["confluence_bonus"] + final["extras_points"]
                        self.assertAlmostEqual(round(max(-100, min(100, total)), 2), final["score"], places=6)
                        if not profile["extras"]:
                            self.assertEqual(final["extras_points"], 0)
                            self.assertIsNone(final["extras_guard"])

    def test_guard_cases(self):
        thresholds = self.config["decision_thresholds"]
        weights = self.config["profiles"]["ssi-v4.18-independent"]["weights"]
        trade = ssi.score_factors(
            {"mean_reversion": .35, "breakout": .35, "flow": .35, "fundamental": 0, "growth": 0, "context": None},
            "UPTREND", weights, bonus=True,
        )
        self.assertLess(trade["core_score"], 25)
        final = ssi.finalize_trade(trade, {"ff_intra_flag_pts": 3, "of_bp_pts": 4}, thresholds, enabled=True)
        self.assertGreaterEqual(final["score"], 25)
        self.assertEqual(final["decision"], "NEUTRAL")
        self.assertEqual(final["extras_guard"], "BUY→NEUTRAL")
        strong = ssi.score_factors(
            {"mean_reversion": .66, "breakout": .3, "flow": .3, "fundamental": .3, "growth": .3, "context": None},
            "UPTREND", weights, bonus=True,
        )
        self.assertLess(strong["core_score"], 50)
        self.assertGreaterEqual(strong["core_score"], 25)
        final = ssi.finalize_trade(strong, {"ff_intra_flag_pts": 0, "of_bp_pts": 0}, thresholds, enabled=True)
        self.assertGreaterEqual(final["score"], 50)
        self.assertEqual((final["decision"], final["extras_guard"]), ("BUY", "SB→BUY"))


class DisplayFieldTests(unittest.TestCase):
    def test_valuation_from_price_shares_and_ttm(self):
        result = valuation_features(25, 1_000_000_000, {"net_profit_ttm": 2e12, "equity_parent_latest": 20e12})
        self.assertEqual(result, {
            "listed_shares": 1e9, "market_cap_bil": 25_000.0, "eps_ttm": 2_000.0, "pe_ttm": 12.5,
            "pb": 1.25, "book_value_per_share": 20_000.0,
        })
        loss = valuation_features(25, 1e9, {"net_profit_ttm": -1e12, "equity_parent_latest": 20e12})
        self.assertEqual(loss["pe_ttm"], -25.0)
        missing = valuation_features(25, None, {"net_profit_ttm": 2e12})
        self.assertIsNone(missing["market_cap_bil"])
        self.assertIsNone(missing["pe_ttm"])

    def test_foreign_room(self):
        row = {"date": "2026-12-22", "remain_foreign_room": 100, "total_foreign_room": 400}
        result = foreign_room_features([row], "2026-12-22")
        self.assertEqual(result["foreign_room_remaining_pct"], 25.0)
        self.assertEqual(result["foreign_room_as_of"], "2026-12-22")
        # intraday: no row for the running session, the latest earlier session is shown
        earlier = foreign_room_features([row, {**row, "date": "2026-12-19", "remain_foreign_room": 300}], "2026-12-23")
        self.assertEqual((earlier["foreign_room_remaining_pct"], earlier["foreign_room_as_of"]), (25.0, "2026-12-22"))
        self.assertIsNone(foreign_room_features([row], "2026-12-21")["foreign_room_remaining_pct"])
        bad = foreign_room_features([{**row, "remain_foreign_room": 500}], "2026-12-22")
        self.assertIsNone(bad["foreign_room_remaining_pct"])


class CalculationLabelTests(unittest.TestCase):
    def test_gen6_rows_carry_the_label_the_candidate_validator_accepts(self) -> None:
        # The pipeline imports vnstock, so read its source instead of importing it.
        from scripts.validate_vnstock6_candidate import GEN6_CALCULATION_VERSION

        source = (ROOT / "scripts" / "vnstock6_native_pipeline.py").read_text(encoding="utf-8")
        row_label = '"calculation_engine": "vnstock_quant+gen6_v4_profiles", "calculation_version": "%s"'
        self.assertIn(row_label % GEN6_CALCULATION_VERSION, source)


if __name__ == "__main__":
    unittest.main()
