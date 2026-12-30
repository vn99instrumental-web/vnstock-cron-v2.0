"""Gen 6 production insider/depth_wall definitions (ADR-022)."""
from __future__ import annotations

import random
import unittest

from scripts.vnstock6_signal_definitions import (
    LEGACY_SIGNAL_DEFINITIONS, SIGNAL_DEFINITIONS, apply_production_definitions,
    insider_window, tape_depth_wall, tape_session,
)

DAY = "2026-12-22"
BOOK = [{
    "bids": [{"price": 19250, "volume": 251000}, {"price": 19200, "volume": 1077400}, {"price": 19150, "volume": 773400}],
    "asks": [{"price": 19300, "volume": 24400}, {"price": 19350, "volume": 34400}, {"price": 19400, "volume": 50300}],
}]


def deal(day: str | None, side: str, shares: int = 1000, start: str | None = None) -> dict:
    return {
        "side": side, "execution": {"date": day, "shares": shares if day else None},
        "registration": {"start_date": start, "end_date": None, "shares": None},
    }


def notice(side: str, start: str | None, end: str | None, day: str | None = None, shares: int | None = 1000,
           name: str | None = "Nguyễn Văn Á") -> dict:
    """One FHSC notice: a registration without ``day``, a result with it."""
    return {
        "filer_name": name, "side": side, "execution": {"date": day, "shares": shares if day else None},
        "registration": {"start_date": start, "end_date": end, "shares": 1000},
    }


# ADR-073, (notices, buys, sells, net shares) on DAY: what the provider really sends.
PERIOD, OTHER_PERIOD = ("2026-11-04", "2026-12-03"), ("2026-12-04", "2026-12-31")
DEAL_CASES = {
    "registered, no result yet": ([notice("TRADE_BUY", *PERIOD)], 1, 0, 0),
    "registered and done": ([notice("TRADE_BUY", *PERIOD, "2026-11-20"), notice("TRADE_BUY", *PERIOD)], 1, 0, 1000),
    "done in part": ([notice("TRADE_SELL", *PERIOD), notice("TRADE_SELL", *PERIOD, "2026-12-03", 400)], 0, 1, -400),
    "never traded": ([notice("TRADE_SELL", *PERIOD, "2026-12-03", None), notice("TRADE_SELL", *PERIOD)], 0, 0, 0),
    "the result names the other side": (
        [notice("TRADE_SELL", *PERIOD, "2026-11-20"), notice("TRADE_BUY", *PERIOD)], 0, 1, -1000),
    "done as a transfer": ([notice("TRANSFER_IN", *PERIOD, "2026-11-20"), notice("TRADE_BUY", *PERIOD)], 0, 0, 0),
    "a result published twice, once without its period": (
        [notice("TRADE_SELL", *PERIOD, "2026-12-03"), notice("TRADE_SELL", None, None, "2026-12-03"),
         notice("TRADE_SELL", *PERIOD)], 0, 1, -1000),
    "a result published twice, on two days": (
        [notice("TRADE_BUY", *PERIOD, "2026-11-19", 1000), notice("TRADE_BUY", *PERIOD, "2026-11-20", 1100)], 1, 0, 1100),
    "two periods": ([notice("TRADE_BUY", *PERIOD, "2026-11-20"), notice("TRADE_BUY", *OTHER_PERIOD)], 2, 0, 1000),
    "two people": (
        [notice("TRADE_BUY", *PERIOD, "2026-11-20"), notice("TRADE_BUY", *PERIOD, name="Trần Thị B")], 2, 0, 1000),
    "the same name, typed another way": (
        [notice("TRADE_BUY", *PERIOD, "2026-11-20"), notice("TRADE_BUY", *PERIOD, name=" NGUYỄN  Văn Á ")], 1, 0, 1000),
    "no name, nothing to match": (
        [notice("TRADE_BUY", *PERIOD, "2026-11-20", name=None), notice("TRADE_BUY", *PERIOD, name=None)], 2, 0, 1000),
    "a period given with the time of day": (
        [notice("TRADE_BUY", *PERIOD, "2026-11-20"), notice("TRADE_BUY", *(f"{day}T00:00:00" for day in PERIOD))], 1, 0, 1000),
    "values of another type": ([notice("TRADE_BUY", {"day": 4}, ["2026-12-03"], "2026-11-20", name=["An"])] * 2, 1, 0, 1000),
    "the result comes after the signal date": (
        [notice("TRADE_BUY", *OTHER_PERIOD, "2026-12-28"), notice("TRADE_BUY", *OTHER_PERIOD)], 1, 0, 0),
}


def tape_row(**overrides) -> dict:
    row = {
        "trading_date": DAY, "observed_at": f"{DAY}T14:50:01+07:00", "first_tick_at": f"{DAY}T09:00:02+07:00",
        "complete": True, "reference_cumulative_volume": 6000, "captured_volume": 6000,
        "total_buy_trade": 20, "total_buy_trade_volume": 2000,
        "total_sell_trade": 30, "total_sell_trade_volume": 3000,
        "unclassified_trade": 5, "unclassified_trade_volume": 1000,
        "pre_join_volume": 0, "missed_volume": 0, "no_cumulative_ticks": 0, "inconsistent": 0,
    }
    row.update(overrides)
    return row


def tape_envelope(row: dict | None) -> dict:
    return {
        "status": "success", "rows": [row] if row else [],
        "tape_selection": {"kind": "session_final", "label": "final", "sha256": "abc"},
    }


class InsiderWindowTests(unittest.TestCase):
    def test_confirmed_empty_answer_is_a_known_neutral(self):
        result = insider_window(
            {"status": "empty", "rows": [], "provider_pagination": {"verified_empty": True}}, DAY,
        )
        self.assertEqual((result["insider_90d_status"], result["score"]), ("verified_empty", 0.0))

    def test_unknown_answer_stays_missing(self):
        for envelope in (None, {"status": "error"}, {"status": "empty", "provider_pagination": {}}):
            with self.subTest(envelope=envelope):
                result = insider_window(envelope, DAY)
                self.assertEqual(result["insider_90d_status"], "missing")
                self.assertIsNone(result["score"])

    def test_only_deals_inside_the_90_day_window_count(self):
        rows = [
            deal("2026-09-23", "TRADE_BUY"),          # exactly 90 days before: inside
            deal("2026-09-22", "TRADE_BUY"),          # 91 days before: outside
            deal("2026-12-01", "TRADE_BUY", 500),
            deal("2026-12-10", "TRADE_SELL", 200),
            deal("2026-12-11", "TRANSFER_OUT"),       # no side
            deal(None, "TRADE_BUY", start="2026-12-15"),  # registration, dated from its start
            deal("2026-12-23", "TRADE_BUY"),          # after the signal date
        ]
        result = insider_window({"status": "success", "rows": rows}, DAY)
        self.assertEqual((result["insider_90d_buy_count"], result["insider_90d_sell_count"]), (3, 1))
        self.assertEqual(result["insider_90d_net_shares"], 1000 + 500 - 200)
        self.assertEqual((result["insider_90d_status"], result["score"]), ("window_scored", 1.0))

    def test_old_deals_only_score_neutral(self):
        result = insider_window({"status": "success", "rows": [deal("2026-06-12", "TRADE_BUY")]}, DAY)
        self.assertEqual((result["insider_90d_status"], result["score"]), ("no_deals_in_window", 0.0))

    def test_each_deal_counts_once_by_its_result(self):
        for name, (rows, buys, sells, net) in DEAL_CASES.items():
            for order in (rows, rows[::-1]):
                with self.subTest(name, rows=order):
                    result = insider_window({"status": "success", "rows": order}, DAY)
                    self.assertEqual((result["insider_90d_buy_count"], result["insider_90d_sell_count"],
                                      result["insider_90d_net_shares"]), (buys, sells, net))
                    self.assertEqual(result["insider_90d_status"], "window_scored" if buys + sells else "no_deals_in_window")

    def test_net_count_bands(self):
        for buys, sells, score in ((3, 0, 2.0), (1, 0, 1.0), (1, 1, 0.0), (0, 2, -1.0), (0, 3, -2.0)):
            rows = [deal("2026-12-01", "TRADE_BUY")] * buys + [deal("2026-12-01", "TRADE_SELL")] * sells
            with self.subTest(buys=buys, sells=sells):
                self.assertEqual(insider_window({"status": "success", "rows": rows}, DAY)["score"], score)


class TradeTapeTests(unittest.TestCase):
    def test_complete_tape_averages_side_classified_trades_only(self):
        result = tape_session(tape_envelope(tape_row(total_buy_trade=10, total_sell_trade=25)), DAY)
        self.assertEqual((result["depth_tape_status"], result["depth_tape_quality"]), ("tape_ready", "complete"))
        self.assertEqual(result["depth_tape_average_trade_size"], 5000 / 35)
        self.assertEqual(result["depth_tape_snapshot_kind"], "session_final")

    def test_partial_tape_with_accounted_gap_and_enough_coverage(self):
        row = tape_row(complete=False, captured_volume=4000, total_buy_trade_volume=1500,
                       total_sell_trade_volume=2000, unclassified_trade_volume=500, pre_join_volume=2000)
        result = tape_session(tape_envelope(row), DAY)
        self.assertEqual((result["depth_tape_status"], result["depth_tape_quality"]), ("tape_ready", "partial"))
        self.assertAlmostEqual(result["depth_tape_volume_coverage"], 4000 / 6000)

    def test_rejects_low_coverage_unaccounted_gap_thin_and_other_session(self):
        cases = {
            "tape_incomplete": tape_row(complete=False, captured_volume=2000, total_buy_trade_volume=1000,
                                        total_sell_trade_volume=1000, unclassified_trade_volume=0,
                                        pre_join_volume=4000),
            "tape_incomplete_gap": tape_row(complete=False, captured_volume=4000, total_buy_trade_volume=1500,
                                            total_sell_trade_volume=2000, unclassified_trade_volume=500),
            "tape_thin": tape_row(total_buy_trade=10, total_sell_trade=10),
            "tape_other_session": tape_row(trading_date="2026-12-19"),
        }
        for name, row in cases.items():
            with self.subTest(name=name):
                result = tape_session(tape_envelope(row), DAY)
                self.assertEqual(result["depth_tape_status"], name.removesuffix("_gap"))
                self.assertIsNone(result["depth_tape_average_trade_size"])
        self.assertEqual(tape_session(None, DAY)["depth_tape_status"], "tape_missing")

    def test_wall_uses_the_tape_average_as_denominator(self):
        market = {"trade_tape": tape_session(tape_envelope(tape_row()), DAY), "raw": {"order_book": BOOK}}
        result = tape_depth_wall(market, 19.25)
        # avg 5000/50 = 100 shares; biggest bid within 2% is 1,077,400 (>= 250x),
        # biggest ask 50,300 (>= 250x): 3 - 3 = 0.
        self.assertEqual(result["depth_tape_status"], "tape_scored")
        self.assertEqual(result["depth_tape_wall_score"], 0.0)
        self.assertEqual((result["depth_tape_bid_price"], result["depth_tape_bid_volume"]), (19.2, 1077400))

    def test_no_order_book_is_reported(self):
        market = {"trade_tape": tape_session(tape_envelope(tape_row()), DAY), "raw": {"order_book": []}}
        self.assertEqual(tape_depth_wall(market, 19.25)["depth_tape_status"], "missing_order_book")


class ProductionDefinitionTests(unittest.TestCase):
    def test_market_without_raw_inputs_keeps_legacy_definitions(self):
        signals = {"s_insider": 2.0, "s_depth_wall": None, "s_ff_net": 1.0}
        result = apply_production_definitions(signals, {"raw": {}}, 19.25)
        self.assertFalse(result["windowed"])
        self.assertEqual(result["signals"], signals)
        self.assertEqual(result["definitions"], LEGACY_SIGNAL_DEFINITIONS)

    def test_raw_market_scores_production_and_keeps_the_legacy_pair(self):
        market = {
            "insider_window": insider_window({"status": "success", "rows": [deal("2026-06-12", "TRADE_BUY")]}, DAY),
            "trade_tape": tape_session(tape_envelope(tape_row(total_buy_trade=10, total_sell_trade=25)), DAY),
            "raw": {"order_book": BOOK},
        }
        signals = {"s_insider": 2.0, "s_depth_wall": None, "s_ff_net": 1.0}
        result = apply_production_definitions(signals, market, 19.25)
        self.assertTrue(result["windowed"])
        self.assertEqual(result["definitions"], SIGNAL_DEFINITIONS)
        self.assertEqual(result["signals"]["s_insider"], 0.0)
        self.assertIsNotNone(result["signals"]["s_depth_wall"])
        self.assertEqual(result["signals"]["s_ff_net"], 1.0)
        self.assertEqual(result["legacy_signals"], {"insider": 2.0, "depth_wall": None})
        self.assertEqual(result["evidence"]["insider_90d_status"], "no_deals_in_window")

    def test_unscored_tape_falls_back_to_the_legacy_wall(self):
        market = {
            "insider_window": insider_window(None, DAY),
            "trade_tape": tape_session(tape_envelope(tape_row(total_buy_trade=1, total_sell_trade=1)), DAY),
            "raw": {"order_book": BOOK},
        }
        result = apply_production_definitions({"s_insider": None, "s_depth_wall": 1.0}, market, 19.25)
        self.assertEqual(result["signals"]["s_depth_wall"], 1.0)
        self.assertEqual(result["evidence"]["depth_tape_status"], "tape_thin")


class CrossEngineTests(unittest.TestCase):
    """The two engines are independent code; identical inputs must agree."""

    @staticmethod
    def random_notices(seed: int) -> list[dict]:
        pick = random.Random(seed)
        return [
            notice(
                pick.choice(("TRADE_BUY", "TRADE_SELL", "TRANSFER_OUT")),
                *pick.choice((PERIOD, OTHER_PERIOD, ("2026-09-01", "2026-09-30"), (None, None))),
                pick.choice((None, "2026-09-22", "2026-09-23", "2026-11-20", "2026-12-03", "2026-12-28")),
                pick.choice((None, 0, 500, 1000)), pick.choice(("An", " an", "Bình", None)),
            )
            for _ in range(pick.randint(1, 12))
        ]

    def test_matches_ssi_on_the_same_inputs(self):
        from scripts.ssi_independent_pipeline import _production_depth, _production_insider
        from scripts.ssi_raw_features import insider_window_features, tape_depth_features

        insider_cases = [
            None,
            {"status": "empty", "rows": [], "provider_pagination": {"verified_empty": True}},
            {"status": "success", "rows": [deal("2026-06-12", "TRADE_BUY")]},
            {"status": "success", "rows": [deal("2026-12-01", "TRADE_BUY")] * 3 + [deal("2026-11-01", "TRADE_SELL")]},
            {"status": "success", "rows": [deal(None, "TRADE_SELL", start="2026-12-20"), deal("2026-12-21", "GIFT_OUT")]},
            *({"status": "success", "rows": rows} for rows, *_ in DEAL_CASES.values()),
            # Everything at once, and notices drawn at random from few people, days and periods.
            {"status": "success", "rows": [row for rows, *_ in DEAL_CASES.values() for row in rows]},
            *({"status": "success", "rows": self.random_notices(seed)} for seed in range(300)),
        ]
        for envelope in insider_cases:
            with self.subTest(insider=envelope):
                gen6 = insider_window(envelope, DAY)
                ssi = insider_window_features(envelope, DAY)
                self.assertEqual(gen6["score"], _production_insider(ssi))
                for key in ("insider_90d_buy_count", "insider_90d_sell_count", "insider_90d_net_shares", "insider_90d_status"):
                    self.assertEqual(gen6[key], ssi[key], key)

        tape_cases = [
            tape_row(),
            tape_row(total_buy_trade=10, total_sell_trade=25),
            tape_row(complete=False, captured_volume=4000, total_buy_trade_volume=1500,
                     total_sell_trade_volume=2000, unclassified_trade_volume=500, pre_join_volume=2000),
            tape_row(complete=False, captured_volume=2000, total_buy_trade_volume=1000,
                     total_sell_trade_volume=1000, unclassified_trade_volume=0, pre_join_volume=4000),
            tape_row(total_buy_trade=10, total_sell_trade=10),
            tape_row(trading_date="2026-12-19"),
        ]
        for row in tape_cases:
            for book in (BOOK, []):
                with self.subTest(tape=row, book=bool(book)):
                    envelope = tape_envelope(row)
                    gen6 = tape_depth_wall({"trade_tape": tape_session(envelope, DAY), "raw": {"order_book": book}}, 19.25)
                    ssi = tape_depth_features(envelope, book, DAY, 19.25)
                    for key in gen6:
                        self.assertEqual(gen6[key], ssi[key], key)
                    self.assertEqual(
                        gen6["depth_tape_wall_score"] if gen6["depth_tape_status"] in {"tape_scored", "tape_partial_scored"} else None,
                        _production_depth({**ssi, "depth_wall_score": None}),
                    )


if __name__ == "__main__":
    unittest.main()
