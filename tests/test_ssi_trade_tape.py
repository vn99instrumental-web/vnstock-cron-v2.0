import gzip
import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from scripts import ssi_trade_tape as tape
from scripts.ssi_trade_tape import ICT, StreamRefused, SymbolTape, TapeBook


def tick(q, v, side="B", symbol="FPT"):
    return {"channel": "DATA", "topic": f"trade.{symbol}", "data": {"s": symbol, "q": q, "v": v, "si": side, "p": 48.3}}


class SymbolTapeTests(unittest.TestCase):
    def test_complete_session_from_first_trade(self):
        t = SymbolTape("FPT")
        for q, v, side in ((100, 100, "B"), (200, 300, "S"), (50, 350, "U")):
            self.assertTrue(t.apply({"q": q, "v": v, "si": side}, "09:15"))
        row = t.row("2026-12-21", "09:20")
        self.assertTrue(row["complete"])
        self.assertEqual((row["total_buy_trade"], row["total_sell_trade"], row["unclassified_trade"]), (1, 1, 1))
        self.assertEqual(row["average_active_trade_size"], 150)
        self.assertEqual(row["volume_coverage"], 1)

    def test_gap_is_measured_and_blocks_completeness(self):
        t = SymbolTape("FPT")
        t.apply({"q": 100, "v": 100, "si": "B"}, "a")
        t.apply({"q": 100, "v": 500, "si": "B"}, "b")  # 300 shares missed between ticks
        row = t.row("d", "o")
        self.assertEqual((row["gap_events"], row["missed_volume"]), (1, 300))
        self.assertFalse(row["complete"])

    def test_late_join_is_not_complete(self):
        t = SymbolTape("FPT")
        t.apply({"q": 100, "v": 10_100, "si": "S"}, "a")
        row = t.row("d", "o")
        self.assertEqual(row["pre_join_volume"], 10_000)
        self.assertFalse(row["complete"])

    def test_duplicate_and_out_of_order_are_skipped(self):
        t = SymbolTape("FPT")
        t.apply({"q": 100, "v": 100, "si": "B"}, "a")
        t.apply({"q": 100, "v": 200, "si": "B"}, "b")
        self.assertFalse(t.apply({"q": 100, "v": 200, "si": "B"}, "c"))
        self.assertFalse(t.apply({"q": 100, "v": 150, "si": "B"}, "d"))
        row = t.row("d", "o")
        self.assertEqual((row["duplicates"], row["out_of_order"], row["total_buy_trade"]), (1, 1, 2))
        self.assertTrue(row["complete"])

    def test_state_roundtrip_keeps_continuity_across_runs(self):
        t = SymbolTape("FPT")
        t.apply({"q": 100, "v": 100, "si": "B"}, "a")
        resumed = SymbolTape.from_state("FPT", json.loads(json.dumps(t.to_state())))
        resumed.apply({"q": 40, "v": 140, "si": "S"}, "b")  # afternoon continues from morning v
        self.assertTrue(resumed.row("d", "o")["complete"])


class TapeBookTests(unittest.TestCase):
    def test_routes_frames_and_ignores_candles(self):
        book = TapeBook("2026-12-21", ["FPT", "ACB"])
        book.observe({"method": "subscribe", "channel": "DATA", "status": "ok", "message": "Subscribed"}, "t")
        book.observe(tick(100, 100), "t")
        book.observe({"channel": "DATA", "topic": "trade.FPT@1m", "data": {"s": "FPT", "q": 9, "v": 9}}, "t")
        book.observe(tick(5, 5, symbol="HPG"), "t")
        self.assertEqual(book.health["subscribe_acks_ok"], 1)
        self.assertEqual(book.tapes["FPT"].counts["ticks"], 1)
        self.assertEqual(book.health["foreign_symbol_frames"], 1)
        self.assertEqual(len(book.ticks), 1)

    def test_scope_denial_raises(self):
        book = TapeBook("d", ["FPT"])
        with self.assertRaises(StreamRefused):
            book.observe({"method": "subscribe", "channel": "DATA", "status": "error", "message": "Denied (scope)"}, "t")

    def test_refusal_frame_carries_code(self):
        with self.assertRaises(StreamRefused) as ctx:
            TapeBook("d", ["FPT"]).observe({"code": 429, "msg": "Too many"}, "t")
        self.assertEqual(ctx.exception.code, 429)


class StorageTests(unittest.TestCase):
    def test_save_load_verify(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            book = TapeBook("2026-12-21", ["FPT"])
            book.observe(tick(100, 100), "09:15")
            book.mark("2026-12-21T09:20:00+07:00")
            summary = tape.save(book, "run1", "2026-12-21T09:21:00+07:00", root, final=True)
            self.assertEqual(summary["symbols_complete"], 1)
            self.assertEqual(tape.verify_day("2026-12-21", root)["ticks"], 1)
            marks = [json.loads(line) for line in gzip.decompress((root / "2026-12-21" / "marks.jsonl.gz").read_bytes()).splitlines()]
            self.assertEqual(len(marks), 1)
            resumed = tape.load_or_create("2026-12-21", ["FPT"], root)
            self.assertEqual(resumed.tapes["FPT"].last_cumulative, 100)
            (root / "2026-12-21" / "session-trade-counts.jsonl").write_text("tampered\n")
            with self.assertRaises(RuntimeError):
                tape.verify_day("2026-12-21", root)


class FakeSocket:
    def __init__(self, frames, clock):
        self.frames, self.clock, self.sent = [json.dumps(f) for f in frames], clock, []

    def send(self, text):
        self.sent.append(json.loads(text))

    def settimeout(self, _seconds):
        pass

    def recv(self):
        self.clock.advance(60)
        if not self.frames:
            raise ConnectionResetError("drop")
        return self.frames.pop(0)

    def close(self):
        pass


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 21, 9, 14, 0, tzinfo=ICT)

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)

    def __call__(self):
        return self.now


class RunStreamTests(unittest.TestCase):
    def test_reconnects_and_reconciles(self):
        clock = Clock()
        sockets = [
            FakeSocket([{"method": "subscribe", "channel": "DATA", "status": "ok", "message": "ok"}, tick(100, 100)], clock),
            FakeSocket([tick(50, 150, "S")], clock),
        ]
        connects = []

        def connect(bearer):
            connects.append(bearer)
            return sockets.pop(0) if sockets else (_ for _ in ()).throw(OSError("down"))

        with tempfile.TemporaryDirectory() as tmp:
            book = TapeBook("2026-12-21", ["FPT"])
            summary = tape.run_stream(
                book, clock.now + timedelta(minutes=10), lambda _force: "Bearer x", connect, "run1",
                root=Path(tmp), clock=clock, sleep=lambda s: clock.advance(s), log=lambda _item: None,
            )
            self.assertEqual(summary["symbols_complete"], 1)
            self.assertEqual(summary["health"]["reconnects"], 1)
            self.assertGreaterEqual(len(connects), 2)
            rows = [json.loads(line) for line in (Path(tmp) / "2026-12-21" / "session-trade-counts.jsonl").read_text().splitlines()]
            self.assertEqual((rows[0]["total_buy_trade"], rows[0]["total_sell_trade"]), (1, 1))

    def test_subscribe_frame_matches_sdk(self):
        self.assertEqual(tape.subscribe_frames(["ACB", "FPT"]),
                         [{"method": "subscribe", "channel": "DATA", "topics": ["trade.ACB", "trade.FPT"]}])
        with self.assertRaises(ValueError):
            tape.subscribe_frames([f"S{i}" for i in range(101)])

    def test_interim_leg_is_not_a_session_final_and_resumes(self):
        """ADR-031: the morning leg ends with a checkpoint the afternoon resumes."""
        clock = Clock()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            morning = TapeBook("2026-12-21", ["FPT"])
            sockets = [FakeSocket([tick(100, 100)], clock)]
            tape.run_stream(morning, clock.now + timedelta(minutes=3), lambda _f: "Bearer x",
                            lambda _b: sockets.pop(0) if sockets else (_ for _ in ()).throw(OSError("down")),
                            "morning", root=root, clock=clock, sleep=lambda s: clock.advance(s),
                            log=lambda _i: None, final=False)
            manifest = json.loads((root / "2026-12-21" / "manifest.json").read_text())
            self.assertFalse(manifest["final"])
            noon = datetime(2026, 12, 21, 12, 0, tzinfo=ICT)
            self.assertIsNone(tape.select_tape("2026-12-21", noon, root))  # no final, no snapshot yet
            afternoon = tape.load_or_create("2026-12-21", ["FPT"], root)
            self.assertEqual(afternoon.tapes["FPT"].last_cumulative, 100)
            sockets = [FakeSocket([tick(40, 140, "S")], clock)]
            summary = tape.run_stream(afternoon, clock.now + timedelta(minutes=3), lambda _f: "Bearer x",
                                      lambda _b: sockets.pop(0) if sockets else (_ for _ in ()).throw(OSError("down")),
                                      "afternoon", root=root, clock=clock, sleep=lambda s: clock.advance(s),
                                      log=lambda _i: None)
            self.assertEqual(summary["symbols_complete"], 1)
            self.assertEqual(summary["health"]["runs"], 2)
            self.assertTrue(json.loads((root / "2026-12-21" / "manifest.json").read_text())["final"])
            rows, evidence = tape.select_tape("2026-12-21", clock.now + timedelta(hours=1), root)
            self.assertEqual(evidence["kind"], "session_final")
            self.assertEqual((rows["FPT"]["total_buy_trade"], rows["FPT"]["total_sell_trade"]), (1, 1))
            self.assertEqual(len(list((root / "2026-12-21" / "ticks").glob("*.jsonl.gz"))), 2)

    def test_universe_fits_one_connection(self):
        universe = json.loads(tape.CONFIG_PATH.read_text())["universe"]
        self.assertLessEqual(len(universe), tape.MAX_TOPICS_PER_CONNECTION)


class LegPlanTests(unittest.TestCase):
    """ADR-031: one session, two jobs; each far below the 6-hour job limit."""

    @staticmethod
    def at(hour, minute):
        return datetime(2026, 12, 23, hour, minute, tzinfo=ICT)

    def test_standard_day_splits_at_lunch(self):
        morning = tape.plan_leg("morning", "14:50", "11:35", "345", self.at(9, 6))
        self.assertEqual((morning["collect"], morning["stop_at"], morning["interim"]), (True, "11:35", True))
        afternoon = tape.plan_leg("afternoon", "14:50", "11:35", "345", self.at(11, 37))
        self.assertEqual((afternoon["collect"], afternoon["stop_at"], afternoon["interim"]), (True, "14:50", False))
        self.assertEqual((morning["max_minutes"], afternoon["max_minutes"]), (290, 290))

    def test_short_morning_test_is_one_final_leg(self):
        morning = tape.plan_leg("morning", "10:00", "11:35", "30", self.at(9, 30))
        self.assertEqual((morning["collect"], morning["stop_at"], morning["interim"], morning["max_minutes"]),
                         (True, "10:00", False, 30))
        self.assertEqual(tape.plan_leg("afternoon", "10:00", "11:35", "30", self.at(10, 1))["reason"],
                         "single_leg_session")

    def test_afternoon_dispatch_skips_the_morning_leg(self):
        self.assertEqual(tape.plan_leg("morning", "14:50", "11:35", "345", self.at(13, 0))["reason"],
                         "leg_window_passed")
        self.assertTrue(tape.plan_leg("afternoon", "14:50", "11:35", "345", self.at(13, 1))["collect"])
        self.assertFalse(tape.plan_leg("afternoon", "14:50", "11:35", "345", self.at(14, 50))["collect"])

    def test_rejects_bad_inputs(self):
        for leg, stop, split, cap in (("evening", "14:50", "11:35", "345"), ("morning", "1450", "11:35", "345"),
                                      ("morning", "14:50", "25:00", "345"), ("morning", "14:50", "11:35", "346"),
                                      ("morning", "14:50", "11:35", "0")):
            with self.assertRaises(ValueError):
                tape.plan_leg(leg, stop, split, cap, self.at(9, 0))

    def test_workflows_wire_two_legs(self):
        root = Path(__file__).resolve().parents[1] / ".github" / "workflows"
        caller = (root / "ssi_trade_tape.yml").read_text(encoding="utf-8")
        leg = (root / "ssi_trade_tape_leg.yml").read_text(encoding="utf-8")
        self.assertEqual(caller.count("uses: ./.github/workflows/ssi_trade_tape_leg.yml"), 2)
        self.assertIn("needs: morning", caller)
        self.assertIn("if: ${{ !cancelled() }}", caller)
        self.assertIn("timeout-minutes: 300", leg)
        self.assertLess(tape.LEG_MAX_MINUTES, 300)
        self.assertIn("ref: ${{ github.ref_name }}", leg)  # afternoon resumes the persisted morning
        self.assertIn('INTERIM: ${{ steps.plan.outputs.interim }}', leg)
        self.assertNotIn("${{ inputs.stop_at_ict }}\"", leg)  # inputs reach the shell only through env


if __name__ == "__main__":
    unittest.main()
