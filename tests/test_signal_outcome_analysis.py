"""ADR-033: signal outcome analysis shared by the SSI and Gen 6 serving steps."""
from __future__ import annotations

import importlib
import json
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from scripts import signal_outcome_analysis as analysis

ROOT = Path(__file__).resolve().parents[1]


def bars(closes: list[float], *, start: str = "2026-12-01", highs: dict[int, float] | None = None,
         lows: dict[int, float] | None = None) -> list[dict]:
    """Daily bars on consecutive weekdays; bar 0 is the signal date."""
    day = date.fromisoformat(start)
    output = []
    for index, close in enumerate(closes):
        while day.weekday() >= 5:
            day += timedelta(days=1)
        output.append({"date": day.isoformat(), "open": close, "close": close,
                       "high": (highs or {}).get(index, close), "low": (lows or {}).get(index, close)})
        day += timedelta(days=1)
    return output


def ssi_row(**overrides) -> dict:
    row = {
        "pred_id": "p1", "scoring_version": "ssi-v", "symbol": "FPT", "signal_date": "2026-12-01",
        "snap_time": "14:25", "decision": "BUY", "score_trade": 40.0, "confidence": "HIGH", "regime": "UPTREND",
        "factors": {"mean_reversion": 0.5, "breakout": -0.2, "flow": 0.1, "fundamental": 0.3, "growth": 0.4, "context": 0.0},
        "hold_factors": {"mean_reversion": 0.6, "breakout": -0.1, "flow": 0.1, "fundamental": 0.3, "growth": 0.4, "context": 0.0},
        "signals": {"willr_mr": 6.0, "bb_mr": 5.0},
        "of_bp_pts": 2, "score_hold": 10.0,
        "indicator_evidence": {"rsi_14": 31.5, "atr_pct": 2.1, "ema20": 100.0, "entry": 100.0, "tp1": 104.0,
                               "tp2": 107.0, "stop": 97.0, "industry": "Tech"},
    }
    row.update(overrides)
    return row


def gen6_row(**overrides) -> dict:
    """The same observation in Gen 6's flat layout."""
    row = {
        "pred_id": "p1", "scoring_version": "ssi-v", "symbol": "FPT", "signal_date": "2026-12-01",
        "snap_time": "14:25", "decision": "BUY", "score_trade": 40.0, "confidence": "HIGH", "regime": "UPTREND",
        "trade_mean_reversion_norm": 0.5, "trade_breakout_norm": -0.2, "trade_flow_norm": 0.1,
        "trade_fundamental_norm": 0.3, "trade_growth_norm": 0.4, "trade_context_norm": 0.0,
        "hold_mean_reversion_norm": 0.6, "hold_breakout_norm": -0.1, "hold_flow_norm": 0.1,
        "hold_fundamental_norm": 0.3, "hold_growth_norm": 0.4, "hold_context_norm": 0.0,
        "s_willr_mr": 6.0, "s_bb_mr": 5.0, "of_bp_pts": 2, "score_hold": 10.0,
        "rsi_14": 31.5, "atr_pct": 2.1, "ema20": 100.0, "entry": 100.0, "tp1": 104.0, "tp2": 107.0, "stop": 97.0,
    }
    row.update(overrides)
    return row


class BarOutcomeTests(unittest.TestCase):
    def test_returns_use_the_signal_date_close_of_the_same_series(self):
        series = bars([100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110])
        outcome = analysis.bar_outcome("2026-12-01", series)
        self.assertEqual(outcome["t0_close"], 100)
        self.assertEqual(outcome["ret_1d"], 1.0)
        self.assertEqual(outcome["ret_5d"], 5.0)
        self.assertEqual(outcome["ret_10d"], 10.0)
        self.assertEqual(outcome["mfe_pct"], 10.0)
        self.assertEqual(outcome["mae_pct"], 1.0)

    def test_outcomes_stay_pending_until_ten_bars(self):
        outcome = analysis.bar_outcome("2026-12-01", bars([100] * 10))
        self.assertEqual(outcome["n_bars"], 9)
        self.assertIsNone(outcome["mfe_pct"])
        self.assertIsNone(outcome["std_outcome"])
        self.assertEqual(outcome["ret_5d"], 0.0)

    def test_missing_signal_date_bar_gives_no_outcome(self):
        outcome = analysis.bar_outcome("2026-11-30", bars([100] * 12))
        self.assertIsNone(outcome["t0_close"])
        self.assertIsNone(outcome["ret_1d"])

    def test_tp_first_then_days_in_calendar_days(self):
        series = bars([100] * 12, highs={3: 106.5}, lows={5: 95})
        outcome = analysis.bar_outcome("2026-12-01", series)
        self.assertEqual(outcome["std_outcome"], "tp")
        self.assertEqual(outcome["std_days"], 3)
        self.assertEqual(outcome["std3_outcome"], "tp")

    def test_same_bar_tp_and_sl_counts_as_sl(self):
        series = bars([100] * 12, highs={2: 107}, lows={2: 95})
        self.assertEqual(analysis.bar_outcome("2026-12-01", series)["std_outcome"], "sl")

    def test_no_hit_is_open_and_hits_after_sixteen_days_do_not_count(self):
        series = bars([100] * 14, highs={13: 120})  # bar 13 is 17 calendar days after the signal
        outcome = analysis.bar_outcome("2026-12-01", series)
        self.assertEqual(outcome["std_outcome"], "open")
        self.assertIsNone(outcome["std_days"])

    def test_own_levels(self):
        series = bars([100] * 12, highs={2: 105, 4: 108}, lows={6: 96})
        levels = {"entry": 100.0, "tp1": 104.0, "tp2": 107.0, "stop": 97.0}
        outcome = analysis.bar_outcome("2026-12-01", series, levels)
        self.assertEqual(outcome["own_outcome"], "tp2")
        self.assertEqual(outcome["own_days"], 2)
        stop_first = analysis.bar_outcome("2026-12-01", bars([100] * 12, lows={1: 96}, highs={3: 108}), levels)
        self.assertEqual(stop_first["own_outcome"], "sl")
        self.assertIsNone(analysis.bar_outcome("2026-12-01", bars([100] * 12), {})["own_outcome"])


class AnalysisTests(unittest.TestCase):
    def test_a_scorer_with_its_own_groups_gives_its_own_variables(self):
        own = analysis.variables(ssi_row(
            signal_groups={"low_vol": "risk", "pos_52w": "position"}, signals={"low_vol": 2.0, "pos_52w": None},
            factors={"risk": .5, "position": None}, hold_factors={}, of_bp_pts=None,
        ))
        self.assertEqual(own["trade_risk_norm"], .5)
        self.assertEqual(own["s_low_vol"], 2.0)
        # Not calculated is not zero, and no name of the v4 formula appears.
        for name in ("trade_position_norm", "s_pos_52w", "of_bp_pts", "s_willr_mr", "trade_flow_norm"):
            self.assertNotIn(name, own)
        self.assertFalse([name for name in own if name.startswith("hold_")])

    def test_named_inputs_replace_the_v4_context(self):
        row = ssi_row(
            signal_groups={"low_vol": "risk"}, signals={"low_vol": 2.0}, factors={"risk": .5}, hold_factors={},
            confluence_bonus=0.0, n_supergroups_aligned=1,
        )
        row["indicator_evidence"] = {**row["indicator_evidence"], "idio_vol_60": 1.4, "pb": None}
        own = analysis.variables(row, ("idio_vol_60", "pb"))
        # The raw input it scores, not the RSI, tape points and HOLD copy of the v4 list;
        # an input without data stays out instead of becoming zero.
        self.assertEqual(own, {"trade_risk_norm": .5, "s_low_vol": 2.0, "idio_vol_60": 1.4, "n_supergroups_aligned": 1.0})
        report = analysis.build_analysis(
            [row], analysis.BarCache({"FPT": bars([100] * 12)}), version="ssi-v", generated_at="now", source="ssi",
            inputs=("idio_vol_60", "pb"),
        )
        self.assertEqual(report["counts"], {"signals": 1, "matured": 1, "pending": 0, "published": 1})

    def test_both_engine_layouts_give_the_same_variables(self):
        ssi, gen6 = analysis.variables(ssi_row()), analysis.variables(gen6_row())
        self.assertEqual(ssi, gen6)
        self.assertIn("trade_mean_reversion_norm", ssi)
        self.assertIn("hold_breakout_norm", ssi)
        self.assertIn("s_willr_mr", ssi)
        self.assertIn("rsi_14", ssi)
        self.assertNotIn("ema20", ssi)  # absolute price level, not a scale-free indicator
        self.assertEqual(analysis.trade_levels(ssi_row()), analysis.trade_levels(gen6_row()))

    def test_selection_is_daily_last_buy_only(self):
        rows = [
            ssi_row(pred_id="a", snap_time="10:25", decision="BUY"),
            ssi_row(pred_id="b", snap_time="14:25", decision="NEUTRAL"),
            ssi_row(pred_id="c", symbol="VNM", snap_time="14:25", decision="STRONG BUY"),
            ssi_row(pred_id="d", symbol="VNM", scoring_version="other", decision="BUY"),
        ]
        cache = analysis.BarCache({"FPT": bars([100] * 12), "VNM": bars([50] * 12)})
        snapshot = analysis.build_analysis(rows, cache, version="ssi-v", generated_at="now", source="ssi")
        self.assertEqual([row["pred_id"] for row in snapshot["results"]], ["c"])
        self.assertEqual(snapshot["counts"], {"signals": 1, "matured": 1, "pending": 0, "published": 1})
        self.assertEqual(snapshot["results"][0]["snap_time"], "14:25")

    def test_engines_produce_identical_snapshots_from_identical_inputs(self):
        series = {}
        ssi_rows, gen6_rows = [], []
        for index in range(40):
            symbol = f"S{index:02d}"
            highs = {2: 107} if index % 3 == 0 else {}
            lows = {4: 95} if index % 3 == 1 else {}
            series[symbol] = bars([100 + index % 5 + step * (index % 4 - 1.5) * 0.3 for step in range(12)], highs=highs, lows=lows)
            values = {"pred_id": f"p{index}", "symbol": symbol, "score_trade": float(index)}
            ssi_rows.append(ssi_row(**values, indicator_evidence={"rsi_14": 20 + index, "atr_pct": 1 + index % 7}))
            gen6_rows.append(gen6_row(**values, rsi_14=20 + index, atr_pct=1 + index % 7, tp1=None, tp2=None, stop=None, entry=None))
        ssi = analysis.build_analysis(ssi_rows, analysis.BarCache(series), version="ssi-v", generated_at="t", source="ssi")
        gen6 = analysis.build_analysis(gen6_rows, analysis.BarCache(series), version="ssi-v", generated_at="t", source="vnstock6")
        for key in ("corr", "pairs", "split", "expectancy", "counts"):
            self.assertEqual(ssi[key], gen6[key], key)
        names = {row["factor"] for row in ssi["corr"]}
        self.assertIn("rsi_14", names)
        self.assertTrue(all(row["n"] >= analysis.MIN_FACTOR_SAMPLES for row in ssi["corr"]))
        rsi = next(row for row in ssi["corr"] if row["factor"] == "rsi_14")
        self.assertEqual(rsi["grp"], "other")
        self.assertIsNotNone(rsi["corr_win"])

    def test_expectancy_and_industry_ic(self):
        results = [
            {"decision": "BUY", "confidence": "HIGH", "ret_1d": 1, "ret_5d": 4, "ret_10d": None, "mfe_pct": 5, "mae_pct": -1},
            {"decision": "BUY", "confidence": "HIGH", "ret_1d": -1, "ret_5d": -2, "ret_10d": 3, "mfe_pct": 1, "mae_pct": -3},
            {"decision": "BUY", "confidence": "HIGH", "ret_5d": None},
            {"decision": "NEUTRAL", "confidence": "HIGH", "ret_5d": 9},
        ]
        [row] = analysis.buy_expectancy(results)
        self.assertEqual((row["n"], row["avg_ret_5d"], row["avg_ret_10d"], row["avg_mfe"], row["winrate_5d"]), (2, 1.0, 3.0, 3.0, 50.0))
        rows = [{"symbol": "A", "score_trade": score, "ret_5d": ret} for score, ret in ((1, 1), (2, 2), (3, 4))]
        rows.append({"symbol": "B", "score_trade": 1, "ret_5d": 1})
        ic = analysis.industry_ic(rows, lambda row: {"A": "Tech", "B": "Bank"}[row["symbol"]])
        self.assertEqual(ic["Bank"], {"ic": None, "n": 1})
        self.assertAlmostEqual(ic["Tech"]["ic"], 0.981981, places=6)


class Gen6MaterializeTests(unittest.TestCase):
    def test_gen6_analysis_rewrites_analysis_and_buy_insights(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        module = importlib.import_module("materialize_vnstock6_serving")
        version = module.VERSIONS[0]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pred").mkdir()
            (root / "ohlc").mkdir()
            rows = [gen6_row(pred_id=f"p{i}", scoring_version=version, symbol="FPT",
                             signal_date=bar["date"], snap_time="15:00") for i, bar in enumerate(bars([100] * 3))]
            rows.append(gen6_row(pred_id="late", scoring_version=version, symbol="FPT",
                                 signal_date=rows[0]["signal_date"], snap_time="09:35", decision="SELL"))
            (root / "pred" / "2026-12.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            (root / "ohlc" / "FPT.json").write_text(json.dumps(bars([100] * 14, highs={3: 107})), encoding="utf-8")
            (root / "fund.json").write_text(json.dumps({"symbols": {"FPT": {"industry": "Tech"}}}), encoding="utf-8")
            target = root / "target"
            (target / "buy").mkdir(parents=True)
            for name in module.VERSIONS:
                (target / "buy" / f"{name}.json").write_text(json.dumps({
                    "version": name, "signals": [{"symbol": "FPT", "breakdown": {}}], "robustness": [{"symbol": "FPT"}],
                }), encoding="utf-8")
            with patch.object(module, "PREDICTION_ROOT", root / "pred"), patch.object(module, "OHLC_ROOT", root / "ohlc"), \
                    patch.object(module, "FUNDAMENTALS", root / "fund.json"), patch.object(module, "TARGET", target):
                module.gen6_analysis("2026-12-23T00:00:00+00:00")
            snapshot = json.loads((target / "analysis" / f"{version}.json").read_text(encoding="utf-8"))
            buy = json.loads((target / "buy" / f"{version}.json").read_text(encoding="utf-8"))
        self.assertEqual([row["pred_id"] for row in snapshot["results"]][-1], "p0")  # 15:00 beats 09:35
        self.assertEqual(snapshot["results"][-1]["std_outcome"], "tp")
        self.assertEqual(snapshot["source"], "vnstock6")
        self.assertEqual(buy["signals"][0]["breakdown"]["industry"], "Tech")
        self.assertEqual(buy["robustness"], [{"symbol": "FPT"}])
        self.assertEqual(buy["expectancy"][0]["n"], 3)
        self.assertEqual(buy["industryIC"]["Tech"]["n"], 3)


    def test_installed_version_reads_real_package_not_a_constant(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        module = importlib.import_module("materialize_vnstock6_serving")
        seen = []

        def fake_version(name):
            seen.append(name)
            if name == "vnstock_oapi":
                return "0.1.5"
            raise module.importlib_metadata.PackageNotFoundError(name)

        with patch.object(module.importlib_metadata, "version", side_effect=fake_version):
            self.assertEqual(module.installed_version("vnstock-oapi"), "0.1.5")  # dash/underscore spelling both tried
            self.assertEqual(module.installed_version("not-installed-pkg"), "unknown")
        self.assertEqual(seen[:2], ["vnstock-oapi", "vnstock_oapi"])

if __name__ == "__main__":
    unittest.main()
