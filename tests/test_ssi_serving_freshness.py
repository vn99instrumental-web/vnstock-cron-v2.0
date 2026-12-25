import json
import tempfile
import unittest
from pathlib import Path

from scripts import gen6_serving_freshness
from scripts.ssi_serving_freshness import VERSION_RE, assess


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

    def serving(self, day: str, snap: str, *, release: str = "20261204T072500Z-0000aaaa"):
        version = "ssi-v4.19-shadow-independent"
        self.write("output/serving/ssi/current/metadata.json", {
            "primary_version": version, "signal_date": day,
        })
        self.write(f"output/serving/ssi/current/today/{version}.json", {
            "signal_date": day,
            "signals": [
                {"symbol": "FPT", "signal_date": day, "snap_time": snap, "raw_release_id": release},
                {"symbol": "SSI", "signal_date": day, "snap_time": snap, "raw_release_id": release},
            ],
        })

    def test_any_numbered_ssi_profile_can_be_the_primary_one(self):
        for name in ("ssi-v4.17-independent", "ssi-v4.19-shadow-independent", "ssi-v5.0-independent",
                     "ssi-v5.0-shadow-independent"):
            self.assertTrue(VERSION_RE.fullmatch(name), name)
        for name in ("v6.4.18", "ssi-v5-independent", "ssi-v5.0", "ssi-v4.18-independent/../x", ""):
            self.assertFalse(VERSION_RE.fullmatch(name), name)

    def test_older_market_day_is_not_published_even_if_collected_later(self):
        self.candidate("2026-12-03", "15:00")
        self.serving("2026-12-04", "14:25")
        result = assess(self.root, self.RELEASE)
        self.assertFalse(result["publish"])
        self.assertEqual(result["reason"], "older_market_observation")

    def test_older_session_on_same_day_is_not_published(self):
        self.candidate("2026-12-04", "11:25")
        self.serving("2026-12-04", "14:25")
        self.assertFalse(assess(self.root, self.RELEASE)["publish"])

    def test_same_session_can_retry_calculation(self):
        self.candidate("2026-12-04", "14:25")
        self.serving("2026-12-04", "14:25")
        self.assertTrue(assess(self.root, self.RELEASE)["publish"])

    def test_calculation_retry_of_the_official_release_is_allowed_any_day(self):
        release = self.candidate("2026-12-04", "15:00", release="20261204T163200Z-0000bbbb",
                                 collected_at="2026-12-04T16:32:00+00:00")
        self.serving("2026-12-04", "15:00", release=release)
        result = assess(self.root, release)
        self.assertEqual((result["publish"], result["reason"]), (True, "same_release_retry"))

    def test_later_daily_on_the_market_day_replaces_an_earlier_one(self):
        # 18:31 ICT daily published first; the 23:32 ICT daily of the same day is official.
        self.serving("2026-12-23", "15:00", release="20261223T113107Z-60358c94")
        release = self.candidate("2026-12-23", "15:00", release="20261223T163225Z-883807df",
                                 collected_at="2026-12-23T16:32:25+00:00")
        result = assess(self.root, release)
        self.assertEqual((result["publish"], result["reason"]), (True, "same_day_recollection"))

    def test_next_morning_rerun_keeps_the_closed_session_final(self):
        # The 24/12 07:28 ICT incident: same observation, collected the next day.
        self.serving("2026-12-23", "15:00", release="20261223T163225Z-883807df")
        release = self.candidate("2026-12-23", "15:00", release="20261224T003021Z-f032474f",
                                 collected_at="2026-12-24T00:30:21+00:00")
        result = assess(self.root, release)
        self.assertEqual((result["publish"], result["reason"]), (False, "session_already_final"))
        self.assertEqual(result["candidate_collected_date_ict"], "2026-12-24")

    def test_sunday_weekly_keeps_friday_final(self):
        self.serving("2026-12-25", "15:00", release="20261225T163200Z-0000cccc")
        release = self.candidate("2026-12-25", "15:00", release="20261227T001600Z-0000dddd",
                                 collected_at="2026-12-27T00:16:00+00:00")
        self.assertEqual(assess(self.root, release)["reason"], "session_already_final")

    def test_holiday_runs_keep_the_previous_session_final(self):
        # 01/01/2027: intraday and daily runs still see 31/12 as the last session.
        self.serving("2026-12-31", "15:00", release="20261231T163200Z-0000eeee")
        for stamp in ("20270101T022700Z-0000ff01", "20270101T163200Z-0000ff02"):
            collected = f"{stamp[0:4]}-{stamp[4:6]}-{stamp[6:8]}T{stamp[9:11]}:{stamp[11:13]}:{stamp[13:15]}+00:00"
            release = self.candidate("2026-12-31", "15:00", release=stamp, collected_at=collected)
            self.assertFalse(assess(self.root, release)["publish"], stamp)

    def test_morning_recovery_still_publishes_when_the_daily_was_missing(self):
        # The 23:30 daily failed: the serving still holds the 14:25 intraday.
        self.serving("2026-12-23", "14:25", release="20261223T072706Z-65224474")
        release = self.candidate("2026-12-23", "15:00", release="20261224T003021Z-f032474f",
                                 collected_at="2026-12-24T00:30:21+00:00")
        result = assess(self.root, release)
        self.assertEqual((result["publish"], result["reason"]), (True, "newer_market_observation"))

    def test_owner_can_explicitly_rewrite_a_closed_session(self):
        self.serving("2026-12-23", "15:00", release="20261223T163225Z-883807df")
        release = self.candidate("2026-12-23", "15:00", release="20261224T003021Z-f032474f",
                                 collected_at="2026-12-24T00:30:21+00:00")
        result = assess(self.root, release, allow_final_session_rewrite=True)
        self.assertEqual((result["publish"], result["reason"]), (True, "owner_requested_final_session_rewrite"))

    def test_collected_day_falls_back_to_the_release_id_in_ict(self):
        # 16:32 UTC on 23/12 is 23:32 ICT on 23/12; 17:05 UTC is already 24/12 ICT.
        self.serving("2026-12-23", "15:00", release="20261223T113107Z-60358c94")
        same_day = self.candidate("2026-12-23", "15:00", release="20261223T163225Z-00000001")
        next_day = self.candidate("2026-12-23", "15:00", release="20261223T170500Z-00000002")
        self.assertTrue(assess(self.root, same_day)["publish"])
        self.assertFalse(assess(self.root, next_day)["publish"])

    def test_newer_session_is_allowed(self):
        self.candidate("2026-12-04", "15:00")
        self.serving("2026-12-04", "14:25")
        self.assertTrue(assess(self.root, self.RELEASE)["publish"])

    def test_first_publish_is_allowed(self):
        self.candidate("2026-12-04", "15:00")
        self.assertTrue(assess(self.root, self.RELEASE)["publish"])

    def test_inconsistent_current_serving_fails_closed(self):
        self.candidate("2026-12-04", "15:00")
        self.serving("2026-12-04", "14:25")
        version = "ssi-v4.19-shadow-independent"
        self.write(f"output/serving/ssi/current/today/{version}.json", {
            "signal_date": "2026-12-04",
            "signals": [
                {"symbol": "FPT", "signal_date": "2026-12-04", "snap_time": "14:25"},
                {"symbol": "SSI", "signal_date": "2026-12-04", "snap_time": "11:25"},
            ],
        })
        with self.assertRaisesRegex(ValueError, "INCONSISTENT_SERVING_OBSERVATIONS"):
            assess(self.root, self.RELEASE)

    def test_existing_serving_without_metadata_fails_closed(self):
        self.candidate("2026-12-04", "15:00")
        self.write("output/serving/ssi/current/dashboard.json", {"signal_date": "2026-12-04"})
        with self.assertRaisesRegex(ValueError, "METADATA_MISSING"):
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

    def gen6(self, day: str, snap: str, release: str | None):
        for version in gen6_serving_freshness.GEN6_VERSIONS:
            self.write(f"output/serving/vnstock6/current/today/{version}.json", {"signals": [
                {"symbol": "FPT", "signal_date": day, "snap_time": snap, "breakdown": {"raw_release_id": release}},
            ]})

    def manifest(self, release: str, day: str, snap: str, collected_at: str):
        self.write(f"output/ssi/raw/releases/{release}/manifest.json", {
            "release_id": release, "signal_date": day, "market_signal_date": day,
            "market_snap_time": snap, "collected_at": collected_at,
        })

    def test_gen6_keeps_friday_final_like_ssi(self):
        self.gen6("2026-12-25", "15:00", "20261225T163200Z-0000cccc")
        self.manifest("20261227T001600Z-0000dddd", "2026-12-25", "15:00", "2026-12-27T00:16:00+00:00")
        result = gen6_serving_freshness.assess(self.root, "20261227T001600Z-0000dddd")
        self.assertEqual((result["publish"], result["reason"]), (False, "session_already_final"))

    def test_gen6_without_its_daily_takes_the_newer_observation(self):
        self.gen6("2026-12-18", "14:35", "20261218T073500Z-0000aaaa")
        self.manifest("20261220T001646Z-c0e65ded", "2026-12-18", "15:00", "2026-12-20T00:16:46+00:00")
        self.assertTrue(gen6_serving_freshness.assess(self.root, "20261220T001646Z-c0e65ded")["publish"])

    def test_gen6_same_release_retry_and_first_publish(self):
        self.manifest("20261223T163225Z-883807df", "2026-12-23", "15:00", "2026-12-23T16:32:25+00:00")
        self.assertEqual(gen6_serving_freshness.assess(self.root, "20261223T163225Z-883807df")["reason"], "first_publish")
        self.gen6("2026-12-23", "15:00", "20261223T163225Z-883807df")
        self.assertEqual(gen6_serving_freshness.assess(self.root, "20261223T163225Z-883807df")["reason"], "same_release_retry")

    def test_gen6_mixed_observations_fail_closed(self):
        self.gen6("2026-12-23", "15:00", "20261223T163225Z-883807df")
        self.write("output/serving/vnstock6/current/today/v6.4.17.json", {"signals": [
            {"symbol": "FPT", "signal_date": "2026-12-23", "snap_time": "14:25"},
        ]})
        self.manifest("20261224T022711Z-5480b1fa", "2026-12-24", "09:35", "2026-12-24T02:27:11+00:00")
        with self.assertRaisesRegex(ValueError, "GEN6_FRESHNESS_INCONSISTENT"):
            gen6_serving_freshness.assess(self.root, "20261224T022711Z-5480b1fa")


if __name__ == "__main__":
    unittest.main()
