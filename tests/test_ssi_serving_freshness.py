import json
import tempfile
import unittest
from pathlib import Path

from scripts import gen6_serving_freshness
from scripts.ssi_serving_freshness import assess

LEDGER = "output/history/ssi-independent/predictions"
GEN6_LEDGER = "output/history/vnstock6/predictions"


class SsiServingFreshnessTests(unittest.TestCase):
    RELEASE = "20261204T080635Z-ff52d870"

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    def write(self, path: str, value: dict):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(value), encoding="utf-8")

    def candidate(self, day: str, snap: str, *, release: str | None = None, collected_at: str | None = None):
        release = release or self.RELEASE
        manifest = {
            "release_id": release,
            "signal_date": day,
            "market_signal_date": day,
            "market_snap_time": snap,
        }
        if collected_at:
            manifest["collected_at"] = collected_at
        self.write(f"output/ssi/raw/releases/{release}/manifest.json", manifest)
        return release

    def ledger(self, day: str, *rows: tuple[str, str, str]):
        """One ledger file: (symbol, snap_time, raw_release_id) per row."""
        target = self.root / LEDGER / f"{day}.jsonl"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("".join(json.dumps({
            "symbol": symbol, "signal_date": day, "snap_time": snap, "raw_release_id": release,
        }) + "\n" for symbol, snap, release in rows), encoding="utf-8")

    def published(self, day: str, snap: str, *, release: str = "20261204T072500Z-0000aaaa"):
        self.ledger(day, ("FPT", snap, release), ("SSI", snap, release))

    def test_profiles_may_join_leave_or_lead_without_blocking_a_publish(self):
        # ADR-058: the official session is the day, the time and the raw release of the ledger,
        # whichever profiles its rows belong to.
        self.candidate("2026-12-04", "15:00")
        old, trial, promoted = "ssi-v4.19-shadow-independent", "ssi-v5.0-shadow-independent", "ssi-v5.0-independent"
        for profiles in ((old,), (old, trial), (promoted,), (promoted, old)):
            self.published("2026-12-04", "14:25")
            target = self.root / LEDGER / "2026-12-04.jsonl"
            rows = [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines()]
            target.write_text("".join(json.dumps({**row, "scoring_version": profile}) + "\n"
                                      for profile in profiles for row in rows), encoding="utf-8")
            with self.subTest(profiles):
                result = assess(self.root, self.RELEASE)
                self.assertEqual((result["reason"], result["current_raw_release_ids"]),
                                 ("newer_market_observation", ["20261204T072500Z-0000aaaa"]))

    def test_older_market_day_is_not_published_even_if_collected_later(self):
        self.candidate("2026-12-03", "15:00")
        self.published("2026-12-04", "14:25")
        result = assess(self.root, self.RELEASE)
        self.assertFalse(result["publish"])
        self.assertEqual(result["reason"], "older_market_observation")

    def test_older_session_on_same_day_is_not_published(self):
        self.candidate("2026-12-04", "11:25")
        self.published("2026-12-04", "14:25")
        self.assertFalse(assess(self.root, self.RELEASE)["publish"])

    def test_same_session_can_retry_calculation(self):
        self.candidate("2026-12-04", "14:25")
        self.published("2026-12-04", "14:25")
        self.assertTrue(assess(self.root, self.RELEASE)["publish"])

    def test_calculation_retry_of_the_official_release_is_allowed_any_day(self):
        release = self.candidate("2026-12-04", "15:00", release="20261204T163200Z-0000bbbb",
                                 collected_at="2026-12-04T16:32:00+00:00")
        self.published("2026-12-04", "15:00", release=release)
        result = assess(self.root, release)
        self.assertEqual((result["publish"], result["reason"]), (True, "same_release_retry"))

    def test_later_daily_on_the_market_day_replaces_an_earlier_one(self):
        # 18:31 ICT daily published first; the 23:32 ICT daily of the same day is official.
        self.published("2026-12-23", "15:00", release="20261223T113107Z-60358c94")
        release = self.candidate("2026-12-23", "15:00", release="20261223T163225Z-883807df",
                                 collected_at="2026-12-23T16:32:25+00:00")
        result = assess(self.root, release)
        self.assertEqual((result["publish"], result["reason"]), (True, "same_day_recollection"))

    def test_next_morning_rerun_keeps_the_closed_session_final(self):
        # The 24/12 07:28 ICT incident: same observation, collected the next day.
        self.published("2026-12-23", "15:00", release="20261223T163225Z-883807df")
        release = self.candidate("2026-12-23", "15:00", release="20261224T003021Z-f032474f",
                                 collected_at="2026-12-24T00:30:21+00:00")
        result = assess(self.root, release)
        self.assertEqual((result["publish"], result["reason"]), (False, "session_already_final"))
        self.assertEqual(result["candidate_collected_date_ict"], "2026-12-24")

    def test_sunday_weekly_keeps_friday_final(self):
        self.published("2026-12-25", "15:00", release="20261225T163200Z-0000cccc")
        release = self.candidate("2026-12-25", "15:00", release="20261227T001600Z-0000dddd",
                                 collected_at="2026-12-27T00:16:00+00:00")
        self.assertEqual(assess(self.root, release)["reason"], "session_already_final")

    def test_holiday_runs_keep_the_previous_session_final(self):
        # 01/01/2027: intraday and daily runs still see 31/12 as the last session.
        self.published("2026-12-31", "15:00", release="20261231T163200Z-0000eeee")
        for stamp in ("20270101T022700Z-0000ff01", "20270101T163200Z-0000ff02"):
            collected = f"{stamp[0:4]}-{stamp[4:6]}-{stamp[6:8]}T{stamp[9:11]}:{stamp[11:13]}:{stamp[13:15]}+00:00"
            release = self.candidate("2026-12-31", "15:00", release=stamp, collected_at=collected)
            self.assertFalse(assess(self.root, release)["publish"], stamp)

    def test_morning_recovery_still_publishes_when_the_daily_was_missing(self):
        # The 23:30 daily failed: the ledger still holds the 14:25 intraday.
        self.published("2026-12-23", "14:25", release="20261223T072706Z-65224474")
        release = self.candidate("2026-12-23", "15:00", release="20261224T003021Z-f032474f",
                                 collected_at="2026-12-24T00:30:21+00:00")
        result = assess(self.root, release)
        self.assertEqual((result["publish"], result["reason"]), (True, "newer_market_observation"))

    def test_owner_can_explicitly_rewrite_a_closed_session(self):
        self.published("2026-12-23", "15:00", release="20261223T163225Z-883807df")
        release = self.candidate("2026-12-23", "15:00", release="20261224T003021Z-f032474f",
                                 collected_at="2026-12-24T00:30:21+00:00")
        result = assess(self.root, release, allow_final_session_rewrite=True)
        self.assertEqual((result["publish"], result["reason"]), (True, "owner_requested_final_session_rewrite"))

    def test_collected_day_falls_back_to_the_release_id_in_ict(self):
        # 16:32 UTC on 23/12 is 23:32 ICT on 23/12; 17:05 UTC is already 24/12 ICT.
        self.published("2026-12-23", "15:00", release="20261223T113107Z-60358c94")
        same_day = self.candidate("2026-12-23", "15:00", release="20261223T163225Z-00000001")
        next_day = self.candidate("2026-12-23", "15:00", release="20261223T170500Z-00000002")
        self.assertTrue(assess(self.root, same_day)["publish"])
        self.assertFalse(assess(self.root, next_day)["publish"])

    def test_newer_session_is_allowed(self):
        self.candidate("2026-12-04", "15:00")
        self.published("2026-12-04", "14:25")
        self.assertTrue(assess(self.root, self.RELEASE)["publish"])

    def test_first_publish_is_allowed(self):
        self.candidate("2026-12-04", "15:00")
        self.assertTrue(assess(self.root, self.RELEASE)["publish"])

    def test_only_the_newest_ledger_day_counts(self):
        self.published("2026-12-03", "15:00", release="20261203T163200Z-0000bbbb")
        self.published("2026-12-04", "14:25")
        result = assess(self.root, self.candidate("2026-12-04", "14:20"))
        self.assertEqual((result["reason"], result["current_observation"]), ("older_market_observation", "2026-12-04T14:25"))
        self.assertEqual(result["current_raw_release_ids"], ["20261204T072500Z-0000aaaa"])

    def test_screens_in_the_work_folder_are_not_consulted(self):
        # ADR-056: a checkout of main carries at most one old screen, and no metadata.
        self.published("2026-12-04", "14:25")
        self.write("output/serving/ssi/current/today/ssi-v4.17-independent.json", {
            "signal_date": "2026-12-01", "signals": [],
        })
        self.candidate("2026-12-04", "15:00")
        self.assertEqual(assess(self.root, self.RELEASE)["reason"], "newer_market_observation")

    def test_a_ledger_that_cannot_be_trusted_fails_closed(self):
        self.candidate("2026-12-04", "15:00")
        for rows, error in (
            ((("FPT", "14:25", "r1"), ("SSI", "11:25", "r1")), "INCONSISTENT_LEDGER_OBSERVATIONS"),
            ((), "EMPTY_LEDGER"),
            ((("FPT", None, "r1"),), "MISSING_OBSERVATION"),
        ):
            self.ledger("2026-12-04", *rows)
            with self.subTest(error), self.assertRaisesRegex(ValueError, error):
                assess(self.root, self.RELEASE)
        self.published("2026-12-04", "14:25")
        (self.root / LEDGER / "2026-12-04.jsonl").rename(self.root / LEDGER / "2026-12-07.jsonl")
        with self.assertRaisesRegex(ValueError, "LEDGER_DATE_MISMATCH"):
            assess(self.root, self.RELEASE)


class Gen6ServingFreshnessTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    def write(self, path: str, value: dict):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(value), encoding="utf-8")

    def gen6(self, day: str, *runs: tuple[str, str | None]):
        """A day's ledger file: every run of the day, (snap_time, raw_release_id) in publishing order."""
        target = self.root / GEN6_LEDGER / f"{day}.jsonl"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("".join(json.dumps({
            "symbol": symbol, "signal_date": day, "snap_time": snap, "breakdown": {"raw_release_id": release},
        }) + "\n" for snap, release in runs for symbol in ("FPT", "SSI")), encoding="utf-8")

    def manifest(self, release: str, day: str, snap: str, collected_at: str):
        self.write(f"output/ssi/raw/releases/{release}/manifest.json", {
            "release_id": release, "signal_date": day, "market_signal_date": day,
            "market_snap_time": snap, "collected_at": collected_at,
        })

    def test_gen6_keeps_friday_final_like_ssi(self):
        self.gen6("2026-12-25", ("14:25", "20261225T072500Z-0000bbbb"), ("15:00", "20261225T163200Z-0000cccc"))
        self.manifest("20261227T001600Z-0000dddd", "2026-12-25", "15:00", "2026-12-27T00:16:00+00:00")
        result = gen6_serving_freshness.assess(self.root, "20261227T001600Z-0000dddd")
        self.assertEqual((result["publish"], result["reason"]), (False, "session_already_final"))

    def test_gen6_without_its_daily_takes_the_newer_observation(self):
        self.gen6("2026-12-18", ("14:35", "20261218T073500Z-0000aaaa"))
        self.manifest("20261220T001646Z-c0e65ded", "2026-12-18", "15:00", "2026-12-20T00:16:46+00:00")
        self.assertTrue(gen6_serving_freshness.assess(self.root, "20261220T001646Z-c0e65ded")["publish"])

    def test_gen6_same_release_retry_and_first_publish(self):
        self.manifest("20261223T163225Z-883807df", "2026-12-23", "15:00", "2026-12-23T16:32:25+00:00")
        self.assertEqual(gen6_serving_freshness.assess(self.root, "20261223T163225Z-883807df")["reason"], "first_publish")
        self.gen6("2026-12-23", ("15:00", "20261223T163225Z-883807df"))
        self.assertEqual(gen6_serving_freshness.assess(self.root, "20261223T163225Z-883807df")["reason"], "same_release_retry")

    def test_gen6_official_release_is_the_last_one_published_for_the_session(self):
        # An evening run and the 23:30 one share the 15:00 observation; the later one is official.
        evening, night = "20261223T113107Z-60358c94", "20261223T163225Z-883807df"
        self.gen6("2026-12-23", ("14:25", "20261223T072706Z-65224474"), ("15:00", evening), ("15:00", night))
        self.manifest(night, "2026-12-23", "15:00", "2026-12-23T16:32:25+00:00")
        result = gen6_serving_freshness.assess(self.root, night)
        self.assertEqual((result["reason"], result["current_raw_release_ids"]), ("same_release_retry", [night]))
        # An earlier observation written again at the end of the file does not take over.
        self.gen6("2026-12-23", ("15:00", night), ("14:25", "20261223T072706Z-65224474"))
        self.assertEqual(gen6_serving_freshness.assess(self.root, night)["current_raw_release_ids"], [night])

    def test_gen6_ledger_that_cannot_be_trusted_fails_closed(self):
        self.manifest("20261224T022711Z-5480b1fa", "2026-12-24", "09:35", "2026-12-24T02:27:11+00:00")
        self.gen6("2026-12-23")
        with self.assertRaisesRegex(ValueError, "GEN6_FRESHNESS_EMPTY_LEDGER"):
            gen6_serving_freshness.assess(self.root, "20261224T022711Z-5480b1fa")
        self.gen6("2026-12-23", (None, "20261223T163225Z-883807df"))
        with self.assertRaisesRegex(ValueError, "MISSING_OBSERVATION"):
            gen6_serving_freshness.assess(self.root, "20261224T022711Z-5480b1fa")


if __name__ == "__main__":
    unittest.main()
