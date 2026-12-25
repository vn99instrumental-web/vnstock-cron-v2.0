"""ADR-030: low idiosyncratic volatility as a shadow score (no production effect)."""
from __future__ import annotations

import json
import math
import statistics
import unittest
from datetime import date, timedelta
from pathlib import Path

from scripts import ssi_independent_pipeline as ssi
from scripts.forward_ic_snapshot import shadow_comparison
from scripts.ssi_raw_features import IDIO_VOL_FIELDS, idiosyncratic_volatility

ROOT = Path(__file__).resolve().parents[1]
SIGNAL_DATE = "2026-12-22"


def sessions(count: int, end: str = SIGNAL_DATE) -> list[str]:
    """``count`` weekdays ending the day before ``end`` (oldest first)."""
    days: list[str] = []
    day = date.fromisoformat(end) - timedelta(days=1)
    while len(days) < count:
        if day.weekday() < 5:
            days.append(day.isoformat())
        day -= timedelta(days=1)
    return sorted(days)


def bars(dates: list[str], returns: list[float], start: float = 100.0) -> list[dict]:
    closes, rows = [start], [{"date": dates[0], "close": start}]
    for day, ret in zip(dates[1:], returns):
        closes.append(closes[-1] * (1 + ret))
        rows.append({"date": day, "close": closes[-1]})
    return rows


def index_returns(count: int) -> list[float]:
    return [(.012 if i % 3 == 0 else -.007 if i % 3 == 1 else .003) + .001 * math.sin(i) for i in range(count)]


def noise(count: int, size: float) -> list[float]:
    return [size * math.sin(1.7 * i + .3) for i in range(count)]


def reference(stock: list[float], index: list[float]) -> tuple[float, float]:
    """Independent OLS residual std (population) in percent, and beta."""
    beta = statistics.covariance(index, stock) / statistics.variance(index)
    alpha = statistics.fmean(stock) - beta * statistics.fmean(index)
    residuals = [s - alpha - beta * i for s, i in zip(stock, index)]
    return statistics.pstdev(residuals) * 100, beta


class IdiosyncraticVolatilityTests(unittest.TestCase):
    def setUp(self):
        self.dates = sessions(80)
        self.index_ret = index_returns(79)
        self.index = bars(self.dates, self.index_ret, 1000.0)

    def test_matches_an_independent_ols_on_the_last_60_returns(self):
        stock_ret = [1.3 * r + e for r, e in zip(self.index_ret, noise(79, .015))]
        result = idiosyncratic_volatility(bars(self.dates, stock_ret), self.index, SIGNAL_DATE)
        expected_vol, expected_beta = reference(stock_ret[-60:], self.index_ret[-60:])
        self.assertEqual(result["idio_vol_pairs"], 60)
        self.assertEqual(result["idio_vol_as_of"], self.dates[-1])
        self.assertAlmostEqual(result["idio_vol_60"], expected_vol, places=5)
        self.assertAlmostEqual(result["beta_60"], expected_beta, places=5)

    def test_a_stock_that_only_follows_the_index_has_no_own_volatility(self):
        stock_ret = [2 * r for r in self.index_ret]
        result = idiosyncratic_volatility(bars(self.dates, stock_ret), self.index, SIGNAL_DATE)
        self.assertAlmostEqual(result["idio_vol_60"], 0.0, places=6)
        self.assertAlmostEqual(result["beta_60"], 2.0, places=6)

    def test_the_signal_day_bar_never_counts(self):
        stock = bars(self.dates, [r + e for r, e in zip(self.index_ret, noise(79, .01))])
        base = idiosyncratic_volatility(stock, self.index, SIGNAL_DATE)
        today_stock = stock + [{"date": SIGNAL_DATE, "close": stock[-1]["close"] * 1.07}]
        today_index = self.index + [{"date": SIGNAL_DATE, "close": self.index[-1]["close"] * .97}]
        self.assertEqual(idiosyncratic_volatility(today_stock, today_index, SIGNAL_DATE), base)

    def test_too_little_history_gives_none(self):
        dates = self.dates[-40:]
        stock = bars(dates, noise(39, .02))
        result = idiosyncratic_volatility(stock, bars(dates, self.index_ret[-39:], 1000.0), SIGNAL_DATE)
        self.assertEqual((result["idio_vol_60"], result["beta_60"], result["idio_vol_pairs"]), (None, None, 39))

    def test_only_dates_both_series_have_and_no_artifact_jumps(self):
        stock_ret = [r + e for r, e in zip(self.index_ret, noise(79, .012))]
        stock = bars(self.dates, stock_ret)
        # A unit artifact: one close 1000x larger is left out with its two pairs.
        broken = [dict(row) for row in stock]
        broken[-30]["close"] *= 1000
        self.assertEqual(idiosyncratic_volatility(broken, self.index, SIGNAL_DATE)["idio_vol_pairs"], 58)
        # A session missing from the index is skipped, not paired across.
        index_gap = [row for row in self.index if row["date"] != self.dates[-10]]
        self.assertEqual(idiosyncratic_volatility(stock, index_gap, SIGNAL_DATE)["idio_vol_pairs"], 60)
        self.assertEqual(idiosyncratic_volatility(stock, index_gap, SIGNAL_DATE)["idio_vol_as_of"], self.dates[-1])

    def test_fields_reach_the_evidence(self):
        for field in IDIO_VOL_FIELDS:
            self.assertIn(field, ssi.INDICATOR_EVIDENCE_FIELDS)


class LowVolPointsTests(unittest.TestCase):
    def test_bands(self):
        cases = {None: None, .2: 4, 1.5: 4, 1.5001: 0, 2.0: 0, 2.0001: -4, 4.5: -4}
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(ssi.low_vol_points({"idio_vol_60": value}), expected)


class ShadowScoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = json.loads((ROOT / "config" / "ssi_independent.json").read_text(encoding="utf-8"))
        # The shadow adds points to the v4 formula; v5 scores idio_vol_60 itself (ADR-058).
        cls.v4_profiles = [version for version, profile in cls.config["profiles"].items()
                           if ssi.profile_scorer(profile) == ssi.V4_SCORER]

    def sample(self, **overrides):
        row = {
            "symbol": "FPT", "signal_date": "2026-11-23", "snap_time": "15:30",
            "snapshot_at": "2026-11-23T15:30:00+07:00", "market_source": "SSI", "fundamental_source": "FHSC",
            "raw_release_id": "20261123T083000Z-deadbeef", "ohlcv_as_of": "2026-11-23",
            "price": 100, "willr_14": -50, "bb_position": .5, "price_vs_ema200_pct": 0,
            "relative_return_20d": 0, "position_52w": .5, "adx": 20, "supertrend": 95,
            "vol_ma_ratio": 1.0, "of_vol_spike_pct": 0, "adtv_20d_bil": 100,
            "ratio_roe": .15, "ratio_roa": .06, "ratio_gross_margin": .2,
            "ratio_net_margin": .1, "ratio_current": 1.2, "ratio_debt_equity": 1.0,
            "growth_revenue_yoy": .05, "growth_profit_yoy": .05,
            "cash_flow_operating": 10, "cash_flow_quality": 1.0,
            "vnindex_close": 1200, "vnindex_ema20": 1150, "vnindex_ema50": 1100,
            "vnindex_ema200": 1000, "vnindex_return_20d": 5,
            "fundamental_metrics": {"industry": "Technology"},
        }
        row.update(overrides)
        return row

    def test_production_fields_do_not_depend_on_the_shadow_input(self):
        production = ("score_trade", "decision", "score_hold", "signals", "factors", "factor_contributions",
                      "confluence_bonus", "trade_extras_points", "score_trade_legacy", "decision_legacy",
                      "signal_definition_version", "signal_definitions", "signal_count")
        self.assertEqual(len(self.v4_profiles), 3)
        for version in self.v4_profiles:
            without = ssi.score_row(self.sample(), self.config, version)
            for value in (.5, 1.8, 3.0):
                with self.subTest(version=version, value=value):
                    shadow = ssi.score_row(self.sample(idio_vol_60=value), self.config, version)
                    self.assertEqual({key: shadow[key] for key in production}, {key: without[key] for key in production})
                    self.assertEqual(set(shadow["signals"]), set(ssi.SIGNAL_SPANS))

    def test_shadow_score_adds_the_points_to_the_core(self):
        for version in self.v4_profiles:
            for value, points in ((.5, 4), (1.8, 0), (3.0, -4), (None, None)):
                with self.subTest(version=version, value=value):
                    row = ssi.score_row(self.sample(idio_vol_60=value), self.config, version)
                    self.assertEqual(row["low_vol_points"], points)
                    self.assertAlmostEqual(row["score_trade_lowvol"], row["score_trade"] + (points or 0), places=2)
                    self.assertEqual(row["_lowvol_delta"], round(row["score_trade_lowvol"] - row["score_trade"], 2))
                    if not points:
                        self.assertEqual((row["score_trade_lowvol"], row["decision_lowvol"]), (row["score_trade"], row["decision"]))
                    self.assertEqual(row["shadow_contract"]["adr"], "ADR-030")
                    self.assertFalse(row["shadow_contract"]["production_effect"])
                    self.assertEqual(row["indicator_evidence"]["idio_vol_60"], value)

    def test_extras_guard_sees_the_shadow_points_as_core(self):
        thresholds = self.config["decision_thresholds"]
        trade = {"raw_score": 22.0, "core_score": 22.0, "confluence_bonus": 0}
        extras = {"ff_intra_flag_pts": 3, "of_bp_pts": 4}
        # Production: core 22 < 25, extras lift to 29 but cannot create a BUY.
        self.assertEqual(ssi.finalize_trade(trade, extras, thresholds, enabled=True)["decision"], "NEUTRAL")
        # Shadow: +4 makes the core 26, so the same extras keep the BUY.
        shadow = {**trade, "raw_score": 26.0, "core_score": 26.0}
        self.assertEqual(ssi.finalize_trade(shadow, extras, thresholds, enabled=True)["decision"], "BUY")


class ShadowComparisonTests(unittest.TestCase):
    def rows(self, days, *, candidate=True, version="v", snap="15:00"):
        out = []
        for day in days:
            for rank in range(6):
                ret = float(rank)
                row = {"scoring_version": version, "symbol": f"S{rank}", "signal_date": day, "snap_time": snap,
                       "score_trade": -ret, "ret_5d": ret,
                       "indicator_evidence": {"idio_vol_60": 6.0 - rank}}
                if candidate:
                    row["score_trade_lowvol"] = ret
                out.append(row)
        return out

    def compare(self, rows):
        return shadow_comparison(
            rows, versions=["v"], baseline="score_trade", candidate="score_trade_lowvol",
            inputs={"idio_vol_60": lambda row: row["indicator_evidence"].get("idio_vol_60")}, horizons=(5,),
        )

    def test_same_rows_both_scores_and_inputs(self):
        days = ["2026-12-01", "2026-12-02", "2026-12-03"]
        # Rows without the shadow field (before ADR-030) never enter the sample.
        rows = self.rows(days) + self.rows(["2026-11-28"], candidate=False)
        [result] = self.compare(rows)
        self.assertEqual((result["baseline_ic"], result["candidate_ic"], result["delta"]), (-1.0, 1.0, 2.0))
        self.assertEqual((result["days"], result["days_better"], result["n"]), (3, 3, 18))
        self.assertEqual(result["first_signal_date"], "2026-12-01")
        self.assertEqual(result["inputs"], {"idio_vol_60": -1.0})

    def test_fewer_than_three_days_reports_days_without_ic(self):
        [result] = self.compare(self.rows(["2026-12-01", "2026-12-02"]))
        self.assertEqual((result["baseline_ic"], result["candidate_ic"], result["delta"], result["days"]),
                         (None, None, None, 2))

    def test_a_later_shadow_run_of_the_same_session_is_used(self):
        days = ["2026-12-01", "2026-12-02", "2026-12-03"]
        early = self.rows(days, candidate=False, snap="15:00")
        late = self.rows(days, snap="15:00")
        [result] = self.compare(early + late)
        self.assertEqual((result["days"], result["candidate_ic"]), (3, 1.0))


if __name__ == "__main__":
    unittest.main()
