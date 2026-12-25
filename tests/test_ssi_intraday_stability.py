"""ADR-044: volume-curve shadow and intraday-vs-official stability."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import ssi_independent_pipeline as pipeline
from scripts import ssi_intraday_stability as stability
from scripts import ssi_volume_curve_fit as fitter
from tests import test_ssi_independent_pipeline as pipeline_tests

ROOT = Path(__file__).resolve().parents[1]


def old_expected_fraction(snap_time):
    """The production curve before the ADR-044 refactor, kept verbatim."""
    try:
        hours, minutes = str(snap_time).split(":")[:2]
        minute = int(hours) * 60 + int(minutes)
    except (ValueError, AttributeError):
        return None
    anchors = pipeline.FRACTION_ANCHORS
    if minute < anchors[0][0]:
        return None
    if minute >= anchors[-1][0]:
        return 1.0
    for (m1, f1), (m2, f2) in zip(anchors, anchors[1:]):
        if m1 <= minute <= m2:
            return f1 + (f2 - f1) * (minute - m1) / (m2 - m1)
    return None


def old_phase(spike, fraction):
    if spike is None or fraction is None or fraction <= 0:
        return 0.0
    adjusted = ((1 + spike / 100) / fraction - 1) * 100
    return 4.0 if adjusted > 50 else 2.0 if adjusted > 20 else -4.0 if adjusted < -50 else -2.0 if adjusted < -20 else 0.0


class ProductionCurveUnchangedTests(unittest.TestCase):
    def test_refactored_curve_and_band_equal_the_old_code(self):
        for minute in range(500, 960):
            snap = f"{minute // 60:02d}:{minute % 60:02d}"
            self.assertEqual(pipeline.expected_fraction(snap), old_expected_fraction(snap), snap)
            for spike in (-95, -60, -51, -30, -5, 0, 10, 25, 60, 200, None):
                fraction = old_expected_fraction(snap)
                self.assertEqual(pipeline.phase_points(spike, fraction), old_phase(spike, fraction), (snap, spike))
        self.assertIsNone(pipeline.expected_fraction("bad"))


class VolumeCurveShadowTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((ROOT / "config" / "ssi_independent.json").read_text(encoding="utf-8"))
        self.sample = pipeline_tests.SsiIndependentPipelineTests.sample(None)

    def test_frozen_curve_is_valid_and_no_production_effect(self):
        frozen = json.loads((ROOT / "config" / "ssi_volume_curve_shadow.json").read_text(encoding="utf-8"))
        self.assertIs(frozen["production_effect"], False)
        curve = pipeline.volume_curve_shadow()
        self.assertIsNotNone(curve)
        self.assertEqual(curve["curve_version"], frozen["curve_version"])
        self.assertEqual(curve["anchors"][-1], (895.0, 1.0))

    def test_daily_rows_are_identical_and_intraday_rows_carry_the_shadow(self):
        daily = pipeline.score_row(self.sample, self.config, "ssi-v4.18-independent")
        self.assertEqual(daily["score_trade_curve_shadow"], daily["score_trade"])
        self.assertEqual(daily["decision_curve_shadow"], daily["decision"])
        self.assertEqual(daily["of_phasefix_curve_shadow"], daily["signals"]["of_phasefix"])
        self.assertEqual(daily["curve_shadow_contract"]["production_effect"], False)
        # 13:35 with 32% of yesterday's volume: production expects 0.69 of the day (-53%, -4), the shadow 0.56 (-43%, -2).
        intraday = pipeline.score_row({**self.sample, "snap_time": "13:35", "of_vol_spike_pct": -68}, self.config,
                                      "ssi-v4.18-independent")
        self.assertEqual(intraday["signals"]["of_phasefix"], -4.0)
        self.assertEqual(intraday["of_phasefix_curve_shadow"], -2.0)
        self.assertGreater(intraday["score_trade_curve_shadow"], intraday["score_trade"])

    def test_production_score_does_not_depend_on_the_shadow(self):
        row = {**self.sample, "snap_time": "10:35", "of_vol_spike_pct": -70}
        with_shadow = pipeline.score_row(row, self.config, "ssi-v4.17-independent")
        with patch.object(pipeline, "volume_curve_shadow", return_value=None):
            without = pipeline.score_row(row, self.config, "ssi-v4.17-independent")
        self.assertIsNone(without["score_trade_curve_shadow"])
        for key in ("score_trade", "decision", "score_hold", "signals", "factors"):
            self.assertEqual(with_shadow[key], without[key], key)

    def test_malformed_curve_disables_the_shadow(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "curve.json"
            for bad in ({"curve_version": "x", "anchors": [[600, .5], [570, .2], [895, 1.0]]},
                        {"curve_version": "x", "anchors": [[570, .5], [600, .2], [895, 1.0]]},
                        {"curve_version": "x", "anchors": [[570, .1], [895, .9]]}, {"anchors": []}):
                path.write_text(json.dumps(bad), encoding="utf-8")
                with patch.object(pipeline, "VOLUME_CURVE_SHADOW_PATH", path), \
                        patch.object(pipeline, "_VOLUME_CURVE_SHADOW_LOADED", False), \
                        patch.object(pipeline, "_VOLUME_CURVE_SHADOW", None):
                    self.assertIsNone(pipeline.volume_curve_shadow(), bad)

    def test_fitter_band_matches_production_band(self):
        for ratio in (.1, .5, .79, 1.0, 1.3, 2.0):
            for fraction in (.07, .3, .6, 1.0):
                self.assertEqual(fitter.band(ratio, fraction), pipeline.phase_points((ratio - 1) * 100, fraction))
        self.assertEqual(fitter.interpolate(pipeline.FRACTION_ANCHORS, 865), pipeline.expected_fraction("14:25"))


def row(day, snap, symbol, decision, *, version="ssi-v4.18-independent", release="20261223T072706Z-65224474",
        cadence="intraday", phase=0.0, shadow=None, shadow_phase=None):
    return {
        "raw_release_id": release, "signal_date": day, "snap_time": snap, "collection_cadence": cadence,
        "scoring_version": version, "symbol": symbol, "decision": decision, "score_trade": 10.0,
        "signals": {"of_phasefix": phase}, "decision_curve_shadow": shadow, "score_trade_curve_shadow": None if shadow is None else 11.0,
        "of_phasefix_curve_shadow": shadow_phase,
    }


class StabilityTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.directory = Path(self.folder.name)

    def test_append_is_once_per_release_and_profile(self):
        rows = [row("2026-12-23", "10:35", "FPT", "BUY"), row("2026-12-23", "10:35", "ACB", "NEUTRAL")]
        self.assertEqual(stability.append_snapshot(self.directory, rows), 2)
        self.assertEqual(stability.append_snapshot(self.directory, rows), 0)
        other = [row("2026-12-23", "10:35", "FPT", "BUY", version="ssi-v4.17-independent")]
        self.assertEqual(stability.append_snapshot(self.directory, other), 1)
        lines = (self.directory / "2026-12-23.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 2)
        records = stability.read_snapshots(self.directory)
        self.assertEqual([record["symbol"] for record in records], ["ACB", "FPT", "FPT"])
        self.assertEqual(records[0]["source"], "live")

    def test_summary_compares_intraday_runs_with_the_official_row(self):
        intraday = [
            row("2026-12-23", "10:35", "FPT", "BUY", phase=-4.0, shadow="BUY", shadow_phase=-2.0),
            row("2026-12-23", "10:35", "ACB", "BUY", phase=0.0, shadow="NEUTRAL", shadow_phase=0.0),
            row("2026-12-23", "10:35", "VCB", "NEUTRAL", phase=0.0, shadow="BUY", shadow_phase=0.0),
            row("2026-12-23", "14:25", "FPT", "BUY", release="20261223T072706Z-00000002", phase=-2.0),
        ]
        stability.append_snapshot(self.directory, intraday)
        # A daily-cadence snapshot of the same session is not an intraday run.
        stability.append_snapshot(self.directory, [row("2026-12-23", "15:00", "FPT", "BUY", cadence="daily",
                                                       release="20261223T163225Z-883807df")])
        finals = [
            {**row("2026-12-23", "15:00", "FPT", "BUY", cadence="daily", phase=-2.0)},
            {**row("2026-12-23", "15:00", "ACB", "NEUTRAL", cadence="daily", phase=0.0)},
            {**row("2026-12-23", "15:00", "VCB", "BUY", cadence="daily", phase=0.0)},
        ]
        summary = stability.stability_summary(
            self.directory, finals, versions=["ssi-v4.18-independent"], primary_version="ssi-v4.18-independent",
            shadow={"curve_version": "c", "fit_to": "2026-12-23"}, generated_at="t",
        )
        slots = summary["versions"]["ssi-v4.18-independent"]["slots"]
        self.assertEqual(set(slots), {"10", "14"})
        ten = slots["10"]
        self.assertEqual((ten["pairs"], ten["days"]), (3, 1))
        self.assertEqual(ten["same_decision_rate"], round(1 / 3, 4))   # only FPT agrees
        self.assertEqual(ten["intraday_buy"], 2)
        self.assertEqual(ten["buy_kept_rate"], .5)                      # FPT kept, ACB dropped
        self.assertEqual(ten["final_buy_seen_rate"], .5)                # FPT seen, VCB not yet
        self.assertEqual(ten["phase_same_rate"], round(2 / 3, 4))
        self.assertEqual(ten["shadow"]["same_decision_rate"], 1.0)
        self.assertEqual(ten["shadow"]["production_same_decision_rate"], round(1 / 3, 4))
        self.assertEqual(ten["shadow"]["phase_same_rate"], 1.0)
        self.assertEqual(summary["versions"]["ssi-v4.18-independent"]["all"]["pairs"], 4)
        self.assertEqual(summary["window"]["days"], 1)
        self.assertIs(summary["production_effect"], False)
        self.assertIsNone(summary["current"])

    def test_a_trial_is_compared_within_one_definition_only(self):
        # ADR-059: v5.0 changed its definitions under the same name in the middle of 25/12.
        published, trial = "ssi-v4.19-shadow-independent", "ssi-v5.0-shadow-independent"
        def run(version, minute, definitions):
            line = row("2026-12-25", f"14:{minute}", "FPT", "BUY", version=version, release=f"20261225T0725{minute}Z-00000001")
            return {**line, "signal_definition_version": definitions}
        path = self.directory / "2026-12-25.jsonl"
        for version in (published, trial):
            stability.append_snapshot(self.directory, [run(version, 25, "defs-1"), run(version, 35, "defs-2")])
        # Lines written before the header had the field carry no definitions.
        old = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        for line in old:
            if line.pop("definitions") == "defs-2":
                line["definitions"] = "defs-2"
        path.write_text("".join(json.dumps(line) + "\n" for line in old), encoding="utf-8")
        finals = [{**row("2026-12-25", "15:00", "FPT", "BUY", version=version, cadence="daily"),
                   "signal_definition_version": "defs-2"} for version in (published, trial)]
        summary = stability.stability_summary(self.directory, finals, versions=[published, trial], primary_version=published,
                                              shadow=None, generated_at="t", trials=[trial])
        self.assertEqual({version: summary["versions"][version]["all"]["pairs"] for version in (published, trial)},
                         {published: 2, trial: 1})

    def test_current_run_marks_only_intraday_runs_as_provisional(self):
        intraday = stability.current_run([row("2026-12-24", "10:35", "FPT", "BUY")], "ssi-v4.18-independent")
        self.assertEqual((intraday["provisional"], intraday["slot"], intraday["snap_time"]), (True, "10", "10:35"))
        daily = stability.current_run([row("2026-12-24", "15:00", "FPT", "BUY", cadence="daily")], "ssi-v4.18-independent")
        self.assertEqual((daily["provisional"], daily["slot"]), (False, None))
        self.assertIsNone(stability.current_run([row("2026-12-24", "10:35", "FPT", "BUY")], "ssi-v4.19-shadow-independent"))

    def test_sessions_without_an_official_row_are_ignored(self):
        stability.append_snapshot(self.directory, [row("2026-12-24", "10:35", "FPT", "BUY")])
        finals = [row("2026-12-24", "14:25", "FPT", "BUY")]  # the daily did not land yet
        summary = stability.stability_summary(self.directory, finals, versions=["ssi-v4.18-independent"],
                                              primary_version="ssi-v4.18-independent", shadow=None, generated_at="t")
        self.assertEqual(summary["window"]["days"], 0)
        self.assertEqual(summary["versions"]["ssi-v4.18-independent"]["slots"], {})
        self.assertIsNone(summary["curve_shadow"])


if __name__ == "__main__":
    unittest.main()
