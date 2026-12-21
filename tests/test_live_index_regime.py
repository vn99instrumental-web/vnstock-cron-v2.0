"""ADR-019: live VNINDEX regime (today vs yesterday's close), SSI and Gen6.

Both lanes keep their own copy of the v4.16-v4.18 ``classify_regime_op2``
rule (ADR-018: same raw input, separate calculation). These tests pin both
copies to the legacy function and to each other on identical inputs.
"""
from __future__ import annotations

import itertools
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from scripts.ssi_direct_collector import _specs  # noqa: E402
from scripts.ssi_independent_pipeline import independent_regime, regime_method  # noqa: E402
from scripts.ssi_raw_features import classify_live_index_regime as ssi_classify  # noqa: E402
from scripts.ssi_raw_features import live_index_context  # noqa: E402
try:  # Gen6 needs pandas; the SSI-only CI job checks the SSI copy alone.
    from scripts.vnstock6_v4_scoring import classify_live_index_regime as gen6_classify  # noqa: E402
    from scripts.vnstock6_v4_scoring import live_index_regime  # noqa: E402
except ModuleNotFoundError:  # pragma: no cover - exercised in the SSI CI job
    gen6_classify = live_index_regime = None
from utils.regime_v42 import classify_regime_op2  # noqa: E402


def _daily(closes: list[float], end: str = "2026-12-18") -> list[dict]:
    last = date.fromisoformat(end)
    days = [last - timedelta(days=offset) for offset in range(len(closes))][::-1]
    return [
        {"date": day.isoformat(), "open": close, "high": close, "low": close, "close": close, "volume": 1.0}
        for day, close in zip(days, closes)
    ]


def _bar(stamp: str, close: float) -> dict:
    return {"time": stamp, "open": close, "high": close, "low": close, "close": close, "volume": 10.0}


class LegacyRuleTest(unittest.TestCase):
    def test_both_copies_match_the_legacy_op2_rule(self) -> None:
        values = (-10.0, -1.2, -0.56, -0.09, 0.0, 0.09, 0.56, 1.2, 10.0)
        for y, t, c20 in itertools.product(values, values, (-5.0, -2.0, 1.5, 4.0, None)):
            legacy = classify_regime_op2(y + t, t, c20)["regime_raw"]
            self.assertEqual(ssi_classify(y, t, c20)[0], legacy, (y, t, c20))
            if gen6_classify is not None:
                self.assertEqual(gen6_classify(y, t, c20), ssi_classify(y, t, c20), (y, t, c20))

    def test_owner_examples(self) -> None:
        self.assertEqual(ssi_classify(10, -14, -5)[0], "DOWNTREND")
        self.assertEqual(ssi_classify(-10, 11, -5)[0], "UPTREND")
        self.assertEqual(ssi_classify(0.56, -0.09, -5)[0], "SIDEWAYS")
        self.assertEqual(ssi_classify(-0.5, -0.3, -5)[0], "DOWNTREND")
        self.assertEqual(ssi_classify(0.5, 0.3, 5)[0], "UPTREND")
        self.assertEqual(ssi_classify(-3, -3, 1.9)[0], "SIDEWAYS")


class LiveIndexContextTest(unittest.TestCase):
    def setUp(self) -> None:
        if live_index_regime is None:
            self.skipTest("Gen6 copy needs pandas")

    closes = [2000.0 - 5 * index for index in range(60)]  # falling: last 1705, c20 < -2

    def test_intraday_5m_level_against_yesterday_close(self) -> None:
        history = _daily(self.closes)
        bars = [_bar("2026-12-21 14:20:00", 1690.0), _bar("2026-12-21 14:25:00", 1720.0)]
        ssi = live_index_context(history, bars, "2026-12-21")
        gen6 = live_index_regime(history, "2026-12-21", 1720.0, "intraday_5m")
        self.assertEqual(ssi["vnindex_live_source"], "intraday_5m")
        self.assertEqual(ssi["vnindex_live_close"], 1720.0)
        self.assertEqual(ssi["vnindex_prev_close"], self.closes[-1])
        self.assertEqual(ssi["market_regime_live"], "UPTREND")  # reversal beyond yesterday
        for key in ("vnindex_live_close", "vnindex_prev_close", "vnindex_chg_pct_today",
                    "vnindex_chg_pct_yesterday", "vnindex_return_20d_live"):
            self.assertEqual(ssi[key], gen6[key], key)
        self.assertEqual(ssi["market_regime_live"], gen6["regime"])
        self.assertEqual(ssi["market_regime_reason"], gen6["reason"])

    def test_same_day_daily_bar_wins_over_5m(self) -> None:
        history = _daily(self.closes + [1630.0], end="2026-12-21")
        ssi = live_index_context(history, [_bar("2026-12-21 14:25:00", 1700.0)], "2026-12-21")
        gen6 = live_index_regime(history, "2026-12-21", 1700.0, "intraday_5m")
        self.assertEqual(ssi["vnindex_live_source"], "daily_bar")
        self.assertEqual(ssi["vnindex_live_close"], 1630.0)
        self.assertEqual(ssi["market_regime_live"], "DOWNTREND")
        self.assertEqual((gen6["vnindex_live_source"], gen6["regime"]), ("daily_bar", "DOWNTREND"))

    def test_kpoint_level_rescaled_and_ambiguous_level_rejected(self) -> None:
        history = _daily(self.closes)
        ssi = live_index_context(history, [_bar("2026-12-21 14:25:00", 1.72)], "2026-12-21")
        self.assertAlmostEqual(ssi["vnindex_live_close"], 1720.0)
        bad = live_index_context(history, [_bar("2026-12-21 14:25:00", 99.0)], "2026-12-21")
        self.assertIsNone(bad["market_regime_live"])
        self.assertEqual(bad["market_regime_reason"], "vnindex_live_unit_unresolved")
        self.assertIsNone(live_index_regime(history, "2026-12-21", 99.0, "intraday_5m")["regime"])

    def test_missing_level_falls_back_to_prior_close_rule(self) -> None:
        history = _daily(self.closes)
        live = live_index_context(history, [], "2026-12-21")
        self.assertIsNone(live["market_regime_live"])
        self.assertEqual(live["market_regime_reason"], "vnindex_live_unavailable")
        self.assertIsNone(live_index_regime(history, "2026-12-21")["regime"])
        row = {**live, "vnindex_close": 1500.0, "vnindex_ema20": 1550.0, "vnindex_ema50": 1600.0}
        self.assertEqual(independent_regime(row), "DOWNTREND")
        self.assertEqual(regime_method(row), "prior_close_ema_fallback")
        row.update({"market_regime_live": "UPTREND", "market_regime_method": "live_index_op2"})
        self.assertEqual(independent_regime(row), "UPTREND")
        self.assertEqual(regime_method(row), "live_index_op2")


class FloorPriceOneSidedBookTest(unittest.TestCase):
    """KOS/PNJ at the floor on 21/12: asks only, no bids (owner item D4)."""

    book = [{"asks": [{"price": 13300, "volume": 5574500}, {"price": 13350, "volume": 15700}],
             "bids": [], "symbol": "PNJ", "updated_at": "2026-12-21T14:39:43+07:00"}]

    def test_both_lanes_score_a_sell_wall_not_an_error(self) -> None:
        from scripts.ssi_raw_features import flow_features

        counts = [{"date": "2026-12-21", "total_buy_trade_volume": 1_000_000,
                   "total_sell_trade_volume": 1_000_000, "total_buy_trade": 2000, "total_sell_trade": 2000}]
        ssi = flow_features([], [], [], self.book, [], None, "2026-12-21", 13.3, trade_counts=counts)
        self.assertEqual((ssi["depth_wall_score"], ssi["depth_bid_volume"]), (-3.0, None))
        if live_index_regime is None:
            return
        from scripts.vnstock6_v4_scoring import depth_wall_metrics

        gen6 = depth_wall_metrics({"raw": {"order_book": self.book, "average_trade_size": 500.0}}, 13.3)
        self.assertEqual(gen6["score"], ssi["depth_wall_score"])


class CollectorSpecTest(unittest.TestCase):
    config = {
        "universe": ["ACB"], "history_calendar_days": 400, "market_history_calendar_days": 400,
        "flow_history_calendar_days": 60,
    }

    def test_intraday_collects_vnindex_5m_only_intraday(self) -> None:
        intraday = _specs(self.config, date(2026, 12, 21), "intraday")
        self.assertEqual(
            intraday["index_ohlcv_intraday"],
            [("VNINDEX", {"start": "2026-12-21", "end": "2026-12-21", "interval": "5m"})],
        )
        self.assertNotIn("index_ohlcv_intraday", _specs(self.config, date(2026, 12, 21), "daily"))
        self.assertNotIn("index_ohlcv_intraday", _specs(self.config, date(2026, 12, 21), "weekly"))


if __name__ == "__main__":
    unittest.main()
