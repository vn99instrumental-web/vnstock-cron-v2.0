"""ADR-016/017: trade-tape depth_wall and windowed insider (production since
ADR-017, legacy definitions kept as counterfactuals), plus the single
financial-sector classifier (EVF consistency fix)."""
from __future__ import annotations

import json
import tempfile
import unicodedata
import unittest
from datetime import date, datetime
from pathlib import Path

from scripts import ssi_trade_tape as tape
from scripts.ssi_direct_collector import trade_tape_envelopes
from scripts.ssi_independent_pipeline import (
    INDICATOR_EVIDENCE_FIELDS, _production_depth, _production_insider, independent_signals,
    legacy_signals, score_row,
)
from scripts.ssi_raw_features import (
    INSIDER_WINDOW_FIELDS, ORDER_FLOW_TAPE_FIELDS, TAPE_DEPTH_FIELDS, _is_financial, insider_window_features,
    tape_depth_features, tape_row_accounted, tape_row_complete,
)
from scripts.ssi_trade_tape import ICT, TapeBook

ROOT = Path(__file__).resolve().parents[1]
DAY = "2026-12-21"


def tick(q, v, si="B"):
    return {"topic": "trade.FPT", "channel": "DATA", "data": {"s": "FPT", "q": q, "v": v, "si": si}}


def complete_row(**overrides):
    row = {
        "symbol": "FPT", "trading_date": DAY, "observed_at": f"{DAY}T10:21:30+07:00", "source": tape.SOURCE,
        "total_buy_trade": 40, "total_sell_trade": 20, "total_buy_trade_volume": 40_000,
        "total_sell_trade_volume": 20_000, "unclassified_trade": 1, "unclassified_trade_volume": 5_000,
        "captured_volume": 65_000, "reference_cumulative_volume": 65_000, "pre_join_volume": 0,
        "missed_volume": 0, "gap_events": 0, "duplicates": 0, "out_of_order": 0, "inconsistent": 0,
        "no_cumulative_ticks": 0, "first_tick_at": f"{DAY}T09:15:01+07:00",
        "last_tick_at": f"{DAY}T10:21:20+07:00", "complete": True,
    }
    row.update(overrides)
    return row


def book_row(bid_volume=250_000, ask_volume=10_000):
    # price 100 (kVND); levels within +-2% of price, volumes in shares.
    return {"bid_price_1": 99_800, "bid_volume_1": bid_volume, "ask_price_1": 100_200, "ask_volume_1": ask_volume}


class SnapshotTests(unittest.TestCase):
    def save_book(self, root, observed_at, final=False):
        book = TapeBook(DAY, ["FPT"])
        book.observe(tick(100, 100), f"{DAY}T09:15:00+07:00")
        return tape.save(book, "run1", observed_at, root, final=final)

    def test_snapshot_is_immutable_and_hash_verified(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.save_book(root, f"{DAY}T09:21:40+07:00")
            meta = tape.write_snapshot(DAY, "0922", root, run_id="42")
            self.assertEqual((meta["label"], meta["symbols_complete"], meta["run_id"]), ("0922", 1, "42"))
            with self.assertRaises(FileExistsError):
                tape.write_snapshot(DAY, "0922", root)
            with self.assertRaises(ValueError):
                tape.write_snapshot(DAY, "9:22", root)
            (root / DAY / "snapshots" / "0922.jsonl").write_text("tampered\n")
            with self.assertRaises(RuntimeError):
                tape.select_tape(DAY, datetime(2026, 12, 21, 10, 0, tzinfo=ICT), root)

    def test_selection_never_sees_the_future_and_prefers_final(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.save_book(root, f"{DAY}T09:21:40+07:00")
            tape.write_snapshot(DAY, "0922", root)
            self.save_book(root, f"{DAY}T10:21:40+07:00")
            tape.write_snapshot(DAY, "1022", root)
            self.assertIsNone(tape.select_tape(DAY, datetime(2026, 12, 21, 9, 20, tzinfo=ICT), root))
            rows, evidence = tape.select_tape(DAY, datetime(2026, 12, 21, 10, 0, tzinfo=ICT), root)
            self.assertEqual((evidence["label"], evidence["kind"]), ("0922", "intraday_snapshot"))
            self.assertNotIn("average_active_trade_size", rows["FPT"])
            self.save_book(root, f"{DAY}T14:50:00+07:00", final=True)
            _, evidence = tape.select_tape(DAY, datetime(2026, 12, 21, 23, 30, tzinfo=ICT), root)
            self.assertEqual(evidence["kind"], "session_final")
            _, evidence = tape.select_tape(DAY, datetime(2026, 12, 21, 10, 30, tzinfo=ICT), root)
            self.assertEqual(evidence["label"], "1022")

    def test_collector_embeds_selected_tape_per_symbol(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.save_book(root, f"{DAY}T10:21:40+07:00")
            tape.write_snapshot(DAY, "1022", root)
            values = trade_tape_envelopes(
                ["FPT", "HPG"], date(2026, 12, 21), datetime(2026, 12, 21, 10, 26, tzinfo=ICT),
                "2026-12-21T03:26:00+00:00", root,
            )
            by_symbol = {value["symbol"]: value for value in values}
            self.assertEqual(by_symbol["FPT"]["status"], "success")
            self.assertEqual(by_symbol["FPT"]["tape_selection"]["label"], "1022")
            self.assertEqual(by_symbol["HPG"]["status"], "empty")
            empty = trade_tape_envelopes(["FPT"], date(2026, 12, 22), datetime(2026, 12, 22, 10, 26, tzinfo=ICT), "x", root)
            self.assertEqual(empty[0]["status"], "empty")
            self.assertNotIn("tape_selection", empty[0])


class SessionDateTransport:
    """Market data whose latest session is DAY; every other endpoint empty."""

    def fetch(self, endpoint, source, symbol, parameters):
        if endpoint in {"index_ohlcv", "ohlcv"}:
            return [{"time": day, "open": 100, "high": 101, "low": 99, "close": 100, "volume": 1000}
                    for day in ("2026-12-18", DAY)]
        return []


class CollectorTapeSessionTests(unittest.TestCase):
    """ADR-041: a release embeds the tape of the session it observes."""

    def collect(self, root, created_at, cadence="daily"):
        from scripts.ssi_direct_collector import collect_release
        config = {"minimum_ohlcv_symbols": 1, "max_workers": 1, "universe": ["FPT"],
                  "history_calendar_days": 30, "market_history_calendar_days": 30, "flow_history_calendar_days": 30}
        manifest = collect_release(config, SessionDateTransport(), root / "raw", cadence=cadence,
                                   created_at=created_at, tape_root=root / "tape")
        rows = (root / "raw" / "releases" / manifest["release_id"] / "market" / "trade-tape.jsonl").read_text().splitlines()
        return manifest, [json.loads(row) for row in rows]

    def test_run_before_the_open_embeds_the_previous_session_final_tape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            book = TapeBook(DAY, ["FPT"])
            book.observe(tick(100, 100), f"{DAY}T09:15:00+07:00")
            tape.save(book, "run1", f"{DAY}T14:50:00+07:00", root / "tape", final=True)
            # 07:30 ICT the next calendar day, before that day's session.
            manifest, envelopes = self.collect(root, datetime(2026, 12, 22, 0, 30, tzinfo=ICT).astimezone(ICT))
            self.assertEqual(manifest["market_signal_date"], DAY)
            self.assertEqual(manifest["collection_query_end_date"], "2026-12-22")
            self.assertEqual(envelopes[0]["parameters"]["trading_date"], DAY)
            self.assertEqual(envelopes[0]["status"], "success")
            self.assertEqual(envelopes[0]["tape_selection"]["kind"], "session_final")

    def test_run_on_the_session_day_is_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            book = TapeBook(DAY, ["FPT"])
            book.observe(tick(100, 100), f"{DAY}T09:15:00+07:00")
            tape.save(book, "run1", f"{DAY}T14:50:00+07:00", root / "tape", final=True)
            manifest, envelopes = self.collect(root, datetime(2026, 12, 21, 23, 30, tzinfo=ICT))
            self.assertEqual(manifest["collection_query_end_date"], DAY)
            self.assertEqual(envelopes[0]["parameters"]["trading_date"], DAY)
            self.assertEqual(envelopes[0]["status"], "success")


class TapeDepthTests(unittest.TestCase):
    def envelope(self, row):
        return {"status": "success", "rows": [row], "tape_selection": {
            "kind": "intraday_snapshot", "label": "1022", "sha256": "abc", "observed_at": row["observed_at"]}}

    def test_complete_tape_scores_wall_with_same_formula(self):
        result = tape_depth_features(self.envelope(complete_row()), [book_row()], DAY, 100)
        self.assertEqual(result["depth_tape_status"], "tape_scored")
        self.assertEqual(result["depth_tape_average_trade_size"], 1000)  # (40k+20k)/(40+20)
        self.assertEqual(result["depth_tape_bid_multiple"], 250)
        self.assertEqual(result["depth_tape_wall_score"], 3.0)
        self.assertEqual(result["depth_tape_snapshot_label"], "1022")
        self.assertEqual(set(result), set(TAPE_DEPTH_FIELDS) | set(ORDER_FLOW_TAPE_FIELDS))
        # ADR-025: the same tape row carries the buy-pressure counts.
        self.assertEqual(
            {key: result[key] for key in ORDER_FLOW_TAPE_FIELDS},
            {"of_tape_buy_trades": 40, "of_tape_sell_trades": 20, "of_tape_unclassified_trades": 1,
             "of_tape_total_trades": 61, "of_tape_usable": True},
        )

    def test_any_late_join_gap_or_mismatch_blocks_scoring(self):
        for overrides in ({"pre_join_volume": 500}, {"missed_volume": 10}, {"inconsistent": 1},
                          {"reference_cumulative_volume": 70_000}, {"complete": False}):
            row = complete_row(**overrides)
            self.assertFalse(tape_row_complete(row), overrides)
            result = tape_depth_features(self.envelope(row), [book_row()], DAY, 100)
            self.assertEqual(result["depth_tape_status"], "tape_incomplete", overrides)
            self.assertIsNone(result["depth_tape_wall_score"])

    def test_late_join_with_accounted_gap_scores_from_captured_trades(self):
        # Joined after 5,000 shares had traded: 60k captured of 65k (92%).
        row = complete_row(complete=False, pre_join_volume=5_000, captured_volume=60_000,
                           unclassified_trade=0, unclassified_trade_volume=0,
                           first_tick_at=f"{DAY}T13:00:00+07:00")
        self.assertFalse(tape_row_complete(row))
        self.assertTrue(tape_row_accounted(row))
        result = tape_depth_features(self.envelope(row), [book_row()], DAY, 100)
        self.assertEqual(result["depth_tape_status"], "tape_partial_scored")
        self.assertEqual(result["depth_tape_quality"], "partial")
        self.assertEqual(result["depth_tape_average_trade_size"], 1000)  # captured trades only
        self.assertEqual(result["depth_tape_wall_score"], 3.0)
        self.assertEqual(result["depth_tape_pre_join_volume"], 5_000)
        self.assertEqual(result["depth_tape_first_tick_at"], f"{DAY}T13:00:00+07:00")
        self.assertAlmostEqual(result["depth_tape_volume_coverage"], 60 / 65)
        self.assertEqual(_production_depth(result), 3.0)

    def test_reconnect_gap_is_dropped_not_imputed(self):
        row = complete_row(complete=False, missed_volume=5_000, captured_volume=60_000,
                           unclassified_trade=0, unclassified_trade_volume=0, gap_events=1)
        result = tape_depth_features(self.envelope(row), [book_row()], DAY, 100)
        self.assertEqual(result["depth_tape_status"], "tape_partial_scored")
        self.assertEqual(result["depth_tape_missed_volume"], 5_000)

    def test_partial_tape_below_min_coverage_or_unaccounted_is_rejected(self):
        low = complete_row(complete=False, pre_join_volume=40_000, captured_volume=25_000,
                           total_buy_trade_volume=20_000, total_sell_trade_volume=5_000,
                           unclassified_trade=0, unclassified_trade_volume=0)
        self.assertTrue(tape_row_accounted(low))
        result = tape_depth_features(self.envelope(low), [book_row()], DAY, 100)
        self.assertEqual(result["depth_tape_status"], "tape_incomplete")
        self.assertIsNone(result["depth_tape_wall_score"])
        self.assertIsNone(_production_depth(result))
        unaccounted = complete_row(complete=False, pre_join_volume=1_000, captured_volume=60_000,
                                   unclassified_trade=0, unclassified_trade_volume=0)
        self.assertFalse(tape_row_accounted(unaccounted))  # 60k + 1k != 65k
        self.assertEqual(tape_depth_features(self.envelope(unaccounted), [book_row()], DAY, 100)["depth_tape_status"], "tape_incomplete")
        flagless = complete_row(complete=False)
        self.assertFalse(tape_row_accounted(flagless))

    def test_thin_other_session_missing_and_no_book(self):
        thin = complete_row(total_buy_trade=10, total_sell_trade=5)
        self.assertEqual(tape_depth_features(self.envelope(thin), [book_row()], DAY, 100)["depth_tape_status"], "tape_thin")
        other = complete_row(trading_date="2026-12-18")
        self.assertEqual(tape_depth_features(self.envelope(other), [book_row()], DAY, 100)["depth_tape_status"], "tape_other_session")
        self.assertEqual(tape_depth_features(None, [book_row()], DAY, 100)["depth_tape_status"], "tape_missing")
        self.assertEqual(tape_depth_features(self.envelope(complete_row()), [], DAY, 100)["depth_tape_status"], "missing_order_book")


class InsiderWindowTests(unittest.TestCase):
    def deal(self, side, executed=None, registered=None, shares=1000):
        return {"side": side, "execution": {"date": executed, "shares": shares if executed else None},
                "registration": {"start_date": registered}}

    def notice(self, side, name="Nguyễn Văn Á", period=(None, None), executed=None, shares=19_000):
        """One FHSC notice: a registration without ``executed``, a result with it."""
        return {"filer_name": name, "side": side,
                "execution": {"date": executed, "shares": shares if executed else None},
                "registration": {"start_date": period[0], "end_date": period[1], "shares": 19_000}}

    def counts(self, *rows, day=DAY):
        result = insider_window_features({"status": "success", "rows": list(rows)}, day)
        return result["insider_90d_buy_count"], result["insider_90d_sell_count"], result["insider_90d_net_shares"]

    def test_verified_empty_is_neutral_not_missing(self):
        envelope = {"status": "empty", "rows": [], "provider_pagination": {"verified_empty": True}}
        result = insider_window_features(envelope, DAY, release_id="r1")
        self.assertEqual((result["insider_90d_status"], result["insider_90d_buy_count"]), ("verified_empty", 0))
        self.assertEqual(_production_insider(result), 0.0)
        unknown = insider_window_features({"status": "empty", "rows": []}, DAY)
        self.assertEqual(unknown["insider_90d_status"], "missing")
        self.assertIsNone(_production_insider(unknown))

    def test_window_counts_only_recent_deals(self):
        envelope = {"status": "success", "resolved_from_release_id": "old", "rows": [
            self.deal("TRADE_BUY", "2026-12-02"), self.deal("TRADE_BUY", "2026-10-01"),
            self.deal("TRADE_SELL", "2026-06-01"), self.deal("TRADE_BUY", registered="2026-12-10"),
            self.deal("TRANSFER_OUT", "2026-12-01"),
        ]}
        result = insider_window_features(envelope, DAY)
        self.assertEqual((result["insider_90d_buy_count"], result["insider_90d_sell_count"]), (3, 0))
        self.assertEqual(result["insider_source_release_id"], "old")
        self.assertEqual(_production_insider(result), 2.0)
        stale = insider_window_features({"status": "success", "rows": [self.deal("TRADE_SELL", "2025-12-01")]}, DAY)
        self.assertEqual(stale["insider_90d_status"], "no_deals_in_window")
        self.assertEqual(_production_insider(stale), 0.0)
        self.assertEqual(set(result), set(INSIDER_WINDOW_FIELDS))

    def test_a_deal_counts_once_by_its_result(self):
        # ADR-073. VCB on 29/12/2026: a registration had been counted, then its result was as well.
        period = ("2026-12-01", "2026-12-18")
        registered = self.notice("TRADE_BUY", period=period)
        done = self.notice("TRADE_BUY", period=period, executed="2026-12-17")
        self.assertEqual(self.counts(registered), (1, 0, 0.0))
        self.assertEqual(self.counts(done, registered), (1, 0, 19_000.0))
        self.assertEqual(self.counts(registered, done), (1, 0, 19_000.0))  # the order of the notices is no matter
        partly = self.notice("TRADE_BUY", period=period, executed="2026-12-18", shares=5_000)
        self.assertEqual(self.counts(partly, registered), (1, 0, 5_000.0))
        # The result says what was done, also where the registration names another side.
        self.assertEqual(self.counts(self.notice("TRADE_SELL", period=period, executed="2026-12-17"), registered),
                         (0, 1, -19_000.0))
        self.assertEqual(self.counts(self.notice("TRANSFER_IN", period=period, executed="2026-12-17"), registered),
                         (0, 0, 0.0))

    def test_other_people_and_other_periods_are_other_deals(self):
        period, later = ("2026-11-02", "2026-11-30"), ("2026-12-02", "2026-12-18")
        rows = [self.notice("TRADE_SELL", period=period, executed="2026-11-20"), self.notice("TRADE_SELL", period=period),
                self.notice("TRADE_SELL", period=later), self.notice("TRADE_SELL", "Trần Thị B", period=period)]
        self.assertEqual(self.counts(*rows), (0, 3, -19_000.0))
        # The same name in other letters, spaces or accents encoding is the same person.
        same = self.notice("TRADE_SELL", unicodedata.normalize("NFD", " NGUYỄN  Văn Á "), period=period)
        self.assertEqual(self.counts(rows[0], same), (0, 1, -19_000.0))
        # Without a name two notices cannot be told to be one deal.
        self.assertEqual(self.counts(self.notice("TRADE_BUY", None, period), self.notice("TRADE_BUY", None, period, "2026-11-20")),
                         (2, 0, 19_000.0))

    def test_a_result_published_again_counts_once(self):
        # SBT, 07/10/2026: one sale, a result with its period and another without.
        period = ("2026-09-08", "2026-10-07")
        full = self.notice("TRADE_SELL", period=period, executed="2026-10-07", shares=55_743_990)
        bare = self.notice("TRADE_SELL", executed="2026-10-07", shares=55_743_990)
        for rows in ((full, bare), (bare, full), (bare, full, self.notice("TRADE_SELL", period=period))):
            self.assertEqual(self.counts(*rows), (0, 1, -55_743_990.0))
        # One period with results of two days, as BWE has on 18 and 19/09/2026: the newest is kept.
        first = self.notice("TRADE_BUY", period=period, executed="2026-09-29", shares=30_000)
        second = self.notice("TRADE_BUY", period=period, executed="2026-09-30", shares=31_000)
        self.assertEqual(self.counts(first, second), (1, 0, 31_000.0))
        # Another day or another number of shares, and no period: another deal.
        self.assertEqual(self.counts(bare, self.notice("TRADE_SELL", executed="2026-10-08", shares=55_743_990))[1], 2)
        self.assertEqual(self.counts(bare, self.notice("TRADE_SELL", executed="2026-10-07", shares=1))[1], 2)

    def test_a_registration_that_was_never_traded_is_no_deal(self):
        # BVH, 18/11/2026: registered to sell, and the period ended with no share sold.
        period = ("2026-10-20", "2026-11-18")
        registered = self.notice("TRADE_SELL", period=period)
        for shares in (None, 0):
            nothing = self.notice("TRADE_SELL", period=period, executed="2026-11-18", shares=shares)
            result = insider_window_features({"status": "success", "rows": [nothing, registered]}, DAY)
            self.assertEqual((result["insider_90d_buy_count"], result["insider_90d_sell_count"]), (0, 0))
            self.assertEqual(result["insider_90d_status"], "no_deals_in_window")
            self.assertEqual(_production_insider(result), 0.0)

    def test_a_result_of_a_later_day_is_not_known_yet(self):
        period = ("2026-12-10", "2026-12-31")
        rows = [self.notice("TRADE_BUY", period=period, executed="2026-12-28"), self.notice("TRADE_BUY", period=period)]
        self.assertEqual(self.counts(*rows, day="2026-12-21"), (1, 0, 0.0))
        self.assertEqual(self.counts(*rows, day="2026-12-28"), (1, 0, 19_000.0))
        self.assertEqual(self.counts(*rows, day="2026-12-09"), (0, 0, 0.0))


class ProductionDefinitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = json.loads((ROOT / "config" / "ssi_independent.json").read_text(encoding="utf-8"))

    def sample(self):
        from tests.test_ssi_independent_pipeline import SsiIndependentPipelineTests
        row = SsiIndependentPipelineTests.sample(None)
        row.pop("depth_bid_multiple")
        row.pop("depth_ask_multiple")
        return row

    def test_new_definitions_drive_production_and_legacy_is_counterfactual(self):
        row = self.sample()
        legacy_only = score_row(row, self.config, "ssi-v4.18-independent")
        row.update({"depth_tape_status": "tape_scored", "depth_tape_wall_score": -3.0,
                    "insider_90d_status": "window_scored", "insider_90d_buy_count": 0, "insider_90d_sell_count": 5})
        scored = score_row(row, self.config, "ssi-v4.18-independent")
        self.assertEqual(scored["signals"]["depth_wall"], -3.0)
        self.assertEqual(scored["signals"]["insider"], -2.0)
        self.assertEqual(scored["legacy_signals"], {"insider": 2.0, "depth_wall": None})
        # The combined legacy counterfactual reproduces the pre-ADR-017 score.
        self.assertEqual(scored["score_trade_legacy"], legacy_only["score_trade"])
        self.assertEqual(scored["decision_legacy"], legacy_only["decision"])
        # ADR-018: hold and display fields also have a Gen6-equivalent view.
        self.assertEqual(scored["score_hold_legacy"], legacy_only["score_hold"])
        self.assertEqual(scored["confidence_legacy"], legacy_only["confidence"])
        self.assertEqual(scored["n_supergroups_aligned_legacy"], legacy_only["n_supergroups_aligned"])
        self.assertNotEqual(scored["score_hold"], scored["score_hold_legacy"])
        self.assertLess(scored["score_trade"], scored["score_trade_legacy"])
        self.assertEqual(scored["_legacy_delta"], round(scored["score_trade_legacy"] - scored["score_trade"], 2))
        self.assertIn("score_trade_legacy_insider", scored)
        self.assertIn("score_trade_legacy_depth", scored)
        self.assertEqual(scored["signal_definition_version"], "ssi-signal-defs-7")
        self.assertFalse(scored["legacy_contract"]["production_effect"])
        self.assertTrue(set(TAPE_DEPTH_FIELDS) | set(INSIDER_WINDOW_FIELDS) <= set(INDICATOR_EVIDENCE_FIELDS))

    def test_incomplete_tape_falls_back_to_legacy_wall(self):
        row = {"depth_tape_status": "tape_incomplete", "depth_tape_wall_score": 3.0,
               "depth_bid_multiple": 120, "depth_ask_multiple": 20}
        self.assertEqual(_production_depth(row), 2.0)
        self.assertIsNone(_production_depth({"depth_tape_status": "tape_incomplete", "depth_tape_wall_score": 3.0}))

    def test_rows_without_window_fields_keep_legacy_insider(self):
        row = {"insider_buy_count": 4, "insider_sell_count": 1}
        self.assertEqual(_production_insider(row), legacy_signals(row)["insider"])

    def test_v419_without_extras_ignores_depth(self):
        row = self.sample()
        row.update({"depth_tape_status": "tape_scored", "depth_tape_wall_score": 3.0})
        scored = score_row(row, self.config, "ssi-v4.19-shadow-independent")
        self.assertEqual(scored["score_trade_legacy_depth"], scored["score_trade"])


class FinancialClassifierTests(unittest.TestCase):
    def test_personal_finance_is_financial_in_features_and_scoring(self):
        for industry in ("Tài chính cá nhân", "Personal Finance", "Ngân hàng", "Dịch vụ tài chính"):
            self.assertTrue(_is_financial(industry), industry)
        self.assertFalse(_is_financial("Công nghệ thông tin"))
        row = {"fundamental_metrics": {"industry": "Tài chính cá nhân"}, "cash_flow_operating": 10,
               "cash_flow_quality": None}
        self.assertIsNone(independent_signals(row, "UPTREND")["cf_core"])


if __name__ == "__main__":
    unittest.main()
