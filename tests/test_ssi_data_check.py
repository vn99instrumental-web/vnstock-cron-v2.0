"""ADR-068: the SSI data check, on a small world of two runs (Monday 23:31, Tuesday 14:25)."""
import base64
import io
import json
import os
import re
import shutil
import tempfile
import unittest
import urllib.error
from datetime import date, datetime, time, timedelta
from pathlib import Path
from unittest import mock

from scripts import ssi_data_check as check
from scripts.serving_branch import ENGINES
from scripts.ssi_direct_collector import _specs
from scripts.ssi_raw_store import ENDPOINTS, ICT, read_dataset, write_jsonl

ROOT = Path(__file__).resolve().parents[1]
RULES = json.loads((ROOT / check.RULES).read_text(encoding="utf-8"))
COLLECTOR = json.loads((ROOT / "config" / "ssi_raw.json").read_text(encoding="utf-8"))
REPO = "owner/repo"
SYMBOLS = [f"S{index:02}" for index in range(20)]
FRIDAY, MONDAY, TUESDAY = date(2026, 12, 25), date(2026, 12, 28), date(2026, 12, 29)
SESSIONS = [day for back in range(45, -1, -1) if (day := TUESDAY - timedelta(days=back)).weekday() < 5]
CLOSING, LIVE = "20261228T163126Z-aaaaaaaa", "20261229T072556Z-bbbbbbbb"
# The newest session of each kind of source in the two runs, by the hours of the config:
# 9 = in-session, 17 = after the close, 33 = next morning.
NEWEST = {CLOSING: {9: MONDAY, 17: MONDAY, 33: FRIDAY}, LIVE: {9: TUESDAY, 17: MONDAY, 33: MONDAY}}
OFFICIAL, TRIAL = "v1", "v2-trial"
AFTER_THE_RUN = datetime(2026, 12, 29, 14, 41, tzinfo=ICT)


def answers(source, newest, clock):
    """What the providers answer: complete up to the newest session they have, and up to ``clock`` in it."""
    rule = RULES["sources"][source]
    names = [None] if source == "reference" else ["VNINDEX"] if source.startswith("index_") else SYMBOLS
    if rule.get("quarterly"):
        rows = [{"year": 2026, "quarter": 2}, {"year": 2026, "quarter": 3}]
    elif "ready_after_hours" not in rule:
        rows = [{"id": 1}]
    elif rule.get("newest_only"):
        last = newest[rule["ready_after_hours"]]
        rows = [{"order_book": {"updated_at": f"{last}T{clock}:00+07:00"},
                 "trade_tape": {"trading_date": f"{last}", "observed_at": f"{last}T{clock}:00+07:00"},
                 "active_session": {"date": f"{last}"}}.get(source, {"time": f"{last} {clock}:00"})]
    else:
        days = [day for day in SESSIONS if day <= newest[rule["ready_after_hours"]]][-22:]
        counted = rule.get("counted", {"fields": ()})  # the provider fills these in the next morning
        rows = [{"time": f"{day}", **{field: int(day <= newest[counted["ready_after_hours"]]) for field in counted["fields"]}} for day in days]
    return [{"symbol": name, "status": "success", "rows": [dict(row) for row in rows], "error": None} for name in names]


def failed(answer, code=None):
    answer.update(status="error" if code else "empty", rows=[], error={"type": "X", "code": code} if code else None)


class World:
    """A repository with the two runs and the ledger they wrote; the tests damage it."""

    def __init__(self, folder):
        self.root = Path(folder)
        for name in (check.RULES, check.SCHEDULE):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, self.root / name)
        (self.root / check.PROFILES).write_text(json.dumps({
            "scoring_versions": [OFFICIAL, TRIAL], "profiles": {OFFICIAL: {}, TRIAL: {"stage": "shadow"}}}), encoding="utf-8")
        self.collect(CLOSING, "daily", MONDAY, "15:00")
        self.collect(LIVE, "intraday", TUESDAY, "14:20")
        for day in SESSIONS[-21:]:
            self.score(day, LIVE if day == TUESDAY else CLOSING, "intraday" if day == TUESDAY else "daily", closed=MONDAY)

    def collect(self, release, cadence, day, snap, newest=None):
        for source in [*_specs(COLLECTOR, day, cadence), "trade_tape"]:
            write_jsonl(self.path(source, release), answers(source, newest or NEWEST[release], snap))
        (self.root / check.RELEASES / release / "manifest.json").write_text(json.dumps({
            "release_id": release, "cadence": cadence, "market_signal_date": f"{day}", "signal_date": f"{day}", "market_snap_time": snap,
            "collected_at": f"{check._collected(release)}", "universe": SYMBOLS}), encoding="utf-8")
        (self.root / check.POINTER).write_text(json.dumps({"release_id": release}), encoding="utf-8")

    def path(self, source, release):
        return self.root / check.RELEASES / release / ENDPOINTS[source][1]

    def change(self, source, release, damage):
        """``damage`` gets the answers of one source by symbol."""
        values = read_dataset(self.root / check.RELEASES / release, ENDPOINTS[source][1])
        damage({value["symbol"]: value for value in values})
        write_jsonl(self.path(source, release), values)

    def ledger(self, day):
        return self.root / check.LEDGER / f"{day}.jsonl"

    def score(self, day, release, cadence, closed):
        done = [session for session in SESSIONS if session <= closed]
        due = lambda horizon: day in done and done.index(day) + horizon < len(done)
        self.write_ledger(day, [{
            "scoring_version": version, "symbol": symbol, "signal_date": f"{day}", "snap_time": "14:20" if cadence == "intraday" else "15:00",
            "raw_release_id": release, "collection_cadence": cadence, "collected_at": f"{check._collected(release)}",
            "score_trade": 50.0, "decision": "GIỮ", "missing_signals": [],
            **{f"ret_{horizon}d": 0.01 if due(horizon) else None for horizon in (3, 5, 10)},
        } for version in (OFFICIAL, TRIAL) for symbol in SYMBOLS])

    def write_ledger(self, day, rows):
        self.ledger(day).parent.mkdir(parents=True, exist_ok=True)
        self.ledger(day).write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    def change_ledger(self, day, damage):
        rows = [json.loads(line) for line in self.ledger(day).read_text(encoding="utf-8").splitlines()]
        self.write_ledger(day, damage(rows))


class FakeGitHub:
    """GitHub as far as the check uses it: runs, the screens branch and issues."""

    def __init__(self, runs=None, screens=LIVE, issues=(), **metadata):
        self.runs, self.screens, self.issues, self.metadata = runs or {}, screens, list(issues), metadata
        self.calls, self.comments = [], []

    def __call__(self, method, path, body=None):
        self.calls.append((method, path))
        if "/actions/workflows/" in path:
            return {"workflow_runs": self.runs.get(path.split("/workflows/")[1].split("/")[0], [])}
        if "/contents/" in path:
            metadata = {"source_provenance": {"raw_release_id": self.screens}, **self.metadata}
            return {"content": base64.encodebytes(json.dumps(metadata).encode()).decode()}
        if method == "GET":
            return [issue for issue in self.issues if issue["state"] == "open"]
        if path.endswith("/comments"):
            self.comments.append(body["body"])
        elif path.endswith("/issues"):
            self.issues.append({"number": 7, "state": "open", **body})
            return self.issues[-1]
        elif method == "PATCH":
            next(issue for issue in self.issues if path.endswith(f"/{issue['number']}")).update(body)
        return {}

    def writes(self):
        return [path.removeprefix(f"/repos/{REPO}") for method, path in self.calls if method != "GET"]


def run(status, conclusion=None, created="2026-12-29T07:25:01Z"):
    return {"status": status, "conclusion": conclusion, "created_at": created}


class WorldTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.world = World(folder.name)

    def look(self, newest=LIVE, now=AFTER_THE_RUN, github=None):
        return check.run_checks(self.world.root, RULES, newest, now, (github or FakeGitHub(screens=newest), REPO))

    def gaps(self, **options):
        return {gap.key: f"{gap.what}: {gap.detail}" for gap in self.look(**options).gaps}


class CompleteTests(WorldTests):
    def test_a_complete_world_has_no_gap_and_asks_github_for_the_screens_only(self):
        github = FakeGitHub()
        found = self.look(github=github)
        self.assertEqual((found.gaps, found.notes, found.unsettled), ([], [], False))
        self.assertEqual(len(github.calls), 1)
        # Every source is in the table, the closing-run ones from Monday evening.
        table = {row[0]: row for row in found.table}
        self.assertEqual(table["Tự doanh"], ("Tự doanh", "23:31 28/12", "20/20", "25/12", "đủ 10 phiên"))
        self.assertEqual(table["Khối ngoại (FHSC)"], ("Khối ngoại (FHSC)", "14:25 29/12", "20/20", "29/12", "đủ 10 phiên"))
        self.assertEqual(len(table), len(ENDPOINTS) - 1 + 2)  # all but the optional order count, plus two profiles

    def test_the_closing_run_is_complete_too(self):
        self.world.ledger(TUESDAY).unlink()
        self.assertEqual(self.gaps(newest=CLOSING, now=datetime(2026, 12, 29, 0, 18, tzinfo=ICT)), {})

    def test_the_files_command_names_every_file_a_check_reads(self):
        listing = [path.relative_to(self.world.root).as_posix() for path in (self.world.root / "output").rglob("*") if path.is_file()]
        wanted = check.files_to_read(listing, LIVE, RULES["ledger_sessions"])
        self.world.change("proprietary_flow", CLOSING, lambda by: by["S00"]["rows"].clear())
        before = self.look()
        for name in set(listing) - set(wanted) - {check.POINTER}:
            (self.world.root / name).unlink()
        after = self.look()
        self.assertEqual((before.gaps, before.table), (after.gaps, after.table))
        self.assertEqual(len(wanted), len(set(wanted)))

    def test_every_source_of_the_store_has_a_rule(self):
        self.assertEqual(RULES["sources"].keys(), ENDPOINTS.keys())


class SourceTests(WorldTests):
    def without(self, source, release, day, symbols=SYMBOLS):
        def damage(by_symbol):
            for symbol in symbols:
                by_symbol[symbol]["rows"] = [row for row in by_symbol[symbol]["rows"] if row["time"] != f"{day}"]
        self.world.change(source, release, damage)

    def test_a_session_the_provider_skipped_is_a_gap_in_every_later_check(self):
        hole = SESSIONS[-6]
        self.without("proprietary_flow", CLOSING, hole)
        self.assertEqual(self.gaps(), {f"source:proprietary_flow:{hole}": f"Tự doanh thiếu phiên {hole:%d/%m}: 20/20 mã không có số của phiên này"})

    def test_a_hole_older_than_the_window_is_only_remembered(self):
        hole = SESSIONS[-14]
        self.without("proprietary_flow", CLOSING, hole)
        found = self.look()
        self.assertEqual(found.gaps, [])
        self.assertIn(f"source:proprietary_flow:{hole}", found.beyond)

    def test_a_few_symbols_are_a_note_until_one_of_them_misses_three_sessions(self):
        for day in SESSIONS[-5:-3]:
            self.without("ohlcv", LIVE, day, ["S03"])
        found = self.look()
        self.assertEqual((found.gaps, found.notes), ([], ["Nến ngày của S03 thiếu 2/10 phiên gần nhất."]))
        self.without("ohlcv", LIVE, SESSIONS[-3], ["S03"])
        self.assertEqual(self.gaps(), {"source:ohlcv:S03": "Nến ngày của S03 thiếu số: thiếu 3/10 phiên gần nhất"})

    def test_a_session_without_its_counts_is_a_note_until_there_are_three(self):
        def uncount(day, symbols=SYMBOLS, field="total_trade_buy"):
            def damage(by_symbol):
                for symbol in symbols:
                    for row in by_symbol[symbol]["rows"]:
                        row.update({field: 0} if row["time"] == f"{day}" else {})
            self.world.change("session_stats", LIVE, damage)
        def table():
            return next(row[-1] for row in self.look().table if row[0] == "Thống kê đặt lệnh")
        # Right after the close nobody has counted the orders of the day yet.
        self.assertEqual((self.look(newest=CLOSING, now=datetime(2026, 12, 29, 0, 18, tzinfo=ICT)).notes, table()), ([], "đủ 10 phiên"))
        uncount(SESSIONS[-3], SYMBOLS[:5])
        self.assertEqual((self.look().notes, table()), ([], "đủ 10 phiên"))
        uncount(SESSIONS[-3], SYMBOLS[5:6], field="total_sell")
        uncount(SESSIONS[-4])
        found = self.look()
        self.assertEqual((found.gaps, table()), ([], "đủ 10 phiên, 2 phiên chưa đếm lệnh"))
        self.assertEqual(found.notes, [
            "Thống kê đặt lệnh: nguồn không đếm lệnh phiên 24/12 ở 20/20 mã. Điểm tính bằng các phiên còn lại.",
            "Thống kê đặt lệnh: nguồn không đếm lệnh phiên 25/12 ở 6/20 mã (S00, S01, S02, S03, S04, S05). Điểm tính bằng các phiên còn lại.",
        ])
        uncount(SESSIONS[-14])
        self.assertEqual(self.gaps(), {})
        uncount(SESSIONS[-2])
        self.assertEqual(self.gaps(), {"source:uncounted": "Thống kê đặt lệnh trống 3/10 phiên gần nhất: nguồn không đếm lệnh các phiên 24/12, 25/12, 28/12; "
                                                           "điểm tính bằng các phiên còn lại nên kém chính xác hơn"})

    def test_failed_answers_count_against_the_kind_of_run_that_got_them(self):
        def damage(count):
            return lambda by_symbol: [failed(by_symbol[symbol], "PROVIDER_HTTP_429:Rate limit | `x` @someone") for symbol in SYMBOLS[:count]]
        self.world.change("foreign_flow", LIVE, damage(5))
        self.world.change("cash_flow", CLOSING, damage(2))
        self.assertEqual(self.gaps(), {})
        self.world.change("foreign_flow", LIVE, damage(6))
        self.world.change("cash_flow", CLOSING, damage(3))
        self.assertEqual(self.gaps(), {
            "source:foreign_flow": "Khối ngoại (SSI) không lấy được số: 6/20 mã (S00, S01, S02, S03, S04, S05), "
                                   "nguồn báo `PROVIDER_HTTP_429:Rate limit x @someone`",
            "source:cash_flow": "Dòng tiền quý không lấy được số: 3/20 mã (S00, S01, S02), nguồn báo `PROVIDER_HTTP_429:Rate limit x @someone`",
        })

    def test_a_refused_key_is_told_apart_since_no_later_run_heals_it(self):
        self.world.change("order_book", LIVE, lambda by: [
            failed(answer, "PROVIDER_HTTP_401:API key has expired. Rotate your key in developer portal.") for answer in by.values()])
        self.world.change("foreign_flow", LIVE, lambda by: [failed(answer, "PROVIDER_HTTP_400:400213") for answer in by.values()])
        self.assertEqual([gap.key for gap in self.look().gaps], ["source:foreign_flow", "access:order_book"])

    def test_an_empty_answer_counts_unless_the_provider_confirmed_it(self):
        self.world.change("insider_deal", CLOSING, lambda by: [failed(by[symbol]) for symbol in SYMBOLS[:9]])
        self.assertIn("nguồn báo `trả lời rỗng`", self.gaps()["source:insider_deal"])
        self.world.change("insider_deal", CLOSING, lambda by: [
            by[symbol].update(provider_pagination={"verified_empty": True}) for symbol in SYMBOLS[:9]])
        self.assertEqual(self.gaps(), {})

    def test_a_closing_run_without_the_closing_bars_is_seen(self):
        # 18:30 on Tuesday: Finhay has the session, the daily bars still end on Monday.
        evening = "20261229T113055Z-cccccccc"
        self.world.collect(evening, "daily", MONDAY, "15:00", newest={9: TUESDAY, 17: MONDAY, 33: MONDAY})
        gaps = self.gaps(newest=evening, now=datetime(2026, 12, 29, 19, 6, tzinfo=ICT))
        self.assertIn("source:ohlcv:2026-12-29", gaps)
        self.assertIn("source:index_ohlcv:2026-12-29", gaps)

    def test_a_source_not_collected_since_the_last_session_is_old(self):
        self.world.change("order_book", LIVE, lambda by: None)
        wednesday = "20261230T022556Z-dddddddd"  # nobody ran on Tuesday evening
        self.world.collect(wednesday, "intraday", date(2026, 12, 30), "09:30", newest={9: date(2026, 12, 30), 17: TUESDAY, 33: TUESDAY})
        gaps = self.gaps(newest=wednesday, now=datetime(2026, 12, 30, 9, 41, tzinfo=ICT))
        self.assertEqual(gaps[f"source:old:{CLOSING}"].split(":")[0], "7 nguồn chưa được thu lại")

    def test_a_holiday_is_a_note(self):
        # 1 January: n8n still starts its runs. SSI answers with no bars of the day, Finhay with the day before.
        eve = date(2026, 12, 31)
        afternoon, closing, live, evening = (f"{stamp}Z-dddddddd" for stamp in (
            "20261231T072556", "20261231T163126", "20270101T022556", "20270101T113055"))
        with mock.patch(f"{__name__}.SESSIONS", [*SESSIONS, date(2026, 12, 30), eve]):
            for release, cadence in ((afternoon, "intraday"), (closing, "daily"), (live, "intraday"), (evening, "daily")):
                self.world.collect(release, cadence, eve, "14:50", newest={9: eve, 17: eve, 33: date(2026, 12, 30) if release < live else eve})
        for source in ("ohlcv_intraday", "index_ohlcv_intraday"):  # the evening run does not ask for these
            self.world.change(source, live, lambda by: [failed(answer) for answer in by.values()])

        def look(release):
            found = check.Findings()
            check.check_sources(self.world.root, RULES, release, found)
            return found.gaps, found.notes
        no_session = ([], ["Ngày 01/01 không có phiên: không nguồn nào có số của ngày này."])
        self.assertEqual((look(closing), look(live), look(evening)), (([], []), no_session, ([], [])))
        # One provider alone with a row for the holiday does not make it a session.
        self.world.change("foreign_flow_fhsc", live, lambda by: [answer["rows"].append({"time": "2027-01-01"}) for answer in by.values()])
        self.assertEqual(look(live), no_session)

    def test_a_live_source_that_stands_still_is_seen_and_the_lunch_break_is_not(self):
        def last_at(clock):
            return lambda by: [answer["rows"][0].update({key: f"{TUESDAY} {clock}:00"}) for answer in by.values()
                               for key in ("time", "updated_at", "observed_at") if key in answer["rows"][0]]
        for source, still_good, stalled, gap in (
            ("ohlcv_intraday", "14:06", "13:55", "Nến 5 phút bị đứng: số mới nhất lúc 13:55, chậm 31 phút giao dịch so với giờ thu 14:25"),
            ("index_ohlcv_intraday", "14:06", "11:20", "VN-Index trong phiên bị đứng: số mới nhất lúc 11:20, chậm 96 phút giao dịch so với giờ thu 14:25"),
            ("order_book", "14:06", "13:00", "Sổ lệnh bị đứng: số mới nhất lúc 13:00, chậm 86 phút giao dịch so với giờ thu 14:25"),
            ("trade_tape", "13:26", "10:21", "Băng lệnh bị đứng: số mới nhất lúc 10:21, chậm 155 phút giao dịch so với giờ thu 14:25"),
        ):
            with self.subTest(source):
                self.world.change(source, LIVE, last_at(still_good))
                self.assertEqual(self.gaps(), {})
                self.world.change(source, LIVE, last_at(stalled))
                self.assertEqual(self.gaps(), {f"source:{source}:stalled:2026-12-29": gap})
                self.world.change(source, LIVE, last_at("14:25"))
        at = lambda hour, minute: datetime(2026, 12, 29, hour, minute, tzinfo=ICT)
        self.assertEqual(check.market_minutes(at(11, 25), at(13, 25)), 30)
        self.assertEqual(check.market_minutes(at(14, 45), at(18, 30)), 0)
        self.assertEqual(check.market_minutes(at(9, 35), at(9, 26)), 0)

    def test_the_tape_is_judged_by_volume(self):
        def volume(missed):
            return lambda by: [answer["rows"][0].update(reference_cumulative_volume=1000, missed_volume=missed, pre_join_volume=0) for answer in by.values()]
        self.world.change("trade_tape", LIVE, volume(9))
        self.assertEqual(self.gaps(), {})
        self.world.change("trade_tape", LIVE, volume(383))
        self.assertEqual(self.gaps(), {"source:tape-volume:2026-12-29": "Băng lệnh thiếu khối lượng: hụt 38.3% khối lượng khớp của phiên"})

    def test_late_statements_are_a_note(self):
        for source in ("balance_sheet", "cash_flow"):
            self.world.change(source, CLOSING, lambda by: by["S07"]["rows"].pop())
        found = self.look()
        self.assertEqual((found.gaps, found.notes), ([], ["Bảng cân đối kế toán quý, Dòng tiền quý: 1/20 mã (S07) chưa có báo cáo quý 3/2026."]))


class LedgerTests(WorldTests):
    def test_the_newest_session_needs_a_scored_row_per_symbol(self):
        self.world.change_ledger(TUESDAY, lambda rows: [row for row in rows if row["symbol"] != "S03"])
        found = self.look()  # at the open a few symbols have not traded
        self.assertEqual((found.gaps, found.notes), ([], ["Sổ điểm phiên 29/12: 1/20 mã (S03) không có dòng ở v1, v2-trial."]))
        self.world.score(TUESDAY, LIVE, "intraday", closed=MONDAY)
        self.world.change_ledger(TUESDAY, lambda rows: rows[5:])
        self.world.change_ledger(TUESDAY, lambda rows: [*rows[1:], rows[-1]])
        self.world.change_ledger(TUESDAY, lambda rows: [{**row, "decision": None} if index < 6 else row for index, row in enumerate(rows)])
        self.assertEqual(self.gaps(), {
            "ledger:v1:2026-12-29": "Sổ điểm v1 thiếu số ở phiên 29/12: 6/20 mã (S00, S01, S02, S03, S04, S05) không có dòng; "
                         "6/20 mã (S06, S07, S08, S09, S10, S11) không có điểm hoặc khuyến nghị",
            "ledger:v2-trial:2026-12-29": "Sổ điểm v2-trial thiếu số ở phiên 29/12: 1/20 mã (S19) bị ghi hai lần",
        })

    def test_a_trial_left_out_is_a_note_since_it_has_its_own_alarm(self):
        for day in SESSIONS[-3:]:
            self.world.change_ledger(day, lambda rows: [row for row in rows if row["scoring_version"] == OFFICIAL])
        found = self.look()
        self.assertEqual((found.gaps, found.notes), ([], ["Bản chạy thử v2-trial không có ở phiên 29/12. Lỗi của bản này có báo động riêng."]))

    def test_a_signal_lost_for_many_symbols_is_seen(self):
        def lose(count):
            return lambda rows: [{**row, "missing_signals": ["depth_wall"] if row["symbol"] in SYMBOLS[:count] else []} for row in rows]
        self.world.ledger(TUESDAY).unlink()
        evening = dict(newest=CLOSING, now=datetime(2026, 12, 29, 0, 18, tzinfo=ICT))
        self.world.change_ledger(MONDAY, lose(10))
        self.assertEqual(self.gaps(**evening), {})
        self.world.change_ledger(MONDAY, lose(11))
        self.assertEqual(self.gaps(**evening), {"source:signal:depth_wall": "Tín hiệu `depth_wall` bị bỏ khỏi điểm: 11/20 mã không đủ số để tính"})

    def test_past_sessions_need_their_rows_and_their_results(self):
        self.world.ledger(SESSIONS[-4]).unlink()
        self.world.change_ledger(SESSIONS[-6], lambda rows: rows[3:])
        self.world.change_ledger(SESSIONS[-7], lambda rows: rows[:-3])  # the trial: it has its own alarm
        self.world.change_ledger(SESSIONS[-8], lambda rows: [{**row, "ret_5d": None} for row in rows])
        self.assertEqual(self.gaps(), {
            f"ledger:{SESSIONS[-4]}": f"Sổ điểm không có phiên {SESSIONS[-4]:%d/%m}: không bản nào có dòng của phiên này",
            f"ledger:v1:{SESSIONS[-6]}": f"Sổ điểm v1 thiếu số ở phiên {SESSIONS[-6]:%d/%m}: 3/20 mã (S00, S01, S02) không có dòng",
            "ledger:result:5": f"Kết quả sau 5 phiên chưa ghi đủ: phiên {SESSIONS[-8]:%d/%m}: 20/20 mã",
        })

    def test_a_missing_closing_version_is_told_the_day_after(self):
        self.world.score(MONDAY, CLOSING, "intraday", closed=MONDAY)
        self.assertEqual(self.gaps(), {"ledger:close:2026-12-28": "Phiên 28/12 không có bản chốt cuối ngày: sổ giữ bản trong phiên lúc 14:20"})
        self.world.score(MONDAY, CLOSING, "daily", closed=MONDAY)
        self.world.score(FRIDAY, CLOSING, "intraday", closed=MONDAY)
        found = self.look()  # nothing can fill it any more
        self.assertEqual((found.gaps, "ledger:close:2026-12-25" in found.beyond), ([], True))

    def test_a_ledger_that_lost_its_past_is_seen(self):
        for day in SESSIONS[-21:-2]:
            self.world.ledger(day).unlink()
        gaps = self.gaps()
        self.assertEqual(len(gaps), RULES["window_sessions"] - 1)
        self.assertIn(f"ledger:{SESSIONS[-3]}", gaps)

    def test_a_smaller_list_of_symbols_in_the_past_is_no_gap(self):
        for day in SESSIONS[-9:-4]:
            self.world.change_ledger(day, lambda rows: [row for row in rows if row["symbol"] not in SYMBOLS[:4]])
        self.assertEqual(self.gaps(), {})

    def test_a_ledger_behind_its_data_waits_for_the_run_that_is_scoring_it(self):
        self.world.score(TUESDAY, CLOSING, "intraday", closed=MONDAY)
        self.world.change_ledger(TUESDAY, lambda rows: [{**row, "snap_time": "13:55"} for row in rows])
        for runs, unsettled, gaps, note in (
            ([run("in_progress")], True, [], "đang được chấm điểm"),
            ([run("completed", "failure")], False, [], "có báo động riêng"),
            ([run("completed", "success")], False, [f"ledger:behind:{LIVE}"], None),
            ([run("in_progress", created="2026-12-29T07:16:00Z")], True, [], "đang được chấm điểm"),
        ):
            found = self.look(github=FakeGitHub({check.SSI_RUN: runs}, screens=CLOSING))
            self.assertEqual((found.unsettled, [gap.key for gap in found.gaps]), (unsettled, gaps), runs)
            self.assertEqual([note in text for text in found.notes], [True] if note else [])
        late = self.look(now=datetime(2026, 12, 29, 15, 20, tzinfo=ICT), github=FakeGitHub({check.SSI_RUN: [run("in_progress")]}, screens=CLOSING))
        self.assertEqual([gap.key for gap in late.gaps], [f"ledger:behind:{LIVE}"])

    def test_screens_older_than_the_ledger_are_a_gap_and_newer_ones_are_not(self):
        self.assertEqual(self.gaps(github=FakeGitHub(screens=CLOSING)), {
            "screens:behind": "Màn hình chưa theo kịp sổ điểm: màn hình dùng số thu lúc 23:31 28/12, sổ dùng số thu lúc 14:25 29/12"})
        self.assertEqual(self.gaps(github=FakeGitHub(screens="20261229T113055Z-cccccccc")), {})

    def test_a_run_that_wrote_no_ticker_file_is_a_gap(self):
        # ADR-082. Screens from before those files existed have no count, which is no gap.
        self.assertEqual(self.gaps(github=FakeGitHub(ticker_files=0)), {
            "tickers:none": "Chưa có file từng mã cho trợ lý AI: lượt dùng số thu lúc 14:25 29/12 không ghi được"})
        self.assertEqual(self.gaps(github=FakeGitHub(ticker_files=20)), {})


class RunTests(WorldTests):
    """29/12/2026: GitHub took the order of 13:25 and started nothing, and no alarm saw it."""

    NOON = "20261229T042555Z-cccccccc"

    def missed(self, now, runs):
        found = check.Findings()
        check.check_run(self.world.root, RULES, self.NOON, datetime(2026, 12, 29, *now, tzinfo=ICT), (FakeGitHub(runs), REPO), found)
        return [gap.detail for gap in found.gaps], found.notes, found.unsettled

    def test_a_run_that_never_started_is_a_gap_as_soon_as_its_data_is_due(self):
        queued = {check.DISPATCHER: [run("queued", created="2026-12-29T06:25:01Z")]}
        self.assertEqual(self.missed((13, 49), queued), ([], [], False))  # 13:25 is not due yet, 11:25 came
        gaps, notes, unsettled = self.missed((13, 52), queued)
        self.assertEqual(gaps, ["GitHub nhận lệnh lúc 13:25 nhưng chưa bắt đầu chạy. Số đang dùng thu lúc 11:25 29/12"])
        self.assertEqual((notes, unsettled), ([], False))
        self.assertIn("GitHub không nhận được lệnh chạy nào", self.missed((13, 52), {})[0][0])

    def test_a_slow_run_is_waited_for_and_a_failed_one_has_its_own_alarm(self):
        slow = {check.SSI_RUN: [run("in_progress", created="2026-12-29T06:25:30Z")]}
        self.assertEqual(self.missed((13, 52), slow), ([], ["Lượt 13:25 ngày 29/12 đang chạy, chậm hơn thường lệ."], True))
        self.assertEqual(self.missed((14, 20), slow)[0], ["đã bắt đầu lúc 13:25 mà chưa xong. Số đang dùng thu lúc 11:25 29/12"])
        broken = {check.SSI_RUN: [run("completed", "failure", "2026-12-29T06:25:30Z")]}
        self.assertEqual(self.missed((13, 52), broken), ([], ["Lượt 13:25 ngày 29/12 chạy lỗi. Lỗi này có báo động riêng."], False))
        # Runs from before the slot say nothing about it.
        before = {check.SSI_RUN: [run("completed", "success", "2026-12-29T04:25:30Z")]}
        self.assertIn("không nhận được lệnh", self.missed((13, 52), before)[0][0])

    def test_the_ssi_run_speaks_for_itself_while_its_parent_goes_on_with_gen6(self):
        parent = {check.DISPATCHER: [run("in_progress", created="2026-12-29T06:25:01Z")]}
        self.assertTrue(self.missed((13, 52), parent)[2])  # the SSI run is still to come
        cancelled = {**parent, check.SSI_RUN: [run("completed", "cancelled", "2026-12-29T06:25:30Z")]}
        self.assertEqual(self.missed((13, 52), cancelled)[0], ["lượt chạy đã kết thúc mà không mang về số mới. Số đang dùng thu lúc 11:25 29/12"])
        # Waiting for another run of its kind to end: GitHub calls that pending.
        waiting = {check.DISPATCHER: [run("pending", created="2026-12-29T06:25:01Z")]}
        self.assertIn("nhưng chưa bắt đầu chạy", self.missed((13, 52), waiting)[0][0])

    def test_the_times_come_from_the_n8n_schedule(self):
        runs = check.scheduled_runs(json.loads((ROOT / check.SCHEDULE).read_text(encoding="utf-8")))
        self.assertEqual({cadence for cadence, _, _ in runs}, {"intraday", "daily", "weekly"})  # the tape is no data run
        due = lambda *moment: "{0:%a %H:%M} {1}".format(*check.last_due(runs, RULES["late_minutes"], datetime(2026, 12, *moment, tzinfo=ICT)))
        self.assertEqual(due(28, 9, 52), "Mon 09:25 intraday")
        self.assertEqual(due(28, 9, 49), "Sun 07:15 weekly")
        self.assertEqual(due(27, 8, 0), "Fri 23:30 daily")
        self.assertEqual(due(29, 0, 14), "Mon 18:30 daily")
        self.assertEqual(due(29, 0, 18), "Mon 23:30 daily")

    def test_n8n_asks_for_one_check_right_after_every_run_is_due(self):
        """A run GitHub forgot ends nowhere, so it starts no check: only a clock finds it in time (ADR-070)."""
        schedule = json.loads((ROOT / check.SCHEDULE).read_text(encoding="utf-8"))
        nodes = {node["name"]: node["parameters"] for node in schedule["nodes"]}
        [clock] = [nodes[trigger] for trigger, links in schedule["connections"].items()
                   if nodes[links["main"][0][0]["node"]]["url"].endswith("/ssi_data_check.yml/dispatches")]
        sunday = datetime(2026, 12, 27, tzinfo=ICT)
        week = lambda at, weekdays: [sunday + timedelta(days=day, hours=at.hour, minutes=at.minute) for day in weekdays]
        runs, found = check.scheduled_runs(schedule), []
        for item in clock["rule"]["interval"]:
            minute, hour, day, month, weekdays = item["expression"].split()
            self.assertEqual((day, month), ("*", "*"))
            for moment in week(time(int(hour), int(minute)), check._weekdays(weekdays)):
                start, cadence = check.last_due(runs, RULES["late_minutes"], moment)
                waited = moment - start - timedelta(minutes=RULES["late_minutes"][cadence])
                self.assertTrue(timedelta(minutes=2) <= waited <= timedelta(minutes=5), f"{start} is checked at {moment}")
                found.append(start)
        self.assertEqual(sorted(found), sorted(moment for _, at, weekdays in runs for moment in week(at, weekdays)))


class IssueTests(unittest.TestCase):
    def found(self, *names, beyond=()):
        found = check.Findings(beyond=set(beyond))
        for name in names:
            found.gap("source", name, f"Thiếu {name}", "chi tiết")
        return found

    def update(self, github, found, **options):
        return check.update_issue(found, (github, REPO), ["làm gì"], "Soát lúc 14:41.", mention="@owner", **options)

    def test_one_issue_calls_once_per_new_gap_and_closes_itself(self):
        github = FakeGitHub()
        self.assertEqual(self.update(github, self.found()), ("none", None))
        self.assertEqual(self.update(github, self.found("a:2026-12-24"), dry_run=True), ("open", None))
        self.assertEqual(github.writes(), [])

        self.assertEqual(self.update(github, self.found("a:2026-12-24")), ("open", 7))
        issue = github.issues[0]
        self.assertEqual((issue["title"], issue["labels"]), (check.TITLE, [check.LABEL]))
        self.assertTrue(issue["body"].startswith("@owner Dữ liệu SSI đang thiếu ở 1 chỗ."))
        self.assertIn("- **Thiếu a:2026-12-24**: chi tiết.", issue["body"])

        # The same gap again: the text is refreshed and nobody is called.
        self.assertEqual(self.update(github, self.found("a:2026-12-24")), ("refresh", 7))
        self.assertEqual(github.comments, [])
        self.assertEqual(self.update(github, self.found("a:2026-12-24", "b")), ("add", 7))
        self.assertEqual(github.comments, ["@owner Thiếu thêm:\n\n- **Thiếu b**: chi tiết."])
        self.assertEqual(self.update(github, self.found("b")), ("refresh", 7))

        self.assertEqual(self.update(github, self.found()), ("close", 7))
        self.assertEqual(github.issues[0]["state"], "closed")
        self.assertNotIn("vẫn không có số", github.comments[-1])
        self.assertEqual(self.update(github, self.found("b")), ("open", 7))

    def test_closing_does_not_call_a_forgotten_hole_filled(self):
        github = FakeGitHub()
        self.update(github, self.found("flow:2026-12-10", "b"))
        self.update(github, self.found(beyond={"source:flow:2026-12-10", "source:flow:2026-11-13"}))
        self.assertTrue(github.comments[-1].endswith("Các chỗ sau vẫn không có số, nhưng phiên đã quá cũ nên không soát nữa:\n- Thiếu flow:2026-12-10"))

    def test_text_from_outside_cannot_leave_its_place(self):
        self.assertEqual(check._code("a`b|c\n@x --> <img>"), "`a b c @x --> <img>`")
        github, found = FakeGitHub(), check.Findings()
        found.gap("ledger", "signal:x", f"Tín hiệu {check._code('x --> y')}", "chi tiết")
        self.update(github, found)
        self.assertEqual(github.issues[0]["body"].count("-->"), 2)  # the visible name and the end of the hidden list
        self.assertEqual(self.update(github, found), ("refresh", 7))

    def test_reads_are_repeated_and_writes_are_not(self):
        calls = []

        def stumbling(method, path, body=None):
            calls.append(method)
            if len(calls) < 3:
                raise urllib.error.HTTPError(path, 502, "bad gateway", {}, io.BytesIO())
            return "ok"
        ask = check.patient(stumbling, wait_seconds=0)
        self.assertEqual((ask("GET", "/x"), calls), ("ok", ["GET"] * 3))
        calls.clear()
        with self.assertRaises(urllib.error.HTTPError):
            ask("POST", "/x", {})
        self.assertEqual(calls, ["POST"])


class CommandTests(WorldTests):
    def call(self, github, *arguments, now="2026-12-29T14:41:00+07:00"):
        summary = self.world.root / "summary.md"
        summary.unlink(missing_ok=True)
        environment = {"GITHUB_STEP_SUMMARY": str(summary), "ALERT_MENTION": "@owner", "RUN_URL": "https://x/runs/1", "GITHUB_REPOSITORY": REPO}
        with mock.patch.dict(os.environ, environment), mock.patch.object(check, "http_request", lambda token: github), \
                mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertEqual(check.main(["check", "--root", str(self.world.root), "--now", now, *arguments]), 0)
        return json.loads(out.getvalue().splitlines()[-1]), summary.read_text(encoding="utf-8")

    def test_a_gap_reaches_the_owner_and_the_summary(self):
        self.world.change("proprietary_flow", CLOSING, lambda by: [failed(answer, "PROVIDER_HTTP_500") for answer in by.values()])
        github = FakeGitHub()
        result, summary = self.call(github)
        self.assertEqual((result["action"], result["issue"], result["gaps"]), ("open", 7, ["source:proprietary_flow"]))
        body = github.issues[0]["body"]
        self.assertIn("Qua lượt 23:30 mà vẫn thiếu", body)  # the last closing run of the n8n schedule
        self.assertIn("- Phiên thiếu đã quá 10 phiên thì không soát nữa.", body)
        self.assertIn("Soát lúc [14:41 29/12](https://x/runs/1)", body)
        self.assertTrue(summary.startswith("## Thiếu ở 1 chỗ"))
        self.assertIn("| Tự doanh | 23:31 28/12 | 0/20 | — | thiếu |", summary)

    def test_a_ledger_gap_comes_with_the_exact_retry(self):
        self.world.change_ledger(TUESDAY, lambda rows: rows[6:])
        github = FakeGitHub()
        self.call(github)
        self.assertIn(f"chọn `intraday`, điền `{LIVE}` vào ô **{check.RELEASE_FIELD}**, chọn `ssi`.", github.issues[0]["body"])

    def test_missing_ticker_files_lead_to_the_log_and_not_to_a_retry(self):
        github = FakeGitHub(ticker_files=0)
        self.assertEqual(self.call(github)[0]["gaps"], ["tickers:none"])
        self.assertIn(f"[lượt SSI gần nhất](https://github.com/{REPO}/actions/workflows/{check.SSI_RUN})", github.issues[0]["body"])
        self.assertNotIn(check.RELEASE_FIELD, github.issues[0]["body"])

    def test_nothing_is_decided_while_a_run_is_scoring(self):
        self.world.score(TUESDAY, CLOSING, "intraday", closed=MONDAY)
        self.world.change_ledger(TUESDAY, lambda rows: [{**row, "snap_time": "13:55"} for row in rows])
        github = FakeGitHub({check.SSI_RUN: [run("in_progress")]}, screens=CLOSING, issues=[
            {"number": 3, "title": check.TITLE, "state": "open", "body": ""}])
        self.assertEqual(self.call(github)[0]["action"], "wait")
        self.assertEqual(github.writes(), [])


class WorkflowTests(unittest.TestCase):
    FOLDER = ROOT / ".github" / "workflows"
    TEXT = (FOLDER / "ssi_data_check.yml").read_text(encoding="utf-8")

    def name_of(self, workflow):
        return re.search(r"^name: (.+)$", (self.FOLDER / workflow).read_text(encoding="utf-8"), re.M)[1]

    def test_it_can_be_started_by_a_clock_from_outside(self):
        self.assertIn("\n  workflow_dispatch:\n\npermissions:", self.TEXT)  # n8n sends no inputs

    def test_it_follows_every_ssi_run_and_may_only_write_issues(self):
        self.assertIn(f"    workflows:\n      - {self.name_of(check.DISPATCHER)}\n      - {self.name_of(check.SSI_RUN)}\n    types: [completed]\n", self.TEXT)
        self.assertIn("permissions:\n  contents: read\n  actions: read\n  issues: write\n\n", self.TEXT)
        self.assertEqual(self.TEXT.count("permissions:"), 1)
        self.assertNotRegex(self.TEXT, r"git (commit|push)")

    def test_the_advice_names_the_fields_of_the_manual_run(self):
        form = (self.FOLDER / check.DISPATCHER).read_text(encoding="utf-8")
        self.assertIn(f"        description: {check.RELEASE_FIELD}", form)
        self.assertIn("options: [intraday, daily, weekly]", form)
        self.assertIn("options: [both, gen6, ssi]", form)

    def test_the_advice_names_the_keys_the_ssi_run_uses(self):
        used = set(re.findall(r"secrets\.(\w+)", (self.FOLDER / check.SSI_RUN).read_text(encoding="utf-8")))
        named = set(re.findall(r"`(\w+)`", check.advice("access", REPO, LIVE, "intraday", time(23, 30))))
        self.assertEqual(named, used - {"DASHBOARD_REVALIDATE_SECRET"})  # that one belongs to the web

    def test_the_first_checkout_holds_all_the_code_and_settings_it_uses(self):
        for name in (check.__file__, check.RULES, check.PROFILES, check.SCHEDULE):
            folder = (ROOT / name).relative_to(ROOT).parts[0]
            self.assertIn(f"            /{folder}/\n", self.TEXT)
        self.assertIn(f"            /{check.POINTER}\n", self.TEXT)
        self.assertIn(f"{check.RELEASES} {check.LEDGER} \\\n", self.TEXT)

    def test_the_screens_are_those_the_pipeline_publishes(self):
        self.assertEqual((ENGINES["ssi"].branch, ENGINES["ssi"].folder), ("serving-ssi", "output/serving/ssi/current"))


if __name__ == "__main__":
    unittest.main()
