"""ADR-082: one small file per symbol, for a reader outside the repository."""
from __future__ import annotations

import contextlib
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import ssi_ticker_files as module
from scripts import ssi_v5_scoring as v5
from scripts.serving_branch import ENGINES

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs" / "STOCK_ANALYSIS_SOURCE.md"
LEDGER = ROOT / "output" / "history" / "ssi-independent" / "predictions"
MAIN, OLD, TRIAL = "main", "old", "trial"
TODAY, BEFORE = "2026-12-30", "2026-12-29"
LEVELS = {"entry": 45.0, "stop": 43.5, "tp1": 47.3, "tp2": 48.8}


def scored(symbol: str = "VCB", version: str = MAIN, day: str = TODAY, **change):
    """A ledger row: the levels stand on every row, whatever the decision."""
    evidence = {"rsi_14": 38.5, "industry": "Ngân hàng", **LEVELS, **change.pop("evidence", {})}
    return {
        "symbol": symbol, "scoring_version": version, "signal_date": day, "snap_time": "09:35", "price": 45.0,
        "previous_close": 44.0, "market_regime": "UPTREND", "decision": "BUY", "score_trade": 30.0, "score_hold": 28.0,
        "confidence": "HIGH", "signal_coverage": 2, "signal_count": 2, "missing_signals": [], "signals": {"ff_net": 4.0},
        "factor_contributions": {"flow": 30.0}, "indicator_evidence": evidence, "raw_release_id": "r2", "ret_5d": None, **change,
    }


def build(rows, *, intraday: bool = True, days: int = 14, symbols=None):
    version = {"ic": .01, "ic_days": 20, "baskets": {"buy": {"net_excess_pct": -.4, "days": 20, "status": "insufficient"}}}
    return dict(
        rows=rows, symbols=symbols or {row["symbol"] for row in rows}, versions=[OLD, MAIN, TRIAL], primary_version=MAIN,
        trials=[TRIAL], generated_at="2026-12-30T02:42:00+00:00",
        review={"horizon": 5, "versions": [{"version": OLD, **version, "ic": .9}, {"version": MAIN, **version}]},
        stability={
            "min_days_to_show": 5, "versions": {MAIN: {"slots": {"09": {"days": days, "same_decision_rate": .82}}}},
            "current": {"signal_date": TODAY, "snap_time": "09:35" if intraday else "15:00", "provisional": intraday,
                        "slot": "09" if intraday else None, "raw_release_id": "r2"},
        },
    )


def files(rows, **options):
    """What a reader gets: the files as they come back from the disk."""
    with tempfile.TemporaryDirectory() as folder:
        count = module.safe_write(Path(folder) / "tickers", **build(rows, **options))
        found = {path.name: json.loads(path.read_text(encoding="utf-8")) for path in (Path(folder) / "tickers").iterdir()}
    assert count == len(found) - 1, "one file per symbol, and the index"
    return found


class TickerFileTests(unittest.TestCase):
    def test_the_main_profile_leads_and_every_other_one_has_its_role(self):
        stock = files([scored(), scored(version=TRIAL, score_trade=12.0), scored(version=OLD, score_trade=-3.0)])["VCB.json"]
        self.assertEqual((stock["symbol"], stock["industry"], stock["price"], stock["previous_close"]), ("VCB", "Ngân hàng", 45.0, 44.0))
        self.assertEqual((stock["primary"]["version"], stock["primary"]["role"], stock["primary"]["score_trade"]), (MAIN, "primary", 30.0))
        self.assertEqual([(other["version"], other["role"], other["score_trade"]) for other in stock["others"]],
                         [(OLD, "reference", -3.0), (TRIAL, "trial", 12.0)])

    def test_prices_to_trade_at_come_only_with_a_buy(self):
        plan = {"action": "wait", "reason": "first_buy"}
        for decision, shown in (("STRONG BUY", True), ("BUY", True), ("NEUTRAL", False), ("SELL", False), ("STRONG SELL", False)):
            stock = files([scored(decision=decision, trade_plan=plan), scored(version=OLD, decision=decision)])["VCB.json"]
            with self.subTest(decision):
                self.assertEqual([view.get("levels") for view in (stock["primary"], *stock["others"])], [LEVELS if shown else None] * 2)
                self.assertEqual(stock["primary"].get("trade_plan"), plan if shown else None)
                self.assertNotIn("trade_plan", stock["others"][0])
                self.assertFalse(set(LEVELS) & set(stock["evidence"]))

    def test_another_profile_repeats_no_measurement(self):
        stock = files([scored(), scored(version=OLD), scored(version=TRIAL, evidence={"rsi_14": 40.0, "hurst": None})])["VCB.json"]
        self.assertEqual(stock["evidence"], {"rsi_14": 38.5, "industry": "Ngân hàng"})
        self.assertEqual([other["evidence"] for other in stock["others"]], [{}, {"rsi_14": 40.0, "hurst": None}])

    def test_the_text_says_whether_the_numbers_can_still_change(self):
        self.assertEqual(self.status(files([scored()])), ("intraday", "Số tạm tính lúc 09:35 ngày 30/12/2026, còn có thể đổi tới khi chốt phiên."))
        self.assertEqual(self.status(files([scored()], intraday=False)), ("final", "Số đã chốt của phiên 30/12/2026."))

    def status(self, found):
        self.assertEqual(*((found[name]["status"], found[name]["status_text"]) for name in ("VCB.json", "index.json")))
        return found["VCB.json"]["status"], found["VCB.json"]["status_text"]

    def test_a_symbol_without_a_trade_today_keeps_its_last_session(self):
        found = files([scored(), *(scored("SJS", version, BEFORE, score_trade=90.0) for version in (MAIN, OLD))])
        stock = found["SJS.json"]
        self.assertEqual((stock["status"], stock["signal_date"]), ("no_trade", BEFORE))
        self.assertEqual(stock["status_text"], "Phiên 30/12/2026 chưa có số của mã này, thường là vì chưa khớp lệnh nào. "
                                               "Mọi số trong file là của phiên 29/12/2026.")
        self.assertEqual((stock["primary"]["score_trade"], len(stock["others"]), stock["reliability"].get("same_decision_rate")), (90.0, 1, None))
        index = found["index.json"]
        self.assertEqual([(row["symbol"], row.get("status"), row.get("signal_date")) for row in index["stocks"]],
                         [("VCB", None, None), ("SJS", "no_trade", BEFORE)])  # last, in spite of its score
        self.assertEqual((index["decisions"], index["stock_count"]), ({"BUY": 1}, 2))

    def test_a_profile_without_a_row_in_that_session_is_left_out(self):
        stock = files([scored(), scored(version=OLD, day=BEFORE)])["VCB.json"]
        self.assertEqual(stock["others"], [])

    def test_a_symbol_without_any_score_has_no_file(self):
        found = files([scored(), scored("NEW", version=OLD)], symbols={"VCB", "NEW", "HPG"})
        self.assertEqual(set(found), {"VCB.json", "index.json"})

    def test_the_recent_sessions_are_those_of_the_main_profile(self):
        days = [f"2026-12-{day:02d}" for day in range(8, 31)]
        rows = [scored(version=version, day=day, ret_5d=1.5, score_trade=float(day[-2:])) for day in days for version in (OLD, MAIN)]
        recent = files(rows)["VCB.json"]["recent"]
        self.assertEqual([entry["signal_date"] for entry in recent], days[:-11:-1])
        self.assertEqual(recent[0], {"signal_date": TODAY, "price": 45.0, "score_trade": 30.0, "decision": "BUY", "ret_5d": 1.5})

    def test_how_far_to_trust_the_score_comes_along(self):
        measured = {"horizon": 5, "ic": .01, "ic_days": 20, "buy_basket": {"net_excess_pct": -.4, "days": 20, "status": "insufficient"}}
        for options, kept in (({}, {"same_decision_rate": .82}), ({"days": 4}, {}), ({"intraday": False}, {})):
            found = files([scored()], **options)
            self.assertEqual(found["VCB.json"]["reliability"], {**measured, **kept}, options)
            self.assertEqual(found["index.json"]["reliability"], measured)

    def test_the_index_ranks_the_symbols_and_links_to_their_files(self):
        found = files([scored("AAA", score_trade=-20.0, decision="SELL"), scored("BBB", score_trade=60.0, decision="STRONG BUY"), scored("CCC")])
        index = found["index.json"]
        self.assertEqual([row["symbol"] for row in index["stocks"]], ["BBB", "CCC", "AAA"])
        self.assertEqual(index["decisions"], {"STRONG BUY": 1, "BUY": 1, "SELL": 1})
        self.assertEqual((index["primary_version"], index["signal_date"], index["raw_release_id"]), (MAIN, TODAY, "r2"))
        for row in index["stocks"]:
            stock = found[row["url"].removeprefix(f"{module.ADDRESS}/")]
            self.assertEqual((stock["symbol"], stock["primary"]["decision"], stock["index_url"]),
                             (row["symbol"], row["decision"], f"{module.ADDRESS}/index.json"))

    def test_an_older_row_without_all_entries_is_still_shown(self):
        row = scored(day=BEFORE)
        for name in ("indicator_evidence", "previous_close", "snap_time", "score_hold"):
            del row[name]
        stock = files([row])["VCB.json"]
        self.assertEqual((stock["evidence"], stock["previous_close"], stock["primary"]["levels"]), ({}, None, dict.fromkeys(LEVELS)))


class WriteTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / "current" / "tickers"

    def write(self, rows):
        with contextlib.redirect_stdout(io.StringIO()) as log:
            count = module.safe_write(self.folder, **build(rows))
        return count, log.getvalue()

    def test_every_run_replaces_all_files(self):
        self.assertEqual(self.write([scored("AAA"), scored("BBB")]), (2, ""))
        self.assertEqual(self.write([scored("BBB")]), (1, ""))
        self.assertEqual({path.name for path in self.folder.iterdir()}, {"BBB.json", "index.json"})

    def test_a_failure_leaves_no_file_and_never_reaches_the_run(self):
        self.write([scored()])
        broken = scored()
        del broken["scoring_version"]
        with patch.object(Path, "write_text", side_effect=OSError("disk\nfull")):
            in_writing = self.write([scored()])
        for count, log in (self.write([broken]), in_writing):
            self.assertEqual((count, log.count("\n")), (0, 1))  # one annotation line, whatever the message holds
            self.assertTrue(log.startswith("::warning title="), log)
            self.assertFalse(self.folder.exists())

    def test_the_layout_is_plain_json_with_short_lines(self):
        value = {"chữ": "dòng\nmới \"nháy\"", "số": [1, -2.5, None, True], "rỗng": {}, "bảng": [{"khóa": "x" * 90, "n": n} for n in range(9)]}
        text = module._layout(value)
        self.assertEqual(json.loads(text), value)
        self.assertLessEqual(max(map(len, text.splitlines())), module.LINE)


class ReaderTests(unittest.TestCase):
    """What readers outside the repository rely on: the address, and the names the instructions use."""

    @classmethod
    def setUpClass(cls):
        plan = dict.fromkeys(("action", *v5.TRADE_PLAN_KEYS))
        cls.files = files([scored(trade_plan=plan), scored("SJS", day=BEFORE)])
        with max(LEDGER.glob("*.jsonl")).open(encoding="utf-8") as lines:
            cls.measured = {name for line in lines for name in json.loads(line)["indicator_evidence"]}
        cls.instruction = re.search(r"```text\n(.+?)```", GUIDE.read_text(encoding="utf-8"), re.S)[1]

    def names(self, value):
        """Every key at every depth."""
        if isinstance(value, dict):
            return {name for key, item in value.items() for name in (key, *self.names(item))}
        return {name for item in value for name in self.names(item)} if isinstance(value, list) else set()

    def test_the_address_is_where_the_run_publishes(self):
        place = ENGINES["ssi"]
        self.assertTrue(module.ADDRESS.endswith(f"/{place.branch}/{place.folder}/tickers"))

    def test_the_text_given_to_an_assistant_holds_one_working_address(self):
        self.assertEqual(re.findall(r"https://[^\s,]+[^\s,.]", self.instruction), [f"{module.ADDRESS}/{module.INDEX}"])

    def test_the_text_given_to_an_assistant_names_entries_that_exist(self):
        named = set(re.findall(r'"(\w+)"', self.instruction))
        self.assertTrue({"url", "notes", "status_text", "primary", "evidence", "levels"} <= named)
        self.assertEqual(named - self.names(list(self.files.values())), set())

    def test_the_notes_explain_entries_that_exist(self):
        for name, notes in (("VCB.json", module.NOTES), ("index.json", module.INDEX_NOTES)):
            known = self.names(self.files[name]) | (self.measured if name == "VCB.json" else set())
            used = set(re.findall(r"[a-z0-9]*_[a-z0-9_]+", " ".join(notes))) - {"no_trade"}
            self.assertEqual({word for word in used if not any(word in entry for entry in known)}, set(), name)
            self.assertEqual(self.files[name]["notes"], list(notes))


if __name__ == "__main__":
    unittest.main()
