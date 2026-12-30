"""ADR-074 (E15.11): the buy plan walked on real bars, with T+2, half exits and a resting order."""
from __future__ import annotations

import re
import unittest
from datetime import date, timedelta
from pathlib import Path

from scripts import trade_plan_outcomes as plans
from scripts.signal_outcome_analysis import BarCache

ROOT = Path(__file__).resolve().parents[1]
V5_RULE = {"wait_atr": 0.5, "market_down_pct": 8.0, "stop_atr": 3.0, "tp1_atr": 5.0, "tp2_atr": 8.0,
           "max_sessions": 20.0}
COST = 0.4


def series(*bars: tuple[float, float, float, float], start: str = "2026-12-01") -> list[dict]:
    """Bars (open, high, low, close) on consecutive weekdays; bar 0 is the signal date."""
    day = date.fromisoformat(start)
    output = []
    for open_, high, low, close in bars:
        while day.weekday() >= 5:
            day += timedelta(days=1)
        output.append({"date": day.isoformat(), "open": open_, "high": high, "low": low, "close": close})
        day += timedelta(days=1)
    return output


def flat(price: float, count: int) -> list[tuple[float, float, float, float]]:
    return [(price, price, price, price)] * count


def row(symbol: str = "AAA", signal_date: str = "2026-12-01", *, atr: float = 1.0, entry: float | None = None,
        plan: dict | None = None, decision: str = "BUY", version: str = "v") -> dict:
    output = {"symbol": symbol, "signal_date": signal_date, "snap_time": "15:00", "decision": decision,
              "scoring_version": version, "indicator_evidence": {"atr_14": atr, "entry": entry}}
    if plan is not None:
        output["trade_plan"] = plan
    return output


def run(bars_by_symbol: dict, rows: list[dict], *, plan: dict | None = None, reference: dict | None = None) -> dict:
    return plans.build_plan_outcomes(rows, BarCache(bars_by_symbol), bars_by_symbol.keys(), version="v",
                                     plan=plan, reference=reference, cost_pct=COST, generated_at="t")


def outcome(block: dict, key: str = "plan", index: int = 0) -> dict:
    return block["trades"][index]["outcomes"][key]


class PolicyTests(unittest.TestCase):
    def test_v5_profile_is_measured_with_its_plan_buying_now_the_old_levels_and_holding(self):
        measured = plans.policies(V5_RULE, V5_RULE)
        self.assertEqual([policy["key"] for policy in measured], ["plan", "now", "legacy", "hold"])
        self.assertEqual(measured[0]["entry"], "plan")
        self.assertEqual(measured[2]["levels"], {"stop_atr": 1.5, "tp1_atr": 2.0, "tp2_atr": 3.0})
        self.assertTrue(all(policy["max_sessions"] == 20 for policy in measured))

    def test_v4_profile_buys_now_with_its_own_levels_and_is_compared_with_the_v5_levels(self):
        measured = plans.policies(None, V5_RULE, "ssi-v5.0-shadow-independent")
        self.assertEqual([policy["key"] for policy in measured], ["plan", "reference", "hold"])
        self.assertEqual(measured[1]["levels_of"], "ssi-v5.0-shadow-independent")
        self.assertEqual(measured[0]["levels_source"], "v4")
        self.assertFalse(measured[0]["rounded"])
        self.assertEqual(measured[1]["levels"], {"stop_atr": 3.0, "tp1_atr": 5.0, "tp2_atr": 8.0})
        self.assertEqual(plans.policies(None, None), [])

    def test_legacy_levels_are_the_ones_every_v4_row_publishes(self):
        source = (ROOT / "scripts" / "ssi_raw_features.py").read_text(encoding="utf-8")
        published = {name: float(value) for name, value in re.findall(
            r'"(stop|tp1|tp2)": price [-+] ([0-9.]+) \* atr14', source)}
        self.assertEqual(published, {"stop": 1.5, "tp1": 2.0, "tp2": 3.0})
        self.assertEqual(plans.LEGACY_LEVELS, {"stop_atr": 1.5, "tp1_atr": 2.0, "tp2_atr": 3.0})


class ExitTests(unittest.TestCase):
    """v4 levels from 100 with ATR 4: stop 94, TP1 108, TP2 112."""

    def test_a_stop_reached_on_the_session_after_the_buy_cannot_be_sold(self):
        bars = {"AAA": series((100, 100, 100, 100), (100, 100, 90, 99), (99, 99, 93, 95), *flat(95, 3))}
        result = outcome(run(bars, [row(atr=4)], reference=V5_RULE))
        self.assertEqual((result["status"], result["exit"], result["sessions"]), ("closed", "sl", 2))
        self.assertAlmostEqual(result["ret"], (94 / 100 - 1) * 100 - COST, places=4)

    def test_a_gap_under_the_stop_sells_at_the_open(self):
        bars = {"AAA": series(*flat(100, 2), (90, 91, 89, 90), *flat(90, 2))}
        result = outcome(run(bars, [row(atr=4)], reference=V5_RULE))
        self.assertAlmostEqual(result["ret"], (90 / 100 - 1) * 100 - COST, places=4)

    def test_half_at_tp1_then_half_at_tp2(self):
        bars = {"AAA": series(*flat(100, 2), (100, 109, 100, 108), (108, 113, 107, 112))}
        result = outcome(run(bars, [row(atr=4)], reference=V5_RULE))
        self.assertEqual((result["exit"], result["sessions"], result["half_sold"]), ("tp2", 3, True))
        self.assertAlmostEqual(result["ret"], (0.5 * 0.08 + 0.5 * 0.12) * 100 - COST, places=4)

    def test_after_tp1_the_stop_moves_to_the_buy_price_from_the_next_session(self):
        # TP1 and a low under the buy price on the same bar: the old stop (94) still applies there.
        bars = {"AAA": series(*flat(100, 2), (100, 109, 99, 105), (104, 105, 99.5, 100))}
        result = outcome(run(bars, [row(atr=4)], reference=V5_RULE))
        self.assertEqual((result["exit"], result["sessions"]), ("tp1_be", 3))
        self.assertAlmostEqual(result["ret"], (0.5 * 0.08 + 0.5 * 0.0) * 100 - COST, places=4)

    def test_a_bar_that_reaches_stop_and_target_counts_the_stop(self):
        bars = {"AAA": series(*flat(100, 2), (100, 120, 80, 100))}
        result = outcome(run(bars, [row(atr=4)], reference=V5_RULE))
        self.assertEqual(result["exit"], "sl")

    def test_what_is_left_is_sold_at_the_close_of_the_last_session(self):
        rule = {**V5_RULE, "max_sessions": 4}
        bars = {"AAA": series(*flat(100, 4), (100, 103, 99, 102), *flat(102, 3))}
        result = outcome(run(bars, [row(atr=4)], reference=rule))
        self.assertEqual((result["exit"], result["sessions"], result["exit_date"]), ("time", 4, "2026-12-07"))
        self.assertAlmostEqual(result["ret"], 2.0 - COST, places=4)

    def test_tp1_on_the_last_session_still_ends_the_trade(self):
        rule = {**V5_RULE, "max_sessions": 3}
        bars = {"AAA": series(*flat(100, 3), (100, 109, 100, 104), *flat(104, 2))}
        result = outcome(run(bars, [row(atr=4)], reference=rule))
        self.assertEqual((result["status"], result["exit"], result["sessions"]), ("closed", "tp1_time", 3))
        self.assertAlmostEqual(result["ret"], (0.5 * 0.08 + 0.5 * 0.04) * 100 - COST, places=4)

    def test_hold_has_no_stop_and_no_target(self):
        rule = {**V5_RULE, "max_sessions": 3}
        bars = {"AAA": series(*flat(100, 2), (100, 130, 70, 100), (95, 95, 95, 95))}
        result = outcome(run(bars, [row(atr=4)], reference=rule), "hold")
        self.assertEqual((result["exit"], result["sessions"]), ("time", 3))
        self.assertAlmostEqual(result["ret"], -5.0 - COST, places=4)


class EntryTests(unittest.TestCase):
    WAIT = {"action": "wait", "reason": "first_buy", **V5_RULE}

    def test_the_resting_order_fills_at_the_lower_of_open_and_limit(self):
        bars = {"AAA": series((100, 100, 100, 100), (99, 99, 95, 97), *flat(97, 2))}
        result = outcome(run(bars, [row(atr=2, entry=99.0, plan=self.WAIT)], plan=V5_RULE))
        self.assertEqual((result["fill"], result["buy"], result["buy_date"]), ("limit", 99.0, "2026-12-02"))
        gap = bars["AAA"]
        bars["AAA"] = [gap[0], {**gap[1], "open": 98.0}, *gap[2:]]
        self.assertEqual(outcome(run(bars, [row(atr=2, entry=99.0, plan=self.WAIT)], plan=V5_RULE))["buy"], 98.0)

    def test_an_order_that_does_not_fill_buys_at_that_sessions_close(self):
        bars = {"AAA": series((100, 100, 100, 100), (101, 103, 100, 102), *flat(102, 2))}
        block = run(bars, [row(atr=2, entry=99.0, plan=self.WAIT)], plan=V5_RULE)
        self.assertEqual((outcome(block)["fill"], outcome(block)["buy"]), ("close", 102.0))
        # Buying at once is the same signal at the signal-date close.
        self.assertEqual((outcome(block, "now")["fill"], outcome(block, "now")["buy"]), ("market", 100.0))
        self.assertEqual(block["policies"][0]["summary"]["fills"], {"limit": 0, "close": 1, "market": 0})

    def test_an_order_for_a_session_not_traded_yet_is_pending(self):
        bars = {"AAA": series((100, 100, 100, 100))}
        block = run(bars, [row(atr=2, entry=99.0, plan=self.WAIT)], plan=V5_RULE)
        self.assertEqual(outcome(block)["status"], "pending")
        self.assertEqual(block["policies"][0]["summary"]["pending"], 1)

    def test_plan_levels_are_rounded_to_the_price_step_from_the_buy_price(self):
        bars = {"AAA": series((30, 30, 30, 30), (29.9, 30, 29.0, 29.5), *flat(29.5, 2))}
        result = outcome(run(bars, [row(atr=0.333, entry=29.8, plan=self.WAIT)], plan=V5_RULE))
        # Bought at 29.8: stop 29.8 - 0.999, TP1 + 1.665, TP2 + 2.664, each on the 0.05 step.
        self.assertEqual((result["buy"], result["stop"], result["tp1"], result["tp2"]), (29.8, 28.8, 31.45, 32.45))

    def test_a_now_row_of_the_plan_buys_at_the_signal_close(self):
        plan = {"action": "now", "reason": "market_down", **V5_RULE}
        bars = {"AAA": series(*flat(50, 3))}
        result = outcome(run(bars, [row(atr=1, entry=50.0, plan=plan)], plan=V5_RULE))
        self.assertEqual((result["fill"], result["buy"]), ("market", 50.0))


class OpenAndSummaryTests(unittest.TestCase):
    def test_an_open_trade_is_marked_to_the_latest_close_against_the_universe(self):
        bars = {"AAA": series(*flat(100, 3), (103, 103, 103, 103)), "BBB": series(*flat(10, 3), (11, 11, 11, 11))}
        result = outcome(run(bars, [row(atr=4)], reference=V5_RULE))
        self.assertEqual((result["status"], result["sessions"]), ("open", 3))
        self.assertAlmostEqual(result["ret"], 3.0 - COST, places=4)
        self.assertAlmostEqual(result["excess"], 3.0 - COST - (3.0 + 10.0) / 2, places=4)

    def test_half_sold_benchmark_follows_each_exit_date(self):
        bars = {"AAA": series(*flat(100, 2), (100, 109, 100, 108), (108, 113, 107, 112)),
                "BBB": series(*flat(10, 2), (11, 11, 11, 11), (12, 12, 12, 12))}
        result = outcome(run(bars, [row(atr=4)], reference=V5_RULE))
        bench = 0.5 * ((108 / 100 - 1) + (11 / 10 - 1)) / 2 * 100 + 0.5 * ((112 / 100 - 1) + (12 / 10 - 1)) / 2 * 100
        self.assertAlmostEqual(result["excess"], result["ret"] - bench, places=3)

    def test_selection_counts_and_summary(self):
        bars = {"AAA": series(*flat(100, 2), (100, 100, 90, 90), *flat(90, 2)),
                "BBB": series(*flat(10, 5))}
        rows = [
            row("AAA", atr=4),
            {**row("AAA", atr=4), "snap_time": "10:00", "decision": "SELL"},  # earlier snapshot, ignored
            row("BBB", atr=0.5),
            row("CCC", atr=1),  # no bar: its session is not in the release yet
            row("BBB", "2026-12-02", atr=None),
            {**row("BBB", "2026-12-03", atr=0.5), "decision": "HOLD"},
            row("AAA", version="other", atr=4),
        ]
        block = run(bars, rows, reference=V5_RULE)
        self.assertEqual(block["counts"], {"signals": 4, "measured": 2, "waiting_close": 1, "no_atr": 1,
                                           "published": 2})
        summary = block["policies"][0]["summary"]
        self.assertEqual((summary["closed"], summary["open"], summary["exits"]["sl"]), (1, 1, 1))
        self.assertEqual(summary["closed_win_pct"], 0.0)
        self.assertEqual(summary["closed_sl_pct"], 100.0)
        self.assertIsNone(summary["closed_excess_t"])  # one signal date
        self.assertFalse(summary["enough_closed"])
        self.assertEqual(block["definition"]["bars_to"], "2026-12-07")
        self.assertEqual(block["definition"]["cost_round_trip_pct"], COST)
        # Empty fields are left out of the published trades.
        self.assertNotIn("exit_date", outcome(block, "plan", 1 if block["trades"][0]["symbol"] == "AAA" else 0))

    def test_day_t_uses_one_mean_per_signal_date(self):
        days, t_value = plans._day_t([("d1", 1.0), ("d1", 3.0), ("d2", 1.0), ("d3", 3.0)])
        self.assertEqual(days, 3)
        self.assertAlmostEqual(t_value, round(2.0 / (1.0 / 3 ** 0.5), 2))


class SafeWrapperTests(unittest.TestCase):
    def test_a_failure_leaves_the_block_empty_and_warns(self):
        import contextlib, io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            block = plans.safe_plan_outcomes(None, None, [], version="ssi-test", plan=None, reference=None,
                                             cost_pct=COST, generated_at="t")
        self.assertIsNone(block)
        self.assertIn("::warning title=Kế hoạch mua chưa đo được ở lượt này::ssi-test", out.getvalue())

    def test_the_pipeline_calls_the_safe_wrapper(self):
        source = (Path(__file__).resolve().parents[1] / "scripts" / "ssi_independent_pipeline.py").read_text(encoding="utf-8")
        self.assertIn('analyses[version]["plan_outcomes"] = safe_plan_outcomes(', source)
        self.assertNotIn("build_plan_outcomes(", source)


if __name__ == "__main__":
    unittest.main()
