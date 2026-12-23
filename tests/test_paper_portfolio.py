import json
import math
import unittest
from pathlib import Path

from scripts import paper_portfolio as pp

ROOT = Path(__file__).resolve().parents[1]
CONFIG = {
    "costs": {"broker_fee_per_side_pct": 0.15, "sell_tax_pct": 0.1},
    "horizons": [2],
    "baskets": ["buy", "top_quintile"],
    "min_symbols_per_day": 5,
    "min_independent_windows": 2,
}


def row(day, symbol, decision, score, ret, version="v", snap_time="2026-12-01T15:00:00", horizon=2):
    return {"signal_date": day, "symbol": symbol, "decision": decision, "score_trade": score,
            "scoring_version": version, "snap_time": snap_time, f"ret_{horizon}d": ret}


def day_rows(day, buys, returns):
    """Ten symbols A..J; ``buys`` hold BUY; returns by symbol (default 0)."""
    symbols = "ABCDEFGHIJ"
    return [row(day, s, "BUY" if s in buys else "HOLD", 10 - i, returns.get(s, 0.0)) for i, s in enumerate(symbols)]


class CostTests(unittest.TestCase):
    def test_round_trip_is_two_fees_plus_sell_tax(self):
        self.assertAlmostEqual(pp.round_trip_pct(CONFIG), 0.4)

    def test_shipped_config_is_valid_and_documented(self):
        config = pp.load_config()
        self.assertAlmostEqual(pp.round_trip_pct(config), 0.4)
        self.assertGreaterEqual(len(config["costs"]["sources"]), 2)
        self.assertEqual(config["min_independent_windows"], 20)
        self.assertIn(5, config["horizons"])

    def test_turnover(self):
        self.assertEqual(pp.one_way_turnover({"A", "B"}, None), 1.0)
        self.assertEqual(pp.one_way_turnover({"A", "B"}, {"A", "B"}), 0.0)
        self.assertEqual(pp.one_way_turnover({"A", "B"}, {"A", "C"}), 0.5)
        self.assertAlmostEqual(pp.one_way_turnover({"A"}, {"A", "B"}), 0.5)
        self.assertEqual(pp.one_way_turnover(set(), {"A"}), 0.0)


class EvaluateTests(unittest.TestCase):
    def test_excess_cost_and_net_on_a_hand_computed_case(self):
        # Day 1 and 2: cold starts (tau=1). Day 3 replaces day 1 (same basket: tau=0).
        rows = (day_rows("2026-12-01", "AB", {"A": 3.0, "B": 1.0})
                + day_rows("2026-12-02", "AC", {"A": 1.0, "C": 1.0})
                + day_rows("2026-12-03", "AB", {"A": 2.0}))
        result = pp.evaluate(rows, "v", "buy", 2, CONFIG)
        # universe means: 0.4, 0.2, 0.2; basket means: 2.0, 1.0, 1.0
        gross = [2.0 - 0.4, 1.0 - 0.2, 1.0 - 0.2]
        costs = [0.4, 0.4, 0.0]
        self.assertEqual((result["days"], result["cold_start_days"]), (3, 2))
        self.assertAlmostEqual(result["gross_excess_pct"], round(sum(gross) / 3, 4))
        self.assertAlmostEqual(result["cost_pct"], round(sum(costs) / 3, 4))
        self.assertAlmostEqual(result["net_excess_pct"], round(sum(g - c for g, c in zip(gross, costs)) / 3, 4))
        self.assertEqual(result["avg_basket_size"], 2.0)
        self.assertEqual(result["hit_rate_net"], 1.0)
        self.assertEqual((result["independent_windows"], result["status"]), (1, "insufficient"))

    def test_daily_last_and_immature_days(self):
        rows = day_rows("2026-12-01", "A", {"A": 5.0})
        rows.insert(0, row("2026-12-01", "A", "HOLD", 0, -9.0, snap_time="2026-12-01T09:25:00"))  # earlier snapshot loses
        rows += [row("2026-12-02", s, "BUY", 1, None) for s in "ABCDEFGHIJ"]  # not matured yet
        report = pp.build_report(rows, versions=["v"], primary_version="v", generated_at="t", config=CONFIG)
        buy = next(r for r in report["rows"] if r["basket"] == "buy")
        self.assertEqual(buy["days"], 1)
        self.assertAlmostEqual(buy["gross_excess_pct"], 5.0 - 0.5)
        self.assertEqual(report["costs"]["round_trip_pct"], 0.4)

    def test_empty_basket_days_are_counted_not_scored(self):
        rows = day_rows("2026-12-01", "", {"A": 1.0}) + day_rows("2026-12-02", "A", {"A": 1.0})
        result = pp.evaluate(rows, "v", "buy", 2, CONFIG)
        self.assertEqual((result["days"], result["days_empty"]), (1, 1))

    def test_top_quintile_takes_the_best_fifth(self):
        self.assertEqual(pp.basket(day_rows("d", "", {}), "top_quintile"), {"A", "B"})
        self.assertEqual(pp.basket(day_rows("d", "CE", {}), "buy"), {"C", "E"})

    def test_too_few_symbols_skip_the_day(self):
        rows = [row("2026-12-01", s, "BUY", 1, 1.0) for s in "ABC"]
        self.assertEqual(pp.evaluate(rows, "v", "buy", 2, CONFIG)["days"], 0)

    def test_shadow_ineligible_rows_are_excluded(self):
        rows = day_rows("2026-12-01", "A", {"A": 1.0})
        for item in rows:
            item["shadow_forward_eligible"] = False
        report = pp.build_report(rows, versions=["v"], primary_version="v", generated_at="t", config=CONFIG)
        self.assertEqual(report["rows"][0]["days"], 0)


class NeweyWestTests(unittest.TestCase):
    def test_zero_lag_equals_plain_t_with_population_variance(self):
        values = [1.0, 2.0, 3.0, 4.0]
        mean = 2.5
        var = sum((v - mean) ** 2 for v in values) / 4
        self.assertAlmostEqual(pp.newey_west_t(values, 0), round(mean / math.sqrt(var / 4), 3))

    def test_overlap_lowers_t_for_positively_autocorrelated_series(self):
        values = [1.0, 1.1, 1.2, 0.9, 0.8, 0.2, 0.1, 0.3, 0.2, 0.4, 1.0, 1.2]
        self.assertLess(pp.newey_west_t(values, 4), pp.newey_west_t(values, 0))

    def test_short_or_flat_series(self):
        self.assertIsNone(pp.newey_west_t([1.0, 2.0], 0))
        self.assertIsNone(pp.newey_west_t([1.0] * 5, 1))
        self.assertIsNone(pp.newey_west_t([1.0, 2.0, 3.0], 4))


class PipelineWiringTests(unittest.TestCase):
    def test_ssi_ic_json_carries_the_report(self):
        text = (ROOT / "scripts" / "ssi_independent_pipeline.py").read_text(encoding="utf-8")
        self.assertIn('"paper_portfolio": paper_portfolio,', text)
        self.assertNotIn("vnstock", (ROOT / "scripts" / "paper_portfolio.py").read_text(encoding="utf-8").lower())

    def test_report_is_json_serialisable(self):
        rows = day_rows("2026-12-01", "AB", {"A": 1.0})
        json.dumps(pp.build_report(rows, versions=["v"], primary_version="v", generated_at="t", config=CONFIG))


if __name__ == "__main__":
    unittest.main()
