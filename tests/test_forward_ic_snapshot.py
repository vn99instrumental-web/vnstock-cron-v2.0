"""ADR-028: one forward IC snapshot for SSI and Gen 6, same rules as the official evaluator."""
from __future__ import annotations

import json
import random
import shutil
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import forward_ic_snapshot as F  # noqa: E402
from export_ic_to_supabase import compute_ic_rows  # noqa: E402
from export_ic_industry_to_supabase import compute_rows as industry_rows  # noqa: E402

try:
    import numpy  # noqa: F401
    from analyze_marginal_ic import analyze_version
except ModuleNotFoundError:  # The SSI runtime has no numpy; the port must not need it.
    analyze_version = None

INDUSTRIES = ("Ngân hàng", "Bất động sản", "Thép")


def gen6_rows(days: int = 8, symbols: int = 24, seed: int = 7) -> tuple[list[dict], list[dict]]:
    """Gen 6 ledger shape: flat s_* and trade_*_norm columns, outcomes by pred_id."""
    rng = random.Random(seed)
    predictions, outcomes = [], []
    for day in range(days):
        signal_date = f"2026-11-{10 + day:02d}"
        for index in range(symbols):
            symbol = f"S{index:02d}"
            row = {
                "pred_id": f"{symbol}-{day}", "symbol": symbol, "signal_date": signal_date,
                "snap_time": "14:25", "scoring_version": "v-test",
                "score_trade": round(rng.uniform(-40, 60), 2),
                "industry": INDUSTRIES[index % len(INDUSTRIES)],
            }
            for factor in F.FACTORS[1:]:
                row[f"trade_{factor}_norm"] = round(rng.uniform(-1, 1), 3)
            for indicator in F.INDICATORS:
                # Discrete points with ties, as the real signals have.
                row[indicator] = float(rng.choice((-6, -2, 0, 0, 2, 4, 6)))
            predictions.append(row)
            # An earlier intraday snapshot that daily_last must drop.
            predictions.append({**row, "pred_id": row["pred_id"] + "-early", "snap_time": "10:25",
                                "score_trade": -row["score_trade"]})
            signal = row["score_trade"] / 100 + sum(row[name] for name in F.INDICATORS[:3]) / 50
            outcomes.append({"pred_id": row["pred_id"], "scoring_version": "v-test",
                             **{f"ret_{h}d": round(signal * h + rng.gauss(0, 2), 4) for h in F.HORIZONS}})
    return predictions, outcomes


def as_ssi(predictions: list[dict], outcomes: list[dict]) -> list[dict]:
    """SSI ledger shape: ``signals``/``factors`` dicts and returns on the row itself."""
    by_pid = {row["pred_id"]: row for row in outcomes}
    rows = []
    for row in predictions:
        ssi = {key: row[key] for key in ("pred_id", "symbol", "signal_date", "snap_time", "scoring_version", "score_trade")}
        ssi["signals"] = {name[2:]: row[name] for name in F.INDICATORS}
        ssi["factors"] = {factor: row[f"trade_{factor}_norm"] for factor in F.FACTORS[1:]}
        ssi["indicator_evidence"] = {"industry": row["industry"]}
        ssi.update({key: value for key, value in (by_pid.get(row["pred_id"]) or {}).items() if key.startswith("ret_")})
        rows.append(ssi)
    return rows


V5_GROUPS = {"alpha": "risk", "beta": "risk", "gamma": "value"}


def as_own_groups(rows: list[dict], version: str = "v-own") -> list[dict]:
    """The same SSI rows as a scorer with its own signals and groups writes them (ADR-058)."""
    return [{
        **row, "scoring_version": version, "signal_groups": dict(V5_GROUPS),
        "signals": {"alpha": row["signals"]["willr_mr"], "beta": row["signals"]["bb_mr"], "gamma": row["signals"]["ff_net"]},
        "factors": {"risk": row["factors"]["flow"], "value": row["factors"]["growth"]},
    } for row in rows]


def snapshot(predictions, **kwargs):
    defaults = dict(versions=["v-test"], primary_version="v-test", generated_at="2026-12-22T00:00:00+00:00",
                    release_id="r", source="test")
    return F.build_snapshot(predictions, **{**defaults, **kwargs})


class ForwardIcSnapshotTest(unittest.TestCase):
    def setUp(self):
        self.predictions, self.outcomes = gen6_rows()
        self.gen6 = snapshot(self.predictions, returns=F.outcome_returns(self.outcomes),
                             industry_of=lambda row: row.get("industry"))

    def test_metrics_equal_official_evaluator(self):
        official = {(r["config_version"], r["factor"], r["horizon"]): r for r in compute_ic_rows(self.predictions, self.outcomes)}
        mine = {(r["config_version"], r["factor"], r["horizon"]): r for r in self.gen6["metrics"]}
        self.assertTrue(mine)
        self.assertEqual(set(official), set(mine))
        for key, row in mine.items():
            self.assertAlmostEqual(row["ic"], official[key]["ic"], places=6)
            self.assertEqual(row["n"], official[key]["n"])
            self.assertGreaterEqual(row["days"], F.MIN_DAYS)

    def test_industry_equals_official_industry_rule(self):
        official = {(r["version"], r["factor"], r["industry"], r["horizon"]): r
                    for r in industry_rows(self.predictions, self.outcomes, "batch")[0]}
        mine = {(r["version"], r["factor"], r["industry"], r["horizon"]): r for r in self.gen6["industry"]}
        self.assertTrue(mine)
        self.assertEqual(set(official), set(mine))
        for key, row in mine.items():
            self.assertAlmostEqual(row["ic"], official[key]["ic"], places=6)
            self.assertEqual(row["n"], official[key]["n"])

    @unittest.skipIf(analyze_version is None, "numpy not installed")
    def test_marginal_matches_numpy_reference(self):
        from eval_forward_ic import daily_last
        ret_by_pid = {row["pred_id"]: row for row in self.outcomes}
        rows = daily_last(self.predictions)
        for horizon in F.HORIZONS:
            reference = {row["indicator"]: row for row in analyze_version(rows, ret_by_pid, horizon) or []}
            mine = {row["indicator"]: row for row in self.gen6["marginal"] if row["horizon"] == horizon}
            self.assertEqual(set(reference), set(mine))
            for name, row in mine.items():
                self.assertAlmostEqual(row["coef"], reference[name]["coef"], places=4)
                if row["tstat"] is not None:
                    self.assertAlmostEqual(row["tstat"], reference[name]["tstat"], places=2)

    def test_ssi_and_gen6_row_shapes_give_the_same_snapshot(self):
        ssi = snapshot(as_ssi(self.predictions, self.outcomes),
                       industry_of=lambda row: (row.get("indicator_evidence") or {}).get("industry"))
        for key in ("metrics", "indicators", "marginal", "industry", "coverage"):
            self.assertEqual(ssi[key], self.gen6[key], key)

    def test_fewer_than_three_matured_days_publish_nothing(self):
        two_days = [row for row in self.predictions if row["signal_date"] <= "2026-11-11"]
        result = snapshot(two_days, returns=F.outcome_returns(self.outcomes))
        self.assertEqual(result["metrics"], [])
        self.assertEqual(result["coverage"][0]["signal_days"], 2)

    def test_snapshot_matches_web_schema(self):
        for key in ("metrics", "indicators", "factor_versions", "marginal", "industry"):
            self.assertIsInstance(self.gen6[key], list)
        self.assertEqual(self.gen6["schema_version"], 1)
        self.assertEqual(self.gen6["primary_version"], "v-test")
        self.assertIsInstance(self.gen6["industry_errors"], dict)
        self.assertEqual(self.gen6["coverage"][0]["signal_rows"], 8 * 24)

    def test_a_scorer_with_its_own_groups_is_measured_on_them(self):
        rows = as_ssi(self.predictions, self.outcomes)
        both = snapshot(rows + as_own_groups(rows), versions=["v-test", "v-own"],
                        industry_of=lambda row: (row.get("indicator_evidence") or {}).get("industry"))

        def of(key, version, column="version"):
            return [row for row in both[key] if row[column] == version]

        # The v4 rows beside it keep exactly the numbers they have alone.
        self.assertEqual(of("metrics", "v-test", "config_version"), self.gen6["metrics"])
        self.assertEqual(of("indicators", "v-test"), self.gen6["indicators"])
        self.assertEqual(of("marginal", "v-test"), self.gen6["marginal"])
        own = {(row["factor"], row["horizon"]): row["ic"] for row in of("metrics", "v-own", "config_version")}
        self.assertEqual({factor for factor, _ in own}, {"score_trade", "risk", "value"})
        old = {(row["factor"], row["horizon"]): row["ic"] for row in of("metrics", "v-test", "config_version")}
        self.assertEqual(own[("risk", 5)], old[("flow", 5)])
        self.assertEqual(own[("value", 5)], old[("growth", 5)])
        self.assertEqual({(row["indicator"], row["factor"]) for row in of("indicators", "v-own")},
                         {("s_alpha", "risk"), ("s_beta", "risk"), ("s_gamma", "value")})
        self.assertEqual({(row["indicator"], row["factor"]) for row in of("marginal", "v-own") if row["factor"]},
                         {("s_alpha", "risk"), ("s_beta", "risk"), ("s_gamma", "value")})
        self.assertEqual({row["factor"] for row in of("industry", "v-own")}, {"score_trade", "risk", "value"})

    def test_the_newest_row_names_the_signals_of_its_version(self):
        old = {"signal_date": "2026-12-01", "snap_time": "15:00", "signal_groups": {"alpha": "risk"}}
        new = {"signal_date": "2026-12-02", "snap_time": "15:00", "signal_groups": dict(V5_GROUPS)}
        self.assertEqual(F.signals_of([new, old, {}]), (("s_alpha", "risk"), ("s_beta", "risk"), ("s_gamma", "value")))
        self.assertEqual(F.signals_of([{}, {"signal_groups": None}]), F.INDICATOR_FACTOR)
        self.assertEqual(F.factors_of(F.signals_of([])), F.FACTORS)

    def test_later_outcome_row_wins(self):
        lookup = F.outcome_returns([{"pred_id": "a", "ret_3d": -17.3}, {"pred_id": "a", "ret_3d": -2.5}])
        self.assertEqual(lookup({"pred_id": "a"}, 3), -2.5)


class Gen6IcServingTest(unittest.TestCase):
    def test_gen6_ic_reads_only_its_own_ledger(self):
        import materialize_vnstock6_serving as serving
        root = Path(__file__).parent / ".tmp-gen6-ic"
        shutil.rmtree(root, ignore_errors=True)
        self.addCleanup(lambda: shutil.rmtree(root, ignore_errors=True))
        version = serving.VERSIONS[0]
        predictions, outcomes = gen6_rows()
        for row in predictions + outcomes:
            row["scoring_version"] = version
        (root / "pred").mkdir(parents=True)
        (root / "out").mkdir(parents=True)
        (root / "pred" / "2026-11-10.jsonl").write_text("".join(json.dumps(row) + "\n" for row in predictions), encoding="utf-8")
        (root / "out" / "2026-11.jsonl").write_text("".join(json.dumps(row) + "\n" for row in outcomes), encoding="utf-8")
        (root / "fund.json").write_text(json.dumps({"symbols": {f"S{i:02d}": {"industry": INDUSTRIES[i % 3]} for i in range(24)}}), encoding="utf-8")
        with patch.object(serving, "PREDICTION_ROOT", root / "pred"), patch.object(serving, "OUTCOME_ROOT", root / "out"), \
                patch.object(serving, "FUNDAMENTALS", root / "fund.json"):
            result = serving.gen6_ic("release-1", "2026-12-22T00:00:00+00:00")
        self.assertEqual(result["source"], "vnstock6")
        self.assertEqual(result["primary_version"], serving.PRIMARY)
        self.assertTrue(any(row["config_version"] == version for row in result["metrics"]))
        self.assertTrue(result["industry"])


if __name__ == "__main__":
    unittest.main()
