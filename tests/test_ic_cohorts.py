from __future__ import annotations

import unittest

from scripts import export_ic_to_supabase as official
from scripts import ic_cohorts

SYMBOLS = ("AAA", "BBB", "CCC", "DDD", "EEE", "FFF")
DAYS = ("2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18")


def row(symbol, day, score, ret, **extra):
    return {
        "pred_id": f"{symbol}|{day}|{extra.get('snap_time', '15:00')}", "symbol": symbol, "signal_date": day,
        "snap_time": "15:00", "scoring_version": "v6.4.18", "score_trade": score, "ret_3d": ret, **extra,
    }


def sample():
    rows = []
    for d, day in enumerate(DAYS):
        for s, symbol in enumerate(SYMBOLS):
            # Day-dependent ordering, so the daily ICs differ and their mean is non-trivial.
            rows.append(row(symbol, day, float(s), float((s * (d + 2)) % 7) - 3))
    return rows


def find(report, dimension, cohort, factor="score_trade", horizon=3):
    return next(
        item for item in report["rows"]
        if (item["dimension"], item["cohort"], item["factor"], item["horizon"]) == (dimension, cohort, factor, horizon)
    )


class IcCohortTests(unittest.TestCase):
    def test_all_cohort_equals_the_official_ic_export(self):
        rows = sample()
        outcomes = [{"pred_id": item["pred_id"], "ret_3d": item["ret_3d"]} for item in rows]
        expected = next(
            item for item in official.compute_ic_rows(rows, outcomes)
            if item["factor"] == "score_trade" and item["horizon"] == 3
        )
        got = find(ic_cohorts.cohort_ic(rows), "all", "all")
        self.assertEqual(got["ic"], expected["ic"])
        self.assertEqual(got["n"], expected["n"])
        self.assertEqual(got["days"], len(DAYS))
        self.assertEqual(got["status"], "ok")

    def test_daily_last_runs_before_the_split(self):
        rows = sample()
        # A 09:25 row under the old definitions on the same (symbol, day) as a
        # 15:00 row under the new ones: only the final row counts, once.
        early = row("AAA", DAYS[0], 99.0, 50.0, snap_time="09:25")
        early["snap_time"] = "09:25"
        rows.append(early)
        for item in rows:
            item["signal_definition_version"] = "defs-3" if item["snap_time"] == "15:00" else None
        report = ic_cohorts.cohort_ic(rows)
        self.assertNotIn("undeclared", {item["cohort"] for item in report["rows"] if item["dimension"] == "signal_definition_version"})
        self.assertEqual(find(report, "signal_definition_version", "defs-3")["n"], len(DAYS) * len(SYMBOLS))

    def test_fewer_than_three_days_report_no_number(self):
        rows = [item for item in sample() if item["signal_date"] in DAYS[:2]]
        got = find(ic_cohorts.cohort_ic(rows), "all", "all")
        self.assertIsNone(got["ic"])
        self.assertEqual(got["days"], 2)
        self.assertEqual(got["status"], "insufficient_days")

    def test_cohorts_read_ssi_evidence_and_gen6_breakdown(self):
        ssi = row("AAA", DAYS[0], 1.0, 1.0, indicator_evidence={"depth_tape_quality": "partial"}, signals={"depth_wall": 2.0, "insider": 0.0})
        gen6 = row("BBB", DAYS[0], 1.0, 1.0, breakdown={"depth_tape_quality": "complete", "s_depth_wall": -1.0})
        self.assertEqual(ic_cohorts.cohort_value(ssi, "depth_tape_quality"), "partial")
        self.assertEqual(ic_cohorts.cohort_value(gen6, "depth_tape_quality"), "complete")
        self.assertEqual(ic_cohorts.cohort_value(gen6, "regime_method"), "undeclared")
        self.assertEqual(ic_cohorts.factor_value(ssi, "depth_wall"), 2.0)
        self.assertEqual(ic_cohorts.factor_value(gen6, "depth_wall"), -1.0)
        self.assertIsNone(ic_cohorts.factor_value(gen6, "insider"))

    def test_a_factor_the_version_does_not_score_is_left_out(self):
        """v5.0 scores neither insider nor tape depth (ADR-058): no row waiting for a number."""
        v5 = [{**item, "signals": {"low_vol": 1.0}} for item in sample()]
        report = ic_cohorts.cohort_ic(v5)
        self.assertEqual(report["factors"], ["score_trade"])
        self.assertEqual({item["factor"] for item in report["rows"]}, {"score_trade"})
        self.assertEqual(find(report, "all", "all"), find(ic_cohorts.cohort_ic(sample()), "all", "all"))

        # One row that has the signal is enough, even without a value that day.
        v4 = [{**item, "signals": {"insider": None}} for item in sample()]
        v4[0]["breakdown"] = {"s_depth_wall": 1.0}
        self.assertEqual(ic_cohorts.cohort_ic(v4)["factors"], list(ic_cohorts.FACTORS))
        self.assertEqual(find(ic_cohorts.cohort_ic(v4), "all", "all", "insider")["status"], "insufficient_days")
        self.assertEqual(ic_cohorts.cohort_ic([])["factors"], list(ic_cohorts.FACTORS))

    def test_rows_not_eligible_for_forward_are_left_out(self):
        rows = sample()
        for item in rows:
            if item["symbol"] == "AAA":
                item["shadow_forward_eligible"] = False
        self.assertEqual(find(ic_cohorts.cohort_ic(rows), "all", "all")["n"], len(DAYS) * (len(SYMBOLS) - 1))


if __name__ == "__main__":
    unittest.main()
