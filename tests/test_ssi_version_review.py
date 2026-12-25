"""ADR-045: dated checkpoint for the default SSI profile and the rank rule."""
from __future__ import annotations

import unittest

from scripts import ssi_version_review as review

VERSIONS = ["ssi-v4.19-shadow-independent", "ssi-v4.18-independent"]


def ic_snapshot(days_by_version):
    return {"metrics": [
        {"config_version": version, "factor": "score_trade", "horizon": 5, "ic": ic, "days": days}
        for version, (ic, days) in days_by_version.items()
    ] + [{"config_version": VERSIONS[0], "factor": "score_trade", "horizon": 3, "ic": .9, "days": 99},
         {"config_version": VERSIONS[0], "factor": "flow", "horizon": 5, "ic": .9, "days": 99}]}


def paper(windows_by_key, net_by_key=None, need=20):
    rows = []
    for (version, basket), windows in windows_by_key.items():
        rows.append({"version": version, "basket": basket, "horizon": 5, "independent_windows": windows,
                     "days": windows * 5, "status": "ok" if windows >= need else "insufficient",
                     "net_excess_pct": (net_by_key or {}).get((version, basket)), "avg_basket_size": 40})
    return {"min_independent_windows": need, "rows": rows}


class VersionReviewTests(unittest.TestCase):
    def test_weekday_arithmetic_skips_weekends(self):
        self.assertEqual(review.add_weekdays("2026-12-24", 1), "2026-12-25")   # Thu -> Fri
        self.assertEqual(review.add_weekdays("2026-12-25", 1), "2026-12-28")   # Fri -> Mon
        self.assertEqual(review.add_weekdays("2026-12-24", 0), "2026-12-24")

    def test_waiting_until_every_profile_has_thirty_ic_days(self):
        result = review.build_review(
            ic_snapshot({VERSIONS[0]: (-.01, 14), VERSIONS[1]: (.04, 22)}),
            paper({(v, b): 3 for v in VERSIONS for b in ("buy", "top_quintile")},
                  {(VERSIONS[1], "buy"): -.17, (VERSIONS[1], "top_quintile"): .12,
                   (VERSIONS[0], "buy"): -.59, (VERSIONS[0], "top_quintile"): -.60}),
            versions=VERSIONS, primary_version=VERSIONS[0], as_of="2026-12-24", generated_at="t",
        )
        self.assertEqual(result["stage"], "waiting")
        self.assertEqual([entry["remaining_ic_days"] for entry in result["versions"]], [16, 8])
        self.assertEqual(result["estimated_dates"]["ic_review"], review.add_weekdays("2026-12-24", 16))
        self.assertEqual(result["estimated_dates"]["statistical_review"], review.add_weekdays("2026-12-24", 85))
        self.assertEqual(result["standings"]["highest_ic_version"], VERSIONS[1])
        self.assertEqual(result["standings"]["rank_better_than_buy_versions"], [VERSIONS[1]])
        self.assertFalse(result["standings"]["conclusive"])
        self.assertEqual(result["versions"][1]["rank_minus_buy_net_excess_pct"], .29)
        self.assertIs(result["production_effect"], False)
        self.assertIsNone(result["automatic_action"])

    def test_stages_advance_with_evidence(self):
        ready_ic = ic_snapshot({VERSIONS[0]: (.02, 30), VERSIONS[1]: (.03, 31)})
        partial = review.build_review(ready_ic, paper({(v, b): 19 for v in VERSIONS for b in ("buy", "top_quintile")}),
                                      versions=VERSIONS, primary_version=VERSIONS[0], as_of="2027-02-01", generated_at="t")
        self.assertEqual(partial["stage"], "ic_review_due")
        self.assertEqual(partial["estimated_dates"]["ic_review"], "2027-02-01")
        full = review.build_review(ready_ic, paper({(v, b): 20 for v in VERSIONS for b in ("buy", "top_quintile")}),
                                   versions=VERSIONS, primary_version=VERSIONS[0], as_of="2027-05-01", generated_at="t")
        self.assertEqual(full["stage"], "statistical_review_due")
        self.assertTrue(full["standings"]["conclusive"])

    def test_a_trial_has_its_own_checkpoint_and_never_delays_the_published_profiles(self):
        trial = "ssi-v5.0-shadow-independent"
        ready = {VERSIONS[0]: (.02, 30), VERSIONS[1]: (.03, 31)}
        windows = {(v, b): 20 for v in VERSIONS for b in ("buy", "top_quintile")}
        kwargs = dict(versions=VERSIONS, primary_version=VERSIONS[0], as_of="2027-02-01", generated_at="t")
        alone = review.build_review(ic_snapshot(ready), paper(windows), **kwargs)
        self.assertEqual(alone["trials"], [])
        result = review.build_review(
            ic_snapshot({**ready, trial: (.09, 4)}),
            paper({**windows, (trial, "buy"): 1, (trial, "top_quintile"): 1},
                  {(trial, "buy"): .1, (trial, "top_quintile"): .4}),
            trials=[trial], **kwargs,
        )
        # The trial's better IC changes nothing in the published checkpoint.
        self.assertEqual({key: value for key, value in result.items() if key != "trials"},
                         {key: value for key, value in alone.items() if key != "trials"})
        self.assertEqual(result["stage"], "statistical_review_due")
        [entry] = result["trials"]
        self.assertEqual((entry["version"], entry["stage"], entry["remaining_ic_days"]), (trial, "waiting", 26))
        self.assertEqual(entry["estimated_dates"]["ic_review"], review.add_weekdays("2027-02-01", 26))
        self.assertEqual(entry["rank_minus_buy_net_excess_pct"], .3)
        self.assertFalse(entry["is_primary"])

    def test_missing_rows_never_count_as_ready(self):
        result = review.build_review({"metrics": []}, {"rows": []}, versions=VERSIONS, primary_version=VERSIONS[0],
                                     as_of="2026-12-24", generated_at="t")
        self.assertEqual(result["stage"], "waiting")
        self.assertEqual(result["versions"][0]["baskets"]["buy"]["status"], "missing")
        self.assertIsNone(result["standings"]["highest_ic_version"])
        self.assertEqual(result["standings"]["rank_better_than_buy_versions"], [])


if __name__ == "__main__":
    unittest.main()
